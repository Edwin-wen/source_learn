---
doc_id: FLOW-08
title: 构建系统、JS 打包、patches 机制、测试运行与类型生成
owner: electron-build
status: done
confidence: high
repo: /home/edwin/SourceCode/electron
version: main (0.0.0-development)
commit: ef0697109f
scope_in:
  - "构建期全链路：BUILD.gn 目标图（electron_bundle/electron_js2c/electron_lib）、rolldown 打包、13 个 patch 目录与其最小化 shear 原则、vitest 的 electronPool 分批、docs/api/*.md → electron.d.ts 代码生成"
scope_out:
  - "运行时代码语义（构建产物被 CompileAndCall 消费之后发生什么，见 FLOW-01/02/07）"
entry_anchor: "electron_bundle @ BUILD.gn:262"
exit_anchor:  "patch_dir @ patches/config.json:2"
handoff:
  - anchor: H-JS2C-BUNDLE
    peer: FLOW-02
    dir: in
  - anchor: H-PATCH-ALL
    peer: FLOW-00
    dir: out
open_questions:
  - "任务书称 electron_lib 是「1,500 行」，实测 source_set(\"electron_lib\") 占 BUILD.gn:635 至 BUILD.gn:1050，共 416 行；BUILD.gn 全文 2,495 行（任务书写 2,409 行）。已按实测记录。"
  - "任务书称 v8 目录有 4 个 patch，实测 patches/v8/ 下是 3 个 .patch + 1 个 README.md（.patches 清单也是 3 行）。任务书与 00-overview 的「v8 4」疑为把 README.md 计入，已按实测 3 记录。"
  - "patches/angle/ 与 patches/perfetto/ 两个目录在 config.json 里有映射，但 .patches 是 0 字节空文件、目录内 0 个 .patch。即 13 个 patch_dir 里有 2 个当前无实际 patch。"
  - "任务书称 spec/ 只有 93 个 *.spec.ts 且全部按 electronPool 分批；实测 93 个 spec 文件中 32 个含 serial 标记（87 处标记、分布在 32 个文件），61 个走 parallel project。"
  - "未确认：patches/angle 与 patches/perfetto 空目录是否为「已把 patch 全部上游化但目录留作占位」的刻意设计，仓库内无注释说明，本次未做 git 历史追溯。"
---

# 构建系统、JS 打包、patches 机制、测试运行与类型生成（08-build-patches）

> 源码根 `/home/edwin/SourceCode/electron`，`main` 分支，commit `ef0697109f`。
> 本文只讲**构建期**：`lib/` 的 TS 怎么变成二进制里的字符串、C++ 怎么编进一个
> `source_set`、上游改动怎么走 patch、测试怎么跑、API 文档怎么生成类型。
>
> 源码位置一律 `[文件名:行号](../../../electron/相对路径#L行号)`，从
> `source_learn/electron/docs/` 起算，VSCode 内 Ctrl+点击可直接跳转。
> 所有命令禁用 `npx`（仓库 `CLAUDE.md` 硬规则），一律 `node script/xxx.js`。

---

## 1. 一句话总览

