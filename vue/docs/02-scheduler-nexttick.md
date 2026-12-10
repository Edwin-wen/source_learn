---
doc_id: FLOW-02
title: 调度器与 nextTick（三级队列、job 去重与父子排序、微任务时机）
owner: vue-sched
status: done
confidence: high
repo: /home/edwin/SourceCode/vue
version: 3.5.47
commit: 5cef53d1a8de26cde91e4d2ee0ac26104875679e
scope_in:
  - "queueJob / queueFlush / flushJobs / checkRecursiveUpdates（递归上限 100）"
  - "job 去重（SchedulerJobFlags.QUEUED）与 DISPOSED / ALLOW_RECURSE 的置位与清除"
  - "findInsertionIndex 的二分插入与父先于子的顺序保证"
  - "pre 队列（flushPreFlushCbs）与 post 队列（queuePostFlushCb / flushPostFlushCbs）"
  - "nextTick 的三种重载与 currentFlushPromise 复用语义"
  - "flushOnAppMount 与 minUid 的刷新范围控制"
  - "SchedulerJobFlags 六位枚举与微任务时机（Promise.then）"
scope_out:
  - "谁调用 queueJob（instance.update / effect.scheduler）→ FLOW-04"
  - "Dep.notify / Subscriber.notify / batch 本身 → FLOW-01（本文只声明 in）"
  - "生命周期钩子为什么走 post 队列 → FLOW-05"
  - "patch / patchElement 的 DOM 细节 → FLOW-04 / FLOW-06"

entry_anchor: "queueJob @ packages/runtime-core/src/scheduler.ts:110"
exit_anchor: "flushJobs @ packages/runtime-core/src/scheduler.ts:283"

handoff:
  - peer: FLOW-01
    direction: in
    anchor_id: "H-REACT-TO-SCHED"
    from: "Dep.trigger → Dep.notify → Subscriber.notify → ReactiveEffect.trigger → effect.scheduler"
    to: "effect.scheduler 即 () => queueJob(job)（packages/runtime-core/src/renderer.ts:1654），job 在 scheduler.ts:110 入队"
  - peer: FLOW-04
    direction: out
    anchor_id: "H-SCHED-TO-RENDER"
    from: "flushJobs 按 id 顺序 callWithErrorHandling(job)（packages/runtime-core/src/scheduler.ts:307），job 是 effect.runIfDirty.bind(effect)"
    to: "runIfDirty 通过 isDirty 后走 effect.run → componentUpdateFn → patch(prevTree, nextTree)"

open_questions:
  - "任务书 scope_in 列出的 invalidateJob 与 queuePreFlushCb、activePreFlushCbs 快照 + copies 循环，在 3.5.47 全树 grep 均无命中（packages/*/src 与 __tests__ 皆无）。本版用「DISPOSED 位 + flushJobs 跳过」替代 invalidateJob，pre job 与 main job 共用同一个 queue 数组、仅靠 PRE 位区分。疑似任务书按旧版本描述，已按本树实况书写。"
  - "flushOnAppMount 的引入版本未在仓库 CHANGELOG.md 中直接定位；唯一可对上的记录是 CHANGELOG.md:120 的「only flush jobs queued by the root render itself（#15757，closes #6728）」，是否即同一提交未逐行核对 commit diff。"
  - "flushJobs 尾部递归前已把 currentFlushPromise 置 null（scheduler.ts:331 → :334），据 :132 的判空逻辑，尾部这一轮里新入队的 job 会再排一个微任务；该微任务跑到时队列已空、应为无害空转，但未用实验证实。"
  - "『post cb 的 id === -1 插队』（scheduler.ts:138）在本树只有 rendererTemplateRef.ts:196 一处生产者，是否为 #10003 之外的通用契约未在文档/注释中找到说明，仅由 __tests__/scheduler.spec.ts:888 的用例反推。"
---

## 1. 一句话总览

