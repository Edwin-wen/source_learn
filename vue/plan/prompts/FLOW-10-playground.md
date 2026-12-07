# FLOW-10 · 只读实验：把结论跑出来（`vue-dev`）

> **投喂方式**：本文件全文作为子 Agent 的 prompt，总控不追加口头补充。

---

## 0. 角色与硬约束

你是 **FLOW-10 Agent**，代号 `vue-dev`。你**不是**写第 11 条流程文档的，
你是这个项目的**机械验证者**：把 FLOW-01/02/04 里那些「读代码得出的结论」用**真实运行**证实或推翻。

| 项 | 值 |
| --- | --- |
| 源码根 | `/home/edwin/SourceCode/vue` |
| 版本 | Vue `3.5.47`，`main`，`5cef53d1a8de26cde91e4d2ee0ac26104875679e` |
| 契约 | `/home/edwin/SourceCode/source_learn/vue/_contract.md`（先读**第三节**「只读实验约定」） |
| 你的产出 | `/home/edwin/SourceCode/source_learn/vue/docs/10-reactivity-playground.md` |
| 文档 ID | `FLOW-10` |
| 前置 | FLOW-01、FLOW-02、FLOW-04 全部完成 |

## ⚠️ 环境事实（总控实测）

- 本机 `node -v` = **v24.15.0**
- ⚠️ 用 `--experimental-transform-types`，**不要用 `--experimental-strip-types`**：本树用了 TS 参数属性，strip 会报 `ERR_UNSUPPORTED_TYPESCRIPT_SYNTAX`（FLOW-01 已实测）
- ⚠️ reactivity 的 `index.ts` 用无后缀 `./ref` 导入，直跑会 `ERR_MODULE_NOT_FOUND`，需在 `/tmp` 下自建软链或先 tsc 编译
- 本仓库 **没有 `node_modules`**（`ls node_modules` → 不存在）
- **禁止 `pnpm install`**：会写 `node_modules`、可能改 `pnpm-lock.yaml`，污染工作区
- `packages/reactivity` 与 `packages/shared` 是**零外部运行时依赖**的纯 TS，
  理论上可以直接用 `node --experimental-transform-types` 跑（前提是解决无后缀导入）
- `packages/runtime-core` 依赖 `@vue/shared`、`@vue/reactivity` 等**裸导入**，
  直接跑会 `ERR_MODULE_NOT_FOUND`。要跑就得在 `/tmp` 下建软链或改 import 路径

**你的工作区是 `/tmp/vue-probe/`**，不要在 `/home/edwin/SourceCode/vue` 或
`source_learn` 下留任何临时文件（文档除外）。

---

## 1. 你的 scope

**scope_in**

- 用 `/tmp/vue-probe/` 下的脚本实测 **reactivity 层**：
  1. `effect` 的执行次数、`stop` 后是否还触发
  2. `ref` / `reactive` 的嵌套依赖：读 `a.b.c` 是否会同时收集 `a`、`a.b`
  3. `computed` 的惰性与缓存：连续读 3 次 `c.value`，getter 执行几次
  4. `computed` 链：`c1 = computed(() => a.value * 2)`、`c2 = computed(() => c1.value + 1)`，
     改 `a` 后 `c2` 的 getter 执行几次
  5. `batch`/`startBatch`/`endBatch` 与普通写的行为差异
  6. `effectScope` 的 `stop` 是否级联
  7. `triggerRef` 在 `shallowRef` 上的行为
  8. `reactive(array)` 的 `push` 触发几次（验证数组 instrumentations）
- 尽可能实测 **scheduler 层**（若能解决裸导入）：
  9. 连续改 `state.x` 3 次，flush 后回调执行几次（去重）
  10. `nextTick` 的结算时机与 `Promise.resolve().then()` 的先后
- 尽可能实测 **vnode 层**（用 `packages/runtime-test`，它是纯内存 host，若能解决导入）：
  11. 一个含 `v-if` + `v-for` 的手写 vnode 树的 diff 结果（`serialize` 输出）

