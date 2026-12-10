# FLOW-02 · 调度器与 nextTick（`vue-sched`）

> **投喂方式**：本文件全文作为子 Agent 的 prompt，总控不追加口头补充。

---

## 0. 角色与硬约束

你是 **FLOW-02 Agent**，代号 `vue-sched`，负责**调度器（scheduler）与 nextTick** 这条链路。

| 项 | 值 |
| --- | --- |
| 源码根 | `/home/edwin/SourceCode/vue` |
| 版本 | Vue `3.5.47`，`main`，`5cef53d1a8de26cde91e4d2ee0ac26104875679e` |
| 契约 | `/home/edwin/SourceCode/source_learn/vue/_contract.md`（先读，已冻结） |
| 你的产出 | `/home/edwin/SourceCode/source_learn/vue/docs/02-scheduler-nexttick.md` |
| 文档 ID | `FLOW-02` |
| 前置 | **FLOW-01 已完成**，产出在 `docs/01-reactivity-system.md`，先读它的「触发链」部分 |

**纪律**：同契约第六节。要点——每条结论带 `file:line`；禁止编造行号（总控脚本复验）；
先 grep 再 read ±80 行；不改源码、不 `pnpm install`、不写 git；不引网上教程；查不到进 `open_questions`；
正文 250–450 行，7 节结构固定。

## ⚠️ 本树特有，别按老文章写

