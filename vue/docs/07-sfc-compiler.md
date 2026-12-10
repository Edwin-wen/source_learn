---
doc_id: FLOW-07
title: SFC 编译器（.vue → 切块 → compileScript 宏重写 → template/style 三段产物）
owner: vue-sfc
status: done
confidence: high
repo: /home/edwin/SourceCode/vue
version: 3.5.47
commit: 5cef53d1a8de26cde91e4d2ee0ac26104875679e
scope_in:
  - "parse：SFC 切块（parseMode:'sfc' 的 RAWTEXT 策略）、SFCDescriptor/SFCBlock、pad、块级 sourcemap、parse 缓存"
  - "compileScript：<script>+<script setup> 合并、7 个宏的重写、bindings 表、返回值生成、默认导出收尾、helper 注入"
  - "defineProps / withDefaults 的运行时与类型两条路径、genRuntimeProps 产物形态"
  - "defineModel 的 props+emits 双写与 modifiers prop、useModel 运行期对应"
  - "响应式 props 解构（definePropsDestructure）的编译期改写与限制"
  - "resolveType 的类型求值能力边界（registerTS / resolveTypeElements / inferRuntimeType / cache 失效）"
  - "compileTemplate 如何调用 compiler.compile、AST 复用与 inMap 合并、asset/srccset 资源转换"
  - "compileStyle：scoped（:deep/::v-deep/>>>/:slotted/:global）、cssVars、预处理器、trim、modules"
  - "HMR：hmrShouldReload 与 import 使用情况分析"
scope_out:
  - "baseParse / transform / generate 与模板 AST 本体（FLOW-03）"
  - "compileScript 产出的 setup() 与 bindings 在运行时如何被消费（FLOW-05）"
  - "useCssVars 的 DOM 落地与 patchProp（FLOW-06）"
  - "SSR 分支的 ssrRender 与 ssrCssVars 细节（FLOW-08）"

entry_anchor: "parse @ packages/compiler-sfc/src/parse.ts:107"
exit_anchor:  "compileStyle @ packages/compiler-sfc/src/compileStyle.ts:70"

handoff:
  - peer: FLOW-03
    direction: in
    anchor_id: "H-TPL-TO-COMPILE"
    from: "compiler-core 的 baseParse/transform/generate/baseCompile 与 TransformContext"
    to:   "compileTemplate 以 mode:module + prefixIdentifiers:true + hoistStatic:true + cacheHandlers:true 调 compiler.compile"
  - peer: FLOW-05
    direction: out
    anchor_id: "H-SFC-TO-COMPONENT"
    from: "compileScript 重写出的 setup() 函数体、bindings 表、__props/__expose/__emit 参数形态、__isScriptSetup 标记"
    to:   "setupStatefulComponent 调用 setup(props, { attrs, slots, emit, expose }) 并据 bindings 建 setupState"
  - peer: FLOW-09
    direction: in
    anchor_id: "H-BUILD-ALL"
    from: "compiler-sfc 的 dist 产物名与 package.json exports 映射"
    to:   "本文引用 __TEST__/__DEV__/__BROWSER__ 分支时以 FLOW-09 为准"

open_questions:
  - "本仓库无 node_modules 且禁止 pnpm install，无法在本机实跑 @vue/compiler-sfc；文中标「实测」者均逐字取自 packages/compiler-sfc/__tests__ 内已提交的 toMatch 断言与 __snapshots__/*.snap，未在本机重新生成；标「推演」者为我按源码拼接、未运行。"
  - "defineModel 的 modifiers prop（modelModifiers/countModifiers）在 defineModel.spec.ts 的断言里只覆盖到 `props: {` 与三个主 prop 条目，未逐字断言 modifiers 行；该两行由 script/defineModel.ts:174-178 推出，属推演。"
  - "「<script setup> 里不能用 this」在本树没有编译期 ErrorCodes：grep packages/compiler-sfc/src 无任何 ErrorCodes 引用，宏错误都是 context.ts:146 抛的普通 Error；顶层 this 只在运行期 dev 由 componentRenderUtils.ts:87-96 警告。故本文不把这条写成编译错误。"
  - "script/defineModel.ts:96 记录的 ModelDecl.identifier 字段在 packages/ 下无任何读取方（grep 无消费者），疑为 language-tools 预留或死字段，未能确证意图。"
  - "propsDestructure 的默认值为 true 只有 JSDoc `@default true`（compileScript.ts:125）与 CHANGELOG「enable reactive props destructure by default」两处旁证，代码里没有显式默认赋值，无法从源码断言。"
  - "slotted 只在本树确认了它对 renderSlot 实参个数的影响（compiler-core/src/transforms/transformSlotOutlet.ts:42-44）；slotScopeIds 在组件树上的传播路径属 FLOW-05，本文只声明边界。"
---
## 1. 一句话总览

