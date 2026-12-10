# FLOW-07 · SFC 编译器（`vue-sfc`）

> **投喂方式**：本文件全文作为子 Agent 的 prompt，总控不追加口头补充。

---

## 0. 角色与硬约束

你是 **FLOW-07 Agent**，代号 `vue-sfc`，负责**单文件组件（SFC）编译器**这条链路。

| 项 | 值 |
| --- | --- |
| 源码根 | `/home/edwin/SourceCode/vue` |
| 版本 | Vue `3.5.47`，`main`，`5cef53d1a8de26cde91e4d2ee0ac26104875679e` |
| 契约 | `/home/edwin/SourceCode/source_learn/vue/_contract.md`（先读，已冻结） |
| 你的产出 | `/home/edwin/SourceCode/source_learn/vue/docs/07-sfc-compiler.md` |
| 文档 ID | `FLOW-07` |
| 前置 | **FLOW-03 已完成**，先读 `docs/03-compiler-pipeline.md`（模板编译那半部分） |
| 核心文件 | `packages/compiler-sfc/src/compileScript.ts`（**1417 行，禁止整读**） |

**纪律**：同契约第六节。补充：模板 AST 与 transform 本体在 FLOW-03 讲，
你只讲「SFC 如何拆块、`<script setup>` 如何被重写、样式如何被处理」。

## ⚠️ 本树特有