- 调度器只有 **359 行**（`packages/runtime-core/src/scheduler.ts`），但被 reactivity 和 renderer 双向依赖
- 有**三级队列**：pre（`flushPreFlushCbs`）/ main（`queue` + `flushJobs`）/ post（`queuePostFlushCb` + `flushPostFlushCbs`）
- 还有 `flushOnAppMount`（[`scheduler.ts:264`](../../../../vue/packages/runtime-core/src/scheduler.ts#L264)）—— 这是较新的 API，老文章里没有
- job 有 `id` 字段，队列按 `id` **插入排序**（`findInsertionIndex`，[`scheduler.ts:89`](../../../../vue/packages/runtime-core/src/scheduler.ts#L89)），保证父组件先于子组件更新
- `nextTick` 基于 `currentFlushPromise || resolvedPromise`（[`scheduler.ts:76`](../../../../vue/packages/runtime-core/src/scheduler.ts#L76)），不是简单的 `Promise.resolve().then()`

---

## 1. 你的 scope

**scope_in**

- `queueJob` / `queueFlush` / `flushJobs` / `checkRecursiveUpdates`（递归更新 100 次上限）
- job 去重（`job.flags & SchedulerJobFlags.QUEUED`）、`invalidateJob`、`allowRecurse`
- `findInsertionIndex` 的插入排序与父子组件顺序保证
- pre 队列：`flushPreFlushCbs`、`queuePreFlushCb`
- post 队列：`queuePostFlushCb`、`flushPostFlushCbs`、`activePostFlushCbs` 的重入处理
- `nextTick` 的三种重载、`currentFlushPromise` 的复用语义
- `flushOnAppMount`
- `SchedulerJobFlags` 枚举
- 微任务时机：为什么是 `Promise.then` 而不是 `queueMicrotask`/`MutationObserver`

**scope_out**

- 谁调 `queueJob`（`instance.update`）→ FLOW-04
- `Dep.notify` 本身 → FLOW-01（只声明 in）
- 生命周期钩子为什么走 post 队列 → FLOW-05

---

## 2. 必答问题

1. **`queueJob` 的完整去重逻辑**：`job.flags` 上有哪几个 bit？`QUEUED`/`DISPOSED`/`ALLOW_RECURSE`
   分别什么时候置位/清除？`invalidateJob` 做什么？
2. **`queueFlush` 为什么只置一次 `currentFlushPromise`**？如果 flush 期间又有新 job 进来，谁负责再刷一次？
   （看 `flushJobs` 结尾的 `if (queue.length || pendingPostFlushCbs.length) flushJobs(seen)`）
3. **`findInsertionIndex` 的二分/线性策略**：为什么按 `id` 插入能保证父先于子？
   `id` 是谁赋的（在 FLOW-04/05 里找 `instance.uid`），未赋 id 的 job 排在哪？
4. **`nextTick` 的语义**：`await nextTick()` 与 `Promise.resolve().then()` 有什么区别？
   flush 进行中调用 `nextTick` 会等到什么时候？
5. **pre / main / post 三级队列的执行顺序与嵌套规则**：`flushPreFlushCbs` 里为什么要
   `activePreFlushCbs` 快照 + `copies` 循环？post 队列的 `activePostFlushCbs` 为什么要 splice 插入 `id === -1` 的 cb（[`scheduler.ts:138`](../../../../vue/packages/runtime-core/src/scheduler.ts#L138)）？
6. **递归更新保护**：`checkRecursiveUpdates` 的阈值是多少、超了打什么警告、生产构建里还在吗？
7. **`flushOnAppMount`** 是干什么的？`minUid` 参数什么语义？
8. **一个完整例子**：`ref.value++` 之后，到 DOM 真正更新，中间经过几个微任务 tick？
   给出调用序列（可手写推演，但每跳要能对上源码行）

---

## 3. 已核实的锚点种子（自己再验行号）

| 符号 | 位置（待复验） |
| --- | --- |
| `export interface SchedulerJob` | [`packages/runtime-core/src/scheduler.ts:37`](../../../../vue/packages/runtime-core/src/scheduler.ts#L37) |
| `const queue` | [`packages/runtime-core/src/scheduler.ts:54`](../../../../vue/packages/runtime-core/src/scheduler.ts#L54) |
| `const resolvedPromise` | [`packages/runtime-core/src/scheduler.ts:61`](../../../../vue/packages/runtime-core/src/scheduler.ts#L61) |
| `currentFlushPromise` | [`packages/runtime-core/src/scheduler.ts:62`](../../../../vue/packages/runtime-core/src/scheduler.ts#L62) |
| `export function nextTick` | [`packages/runtime-core/src/scheduler.ts:67`](../../../../vue/packages/runtime-core/src/scheduler.ts#L67) |
| `function findInsertionIndex` | [`packages/runtime-core/src/scheduler.ts:89`](../../../../vue/packages/runtime-core/src/scheduler.ts#L89) |
| `export function queueJob` | [`packages/runtime-core/src/scheduler.ts:110`](../../../../vue/packages/runtime-core/src/scheduler.ts#L110) |
| `function queueFlush` | [`packages/runtime-core/src/scheduler.ts:130`](../../../../vue/packages/runtime-core/src/scheduler.ts#L130) |
| `export function queuePostFlushCb` | [`packages/runtime-core/src/scheduler.ts:136`](../../../../vue/packages/runtime-core/src/scheduler.ts#L136) |
| `export function flushPreFlushCbs` | [`packages/runtime-core/src/scheduler.ts:158`](../../../../vue/packages/runtime-core/src/scheduler.ts#L158) |
| `export function flushPostFlushCbs` | [`packages/runtime-core/src/scheduler.ts:196`](../../../../vue/packages/runtime-core/src/scheduler.ts#L196) |
| `export function flushOnAppMount` | [`packages/runtime-core/src/scheduler.ts:264`](../../../../vue/packages/runtime-core/src/scheduler.ts#L264) |
| `function flushJobs` | [`packages/runtime-core/src/scheduler.ts:283`](../../../../vue/packages/runtime-core/src/scheduler.ts#L283) |
| `function checkRecursiveUpdates` | [`packages/runtime-core/src/scheduler.ts:339`](../../../../vue/packages/runtime-core/src/scheduler.ts#L339) |

---

## 4. 正文结构

```
## 1. 一句话总览
## 2. 时序图
## 3. 分阶段详解
## 4. 关键数据结构 / 队列模型
## 5. 排查手段
## 6. 与其他流程的衔接
## 7. 锚点表
```

- **第 2 节**：mermaid 画「trigger → queueJob → 微任务 → flushJobs → pre/main/post → 清空」。
  含 `()`/`[]` 的节点文本要加引号；stateDiagram 迁移标签禁用半角冒号
- **第 3 节**建议：① 入队与去重 → ② 微任务安排 → ③ 三级队列 → ④ 排序与父子顺序 →
  ⑤ 递归保护与错误处理 → ⑥ nextTick 语义
- **第 4 节**：画队列状态转移（`queue` / `activePreFlushCbs` / `pendingPostFlushCbs` / `activePostFlushCbs`）
- **第 5 节**：排查手段。可用的机械手段：
  - `grep -n "queueJob\|queuePostFlushCb" packages/runtime-core/src -r` 列出所有入队点
  - 说明「组件重复渲染」「更新顺序错乱」「nextTick 拿不到最新 DOM」分别对应哪段代码
  - 本树无 `node_modules`，**禁止 `pnpm install`**；要跑实验就写 `/tmp/vue-probe/` 临时脚本
- **第 6 节**：必须包含 `H-REACT-TO-SCHED`（in）和 `H-SCHED-TO-RENDER`（out）

## 5. front-matter 关键字段

```yaml
doc_id: FLOW-02
owner: vue-sched
entry_anchor: "queueJob @ packages/runtime-core/src/scheduler.ts:110"
exit_anchor:  "flushJobs @ packages/runtime-core/src/scheduler.ts:283"
handoff:
  - peer: FLOW-01
    direction: in
    anchor_id: "H-REACT-TO-SCHED"
  - peer: FLOW-04
    direction: out
    anchor_id: "H-SCHED-TO-RENDER"
```

## 6. 交付前自检

- [ ] 8 个必答问题都有答案或进 open_questions
- [ ] 说明了「一次 `ref++` 到 DOM 更新需要几个微任务 tick」，并给出可核对的调用序列
- [ ] 7 节标题一字不差；正文 250–450 行
- [ ] 所有 `file:line` 自己 grep 复验过
- [ ] 只写 `docs/02-scheduler-nexttick.md`
