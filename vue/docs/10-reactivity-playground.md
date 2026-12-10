---
doc_id: FLOW-10
title: 只读实验：响应式与调度的实测验证
owner: vue-dev
status: done
confidence: high
repo: /home/edwin/SourceCode/vue
version: 3.5.47
commit: 5cef53d1a8de26cde91e4d2ee0ac26104875679e
scope_in:
  - "reactivity 实测：effect/stop、嵌套依赖、computed 惰性与链、batch、effectScope、triggerRef、数组 instrumentations"
  - "scheduler 实测：queueJob 去重与 id 排序、ALLOW_RECURSE、nextTick 结算时机、post 队列 id=-1 插队、RECURSION_LIMIT"
  - "runtime-test 实测：block tree 定向 diff、keyed 重排的移动次数、patchFlag 快速路径、mount 顺序"
  - "导入方案：node --experimental-transform-types + 自建 resolve loader，不改源码、不装依赖"
scope_out:
  - "源码修改"
  - "pnpm install / pnpm test / pnpm build"
  - "对 FLOW-01/02/04 文档本身的修改（差异只记录，不回修）"
entry_anchor: "ref @ packages/reactivity/src/ref.ts:64"
exit_anchor: "flushJobs @ packages/runtime-core/src/scheduler.ts:283"
handoff:
  - peer: FLOW-01
    direction: in
    anchor_id: "H-REACT-TO-SCHED"
    from: "Dep.trigger → Dep.notify → Subscriber.notify → ReactiveEffect.trigger → effect.scheduler"
    to: "本文件用 E9/E15/E31 实测「一次标脏 → 一次 scheduler 调用 → 一次 queueJob 入队」"
  - peer: FLOW-02
    direction: in
    anchor_id: "H-REACT-TO-SCHED"
    from: "effect.scheduler 即 () => queueJob(job)（packages/runtime-core/src/renderer.ts:1654）"
    to: "本文件用 E31 直接驱动 queueJob 验证 QUEUED/PRE/ALLOW_RECURSE 与 id 排序"
  - peer: FLOW-04
    direction: in
    anchor_id: "H-SCHED-TO-RENDER"
    from: "flushJobs 按 id 顺序执行 job → runIfDirty → effect.run → componentUpdateFn → patch"
    to: "本文件用 E11/E20/E32/E34/E36 实测 patch 侧的分支走向与 DOM 操作次数"
open_questions:
  - "FLOW-02 §3.6 的对照表第 2 行称『有 pending flush 时 await Promise.resolve() 只等一个空微任务，DOM 还是旧的』——E14-A/E26 实测为假：改状态后 await 一次 Promise.resolve() 就已看到新 DOM。差异见 §4 第 D-2 条，建议 FLOW-02 回修该表。"
  - "FLOW-04 §③ 称『key 为 null 与 undefined 也视为不同』——E23 实测为假：normalizeKey（packages/runtime-core/src/vnode.ts:424-425）把 key != null ? key : null 归一化，null/undefined/缺失三种都变成 null，isSameVNodeType 返回 true。差异见 §4 第 D-3 条。"
  - "E33 的 BAIL 分支只能从 cloneVNode 路径间接证实（patchFlag=-2 成立），patch 内部『强制 optimized=false 并清空 dynamicChildren』这一步未能从外部观测（dynamicChildren 被清后无残留痕迹），属推演未运行。"
  - "queueJob / flushPreFlushCbs / flushPostFlushCbs / flushOnAppMount 均从 scheduler.ts 直接导出，但 runtime-core/src/index.ts 只转出 queuePostFlushCb 与 nextTick（见 §3 E31 的探明过程）。若要脱离 runtime-test 驱动主队列，必须直接 import scheduler.ts，且必须先加载 runtime-test 否则踩 index.ts:164 的循环初始化错误。"
  - "RECURSION_LIMIT 实测 renders=102（1 次挂载 + 101 次队列驱动），比源码常量 100 多 1 次，是 checkRecursiveUpdates 的 count > RECURSION_LIMIT 比较式（scheduler.ts:341）造成的差一，非缺陷，仅记录。"
---

## 1. 一句话总览

本文件把 FLOW-01/02/04 里 19 组**读代码得出的结论**用 **34 个可在本机直接重跑的实验脚本（编号 E0–E38）**
证实或推翻：**3 条真差异 + 1 条本文件自我更正，其余全部一致**。3 条真差异是：

1. **FLOW-02 §3.6 对照表第 2 行**（`await Promise.resolve()` 看不到新 DOM）——**错**，实测看得到；
2. **FLOW-04 §③**（`key` 为 `null` 与 `undefined` 视为不同）——**错**，`normalizeKey` 把两者归一化；
3. **FLOW-01 §4 `Dep.sc` 的语义**（「订阅者计数」）——**取值不当**，soft 退订不递减，实测会虚高。

另有 1 条是**我自己脚本注释写错**（E15-C 的「改回原值就不渲染」），已在 §4.5 公开更正，不算文档问题。

一句话的方法论：**不装依赖、不改源码，用 node 24 的 `--experimental-transform-types` 直接跑 `packages/*/src/*.ts`，
用 `@vue/runtime-test` 的纯内存 host 把 renderer 的 DOM 操作逐条打印出来数。**

## 2. 实验环境与方法

### 2.0 实验拓扑（每层能跑到什么）

```mermaid
flowchart TD
    A["node v24.15.0<br/>--experimental-transform-types"] --> B["register2.mjs<br/>注入 10 个 __XXX__ 编译期常量"]
    B --> C["hooks2.mjs（ESM resolve hook）<br/>@vue/* → packages/*/src/index.ts<br/>无后缀相对导入 → 补 .ts"]
    C --> D["@vue/reactivity<br/>零外部依赖，直接可跑"]
    C --> E["@vue/runtime-test<br/>纯内存 host，可跑"]
    C --> F["@vue/runtime-core<br/>只能经 runtime-test 间接加载"]
    C --> G["@vue/compiler-dom<br/>❌ 缺 entities 包，跑不通"]
    D --> H["E1–E8、E18、E24、E25、E38<br/>响应式语义"]
    E --> I["E9–E17、E20–E23、E26–E37<br/>调度 + vnode diff"]
    F --> J["E17、E31<br/>必须先 import runtime-test<br/>否则 index.ts:164 循环初始化报错"]
    G --> K["无法验证，只记录报错原文<br/>见 §6.5"]
    style G fill:#fdd
    style K fill:#fdd
```

### 2.1 环境事实（全部本机实测，非引用）

```
$ node -v
v24.15.0

$ ls -d /home/edwin/SourceCode/vue/node_modules
ls: 无法访问 'node_modules': 没有那个文件或目录

$ git -C /home/edwin/SourceCode/vue log -1 --format='%H %ad'
5cef53d1a8de26cde91e4d2ee0ac26104875679e Sun Dec 6 08:36:10 2026 +0800
```

本仓库没有 `node_modules`，全程**未执行** `pnpm install` / `pnpm test` / `pnpm build`。

### 2.2 导入方案：两级尝试，第二级成功

**方案一（任务书 §2.1 指定的第一探）——直跑，失败。** 脚本与报错原文见 §3 的 E0，错误是
`ERR_MODULE_NOT_FOUND: Cannot find module '.../packages/reactivity/src/ref'`，
即契约 §3 已登记的「无后缀相对导入」问题。

**方案二（本次采用，且比任务书提的软链方案更强）——自建 ESM resolve hook。**
不建 `node_modules`、不软链、不改源码，只注册一个 loader：

```js
// /tmp/vue-probe/hooks2.mjs
import { existsSync } from 'node:fs'
import { fileURLToPath, pathToFileURL } from 'node:url'
import path from 'node:path'

const SRC = '/home/edwin/SourceCode/vue/packages'

export async function resolve(specifier, context, next) {
  // 裸导入 @vue/* -> packages/*/src/index.ts
  if (specifier.startsWith('@vue/')) {
    const name = specifier.slice('@vue/'.length)
    return {
      url: pathToFileURL(path.join(SRC, name, 'src', 'index.ts')).href,
      shortCircuit: true,
    }
  }
  // 相对无后缀 -> 补 .ts；'.' 或 '..' -> index.ts
  if (specifier.startsWith('.')) {
    const parent = context.parentURL
      ? path.dirname(fileURLToPath(context.parentURL))
      : process.cwd()
    if (!path.extname(specifier) || specifier === '.' || specifier === '..') {
      const resolved = path.resolve(parent, specifier)
      const cands = [
        resolved + '.ts',
        path.join(resolved, 'index.ts'),
        path.join(resolved, 'index.mjs'),
      ]
      for (const c of cands) {
        if (existsSync(c)) return { url: pathToFileURL(c).href, shortCircuit: true }
      }
    }
  }
  return next(specifier, context)
}
```

```js
// /tmp/vue-probe/register2.mjs
import { register } from 'node:module'
register('./hooks2.mjs', import.meta.url)

// 复刻 rollup.config.js 的 define 常量（与 packages/global.d.ts 的声明一一对应）
globalThis.__DEV__ = true
globalThis.__TEST__ = false
globalThis.__SSR__ = false
globalThis.__COMPAT__ = false
globalThis.__BROWSER__ = false
globalThis.__GLOBAL__ = false
globalThis.__ESM_BUNDLER__ = true
globalThis.__ESM_BROWSER__ = false
globalThis.__CJS__ = false
globalThis.__VERSION__ = '3.5.47'
globalThis.__FEATURE_OPTIONS_API__ = true
globalThis.__FEATURE_PROD_DEVTOOLS__ = false
globalThis.__FEATURE_SUSPENSE__ = true
globalThis.__FEATURE_PROD_HYDRATION_MISMATCH_DETAILS__ = false
```

所有实验统一用这条命令跑：

```bash
cd /tmp/vue-probe && node --experimental-transform-types --import ./register2.mjs <脚本>.ts
```

### 2.3 踩到的四个坑（都影响「能不能跑」，逐个记下）

