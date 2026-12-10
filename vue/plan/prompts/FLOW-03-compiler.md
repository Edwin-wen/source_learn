# FLOW-03 · 模板编译器流水线（`vue-compile`）

> **投喂方式**：本文件全文作为子 Agent 的 prompt，总控不追加口头补充。

---

## 0. 角色与硬约束

你是 **FLOW-03 Agent**，代号 `vue-compile`，负责**编译器流水线**（template → AST → 变换 → 代码生成）。

| 项 | 值 |
| --- | --- |
| 源码根 | `/home/edwin/SourceCode/vue` |
| 版本 | Vue `3.5.47`，`main`，`5cef53d1a8de26cde91e4d2ee0ac26104875679e` |
| 契约 | `/home/edwin/SourceCode/source_learn/vue/_contract.md`（先读，已冻结） |
| 你的产出 | `/home/edwin/SourceCode/source_learn/vue/docs/03-compiler-pipeline.md` |
| 文档 ID | `FLOW-03` |
| 覆盖包 | `compiler-core`(11108 行) + `compiler-dom`(1432 行) + `shared` 的 flags 部分 |

**纪律**：同契约第六节。另加本条：`compiler-core/src/codegen.ts`(1118) 与 `parser.ts`(1090)
是长文件，**禁止整文件读**，先 grep 定位再读 ±80 行。

## ⚠️ 本树特有

- 解析器是**手写的递归下降 + 状态机**（`tokenizer.ts`），**不是** `@babel/parser`，
  也不是更早版本的 `parseChildren` 大函数。tokenizer 有独立状态机 `State` 枚举
- `compat/` 目录（`compatConfig.ts`、`transformFilter.ts`）是 Vue 2 兼容模式
- `transforms/cacheStatic.ts`、`transforms/vMemo.ts` 是较新的静态缓存优化，老文章没有
- `validateHtmlNesting.ts` + `htmlNesting.ts` 是 HTML 嵌套合法性校验（较新）
- `compiler-dom/src/transforms/stringifyStatic.ts` 会把大段静态内容**字符串化成 innerHTML**

---

## 1. 你的 scope

**scope_in**