**scope_out**

- 不写新的流程分析文档（那是 01–09 的活）
- 不修改 `packages/` 下任何源码
- 不跑 `pnpm test` / `pnpm build`（需要 node_modules）

---

## 2. 必须遵守的实验方法

1. **先探明可行性**：`node --experimental-transform-types /tmp/vue-probe/probe0.ts`，
   脚本内容 `import { ref } from '/home/edwin/SourceCode/vue/packages/reactivity/src/index.ts'`。
   跑不通就记录**真实报错原文**，然后尝试第 2 种方案（`/tmp/vue-probe/node_modules/@vue/shared` 软链）。
   **两种都失败**就把「reactivity 无法直接跑」写成结论 + 报错原文，转去做纯手工推演并在文档里明说
2. **每条实测必须贴**：① 脚本完整内容（可折叠）、② 运行命令（含 node 版本）、③ **真实输出原文**
3. **禁止编造输出**。总控会抽查重跑。跑出来的结果和 FLOW-01/02/04 文档**不一致时**，
   不要改实测结果去迁就文档，而是：
   - 在文档里并列写出「文档结论」与「实测结果」
   - 明确指出哪边可能错
   - 写进 `open_questions`，并在最后给总控一份「需要回修的文档清单」
4. 所有用到 ES2022+ 语法的脚本没问题（node 24），但**不要用 TS 装饰器**（transform-types 不支持）

---

## 3. 文档结构（**这一份允许偏离 7 节模板**）

本文件是实验报告，结构如下（契约里对 FLOW-10 有豁免）：

```
## 1. 一句话总览
## 2. 实验环境与方法
## 3. 实验清单与结果（逐个实验一节）
## 4. 与文档结论的差异
## 5. 可复现步骤
## 6. 与其他流程的衔接
## 7. 锚点表
```

- **第 2 节**：node 版本、无 node_modules 的事实、你实际采用的导入方案、踩到的坑
- **第 3 节**：每个实验一个 `### 3.x`，含「假设 / 脚本 / 命令 / 输出 / 结论」
- **第 4 节**：**这一节是本文件的产出价值所在**，列出所有实测与文档不一致的点
- **第 5 节**：别人怎么在你的基础上重跑（完整命令序列）
- **第 7 节**：锚点表里放「实验脚本引用的源码位置」

## 4. front-matter

```yaml
---
doc_id: FLOW-10
title: 只读实验：响应式与调度的实测验证
owner: vue-dev
status: done
confidence: high        # 有实测支撑
repo: /home/edwin/SourceCode/vue
version: 3.5.47
commit: 5cef53d1a8de26cde91e4d2ee0ac26104875679e
scope_in: ["reactivity 实测", "scheduler 实测", "runtime-test 实测"]
scope_out: ["源码修改", "pnpm install", "构建"]
entry_anchor: "ref @ packages/reactivity/src/ref.ts:64"
exit_anchor:  "flushJobs @ packages/runtime-core/src/scheduler.ts:283"
handoff:
  - peer: FLOW-01
    direction: in
    anchor_id: "H-REACT-TO-SCHED"
  - peer: FLOW-02
    direction: in
    anchor_id: "H-REACT-TO-SCHED"
  - peer: FLOW-04
    direction: in
    anchor_id: "H-SCHED-TO-RENDER"
open_questions: []
---
```

## 5. 交付前自检

- [ ] 至少 **6 个实验**有真实输出（不是推演）
- [ ] 每个实验都有完整脚本 + 命令 + 原始输出
- [ ] 第 4 节列出所有「文档 vs 实测」的差异，**哪怕差异为空也要写「无差异」并说明覆盖了哪些结论**
- [ ] 没有在 `/home/edwin/SourceCode` 下留临时文件（用 `ls` 自证）
- [ ] 没有 `pnpm install`、没有改源码（用 `git status --porcelain` 自证，输出贴进文档）
- [ ] 只写 `docs/10-reactivity-playground.md`