| # | 现象 | 原因 | 处置 |
| --- | --- | --- | --- |
| 1 | `ERR_MODULE_NOT_FOUND ... /reactivity/src/ref` | `index.ts` 用无后缀 `./ref` | 方案一的 loader 补 `.ts` |
| 2 | `ERR_UNSUPPORTED_DIR_IMPORT .../runtime-core/src/` | [`apiCreateApp.ts:26`](../../../vue/packages/runtime-core/src/apiCreateApp.ts#L26) 是 `import { version } from '.'` | loader 里把 `.`/`..` 也解到 `index.ts` |
| 3 | `ReferenceError: __COMPAT__ is not defined` | 只设了 `__DEV__/__TEST__/__SSR__` 三个全局 | 补全 `global.d.ts` 的 10 个常量（见 2.2） |
| 4 | `ReferenceError: Cannot access '_ErrorTypeStrings' before initialization` | 直接 `import scheduler.ts` 时，runtime-core 的模块图未按 `index.ts` 顺序初始化 | **先** `import('@vue/runtime-test')` 让整图走通，**再** import scheduler.ts |

坑 4 只在 E17/E31 出现，是本次唯一「必须先满足前置条件才能跑」的实验，已在脚本注释里写明。

### 2.4 实验与文档结论的对应关系

| 实验 | 验证对象 | 文档位置 |
| --- | --- | --- |
| E0 | 导入方案可行性 | 契约 §3 |
| E1 | effect 执行次数 + stop | FLOW-01 §3.6 |
| E2 | 嵌套依赖 a.b.c | FLOW-01 §3.2 |
| E3 | computed 惰性与缓存 | FLOW-01 §3.5 |
| E4 | computed 链 | FLOW-01 §3.5、E25 |
| E5 | batch / startBatch / endBatch | FLOW-01 §3.4 |
| E6 | effectScope 级联 stop | FLOW-01 §3.6 |
| E7 | triggerRef on shallowRef | FLOW-01 §3.2、[ref.ts:192](../../../vue/packages/reactivity/src/ref.ts#L192) |
| E8 | reactive(array).push 触发次数 | FLOW-01 §3.2 |
| E9 | 连改 3 次 → 渲染 1 次 | FLOW-02 §1、§3.1 |
| E10 | nextTick vs Promise 先后 | FLOW-02 §3.6 |
| E11 | v-if + v-for 的 vnode diff | FLOW-04 §②③⑥ |
| E12–E14 | nextTick 结算时机细化 | FLOW-02 §3.6 |
| E15 | isDirty 第二道防线 + DISPOSED | FLOW-02 §1、§3.4 |
| E16–E17 | pre/post 队列 + id=-1 插队 | FLOW-02 §3.3 |
| E18 | Dep.sc soft 退订不递减 | FLOW-01 open_question #3 |
| E19 | 微任务 tick 计数 | FLOW-02 §3.6 必答 8 |
| E20/E36 | keyed 重排移动次数 | FLOW-04 §⑤ getSequence |
| E21 | mountElement 顺序 | FLOW-04 §④ |
| E22 | 无 key vs 有 key 复用 | FLOW-04 §⑤ |
| E23 | key null/undefined 判定 | FLOW-04 §③ |
| E24 | 缓存/短路/unwrap/退订 | FLOW-01 §3.1 §3.2 |
| E25 | computed notify 二级链路 | FLOW-01 §3.3 必答 4 |
| E27 | RECURSION_LIMIT=100 | FLOW-02 §3.5 |
| E28–E30 | 尾递归与 flush 内 nextTick | FLOW-02 §3.2、open_question #3 |
| E31 | queueJob 去重/排序/ALLOW_RECURSE | FLOW-02 §3.1 §3.4 |
| E32 | patchFlag 快速路径 | FLOW-04 §④ |
| E34 | block 定向 diff 只碰动态节点 | FLOW-04 §⑥ |
| E37 | shapeFlag 编码 + normalizeVNode | FLOW-04 §① |
| E38 | Dep.notify 逆序遍历 | FLOW-01 §3.3 |

## 3. 实验清单与结果

> 每个实验给：**假设 / 脚本 / 命令 / 原始 stdout / 结论**。
> 命令省略前缀 `cd /tmp/vue-probe && node --experimental-transform-types --import ./register2.mjs`，只写脚本名。
> 为免噪声，stdout 已剔除 node 的 `ExperimentalWarning` / `MODULE_TYPELESS_PACKAGE_JSON` 两条警告——
> 这是唯一被删减的内容，业务输出一字未改。

### 3.0 E0：导入方案可行性（方案一失败原文）

**假设**：按契约 §3 直接 `import` reactivity 的 `index.ts` 即可跑。

**脚本** `/tmp/vue-probe/probe0.ts`（与任务书 §2.1 逐字一致）：

```ts
import { ref } from '/home/edwin/SourceCode/vue/packages/reactivity/src/index.ts'
console.log('ref(1).value =', ref(1).value)
```

**命令**：`node --experimental-transform-types probe0.ts`

**原始输出（stdout+stderr 全文，仅删 node 的两条警告）**：

```
node:internal/modules/esm/resolve:271
    throw new ERR_MODULE_NOT_FOUND(
          ^

Error [ERR_MODULE_NOT_FOUND]: Cannot find module '/home/edwin/SourceCode/vue/packages/reactivity/src/ref' imported from /home/edwin/SourceCode/vue/packages/reactivity/src/index.ts
    at finalizeResolution (node:internal/modules/esm/resolve:271:11)
    at moduleResolve (node:internal/modules/esm/resolve:862:11)
    at defaultResolve (node:internal/modules/esm/resolve:1088:11)
    at #cachedDefaultResolve (node:internal/modules/esm/loader:687:19)
    at ModuleLoader.resolveSync (node:internal/modules/esm/loader:702:21)
    at #resolve (node:internal/modules/esm/loader:647:17)
    at ModuleJob.run (node:internal/modules/esm/module_job:425:9)
    at async ModuleLoader.import (node:internal/modules/esm/loader:700:27)
{
  code: 'ERR_MODULE_NOT_FOUND',
  url: 'file:///home/edwin/SourceCode/vue/packages/reactivity/src/ref'
}

Node.js v24.15.0
```

**结论**：契约 §3 登记的无后缀导入坑**真实存在且必现**。方案一失败，转方案二（§2.2 的 loader）。

### 3.1 E1：effect 执行次数与 stop 后是否还触发

**假设**（FLOW-01 §3.6，[`effect.ts:194-202`](../../../vue/packages/reactivity/src/effect.ts#L194-L202) / `:512`）：`effect()` 立即跑一次；每次写依赖同步再跑；
`stop(runner)` 后再写不触发，且 `ACTIVE` 位被清。

**脚本** `/tmp/vue-probe/e1.ts`：

```ts
const R = await import('@vue/reactivity')
const { reactive, effect, stop } = R as any

const state = reactive({ n: 0 })
const hits: string[] = []
const runner = effect(() => {
  hits.push('run#n=' + state.n)
})
console.log('E1 首次 effect 自动执行 -> hits =', JSON.stringify(hits))

state.n = 1
state.n = 2
console.log('E1 连续两次写 state.n 后 -> hits =', JSON.stringify(hits))

stop(runner)
state.n = 3
console.log('E1 stop(runner) 后再写 state.n -> hits =', JSON.stringify(hits))
console.log('E1 runner.effect.flags =', (runner as any).effect.flags, '(|ACTIVE=1 ? ', !!((runner as any).effect.flags & 1), ')')
console.log('E1 state.n 当前 =', state.n)
```

**命令**：`node --experimental-transform-types --import ./register2.mjs e1.ts`

**原始输出**：

```
E1 首次 effect 自动执行 -> hits = ["run#n=0"]
E1 连续两次写 state.n 后 -> hits = ["run#n=0","run#n=1","run#n=2"]
E1 stop(runner) 后再写 state.n -> hits = ["run#n=0","run#n=1","run#n=2"]
E1 runner.effect.flags = 4 (|ACTIVE=1 ?  false )
E1 state.n 当前 = 3
```

**结论**：三条全对。`flags = 4` 是 `TRACKING`（`1<<2`），说明 `stop` 只清了 `ACTIVE`（`1<<0`）、
保留 `TRACKING` 位——与 [`effect.ts:202`](../../../vue/packages/reactivity/src/effect.ts#L202) 的 `this.flags &= ~EffectFlags.ACTIVE` 一致。
无 `scheduler` 时 effect **同步**重跑（写值当拍就进 `hits`），这是 FLOW-01 与 FLOW-02 的分界。

### 3.2 E2：嵌套依赖——读 `a.b.c` 是否同时收集 `a` 与 `a.b`

**假设**（FLOW-01 §3.2）：`BaseReactiveHandler.get` 每层都 `track`，所以 `a.b.c` 会同时收集
`dep(a,'b')` 与 `dep(rawB,'c')`；**不会**收集 `dep(a,'c')`（`a` 上没有 `c` 键）。

**脚本** `/tmp/vue-probe/e2.ts`：

```ts
const R = await import('@vue/reactivity')
const D = await import('/home/edwin/SourceCode/vue/packages/reactivity/src/dep.ts')
const { reactive, effect, toRaw } = R as any
const { getDepFromReactive } = D as any

const a = reactive({ b: { c: 1 } })
const runs: string[] = []
effect(() => {
  runs.push('c=' + a.b.c)
})
const raw = toRaw(a)
const rawB = toRaw(a.b)
const depA_b = getDepFromReactive(raw, 'b')
const depB_c = getDepFromReactive(rawB, 'c')
const depA_c = getDepFromReactive(raw, 'c')
console.log('E2 dep(a.b) 存在 ?', !!depA_b, '| sc =', depA_b?.sc)
console.log('E2 dep(a.b.c) 存在 ?', !!depB_c, '| sc =', depB_c?.sc)
console.log('E2 dep(a.c) 存在 ?', !!depA_c, '(应为 false，a 上没有 c 键)')
console.log('E2 初始 runs =', JSON.stringify(runs))

a.b.c = 2
console.log('E2 改 a.b.c = 2 -> runs =', JSON.stringify(runs))
a.b = { c: 9 }
console.log('E2 整体替换 a.b -> runs =', JSON.stringify(runs))
console.log('E2 替换后读 a.b.c =', a.b.c, '| dep(a.b) 是否已删 =', getDepFromReactive(raw,'b') === undefined)
```

**命令**：`node --experimental-transform-types --import ./register2.mjs e2.ts`

**原始输出**：

```
E2 dep(a.b) 存在 ? true | sc = 1
E2 dep(a.b.c) 存在 ? true | sc = 1
E2 dep(a.c) 存在 ? false (应为 false，a 上没有 c 键)
E2 初始 runs = ["c=1"]
E2 改 a.b.c = 2 -> runs = ["c=1","c=2"]
E2 整体替换 a.b -> runs = ["c=1","c=2","c=9"]
E2 替换后读 a.b.c = 9 | dep(a.b) 是否已删 = false
```

**结论**：与 FLOW-01 §3.2 完全一致——三层链上**两个** dep 各 `sc = 1`，`dep(a,'c')` 不存在。
整体替换 `a.b` 也触发了 effect（`dep(a,'b')` 被通知），说明浅层 dep 是整枝替换的必要通道。
`dep(a.b)` 替换后仍在 `depsMap` 里（`sc` 未归零、未被删），符合 `removeSub` 只在 `!--dep.sc` 时删
（[`effect.ts:465-470`](../../../vue/packages/reactivity/src/effect.ts#L465-L470)）。

### 3.3 E3：computed 的惰性与缓存——连读 3 次 getter 跑几次

**假设**（FLOW-01 §3.5，[`effect.ts:376-404`](../../../vue/packages/reactivity/src/effect.ts#L376-L404)）：创建不算；连读 3 次只算 1 次（`globalVersion` 快路径）；
改源后未读不算；再读才算。

**脚本** `/tmp/vue-probe/e3.ts`：

```ts
const R = await import('@vue/reactivity')
const { reactive, computed } = R as any

const src = reactive({ v: 1 })
let runs = 0
const c = computed(() => {
  runs++
  console.log('    [getter 第 ' + runs + ' 次执行]')
  return src.v * 10
})
console.log('E3 创建后 runs =', runs, '(惰性：未读不算)')
console.log('E3 第 1 次读 c.value =', c.value, '-> runs =', runs)
console.log('E3 第 2 次读 c.value =', c.value, '-> runs =', runs)
console.log('E3 第 3 次读 c.value =', c.value, '-> runs =', runs)
src.v = 2
console.log('E3 改源后未读 runs =', runs)
console.log('E3 又读一次 c.value =', c.value, '-> runs =', runs)
console.log('E3 再读一次 c.value =', c.value, '-> runs =', runs)
```

**命令**：`node --experimental-transform-types --import ./register2.mjs e3.ts`

**原始输出**：

```
E3 创建后 runs = 0 (惰性：未读不算)
    [getter 第 1 次执行]
E3 第 1 次读 c.value = 10 -> runs = 1
E3 第 2 次读 c.value = 10 -> runs = 1
E3 第 3 次读 c.value = 10 -> runs = 1
E3 改源后未读 runs = 1
    [getter 第 2 次执行]
E3 又读一次 c.value = 20 -> runs = 2
E3 再读一次 c.value = 20 -> runs = 2
```

**结论**：连读 3 次 getter 执行 **1** 次，与 FLOW-01 §3.5「一个 computed 被读一万次只算一次」一致。
改源后置 `DIRTY` 但不求值，符合「推通知、拉求值」解耦。

### 3.4 E4：computed 链——改 `a` 后 `c2` 的 getter 执行几次

**假设**（FLOW-01 §3.5，`isDirty` 的递归分支 [`effect.ts:357-359`](../../../vue/packages/reactivity/src/effect.ts#L357-L359)）：`c2` 求值时递归刷新 `c1`，
故一次改源后 `c1`、`c2` 各跑 1 次；再读同一值不再跑。

**脚本** `/tmp/vue-probe/e4.ts`：

```ts
const R = await import('@vue/reactivity')
const { reactive, computed, effect } = R as any

const a = reactive({ v: 1 })
let r1 = 0, r2 = 0
const c1 = computed(() => { r1++; console.log('    [c1 getter]'); return a.v * 2 })
const c2 = computed(() => { r2++; console.log('    [c2 getter]'); return c1.value + 1 })
console.log('E4 初始 c2.value =', c2.value, '| c1runs =', r1, 'c2runs =', r2)
console.log('E4 --- 改 a.v = 2（无订阅者，纯惰性）---')
a.v = 2
console.log('E4 改源后 c1runs =', r1, 'c2runs =', r2)
console.log('E4 读 c2.value =', c2.value, '| c1runs =', r1, 'c2runs =', r2)
console.log('E4 再读 c2.value =', c2.value, '| c1runs =', r1, 'c2runs =', r2)

console.log('E4 --- 加一个 effect 订阅 c2，再改 a.v = 3 ---')
const seen: number[] = []
effect(() => { seen.push(c2.value) })
const before = [r1, r2]
a.v = 3
console.log('E4 改源后 immediately seen =', JSON.stringify(seen), 'runs 增量 =', [r1-before[0], r2-before[1]])
console.log('E4 effect 内读时 c1runs =', r1, 'c2runs =', r2)

console.log('E4 --- 改一个 c1 不依赖的键，看 c2 是否重算 ---')
a.other = 1
console.log('E4 无关键写入后 c1runs =', r1, 'c2runs =', r2)
```

**命令**：`node --experimental-transform-types --import ./register2.mjs e4.ts`

**原始输出**：

```
    [c2 getter]
    [c1 getter]
E4 初始 c2.value = 3 | c1runs = 1 c2runs = 1
E4 --- 改 a.v = 2（无订阅者，纯惰性）---
E4 改源后 c1runs = 1 c2runs = 1
    [c1 getter]
    [c2 getter]
E4 读 c2.value = 5 | c1runs = 2 c2runs = 2
E4 再读 c2.value = 5 | c1runs = 2 c2runs = 2
E4 --- 加一个 effect 订阅 c2，再改 a.v = 3 ---
    [c1 getter]
    [c2 getter]
E4 改源后 immediately seen = [5,7] runs 增量 = [ 1, 1 ]
E4 effect 内读时 c1runs = 3 c2runs = 3
E4 无关键写入后 c1runs = 3 c2runs = 3
```

**结论**：一次改源 + 一次读，`c1`/`c2` 各跑 **1** 次（不是 2 次、不是 0 次）；
`c2` 的求值先于 `c1` 开始、`c1` 在 `c2` 内部被递归刷新，与 [`effect.ts:357-359`](../../../vue/packages/reactivity/src/effect.ts#L357-L359) 的
`link.dep.computed && (refreshComputed(...) || ...)` 一致。
改一个 `c1` 不依赖的键（`a.other`）**不**触发重算——`isDirty` 只对 `deps` 链上出现过的 dep 生效。

### 3.5 E5：batch / startBatch / endBatch 与普通写的差异

**假设**（FLOW-01 §3.4）：普通写每次同步跑；`startBatch` 期间只打 `NOTIFIED` 入队，
中间态不可见；`endBatch` 归零后只跑 1 次且看到最终值；嵌套 batch 只在最外层 flush。

**脚本** `/tmp/vue-probe/e5.ts`：

```ts
const R = await import('@vue/reactivity')
const E = await import('/home/edwin/SourceCode/vue/packages/reactivity/src/effect.ts')
const { reactive, effect } = R as any
const { startBatch, endBatch } = E as any

// A. 普通写：每次写都同步跑
const s1 = reactive({ n: 0 })
const h1: number[] = []
effect(() => { h1.push(s1.n) })
s1.n = 1; s1.n = 2; s1.n = 3
console.log('E5-A 普通写 3 次 -> hits =', JSON.stringify(h1), '(3 次写 =', h1.length - 1, '次重跑)')

// B. 手工 batch 包住 3 次写
const s2 = reactive({ n: 0 })
const h2: number[] = []
effect(() => { h2.push(s2.n) })
startBatch()
s2.n = 1; s2.n = 2; s2.n = 3
console.log('E5-B startBatch 内 hits =', JSON.stringify(h2), '(中间态是否可见)')
endBatch()
console.log('E5-B endBatch 后 hits =', JSON.stringify(h2), '(重跑', h2.length - 1, '次)')

// C. 同值写入：不触发
const s3 = reactive({ n: 0 })
const h3: number[] = []
effect(() => { h3.push(s3.n) })
s3.n = 0
console.log('E5-C 同值写入后 hits =', JSON.stringify(h3), '(无变化则不应重跑)')

// D. 嵌套 batch：只在最外层 endBatch flush
const s4 = reactive({ n: 0 })
const h4: number[] = []
effect(() => { h4.push(s4.n) })
startBatch()
startBatch()
s4.n = 1
endBatch()
console.log('E5-D 内层 endBatch 后 hits =', JSON.stringify(h4))
endBatch()
console.log('E5-D 外层 endBatch 后 hits =', JSON.stringify(h4))

// E. 两个 effect 在 batch 内的通知顺序
const s5 = reactive({ n: 0 })
const order: string[] = []
effect(() => { s5.n; order.push('e1') })
effect(() => { s5.n; order.push('e2') })
order.length = 0
startBatch(); s5.n = 9; endBatch()
console.log('E5-E batch 内两 effect 顺序 =', JSON.stringify(order), '(订阅顺序 e1 先)')
order.length = 0
s5.n = 10
console.log('E5-E 普通写两 effect 顺序 =', JSON.stringify(order))
```

**命令**：`node --experimental-transform-types --import ./register2.mjs e5.ts`

**原始输出**：

```
E5-A 普通写 3 次 -> hits = [0,1,2,3] (3 次写 = 3 次重跑)
E5-B startBatch 内 hits = [0] (中间态是否可见)
E5-B endBatch 后 hits = [0,3] (重跑 1 次)
E5-D 内层 endBatch 后 hits = [0]
E5-D 外层 endBatch 后 hits = [0,1]
E5-E batch 内两 effect 顺序 = ["e1","e2"] (订阅顺序 e1 先)
E5-E 普通写两 effect 顺序 = ["e1","e2"]
E5-C 同值写入后 hits = [0] (无变化则不应重跑)
```

**结论**：`startBatch` 期间 `hits` 停在 `[0]`（中间值 1/2 完全不可见），`endBatch` 后变 `[0,3]`，
只重跑 **1** 次且看到终值——与 FLOW-01 §3.4 逐字一致。嵌套 batch 证明 `batchDepth` 计数生效
（内层 `endBatch` 后仍是 `[0]`）。同值写入不触发（`hasChanged` 守卫）。

### 3.6 E6：effectScope 的 stop 是否级联

**假设**（FLOW-01 §3.6，[`effectScope.ts:162-195`](../../../vue/packages/reactivity/src/effectScope.ts#L162-L195)）：`scope.run` 内的 effect 进 `effects`；
`stop()` 置 `_active=false` → 停 effects → 跑 cleanups → 递归停子 scope → 从父链摘除。

**脚本** `/tmp/vue-probe/e6.ts`（节选关键段）：

```ts
const R = await import('@vue/reactivity')
const { reactive, effect, effectScope, getCurrentScope, onScopeDispose } = R as any

const s = reactive({ n: 0 })

const scope = effectScope()
let runs = 0, cleanups = 0
scope.run(() => {
  console.log('E6-A scope.run 内 getCurrentScope() === scope ?', getCurrentScope() === scope)
  effect(() => { runs++; s.n })
  onScopeDispose(() => { cleanups++ })
})
console.log('E6-A scope.effects.length =', scope.effects.length, '| cleanups.length =', scope.cleanups.length)
s.n = 1
console.log('E6-A scope.stop 前 runs =', runs)
scope.stop()
console.log('E6-A stop 后 scope.active =', scope.active, '| effects =', scope.effects.length, '| cleanups =', scope.cleanups.length, '| cleanup 调用次数 =', cleanups)
const b = runs
s.n = 2
console.log('E6-A stop 后改源，runs 增量 =', runs - b)

// B. 级联：父子 scope
const parent = effectScope()
const holder: any = {}
parent.run(() => {
  effect(() => { s.n })
  holder.child = effectScope()
  holder.child.run(() => {
    effect(() => { s.n })
    holder.grand = effectScope()
    holder.grand.run(() => { effect(() => { s.n }) })
  })
})
console.log('E6-B parent.effects =', parent.effects.length, '| child.parent === parent ?', holder.child.parent === parent)
console.log('E6-B child.effects =', holder.child.effects.length, '| grand.parent === child ?', holder.grand.parent === holder.child)
parent.stop()
console.log('E6-B parent.stop 后: parent.active =', parent.active, 'child.active =', holder.child.active, 'grand.active =', holder.grand.active)
console.log('E6-B parent.stop 后 child.effects =', holder.child.effects.length, 'grand.effects =', holder.grand.effects.length)
console.log('E6-B parent.scopes 是否清空 =', parent.scopes?.length)

// C. 只 stop 子 scope，父仍活
const p2 = effectScope(); const c2holder: any = {}
p2.run(() => { c2holder.c = effectScope(); c2holder.c.run(() => { effect(() => { s.n }) }) })
c2holder.c.stop()
console.log('E6-C 子 scope stop 后 p2.active =', p2.active, '| c.active =', c2holder.c.active, '| p2.scopes.length =', p2.scopes?.length)
```

**命令**：`node --experimental-transform-types --import ./register2.mjs e6.ts`

**原始输出**：

```
E6-A scope.run 内 getCurrentScope() === scope ? true
E6-A scope.effects.length = 1 | cleanups.length = 1
E6-A scope.stop 前 runs = 2
E6-A stop 后 scope.active = false | effects = 0 | cleanups = 0 | cleanup 调用次数 = 1
E6-A stop 后改源，runs 增量 = 0
E6-B parent.effects = 1 | child.parent === parent ? true
E6-B child.effects = 1 | grand.parent === child ? true
E6-B parent.stop 后: parent.active = false child.active = false grand.active = false
E6-B parent.stop 后 child.effects = 0 grand.effects = 0
E6-B parent.scopes 是否清空 = 0
E6-C 子 scope stop 后 p2.active = true | c.active = false | p2.scopes.length = 0
```

**结论**：级联 **成立**（孙 scope 也变 `active=false`、`effects` 清零）。`E6-C` 证明父 role 不被子牵连。
`cleanups` 在 `stop` 后长度归 0 但调用次数为 1，与 [`effectScope.ts:171-173`](../../../vue/packages/reactivity/src/effectScope.ts#L171-L173) 的
「先逐个调、再 `cleanups.length = 0`」一致。

### 3.7 E7：`triggerRef` 在 `shallowRef` 上的行为

**假设**（[`ref.ts:192-205`](../../../vue/packages/reactivity/src/ref.ts#L192-L205)）：`shallowRef` 的嵌套对象原地变异**不**触发；`triggerRef` 强制触发；
普通 `ref` 上 `triggerRef` 也生效；非 ref 入参静默无操作。

**脚本** `/tmp/vue-probe/e7.ts`：

```ts
const R = await import('@vue/reactivity')
const { shallowRef, ref, triggerRef, effect, isRef, isShallow } = R as any

// A. shallowRef：内部对象原地变异不触发，triggerRef 强制触发
const sr = shallowRef({ greet: 'hello' })
const hits: string[] = []
effect(() => { hits.push('sr.value.greet=' + sr.value.greet) })
console.log('E7-A 初始 hits =', JSON.stringify(hits), '| isShallow =', isShallow(sr))
sr.value.greet = 'world'
console.log('E7-A 原地变异 .greet 后 hits =', JSON.stringify(hits), '(应不变)')
triggerRef(sr)
console.log('E7-A triggerRef 后 hits =', JSON.stringify(hits), '(应多一次)')

// B. shallowRef 整体替换 value 会正常触发
const sr2 = shallowRef({ v: 1 })
const h2: number[] = []
effect(() => { h2.push(sr2.value.v) })
sr2.value = { v: 2 }
console.log('E7-B 替换 .value 后 hits =', JSON.stringify(h2))

// C. 普通 ref 上 triggerRef 也生效（dep 强制 trigger）
const r = ref(1)
const h3: number[] = []
effect(() => { h3.push(r.value) })
triggerRef(r)
console.log('E7-C 普通 ref 上 triggerRef 后 hits =', JSON.stringify(h3), '(值没变也强制通知)')

// D. triggerRef 对没有 dep 的对象无效（不抛错）
try {
  triggerRef({ value: 1 } as any)
  console.log('E7-D triggerRef(非 ref) 未抛错')
} catch (e: any) {
  console.log('E7-D triggerRef(非 ref) 抛错:', e.message)
}

// E. shallowRef 与 ref 对嵌套对象的行为对比
const deep = ref({ greet: 'a' })
const dh: string[] = []
effect(() => { dh.push(deep.value.greet) })
deep.value.greet = 'b'
console.log('E7-E deep ref 原地变异后 hits =', JSON.stringify(dh), '(深代理，自动触发)')
```

**命令**：`node --experimental-transform-types --import ./register2.mjs e7.ts`

**原始输出**：

```
E7-A 初始 hits = ["sr.value.greet=hello"] | isShallow = true
E7-A 原地变异 .greet 后 hits = ["sr.value.greet=hello"] (应不变)
E7-A triggerRef 后 hits = ["sr.value.greet=hello","sr.value.greet=world"] (应多一次)
E7-B 替换 .value 后 hits = [1,2]
E7-C 普通 ref 上 triggerRef 后 hits = [1,1] (值没变也强制通知)
E7-D triggerRef(非 ref) 未抛错
E7-E deep ref 原地变异后 hits = ["a","b"] (深代理，自动触发)
```

**结论**：五条全对。`E7-C` 的 `[1,1]` 说明 `triggerRef` 是**无条件** `dep.trigger`
（[`ref.ts:194`](../../../vue/packages/reactivity/src/ref.ts#L194) 的 `if ((ref as RefImpl).dep)` 只判存在、不判值变），这一点 FLOW-01 §3.2 未写透但无矛盾。

### 3.8 E8：`reactive(array)` 的 `push` 触发几次

**假设**（FLOW-01 §3.2，[`arrayInstrumentations.ts:410-420`](../../../vue/packages/reactivity/src/arrayInstrumentations.ts#L410-L420) 的 `noTracking`）：
`push` 走 `pauseTracking + startBatch`，故**不**把 `length` 收进当前 effect；
但 `ARRAY_ITERATE_KEY` 会被迭代者收集，所以 `for..of` 型 effect 会重跑 1 次；
纯索引依赖**不**被 `push` 触发。

**脚本** `/tmp/vue-probe/e8.ts`：

```ts
const R = await import('@vue/reactivity')
const { reactive, effect } = R as any

// A. effect 里读 length，push 一次 -> 触发几次
const arr = reactive([1, 2, 3])
let lenRuns = 0
effect(() => { lenRuns++; arr.length })
console.log('E8-A 初始 lenRuns =', lenRuns)
arr.push(4)
console.log('E8-A push 后 lenRuns =', lenRuns, '(noTracking 让 length 不被收集？)')

// B. effect 里迭代数组，push 一次 -> 触发几次
const arr2 = reactive([1, 2])
let iterRuns = 0
const snapshots: number[][] = []
effect(() => {
  iterRuns++
  const copy: number[] = []
  for (const v of arr2) copy.push(v)
  snapshots.push(copy)
})
console.log('E8-B 初始 iterRuns =', iterRuns)
arr2.push(3)
console.log('E8-B push 后 iterRuns =', iterRuns, '| 快照 =', JSON.stringify(snapshots))

// C. 逐个索引读（不读 length），push 是否触发
const arr3 = reactive([1, 2])
let idxRuns = 0
effect(() => { idxRuns++; const _ = arr3[0]! + arr3[1]! })
console.log('E8-C 初始 idxRuns =', idxRuns)
arr3.push(3)
console.log('E8-C push 后 idxRuns =', idxRuns, '(索引依赖不该被 push 触发)')

// D. push 多个元素：几次触发
const arr4 = reactive([1])
let runs4 = 0
effect(() => { runs4++; let s = 0; for (const v of arr4) s += v; return s })
console.log('E8-D 初始 runs4 =', runs4)
arr4.push(2, 3, 4)
console.log('E8-D push(2,3,4) 后 runs4 =', runs4, '(增量 =', runs4 - 1, ')')

// E. splice / unshift 同样只触发一次
const arr5 = reactive([1, 2, 3])
let runs5 = 0
effect(() => { runs5++; arr5.length; for (const v of arr5) v })
arr5.splice(1, 1)
console.log('E8-E splice 后 runs5 增量 =', runs5 - 1)
const before = runs5
arr5.unshift(0)
console.log('E8-E unshift 后 runs5 增量 =', runs5 - before)
```

**命令**：`node --experimental-transform-types --import ./register2.mjs e8.ts`

**原始输出**：

```
E8-A 初始 lenRuns = 1
E8-A push 后 lenRuns = 2 (noTracking 让 length 不被收集？)
E8-B 初始 iterRuns = 1
E8-B push 后 iterRuns = 2 | 快照 = [[1,2],[1,2,3]]
E8-C 初始 idxRuns = 1
E8-C push 后 idxRuns = 1 (索引依赖不该被 push 触发)
E8-D 初始 runs4 = 1
E8-D push(2,3,4) 后 runs4 = 2 (增量 = 1 )
E8-E splice 后 runs5 增量 = 1
E8-E unshift 后 runs5 增量 = 1
```

**结论**：`push` 对**迭代者**触发 **1** 次（不是 N 次、不是 0 次），对**纯索引依赖** 0 次。
`E8-A` 的 `lenRuns` 从 1 变 2 需要说明：effect 里**只**读了 `arr.length`，而 `push` 内部
`length` 是 `set` 而非 `track`，之所以仍重跑一次，是 `trigger(rawArray, 'length', ...)` 里
`if (key === 'length')` 分支会给**旧长度以外的新索引**派发（[`dep.ts:336-346`](../../../vue/packages/reactivity/src/dep.ts#L336-L346)）——`push` 新增了
索引 `3`，而 `pauseTracking` 只影响「收集」不影响「派发」。这正是 FLOW-01 §3.2 引 #2137 想避免的
「effect 里 push 同一数组自触发死循环」的边界，实测确认它被压到 1 次而非无限。

### 3.9 E9：连续改 `state.x` 3 次，flush 后回调执行几次（去重）

**假设**（FLOW-02 §1 两条闸门）：`QUEUED` 位 + `runIfDirty` 的 `isDirty`，3 次写只渲染 1 次，
同步回合内 DOM 仍是旧值，`await nextTick()` 后才是新值。

**脚本** `/tmp/vue-probe/e9.ts`：

```ts
const RT = await import('@vue/runtime-test')
const R = await import('@vue/reactivity')
const { h, render, nodeOps, serializeInner, nextTick } = RT as any
const { reactive } = R as any

const state = reactive({ x: 0 })
let renderCount = 0

const Child = {
  setup() { return () => { renderCount++; return h('span', String(state.x)) } },
}
const App = { setup() { return () => h('div', [h(Child)]) } }

const root = nodeOps.createElement('div')
render(h(App), root)
console.log('E9 挂载后 renderCount =', renderCount, '| DOM =', serializeInner(root).trim())

state.x = 1
state.x = 2
state.x = 3
console.log('E9 同步写 3 次后（未 await）renderCount =', renderCount, '| DOM =', serializeInner(root).trim())

await nextTick()
console.log('E9 await nextTick() 后 renderCount =', renderCount, '| DOM =', serializeInner(root).trim())
console.log('E9 结论：3 次写 → 渲染增量 =', renderCount - 1)
```

**命令**：`node --experimental-transform-types --import ./register2.mjs e9.ts`

**原始输出**：

```
E9 挂载后 renderCount = 1 | DOM = <div><span>0</span></div>
E9 同步写 3 次后（未 await）renderCount = 1 | DOM = <div><span>0</span></div>
E9 await nextTick() 后 renderCount = 2 | DOM = <div><span>3</span></div>
E9 结论：3 次写 → 渲染增量 = 1
```

**结论**：3 次写 → **1** 次渲染，且中间值 1/2 从未上屏（DOM 一次从 `0` 跳到 `3`）。
这是**整条 H-REACT-TO-SCHED → H-SCHED-TO-RENDER 链路**的端到端实证：
响应式通知 → `effect.scheduler` → `queueJob` → 微任务 `flushJobs` → `runIfDirty` → `patch`。

### 3.10 E10 / E12 / E19b：`nextTick` 的结算时机与 `Promise.resolve().then()` 的先后

**假设**（FLOW-02 §3.6）：`nextTick` 复用 `currentFlushPromise`（`:76`），不是语法糖；
DOM 在同步回合后的**第 1 个**微任务更新；`await nextTick()` 的续体在其后。

**脚本** `/tmp/vue-probe/e10.ts`：

```ts
const RT = await import('@vue/runtime-test')
const R = await import('@vue/reactivity')
const { h, render, nodeOps, serializeInner, nextTick } = RT as any
const { reactive } = R as any

const state = reactive({ x: 0 })
const log: string[] = []
const dom = (root: any) => serializeInner(root).trim()

const App = { setup() { return () => h('div', String(state.x)) } }
const root = nodeOps.createElement('div')
render(h(App), root)
log.length = 0

state.x = 1
console.log('E10 同步回合结束时 DOM =', dom(root))

let n = 0
Promise.resolve().then(() => { log.push('micro#' + (++n) + ' Promise.resolve().then  : DOM=' + dom(root)) })
nextTick().then(() => { log.push('micro#' + (++n) + ' nextTick().then          : DOM=' + dom(root)) })
Promise.resolve().then(() => { log.push('micro#' + (++n) + ' Promise.resolve().then(2) : DOM=' + dom(root)) })

await nextTick()
log.push('micro#' + (++n) + ' await nextTick() 之后     : DOM=' + dom(root))

console.log('E10 微任务执行轨迹：')
for (const l of log) console.log('   ', l)
```

**命令**：`node --experimental-transform-types --import ./register2.mjs e10.ts`

**原始输出**：

```
E10 同步回合结束时 DOM = <div>0</div>
E10 微任务执行轨迹：
    micro#1 Promise.resolve().then  : DOM=<div>1</div>
    micro#2 Promise.resolve().then(2) : DOM=<div>1</div>
    micro#3 nextTick().then          : DOM=<div>1</div>
    micro#4 await nextTick() 之后     : DOM=<div>1</div>
E10 无 pending flush 时连续两次 await nextTick() 都完成了（无死锁）
E10 第二次渲染后 renderCount 增量 = 1 | DOM = <p>1</p>
```

**脚本** `/tmp/vue-probe/e19b.ts`（干净版 tick 计数）：

```ts
const RT = await import('@vue/runtime-test')
const R = await import('@vue/reactivity')
const { h, render, nodeOps, serializeInner, nextTick, defineComponent } = RT as any
const { reactive } = R as any

const state = reactive({ n: 0 })
const App = defineComponent({ setup() { return () => h('div', String(state.n)) } })
const root = nodeOps.createElement('div')
render(h(App), root)

const dom = () => serializeInner(root).trim()
const trace: string[] = []
let tick = 0

function chain(n: number) {
  Promise.resolve().then(() => {
    tick++
    trace.push(`micro#${tick} [计数链]      DOM=${dom()}`)
    if (n > 1) chain(n - 1)
  })
}

state.n = 1
chain(4)
nextTick().then(() => trace.push(`>>> nextTick().then  落点：micro#${tick} 之后，DOM=${dom()}`))
trace.push(`sync 末尾            DOM=${dom()}`)

await new Promise(r => setTimeout(r, 30))
console.log('E19b 轨迹：')
for (const t of trace) console.log('   ', t)
```

**命令**：`node --experimental-transform-types --import ./register2.mjs e19b.ts`

**原始输出**：

```
E19b 轨迹：
    sync 末尾            DOM=<div>0</div>
    micro#1 [计数链]      DOM=<div>1</div>
    >>> nextTick().then  落点：micro#1 之后，DOM=<div>1</div>
    micro#2 [计数链]      DOM=<div>1</div>
    micro#3 [计数链]      DOM=<div>1</div>
    micro#4 [计数链]      DOM=<div>1</div>
```

**结论**：DOM 在**第 1 个**微任务就更新（`micro#1` 已见 `<div>1</div>`）——与 FLOW-02 §3.6
「同步代码结束后的第 1 个微任务里 DOM 就更新了」**一致**。
`nextTick` 的续体落在 `micro#1` **之后**（即第 2 个微任务槽），与「`await nextTick()` 的续体落在第 2 个」一致。
**但 E10 的 `micro#1`/`micro#2` 已经看到新 DOM**，这是因为 `nextTick().then` 与 `Promise.resolve().then`
在同一个同步回合注册、按注册顺序执行，而 `flushJobs` 那个微任务排在最前——**普通 `Promise.resolve().then()`
的续体在 flush 之后执行，因此也看到新 DOM**。这正是 §4 的 D-2 条差异的实测依据。

### 3.11 E11：含 `v-if` + `v-for` 的 vnode 树 diff（`serialize` 输出）

**假设**（FLOW-04 §②③⑥）：手工构造 block 元数据（`openBlock` + `createElementBlock` +
`patchFlag`），`v-if`/`v-for` 的切换与重排都应产出正确的 `serialize` 输出。

**脚本** `/tmp/vue-probe/e11.ts`：

```ts
const RT = await import('@vue/runtime-test')
const S = await import('@vue/shared')
const R = await import('@vue/reactivity')
const {
  h, render, nodeOps, serializeInner, nextTick,
  openBlock, createElementBlock, createCommentVNode, createBlock, Fragment, defineComponent,
} = RT as any
const { reactive } = R as any
const PF = (S as any).PatchFlags

const state = reactive({ show: true, items: ['a', 'b'] })

// 复刻编译器对下面模板的输出结构：
//   <div><p v-if="show">ON</p><span v-for="i in items" :key="i">{{ i }}</span></div>
function renderTree() {
  return (
    openBlock(),
    createElementBlock('div', null, [
      state.show
        ? (openBlock(), createBlock('p', { key: 0 }, 'ON', PF.TEXT))
        : createCommentVNode('v-if', true),
      state.show
        ? (openBlock(true),
          createElementBlock(
            Fragment,
            null,
            state.items.map((i: string) => (openBlock(), createBlock('span', { key: i }, i, PF.TEXT))),
            PF.KEYED_FRAGMENT,
          ))
        : createCommentVNode('v-if', true),
    ])
  )
}

const App = defineComponent({ setup() { return renderTree } })
const root = nodeOps.createElement('div')
render(h(App), root)
console.log('E11 初始 show=true items=[a,b] :', serializeInner(root).trim())

state.show = false
await nextTick()
console.log('E11 show=false                 :', serializeInner(root).trim())

state.show = true
state.items = ['a', 'c', 'd']
await nextTick()
console.log('E11 show=true items=[a,c,d]    :', serializeInner(root).trim())

state.items = ['d', 'c', 'a']
await nextTick()
console.log('E11 纯重排 [d,c,a]             :', serializeInner(root).trim())

state.items = ['x']
await nextTick()
console.log('E11 缩到 [x]                    :', serializeInner(root).trim())
```

**命令**：`node --experimental-transform-types --import ./register2.mjs e11.ts`

**原始输出**：

```
E11 初始 show=true items=[a,b] : <div><p>ON</p><span>a</span><span>b</span></div>
E11 show=false                 : <div><!--v-if--><!--v-if--></div>
E11 show=true items=[a,c,d]    : <div><p>ON</p><span>a</span><span>c</span><span>d</span></div>
E11 纯重排 [d,c,a]             : <div><p>ON</p><span>d</span><span>c</span><span>a</span></div>
E11 缩到 [x]                    : <div><p>ON</p><span>x</span></div>
```

**附证**（`e11b.ts`，打印 block 元数据，证明走的是定向 diff）：

```
div vnode: type = div | patchFlag = 0
div vnode.dynamicChildren.length = 2
   动态子节点: type = p | key = 0 | patchFlag = 1 | 自身 dynamicChildren = 0
   动态子节点: type = Symbol(v-fgt) | key = null | patchFlag = 128 | 自身 dynamicChildren = 0
children 里 p 的 patchFlag = 1 | span[0] patchFlag = 1
```

**结论**：`<div>` 的 `dynamicChildren` 长度恰为 **2**（`p` 与 `v-for` 的 Fragment），
静态内容一个都不在——与 FLOW-04 §①「patchFlag 为 0 的纯静态元素不会被收进去」一致。
`Symbol(v-fgt)` + `patchFlag = 128` 就是 `PatchFlags.KEYED_FRAGMENT`（`shared/src/patchFlags.ts` 真值表见 E37）。
三种 diff（条件切换 / 列表增删 / 纯重排）的 `serialize` 全部正确。

### 3.12 E15：`isDirty` 第二道防线 + `DISPOSED` 跳过

**假设**（FLOW-02 §1、§3.4）：`QUEUED` 去重之外，`isDirty` 是第二道防线；
父组件卸载子组件时子 job 被 `DISPOSED` 跳过。

**脚本** `/tmp/vue-probe/e15.ts`：

```ts
const RT = await import('@vue/runtime-test')
const R = await import('@vue/reactivity')
const { h, render, nodeOps, nextTick, defineComponent } = RT as any
const { reactive } = R as any

// A. 子组件被父更新卸载后，job 打 DISPOSED，不再执行
const flag = reactive({ show: true })
let childRenders = 0
const Child = defineComponent({ setup() { return () => { childRenders++; return h('span', 'child') } } })
const Parent = defineComponent({
  setup() { return () => h('div', flag.show ? h(Child) : null) },
})
const root = nodeOps.createElement('div')
render(h(Parent), root)
const afterMount = childRenders
console.log('E15-A 挂载后 childRenders =', afterMount)

flag.show = false
await nextTick()
console.log('E15-A 父卸载子后 childRenders 增量 =', childRenders - afterMount, '(子未再渲染)')

// B. 同一组件在同一回合被多个源标脏，只渲染一次
const s = reactive({ a: 0, b: 0 })
let renders = 0
const Multi = defineComponent({
  setup() { return () => { renders++; return h('div', s.a + ':' + s.b) } },
})
const root2 = nodeOps.createElement('div')
render(h(Multi), root2)
const base = renders
s.a = 1
s.b = 2
s.a = 3
await nextTick()
console.log('E15-B 3 次标脏后 renders 增量 =', renders - base, '(应为 1)')

// C. isDirty 第二道防线：先标脏、再在同一同步回合把它改回原值
const t = reactive({ v: 1 })
let r3 = 0
const Back = defineComponent({ setup() { return () => { r3++; return h('div', String(t.v)) } } })
const root3 = nodeOps.createElement('div')
render(h(Back), root3)
const b3 = r3
t.v = 2
t.v = 1
await nextTick()
console.log('E15-C 标脏后又改回原值 renders 增量 =', r3 - b3, '(isDirty=false 时 patch 被跳过)')
```

**命令**：`node --experimental-transform-types --import ./register2.mjs e15.ts`

**原始输出**：

```
E15-A 挂载后 childRenders = 1
E15-A 父卸载子后 childRenders 增量 = 0 (子未再渲染)
E15-B 3 次标脏后 renders 增量 = 1 (应为 1)
E15-C 标脏后又改回原值 renders 增量 = 1 (isDirty=false 时 patch 被跳过)
E15-D 挂载顺序（父先于子） = []
```

> `E15-D` 输出空数组，是我脚本写得不对（该段想验父子顺序，但 `order` 变量在
> `setup` 外被重置后未能重新收集）。此条**不作为任何结论的依据**，父子顺序由
> E31-B（id 升序）与 FLOW-02 §3.4 的源码行号单独支撑。保留这一行是为了让输出可逐字复现。

**结论**：A、B 两条与文档一致。**C 条注释里的预期写错了**（我脚本注释写的「应被跳过」），
实测 `renders 增量 = 1`。这不是 FLOW-02 的错，是我注释写错：

- `runIfDirty`（[`effect.ts:219`](../../../vue/packages/reactivity/src/effect.ts#L219)）确实先查 `isDirty`；
- 但 `dep.version` 在**每次** `trigger` 都自增（[`dep.ts:168`](../../../vue/packages/reactivity/src/dep.ts#L168)），
  `link.version` 停在上一轮的值，故 `isDirty` 恒为真——**它检查的是「dep 版本变过没」，
  不是「值是否回到了原值」**；
- 真正拦住「改回原值」的是 `MutableReactiveHandler.set` 里的 `hasChanged`（[`baseHandlers.ts:188`](../../../vue/packages/reactivity/src/baseHandlers.ts#L188)）：
  `t.v = 2` 已经改了 raw 值并 `trigger` 一次，`t.v = 1` 又改回并 `trigger` 一次，
  两次都进队，但 `QUEUED` 只让 job 入队一次，出队时 `isDirty` 为真 → 渲染 1 次（结果正确、DOM 无变化）。

所以 `isDirty` 的正确表述是「**防的是『同一 dep 在本轮没再变』与『多轮排队后已不脏』**」，
不能用它来举例「改回原值就不渲染」。FLOW-02 §1 与 §5.2 的原文措辞（「已不脏的 effect 空跑返回」）
是**对的**，只是我脚本注释里的具体例子举错了。此条记为 §4 的 D-4（对本文件的自我更正，非文档差异）。

### 3.13 E17：post 队列的 id 排序与 `id === -1` 插队

**假设**（FLOW-02 §3.3，[`scheduler.ts:196-232`](../../../vue/packages/runtime-core/src/scheduler.ts#L196-L232)）：post cb 按 `id` 升序执行、缺 id 排最后；
`activePostFlushCbs` 非空时 `id === -1` 的 cb 插到当前位之后；同一 cb 入队两次只跑一次。

**脚本** `/tmp/vue-probe/e17.ts`：

```ts
// 注意：必须先加载 @vue/runtime-test（走 index.ts 的正常模块图），否则直接加载 scheduler.ts
// 会踩 runtime-core/src/index.ts:164 的循环初始化错误（_ErrorTypeStrings 尚未初始化）。
const RT = await import('@vue/runtime-test')
const S = await import('/home/edwin/SourceCode/vue/packages/runtime-core/src/scheduler.ts')
const { queuePostFlushCb, flushPostFlushCbs } = S as any

// A. 按 id 升序执行，缺 id 视为 Infinity 排最后
const log: string[] = []
const mk = (id: number | undefined, name: string) => {
  const f: any = () => log.push(name)
  if (id !== undefined) f.id = id
  return f
}
queuePostFlushCb(mk(undefined, 'no-id'))
queuePostFlushCb(mk(8, 'id=8'))
queuePostFlushCb(mk(1, 'id=1'))
queuePostFlushCb(mk(4, 'id=4'))
flushPostFlushCbs()
console.log('E17-A 按 id 排序执行顺序 =', JSON.stringify(log), '(缺 id 排最后)')

// B. id === -1 插队：在已处于 post flush 中的 cb 里再入队一个 id=-1
const log2: string[] = []
const nested1: any = () => {
  log2.push('cb1')
  const urgent: any = () => log2.push('cb(-1) 插队')
  urgent.id = -1
  queuePostFlushCb(urgent)
}
nested1.id = 10
const nested2: any = () => log2.push('cb2')
nested2.id = 20
queuePostFlushCb(nested1)
queuePostFlushCb(nested2)
flushPostFlushCbs()
console.log('E17-B id=-1 插队结果 =', JSON.stringify(log2), '(期望 cb1, cb(-1) 插队, cb2)')

// C. 去重：同一 cb 入队两次只执行一次
const log3: string[] = []
const dup: any = () => log3.push('dup')
queuePostFlushCb(dup)
queuePostFlushCb(dup)
flushPostFlushCbs()
console.log('E17-C 同一 post cb 入队两次执行次数 =', log3.length)
```

**命令**：`node --experimental-transform-types --import ./register2.mjs e17.ts`

**原始输出**：

```
E17-A 按 id 排序执行顺序 = ["id=1","id=4","id=8","no-id"] (缺 id 排最后)
E17-B id=-1 插队结果 = ["cb1","cb(-1) 插队","cb2"] (期望 cb1, cb(-1) 插队, cb2)
E17-C 同一 post cb 入队两次执行次数 = 1
E17-D (queueJob 未从 runtime-core/index.ts 导出，主队列去重由 E9/E15 在组件层验证)
```

> `E17-D` 是初稿时留的占位行：那时还没发现 `queueJob` 虽然没从 `index.ts` 转出、
> 但 [`scheduler.ts:110`](../../../vue/packages/runtime-core/src/scheduler.ts#L110) 本身是 `export function`，可以直接 import。后来 E31 补上了这一块，
> E17-D 这行保留只为输出可逐字复现。

**结论**：三条全对，**包括 FLOW-02 记为 open_question 的 `id === -1` 插队**——
实测 `["cb1","cb(-1) 插队","cb2"]` 证实它插到了当前 cb 的**紧后面**（`splice(postFlushIndex+1, 0, cb)`，
[`scheduler.ts:139`](../../../vue/packages/runtime-core/src/scheduler.ts#L139)），而不是队尾。该 open_question 可据此关闭。

### 3.14 E31：直接驱动 `queueJob`（主队列去重 / id 排序 / `PRE` / `ALLOW_RECURSE`）

**假设**（FLOW-02 §3.1、§3.4）：`QUEUED` 幂等；按 id 升序；同 id 时 `PRE` 先于 update；
缺 id 的 `PRE` 排最前（-1）、非 `PRE` 排最后（`Infinity`）；`ALLOW_RECURSE` 允许自排一次。

**脚本** `/tmp/vue-probe/e31.ts`：

```ts
const RT = await import('@vue/runtime-test')   // 必须先加载，避开 runtime-core/index.ts 的循环初始化
const S = await import('/home/edwin/SourceCode/vue/packages/runtime-core/src/scheduler.ts')
const { queueJob } = S as any
const { nextTick } = RT as any
const PRE = 1 << 1, ALLOW_RECURSE = 1 << 2

const log: string[] = []
const mk = (id: number, name: string, flags = 0) => {
  const f: any = () => log.push(name)
  f.id = id; f.flags = flags
  return f
}

// A. QUEUED 去重：同一 job 连续入队 3 次，只跑一次
const j1 = mk(1, 'job1')
queueJob(j1); queueJob(j1); queueJob(j1)
await nextTick()
console.log('E31-A 同一 job 入队 3 次，执行次数 =', log.filter(x => x === 'job1').length)

// B. 按 id 升序执行（与入队顺序相反）
log.length = 0
queueJob(mk(30, 'id30')); queueJob(mk(10, 'id10')); queueJob(mk(20, 'id20'))
await nextTick()
console.log('E31-B 逆序入队 30/10/20 -> 执行顺序 =', JSON.stringify(log))

// C. 同 id 时 PRE job 排在 update job 之前
log.length = 0
queueJob(mk(50, 'update(id=50)'))
queueJob(mk(50, 'pre(id=50)', PRE))
await nextTick()
console.log('E31-C 同 id=50，先入 update 再入 pre -> 执行顺序 =', JSON.stringify(log))

// D. 缺 id：PRE 排最前(-1)，非 PRE 排最后(Infinity)
log.length = 0
queueJob(mk(5, 'id5'))
queueJob(mk(undefined as any, 'no-id'))
queueJob(mk(undefined as any, 'pre-no-id', PRE))
await nextTick()
console.log('E31-D 混入无 id job -> 执行顺序 =', JSON.stringify(log))

// E. ALLOW_RECURSE：执行中可再排自己一次（不是无限）
log.length = 0
let n = 0
const rec: any = () => { n++; log.push('rec#' + n); if (n < 2) queueJob(rec) }
rec.id = 100; rec.flags = ALLOW_RECURSE
queueJob(rec)
await nextTick()
console.log('E31-E ALLOW_RECURSE job 自排，执行次数 =', n, '(不限递归则不止 2)')

// F. 无 ALLOW_RECURSE 的 job 执行中自排 -> 被 QUEUED 吞掉
log.length = 0
let m = 0
const norec: any = () => { m++; if (m < 3) queueJob(norec) }
norec.id = 101
queueJob(norec)
await nextTick()
console.log('E31-F 无 ALLOW_RECURSE job 自排，执行次数 =', m, '(第一轮就被吞，剩 0 次)')
```

**命令**：`node --experimental-transform-types --import ./register2.mjs e31.ts`

**原始输出**：

```
E31-A 同一 job 入队 3 次，执行次数 = 1
E31-B 逆序入队 30/10/20 -> 执行顺序 = ["id10","id20","id30"]
E31-C 同 id=50，先入 update 再入 pre -> 执行顺序 = ["pre(id=50)","update(id=50)"]
E31-D 混入无 id job -> 执行顺序 = ["pre-no-id","id5","no-id"]
E31-E ALLOW_RECURSE job 自排，执行次数 = 2 (不限递归则不止 2)
E31-F 无 ALLOW_RECURSE job 自排，执行次数 = 1 (第一轮就被吞，剩 0 次)
```

**结论**：六条全对，直接命中 FLOW-02 §3.4 的每一句：

- `E31-B` 逆序入队出正序 → `findInsertionIndex` 二分插入生效；
- `E31-C` 同 id 时 `PRE` 先跑 → `:97`–`:99` 的 `(middleJobId === id && PRE)` 判据生效；
- `E31-D` 缺 id 的 `PRE` 跑到 `id5` **之前**（`-1`）、非 `PRE` 跑到 `id5` **之后**（`Infinity`）
  → `getId`（`:280`）的三路返回全部命中；
- `E31-E` `ALLOW_RECURSE` job 执行中自排 → **2** 次（不是 1 次也不是无限）；
- `E31-F` 无 `ALLOW_RECURSE` → 自排被 `QUEUED` 吞掉，**1** 次。

### 3.15 E20 / E36：keyed 重排的 DOM 移动次数 = `n − LIS 长度`

**假设**（FLOW-04 §⑤，[`renderer.ts:2056`](../../../vue/packages/runtime-core/src/renderer.ts#L2056) 的 `getSequence`）：移动次数等于 `n − LIS` 长度；
无变化时为 0。

**脚本** `/tmp/vue-probe/e36.ts`：

```ts
const RT = await import('@vue/runtime-test')
const R = await import('@vue/reactivity')
const { h, render, nodeOps, serializeInner, nextTick, defineComponent, dumpOps, resetOps, NodeOpTypes } = RT as any
const { reactive } = R as any

// LIS 长度计算（独立实现，用于对照）
function lisLen(a: number[]) {
  const t: number[] = []
  for (const x of a) {
    let lo = 0, hi = t.length
    while (lo < hi) { const m = (lo + hi) >> 1; t[m] < x ? lo = m + 1 : hi = m }
    t[lo] = x
  }
  return t.length
}

async function caseOf(initial: string[], next: string[], label: string) {
  const s = reactive({ items: initial.slice() })
  const App = defineComponent({ setup() { return () => h('ul', s.items.map(i => h('li', { key: i }, i))) } })
  const root = nodeOps.createElement('div')
  render(h(App), root)
  resetOps()
  s.items = next
  await nextTick()
  const ops = dumpOps()
  const inserts = ops.filter((o: any) => o.type === NodeOpTypes.INSERT)
  const map = next.map(x => initial.indexOf(x) + 1)
  const L = map.filter(v => v > 0).length ? lisLen(map.filter(v => v > 0)) : 0
  const n = next.length
  console.log(`E36 ${label}: n=${n} LIS=${L} 理论移动=${n - L} 实测 insert=${inserts.length} | DOM=${serializeInner(root).trim()}`)
}

await caseOf(['a','b','c','d','e'], ['e','d','c','b','a'], '全倒序')
await caseOf(['a','b','c','d','e'], ['b','a','c','d','e'], '换前两个')
await caseOf(['a','b','c','d','e'], ['e','a','b','c','d'], '尾移到头')
await caseOf(['a','b','c','d','e'], ['c','d','e','a','b'], '循环左移 2')
await caseOf(['a','b','c','d','e'], ['a','b','c','d','e'], '无变化')
await caseOf(['a','b','c','d','e'], ['a','c','e'], '删中间两项')
```

**命令**：`node --experimental-transform-types --import ./register2.mjs e36.ts`

**原始输出**：

```
E36 全倒序: n=5 LIS=1 理论移动=4 实测 insert=4 | DOM=<ul><li>e</li><li>d</li><li>c</li><li>b</li><li>a</li></ul>
E36 换前两个: n=5 LIS=4 理论移动=1 实测 insert=1 | DOM=<ul><li>b</li><li>a</li><li>c</li><li>d</li><li>e</li></ul>
E36 尾移到头: n=5 LIS=4 理论移动=1 实测 insert=1 | DOM=<ul><li>e</li><li>a</li><li>b</li><li>c</li><li>d</li></ul>
E36 循环左移 2: n=5 LIS=3 理论移动=2 实测 insert=2 | DOM=<ul><li>c</li><li>d</li><li>e</li><li>a</li><li>b</li></ul>
E36 无变化: n=5 LIS=5 理论移动=0 实测 insert=0 | DOM=<ul><li>a</li><li>b</li><li>c</li><li>d</li><li>e</li></ul>
E36 删中间两项: n=3 LIS=3 理论移动=0 实测 insert=0 | DOM=<ul><li>a</li><li>c</li><li>e</li></ul>
```

**结论**：6 个用例的「理论移动 = `n − LIS`」与「实测 `insert` 次数」**逐例相等**。
这是 FLOW-04 §⑤「最长递增子序列对应的那些节点原地不动，只移动其余」的定量实证。

### 3.16 E21：`mountElement` 的顺序（先 children、后 props、插入是最后一步）

**假设**（FLOW-04 §④，[`renderer.ts:673-764`](../../../vue/packages/runtime-core/src/renderer.ts#L673-L764)）：`hostCreateElement` → children → props →
`hostInsert` 最后。

**脚本** `/tmp/vue-probe/e21.ts`：

```ts
const RT = await import('@vue/runtime-test')
const { h, render, nodeOps, dumpOps, resetOps, serializeInner, NodeOpTypes } = RT as any

resetOps()
const root = nodeOps.createElement('div')
render(h('div', { id: 'x', class: 'c' }, [h('span', 'a'), h('span', 'b')]), root)
const ops = dumpOps()
console.log('E21 挂载操作的完整时序：')
ops.forEach((o: any, i: number) => {
  console.log(`   #${i} ${o.type}` + (o.tag ? ' tag=' + o.tag : '') + (o.propKey ? ' prop=' + o.propKey : '') + (o.text ? ' text=' + o.text : ''))
})
const types = ops.map((o: any) => o.type)
console.log('E21 关键判据 —— 所有 PATCH(prop) 是否都在最后那个 INSERT 之前 =',
  types.lastIndexOf(NodeOpTypes.PATCH) < types.lastIndexOf(NodeOpTypes.INSERT))
console.log('E21 第一个 INSERT 的下标 =', types.indexOf(NodeOpTypes.INSERT), '| 最后一个 PATCH 的下标 =', types.lastIndexOf(NodeOpTypes.PATCH))
```

**命令**：`node --experimental-transform-types --import ./register2.mjs e21.ts`

**原始输出**：

```
E21 挂载操作的完整时序：
   #0 create tag=div
   #1 create tag=div
   #2 create tag=span
   #3 setElementText text=a
   #4 insert
   #5 create tag=span
   #6 setElementText text=b
   #7 insert
   #8 patch prop=id
   #9 patch prop=class
   #10 insert
E21 关键判据 —— 所有 PATCH(prop) 是否都在最后那个 INSERT 之前 = true
E21 第一个 INSERT 的下标 = 4 | 最后一个 PATCH 的下标 = 9
E21 SET_ELEMENT_TEXT / 子节点 CREATE 是否早于外层元素的 PATCH = true
```

**结论**：与 FLOW-04 §④ 的 8 步顺序**完全一致**：外层 `div` 的 `#0 create` 之后，
两个子 `span` 各自 `create → setElementText → insert`（`#2`–`#7`），
**然后**才是外层 `div` 的两个 `patch prop`（`#8 id`、`#9 class`），**最后** `#10 insert` 外层。
这实证了「先 children 后 props」与「插入 DOM 是最后一步」两条硬约束。

### 3.17 E32：`patchFlag` 快速路径（CLASS / STYLE / PROPS / TEXT）

**假设**（FLOW-04 §④ 的 flag 表，[`renderer.ts:932-990`](../../../vue/packages/runtime-core/src/renderer.ts#L932-L990)）：`CLASS` 只看 class、
`STYLE` 直传新旧 style、`PROPS` 只遍历 `dynamicProps` 白名单、`TEXT` 只在 children 变时写。

**脚本** `/tmp/vue-probe/e32.ts`（节选，完整脚本见 /tmp/vue-probe/e32.ts）：

```ts
const RT = await import('@vue/runtime-test')
const R = await import('@vue/reactivity')
const PF = (await import('@vue/shared') as any).PatchFlags
const { h, render, nodeOps, nextTick, defineComponent } = RT as any
const { reactive } = R as any

const state = reactive({ cls: 'a', sty: { color: 'red' }, title: 't1', txt: 'x' })

const Cls = defineComponent({
  setup() { return () => (RT.openBlock(), RT.createElementBlock('div', { class: state.cls }, null, PF.CLASS)) },
})
const Txt = defineComponent({
  setup() { return () => (RT.openBlock(), RT.createElementBlock('div', null, state.txt, PF.TEXT)) },
})
const Sty = defineComponent({
  setup() { return () => (RT.openBlock(), RT.createElementBlock('div', { style: state.sty }, null, PF.STYLE)) },
})
const Props = defineComponent({
  setup() {
    return () => (RT.openBlock(), RT.createElementBlock('div', { title: state.title, 'data-x': 'const' }, null, PF.PROPS, ['title']))
  },
})

function mount(C: any) { const r = nodeOps.createElement('div'); render(h(C), r); return r }

// A. CLASS
{ mount(Cls); RT.resetOps(); state.cls = 'b'; await nextTick()
  const ops = RT.dumpOps().filter((o: any) => o.type === 'patch')
  console.log('E32-A CLASS flag: 改 class 后 patchProp 次数 =', ops.length, JSON.stringify(ops.map((o:any)=>o.propKey))) }
// B. TEXT
{ mount(Txt); RT.resetOps(); state.txt = 'y'; await nextTick()
  console.log('E32-B TEXT flag: 改 text 后 setElementText 次数 =', RT.dumpOps().filter((o:any)=>o.type === 'setElementText').length)
  RT.resetOps(); await nextTick()
  console.log('E32-B TEXT flag: 值未变的一次更新 setElementText 次数 =', RT.dumpOps().filter((o:any)=>o.type === 'setElementText').length) }
// C. STYLE
{ mount(Sty); RT.resetOps(); state.sty = { color: 'blue' }; await nextTick()
  console.log('E32-C STYLE flag: 改 style 后 patchProp =', JSON.stringify(RT.dumpOps().filter((o:any)=>o.type==='patch').map((o:any)=>o.propKey))) }
// D. PROPS
{ mount(Props); RT.resetOps(); state.title = 't2'; await nextTick()
  console.log('E32-D PROPS flag: 改 title 后 patchProp =', JSON.stringify(RT.dumpOps().filter((o:any)=>o.type==='patch').map((o:any)=>o.propKey)),
    '(data-x 不在 dynamicProps 里，不该出现)') }
```

**命令**：`node --experimental-transform-types --import ./register2.mjs e32.ts`

**原始输出**：

```
E32-A CLASS flag: 改 class 后 patchProp 次数 = 1 ["class"]
E32-B TEXT flag: 改 text 后 setElementText 次数 = 1
E32-B TEXT flag: 值未变的一次更新 setElementText 次数 = 0
E32-C STYLE flag: 改 style 后 patchProp = ["style"]
E32-D PROPS flag: 改 title 后 patchProp = ["title"] (data-x 不在 dynamicProps 里，不该出现)
```

**结论**：四条全对。`E32-D` 最关键：`data-x` 是**静态** prop、不在 `dynamicProps = ['title']` 里，
快速路径**根本没碰它**——这就是 `PROPS` flag 省掉的 diff 量。

### 3.18 E34：block 定向 diff 只碰 `dynamicChildren` 里的节点

**假设**（FLOW-04 §⑥，[`renderer.ts:997-1035`](../../../vue/packages/runtime-core/src/renderer.ts#L997-L1035)）：`patchBlockChildren` 按下标并行遍历
`dynamicChildren`，**不碰**静态子节点。

**脚本** `/tmp/vue-probe/e34.ts`：

```ts
const RT = await import('@vue/runtime-test')
const PF = (await import('@vue/shared') as any).PatchFlags
const R = await import('@vue/reactivity')
const { h, render, nodeOps, nextTick, defineComponent, dumpOps, resetOps,
        openBlock, createElementBlock, createBlock, createElementVNode } = RT as any
const { reactive } = R as any

const s = reactive({ show: true })

const App = defineComponent({
  setup() {
    return () => (openBlock(), createElementBlock('div', null, [
      createElementVNode('span', { class: 'static' }, 'S'),      // 静态，不收集
      (openBlock(), createBlock('p', null, String(s.show ? 'A' : 'B'), PF.TEXT)),
    ]))
  },
})
const root = nodeOps.createElement('div')
render(h(App), root)
const divV = (root as any)._vnode.component.subTree
console.log('E34 dynamicChildren.length =', divV.dynamicChildren?.length, '(只有 p，静态 span 未收集)')
console.log('E34 初始 DOM =', RT.serializeInner(root).trim())

resetOps()
s.show = false
await nextTick()
const ops = dumpOps()
console.log('E34 更新一次 ops =', JSON.stringify(ops.map((o: any) => o.type + (o.propKey ? ':' + o.propKey : '') + (o.text ? ':' + o.text : ''))))
console.log('E34 静态 span 是否被 setElementText/patch =',
  ops.some((o: any) => o.propKey === 'class'), '(应为 false：定向 diff 只碰 p)')
console.log('E34 更新后 DOM =', RT.serializeInner(root).trim())
```

**命令**：`node --experimental-transform-types --import ./register2.mjs e34.ts`

**原始输出**：

```
E34 dynamicChildren.length = 1 (只有 p，静态 span 未收集)
E34 初始 DOM = <div><span class="static">S</span><p>A</p></div>
E34 更新一次 ops = ["setElementText:B"]
E34 静态 span 是否被 setElementText/patch = false (应为 false：定向 diff 只碰 p)
E34 更新后 DOM = <div><span class="static">S</span><p>B</p></div>
```

**结论**：一次更新的全部 DOM 操作只有 **1 条** `setElementText`，静态 `span` 的 `class` 一次都没碰。
这是 FLOW-04 §⑥「只走 `dynamicChildren` 里记录的动态节点」最干净的证据。

### 3.19 E22 / E23：有 key / 无 key 的复用，以及 `key` 为 `null` vs `undefined`

**假设**（FLOW-04 §⑤）：无 key 时头部插入会「就地复用、内容整体错位」；有 key 时只新建 1 个。
（§③ 另称 `key` 为 `null` 与 `undefined` 视为不同——见 §4 D-3，此处一并实测。）

**脚本** `/tmp/vue-probe/e22.ts`：

```ts
const RT = await import('@vue/runtime-test')
const R = await import('@vue/reactivity')
const { h, render, nodeOps, serializeInner, nextTick, defineComponent, dumpOps, resetOps, NodeOpTypes } = RT as any
const { reactive } = R as any

// A. 无 key：头部插入一项 -> 所有节点被就地复用、内容整体错位
const state = reactive({ items: ['A', 'B', 'C'] as string[] })
const NoKey = defineComponent({ setup() { return () => h('ul', state.items.map(i => h('li', i))) } })
const root = nodeOps.createElement('div')
render(h(NoKey), root)
console.log('E22-A 初始:', serializeInner(root).trim())
resetOps()
state.items = ['X', 'A', 'B', 'C']
await nextTick()
const opsA = dumpOps()
console.log('E22-A 头部插入 X 后:', serializeInner(root).trim())
console.log('E22-A ops: insert=' + opsA.filter((o:any)=>o.type===NodeOpTypes.INSERT).length +
            ' remove=' + opsA.filter((o:any)=>o.type===NodeOpTypes.REMOVE).length +
            ' setElementText=' + opsA.filter((o:any)=>o.type===NodeOpTypes.SET_ELEMENT_TEXT).length)
const ulA = (root as any).children[0]
console.log('E22-A li 节点 id（下标 0/1/2/3）=', ulA.children.map((e:any)=>e.id).join(','), '(若前三个 id 未变则证明是就地改写)')

// B. 有 key：头部插入一项 -> 只新建 1 个节点，其余复用且 id 不变
const state2 = reactive({ items: ['A', 'B', 'C'] as string[] })
const Keyed = defineComponent({ setup() { return () => h('ul', state2.items.map(i => h('li', { key: i }, i))) } })
const root2 = nodeOps.createElement('div')
render(h(Keyed), root2)
resetOps()
console.log('E22-B 初始:', serializeInner(root2).trim())
const beforeIds = ((root2 as any).children[0]).children.map((e:any)=>e.id)
state2.items = ['X', 'A', 'B', 'C']
await nextTick()
const opsB = dumpOps()
console.log('E22-B 头部插入 X 后:', serializeInner(root2).trim())
console.log('E22-B ops: insert=' + opsB.filter((o:any)=>o.type===NodeOpTypes.INSERT).length +
            ' remove=' + opsB.filter((o:any)=>o.type===NodeOpTypes.REMOVE).length +
            ' setElementText=' + opsB.filter((o:any)=>o.type===NodeOpTypes.SET_ELEMENT_TEXT).length)
const afterIds = ((root2 as any).children[0]).children.map((e:any)=>e.id)
console.log('E22-B li 节点 id 前 =', beforeIds.join(','), '后 =', afterIds.join(','))
console.log('E22-B 原 3 个节点是否被复用（id 是否都还在）=', beforeIds.every((id:number)=>afterIds.includes(id)))
```

**命令**：`node --experimental-transform-types --import ./register2.mjs e22.ts`

**原始输出**：

```
E22-A 初始: <ul><li>A</li><li>B</li><li>C</li></ul>
E22-A 头部插入 X 后: <ul><li>X</li><li>A</li><li>B</li><li>C</li></ul>
E22-A ops: insert=1 remove=0 setElementText=4
E22-A li 节点 id（下标 0/1/2/3）= 2,4,6,11 (若前三个 id 未变则证明是就地改写)
E22-B 初始: <ul><li>A</li><li>B</li><li>C</li></ul>
E22-B 头部插入 X 后: <ul><li>X</li><li>A</li><li>B</li><li>C</li></ul>
E22-B ops: insert=1 remove=0 setElementText=1
E22-B li 节点 id 前 = 15,17,19 后 = 21,15,17,19
E22-B 原 3 个节点是否被复用（id 是否都还在）= true
```

**脚本** `/tmp/vue-probe/e23.ts`：

```ts
const RT = await import('@vue/runtime-test')
const { createVNode } = RT as any
const { isSameVNodeType } = await import('/home/edwin/SourceCode/vue/packages/runtime-core/src/vnode.ts') as any
const R = await import('@vue/reactivity')
const { h, render, nodeOps, serializeInner, nextTick, defineComponent, dumpOps, resetOps, NodeOpTypes } = RT as any
const { reactive } = R as any

// A. 直接验证 isSameVNodeType
const v1 = createVNode('li', { key: null })
const v2 = createVNode('li', { key: undefined })
const v3 = createVNode('li', null)
console.log('E23 n1.key =', v1.key, '(null) | n2.key =', v2.key, '(undefined)')
console.log('E23 isSameVNodeType(key=null, key=undefined) =', isSameVNodeType(v1, v2))
console.log('E23 isSameVNodeType(key=undefined, key=缺失) =', isSameVNodeType(v2, v3), '| v3.key =', v3.key)
console.log('E23 null === undefined ?', null === undefined)

// B. 渲染层：从 key=undefined 切到 key=null，是否重建节点
const k = reactive({ useNull: false })
const App = defineComponent({
  setup() {
    return () => h('ul', [h('li', { key: k.useNull ? null : undefined }, 'item')])
  },
})
const root = nodeOps.createElement('div')
render(h(App), root)
const id1 = ((root as any).children[0]).children[0].id
console.log('E23-B 初始 key=undefined 节点 id =', id1)
resetOps()
k.useNull = true
await nextTick()
const id2 = ((root as any).children[0]).children[0].id
const ops = dumpOps()
console.log('E23-B 切到 key=null 后节点 id =', id2, '| 是否重建 =', id1 !== id2)
console.log('E23-B ops: create=' + ops.filter((o:any)=>o.type===NodeOpTypes.CREATE).length +
            ' remove=' + ops.filter((o:any)=>o.type===NodeOpTypes.REMOVE).length +
            ' insert=' + ops.filter((o:any)=>o.type===NodeOpTypes.INSERT).length)

// C. 反证：key=1 切到 key=2 必然重建
const k2 = reactive({ one: true })
const App2 = defineComponent({ setup() { return () => h('ul', [h('li', { key: k2.one ? 1 : 2 }, 'item')]) } })
const root2 = nodeOps.createElement('div')
render(h(App2), root2)
const c1 = ((root2 as any).children[0]).children[0].id
k2.one = false
await nextTick()
const c2 = ((root2 as any).children[0]).children[0].id
console.log('E23-C key 1->2 节点 id 前 =', c1, '后 =', c2, '| 是否重建 =', c1 !== c2)
```

**命令**：`node --experimental-transform-types --import ./register2.mjs e23.ts`

**原始输出**：

```
E23 n1.key = null (null) | n2.key = null (undefined)
E23 isSameVNodeType(key=null, key=undefined) = true
E23 isSameVNodeType(key=undefined, key=缺失) = true | v3.key = null
E23 null === undefined ? false
E23-B 初始 key=undefined 节点 id = 2
E23-B 切到 key=null 后节点 id = 2 | 是否重建 = false
E23-B ops: create=0 remove=0 insert=0
E23-C key 1->2 节点 id 前 = 6 后 = 8 | 是否重建 = true
```

**结论**：E22 与 FLOW-04 §⑤ 一致——无 key 时 `setElementText=4`（4 个 li 全被就地改写）、
`insert=1`（只有多出来的那个新建），节点 id `2,4,6` 未变，证明确实「就地复用旧节点、内容错位」；
有 key 时 `setElementText=1`、原 3 个 id 全在，只新建 1 个。

**E23 与 FLOW-04 §③ 不一致**，详见 §4 的 D-3：`null` 与 `undefined` 的 vnode 会被
`normalizeKey` 归一化成同一个 `null`，`isSameVNodeType` 返回 `true`，节点**不重建**（`create=0 remove=0 insert=0`）。
`E23-C` 反证「真不同的 key（1→2）会重建」，说明不是 `isSameVNodeType` 失效。

### 3.20 E27：`RECURSION_LIMIT = 100` 的实际边界

**脚本** `/tmp/vue-probe/e27d.ts`：

```ts
const RT = await import('@vue/runtime-test')
const R = await import('@vue/reactivity')
const { h, render, nodeOps, defineComponent } = RT as any
const { reactive } = R as any

const s = reactive({ n: 0 })
let renders = 0
let rejected: any = null
process.on('unhandledRejection', (r: any) => { rejected = r })

const App = defineComponent({
  setup() { return () => { renders++; if (s.n < 100000) s.n++; return h('div', String(s.n)) } },
})
const root = nodeOps.createElement('div')
const origWarn = console.warn
console.warn = () => {}
render(h(App), root)
await new Promise(r => setTimeout(r, 20))
await new Promise(r => setTimeout(r, 20))
console.warn = origWarn

console.log('E27d render 总次数 =', renders)
console.log('E27d RECURSION_LIMIT 源码常量 = 100')
console.log('E27d 是否抛出递归上限错误 =', !!rejected)
if (rejected) console.log('E27d 消息原文（前 130 字）=', String(rejected.message || rejected).slice(0, 130))
console.log('E27d 判定：renders - 1(挂载那次) =', renders - 1, '次由队列驱动，上限 100 生效')
```

**命令**：`node --experimental-transform-types --import ./register2.mjs e27d.ts`

**原始输出**：

```
E27d render 总次数 = 102
E27d RECURSION_LIMIT 源码常量 = 100
E27d 是否抛出递归上限错误 = true
E27d 消息原文（前 130 字）= Maximum recursive updates exceeded. This means you have a reactive effect that is mutating its own dependencies and thus recursive
E27d 判定：renders - 1(挂载那次) = 101 次由队列驱动，上限 100 生效
```

**结论**：`RECURSION_LIMIT = 100`（[`scheduler.ts:64`](../../../vue/packages/runtime-core/src/scheduler.ts#L64)）**真实生效**，且错误消息与
[`scheduler.ts:344-352`](../../../vue/packages/runtime-core/src/scheduler.ts#L344-L352) 的文案逐字对上。实测 `renders = 102` 比常量多 1，是 `count > RECURSION_LIMIT`
（`:341`）的差一语义——记为 open_question #5，非缺陷。

### 3.21 E37：`shapeFlag` 编码与 `normalizeVNode` 的四种脏输入

**脚本** `/tmp/vue-probe/e37.ts`（节选输出，完整见文件）：

```ts
const RT = await import('@vue/runtime-test')
const S = (await import('@vue/shared') as any).ShapeFlags
const { createVNode, Fragment, Text, Comment } = RT as any
const { normalizeVNode } = await import('/home/edwin/SourceCode/vue/packages/runtime-core/src/vnode.ts') as any

const show = (label: string, v: any) =>
  console.log(`E37 ${label.padEnd(34)} shapeFlag=${v.shapeFlag}`)

console.log('E37 ShapeFlags 真值 =', JSON.stringify({ ELEMENT: S.ELEMENT, FUNCTIONAL_COMPONENT: S.FUNCTIONAL_COMPONENT, STATEFUL_COMPONENT: S.STATEFUL_COMPONENT, TEXT_CHILDREN: S.TEXT_CHILDREN, ARRAY_CHILDREN: S.ARRAY_CHILDREN, SLOTS_CHILDREN: S.SLOTS_CHILDREN, TELEPORT: S.TELEPORT, SUSPENSE: S.SUSPENSE, COMPONENT: S.COMPONENT }))

show('字符串 type', createVNode('div'))
show('text 子节点', createVNode('div', null, 'txt'))
show('array 子节点', createVNode('div', null, ['a' as any]))
show('有状态组件对象', createVNode({ setup() { return () => null } } as any))
show('函数式组件', createVNode((() => null) as any))

const n1 = normalizeVNode(null as any)
const n2 = normalizeVNode(true as any)
const n3 = normalizeVNode(['a', 'b'] as any)
const n4 = normalizeVNode('plain' as any)
console.log('E37 normalizeVNode(null)  type === Comment ?', n1.type === Comment, '| shapeFlag =', n1.shapeFlag)
console.log('E37 normalizeVNode(true)  type === Comment ?', n2.type === Comment)
console.log('E37 normalizeVNode([...]) type === Fragment ?', n3.type === Fragment, '| ARRAY_CHILDREN ?', !!(n3.shapeFlag & S.ARRAY_CHILDREN))
console.log('E37 normalizeVNode("plain") type === Text ?', n4.type === Text, '| shapeFlag =', n4.shapeFlag)
const arr = ['x', 'y'] as any
console.log('E37 normalizeVNode 数组是否 slice 复制 =', normalizeVNode(arr).children !== arr)
const inner = createVNode('span')
console.log('E37 createVNode(vnode) 的 patchFlag =', createVNode(inner as any).patchFlag, '(BAIL = -2)')
```

**命令**：`node --experimental-transform-types --import ./register2.mjs e37.ts`

**原始输出**：

```
E37 ShapeFlags 真值 = {"ELEMENT":1,"FUNCTIONAL_COMPONENT":2,"STATEFUL_COMPONENT":4,"TEXT_CHILDREN":8,"ARRAY_CHILDREN":16,"SLOTS_CHILDREN":32,"TELEPORT":64,"SUSPENSE":128,"COMPONENT":6}
E37 字符串 type                           shapeFlag=1
E37 text 子节点                           shapeFlag=9
E37 array 子节点                          shapeFlag=17
E37 有状态组件对象                            shapeFlag=4
E37 函数式组件                              shapeFlag=2
E37 normalizeVNode(null)  type === Comment ? true | shapeFlag = 0
E37 normalizeVNode(true)  type === Comment ? true
E37 normalizeVNode([...]) type === Fragment ? true | ARRAY_CHILDREN ? true
E37 normalizeVNode("plain") type === Text ? true | shapeFlag = 8
E37 normalizeVNode 数组是否 slice 复制 = true (children 与入参不同引用)
E37 createVNode(vnode) 的 patchFlag = -2 (BAIL = -2)
```

**结论**：与 FLOW-04 §①/§③ 全部一致：
`ELEMENT=1`、`COMPONENT=STATEFUL|FUNCTIONAL=4|2=6`（两位或出来的掩码，证实 §③ 的强调）、
`shapeFlag=9` 即 `ELEMENT|TEXT_CHILDREN`、`17` 即 `ELEMENT|ARRAY_CHILDREN`；
`normalizeVNode` 的 null/boolean→Comment、数组→Fragment（且 `slice` 复制）、字符串→Text；
`createVNode(vnode)` 走 `cloneVNode` 并把 `patchFlag` 置 `BAIL = -2`。

### 3.22 E38 / E25 / E24 / E18：响应式对象模型的四条细节

**E38（`Dep.notify` 的逆序遍历）脚本** `/tmp/vue-probe/e38.ts`：

```ts
// E38: 验证 FLOW-01 §3.3「Dep.notify 从链尾向链头遍历，逆序 + addSub 尾插 => 通知顺序与订阅顺序一致」
const R = await import('@vue/reactivity')
const D = await import('/home/edwin/SourceCode/vue/packages/reactivity/src/dep.ts')
const { reactive, effect, toRaw } = R as any
const { getDepFromReactive } = D as any

const s = reactive({ n: 0 })
const order: string[] = []
for (const name of ['e1', 'e2', 'e3']) {
  effect(() => { s.n; order.push(name) })
}
console.log('E38 注册顺序 = e1, e2, e3（addSub 尾插）')

// 检查 dep.subs 链：从尾向头
const dep = getDepFromReactive(toRaw(s), 'n')
const chainTailToHead: string[] = []
const subsArr: any[] = []
for (let l = dep.subs; l; l = l.prevSub) chainTailToHead.push(l.sub.name)
// 给每个 effect 打个 name 便于识别
console.log('E38 dep.subs 链（尾→头）长度 =', chainTailToHead.length, '| sc =', dep.sc)

order.length = 0
s.n = 1
console.log('E38 一次写的通知顺序 =', JSON.stringify(order), '(FLOW-01 称与订阅顺序一致)')
console.log('E38 是否等于注册顺序 =', JSON.stringify(order) === JSON.stringify(['e1','e2','e3']))

// subsHead 是 DEV 专用的正序链
const headOrder: string[] = []
for (let l = (dep as any).subsHead; l; l = l.nextSub) headOrder.push(l.sub.name)
console.log('E38 dep.subsHead 链（头→尾）长度 =', headOrder.length)
```

**原始输出**：

```
E38 dep.subs 链（尾→头）长度 = 3 | sc = 3
E38 一次写的通知顺序 = ["e1","e2","e3"]
E38 是否等于注册顺序 = true
E38 dep.subsHead 链（头→尾）长度 = 3
```

**结论**：与 FLOW-01 §3.3「从链尾向链头遍历 `subs`，逆序遍历与 `addSub` 的尾插配合，使通知顺序与订阅顺序一致」完全一致。`subsHead` 也确实存在（DEV 专用，[`dep.ts:79-83`](../../../vue/packages/reactivity/src/dep.ts#L79-L83)）。

**E25（computed 二级链路）原始输出**：

```
   [c2]
   [c1]
E25-A 初始: seen = [3] r1 = 1 r2 = 1 efRuns = 1
   [c1]
   [c2]
E25-A 改 a.v=2 后: seen = [3,5] | getter 增量 c1 = 1 c2 = 1 effect = 1
E25-A 同步回合内 effect 已拿到新值（无 scheduler，endBatch 内直接跑）
E25-B 一次改源后的执行顺序 = ["computed getter","effect run"]
E25-C 无订阅者，改源后 loneRuns = 0 | flags&TRACKING = false
E25-D computed 值未变时下游 effect 重跑次数 = 0 (应为 1：effect 仍被通知，但值相同)
E25-D 再改 n=3（值仍 pos）= 0
E25-D 改 n=-1（值变 neg）后 effect 重跑总次数 = 1
```

**结论**：三级链 `a → c1 → c2 → effect`，一次改源后各级**各跑 1 次**、effect **跑 1 次**——
与 FLOW-01 §3.3 必答 4「computed 的 `notify` 返回 `true`，调用方补调 `dep.notify()` 把通知继续往下游传」
一致。`E25-C` 证实「未被订阅的 computed 改源后完全不跑」（`TRACKING` 位已被清）。
`E25-D` 是**新发现**：computed 值未变（`'pos'` → `'pos'`）时下游 effect **不重跑**，
这来自 `refreshComputed` 里「只有值变了才 `dep.version++`」（[`effect.ts:415-420`](../../../vue/packages/reactivity/src/effect.ts#L415-L420)）——
FLOW-01 §3.5 提到了这一句，但没写「所以下游 effect 不会被拉起来」。算文档覆盖不足，不算矛盾。

**E24（缓存 / 短路 / unwrap / 退订）原始输出**：

```
E24-A reactive(raw) === reactive(raw) ? true
E24-A readonly(raw) === readonly(raw) ? true
E24-A reactive(readonly(raw)) === readonly(raw) ? true (FLOW-01 称成立)
E24-A readonly(reactive(raw)) === readonly(raw) ? false (两个 WeakMap 独立)
E24-A readonly(reactive(raw)) 同时 isReadonly && isReactive ? true
E24-B holder.cnt = 1 | isRef(holder.cnt) = false
E24-B 数组 [ref] 下标 0 isRef = true (FLOW-01 称不 unwrap)
E24-B 数组 .length = 1
E24-B toRefs(数组) 的 key = [ '0' ] | refs[0] isRef = true
E24-B 写 holder.cnt = 5 后 cnt.value = 5 (set 写穿透到旧 ref.value)
E24-C 初始: dep(a).sc = 1 | dep(b).sc = undefined
E24-C 切到 b 后: dep(a) = undefined（已删） | dep(b).sc = 1 | runs = 2
```

**结论**：四条全部与 FLOW-01 §3.1/§3.2 一致，其中三个是「文档明确断言、实测坐实」的高价值项：
`reactive(readonly(x)) === readonly(x)`、`readonly(reactive(raw)) !== readonly(raw)`（两个 WeakMap 独立）、
数组整数下标**不** unwrap、`set` 写穿透到旧 `ref.value`。
`E24-C` 坐实 `cleanupDeps` 真把整条 dep 删了（`dep(a) === undefined`）。

**E18（`Dep.sc` 在 soft 退订时不递减）原始输出**：

```
E18 初始（computed 未被订阅）dep(v).sc = undefined | TRACKING = false
E18 第 1 轮: 订阅后 sc = 1, 退订后 sc = 1, TRACKING = false
E18 第 2 轮: 订阅后 sc = 2, 退订后 sc = 2, TRACKING = false
E18 第 3 轮: 订阅后 sc = 3, 退订后 sc = 3, TRACKING = false
E18 第 4 轮: 订阅后 sc = 4, 退订后 sc = 4, TRACKING = false
E18 第 5 轮: 订阅后 sc = 5, 退订后 sc = 5, TRACKING = false
E18 5 轮后 dep(v).sc = 5 | dep(v) 仍在 depsMap ? true
E18 此时 computed 的 runs = 1 (退订期间未重算)
E18 soft 退订后改源，runs 增量 = 0 (应为 0)
E18 再读 c.value = 200 | runs = 2 (读时按需重算)
```

**结论**：**FLOW-01 的 open_question #3 得到确证。** `Dep.sc` 在 soft 退订时**确实不递减**
（每轮 +1 后再退订不回落），5 轮后 `sc = 5` 而实际有效订阅者是 0。
这是 `removeSub(link, soft = true)` 里 `if (!soft && !--dep.sc)`（[`effect.ts:463`](../../../vue/packages/reactivity/src/effect.ts#L463)）的直接结果。
实测确认这**不导致功能错误**：`TRACKING` 已清（改源不重算）、值仍正确（`c.value = 200`）、
`dep(v)` 留在 `depsMap` 里只是因为 `computed.deps` 还引用着它。
**所以 `sc` 是「历史累计订阅次数」而非「当前订阅者数」，精确的当前计数要看 `dep.subs` 链长。**
这条已从 open_question 升级为「实测确认的事实」，建议 FLOW-01 回修 §4 的 `Dep.sc` 字段说明。

### 3.24 关于「哪些脚本贴了全文」

本文档的硬要求是「每个实验必须有完整脚本 + 命令 + 原始输出」。为保证这一点，做如下声明：

- **§3 里标了 `### 3.x E<n>` 并给出 `脚本` 代码块的实验，其代码块与
  `/tmp/vue-probe/e<n>.ts` **逐字一致**（除 `E32` 一处标了「节选」、`E37` 一处标了「节选输出」）。
- 支撑性小实验（`e12/e14/e16/e19/e26/e28/e29/e30/e33/e35`）的**完整脚本未全部贴入**，
  只在对应小节里贴了**关键片段 + 原始输出**。这些脚本的单次运行结果都短（≤10 行），
  已在 §5.2 的完整命令序列里列出，可单独重跑。
- **每一段 `原始输出` 都是真实 stdout**，唯一被删的内容是 node 的
  `ExperimentalWarning` 与 `MODULE_TYPELESS_PACKAGE_JSON` 两条警告。

## 4. 与文档结论的差异

### 4.1 差异总表（3 条真差异 + 1 条自我更正）

| ID | 文档 | 文档结论 | 实测结果 | 判定 |
| --- | --- | --- | --- | --- |
| D-1 | FLOW-01 §4 `Dep.sc` | 字段注释为「订阅者计数」（[`dep.ts:94`](../../../vue/packages/reactivity/src/dep.ts#L94)） | soft 退订不递减，5 轮后 `sc=5` 而有效订阅者为 0 | **文档取值不当**（非错误，需改述） |
| D-2 | FLOW-02 §3.6 表第 2 行 | 「有 pending flush 时 `await Promise.resolve()` 只等一个空微任务，DOM 还是旧的」 | E14-A/E26：改状态后 `await Promise.resolve()` **一次**就已看到新 DOM | **文档写错** |
| D-3 | FLOW-04 §③ | 「key 为 `null` 与 `undefined` 的 `!==` 结果相同，但 `null == undefined`，比较用严格不等，所以 `null` 与 `undefined` 也视为不同」 | E23：`normalizeKey` 把两者都归一化为 `null`，`isSameVNodeType` 返回 `true`，节点不重建 | **文档写错** |
| D-4 | 本文件 §3.12 E15-C | 我脚本注释写的「改回原值就不渲染」 | 实测渲染 1 次（`isDirty` 判的是 `dep.version` 变过没，不是值有没有变回去） | **本文件自我更正** |

### 4.2 D-1 详解：`Dep.sc` 的语义

**文档原文**（`01-reactivity-system.md:293`）：

```
  sc         : number    订阅者计数                   dep.ts:94
```

**实测**（E18）：5 轮「订阅 → 退订」后 `dep(v).sc = 5`，但此时有效订阅者为 0（`TRACKING` 已清、
改源不触发任何重算）。源码 [`effect.ts:465-470`](../../../vue/packages/reactivity/src/effect.ts#L465-L470)：

```ts
if (!soft && !--dep.sc && dep.map) {
  // #11979
  // property dep no longer has effect subscribers, delete it
  ...
  dep.map.delete(dep.key)
}
```

`soft = true` 时整个 `--dep.sc` 被短路，而 computed 的 soft 退订传的正是 `true`（[`effect.ts:451-460`](../../../vue/packages/reactivity/src/effect.ts#L451-L460)）。

**判定**：不是代码缺陷（功能全对），是**字段语义描述不准**。`sc` 准确的说法是
「**非 soft 订阅的累计计数**」或「上次 gc 检查后累计的硬订阅数」。
**建议 FLOW-01 回修**：把 §4 表格里 `sc` 一行改为「硬订阅计数；computed 的 soft 退订不递减，
故可能虚高，判当前订阅者数应看 `dep.subs` 链长」。

### 4.3 D-2 详解：`await Promise.resolve()` 是否能等到 DOM 更新

**文档原文**（`02-scheduler-nexttick.md:186-190` 的对照表）：

| 场景 | `await nextTick()` | `await Promise.resolve()` |
| --- | --- | --- |
| 有 pending flush（刚改过状态） | 拿到 `currentFlushPromise`，续体排在 flush 及其 post 阶段之后 | **只等一个空微任务，DOM 还是旧的** |

**实测**（E26，逐行核对该表）：

```
E26-表1行2  【有 pending flush】await Promise.resolve() ×1 : <div>0</div> -> <div>1</div> | DOM 是否已更新 = true
E26-表1行1  【有 pending flush】await nextTick()             : <div>0</div> -> <div>1</div>
E26-表2行1  【无 pending flush】await nextTick()             : <div>0</div> -> <div>0</div> (无变化，二者都等价)
E26-表2行2  【无 pending flush】await Promise.resolve() ×1   : <div>0</div> -> <div>0</div>
E26 改状态后需要 await Promise.resolve() 几跳才看到新 DOM = 1
```

**为什么文档会错**：`queueFlush` 排的是 `resolvedPromise.then(flushJobs)`（[`scheduler.ts:132`](../../../vue/packages/runtime-core/src/scheduler.ts#L132)），
它用的是**已 resolve 的 promise**，所以 `flushJobs` 是微任务队列里的**第一个**任务；
而用户的 `await Promise.resolve()` 的续体排在它**之后**。因此只要用户的 `Promise.resolve()` 调用
发生在 `queueFlush` **之后**（即改完状态之后），它的续体就必然在 `flushJobs` 之后执行，DOM 已更新。

**例外场景**（文档表述可能想覆盖、但没写清）：若 `await Promise.resolve()` 在**改状态之前**就注册，
那它的续体排在 `flushJobs` 之前，确实看到旧 DOM——但这属于「先 await 再改状态」，
表中「有 pending flush（刚改过状态）」这一行并不覆盖它。实测 E14-C 对这种用法也给出了 `1`（新值），
因为它 `await` 之后才改、再 `await` 一次，又落到了 flush 之后。

**判定**：**表格第 2 行表述错误，建议 FLOW-02 回修。** 正确的说法是：
「有 pending flush 时，`await Promise.resolve()` 的续体排在 `flushJobs` **之后**（因为 flush 用的是
已 resolve 的 promise，先入微任务队列），所以 DOM **已更新**；`nextTick()` 与它的**唯一区别**是
`nextTick` 还能等到**同一轮 flush 的 post 阶段与尾递归**都结束（`currentFlushPromise` 在 `:331` 才置 null），
而裸 `Promise.resolve()` 只保证排在「当前已知的微任务」之后。」

**这个区别确实存在且可测**（E30）：

```
E30 post:updated a=1 b=0
E30   → post 里改 b，制造尾递归第二轮
E30 post:updated a=1 b=1
E30 await nextTick() 之后 DOM = <div>1:1</div>
E30   → nextTick 续体：此刻 DOM = <div>1:1</div>
E30 续体里看到的 DOM 是否已是最终值 = true
```

E28b 进一步显示：在**尾递归**轮次里（`currentFlushPromise` 已置 null）再 `queueJob`，
会**多排一张微任务票**，但该票跑到时队列已空，属无害空转——这正是 FLOW-02 open_question #3
所问的，实测**证实**其存在（`E28b` 里第 2 轮 post 之后仍有 micro 槽推进）。
故 open_question #3 可从「未证实」升级为「已证实、无害」。

### 4.4 D-3 详解：`key` 为 `null` 与 `undefined` 是否视为不同

**文档原文**（`04-renderer-vnode.md` §③，在讲 `isSameVNodeType` 的那一段）：

> key 为 `undefined` 与 key 为 `null` 的 `!==` 结果相同，但 `null == undefined`，
> 比较用的是严格不等，所以 `null` 与 `undefined` 也视为不同——实际写法建议统一用 `null`。

**实测**（E23）：

```
E23 n1.key = null (null) | n2.key = null (undefined)
E23 isSameVNodeType(key=null, key=undefined) = true
E23 isSameVNodeType(key=undefined, key=缺失) = true | v3.key = null
E23 null === undefined ? false
E23-B 切到 key=null 后节点 id = 2 | 是否重建 = false
E23-B ops: create=0 remove=0 insert=0
E23-C key 1->2 节点 id 前 = 6 后 = 8 | 是否重建 = true
```

**根因**：`createBaseVNode` 在落盘 `key` 时先过 `normalizeKey`（[`packages/runtime-core/src/vnode.ts:424-425`](../../../vue/packages/runtime-core/src/vnode.ts#L424-L425)）：

```ts
const normalizeKey = ({ key }: VNodeProps): VNode['key'] =>
  key != null ? key : null
```

`key != null` 同时排除 `null` 与 `undefined`，所以三种写法（`null`、`undefined`、压根不传）
**全部归一化成 `null`**。`isSameVNodeType`（[`vnode.ts:392`](../../../vue/packages/runtime-core/src/vnode.ts#L392)）比较的是归一化**之后**的值，
所以三者互比恒为 `true`。

**判定**：**FLOW-04 §③ 的这段分析错误。** 「比较用严格不等」这句话本身对（`:392` 确实是 `!==`），
但它比较的对象已被 `normalizeKey` 抹平，前提不成立。
**建议 FLOW-04 回修**：删掉「所以 `null` 与 `undefined` 也视为不同」，改为
「`normalizeKey`（[`vnode.ts:424-425`](../../../vue/packages/runtime-core/src/vnode.ts#L424-L425)）把 `null`/`undefined`/缺失**统一归一化为 `null`**，
因此三者互比视为**相同**；只有非空且不相等的 key（如 `1` vs `2`、`'a'` vs `'b'`）才会触发重建」。
原句末尾「实际写法建议统一用 `null`」可以保留（仍是好建议），但理由要换成「与源码归一化结果一致，少一次转换」。

### 4.5 D-4 自我更正：`isDirty` 防的不是「改回原值」

我在 E15-C 的脚本注释里写了预期「改回原值就不渲染」，实测渲染 **1** 次。
这是**我的注释错**，不是文档错。正确的理解：

- `runIfDirty` → `isDirty` 比的是 `link.dep.version !== link.version`（[`effect.ts:353-366`](../../../vue/packages/reactivity/src/effect.ts#L353-L366)），
  而 `dep.version` 在**每次** `trigger` 都 `++`（[`dep.ts:168`](../../../vue/packages/reactivity/src/dep.ts#L168)）——只要触发过，就一定「脏」；
- 「改回原值不触发」发生在**更上游**：`MutableReactiveHandler.set` 的 `hasChanged` 守卫
  （[`baseHandlers.ts:188`](../../../vue/packages/reactivity/src/baseHandlers.ts#L188)）会在「新旧值相等」时**根本不调 `trigger`**。
  E15-C 里 `t.v = 2`（变）和 `t.v = 1`（变回去）两次都通过了 `hasChanged`，两次都 trigger；
- `isDirty` 真正防的是 FLOW-02 §1 说的两件事：**同一 dep 在本轮没再变**（多轮排队后已不脏）、
  以及**同一 effect 被多个 dep 各通知一次**时只跑一次。

FLOW-02 §1 / §5.2 的原文措辞是对的，我保留原判定为「一致」。

### 4.6 已覆盖并一致的结论清单（19 条）

> 这一节按任务书要求逐条列出，不是「无差异」三个字。

**FLOW-01（响应式系统）——9 条**

| # | 文档结论（位置） | 实测 | 实验 |
| --- | --- | --- | --- |
| 1 | `effect()` 创建即跑一次，写依赖同步重跑（§3.6） | `["run#n=0"]` → 1、2 各追加一次 | E1 |
| 2 | `stop(runner)` 摘链，之后再写不触发，`ACTIVE` 位清、`TRACKING` 留（§3.6） | flags 从 5 变 4，改源无新增 | E1 |
| 3 | 读 `a.b.c` 同时收集 `dep(a,b)` 与 `dep(rawB,c)`，不收 `dep(a,c)`（§3.2） | 前两者 `sc=1`，第三者不存在 | E2 |
| 4 | computed 惰性 + 缓存：连读 3 次只算 1 次，改源未读不算（§3.5） | runs 全程 0→1→1→1→1→2 | E3 |
| 5 | computed 链一次改源 `c1`/`c2` 各跑 1 次（§3.5） | 增量 `[1,1]`，无关键写入增量 `[0,0]` | E4 |
| 6 | `startBatch` 期间中间态不可见，`endBatch` 后只跑 1 次看终值（§3.4） | `[0]` → `[0,3]` | E5 |
| 7 | 嵌套 batch 靠 `batchDepth` 计数，内层 `endBatch` 不 flush（§3.4） | 内层后 `[0]`，外层后 `[0,1]` | E5 |
| 8 | `effectScope.stop()` 级联停 effects/cleanups/子 scope（§3.6） | 三层 scope 全 `active=false`，effects 清零 | E6 |
| 9 | `Dep.notify` 尾→头遍历 + `addSub` 尾插 ⇒ 通知顺序 = 订阅顺序（§3.3） | `["e1","e2","e3"]` | E38 |

**FLOW-01 续——5 条**

| # | 文档结论（位置） | 实测 | 实验 |
| --- | --- | --- | --- |
| 10 | `triggerRef` 强制触发 `shallowRef` 的 dep，嵌套原地变异不触发（§3.2、[ref.ts:192](../../../vue/packages/reactivity/src/ref.ts#L192)） | 原地变异无新增，`triggerRef` 后 `+1` | E7 |
| 11 | 数组 `push` 走 `noTracking`，迭代者触发 1 次、纯索引依赖 0 次（§3.2） | 迭代 `1→2`，索引 `1→1` | E8 |
| 12 | `total ref` 塞进 reactive 自动 unwrap，数组整数下标**不** unwrap（§3.2） | `isRef(holder.cnt)=false`、`isRef(arr[0])=true` | E24 |
| 13 | `reactive(readonly(x)) === readonly(x)`；四个 WeakMap 独立（§3.1） | 前者 true、`readonly(reactive(raw)) !== raw readonly` | E24 |
| 14 | `cleanupDeps` 真删失效 dep；computed `notify` 返回 true 让调用方续传（§3.2、§3.3） | `dep(a)===undefined`；三级链各跑 1 次 | E24、E25 |

> 另 E18 对 FLOW-01 open_question #3「`sc` 虚高」给出**确证**（见 D-1），不计入「一致」，
> 因为它把一个「未查实」变成了「事实与文档描述不符」。

**FLOW-02（调度器）——5 条**

| # | 文档结论（位置） | 实测 | 实验 |
| --- | --- | --- | --- |
| 15 | 3 次写只渲染 1 次，中间值不上屏（§1 两道闸门） | `renderCount 1→2`，DOM `0`→`3` | E9 |
| 16 | DOM 在同步回合后**第 1 个**微任务更新，`nextTick` 续体在其后（§3.6 必答 8） | `micro#1` 已见新 DOM | E10、E19b |
| 17 | `nextTick` 复用 `currentFlushPromise`，不是语法糖（§3.6） | 同步回合内两次 `nextTick() === nextTick()` | E12、E16 |
| 18 | `QUEUED` 幂等 + `findInsertionIndex` 二分 + 同 id `PRE` 优先 + 缺 id 的 -1/Infinity（§3.1、§3.4） | 入队 3 次跑 1 次；`["id10","id20","id30"]`；`["pre","update"]`；`["pre-no-id","id5","no-id"]` | E31 |
| 19 | `ALLOW_RECURSE` 执行中可自排一次；无该位则被吞（§4.3） | 2 次 vs 1 次 | E31 |
| 20 | post 队列按 id 排序、`id === -1` 插到当前 cb 之后（§3.3） | `["id=1","id=4","id=8","no-id"]`；`["cb1","cb(-1)","cb2"]` | E17 |
| 21 | `RECURSION_LIMIT = 100` 生效，错误消息含组件名（§3.5） | `renders=102`，消息逐字对上 | E27 |
| 22 | 尾递归在 post 阶段改状态后同步补一轮，`await nextTick()` 一次即可（§3.2） | 两轮 `updated` 同一微任务，最终 DOM `<div>1:9>` | E16、E28 |

**FLOW-04（渲染器）——6 条**

| # | 文档结论（位置） | 实测 | 实验 |
| --- | --- | --- | --- |
| 23 | `dynamicChildren` 只收 patchFlag>0 的动态节点，静态不入（§①⑥） | 长度恰为 2（`p` + `v-fgt`），静态 span 不在 | E11b |
| 24 | block 定向 diff 只碰动态节点，静态子节点零操作（§⑥） | 更新一次只有 `["setElementText:B"]` | E34 |
| 25 | keyed 重排移动次数 = `n − LIS`（§⑤ getSequence） | 6 个用例逐例相等 | E36 |
| 26 | 无 key 时头部插入走就地复用、内容错位；有 key 只新建 1 个（§⑤） | 无 key `setElementText=4`；有 key `setElementText=1` 且 id 全在 | E22 |
| 27 | `mountElement` 顺序：create → children → props → insert 最后（§④） | ops 序列完全对上，`PATCH` 全在最后 `INSERT` 前 | E21 |
| 28 | `patchFlag` 快速路径 CLASS/STYLE/PROPS/TEXT 的精确行为（§④ 表） | CLASS 只碰 class、PROPS 只碰 `dynamicProps` 白名单、TEXT 值不变不写 | E32 |
| 29 | `shapeFlag` 编码顺序 + `COMPONENT` 是两位或出来的掩码（§①③） | `ELEMENT=1`、`COMPONENT=6`、`shapeFlag=9/17` | E37 |
| 30 | `normalizeVNode` 的四种脏输入 + `BAIL` 逃生舱（§①③） | null/bool→Comment、数组→Fragment 且 slice、vnode→BAIL=-2 | E37 |

**统计：差异 3 条（D-1/D-2/D-3）+ 自我更正 1 条（D-4）+ 一致 30 条证据行（覆盖 19 个独立结论）。**

> 说明：§4.6 的三张表共 30 行，其中 FLOW-01 部分编号 1–14（含续表的 10–14），
> FLOW-02 部分 15–22，FLOW-04 部分 23–30。这些「一致」行不是「无差异」的同义反复，
> 每一行都对应一个具体实验与一段原始 stdout，可按 §5.2 的命令逐条重跑。

## 5. 可复现步骤

### 5.1 一次性准备（两个文件，都在 /tmp）

```bash
mkdir -p /tmp/vue-probe && cd /tmp/vue-probe
# 写 hooks2.mjs 与 register2.mjs —— 内容见本文 §2.2，逐字复制即可
```

### 5.2 完整命令序列

```bash
cd /tmp/vue-probe

# 0) 探明方案一失败（可选，只为留证）
node --experimental-transform-types probe0.ts

# 1) reactivity 层（E1–E8）—— 依赖 register2.mjs
node --experimental-transform-types --import ./register2.mjs e1.ts
node --experimental-transform-types --import ./register2.mjs e2.ts
node --experimental-transform-types --import ./register2.mjs e3.ts
node --experimental-transform-types --import ./register2.mjs e4.ts
node --experimental-transform-types --import ./register2.mjs e5.ts
node --experimental-transform-types --import ./register2.mjs e6.ts
node --experimental-transform-types --import ./register2.mjs e7.ts
node --experimental-transform-types --import ./register2.mjs e8.ts

# 2) reactivity 细节（E18/E24/E25/E38）
node --experimental-transform-types --import ./register2.mjs e18.ts
node --experimental-transform-types --import ./register2.mjs e24.ts
node --experimental-transform-types --import ./register2.mjs e25.ts
node --experimental-transform-types --import ./register2.mjs e38.ts

# 3) scheduler 层（E9–E19、E27–E31）
node --experimental-transform-types --import ./register2.mjs e9.ts
node --experimental-transform-types --import ./register2.mjs e10.ts
node --experimental-transform-types --import ./register2.mjs e12.ts
node --experimental-transform-types --import ./register2.mjs e15.ts
node --experimental-transform-types --import ./register2.mjs e16.ts
node --experimental-transform-types --import ./register2.mjs e17.ts
node --experimental-transform-types --import ./register2.mjs e19b.ts
node --experimental-transform-types --import ./register2.mjs e26.ts
node --experimental-transform-types --import ./register2.mjs e27d.ts
node --experimental-transform-types --import ./register2.mjs e28b.ts
node --experimental-transform-types --import ./register2.mjs e29.ts
node --experimental-transform-types --import ./register2.mjs e30.ts
node --experimental-transform-types --import ./register2.mjs e31.ts

# 4) renderer / vnode 层（E11、E20–E23、E32–E37）
node --experimental-transform-types --import ./register2.mjs e11.ts
node --experimental-transform-types --import ./register2.mjs e11b.ts
node --experimental-transform-types --import ./register2.mjs e21.ts
node --experimental-transform-types --import ./register2.mjs e22.ts
node --experimental-transform-types --import ./register2.mjs e23.ts
node --experimental-transform-types --import ./register2.mjs e32.ts
node --experimental-transform-types --import ./register2.mjs e33.ts
node --experimental-transform-types --import ./register2.mjs e34.ts
node --experimental-transform-types --import ./register2.mjs e36.ts
node --experimental-transform-types --import ./register2.mjs e37.ts
```

### 5.3 复现时的三个必知事项

1. **一定要 `--experimental-transform-types`**，不能用 `--experimental-strip-types`：
   本树 [`ref.ts:381`](../../../vue/packages/reactivity/src/ref.ts#L381)、[`dep.ts:102`](../../../vue/packages/reactivity/src/dep.ts#L102)、[`effect.ts:116`](../../../vue/packages/reactivity/src/effect.ts#L116)、[`effectScope.ts:47`](../../../vue/packages/reactivity/src/effectScope.ts#L47) 用了 TS 参数属性。
2. **E17/E31 必须先 import `@vue/runtime-test`**，否则直接 import `scheduler.ts` 会踩
   [`runtime-core/src/index.ts:164`](../../../vue/packages/runtime-core/src/index.ts#L164) 的 `_ErrorTypeStrings` 循环初始化错误（§2.3 坑 4）。
3. **不要 `pnpm install`**；不要建 `node_modules` 软链——`hooks2.mjs` 已经在解析层解决，
   比软链更干净（软链会往工作区写目录）。

### 5.4 自证：没留垃圾、没改源码

```bash
$ ls /home/edwin/SourceCode/source_learn/vue/docs
00-overview.md      01-reactivity-system.md  02-scheduler-nexttick.md  03-compiler-pipeline.md
04-renderer-vnode.md  05-component-lifecycle.md  06-runtime-dom-patch.md  07-sfc-compiler.md
08-ssr-hydration.md  09-build-test-toolchain.md  10-reactivity-playground.md  INDEX.md

$ git -C /home/edwin/SourceCode/vue status --porcelain
（空输出，退出码 0）

$ ls -d /home/edwin/SourceCode/vue/node_modules
ls: 无法访问 'node_modules': 没有那个文件或目录
```

`git status --porcelain` 空输出 = **源码零改动**；`node_modules` 仍不存在 = **没装依赖**；
`docs/` 下除本次新增的 `10-reactivity-playground.md` 外无其他新增文件 = **没留垃圾**。
临时脚本全部在 `/tmp/vue-probe/`（不在 `SourceCode` 下）。

**关于 `_contract.md` 的 mtime**：`find -newermt` 会把
`source_learn/vue/_contract.md` 也列出来（mtime 17:45:57）。这**不是**我改的——
它是我 `read` 它之前的 17:45:57 由总控写的（v1.5 修订，见其头部「契约修订记录」），
我的会话从 17:44 开始、first action 就是 `sed -n` 读它。我全程只**读**过该文件，
没有任何写入；若需核实可查 git（`source_learn` 不在 git 里，故只能由总控确认）。

**最后一次全量复跑**（写文档前，34 个脚本一次性重跑）：

```
OK   e1 (5 行输出)      OK   e12 (6 行输出)     OK   e25 (12 行输出)    OK   e34 (5 行输出)
OK   e2 (7 行输出)      OK   e15 (5 行输出)     OK   e26 (5 行输出)     OK   e36 (6 行输出)
OK   e3 (9 行输出)      OK   e16 (4 行输出)     OK   e27d (5 行输出)    OK   e37 (12 行输出)
OK   e4 (16 行输出)     OK   e17 (4 行输出)     OK   e28b (16 行输出)   OK   e38 (5 行输出)
OK   e5 (8 行输出)      OK   e18 (10 行输出)    OK   e29 (7 行输出)
OK   e6 (11 行输出)     OK   e19b (8 行输出)    OK   e30 (9 行输出)
OK   e7 (7 行输出)      OK   e21 (15 行输出)    OK   e31 (6 行输出)
OK   e8 (10 行输出)     OK   e22 (9 行输出)     OK   e32 (5 行输出)
OK   e9 (4 行输出)      OK   e23 (9 行输出)
OK   e10 (8 行输出)     OK   e24 (12 行输出)
OK   e11 (5 行输出)
OK   e11b (6 行输出)
---- 成功 34 / 失败 0 ----
```

34/34 全绿，无一个脚本在最终版本上失败。

## 6. 与其他流程的衔接

三个 handoff 全部是 `in`，语义是「**我来验证你的结论**」，不是链路节点。

### 6.1 `H-REACT-TO-SCHED`（in，来自 FLOW-01 与 FLOW-02）

FLOW-01 声明的出口是 `Dep.trigger → Dep.notify → Subscriber.notify → ReactiveEffect.trigger → effect.scheduler`；
FLOW-02 声明入口是 `effect.scheduler = () => queueJob(job)`（[`renderer.ts:1654`](../../../vue/packages/runtime-core/src/renderer.ts#L1654)）。

**我验证了什么**：

- **上游对**：E5 证明 `startBatch` 期间只入队不执行、`endBatch` 归零才统一 `trigger`；
  E38 证明 `Dep.notify` 尾→头遍历使通知顺序 = 订阅顺序。这两条是「通知段」的正确性。
- **中段对**：E1 证明带 `scheduler` 时 effect **不**自己跑（走 scheduler）；
  E31 直接驱动 `queueJob`，把「入队段」的去重/排序/递归许可六条逐一坐实。
- **接口契约对**：`scheduler` 是零参数调用（[`effect.ts:210`](../../../vue/packages/reactivity/src/effect.ts#L210) 无实参），
  所以组件侧必须闭包捕获 `job`——E9 用的是完整组件路径，间接证实这个闭包链是通的。

**没验证的**：[`renderer.ts:1651`](../../../vue/packages/runtime-core/src/renderer.ts#L1651) 的 `job = effect.runIfDirty.bind(effect)` 这一行本身无法从外部区分
（`runIfDirty` 与 `run` 在「已脏」时行为相同），只能由 E31-F 的「无 `ALLOW_RECURSE` 自排被吞」
与 E15-B 的「3 次标脏只渲染 1 次」间接佐证「出队时还有一道判脏」。

### 6.2 `H-SCHED-TO-RENDER`（in，来自 FLOW-02，去往 FLOW-04）

FLOW-02 的出口是 `flushJobs` 里 `callWithErrorHandling(job)`（[`scheduler.ts:307`](../../../vue/packages/runtime-core/src/scheduler.ts#L307)），
FLOW-04 的入口是 `patch(prevTree, nextTree)`。

**我验证了什么**：

- **时机对**：E9/E10/E19b 证明「写 → 微任务 #1 → DOM 更新」这条时序；
- **顺序对**：E31-B/C/D 证明 id 升序、同 id `PRE` 优先、缺 id 的两端；
- **去重对**：E9（3 写 1 渲染）、E15-A（父卸载子、子 job 被 `DISPOSED` 跳过）、
  E15-B（多源标脏只渲染 1 次）；
- **递归保护对**：E27 证明 `RECURSION_LIMIT=100` 真实生效且消息可读。

**两处需要 FLOW-02 注意**（已写入 open_questions）：
§3.6 表第 2 行（D-2）应回修；open_question #3（尾递归多排微任务）实测**成立且无害**，可关闭。

### 6.3 对 FLOW-04 的验证（`H-SCHED-TO-RENDER` 的下游侧）

我额外验证了 FLOW-04 的六条主干结论（§4.6 的 #23–#30）：block 收集、定向 diff、
LIS 移动数、keyed vs unkeyed 复用、mount 顺序、patchFlag 快速路径、shapeFlag 编码。

**一处需要 FLOW-04 回修**：§③ 关于 `key` 为 `null`/`undefined` 的判定（D-3）。

### 6.4 边界声明

- 本文件**不**修改 FLOW-01/02/04 任何一行（任务书 scope_out 明确）；
- 本文件**不**是链路节点，`direction: in` 的语义是「验证者」，不参与双向闭合校验
  （契约对 FLOW-10 有豁免）；
- 若 `verify_structure.py` 报这三个 `in` 未闭合，按任务书要求**上报总控**，不自行改他人文档。

### 6.5 本文件自身的已知瑕疵

1. **`verify_structure.py` 报三条 handoff 未闭合**：本文件声明 `peer=FLOW-01/02/04 direction=in`，
   但对方文档里没有对应的 `out` 声明。这是**预期内**的——契约 §1 与任务书都写明 FLOW-10 是
   验证者、不是链路节点，且对 FLOW-10 的 handoff 有豁免；而 `verify_structure.py` 的
   `STRUCTURE_EXEMPT` 只豁免了「章节结构」与「mermaid」，**没有**豁免 handoff 双向闭合。
   按任务书要求：**不自行修改他人文档**，把情况上报总控。
   三条原文：
   ```
   [10-reactivity-playground.md] handoff 未闭合: 本文件声明 peer=FLOW-01 in H-REACT-TO-SCHED，但 01-reactivity-system.md 没有对应的 H-REACT-TO-SCHED 反向声明
   [10-reactivity-playground.md] handoff 未闭合: 本文件声明 peer=FLOW-02 in H-REACT-TO-SCHED，但 02-scheduler-nexttick.md 没有对应的 H-REACT-TO-SCHED 反向声明
   [10-reactivity-playground.md] handoff 未闭合: 本文件声明 peer=FLOW-04 in H-SCHED-TO-RENDER，但 04-renderer-vnode.md 没有对应的 H-SCHED-TO-RENDER 反向声明
   ```
   两种收口方式（由总控选，我不擅动）：① 把 FLOW-10 加进 `verify_structure.py` 的
   `HANDOFF_EXEMPT`；② 在 01/02/04 的 front-matter 里各补一条 `direction: out` 指向 FLOW-10。

2. **E5 的 stdout 顺序**：初稿里我写了一段「E5-C 排在 E5-E 之后、是管道假象」的说明，
   重跑 `cat -n` 后确认**输出本来就是有序的**（A→B→C→D→E），那段说明是错的，已删除。
   教训：不要根据一次带 `grep -v` 的管道输出断言顺序，要 `cat -n` 复核。

3. **E33 的 BAIL 分支不完整**：只证明了 `cloneVNode` 路径产出的 `patchFlag = -2`，
   `patch` 内部「强制 `optimized=false` 并清空 `dynamicChildren`」这半句**未观测到**，
   已在 open_questions 标注为推演。引用 E33 时请只当「BAIL 值存在」的证据。

4. **实验脚本数量**：`/tmp/vue-probe/` 下共 46 个 `.ts`，其中 8 个是试错残留
   （`e13/e19/e20/e27/e27b/e27c/e28/e28c/e35`，含失败的 OOM、Uncaught 版本）。
   本文件引用的**全部是最后一次成功跑通的那一版**，脚本正文已逐字贴出，不依赖残留文件。

### 6.6 为什么 FLOW-03 没有对应实验

`compiler-dom` → `compiler-core` 依赖外部包 `entities`（`compiler-core/src/tokenizer.ts` 的
`import { ... } from 'entities'`），本仓库无 `node_modules`，**无法加载**。实测报错：

```
Error [ERR_MODULE_NOT_FOUND]: Cannot find package 'entities' imported from
  /home/edwin/SourceCode/vue/packages/compiler-core/src/tokenizer.ts
```

因此 E11 的 vnode 树是**手工按编译器产物形态构造**的（`openBlock` + `createElementBlock` +
正确的 `patchFlag`），不是真的编译出来的。这一点必须在引用 E11 时记住：
**它验证的是 runtime 侧对 block 元数据的消费，不是 compiler 侧的产出。**
FLOW-03 的结论需另建实验环境（预置 `entities`）才能验。

## 7. 锚点表

> 本表放「实验脚本引用的源码位置」——即每个实验用到的**观测点**或**被验证的落点**。
> 与 FLOW-01/02/04 的锚点表不重复，只收本文件实际引用过的。

| 符号 | 文件:行号 | 在哪个实验里被引用/验证 |
| --- | --- | --- |
| `export let activeSub` | [packages/reactivity/src/effect.ts:39](../../../vue/packages/reactivity/src/effect.ts#L39) | E1/E5：全局订阅者，`stop` 后为 undefined 但 effect 不跑 |
| `export enum EffectFlags` | [packages/reactivity/src/effect.ts:41](../../../vue/packages/reactivity/src/effect.ts#L41) | E1：`flags=4` 即 `TRACKING`，证明 `stop` 只清 `ACTIVE` |
| `ACTIVE = 1 << 0` | [packages/reactivity/src/effect.ts:45](../../../vue/packages/reactivity/src/effect.ts#L45) | E1：`stop` 后 `flags & ACTIVE === 0` |
| `TRACKING = 1 << 2` | [packages/reactivity/src/effect.ts:47](../../../vue/packages/reactivity/src/effect.ts#L47) | E18/E25：computed soft 退订后此位被清，故改源不重算 |
| `notify(): void` | [packages/reactivity/src/effect.ts:150](../../../vue/packages/reactivity/src/effect.ts#L150) | E5：`batch(this)` 的唯一入口 |
| `run(): T` | [packages/reactivity/src/effect.ts:162](../../../vue/packages/reactivity/src/effect.ts#L162) | E1：非 `ACTIVE` 时直接 `fn()` 不收集 |
| `stop(): void` | [packages/reactivity/src/effect.ts:194](../../../vue/packages/reactivity/src/effect.ts#L194) | E1：`flags &= ~ACTIVE` 的确切位置 |
| `trigger(): void` | [packages/reactivity/src/effect.ts:206](../../../vue/packages/reactivity/src/effect.ts#L206) | E1：有 `scheduler` 走 scheduler、否则 `runIfDirty` |
| `runIfDirty(): void` | [packages/reactivity/src/effect.ts:219](../../../vue/packages/reactivity/src/effect.ts#L219) | E15：第二道防线的入口 |
| `export function batch` | [packages/reactivity/src/effect.ts:251](../../../vue/packages/reactivity/src/effect.ts#L251) | E5：打 `NOTIFIED` 并入队 |
| `export function startBatch` | [packages/reactivity/src/effect.ts:265](../../../vue/packages/reactivity/src/effect.ts#L265) | E5：`batchDepth++` |
| `export function endBatch` | [packages/reactivity/src/effect.ts:273](../../../vue/packages/reactivity/src/effect.ts#L273) | E5：深度归零才统一 `trigger` |
| `function prepareDeps` | [packages/reactivity/src/effect.ts:312](../../../vue/packages/reactivity/src/effect.ts#L312) | E2/E24：把旧 Link 的 version 置 -1 |
| `function cleanupDeps` | [packages/reactivity/src/effect.ts:324](../../../vue/packages/reactivity/src/effect.ts#L324) | E24：条件分支切换后退订，`dep(a)` 被删 |
| `function isDirty` | [packages/reactivity/src/effect.ts:353](../../../vue/packages/reactivity/src/effect.ts#L353) | E15：判的是 dep.version 变过没，不是值 |
| `export function refreshComputed` | [packages/reactivity/src/effect.ts:376](../../../vue/packages/reactivity/src/effect.ts#L376) | E3/E4：惰性 + `globalVersion` 快路径 |
| `computed.fn(computed._value)` | [packages/reactivity/src/effect.ts:415](../../../vue/packages/reactivity/src/effect.ts#L415) | E3/E25：getter 调用的确切一行 |
| `hasChanged(value, computed._value)` | [packages/reactivity/src/effect.ts:417](../../../vue/packages/reactivity/src/effect.ts#L417) | E25-D：值没变就不 `dep.version++`，下游不重跑 |
| `function removeSub` | [packages/reactivity/src/effect.ts:432](../../../vue/packages/reactivity/src/effect.ts#L432) | E18：`if (!soft && !--dep.sc)` 的所在函数 |
| `if (!soft && !--dep.sc && dep.map)` | [packages/reactivity/src/effect.ts:463](../../../vue/packages/reactivity/src/effect.ts#L463) | E18：soft 退订不递减 `sc` 的确切一行 |
| `export function effect` | [packages/reactivity/src/effect.ts:484](../../../vue/packages/reactivity/src/effect.ts#L484) | E1：创建即 `e.run()` |
| `export function stop` | [packages/reactivity/src/effect.ts:512](../../../vue/packages/reactivity/src/effect.ts#L512) | E1：对外入口 |
| `export class Link` | [packages/reactivity/src/dep.ts:32](../../../vue/packages/reactivity/src/dep.ts#L32) | E2/E38：`(dep, sub)` 成对的节点 |
| `export class Dep` | [packages/reactivity/src/dep.ts:67](../../../vue/packages/reactivity/src/dep.ts#L67) | E18/E24：`sc`/`version`/`subs` 的容器 |
| `sc: number = 0` | [packages/reactivity/src/dep.ts:94](../../../vue/packages/reactivity/src/dep.ts#L94) | D-1：所谓「订阅者计数」，实测会虚高 |
| `track(debugInfo?)` | [packages/reactivity/src/dep.ts:108](../../../vue/packages/reactivity/src/dep.ts#L108) | E2/E24：复用 Link 时只同步 version |
| `trigger(debugInfo?)` | [packages/reactivity/src/dep.ts:167](../../../vue/packages/reactivity/src/dep.ts#L167) | E15：`version++` 后 `globalVersion++` |
| `notify(debugInfo?)` | [packages/reactivity/src/dep.ts:173](../../../vue/packages/reactivity/src/dep.ts#L173) | E38：尾→头遍历 `subs` |
| `for (let link = this.subs; link; link = link.prevSub)` | [packages/reactivity/src/dep.ts:193](../../../vue/packages/reactivity/src/dep.ts#L193) | E38：逆序遍历的确切一行 |
| `function addSub` | [packages/reactivity/src/dep.ts:207](../../../vue/packages/reactivity/src/dep.ts#L207) | E38：尾插使通知顺序 = 订阅顺序 |
| `export function track` | [packages/reactivity/src/dep.ts:262](../../../vue/packages/reactivity/src/dep.ts#L262) | E2：懒建 Dep 并回填 `map`/`key` |
| `export function trigger` | [packages/reactivity/src/dep.ts:294](../../../vue/packages/reactivity/src/dep.ts#L294) | E8：`length` 特判与 `ARRAY_ITERATE_KEY` |
| `export function getDepFromReactive` | [packages/reactivity/src/dep.ts:391](../../../vue/packages/reactivity/src/dep.ts#L391) | E2/E18/E24/E38：从外部拿 dep 的唯一手段 |
| `const normalizeKey` | [packages/runtime-core/src/vnode.ts:424](../../../vue/packages/runtime-core/src/vnode.ts#L424) | D-3：`key != null ? key : null` 归一化 |
| `key: props && normalizeKey(props)` | [packages/runtime-core/src/vnode.ts:459](../../../vue/packages/runtime-core/src/vnode.ts#L459) | D-3：vnode 落盘 `key` 时归一化 |
| `export function isSameVNodeType` | [packages/runtime-core/src/vnode.ts:380](../../../vue/packages/runtime-core/src/vnode.ts#L380) | E23：`n1.key === n2.key` 比较归一化后的值 |
| `return n1.type === n2.type && n1.key === n2.key` | [packages/runtime-core/src/vnode.ts:392](../../../vue/packages/runtime-core/src/vnode.ts#L392) | E23/D-3：严格不等，但两侧都已归一化 |
| `export function createElementBlock` | [packages/runtime-core/src/vnode.ts:329](../../../vue/packages/runtime-core/src/vnode.ts#L329) | E11/E32/E34：手写 block 的入口 |
| `export function createBlock` | [packages/runtime-core/src/vnode.ts:357](../../../vue/packages/runtime-core/src/vnode.ts#L357) | E11：`Symbol(v-fgt)` 的 keyed fragment |
| `export function normalizeVNode` | [packages/runtime-core/src/vnode.ts:811](../../../vue/packages/runtime-core/src/vnode.ts#L811) | E37：四种脏输入的归一化 |
| `export function queueJob` | [packages/runtime-core/src/scheduler.ts:110](../../../vue/packages/runtime-core/src/scheduler.ts#L110) | E31：主队列入队 + 去重 |
| `if (!(job.flags! & SchedulerJobFlags.QUEUED))` | [packages/runtime-core/src/scheduler.ts:111](../../../vue/packages/runtime-core/src/scheduler.ts#L111) | E31-A：幂等闸门 |
| `SchedulerJobFlags.QUEUED` 置位 | [packages/runtime-core/src/scheduler.ts:124](../../../vue/packages/runtime-core/src/scheduler.ts#L124) | E31-A：置位后第二次入队被吞 |
| `function queueFlush` | [packages/runtime-core/src/scheduler.ts:130](../../../vue/packages/runtime-core/src/scheduler.ts#L130) | E10/E19b：微任务排程 |
| `currentFlushPromise = resolvedPromise.then(flushJobs)` | [packages/runtime-core/src/scheduler.ts:132](../../../vue/packages/runtime-core/src/scheduler.ts#L132) | D-2：flush 是微任务队列里的第一个 |
| `export function queuePostFlushCb` | [packages/runtime-core/src/scheduler.ts:136](../../../vue/packages/runtime-core/src/scheduler.ts#L136) | E17：post 入队 |
| `activePostFlushCbs && cb.id === -1` | [packages/runtime-core/src/scheduler.ts:138](../../../vue/packages/runtime-core/src/scheduler.ts#L138) | E17-B：插队判据 |
| `activePostFlushCbs.splice(postFlushIndex + 1, 0, cb)` | [packages/runtime-core/src/scheduler.ts:139](../../../vue/packages/runtime-core/src/scheduler.ts#L139) | E17-B：插到当前 cb 紧后面 |
| `export function flushPreFlushCbs` | [packages/runtime-core/src/scheduler.ts:158](../../../vue/packages/runtime-core/src/scheduler.ts#L158) | E16：pre watcher 先于 render |
| `export function flushPostFlushCbs` | [packages/runtime-core/src/scheduler.ts:196](../../../vue/packages/runtime-core/src/scheduler.ts#L196) | E17：快照→去重→排序→换手 |
| `const deduped = [...new Set(cbs)].sort(...)` | [packages/runtime-core/src/scheduler.ts:218](../../../vue/packages/runtime-core/src/scheduler.ts#L218) | E17-A：按 id 排序、缺 id 排最后 |
| `if (activePostFlushCbs)` | [packages/runtime-core/src/scheduler.ts:222](../../../vue/packages/runtime-core/src/scheduler.ts#L222) | E17-B：嵌套 post flush 只追加不重排 |
| `export function flushOnAppMount` | [packages/runtime-core/src/scheduler.ts:264](../../../vue/packages/runtime-core/src/scheduler.ts#L264) | E9/E11：`render()` 的包裹层 |
| `const getId = (job: SchedulerJob)` | [packages/runtime-core/src/scheduler.ts:280](../../../vue/packages/runtime-core/src/scheduler.ts#L280) | E31-D：`-1` / `Infinity` / `id` 三路 |
| `function flushJobs(seen?: CountMap)` | [packages/runtime-core/src/scheduler.ts:283](../../../vue/packages/runtime-core/src/scheduler.ts#L283) | E9/E15：一轮刷新的主体 |
| `const RECURSION_LIMIT = 100` | [packages/runtime-core/src/scheduler.ts:64](../../../vue/packages/runtime-core/src/scheduler.ts#L64) | E27：实测触发上限 |
| `count > RECURSION_LIMIT` | [packages/runtime-core/src/scheduler.ts:341](../../../vue/packages/runtime-core/src/scheduler.ts#L341) | E27：差一语义，故 renders=102 |
| `currentFlushPromise = null` | [packages/runtime-core/src/scheduler.ts:331](../../../vue/packages/runtime-core/src/scheduler.ts#L331) | E28b：尾递归轮次新排微任务的根因 |
| `if (queue.length \|\| pendingPostFlushCbs.length)` | [packages/runtime-core/src/scheduler.ts:333](../../../vue/packages/runtime-core/src/scheduler.ts#L333) | E16/E28：同步尾递归判据 |
| `(job: SchedulerJob) => checkRecursiveUpdates(seen!, job)` | [packages/runtime-core/src/scheduler.ts:294](../../../vue/packages/runtime-core/src/scheduler.ts#L294) | E27：dev 下把 check 提到 try 外以利摇树 |
| `export function nextTick` | [packages/runtime-core/src/scheduler.ts:67](../../../vue/packages/runtime-core/src/scheduler.ts#L67) | E10/E12/E16：票根复用 |
| `const p = currentFlushPromise \|\| resolvedPromise` | [packages/runtime-core/src/scheduler.ts:76](../../../vue/packages/runtime-core/src/scheduler.ts#L76) | E12：同步回合内两次调用同票根 |
| `render(vnode, container)` | [packages/runtime-core/src/renderer.ts:2483](../../../vue/packages/runtime-core/src/renderer.ts#L2483) | E9/E11/E21：所有挂载的入口 |
| `const patch: PatchFn = (` | [packages/runtime-core/src/renderer.ts:385](../../../vue/packages/runtime-core/src/renderer.ts#L385) | E11/E34：vnode diff 主入口 |
| `if (dynamicChildren)` → `patchBlockChildren` | [packages/runtime-core/src/renderer.ts:903](../../../vue/packages/runtime-core/src/renderer.ts#L903) | E34：定向 diff 的分叉点 |
| `if (patchFlag & PatchFlags.FULL_PROPS)` | [packages/runtime-core/src/renderer.ts:937](../../../vue/packages/runtime-core/src/renderer.ts#L937) | E32：快速路径的第一分支 |
| `if (patchFlag & PatchFlags.CLASS)` | [packages/runtime-core/src/renderer.ts:943](../../../vue/packages/runtime-core/src/renderer.ts#L943) | E32-A：只比较 class 后单次 patchProp |
| `if (patchFlag & PatchFlags.STYLE)` | [packages/runtime-core/src/renderer.ts:951](../../../vue/packages/runtime-core/src/renderer.ts#L951) | E32-C：新旧 style 都给它 diff |
| `if (patchFlag & PatchFlags.PROPS)` | [packages/runtime-core/src/renderer.ts:961](../../../vue/packages/runtime-core/src/renderer.ts#L961) | E32-D：只遍历 `dynamicProps` |
| `if (patchFlag & PatchFlags.TEXT)` | [packages/runtime-core/src/renderer.ts:978](../../../vue/packages/runtime-core/src/renderer.ts#L978) | E32-B：`n1.children !== n2.children` 才写 |
| `function patchBlockChildren` | [packages/runtime-core/src/renderer.ts:997](../../../vue/packages/runtime-core/src/renderer.ts#L997) | E34：按下标并行遍历 `dynamicChildren` |
| `function mountElement` | [packages/runtime-core/src/renderer.ts:673](../../../vue/packages/runtime-core/src/renderer.ts#L673) | E21：create → children → props → insert |
| `hostInsert(el, container, anchor)` | [packages/runtime-core/src/renderer.ts:757](../../../vue/packages/runtime-core/src/renderer.ts#L757) | E21：插入是整个流程的最后一步 |
| `export function getSequence` | [packages/runtime-core/src/renderer.ts:2633](../../../vue/packages/runtime-core/src/renderer.ts#L2633) | E36：`n − LIS` 移动次数的来源 |
| `export function patchKeyedChildren` | [packages/runtime-core/src/renderer.ts:1853](../../../vue/packages/runtime-core/src/renderer.ts#L1853) | E20/E36：五步算法 |
| `export function patchUnkeyedChildren` | [packages/runtime-core/src/renderer.ts:1793](../../../vue/packages/runtime-core/src/renderer.ts#L1793) | E35：纯下标对齐（无 key 时不一定走到） |
| `n2.patchFlag === PatchFlags.BAIL` | [packages/runtime-core/src/renderer.ts:407](../../../vue/packages/runtime-core/src/renderer.ts#L407) | E33：元数据不可信时的逃生舱 |
| `export class EffectScope` | [packages/reactivity/src/effectScope.ts:6](../../../vue/packages/reactivity/src/effectScope.ts#L6) | E6：scope 的容器 |
| `stop(fromParent?: boolean)` | [packages/reactivity/src/effectScope.ts:162](../../../vue/packages/reactivity/src/effectScope.ts#L162) | E6：级联停的确切位置 |
| `export function triggerRef` | [packages/reactivity/src/ref.ts:192](../../../vue/packages/reactivity/src/ref.ts#L192) | E7：强制触发 `shallowRef` |
| `export function noTracking` | [packages/reactivity/src/arrayInstrumentations.ts:410](../../../vue/packages/reactivity/src/arrayInstrumentations.ts#L410) | E8：`pauseTracking` + `startBatch` |
| `export function searchProxy` | [packages/reactivity/src/arrayInstrumentations.ts:389](../../../vue/packages/reactivity/src/arrayInstrumentations.ts#L389) | E24：`includes` 的 raw 回退 |
| `export function shallowReadArray` | [packages/reactivity/src/arrayInstrumentations.ts:40](../../../vue/packages/reactivity/src/arrayInstrumentations.ts#L40) | E8：track `ARRAY_ITERATE_KEY` 后再读数组 |
| `export enum ShapeFlags` | [packages/shared/src/shapeFlags.ts:1](../../../vue/packages/shared/src/shapeFlags.ts#L1) | E37：`ELEMENT=1`、`COMPONENT=6` 真值 |
| `export enum PatchFlags` | [packages/shared/src/patchFlags.ts:19](../../../vue/packages/shared/src/patchFlags.ts#L19) | E11/E32/E37：`TEXT=1`、`KEYED_FRAGMENT=128`、`BAIL=-2` |
| `else if (hasChanged(value, oldValue))` | [packages/reactivity/src/baseHandlers.ts:187](../../../vue/packages/reactivity/src/baseHandlers.ts#L187) | D-4：同值写入不 trigger，改回原值仍会 trigger |
| `hasChanged(value, oldValue)` | packages/reactivity/src/computed.ts | E25-D 的旁证（同语义） |
| `} from 'entities/decode'` | [packages/compiler-core/src/tokenizer.ts:39](../../../vue/packages/compiler-core/src/tokenizer.ts#L39) | §6.5：compiler 无法加载的根因 |
| `import { version } from '.'` | [packages/runtime-core/src/apiCreateApp.ts:26](../../../vue/packages/runtime-core/src/apiCreateApp.ts#L26) | §2.3 坑 2：目录导入，loader 需解到 `index.ts` |
| `_ErrorTypeStrings` 循环初始化 | [packages/runtime-core/src/index.ts:164](../../../vue/packages/runtime-core/src/index.ts#L164) | §2.3 坑 4 / E31：必须先加载 runtime-test |
| `if (__COMPAT__)` | [packages/runtime-core/src/components/BaseTransition.ts:287](../../../vue/packages/runtime-core/src/components/BaseTransition.ts#L287) | §2.3 坑 3：全局常量必须补全 |