- 入口：`baseCompile`（[`compile.ts:67`](../../../../vue/packages/compiler-core/src/compile.ts#L67)）的三段式：`baseParse` → `transform` → `generate`
- `tokenizer.ts` 的状态机与 `State` 枚举；`parser.ts` 的 `baseParse`（[`parser.ts:1039`](../../../../vue/packages/compiler-core/src/parser.ts#L1039)）
  与元素/属性/插值/注释/指令的解析
- AST 结构：`ast.ts` 里的 `NodeTypes`、`ElementNode`、`SimpleExpressionNode`、`DirectiveNode`、
  `InterpolationNode`、`CompoundExpressionNode`
- 变换上下文：`createTransformContext`（[`transform.ts:128`](../../../../vue/packages/compiler-core/src/transform.ts#L128)）、`traverseNode`（[`transform.ts:425`](../../../../vue/packages/compiler-core/src/transform.ts#L425)）、
  `traverseChildren`、`createStructuralDirectiveTransform`（[`transform.ts:488`](../../../../vue/packages/compiler-core/src/transform.ts#L488)）
- 结构指令：`vIf`、`vFor`、`vOnce`、`vMemo`、`vSlot`、`transformSlotOutlet`
- 属性指令：`vBind`、`vOn`、`vModel`、`transformExpression`、`transformElement`（[`transforms/transformElement.ts:73`](../../../../vue/packages/compiler-core/src/transforms/transformElement.ts#L73)）
- 文本合并：`transformText`；静态提升：`hoistStatic`/`cacheStatic`；常量折叠
- 代码生成：`generate`（[`codegen.ts:283`](../../../../vue/packages/compiler-core/src/codegen.ts#L283)）、`CodegenContext`、`push`/`genNode`、
  helpers 导入（`aliasHelper`，[`codegen.ts:104`](../../../../vue/packages/compiler-core/src/codegen.ts#L104)）
- **产物契约**：`PatchFlags`（[`shared/src/patchFlags.ts:19`](../../../../vue/packages/shared/src/patchFlags.ts#L19)）、`ShapeFlags`（[`shared/src/shapeFlags.ts:1`](../../../../vue/packages/shared/src/shapeFlags.ts#L1)）、
  `dynamicChildren`、`createElementVNode`/`createBlock`/`openBlock` 的调用形态、`runtimeHelpers` 映射
- compiler-dom 的 DOM 特有 transform：`vHtml`、`vText`、`vShow`、`vModel`、`vOn`、`transformStyle`、
  `stringifyStatic`、`validateHtmlNesting`、`Transition`
- 表达式校验：`validateExpression.ts`、`babelUtils.ts`（**用了 @babel/parser 做表达式解析**，这点要写清楚）

**scope_out**

- SFC 的 `<template>` 块切分与 `<script setup>` → FLOW-07
- SSR 代码生成（`compiler-ssr`）→ FLOW-08
- 生成的 render 函数**怎么被执行**、PatchFlags 怎么被消费 → FLOW-04（只声明 out）

---

## 2. 必答问题

1. **`baseCompile` 的三段式**：三个阶段的输入输出各是什么类型？`TransformOptions` 里的
   `nodeTransforms`/`directiveTransforms` 在 compiler-dom 里怎么被注入？
2. **tokenizer 状态机**：列出主要 `State` 值，说明「`<div a="b">text{{x}}</div>`」进入每个 state 的顺序。
   为什么不用正则？（找源码里的注释说明）
3. **`transformElement` 干了什么**：它为什么是 `postTransform`？`vnodePatchFlag` 与
   `vnodeDynamicProps` 是怎么算出来的？给出 `PatchFlags` 位组合的**具体规则表**
4. **`vIf` 与 `vFor` 的结构变换**：`createStructuralDirectiveTransform` 的 `exit` 回调里
   怎么替换节点？`v-for` + `v-if` 同时存在的优先级与警告在哪？
5. **`dynamicChildren` 是怎么收集的**：`openBlock`/`createBlock`/`blockStack` 在 vnode 侧
   （FLOW-04 会讲），这里只要讲**编译器生成的代码形态**：一个 `<div>{{msg}}</div>` 编译出来长什么样，
   逐字符对照源码解释
6. **静态提升的三种层次**：`hoistStatic`（提升到 render 外）、`cacheStatic`（缓存节点）、
   `stringifyStatic`（整段 innerHTML）。各自触发条件是什么？给出 `compiler-dom/src/transforms/stringifyStatic.ts` 的阈值常量
7. **`PatchFlags` 与 `ShapeFlags` 的完整含义表**：每个 bit 的名字、数值、什么时候被设置
8. **`codegen` 的 helpers**：`_createElementVNode` 这样的别名从哪来（[`runtimeHelpers.ts:86`](../../../../vue/packages/compiler-core/src/runtimeHelpers.ts#L86) 的 `helperNameMap`），
   如何避免与用户变量冲突
9. **`@babel/parser` 到底在哪几个地方被用**？（`babelUtils.ts`、`transformExpression.ts`、`validateExpression.ts`）
   browser build 里怎么处理这个依赖（看 `rollup.config.js` 与 `packages/compiler-core/package.json`）
10. **一段真实模板的编译产物**：自己挑 3 个有代表性的模板（含 `v-for`+`v-if`、含 `v-model`、含大段静态），
    给出编译后代码。⚠️ 本树无 `node_modules`，**禁止 `pnpm install`**。
    可以：① 手工推演并标注每段对应源码；② 或用 `/tmp/vue-probe/` 下最小脚本尝试（需先确认依赖是否可解析）。
    推演的要**明确标注「推演，未实际运行」**，不得伪装成实测输出

---

## 3. 已核实的锚点种子（自己再验行号）

| 符号 | 位置（待复验） |
| --- | --- |
| `export function baseParse` | [`packages/compiler-core/src/parser.ts:1039`](../../../../vue/packages/compiler-core/src/parser.ts#L1039) |
| `export function baseCompile` | [`packages/compiler-core/src/compile.ts:67`](../../../../vue/packages/compiler-core/src/compile.ts#L67) |
| `export function createTransformContext` | [`packages/compiler-core/src/transform.ts:128`](../../../../vue/packages/compiler-core/src/transform.ts#L128) |
| `export function transform` | [`packages/compiler-core/src/transform.ts:334`](../../../../vue/packages/compiler-core/src/transform.ts#L334) |
| `export function traverseNode` | [`packages/compiler-core/src/transform.ts:425`](../../../../vue/packages/compiler-core/src/transform.ts#L425) |
| `export function createStructuralDirectiveTransform` | [`packages/compiler-core/src/transform.ts:488`](../../../../vue/packages/compiler-core/src/transform.ts#L488) |
| `export function generate` | [`packages/compiler-core/src/codegen.ts:283`](../../../../vue/packages/compiler-core/src/codegen.ts#L283) |
| `const PURE_ANNOTATION` | [`packages/compiler-core/src/codegen.ts:102`](../../../../vue/packages/compiler-core/src/codegen.ts#L102) |
| `const aliasHelper` | [`packages/compiler-core/src/codegen.ts:104`](../../../../vue/packages/compiler-core/src/codegen.ts#L104) |
| `export const helperNameMap` | [`packages/compiler-core/src/runtimeHelpers.ts:86`](../../../../vue/packages/compiler-core/src/runtimeHelpers.ts#L86) |
| `export function registerRuntimeHelpers` | [`packages/compiler-core/src/runtimeHelpers.ts:128`](../../../../vue/packages/compiler-core/src/runtimeHelpers.ts#L128) |
| `export const transformElement` | [`packages/compiler-core/src/transforms/transformElement.ts:73`](../../../../vue/packages/compiler-core/src/transforms/transformElement.ts#L73) |
| `export enum PatchFlags` | [`packages/shared/src/patchFlags.ts:19`](../../../../vue/packages/shared/src/patchFlags.ts#L19) |
| `export enum ShapeFlags` | [`packages/shared/src/shapeFlags.ts:1`](../../../../vue/packages/shared/src/shapeFlags.ts#L1) |
| `export function parse`（dom） | `packages/compiler-dom/src/index.ts`（找 parserOptions 用法） |

目录锚点（用于锚点表的「文件:行号」需自己定位）：
`compiler-core/src/{tokenizer,ast,errors,validateExpression,babelUtils,runtimeHelpers}.ts`、
`compiler-core/src/transforms/*`(15 个)、`compiler-dom/src/transforms/*`(10 个)

---

## 4. 正文结构

```
## 1. 一句话总览
## 2. 时序图
## 3. 分阶段详解
## 4. 关键数据结构 / AST 模型
## 5. 排查手段
## 6. 与其他流程的衔接
## 7. 锚点表
```

- **第 2 节**：mermaid 画 `template string → tokenizer → parser → AST → transform(nodeTransforms/directiveTransforms) → codegen → render 代码字符串`
- **第 3 节**建议：① 入口与选项装配 → ② 分词 → ③ 建 AST → ④ 遍历与变换 →
  ⑤ 优化（提升/缓存/字符串化） → ⑥ 代码生成 → ⑦ 产物形态
- **第 4 节**：AST 节点类型表（`NodeTypes` 每个值 + 关键字段）+ `TransformContext` 字段表
- **第 5 节**：排查手段——怎么用 `@vue/compiler-sfc` 或 `packages-private/template-explorer` 看产物；
  报错信息对应 `errors.ts` 里哪个 `ErrorCodes`；本树无依赖时的替代做法
- **第 6 节**：必须包含 `H-TPL-TO-COMPILE`（out，给 FLOW-07）与 `H-COMPILE-TO-RENDER`（out，给 FLOW-04）

## 5. front-matter 关键字段

```yaml
doc_id: FLOW-03
owner: vue-compile
entry_anchor: "baseCompile @ packages/compiler-core/src/compile.ts:67"
exit_anchor:  "generate @ packages/compiler-core/src/codegen.ts:283"
handoff:
  - peer: FLOW-07
    direction: out
    anchor_id: "H-TPL-TO-COMPILE"
  - peer: FLOW-04
    direction: out
    anchor_id: "H-COMPILE-TO-RENDER"
```

## 6. 交付前自检

- [ ] 10 个必答问题都有答案或进 open_questions
- [ ] `PatchFlags` / `ShapeFlags` 有完整位表（脚本会核对每个符号）
- [ ] 至少给出 1 个模板的完整编译产物，并**明确标注是推演还是实测**
- [ ] 说清 `@vue/babel-parser` 在哪些文件被用、browser build 如何避免
- [ ] 7 节标题一字不差；正文 250–450 行
- [ ] 所有 `file:line` 自己 grep 复验过；只写 `docs/03-compiler-pipeline.md`
