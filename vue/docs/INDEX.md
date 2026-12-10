# Vue 3 源码关键流程 · 总索引（INDEX）

> 源码根：`/home/edwin/SourceCode/vue`
> 版本：`3.5.47` · 分支 `main` · commit `5cef53d1a8de26cde91e4d2ee0ac26104875679e`
> 产出时间：2026-12-07　编排方式：1 总控 + 10 流程 Agent（分 3 批并行）
> 契约：[`../_contract.md`](../_contract.md)（v1.5，含 5 次修订记录）

---

## 一、十条链路一览

| ID | 链路 | 文档 | 入口锚点 | 出口锚点 | 上游 | 下游 | 状态 | 置信度 | 锚点 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | ---: |
| FLOW-01 | 响应式系统 | [01-reactivity-system.md](./01-reactivity-system.md) | `reactive` [`reactive.ts:87`](../../../vue/packages/reactivity/src/reactive.ts#L87) | `endBatch` [`effect.ts:273`](../../../vue/packages/reactivity/src/effect.ts#L273) | — | 02 | done | high | 74 |
| FLOW-02 | 调度器与 nextTick | [02-scheduler-nexttick.md](./02-scheduler-nexttick.md) | `queueJob` [`scheduler.ts:110`](../../../vue/packages/runtime-core/src/scheduler.ts#L110) | `flushJobs` [`scheduler.ts:283`](../../../vue/packages/runtime-core/src/scheduler.ts#L283) | 01 | 04 | done | high | 82 |
| FLOW-03 | 模板编译器流水线 | [03-compiler-pipeline.md](./03-compiler-pipeline.md) | `baseCompile` [`compile.ts:67`](../../../vue/packages/compiler-core/src/compile.ts#L67) | `generate` [`codegen.ts:283`](../../../vue/packages/compiler-core/src/codegen.ts#L283) | — | 04 / 07 | done | high | 67 |
| FLOW-04 | 渲染器与 vnode diff | [04-renderer-vnode.md](./04-renderer-vnode.md) | `createVNode` [`vnode.ts:563`](../../../vue/packages/runtime-core/src/vnode.ts#L563) | `render` [`renderer.ts:2483`](../../../vue/packages/runtime-core/src/renderer.ts#L2483) | 02 / 03 | 05 / 06 / 08 | done | high | 166 |
| FLOW-05 | 组件实例与生命周期 | [05-component-lifecycle.md](./05-component-lifecycle.md) | `createComponentInstance` [`component.ts:618`](../../../vue/packages/runtime-core/src/component.ts#L618) | `createAppAPI` [`apiCreateApp.ts:253`](../../../vue/packages/runtime-core/src/apiCreateApp.ts#L253) | 04 / 07 | 06 | done | high | 201 |
| FLOW-06 | runtime-dom 宿主操作 | [06-runtime-dom-patch.md](./06-runtime-dom-patch.md) | `patchProp` [`patchProp.ts:25`](../../../vue/packages/runtime-dom/src/patchProp.ts#L25) | `defineCustomElement` [`apiCustomElement.ts:65`](../../../vue/packages/runtime-dom/src/apiCustomElement.ts#L65) | 04 / 05 / 08 | — | done | high | 133 |
| FLOW-07 | SFC 编译器 | [07-sfc-compiler.md](./07-sfc-compiler.md) | `parse` [`parse.ts:107`](../../../vue/packages/compiler-sfc/src/parse.ts#L107) | `compileStyle` [`compileStyle.ts:70`](../../../vue/packages/compiler-sfc/src/compileStyle.ts#L70) | 03 | 05 | done | high | 69 |
| FLOW-08 | SSR 与水合 | [08-ssr-hydration.md](./08-ssr-hydration.md) | `renderToString` [`renderToString.ts:70`](../../../vue/packages/server-renderer/src/renderToString.ts#L70) | `createHydrationFunctions` [`hydration.ts:92`](../../../vue/packages/runtime-core/src/hydration.ts#L92) | 04 | 06 | done | high | 89 |
| FLOW-09 | 构建 / 产物 / 测试 | [09-build-test-toolchain.md](./09-build-test-toolchain.md) | `run` [`scripts/build.js:85`](../../../vue/scripts/build.js#L85) | `checkSize` [`scripts/build.js:222`](../../../vue/scripts/build.js#L222) | — | 全部（广播） | done | high | 50 |
| FLOW-10 | 只读实验验证 | [10-reactivity-playground.md](./10-reactivity-playground.md) | `ref` [`ref.ts:64`](../../../vue/packages/reactivity/src/ref.ts#L64) | `flushJobs` [`scheduler.ts:283`](../../../vue/packages/runtime-core/src/scheduler.ts#L283) | 01 / 02 / 04 | — | done | high | 92 |

> 锚点数字为 `plan/verify_anchors.py` 机械统计口径（含 front-matter 的 entry/exit 锚点）。
> **合计 1025 条锚点，1025 通过 / 0 失败**（01~10；FLOW-00 为路由文档无锚点表）。

## 一之二、12 条核心结论速查（每条都能在对应文档里找到完整论证）

这些是本树**与流传最广的老教程不一致**的地方，也是这套文档最该被读的部分：

| # | 结论 | 出处 |
| --- | --- | --- |
| 1 | reactivity 是 `Dep ↔ Link ↔ Subscriber` 三方图，全局当前订阅者是 `activeSub`；**本树没有 `Dep.target`、没有 `activeEffect`、没有 `trackEffects`** | [01](./01-reactivity-system.md) |
| 2 | `reactive` 有**四个**缓存 WeakMap（多了 `shallowReactiveMap`），不是三个 | [01](./01-reactivity-system.md) |
| 3 | 调度器**没有「三级队列 = 三个数组」**：pre job 与 main job 共用同一个 `queue`，只靠 `PRE` 位区分；独立数组只有 post 两个 | [02](./02-scheduler-nexttick.md) |
| 4 | job 去重有**两道闸门**：`QUEUED` 位 + 出队时的 `effect.runIfDirty` → `isDirty` | [02](./02-scheduler-nexttick.md) |
| 5 | `nextTick` 不是 `Promise.resolve().then()` 的语法糖，是 `currentFlushPromise \|\| resolvedPromise` | [02](./02-scheduler-nexttick.md) |
| 6 | `v-if` / `v-for` 的优先级告警**只在 compat 构建下出现**，非 compat 静默 | [03](./03-compiler-pipeline.md) |
| 7 | `dynamicChildren` **不是编译器生成的**——编译器只产 `openBlock()`/`createBlock()` 调用，`dynamicChildren` 由运行时在 `blockStack` 上收集 | [03](./03-compiler-pipeline.md) / [04](./04-renderer-vnode.md) |
| 8 | `patchChildren` 里「旧数组 × 新数组」走的是 `patchKeyedChildren`；`patchUnkeyedChildren` 只在 `UNKEYED_FRAGMENT` 快路径才会走到 | [04](./04-renderer-vnode.md) |
| 9 | `RendererOptions` 声明 14 个 host 成员，`nodeOps` 只实现 12 个；`cloneNode` 是**死选项**（接口有、解构无、全树零调用） | [04](./04-renderer-vnode.md) / [06](./06-runtime-dom-patch.md) |
| 10 | 14 个 `LifecycleHooks` 中 `SERVER_PREFETCH`（'sp'）**在客户端渲染器零触发**，只在 SSR 侧消费 | [05](./05-component-lifecycle.md) / [08](./08-ssr-hydration.md) |
| 11 | `compileScript` 的响应式 props 解构（`const { x } = defineProps()`）是**编译期改写**，不是运行期魔法 | [07](./07-sfc-compiler.md) |
| 12 | rollup 是 **7 种 format**，不是 8 种（`PackageFormat` typedef 无 `iife`；`iife` 只是 `global` 系列的 `output.format`） | [09](./09-build-test-toolchain.md) |

## 一之三、FLOW-10 实验推翻的 3 条结论（已回修进源文档）

这是这套文档最有说服力的部分：**10 个 Agent 写了 2000 多行分析，然后第 11 个 Agent 用真实运行把它们验证了一遍，抓出 3 处错误并全部改正。**

| # | 原文档说法 | 实测结果 | 根因 | 处置 |
| --- | --- | --- | --- | --- |
| 1 | [FLOW-02](./02-scheduler-nexttick.md) 称「有 pending flush 时 `await Promise.resolve()` 只等一个空微任务，DOM 还是旧的」 | **假**。改状态后只 `await Promise.resolve()` **一次**就能看到新 DOM（E14-A / E26 双证） | `queueFlush` 排的是**已经 resolve** 的 `resolvedPromise`（[`scheduler.ts:132`](../../../vue/packages/runtime-core/src/scheduler.ts#L132)），flush 是微任务队列里第一个，用户 await 的续体必在其后 | 已改正 FLOW-02 §3.6 对照表第 2 行 |
| 2 | [FLOW-04](./04-renderer-vnode.md) 称「`key` 为 `null` 与 `undefined` 也视为不同，会重建节点」 | **假**。`normalizeKey`（[`vnode.ts:424`](../../../vue/packages/runtime-core/src/vnode.ts#L424)）把两者都归一化为 `null`，`isSameVNodeType` 返回 true，节点不重建（E23：`create=0 remove=0 insert=0`，DOM id 不变） | 原文档只看了 `n1.key === n2.key`，漏了创建阶段的归一化 | 已改正 FLOW-04 §3 的 key 判定段落 |
| 3 | [FLOW-01](./01-reactivity-system.md) 把 `Dep.sc` 注释为「订阅者计数」 | 取值不当。5 轮订阅/退订后 `sc=5` 而有效订阅者为 0（E18） | `sc` 只在 `addSub` 递增（[`dep.ts:208`](../../../vue/packages/reactivity/src/dep.ts#L208)），soft 退订（[`effect.ts:463`](../../../vue/packages/reactivity/src/effect.ts#L463) 的 `!soft` 短路）不递减 | 已改成「历史累计硬订阅数」，并关闭该 open_question |

> 这三条都经总控**独立重跑**实验脚本确认（不是采信子 Agent 的说法）。
> 复核命令：`cd /tmp/vue-probe && node --experimental-transform-types --import ./register2.mjs e14.ts`（e18/e23 同理）。

**FLOW-10 同时关闭的 open_question**：
- FLOW-02 #3（`flushJobs` 尾递归会多排一个微任务）——实测成立且无害（E28b）
- FLOW-02 §3.3 的 `id === -1` 插队——实测 `["cb1","cb(-1)","cb2"]` 证实

**FLOW-10 未能验证的部分**（如实标注）：
- compiler 层跑不通：[`compiler-core/src/tokenizer.ts:39`](../../../vue/packages/compiler-core/src/tokenizer.ts#L39) 依赖外部包 `entities`，`ERR_MODULE_NOT_FOUND`。E11 的 vnode 树是手工按编译器产物形态构造的
- E33 的 `PatchFlags.BAIL` 分支只证实了 `cloneVNode` 产出 `patchFlag=-2`，patch 内部清 `dynamicChildren` 未能外部观测，标为「推演未运行」

## 二、流程衔接图

```mermaid
flowchart LR
  F03["FLOW-03<br/>模板编译器"] -->|H-TPL-TO-COMPILE| F07["FLOW-07<br/>SFC 编译器"]
  F03 -->|H-COMPILE-TO-RENDER| F04["FLOW-04<br/>渲染器 / vnode diff"]
  F07 -->|H-SFC-TO-COMPONENT| F05["FLOW-05<br/>组件与生命周期"]
  F01["FLOW-01<br/>响应式"] -->|H-REACT-TO-SCHED| F02["FLOW-02<br/>调度器 / nextTick"]
  F02 -->|H-SCHED-TO-RENDER| F04
  F04 -->|H-RENDER-TO-COMPONENT| F05
  F04 -->|H-RENDER-TO-DOM| F06["FLOW-06<br/>runtime-dom 宿主"]
  F04 -->|H-RENDER-TO-SSR| F08["FLOW-08<br/>SSR 与水合"]
  F05 -->|H-COMPONENT-TO-DOM| F06
  F08 -->|H-SSR-TO-HYDRATE| F06
  F09["FLOW-09<br/>构建 / 产物矩阵"] -.->|H-BUILD-ALL 广播| F04
  F09 -.->|H-BUILD-ALL| F01
  F10["FLOW-10<br/>只读实验"] -.->|验证| F01
  F10 -.->|验证| F02
  F10 -.->|验证| F04
```

> 实线 = 双向闭合的 11 条握手锚点（发方声明 out、收方声明 in，脚本逐条对账）。
> 虚线 = 广播锚点（`H-BUILD-ALL`，单向豁免）与验证关系（FLOW-10 不参与链路）。

**11 条握手锚点清单**（双向闭合由 `plan/verify_structure.py` 机械校验）：

| anchor_id | 上游 → 下游 | 交接内容 |
| --- | --- | --- |
| `H-TPL-TO-COMPILE` | 03 → 07 | `baseParse`/`transform`/`generate`/`TransformContext` 签名与选项语义 |
| `H-COMPILE-TO-RENDER` | 03 → 04 | render 函数产物：helper 别名、`PatchFlags` 字面量、hoisted 常量、`_cache[N]` |
| `H-REACT-TO-SCHED` | 01 → 02 | `Dep.notify → Subscriber.notify → ReactiveEffect.trigger → effect.scheduler` |
| `H-SCHED-TO-RENDER` | 02 → 04 | `flushJobs` 按 id 顺序执行 job（`effect.runIfDirty`）→ `componentUpdateFn` → `patch` |
| `H-RENDER-TO-COMPONENT` | 04 → 05 | `processComponent` → `mountComponent`/`updateComponent`，边界在 `createComponentInstance` |
| `H-RENDER-TO-DOM` | 04 → 06 | host 能力解构点与 14 个成员签名 |
| `H-COMPONENT-TO-DOM` | 05 → 06 | `emit`/`attrs` 落到 DOM 的时机、`v-model` 修饰符形态 |
| `H-SFC-TO-COMPONENT` | 07 → 05 | `compileScript` 重写出的 `setup()`、`bindings` 表、`__props`/`__emit` 参数形态 |
| `H-RENDER-TO-SSR` | 04 → 08 | vnode 树结构在服务端被复用遍历 |
| `H-SSR-TO-HYDRATE` | 08 → 06 | SSR HTML 结构与客户端 DOM 复用契约 |

## 三、三条阅读路径（文档是否好用的真正检验）

### 路径 A：改一个 `ref`，页面为什么就更新了

```
01（track / trigger）→ 02（queueJob / 微任务 / flushJobs）→ 04（patch → patchBlockChildren）
→ 06（patchProp → DOM）
```

关键断点在 `H-REACT-TO-SCHED` 与 `H-SCHED-TO-RENDER` 两处：前者是「通知」变成「入队」，
后者是「出队」变成「patch」。这条路径能走通，说明 01/02/04/06 的边界切得对。

### 路径 B：写一个 `<template>`，最后变成什么 JS

```
03（tokenizer → AST → transform → codegen）→ 07（SFC 拆分与宏重写）→ 04（消费 PatchFlags）
```

重点看 `03` 第 3 节的「产物形态」与 `07` 第 3 节的 `defineProps`/`defineModel` 编译前后对照。

### 路径 C：首屏白屏 / hydration mismatch 怎么查

```
06（DOM 属性与事件）→ 08（SSR 输出、hydrate 复用、mismatch 判定）→ 09（__DEV__ 是否被摇掉）
```

这条路最容易踩的是：生产构建里 `__FEATURE_PROD_HYDRATION_MISMATCH_DETAILS__` 为 false，
mismatch 详情被摇掉，于是「本地好好的、线上白屏」。

## 四、文档是怎么保证不编造的

三层机械校验，全部可重跑，零 LLM 成本：

| 脚本 | 检查什么 | 当前状态 |
| --- | --- | --- |
| [`plan/verify_anchors.py`](../plan/verify_anchors.py) | 逐条读 `文件:行号` 的第 N 行，检查是否含声明的符号标识符 | 1025/1025 通过，0 失败（01~10） |
| [`plan/verify_structure.py`](../plan/verify_structure.py) | front-matter 14 个必填字段、7 节结构、第 2 节 mermaid、第 7 节表头、handoff 双向闭合 | 11 份文档全通过，33 条 handoff 声明 |
| 内联引用抽查 | 951 处正文内联 `file:line` 是否越界、是否指向空行/纯注释 | 0 处越界 |

报告分别落在 [`plan/_audit.md`](../plan/_audit.md) 与 [`plan/_structure.md`](../plan/_structure.md)。

## 五、已知局限（必须读）

1. **本仓库没有 `node_modules`**，全流程**未执行任何真实构建或测试**。
   所有「实测产物」要么取自仓库内 `__tests__` 的 vitest 快照（已标注来源行号），
   要么在 FLOW-10 里用 `/tmp` 下的只读脚本跑出来（附完整命令与原始输出）。
2. **锚点校验只验证「该行确实有这个符号」，不验证「对该代码的解读是否正确」**。
   行号真实 ≠ 结论正确，解读仍需人读。
3. **FLOW-03 / FLOW-07 的部分编译产物是「推演」而非实测**，文档内已逐处标注
   「推演，未实际运行」。把它们当参考而非事实。
4. **契约本身被修正过 5 次**（见 `_contract.md` 顶部修订记录）。每次都是子 Agent 实测证伪了
   总控预设的描述，以本树代码为准。这说明**任务书给的行号与符号印象不可全信**，读者也应如此。
5. 本树是 `3.5.47`（2026 年 12 月的 main 分支快照），**与网上基于 3.0~3.4 的分析差异很大**，
   尤其 reactivity 与调度器。看到不一致时，先信本树。

## 六、目录结构

```
source_learn/vue/
├── _contract.md                 冻结契约（含 5 次修订记录）
├── plan/
│   ├── plan.md                  计划：为什么 10 个 Agent、依赖批次、验收标准
│   ├── prompts/FLOW-XX-*.md     10 份可直接投喂的子 Agent 提示词
│   ├── verify_anchors.py        锚点机械校验
│   ├── verify_structure.py      结构 + handoff 双向闭合校验
│   ├── _audit.md                锚点校验报告（脚本生成）
│   └── _structure.md            结构校验报告（脚本生成）
└── docs/
    ├── INDEX.md                 本文件
    ├── 00-overview.md           全链路总览（编译器 → 运行时 → DOM 的一条时间线）
    ├── 01 ~ 09                  各链路正文（每份 330~450 行）
    └── 10-reactivity-playground.md  只读实验报告（2407 行，34 个实验）
```
