# Vue 3 源码探索计划（plan.md）

> 目标：把 `/home/edwin/SourceCode/vue`（Vue 3.5.47 / commit `5cef53d1a`）的**核心运行链路**
> 用多 Agent 并行拆解成 9 份互相衔接的流程文档，并附 1 份只读实验 Agent 做交叉验证。
> 契约见 [`_contract.md`](../_contract.md)。

---

## 一、结论先行：为什么要 10 个 Agent，而不是 5 个或 15 个

先给三个硬数据（总控已实测）：

| 指标 | 数值 | 怎么来的 |
| --- | --- | --- |
| `packages/` 下非测试 TS 文件 | **247 个** | `find packages -name '*.ts' -not -path '*/__tests__/*'` |
| 上述文件总行数 | **58,672 行** | 同上 `wc -l` |
| 最大的三个文件 | `renderer.ts` 2714 / `compileScript.ts` 1417 / `component.ts` 1322 | 同上 |

单包分布（这决定切分粒度）：

| 包 | 文件 | 行数 | 归属 |
| --- | ---: | ---: | --- |
| runtime-core | 67 | 21605 | FLOW-04 / FLOW-05（各一半） |
| compiler-core | 30 | 11108 | FLOW-03 |
| compiler-sfc | 31 | 8614 | FLOW-07 |
| runtime-dom | 17 | 5327 | FLOW-06 |
| reactivity | 19 | 4759 | FLOW-01 |
| compiler-ssr | 17 | 2334 | FLOW-08 |
| compiler-dom | 16 | 1432 | FLOW-03 |
| server-renderer | 15 | 1445 | FLOW-08 |
| shared | 16 | 1203 | FLOW-03（flags）/ 全员共用 |
| runtime-test | 5 | 405 | FLOW-09 |
| vue / vue-compat | 13 | 403 | FLOW-09 |
| **编译器总和** | **94** | **23,488** | 占 40% → 必须拆 3 个 Agent（03/07/08） |
| **运行时总和** | **92** | **27,337** | 占 47% → 必须拆 3 个 Agent（04/05/06） |

**切分原则**（照搬 AOSP 那套已验证的经验）：

1. **一个 Agent = 一条能被独立画成时序图的链路**，不是「一个目录一个 Agent」。
   `runtime-core` 一个目录 2.1 万行，塞给一个 Agent 必然写浅。
2. **编译器与运行时必须在 vnode 边界切开**。`H-COMPILE-TO-RENDER` 是天然的、
   唯一的、不可绕过的缝：左边产出 `PatchFlags` + `dynamicChildren`，右边消费它。
3. **调度器单独成篇**。`scheduler.ts` 只有 400 行，但它夹在 reactivity 和 renderer 中间，
   拆出去以后 FLOW-01 不用讲 `queueJob`、FLOW-04 不用讲微任务，三方都干净。
4. **构建工具链必须单列**。Vue 有 8 种 rollup format、6 个 vitest project、
   `__DEV__`/`__FEATURE_*__` 编译期替换，不了解这些，读 `if (__DEV__)` 会误判成死代码。
5. **FLOW-10 是「实验 Agent」而不是「文档 Agent」**。它不写新流程，只负责把
   01/02/04 的结论用只读脚本跑一遍，输出实测结果 —— 这是防止 9 个 Agent 集体幻觉的唯一机械手段。

**最终：1 总控 + 9 流程 Agent（并行 3 批）+ 1 实验 Agent = 11 个角色，
分 3 批跑，每批不超过 4 个并发**（并发再多，总控的校验与合稿会成为瓶颈）。

---

## 一之二、执行期对契约的两处修订（v1.1 → v1.2）

第一批跑完暴露了两个契约自身的问题，已修契约并同步到提示词：

