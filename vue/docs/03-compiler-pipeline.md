---
doc_id: FLOW-03
title: 模板编译器流水线（template → AST → transform → codegen）
owner: vue-compile
status: done
confidence: high
repo: /home/edwin/SourceCode/vue
version: 3.5.47
commit: 5cef53d1a8de26cde91e4d2ee0ac26104875679e
scope_in:
  - "baseCompile 三段式：baseParse → transform → generate"
  - "tokenizer 状态机（State 枚举）与 parser 建 AST"
  - "AST 节点模型（NodeTypes / ElementTypes / ConstantTypes）"
  - "TransformContext、traverseNode、createStructuralDirectiveTransform"
  - "vIf / vFor / vOnce / vMemo / vSlot / transformSlotOutlet"
  - "vBind / vOn / vModel / transformExpression / transformElement"
  - "transformText、hoistStatic(cacheStatic)、stringifyStatic、常量折叠"
  - "generate / CodegenContext / runtimeHelpers 别名"
  - "PatchFlags / ShapeFlags 产物契约"
  - "compiler-dom 的 DOM 专有 transform 与 @babel/parser 使用面"
scope_out:
  - "SFC 的 <template> 块切分与 <script setup>（FLOW-07）"
  - "SSR 代码生成 compiler-ssr（FLOW-08）"
  - "生成的 render 函数如何执行、PatchFlags 如何被消费（FLOW-04）"

entry_anchor: "baseCompile @ packages/compiler-core/src/compile.ts:67"
exit_anchor:  "generate @ packages/compiler-core/src/codegen.ts:283"

handoff:
  - peer: FLOW-07
    direction: out
    anchor_id: "H-TPL-TO-COMPILE"
    from: "compiler-core 导出 baseParse / transform / generate / baseCompile 与 TransformContext 结构"
    to:   "compiler-sfc.compileTemplate 以 mode:module + prefixIdentifiers 调用 compiler.compile"
  - peer: FLOW-04
    direction: out
    anchor_id: "H-COMPILE-TO-RENDER"
    from: "codegen 产出 _createElementVNode/_createBlock、PatchFlags 数字字面量、hoisted 常量与 _cache[N]"
    to:   "renderer.patch 读取 vnode.patchFlag 与 dynamicChildren 走快速分支"

open_questions:
  - "本仓库无 node_modules 且禁止 pnpm install，无法在本机实跑 @vue/compiler-dom；文中「实测」产物全部逐字取自仓库内 vitest 快照文件，未在本机重新生成。"
  - "tokenizer 为何不用正则：源码与 CHANGELOG 均无显式论证，只有 tokenizer.ts:943 一句排序性能注释；不结论，仅记录证据。"
---

## 1. 一句话总览

