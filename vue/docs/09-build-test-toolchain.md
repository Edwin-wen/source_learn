---
doc_id: FLOW-09
title: 构建 / 产物矩阵 / 编译期开关 / 测试工具链
owner: vue-build
status: done
confidence: high
repo: /home/edwin/SourceCode/vue
version: 3.5.47
commit: 5cef53d1a8de26cde91e4d2ee0ac26104875679e
scope_in:  ["scripts/build.js", "scripts/dev.js", "rollup.config.js 的 7 个 outputConfigs 与 __DEV__/__FEATURE_*__ 替换", "scripts/aliases.js", "vitest.config.ts 的 project 划分", "packages/*/package.json 的 buildOptions 与 exports", "rollup.dts.config.js 与 tsconfig.build.json", "scripts/inline-enums.js", "vue-compat 构建差异"]
scope_out: ["任何运行时代码语义", "实际执行构建或测试"]

entry_anchor: "run @ scripts/build.js:85"
exit_anchor:  "checkSize @ scripts/build.js:222"

handoff:
  - peer: FLOW-01
    direction: out
    anchor_id: "H-BUILD-ALL"
    from: "reactivity 的 dist 产物名与 __DEV__ 替换后的死分支"
    to: "FLOW-01 判断生产构建里 effect.ts 的 dev 断言是否还在"
  - peer: FLOW-02
    direction: out
    anchor_id: "H-BUILD-ALL"
    from: "runtime-core 的 sideEffects:false 与 treeshake 配置"
    to: "FLOW-02 判断导入是否产生副作用"
  - peer: FLOW-03
    direction: out
    anchor_id: "H-BUILD-ALL"
    from: "compiler-core/dom 的 compat:true 与 __COMPAT__ 取值"
    to: "FLOW-03 判断 transformFilter 是否被编入"
  - peer: FLOW-04
    direction: out
    anchor_id: "H-BUILD-ALL"
    from: "vue.runtime.esm-bundler.js 与 vue.esm-bundler.js 的入口差异"
    to: "FLOW-04 判断运行时是否带 compiler"
  - peer: FLOW-05
    direction: out
    anchor_id: "H-BUILD-ALL"
    from: "__FEATURE_OPTIONS_API__ 与 __FEATURE_SUSPENSE__ 的编译期取值"
    to: "FLOW-05 判断 Options API / Suspense 代码是否保留"
  - peer: FLOW-06
    direction: out
    anchor_id: "H-BUILD-ALL"
    from: "__BROWSER__ 取值与 global/esm-browser 产物形态"
    to: "FLOW-06 判断 runtime-dom 的浏览器分支编译结果"
  - peer: FLOW-07
    direction: out
    anchor_id: "H-BUILD-ALL"
    from: "compiler-sfc 的 prod:false / enableNonBrowserBranches"
    to: "FLOW-07 判断 SFC 编译器的可执行形态"
  - peer: FLOW-08
    direction: out
    anchor_id: "H-BUILD-ALL"
    from: "server-renderer 的 __SSR__ 与 hydration mismatch 开关"
    to: "FLOW-08 判断 mismatch 报错代码是否保留"

open_questions:
  - "环境变量覆盖（rollup.config.js:210）只改 esbuild define 那一份表，replace 插件在 plugins 数组中更靠前，同一标识符两处冲突时谁胜出未实测"
  - "esm-bundler-runtime / esm-browser-runtime 走 src/runtime.ts 入口仅由 rollup.config.js:159 的正则推出，仓库内无文字说明"
  - "vue-compat 是否产出 dist/vue.d.ts：rollup.dts.config.js:25 以 temp/packages/<pkg> 为输入，tsconfig.build.json:13 含 vue-compat/src，两者能否对上未实测"
  - "packages-private/template-explorer 被 scripts/utils.js:24 无条件 concat 进 targets，其 env:development 与 --size 的交互未实测"
  - "prod 产物里 if (false) 分支究竟由 rollup treeshake 还是 swc compress 消除，未跑构建无法确定性归因"
---
## 1. 一句话总览