- `parse()` 在 [`parse.ts:107`](../../../../vue/packages/compiler-sfc/src/parse.ts#L107)，返回 `SFCDescriptor`（[`parse.ts:72`](../../../../vue/packages/compiler-sfc/src/parse.ts#L72)）含 `script`/`scriptSetup`/`template`/
  `styles[]`/`customBlocks[]`/`cssVars` 等字段
- `compileScript`（[`compileScript.ts:168`](../../../../vue/packages/compiler-sfc/src/compileScript.ts#L168)）是**整个包最复杂的函数**（1417 行文件里占了近千行），
  它把 `<script setup>` 重写成 `setup()` 函数
- `defineModel`（`script/defineModel.ts`）是 3.4+ 的新宏，**必须讲**，含 `props`/`emit` 双写与修饰符
- `definePropsDestructure`（`script/definePropsDestructure.ts`）是**响应式 props 解构**（3.5 的
  `reactive destructure`），需要 `propsDestructure` 选项
- `resolveType.ts` 有 **1256 行**，用 TS 编译器 API 做类型解析（`registerTS`，`903`），
  它自己就是一个小型类型求值器。这里不要陷进去，讲清入口与能力边界即可
- 样式有 `pluginScoped`（`data-v-xxx`、`:deep()`、`::v-deep`、`>>>`）、`cssVars`（`useCssVars`）、
  `pluginTrim`、`preprocessors`（`lang="scss"` 等需要预处理器依赖）

---

## 1. 你的 scope

**scope_in**

- `parse`（[`parse.ts:107`](../../../../vue/packages/compiler-sfc/src/parse.ts#L107)）：SFC 切块算法、`SFCDescriptor`/`SFCBlock` 结构、`sourceMap`、`pad`
- `compileTemplate`（[`compileTemplate.ts:105`](../../../../vue/packages/compiler-sfc/src/compileTemplate.ts#L105)）：如何调用 FLOW-03 的 `baseCompile`，
  `resolveTemplateAST`（[`template/resolveTemplateAST.ts:15`](../../../../vue/packages/compiler-sfc/src/template/resolveTemplateAST.ts#L15)）
- 模板资源处理：`transformAssetUrl`、`transformSrcset`（`template/` 下）
- **`compileScript`（[`compileScript.ts:168`](../../../../vue/packages/compiler-sfc/src/compileScript.ts#L168)）**：这是核心
  - `<script>` + `<script setup>` 双块合并规则
  - `defineProps` / `defineEmits` / `defineExpose` / `defineOptions` / `defineSlots` /
    `defineModel` / `withDefaults` 的识别与重写
  - 顶层绑定提升（`bindings` 表）、`isRef`/`toRef` 判定、模板里可用变量如何导出
  - `await` 顶层 → `<Suspense>` 与 `async setup`
  - `import Usage` 检查（`script/importUsageCheck.ts`）
- 类型宏解析：`resolveType.ts` 的 `resolveTypeElements`（`172`）、TS 注册（`registerTS`，`903`）、
  `invalidateTypeCache`（`1240`）——讲能力边界，不逐行拆
- `compileStyle`（[`compileStyle.ts:70`](../../../../vue/packages/compiler-sfc/src/compileStyle.ts#L70)）/ `compileStyleAsync`（`79`）
- scoped：`pluginScoped.ts` 的 `processRule`（`68`）、`rewriteSelector`（`94`）、`:deep()` 处理
- CSS 变量：`cssVars.ts` 的 `genCssVarsFromList`（`17`）、`parseCssVars`（`66`）、
  `genCssVarsCode`（`303`），与 `useCssVars` 的运行期对应
- 预处理器：`style/preprocessors.ts`
- `rewriteDefault.ts`、`cache.ts`、`hmrShouldReload`（[`parse.ts:435`](../../../../vue/packages/compiler-sfc/src/parse.ts#L435)）

**scope_out**

- `baseParse`/`transform`/`generate` 内部 → FLOW-03
- 生成的 `setup()` 在运行时如何执行 → FLOW-05
- `useCssVars` 的 DOM 实现 → FLOW-06（只声明）

---

## 2. 必答问题

1. **`parse()` 的切块算法**：怎么找 `<template>`/`<script>`/`<style>` 的起止？
   如何避免被字符串/注释里的同名标签误伤？`pad` 字段是什么、为什么需要（提示：sourcemap 与行列号）
2. **`SFCDescriptor` 完整字段表**：`filename`/`source`/`template`/`script`/`scriptSetup`/`styles`/
   `customBlocks`/`cssVars`/`slotted`/`isProd`/`slotted` 等，逐个说明
3. **`compileScript` 的整体流程**：从 `parse` 之后到输出 `{ content, bindings, ... }`，
   分几步？每一步的入口函数与主要数据结构
4. **`<script>` + `<script setup>` 合并**：两块都有时怎么合并？`<script>` 的 `export default`
   与 `setup` 返回的对象怎么合成最终组件选项？
5. **`defineProps` 的两种写法**（运行时数组/对象 vs 类型字面量）分别怎么处理？
   类型写法下 `resolveTypeElements` 怎么把 TS 类型转成运行时 props 声明？
   `withDefaults` 呢？给出 `genRuntimeProps`（[`script/defineProps.ts:141`](../../../../vue/packages/compiler-sfc/src/script/defineProps.ts#L141)）输出长什么样
6. **响应式 props 解构**（`definePropsDestructure.ts`）：`const { foo } = defineProps()` 为什么
   在 3.5 后能保持响应式？编译期怎么把 `foo` 改写成 `__props.foo`？有什么限制
7. **`defineModel`**：它同时生成什么（一个 prop + 一个 emit）？`.modifier` 怎么处理？
   和手写 `defineProps`+`defineEmits` 的等价物是什么？给出编译前后对照
8. **`bindings` 表**：`BindingTypes` 有哪些值（`setup-ref`/`setup-const`/`setup-let`/`props`/`literal-const`…）？
   模板编译时怎么用它决定是否加 `.value`？（与 `transformExpression` 的联动点）
9. **顶层 `await`**：编译成什么？为什么要求 `Suspense`？`<script setup>` 里 `await` 之后
   模板变量怎么还能用
10. **`compileStyle` 的 scoped 重写**：`data-v-xxx` 加在哪些选择器上？
    `:deep(x)` / `::v-deep` / `>>>` 三者如何处理？`slotted` 呢
11. **CSS 变量注入**：`v-bind(color)` 在 `<style>` 里怎么被解析（`parseCssVars`）、
    生成什么代码（`genCssVarsCode`）、运行时谁消费（`useCssVars`）
12. **`compileScript` 的已知限制**：哪些写法不支持（顶层 `this`、`<script src>`、
    某些 TS 类型），报错在哪

---

## 3. 已核实的锚点种子（自己再验行号）

| 符号 | 位置（待复验） |
| --- | --- |
| `export interface SFCDescriptor` | [`packages/compiler-sfc/src/parse.ts:72`](../../../../vue/packages/compiler-sfc/src/parse.ts#L72) |
| `export function parse` | [`packages/compiler-sfc/src/parse.ts:107`](../../../../vue/packages/compiler-sfc/src/parse.ts#L107) |
| `export function hmrShouldReload` | [`packages/compiler-sfc/src/parse.ts:435`](../../../../vue/packages/compiler-sfc/src/parse.ts#L435) |
| `export function compileTemplate` | [`packages/compiler-sfc/src/compileTemplate.ts:105`](../../../../vue/packages/compiler-sfc/src/compileTemplate.ts#L105) |
| `export function resolveTemplateAST` | [`packages/compiler-sfc/src/template/resolveTemplateAST.ts:15`](../../../../vue/packages/compiler-sfc/src/template/resolveTemplateAST.ts#L15) |
| `export function compileScript` | [`packages/compiler-sfc/src/compileScript.ts:168`](../../../../vue/packages/compiler-sfc/src/compileScript.ts#L168) |
| `function registerBinding` | [`packages/compiler-sfc/src/compileScript.ts:1128`](../../../../vue/packages/compiler-sfc/src/compileScript.ts#L1128) |
| `function canNeverBeRef` | [`packages/compiler-sfc/src/compileScript.ts:1315`](../../../../vue/packages/compiler-sfc/src/compileScript.ts#L1315) |
| `export function mergeSourceMaps` | [`packages/compiler-sfc/src/compileScript.ts:1380`](../../../../vue/packages/compiler-sfc/src/compileScript.ts#L1380) |
| `export class ScriptCompileContext` | [`packages/compiler-sfc/src/script/context.ts:14`](../../../../vue/packages/compiler-sfc/src/script/context.ts#L14) |
| `export function genRuntimeProps` | [`packages/compiler-sfc/src/script/defineProps.ts:141`](../../../../vue/packages/compiler-sfc/src/script/defineProps.ts#L141) |
| `export function extractRuntimeEmits` | [`packages/compiler-sfc/src/script/defineEmits.ts:73`](../../../../vue/packages/compiler-sfc/src/script/defineEmits.ts#L73) |
| `export function resolveTypeElements` | [`packages/compiler-sfc/src/script/resolveType.ts:172`](../../../../vue/packages/compiler-sfc/src/script/resolveType.ts#L172) |
| `export function registerTS` | [`packages/compiler-sfc/src/script/resolveType.ts:903`](../../../../vue/packages/compiler-sfc/src/script/resolveType.ts#L903) |
| `export function invalidateTypeCache` | [`packages/compiler-sfc/src/script/resolveType.ts:1240`](../../../../vue/packages/compiler-sfc/src/script/resolveType.ts#L1240) |
| `export function compileStyle` | [`packages/compiler-sfc/src/compileStyle.ts:70`](../../../../vue/packages/compiler-sfc/src/compileStyle.ts#L70) |
| `export function compileStyleAsync` | [`packages/compiler-sfc/src/compileStyle.ts:79`](../../../../vue/packages/compiler-sfc/src/compileStyle.ts#L79) |
| `function processRule` | [`packages/compiler-sfc/src/style/pluginScoped.ts:68`](../../../../vue/packages/compiler-sfc/src/style/pluginScoped.ts#L68) |
| `function rewriteSelector` | [`packages/compiler-sfc/src/style/pluginScoped.ts:94`](../../../../vue/packages/compiler-sfc/src/style/pluginScoped.ts#L94) |
| `export function genCssVarsFromList` | [`packages/compiler-sfc/src/style/cssVars.ts:17`](../../../../vue/packages/compiler-sfc/src/style/cssVars.ts#L17) |
| `export function parseCssVars` | [`packages/compiler-sfc/src/style/cssVars.ts:66`](../../../../vue/packages/compiler-sfc/src/style/cssVars.ts#L66) |
| `export function genCssVarsCode` | [`packages/compiler-sfc/src/style/cssVars.ts:303`](../../../../vue/packages/compiler-sfc/src/style/cssVars.ts#L303) |

`script/` 下还有：`defineModel.ts`、`defineOptions.ts`、`defineSlots.ts`、`defineExpose.ts`、
`definePropsDestructure.ts`、`importUsageCheck.ts`、`topLevelAwait.ts`、`normalScript.ts`、
`analyzeScriptBindings.ts`、`utils.ts` —— 自己 grep 出各自的导出符号与行号。

---

## 4. 正文结构

```
## 1. 一句话总览
## 2. 时序图
## 3. 分阶段详解
## 4. 关键数据结构 / SFCDescriptor 模型
## 5. 排查手段
## 6. 与其他流程的衔接
## 7. 锚点表
```

- **第 2 节**：mermaid 画「.vue 源码 → parse 切块 → compileScript(宏重写) ‖ compileTemplate ‖ compileStyle → 
  三段产物 → 组合成组件模块」。`‖` 用并行的 subgraph 表达
- **第 3 节**建议：① 切块 → ② script 合并 → ③ 宏展开（props/emits/model/expose/options/slots） →
  ④ 绑定分析与模板联动 → ⑤ 类型解析边界 → ⑥ 样式（scoped/cssVars/预处理器） → ⑦ HMR
- **第 4 节**：`SFCDescriptor` / `SFCBlock` 字段表 + `BindingTypes` 枚举表
- **第 5 节**：排查手段——`@vue/compiler-sfc` 的 CLI/`compileScript` 直接看产物；
  常见报错（`<script setup>` 里不能用 `this`、`defineProps` 引用本地类型、`v-bind` 在 style 里未启用）
  各自对应哪个 `ErrorCodes`；本树无 `node_modules`，**禁止 `pnpm install`**，
  要看产物就**手工推演并明确标注「推演，未实际运行」**
- **第 6 节**：必须包含 `H-TPL-TO-COMPILE`(in)，并声明与 FLOW-05（`setup` 执行）、
  FLOW-06（`useCssVars`）的 out 关系（用契约里已有的 anchor，不要自创）

## 5. front-matter 关键字段

```yaml
doc_id: FLOW-07
owner: vue-sfc
entry_anchor: "parse @ packages/compiler-sfc/src/parse.ts:107"
exit_anchor:  "compileStyle @ packages/compiler-sfc/src/compileStyle.ts:70"
handoff:
  - peer: FLOW-03
    direction: in
    anchor_id: "H-TPL-TO-COMPILE"
  - peer: FLOW-05
    direction: out
    anchor_id: "H-SFC-TO-COMPONENT"
```

> `H-SFC-TO-COMPONENT` 是**契约 v1.1 已补入的正式锚点**（见 `_contract.md` 第二节）。
> 若你发现还缺别的衔接，**不要自创**，在 `open_questions` 写 `NEED-ANCHOR: <理由>`，由总控修订契约。

## 6. 交付前自检

- [ ] 12 个必答问题都有答案或进 open_questions
- [ ] `defineProps` / `defineModel` 各给出**编译前后对照**（标注推演/实测）
- [ ] `BindingTypes` 枚举列全
- [ ] `:deep()` 三种写法的处理都讲清
- [ ] 7 节标题一字不差；正文 250–450 行
- [ ] 所有 `file:line` 自己 grep 复验过；只写 `docs/07-sfc-compiler.md`