Electron 的构建是一条**「JS 先打成 bundle、再转成 C++ 字符串、最后和全部 C++ 一起塞进一个
`source_set`」**的单向流水线：`lib/<target>/init.ts` 经 rolldown 打成 7 个 JS bundle
（[bundle.mjs:177](../../../electron/build/bundle/bundle.mjs#L177)），
[electron_js2c](../../../electron/BUILD.gn#L304) 用 Node 的 `js2c` 工具把它们转成
`electron_natives.cc` 里的字符串常量，再作为
[electron_lib](../../../electron/BUILD.gn#L635) 的一个编译单元参与链接。

由此推出本文最重要的一条实用结论：

> **改 `lib/` 里的任何一行，都必须 `e build`，`npm start` 看不到效果。**
> 因为 `lib/` 的 JS 不是运行时从磁盘读的，而是**编译期**被嵌进 `electron_natives.cc`、
> 再被编进可执行文件的只读数据段。
> `npm start`（[start.js:5](../../../electron/script/start.js#L5)）只是
> `spawn` 一个**已经构建好的** `out/<dir>/electron`，它不会重新跑 rolldown，也不会重新编译。

同理，三个「构建期特殊物」决定了本仓库和普通 CMake/Make 项目的差异：

| 反直觉之处 | 真实情况 | 代价 |
| --- | --- | --- |
| `docs/api/*.md` 看着是文档 | 它是 `electron.d.ts` 的**唯一源**，改一个错别字会改变类型定义 | 文档改动必须过 `lint:docs` 全链 |
| `chromium_src/` 看着像拷来的 Chromium 源码 | 只有 `BUILD.gn` + LICENSE，用**上游路径**拼 `static_library("chrome")` | 350 个源文件全指向 `//chrome/...` |
| `filenames.auto.gni` 看着像手写清单 | 由 `script/gen-filenames.mts` 生成，改它会被覆盖 | CI 有 `--check` 断言，不一致直接红 |

---

## 2. 时序图

以「在 `lib/browser/init.ts` 里改一行、最终在二进制里多出一行字符串」为主轴，
把所有构建期参与者和产物串起来：

```mermaid
flowchart TD
  subgraph SRC["① 源码（人改的）"]
    L1["lib/browser/init.ts<br/>改一行"]
    L2["docs/api/app.md<br/>改一个字"]
    L3["../ 上游 Chromium/Node<br/>改一行"]
  end

  subgraph GN["② GN 生成期（e build 第一步：gn gen）"]
    G1["filenames.auto.gni<br/>由 gen-filenames.mts 生成"]
    G2["build/bundle/bundle.mjs --print-graph<br/>算出每个 bundle 的依赖文件"]
    G3["BUILD.gn:262 electron_bundle 模板<br/>inputs = auto_filenames.browser_bundle_deps"]
    G4["buildflags/buildflags.h<br/>由 buildflag_header 生成"]
  end

  subgraph BUNDLE["③ JS 打包期（rolldown，Node 进程）"]
    B1["bundle.mjs:177 rolldown()<br/>入口 lib/browser/init.ts"]
    B2["bundle.mjs:73 buildflagPlugin<br/>把 BUILDFLAG(X) 折成 (0) 或 (1)"]
    B3["bundle.mjs:245 包一层 IIFE<br/>+ 'use strict'"]
    B4["out/gen/internal/electron/js2c/<br/>browser_init.js"]
  end

  subgraph NATIVES["④ js2c 期（Python 调度 Node 工具）"]
    N1["BUILD.gn:304 action electron_js2c<br/>7 个 bundle + node_js2c 工具"]
    N2["build/js2c.py<br/>只做转发，加 --only-js"]
    N3["out/gen/electron_natives.cc<br/>JS 源码变成 C++ 字符串常量"]
  end

  subgraph CC["⑤ 编译链接期（ninja）"]
    C1["BUILD.gn:635 source_set electron_lib<br/>~350 个 TU（Linux/views）"]
    C2["electron_natives.cc 是其中之一<br/>改它 = 重编这一个 TU"]
    C3["BUILD.gn:1876 executable electron_app<br/>ThinLTO 全量链接"]
    C4["out/Testing/electron<br/>可执行文件"]
  end

  subgraph GEN["⑥ 代码生成期（与上面并行）"]
    D1["script/create-api-json.mjs<br/>parseDocs"]
    D2["electron-api.json"]
    D3["electron-typescript-definitions"]
    D4["electron.d.ts<br/>→ tsconfig include"]
  end

  subgraph PATCH["⑦ 上游同步期（e sync，不在 e build 里）"]
    P1["patches/config.json<br/>13 个 patch_dir → repo"]
    P2["script/apply_all_patches.py<br/>按 .patches 顺序 git am"]
    P3["../ 上游源码树被改"]
  end

  L1 --> G2
  G2 --> G1
  G1 --> G3
  G4 --> B2
  G3 --> B1
  L1 --> B1
  B1 --> B2 --> B3 --> B4
  B4 --> N1
  N1 --> N2 --> N3
  N3 --> C2
  C1 --> C3
  C2 --> C3
  C3 --> C4
  L2 --> D1 --> D2 --> D3 --> D4
  D4 -.->|"lib/ 的 typecheck 需要它"| B1
  L3 --> P1 --> P2 --> P3
  P3 -.->|"下一次 e build 才会用上"| C1
  B4 -.->|"bundle 内容变了 → mtime 变 → 才重编 electron_natives.cc"| C2
```

图里最容易被忽略的两条虚线：

1. **`electron.d.ts` 反过来卡住 JS 打包**：`electron_bundle` 的 `deps` 里有
   [electron_lib_typecheck](../../../electron/build/bundle/bundle.gni#L53)，而
   `electron_lib_typecheck` 又 `deps` 于 `build_electron_definitions`
   （[BUILD.gn:240](../../../electron/BUILD.gn#L240)）。所以**改了 `docs/api/` 也可能让
   `lib/` 的打包失败**——类型定义变了，`lib/` 里的调用就不一定还匹配。
2. **`patches/` 不参与 `e build`**：patch 只在 `e sync` 阶段落到上游源码树
   （[apply_all_patches.py:16](../../../electron/script/apply_all_patches.py#L16)），
   `e build` 只是消费已经被 patch 过的 `../`。所以「patch 改了但没生效」几乎总是
   忘了重新 sync。

---

## 3. 分阶段详解

### 3.1 `lib/` 的 JS 怎么进二进制（7 个 bundle 的完整链路）

这是本仓库最需要讲清的一条链，分四步，每一步都有独立的产物落盘：

#### 第 1 步：GN 声明 — `electron_bundle` 模板

7 个 bundle 在 [BUILD.gn:262](../../../electron/BUILD.gn#L262) 起逐个声明，每个只有三行关键信息：

```gn
electron_bundle("electron_browser_bundle") {
  bundle = "browser"                                                  # targets.mjs 的 key
  inputs = auto_filenames.browser_bundle_deps                          # 来自自动生成的 gni
  out_file = "$root_gen_dir/internal/electron/js2c/browser_init.js"
}
```

模板本体在 [bundle.gni:9](../../../electron/build/bundle/bundle.gni#L9)，它做的其实只是
**参数转译**：把 `bundle`/`out_file` 变成 `bundle.mjs` 的命令行参数，并把
`--buildflags` 指向生成出来的 `buildflags.h`：

- [bundle.gni:14](../../../electron/build/bundle/bundle.gni#L14) `npm_action(target_name)`
  —— 复用 [npm.gni:1](../../../electron/build/npm.gni#L1) 的 `npm_action`，
  底层是 `build/npm-run.py` 调 `npm run --prefix <repo> <script>`，即最终执行
  `package.json` 里的 `"bundle": "node build/bundle/bundle.mjs"`
  （[package.json:75](../../../electron/package.json#L75)）。这条「GN action → npm script
  → node 脚本」的绕路是为了让本地手工调试和 GN 构建跑**同一个入口**。
- [bundle.gni:20](../../../electron/build/bundle/bundle.gni#L20) `script = "bundle"`
- `mode` 在 [bundle.gni:30](../../../electron/build/bundle/bundle.gni#L30) 默认
  `"development"`，`is_official_build` 时切 `"production"`；两者**只差是否 minify**，
  模块图完全一致（注释明说这是为了 testing 构建和 release 跑同一张图）。
- `deps` 追加 [electron_lib_typecheck](../../../electron/build/bundle/bundle.gni#L53)：
  rolldown 只剥类型不做检查，所以类型检查被提成独立的前置 target。

#### 第 2 步：rolldown 打包 — `bundle.mjs`

[bundle.mjs:177](../../../electron/build/bundle/bundle.mjs#L177) 是唯一一次 `rolldown()` 调用，
四个 plugin 决定了 bundle 的形态：

| plugin | 作用 | 为什么必须有 |
| --- | --- | --- |
| `buildflagPlugin` [bundle.mjs:73](../../../electron/build/bundle/bundle.mjs#L73) | 把 `BUILDFLAG(NAME)` 正则替换成 `(0)`/`(1)` | 让 JS 和 C++ 看到**同一个**编译期开关；未定义的 flag 直接 `this.error` 报错，而不是静默留 undefined |
| `nodeExternalsPlugin` | Node 内置模块转成惰性 `require()` 包装 | 普通 `external` import 会被提升到 bundle 顶部，失去懒加载；这里用一行 CommonJS shim 保住原语义 |
| `aliasPlugin` | `electron` / `electron/main` 等 5 个 id 全部指向本 target 的 `api/exports/electron.ts` | 同一个 bundle 内 `require('electron')` 不会绕到外部 |
| `graphPlugin` [bundle.mjs:114](../../../electron/build/bundle/bundle.mjs#L114) | `buildEnd` 时收集真实进入模块图的文件 | 只有它为 `--print-graph` 提供数据，进而撑起 `filenames.auto.gni` |

输出形态在 [bundle.mjs:215](../../../electron/build/bundle/bundle.mjs#L215) 指定
`format: 'cjs'`、`exports: 'none'`、`codeSplitting: false`——因为 bundle 会被当作
**函数体**编译（`util::CompileBundle`），不是当模块加载。

最后在 [bundle.mjs:245](../../../electron/build/bundle/bundle.mjs#L245) 手工包一层
`(() => { ... })();`，理由很具体：GN 侧编译时会给函数注入形参名
（如 `process`、`require`，见
[js2c_bundle_ids.h:43](../../../electron/shell/common/js2c_bundle_ids.h#L43)），
若 `lib/` 里某个顶层 `const process` 被提升到同一作用域，就会**重复声明形参**而报错。
套一层 IIFE 把 `lib/` 的顶层声明关进自己的作用域。

另外 [bundle.mjs:276](../../../electron/build/bundle/bundle.mjs#L276) 有一段容易被忽略的
优化：**内容没变就不写文件**（保持 mtime），否则 ninja 会认为 `electron_natives.cc`
需要重新生成并重编。这是「改一个无关文件导致全量重编」的防线之一。

#### 第 3 步：js2c — JS 变 C++ 字符串

[electron_js2c](../../../electron/BUILD.gn#L304) 是一个 `action`：

- `deps` 里列出 7 个 bundle target + `//third_party/electron_node:node_js2c`
  （[BUILD.gn:313](../../../electron/BUILD.gn#L313)，注意它跑在
  `$electron_js2c_toolchain` 这个**宿主 toolchain** 上，跨编译时也能用）。
- `outputs` 只有一个文件：[BUILD.gn:327](../../../electron/BUILD.gn#L327)
  `$root_gen_dir/electron_natives.cc`。
- `script = "build/js2c.py"`，而这个 Python 脚本
  （[js2c.py:13](../../../electron/build/js2c.py#L13)）本身什么都不做，只是
  `subprocess.check_call([js2c, natives] + files + ['--only-js', '--root', root])`。

`--only-js` 是**上游 Node 没有的参数**，由 Electron 的 Node patch 加上：
[build_add_gn_build_files.patch:239](../../../electron/patches/node/build_add_gn_build_files.patch#L239)
新增该 flag，并配一个 `kEmbedderTemplate`
（[同文件:160](../../../electron/patches/node/build_add_gn_build_files.patch#L160)）——
原本 Node 的 `js2c` 只生成「Node 自己的 builtins 表」，Electron 需要的是
「可被 embedder 用自定义形参编译的 bundle 表」，两者生成代码结构不同，所以必须新开模板。

**这一步就是「JS 进二进制」的物理时刻**：`browser_init.js` 的内容从此外不再以文件形式存在，
而是 `electron_natives.cc` 里的一个字符串字面量，被编译进可执行文件的只读段。

#### 第 4 步：被消费 — 运行时怎么取回

`electron_natives.cc` 由 patch 加进 `libnode` 的 sources
（[build_add_gn_build_files.patch:324](../../../electron/patches/node/build_add_gn_build_files.patch#L324)），
所以它最终链接在 Node 的 builtins 体系里。运行时
[CompileBundle](../../../electron/shell/common/node_util.cc#L25) 通过
`LookupAndCompileFunction(context, id, parameters, ...)` 按 id 取回并编译，
id 的拼法在 [node_bindings.cc:1023](../../../electron/shell/common/node_bindings.cc#L1023)：
`"internal/electron/js2c/" + ProcessType() + "_init"`。7 个 id 的字符串常量集中在
[js2c_bundle_ids.h:24](../../../electron/shell/common/js2c_bundle_ids.h#L24) 起。

> **额外的第五层：V8 code cache。**
> 除了「JS 源码进二进制」，Electron 还能把**编译后的 V8 字节码**也预先算好塞进去。
> 开关是 [BUILD.gn:44](../../../electron/BUILD.gn#L44)
> `electron_generate_js2c_code_cache = host_os == target_os`（跨 OS 关闭）。
> 打开时，构建期跑宿主工具
> [electron_natives_codecache](../../../electron/BUILD.gn#L1076) 生成 5 个
> `electron_natives_code_cache_<flavor>.cc`
> （[BUILD.gn:816](../../../electron/BUILD.gn#L816)），flavor 表在
> [BUILD.gn:1137](../../../electron/BUILD.gn#L1137)（sandbox / renderer / utility / worker，
> 外加 browser 特例）。关键在于 **V8 的 code cache key 含 `FlagList::Hash()`**，
> 每个进程类型启动参数不同 → cache key 不同 → 必须一个 flavor 一份。
> 正确性由 [spec/api-js2c-code-cache.spec.ts:14](../../../electron/spec/api-js2c-code-cache.spec.ts#L14)
> 断言「每个 bundle 的 cache 都被消费而不是从源码编译」。

#### 为什么改 `lib/` 必须 `e build`

把上面四步合起来看就清楚了：

```
lib/browser/init.ts  ──rolldown──▶  browser_init.js  ──js2c──▶  electron_natives.cc  ──cc──▶  electron 可执行文件
       ↑ 源                ↑ 构建期           ↑ 构建期                   ↑ 构建期
```

`npm start` 执行的是 [start.js:5](../../../electron/script/start.js#L5)：
`utils.getAbsoluteElectronExec()` 取一个**已存在**的路径
（[utils.js:62](../../../electron/script/lib/utils.js#L62)，探测 `out/{Testing,Release,Default,Debug}`），
然后 [start.js:7](../../../electron/script/start.js#L7) 直接 `spawn` 它。

它**没有**任何重新打包/重新编译的动作。所以：

| 你改了什么 | `npm start` 够吗 | 为什么 |
| --- | --- | --- |
| 用户 app 的 JS（`main.js` 等） | ✅ 够 | 运行时从磁盘读 |
| `lib/` 下任何 `.ts` | ❌ 必须 `e build` | 已在二进制里 |
| `shell/` 下任何 `.cc` | ❌ 必须 `e build` | 显然 |
| `docs/api/*.md` | ⚠️ `e build` 或至少 `npm run create-typescript-definitions` | 只影响 `.d.ts`，但 `e build` 会因为 typecheck 而重建 bundle |
| `patches/` 下任何 `.patch` | ❌ 必须 `e sync` **再** `e build` | patch 只作用于上游源码树 |

唯一的例外是调试用的 bundle 单独构建：
`node build/bundle/bundle.mjs --target browser --output-path /tmp/x --output-filename b.js`
可以直接看 rolldown 的输出，不碰二进制。但那只是检查，不会让现有二进制生效。

### 3.2 `electron_lib`：一个 `source_set` 装全部 C++ 的代价

[BUILD.gn:635](../../../electron/BUILD.gn#L635) 的 `source_set("electron_lib")`
从 635 行一直延伸到 [BUILD.gn:1050](../../../electron/BUILD.gn#L1050)，**416 行**，
里面装了 `shell/` 下几乎所有 C++。

先看规模（`filenames.gni` 实测，`TU` 指 `.cc/.mm/.c`）：

| gni 变量 | 位置 | 条目 | 其中 TU |
| --- | --- | ---: | ---: |
| `lib_sources` | [filenames.gni:264](../../../electron/filenames.gni#L264) | 596 | 283 |
| `lib_sources_mac` | — | 112 | 68 |
| `lib_sources_win` | — | 48 | 32 |
| `lib_sources_posix` | — | 49 | 33 |
| `lib_sources_linux` | — | 36 | 22 |
| `lib_sources_views` | [filenames.gni:238](../../../electron/filenames.gni#L238) | 23 | 12 |
| `lib_sources_linux_x11` | — | 6 | 3 |
| `lib_sources_extensions` | [filenames.gni:863](../../../electron/filenames.gni#L863) | 56 | 28 |

按 [BUILD.gn:794](../../../electron/BUILD.gn#L794) 的组装逻辑（`lib_sources` + 平台增量 +
`!is_mac` 时加 views），单个平台的 TU 数：

- **Linux + views + extensions**：283 + 33 + 22 + 12 + 28 = **378**
- **macOS**：283 + 68 = **351**
- **Windows**：283 + 32 + 12 = **327**

代价有四层，且互相叠加：

**(1) 增量编译的粒度是整个 `source_set` 的依赖图，但重编单元还是单 TU。**
改一个 `.cc` 仍只重编那一个 TU——这点 `source_set` 并无劣势。
真正的代价在**依赖传播**：`electron_lib` 的 `deps` 有 97 个直接依赖
（[BUILD.gn:646](../../../electron/BUILD.gn#L646) 起），任一 `deps` 的 **public config**
变化都会让 378 个 TU 全部失效。这是「改了上游某个 `buildflag` 导致全量重编」的根源。

**(2) 无法按子系统做编译期隔离，也无法并行到 target 级。**
因为只有一个 target，ninja 只能在**编译单元**级并行，不能在 target 级调度；
而 Chromium 官方是拆成几十个 target 的。Electron 这样做换来的是
**链接期能看见全部符号**（`shell/` 内部互相引用极其密集，拆 target 要写大量 `deps`）。

**(3) 链接是唯一的、且是 ThinLTO 最重的。**
[electron_app](../../../electron/BUILD.gn#L1876) 的 `deps` 来自
[electron_app_link_deps](../../../electron/BUILD.gn#L1850)，其中包含
[electron_lib](../../../electron/BUILD.gn#L1853)；`electron_app` 显式把
`thinlto_optimize_default`（链接时 `--lto-O0`，等于不做 LTO）换成
`thinlto_optimize_max`（[BUILD.gn:1884](../../../electron/BUILD.gn#L1884)）。
macOS 上同理，`electron_framework` 也做全量 ThinLTO
（[BUILD.gn:1517](../../../electron/BUILD.gn#L1517)）。
**任何一行 C++ 改动都要重跑一次全量 ThinLTO 链接**——这是「改一行、等十分钟」的主因。

**(4) 平台分叉靠 `if (is_*)` 堆在一个 target 里，共 24 个 `if` 块。**
`electron_lib` 内部有 24 个 `if (is_win/is_mac/is_linux/is_mas_build/is_component_build/...)`
分支来拼接 `sources`、`deps`、`defines`、`frameworks`、`ldflags`。
好处是「加一个平台文件只要在正确分支里加一行」；坏处是
**GN 文件的 diff 冲突率极高**，且 `gn check` 要整个 target 一起过
（[gn-check.js:26](../../../electron/script/gn-check.js#L26) 把
`//electron:electron_lib` 作为第一个检查对象）。

> 对照组：`chromium_src/` 里反而拆得很细——`static_library("chrome")`
> 与 `source_set("chrome_spellchecker")` 分开，甚至为了避开目标文件冲突
> 单独开了 `system_media_capture_permissions_mac_conflict`
> （[chromium_src/BUILD.gn:497](../../../electron/chromium_src/BUILD.gn#L497)）。
> 原因同样是「一个 target 只能有一个同名目标文件」。

### 3.3 `filenames.auto.gni` 是生成物：改它会被覆盖

[filenames.auto.gni:1](../../../electron/filenames.auto.gni#L1) 第一行就是警告：

```
# THIS FILE IS AUTO-GENERATED, PLEASE DO NOT EDIT BY HAND
```

生成器是 [script/gen-filenames.mts](../../../electron/script/gen-filenames.mts)，
它产出 5 类清单：

| 变量 | 条目 | 数据来源 |
| --- | ---: | --- |
| `api_docs` | 197 | `docs/api/` 下 81 个 `.md` + `docs/api/structures/` 下 115 个 + 目录项 |
| `node_header_sources` | 359 | 递归扫 `../third_party/electron_node/src` 与 `../v8/include` |
| `lib_typecheck_sources` | 100 | `lib/` 全部 ts/js + `typings/` + 3 个配置 |
| `browser_bundle_deps` | 65 | **`bundle.mjs --print-graph` 的真实模块图** |
| `renderer_bundle_deps` | 29 | 同上 |
| `worker_bundle_deps` | 18 | 同上 |
| `webview_bundle_deps` | 15 | 同上 |
| `utility_bundle_deps` | 15 | 同上 |
| `isolated_bundle_deps` | 9 | 同上 |
| `node_bundle_deps` | 5 | 同上 |

关键设计（这是本文件最聪明的地方）：**bundle 的输入不是猜的，是跑一遍 rolldown 问出来的**。
[gen-filenames.mts:72](../../../electron/script/gen-filenames.mts#L72) 对 7 个 target 各
`spawn('node', ['./build/bundle/bundle.mjs', '--target', X, '--print-graph'])`，
读回 JSON 数组；`--print-graph` 分支在
[bundle.mjs:236](../../../electron/build/bundle/bundle.mjs#L236)，只打印模块图、不写产物。

于是 GN 的依赖是**精确的**：改一个只被 `renderer` 引用的文件，只有
`electron_renderer_bundle` 会重建。如果手写 `lib/**/*.ts` 通配，就退化成 7 个 bundle 全重建。

**改了会怎样**：文件头声明 + CI 断言双重保证。

- [gen-filenames.mts:130](../../../electron/script/gen-filenames.mts#L130) 支持
  `--check`：重算一遍，与磁盘上的内容逐字比对，不一致就报
  `filenames.auto.gni is out of date` 并 `exit 1`。
- CI 在 GN check 流水线里跑这个检查：
  [pipeline-segment-electron-gn-check.yml:197](../../../electron/.github/workflows/pipeline-segment-electron-gn-check.yml#L197)。
- 本地 precommit 也会跑：`lint-staged` 对 `*.{js,mjs,ts,mts,d.ts}` 和
  `docs/api/**/*.md` 都挂了
  [gen-filenames.mts](../../../electron/package.json#L95)
  （[package.json:110](../../../electron/package.json#L110) 起）。

所以「手改 `filenames.auto.gni` 让它编过」只能在单次本地构建里生效，
**下一次任何人跑生成器或 CI 都会被覆盖/打回**。

**正确做法**，按你实际想干的事分三种：

| 你想加的东西 | 正确做法 | 为什么 |
| --- | --- | --- |
| 一个新的 `.ts` 文件到某个 bundle | 什么都不用做，直接从 `init.ts` 或已有模块 `import` 它 | 它已被 rolldown 纳入模块图，`--print-graph` 会带出来 |
| 一个新的 JS bundle target | 改 [targets.mjs](../../../electron/build/bundle/targets.mjs)（加 key）+ `BUILD.gn`（加 `electron_bundle`）+ 生成器的 `bundleTargets` 列表（[gen-filenames.mts:59](../../../electron/script/gen-filenames.mts#L59)） | 三处是手写的真源，生成器只负责把结果摊开 |
| 一个新的 API 文档 | 放进 `docs/api/`，然后 `node script/gen-filenames.mts` | `allDocs` 是 `readdirSync`（[gen-filenames.mts:8](../../../electron/script/gen-filenames.mts#L8)） |
| 一个新的 C++ 文件 | 加到 [filenames.gni](../../../electron/filenames.gni) 对应变量（**手写文件**，不是 auto） | `filenames.gni` 是人工维护的真源 |

> 注意区分两个文件：`filenames.gni`（**手写**，C++ 源清单，928 行）与
> `filenames.auto.gni`（**生成**，JS/docs/headers 清单，844 行）。
> 同目录还有 3 个同类生成物：`filenames.hunspell.gni`、`filenames.libcxx.gni`、
> `filenames.libcxxabi.gni`，各有 `gen-*.js --check` 对应。

### 3.4 patches：13 个目录、200 个文件、2 个空目录

#### 实测数量（逐个 `ls | wc -l` 核对，非引用文档）

| # | 目录 | `.patch` 数 | `.patches` 行数 | `config.json` 映射的 repo |
| ---: | --- | ---: | ---: | --- |
| 1 | `chromium` | **142** | 142 | `src`（Chromium 根） |
| 2 | `node` | **44** | 44 | `src/third_party/electron_node` |
| 3 | `v8` | **3** | 3 | `src/v8` |
| 4 | `nan` | **3** | 3 | `src/third_party/nan` |
| 5 | `boringssl` | **2** | 2 | `src/third_party/boringssl/src` |
| 6 | `devtools_frontend` | **1** | 1 | `src/third_party/devtools-frontend/src` |
| 7 | `ffmpeg` | **1** | 1 | `src/third_party/ffmpeg` |
| 8 | `libaddressinput` | **1** | 1 | `src/third_party/libaddressinput/src` |
| 9 | `sqlite` | **1** | 1 | `src/third_party/sqlite/src` |
| 10 | `squirrel.mac` | **1** | 1 | `src/third_party/squirrel.mac` |
| 11 | `webrtc` | **1** | 1 | `src/third_party/webrtc` |
| 12 | `angle` | **0** | 0（空文件） | `src/third_party/angle` |
| 13 | `perfetto` | **0** | 0（空文件） | `src/third_party/perfetto` |
| | **合计** | **200** | | |

两处与任务书/既有文档不一致，已按实测记录：

- **v8 是 3 不是 4**：目录里确实有 4 个文件，但其中一个是 `README.md`
  （讲怎么从 node 的 `deps/v8` 重新导出 v8 patch），`.patches` 清单只有 3 行。
- **angle 与 perfetto 是 0**：`config.json` 里有映射，但目录内只有 0 字节的 `.patches`。
  即 **13 个 patch_dir 里只有 11 个当前有实际 patch**。是否为
  「patch 全部上游化、目录留作占位」的刻意设计，仓库内无注释，已列入 open_questions。

`config.json` 全文只有 15 行，结构极简
（[patches/config.json:2](../../../electron/patches/config.json#L2) 起）：

```json
{ "patch_dir": "src/electron/patches/chromium", "repo": "src" }
```

- `patch_dir` 用**上游视角的绝对路径**（从 `src/` 起算），不是相对仓库根。
- `repo` 是**该 patch 要落到哪个 git 仓库**。注意 `chromium` 的 repo 是 `src` 本身
  （Chromium 根），因为 Electron 在 `src/electron/` 下；而 `node`/`v8` 落在
  `src/third_party/` 下的独立 gitlink。
- [patches/config.json:14](../../../electron/patches/config.json#L14) 的 `angle` 是最后一条，
  也是 `exit_anchor`。

#### 应用与导出：为什么用 `.patches` 而不是 `001-` 前缀

应用侧：[apply_all_patches.py:16](../../../electron/script/apply_all_patches.py#L16)
`apply_patches(target)` 对每个 target 调 `git.import_patches`，用线程池并行
（`is_roller_branch()` 时退化成串行，因为 roller 分支冲突多、交错输出难读，
见 [apply_all_patches.py:47](../../../electron/script/apply_all_patches.py#L47)）。
3-way merge 由环境变量 `ELECTRON_USE_THREE_WAY_MERGE_FOR_PATCHES` 控制
（[apply_all_patches.py:14](../../../electron/script/apply_all_patches.py#L14)），
对应 `e sync --3`。

读 patch 列表的实现在
[patches.py:31](../../../electron/script/lib/patches.py#L31) `patch_from_dir`：只读 `.patches`
的每一行当作文件名，**顺序即应用顺序**。

为什么不用 `001-` 数字前缀（官方文档
[patches.md:51](../../../electron/docs/development/patches.md#L51) 明说）：
两个 PR 同时往序列末尾加 patch 会撞同一个编号，合并后出现重复标识符；
而从中间插入/删除一个 patch 会让后面所有编号 churn 一遍。

导出侧：[export_all_patches.py:11](../../../electron/script/export_all_patches.py#L11)
`export_patches(target, dry_run)`，`--dry-run` 是 CI 用来断言
「上游 commit 与 patch 文件内容一致」的；
本地入口是 `script/check-patch-diff.mts`。

#### 「最小化 patch shear」的 7 条原则

官方文档在 [patches.md:15](../../../electron/docs/development/patches.md#L15)
`## Minimizing patch shear`，7 条按条目列出（[L19](../../../electron/docs/development/patches.md#L19)
至 [L25](../../../electron/docs/development/patches.md#L25)），这里翻译并给出**本仓库内的对照实例**：

| # | 原则 | 含义 | 本仓库实例 |
| ---: | --- | --- | --- |
| 1 | **能走 Electron 侧机制就不要改上游，但要警惕 forked copy** | 优先 subclass / delegate / GN override；把上游文件拷进 `chromium_src/` 要谨慎，因为 patch 会在上游变更时**响亮地失败**并继承上游修复，而 forked copy 会**静默漂移** | `chromium_src/` 只有 `BUILD.gn`，一个上游文件都没拷——见 3.5 |
| 2 | **新文件优于改上游文件** | 大段新逻辑放进新文件，上游文件只留最小 call-site / hook / `#include` | `patches/node/build_add_gn_build_files.patch` 用整块新增的 `kEmbedderTemplate` 承载 embedder 逻辑，而不是改写 Node 原模板 |
| 3 | **hunk 越少越好** | 每个 hunk 都多一个 3 行上下文窗口，都可能漂移 | — |
| 4 | **纯插入优于改现有行** | 哪怕只是给上游列表末项补个逗号，上游一旦往列表追加就会 3-way 冲突。改成**独立的 `defines += [...]` 块** | `buildflags` 的接入方式正是独立 `deps += [ "buildflags" ]`（[BUILD.gn:651](../../../electron/BUILD.gn#L651)），没有改上游列表 |
| 5 | **把 hunk 锚在低 churn 边界** | 挑位置前先 `git log` 目标文件；优先文件末尾/块末尾，避开频繁变动的 dependency/source 列表和 switch | — |
| 6 | **避免 intra-stack patch coupling** | 不要把一个新 patch 的 diff 上下文锚在**另一个 Electron patch 加的行**上；一旦前一个 patch 被丢掉，后面依赖它的 patch 全部 shear | `patches/chromium/.patches` 的顺序本身有语义，调整顺序可能引发连锁 |
| 7 | **可上游的修复单独成 patch** | 别把「将来要提给上游的修复」塞进永久性的 Electron mega-patch，否则上游合并后无法干净删除 | `patches/v8/README.md` 描述的就是这套「等 node 升级时重新导出」的独立流程 |

原则 1 里那句「forked copy 会静默漂移」是本仓库最容易违反的一条，因为
`chromium_src/` 这个名字太有诱惑力。下一节专门澄清它。

### 3.5 `chromium_src/` 到底是什么（正面澄清）

**它不是一个 Chromium 源码副本。** 目录实测只有 2 个文件：

```
chromium_src/BUILD.gn          23,329 字节 / 504 行
chromium_src/LICENSE.chromium   1,558 字节
```

`BUILD.gn` 内容全部是**引用上游路径**：

```gn
static_library("chrome") {
  visibility = [ "//electron:electron_lib" ]
  sources = [
    "//ash/style/rounded_rect_cutout_path_builder.cc",
    "//chrome/browser/app_mode/app_mode_utils.cc",
    ... 350 条
  ]
}
```

统计：`chromium_src/BUILD.gn` 里 350 条源文件，**全部 `//` 开头**，
按上游顶层目录分布为 `//chrome/` 262、`//components/` 40、`//extensions/` 21、
`//ui/` 8、`//build/` 4、`//electron/` 3、`//printing/` 3、
`//ash/` 2、其余各 1。

也就是说它做的是「**从上游 `//chrome` 那棵大树里摘 262 个 `.cc`，编成一个
Electron 私有的 `static_library("chrome")`**」。为什么要摘而不是直接 `deps` 上游 target？
因为上游的 `//chrome/browser` 是个巨型 target，依赖整条 Chrome 启动链
（`Profile`、`BrowserProcess` 的具体实现等），Electron 只要其中一小部分。
摘出来单独编，既能拿到符号，又不会被拖进整个 Chrome。

三个 target 的分工：

| target | 行号 | 形态 | 为什么这样切 |
| --- | --- | --- | --- |
| `chrome` | [chromium_src/BUILD.gn:14](../../../electron/chromium_src/BUILD.gn#L14) | `static_library` | 主体，262 个 `//chrome/` 文件 |
| `chrome_spellchecker` | [chromium_src/BUILD.gn:433](../../../electron/chromium_src/BUILD.gn#L433) | `source_set`，内部再 `if (enable_builtin_spellchecker)` | 拼写检查相关文件单独一组 |
| `system_media_capture_permissions_mac_conflict` | [chromium_src/BUILD.gn:497](../../../electron/chromium_src/BUILD.gn#L497) | `source_set`（仅 mac） | 注释明说：这些文件与 `chrome` 里的某个目标文件**同名冲突**，GN 不允许一个 target 有两个同名对象，只能另开 target |

`visibility = [ "//electron:electron_lib" ]`
（[chromium_src/BUILD.gn:15](../../../electron/chromium_src/BUILD.gn#L15)）把它锁死：
全仓库只有 `electron_lib` 能依赖它，其他 target 想用会 GN 报错。

**那什么时候才该往 `chromium_src/` 放真正的源码？**
按原则 1 的原文（[patches.md:19](../../../electron/docs/development/patches.md#L19)）：
「Reserve `chromium_src/` for **Electron-owned implementations or thin shims** rather than
forked copies of upstream code.」——即：

- ✅ 该放：Electron **自己写**的实现（比如某个上游接口的 Electron 版子类）、
  或极薄的 shim/adapter；这类代码上游根本没有，不存在「漂移」问题。
- ❌ 不该放：把上游 `.cc` 拷过来改几行。这样上游修 bug/安全漏洞时你**不会收到任何提示**，
  而同样的改动做成 patch 会在 `e sync --3` 时报冲突，逼你去看。

这条判断标准可以直接用于 code review：**「这个文件上游存在吗？」**
存在 → 走 patch；不存在 → 可以放 `chromium_src/` 或直接放 `shell/`（后者更常见，
因为 `chromium_src/` 的 `visibility` 绑死在 `electron_lib` 上）。

### 3.6 buildflags：一个开关如何让文件不参与编译

链路是三层，全是生成物：

```
buildflags/buildflags.gni   declare_args()   ──┐
                                              ├──▶ buildflags/BUILD.gn  buildflag_header
build 参数（gn args / build/args/*.gn）────────┘        │
                                                        ▼
                                          out/gen/electron/buildflags/buildflags.h
                                                        │
                                    ┌───────────────────┴───────────────────┐
                                    ▼                                       ▼
                          C++  #if BUILDFLAG(X)                  bundle.mjs 的 buildflagPlugin
                          （预处理期决定编不编）                    （JS 里折成 true/false 字面量）
```

- 声明：[buildflags.gni:5](../../../electron/buildflags/buildflags.gni#L5) `declare_args()`，
  4 个开关 `enable_pdf_viewer`（[L6](../../../electron/buildflags/buildflags.gni#L6)）、
  `enable_electron_extensions`、`enable_builtin_spellchecker`、`enable_prompt_api`。
- 生成：[buildflags/BUILD.gn:8](../../../electron/buildflags/BUILD.gn#L8) `buildflag_header("buildflags")`，
  `flags` 列表把 GN bool 变成 `#define BUILDFLAG_INTERNAL_X() (0|1)`
  （[L15](../../../electron/buildflags/BUILD.gn#L15) 是 `ENABLE_PROMPT_API`）。
- 消费方 A（C++）：`#if BUILDFLAG(ENABLE_X)` 真正让代码**不进翻译单元**。
- 消费方 B（JS）：[bundle.mjs:73](../../../electron/build/bundle/bundle.mjs#L73) 的
  `buildflagPlugin` 把 `BUILDFLAG(ENABLE_X)` 正则替换成 `(0)`/`(1)`，
  于是 rolldown 能对 `if (BUILDFLAG(...))` 做常量折叠、把死分支摇掉。
  flag 没在 `buildflags.h` 里定义时**直接 `this.error`**，不会静默留 undefined。

**两个「关掉后哪些文件不参与编译」的具体例子**：

**例 1：`enable_electron_extensions = false`**（需同时 `enable_extensions=false`，
否则 [BUILD.gn:186](../../../electron/BUILD.gn#L186) 的 assert 会拦下）

- 源文件层面：[BUILD.gn:998](../../../electron/BUILD.gn#L998) 的
  `if (enable_electron_extensions)` 整块不生效 →
  **`lib_sources_extensions` 里的 56 个条目（28 个 TU，主要是
  `shell/browser/extensions/`）全部不进 `electron_lib`**。
- 依赖层面：同一块里的 16 个 `//extensions/*`、`//chrome/browser/resources`、
  `//components/guest_view` 等 `deps` 也不链接，
  于是整棵 Chrome extensions 子树不被构建。
- C++ 代码层面：`shell/renderer/renderer_client_base.cc:97/121` 等
  `#if BUILDFLAG(ENABLE_ELECTRON_EXTENSIONS)` 块被预处理掉。

**例 2：`enable_prompt_api = false`**

- 源文件层面：[BUILD.gn:833](../../../electron/BUILD.gn#L833) 的
  `if (enable_prompt_api)` 块不生效 → **6 个文件（3 个 TU）**不编译：
  `shell/browser/ai/proxying_ai_manager.cc`、
  `shell/utility/ai/utility_ai_language_model.cc`、
  `shell/utility/ai/utility_ai_manager.cc`（各带 `.h`）。
- 绑定层面：[node_bindings.cc:123](../../../electron/shell/common/node_bindings.cc#L123)
  的宏定义被翻转：
  `ELECTRON_UTILITY_PROMPT_API_BINDINGS(V)` 从「展开成
  `V(electron_utility_local_ai_handler)`」变成「展开成空」。
  于是 utility 进程的绑定表里**不再有** `electron_utility_local_ai_handler`。
- 这解释了本丛书 00-overview 里那个「定义但不在表里 1 个」的统计口径差异来源。

> 注意 `buildflags` 只覆盖 Electron 自己的 4 个开关。
> 上游 Chromium 的开关（`enable_pdf`、`enable_extensions`、`enable_spellcheck`…）
> 走 Chromium 自己的 `//build/config/*.gni`，通过 `import` 进来，
> 例如 [BUILD.gn:180](../../../electron/BUILD.gn#L180) 的 `assert(enable_pdf, ...)`。

### 3.7 测试：93 个 spec 怎么被切成两批

#### 结构总览

```
node script/spec-runner.js      ← package.json 的 "test"
      │  翻译参数：--files → vitest 文件过滤器，-g/--grep → --testNamePattern
      ▼
vitest（Node CLI，非 Electron）
      │  读 spec/vitest.config.ts
      ▼
electronPool  ──spawn──▶  electron spec/ --vitest-worker   × N 个进程
                                    │
                          spec/index.js 做 ready 前置配置
                                    │
                          spec/vitest/worker.ts 接管 IPC
```

入口是 [spec-runner.js:404](../../../electron/script/spec-runner.js#L404) 附近拼的
`vitest.mjs run --config spec/vitest.config.ts`；参数翻译在
[toVitestInvocation](../../../electron/script/spec-runner.js#L382)。

#### 为什么只认 `*.spec.ts`

[spec/vitest.config.ts:32](../../../electron/spec/vitest.config.ts#L32) 只把
`/\.spec\.[tj]s$/` 匹配的文件算进 `specFiles`。紧接着
[L35](../../../electron/spec/vitest.config.ts#L35) 是一段**主动报错**：

```ts
const misnamed = fs.readdirSync(specDir).filter((file) => /-spec\.[cm]?[jt]sx?$/.test(file));
if (misnamed.length > 0) throw new Error(`Spec files must be named *.spec.ts, rename: ...`);
```

理由（源码注释原文）：这是从旧命名 `*-spec.ts` 迁移过来的；
如果只做「只收 `*.spec.ts`」而不报错，一个旧名字的文件会**静默地永远不跑**——
测试覆盖悄悄漏掉却全绿。所以这里选择**硬失败**。
同一位置还用 `passWithNoTests: true`（[L136](../../../electron/spec/vitest.config.ts#L136)）
处理另一种相反情形：某平台因顶层 `if (platform) return` 而一个测试都没注册，
那是正常的，不算失败。

#### `electronPool` 怎么分批

pool 本体在 [electron-pool.ts:53](../../../electron/spec/vitest/electron-pool.ts#L53)
`electronPool()`，返回一个 vitest `PoolRunnerInitializer`；
每个 worker 是一个**真正的 Electron 主进程**
（`electron spec/ --vitest-worker`，见
[worker start:102](../../../electron/spec/vitest/electron-pool.ts#L102)），
而不是 Node 子进程。这样 spec 里的 `require('electron')`、`app`、`BrowserWindow`
都是真的。

分批不是 pool 做的，而是 **config 里开了两个 vitest project**
（[vitest.config.ts:142](../../../electron/spec/vitest.config.ts#L142)）：

| project | include | maxWorkers | 关键选项 | 实测文件数 |
| --- | --- | ---: | --- | ---: |
| `parallel` | `specFiles` 减去 serial（[L149](../../../electron/spec/vitest.config.ts#L149) `tagsFilter: ['!serial']`） | 动态（见下） | `sequence.groupOrder: 0` | **61** |
| `serial` | 含 `serial` 标记的文件（[L162](../../../electron/spec/vitest.config.ts#L162)） | **1** | `exclusive: true`、`fileParallelism: false`、`groupOrder: 1` | **32** |

`maxWorkers` 的算法（[L68](../../../electron/spec/vitest.config.ts#L68)）：
`min(8, max(min(2, cpus), round(cpus/3)))`，且 Linux 上会读 cgroup 的
`cpu.max` / `cfs_quota_us` 取**容器配额**而非宿主核数
（[availableCpus:48](../../../electron/spec/vitest.config.ts#L48)）。
比例取「1/3」是因为**每个 Electron worker 实际占约 3 个进程**
（browser + GPU + renderer），源码注释写明了这一点。

serial 的判定是**扫文件内容**而非跑起来才知道：
[L39](../../../electron/spec/vitest.config.ts#L39) 的
`serialTagPattern = /tags:\s*\[[^\]]*['"]serial['"]/`，
匹配到的文件整份进 serial project。实测 93 个 spec 文件中 **32 个命中**，
共 87 处 `tags: ['serial']` 标记（一个文件里可能多处）。

#### `serial` 标记解决什么竞争

三类竞争，全部是**机器级独占资源**（[L24](../../../electron/spec/vitest.config.ts#L24) 注释列出）：

1. **窗口焦点 / 前台状态**：`app.isActive`、`hide/show`、`focus/blur` 这类测试
   需要「当前没有别的 Electron 抢焦点」。并行时另一个 worker 的窗口一弹，
   断言就假失败。
2. **系统剪贴板**：`clipboard` 是**全机唯一**的。两个 worker 同时写，后写的赢，
   先写的读到别人的内容。
3. **全局快捷键 / 屏幕信息**：`globalShortcut` 注册是全机唯一的；
   `screen` 的显示器布局在多进程并发创建窗口时会变。

除了「一个个跑」，`serial` project 还多了一层 `exclusive: true`
（[electron-pool.ts:105](../../../electron/spec/vitest/electron-pool.ts#L105)）：
在 `start()` 里 `await Promise.all(liveWorkers)`——**等所有更早启动的 Electron 进程真正退出**
才启动下一个。原因是 vitest 自身只「开始」终止上一个 worker，并不等它退完
（[liveWorkers 注释:45](../../../electron/spec/vitest/electron-pool.ts#L45) 引用 vitest 原话
"Runner terminations are started but not awaited until the end of full run"）。
只设 `maxWorkers: 1` 不够，仍会让上一个文件正在退出的 Electron 与新的重叠——
对剪贴板/焦点类测试恰好是致命的。

另一个容易踩的细节：`isolate: true`（[L117](../../../electron/spec/vitest.config.ts#L117)）
+ **每个 spec 文件一个全新 Electron 进程**。所以 spec 之间不能靠模块级状态传递，
这也是 `spec/index.js` 每次都要重跑 ready 前置配置的原因。
而 `spec/index.js:9` 会检测 `--vitest-worker` 并给每个 worker 分配**独立的
`userData` 目录**（`${userData}-worker-${ELECTRON_SPEC_WORKER_ID}`），
否则并发 worker 会争抢同一个 cookie/localStorage 数据库。

### 3.8 `docs/api/*.md` → `electron-api.json` → `electron.d.ts`

这是本仓库最特殊的「文档即代码」链路，四步：

```
docs/api/*.md (81 个)                    ← 唯一真源，人写
docs/api/structures/*.md (115 个)        ← 唯一真源，人写
        │
        │  script/create-api-json.mjs
        │  @electron/docs-parser 的 parseDocs()
        ▼
electron-api.json                        ← 中间产物，.gitignore 忽略
        │
        │  electron-typescript-definitions --api=electron-api.json
        ▼
electron.d.ts                            ← 最终产物，.gitignore 忽略
        │
        ├──▶ tsconfig.json:23  的 include      → lib/ 的 typecheck
        ├──▶ spec/ts-smoke/tsconfig.json:17     → 冒烟编译测试
        └──▶ typings/internal-electron.d.ts:1   → /// <reference path="../electron.d.ts" />
```

关键点：

- 生成入口 [create-api-json.mjs:8](../../../electron/script/create-api-json.mjs#L8)
  `parseDocs({ baseDirectory, packageMode: 'single', useReadme: false, moduleVersion })`，
  写出到 [create-api-json.mjs:15](../../../electron/script/create-api-json.mjs#L15)
  的仓库根 `electron-api.json`。
- 整个 npm script 链是
  [package.json:62](../../../electron/package.json#L62)：
  `create-api-json && electron-typescript-definitions --api=electron-api.json && node spec/ts-smoke/runner.js`。
  最后那个 `ts-smoke/runner.js` 是**把生成的 `.d.ts` 真编译一遍**，
  防止生成器吐出语法合法但类型不自洽的文件。
- `gn-typescript-definitions`（[package.json:63](../../../electron/package.json#L63)）
  在此之上再 `cp` 到 gen 目录，供 GN 侧使用。
- 两个产物都在 `.gitignore`（第 34/35 行），所以**仓库里没有 `electron.d.ts` 可以读**——
  必须本地生成。这也是 `spec-runner.js:116` 发现缺失就自动
  `generateTypeDefinitions()` 的原因。

#### 改一个 `docs/api/*.md` 的字，会影响哪些 CI 步骤

按「影响面从小到大」：

| CI 步骤 | 触发原因 | 在哪定义 |
| --- | --- | --- |
| `lint:docs` → `create-typescript-definitions` | `lint:docs` 内嵌了完整生成 + ts-smoke | [package.json:52](../../../electron/package.json#L52) |
| `lint:ts-check-js-in-markdown` / `lint:js-in-markdown` / `lint:fmt-in-markdown` | 文档里的代码块本身要被 oxlint/oxfmt/tsc 检查 | 同上 |
| `lint:api-history` | `docs/api/**` 的 YAML `api-history` 块必须符合 schema | 同上 |
| `lint:markdown` + `lint:docs-relative-links` | markdownlint 与相对链接 | 同上 |
| **`Run Spec Typechecker`**（`tsc -p tsconfig.spec.json`） | 上一步生成的 `electron.d.ts` 变了，spec 里的用法可能不再匹配；workflow 注释明说 "Relies on the electron.d.ts that `lint:docs` generated in Run Lint" | [pipeline-electron-lint.yml:239](../../../electron/.github/workflows/pipeline-electron-lint.yml#L239) |
| **GN `filenames.auto.gni --check`** | 新增/删除文档会改变 `api_docs` 列表 | [pipeline-segment-electron-gn-check.yml:197](../../../electron/.github/workflows/pipeline-segment-electron-gn-check.yml#L197) |
| **`docs-only` 编译流水线**（仅改 docs 时走这条快路径） | 若 PR 只动 `docs/**`，`src` filter 为 false，走 20 分钟的 docs-only 而非完整构建 | [build.yml:132](../../../electron/.github/workflows/build.yml#L132) + [pipeline-electron-docs-only.yml:59](../../../electron/.github/workflows/pipeline-electron-docs-only.yml#L59) |
| **`e build` 的 `build_electron_definitions`** | GN action 的 `inputs` 就是 `auto_filenames.api_docs`，文档变了就重跑生成，进而触发 typecheck → 7 个 bundle 重建 | [BUILD.gn:232](../../../electron/BUILD.gn#L232) |
| **`archaeologist-dig` 定时任务** | 专门 diff 两个 commit 的 `electron.d.ts`，报告类型面变化 | `.github/workflows/archaeologist-dig.yml` |

最后一条容易被忽略：`docs-only` 快路径的判定是
「`docs` filter 为 true **且** `src` filter 为 false」
（[build.yml:135](../../../electron/.github/workflows/build.yml#L135)），
而 `src` 是一条**取反的大括号模式**（
[build.yml:108](../../../electron/.github/workflows/build.yml#L108)）。
所以「同时改了 `docs/` 和 `lib/`」的 PR 不会走快路径，会跑完整构建——
注意 filter 是 OR 语义，注释特别警告不要在 `src` 里再加第二个取反模式。

---

## 4. 五组「看着像 A、其实是 B」的对照

构建系统里最容易误判的五个地方，横向排在一起对比：

### 4.1 `filenames.gni` vs `filenames.auto.gni`

| 维度 | `filenames.gni` | `filenames.auto.gni` |
| --- | --- | --- |
| 谁维护 | **人** | `script/gen-filenames.mts` |
| 头注释 | 无 | `# THIS FILE IS AUTO-GENERATED, PLEASE DO NOT EDIT BY HAND` |
| 内容 | C++ 源清单（`.cc/.h/.mm`）+ default_app 资源 | JS bundle 依赖、API 文档、Node/V8 头文件、typecheck 输入 |
| 行数 | 928 | 844 |
| 改错了会怎样 | 构建报错（文件不存在/重复） | 下次生成被覆盖；CI `--check` 直接红 |
| CI 断言 | 无 | [gn-check.yml:197](../../../electron/.github/workflows/pipeline-segment-electron-gn-check.yml#L197) |

### 4.2 `source_set` vs `static_library` vs `shared_library`

| 形态 | 本仓库用在哪 | 区别 |
| --- | --- | --- |
| `source_set` | [electron_lib](../../../electron/BUILD.gn#L635)、[chrome_spellchecker](../../../electron/chromium_src/BUILD.gn#L433) | 不产出 `.a`，目标文件直接进最终链接；改一个文件只重编该 TU，但**所有符号对上层可见** |
| `static_library` | [chrome](../../../electron/chromium_src/BUILD.gn#L14) | 产出 `.a`；好处是能容纳「与别的 target 同名」的文件，坏处是未引用符号会被丢弃 |
| `shared_library` | [electron_resource_allowlist_inputs](../../../electron/BUILD.gn#L1870) | Electron 只用于一个技巧：`ldflags = [ "--collect-inputs-only" ]` 让链接器**不真链接**、只输出链接输入清单 |

为什么 `electron_lib` 必须是 `source_set` 而不是 `static_library`：
`shell/` 内部有大量**跨文件静态注册**（`NODE_LINKED_BINDING_CONTEXT_AWARE` 宏在
每个 `electron_api_*.cc` 末尾产生一个静态初始化器）。`static_library` 会把
「没有被显式引用」的目标文件丢掉，这些注册器就消失了；`source_set` 全部进链接，
注册器才都在。这也是 Linux 上要额外加 `-Wl,--whole-archive` 处理 libuv 的同一类问题
（[BUILD.gn:1982](../../../electron/BUILD.gn#L1982)）。

### 4.3 「上游改了」的三条不同路径

| 你想做的事 | 走哪条 | 生效时机 | 出错时的表现 |
| --- | --- | --- | --- |
| 改上游一行行为 | **patch**（`patches/<target>/*.patch`） | `e sync` 后 | `e sync --3` 报冲突（响亮） |
| 用上游的现有代码 | **`deps`** 或 `chromium_src` 摘源文件 | `e build` | GN 解析/链接报错 |
| 拷一份上游文件改 | ⚠️ 原则上不该做 | `e build` | **永不报错**（静默漂移） |

第三行是原则 1 警告的 forked copy。`chromium_src/` 目前的用法属于**第二行**
（摘上游源文件、不改内容），这是合法且安全的；一旦有人往里放「拷过来改过的 `.cc`」，
就变成第三行。

### 4.4 三种「JS 产物」的存放位置

| 产物 | 路径 | 谁生成 | 进二进制吗 |
| --- | --- | --- | --- |
| bundle（打包后的 JS） | `out/gen/internal/electron/js2c/<name>.js` | [bundle.mjs:177](../../../electron/build/bundle/bundle.mjs#L177) | 间接（下一步） |
| natives（JS 变 C++ 字符串） | `out/gen/electron_natives.cc` | [electron_js2c](../../../electron/BUILD.gn#L304) | ✅ 编译进去 |
| code cache（V8 字节码） | `out/gen/electron_natives_code_cache_<flavor>.cc` | [electron_natives_codecache](../../../electron/BUILD.gn#L1076) | ✅ 编译进去（可选） |

只有 step 2 的产物是**必要**的；step 1 的 `.js` 文件是中间态，可以单独拿出来看
（`node build/bundle/bundle.mjs --target browser --output-path /tmp/x --output-filename b.js`）。
step 3 的 code cache 是可选的加速（`electron_generate_js2c_code_cache`），
关掉时用 `node_natives_code_cache_stub.cc`（[BUILD.gn:826](../../../electron/BUILD.gn#L826)）。

### 4.5 `npm start` vs `e start` vs 直接跑二进制

| 命令 | 实际动作 | 会重建吗 |
| --- | --- | --- |
| `npm start` | [start.js:7](../../../electron/script/start.js#L7) `spawn(getAbsoluteElectronExec(), argv)` | ❌ 完全不 |
| `node script/start.js --interactive` | 同上 + `--interactive` 透传（`package.json` 的 `repl`） | ❌ |
| `e start` | build-tools 的封装，找/跑同一个二进制，会**先检查构建状态** | ⚠️ 可能提示但不动手 |
| `e build` | `gn gen` + `ninja` | ✅ 全链（rolldown → js2c → cc → link） |
| `yarn bundle --target X` | 只跑 rolldown（[package.json:75](../../../electron/package.json#L75)） | 只重建 bundle，不进二进制 |

`npm start` 有一个隐藏行为值得记：它会在**缺失 `electron.d.ts` 时**自动生成
（[spec-runner.js:116](../../../electron/script/spec-runner.js#L116) 是 `npm test` 的同类逻辑），
所以「第一次 `npm start` 慢」往往是生成 `.d.ts` 而不是启动慢。

---

## 5. 排查手段

按「现象」索引到「该看哪个文件 / 跑哪条命令」。命令全部禁 `npx`。

### 5.1 现象 → 定位表

| 现象 | 先看 | 说明 |
| --- | --- | --- |
| 改了 `lib/` 的 JS，跑起来没变化 | [start.js:7](../../../electron/script/start.js#L7) | `npm start` 不重建。`e build` 才行；确认 `out/<dir>/electron` 的 mtime 变了 |
| `e build` 没重编 `electron_natives.cc` | [bundle.mjs:276](../../../electron/build/bundle/bundle.mjs#L276) | 内容未变时故意不写文件（保住 mtime）。若你以为改了但没变，先确认 bundle 输出真的变了 |
| 改 `filenames.auto.gni` 后本地能编、别人 CI 红 | [gen-filenames.mts:130](../../../electron/script/gen-filenames.mts#L130) | CI 用 `--check` 逐字比对。正确做法见 3.3 |
| `filenames.auto.gni is out of date` | 同上 | 跑 `node script/gen-filenames.mts` |
| 新加的 `.ts` 没被打进 bundle | [bundle.mjs:236](../../../electron/build/bundle/bundle.mjs#L236) `--print-graph` | 它只输出**真实进入模块图**的文件；没 import 就不会在列表里。先确认有 import |
| `BUILDFLAG(X) is not defined in ...` | [bundle.mjs:73](../../../electron/build/bundle/bundle.mjs#L73) | JS 里用了未声明的 flag。去 [buildflags.gni](../../../electron/buildflags/buildflags.gni) 加 `declare_args()` + 去 [buildflags/BUILD.gn](../../../electron/buildflags/BUILD.gn) 加 `flags` 条目 |
| `'xxx' imported by ... is not available without Node.js` | [bundle.mjs:163](../../../electron/build/bundle/bundle.mjs#L163) | 该 target 的 `alwaysHasNode: false`（webview/isolated_renderer），却 import 了 Node 内置模块 |
| `The <target> bundle has no require() at runtime but imports ...` | [bundle.mjs:230](../../../electron/build/bundle/bundle.mjs#L230) | 同上，构建末尾的兜底断言 |
| bundle 运行时报 `SyntaxError: Identifier 'process' has already been declared` | [bundle.mjs:245](../../../electron/build/bundle/bundle.mjs#L245) | `lib/` 顶层声明撞上注入的形参名。IIFE 已防住大部分，若仍出现通常是手改了包装逻辑 |
| `e sync` 时 patch 冲突 | [patches.md:96](../../../electron/docs/development/patches.md#L96) 起 | 用 `e sync --3`；仍冲突则手工解决后 `git am --continue` |
| 不确定某文件被哪个 patch 改过 | [config.json:2](../../../electron/patches/config.json#L2) | `grep -l "<basename>" patches/*/*.patch` |
| `patches/angle` 或 `perfetto` 目录是空的 | 3.4 表 | 这两个目录确实 0 个 patch，不是你的工作区坏了 |
| 怀疑 `chromium_src/` 有拷来的上游代码 | [chromium_src/BUILD.gn:14](../../../electron/chromium_src/BUILD.gn#L14) | 看 `sources` 是否全 `//` 开头；目前 350 条全是 |
| spec 文件不跑、也没有报错 | [vitest.config.ts:35](../../../electron/spec/vitest.config.ts#L35) | 只认 `*.spec.ts`；`*-spec.ts` 会被**主动报错**（不是静默跳过）。若真的静默，检查文件名是否被 `.d.ts` 之类后缀骗过正则 |
| 剪贴板 / 焦点类测试偶发失败 | [vitest.config.ts:31](../../../electron/spec/vitest.config.ts#L31) | 该 spec 缺 `{ tags: ['serial'] }`，跑到并行批次里了 |
| serial 批次仍然互相干扰 | [electron-pool.ts:105](../../../electron/spec/vitest/electron-pool.ts#L105) | 检查 `exclusive: true` 是否还在；只靠 `maxWorkers: 1` 不够 |
| 测试用错二进制 | [vitest.config.ts:16](../../../electron/spec/vitest.config.ts#L16) | `ELECTRON_SPEC_ELECTRON_PATH` 可覆盖；否则走 `getAbsoluteElectronExec()` 探测 `out/{Testing,Release,Default,Debug}` |
| 并发测试抢同一个 userData | [spec/index.js:9](../../../electron/spec/index.js#L9) | 每个 worker 应带 `--vitest-worker`；不带则不隔离 profile |
| `electron.d.ts` 不存在 | [package.json:62](../../../electron/package.json#L62) | 跑 `node script/yarn.js create-typescript-definitions`；`npm test` 会自己补 |
| 改了 `docs/api/*.md` 后 spec 类型检查红 | 3.8 表 | 重新生成 `.d.ts` 再看；不要手改 `electron.d.ts`（它是 gitignore 的产物） |
| `e build` 报 `gn check` 失败 | [gn-check.js:25](../../../electron/script/gn-check.js#L25) | 检查 6 个目标：`electron_lib`/`electron_app`/`mojo`/`plugin`/`testing_build`/`release_build` |
| 全量重编，但只改了一个无关文件 | 3.2 代价 (1) | 看是否改了某个 `electron_lib` 依赖的 **public config**；或某 `.gni` 里的 `declare_args()` 默认值 |
| 链接特别慢（几分钟） | [BUILD.gn:1884](../../../electron/BUILD.gn#L1884) | 这是 `thinlto_optimize_max`，官方构建的刻意选择，不是配置错误 |

### 5.2 只读排查命令集

```bash
cd /home/edwin/SourceCode/electron

# ---- 构建图 ----
# 某个 bundle 到底依赖哪些文件（不构建，只打印 JSON）
node build/bundle/bundle.mjs --target browser --print-graph | python3 -m json.tool | head -40

# 全部 7 个 bundle 的入口和 flag 语义
grep -n "alwaysHasNode\|loadElectronFromAlternateTarget\|targetDeletesNodeGlobals" \
  build/bundle/targets.mjs

# electron_lib 在 BUILD.gn 里的真实范围
python3 - <<'PY'
lines = open('BUILD.gn').read().split('\n')
depth = 0
for i in range(635 - 1, len(lines)):
    depth += lines[i].count('{') - lines[i].count('}')
    if i > 634 and depth == 0:
        print('electron_lib:', 635, '->', i + 1)
        break
PY

# ---- 生成物是否最新（与 CI 同一条断言）----
node script/gen-filenames.mts --check      # 失败则跑去掉 --check 的版本
node script/gen-hunspell-filenames.js --check
node script/gen-libc++-filenames.js --check

# ---- patches ----
# 逐目录数 patch（本文第 3.4 节表格就是这么来的）
for d in patches/*/; do
  printf '%-28s .patches=%-4s files=%s\n' "$d" \
    "$(grep -c . "$d/.patches" 2>/dev/null)" \
    "$(ls -1 "$d"*.patch 2>/dev/null | wc -l)"
done

# 某文件被哪些 patch 碰过
grep -l "render_widget_host_view_mac" patches/chromium/*.patch

# patch 内容与上游 commit 是否一致（CI 用，只读）
node script/check-patch-diff.mts

# ---- 源码规模（filenames.gni 分变量统计）----
python3 - <<'PY'
import re
t = open('filenames.gni').read()
for m in re.finditer(r'^  (lib_sources\w*) = \[', t, re.M):
    name, start = m.group(1), m.end()
    entries = re.findall(r'"([^"]+)"', t[start:t.find('\n  ]', start)])
    tu = [e for e in entries if e.endswith(('.cc', '.mm', '.c'))]
    print(f'{name:26s} total={len(entries):4d} TU={len(tu):4d}')
PY

# ---- 测试分批 ----
# 93 个 spec 里哪 32 个是 serial
grep -l "tags: \[.*serial" spec/*.spec.ts | wc -l
grep -c "tags: \['serial'\]" spec/*.spec.ts | grep -v ':0$'

# 当前会用哪个二进制
node -e "console.log(require('./script/lib/utils').getAbsoluteElectronExec())"

# ---- 文档 -> 类型 ----
# 生成链每一步可以单独跑
node script/create-api-json.mjs                        # → electron-api.json
node node_modules/.bin/electron-typescript-definitions --api=electron-api.json   # → electron.d.ts
node spec/ts-smoke/runner.js                           # → 冒烟编译

# ---- 本项目的文档自检 ----
cd /home/edwin/SourceCode/source_learn/electron
python3 plan/verify_anchors.py --doc 08
python3 plan/verify_structure.py --doc 08
```

> 关于「不要用 `npx`」：仓库 `CLAUDE.md` 的硬规则是**直接调
> `node_modules/.bin/<tool>`** 或 `yarn <tool>`。上面 `electron-typescript-definitions`
> 一行即按此写法——`npx` 会静默从 registry 拉包，这与「构建必须可复现」直接冲突。

---

## 6. 与其他流程的衔接

本文是**构建期**文档，向上游提供三样东西，向下游不消费任何运行时语义。

### 6.1 本文的产出（广播型）

| 产出 | 消费方 | 说明 |
| --- | --- | --- |
| **7 个 bundle 的定义与 id** | FLOW-02（native↔JS 绑定）、FLOW-07（渲染进程/preload） | bundle 怎么被打出来；运行时 `<type>_init` 怎么取回 |
| **`electron_lib` 的源文件组织** | 全部「我加一个 C++ 文件该改哪」的问题 | 答案永远是 `filenames.gni` + `BUILD.gn` 的平台分支 |
| **buildflags 语义** | FLOW-06（`utilityProcess` + Prompt API 绑定表）、FLOW-07 | 关掉 `enable_prompt_api` 会让某条绑定从表里消失 |
| **`docs/api/*.md` 是代码** | 全部写 API 文档的流程 | 改文档 = 改类型定义 |

`H-PATCH-ALL` 是**单向广播**（[config.json:2](../../../electron/patches/config.json#L2)）：本文发出，
不要求接收方回执，也不要求任何 FLOW 反向声明——`verify_structure.py` 的
`BROADCAST_ANCHORS` 白名单里已包含它。

同理，本文与 FLOW-02/FLOW-07 之间关于构建产物的关系也用广播锚点
`H-BUNDLE-BUILD`（[BUILD.gn:262](../../../electron/BUILD.gn#L262)）表达：
本文给出「bundle 是怎么被打出来的」，FLOW-02/FLOW-07 各自按需引用，不需要回执。

### 6.2 本文的输入（从 FLOW-02 收）

`H-JS2C-BUNDLE` 方向是 `in`，来自 FLOW-02：

- 7 个 bundle id 的**权威定义**在
  [js2c_bundle_ids.h:24](../../../electron/shell/common/js2c_bundle_ids.h#L24) 起，
  由 FLOW-02 负责解释「为什么是这 7 个」「每个 bundle 的形参为什么不同」
  （`kWebViewBundleParams` / `kIsolatedBundleParams` / `kInitBundleParams`，
  见 [js2c_bundle_ids.h:43](../../../electron/shell/common/js2c_bundle_ids.h#L43)）。
- 本文只负责「这 7 个文件是**怎么被打出来的**」以及「id 名和文件名怎么对齐」。

两边必须一致的硬约束：`js2c_bundle_ids.h` 里的 id 字符串 ==
`BUILD.gn` 里 `out_file` 的 basename（去掉 `.js`）== `targets.mjs` 的 key + 后缀。
错一个字，运行时就是 `Failed to compile electron script`。

### 6.3 与运行时流程的边界

本文**明确不覆盖**以下内容（避免与别的流程重复）：

| 不属于本文 | 属于 |
| --- | --- |
| `CompileAndCall` 之后怎么执行、上下文怎么建 | FLOW-01 / FLOW-02 |
| `preload_environment` 怎么用 `isolated_bundle` | FLOW-07 |
| `NODE_LINKED_BINDING_CONTEXT_AWARE` 宏展开成什么 | FLOW-02 |
| `electron_api_*.cc` 里的业务逻辑 | FLOW-03/04/05/06 |
| patch 进来的上游代码**运行时**行为 | 各对应流程 |

一句话边界：**本文到「符号被链接进二进制」为止，之后都归别的流程。**

### 6.4 对写代码的人最直接的三条

1. **加一个 C++ 文件**：改 `filenames.gni` 对应平台的变量（不是 auto 那个），
   若需平台限定则在 `BUILD.gn` 的对应 `if (is_*)` 分支里 `sources +=`。
2. **加一个 JS 模块**：放进 `lib/`，从 `init.ts` 链路 import 到即可，
   不需要改任何 `.gni`（`--print-graph` 会带出来）。但要 `e build`。
3. **加一个 API**：改 `docs/api/*.md` → 跑 `node script/gen-filenames.mts` →
   `e build`（会自动重生成 `.d.ts` 并 typecheck）。

---

## 7. 锚点表

| 符号 | 文件:行号 | 作用 |
| --- | --- | --- |
| `electron_bundle` | [BUILD.gn:262](../../../electron/BUILD.gn#L262) | 7 个 JS bundle 的 GN 声明起点（`entry_anchor`） |
| `electron_js2c` | [BUILD.gn:304](../../../electron/BUILD.gn#L304) | 把 7 个 bundle 转成 `electron_natives.cc` 的 action |
| `electron_natives.cc` | [BUILD.gn:327](../../../electron/BUILD.gn#L327) | js2c 的唯一产物：JS 变成 C++ 字符串 |
| `node_js2c` | [BUILD.gn:313](../../../electron/BUILD.gn#L313) | 宿主 toolchain 上的 js2c 工具依赖 |
| `electron_generate_js2c_code_cache` | [BUILD.gn:44](../../../electron/BUILD.gn#L44) | 是否生成 V8 code cache（跨 OS 关闭） |
| `electron_natives_codecache` | [BUILD.gn:1076](../../../electron/BUILD.gn#L1076) | 构建期生成 code cache 的宿主工具 |
| `_js2c_cc_flavors` | [BUILD.gn:1137](../../../electron/BUILD.gn#L1137) | 5 个 code cache flavor 的启动参数表 |
| `electron_lib` | [BUILD.gn:635](../../../electron/BUILD.gn#L635) | 全部 C++ 的唯一 `source_set`（416 行） |
| `lib_sources` | [BUILD.gn:794](../../../electron/BUILD.gn#L794) | 平台源清单的组装点 |
| `electron_app` | [BUILD.gn:1876](../../../electron/BUILD.gn#L1876) | 最终可执行文件，做全量 ThinLTO |
| `electron_app_link_deps` | [BUILD.gn:1850](../../../electron/BUILD.gn#L1850) | 决定链接内容的依赖清单 |
| `mac_framework_bundle`（electron_framework） | [BUILD.gn:1508](../../../electron/BUILD.gn#L1508) | macOS framework，同样全量 ThinLTO |
| `build_electron_definitions` | [BUILD.gn:229](../../../electron/BUILD.gn#L229) | 生成 `electron.d.ts` 的 npm action |
| `electron_lib_typecheck` | [BUILD.gn:239](../../../electron/BUILD.gn#L239) | `lib/` 的类型检查，bundle 的前置依赖 |
| `electron` | [BUILD.gn:2325](../../../electron/BUILD.gn#L2325) | 顶层 group，`root_extra_deps` 指向它 |
| `electron_bundle` template | [bundle.gni:9](../../../electron/build/bundle/bundle.gni#L9) | 模板本体：参数转译成 bundle.mjs 命令行 |
| `npm_action` | [bundle.gni:14](../../../electron/build/bundle/bundle.gni#L14) | GN action → `npm run` 的桥 |
| `npm_action` template | [npm.gni:1](../../../electron/build/npm.gni#L1) | 通用「GN action 调 npm script」模板 |
| `typescript_build` | [tsc.gni:3](../../../electron/build/tsc.gni#L3) | `default_app` 的 tsc 编译模板 |
| `rolldown` | [bundle.mjs:14](../../../electron/build/bundle/bundle.mjs#L14) | 打包器引入 |
| `entry` | [bundle.mjs:50](../../../electron/build/bundle/bundle.mjs#L50) | 入口解析：`lib/<target>/init.{ts,js}` |
| `buildflagPlugin` | [bundle.mjs:73](../../../electron/build/bundle/bundle.mjs#L73) | 把 `BUILDFLAG(X)` 在 JS 里折成字面量 |
| `rolldown()` | [bundle.mjs:177](../../../electron/build/bundle/bundle.mjs#L177) | 唯一一次打包调用 |
| `printGraph` | [bundle.mjs:236](../../../electron/build/bundle/bundle.mjs#L236) | `--print-graph` 分支，供生成器问模块图 |
| `wrapInitWithProfilingTimeout` | [bundle.mjs:250](../../../electron/build/bundle/bundle.mjs#L250) | 注入 `--profile-electron-init` 延时 |
| `wrapInitWithTryCatch` | [bundle.mjs:262](../../../electron/build/bundle/bundle.mjs#L262) | 注入 try/catch，bundle 失败只 log 不抛 |
| `outputFile` | [bundle.mjs:276](../../../electron/build/bundle/bundle.mjs#L276) | 内容不变则不写文件，保住 mtime |
| `targets` | [targets.mjs:23](../../../electron/build/bundle/targets.mjs#L23) | 7 个 bundle 的行为开关表 |
| `alwaysHasNode` | [targets.mjs:5](../../../electron/build/bundle/targets.mjs#L5) | 决定 bundle 有无 Node `require` |
| `tsc` | [typecheck.mjs:23](../../../electron/build/bundle/typecheck.mjs#L23) | 直接调本地 typescript，绕开 npm |
| `electron_js2c_toolchain` | [js2c_toolchain.gni:6](../../../electron/build/js2c_toolchain.gni#L6) | 跨编译时选宿主 toolchain 的规则 |
| `subprocess.check_call` | [js2c.py:13](../../../electron/build/js2c.py#L13) | 加 `--only-js` 转发给 Node 的 js2c |
| `lib_sources`（gni） | [filenames.gni:264](../../../electron/filenames.gni#L264) | 596 条基础源文件（283 TU） |
| `lib_sources_views` | [filenames.gni:238](../../../electron/filenames.gni#L238) | 非 mac 平台的 views 源文件（12 TU） |
| `lib_sources_extensions` | [filenames.gni:863](../../../electron/filenames.gni#L863) | 56 条 extensions 源文件（28 TU） |
| `framework_sources` | [filenames.gni:922](../../../electron/filenames.gni#L922) | macOS framework 的入口源文件 |
| `auto_filenames` | [filenames.auto.gni:2](../../../electron/filenames.auto.gni#L2) | 生成清单的顶层字典 |
| `gniPath` | [gen-filenames.mts:6](../../../electron/script/gen-filenames.mts#L6) | 生成器的输出目标 |
| `bundleTargets` | [gen-filenames.mts:59](../../../electron/script/gen-filenames.mts#L59) | 7 个 bundle → gni 变量名的映射 |
| `--print-graph` 调用 | [gen-filenames.mts:72](../../../electron/script/gen-filenames.mts#L72) | 跑 rolldown 问出真实模块图 |
| `includes('--check')` | [gen-filenames.mts:130](../../../electron/script/gen-filenames.mts#L130) | CI 断言生成物最新 |
| `declare_args`（buildflags） | [buildflags.gni:5](../../../electron/buildflags/buildflags.gni#L5) | 4 个 Electron 自有开关的 `declare_args()` |
| `buildflag_header` | [buildflags/BUILD.gn:8](../../../electron/buildflags/BUILD.gn#L8) | 把 GN bool 变成 `BUILDFLAG_INTERNAL_X()` |
| `ENABLE_PROMPT_API` | [buildflags/BUILD.gn:15](../../../electron/buildflags/BUILD.gn#L15) | 生成宏的 flag 列表条目 |
| `chrome` | [chromium_src/BUILD.gn:14](../../../electron/chromium_src/BUILD.gn#L14) | 用上游 `//chrome/...` 拼出的 `static_library` |
| `chrome_spellchecker` | [chromium_src/BUILD.gn:433](../../../electron/chromium_src/BUILD.gn#L433) | 拼写检查源的独立 `source_set` |
| `visibility` | [chromium_src/BUILD.gn:15](../../../electron/chromium_src/BUILD.gn#L15) | 锁死只有 `electron_lib` 能依赖 |
| `patch_dir` | [config.json:2](../../../electron/patches/config.json#L2) | 13 个 patch 目录 → repo 映射（`exit_anchor`） |
| `apply_patches` | [apply_all_patches.py:16](../../../electron/script/apply_all_patches.py#L16) | 对单个 target 应用 patch |
| `THREEWAY` | [apply_all_patches.py:14](../../../electron/script/apply_all_patches.py#L14) | 3-way merge 的环境变量开关 |
| `patch_from_dir` | [patches.py:31](../../../electron/script/lib/patches.py#L31) | 按 `.patches` 顺序读出 patch 序列 |
| `export_patches` | [export_all_patches.py:11](../../../electron/script/export_all_patches.py#L11) | 反向导出，`--dry-run` 供 CI 校验 |
| `only-js` | [build_add_gn_build_files.patch:239](../../../electron/patches/node/build_add_gn_build_files.patch#L239) | Electron 给 Node js2c 加的参数 |
| `electron_natives.cc`（node 侧） | [build_add_gn_build_files.patch:324](../../../electron/patches/node/build_add_gn_build_files.patch#L324) | 把 js2c 产物加进 libnode 的 sources |
| `Minimizing patch shear` | [patches.md:15](../../../electron/docs/development/patches.md#L15) | 7 条 anti-shear 原则的标题 |
| `forked copies` 警告 | [patches.md:19](../../../electron/docs/development/patches.md#L19) | 原则 1：慎用 `chromium_src/` 拷上游 |
| `pure insertions` | [patches.md:22](../../../electron/docs/development/patches.md#L22) | 原则 4：纯插入优于改现有行 |
| `intra-stack` | [patches.md:24](../../../electron/docs/development/patches.md#L24) | 原则 6：避免 patch 间上下文耦合 |
| `SpecTimingsReporter` | [timings-reporter.ts:11](../../../electron/spec/vitest/timings-reporter.ts#L11) | 产出 per-file 耗时，供 CI 分片均衡 |
| `specFiles` | [vitest.config.ts:32](../../../electron/spec/vitest.config.ts#L32) | 只收 `*.spec.[tj]s`（实测 93 个） |
| `misnamed` | [vitest.config.ts:35](../../../electron/spec/vitest.config.ts#L35) | 旧命名 `*-spec.ts` 主动报错 |
| `SERIAL_TAG` | [vitest.config.ts:31](../../../electron/spec/vitest.config.ts#L31) | serial 标记的名字 |
| `serialTagPattern` | [vitest.config.ts:39](../../../electron/spec/vitest.config.ts#L39) | 扫文件内容判定 serial（实测 32 个） |
| `maxWorkers` | [vitest.config.ts:68](../../../electron/spec/vitest.config.ts#L68) | 并行 worker 数 = min(8, cpus/3) |
| `electronPool` | [vitest.config.ts:115](../../../electron/spec/vitest.config.ts#L115) | 用 Electron 进程做 pool 的配置入口 |
| `include`（serial project） | [vitest.config.ts:162](../../../electron/spec/vitest.config.ts#L162) | 空列表回退 `.none` 的兜底 |
| `exclusive` | [vitest.config.ts:160](../../../electron/spec/vitest.config.ts#L160) | serial project 的独占模式开关 |
| `electronPool`（实现） | [electron-pool.ts:53](../../../electron/spec/vitest/electron-pool.ts#L53) | pool 工厂 |
| `liveWorkers` | [electron-pool.ts:51](../../../electron/spec/vitest/electron-pool.ts#L51) | 追踪未退出的 worker，供 exclusive 等待 |
| `exclusive` 等待 | [electron-pool.ts:105](../../../electron/spec/vitest/electron-pool.ts#L105) | `await Promise.all(liveWorkers)` |
| `isVitestWorker` | [index.js:9](../../../electron/spec/index.js#L9) | spec app 检测是否被 pool 启动 |
| `init` | [worker.ts:37](../../../electron/spec/vitest/worker.ts#L37) | 把主进程交给 vitest worker runtime |
| `toVitestInvocation` | [spec-runner.js:382](../../../electron/script/spec-runner.js#L382) | 把 spec-runner 参数翻译成 vitest 参数 |
| `electron.d.ts` 兜底生成 | [spec-runner.js:116](../../../electron/script/spec-runner.js#L116) | 缺失就自动生成再跑测试 |
| `getAbsoluteElectronExec` | [utils.js:62](../../../electron/script/lib/utils.js#L62) | 探测 `out/{Testing,Release,Default,Debug}` |
| `spawn` | [start.js:7](../../../electron/script/start.js#L7) | `npm start` 的全部动作：跑已有二进制 |
| `parseDocs` | [create-api-json.mjs:8](../../../electron/script/create-api-json.mjs#L8) | `docs/api/*.md` → `electron-api.json` |
| `electron-api.json` | [create-api-json.mjs:15](../../../electron/script/create-api-json.mjs#L15) | 中间产物落盘位置 |
| `create-api-json` | [package.json:61](../../../electron/package.json#L61) | 生成链第一步的 npm script |
| `create-typescript-definitions` | [package.json:62](../../../electron/package.json#L62) | 三步串起来的生成链 |
| `lint:docs` | [package.json:52](../../../electron/package.json#L52) | 把生成链和 6 个文档检查捆在一起 |
| `electron.d.ts`（tsconfig） | [tsconfig.json:23](../../../electron/tsconfig.json#L23) | 生成物被 `lib/` 的 typecheck 消费 |
| `electron.d.ts`（reference） | [internal-electron.d.ts:1](../../../electron/typings/internal-electron.d.ts#L1) | 全局类型入口 |
| `Relies on the electron.d.ts` | [pipeline-electron-lint.yml:239](../../../electron/.github/workflows/pipeline-electron-lint.yml#L239) | 说明 spec typecheck 依赖 lint 阶段的产物 |
| `gen-filenames.mts --check` | [pipeline-segment-electron-gn-check.yml:197](../../../electron/.github/workflows/pipeline-segment-electron-gn-check.yml#L197) | CI 断言 `filenames.auto.gni` 最新 |
| `docs` filter | [build.yml:90](../../../electron/.github/workflows/build.yml#L90) | 判定「只改文档」的路径集合 |
| `Set Docs Only` | [build.yml:132](../../../electron/.github/workflows/build.yml#L132) | docs-only 快路径的判定 |
| `create-typescript-definitions`（docs-only CI） | [pipeline-electron-docs-only.yml:59](../../../electron/.github/workflows/pipeline-electron-docs-only.yml#L59) | 只改文档时仍要跑完整生成+编译 |
| `code cache` 断言 | [api-js2c-code-cache.spec.ts:14](../../../electron/spec/api-js2c-code-cache.spec.ts#L14) | 保证每个 bundle 的 code cache 真被消费 |
| `CompileBundle` | [node_util.cc:25](../../../electron/shell/common/node_util.cc#L25) | 运行时取回 bundle 的唯一入口（衔接 FLOW-02） |
| `<type>_init` 拼接 | [node_bindings.cc:1023](../../../electron/shell/common/node_bindings.cc#L1023) | id 字符串怎么来的（衔接 FLOW-02） |
| `kBrowserInitId` | [js2c_bundle_ids.h:29](../../../electron/shell/common/js2c_bundle_ids.h#L29) | 7 个 id 之一（衔接 FLOW-02） |
| `kInitBundleParams` | [js2c_bundle_ids.h:43](../../../electron/shell/common/js2c_bundle_ids.h#L43) | bundle 编译时的形参名，解释为何要 IIFE |
| `ENABLE_PROMPT_API`（C++） | [node_bindings.cc:123](../../../electron/shell/common/node_bindings.cc#L123) | 关掉 flag 后绑定从宏里消失 |
| `ENABLE_PDF_VIEWER` | [features.cc:18](../../../electron/shell/common/api/features.cc#L18) | buildflag 在 C++ 侧的一个消费点 |
| `electron_lib_typecheck` dep | [bundle.gni:53](../../../electron/build/bundle/bundle.gni#L53) | 类型检查卡在 bundle 前面 |
| `gnCheckDirs` | [gn-check.js:25](../../../electron/script/gn-check.js#L25) | 6 个需要过 `gn check` 的目标 |