| 问题 | 谁发现 | 原契约 | 修订后 |
| --- | --- | --- | --- |
| `--experimental-strip-types` 跑不了 reactivity | FLOW-01 实测 | 契约第三节说可以直接跑 | 改用 `--experimental-transform-types`（本树用了 TS 参数属性）；并补充「无后缀 `./ref` 导入会 ERR_MODULE_NOT_FOUND」这个坑 |
| `reactive` 的缓存 WeakMap 数量 | FLOW-01 实测 | 任务书写「三个」 | 实为**四个**（[`reactive.ts:26/27/31/32`](../../../vue/packages/reactivity/src/reactive.ts#L26)，多了 `shallowReactiveMap`） |
| rollup format 数量 | FLOW-09 实测 | 任务书与契约写「8 种」 | 实为**7 种**（[`rollup.config.js:24`](../../../vue/rollup.config.js#L24) 的 `PackageFormat` typedef 只有 7 个值，无 `iife`；`iife` 只是 `global` 系列的 `output.format`） |

> 这两条记在这里，是为了说明「契约不是圣旨，与代码冲突时以代码为准，但必须回到契约登记」。

## 二、Agent 清单与依赖

| ID | Agent 名 | 文档 | 依赖（必须先完成） | 批次 |
| --- | --- | --- | --- | --- |
| — | `lead`（总控） | `_contract.md` `INDEX.md` `00-overview.md` `_audit.md` `_structure.md` | — | 第 0 批 |
| FLOW-01 | `vue-react` | `01-reactivity-system.md` | 契约 | **第 1 批** |
| FLOW-03 | `vue-compile` | `03-compiler-pipeline.md` | 契约 | **第 1 批** |
| FLOW-04 | `vue-render` | `04-renderer-vnode.md` | 契约 | **第 1 批** |
| FLOW-09 | `vue-build` | `09-build-test-toolchain.md` | 契约 | **第 1 批**（产出 `H-BUILD-ALL`，后面全员要用） |
| FLOW-02 | `vue-sched` | `02-scheduler-nexttick.md` | FLOW-01 | 第 2 批 |
| FLOW-05 | `vue-component` | `05-component-lifecycle.md` | FLOW-04 | 第 2 批 |
| FLOW-06 | `vue-dom` | `06-runtime-dom-patch.md` | FLOW-04 | 第 2 批 |
| FLOW-07 | `vue-sfc` | `07-sfc-compiler.md` | FLOW-03 | 第 2 批 |
| FLOW-08 | `vue-ssr` | `08-ssr-hydration.md` | FLOW-04 | 第 3 批 |
| FLOW-10 | `vue-dev` | `10-reactivity-playground.md` | FLOW-01/02/04 | 第 3 批 |

**为什么第 1 批选这四个**：01（最底层，无依赖）、03（编译器入口，无运行时依赖）、
04（运行时入口，只依赖 vnode 概念）、09（构建，纯读配置，且它的结论后面全员要引用）。
它们之间只通过契约里已冻结的 anchor 通信，彼此不等待。

**为什么 02 要等 01**：`queueJob` 的触发源是 `Dep.notify → Subscriber.notify`，
不先看清 `Subscriber` 接口，调度器只能写成「有个队列」。
**为什么 05/06/07 要等 04/03**：三者都是「在别人的主干上挂分支」，
主干时序图不先定稿，分支的入口锚点会飘。

---

## 三、总控如何把 10 份文档串起来

### 3.1 三个机械约束（不靠人读，靠脚本）

| 约束 | 怎么检查 | 谁做 |
| --- | --- | --- |
| **锚点真实存在** | `plan/verify_anchors.py` 逐条读 `file:line`，检查该行含声明的符号 | 总控，每批交付后跑一次 |
| **handoff 双向闭合** | `plan/verify_structure.py` 解析 front-matter：A 声明 `peer=B, out, X`，则 B 必须声明 `peer=A, in, X` | 总控，全部交付后跑一次 |
| **章节结构完整** | 同上脚本：检查 7 个固定 `## ` 标题齐备、第 2 节含 mermaid、第 7 节表头正确 | 总控 |

两个脚本都已实测通过（含故意造假的锚点、故意不闭合的 handoff，都能正确报错并返回非 0）。

### 3.2 总控产出的两份「粘合文档」

- **`docs/00-overview.md`**：一张跨 9 条链路的总时序图（编译器 → render 函数 →
  mount → 依赖收集 → 更新 → 调度 → patch → DOM），每个节点标注「详见 FLOW-XX」。
  它**不含新结论**，只做路由。
- **`docs/INDEX.md`**：表格索引（ID / 入口锚点 / 出口锚点 / 上下游 / 行数 / 锚点数 / 置信度）
  + 衔接图 + 按场景的阅读路径（「我想搞懂为什么改了 ref 页面就更新」走 01→02→04）。 

### 3.3 三条阅读路径（校验文档是否真的好用）

1. **改一个 ref，页面为什么更新**：01（track/trigger）→ 02（queueJob）→ 04（patch）→ 06（patchProp→DOM）
2. **写一个 `<template>`，最后变成什么 JS**：03（parse/transform/codegen）→ 07（SFC 拆分）
   → 04（消费 PatchFlags）
3. **首屏白屏/水合报错怎么查**：06（DOM 侧）→ 08（SSR 输出与 hydrate mismatch）→ 09（`__DEV__` 是否被摇掉）

---

## 四、子 Agent 提示词

每个 Agent 的完整提示词在 `plan/prompts/` 下，**可直接原文投喂**：

| 文件 | Agent |
| --- | --- |
| [`prompts/FLOW-01-reactivity.md`](./prompts/FLOW-01-reactivity.md) | `vue-react` |
| [`prompts/FLOW-02-scheduler.md`](./prompts/FLOW-02-scheduler.md) | `vue-sched` |
| [`prompts/FLOW-03-compiler.md`](./prompts/FLOW-03-compiler.md) | `vue-compile` |
| [`prompts/FLOW-04-renderer.md`](./prompts/FLOW-04-renderer.md) | `vue-render` |
| [`prompts/FLOW-05-component.md`](./prompts/FLOW-05-component.md) | `vue-component` |
| [`prompts/FLOW-06-runtime-dom.md`](./prompts/FLOW-06-runtime-dom.md) | `vue-dom` |
| [`prompts/FLOW-07-sfc.md`](./prompts/FLOW-07-sfc.md) | `vue-sfc` |
| [`prompts/FLOW-08-ssr.md`](./prompts/FLOW-08-ssr.md) | `vue-ssr` |
| [`prompts/FLOW-09-build.md`](./prompts/FLOW-09-build.md) | `vue-build` |
| [`prompts/FLOW-10-playground.md`](./prompts/FLOW-10-playground.md) | `vue-dev` |

每个提示词都包含同样的**固定头部**（角色 / 源码根 / 版本 / 契约路径 / 纪律）
和各自不同的**任务正文 + 已核实锚点种子**。种子锚点是总控事先 `grep` 出来的，
子 Agent 必须自己复验一遍行号，不能照抄。

---

## 五、执行顺序（2026-12-07 起）

```
第 0 批（已完成）
  lead: 建目录 → 摸底 → 冻结 _contract.md → 写 plan.md + 10 份提示词 + 两个校验脚本

第 1 批（并行 4）
  vue-react    → 01-reactivity-system.md
  vue-compile  → 03-compiler-pipeline.md
  vue-render   → 04-renderer-vnode.md
  vue-build    → 09-build-test-toolchain.md

  lead: 跑 verify_anchors.py + verify_structure.py → 打回不合格项 → 更新 _audit.md / _structure.md

第 2 批（并行 4）
  vue-sched    → 02-scheduler-nexttick.md
  vue-component→ 05-component-lifecycle.md
  vue-dom      → 06-runtime-dom-patch.md
  vue-sfc      → 07-sfc-compiler.md

  lead: 复验 + 校验 handoff 双向闭合

第 3 批（并行 2）
  vue-ssr      → 08-ssr-hydration.md
  vue-dev      → 10-reactivity-playground.md（只读实验）

  lead: 合稿 INDEX.md + 00-overview.md + 终版 _audit.md / _structure.md
```

## 六、验收标准（已逐条勾完）

- [x] 10 份文档 front-matter 字段齐全，7 节结构完整（FLOW-00/10 按 v1.6 豁免）
- [x] 全部锚点机械校验通过率 **100%**：**1025/1025**，0 失败
- [x] 每条 handoff 双向闭合，无单向孤儿（33 条声明，`H-BUILD-ALL` 按广播豁免）
- [x] `INDEX.md` 里每条流程有入口/出口锚点与上下游（19 个入口/出口锚点已逐行核实）
- [x] 三条阅读路径都能在文档里走通，不缺环
- [x] FLOW-10 的实验输出是**真实跑出来的**：34 个实验，命令可复现（`/tmp/vue-probe/`）

## 七、执行结果（2026-12-07 完成）

| 项 | 结果 |
| --- | --- |
| 交付文档 | 11 份（INDEX + 00-overview + 01~10），**6926 行** |
| 锚点 | **1025 条，100% 通过** |
| 子 Agent 轮次 | 10 个，分 3 批；其中 4 个被要求回修（03 补 handoff、09 压行、02 修 YAML、07 压行） |
| 契约修订 | **6 次**（v1.1~v1.6），每次都是实测证伪了总控预设 |
| 实验验证 | 34 个实验真实跑通，**抓出 3 条错误结论并已回修** |
| 源码改动 | 0（`git status --porcelain` 为空）；未安装依赖、未执行构建 |

**最有价值的三条产出**（不是文档本身，而是过程）：

1. **FLOW-10 抓出 3 条错误**：`nextTick` 微任务行为、`key: null vs undefined`、`Dep.sc` 语义。
   全部经总控独立重跑实验确认后回修。这证明「多 Agent 写文档 + 独立 Agent 实测」这个组合是有效的。
2. **契约被修正 6 次**：说明**任务书给的印象（旧版本 API、行号、数量）不可信**，
   以本树代码为准这条纪律救了整套文档。
3. **两个校验脚本都是先做负向测试再用的**（故意造假锚点、故意不闭合 handoff 都必须报错），
   否则「100% 通过」毫无意义。