一次 `ref.value++` 不会立刻重渲染：它经 FLOW-01 的 `Dep.notify` 走到 `effect.scheduler = () => queueJob(job)`（[`packages/runtime-core/src/renderer.ts:1654`](../../../vue/packages/runtime-core/src/renderer.ts#L1654)），job 被塞进一个 **按 `id` 升序维护的模块级数组** `queue`（[`packages/runtime-core/src/scheduler.ts:54`](../../../vue/packages/runtime-core/src/scheduler.ts#L54)）， 并借 `resolvedPromise.then(flushJobs)`（`:132`）把整轮刷新推迟到**本轮同步代码结束后的第一个微任务**； `flushJobs`（`:283`）在该微任务里顺序执行 main 队列、再 `flushPostFlushCbs`（`:329`）跑 post 队列， 执行完若两个队列又非空就**同步尾递归**再来一轮（`:333`–`:334`）。

四条容易被老文章写错、在本树必须成立的事实：

1. **去重有两道闸门，不是一道**。第一道是 `SchedulerJobFlags.QUEUED` 位（`:111`）；第二道是 job 本体为
`effect.runIfDirty.bind(effect)`（[`packages/runtime-core/src/renderer.ts:1651`](../../../vue/packages/runtime-core/src/renderer.ts#L1651)），出队时还要过 `isDirty`（[`packages/reactivity/src/effect.ts:353`](../../../vue/packages/reactivity/src/effect.ts#L353)）——已不脏的 effect 空跑返回、不碰 DOM。
2. **没有「三级队列」三个数组**。pre job 与 main job 共用同一个 `queue`，只靠 `PRE` 位（`:7`）区分；
独立数组只有 post 的 `pendingPostFlushCbs` / `activePostFlushCbs`（`:57`、`:58`）。
3. **`nextTick` 不是 `Promise.resolve().then()` 的语法糖**，它是 `currentFlushPromise || resolvedPromise`
（`:76`）——flush 进行中拿到的是「这一轮 flush 的 promise」。
4. **`flushOnAppMount`（`:264`）是 `render()` 的专用包裹**（[`packages/runtime-core/src/renderer.ts:2493`](../../../vue/packages/runtime-core/src/renderer.ts#L2493)），
用 `minUid` 把刷新范围限制在「本次 root render/卸载所创建的那些组件」。

## 2. 时序图

```mermaid
flowchart TD
    A["ref.value++ / reactive set"] --> B["Dep.trigger → Dep.notify<br/>FLOW-01 出口"]
    B --> C["Subscriber.notify → batch(this)<br/>effect.ts:150"]
    C --> D["endBatch 深度归零<br/>effect.ts:273"]
    D --> E["ReactiveEffect.trigger<br/>effect.ts:206"]
    E --> F["effect.scheduler()<br/>effect.ts:210"]
    F --> G["() => queueJob(job)<br/>renderer.ts:1654"]
    G --> H{"job.flags & QUEUED ?<br/>scheduler.ts:111"}
    H -- "已置位" --> H2["直接返回，重复入队被吞掉"]
    H -- "未置位" --> I["getId(job) 取 id → 尾插或 splice 插入<br/>scheduler.ts:112-122"]
    I --> J["job.flags |= QUEUED<br/>scheduler.ts:124"]
    J --> K["queueFlush()<br/>scheduler.ts:130"]
    K --> L{"currentFlushPromise 已存在?<br/>scheduler.ts:131"}
    L -- "是" --> L2["不再排微任务，等当前轮收尾"]
    L -- "否" --> M["currentFlushPromise =<br/>resolvedPromise.then(flushJobs)<br/>scheduler.ts:132"]
    M --> N["【微任务边界】本轮同步代码全部执行完"]
    N --> O["flushJobs 进入<br/>scheduler.ts:283"]
    O --> P["main 队列 for 循环<br/>scheduler.ts:298"]
    P --> Q{"DISPOSED ? checkRecursiveUpdates ?"}
    Q -- "跳过" --> P
    Q -- "执行" --> R["callWithErrorHandling(job)<br/>scheduler.ts:307"]
    R --> S["runIfDirty → isDirty ?<br/>effect.ts:219 / :353"]
    S --> T["effect.run → componentUpdateFn → patch<br/>进 FLOW-04"]
    T --> P
    P -- "队列耗尽" --> U["flushIndex = -1; queue.length = 0<br/>scheduler.ts:326-327"]
    U --> V["flushPostFlushCbs(seen)<br/>scheduler.ts:329"]
    V --> W["pendingPostFlushCbs → deduped 排序 → activePostFlushCbs<br/>scheduler.ts:204-229"]
    W --> X["逐个 cb()（mounted / updated / ref / unmounted）<br/>scheduler.ts:246"]
    X --> Y["currentFlushPromise = null<br/>scheduler.ts:331"]
    Y --> Z{"queue.length || pendingPostFlushCbs.length ?<br/>scheduler.ts:333"}
    Z -- "还有" --> O
    Z -- "都没有" --> END["一轮结束，Promise resolve → nextTick 等待者被唤醒"]
```

上图中 `flushPreFlushCbs` 没有独立阶段，因为它**不参与** `flushJobs` 的常规路径：pre job 本来就躺在 `queue` 里、且被 `findInsertionIndex` 排到同 id 的 update job 之前（`:97`–`:100`），随 main 循环一起执行。 它只在两个「队列之外」的场合被显式调用：`flushOnAppMount`（`:273`）与 `updateComponentPreRender` （[`packages/runtime-core/src/renderer.ts:1687`](../../../vue/packages/runtime-core/src/renderer.ts#L1687)，props 变更可能在队列之外触发 pre watcher）。

## 3. 分阶段详解

### 3.1 阶段一：入队与去重（必答 1）

**做什么**：`queueJob` 只做三件事——查重、按 id 定位插入点、置位并安排微任务。

**关键代码**：`queueJob`（[`packages/runtime-core/src/scheduler.ts:110`](../../../vue/packages/runtime-core/src/scheduler.ts#L110)）。第一行就是闸门 `if (!(job.flags! & SchedulerJobFlags.QUEUED))`（`:111`），命中即整个函数返回。 `getId(job)`（`:112` 调用，定义在 `:280`）对 `id == null` 的 job 返回 `-1`（带 PRE）或 `Infinity`（不带 PRE）。 随后是**尾插快路径**：`!lastJob` 或「非 PRE 且 `jobId >= getId(lastJob)`」时 `queue.push(job)`（`:119`）， 否则才付出二分代价 `queue.splice(findInsertionIndex(jobId), 0, job)`（`:121`）。 最后 `job.flags! |= QUEUED`（`:124`）并 `queueFlush()`（`:126`）。

**为什么这样设计**：`QUEUED` 位是「已在队列排队」的唯一权威标记，让 `queueJob` 变成幂等操作—— 一次同步块里被 10 个 dep 各通知一次也只入队一次。该位**执行前后分两次清**（见 3.5）， 因为 `ALLOW_RECURSE` 的 job 需要能在执行中途合法地再排自己一次。

**六个 bit 的用途**（枚举在 `:5`，本树共六位，不是老版本的四个）：

| bit | 值 | 位置 | 谁置位 | 语义 |
| --- | --- | --- | --- | --- |
| `QUEUED` | `1<<0` | `:6` | `queueJob:124`、`queuePostFlushCb:142` | 已在队列中，去重闸门 |
| `PRE` | `1<<1` | `:7` | [`apiWatch.ts:249`](../../../vue/packages/runtime-core/src/apiWatch.ts#L249)（pre watcher） | pre 阶段执行，id 缺省按 `-1` 排最前 |
| `ALLOW_RECURSE` | `1<<2` | `:23` | `toggleRecurse`（[`renderer.ts:2561`](../../../vue/packages/runtime-core/src/renderer.ts#L2561)）、[`apiWatch.ts:246`](../../../vue/packages/runtime-core/src/apiWatch.ts#L246) | 允许执行中再次入队自己 |
| `DISPOSED` | `1<<3` | `:24` | `unmount`（[`renderer.ts:2420`](../../../vue/packages/runtime-core/src/renderer.ts#L2420)）、`invalidateMount`（[`renderer.ts:2687`](../../../vue/packages/runtime-core/src/renderer.ts#L2687)） | 出队时直接跳过，等效「撤销排队」 |
| `REQUEUE_ON_SUSPENSE_DISCARD` | `1<<4` | `:29` | [`Suspense.ts:952`](../../../vue/packages/runtime-core/src/components/Suspense.ts#L952)、[`renderer.ts:2447`](../../../vue/packages/runtime-core/src/renderer.ts#L2447) | Suspense 丢弃 pending 分支时重新入队 |
| `FLUSH_ON_SUSPENSE_RESOLVE` | `1<<5` | `:34` | [`Suspense.ts:953`](../../../vue/packages/runtime-core/src/components/Suspense.ts#L953)、[`renderer.ts:1534`](../../../vue/packages/runtime-core/src/renderer.ts#L1534) | 边界 resolve 时立刻入队 |

**关于 `invalidateJob`（必答 1 的修正）**：本树**没有** `invalidateJob`（`grep -rn "invalidateJob" packages/*/src` 零命中）。等价的「反悔」由 `DISPOSED` 位承担：`unmount` 时 `job.flags! |= SchedulerJobFlags.DISPOSED`（[`packages/runtime-core/src/renderer.ts:2420`](../../../vue/packages/runtime-core/src/renderer.ts#L2420)）， `flushJobs` 的循环条件 `!(job.flags! & SchedulerJobFlags.DISPOSED)`（[`scheduler.ts:300`](../../../vue/packages/runtime-core/src/scheduler.ts#L300)）直接跳过。 省掉一次队列扫描，代价是废弃 job 占槽位到本轮结束。

### 3.2 阶段二：微任务安排（必答 2、必答 8）

**做什么**：`queueFlush`（`:130`）只在没有进行中的 flush 时排一次微任务。

**关键代码**：`if (!currentFlushPromise) { currentFlushPromise = resolvedPromise.then(flushJobs) }` （`:131`–`:133`）。`resolvedPromise` 是模块级的 `Promise.resolve()`（`:61`），**只创建一次、反复复用**。

**为什么只置一次**：一整轮同步执行里会有几十次 `queueJob`，若每次都 `Promise.then` 就排了几十个微任务。 `currentFlushPromise` 非空即代表「已有一轮 flush 在路上」，后续入队只需改数组、复用同一张票。 它在 `flushJobs` 的 `finally` 里被置回 `null`（`:331`），下一轮才重新开票。

**flush 期间再有新 job，谁负责再刷**：两条路，都不靠 `queueFlush`。

- **job 内新入队的**：`for (flushIndex = 0; flushIndex < queue.length; flushIndex++)`（`:298`）
每次迭代重读 `queue.length`，`push` 到尾部的新 job 在同一轮被顺带执行；而 `findInsertionIndex` 从 `flushIndex + 1` 起算（`:90`），保证新插入的 job 不会落进「已执行区」。
- **post 阶段新入队的**：`queue.length = 0`（`:327`）之后 main 队列已空，post cb 里再 `queueJob`
就是往空数组里塞，此时靠 `finally` 末尾的 `if (queue.length || pendingPostFlushCbs.length) flushJobs(seen)` （`:333`–`:334`）**同步再跑一轮**，不额外消耗微任务。

**为什么是 `Promise.then` 而不是 `queueMicrotask` / `MutationObserver`**（scope_in 末条）： `nextTick` 必须把「这一轮 flush 完成」暴露成一个**可 await 的 promise**（`:76`），而 `queueMicrotask` 只接受回调、不返回可等待句柄，`MutationObserver` 是 DOM API——`scheduler.ts` 住在 `runtime-core`， 要同时服务 `runtime-dom`、`runtime-test`、SSR 与自定义 renderer，不能在模块级引用任何 DOM 符号。 用一张预建 promise 当票根，既拿到微任务时机又拿到 promise 语义。

### 3.3 阶段三：队列分层（必答 5）

**做什么**：按「必须早于渲染」「必须晚于渲染」把 job 分流，中间的主队列就是组件 update 本身。

**关键代码与真相**：

- **pre**：`flushPreFlushCbs`（`:158`）**不是**独立数组的操作。它线性扫 `queue`（`:169`），
只处理 `cb.flags! & PRE` 的（`:171`），命中后 `queue.splice(i, 1)`（`:181`）**从主队列摘掉**再立刻 `cb()`（`:188`）。pre job 的生命周期就是「排队等 flush → 在 flush 里被提前拎出来执行」。 **本树没有** `activePreFlushCbs` 快照与 `copies` 循环（`grep -rn "activePreFlushCbs" packages/*/src` 零命中）；取而代之的是 `i = instance ? i - 1 : flushIndex`（`:184`）——摘掉元素后回退游标， 让「刚被 pre job 插到前面去的、id 更小的 job」不被跳过（`:182`–`:183`）。
- **main**：`queue` + `flushJobs`（`:54`、`:283`）。
- **post**：`queuePostFlushCb`（`:136`）写入 `pendingPostFlushCbs`（`:141`）并置 `QUEUED`（`:142`）。
`flushPostFlushCbs`（`:196`）做「快照 → 去重 → 排序 → 换手」：`deduped = [...new Set(cbs)].sort(...)` （`:218`）后 `activePostFlushCbs = deduped`（`:229`）。post cb 的 `id` 决定顺序，缺 id 按 `Infinity` 排最后（`:281`），所以 mounted 钩子天然在同批 ref 回调之后。

**嵌套规则（必答 5 后半）**：post flush 期间又触发 `flushPostFlushCbs` 时走 `if (activePostFlushCbs)` 分支（`:222`）——**不递归、不重排**，只把新 cb `push` 进正在跑的数组（`:223`–`:225`）然后返回。 外层 `for` 用 `postFlushIndex < activePostFlushCbs.length`（`:236`），追加的元素被同一循环顺带执行， 且**保持追加顺序而非 id 顺序**。这正是 `CHANGELOG.md:730`「job ordering when the post queue is flushing（#12090）」修掉的问题。

**`id === -1` 插队（[`scheduler.ts:138`](../../../vue/packages/runtime-core/src/scheduler.ts#L138)）**：`if (activePostFlushCbs && cb.id === -1)` 时把 cb `splice(postFlushIndex + 1, 0, cb)`（`:139`）插到**当前 cb 的紧后面**，抢在剩余数组之前执行。 生产者只有模板 ref：`job.id = -1`（[`packages/runtime-core/src/rendererTemplateRef.ts:196`](../../../vue/packages/runtime-core/src/rendererTemplateRef.ts#L196)）， 语义是「ref 赋值要插队到同一轮 post 队列最前面」。[`__tests__/scheduler.spec.ts:888`](../../../vue/packages/runtime-core/__tests__/scheduler.spec.ts#L888) 的 `nested flushPostFlushCbs` 用例把它固化成了契约：断言 `['cb2', 'cb1']`——带 `-1` 的先跑。

### 3.4 阶段四：排序与父子顺序（必答 3）

**做什么**：用 `id` 升序保证「父组件先于子组件更新」「被父更新卸载掉的子组件可以跳过」。

**关键代码**：注释直接把设计动机写在 `findInsertionIndex` 上方（`:80`–`:88`）。实现是**二分插入**： `start = flushIndex + 1`（`:90`，跳过已执行区）、`end = queue.length`（`:91`）、 `middle = (start + end) >>> 1`（`:94`）。比较键是 `getId(middleJob)`（`:96`）， 判断 `middleJobId < id || (middleJobId === id && (middleJob.flags! & PRE))`（`:97`–`:99`）—— **同 id 时把 PRE job 排在 update job 之前**，这正是 pre watcher「先于所属组件渲染」的落点。

**`id` 是谁赋的**：组件 job 在 `setupRenderEffect` 里 `job.id = instance.uid` （[`packages/runtime-core/src/renderer.ts:1653`](../../../vue/packages/runtime-core/src/renderer.ts#L1653)），而 `instance.uid` 来自 `createComponentInstance` 的 `uid: uid++`（[`packages/runtime-core/src/component.ts:629`](../../../vue/packages/runtime-core/src/component.ts#L629)，模块级计数器 `:612`）。父组件先创建 ⇒ uid 更小 ⇒ 更早执行。pre watcher 拿的是**同一个值**（[`packages/runtime-core/src/apiWatch.ts:250`](../../../vue/packages/runtime-core/src/apiWatch.ts#L250)， PRE 位在 `:249`），所以它和所属组件的 update 同 id、靠 PRE 位抢在前面。

**未赋 id 的 job 排在哪**：`getId`（`:280`）给出 `-1`（带 PRE）或 `Infinity`（不带 PRE）—— 带 PRE 的排最前，不带的排最后。[`__tests__/scheduler.spec.ts:508`](../../../vue/packages/runtime-core/__tests__/scheduler.spec.ts#L508) 的 `sort job based on id` 用例 把最终顺序固化为 `['job5', 'job3', 'job4', 'job2', 'job1']`。

**为什么第一条注释能成立**：`id` 单调递增且父 < 子，所以「父先执行」不需要任何树遍历，一次二分即可。 副作用是**卸载跳过**：父组件 patch 时卸载了子组件，会给子 job 打 `DISPOSED`（[`renderer.ts:2420`](../../../vue/packages/runtime-core/src/renderer.ts#L2420)）， 轮到它时 `:300` 直接跳过——不需要把它从队列里删掉。

### 3.5 阶段五：递归保护与错误处理（必答 6）

**做什么**：dev 下统计每个 job 在本轮里被执行的次数，超阈值就报错并跳过。

**关键代码**：阈值 `const RECURSION_LIMIT = 100`（`:64`）；`checkRecursiveUpdates`（`:339`）读 `seen.get(fn) || 0`（`:340`），`if (count > RECURSION_LIMIT)`（`:341`）时拼出带组件名的消息并 `handleError(..., ErrorCodes.APP_ERROR_HANDLER)`（`:344`），返回 `true` 让调用方 `continue`； 否则 `seen.set(fn, count + 1)`（`:357`）。`seen` 是 `Map<SchedulerJob, number>`（`:65`）， 在 `flushJobs` 开头建一次（`:285`）、**尾递归时原样透传**（`:334`），所以跨多轮累计、不每轮清零。

**为什么把 `check` 提到 try 外面**（`:288`–`:295`）：注释明说 Rollup 对 try-catch 内的条件分支 默认不做 treeshaking，若把 `__DEV__ ? checkRecursiveUpdates : NOOP` 写在里面，整段警告代码会被留进 产物。抽成 `const check = __DEV__ ? ... : NOOP`（`:293`–`:295`）后，生产构建里 `check` 直接是 `NOOP`， `__DEV__` 由 [`rollup.config.js:205`](../../../vue/rollup.config.js#L205) 静态替换为 `false`，整块被摇掉；`seen` 的创建也被 `if (__DEV__)` （`:284`）包住。

**错误隔离**：job 执行统一走 `callWithErrorHandling(job, job.i, job.i ? COMPONENT_UPDATE : SCHEDULER)` （`:307`–`:311`），定义在 [`packages/runtime-core/src/errorHandling.ts:70`](../../../vue/packages/runtime-core/src/errorHandling.ts#L70)（try/catch → `handleError` `:112`）。 第二个参数 `job.i` 是组件实例（[`renderer.ts:1652`](../../../vue/packages/runtime-core/src/renderer.ts#L1652) 赋的 `job.i = instance`），决定错误能否被 `errorCaptured` 拦住；错误类型按有无实例二选一（[`errorHandling.ts:63`](../../../vue/packages/runtime-core/src/errorHandling.ts#L63)、`:64`）。 **一个 job 抛错不会中断整轮**，但 `finally`（`:317`）会把剩余 job 的 `QUEUED` 位全部清掉 （`:319`–`:324`）并清空队列。

### 3.6 阶段六：nextTick 语义（必答 4、必答 8）

**做什么**：`nextTick` 返回「本轮 flush 结束」的 promise，可选地把回调挂上去。

**关键代码**：三个重载声明在 `:67`–`:74`，实现在 `:75`–`:78`。核心两行： `const p = currentFlushPromise || resolvedPromise`（`:76`）； `return fn ? p.then(this ? fn.bind(this) : fn) : p`（`:77`）。公开导出在 [`packages/runtime-core/src/index.ts:62`](../../../vue/packages/runtime-core/src/index.ts#L62)，实例方法 `$nextTick` 在 [`packages/runtime-core/src/componentPublicInstance.ts:422`](../../../vue/packages/runtime-core/src/componentPublicInstance.ts#L422)。

**与 `Promise.resolve().then()` 的区别**：

| 场景 | `await nextTick()` | `await Promise.resolve()` |
| --- | --- | --- |
| 有 pending flush（刚改过状态） | 拿到 `currentFlushPromise`，续体排在 **flush 及其 post 阶段之后** | **实测：只 `await Promise.resolve()` 一次就能看到新 DOM**——`queueFlush` 排的是已在微任务队列里的第一个（`resolvedPromise` 早已 resolve），你的续体必在其后。见 FLOW-10 实验 E14 |
| 无 pending flush | `currentFlushPromise` 为 null，退化为 `resolvedPromise`，与 `Promise.resolve()` 等价（但少建一个 promise 对象） | 只等一个空微任务 |
| 在 flush 进行中（job 内部）调用 | `currentFlushPromise` 仍是被复用那个 promise，等到**整轮 flush 收尾（含 post）**才 resolve | 立刻，可能仍在 main 循环中间 |

**一次 `ref++` 到 DOM 更新要几个微任务 tick（必答 8）**：**同步代码结束后的第 1 个微任务**里 DOM 就更新了； `await nextTick()` 的续体落在**第 2 个**（若同步回合里还排了别的 `Promise.then`，会插在中间）。

调用序列（每跳对得上源码行）：

1. `ref.value++` → `MutableReactiveHandler.set` → `Dep.trigger` → `Dep.notify` → `sub.notify()`
（FLOW-01 段，[`packages/reactivity/src/effect.ts:150`](../../../vue/packages/reactivity/src/effect.ts#L150)）。
2. `batch(this)` → `endBatch`（`:273`）→ `(e as ReactiveEffect).trigger()`（`:300`）→
`this.scheduler()`（`:210`）→ `queueJob(job)`（[`renderer.ts:1654`](../../../vue/packages/runtime-core/src/renderer.ts#L1654)）。
3. `queueJob`：`QUEUED` 未置位 → 定位插入 → `queue.push` / `splice`（[`scheduler.ts:119`](../../../vue/packages/runtime-core/src/scheduler.ts#L119)/`:121`）→
置位（`:124`）→ `queueFlush()`（`:126`）→ `currentFlushPromise = resolvedPromise.then(flushJobs)`（`:132`）。
4. 同步回合继续执行完（用户代码全部跑完）。
5. **微任务 #1**：`flushJobs`（`:283`）→ main 循环（`:298`）→ `callWithErrorHandling(job)`（`:307`）→
`effect.runIfDirty`（[`effect.ts:219`](../../../vue/packages/reactivity/src/effect.ts#L219)）→ `isDirty` 为真（`:353`）→ `effect.run()` → `componentUpdateFn` → `patch(prevTree, nextTree)`（进 FLOW-04）→ **此处 DOM 已是新值**。
6. **同一微任务内**：`queue.length = 0`（`:327`）→ `flushPostFlushCbs(seen)`（`:329`）→
mounted/updated/模板 ref 等 post cb 执行 → `currentFlushPromise = null`（`:331`）。
7. **微任务 #2**：`nextTick()` 若在第 3 步之后、第 6 步之前被调用，返回的就是那个 promise，
其 `.then` 续体在这里执行——所以 `await nextTick()` 之后读到的一定是新 DOM。

实测佐证（`node /tmp/vue-probe/tick7.mjs`，只最小复刻 `queueFlush` 的 promise 复用逻辑， 不加载 Vue 源码）：

```
--- 只有 nextTick 时 ---
micro#1 flushJobs（DOM 在这一步更新）
micro#2 await nextTick() 之后
--- 无 pending flush 时 ---
micro#1 无 pending flush: await nextTick()
micro#2 await Promise.resolve()
```

要强调的是：**`nextTick` 不加 tick**。它没有额外排一个 `Promise.resolve().then()`， 只是把已存在的那张票返回给调用方复用（`:76`）。

### 3.7 阶段七：flushOnAppMount（必答 7）

**做什么**：`render(vnode, container)` 是「同步挂载/卸载 + 立刻把这件事引发的 job 刷完」的入口， `flushOnAppMount` 是那个「包裹 + 限定刷新范围」的壳。

**关键代码**：`flushOnAppMount(fn, minUid?)`（`:264`）。三件事： `if (isFlushing) { fn(); return }`（`:265`–`:268`）——已在 flush 里被重入时只执行 `fn`、不嵌套刷新； `const queued = minUid === undefined ? undefined : new Set(pendingPostFlushCbs)`（`:269`）——**先给现有 post 队列拍快照**，才能区分「我引发的」与「之前就排着的」；`fn()` 后 `isFlushing = true`（`:271`） 并在 `try/finally` 里 `flushPreFlushCbs(undefined, minUid)`（`:273`）+ `flushPostFlushCbs(undefined, queued, minUid)`（`:274`）。

**`minUid` 语义**：它是「本次操作负责的最小 uid」。调用点在 `render` （[`packages/runtime-core/src/renderer.ts:2487`](../../../vue/packages/runtime-core/src/renderer.ts#L2487)–`:2492`）：root 更新（`vnode && container._vnode`） 传 `undefined` = 全量刷新；首次挂载传 `vnode.component.uid`、卸载传 `getNextUid()`（`:2492`）。 两条过滤规则：

- `flushPreFlushCbs` 里 `minUid !== undefined && !(cb.id! >= minUid)` 就 `continue`（[`scheduler.ts:174`](../../../vue/packages/runtime-core/src/scheduler.ts#L174)）。
- `flushPostFlushCbs` 里 `minUid = 0`（默认值在 `:202`），`skip` 集合留住「不是本次产生的」cb：
`if (cb.i !== undefined ? !cb.i || cb.i.uid < minUid : skip.has(cb))` 就留在 `pendingPostFlushCbs`（`:211`）。

**为什么需要它**：`render()` 是同步 API，`app.mount()` 返回后用户期望 DOM 就绪、`mounted` 已触发。 但队列里可能还压着**别的**组件（另一个 app、或之前手动排的）的 job；无条件 `flushJobs` 会打乱其顺序。 `CHANGELOG.md:120` 记录了这个修复（#15757，closes #6728「only flush jobs queued by the root render itself」）， `:262`–`:263` 的注释总结了取舍：挂载/卸载只刷自己创建的组件，**root 更新仍然全刷**。

## 4. 关键数据结构 / 队列模型

### 4.1 四个容器 + 一个票根

| 名字 | 声明 | 类型 | 语义 |
| --- | --- | --- | --- |
| `queue` | [`scheduler.ts:54`](../../../vue/packages/runtime-core/src/scheduler.ts#L54) | `SchedulerJob[]` | main 队列，**pre job 也在这里**，按 `id` 升序 |
| `flushIndex` | [`scheduler.ts:55`](../../../vue/packages/runtime-core/src/scheduler.ts#L55) | `number` | main 循环游标；`-1` 表示不在 flush 中，二分起点靠它（`:90`） |
| `pendingPostFlushCbs` | [`scheduler.ts:57`](../../../vue/packages/runtime-core/src/scheduler.ts#L57) | `SchedulerJob[]` | post 待跑队列，可能含重复（数组入队时不去重，`:145`–`:153`） |
| `activePostFlushCbs` | [`scheduler.ts:58`](../../../vue/packages/runtime-core/src/scheduler.ts#L58) | `SchedulerJob[] \| null` | post 正在跑的**快照**，非 null 即「post flush 进行中」 |
| `postFlushIndex` | [`scheduler.ts:59`](../../../vue/packages/runtime-core/src/scheduler.ts#L59) | `number` | post 快照游标，`id === -1` 插队靠它定位（`:139`） |
| `currentFlushPromise` | [`scheduler.ts:62`](../../../vue/packages/runtime-core/src/scheduler.ts#L62) | `Promise<void> \| null` | 「本轮 flush 的票根」，既是去重标记也是 `nextTick` 的返回值 |
| `isFlushing` | [`scheduler.ts:254`](../../../vue/packages/runtime-core/src/scheduler.ts#L254) | `boolean` | 专供 `flushOnAppMount` 判重入，`flushJobs` 不碰它 |

### 4.2 状态转移

```mermaid
stateDiagram-v2
    [*] --> Idle
    Idle --> Scheduled : queueJob 置 QUEUED 且票根为空
    Scheduled --> FlushingMain : 微任务触发 flushJobs
    FlushingMain --> FlushingMain : 新 job 追加到队尾，同轮消化
    FlushingMain --> FlushingPost : 主循环耗尽，queue.length 置 0
    FlushingPost --> FlushingPost : post cb 再 queuePostFlushCb，合并进 active 数组
    FlushingPost --> Idle : 票根置 null 且两队列皆空
    FlushingPost --> FlushingMain : 两队列仍有内容，同步尾递归 flushJobs
    FlushingMain --> Idle : finally 清 QUEUED 并清空队列（异常路径）
    note right of Scheduled
        票根非空期间的 queueJob
        只改数组不排新微任务
    end note
    note right of FlushingPost
        activePostFlushCbs 非空时
        嵌套调用只追加不重排
    end note
```

### 4.3 一个 job 的 flag 生命周期（组件 update job）

```
创建时 flags 为 undefined（当 0 用，scheduler.ts:40-43）
  → toggleRecurse(instance, true)          renderer.ts:1658 → job.flags |= ALLOW_RECURSE（:2561）
  → queueJob                              scheduler.ts:124 → |= QUEUED
  → flushJobs 出队，执行前                  scheduler.ts:304-306 → 因 ALLOW_RECURSE 先清 QUEUED
  → job() 执行中又 queueJob 自己             :111 放行（QUEUED 已被清），可再排一次
  → 执行后                                 :312-314 → 非 ALLOW_RECURSE 才清 QUEUED
  → 组件卸载                               renderer.ts:2420 → |= DISPOSED
  → 之后任何一轮 flushJobs                 :300 → 跳过，不再执行
```

关键点：`ALLOW_RECURSE` 的 job **执行前就把 `QUEUED` 清掉**（`:304`–`:306`），这是「允许自我重入」的实现方式， 而不是绕过去重检查。所以「recursive jobs can only be queued once recursively」 （[`__tests__/scheduler.spec.ts:675`](../../../vue/packages/runtime-core/__tests__/scheduler.spec.ts#L675)）断言 `toHaveBeenCalledTimes(2)`：一次原始、一次重入，而不是无限。

## 5. 排查手段

### 5.1 机械手段：把入队点全列出来

```bash
cd /home/edwin/SourceCode/vue
grep -rn "queueJob\|queuePostFlushCb\|queuePostRenderEffect" packages/*/src --include=*.ts | grep -v __tests__
```

本树结果（去掉 import 行）落实为 9 个生产者，改任何调度行为前先确认命中哪个：

| 入队点 | 位置 | 典型症状 |
| --- | --- | --- |
| 组件渲染 effect | [`renderer.ts:1654`](../../../vue/packages/runtime-core/src/renderer.ts#L1654) | 主链路，最常见 |
| pre watcher | [`apiWatch.ts:236`](../../../vue/packages/runtime-core/src/apiWatch.ts#L236) | pre 回调在渲染前跑 |
| post watcher | [`apiWatch.ts:229`](../../../vue/packages/runtime-core/src/apiWatch.ts#L229) | 走 `queuePostRenderEffect` |
| `$forceUpdate` | [`componentPublicInstance.ts:420`](../../../vue/packages/runtime-core/src/componentPublicInstance.ts#L420) | 手动强制重渲染 |
| 模板 ref 赋值 | [`rendererTemplateRef.ts:196`](../../../vue/packages/runtime-core/src/rendererTemplateRef.ts#L196)（`id = -1`） | ref 回调插队 |
| 生命周期钩子 | [`renderer.ts:298`](../../../vue/packages/runtime-core/src/renderer.ts#L298)（dispatch 到 `:305` / `queuePostFlushCb`） | mounted/updated 在 post |
| Transition afterLeave | [`BaseTransition.ts:240`](../../../vue/packages/runtime-core/src/components/BaseTransition.ts#L240) | 离场结束后补一次更新 |
| HMR | [`hmr.ts:177`](../../../vue/packages/runtime-core/src/hmr.ts#L177) / `:200` | 开发期整树重载 |
| Suspense 缓冲释放 | [`Suspense.ts:1134`](../../../vue/packages/runtime-core/src/components/Suspense.ts#L1134) | pending 分支 resolve 时批量出队 |

### 5.2 三个症状 → 三段代码

- **组件重复渲染**：先看 `job.flags & QUEUED`（[`scheduler.ts:111`](../../../vue/packages/runtime-core/src/scheduler.ts#L111)）是否被别处提前清掉了。
自排场景查 `ALLOW_RECURSE`（`:304`–`:306`）；跨轮场景查 `isDirty` （[`packages/reactivity/src/effect.ts:353`](../../../vue/packages/reactivity/src/effect.ts#L353)）——如果 job 执行时 `isDirty` 为假， `runIfDirty`（`:219`）会直接返回、**不 patch**，此时「重复」是假象，实际是空跑。
- **更新顺序错乱**：打断点看 `findInsertionIndex` 的 `start`/`end`/`middleJobId`（[`scheduler.ts:90`](../../../vue/packages/runtime-core/src/scheduler.ts#L90)–`:107`），
并确认竞争双方 `job.id` 是否相等。id 相等且都带 PRE 时，插入点由 `:97`–`:100` 的 `(middleJobId === id && PRE)` 决定——这是同组件 pre watcher 与 update 的唯一区分手段。 post 侧顺序错乱则先看是否命中了 `activePostFlushCbs` 的非排序追加分支（`:222`–`:226`）。
- **`nextTick` 拿不到最新 DOM**：两种可能。① 在 post cb 之前就 await 了——post 阶段（`:329`）
在 main 之后但**在同一微任务内**，`await nextTick()` 的续体确实在它之后；② `currentFlushPromise` 被置 null 后（`:331`）再调 `nextTick`，拿到的是 `resolvedPromise`（`:76`），此时 flush 可能已经 在尾递归里又开了一轮（`:334`），需要额外 await 一次。

### 5.3 断点与观测点

- [`scheduler.ts:298`](../../../vue/packages/runtime-core/src/scheduler.ts#L298)：main 循环入口，`flushIndex` 与 `queue` 长度能看出「一轮里被追加了几次」。
- [`scheduler.ts:307`](../../../vue/packages/runtime-core/src/scheduler.ts#L307)：`callWithErrorHandling(job, ...)`，`job.i.uid` 就是组件身份，比打 `console.log` 可靠。
- [`scheduler.ts:333`](../../../vue/packages/runtime-core/src/scheduler.ts#L333)：尾递归判据，能抓到「post cb 里又改状态」引发的第二轮。
- [`scheduler.ts:222`](../../../vue/packages/runtime-core/src/scheduler.ts#L222)：post 队列重入分支，`#1947` 相关问题的唯一入口。
- 想在 dev 里看递归警告：把 `RECURSION_LIMIT`（`:64`）临时调小到 2 即可触发
`checkRecursiveUpdates`（`:339`）的 `handleError`（`:344`），消息里会带 `<组件名>`（`:343`、`:346`）。

### 5.4 本树实验约束

本树无 `node_modules`，**禁止 `pnpm install`**（契约第三节）。要跑实验只在 `/tmp/vue-probe/` 写临时脚本， 且 `packages/reactivity` 的裸导入需补后缀或用 `--experimental-transform-types`。 本文 3.6 的 tick 实测脚本只复刻了 `queueFlush` 的 promise 复用逻辑，**不加载 Vue 源码**， 所以它证明的是微任务语义、不是 Vue 的行为；Vue 侧的行为以源码行号为据。

## 6. 与其他流程的衔接

**`H-REACT-TO-SCHED`（in，来自 FLOW-01）**：本流程的入口只有一个——`effect.scheduler`。 FLOW-01 的出口链是 `Dep.trigger`（[`packages/reactivity/src/dep.ts:168`](../../../vue/packages/reactivity/src/dep.ts#L168)）→ `Dep.notify`（`:194`）→ `Subscriber.notify`（[`packages/reactivity/src/effect.ts:150`](../../../vue/packages/reactivity/src/effect.ts#L150)）→ `batch(this)` → `endBatch` 深度归零时 `trigger()`（`:300`）→ `this.scheduler()`（`:210`）。本侧在 [`renderer.ts:1654`](../../../vue/packages/runtime-core/src/renderer.ts#L1654) 把 `scheduler` 赋成 `() => queueJob(job)`，于是链条接到 [`scheduler.ts:110`](../../../vue/packages/runtime-core/src/scheduler.ts#L110)。**接口约定**：scheduler 是**零参数**调用（[`effect.ts:210`](../../../vue/packages/reactivity/src/effect.ts#L210) 无实参）， 所以组件侧必须闭包捕获 `job`；反过来看 `watch` 的 scheduler 带 `(job, isFirstRun)` （[`packages/reactivity/src/watch.ts:311`](../../../vue/packages/reactivity/src/watch.ts#L311)），那是 FLOW-05 的用法，不是本流程的入口。

**必须承接 FLOW-01 的两条已核实结论**：

1. 入队的是 `effect.runIfDirty.bind(effect)`（[`renderer.ts:1651`](../../../vue/packages/runtime-core/src/renderer.ts#L1651)），**不是** `effect.run`。
2. 因此 `isDirty`（[`packages/reactivity/src/effect.ts:353`](../../../vue/packages/reactivity/src/effect.ts#L353)）是**队列去重之外的第二道防线**。
`QUEUED` 位（[`scheduler.ts:111`](../../../vue/packages/runtime-core/src/scheduler.ts#L111)）只保证「同一时刻数组里最多一份」，不保证「出队时一定还需要跑」； 两者叠加才是完整的「不重复渲染」语义。3.1 与 5.2 都按这个前提写。

**`H-SCHED-TO-RENDER`（out，去往 FLOW-04）**：本流程的出口是 `flushJobs` 里的 `callWithErrorHandling(job, job.i, ...)`（[`scheduler.ts:307`](../../../vue/packages/runtime-core/src/scheduler.ts#L307)）。job 本体是 `runIfDirty` （[`renderer.ts:1651`](../../../vue/packages/runtime-core/src/renderer.ts#L1651)），过 `isDirty` 后进 `effect.run`（[`packages/reactivity/src/effect.ts:162`](../../../vue/packages/reactivity/src/effect.ts#L162)）， 最终落到 `componentUpdateFn` 里的 `instance.update` 体系；FLOW-04 侧的对接口是 `updateComponent` 的 `instance.update()`（[`packages/runtime-core/src/renderer.ts:1337`](../../../vue/packages/runtime-core/src/renderer.ts#L1337)）。 边界很清楚：**本文件负责「什么时候、按什么顺序调这个函数」，FLOW-04 负责「这个函数里 patch 什么」**。 本流程唯一反向写回 renderer 的地方是 flags 位（`DISPOSED` 在 [`renderer.ts:2420`](../../../vue/packages/runtime-core/src/renderer.ts#L2420)、 `ALLOW_RECURSE` 在 [`renderer.ts:2561`](../../../vue/packages/runtime-core/src/renderer.ts#L2561)），不是函数调用。

**导航闭合**：`packages/../04-renderer-vnode.md` 已声明 `peer: FLOW-02 / direction: in / anchor_id: H-SCHED-TO-RENDER`，本文声明 `direction: out`，两边闭合； FLOW-01 声明 `direction: out / H-REACT-TO-SCHED`，本文声明 `direction: in`，同样闭合。

**与其他流程的边界（只声明，不展开）**： FLOW-05 拥有「哪个钩子进 post 队列」（`queuePostRenderEffect`，[`renderer.ts:298`](../../../vue/packages/runtime-core/src/renderer.ts#L298)）的语义， 本文件只提供 `queuePostFlushCb`（[`scheduler.ts:136`](../../../vue/packages/runtime-core/src/scheduler.ts#L136)）这个容器； FLOW-06 与本文无直接耦合，`runtime-dom` 侧只在 `useCssVars` 里用到 post 队列（[`useCssVars.ts:74`](../../../vue/packages/runtime-dom/src/helpers/useCssVars.ts#L74)）； FLOW-08 的 hydration 在主流程末尾手动调 `flushPostFlushCbs()`（[`hydration.ts:127`](../../../vue/packages/runtime-core/src/hydration.ts#L127)、`:133`）， 绕过了 `flushJobs`，因为它根本没有 main 队列要跑。

## 7. 锚点表

| 符号 | 文件:行号 | 作用 |
| --- | --- | --- |
| `export enum SchedulerJobFlags` | [packages/runtime-core/src/scheduler.ts:5](../../../vue/packages/runtime-core/src/scheduler.ts#L5) | 六个 bit 的定义起点 |
| `QUEUED = 1 << 0` | [packages/runtime-core/src/scheduler.ts:6](../../../vue/packages/runtime-core/src/scheduler.ts#L6) | 去重闸门位 |
| `PRE = 1 << 1` | [packages/runtime-core/src/scheduler.ts:7](../../../vue/packages/runtime-core/src/scheduler.ts#L7) | pre 阶段标记，与 main job 共用队列 |
| `ALLOW_RECURSE = 1 << 2` | [packages/runtime-core/src/scheduler.ts:23](../../../vue/packages/runtime-core/src/scheduler.ts#L23) | 允许执行中自我重入 |
| `DISPOSED = 1 << 3` | [packages/runtime-core/src/scheduler.ts:24](../../../vue/packages/runtime-core/src/scheduler.ts#L24) | 等价的「撤销排队」，替代老版 invalidateJob |
| `REQUEUE_ON_SUSPENSE_DISCARD = 1 << 4` | [packages/runtime-core/src/scheduler.ts:29](../../../vue/packages/runtime-core/src/scheduler.ts#L29) | Suspense 丢弃分支时重新入队 |
| `FLUSH_ON_SUSPENSE_RESOLVE = 1 << 5` | [packages/runtime-core/src/scheduler.ts:34](../../../vue/packages/runtime-core/src/scheduler.ts#L34) | 边界 resolve 时立刻入队 |
| `export interface SchedulerJob extends Function` | [packages/runtime-core/src/scheduler.ts:37](../../../vue/packages/runtime-core/src/scheduler.ts#L37) | job = 函数 + id + flags + i |
| `const queue: SchedulerJob[] = []` | [packages/runtime-core/src/scheduler.ts:54](../../../vue/packages/runtime-core/src/scheduler.ts#L54) | main 队列，pre job 也在其中 |
| `let flushIndex = -1` | [packages/runtime-core/src/scheduler.ts:55](../../../vue/packages/runtime-core/src/scheduler.ts#L55) | main 游标，同时是二分起点 |
| `const pendingPostFlushCbs` | [packages/runtime-core/src/scheduler.ts:57](../../../vue/packages/runtime-core/src/scheduler.ts#L57) | post 待跑队列 |
| `let activePostFlushCbs` | [packages/runtime-core/src/scheduler.ts:58](../../../vue/packages/runtime-core/src/scheduler.ts#L58) | post 正在跑的快照 |
| `let postFlushIndex = 0` | [packages/runtime-core/src/scheduler.ts:59](../../../vue/packages/runtime-core/src/scheduler.ts#L59) | post 游标，id -1 插队定位靠它 |
| `const resolvedPromise` | [packages/runtime-core/src/scheduler.ts:61](../../../vue/packages/runtime-core/src/scheduler.ts#L61) | 模块级单例 promise，复用为票根基底 |
| `let currentFlushPromise` | [packages/runtime-core/src/scheduler.ts:62](../../../vue/packages/runtime-core/src/scheduler.ts#L62) | 「本轮 flush」票根 |
| `RECURSION_LIMIT = 100` | [packages/runtime-core/src/scheduler.ts:64](../../../vue/packages/runtime-core/src/scheduler.ts#L64) | 递归上限 |
| `export function nextTick` | [packages/runtime-core/src/scheduler.ts:67](../../../vue/packages/runtime-core/src/scheduler.ts#L67) | 三重载入口 |
| `currentFlushPromise \|\| resolvedPromise` | [packages/runtime-core/src/scheduler.ts:76](../../../vue/packages/runtime-core/src/scheduler.ts#L76) | nextTick 复用票根的确切一行 |
| `function findInsertionIndex` | [packages/runtime-core/src/scheduler.ts:89](../../../vue/packages/runtime-core/src/scheduler.ts#L89) | 二分插入 |
| `const middle = (start + end) >>> 1` | [packages/runtime-core/src/scheduler.ts:94](../../../vue/packages/runtime-core/src/scheduler.ts#L94) | 二分中点 |
| `export function queueJob` | [packages/runtime-core/src/scheduler.ts:110](../../../vue/packages/runtime-core/src/scheduler.ts#L110) | 入队 + 去重 |
| `SchedulerJobFlags.QUEUED` | [packages/runtime-core/src/scheduler.ts:111](../../../vue/packages/runtime-core/src/scheduler.ts#L111) | 去重判定 |
| `queue.splice(findInsertionIndex` | [packages/runtime-core/src/scheduler.ts:121](../../../vue/packages/runtime-core/src/scheduler.ts#L121) | 慢路径：二分插入 |
| `job.flags! \|= SchedulerJobFlags.QUEUED` | [packages/runtime-core/src/scheduler.ts:124](../../../vue/packages/runtime-core/src/scheduler.ts#L124) | 置位 |
| `function queueFlush()` | [packages/runtime-core/src/scheduler.ts:130](../../../vue/packages/runtime-core/src/scheduler.ts#L130) | 微任务安排 |
| `resolvedPromise.then(flushJobs)` | [packages/runtime-core/src/scheduler.ts:132](../../../vue/packages/runtime-core/src/scheduler.ts#L132) | 唯一的 flush 排程点 |
| `export function queuePostFlushCb` | [packages/runtime-core/src/scheduler.ts:136](../../../vue/packages/runtime-core/src/scheduler.ts#L136) | post 入队 |
| `activePostFlushCbs && cb.id === -1` | [packages/runtime-core/src/scheduler.ts:138](../../../vue/packages/runtime-core/src/scheduler.ts#L138) | id -1 插队判据 |
| `activePostFlushCbs.splice` | [packages/runtime-core/src/scheduler.ts:139](../../../vue/packages/runtime-core/src/scheduler.ts#L139) | 插到当前 cb 之后 |
| `export function flushPreFlushCbs` | [packages/runtime-core/src/scheduler.ts:158](../../../vue/packages/runtime-core/src/scheduler.ts#L158) | 从主队列摘出 pre job 执行 |
| `cb.flags! & SchedulerJobFlags.PRE` | [packages/runtime-core/src/scheduler.ts:171](../../../vue/packages/runtime-core/src/scheduler.ts#L171) | pre 过滤 |
| `queue.splice(i, 1)` | [packages/runtime-core/src/scheduler.ts:181](../../../vue/packages/runtime-core/src/scheduler.ts#L181) | 摘出主队列 |
| `i = instance ? i - 1 : flushIndex` | [packages/runtime-core/src/scheduler.ts:184](../../../vue/packages/runtime-core/src/scheduler.ts#L184) | 摘除后的游标回退 |
| `minUid !== undefined && !(cb.id! >= minUid)` | [packages/runtime-core/src/scheduler.ts:174](../../../vue/packages/runtime-core/src/scheduler.ts#L174) | root mount 的 pre 范围过滤 |
| `export function flushPostFlushCbs` | [packages/runtime-core/src/scheduler.ts:196](../../../vue/packages/runtime-core/src/scheduler.ts#L196) | post 刷新 |
| `if (cb.i !== undefined ? !cb.i \|\| cb.i.uid < minUid : skip.has(cb))` | [packages/runtime-core/src/scheduler.ts:211](../../../vue/packages/runtime-core/src/scheduler.ts#L211) | root mount 的 post 保留判据 |
| `if (activePostFlushCbs)` | [packages/runtime-core/src/scheduler.ts:222](../../../vue/packages/runtime-core/src/scheduler.ts#L222) | 嵌套 post flush 只追加不重排 |
| `const deduped = [...new Set(cbs)]` | [packages/runtime-core/src/scheduler.ts:218](../../../vue/packages/runtime-core/src/scheduler.ts#L218) | 去重 + 按 id 排序 |
| `let isFlushing = false` | [packages/runtime-core/src/scheduler.ts:254](../../../vue/packages/runtime-core/src/scheduler.ts#L254) | 仅服务于 flushOnAppMount 的重入判定 |
| `export function flushOnAppMount` | [packages/runtime-core/src/scheduler.ts:264](../../../vue/packages/runtime-core/src/scheduler.ts#L264) | root render 的包裹 |
| `flushPostFlushCbs(undefined, queued, minUid)` | [packages/runtime-core/src/scheduler.ts:274](../../../vue/packages/runtime-core/src/scheduler.ts#L274) | 限定范围的 post 刷新 |
| `const getId = (job: SchedulerJob): number` | [packages/runtime-core/src/scheduler.ts:280](../../../vue/packages/runtime-core/src/scheduler.ts#L280) | 排序键：-1 / Infinity / id |
| `function flushJobs` | [packages/runtime-core/src/scheduler.ts:283](../../../vue/packages/runtime-core/src/scheduler.ts#L283) | 一轮刷新的主体 |
| `const check = __DEV__` | [packages/runtime-core/src/scheduler.ts:293](../../../vue/packages/runtime-core/src/scheduler.ts#L293) | 把 dev 分支提到 try 外以利摇树 |
| `for (flushIndex = 0` | [packages/runtime-core/src/scheduler.ts:298](../../../vue/packages/runtime-core/src/scheduler.ts#L298) | main 循环，动态读 queue.length |
| `callWithErrorHandling(` | [packages/runtime-core/src/scheduler.ts:307](../../../vue/packages/runtime-core/src/scheduler.ts#L307) | 执行 job 并隔离错误 |
| `flushPostFlushCbs(seen)` | [packages/runtime-core/src/scheduler.ts:329](../../../vue/packages/runtime-core/src/scheduler.ts#L329) | main 之后的 post 阶段 |
| `currentFlushPromise = null` | [packages/runtime-core/src/scheduler.ts:331](../../../vue/packages/runtime-core/src/scheduler.ts#L331) | 投票根 |
| `if (queue.length \|\| pendingPostFlushCbs.length)` | [packages/runtime-core/src/scheduler.ts:333](../../../vue/packages/runtime-core/src/scheduler.ts#L333) | 尾递归判据 |
| `function checkRecursiveUpdates` | [packages/runtime-core/src/scheduler.ts:339](../../../vue/packages/runtime-core/src/scheduler.ts#L339) | 递归统计 |
| `count > RECURSION_LIMIT` | [packages/runtime-core/src/scheduler.ts:341](../../../vue/packages/runtime-core/src/scheduler.ts#L341) | 超限即报错并跳过 |
| `handleError(` | [packages/runtime-core/src/scheduler.ts:344](../../../vue/packages/runtime-core/src/scheduler.ts#L344) | 走 ERROR_HANDLER 通道 |
| `const job: SchedulerJob = (instance.job = effect.runIfDirty.bind(effect))` | [packages/runtime-core/src/renderer.ts:1651](../../../vue/packages/runtime-core/src/renderer.ts#L1651) | job 本体，第二道防线来源 |
| `job.id = instance.uid` | [packages/runtime-core/src/renderer.ts:1653](../../../vue/packages/runtime-core/src/renderer.ts#L1653) | 排序键的来源 |
| `effect.scheduler = () => queueJob(job)` | [packages/runtime-core/src/renderer.ts:1654](../../../vue/packages/runtime-core/src/renderer.ts#L1654) | H-REACT-TO-SCHED 的落点 |
| `instance.update()` | [packages/runtime-core/src/renderer.ts:1337](../../../vue/packages/runtime-core/src/renderer.ts#L1337) | H-SCHED-TO-RENDER 的 renderer 侧接口 |
| `flushPreFlushCbs(instance)` | [packages/runtime-core/src/renderer.ts:1687](../../../vue/packages/runtime-core/src/renderer.ts#L1687) | props 变更后补刷 pre watcher |
| `job.flags! \|= SchedulerJobFlags.DISPOSED` | [packages/runtime-core/src/renderer.ts:2420](../../../vue/packages/runtime-core/src/renderer.ts#L2420) | 卸载时作废 update job |
| `export function invalidateMount` | [packages/runtime-core/src/renderer.ts:2687](../../../vue/packages/runtime-core/src/renderer.ts#L2687) | 作废一批生命周期钩子 |
| `flushOnAppMount(() => {` | [packages/runtime-core/src/renderer.ts:2493](../../../vue/packages/runtime-core/src/renderer.ts#L2493) | render 入口包裹 |
| `export const queuePostRenderEffect` | [packages/runtime-core/src/renderer.ts:298](../../../vue/packages/runtime-core/src/renderer.ts#L298) | 钩子入队 dispatch |
| `queueEffectWithSuspense(fn, suspense)` | [packages/runtime-core/src/renderer.ts:305](../../../vue/packages/runtime-core/src/renderer.ts#L305) | 有 suspense 时改走缓冲 |
| `function toggleRecurse` | [packages/runtime-core/src/renderer.ts:2555](../../../vue/packages/runtime-core/src/renderer.ts#L2555) | ALLOW_RECURSE 的置/清 |
| `notify(): void` | [packages/reactivity/src/effect.ts:150](../../../vue/packages/reactivity/src/effect.ts#L150) | H-REACT-TO-SCHED 的上游第一跳 |
| `trigger(): void` | [packages/reactivity/src/effect.ts:206](../../../vue/packages/reactivity/src/effect.ts#L206) | PAUSED / scheduler / runIfDirty 三分支 |
| `this.scheduler()` | [packages/reactivity/src/effect.ts:210](../../../vue/packages/reactivity/src/effect.ts#L210) | 调度器被调用的确切一行 |
| `runIfDirty(): void` | [packages/reactivity/src/effect.ts:219](../../../vue/packages/reactivity/src/effect.ts#L219) | 出队后先查脏 |
| `function isDirty` | [packages/reactivity/src/effect.ts:353](../../../vue/packages/reactivity/src/effect.ts#L353) | 第二道防线的实现 |
| `queueJob(job)` | [packages/runtime-core/src/apiWatch.ts:236](../../../vue/packages/runtime-core/src/apiWatch.ts#L236) | pre watcher 入队 |
| `job.flags! \|= SchedulerJobFlags.PRE` | [packages/runtime-core/src/apiWatch.ts:249](../../../vue/packages/runtime-core/src/apiWatch.ts#L249) | pre 标记 |
| `job.id = -1` | [packages/runtime-core/src/rendererTemplateRef.ts:196](../../../vue/packages/runtime-core/src/rendererTemplateRef.ts#L196) | 模板 ref 插队的唯一生产者 |
| `uid: uid++` | [packages/runtime-core/src/component.ts:629](../../../vue/packages/runtime-core/src/component.ts#L629) | 组件 id 来源，父小于子 |
| `export function getNextUid` | [packages/runtime-core/src/component.ts:614](../../../vue/packages/runtime-core/src/component.ts#L614) | root 卸载时的 minUid |
| `queuePostFlushCb(fn)` | [packages/runtime-core/src/components/Suspense.ts:1134](../../../vue/packages/runtime-core/src/components/Suspense.ts#L1134) | 无 suspense 时直接进 post 队列 |
| `flushPostFlushCbs()` | [packages/runtime-core/src/hydration.ts:127](../../../vue/packages/runtime-core/src/hydration.ts#L127) | hydration 绕过 flushJobs 的直调点 |
| `queueJob(i.update)` | [packages/runtime-core/src/componentPublicInstance.ts:420](../../../vue/packages/runtime-core/src/componentPublicInstance.ts#L420) | $forceUpdate |
| `export { nextTick }` | [packages/runtime-core/src/index.ts:62](../../../vue/packages/runtime-core/src/index.ts#L62) | 公开导出 |
| `export function callWithErrorHandling` | [packages/runtime-core/src/errorHandling.ts:70](../../../vue/packages/runtime-core/src/errorHandling.ts#L70) | job 执行错误隔离 |
| `import { flushPostFlushCbs }` | [packages/runtime-core/src/hydration.ts:13](../../../vue/packages/runtime-core/src/hydration.ts#L13) | hydration 与 post 队列的耦合点 |
| `only flush jobs queued by the root render itself` | CHANGELOG.md:120 | flushOnAppMount 的引入理由（#15757 / #6728） |
| `job ordering when the post queue is flushing` | CHANGELOG.md:730 | 嵌套 post flush 顺序修复（#12090） |
| `avoid stack overflow when flushing very large post cb arrays` | CHANGELOG.md:177 | 数组入队改循环的动机（#15142） |
| `replacements.__DEV__ = String(!isProductionBuild)` | [rollup.config.js:205](../../../vue/rollup.config.js#L205) | 生产构建里 dev 分支被摇掉的依据 |