Vue 3 模板编译器是**纯函数式三段流水线**：`baseCompile`（[`packages/compiler-core/src/compile.ts:67`](../../../vue/packages/compiler-core/src/compile.ts#L67)）把模板串交给手写状态机 tokenizer 逐字符切分， `baseParse`（[`packages/compiler-core/src/parser.ts:1039`](../../../vue/packages/compiler-core/src/parser.ts#L1039)）在 tokenizer 回调里造出 `RootNode` AST， `transform`（[`packages/compiler-core/src/transform.ts:334`](../../../vue/packages/compiler-core/src/transform.ts#L334)）用一串 `NodeTransform`/`DirectiveTransform` 在进入与退出两个时机改写 AST 并挂上 `VNodeCall` 代码生成节点，最后 `generate`（[`packages/compiler-core/src/codegen.ts:283`](../../../vue/packages/compiler-core/src/codegen.ts#L283)）把这棵树（含最小 JS AST 子集）序列化成 render 函数源码字符串。整条链**不碰 DOM、不碰响应式、不执行用户代码**；唯一外部查询是 `@babel/parser` 的表达式语法分析，被 `!__BROWSER__` 严格限制。

## 2. 时序图

```mermaid
flowchart TD
    T["template string"] --> C["baseCompile @ compile.ts:67"]
    C --> O["选项归一<br/>prefixIdentifiers / cacheHandlers / scopeId 校验"]
    O --> TK["Tokenizer.parse @ tokenizer.ts:945<br/>while + switch(State)"]
    TK -->|"ontext / onopentagname / ondirname / oninterpolation"| P["baseParse @ parser.ts:1039<br/>回调里 addNode 建树"]
    P --> A["RootNode AST @ ast.ts:104"]
    A --> TC["createTransformContext @ transform.ts:128"]
    TC --> TN["traverseNode @ transform.ts:425<br/>收集 exitFns"]
    TN --> CH["traverseChildren @ transform.ts:406<br/>递归子节点"]
    CH --> SD["结构指令替换节点<br/>vIf / vFor 的 replaceNode"]
    SD --> EX["exitFns 逆序执行<br/>transformElement / transformText 收尾"]
    EX --> CS["cacheStatic @ cacheStatic.ts:40<br/>仅 hoistStatic=true"]
    CS --> HS["transformHoist = stringifyStatic<br/>compiler-dom 注入"]
    HS --> RC["createRootCodegen @ transform.ts:358"]
    RC --> G["generate @ codegen.ts:283"]
    G --> PRE["genModulePreamble / genFunctionPreamble<br/>helpers 别名 + hoists"]
    PRE --> GV["genVNodeCall @ codegen.ts:817<br/>patchFlag 字面量"]
    GV --> OUT["render 源码字符串 @ CodegenResult.code"]
```

## 3. 分阶段详解

### 3.1 入口与选项装配

`baseCompile` 收 `string | RootNode`（[`packages/compiler-core/src/compile.ts:68`](../../../vue/packages/compiler-core/src/compile.ts#L68)），SFC 因此可传已解析 AST 复用。三处硬校验：browser 构建禁 `prefixIdentifiers` 与 `mode:'module'`（[`packages/compiler-core/src/compile.ts:74`](../../../vue/packages/compiler-core/src/compile.ts#L74)）；`cacheHandlers` 必须伴随 `prefixIdentifiers`（[`packages/compiler-core/src/compile.ts:85`](../../../vue/packages/compiler-core/src/compile.ts#L85)，否则 `X_CACHE_HANDLER_NOT_SUPPORTED`）；`scopeId` 只在 module 模式可用（[`packages/compiler-core/src/compile.ts:88`](../../../vue/packages/compiler-core/src/compile.ts#L88)）。随后 `const ast = isString(source) ? baseParse(...) : source`（[`packages/compiler-core/src/compile.ts:95`](../../../vue/packages/compiler-core/src/compile.ts#L95)）——三段式第一段。

`getBaseTransformPreset`（[`packages/compiler-core/src/compile.ts:32`](../../../vue/packages/compiler-core/src/compile.ts#L32)）返回 `[NodeTransform[], Record<string, DirectiveTransform>]`，顺序被标注「order is important」（[`packages/compiler-core/src/compile.ts:45`](../../../vue/packages/compiler-core/src/compile.ts#L45)）：`transformVBindShorthand → transformOnce → transformIf → transformMemo → transformFor → transformExpression → transformSlotOutlet → transformElement → trackSlotScopes → transformText`。用户 transform 追加末尾（[`packages/compiler-core/src/compile.ts:111`](../../../vue/packages/compiler-core/src/compile.ts#L111)），directive transform 用 `extend` 覆盖（[`packages/compiler-core/src/compile.ts:113`](../../../vue/packages/compiler-core/src/compile.ts#L113)）。

compiler-dom 注入点在 [`packages/compiler-dom/src/index.ts:42`](../../../vue/packages/compiler-dom/src/index.ts#L42)：`DOMNodeTransforms`（[`packages/compiler-dom/src/index.ts:27`](../../../vue/packages/compiler-dom/src/index.ts#L27)：`transformStyle`、`transformTransition`、dev 下的 `validateHtmlNesting`）排在 user transforms **之前**；`DOMDirectiveTransforms`（[`packages/compiler-dom/src/index.ts:33`](../../../vue/packages/compiler-dom/src/index.ts#L33)：`cloak/html/text/model/on/show`）合并进指令表；`transformHoist: __BROWSER__ ? null : stringifyStatic`（[`packages/compiler-dom/src/index.ts:62`](../../../vue/packages/compiler-dom/src/index.ts#L62)）。**`model`/`on` 在 DOM 层覆盖 core 版本**——这是 v-model 产物挂 `vModelText` 运行期指令的根因。

### 3.2 分词：手写状态机

`Tokenizer`（[`packages/compiler-core/src/tokenizer.ts:236`](../../../vue/packages/compiler-core/src/tokenizer.ts#L236)）移植自 htmlparser2（[`packages/compiler-core/src/tokenizer.ts:2`](../../../vue/packages/compiler-core/src/tokenizer.ts#L2) 的 MIT 声明），初始 `state = State.Text`（[`packages/compiler-core/src/tokenizer.ts:238`](../../../vue/packages/compiler-core/src/tokenizer.ts#L238)）。 `State`（[`packages/compiler-core/src/tokenizer.ts:87`](../../../vue/packages/compiler-core/src/tokenizer.ts#L87)）分六组：Text；插值三态（`InterpolationOpen`/`Interpolation`/`InterpolationClose`）；标签 9 态（`BeforeTagName`…`AfterClosingTagName`）；属性 12 态（`BeforeAttrName`、`InAttrName`、`InDirName`、`InDirArg`、`InDirDynamicArg`、`InDirModifier`、`AfterAttrName`、`BeforeAttrValue`、`InAttrValueDq/Sq/Nq`）；声明与处理指令；注释与 CDATA；特殊标签（`BeforeSpecialS`/`BeforeSpecialT`/`InRCDATA`）；另加 `InEntity`、`InSFCRootTagName`。主循环 `parse`（[`packages/compiler-core/src/tokenizer.ts:945`](../../../vue/packages/compiler-core/src/tokenizer.ts#L945)）是 `while + switch(state)`，注释直言「States that are more likely to be hit are higher up, as a performance improvement」（[`packages/compiler-core/src/tokenizer.ts:943`](../../../vue/packages/compiler-core/src/tokenizer.ts#L943)）。

`<div a="b">text{{x}}</div>` 的状态序列（推演，依据各 `stateXxx` 分支；每项格式为「输入 → 状态迁移（源码位置）→ 回调」）：

1. `<` → Text→BeforeTagName，位于 [`packages/compiler-core/src/tokenizer.ts:335`](../../../vue/packages/compiler-core/src/tokenizer.ts#L335)，回调 `ontext` 提交空段。
2. `div` → BeforeTagName→InTagName，见 [`packages/compiler-core/src/tokenizer.ts:560`](../../../vue/packages/compiler-core/src/tokenizer.ts#L560)。
3. 空格 → InTagName→BeforeAttrName，见 [`packages/compiler-core/src/tokenizer.ts:597`](../../../vue/packages/compiler-core/src/tokenizer.ts#L597)，回调 `onopentagname`。
4. `a` → BeforeAttrName→InAttrName，见 [`packages/compiler-core/src/tokenizer.ts:649`](../../../vue/packages/compiler-core/src/tokenizer.ts#L649)。
5. `="b"` → InAttrName→BeforeAttrValue→InAttrValueDq，见 [`packages/compiler-core/src/tokenizer.ts:793`](../../../vue/packages/compiler-core/src/tokenizer.ts#L793) 与 [`packages/compiler-core/src/tokenizer.ts:819`](../../../vue/packages/compiler-core/src/tokenizer.ts#L819)，回调 `onattribname`/`onattribdata`/`onattribend`。
6. `>` → BeforeAttrName→Text，见 [`packages/compiler-core/src/tokenizer.ts:649`](../../../vue/packages/compiler-core/src/tokenizer.ts#L649)，回调 `onopentagend`。
7. `text` → 留在 Text，见 [`packages/compiler-core/src/tokenizer.ts:335`](../../../vue/packages/compiler-core/src/tokenizer.ts#L335)，回调 `ontext`。
8. `{{` → Text→InterpolationOpen→Interpolation，见 [`packages/compiler-core/src/tokenizer.ts:355`](../../../vue/packages/compiler-core/src/tokenizer.ts#L355)；`}}` → Interpolation→InterpolationClose→Text，见 [`packages/compiler-core/src/tokenizer.ts:384`](../../../vue/packages/compiler-core/src/tokenizer.ts#L384)，回调 `oninterpolation`。
9. `</div>` → Text→BeforeTagName→BeforeClosingTagName，见 [`packages/compiler-core/src/tokenizer.ts:590`](../../../vue/packages/compiler-core/src/tokenizer.ts#L590)，回调 `onclosetag`。

为什么不用正则：源码只有 [`packages/compiler-core/src/tokenizer.ts:943`](../../../vue/packages/compiler-core/src/tokenizer.ts#L943) 这一句性能注释， `git log` 里 `6ec85ae87 chore: restructure parser files` 也只说重构，**没有显式论证**，已写入 `open_questions`。可用事实是：属性值要处理引号、实体、RCDATA、大段 CSS，且必须单趟线性并保留精确 `loc`。

### 3.3 建 AST

`baseParse`（[`packages/compiler-core/src/parser.ts:1039`](../../../vue/packages/compiler-core/src/parser.ts#L1039)）先铺平默认选项（`defaultParserOptions` 在 [`packages/compiler-core/src/parser.ts:70`](../../../vue/packages/compiler-core/src/parser.ts#L70)），按 `parseMode` 设 `tokenizer.mode`（[`packages/compiler-core/src/parser.ts:1067`](../../../vue/packages/compiler-core/src/parser.ts#L1067)），再 `tokenizer.parse(currentInput)`（[`packages/compiler-core/src/parser.ts:1085`](../../../vue/packages/compiler-core/src/parser.ts#L1085)）。建树全在 [`packages/compiler-core/src/parser.ts:100`](../../../vue/packages/compiler-core/src/parser.ts#L100) 那个 `new Tokenizer(stack, {...})` 回调对象里：`ontext`→`onText`（[`packages/compiler-core/src/parser.ts:595`](../../../vue/packages/compiler-core/src/parser.ts#L595)）、`onopentagname` 压 `stack`、`onclosetag`→`onCloseTag`（[`packages/compiler-core/src/parser.ts:617`](../../../vue/packages/compiler-core/src/parser.ts#L617)，含隐式闭合）、`ondirname`（[`packages/compiler-core/src/parser.ts:202`](../../../vue/packages/compiler-core/src/parser.ts#L202)，把 `.`/`:` 归一成 `bind`、`@`→`on`、`#`→`slot`）。所有节点经 `addNode`（[`packages/compiler-core/src/parser.ts:913`](../../../vue/packages/compiler-core/src/parser.ts#L913)）挂到 `currentOpenTag`。

收尾两步关键：`root.children = condenseWhitespace(root.children)`（[`packages/compiler-core/src/parser.ts:1087`](../../../vue/packages/compiler-core/src/parser.ts#L1087)，折叠函数在 [`packages/compiler-core/src/parser.ts:838`](../../../vue/packages/compiler-core/src/parser.ts#L838)）；`createExp`（[`packages/compiler-core/src/parser.ts:979`](../../../vue/packages/compiler-core/src/parser.ts#L979)）是**唯一调用 @babel/parser 的地方**—— `parseExpression(`(${content})`, options)`（[`packages/compiler-core/src/parser.ts:1010`](../../../vue/packages/compiler-core/src/parser.ts#L1010)），整块被 `!__BROWSER__ && !isStatic && prefixIdentifiers && parseMode !== Skip`（[`packages/compiler-core/src/parser.ts:987-993`](../../../vue/packages/compiler-core/src/parser.ts#L987-L993)）包住，简单标识符走 `exp.ast = null` 快路径。解析失败置 `exp.ast = false` 并报 `X_INVALID_EXPRESSION`（[`packages/compiler-core/src/errors.ts:181`](../../../vue/packages/compiler-core/src/errors.ts#L181)）。

### 3.4 遍历与变换

`createTransformContext`（[`packages/compiler-core/src/transform.ts:128`](../../../vue/packages/compiler-core/src/transform.ts#L128)）构造 `TransformContext`（[`packages/compiler-core/src/transform.ts:84`](../../../vue/packages/compiler-core/src/transform.ts#L84)）。核心状态：`helpers: Map<symbol,number>`（引用计数， `helper`/`removeHelper` 在 [`packages/compiler-core/src/transform.ts:207`](../../../vue/packages/compiler-core/src/transform.ts#L207)/`212`）、`hoists`、`cached`、`temps`、`identifiers`、`scopes:{vFor,vSlot,vPre,vOnce}`、`parent`/`grandParent`/`childIndex`/`currentNode`。 `replaceNode`（[`packages/compiler-core/src/transform.ts:226`](../../../vue/packages/compiler-core/src/transform.ts#L226)）与 `removeNode`（[`packages/compiler-core/src/transform.ts:239`](../../../vue/packages/compiler-core/src/transform.ts#L239)）是结构指令改写树的唯一手段。

`traverseNode`（[`packages/compiler-core/src/transform.ts:425`](../../../vue/packages/compiler-core/src/transform.ts#L425)）最精妙：**先把所有 nodeTransforms 跑一遍**，收集返回的 `exitFn`，每次检查 `context.currentNode` 是否被换掉/删除；再按 `node.type` switch 下钻（`IF` 走branches；`IF_BRANCH`/`FOR`/`ELEMENT`/`ROOT` 走 `traverseChildren`， [`packages/compiler-core/src/transform.ts:406`](../../../vue/packages/compiler-core/src/transform.ts#L406)）；最后 `while (i--) exitFns[i]()` **逆序**执行。这就是 `transformElement`/`transformText` 必须写成 exit 的原因：只有等子节点表达式处理完、props 合并完，才能算 patchFlag 与 children 形态。 `createStructuralDirectiveTransform`（[`packages/compiler-core/src/transform.ts:488`](../../../vue/packages/compiler-core/src/transform.ts#L488)）跳过 `TEMPLATE + v-slot`，**先把指令 `splice` 出 props 再交给 `fn`**（[`packages/compiler-core/src/transform.ts:508`](../../../vue/packages/compiler-core/src/transform.ts#L508) 注释：避免无限递归），并返回 `exitFns`。

### 3.5 结构指令：vIf / vFor

`transformIf`（[`packages/compiler-core/src/transforms/vIf.ts:44`](../../../vue/packages/compiler-core/src/transforms/vIf.ts#L44)）把 `if|else|else-if` 交给 `processIf`（[`packages/compiler-core/src/transforms/vIf.ts:85`](../../../vue/packages/compiler-core/src/transforms/vIf.ts#L85)）。 `v-if` 直接 `context.replaceNode(ifNode)`（[`packages/compiler-core/src/transforms/vIf.ts:123`](../../../vue/packages/compiler-core/src/transforms/vIf.ts#L123)）换成 `NodeTypes.IF`；`v-else` 回溯兄弟找最近的 IF 并 `sibling.branches.push(branch)`（[`packages/compiler-core/src/transforms/vIf.ts:187`](../../../vue/packages/compiler-core/src/transforms/vIf.ts#L187)），再手动 `traverseNode(branch, context)`（该分支已被摘出树）。 `createCodegenNodeForBranch`（[`packages/compiler-core/src/transforms/vIf.ts:219`](../../../vue/packages/compiler-core/src/transforms/vIf.ts#L219)）产出 ` 条件 ? 子块 : createCommentVNode("v-if")` 三元式（[`packages/compiler-core/src/transforms/vIf.ts:231`](../../../vue/packages/compiler-core/src/transforms/vIf.ts#L231)）。

`transformFor`（[`packages/compiler-core/src/transforms/vFor.ts:52`](../../../vue/packages/compiler-core/src/transforms/vFor.ts#L52)）→ `processFor`（[`packages/compiler-core/src/transforms/vFor.ts:259`](../../../vue/packages/compiler-core/src/transforms/vFor.ts#L259)），`replaceNode(forNode)` 在 [`packages/compiler-core/src/transforms/vFor.ts:297`](../../../vue/packages/compiler-core/src/transforms/vFor.ts#L297)。fragment flag 见 [`packages/compiler-core/src/transforms/vFor.ts:104`](../../../vue/packages/compiler-core/src/transforms/vFor.ts#L104)：source 常量 → `STABLE_FRAGMENT`；有 key → `KEYED_FRAGMENT`；否则 `UNKEYED_FRAGMENT`。 `<template v-for>` 多子节点再包一层 `STABLE_FRAGMENT`（[`packages/compiler-core/src/transforms/vFor.ts:166`](../../../vue/packages/compiler-core/src/transforms/vFor.ts#L166)）；单元素复用子节点 codegenNode 并按需升降 block（[`packages/compiler-core/src/transforms/vFor.ts:189`](../../../vue/packages/compiler-core/src/transforms/vFor.ts#L189)）。

**v-for 与 v-if 优先级**：`transformIf` 排在 `transformFor` 之前（[`packages/compiler-core/src/compile.ts:39`](../../../vue/packages/compiler-core/src/compile.ts#L39)/`41`），故同元素上 v-if 先消费——v-if 优先级更高、拿不到 v-for 作用域变量。唯一文字证据在 compat 层：`CompilerDeprecationTypes.COMPILER_V_IF_V_FOR_PRECEDENCE`（[`packages/compiler-core/src/compat/compatConfig.ts:64`](../../../vue/packages/compiler-core/src/compat/compatConfig.ts#L64)）明写「v-if now takes higher precedence and will no longer have access to v-for scope variables」；触发点是 close-tag 阶段扫描 [`packages/compiler-core/src/parser.ts:685`](../../../vue/packages/compiler-core/src/parser.ts#L685)，且仅在 `__COMPAT__` + `__DEV__` + 该 deprecation 未关闭时告警。**非 compat 构建里同元素 v-if+v-for 不告警**，只是语义如此。

### 3.6 属性指令与表达式

`transformExpression`（[`packages/compiler-core/src/transforms/transformExpression.ts:49`](../../../vue/packages/compiler-core/src/transforms/transformExpression.ts#L49)）扫 `INTERPOLATION.content` 与元素指令 `exp`，逐个调 `processExpression`（[`packages/compiler-core/src/transforms/transformExpression.ts:105`](../../../vue/packages/compiler-core/src/transforms/transformExpression.ts#L105)）。后者在 `__BROWSER__` 下只做 `validateBrowserExpression`（[`packages/compiler-core/src/validateExpression.ts:28`](../../../vue/packages/compiler-core/src/validateExpression.ts#L28)）后原样返回；非 browser 且 `prefixIdentifiers` 时用 `walkIdentifiers`（[`packages/compiler-core/src/babelUtils.ts:21`](../../../vue/packages/compiler-core/src/babelUtils.ts#L21)）做作用域重写，裸标识符兜底 `_ctx.${raw}`（[`packages/compiler-core/src/transforms/transformExpression.ts:233`](../../../vue/packages/compiler-core/src/transforms/transformExpression.ts#L233)）。

`transformElement`（[`packages/compiler-core/src/transforms/transformElement.ts:73`](../../../vue/packages/compiler-core/src/transforms/transformElement.ts#L73)）是"返回 exit 函数"的 NodeTransform：退出时先 `resolveComponentType`（[`packages/compiler-core/src/transforms/transformElement.ts:240`](../../../vue/packages/compiler-core/src/transforms/transformElement.ts#L240)）定 tag，再用 `buildProps`（[`packages/compiler-core/src/transforms/transformElement.ts:387`](../../../vue/packages/compiler-core/src/transforms/transformElement.ts#L387)）算 props 与 patchFlag，最后 `createVNodeCall`（[`packages/compiler-core/src/transforms/transformElement.ts:216`](../../../vue/packages/compiler-core/src/transforms/transformElement.ts#L216)）。patchFlag 判定集中在 [`packages/compiler-core/src/transforms/transformElement.ts:412`](../../../vue/packages/compiler-core/src/transforms/transformElement.ts#L412)（累加器声明）与 [`packages/compiler-core/src/transforms/transformElement.ts:755`](../../../vue/packages/compiler-core/src/transforms/transformElement.ts#L755)（OR 组合），外加 [`packages/compiler-core/src/transforms/transformElement.ts:197`](../../../vue/packages/compiler-core/src/transforms/transformElement.ts#L197) 对"唯一动态文本子节点"补 `TEXT`。

`PatchFlags` 位组合规则（源码 [`packages/compiler-core/src/transforms/transformElement.ts:755-776`](../../../vue/packages/compiler-core/src/transforms/transformElement.ts#L755-L776)）：

| 条件 | 结果 |
| --- | --- |
| 无参数 `v-bind`/`v-on` 或动态参数 → `hasDynamicKeys` | `FULL_PROPS`（与 CLASS/STYLE/PROPS **互斥**，走 if 分支） |
| 否则动态 class 绑定且**非组件** | `\|= CLASS` |
| 否则动态 style 绑定且**非组件** | `\|= STYLE` |
| `dynamicPropNames.length > 0` | `\|= PROPS`，并产 dynamicProps 数组 |
| 需 hydration 的事件绑定 | `\|= NEED_HYDRATION` |
| 无其它 flag 但有 ref / vnode hook / 运行期指令 | `\|= NEED_PATCH` |
| 唯一子节点是动态插值或复合表达式且非常量 | `\|= TEXT`（[`packages/compiler-core/src/transforms/transformElement.ts:197`](../../../vue/packages/compiler-core/src/transforms/transformElement.ts#L197)） |
| 组件动态 slot | `\|= DYNAMIC_SLOTS`（[`packages/compiler-core/src/transforms/transformElement.ts:161`](../../../vue/packages/compiler-core/src/transforms/transformElement.ts#L161)） |
| v-for 的 fragment | `STABLE`/`KEYED`/`UNKEYED_FRAGMENT` 三选一 |
| 静态可缓存节点 | `-1 CACHED`（[`packages/compiler-core/src/transforms/cacheStatic.ts:82`](../../../vue/packages/compiler-core/src/transforms/cacheStatic.ts#L82)） |
| 多子节点根 fragment | `STABLE_FRAGMENT` + dev 下 `DEV_ROOT_FRAGMENT`（[`packages/compiler-core/src/transform.ts:380`](../../../vue/packages/compiler-core/src/transform.ts#L380)/`387`） |

**为什么必须是 postTransform**：children 的 `codegenNode` 要等子节点 traverse 完才存在；`v-if/v-for/v-slot` 会移走或包裹子节点；`transformText`（[`packages/compiler-core/src/transforms/transformText.ts:18`](../../../vue/packages/compiler-core/src/transforms/transformText.ts#L18)）还会把相邻文本合并成 `CompoundExpression`。这些都在 exit 阶段完成，进入阶段算 flag 一定拿到过期信息。

### 3.7 优化三层次

1. **`hoistStatic` → `cacheStatic`**（[`packages/compiler-core/src/transforms/cacheStatic.ts:40`](../../../vue/packages/compiler-core/src/transforms/cacheStatic.ts#L40)），仅 `options.hoistStatic` 为真时由
   `transform` 调用（[`packages/compiler-core/src/transform.ts:337`](../../../vue/packages/compiler-core/src/transform.ts#L337)）。 `walk` 递归全树，对每个 plain element 求
   `getConstantType`（[`packages/compiler-core/src/transforms/cacheStatic.ts:253`](../../../vue/packages/compiler-core/src/transforms/cacheStatic.ts#L253)）：`>= CAN_CACHE` 就把 `codegenNode.patchFlag` 设为
   `PatchFlags.CACHED` 并加入 `toCache`（[`packages/compiler-core/src/transforms/cacheStatic.ts:82`](../../../vue/packages/compiler-core/src/transforms/cacheStatic.ts#L82)）；`NOT_CONSTANT` 但 props 常量时
   只 `context.hoist(props)`（[`packages/compiler-core/src/transforms/cacheStatic.ts:102`](../../../vue/packages/compiler-core/src/transforms/cacheStatic.ts#L102)）。整段 children 可缓存时生成
   `[...(_cache[0] || ...)]`（[`packages/compiler-core/src/transforms/cacheStatic.ts:165`](../../../vue/packages/compiler-core/src/transforms/cacheStatic.ts#L165)），`[...]` 展开来自 `needArraySpread`
  （[`packages/compiler-core/src/transforms/cacheStatic.ts:228`](../../../vue/packages/compiler-core/src/transforms/cacheStatic.ts#L228) 的 #13221 内存泄漏修复注释）。 `ConstantTypes` 四级在 [`packages/compiler-core/src/ast.ts:215`](../../../vue/packages/compiler-core/src/ast.ts#L215)：
   `NOT_CONSTANT`/`CAN_SKIP_PATCH`/`CAN_CACHE`/`CAN_STRINGIFY`，高等级蕴含低等级。
2. **vnode 缓存表达式**由 `genCacheExpression`（[`packages/compiler-core/src/codegen.ts:1015`](../../../vue/packages/compiler-core/src/codegen.ts#L1015)）渲染成
   `_cache[n] || (_cache[n] = ...)`；v-once 节点还会插 `setBlockTracking(-1/1)`
  （[`packages/compiler-core/src/codegen.ts:1024`](../../../vue/packages/compiler-core/src/codegen.ts#L1024)/`1035`）。v-once 本体在 [`packages/compiler-core/src/transforms/vOnce.ts:8`](../../../vue/packages/compiler-core/src/transforms/vOnce.ts#L8)。
3. **`stringifyStatic`**（[`packages/compiler-dom/src/transforms/stringifyStatic.ts:77`](../../../vue/packages/compiler-dom/src/transforms/stringifyStatic.ts#L77)）是 `HoistTransform`，经
   `context.transformHoist` 在 [`packages/compiler-core/src/transforms/cacheStatic.ts:248`](../../../vue/packages/compiler-core/src/transforms/cacheStatic.ts#L248) 被回调，只由 compiler-dom 注入
  （[`packages/compiler-dom/src/index.ts:62`](../../../vue/packages/compiler-dom/src/index.ts#L62)， `__BROWSER__` 下为 null）。**阈值常量**
   `StringifyThresholds`（[`packages/compiler-dom/src/transforms/stringifyStatic.ts:41`](../../../vue/packages/compiler-dom/src/transforms/stringifyStatic.ts#L41)）：`ELEMENT_WITH_BINDING_COUNT = 5`
  （[`packages/compiler-dom/src/transforms/stringifyStatic.ts:42`](../../../vue/packages/compiler-dom/src/transforms/stringifyStatic.ts#L42)）、`NODE_COUNT = 20`（[`packages/compiler-dom/src/transforms/stringifyStatic.ts:43`](../../../vue/packages/compiler-dom/src/transforms/stringifyStatic.ts#L43)）；判定在
   [`packages/compiler-dom/src/transforms/stringifyStatic.ts:97-98`](../../../vue/packages/compiler-dom/src/transforms/stringifyStatic.ts#L97-L98)：`nc >= 20 || ec >= 5` 才把连续可静态化节点合并成一个
   `_createStaticVNode(html, nodeCount)`。

### 3.8 代码生成

`generate`（[`packages/compiler-core/src/codegen.ts:283`](../../../vue/packages/compiler-core/src/codegen.ts#L283)）先 `createCodegenContext`（[`packages/compiler-core/src/codegen.ts:141`](../../../vue/packages/compiler-core/src/codegen.ts#L141)，接口在 [`packages/compiler-core/src/codegen.ts:122`](../../../vue/packages/compiler-core/src/codegen.ts#L122)），再按模式选前导：module → `genModulePreamble`（[`packages/compiler-core/src/codegen.ts:470`](../../../vue/packages/compiler-core/src/codegen.ts#L470)），否则 `genFunctionPreamble`（[`packages/compiler-core/src/codegen.ts:408`](../../../vue/packages/compiler-core/src/codegen.ts#L408)）。签名固定 `render(_ctx, _cache)`，SSR 为 `ssrRender(_ctx, _push, _parent, _attrs)`（[`packages/compiler-core/src/codegen.ts:320-321`](../../../vue/packages/compiler-core/src/codegen.ts#L320-L321)）。

helpers 别名是最易误读的一处：`helperNameMap`（[`packages/compiler-core/src/runtimeHelpers.ts:86`](../../../vue/packages/compiler-core/src/runtimeHelpers.ts#L86)）把 `symbol → 运行时名 `， `aliasHelper`（[`packages/compiler-core/src/codegen.ts:104`](../../../vue/packages/compiler-core/src/codegen.ts#L104)）产出 `CreateVNode: _createVNode`。**加下划线就是为避开用户模板变量**——函数模式注释直白：「function mode const declarations should be inside with block / also they should be renamed to avoid collision with user properties」（[`packages/compiler-core/src/codegen.ts:341-342`](../../../vue/packages/compiler-core/src/codegen.ts#L341-L342)）。module 模式输出 `import { createElementVNode as _createElementVNode } from "vue"`（[`packages/compiler-core/src/codegen.ts:507`](../../../vue/packages/compiler-core/src/codegen.ts#L507)）；`optimizeImports` 时改成先按原名 import 再 `const _x = x`（[`packages/compiler-core/src/codegen.ts:493`](../../../vue/packages/compiler-core/src/codegen.ts#L493)）。编译器自身扩展映射用 `registerRuntimeHelpers`（[`packages/compiler-core/src/runtimeHelpers.ts:128`](../../../vue/packages/compiler-core/src/runtimeHelpers.ts#L128)），compiler-dom 就是这么注册 `vModelText`/`vShow`/`Transition` 的（[`packages/compiler-dom/src/runtimeHelpers.ts:29`](../../../vue/packages/compiler-dom/src/runtimeHelpers.ts#L29)）。

`genVNodeCall`（[`packages/compiler-core/src/codegen.ts:817`](../../../vue/packages/compiler-core/src/codegen.ts#L817)）把 `VNodeCall` 打成调用：`isBlock` 时套 `(openBlock(), createElementBlock(...))`（[`packages/compiler-core/src/codegen.ts:856`](../../../vue/packages/compiler-core/src/codegen.ts#L856)/`864`），有 directives 套 `withDirectives(...)`（[`packages/compiler-core/src/codegen.ts:853`](../../../vue/packages/compiler-core/src/codegen.ts#L853)）。dev 下 patchFlag 带符号名注释（[`packages/compiler-core/src/codegen.ts:831-845`](../../../vue/packages/compiler-core/src/codegen.ts#L831-L845)），生产只输出数字。 `.pure` 为真时插 `/*@__PURE__*/`（`PURE_ANNOTATION` 在 [`packages/compiler-core/src/codegen.ts:102`](../../../vue/packages/compiler-core/src/codegen.ts#L102)），让打包器摇掉 hoisted 常量。

### 3.9 产物形态与 flags 契约

`codegen` 产出**源码字符串**，不是 vnode。隐含三个契约：① 用 `_createElementVNode`/`_createElementBlock`/`_createBlock` 之一建节点（由 `getVNodeBlockHelper` 在 [`packages/compiler-core/src/ast.ts:880`](../../../vue/packages/compiler-core/src/ast.ts#L880) 决定）；② patchFlag 是数字字面量；③ 动态 key 列表以数组字面量给出（`stringifyDynamicPropNames` 在 [`packages/compiler-core/src/transforms/transformElement.ts:957`](../../../vue/packages/compiler-core/src/transforms/transformElement.ts#L957)）。

**`ShapeFlags` 不是编译器产物**：`grep ShapeFlags packages/compiler-core/src packages/compiler-dom/src` 结果为空，它由运行时 `createVNode`/`createBaseVNode` 依 `type` 与children 形态设置（[`packages/runtime-core/src/vnode.ts:450`](../../../vue/packages/runtime-core/src/vnode.ts#L450) 起）。本文给出完整位表只为对齐FLOW-04 的消费侧（见 4.5）。

### 3.10 @babel/parser 的使用面

真正 import 它的只有三处：[`packages/compiler-core/src/parser.ts:52`](../../../vue/packages/compiler-core/src/parser.ts#L52)（唯一调用点 [`packages/compiler-core/src/parser.ts:1010`](../../../vue/packages/compiler-core/src/parser.ts#L1010)，受 `!__BROWSER__` 保护）、[`packages/compiler-core/src/transforms/transformExpression.ts:43`](../../../vue/packages/compiler-core/src/transforms/transformExpression.ts#L43)（遍历表达式 AST）、[`packages/compiler-core/src/utils.ts:42`](../../../vue/packages/compiler-core/src/utils.ts#L42)（`isMemberExpressionNode`/ `isFnExpressionNode` 的 Node 版，browser 版见 [`packages/compiler-core/src/utils.ts:190`](../../../vue/packages/compiler-core/src/utils.ts#L190) 的 `__BROWSER__` 三元）。 `babelUtils.ts` 自己**不 import @babel/parser**，只 import `estree-walker`（[`packages/compiler-core/src/babelUtils.ts:16`](../../../vue/packages/compiler-core/src/babelUtils.ts#L16)）在已解析 AST 上走；`validateExpression.ts` 也只用正则黑名单做浏览器侧粗校验（[`packages/compiler-core/src/validateExpression.ts:11`](../../../vue/packages/compiler-core/src/validateExpression.ts#L11)）。

browser build 处理：`@babel/parser` 列入 `treeShakenDeps`（[`rollup.config.js:258`](../../../vue/rollup.config.js#L258)/`260`）。对global / browser-ESM / compat 构建且 `!enableNonBrowserBranches` 时，它作为 `external` 返回**仅用于压制 warning**（[`rollup.config.js:267`](../../../vue/rollup.config.js#L267) 注释）；真正的移除靠 `__BROWSER__` 常量替换（[`rollup.config.js:178`](../../../vue/rollup.config.js#L178)）把 `!__BROWSER__` 分支变成 `false`，再由 esbuild 摇掉。 [`packages/compiler-core/package.json:49`](../../../vue/packages/compiler-core/package.json#L49) 把它列为正式 dependency（非 devDependency），因为 Node/CJS 构建要 external 出去。

## 4. 关键数据结构 / AST 模型

### 4.1 NodeTypes（[`packages/compiler-core/src/ast.ts:29`](../../../vue/packages/compiler-core/src/ast.ts#L29)）

| 值 | 成员 | 含义 | 关键字段 |
| --- | --- | --- | --- |
| 0 | `ROOT` | 根 [`packages/compiler-core/src/ast.ts:104`](../../../vue/packages/compiler-core/src/ast.ts#L104) | `source/children/helpers/components/directives/hoists/cached/temps/codegenNode` |
| 1 | `ELEMENT` | 元素（4 子型） | `ns/tag/tagType/props/children/isSelfClosing` |
| 2-3 | `TEXT` / `COMMENT` | 纯文本 / 注释 | `content` |
| 4 | `SIMPLE_EXPRESSION` | 表达式 [`packages/compiler-core/src/ast.ts:222`](../../../vue/packages/compiler-core/src/ast.ts#L222) | `content/isStatic/constType/ast/hoisted/identifiers` |
| 5 | `INTERPOLATION` | `{{ }}` [`packages/compiler-core/src/ast.ts:246`](../../../vue/packages/compiler-core/src/ast.ts#L246) | `content: ExpressionNode` |
| 6-7 | `ATTRIBUTE` / `DIRECTIVE` | 静态属性 [`packages/compiler-core/src/ast.ts:183`](../../../vue/packages/compiler-core/src/ast.ts#L183) / 指令 [`packages/compiler-core/src/ast.ts:190`](../../../vue/packages/compiler-core/src/ast.ts#L190) | `name/nameLoc/value`；`name/rawName/exp/arg/modifiers/forParseResult` |
| 8 | `COMPOUND_EXPRESSION` | 拼接表达式 [`packages/compiler-core/src/ast.ts:251`](../../../vue/packages/compiler-core/src/ast.ts#L251) | `children`（含裸 string/symbol） |
| 9-12 | `IF` / `IF_BRANCH` / `FOR` / `TEXT_CALL` | v-if 容器 / 单分支 / v-for 容器 / 文本升格 | `branches`；`condition/children/userKey/isTemplateIf`；`source/valueAlias/keyAlias/objectIndexAlias/parseResult`；`content` |
| 13 | `VNODE_CALL` | 代码生成核心 [`packages/compiler-core/src/ast.ts:318`](../../../vue/packages/compiler-core/src/ast.ts#L318) | `tag/props/children/patchFlag/dynamicProps/directives/isBlock/isComponent` |
| 14-20 | `JS_CALL_EXPRESSION`…`JS_CACHE_EXPRESSION` | 最小 JS AST 子集 | 见 [`packages/compiler-core/src/ast.ts:360`](../../../vue/packages/compiler-core/src/ast.ts#L360) 起 |
| 21-26 | `JS_BLOCK_STATEMENT`…`JS_RETURN_STATEMENT` | SSR codegen 专用 | — |

`ElementTypes`（[`packages/compiler-core/src/ast.ts:63`](../../../vue/packages/compiler-core/src/ast.ts#L63)）：`ELEMENT=0 / COMPONENT=1 / SLOT=2 / TEMPLATE=3`，由 [`packages/compiler-core/src/parser.ts:783`](../../../vue/packages/compiler-core/src/parser.ts#L783) 的 `isComponent` 判定（大写开头或 `resolveComponent`）。

### 4.2 TransformContext（[`packages/compiler-core/src/transform.ts:84`](../../../vue/packages/compiler-core/src/transform.ts#L84)）

| 字段 | 类型 | 作用 |
| --- | --- | --- |
| `root` | `RootNode` | 根节点引用 |
| `helpers` | `Map<symbol, number>` | 引用计数， `helper()` 加、`removeHelper()` 减，归零即删 |
| `components` / `directives` | `Set<string>` | 需 `resolveComponent`/`resolveDirective` 的资源 |
| `hoists` | `(JSChildNode\|null)[]` | `_hoisted_N` 池， `hoist()` 在 [`packages/compiler-core/src/transform.ts:291`](../../../vue/packages/compiler-core/src/transform.ts#L291) |
| `cached` | `(CacheExpression\|null)[]` | `_cache[N]` 池， `cache()` 在 [`packages/compiler-core/src/transform.ts:303`](../../../vue/packages/compiler-core/src/transform.ts#L303) |
| `temps` | `number` | `_tempN` 计数 |
| `identifiers` | `{[name]: number}` | 作用域变量计数， `addIdentifiers`/`removeIdentifiers` 维护 |
| `scopes` | `{vFor,vSlot,vPre,vOnce}` | 嵌套深度，决定能否提升/字符串化 |
| `parent` / `grandParent` / `childIndex` / `currentNode` | 节点引用与序号 | `replaceNode`/`removeNode` 定位；`currentNode` 可写来替换/删除 |
| `constantCache` | `WeakMap` | `getConstantType` 记忆化 |

### 4.3 CodegenContext（[`packages/compiler-core/src/codegen.ts:122`](../../../vue/packages/compiler-core/src/codegen.ts#L122)）

`code`（累积字符串）、`line/column/offset/indentLevel`、`pure`（是否插 `/*@__PURE__*/`）、`helper(key)`（[`packages/compiler-core/src/codegen.ts:179`](../../../vue/packages/compiler-core/src/codegen.ts#L179)，返回 `_` + 名字）、`push(code, newlineIndex, node)`（[`packages/compiler-core/src/codegen.ts:182`](../../../vue/packages/compiler-core/src/codegen.ts#L182)， `NewlineType` 快路径同时喂 source map）、`indent`/`deindent`/`newline`。

### 4.4 PatchFlags 完整位表（[`packages/shared/src/patchFlags.ts:19`](../../../vue/packages/shared/src/patchFlags.ts#L19)）

| 位 | 数值 | 名字 | 何处设置 / 语义 |
| --- | --- | --- | --- |
| 0 | 1 | `TEXT` | 唯一动态文本子节点，走 `textContent` 快路径（[`packages/compiler-core/src/transforms/transformElement.ts:197`](../../../vue/packages/compiler-core/src/transforms/transformElement.ts#L197)） |
| 1 | 2 | `CLASS` | 动态 class 绑定且宿主非组件（[`packages/compiler-core/src/transforms/transformElement.ts:759`](../../../vue/packages/compiler-core/src/transforms/transformElement.ts#L759)） |
| 2 | 4 | `STYLE` | 动态 style 绑定且宿主非组件（[`packages/compiler-core/src/transforms/transformElement.ts:762`](../../../vue/packages/compiler-core/src/transforms/transformElement.ts#L762)） |
| 3 | 8 | `PROPS` | 存在其它动态 prop，配套 `dynamicProps` 数组（[`packages/compiler-core/src/transforms/transformElement.ts:765`](../../../vue/packages/compiler-core/src/transforms/transformElement.ts#L765)） |
| 4 | 16 | `FULL_PROPS` | props 的 key 本身动态，需全量 diff；与 CLASS/STYLE/PROPS 互斥（[`packages/compiler-core/src/transforms/transformElement.ts:756`](../../../vue/packages/compiler-core/src/transforms/transformElement.ts#L756)） |
| 5 | 32 | `NEED_HYDRATION` | 需 hydration 的事件监听或 `v-bind.prop`（[`packages/compiler-core/src/transforms/transformElement.ts:699`](../../../vue/packages/compiler-core/src/transforms/transformElement.ts#L699)） |
| 6 | 64 | `STABLE_FRAGMENT` | 无 key 且顺序稳定的 fragment（[`packages/compiler-core/src/transforms/vFor.ts:105`](../../../vue/packages/compiler-core/src/transforms/vFor.ts#L105)、[`packages/compiler-core/src/transform.ts:380`](../../../vue/packages/compiler-core/src/transform.ts#L380)） |
| 7 | 128 | `KEYED_FRAGMENT` | 有 key 的 v-for（[`packages/compiler-core/src/transforms/vFor.ts:107`](../../../vue/packages/compiler-core/src/transforms/vFor.ts#L107)） |
| 8 | 256 | `UNKEYED_FRAGMENT` | 无 key 的 v-for（[`packages/compiler-core/src/transforms/vFor.ts:108`](../../../vue/packages/compiler-core/src/transforms/vFor.ts#L108)） |
| 9 | 512 | `NEED_PATCH` | 只需 ref/vnode hook/指令补丁，让父 block 追踪（[`packages/compiler-core/src/transforms/transformElement.ts:775`](../../../vue/packages/compiler-core/src/transforms/transformElement.ts#L775)） |
| 10 | 1024 | `DYNAMIC_SLOTS` | 组件动态 slot，强制更新（[`packages/compiler-core/src/transforms/transformElement.ts:161`](../../../vue/packages/compiler-core/src/transforms/transformElement.ts#L161)） |
| 11 | 2048 | `DEV_ROOT_FRAGMENT` | dev-only，根 fragment 仅因注释产生（[`packages/compiler-core/src/transform.ts:387`](../../../vue/packages/compiler-core/src/transform.ts#L387)） |
| — | -1 | `CACHED` | 静态缓存 vnode，hydration 可整棵跳过（[`packages/compiler-core/src/transforms/cacheStatic.ts:82`](../../../vue/packages/compiler-core/src/transforms/cacheStatic.ts#L82)） |
| — | -2 | `BAIL` | 退出优化模式，非编译器生成的 slot fragment 用 |

负值必须 `===` 判等、不可位运算（[`packages/shared/src/patchFlags.ts:103-109`](../../../vue/packages/shared/src/patchFlags.ts#L103-L109) 的 SPECIAL FLAGS 说明）。 `PatchFlagNames`（[`packages/shared/src/patchFlags.ts:129`](../../../vue/packages/shared/src/patchFlags.ts#L129)）只在 `__DEV__` 里被 `genVNodeCall` 用来生成注释。

### 4.5 ShapeFlags 完整位表（[`packages/shared/src/shapeFlags.ts:1`](../../../vue/packages/shared/src/shapeFlags.ts#L1)）

| 位 | 数值 | 名字 | 语义 |
| --- | --- | --- | --- |
| 0 | 1 | `ELEMENT` | `type` 是字符串标签 |
| 1 | 2 | `FUNCTIONAL_COMPONENT` | `type` 是函数且带 `__isFunctional` |
| 2 | 4 | `STATEFUL_COMPONENT` | `type` 是对象组件 |
| 3 | 8 | `TEXT_CHILDREN` | children 是字符串（[`packages/runtime-core/src/vnode.ts:493`](../../../vue/packages/runtime-core/src/vnode.ts#L493)） |
| 4 | 16 | `ARRAY_CHILDREN` | children 是数组 |
| 5 | 32 | `SLOTS_CHILDREN` | children 是 slots 对象 |
| 6 | 64 | `TELEPORT` | 内置 Teleport |
| 7 | 128 | `SUSPENSE` | 内置 Suspense |
| 8 | 256 | `COMPONENT_SHOULD_KEEP_ALIVE` | KeepAlive 在 patch 时临时打上 |
| 9 | 512 | `COMPONENT_KEPT_ALIVE` | 已命中 KeepAlive 缓存 |
| — | 6 | `COMPONENT` | 组合值 `STATEFUL \| FUNCTIONAL`，供 `& COMPONENT` 速判 |

## 5. 排查手段

1. **看产物**：[`packages-private/template-explorer/src/index.ts:76`](../../../vue/packages-private/template-explorer/src/index.ts#L76) 的 `compileCode` 就是
   `compile(source, {...compilerOptions, mode:'module', prefixIdentifiers:true})` 再灌进右侧
   Monaco。它依赖先构建 global 包（`index.html` 引 `./dist/template-explorer.global.js`），
   **本树无 node_modules，跑不起来**。
2. **本树唯一可用的"实测"证据是 vitest 快照**：如
   `packages/compiler-dom/__tests__/transforms/__snapshots__/vModel.spec.ts.snap:196` 是
   `<input type="text" v-model="model"/>` 的完整产物。查某优化怎么生效，先看对应 `.spec.ts`
   断言，再看 `.snap`。
3. **能否临时实跑**：本机 node v24.15.0 支持 `--experimental-strip-types`，但 `compiler-core`
   依赖 `@vue/shared` + `entities/decode` + `@babel/parser`，三者皆缺；零依赖可跑的只有
   `packages/shared/src/*`。故本流程**没有**免依赖实跑路径，推演不得当实测。
4. **报错定位**：所有 `createCompilerError`（[`packages/compiler-core/src/errors.ts:24`](../../../vue/packages/compiler-core/src/errors.ts#L24)）带 `code` 与 `loc`，文案表在
   `errorMessages`（[`packages/compiler-core/src/errors.ts:112`](../../../vue/packages/compiler-core/src/errors.ts#L112)）。常见：`Invalid end tag.` → `X_INVALID_END_TAG`
  （[`packages/compiler-core/src/errors.ts:147`](../../../vue/packages/compiler-core/src/errors.ts#L147)）；`Element is missing end tag.` → `X_MISSING_END_TAG`（[`packages/compiler-core/src/errors.ts:148`](../../../vue/packages/compiler-core/src/errors.ts#L148)）；
   `Error parsing JavaScript expression: ` → `X_INVALID_EXPRESSION`（[`packages/compiler-core/src/errors.ts:181`](../../../vue/packages/compiler-core/src/errors.ts#L181)）。DOM 侧
   `DOMErrorCodes`（[`packages/compiler-dom/src/errors.ts:23`](../../../vue/packages/compiler-dom/src/errors.ts#L23)）从 54 起编号，如 `v-model can only be used
   on <input>, <textarea> and <select> elements.`（`[packages/compiler-dom/src/errors.ts:56](../../../vue/packages/compiler-dom/src/errors.ts#L56)`）。
5. **断点建议**：抓"某 flag 从哪来"→ [`packages/compiler-core/src/transforms/transformElement.ts:755`](../../../vue/packages/compiler-core/src/transforms/transformElement.ts#L755) 与 [`packages/compiler-core/src/transforms/vFor.ts:104`](../../../vue/packages/compiler-core/src/transforms/vFor.ts#L104)；抓"某节点被谁
   提升"→ [`packages/compiler-core/src/transforms/cacheStatic.ts:82`](../../../vue/packages/compiler-core/src/transforms/cacheStatic.ts#L82) 与 [`packages/compiler-core/src/transform.ts:291`](../../../vue/packages/compiler-core/src/transform.ts#L291)；抓"helper 被谁引入"→
   [`packages/compiler-core/src/transform.ts:207`](../../../vue/packages/compiler-core/src/transform.ts#L207)，其 Map key 集合即 `root.helpers`（[`packages/compiler-core/src/transform.ts:344`](../../../vue/packages/compiler-core/src/transform.ts#L344)）。
6. **验证某 transform 是否启用**：[`packages/compiler-core/src/compile.ts:32`](../../../vue/packages/compiler-core/src/compile.ts#L32) 的数组就是白名单，DOM 层再叠
   `DOMNodeTransforms`（[`packages/compiler-dom/src/index.ts:27`](../../../vue/packages/compiler-dom/src/index.ts#L27)）。名字对不上说明读错分支。

## 6. 与其他流程的衔接

**H-TPL-TO-COMPILE（out → FLOW-07）**：`compiler-sfc` 的 `compileTemplate`（[`packages/compiler-sfc/src/compileTemplate.ts:105`](../../../vue/packages/compiler-sfc/src/compileTemplate.ts#L105)）不自己解析，而是在 [`packages/compiler-sfc/src/compileTemplate.ts:223`](../../../vue/packages/compiler-sfc/src/compileTemplate.ts#L223) 直接 `compiler.compile(inAST || source, {...})`，固定传 `mode:'module'`、`prefixIdentifiers:true`、`hoistStatic:true`、`cacheHandlers:true`、`scopeId`、`sourceMap:true`。三个后果：① SFC 产物必为 module 形式的 `export function render`，不存在 `with(_ctx)` 分支；② `prefixIdentifiers` 强制为真，`@babel/parser` 在 SFC 场景**必被用到**；③ `hoistStatic` 为真 ⇒ `cacheStatic` 必跑，`stringifyStatic` 也必挂上（Node 下 `__BROWSER__` 为假）。FLOW-07 的接线点即 [`packages/compiler-sfc/src/compileTemplate.ts:105`](../../../vue/packages/compiler-sfc/src/compileTemplate.ts#L105)，而 `baseParse`/`baseCompile`/`generate`/`TransformContext` 签名以本文第 3、4 节为准。

**H-COMPILE-TO-RENDER（out → FLOW-04）**：四个约定——① vnode 构造函数用 `_createElementVNode`/`_createElementBlock`/`_createBlock`（[`packages/compiler-core/src/ast.ts:880`](../../../vue/packages/compiler-core/src/ast.ts#L880) 的 `getVNodeBlockHelper` 决定，[`packages/compiler-core/src/codegen.ts:862`](../../../vue/packages/compiler-core/src/codegen.ts#L862) 选 helper、[`packages/compiler-core/src/codegen.ts:864`](../../../vue/packages/compiler-core/src/codegen.ts#L864) 落字面）；② `patchFlag` 是数字字面量，dev 才有注释（[`packages/compiler-core/src/codegen.ts:831-845`](../../../vue/packages/compiler-core/src/codegen.ts#L831-L845)），`> 0` 用位运算、负数（`CACHED`/`BAIL`）必须 `===` 判等（[`packages/shared/src/patchFlags.ts:108`](../../../vue/packages/shared/src/patchFlags.ts#L108)）；③ `dynamicChildren` **不在编译器里生成**——编译器只产 `openBlock()`/`createBlock()` 调用形态，`dynamicChildren` 由运行时 `openBlock`/`setupBlock` 在 blockStack 上收集（[`packages/runtime-core/src/vnode.ts:253`](../../../vue/packages/runtime-core/src/vnode.ts#L253) 起），本文只声明这一 out 边界；④ hoisted 常量与 `_cache[N]` 是模块级/闭包级变量，跨 render 复用，运行时**不能**就地改写（[`packages/compiler-core/src/transforms/cacheStatic.ts:224-228`](../../../vue/packages/compiler-core/src/transforms/cacheStatic.ts#L224-L228) 的注释就是为这个约束打的补丁）。

**与 FLOW-06 的弱衔接**：`v-model` 的编译产物形态（`modelValue` + `onUpdate:modelValue` + `withDirectives([[vModelText, model]])`）属本文范围，但 `vModelText` 的 DOM 行为归 FLOW-06。见 [`packages/compiler-dom/src/transforms/vModel.ts:105`](../../../vue/packages/compiler-dom/src/transforms/vModel.ts#L105) 的 `baseResult.needRuntime = context.helper(directiveToUse)`。

## 7. 锚点表

| 符号 | 文件:行号 | 作用 |
| --- | --- | --- |
| `baseCompile` | [packages/compiler-core/src/compile.ts:67](../../../vue/packages/compiler-core/src/compile.ts#L67) | 三段式总入口 |
| `getBaseTransformPreset` | [packages/compiler-core/src/compile.ts:32](../../../vue/packages/compiler-core/src/compile.ts#L32) | 内置 transform 顺序表 |
| `baseParse` | [packages/compiler-core/src/parser.ts:1039](../../../vue/packages/compiler-core/src/parser.ts#L1039) | 模板串 → RootNode |
| `onCloseTag` | [packages/compiler-core/src/parser.ts:617](../../../vue/packages/compiler-core/src/parser.ts#L617) | 闭合标签与隐式闭合 |
| `isComponent` | [packages/compiler-core/src/parser.ts:783](../../../vue/packages/compiler-core/src/parser.ts#L783) | 组件 tagType 判定 |
| `createExp` | [packages/compiler-core/src/parser.ts:979](../../../vue/packages/compiler-core/src/parser.ts#L979) | 表达式节点 + babel AST 挂载 |
| `Tokenizer` | [packages/compiler-core/src/tokenizer.ts:236](../../../vue/packages/compiler-core/src/tokenizer.ts#L236) | 分词器类 |
| `State` | [packages/compiler-core/src/tokenizer.ts:87](../../../vue/packages/compiler-core/src/tokenizer.ts#L87) | 状态机枚举 |
| `stateBeforeAttrName` | [packages/compiler-core/src/tokenizer.ts:649](../../../vue/packages/compiler-core/src/tokenizer.ts#L649) | 属性区起点/开标签结束 |
| `NodeTypes` | [packages/compiler-core/src/ast.ts:29](../../../vue/packages/compiler-core/src/ast.ts#L29) | AST 节点类型枚举 |
| `ElementTypes` | [packages/compiler-core/src/ast.ts:63](../../../vue/packages/compiler-core/src/ast.ts#L63) | 元素四子型 |
| `ConstantTypes` | [packages/compiler-core/src/ast.ts:215](../../../vue/packages/compiler-core/src/ast.ts#L215) | 四级静态性 |
| `RootNode` | [packages/compiler-core/src/ast.ts:104](../../../vue/packages/compiler-core/src/ast.ts#L104) | 根节点与 helpers/hoists 汇总 |
| `SimpleExpressionNode` | [packages/compiler-core/src/ast.ts:222](../../../vue/packages/compiler-core/src/ast.ts#L222) | 表达式节点 |
| `CompoundExpressionNode` | [packages/compiler-core/src/ast.ts:251](../../../vue/packages/compiler-core/src/ast.ts#L251) | 拼接表达式 |
| `VNodeCall` | [packages/compiler-core/src/ast.ts:318](../../../vue/packages/compiler-core/src/ast.ts#L318) | 代码生成节点契约 |
| `createVNodeCall` | [packages/compiler-core/src/ast.ts:627](../../../vue/packages/compiler-core/src/ast.ts#L627) | 建 VNodeCall 并登记 helpers |
| `getVNodeBlockHelper` | [packages/compiler-core/src/ast.ts:880](../../../vue/packages/compiler-core/src/ast.ts#L880) | block 版 helper 选择 |
| `TransformContext` | [packages/compiler-core/src/transform.ts:84](../../../vue/packages/compiler-core/src/transform.ts#L84) | 变换上下文接口 |
| `createTransformContext` | [packages/compiler-core/src/transform.ts:128](../../../vue/packages/compiler-core/src/transform.ts#L128) | 上下文构造 |
| `transform` | [packages/compiler-core/src/transform.ts:334](../../../vue/packages/compiler-core/src/transform.ts#L334) | 遍历 + 缓存 + 根 codegen |
| `traverseNode` | [packages/compiler-core/src/transform.ts:425](../../../vue/packages/compiler-core/src/transform.ts#L425) | 进入/退出双阶段遍历 |
| `traverseChildren` | [packages/compiler-core/src/transform.ts:406](../../../vue/packages/compiler-core/src/transform.ts#L406) | 子节点遍历与索引维护 |
| `createStructuralDirectiveTransform` | [packages/compiler-core/src/transform.ts:488](../../../vue/packages/compiler-core/src/transform.ts#L488) | 结构指令工厂 |
| `createRootCodegen` | [packages/compiler-core/src/transform.ts:358](../../../vue/packages/compiler-core/src/transform.ts#L358) | 根节点转 block / fragment |
| `helper` | [packages/compiler-core/src/transform.ts:207](../../../vue/packages/compiler-core/src/transform.ts#L207) | helper 引用计数注册 |
| `hoist` | [packages/compiler-core/src/transform.ts:291](../../../vue/packages/compiler-core/src/transform.ts#L291) | 常量提升到 `_hoisted_N` |
| `cache` | [packages/compiler-core/src/transform.ts:303](../../../vue/packages/compiler-core/src/transform.ts#L303) | vnode 缓存到 `_cache[N]` |
| `transformElement` | [packages/compiler-core/src/transforms/transformElement.ts:73](../../../vue/packages/compiler-core/src/transforms/transformElement.ts#L73) | 元素转 VNodeCall（exit） |
| `buildProps` | [packages/compiler-core/src/transforms/transformElement.ts:387](../../../vue/packages/compiler-core/src/transforms/transformElement.ts#L387) | props 合并与 patchFlag 累积 |
| `transformIf` | [packages/compiler-core/src/transforms/vIf.ts:44](../../../vue/packages/compiler-core/src/transforms/vIf.ts#L44) | v-if 结构变换 |
| `processIf` | [packages/compiler-core/src/transforms/vIf.ts:85](../../../vue/packages/compiler-core/src/transforms/vIf.ts#L85) | 分支收集与节点替换 |
| `transformFor` | [packages/compiler-core/src/transforms/vFor.ts:52](../../../vue/packages/compiler-core/src/transforms/vFor.ts#L52) | v-for 结构变换 |
| `processFor` | [packages/compiler-core/src/transforms/vFor.ts:259](../../../vue/packages/compiler-core/src/transforms/vFor.ts#L259) | ForNode 构造与 renderList |
| `transformText` | [packages/compiler-core/src/transforms/transformText.ts:18](../../../vue/packages/compiler-core/src/transforms/transformText.ts#L18) | 相邻文本合并 |
| `transformExpression` | [packages/compiler-core/src/transforms/transformExpression.ts:49](../../../vue/packages/compiler-core/src/transforms/transformExpression.ts#L49) | 表达式作用域处理入口 |
| `processExpression` | [packages/compiler-core/src/transforms/transformExpression.ts:105](../../../vue/packages/compiler-core/src/transforms/transformExpression.ts#L105) | `_ctx.` 前缀重写 |
| `transformSlotOutlet` | [packages/compiler-core/src/transforms/transformSlotOutlet.ts:18](../../../vue/packages/compiler-core/src/transforms/transformSlotOutlet.ts#L18) | `<slot>` 转 renderSlot |
| `transformModel` | [packages/compiler-core/src/transforms/vModel.ts:23](../../../vue/packages/compiler-core/src/transforms/vModel.ts#L23) | core v-model |
| `cacheStatic` | [packages/compiler-core/src/transforms/cacheStatic.ts:40](../../../vue/packages/compiler-core/src/transforms/cacheStatic.ts#L40) | 静态提升主函数 |
| `getConstantType` | [packages/compiler-core/src/transforms/cacheStatic.ts:253](../../../vue/packages/compiler-core/src/transforms/cacheStatic.ts#L253) | 常量性判定 |
| `generate` | [packages/compiler-core/src/codegen.ts:283](../../../vue/packages/compiler-core/src/codegen.ts#L283) | 代码生成入口 |
| `CodegenContext` | [packages/compiler-core/src/codegen.ts:122](../../../vue/packages/compiler-core/src/codegen.ts#L122) | 生成上下文接口 |
| `PURE_ANNOTATION` | [packages/compiler-core/src/codegen.ts:102](../../../vue/packages/compiler-core/src/codegen.ts#L102) | `/*@__PURE__*/` 常量 |
| `aliasHelper` | [packages/compiler-core/src/codegen.ts:104](../../../vue/packages/compiler-core/src/codegen.ts#L104) | helper 名 → `_name` 别名 |
| `genModulePreamble` | [packages/compiler-core/src/codegen.ts:470](../../../vue/packages/compiler-core/src/codegen.ts#L470) | module 模式 import 前导 |
| `genHoists` | [packages/compiler-core/src/codegen.ts:567](../../../vue/packages/compiler-core/src/codegen.ts#L567) | `const _hoisted_N =` 输出 |
| `genVNodeCall` | [packages/compiler-core/src/codegen.ts:817](../../../vue/packages/compiler-core/src/codegen.ts#L817) | vnode 调用输出 |
| `genCacheExpression` | [packages/compiler-core/src/codegen.ts:1015](../../../vue/packages/compiler-core/src/codegen.ts#L1015) | `_cache[N] \|\|` 输出 |
| `helperNameMap` | [packages/compiler-core/src/runtimeHelpers.ts:86](../../../vue/packages/compiler-core/src/runtimeHelpers.ts#L86) | symbol → 运行时名 |
| `registerRuntimeHelpers` | [packages/compiler-core/src/runtimeHelpers.ts:128](../../../vue/packages/compiler-core/src/runtimeHelpers.ts#L128) | 平台扩展 helper 名 |
| `validateBrowserExpression` | [packages/compiler-core/src/validateExpression.ts:28](../../../vue/packages/compiler-core/src/validateExpression.ts#L28) | 浏览器侧粗校验 |
| `ErrorCodes` | [packages/compiler-core/src/errors.ts:40](../../../vue/packages/compiler-core/src/errors.ts#L40) | 编译器错误码 |
| `errorMessages` | [packages/compiler-core/src/errors.ts:112](../../../vue/packages/compiler-core/src/errors.ts#L112) | 错误文案表 |
| `PatchFlags` | [packages/shared/src/patchFlags.ts:19](../../../vue/packages/shared/src/patchFlags.ts#L19) | 差异优化位标志 |
| `ShapeFlags` | [packages/shared/src/shapeFlags.ts:1](../../../vue/packages/shared/src/shapeFlags.ts#L1) | vnode 形态位标志 |
| `compile` | [packages/compiler-dom/src/index.ts:42](../../../vue/packages/compiler-dom/src/index.ts#L42) | DOM 编译器入口 |
| `DOMNodeTransforms` | [packages/compiler-dom/src/index.ts:27](../../../vue/packages/compiler-dom/src/index.ts#L27) | DOM 侧 node transform 表 |
| `DOMDirectiveTransforms` | [packages/compiler-dom/src/index.ts:33](../../../vue/packages/compiler-dom/src/index.ts#L33) | DOM 侧指令 transform 表 |
| `stringifyStatic` | [packages/compiler-dom/src/transforms/stringifyStatic.ts:77](../../../vue/packages/compiler-dom/src/transforms/stringifyStatic.ts#L77) | 大段静态转 innerHTML |
| `StringifyThresholds` | [packages/compiler-dom/src/transforms/stringifyStatic.ts:41](../../../vue/packages/compiler-dom/src/transforms/stringifyStatic.ts#L41) | 20 节点 / 5 带绑定元素阈值 |
| `transformModel` | [packages/compiler-dom/src/transforms/vModel.ts:20](../../../vue/packages/compiler-dom/src/transforms/vModel.ts#L20) | DOM v-model 覆盖 core |
| `validateHtmlNesting` | [packages/compiler-dom/src/transforms/validateHtmlNesting.ts:9](../../../vue/packages/compiler-dom/src/transforms/validateHtmlNesting.ts#L9) | HTML 嵌套合法性告警 |
| `DOMErrorCodes` | [packages/compiler-dom/src/errors.ts:23](../../../vue/packages/compiler-dom/src/errors.ts#L23) | DOM 专属错误码 |
| `compileTemplate` | [packages/compiler-sfc/src/compileTemplate.ts:105](../../../vue/packages/compiler-sfc/src/compileTemplate.ts#L105) | FLOW-07 接线点 |

### 附：编译产物对照

**实测（逐字取自仓库 vitest 快照，非本机运行）** —— `<input type="text" v-model="model" />`， `packages/compiler-dom/__tests__/transforms/__snapshots__/vModel.spec.ts.snap:196`：

```js
return function render(_ctx, _cache) {
  with (_ctx) {
    const { vModelText: _vModelText, withDirectives: _withDirectives,
            openBlock: _openBlock, createElementBlock: _createElementBlock } = _Vue
    return _withDirectives((_openBlock(), _createElementBlock("input", {
      type: "text",
      "onUpdate:modelValue": $event => ((model) = $event)
    }, null, 8 /* PROPS */, ["onUpdate:modelValue"])), [
      [_vModelText, model]
    ])
  }
}
```

对照源码：`with (_ctx)` 来自 [`packages/compiler-core/src/codegen.ts:339`](../../../vue/packages/compiler-core/src/codegen.ts#L339)；helper 解构来自 [`packages/compiler-core/src/codegen.ts:345`](../../../vue/packages/compiler-core/src/codegen.ts#L345)；`_openBlock()+_createElementBlock` 来自 `genVNodeCall` 的 `isBlock` 分支（[`packages/compiler-core/src/codegen.ts:856`](../../../vue/packages/compiler-core/src/codegen.ts#L856)/`864`）；`withDirectives` 包裹来自 [`packages/compiler-core/src/codegen.ts:853`](../../../vue/packages/compiler-core/src/codegen.ts#L853)；`8 /* PROPS */` 来自 [`packages/compiler-core/src/transforms/transformElement.ts:765`](../../../vue/packages/compiler-core/src/transforms/transformElement.ts#L765) 加 [`packages/compiler-core/src/codegen.ts:831-845`](../../../vue/packages/compiler-core/src/codegen.ts#L831-L845) 的注释；`["onUpdate:modelValue"]` 来自 `stringifyDynamicPropNames`（[`packages/compiler-core/src/transforms/transformElement.ts:957`](../../../vue/packages/compiler-core/src/transforms/transformElement.ts#L957)）；`[_vModelText, model]` 来自 [`packages/compiler-dom/src/transforms/vModel.ts:105`](../../../vue/packages/compiler-dom/src/transforms/vModel.ts#L105) 的 `needRuntime = context.helper(directiveToUse)`。

**实测（快照）** —— `<div v-if="ok" v-for="i in list"/>`， `packages/compiler-core/__tests__/transforms/__snapshots__/transformElement.spec.ts.snap:198`。v-if 在外层，直接证明 v-if 优先级更高；`key: 0` 来自 [`packages/compiler-core/src/transforms/vIf.ts:246`](../../../vue/packages/compiler-core/src/transforms/vIf.ts#L246) 的 keyProperty：

```js
return ok
  ? (_openBlock(true), _createElementBlock(_Fragment, { key: 0 }, _renderList(list, (i) => {
      return (_openBlock(), _createElementBlock("div"))
    }), 256 /* UNKEYED_FRAGMENT */))
  : _createCommentVNode("v-if", true)
```

**推演，未实际运行** —— `<div>{{ msg }}</div>`（module 模式，SFC 默认选项）。推导链：`transformElement` 见唯一子节点是 `INTERPOLATION` 且 `getConstantType === NOT_CONSTANT`，打 `PatchFlags.TEXT`（[`packages/compiler-core/src/transforms/transformElement.ts:193-198`](../../../vue/packages/compiler-core/src/transforms/transformElement.ts#L193-L198)）；单元素根被 `createRootCodegen` 调 `convertToBlock`（[`packages/compiler-core/src/transform.ts:368-370`](../../../vue/packages/compiler-core/src/transform.ts#L368-L370)）；`genVNodeCall` 于是输出 `(openBlock(), createElementBlock(...))`：

```js
import { toDisplayString as _toDisplayString, openBlock as _openBlock,
         createElementBlock as _createElementBlock } from "vue"

export function render(_ctx, _cache) {
  return (_openBlock(), _createElementBlock("div", null,
    _toDisplayString(_ctx.msg), 1 /* TEXT */))
}
```

`_toDisplayString` 由 `traverseNode` 的 `INTERPOLATION` 分支注入（[`packages/compiler-core/src/transform.ts:462`](../../../vue/packages/compiler-core/src/transform.ts#L462)）；`_ctx.` 前缀由 `processExpression` 兜底（[`packages/compiler-core/src/transforms/transformExpression.ts:233`](../../../vue/packages/compiler-core/src/transforms/transformExpression.ts#L233)）；`1` 即 `PatchFlags.TEXT`（[`packages/shared/src/patchFlags.ts:23`](../../../vue/packages/shared/src/patchFlags.ts#L23)）。形态与 `transformExpressions.spec.ts.snap:5` 的同类产物一致，但**本文未在本机重新编译**，故标注推演。