SFC 编译器是**三段相互独立、由上层构建工具拼装**的产物生成器：`parse`（[`packages/compiler-sfc/src/parse.ts:107`](../../../vue/packages/compiler-sfc/src/parse.ts#L107)）先用 `compiler.parse(source, { parseMode: 'sfc' })`（[`parse.ts:144-151`](../../../vue/packages/compiler-sfc/src/parse.ts#L144-L151)）把 `.vue` 当成「根级只有 `<template>` 是模板、其余标签全是 RAWTEXT」的文档切块，产出 `SFCDescriptor`（[`parse.ts:72`](../../../vue/packages/compiler-sfc/src/parse.ts#L72)）；`compileScript`（[`packages/compiler-sfc/src/compileScript.ts:168`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L168)）拿整份 descriptor、用 MagicString 就地把 `<script setup>` 重写成 `setup()`，把 7 个宏编译成 `props`/`emits`/`useModel`/`useSlots` 等运行时选项与调用；`compileTemplate`（[`packages/compiler-sfc/src/compileTemplate.ts:105`](../../../vue/packages/compiler-sfc/src/compileTemplate.ts#L105)）把 descriptor 里**已经 parse 好的**模板 AST 交给 FLOW-03 的 `compiler.compile`；`compileStyle`（[`packages/compiler-sfc/src/compileStyle.ts:70`](../../../vue/packages/compiler-sfc/src/compileStyle.ts#L70)）走 postcss 插件链做 scoped/cssVars/trim。三段之间**唯一的强耦合**是 `compileScript` 产出的 `bindings`（`BindingMetadata`）——它决定模板表达式是否加 `.value`、是否写成 `__props.x`。

## 2. 时序图

```mermaid
flowchart TD
    SRC[".vue 源码字符串"] --> P["parse @ parse.ts:107<br/>compiler.parse + parseMode:'sfc'"]
    P --> TK["tokenizer RAWTEXT 策略<br/>stateInSFCRootTagName @ tokenizer.ts:602"]
    TK --> AST["SFC 根级 ElementNode 列表"]
    AST --> D["SFCDescriptor @ parse.ts:72<br/>template/script/scriptSetup/styles/customBlocks/cssVars/slotted"]
    D --> CV["parseCssVars @ cssVars.ts:66<br/>descriptor.cssVars"]
    D --> SM["generateSourceMap @ parse.ts:357<br/>块级 line-only map"]
    D --> HMR["hmrShouldReload @ parse.ts:435"]

    D --> CS["compileScript @ compileScript.ts:168"]
    CS --> CTX["ScriptCompileContext @ context.ts:14<br/>babel 解析两块 script"]
    CTX --> MG["合并 __default__ + 宏重写<br/>defineProps/Emits/Model/Expose/Options/Slots"]
    MG --> BD["bindings: BindingMetadata<br/>walkDeclaration @ compileScript.ts:1136"]
    BD --> RET["return 语句 + 默认导出收尾<br/>defineComponent / Object.assign"]
    RET --> M1["产物 1：script content + bindings + imports"]

    D --> CT["compileTemplate @ compileTemplate.ts:105"]
    CT --> AST2["resolveTemplateAST @ resolveTemplateAST.ts:15"]
    AST2 --> BC["compiler.compile @ compileTemplate.ts:223<br/>mode:module / prefixIdentifiers:true / scopeId"]
    BIND["bindings（inline 模式才注入）"] -.-> BC
    BC --> M2["产物 2：render 函数源码 + preamble + map"]

    D --> CST["compileStyle @ compileStyle.ts:70"]
    CST --> VAR["cssVarsPlugin @ cssVars.ts:273<br/>v-bind() → var(--hash)"]
    VAR --> SCP["scopedPlugin @ pluginScoped.ts:15<br/>rewriteSelector @ :94"]
    SCP --> TRM["trimPlugin @ pluginTrim.ts:3"]
    TRM --> M3["产物 3：CSS 文本 + modules JSON"]

    M1 --> BUNDLE["构建工具拼装成组件模块<br/>export default { props, emits, setup }"]
    M2 --> BUNDLE
    M3 --> BUNDLE
    M1 -.->|"H-SFC-TO-COMPONENT"| F05["FLOW-05：setupStatefulComponent @ component.ts:833"]
```

## 3. 分阶段详解

### ① 切块：为什么 `<script>` 里写 `</div>` 不会炸

`parse` 不做字符串扫描，而是把整份 SFC 交给 compiler-dom 的 parser，并传入 `parseMode: 'sfc'`（[`packages/compiler-sfc/src/parse.ts:145`](../../../vue/packages/compiler-sfc/src/parse.ts#L145)）。这个选项把 tokenizer 切成第三档模式（[`packages/compiler-core/src/options.ts:36`](../../../vue/packages/compiler-core/src/options.ts#L36)，枚举 `ParseMode.SFC` 见 [`packages/compiler-core/src/tokenizer.ts:41-45`](../../../vue/packages/compiler-core/src/tokenizer.ts#L41-L45)）：

- 只有在**根级**（`inSFCRoot`，[`tokenizer.ts:261-263`](../../../vue/packages/compiler-core/src/tokenizer.ts#L261-L263)）遇到开标签时才走 `InSFCRootTagName` 分支（[`tokenizer.ts:572-577`](../../../vue/packages/compiler-core/src/tokenizer.ts#L572-L577)）；`stateInSFCRootTagName`（[`tokenizer.ts:602`](../../../vue/packages/compiler-core/src/tokenizer.ts#L602)）看到 tag 名后，只要不是 `template` 立刻 `enterRCDATA(toCharCodes('</' + tag))`（[`tokenizer.ts:606`](../../../vue/packages/compiler-core/src/tokenizer.ts#L606)），把块内容整体当 RAWTEXT 吞掉，直到**字面量 `</script`** 序列出现（`enterRCDATA` 在 [`tokenizer.ts:554-558`](../../../vue/packages/compiler-core/src/tokenizer.ts#L554-L558)，序列匹配在 [`tokenizer.ts:444-471`](../../../vue/packages/compiler-core/src/tokenizer.ts#L444-L471)）。

所以切块**不依赖引号/注释状态**，`const s = "</div>"` 天然安全；反过来，`<script>` 里出现字面 `</script>` 就会提前截断——HTML 级约束，不是 Vue 的缺陷。`<template lang="pug">` 走另一条路：parser 读到 `template` 的 `lang` 且值非空非 `html` 时也强制 RCDATA（[`packages/compiler-core/src/parser.ts:346-355`](../../../vue/packages/compiler-core/src/parser.ts#L346-L355)）。

拿到根级 AST 后 `parse` 逐个 `ast.children` 分派（[`parse.ts:152-225`](../../../vue/packages/compiler-sfc/src/parse.ts#L152-L225)）：`template` 只取第一个、重复即报错（[`parse.ts:192-194`](../../../vue/packages/compiler-sfc/src/parse.ts#L192-L194)，错误构造在 [`parse.ts:301`](../../../vue/packages/compiler-sfc/src/parse.ts#L301)）；`script` 用 `attrs.setup` 区分 `scriptSetup`（[`parse.ts:198-206`](../../../vue/packages/compiler-sfc/src/parse.ts#L198-L206)）；`style` 允许多个并检 `<style vars>` 废弃（[`parse.ts:211-219`](../../../vue/packages/compiler-sfc/src/parse.ts#L211-L219)）；其余进 `customBlocks`（[`parse.ts:221-223`](../../../vue/packages/compiler-sfc/src/parse.ts#L221-L223)）。块内容靠 `innerLoc` 切：`createBlock` 用 `source.slice(loc.start.offset, loc.end.offset)`（[`parse.ts:320-327`](../../../vue/packages/compiler-sfc/src/parse.ts#L320-L327)），`innerLoc` 由 parser 在开标签结束时记下（[`packages/compiler-core/src/parser.ts:577`](../../../vue/packages/compiler-core/src/parser.ts#L577)，声明处 [`packages/compiler-core/src/ast.ts:134`](../../../vue/packages/compiler-core/src/ast.ts#L134) 注明「only for SFC root level elements」）。

**`pad` 是什么**：`pad: true` 时 `createBlock` 在块内容前补上**与原文行数等长的前缀**（`padContent`，[`parse.ts:392-405`](../../../vue/packages/compiler-sfc/src/parse.ts#L392-L405)），让 `block.content` 的第 N 行仍对应 `.vue` 原文第 N 行，babel 报错行号与产物 map 无需再偏移。script 块用 `//\n` 填充（[`parse.ts:402`](../../../vue/packages/compiler-sfc/src/parse.ts#L402)）以保持 JS 合法，`pad: 'space'` 则把每个字符换成空格（[`parse.ts:398-399`](../../../vue/packages/compiler-sfc/src/parse.ts#L398-L399)）；副作用是 [`parse.ts:273`](../../../vue/packages/compiler-sfc/src/parse.ts#L273) 的 map 行偏移必须随 pad 调整。块级 map 由 `generateSourceMap`（[`parse.ts:357-390`](../../../vue/packages/compiler-sfc/src/parse.ts#L357-L390)）生成，**逐字符**建映射但只对非空白字符落点（[`parse.ts:375-386`](../../../vue/packages/compiler-sfc/src/parse.ts#L375-L386)），本质是 line-only 粗映射，所以 `compileTemplate` 里还要 `mapLines` 再合并一次（[`compileTemplate.ts:273-324`](../../../vue/packages/compiler-sfc/src/compileTemplate.ts#L273-L324)）。最后三个收尾：`descriptor.cssVars = parseCssVars(descriptor)`（[`parse.ts:285`](../../../vue/packages/compiler-sfc/src/parse.ts#L285)）、`:slotted` 正则探测（[`parse.ts:288-291`](../../../vue/packages/compiler-sfc/src/parse.ts#L288-L291)）、结果进 `parseCache`（[`parse.ts:103`](../../../vue/packages/compiler-sfc/src/parse.ts#L103) 定义、`:111-118` 命中、`:297` 写入）。

### ② script 合并：`export default` 变成 `__default__`

`compileScript` 的入口守卫很硬：`id` 缺失只 warn（[`compileScript.ts:172-178`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L172-L178)）；双块语言必须一致，否则直接 throw（[`compileScript.ts:188-193`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L188-L193)）；无 `<script setup>` 时走 `processNormalScript`（[`compileScript.ts:206-207`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L206-L207)，实现 [`script/normalScript.ts:10`](../../../vue/packages/compiler-sfc/src/script/normalScript.ts#L10)），只有普通 `<script>` 且 lang 非 js/ts 则原样返回（[`compileScript.ts:201-204`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L201-L204)）。

真正的合并发生在 2.1 段（[`compileScript.ts:402-519`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L402-L519)）：

1. 找到 `ExportDefaultDeclaration` 后，`ctx.s.overwrite` 把 `export default` 前缀换成 `const __default__ = `（[`compileScript.ts:444-447`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L444-L447)，变量名常量 `normalScriptDefaultVar` 在 [`script/normalScript.ts:8`](../../../vue/packages/compiler-sfc/src/script/normalScript.ts#L8)）；同时探测用户是否手写了 `name`/`render`（[`compileScript.ts:424-442`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L424-L442)），前者抑制 `__name` 推断、后者抑制空 render 生成。
2. 具名默认导出（`export { x as default }`）另走分支：`export ... from` 改写成 `import { x as __default__ } from ...` 并 prepend（[`compileScript.ts:467-473`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L467-L473)），本地具名则 `appendLeft` 追加 `const __default__ = x`（[`compileScript.ts:474-481`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L474-L481)）。
3. 若 `<script>` 写在 `<script setup>` 之后，整块被 `ctx.s.move` 移到前面（[`compileScript.ts:509-518`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L509-L518)），保证 `__default__` 先声明后使用。

最终合成靠第 10 段（[`compileScript.ts:1013-1084`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L1013-L1084)）三条路：
- **TS**：`export default /*@__PURE__*/_defineComponent({ ...__default__, ...definedOptions, props, emits, setup(){...} })`（[`compileScript.ts:1046-1063`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L1046-L1063)）——必须用对象展开，才能让 props 类型信息在 TS 里正确合并（注释 [`compileScript.ts:1047-1050`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L1047-L1050) 明说）。
- **JS 且有 __default__/defineOptions**：`Object.assign(__default__, {...}, { setup })`（[`compileScript.ts:1065-1075`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L1065-L1075)），因为无 TS 不能依赖 rest spread。
- **JS 且都没有**：直接字面量对象（[`compileScript.ts:1077-1083`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L1077-L1083)）。

实际形态（实测，逐字取自 `packages/compiler-sfc/__tests__/__snapshots__/compileScript.spec.ts.snap:87-104`，测试源 [`compileScript.spec.ts:196-211`](../../../vue/packages/compiler-sfc/__tests__/compileScript.spec.ts#L196-L211) 的同类用例）：

```js
const __default__ = {}
export default /*@__PURE__*/Object.assign(__default__, {
  setup(__props, { expose: __expose }) {
  __expose();
      x()
return { n, get x() { return x } }
}
})
```

注意 `return { n, get x() { return x } }`：`<script setup>` 里 import 进来的绑定不是直接 `return x`，而是生成 getter（[`compileScript.ts:917-924`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L917-L924)），因为 ESM 绑定是 live binding 且可能被 HMR 替换；只有出自 `'vue'` 或 `.vue` 的 import 才跳过 getter。

### ③ 宏展开：7 个宏各自被换成什么

宏白名单是 `MACROS`（[`compileScript.ts:153-161`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L153-L161)）：`defineProps`/`defineEmits`/`defineExpose`/`defineOptions`/`defineSlots`/`defineModel`/`withDefaults`。用户若还从 `vue` import 这些名字：同名 import 只 warn 并删掉（[`compileScript.ts:353-357`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L353-L357)），改名 alias 则报错（[`compileScript.ts:358-364`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L358-L364)）。

**语句形态**（`defineProps(...)` 独立成句）在 [`compileScript.ts:523-544`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L523-L544) 顺序处理：props → emits → options → slots 命中任一就整句删掉（[`compileScript.ts:532`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L532)）；`defineExpose` 单独一支，把 callee 改写成 `__expose`（[`compileScript.ts:533-540`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L533-L540)）；剩下的才试 `defineModel`（[`compileScript.ts:542`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L542)）。**声明形态**（`const x = defineProps(...)`）在 [`compileScript.ts:546-609`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L546-L609)：`const emit = defineEmits()` 把 init 整体换成 `__emit`（[`compileScript.ts:598-603`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L598-L603)）；`const props = defineProps()` 在有响应式解构时**整条声明删掉**（[`compileScript.ts:576-597`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L576-L597)），无解构时留到第 8 段再换成 `__props`（[`compileScript.ts:866-872`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L866-L872)）。

- `defineOptions`：`processDefineOptions`（[`script/defineOptions.ts:12`](../../../vue/packages/compiler-sfc/src/script/defineOptions.ts#L12)）只接受对象字面量并禁止 `props`/`emits`/`expose`/`slots` 四个键（[`defineOptions.ts:61-84`](../../../vue/packages/compiler-sfc/src/script/defineOptions.ts#L61-L84)），也不接受类型参数（[`defineOptions.ts:22-24`](../../../vue/packages/compiler-sfc/src/script/defineOptions.ts#L22-L24)）；对象文本在第 10 段被切片拼进默认导出（[`compileScript.ts:1034-1039`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L1034-L1039)）。被赋值时直接报错（[`compileScript.ts:555-559`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L555-L559)）。
- `defineSlots`：`processDefineSlots`（[`script/defineSlots.ts:7`](../../../vue/packages/compiler-sfc/src/script/defineSlots.ts#L7)）不接受实参（[`defineSlots.ts:20-22`](../../../vue/packages/compiler-sfc/src/script/defineSlots.ts#L20-L22)），`const slots = defineSlots()` 被改写成 `_useSlots()`（[`defineSlots.ts:24-30`](../../../vue/packages/compiler-sfc/src/script/defineSlots.ts#L24-L30)）；不赋值时纯类型用途，直接删。
- `defineExpose`：`processDefineExpose`（[`script/defineExpose.ts:7`](../../../vue/packages/compiler-sfc/src/script/defineExpose.ts#L7)）只置标志位；未调用时第 10 段自动补 `__expose()`（[`compileScript.ts:1041-1044`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L1041-L1044)），因为 `<script setup>` 组件默认闭合。
- `defineProps` / `withDefaults`：见 ④。
- `defineModel`：见 ⑤。
- `defineEmits`：运行时数组/对象直接透传（[`script/defineEmits.ts:50-51`](../../../vue/packages/compiler-sfc/src/script/defineEmits.ts#L50-L51)）；类型写法用 `extractRuntimeEmits`（[`defineEmits.ts:73`](../../../vue/packages/compiler-sfc/src/script/defineEmits.ts#L73)）把 `TSFunctionType` 的联合字面量或属性键抽成 Set（[`defineEmits.ts:77-100`](../../../vue/packages/compiler-sfc/src/script/defineEmits.ts#L77-L100)），再序列化成数组（[`defineEmits.ts:54-58`](../../../vue/packages/compiler-sfc/src/script/defineEmits.ts#L54-L58)）。

### ④ defineProps：两条路径 + 一份编译前后对照

`processDefineProps`（[`script/defineProps.ts:47`](../../../vue/packages/compiler-sfc/src/script/defineProps.ts#L47)）先认 `withDefaults` 再认 `defineProps`（[`defineProps.ts:53-55`](../../../vue/packages/compiler-sfc/src/script/defineProps.ts#L53-L55)）。两条路径互斥：

**路径 A（运行时声明）**：`propsRuntimeDecl = node.arguments[0]`（[`defineProps.ts:61`](../../../vue/packages/compiler-sfc/src/script/defineProps.ts#L61)），同时把对象/数组的键注册成 `BindingTypes.PROPS`（[`defineProps.ts:64-70`](../../../vue/packages/compiler-sfc/src/script/defineProps.ts#L64-L70)），否则模板里 `foo` 会被前缀成 `_ctx.foo`。产物就是原文文本 `ctx.getString(...)`（[`defineProps.ts:144-145`](../../../vue/packages/compiler-sfc/src/script/defineProps.ts#L144-L145)）。

**路径 B（类型声明）**：`node.typeParameters.params[0]` 存进 `propsTypeDecl`（[`defineProps.ts:73-82`](../../../vue/packages/compiler-sfc/src/script/defineProps.ts#L73-L82)）。`genRuntimeProps`（[`defineProps.ts:141`](../../../vue/packages/compiler-sfc/src/script/defineProps.ts#L141)）→ `extractRuntimeProps`（[`defineProps.ts:179`](../../../vue/packages/compiler-sfc/src/script/defineProps.ts#L179)）→ `resolveRuntimePropsFromType`（[`defineProps.ts:211`](../../../vue/packages/compiler-sfc/src/script/defineProps.ts#L211)）：

1. `resolveTypeElements(ctx, node)`（[`script/resolveType.ts:172`](../../../vue/packages/compiler-sfc/src/script/resolveType.ts#L172)）把任意类型节点求值成 `{ props, calls }`（结构见 [`resolveType.ts:139-148`](../../../vue/packages/compiler-sfc/src/script/resolveType.ts#L139-L148)）；
2. 每个成员 `inferRuntimeType`（[`resolveType.ts:1678`](../../../vue/packages/compiler-sfc/src/script/resolveType.ts#L1678)）映射成运行时构造器数组，映射表在 [`resolveType.ts:1702-1709`](../../../vue/packages/compiler-sfc/src/script/resolveType.ts#L1702-L1709)（`TSStringKeyword→String`、`TSNumberKeyword→Number`…），`TSTypeLiteral`/接口只要全是属性就归 `Object`（[`resolveType.ts:1710-1750`](../../../vue/packages/compiler-sfc/src/script/resolveType.ts#L1710-L1750)）；
3. 类型含 `Unknown` 时降级：含 `Boolean`/`Function` 则剔除 `Unknown` 并置 `skipCheck`，否则整体退成 `['null']`（[`defineProps.ts:220-229`](../../../vue/packages/compiler-sfc/src/script/defineProps.ts#L220-L229)）；
4. `genRuntimePropFromType`（[`defineProps.ts:240`](../../../vue/packages/compiler-sfc/src/script/defineProps.ts#L240)）出字面量：dev 下 `{ type, required, skipCheck, default }`（[`defineProps.ts:277-283`](../../../vue/packages/compiler-sfc/src/script/defineProps.ts#L277-L283)），prod 下只剩必要项——`Boolean` 与「有默认值的 Function」保留类型（[`defineProps.ts:284-297`](../../../vue/packages/compiler-sfc/src/script/defineProps.ts#L284-L297)，注释里带 #4783/#7111/#8989 三个 issue 号）。

**编译前后对照（defineProps）**

输入（[`packages/compiler-sfc/__tests__/compileScript/defineProps.spec.ts:9-15`](../../../vue/packages/compiler-sfc/__tests__/compileScript/defineProps.spec.ts#L9-L15)）：

```vue
<script setup>
const props = defineProps({ foo: String })
const bar = 1
</script>
```

输出 —— **推演**（骨架三处逐字取自 [`defineProps.spec.ts:26-29`](../../../vue/packages/compiler-sfc/__tests__/compileScript/defineProps.spec.ts#L26-L29) 的断言：`export default {` / `props: { foo: String },` / `setup(__props, { expose: __expose }) {` / `const props = __props`；`return` 行与 bindings 由源码拼接，未运行）：

```js
export default {
  props: {
    foo: String
  },
  setup(__props, { expose: __expose }) {
    __expose();
    const props = __props
    const bar = 1
    return { props, bar }
  }
}
```

bindings（**实测**，[`defineProps.spec.ts:18-22`](../../../vue/packages/compiler-sfc/__tests__/compileScript/defineProps.spec.ts#L18-L22)）：`{ foo: PROPS, bar: LITERAL_CONST, props: SETUP_REACTIVE_CONST }` —— 注意 `const props = defineProps()` 被标成 `SETUP_REACTIVE_CONST`（[`compileScript.ts:1186-1188`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L1186-L1188) 的 `isCallOf(init, DEFINE_PROPS)` 分支），因为它不需要 `unref` 但可变。

类型写法的产物（**实测**，[`defineProps.spec.ts:85-86`](../../../vue/packages/compiler-sfc/__tests__/compileScript/defineProps.spec.ts#L85-L86)）：`export default /*@__PURE__*/_defineComponent({ props: { foo: String }, setup(__props, { expose: __expose }) {` —— 一旦 `propsTypeDecl` 存在，`args` 追加 `: any`（[`compileScript.ts:843-848`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L843-L848)），注释解释「用户类型与推断出的运行时声明可能不兼容，所以只在赋值处 cast」。

`withDefaults` 的两条落地：默认值是静态对象字面量时，直接把 `default:` 内联进对应 prop（[`defineProps.ts:251-273`](../../../vue/packages/compiler-sfc/src/script/defineProps.ts#L251-L273)，判据 `hasStaticWithDefaults` 在 [`defineProps.ts:320`](../../../vue/packages/compiler-sfc/src/script/defineProps.ts#L320)，实测形态见 [`defineProps.spec.ts:419-433`](../../../vue/packages/compiler-sfc/__tests__/compileScript/defineProps.spec.ts#L419-L433)，如 `foo: { type: String, required: false, default: 'hi' }`）；含展开或计算键时退化成 `/*@__PURE__*/_mergeDefaults(props, defaults)`（[`defineProps.ts:202-206`](../../../vue/packages/compiler-sfc/src/script/defineProps.ts#L202-L206)，实测 [`defineProps.spec.ts:509-512`](../../../vue/packages/compiler-sfc/__tests__/compileScript/defineProps.spec.ts#L509-L512)）。`withDefaults` 只能配类型写法（[`defineProps.ts:117-123`](../../../vue/packages/compiler-sfc/src/script/defineProps.ts#L117-L123)）且第二参必须给（[`defineProps.ts:133-135`](../../../vue/packages/compiler-sfc/src/script/defineProps.ts#L133-L135)）。

### ⑤ defineModel：一次声明、两个 prop、一个 emit

`processDefineModel`（[`script/defineModel.ts:16`](../../../vue/packages/compiler-sfc/src/script/defineModel.ts#L16)）先判名字：首参是字符串字面量或无表达式的模板串就用它，否则名字为 `modelValue` 且首参当 options（[`defineModel.ts:31-43`](../../../vue/packages/compiler-sfc/src/script/defineModel.ts#L31-L43)）。重名直接报错（[`defineModel.ts:45-47`](../../../vue/packages/compiler-sfc/src/script/defineModel.ts#L45-L47)）。

`options` 对象被**一分为二**（[`defineModel.ts:53-90`](../../../vue/packages/compiler-sfc/src/script/defineModel.ts#L53-L90)）：`get`/`set` 属于运行期（留给 `useModel`），其余键（`default`/`required`/`type`…）属于 prop 声明。实现方式是从字符串里切掉另一类键（[`defineModel.ts:64-82`](../../../vue/packages/compiler-sfc/src/script/defineModel.ts#L64-L82)），并把 prop 类键记进 `runtimeOptionNodes` 供第 4 段的 scope 检查用。

三处改写（[`defineModel.ts:92-116`](../../../vue/packages/compiler-sfc/src/script/defineModel.ts#L92-L116)）：
1. `ctx.bindingMetadata[modelName] = BindingTypes.PROPS`（[`defineModel.ts:100`](../../../vue/packages/compiler-sfc/src/script/defineModel.ts#L100)）——**模板里 `{{ count }}` 走的是 prop 名**；
2. callee 换成 `ctx.helper('useModel')` 即 `_useModel`（[`defineModel.ts:103-107`](../../../vue/packages/compiler-sfc/src/script/defineModel.ts#L103-L107)）；
3. 在实参最前面补 `__props, ` 和（未显式命名时的）名字字面量（[`defineModel.ts:109-116`](../../../vue/packages/compiler-sfc/src/script/defineModel.ts#L109-L116)）。

同时 `genModelProps`（[`defineModel.ts:121`](../../../vue/packages/compiler-sfc/src/script/defineModel.ts#L121)）生成 prop 声明：dev 保留类型（[`defineModel.ts:146-149`](../../../vue/packages/compiler-sfc/src/script/defineModel.ts#L146-L149)），prod 只在 Boolean、带 options 的 Function 或自定义元素时保留（[`defineModel.ts:150-154`](../../../vue/packages/compiler-sfc/src/script/defineModel.ts#L150-L154)），再与 options 合并（[`defineModel.ts:161-171`](../../../vue/packages/compiler-sfc/src/script/defineModel.ts#L161-L171)）；**并且必定追加一个 `<name>Modifiers` prop**（[`defineModel.ts:174-178`](../../../vue/packages/compiler-sfc/src/script/defineModel.ts#L174-L178)）——因为父组件 `v-model.trim` 之类的修饰符要靠它传下来（编译侧见 [`packages/compiler-core/src/transforms/vModel.ts:141-156`](../../../vue/packages/compiler-core/src/transforms/vModel.ts#L141-L156)）。

`genRuntimeEmits`（[`script/defineEmits.ts:48`](../../../vue/packages/compiler-sfc/src/script/defineEmits.ts#L48)）追加 `update:<name>`（[`defineEmits.ts:60-68`](../../../vue/packages/compiler-sfc/src/script/defineEmits.ts#L60-L68)），与用户 `defineEmits` 同时存在时用 `_mergeModels` 合并（[`defineEmits.ts:64-67`](../../../vue/packages/compiler-sfc/src/script/defineEmits.ts#L64-L67)）；props 侧同名合并也在 `genRuntimeProps` 里（[`defineProps.ts:168-176`](../../../vue/packages/compiler-sfc/src/script/defineProps.ts#L168-L176)）。

**编译前后对照（defineModel）**

输入（[`packages/compiler-sfc/__tests__/compileScript/defineModel.spec.ts:9-11`](../../../vue/packages/compiler-sfc/__tests__/compileScript/defineModel.spec.ts#L9-L11)）：

```vue
<script setup>
const modelValue = defineModel({ required: true })
const c = defineModel('count')
const toString = defineModel('toString', { type: Function })
</script>
```

输出 —— **推演**（`props` 三个主条目、`emits` 数组、三行 `_useModel` 调用、`return` 行均**逐字来自断言** [`defineModel.spec.ts:16-28`](../../../vue/packages/compiler-sfc/__tests__/compileScript/defineModel.spec.ts#L16-L28)；`import` 行、`setup` 签名、`__expose()` 与六行 `*Modifiers` 由 [`compileScript.ts:1086-1097`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L1086-L1097)／`1041-1044`／[`defineModel.ts:174-178`](../../../vue/packages/compiler-sfc/src/script/defineModel.ts#L174-L178) 补全，未运行）：

```js
import { useModel as _useModel } from 'vue'

export default {
  props: {
    "modelValue": { required: true },
    "modelModifiers": {},
    "count": {},
    "countModifiers": {},
    "toString": { type: Function },
    "toStringModifiers": {},
  },
  emits: ["update:modelValue", "update:count", "update:toString"],
  setup(__props, { expose: __expose }) {
    __expose();
    const modelValue = _useModel(__props, "modelValue")
    const c = _useModel(__props, 'count')
    const toString = _useModel(__props, 'toString')
    return { modelValue, c, toString }
  }
}
```

bindings（**实测**，[`defineModel.spec.ts:31-36`](../../../vue/packages/compiler-sfc/__tests__/compileScript/defineModel.spec.ts#L31-L36)）：`{ modelValue: SETUP_REF, count: PROPS, c: SETUP_REF, toString: SETUP_REF }` —— 一个 `defineModel` 同时注册**两个**绑定：prop 名 `count` 是 `PROPS`（[`defineModel.ts:100`](../../../vue/packages/compiler-sfc/src/script/defineModel.ts#L100)），局部标识符 `c` 是 `SETUP_REF`（[`compileScript.ts:1189-1203`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L1189-L1203) 把 `DEFINE_MODEL` 与 `ref`/`computed` 等并列）。

**手写等价物**：`defineProps({ count: {...}, countModifiers: {} })` + `defineEmits(['update:count'])` + 一个「读 prop、写 emit」的可写 ref。但**不要**简单理解成 `computed({get,set})`：运行期真正跑的是 `useModel`（[`packages/runtime-core/src/helpers/useModel.ts:20`](../../../vue/packages/runtime-core/src/helpers/useModel.ts#L20)），它用 `customRef` 包住，内部 `watchSyncEffect` 把 prop 变化同步进 local value（[`useModel.ts:45-51`](../../../vue/packages/runtime-core/src/helpers/useModel.ts#L45-L51)），`set` 里先判父组件是否真传了 `v-model`——没传就退化成普通本地 ref（[`useModel.ts:67-82`](../../../vue/packages/runtime-core/src/helpers/useModel.ts#L67-L82)），再 `i.emit('update:' + name, emittedValue)`（[`useModel.ts:84`](../../../vue/packages/runtime-core/src/helpers/useModel.ts#L84)），修饰符从 `getModelModifiers`（[`useModel.ts:128-137`](../../../vue/packages/runtime-core/src/helpers/useModel.ts#L128-L137)）取。这层「本地兜底」是 `computed` 做不到的。

### ⑥ 响应式 props 解构：为什么 3.5 之后 `{ foo }` 还能响应

`processPropsDestructure`（[`script/definePropsDestructure.ts:30`](../../../vue/packages/compiler-sfc/src/script/definePropsDestructure.ts#L30)）只做登记（[`compileScript.ts:563-563`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L563-L563) 调用）：每个键进 `propsDestructuredBindings`；**只有当局部名与 prop 名不同**才登记 `PROPS_ALIASED` 并写 `__propsAliases`（[`definePropsDestructure.ts:42-53`](../../../vue/packages/compiler-sfc/src/script/definePropsDestructure.ts#L42-L53)）；`...rest` 的 id 记成 `SETUP_REACTIVE_CONST`（[`definePropsDestructure.ts:85-91`](../../../vue/packages/compiler-sfc/src/script/definePropsDestructure.ts#L85-L91)）。

真正的改写是 `transformDestructuredProps`（[`definePropsDestructure.ts:101`](../../../vue/packages/compiler-sfc/src/script/definePropsDestructure.ts#L101)，从 [`compileScript.ts:710-713`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L710-L713) 的第 3 段进入）。它维护两层 scope 栈（[`definePropsDestructure.ts:109-145`](../../../vue/packages/compiler-sfc/src/script/definePropsDestructure.ts#L109-L145)），遍历整个 setup AST，遇到「被引用且不是本地重新声明」的标识符就 `rewriteId`（[`definePropsDestructure.ts:400-409`](../../../vue/packages/compiler-sfc/src/script/definePropsDestructure.ts#L400-L409)）。`rewriteId`（[`definePropsDestructure.ts:243`](../../../vue/packages/compiler-sfc/src/script/definePropsDestructure.ts#L243)）把 `foo` 覆盖成 `genPropsAccessExp(publicKey)`（[`definePropsDestructure.ts:287-291`](../../../vue/packages/compiler-sfc/src/script/definePropsDestructure.ts#L287-L291)），后者在 [`packages/shared/src/general.ts:213-217`](../../../vue/packages/shared/src/general.ts#L213-L217) 产出 `__props.foo` 或 `__props["foo"]`；属性简写 `{ foo }` 特判成 `{ foo: __props.foo }`（[`definePropsDestructure.ts:272-284`](../../../vue/packages/compiler-sfc/src/script/definePropsDestructure.ts#L272-L284)）。

**响应性的来源**：`__props` 是运行时的 shallowReactive props 对象，脚本里每次读 `__props.foo`、模板里也读 `__props.foo`，两次读都落到同一个响应式属性上，于是依赖收集照常工作——**不再需要 `toRefs`，也不再需要运行期 proxy**（3.5 前是 `toRef` 包装，会丢解构默认值的语义）。所以「为什么能响应」的答案完全在**编译期改写**，运行期零成本。

限制（都在源码里有对应报错）：
- 计算键不支持（[`definePropsDestructure.ts:59-64`](../../../vue/packages/compiler-sfc/src/script/definePropsDestructure.ts#L59-L64)）；
- 嵌套解构不支持（[`definePropsDestructure.ts:69-74`](../../../vue/packages/compiler-sfc/src/script/definePropsDestructure.ts#L69-L74)、`79-84`）；
- 解构出来的 prop 只读，赋值直接报错（[`definePropsDestructure.ts:265-270`](../../../vue/packages/compiler-sfc/src/script/definePropsDestructure.ts#L265-L270)）；
- `watch(foo)` / `toRef(foo)` 传裸标识符报错，要求写 `() => foo`（[`definePropsDestructure.ts:295-306`](../../../vue/packages/compiler-sfc/src/script/definePropsDestructure.ts#L295-L306)，调用点 `:340-341`）；
- `defineModel` 的 prop options 里不能引用解构出来的 prop（[`definePropsDestructure.ts:244-263`](../../../vue/packages/compiler-sfc/src/script/definePropsDestructure.ts#L244-L263)，实测 [`defineModel.spec.ts:319`](../../../vue/packages/compiler-sfc/__tests__/compileScript/defineModel.spec.ts#L319)）；
- 用了 `withDefaults` 会**关闭**响应式解构并给出 warn（[`defineProps.ts:124-131`](../../../vue/packages/compiler-sfc/src/script/defineProps.ts#L124-L131)）；
- `propsDestructure: 'error'` 时直接硬报错（[`definePropsDestructure.ts:34-38`](../../../vue/packages/compiler-sfc/src/script/definePropsDestructure.ts#L34-L38)）。

`...rest` 走另一条路：`createPropsRestProxy(__props, keys)`（[`compileScript.ts:853-865`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L853-L865)，运行期实现 [`packages/runtime-core/src/apiSetupHelpers.ts:488`](../../../vue/packages/runtime-core/src/apiSetupHelpers.ts#L488)），因为 rest 是「除已知键外的所有键」，静态改写做不到。

### ⑦ 绑定表与模板联动

`bindings` 的产生分三处：
1. `walkDeclaration`（[`compileScript.ts:1136`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L1136)）在扫描声明时写 `scriptBindings`/`setupBindings`：`SETUP_CONST`/`SETUP_LET`/`SETUP_REF`/`SETUP_MAYBE_REF`/`SETUP_REACTIVE_CONST`/`LITERAL_CONST` 的判定链见 [`compileScript.ts:1167-1210`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L1167-L1210)，`reactive()` 调用被当 `let` 处理（[`compileScript.ts:1175-1179`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L1175-L1179)），`ref`/`computed`/`shallowRef`/`customRef`/`toRef`/`useTemplateRef`/`defineModel` 并列判成 `SETUP_REF`（[`compileScript.ts:1189-1203`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L1189-L1203)），`canNeverBeRef`（[`compileScript.ts:1315`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L1315)）负责「字面量/对象/函数等永远不可能是 ref」。
2. 普通 `<script>` 的 options 由 `analyzeScriptBindings`（[`script/analyzeScriptBindings.ts:15`](../../../vue/packages/compiler-sfc/src/script/analyzeScriptBindings.ts#L15)）分析：`props`→`PROPS`、`inject`/`computed`/`methods`→`OPTIONS`、`data()` 返回→`DATA`、`setup()` 返回→`SETUP_MAYBE_REF`（[`analyzeScriptBindings.ts:42-96`](../../../vue/packages/compiler-sfc/src/script/analyzeScriptBindings.ts#L42-L96)），并挂 `__isScriptSetup: false`（[`analyzeScriptBindings.ts:31-34`](../../../vue/packages/compiler-sfc/src/script/analyzeScriptBindings.ts#L31-L34)）。
3. 合并顺序 [`compileScript.ts:747-768`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L747-L768)：`analyzeScriptBindings` → 用户 import（跳过 type；`'vue'`/`*`/`.vue` 默认导入→`SETUP_CONST`，其余→`SETUP_MAYBE_REF`，[`compileScript.ts:752-762`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L752-L762)）→ `scriptBindings` → `setupBindings`，**后者覆盖前者**。

模板侧消费点在 `transformExpression`（[`packages/compiler-core/src/transforms/transformExpression.ts:49`](../../../vue/packages/compiler-core/src/transforms/transformExpression.ts#L49)）的 `rewriteIdentifier` 闭包（[`transformExpression.ts:133-234`](../../../vue/packages/compiler-core/src/transforms/transformExpression.ts#L133-L234)）：
- `inline` 模式（模板被内联进 setup）：`SETUP_REF` → `x.value`（`:156-157`）；`SETUP_MAYBE_REF` → `_unref(x)`（`:158-165`）；`SETUP_LET` 赋值 → `_isRef(x) ? x.value = y : x = y`（`:166-209`）；`PROPS` → `__props.x`（`:210-213`）；`PROPS_ALIASED` → 按 `__propsAliases` 反查（`:214-217`）；`SETUP_CONST`/`LITERAL_CONST`/`SETUP_REACTIVE_CONST` 原样（`:150-155`）。
- 非 inline：`setup*` → `$setup.x`（`:224`）、`PROPS_ALIASED` → `$props['x']`（`:226`）、其余 `$${type}.x`（`:228`）、兜底 `_ctx.x`（`:233`）。

这就是 `bindings` 的全部作用：**决定加不加 `.value`、决定读哪个对象**。第 6.1 段还有个反向修正：模板里 `v-model="name"` 而 `name` 是 `const name = reactive(...)` 时，把 `const` 就地改成 `let` 并降级为 `SETUP_LET`，同时 warn（[`compileScript.ts:770-820`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L770-L820)）；不改就没法从模板写回脚本状态。

### ⑧ 顶层 await

扫描在 [`compileScript.ts:635-680`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L635-L680)：只对语句级节点做 `walk`，遇到函数就 `this.skip()`（[`compileScript.ts:644-646`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L644-L646)），命中 `AwaitExpression` 置 `hasAwait` 并调 `processAwait`（[`compileScript.ts:652-672`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L652-L672)）。`processAwait`（[`script/topLevelAwait.ts:37`](../../../vue/packages/compiler-sfc/src/script/topLevelAwait.ts#L37)）把 `await foo()` 改写成括号序列：

```js
;(([__temp,__restore] = _withAsyncContext(() => foo())), await __temp, __restore())
```

赋值形态 `const a = await foo()` 额外把 `__temp` 接回来（[`topLevelAwait.ts:63-68`](../../../vue/packages/compiler-sfc/src/script/topLevelAwait.ts#L63-L68) 的 `isStatement` 分支）。`hasAwait` 的三个后果：注入 `let __temp, __restore`（[`compileScript.ts:875-879`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L875-L879)）、`setup` 前加 `async`（[`compileScript.ts:1060`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L1060)、`1073`、`1080`）、以及 SSR 下置 `__ssrInlineRender`（[`compileScript.ts:938-941`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L938-L941)）。

为什么必须 `<Suspense>`：`async setup` 返回 Promise，运行期在 `setupStatefulComponent` 里 `instance.asyncDep = setupResult` 后**直接 bail**（[`packages/runtime-core/src/component.ts:915-917`](../../../vue/packages/runtime-core/src/component.ts#L915-L917)），等 Suspense 边界重新进入；没有边界时 dev 只有一句 warn（[`component.ts:918-925`](../../../vue/packages/runtime-core/src/component.ts#L918-L925)）。为什么 `await` 之后模板变量还能用：模板变量全部通过同一个 `return { ... }` 暴露，而 `return` 在 setup 函数体末尾、所有 await 之后；`withAsyncContext` 保证每个 await 前后 `currentInstance` 被正确恢复（[`packages/runtime-core/src/apiSetupHelpers.ts:522-542`](../../../vue/packages/runtime-core/src/apiSetupHelpers.ts#L522-L542)），所以 `await` 之后的 `getCurrentInstance()`、`inject`、生命周期注册仍然有效。

### 九 类型解析：能力边界，别陷进去

`resolveType.ts` 是 2284 行的迷你类型求值器（本树比提示词里的 1256 行更长，是提示词的旧数字）。入口与边界：

- `resolveTypeElements`（[`resolveType.ts:172`](../../../vue/packages/compiler-sfc/src/script/resolveType.ts#L172)）：类型节点求值成 `{ props, calls }`，只处理「对象形状」——`TSTypeLiteral`/接口/别名/交叉/联合/`Pick`/`Omit` 等内置工具类型（[`resolveType.ts:213-320`](../../../vue/packages/compiler-sfc/src/script/resolveType.ts#L213-L320)）；`@vue-ignore` 可让成员被跳过（[`resolveType.ts:196-212`](../../../vue/packages/compiler-sfc/src/script/resolveType.ts#L196-L212)）。`inferRuntimeType`（[`resolveType.ts:1678`](../../../vue/packages/compiler-sfc/src/script/resolveType.ts#L1678)）再做「类型 → 运行时构造器名」投影，不认识就返回 `UNKNOWN_TYPE`。
- `registerTS`（[`resolveType.ts:903`](../../../vue/packages/compiler-sfc/src/script/resolveType.ts#L903)）注入 TS 加载器；只有**跨文件**解析才真用到 TS 编译器 API——`resolveFS` 拿 `ts.sys`（`:927-939`），tsconfig 走 `ts.parseJsonConfigFileContent`（`:1205`）。`fileToScope`（`:1256`）与 `invalidateTypeCache`（`:1240`）管理 scope/tsconfig 缓存（`.json` 变更时连带清 `extendedConfigCache`）。
- 报错面：`Unresolvable type reference or unsupported built-in utility type`（`:281`）、`Unresolvable type: <NodeType>`（`:326`）、`Failed to resolve element type from target type`（`:599`）、`Unsupported computed key in type referenced by a macro`（`:346`）。

边界一句话：**它只做「结构到运行时声明」的一次性投影，不做类型检查**。泛型会被实例化（`createGenericScope`，[`resolveType.ts:486`](../../../vue/packages/compiler-sfc/src/script/resolveType.ts#L486)）、索引类型在有限情形可解（[`resolveType.ts:656`](../../../vue/packages/compiler-sfc/src/script/resolveType.ts#L656) 报「索引类型转有限键失败」），但条件类型/映射类型的复杂组合会直接落到 unknown 或报错。

### ⑩ 样式：scoped 的三类深选择器与 cssVars

`compileStyle`/`compileStyleAsync`（[`compileStyle.ts:70`](../../../vue/packages/compiler-sfc/src/compileStyle.ts#L70)/`:79`）都转调 `doCompileStyle`（[`compileStyle.ts:88`](../../../vue/packages/compiler-sfc/src/compileStyle.ts#L88)）。插件顺序在 [`compileStyle.ts:113-141`](../../../vue/packages/compiler-sfc/src/compileStyle.ts#L113-L141)：**cssVars 恒在最前**（`unshift`，`:114`）→ 可选 `trim`（`:115-117`）→ 可选 scoped（`:118-120`）→ 可选 `postcss-modules`（`:121-141`，且必须 async，`:128-132`）。`id` 归一成 `shortId`/`longId`（[`compileStyle.ts:110-111`](../../../vue/packages/compiler-sfc/src/compileStyle.ts#L110-L111)），与 `compileTemplate` 里 `data-v-` 前缀的处理一致（[`compileTemplate.ts:204-205`](../../../vue/packages/compiler-sfc/src/compileTemplate.ts#L204-L205)）。

scoped 插件本体 `scopedPlugin`（[`style/pluginScoped.ts:15`](../../../vue/packages/compiler-sfc/src/style/pluginScoped.ts#L15)）挂三个钩子：`Rule`→`processRule`（`:21-23`）、`AtRule`→keyframes 改名（`:24-29`，把 `@keyframes foo` 改成 `foo-<shortId>`）、`OnceExit`→把 `animation-name`/`animation` 声明里的旧名字替换掉（`:30-62`，注释明说「只对同一个 `<style>` 内的 keyframes 有效」）。

`processRule`（[`pluginScoped.ts:68`](../../../vue/packages/compiler-sfc/src/style/pluginScoped.ts#L68)）：已处理过的 rule 用 `WeakSet` 跳过（`:66`、`:69-77`），keyframes 子 rule 也跳过（`:70-74`），然后向上找父节点的 `__deep` 标记（`:78-86`）——这是「`:deep()` 内部再嵌套 rule 时不再注入 id」的机制。

`rewriteSelector`（[`pluginScoped.ts:94`](../../../vue/packages/compiler-sfc/src/style/pluginScoped.ts#L94)）的核心是「找到最后一个可挂载节点，把 `[data-v-xxx]` 插在它后面」（`:281-289` 选节点，`:327-340` 插入）。`::selection` 这类纯伪元素没有可挂节点，`node` 为 null 时插到最前（`:318-325` + `:327-340` 的注释）。

**三种深选择器写法，处理完全不同**：

| 写法 | 源码位置 | 处理 | 产物（实测，`__tests__/compileStyle.spec.ts` 内联快照） |
| --- | --- | --- | --- |
| `:deep(.foo)` / `::v-deep(.foo)`（函数式，推荐） | [`pluginScoped.ts:184-204`](../../../vue/packages/compiler-sfc/src/style/pluginScoped.ts#L184-L204) | 置 `rule.__deep = true`；把伪类的内层选择器搬出来、补一个空格 combinator、删掉伪类；`return false` 终止本轮扫描，因此本层**不注入 id** | `:deep(.foo){}` → `[data-v-test] .foo{}`（[`compileStyle.spec.ts:125-128`](../../../vue/packages/compiler-sfc/__tests__/compileStyle.spec.ts#L125-L128)）；`.baz .qux ::v-deep(.foo .bar)` → `.baz .qux[data-v-test] .foo .bar`（`:139-143`） |
| `::v-deep .foo`（当 combinator 用，已废弃） | [`pluginScoped.ts:205-218`](../../../vue/packages/compiler-sfc/src/style/pluginScoped.ts#L205-L218) | 无 `n.nodes`，只删伪类与其前的空格 combinator，并 warn「usage as a combinator has been deprecated」 | `::v-deep .foo{}` → `[data-v-test] .foo{}` + 警告（[`compileStyle.spec.ts:397-411`](../../../vue/packages/compiler-sfc/__tests__/compileStyle.spec.ts#L397-L411)） |
| `>>>`、`/deep/`（combinator，已废弃） | [`pluginScoped.ts:108-120`](../../../vue/packages/compiler-sfc/src/style/pluginScoped.ts#L108-L120) | 直接把 combinator 的 value 换成 `' '`，并 warn「the >>> and /deep/ combinators have been deprecated」 | `>>> .foo{}` → `[data-v-test] .foo{}` + 警告（[`compileStyle.spec.ts:414-431`](../../../vue/packages/compiler-sfc/__tests__/compileStyle.spec.ts#L414-L431)） |

`/deep/` 与 `>>>` 都只改 combinator，**不置 `__deep`**，所以它们只影响「空格的形式」，不影响 id 注入位置——产物恰好也是 `[data-v-test] .foo`，但成因与函数式 `:deep()` 不同。

另外三支：`:slotted()`/`::v-slotted()`（[`pluginScoped.ts:225-244`](../../../vue/packages/compiler-sfc/src/style/pluginScoped.ts#L225-L244)）搬出内层选择器、用 `<id>-s` 注入（`:328`），并 `shouldInject = false`；`:global()`/`::v-global()`（`:249-252`）替换成内层选择器、完全不注入 id（实测 `.baz .qux ::v-global(.foo .bar)` → `.foo .bar`，[`compileStyle.spec.ts:236-241`](../../../vue/packages/compiler-sfc/__tests__/compileStyle.spec.ts#L236-L241)）；`:is()`/`:where()` 逐分支递归并关掉本层注入（`:308-316`）；嵌套 CSS 用 `extractAndWrapNodes`（`:296-306`、`:408-423`）把裸声明包进 `&` rule。

**cssVars**：`parseCssVars`（[`style/cssVars.ts:66`](../../../vue/packages/compiler-sfc/src/style/cssVars.ts#L66)）用 `vBindRE`（`:64`）找 `v-bind(`，先用 `stripComments`（`:117`）去掉 `/* */` 与 `//` 注释（字符串与 `url()` 原样保留），再用 `lexBinding`（`:230`）做括号/引号配平，最后 `normalizeExpression` 去引号（`:53-62`）；产物存进 `descriptor.cssVars`（[`parse.ts:285`](../../../vue/packages/compiler-sfc/src/parse.ts#L285)）。`genCssVarsCode`（`:303`）把它变成 `_useCssVars(_ctx => ({...}))`（`:328`）：键名由 `genCssVarsFromList`（`:17`）生成，dev 是 `${id}-${escapedName}`（`:49`），prod 是 `hash(id + raw)` 且首字符是数字时补 `v`（`:42-44`）。关键一步是表达式要被 `processExpression` 过一遍并带 `bindingMetadata`（`:311-316`）——所以 `v-bind(size)` 在 `const size = ref(...)` 时生成 `(size.value)`、在 prop 上生成 `(__props.foo)`（实测 [`__tests__/cssVars.spec.ts:62-72`](../../../vue/packages/compiler-sfc/__tests__/cssVars.spec.ts#L62-L72)）。**这是 bindings 表的第二个消费者**。

注入只发生在 `<script setup>` 路径（[`compileScript.ts:822-839`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L822-L839)，SSR 下跳过）；纯 `<script>` 走 `genNormalScriptCssVarsCode`（[`cssVars.ts:333`](../../../vue/packages/compiler-sfc/src/style/cssVars.ts#L333)，改写 `__default__.setup` 包一层，`:340-347`），由 `processNormalScript` 调用（[`script/normalScript.ts:28-36`](../../../vue/packages/compiler-sfc/src/script/normalScript.ts#L28-L36)）。样式侧只负责把 `v-bind(x)` 换成 `var(--hash)`（`cssVarsPlugin`，[`cssVars.ts:273-299`](../../../vue/packages/compiler-sfc/src/style/cssVars.ts#L273-L299)，替换点 `:292`）；运行期消费方是 `useCssVars`（[`packages/runtime-dom/src/helpers/useCssVars.ts:21`](../../../vue/packages/runtime-dom/src/helpers/useCssVars.ts#L21)），非浏览器构建直接 return（`:25`），DOM 细节归 FLOW-06。

预处理器只有 5 个 key（`processors`，[`style/preprocessors.ts:153-161`](../../../vue/packages/compiler-sfc/src/style/preprocessors.ts#L153-L161)）：`less`/`sass`/`scss`/`styl`/`stylus`，靠 `preprocessCustomRequire` 或 `consolidate` 惰性加载；浏览器构建下没有自定义 require 直接抛错（[`compileStyle.ts:225-231`](../../../vue/packages/compiler-sfc/src/compileStyle.ts#L225-L231)）。

### ⑪ HMR：`hmrShouldReload` 只处理一种特殊情况

`hmrShouldReload`（[`parse.ts:435`](../../../vue/packages/compiler-sfc/src/parse.ts#L435)）只对 `<script setup lang="ts">`/`tsx` 生效（[`parse.ts:439-444`](../../../vue/packages/compiler-sfc/src/parse.ts#L439-L444)）：遍历上一次的 imports，若某个 import 之前 `isUsedInTemplate === false`、按新模板算出来变成 true，就要求**整页 reload**（[`parse.ts:448-454`](../../../vue/packages/compiler-sfc/src/parse.ts#L448-L454)）——未使用的 import 在非 inline 模式下会被从 `return` 里剔除，模板变了必须重编译脚本才能加回去。注释明说「assumes the prev/next script are already identical」（[`parse.ts:430-434`](../../../vue/packages/compiler-sfc/src/parse.ts#L430-L434)）。它被挂成 descriptor 的闭包 `shouldForceReload`（[`parse.ts:140`](../../../vue/packages/compiler-sfc/src/parse.ts#L140)）。

`isImportUsed`（[`script/importUsageCheck.ts:27`](../../../vue/packages/compiler-sfc/src/script/importUsageCheck.ts#L27)）是判据：复用 `resolveTemplateAST`（`:78-84`）拿 AST，再 `walk` 收集组件标签（`camelize`/`capitalize` 两种形态，`:96-101`）、指令（`:106-108`）、`v-model` 简单标识符（`:111-123`）、`ref` 属性值（`:145-152`），带 `templateAnalysisCache`（`:40-43`）。同一份分析还供 `resolveTemplateVModelIdentifiers`（`:45`）给 6.1 段的 `const`→`let` 降级用（[`compileScript.ts:775-779`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L775-L779)）。

`compileScript` 另有两处搬移：`hoistNode`（[`compileScript.ts:232-249`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L232-L249)）把 import 与 TS 类型声明搬到 setup 外（`:324-393`、`:695-707`），`hoistStatic && isAllLiteral` 时连字面量常量也搬（`:630-633`；`hoistStatic` 只在没有普通 `<script>` 时开启，`:181`）；import 去重靠 `ctx.userImports`（`:352-388`）。`parseCache`/`templateAnalysisCache`/`fileToScopeCache` 都走 `createCache`（[`cache.ts:3`](../../../vue/packages/compiler-sfc/src/cache.ts#L3)），浏览器构建退化成普通 `Map`（`:6-9`）。

## 4. 关键数据结构 / SFCDescriptor 模型

`SFCDescriptor`（[`packages/compiler-sfc/src/parse.ts:72-96`](../../../vue/packages/compiler-sfc/src/parse.ts#L72-L96)）：

| 字段 | 行 | 含义 |
| --- | --- | --- |
| `filename` | [`parse.ts:73`](../../../vue/packages/compiler-sfc/src/parse.ts#L73) | 默认 `anonymous.vue`（[`parse.ts:23`](../../../vue/packages/compiler-sfc/src/parse.ts#L23)），也用于 `__name` 推断（[`compileScript.ts:1019-1024`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L1019-L1024)）与 sourcemap 的 `file` |
| `source` | [`parse.ts:74`](../../../vue/packages/compiler-sfc/src/parse.ts#L74) | 整份 `.vue` 原文；`compileScript` 的 MagicString 直接包它（[`context.ts:24`](../../../vue/packages/compiler-sfc/src/script/context.ts#L24)） |
| `template` | [`parse.ts:75`](../../../vue/packages/compiler-sfc/src/parse.ts#L75) | `SFCTemplateBlock \| null`；有 `src` 时不设 `ast`（[`parse.ts:175-177`](../../../vue/packages/compiler-sfc/src/parse.ts#L175-L177)） |
| `script` | [`parse.ts:76`](../../../vue/packages/compiler-sfc/src/parse.ts#L76) | 普通 `<script>`，`SFCScriptBlock \| null` |
| `scriptSetup` | [`parse.ts:77`](../../../vue/packages/compiler-sfc/src/parse.ts#L77) | `<script setup>`，与上者互斥地各存一块 |
| `styles` | [`parse.ts:78`](../../../vue/packages/compiler-sfc/src/parse.ts#L78) | `SFCStyleBlock[]`，可多个；`scoped`/`module` 在 `createBlock` 里解析（[`parse.ts:339-344`](../../../vue/packages/compiler-sfc/src/parse.ts#L339-L344)） |
| `customBlocks` | [`parse.ts:79`](../../../vue/packages/compiler-sfc/src/parse.ts#L79) | `<i18n>` 等自定义块（[`parse.ts:221-223`](../../../vue/packages/compiler-sfc/src/parse.ts#L221-L223)） |
| `cssVars` | [`parse.ts:80`](../../../vue/packages/compiler-sfc/src/parse.ts#L80) | `v-bind()` 变量名数组，由 `parseCssVars` 填充（[`parse.ts:285`](../../../vue/packages/compiler-sfc/src/parse.ts#L285)） |
| `slotted` | [`parse.ts:85`](../../../vue/packages/compiler-sfc/src/parse.ts#L85) | 是否用了 `:slotted()`，只是编译优化提示（[`parse.ts:288-291`](../../../vue/packages/compiler-sfc/src/parse.ts#L288-L291)） |
| `shouldForceReload` | [`parse.ts:95`](../../../vue/packages/compiler-sfc/src/parse.ts#L95) | 闭包，转发 `hmrShouldReload`（[`parse.ts:140`](../../../vue/packages/compiler-sfc/src/parse.ts#L140)） |

`SFCBlock`（[`parse.ts:35-43`](../../../vue/packages/compiler-sfc/src/parse.ts#L35-L43)）与三个子类型：

| 字段 | 行 | 含义 |
| --- | --- | --- |
| `type` | [`parse.ts:36`](../../../vue/packages/compiler-sfc/src/parse.ts#L36) | 标签名（`template`/`script`/`style`/自定义） |
| `content` | [`parse.ts:37`](../../../vue/packages/compiler-sfc/src/parse.ts#L37) | 块内容；`pad` 时含前缀填充（[`parse.ts:328-330`](../../../vue/packages/compiler-sfc/src/parse.ts#L328-L330)） |
| `attrs` | [`parse.ts:38`](../../../vue/packages/compiler-sfc/src/parse.ts#L38) | 静态属性表，无值属性为 `true`（[`parse.ts:334`](../../../vue/packages/compiler-sfc/src/parse.ts#L334)） |
| `loc` | [`parse.ts:39`](../../../vue/packages/compiler-sfc/src/parse.ts#L39) | 块**内容**的位置（来自 `node.innerLoc`，[`parse.ts:320`](../../../vue/packages/compiler-sfc/src/parse.ts#L320)） |
| `map` | [`parse.ts:40`](../../../vue/packages/compiler-sfc/src/parse.ts#L40) | 块级 line-only sourcemap（[`parse.ts:268`](../../../vue/packages/compiler-sfc/src/parse.ts#L268)） |
| `lang` / `src` | [`parse.ts:41-42`](../../../vue/packages/compiler-sfc/src/parse.ts#L41-L42) | 预处理器语言 / 外链路径 |
| `ast` | [`parse.ts:47`](../../../vue/packages/compiler-sfc/src/parse.ts#L47) | 仅 `SFCTemplateBlock`：整份 SFC 的 `RootNode` 的 `children` 重建成 root（[`parse.ts:176`](../../../vue/packages/compiler-sfc/src/parse.ts#L176)） |
| `setup` / `bindings` / `imports` | [`parse.ts:52-54`](../../../vue/packages/compiler-sfc/src/parse.ts#L52-L54) | 仅 `SFCScriptBlock`：`setup` 属性值、`BindingMetadata`、`ImportBinding` 表 |
| `scriptAst` / `scriptSetupAst` / `warnings` / `deps` | [`parse.ts:55-63`](../../../vue/packages/compiler-sfc/src/parse.ts#L55-L63) | babel 产物、告警、类型依赖文件（给 HMR cache busting） |
| `scoped` / `module` | [`parse.ts:68-69`](../../../vue/packages/compiler-sfc/src/parse.ts#L68-L69) | 仅 `SFCStyleBlock` |

`BindingTypes`（[`packages/compiler-core/src/options.ts:113-157`](../../../vue/packages/compiler-core/src/options.ts#L113-L157)，**全部 10 个**）：

| 成员 | 值 | 行 | 谁产生 | 模板侧效果（inline） |
| --- | --- | --- | --- | --- |
| `DATA` | `data` | [`options.ts:117`](../../../vue/packages/compiler-core/src/options.ts#L117) | `analyzeScriptBindings` 的 `data()` 返回（[`analyzeScriptBindings.ts:89-94`](../../../vue/packages/compiler-sfc/src/script/analyzeScriptBindings.ts#L89-L94)） | `$${type}.x` |
| `PROPS` | `props` | [`options.ts:121`](../../../vue/packages/compiler-core/src/options.ts#L121) | `defineProps`（[`defineProps.ts:67`](../../../vue/packages/compiler-sfc/src/script/defineProps.ts#L67)/`:195`）、`defineModel` 的 prop 名（[`defineModel.ts:100`](../../../vue/packages/compiler-sfc/src/script/defineModel.ts#L100)） | `__props.x` |
| `PROPS_ALIASED` | `props-aliased` | [`options.ts:126`](../../../vue/packages/compiler-core/src/options.ts#L126) | 解构改名（[`definePropsDestructure.ts:48-52`](../../../vue/packages/compiler-sfc/src/script/definePropsDestructure.ts#L48-L52)） | 按 `__propsAliases` 反查 |
| `SETUP_LET` | `setup-let` | [`options.ts:130`](../../../vue/packages/compiler-core/src/options.ts#L130) | `let` 声明、`const` 非字面量（[`compileScript.ts:1207-1208`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L1207-L1208)）、v-model 降级（[`compileScript.ts:808`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L808)） | 读 `_unref`，写 `_isRef(...) ? .value=` |
| `SETUP_CONST` | `setup-const` | [`options.ts:136`](../../../vue/packages/compiler-core/src/options.ts#L136) | 函数/类声明、`vue` 导入、`defineSlots` 等（[`compileScript.ts:1186-1188`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L1186-L1188)） | 原样 |
| `SETUP_REACTIVE_CONST` | `setup-reactive-const` | [`options.ts:140`](../../../vue/packages/compiler-core/src/options.ts#L140) | `const x = reactive()`（[`compileScript.ts:1175-1179`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L1175-L1179)）、`const props = defineProps()`（`:1186-1188`）、`...rest`（[`definePropsDestructure.ts:89-90`](../../../vue/packages/compiler-sfc/src/script/definePropsDestructure.ts#L89-L90)） | 原样（不需 `unref`） |
| `SETUP_MAYBE_REF` | `setup-maybe-ref` | [`options.ts:144`](../../../vue/packages/compiler-core/src/options.ts#L144) | 可能是 ref 的 const、非 vue 导入（[`compileScript.ts:760-761`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L760-L761)/`1204-1206`） | `_unref(x)`；赋值时假定是 ref |
| `SETUP_REF` | `setup-ref` | [`options.ts:148`](../../../vue/packages/compiler-core/src/options.ts#L148) | `ref`/`computed`/`toRef`/`useTemplateRef`/`defineModel` 局部量（[`compileScript.ts:1189-1203`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L1189-L1203)） | `x.value` |
| `OPTIONS` | `options` | [`options.ts:152`](../../../vue/packages/compiler-core/src/options.ts#L152) | `inject`/`computed`/`methods`（[`analyzeScriptBindings.ts:51-69`](../../../vue/packages/compiler-sfc/src/script/analyzeScriptBindings.ts#L51-L69)） | `$${type}.x` |
| `LITERAL_CONST` | `literal-const` | [`options.ts:156`](../../../vue/packages/compiler-core/src/options.ts#L156) | 全字面量 const（[`compileScript.ts:1170-1174`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L1170-L1174)、`1222-1228`） | 原样，且可被 hoist |

`BindingMetadata` 还额外挂两个非枚举字段：`__isScriptSetup`（[`options.ts:162`](../../../vue/packages/compiler-core/src/options.ts#L162)，非 inline 模式在 `__returned__` 上定义，[`compileScript.ts:999-1008`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L999-L1008)，运行期用来禁止 Options API 改写 setup 绑定，见 [`componentPublicInstance.ts:447`](../../../vue/packages/runtime-core/src/componentPublicInstance.ts#L447)/`:577`）与 `__propsAliases`（[`options.ts:163`](../../../vue/packages/compiler-core/src/options.ts#L163)）。`ScriptCompileContext`（[`script/context.ts:14-151`](../../../vue/packages/compiler-sfc/src/script/context.ts#L14-L151)）是整条 compileScript 的共享状态：`s: MagicString`（`:24`）、`startOffset/endOffset`（`:25-27`）、`userImports`（`:32`）、9 个 `has*` 标志（`:35-42`）、props/emits/model/options 各自的声明槽（`:44-63`）、`bindingMetadata` + `helperImports` + `helper()`（`:66-71`）。

## 5. 排查手段

1. **先看切块对不对**：`parse(src, { pad: true })` 后打印 `descriptor`，检查 `template.content`/`scriptSetup.content` 是否含预期块、`cssVars` 是否为空、`errors[]` 里是否有重复块或 `<script setup src>` 提示（[`parse.ts:301`](../../../vue/packages/compiler-sfc/src/parse.ts#L301)、`:233-252`）。`pad` 前后对比可直接看 [`parse.spec.ts:123-180`](../../../vue/packages/compiler-sfc/__tests__/parse.spec.ts#L123-L180) 的期望：script 块补 `//\n`、style 补 `\n`。
2. **看宏有没有被识别**：在 `processDefineProps`（[`defineProps.ts:47`](../../../vue/packages/compiler-sfc/src/script/defineProps.ts#L47)）、`processDefineModel`（[`defineModel.ts:16`](../../../vue/packages/compiler-sfc/src/script/defineModel.ts#L16)）下断点；命中与否决定 `ctx.propsDecl`/`ctx.modelDecls` 是否为空——空则第 8/10 段不会生成 `props:`，现象是运行期控制台报「extraneous non-props attributes」。另一个快捷信号：产物里仍出现 `defineProps` 字样（实测断言就是这么查的，[`defineProps.spec.ts:25`](../../../vue/packages/compiler-sfc/__tests__/compileScript/defineProps.spec.ts#L25)）。
3. **看 bindings 判定**：在 `registerBinding`（[`compileScript.ts:1128`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L1128)）断点，或直接打印 `compileScript(...).bindings`。典型误判两种：模板里 ref 忘了 `.value`（bindings 被标成 `SETUP_CONST` 而非 `SETUP_REF`，查 `canNeverBeRef` 是否把初值当成了非 ref）、以及 props 被写成 `_ctx.foo`（`defineProps` 的键没进 `bindingMetadata`）。
4. **看模板侧到底加了什么前缀**：inline 模式在 [`compileScript.ts:944-961`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L944-L961) 调 `compileTemplate` 时把 `{ inline: true, isTS, bindingMetadata }` 塞进 `compilerOptions`；断在 `rewriteIdentifier`（[`transformExpression.ts:133`](../../../vue/packages/compiler-core/src/transforms/transformExpression.ts#L133)）能一次看清每个标识符的分支。非 inline 模式则看 `return { ... }` 的 getter 生成（[`compileScript.ts:915-935`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L915-L935)）。
5. **看样式重写**：`compileStyle({ source, filename, id: 'data-v-test', scoped: true })` 的 `code` 就是终态（[`compileStyle.spec.ts:9-27`](../../../vue/packages/compiler-sfc/__tests__/compileStyle.spec.ts#L9-L27) 的 `compileScoped` 就是这套最小调用）。`:deep()` 没生效时先看 `rule.__deep` 有没有被置上（[`pluginScoped.ts:185`](../../../vue/packages/compiler-sfc/src/style/pluginScoped.ts#L185)），再看注入点是否是 `node` 为 null 的伪元素分支（`:318-340`）。
6. **常见报错与它们的出处**（注意：**compiler-sfc 的宏错误没有 `ErrorCodes`**，`packages/compiler-sfc/src` 下 grep 不到任何 `ErrorCodes` 引用；它们统一由 `ScriptCompileContext.error` 抛普通 `Error`，前缀 `[@vue/compiler-sfc]`，[`context.ts:146-150`](../../../vue/packages/compiler-sfc/src/script/context.ts#L146-L150) + `generateError` 带 code frame [`context.ts:153-165`](../../../vue/packages/compiler-sfc/src/script/context.ts#L153-L165)）：

| 现象 | 报错文案（片段） | 出处 |
| --- | --- | --- |
| `<script setup>` 里写了 `export` | `cannot contain ES module exports` | [`compileScript.ts:687-692`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L687-L692) |
| 双块 lang 不一致 | `must have the same language type` | [`compileScript.ts:188-193`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L188-L193) |
| 没有 script 块 | `SFC contains no <script> tags` | [`compileScript.ts:197`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L197) |
| 宏引用了本地非字面量变量 | `cannot reference locally declared variables` | [`compileScript.ts:282-297`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L282-L297)（`ctx.error` 在 `:287`） |
| `<script setup src>` / `defineProps` 同时给类型和值 | `cannot use the "src" attribute` / `cannot accept both type and non-type arguments` | [`parse.ts:234-241`](../../../vue/packages/compiler-sfc/src/parse.ts#L234-L241)、`:243-250`、[`defineProps.ts:73-80`](../../../vue/packages/compiler-sfc/src/script/defineProps.ts#L73-L80) |
| `withDefaults` 配运行时声明 / 缺第二参 | `can only be used with type-based` / `The 2nd argument ... is required` | [`defineProps.ts:117-123`](../../../vue/packages/compiler-sfc/src/script/defineProps.ts#L117-L123)、`:133-135` |
| `defineOptions` 里声明 props/emits/expose/slots / `defineSlots` 带实参 | `cannot be used to declare ...` / `cannot accept arguments` | [`defineOptions.ts:61-84`](../../../vue/packages/compiler-sfc/src/script/defineOptions.ts#L61-L84)、[`defineSlots.ts:20-22`](../../../vue/packages/compiler-sfc/src/script/defineSlots.ts#L20-L22) |
| 解构 props 被赋值 | `Cannot assign to destructured props as they are readonly` | [`definePropsDestructure.ts:265-270`](../../../vue/packages/compiler-sfc/src/script/definePropsDestructure.ts#L265-L270) |
| 模板 `v-model` 绑到 const / prop | `v-model cannot be used on a const binding` / `... on a prop ...` | `ErrorCodes.X_V_MODEL_ON_CONST`（[`errors.ts:180`](../../../vue/packages/compiler-core/src/errors.ts#L180)，抛出点 [`transforms/vModel.ts:56`](../../../vue/packages/compiler-core/src/transforms/vModel.ts#L56)）、`X_V_MODEL_ON_PROPS`（[`errors.ts:179`](../../../vue/packages/compiler-core/src/errors.ts#L179)，抛出点 `:47`） |
| 模板里用了 `this`（`<script setup>`） | **没有编译期错误**；dev 运行期 warn `was accessed via 'this'. Avoid using 'this' in templates` | [`packages/runtime-core/src/componentRenderUtils.ts:87-96`](../../../vue/packages/runtime-core/src/componentRenderUtils.ts#L87-L96) |

7. **本树没有 `node_modules`，禁止 `pnpm install`**：想确认产物形态，只有两条路——(a) 读 `packages/compiler-sfc/__tests__/` 里已提交的 `toMatch` 断言与 `__snapshots__/*.snap`（本文所有「实测」都来自这里）；(b) 按源码**手工推演并显式标注「推演，未实际运行」**。不要伪造输出。

## 6. 与其他流程的衔接

**H-TPL-TO-COMPILE（in ← FLOW-03）**：`compileTemplate` 完全不自己解析，`doCompileTemplate`（[`compileTemplate.ts:160`](../../../vue/packages/compiler-sfc/src/compileTemplate.ts#L160)）先决定资源 transform 列表（[`compileTemplate.ts:182-191`](../../../vue/packages/compiler-sfc/src/compileTemplate.ts#L182-L191)，默认 `transformAssetUrl` + `transformSrcset`，配置为 `false` 则整体关闭），再选编译器（[`compileTemplate.ts:207-208`](../../../vue/packages/compiler-sfc/src/compileTemplate.ts#L207-L208)，`ssr` 时用 `CompilerSSR`），然后调 `resolveTemplateAST`（[`template/resolveTemplateAST.ts:15`](../../../vue/packages/compiler-sfc/src/template/resolveTemplateAST.ts#L15)）决定能否复用 descriptor 的 AST：**只有 AST 已被 transform 过（`transformed` 为 true，[`packages/compiler-core/src/ast.ts:117`](../../../vue/packages/compiler-core/src/ast.ts#L117)）才重新 parse**（[`resolveTemplateAST.ts:24-26`](../../../vue/packages/compiler-sfc/src/template/resolveTemplateAST.ts#L24-L26)），否则原样返回；用户传了自定义 compiler 时也强制丢弃 AST（[`compileTemplate.ts:210-214`](../../../vue/packages/compiler-sfc/src/compileTemplate.ts#L210-L214)）。真正的调用点是 [`compileTemplate.ts:223-244`](../../../vue/packages/compiler-sfc/src/compileTemplate.ts#L223-L244)：`mode:'module'`、`prefixIdentifiers:true`、`hoistStatic:true`、`cacheHandlers:true`、`scopeId: scoped ? 'data-v-xxx' : undefined`、`slotted`、`sourceMap:true`、`hmr: !isProd`，并把自己的 `nodeTransforms` 拼在用户 transform 前面（`:237`）。后果与 FLOW-03 的结论一致：SFC 产物必为 ESM 的 `export function render`，`with(_ctx)` 分支不存在。最后 `inMap && !inAST` 时合并两层 map（[`compileTemplate.ts:249-256`](../../../vue/packages/compiler-sfc/src/compileTemplate.ts#L249-L256) → `mapLines` `:273`），错误位置也按偏移回填（`patchErrors` `:326-344`）。

**H-SFC-TO-COMPONENT（out → FLOW-05）**：交接物是四样东西——① `setup()` 函数体（[`compileScript.ts:1045-1083`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L1045-L1083) 包裹，签名固定 `__props` + 可选 `{ expose: __expose, emit: __emit }`，[`compileScript.ts:841-890`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L841-L890)）；② `bindings`（[`compileScript.ts:1118`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L1118) 返回，运行期用来建 setupState 并决定 `hasSetupBinding`，[`componentPublicInstance.ts:447`](../../../vue/packages/runtime-core/src/componentPublicInstance.ts#L447)）；③ `__isScriptSetup` 非枚举标记（[`compileScript.ts:1005`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L1005)，非 inline 时定义在 `__returned__` 上）；④ 组件选项（`props`/`emits`/`__name`/用户 `defineOptions`，[`compileScript.ts:1018-1039`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L1018-L1039)）。对端接法：`setupStatefulComponent`（[`packages/runtime-core/src/component.ts:833`](../../../vue/packages/runtime-core/src/component.ts#L833)）在 `:871-884` 取 `Component.setup` 并以 `[props, setupContext]` 调用；`setupContext` 只在 `setup.length > 1` 时创建（[`component.ts:874-876`](../../../vue/packages/runtime-core/src/component.ts#L874-L876)）——这正是为什么没用到 `emit`/`expose` 时编译器不生成第二个形参（[`compileScript.ts:881-890`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L881-L890) 的 `destructureElements`）。async setup 的分支在 [`component.ts:886-925`](../../../vue/packages/runtime-core/src/component.ts#L886-L925)（`asyncDep` + Suspense 警告）。`defineModel` 的 `_useModel` 与 `defineSlots` 的 `_useSlots` 也通过同一 `setup` 上下文生效（[`packages/runtime-core/src/helpers/useModel.ts:20`](../../../vue/packages/runtime-core/src/helpers/useModel.ts#L20)、[`apiSetupHelpers.ts:408`](../../../vue/packages/runtime-core/src/apiSetupHelpers.ts#L408)）。

**H-BUILD-ALL（in ← FLOW-09，广播）**：本文提到的 `__DEV__`/`__TEST__`/`__BROWSER__`/`__GLOBAL__`/`__ESM_BROWSER__` 分支（如 [`compileScript.ts:999`](../../../vue/packages/compiler-sfc/src/compileScript.ts#L999)、[`cssVars.ts:314`](../../../vue/packages/compiler-sfc/src/style/cssVars.ts#L314)、[`compileStyle.ts:123-127`](../../../vue/packages/compiler-sfc/src/compileStyle.ts#L123-L127)、[`cache.ts:7-9`](../../../vue/packages/compiler-sfc/src/cache.ts#L7-L9)）在产物里如何被替换、`@vue/compiler-sfc` 的 dist 与 `exports` 映射，以 FLOW-09 为准。

**与 FLOW-06 的弱衔接（只声明）**：样式侧产出 `var(--hash)` 与 `data-v-xxx` 属性名，`useCssVars` 的 DOM 落地（[`runtime-dom/src/helpers/useCssVars.ts:21`](../../../vue/packages/runtime-dom/src/helpers/useCssVars.ts#L21)）和 `setScopeId` 的宿主实现（[`packages/runtime-core/src/renderer.ts:778-818`](../../../vue/packages/runtime-core/src/renderer.ts#L778-L818)）归 FLOW-06/FLOW-04；本文只保证编译产物与它们的契约一致。

## 7. 锚点表

| 符号 | 文件:行号 | 作用 |
| --- | --- | --- |
| `parse` | [packages/compiler-sfc/src/parse.ts:107](../../../vue/packages/compiler-sfc/src/parse.ts#L107) | SFC 切块总入口 |
| `SFCDescriptor` | [packages/compiler-sfc/src/parse.ts:72](../../../vue/packages/compiler-sfc/src/parse.ts#L72) | 切块结果模型 |
| `SFCBlock` | [packages/compiler-sfc/src/parse.ts:35](../../../vue/packages/compiler-sfc/src/parse.ts#L35) | 块基类（content/attrs/loc/map/lang/src） |
| `SFCScriptBlock` | [packages/compiler-sfc/src/parse.ts:50](../../../vue/packages/compiler-sfc/src/parse.ts#L50) | script 块扩展（setup/bindings/imports/ast） |
| `parseCache` | [packages/compiler-sfc/src/parse.ts:103](../../../vue/packages/compiler-sfc/src/parse.ts#L103) | parse 结果缓存（key 由 genCacheKey 生成） |
| `hmrShouldReload` | [packages/compiler-sfc/src/parse.ts:435](../../../vue/packages/compiler-sfc/src/parse.ts#L435) | 仅 ts setup 的 import 使用状态翻转 → 强制 reload |
| `compileTemplate` | [packages/compiler-sfc/src/compileTemplate.ts:105](../../../vue/packages/compiler-sfc/src/compileTemplate.ts#L105) | 模板编译入口（含预处理器分支） |
| `doCompileTemplate` | [packages/compiler-sfc/src/compileTemplate.ts:160](../../../vue/packages/compiler-sfc/src/compileTemplate.ts#L160) | 组编译选项并调 compiler.compile |
| `resolveTemplateAST` | [packages/compiler-sfc/src/template/resolveTemplateAST.ts:15](../../../vue/packages/compiler-sfc/src/template/resolveTemplateAST.ts#L15) | 决定复用还是重解析模板 AST |
| `transformAssetUrl` | [packages/compiler-sfc/src/template/transformAssetUrl.ts:98](../../../vue/packages/compiler-sfc/src/template/transformAssetUrl.ts#L98) | `src` 相对路径转 import |
| `transformSrcset` | [packages/compiler-sfc/src/template/transformSrcset.ts:40](../../../vue/packages/compiler-sfc/src/template/transformSrcset.ts#L40) | `srcset` 多候选转 import |
| `compileScript` | [packages/compiler-sfc/src/compileScript.ts:168](../../../vue/packages/compiler-sfc/src/compileScript.ts#L168) | `<script setup>` 重写总入口 |
| `MACROS` | [packages/compiler-sfc/src/compileScript.ts:153](../../../vue/packages/compiler-sfc/src/compileScript.ts#L153) | 7 个宏的白名单 |
| `hoistNode` | [packages/compiler-sfc/src/compileScript.ts:232](../../../vue/packages/compiler-sfc/src/compileScript.ts#L232) | 语句搬到 setup 外 |
| `registerUserImport` | [packages/compiler-sfc/src/compileScript.ts:251](../../../vue/packages/compiler-sfc/src/compileScript.ts#L251) | 记录 import 并做模板使用检查 |
| `checkInvalidScopeReference` | [packages/compiler-sfc/src/compileScript.ts:282](../../../vue/packages/compiler-sfc/src/compileScript.ts#L282) | 宏实参不得引用 setup 局部变量 |
| `registerBinding` | [packages/compiler-sfc/src/compileScript.ts:1128](../../../vue/packages/compiler-sfc/src/compileScript.ts#L1128) | 写入 bindings 表的最小单元 |
| `walkDeclaration` | [packages/compiler-sfc/src/compileScript.ts:1136](../../../vue/packages/compiler-sfc/src/compileScript.ts#L1136) | 声明 → BindingTypes 的判定链 |
| `canNeverBeRef` | [packages/compiler-sfc/src/compileScript.ts:1315](../../../vue/packages/compiler-sfc/src/compileScript.ts#L1315) | 「永远不可能是 ref」的初值判定 |
| `mergeSourceMaps` | [packages/compiler-sfc/src/compileScript.ts:1380](../../../vue/packages/compiler-sfc/src/compileScript.ts#L1380) | inline 模式脚本+模板 map 合并 |
| `ScriptCompileContext` | [packages/compiler-sfc/src/script/context.ts:14](../../../vue/packages/compiler-sfc/src/script/context.ts#L14) | 全流程共享状态（MagicString/offset/宏槽位） |
| `processDefineProps` | [packages/compiler-sfc/src/script/defineProps.ts:47](../../../vue/packages/compiler-sfc/src/script/defineProps.ts#L47) | defineProps 识别与登记 |
| `genRuntimeProps` | [packages/compiler-sfc/src/script/defineProps.ts:141](../../../vue/packages/compiler-sfc/src/script/defineProps.ts#L141) | props 声明代码生成（含 mergeModels） |
| `extractRuntimeProps` | [packages/compiler-sfc/src/script/defineProps.ts:179](../../../vue/packages/compiler-sfc/src/script/defineProps.ts#L179) | 类型声明 → 运行时 props |
| `processDefineEmits` | [packages/compiler-sfc/src/script/defineEmits.ts:19](../../../vue/packages/compiler-sfc/src/script/defineEmits.ts#L19) | defineEmits 识别 |
| `genRuntimeEmits` | [packages/compiler-sfc/src/script/defineEmits.ts:48](../../../vue/packages/compiler-sfc/src/script/defineEmits.ts#L48) | emits 数组生成 + update:xxx 追加 |
| `extractRuntimeEmits` | [packages/compiler-sfc/src/script/defineEmits.ts:73](../../../vue/packages/compiler-sfc/src/script/defineEmits.ts#L73) | 类型写法 → emit 名字集合 |
| `processDefineModel` | [packages/compiler-sfc/src/script/defineModel.ts:16](../../../vue/packages/compiler-sfc/src/script/defineModel.ts#L16) | defineModel 识别、useModel 改写 |
| `genModelProps` | [packages/compiler-sfc/src/script/defineModel.ts:121](../../../vue/packages/compiler-sfc/src/script/defineModel.ts#L121) | model prop + Modifiers prop 生成 |
| `processPropsDestructure` | [packages/compiler-sfc/src/script/definePropsDestructure.ts:30](../../../vue/packages/compiler-sfc/src/script/definePropsDestructure.ts#L30) | 解构登记（PROPS_ALIASED/rest） |
| `transformDestructuredProps` | [packages/compiler-sfc/src/script/definePropsDestructure.ts:101](../../../vue/packages/compiler-sfc/src/script/definePropsDestructure.ts#L101) | 解构 → `__props.x` 的 AST 级改写 |
| `rewriteId` | [packages/compiler-sfc/src/script/definePropsDestructure.ts:243](../../../vue/packages/compiler-sfc/src/script/definePropsDestructure.ts#L243) | 单标识符改写 + 只读/简写特判 |
| `resolveTypeElements` | [packages/compiler-sfc/src/script/resolveType.ts:172](../../../vue/packages/compiler-sfc/src/script/resolveType.ts#L172) | 类型节点 → `{props,calls}` |
| `inferRuntimeType` | [packages/compiler-sfc/src/script/resolveType.ts:1678](../../../vue/packages/compiler-sfc/src/script/resolveType.ts#L1678) | 类型 → 运行时构造器名数组 |
| `registerTS` | [packages/compiler-sfc/src/script/resolveType.ts:903](../../../vue/packages/compiler-sfc/src/script/resolveType.ts#L903) | 注入 TS 加载器 |
| `invalidateTypeCache` | [packages/compiler-sfc/src/script/resolveType.ts:1240](../../../vue/packages/compiler-sfc/src/script/resolveType.ts#L1240) | HMR 时清类型/tsconfig 缓存 |
| `analyzeScriptBindings` | [packages/compiler-sfc/src/script/analyzeScriptBindings.ts:15](../../../vue/packages/compiler-sfc/src/script/analyzeScriptBindings.ts#L15) | 普通 `<script>` 的 options 绑定分析 |
| `isImportUsed` | [packages/compiler-sfc/src/script/importUsageCheck.ts:27](../../../vue/packages/compiler-sfc/src/script/importUsageCheck.ts#L27) | import 是否被模板使用 |
| `resolveTemplateVModelIdentifiers` | [packages/compiler-sfc/src/script/importUsageCheck.ts:45](../../../vue/packages/compiler-sfc/src/script/importUsageCheck.ts#L45) | 收集 v-model 的简单标识符 |
| `processAwait` | [packages/compiler-sfc/src/script/topLevelAwait.ts:37](../../../vue/packages/compiler-sfc/src/script/topLevelAwait.ts#L37) | await → withAsyncContext 括号序列 |
| `BindingTypes` | [packages/compiler-core/src/options.ts:113](../../../vue/packages/compiler-core/src/options.ts#L113) | 10 个绑定类型的枚举 |
| `transformExpression` | [packages/compiler-core/src/transforms/transformExpression.ts:49](../../../vue/packages/compiler-core/src/transforms/transformExpression.ts#L49) | 模板表达式前缀改写入口 |
| `processExpression` | [packages/compiler-core/src/transforms/transformExpression.ts:105](../../../vue/packages/compiler-core/src/transforms/transformExpression.ts#L105) | bindings → `.value`/`__props` 的实际分支 |
| `compileStyle` | [packages/compiler-sfc/src/compileStyle.ts:70](../../../vue/packages/compiler-sfc/src/compileStyle.ts#L70) | 样式同步编译入口 |
| `compileStyleAsync` | [packages/compiler-sfc/src/compileStyle.ts:79](../../../vue/packages/compiler-sfc/src/compileStyle.ts#L79) | 异步入口（modules 必需） |
| `doCompileStyle` | [packages/compiler-sfc/src/compileStyle.ts:88](../../../vue/packages/compiler-sfc/src/compileStyle.ts#L88) | postcss 插件链装配与执行 |
| `scopedPlugin` | [packages/compiler-sfc/src/style/pluginScoped.ts:15](../../../vue/packages/compiler-sfc/src/style/pluginScoped.ts#L15) | scoped 插件（Rule/AtRule/OnceExit） |
| `processRule` | [packages/compiler-sfc/src/style/pluginScoped.ts:68](../../../vue/packages/compiler-sfc/src/style/pluginScoped.ts#L68) | 去重、keyframes 跳过、deep 继承 |
| `rewriteSelector` | [packages/compiler-sfc/src/style/pluginScoped.ts:94](../../../vue/packages/compiler-sfc/src/style/pluginScoped.ts#L94) | `[data-v]` 注入与五类伪类分派 |
| `isDeepSelector` | [packages/compiler-sfc/src/style/pluginScoped.ts:347](../../../vue/packages/compiler-sfc/src/style/pluginScoped.ts#L347) | 递归识别 `:deep`/`::v-deep` |
| `genCssVarsFromList` | [packages/compiler-sfc/src/style/cssVars.ts:17](../../../vue/packages/compiler-sfc/src/style/cssVars.ts#L17) | `v-bind` 变量 → 对象字面量 |
| `parseCssVars` | [packages/compiler-sfc/src/style/cssVars.ts:66](../../../vue/packages/compiler-sfc/src/style/cssVars.ts#L66) | 扫 `<style>` 收集 v-bind 变量 |
| `cssVarsPlugin` | [packages/compiler-sfc/src/style/cssVars.ts:273](../../../vue/packages/compiler-sfc/src/style/cssVars.ts#L273) | `v-bind(x)` → `var(--hash)` |
| `genCssVarsCode` | [packages/compiler-sfc/src/style/cssVars.ts:303](../../../vue/packages/compiler-sfc/src/style/cssVars.ts#L303) | `_useCssVars(_ctx => ({...}))` 生成 |
| `processors` | [packages/compiler-sfc/src/style/preprocessors.ts:155](../../../vue/packages/compiler-sfc/src/style/preprocessors.ts#L155) | 5 个预处理器映射 |
| `useModel` | [packages/runtime-core/src/helpers/useModel.ts:20](../../../vue/packages/runtime-core/src/helpers/useModel.ts#L20) | defineModel 的运行期实现 |
| `mergeModels` | [packages/runtime-core/src/apiSetupHelpers.ts:474](../../../vue/packages/runtime-core/src/apiSetupHelpers.ts#L474) | props/emits 与 model 声明合并 |
| `mergeDefaults` | [packages/runtime-core/src/apiSetupHelpers.ts:443](../../../vue/packages/runtime-core/src/apiSetupHelpers.ts#L443) | 动态默认值合并 |
| `createPropsRestProxy` | [packages/runtime-core/src/apiSetupHelpers.ts:488](../../../vue/packages/runtime-core/src/apiSetupHelpers.ts#L488) | 解构 rest 的运行期代理 |
| `withAsyncContext` | [packages/runtime-core/src/apiSetupHelpers.ts:522](../../../vue/packages/runtime-core/src/apiSetupHelpers.ts#L522) | await 前后恢复 currentInstance |
| `useCssVars` | [packages/runtime-dom/src/helpers/useCssVars.ts:21](../../../vue/packages/runtime-dom/src/helpers/useCssVars.ts#L21) | cssVars 的 DOM 落地 |
| `setupStatefulComponent` | [packages/runtime-core/src/component.ts:833](../../../vue/packages/runtime-core/src/component.ts#L833) | 消费 setup()/bindings 的入口 |
| `X_V_MODEL_ON_CONST` | [packages/compiler-core/src/errors.ts:180](../../../vue/packages/compiler-core/src/errors.ts#L180) | v-model 绑 const 的错误文案 |
| `X_V_MODEL_ON_PROPS` | [packages/compiler-core/src/errors.ts:179](../../../vue/packages/compiler-core/src/errors.ts#L179) | v-model 绑 prop 的错误文案 |
| `stateInSFCRootTagName` | [packages/compiler-core/src/tokenizer.ts:602](../../../vue/packages/compiler-core/src/tokenizer.ts#L602) | SFC 根级非 template 标签转 RAWTEXT |
| `innerLoc` | [packages/compiler-core/src/ast.ts:134](../../../vue/packages/compiler-core/src/ast.ts#L134) | SFC 根级元素的块内容位置 |