`pnpm build` 就是 `node scripts/build.js`（[`package.json:8`](../../../vue/package.json#L8)）→ `parseArgs` 解析 targets 与
`-f -d -p -t -s --size`（[`scripts/build.js:34`](../../../vue/scripts/build.js#L34)）→ `fuzzyMatchTarget` 把位置参数变包名
（[`scripts/utils.js:31`](../../../vue/scripts/utils.js#L31)）→ 每包一个 `rollup -c --environment TARGET:...` 子进程
（[`scripts/build.js:181`](../../../vue/scripts/build.js#L181)）→ `createConfig`（[`rollup.config.js:125`](../../../vue/rollup.config.js#L125)）按 7 个 `outputConfigs` 键
（[`rollup.config.js:58`](../../../vue/rollup.config.js#L58)）各产一份 dist，用 esbuild `define`（[`rollup.config.js:338`](../../../vue/rollup.config.js#L338)）与
`@rollup/plugin-replace`（[`rollup.config.js:251`](../../../vue/rollup.config.js#L251)）把 `__DEV__`/`__FEATURE_*__`/`__COMPAT__`
钉死或留给下游 bundler → `checkSize`（[`scripts/build.js:222`](../../../vue/scripts/build.js#L222)）报 gzip/brotli 体积。

## 2. 时序图

```mermaid
sequenceDiagram
    autonumber
    participant B as "scripts/build.js"
    participant T as "scripts/utils.js"
    participant R as "rollup.config.js"
    participant D as "packages/dist"

    Note over B: "pnpm build 即 node scripts/build.js package.json:8"
    B->>B: "parseArgs 34 得到 values 与 positionals"
    B->>T: "scanEnums 87 写 temp/enum.json"
    B->>T: "fuzzyMatchTarget 90 得到 resolvedTargets"
    B->>B: "buildAll 119 经 runParallel 131 铺开"
    loop 每 target 一子进程 并发取 cpus
        B->>R: "rollup -c --environment TARGET,NODE_ENV,FORMATS 181"
        R->>R: "createConfig 125 取 outputConfigs[format]"
        R->>R: "resolveDefine 170 与 resolveReplace 222 注入常量"
        R->>D: "写 name.format.js 必要时再写 .prod.js"
    end
    B->>B: "checkAllSizes 206 转 checkSize 222 再 checkFileSize 235"
```

同一条链上「编译期常量 → 构建后代码」的三条路径互不相同：

```mermaid
flowchart LR
    A["if (__DEV__) { initDev() }"] -->|"rollup.config.js:205 硬写 false"| B["if (false) ..."]
    B -->|"treeshake 349 与 swc compress 379"| C["整段消失"]
    D["__FEATURE_OPTIONS_API__ ? fn : i.type"] -->|"esm-bundler 保留成标识符 192"| E["__VUE_OPTIONS_API__ ? fn : i.type"]
    E -->|"使用者 define 成 false"| F["折叠成 i.type fn 变孤儿"]
    G["if (__COMPAT__) 整块"] -->|"188 取自 buildOptions.compat 139"| H["非 compat 得 if (false) compat 得 if (true)"]
```

## 3. 分阶段详解

### 3.1 命令入口与参数

`parseArgs`（[`scripts/build.js:34`](../../../vue/scripts/build.js#L34)）的选项除 `--size` 外都只影响传给 rollup 的环境变量：
`-f`（[`scripts/build.js:37`](../../../vue/scripts/build.js#L37)）变 `FORMATS`（[`scripts/build.js:190`](../../../vue/scripts/build.js#L190)）并覆盖
`buildOptions.formats`（[`rollup.config.js:97`](../../../vue/rollup.config.js#L97)）；`-d`（[`scripts/build.js:41`](../../../vue/scripts/build.js#L41)）令
`env='development'`（[`scripts/build.js:179`](../../../vue/scripts/build.js#L179)）；`-p`（[`scripts/build.js:45`](../../../vue/scripts/build.js#L45)）传 `PROD_ONLY:true`
（[`scripts/build.js:191`](../../../vue/scripts/build.js#L191)）使 `packageConfigs` 初值为空（[`rollup.config.js:98`](../../../vue/rollup.config.js#L98)）；`-t`
（[`scripts/build.js:49`](../../../vue/scripts/build.js#L49)）串跑 `build-dts`（[`scripts/build.js:95`](../../../vue/scripts/build.js#L95)）；`-s`（[`scripts/build.js:53`](../../../vue/scripts/build.js#L53)）
→ `SOURCE_MAP:true`（[`scripts/build.js:192`](../../../vue/scripts/build.js#L192)）→ `output.sourcemap`（[`rollup.config.js:150`](../../../vue/rollup.config.js#L150)）；
`--size`（[`scripts/build.js:64`](../../../vue/scripts/build.js#L64)）建 `temp/size`（[`scripts/build.js:86`](../../../vue/scripts/build.js#L86)）并落 json
（[`scripts/build.js:253`](../../../vue/scripts/build.js#L253)）；`-a`（[`scripts/build.js:60`](../../../vue/scripts/build.js#L60)）作 `includeAllMatching`
（[`scripts/build.js:90`](../../../vue/scripts/build.js#L90)）。

位置参数是**正则片段**不是包名：`target.match(partialTarget)`（[`scripts/utils.js:36`](../../../vue/scripts/utils.js#L36)），不加
`-a` 时每片段只取首个命中（[`scripts/utils.js:38`](../../../vue/scripts/utils.js#L38)）；候选集来自 `readdirSync('packages')` 并
剔掉「无 package.json」与「private 且无 buildOptions」（[`scripts/utils.js:19`](../../../vue/scripts/utils.js#L19)），再
`concat('template-explorer')`（[`scripts/utils.js:24`](../../../vue/scripts/utils.js#L24)）——`runtime-test` 因此不在可构建集里。
`run`（[`scripts/build.js:85`](../../../vue/scripts/build.js#L85)）编排：`scanEnums()`（[`scripts/build.js:87`](../../../vue/scripts/build.js#L87)）→ `buildAll`
（[`scripts/build.js:92`](../../../vue/scripts/build.js#L92)）→ `checkAllSizes`（[`scripts/build.js:93`](../../../vue/scripts/build.js#L93)）→ 可选 dts，`finally` 必删
缓存（[`scripts/build.js:110`](../../../vue/scripts/build.js#L110)）。`buildAll`（[`scripts/build.js:119`](../../../vue/scripts/build.js#L119)）把 `cpus().length` 交给
`runParallel`（[`scripts/build.js:131`](../../../vue/scripts/build.js#L131)）用 `Promise.race` 卡窗口（[`scripts/build.js:146`](../../../vue/scripts/build.js#L146)）。
`build`（[`scripts/build.js:160`](../../../vue/scripts/build.js#L160)）定位 `packages/` 或 `packages-private/`
（[`scripts/build.js:161`](../../../vue/scripts/build.js#L161)），**未指定 `-f` 时先删整个 dist**（[`scripts/build.js:173`](../../../vue/scripts/build.js#L173)，带 `-f`
反而不删），再算 `env`（包级优先，否则 `-d` 用 development、默认 production，
[`scripts/build.js:178`](../../../vue/scripts/build.js#L178)）——所以裸跑 `pnpm build` 同时产 dev 与 `.prod.js`。

### 3.2 包与 format 矩阵

**任务书的「8 种 format」要纠正为 7 个键**：`outputConfigs`（[`rollup.config.js:58`](../../../vue/rollup.config.js#L58)）只有 7 个
format，`PackageFormat` typedef 同样 7 个（[`rollup.config.js:24`](../../../vue/rollup.config.js#L24)）；`iife` 不是独立 format，
只是 `global`（[`rollup.config.js:73`](../../../vue/rollup.config.js#L73)）与 `global-runtime`（[`rollup.config.js:86`](../../../vue/rollup.config.js#L86)）的底层
`output.format`——逐 format 取值见 4.1 表。`packageFormats = inlineFormats ||
packageOptions.formats || defaultFormats`（`[rollup.config.js:97](../../../vue/rollup.config.js#L97)`），兜底
`['esm-bundler','cjs']`（[`rollup.config.js:91`](../../../vue/rollup.config.js#L91)）；`NODE_ENV === 'production'`
（[`rollup.config.js:102`](../../../vue/rollup.config.js#L102)）时给 `cjs` 追加 `createProductionConfig`（[`rollup.config.js:107`](../../../vue/rollup.config.js#L107)）、
给 `global|esm-browser` 及其 `-runtime` 追加 `createMinifiedConfig`
（[`rollup.config.js:110`](../../../vue/rollup.config.js#L110)），`prod === false` 的包跳过（[`rollup.config.js:104`](../../../vue/rollup.config.js#L104)）。

`createConfig` 的 8 个布尔开关（[`rollup.config.js:131`](../../../vue/rollup.config.js#L131)–[`rollup.config.js:142`](../../../vue/rollup.config.js#L142)）里只有三个需要
单独解释：① `isProductionBuild`（[`rollup.config.js:131`](../../../vue/rollup.config.js#L131)）认「`.prod.js` 文件名」或
「`__DEV__='false'`」，是唯一不由 format 名决定的开关，故 `createProductionConfig`
（[`rollup.config.js:355`](../../../vue/rollup.config.js#L355)）与 `createMinifiedConfig`（[`rollup.config.js:362`](../../../vue/rollup.config.js#L362)）不必传参，靠改名就
把 `__DEV__` 变 false；② `isBundlerESMBuild` 的正则 `/esm-bundler/` **也命中
`esm-bundler-runtime`**（[`rollup.config.js:133`](../../../vue/rollup.config.js#L133)），所以 runtime 变体同样保留 `NODE_ENV` 表达式
与 `__VUE_OPTIONS_API__` 形态；③ `isBrowserBuild` 要求未开 `enableNonBrowserBranches`
（[`rollup.config.js:140`](../../../vue/rollup.config.js#L140)），故 `cjs` 的 `__BROWSER__` 是 false。入口由 format 末尾是否 `-runtime`
决定（[`rollup.config.js:159`](../../../vue/rollup.config.js#L159)）；compat 的 ESM 形态换 `esm-index.ts`/`esm-runtime.ts`
（[`rollup.config.js:164`](../../../vue/rollup.config.js#L164)），因 compat 要 default 与 named 并存、非 ESM 目标下 rollup 会报错，故
`output.exports='auto'`（[`rollup.config.js:146`](../../../vue/rollup.config.js#L146)）。

### 3.3 常量注入：define 与 replace 两层

`resolveDefine`（[`rollup.config.js:170`](../../../vue/rollup.config.js#L170)）喂 esbuild `define`（[`rollup.config.js:338`](../../../vue/rollup.config.js#L338)）；
`resolveReplace`（[`rollup.config.js:222`](../../../vue/rollup.config.js#L222)）喂 replace 插件（[`rollup.config.js:251`](../../../vue/rollup.config.js#L251)），顺序
replace 在前、esbuild 在后（[`rollup.config.js:332`](../../../vue/rollup.config.js#L332)）。分工：`__DEV__` **不在**
`resolveDefine` 初始表（[`rollup.config.js:172`](../../../vue/rollup.config.js#L172)–[`rollup.config.js:201`](../../../vue/rollup.config.js#L201)），只在非 bundler 构建
补进去（[`rollup.config.js:205`](../../../vue/rollup.config.js#L205)），bundler 构建由 `resolveReplace` 写成
`!!(process.env.NODE_ENV !== 'production')`（[`rollup.config.js:237`](../../../vue/rollup.config.js#L237)）交给下游折叠；其余
`__BROWSER__`/`__GLOBAL__`/`__ESM_BUNDLER__`/`__ESM_BROWSER__`/`__CJS__`/`__SSR__`/
`__COMPAT__` 与四个 feature flag 当场取字符串（[`rollup.config.js:178`](../../../vue/rollup.config.js#L178)–[`rollup.config.js:200`](../../../vue/rollup.config.js#L200)），
其中三个 feature flag 在 bundler 构建换成 `__VUE_OPTIONS_API__`（[`rollup.config.js:192`](../../../vue/rollup.config.js#L192)）、
`__VUE_PROD_DEVTOOLS__`（[`rollup.config.js:195`](../../../vue/rollup.config.js#L195)）、`__VUE_PROD_HYDRATION_MISMATCH_DETAILS__`
（[`rollup.config.js:198`](../../../vue/rollup.config.js#L198)），非 bundler 硬编码 `true`/`false`/`false`，而 `__FEATURE_SUSPENSE__`
永远 `true`（[`rollup.config.js:191`](../../../vue/rollup.config.js#L191)）。每个键可被同名环境变量覆盖（[`rollup.config.js:210`](../../../vue/rollup.config.js#L210)）；
浏览器生产构建给错误工厂加 `/*@__PURE__*/`（[`rollup.config.js:227`](../../../vue/rollup.config.js#L227)–[`rollup.config.js:230`](../../../vue/rollup.config.js#L230)），
`esm-browser` 另抹掉 `process.env`/`process.platform`/`process.stdout`
（[`rollup.config.js:244`](../../../vue/rollup.config.js#L244)–[`rollup.config.js:246`](../../../vue/rollup.config.js#L246)）。

**`__DEV__` 三层何时各自生效**（必答问题 3）：① replace/define 在**构建时**把多数 format 的
取值钉死成字面量；② `process.env.NODE_ENV` 表达式只在 **esm-bundler 产物**里幸存，等使用者
打包才折叠；③ `isProductionBuild`（[`rollup.config.js:131`](../../../vue/rollup.config.js#L131)）是**配置期**判据，决定这次写出
`true` 还是 `false`。三者是「配置期决定 → 构建期写入 → 使用期折叠」的串联。

`inline-enums.js` 是注入链的第三块（必答问题 7）：`scanEnums`（[`scripts/inline-enums.js:45`](../../../vue/scripts/inline-enums.js#L45)）
用 `git grep 'export enum'`（[`scripts/inline-enums.js:52`](../../../vue/scripts/inline-enums.js#L52)）扫全仓、解析成员值（含 `1 << 2`，
[`scripts/inline-enums.js:121`](../../../vue/scripts/inline-enums.js#L121)），得 `名称.成员 → 字面值` 的 `defines`
（[`scripts/inline-enums.js:48`](../../../vue/scripts/inline-enums.js#L48)）缓存到 `temp/enum.json`（[`scripts/inline-enums.js:33`](../../../vue/scripts/inline-enums.js#L33)）；
`inlineEnums`（[`scripts/inline-enums.js:219`](../../../vue/scripts/inline-enums.js#L219)）返回 [插件, defines]：插件把 `export enum` 重写成
对象字面量（[`scripts/inline-enums.js:250`](../../../vue/scripts/inline-enums.js#L250)，数值枚举补反向映射 [`scripts/inline-enums.js:258`](../../../vue/scripts/inline-enums.js#L258)），
defines 并入 replace（[`rollup.config.js:223`](../../../vue/rollup.config.js#L223)），于是 `ShapeFlags.ELEMENT` 构建时直接变 `1`。动机在
文件头：const enum 出过问题（#1228），改用普通 enum 再自己内联
（[`scripts/inline-enums.js:4`](../../../vue/scripts/inline-enums.js#L4)–[`scripts/inline-enums.js:9`](../../../vue/scripts/inline-enums.js#L9)）；ESLint 配套禁止该写法
（[`eslint.config.js:10`](../../../vue/eslint.config.js#L10)、[`eslint.config.js:13`](../../../vue/eslint.config.js#L13)）。

### 3.4 产物命名、exports 映射与 d.ts

dev 文件名固定 `dist/<name>.<format>.js`（[`rollup.config.js:60`](../../../vue/rollup.config.js#L60)、[`rollup.config.js:64`](../../../vue/rollup.config.js#L64)、
[`rollup.config.js:68`](../../../vue/rollup.config.js#L68)、[`rollup.config.js:72`](../../../vue/rollup.config.js#L72)），runtime 三种多一段 `.runtime.`
（[`rollup.config.js:77`](../../../vue/rollup.config.js#L77)、[`rollup.config.js:81`](../../../vue/rollup.config.js#L81)、[`rollup.config.js:85`](../../../vue/rollup.config.js#L85)）。生产变体两种拼法：
`createProductionConfig` 拼 `<name>.<format>.prod.js`（[`rollup.config.js:357`](../../../vue/rollup.config.js#L357)）、
`createMinifiedConfig` 换后缀再挂 swc minify（[`rollup.config.js:366`](../../../vue/rollup.config.js#L366)、[`rollup.config.js:374`](../../../vue/rollup.config.js#L374)），
两者都必须与 `checkSize` 读的路径对齐（[`scripts/build.js:224`](../../../vue/scripts/build.js#L224)、[`scripts/build.js:226`](../../../vue/scripts/build.js#L226)）。
`output.name` 只在 global 构建设（[`rollup.config.js:156`](../../../vue/rollup.config.js#L156)，vue 是 `Vue`，
[`packages/vue/package.json:73`](../../../vue/packages/vue/package.json#L73)），否则 iife 挂不到全局。

`build-dts` 是两步串联（[`package.json:9`](../../../vue/package.json#L9)）：`tsc -p tsconfig.build.json --noCheck` 后接
`rollup -c rollup.dts.config.js`。**为什么必须单独一趟**（必答问题 6）：打包器只擦除类型不产
声明，tsc 又只能按文件产一堆 `temp/packages/*/src/*.d.ts`，无法合并成单文件；于是
`rollup-plugin-dts`（[`rollup.dts.config.js:6`](../../../vue/rollup.dts.config.js#L6)）把 `temp/packages/<pkg>/src/index.d.ts`
（[`rollup.dts.config.js:25`](../../../vue/rollup.dts.config.js#L25)）合成 `packages/<pkg>/dist/<pkg>.d.ts`
（[`rollup.dts.config.js:27`](../../../vue/rollup.dts.config.js#L27)）。`--noCheck` 能省检查靠 [`tsconfig.json:28`](../../../vue/tsconfig.json#L28) 的
`isolatedDeclarations`；[`tsconfig.build.json:6`](../../../vue/tsconfig.build.json#L6) 的 `emitDeclarationOnly` 保证只出声明，白名单在
[`tsconfig.build.json:10`](../../../vue/tsconfig.build.json#L10)–[`tsconfig.build.json:23`](../../../vue/tsconfig.build.json#L23)。合成后 `patchTypes`
（[`rollup.dts.config.js:56`](../../../vue/rollup.dts.config.js#L56)）把 `export { A, B }` 改成 inline `export`
（[`rollup.dts.config.js:83`](../../../vue/rollup.dts.config.js#L83)）并从大 export 块删同名 specifier（[`rollup.dts.config.js:149`](../../../vue/rollup.dts.config.js#L149)），
否则 vitepress 的 `defineComponent` 会报「inferred type cannot be named」。`copyMts`
（[`rollup.dts.config.js:196`](../../../vue/rollup.dts.config.js#L196)）只在 `pkg === 'vue'` 时挂（[`rollup.dts.config.js:30`](../../../vue/rollup.dts.config.js#L30)），复制出
`vue.d.mts`（[`rollup.dts.config.js:201`](../../../vue/rollup.dts.config.js#L201)），因为 Node ESM 与 CJS 要两份声明才能都拿到类型。

### 3.5 测试矩阵

`define`（[`vitest.config.ts:6`](../../../vue/vitest.config.ts#L6)）把构建期常量改成测试值：`__DEV__: true`
（[`vitest.config.ts:7`](../../../vue/vitest.config.ts#L7)）、`__TEST__: true`（[`vitest.config.ts:8`](../../../vue/vitest.config.ts#L8)）、`__BROWSER__: false`
（[`vitest.config.ts:10`](../../../vue/vitest.config.ts#L10)）、`__CJS__`/`__SSR__`/`__COMPAT__` 皆 true
（[`vitest.config.ts:14`](../../../vue/vitest.config.ts#L14)、[`vitest.config.ts:15`](../../../vue/vitest.config.ts#L15)、[`vitest.config.ts:20`](../../../vue/vitest.config.ts#L20)）；`resolve.alias` 复用
`entries`（[`vitest.config.ts:23`](../../../vue/vitest.config.ts#L23)）。`projects`（[`vitest.config.ts:51`](../../../vue/vitest.config.ts#L51)）是 5 个命名 project，
每个 `extends: true`，根配置本身充当默认 project：

| project | 行号 | 环境 | 取舍 |
| --- | --- | --- | --- |
| `unit-jsdom` | [`vitest.config.ts:82`](../../../vue/vitest.config.ts#L82) | `jsdom`（[`vitest.config.ts:85`](../../../vue/vitest.config.ts#L85)） | include 恰是 `unit` 排掉的三包（[`vitest.config.ts:83`](../../../vue/vitest.config.ts#L83)），互补 |
| `e2e` | [`vitest.config.ts:91`](../../../vue/vitest.config.ts#L91) | `jsdom`（[`vitest.config.ts:92`](../../../vue/vitest.config.ts#L92)）+ `isolate:true`（[`vitest.config.ts:93`](../../../vue/vitest.config.ts#L93)） | 跑 `packages/vue/__tests__/e2e/*.spec.ts`（[`vitest.config.ts:94`](../../../vue/vitest.config.ts#L94)），排除两个 Transition 用例（[`vitest.config.ts:96`](../../../vue/vitest.config.ts#L96)） |
| `e2e-browser` | [`vitest.config.ts:107`](../../../vue/vitest.config.ts#L107) | playwright+chromium headless（[`vitest.config.ts:114`](../../../vue/vitest.config.ts#L114)） | 只跑那两个 Transition 用例（[`vitest.config.ts:109`](../../../vue/vitest.config.ts#L109)），`__BROWSER__` 局部改真（[`vitest.config.ts:104`](../../../vue/vitest.config.ts#L104)） |

`setupFiles` 指向 `scripts/setup-vitest.ts`（[`vitest.config.ts:28`](../../../vue/vitest.config.ts#L28)）：桩掉 jsdom 缺的
`MathMLElement`（[`scripts/setup-vitest.ts:14`](../../../vue/scripts/setup-vitest.ts#L14)），`expect.extend` 注册 `toHaveBeenWarned*`
（[`scripts/setup-vitest.ts:16`](../../../vue/scripts/setup-vitest.ts#L16)），`beforeEach` 把 `console.warn` 换成 spy
（[`scripts/setup-vitest.ts:84`](../../../vue/scripts/setup-vitest.ts#L84)），`afterEach` 反向断言「没有未被认领的警告」否则抛错
（[`scripts/setup-vitest.ts:90`](../../../vue/scripts/setup-vitest.ts#L90)）。coverage 用 v8（[`vitest.config.ts:33`](../../../vue/vitest.config.ts#L33)），排除 compat 包、
`vue/src/dev.ts`、`vue/src/runtime.ts`、profiling/featureFlags/customFormatter、
hydrationStrategies 与 Transition 组件（[`vitest.config.ts:36`](../../../vue/vitest.config.ts#L36)–[`vitest.config.ts:47`](../../../vue/vitest.config.ts#L47)）。

### 3.6 aliases、catalog 与「为什么跑不起来」

`resolveEntryForPkg` 把 `@vue/<pkg>` 解析到 `packages/<pkg>/src/index.ts`
（[`scripts/aliases.js:7`](../../../vue/scripts/aliases.js#L7)、[`scripts/aliases.js:10`](../../../vue/scripts/aliases.js#L10)）。**为什么指向 src 而不是 dist**
（必答问题 9）：测试要在**未构建**状态下跑（本树连 `node_modules` 与 `packages/*/dist` 都没
有）；rollup 也用同一份映射（[`rollup.config.js:328`](../../../vue/rollup.config.js#L328)），打包时把 `@vue/shared` 编进产物而非
外部化一个不存在的 dist。`entries` 先手写 4 条特例（[`scripts/aliases.js:16`](../../../vue/scripts/aliases.js#L16)）：`vue`、
`vue/compiler-sfc`、`vue/server-renderer`、`@vue/compat`，因为包名与目录名不一致
（`vue-compat` 目录对 `@vue/compat`，[`scripts/aliases.js:20`](../../../vue/scripts/aliases.js#L20)），其余由循环补齐
（[`scripts/aliases.js:25`](../../../vue/scripts/aliases.js#L25)）。`nonSrcPackages`（[`scripts/aliases.js:23`](../../../vue/scripts/aliases.js#L23)）排掉
`sfc-playground`/`template-explorer`/`dts-test`：三者都不是发布包，前两个入口是 `src/main.ts`
不是 `src/index.ts`，`dts-test` 只有类型文件、没有 `src/index.ts`，硬映射会指向不存在的路径
（它们其实在 `packages-private/` 下，`dirs` 取自 `readdirSync('../packages')`
[`scripts/aliases.js:13`](../../../vue/scripts/aliases.js#L13)，故该表是防御性的）。私有包都不发布：`template-explorer` 显式写
`env: "development"`（[`packages-private/template-explorer/package.json:10`](../../../vue/packages-private/template-explorer/package.json#L10)）与
`enableNonBrowserBranches: true`，并被 [`scripts/utils.js:24`](../../../vue/scripts/utils.js#L24) 强塞进 targets；
`dts-test`/`dts-built-test` 由 `test-dts-only` 用两个独立 tsconfig 跑（[`package.json:23`](../../../vue/package.json#L23)）。

**`catalog:` 对「读依赖版本」的影响**（必答问题 5）：[`pnpm-workspace.yaml:5`](../../../vue/pnpm-workspace.yaml#L5) 集中声明版本，如
`@babel/parser: ^7.29.12`（[`pnpm-workspace.yaml:6`](../../../vue/pnpm-workspace.yaml#L6)），各包只写 `"catalog:"`
（[`packages/compiler-core/package.json:49`](../../../vue/packages/compiler-core/package.json#L49)），所以 package.json 里永远是字符串 `catalog:`、
读不到版本号；真实版本要看 [`pnpm-workspace.yaml:6`](../../../vue/pnpm-workspace.yaml#L6) 的 range，或 [`pnpm-lock.yaml:187`](../../../vue/pnpm-lock.yaml#L187) 解析后的
`specifier: ^7.29.12`（[`pnpm-lock.yaml:188`](../../../vue/pnpm-lock.yaml#L188)）与 `version: 7.29.12`（[`pnpm-lock.yaml:189`](../../../vue/pnpm-lock.yaml#L189)）。
同文件另有 `allowBuilds` 白名单（[`pnpm-workspace.yaml:15`](../../../vue/pnpm-workspace.yaml#L15)，含 `@swc/core`/`esbuild`/
`puppeteer`）、`minimumReleaseAge: 1440`（[`pnpm-workspace.yaml:33`](../../../vue/pnpm-workspace.yaml#L33)）配
`minimumReleaseAgeExclude`（[`pnpm-workspace.yaml:36`](../../../vue/pnpm-workspace.yaml#L36)）、`trustPolicy: no-downgrade`
（[`pnpm-workspace.yaml:35`](../../../vue/pnpm-workspace.yaml#L35)）与 `dedupePeers`（[`pnpm-workspace.yaml:23`](../../../vue/pnpm-workspace.yaml#L23)）。

本仓库**没有 `node_modules`**（实测 `ls node_modules` 不存在），也没有 `temp/` 与
`packages/*/dist`，三者都在 `.gitignore:3`、`.gitignore:5`、`.gitignore:1`。一条 `pnpm install`
会（必答问题 12）：① `preinstall` 跑 `npx only-allow pnpm`（[`package.json:45`](../../../vue/package.json#L45)）；② 按
[`pnpm-workspace.yaml:1`](../../../vue/pnpm-workspace.yaml#L1) 建 workspace 软链；③ 把 `catalog:` 解析成真实版本
（[`pnpm-workspace.yaml:5`](../../../vue/pnpm-workspace.yaml#L5)）并按 `minimumReleaseAge`（[`pnpm-workspace.yaml:33`](../../../vue/pnpm-workspace.yaml#L33)）拦新版本；④ 对
`allowBuilds` 白名单跑安装脚本（[`pnpm-workspace.yaml:15`](../../../vue/pnpm-workspace.yaml#L15)），其中 `puppeteer` 下 Chromium、
`@swc/core`/`esbuild` 下平台二进制；⑤ `postinstall` 跑 `simple-git-hooks`（[`package.json:46`](../../../vue/package.json#L46)）
写 `.git/hooks`；⑥ 可能重写 `pnpm-lock.yaml`（[`pnpm-lock.yaml:2`](../../../vue/pnpm-lock.yaml#L2) 声明 `lockfileVersion:
'9.0'`）。**所以本任务禁止执行**：它写 `node_modules/`、改 lock、动 `.git/hooks`、下数百 MB
二进制，且不可干净回滚。

## 4. 关键数据结构 / 产物矩阵

### 4.1 产物矩阵（7 个 format，以 `rollup.config.js` 实际值为准）

文件名以 `vue` 为例（前缀取 `buildOptions.filename || basename`，[`rollup.config.js:47`](../../../vue/rollup.config.js#L47)）；
「表达式」表示该值被原样写进产物、等下游 bundler 折叠。

| format | 定义行 | output.format | 产物文件 | 入口 | 含编译器 | `__DEV__` | `__BROWSER__` | `__SSR__` | 生产变体 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `esm-bundler` | [`rollup.config.js:59`](../../../vue/rollup.config.js#L59) | `es`（[`rollup.config.js:61`](../../../vue/rollup.config.js#L61)） | `dist/vue.esm-bundler.js` | `src/index.ts`（[`rollup.config.js:159`](../../../vue/rollup.config.js#L159)） | 是 | 表达式 `!!(process.env.NODE_ENV !== 'production')`（[`rollup.config.js:237`](../../../vue/rollup.config.js#L237)） | true | true | 无，交给使用者 bundler |
| `esm-browser` | [`rollup.config.js:63`](../../../vue/rollup.config.js#L63) | `es`（[`rollup.config.js:65`](../../../vue/rollup.config.js#L65)） | `dist/vue.esm-browser.js` | `src/index.ts` | 是 | 硬写（[`rollup.config.js:205`](../../../vue/rollup.config.js#L205)） | true | true | `vue.esm-browser.prod.js`（[`rollup.config.js:110`](../../../vue/rollup.config.js#L110)） |
| `esm-bundler-runtime` | [`rollup.config.js:76`](../../../vue/rollup.config.js#L76) | `es`（[`rollup.config.js:78`](../../../vue/rollup.config.js#L78)） | `dist/vue.runtime.esm-bundler.js` | `src/runtime.ts` | 否 | 同上表达式 | true | true | 无 |
| `esm-browser-runtime` | [`rollup.config.js:80`](../../../vue/rollup.config.js#L80) | `es`（[`rollup.config.js:82`](../../../vue/rollup.config.js#L82)） | `dist/vue.runtime.esm-browser.js` | `src/runtime.ts` | 否 | 硬写 | true | true | `vue.runtime.esm-browser.prod.js` |
| `cjs` | [`rollup.config.js:67`](../../../vue/rollup.config.js#L67) | `cjs`（[`rollup.config.js:69`](../../../vue/rollup.config.js#L69)） | `dist/vue.cjs.js` | `src/index.ts` | 是 | 硬写 | **false**（[`rollup.config.js:140`](../../../vue/rollup.config.js#L140)） | true | `vue.cjs.prod.js`（[`rollup.config.js:357`](../../../vue/rollup.config.js#L357)，**不压缩**） |
| `global` | [`rollup.config.js:71`](../../../vue/rollup.config.js#L71) | `iife`（[`rollup.config.js:73`](../../../vue/rollup.config.js#L73)） | `dist/vue.global.js` | `src/index.ts` | 是 | 硬写 | true | **false**（[`rollup.config.js:185`](../../../vue/rollup.config.js#L185)） | `vue.global.prod.js`（[`rollup.config.js:366`](../../../vue/rollup.config.js#L366) + swc） |
| `global-runtime` | [`rollup.config.js:84`](../../../vue/rollup.config.js#L84) | `iife`（[`rollup.config.js:86`](../../../vue/rollup.config.js#L86)） | `dist/vue.runtime.global.js` | `src/runtime.ts` | 否 | 硬写 | true | false | `vue.runtime.global.prod.js` |

三条读表要点：`iife` 不是第 8 个 format（[`rollup.config.js:24`](../../../vue/rollup.config.js#L24) 的 typedef 无 `iife`），它只出现
在 `output.format` 列；只有 `compat: true` 的包才有 `__COMPAT__: true`
（[`rollup.config.js:188`](../../../vue/rollup.config.js#L188)）；`__SSR__` 只有 global 系为 false（[`rollup.config.js:185`](../../../vue/rollup.config.js#L185)）。

### 4.2 `buildOptions` 字段 → rollup 变量 → exports

| 字段 | 读取处 | 对应变量 | 与 exports 的关系 |
| --- | --- | --- | --- |
| `name` | [`rollup.config.js:156`](../../../vue/rollup.config.js#L156) | `output.name`（仅 global/iife） | 决定 `window.Vue`，exports 不体现 |
| `formats` | [`rollup.config.js:97`](../../../vue/rollup.config.js#L97) | `packageFormats` | exports 里每个路径都必须是某 format 的产物 |
| `compat` | [`rollup.config.js:139`](../../../vue/rollup.config.js#L139) | `__COMPAT__`（[`rollup.config.js:188`](../../../vue/rollup.config.js#L188)） | compat 包 `exports:'auto'`（[`rollup.config.js:146`](../../../vue/rollup.config.js#L146)） |
| `prod` | [`rollup.config.js:104`](../../../vue/rollup.config.js#L104) | 是否追加 `.prod.js` | `prod:false` 的包 exports 里不能出现 `.prod.js` |
| `env` | [`scripts/build.js:178`](../../../vue/scripts/build.js#L178) | 传给 rollup 的 `NODE_ENV` | 决定是否追加生产配置（[`rollup.config.js:102`](../../../vue/rollup.config.js#L102)） |

三个包对照（必答问题 4）：**vue** 要全部 7 个 format（[`packages/vue/package.json:74`](../../../vue/packages/vue/package.json#L74)），故
exports 同时出现 `vue.runtime.esm-bundler.js`（[`packages/vue/package.json:24`](../../../vue/packages/vue/package.json#L24)）与
`vue.cjs.prod.js`/`vue.cjs.js`（[`packages/vue/package.json:29`](../../../vue/packages/vue/package.json#L29)），`unpkg` 指 `vue.global.js`
（[`packages/vue/package.json:8`](../../../vue/packages/vue/package.json#L8)）。**compiler-core** 只要 `esm-bundler`+`cjs`
（[`packages/compiler-core/package.json:29`](../../../vue/packages/compiler-core/package.json#L29)）且 `compat: true`
（[`packages/compiler-core/package.json:28`](../../../vue/packages/compiler-core/package.json#L28)），没有 global 产物，exports 只有 `module`
（[`packages/compiler-core/package.json:20`](../../../vue/packages/compiler-core/package.json#L20)）与 node 的 dev/prod 两个 cjs
（[`packages/compiler-core/package.json:16`](../../../vue/packages/compiler-core/package.json#L16)）。**compiler-sfc** 只要 `cjs`+`esm-browser`
（[`packages/compiler-sfc/package.json:23`](../../../vue/packages/compiler-sfc/package.json#L23)），`prod: false`（[`packages/compiler-sfc/package.json:27`](../../../vue/packages/compiler-sfc/package.json#L27)）
故永无 `.prod.js`；`enableNonBrowserBranches: true`
（[`packages/compiler-sfc/package.json:28`](../../../vue/packages/compiler-sfc/package.json#L28)）让它即使 esm-browser 也保留 Node 分支，对应 exports 里
`node` 与 `module`/`import` 分流（[`packages/compiler-sfc/package.json:14`](../../../vue/packages/compiler-sfc/package.json#L14)）。

### 4.3 vue-compat 的四个入口

`compat: true`（[`packages/vue-compat/package.json:30`](../../../vue/packages/vue-compat/package.json#L30)）意味着 `__COMPAT__` 编译为 `true`，
所有 `if (__COMPAT__)` 块保留；`isCompatPackage`（[`rollup.config.js:138`](../../../vue/rollup.config.js#L138)）另触发两个特例：
`output.exports='auto'`（[`rollup.config.js:146`](../../../vue/rollup.config.js#L146)）与 ESM 换入口
（[`rollup.config.js:164`](../../../vue/rollup.config.js#L164)–[`rollup.config.js:167`](../../../vue/rollup.config.js#L167)）。

| 入口 | 何时被选 | 内容 |
| --- | --- | --- |
| `src/index.ts` | 非 ESM 的 full build（cjs/global） | 带 compiler：`registerRuntimeCompiler`（[`packages/vue-compat/src/index.ts:107`](../../../vue/packages/vue-compat/src/index.ts#L107)），`export default Vue`（[`packages/vue-compat/src/index.ts:112`](../../../vue/packages/vue-compat/src/index.ts#L112)） |
| `src/runtime.ts` | 非 ESM 的 runtime-only（global-runtime） | `Vue.compile` 只发警告（[`packages/vue-compat/src/runtime.ts:8`](../../../vue/packages/vue-compat/src/runtime.ts#L8)），不引 compiler |
| `src/esm-index.ts` | ESM full build | `export default` + `export *` + 单独导出 `configureCompat`（[`packages/vue-compat/src/esm-index.ts:3`](../../../vue/packages/vue-compat/src/esm-index.ts#L3)、[`packages/vue-compat/src/esm-index.ts:7`](../../../vue/packages/vue-compat/src/esm-index.ts#L7)） |
| `src/esm-runtime.ts` | ESM runtime-only | 同构薄壳（[`packages/vue-compat/src/esm-runtime.ts:3`](../../../vue/packages/vue-compat/src/esm-runtime.ts#L3)、[`packages/vue-compat/src/esm-runtime.ts:7`](../../../vue/packages/vue-compat/src/esm-runtime.ts#L7)） |

ESM 要拆 `esm-*` 的原因：非 ESM 目标下 rollup 会为 default 与 named 混用报错，于是把「双导出」
集中到 `esm-*` 壳（注释见 [`rollup.config.js:161`](../../../vue/rollup.config.js#L161)–[`rollup.config.js:163`](../../../vue/rollup.config.js#L163)）。**这个 `compat: true`
也是构建差异的根源**（必答问题 11）：它让 `__COMPAT__` 为真、`output.exports` 变 `auto`、ESM 换
入口，三件事共同保证 `@vue/compat` 既有 default 又有 named（`export { configureCompat }`）。

### 4.4 树摇实例（4 个，源码侧与配置侧都有锚点）

**实例 1：`__DEV__` 包裹的 dev 初始化。** [`packages/vue/src/index.ts:24`](../../../vue/packages/vue/src/index.ts#L24) 的
`if (__DEV__) { initDev() }`，`initDev`（[`packages/vue/src/dev.ts:3`](../../../vue/packages/vue/src/dev.ts#L3)）内部还要
`if (__BROWSER__)`（[`packages/vue/src/dev.ts:4`](../../../vue/packages/vue/src/dev.ts#L4)）才打 dev 提示。配置侧
`replacements.__DEV__ = String(!isProductionBuild)`（[`rollup.config.js:205`](../../../vue/rollup.config.js#L205)）写成 `false`，再由
`treeshake.moduleSideEffects = false`（[`rollup.config.js:349`](../../../vue/rollup.config.js#L349)、[`rollup.config.js:350`](../../../vue/rollup.config.js#L350)）与 swc
`compress`（[`rollup.config.js:379`](../../../vue/rollup.config.js#L379)）把 `if (false)` 整棵子树连同 `initDev` 引用删掉。
runtime-only 入口有同名块（[`packages/vue/src/runtime.ts:6`](../../../vue/packages/vue/src/runtime.ts#L6)），故该产物里同样搜不到。

**实例 2：`__FEATURE_OPTIONS_API__` 决定的 `$options`/`$watch`。**
[`packages/runtime-core/src/componentPublicInstance.ts:416`](../../../vue/packages/runtime-core/src/componentPublicInstance.ts#L416) 的
`$options: i => (__FEATURE_OPTIONS_API__ ? resolveMergedOptions(i) : i.type)` 与
[`packages/runtime-core/src/componentPublicInstance.ts:423`](../../../vue/packages/runtime-core/src/componentPublicInstance.ts#L423) 的 `$watch`（false 退化成 `NOOP`）。
配置侧非 bundler 硬编码 `true`（[`rollup.config.js:194`](../../../vue/rollup.config.js#L194)），cjs/global/esm-browser **不摇**；只有
bundler 构建换成标识符 `__VUE_OPTIONS_API__`（[`rollup.config.js:192`](../../../vue/rollup.config.js#L192)），等使用者定义成 false 后
三元折叠，`resolveMergedOptions`（[`packages/runtime-core/src/componentPublicInstance.ts:50`](../../../vue/packages/runtime-core/src/componentPublicInstance.ts#L50)）与
`instanceWatch`（[`packages/runtime-core/src/componentPublicInstance.ts:14`](../../../vue/packages/runtime-core/src/componentPublicInstance.ts#L14)）双双变孤儿被摇掉。
运行时兜底提示与「首屏 warn 让你配 flag」都在
[`packages/runtime-core/src/featureFlags.ts:11`](../../../vue/packages/runtime-core/src/featureFlags.ts#L11)、[`packages/runtime-core/src/featureFlags.ts:26`](../../../vue/packages/runtime-core/src/featureFlags.ts#L26)，
由 renderer 创建时调用（[`packages/runtime-core/src/renderer.ts:359`](../../../vue/packages/runtime-core/src/renderer.ts#L359)）。

**实例 3：`__COMPAT__` 包裹的 Vue 2 兼容层。** 最典型是
[`packages/runtime-core/src/componentOptions.ts:1037`](../../../vue/packages/runtime-core/src/componentOptions.ts#L1037)：
`if (__COMPAT__) { internalOptionMergeStrats.filters = mergeObjectOptions }`——普通构建里
`__COMPAT__` 为 `false`（[`rollup.config.js:188`](../../../vue/rollup.config.js#L188)，取自 `packageOptions.compat`
[`rollup.config.js:139`](../../../vue/rollup.config.js#L139)），整块删除，`filters` 策略与 `mergeObjectOptions` 一起消失。同类模块级块
还有 [`packages/runtime-core/src/componentPublicInstance.ts:426`](../../../vue/packages/runtime-core/src/componentPublicInstance.ts#L426)
（`installCompatInstanceProperties`，[`packages/runtime-core/src/componentPublicInstance.ts:427`](../../../vue/packages/runtime-core/src/componentPublicInstance.ts#L427)）、
[`packages/runtime-core/src/vnode.ts:541`](../../../vue/packages/runtime-core/src/vnode.ts#L541)（`convertLegacyVModelProps`，
[`packages/runtime-core/src/vnode.ts:542`](../../../vue/packages/runtime-core/src/vnode.ts#L542)）与 [`packages/compiler-core/src/compile.ts:42`](../../../vue/packages/compiler-core/src/compile.ts#L42)
（`...(__COMPAT__ ? [transformFilter] : [])`）。所以 `@vue/compat` 与 `vue` 的差别不是单个
flag，而是「compat 目录整棵树是否编入」。

**实例 4：错误工厂的 PURE 标注与错误文案表。** [`packages/compiler-core/src/errors.ts:24`](../../../vue/packages/compiler-core/src/errors.ts#L24)
的 `createCompilerError` 里，只有 `__DEV__ || !__BROWSER__` 才用完整文案
（[`packages/compiler-core/src/errors.ts:31`](../../../vue/packages/compiler-core/src/errors.ts#L31)），浏览器生产构建只留官网链接
（[`packages/compiler-core/src/errors.ts:33`](../../../vue/packages/compiler-core/src/errors.ts#L33)）。配置侧 [`rollup.config.js:225`](../../../vue/rollup.config.js#L225) 在
`isProductionBuild && isBrowserBuild` 时给四个错误工厂加 `/*@__PURE__*/`
（[`rollup.config.js:227`](../../../vue/rollup.config.js#L227)–[`rollup.config.js:230`](../../../vue/rollup.config.js#L230)），使「构造出来没人用」的 `CompilerError`
连同 `errorMessages` 整表可摇——这也是 [`scripts/verify-treeshaking.js:26`](../../../vue/scripts/verify-treeshaking.js#L26) 断言 prod 产物不许
出现 `Vue warn` 的原因。CI 侧 `verify-treeshaking.js` 先构建 global-runtime
（[`scripts/verify-treeshaking.js:5`](../../../vue/scripts/verify-treeshaking.js#L5)），再查 dev 产物有无 `__spreadValues`
（[`scripts/verify-treeshaking.js:13`](../../../vue/scripts/verify-treeshaking.js#L13)）、prod 有无 `Vue warn`
（[`scripts/verify-treeshaking.js:26`](../../../vue/scripts/verify-treeshaking.js#L26)）、DOM 标签表是否漏进 runtime
（[`scripts/verify-treeshaking.js:33`](../../../vue/scripts/verify-treeshaking.js#L33)），入口在 `.github/workflows/test.yml:95`。

## 5. 排查手段

**本仓库当前没有 `node_modules`，也没有 `temp/` 与 `packages/*/dist`，任何 `pnpm install` /
`pnpm build` / `pnpm test` / `node scripts/build.js` 都跑不起来；本文件全部结论来自读配置与读
源码，未执行任何构建。** 每条手段都以「读哪里」给出。

1. **「引用了新 API 但打包后没有」→ 查 `buildOptions.formats`。** 包不产出你要的 format，
   产物里就不会有：compiler-core 只有 `esm-bundler`+`cjs`
   （[`packages/compiler-core/package.json:29`](../../../vue/packages/compiler-core/package.json#L29)），拿不到 global 版本。再查 `exports` 是否暴露
   （[`packages/vue/package.json:19`](../../../vue/packages/vue/package.json#L19) 每个条件路径都得对应矩阵某行）；再查 `-f`：不带 `-f` 时
   `build` 会先删整个 dist（[`scripts/build.js:173`](../../../vue/scripts/build.js#L173)），带 `-f` 反而不删。
2. **「生产环境还有 dev 警告」→ 查 `__DEV__` 被替换成什么。** 对 `cjs`/`global`/
   `esm-browser`：看 `.prod.js` 里 `__DEV__` 是否为 `true`——[`rollup.config.js:205`](../../../vue/rollup.config.js#L205) 只在
   `isProductionBuild` 为真时写 false，而它依赖文件名或 `__DEV__` 环境变量
   （[`rollup.config.js:131`](../../../vue/rollup.config.js#L131)）。对 `esm-bundler`：源码里没有布尔值，只有
   `!!(process.env.NODE_ENV !== 'production')`（[`rollup.config.js:237`](../../../vue/rollup.config.js#L237)），所以多半是使用者
   bundler 没把 `NODE_ENV` 定义成 `production`。
3. **「类型不解析」→ 查 `paths` 与声明白名单。** [`tsconfig.json:23`](../../../vue/tsconfig.json#L23) 把 `@vue/*` 指到
   `packages/*/src`（[`tsconfig.json:25`](../../../vue/tsconfig.json#L25)）、`vue` 指到 `packages/vue/src`
   （[`tsconfig.json:26`](../../../vue/tsconfig.json#L26)）、`@vue/compat` 单独指 `packages/vue-compat/src`
   （[`tsconfig.json:24`](../../../vue/tsconfig.json#L24)）；发布声明只来自 [`tsconfig.build.json:10`](../../../vue/tsconfig.build.json#L10) 白名单，**不在白名单里的包
   没有 `dist/*.d.ts`**。ESM 与 CJS 要两份声明，故 vue 额外复制 `vue.d.mts`
   （[`rollup.dts.config.js:201`](../../../vue/rollup.dts.config.js#L201)）。
4. **「产物里有我没写的代码」→ 查枚举内联与 alias。** 枚举被重写成对象字面量并补反向映射
   （[`scripts/inline-enums.js:250`](../../../vue/scripts/inline-enums.js#L250)、[`scripts/inline-enums.js:258`](../../../vue/scripts/inline-enums.js#L258)），所以 `ShapeFlags`
   （[`packages/shared/src/shapeFlags.ts:1`](../../../vue/packages/shared/src/shapeFlags.ts#L1)）与 `PatchFlags`
   （[`packages/shared/src/patchFlags.ts:19`](../../../vue/packages/shared/src/patchFlags.ts#L19)）在 dev 产物里以对象存在；生产构建因 defines 已把
   成员替换成数字（[`rollup.config.js:223`](../../../vue/rollup.config.js#L223)）而被摇掉。
5. **「用例为什么在这个 project 跑/不跑」→ 对照 [`vitest.config.ts:51`](../../../vue/vitest.config.ts#L51)。** `unit`
   （[`vitest.config.ts:55`](../../../vue/vitest.config.ts#L55)）与 `unit-jsdom`（[`vitest.config.ts:82`](../../../vue/vitest.config.ts#L82)）严格互补；要 `global.gc()`
   的三个文件挪到 `unit-gc`（[`vitest.config.ts:71`](../../../vue/vitest.config.ts#L71)）；Transition 的两个 e2e 只归
   `e2e-browser`（[`vitest.config.ts:109`](../../../vue/vitest.config.ts#L109)）。用例在 `pnpm test-unit` 里消失，先看是否落进
   `**/{vue,vue-compat,runtime-dom}/**` 这条排除（[`vitest.config.ts:59`](../../../vue/vitest.config.ts#L59)）。
6. **断点位置。** 构建链：[`scripts/build.js:181`](../../../vue/scripts/build.js#L181)（spawn 前拼 `--environment`）、
   [`rollup.config.js:170`](../../../vue/rollup.config.js#L170)（`resolveDefine` 返回前看整张表）。测试链：[`vitest.config.ts:51`](../../../vue/vitest.config.ts#L51)
   （projects 展开处）、[`scripts/setup-vitest.ts:90`](../../../vue/scripts/setup-vitest.ts#L90)（抛 unexpected warnings 处）。

## 6. 与其他流程的衔接

我对全部 peer 单向负责 **`H-BUILD-ALL`**（契约第二节最后一行）：每个包的 dist 产物名、
`package.json exports` 条件、`__DEV__`/`__FEATURE_*__`/`__COMPAT__` 的编译期取值，以本文第 4
节两张表为准。其他流程只声明 `in`，写「生产构建里这段会被摇掉」时必须引用 4.4 的实例编号，
不得自行推测；不新增任何 per-peer 锚点。逐条呼应：

- **FLOW-01**：`@vue/reactivity` 只出 `esm-bundler`/`esm-browser`/`cjs`/`global`
  （[`packages/reactivity/package.json:36`](../../../vue/packages/reactivity/package.json#L36)–[`packages/reactivity/package.json:40`](../../../vue/packages/reactivity/package.json#L40)），无
  `-runtime` 变体；其 dev 断言如 [`packages/reactivity/src/effect.ts:181`](../../../vue/packages/reactivity/src/effect.ts#L181) 在 `.prod.js` 里随
  `__DEV__=false` 消失，按实例 1 口径引用。
- **FLOW-02**：scheduler 在 runtime-core 内，该包只有 `esm-bundler`+`cjs`
  （[`packages/runtime-core/package.json:28`](../../../vue/packages/runtime-core/package.json#L28)），`sideEffects: false`
  （[`packages/runtime-core/package.json:33`](../../../vue/packages/runtime-core/package.json#L33)）配合 `treeshake.moduleSideEffects = false`
  （[`rollup.config.js:350`](../../../vue/rollup.config.js#L350)）——即「导入 runtime-core 无副作用」的配置依据。
- **FLOW-03**：compiler-core/dom 都有 `compat: true`
  （[`packages/compiler-core/package.json:28`](../../../vue/packages/compiler-core/package.json#L28)、[`packages/compiler-dom/package.json:31`](../../../vue/packages/compiler-dom/package.json#L31)），
  `transformFilter` 是否编入由 `__COMPAT__`（[`rollup.config.js:188`](../../../vue/rollup.config.js#L188)）决定，见实例 3。
- **FLOW-04**：bundler 里 `import 'vue'` 默认拿 runtime-only 的
  `dist/vue.runtime.esm-bundler.js`（[`packages/vue/package.json:24`](../../../vue/packages/vue/package.json#L24)）；global 构建 `__GLOBAL__`
  为 true、`__SSR__` 为 false（[`rollup.config.js:179`](../../../vue/rollup.config.js#L179)、[`rollup.config.js:185`](../../../vue/rollup.config.js#L185)），故剪掉 SSR 分支。
- **FLOW-05**：Options API 存活取决于 `__FEATURE_OPTIONS_API__`（实例 2）；Suspense 取决于
  `__FEATURE_SUSPENSE__`，而它**永远**是 `true`（[`rollup.config.js:191`](../../../vue/rollup.config.js#L191)），故
  [`packages/runtime-core/src/components/Suspense.ts:165`](../../../vue/packages/runtime-core/src/components/Suspense.ts#L165) 的三元不会退化成 `null`；只有
  `__DEV__ || __FEATURE_PROD_DEVTOOLS__` 这类块（[`packages/runtime-core/src/component.ts:964`](../../../vue/packages/runtime-core/src/component.ts#L964)）
  才会在 prod 掉。
- **FLOW-06**：`__BROWSER__` 在 `cjs` 下是 `false`（[`rollup.config.js:140`](../../../vue/rollup.config.js#L140)），cjs 产物因此保留
  非浏览器分支；[`packages/runtime-dom/src/index.ts:107`](../../../vue/packages/runtime-dom/src/index.ts#L107) 的 `if (__DEV__)` 只在 dev 产物里。
- **FLOW-07**：`prod: false`（[`packages/compiler-sfc/package.json:27`](../../../vue/packages/compiler-sfc/package.json#L27)）意味着 SFC 编译器
  **永远没有** `.prod.js`、`__DEV__` 永远 `true`——dev 校验在 npm 包里始终全量存在，是刻意配置。
- **FLOW-08**：server-renderer 出 `esm-bundler`/`esm-browser`/`cjs`
  （[`packages/server-renderer/package.json:28`](../../../vue/packages/server-renderer/package.json#L28)），`__SSR__` 三者皆 true（[`rollup.config.js:185`](../../../vue/rollup.config.js#L185)
  只有 global 才 false）；mismatch 详细报错由 `__FEATURE_PROD_HYDRATION_MISMATCH_DETAILS__`
  控制，非 bundler 硬编码 `false`（[`rollup.config.js:200`](../../../vue/rollup.config.js#L200)），bundler 等
  `__VUE_PROD_HYDRATION_MISMATCH_DETAILS__`，对应 [`packages/runtime-core/src/hydration.ts:121`](../../../vue/packages/runtime-core/src/hydration.ts#L121)。

**`import 'vue'` 拿到哪份产物**：`require('vue')` 命中 [`packages/vue/package.json:26`](../../../vue/packages/vue/package.json#L26) 的
`require.node`，按 `NODE_ENV` 二选 `vue.cjs.prod.js`/`vue.cjs.js`
（[`packages/vue/package.json:29`](../../../vue/packages/vue/package.json#L29)、[`packages/vue/package.json:30`](../../../vue/packages/vue/package.json#L30)）；Node 里 `import 'vue'` 走
`import.node` → `index.mjs`（[`packages/vue/package.json:23`](../../../vue/packages/vue/package.json#L23)），而 [`packages/vue/index.mjs:1`](../../../vue/packages/vue/index.mjs#L1) 是
`export * from './index.js'`，[`packages/vue/index.js:3`](../../../vue/packages/vue/index.js#L3) 再按运行时 `NODE_ENV` 选 cjs 产物；打包器
才落 `import.default` → `dist/vue.runtime.esm-bundler.js`（[`packages/vue/package.json:24`](../../../vue/packages/vue/package.json#L24)），此时
`__DEV__` 仍是 `process.env.NODE_ENV` 表达式。类型是 `vue.d.mts`
（[`packages/vue/package.json:22`](../../../vue/packages/vue/package.json#L22)）与 `vue.d.ts`（[`packages/vue/package.json:27`](../../../vue/packages/vue/package.json#L27)）。

## 7. 锚点表

| 符号 | 文件:行号 | 作用 |
| --- | --- | --- |
| `run` | [`scripts/build.js:85`](../../../vue/scripts/build.js#L85) | 构建总入口：扫枚举 → buildAll → checkAllSizes → 可选 dts |
| `parseArgs` | [`scripts/build.js:34`](../../../vue/scripts/build.js#L34) | 声明全部 CLI 选项与位置参数 |
| `build` | [`scripts/build.js:160`](../../../vue/scripts/build.js#L160) | 单包：定 packages 根、删旧 dist、算 env、spawn rollup |
| `exec` | [`scripts/build.js:181`](../../../vue/scripts/build.js#L181) | spawn `rollup -c --environment ...` |
| `checkSize` | [`scripts/build.js:222`](../../../vue/scripts/build.js#L222) | 分别报 `global.prod.js` 与 `runtime.global.prod.js` |
| `outputConfigs` | [`rollup.config.js:58`](../../../vue/rollup.config.js#L58) | 7 个 format 的文件名与 output.format 映射表 |
| `esm-bundler` | [`rollup.config.js:59`](../../../vue/rollup.config.js#L59) | `dist/<name>.esm-bundler.js`，format `es` |
| `esm-browser-runtime` | [`rollup.config.js:80`](../../../vue/rollup.config.js#L80) | `dist/<name>.runtime.esm-browser.js` |
| `global-runtime` | [`rollup.config.js:84`](../../../vue/rollup.config.js#L84) | `dist/<name>.runtime.global.js`，format `iife` |
| `cjs` | [`rollup.config.js:67`](../../../vue/rollup.config.js#L67) | `dist/<name>.cjs.js`，唯一常规 `__BROWSER__=false` 形态 |
| `global` | [`rollup.config.js:71`](../../../vue/rollup.config.js#L71) | `dist/<name>.global.js`，format `iife` |
| `esm-bundler-runtime` | [`rollup.config.js:76`](../../../vue/rollup.config.js#L76) | `dist/<name>.runtime.esm-bundler.js`，仍命中 `/esm-bundler/` |
| `__COMPAT__` | [`rollup.config.js:188`](../../../vue/rollup.config.js#L188) | 取 `isCompatBuild`，决定 compat 整棵树是否编入 |
| `__FEATURE_OPTIONS_API__` | [`rollup.config.js:192`](../../../vue/rollup.config.js#L192) | bundler 保留成 `__VUE_OPTIONS_API__`，否则 `true` |
| `__FEATURE_PROD_DEVTOOLS__` | [`rollup.config.js:195`](../../../vue/rollup.config.js#L195) | bundler 保留成 `__VUE_PROD_DEVTOOLS__`，否则 `false` |
| `__FEATURE_PROD_HYDRATION_MISMATCH_DETAILS__` | [`rollup.config.js:198`](../../../vue/rollup.config.js#L198) | mismatch 明细开关，否则 `false` |
| `resolveReplace` | [`rollup.config.js:222`](../../../vue/rollup.config.js#L222) | replace 插件 values：enum defines + `__DEV__` + PURE |
| `__DEV__` | [`rollup.config.js:237`](../../../vue/rollup.config.js#L237) | bundler 构建保留成 `!!(process.env.NODE_ENV !== 'production')` |
| `treeshake` | [`rollup.config.js:349`](../../../vue/rollup.config.js#L349) | `moduleSideEffects:false`，配合 PURE 标注摇树 |
| `resolveEntryForPkg` | [`scripts/aliases.js:7`](../../../vue/scripts/aliases.js#L7) | `@vue/*` → `packages/*/src/index.ts` |
| `projects` | [`vitest.config.ts:51`](../../../vue/vitest.config.ts#L51) | 5 个命名 project + 根配置默认 project |
| `formats` | [`packages/vue/package.json:74`](../../../vue/packages/vue/package.json#L74) | vue 要全部 7 个 format |
| `__DEV__` | [`packages/vue/src/index.ts:24`](../../../vue/packages/vue/src/index.ts#L24) | 实例 1 的源码锚点 |
| `__FEATURE_OPTIONS_API__` | [`packages/runtime-core/src/componentPublicInstance.ts:416`](../../../vue/packages/runtime-core/src/componentPublicInstance.ts#L416) | 实例 2：`$options` 三元 |
| `__FEATURE_OPTIONS_API__` | [`packages/runtime-core/src/componentPublicInstance.ts:423`](../../../vue/packages/runtime-core/src/componentPublicInstance.ts#L423) | 实例 2：`$watch` 三元 |
| `__COMPAT__` | [`packages/runtime-core/src/componentOptions.ts:1037`](../../../vue/packages/runtime-core/src/componentOptions.ts#L1037) | 实例 3：非 compat 构建删 `filters` 策略 |
| `__COMPAT__` | [`packages/runtime-core/src/vnode.ts:541`](../../../vue/packages/runtime-core/src/vnode.ts#L541) | 实例 3：legacy v-model 与 vnode 属性 |
| `__COMPAT__` | [`packages/compiler-core/src/compile.ts:42`](../../../vue/packages/compiler-core/src/compile.ts#L42) | 实例 3：`transformFilter` 是否进 transform |
| `createCompilerError` | [`packages/compiler-core/src/errors.ts:24`](../../../vue/packages/compiler-core/src/errors.ts#L24) | 实例 4：错误文案受 `__DEV__ \|\| !__BROWSER__` 控制 |
| `__FEATURE_SUSPENSE__` | [`packages/runtime-core/src/components/Suspense.ts:165`](../../../vue/packages/runtime-core/src/components/Suspense.ts#L165) | Suspense 导出三元，官方构建恒为真 |
| `__FEATURE_PROD_HYDRATION_MISMATCH_DETAILS__` | [`packages/runtime-core/src/hydration.ts:121`](../../../vue/packages/runtime-core/src/hydration.ts#L121) | mismatch 详细报错是否保留 |
| `__DEV__` | [`packages/reactivity/src/effect.ts:181`](../../../vue/packages/reactivity/src/effect.ts#L181) | 实例 1 同构：prod 产物里整段警告消失 |
| `Vue warn` | [`scripts/verify-treeshaking.js:26`](../../../vue/scripts/verify-treeshaking.js#L26) | prod 产物不许出现 `Vue warn` |
