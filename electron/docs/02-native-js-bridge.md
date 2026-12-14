---
doc_id: FLOW-02
title: native↔JS 绑定层：C++ 对象怎么变成 require('electron')（绑定表 + js2c bundle + gin_helper）
owner: electron-binding
status: done
confidence: high
repo: /home/edwin/SourceCode/electron
version: main (0.0.0-development)
commit: ef0697109f
scope_in: "NODE_LINKED_BINDING_CONTEXT_AWARE 宏展开、node_bindings.cc 五张 V(...) 表、ProcessType() → <type>_init bundle 映射、js2c bundle id 与 V8 code cache、gin_helper 三件套、lib/*/api/module-list.ts 到 require('electron') 的包装"
scope_out: "各 API 的业务语义（FLOW-03/04/05）、rolldown/GN 的构建细节与 patch 体系（FLOW-08）、渲染进程 preload 执行（FLOW-07）"
entry_anchor: "`ELECTRON_BROWSER_BINDINGS` @ shell/common/node_bindings.cc:66"
exit_anchor:  "`CompileAndCall` @ shell/common/node_util.cc:53"
handoff:
  - anchor: H-BINDING-TABLE
    peer: FLOW-06
    dir: out
  - anchor: H-JS2C-BUNDLE
    peer: FLOW-08
    dir: out
open_questions:
  - "Node.js 侧 `_linkedBinding` 的实现（`No such binding was linked: <name>` 文案来源）在 `third_party/electron_node/`，本树未 checkout（`ls third_party` 不存在），只有 `spec/process-binding.spec.ts:20` 断言了文案，未逐行确认 Node 源码位置。"
  - "bundle id 由 `node_js2c` 从「相对 `root_gen_dir` 的路径去掉 .js」派生，这是从 `BUILD.gn` 的 `out_file` 与 `js2c_bundle_ids.h` 的字面量完全一致**推断**出来的；`node_js2c` 脚本本体在 Node 树内，未读到实现。"
  - "`gin_helper::EventEmitter<T>`（event_emitter.h:19）在 `shell/` 下没有直接使用者（只有 `trackable_object.h` 引用其基类）；当前主用是 `shell/browser/event_emitter_mixin.h:20` 的 `EventEmitterMixin<T>`（27 处）。两者关系未在代码注释里说明，属约定俗成的历史分层。"
---

# native↔JS 绑定层：C++ 对象怎么变成 `require('electron')`

> 范围：**只讲「C++ 对象如何出现在 JS 作用域里」这条缝**，不讲任何 API 的业务语义。
> 源码根 `/home/edwin/SourceCode/electron`，分支 `main`，commit `ef0697109f`，
> Chromium `161.0.8214.0`，Node `v26.15.0`（`DEPS`）。
>
> **锚点写法**：`[文件名:行号](../../../electron/相对路径#L行号)`，VSCode 内 Ctrl+点击可跳转。
> 本仓库路径前缀是 `../../../electron/`（从 `source_learn/electron/docs/` 起算）。
>
> **本文修正了 [00-overview](./00-overview.md) 第 3.3 节的三个统计数字**（49→53 唯一名、
> 53→54 唯一声明名、「1 个定义但不在表里」→0），逐个给出复现口径，差异见第 4.5 节。

---

## 1. 一句话总览

`require('electron')` 里的每一个对象都不是 JS 写出来的，而是走一条**四段流水线**：

1. **C++ 侧每个 API 文件末尾一行宏**（全库 54 处）
   `NODE_LINKED_BINDING_CONTEXT_AWARE(electron_browser_app, Initialize)`
   展开成两个 C++ 符号：`_register_electron_browser_app()` 和
   `get_linked_module_electron_browser_app()`，后者返回一个 `NM_F_LINKED` 的
   `node::node_module`。
2. **`node_bindings.cc` 的五张 `V(...)` 表**（字面量 56 条 / 展开后 57 条 / 唯一名 54 个）
   按**进程类型**决定哪些 `_register_*` 被真的调用、哪些名字能被查到。
   因为不走 `__attribute__((constructor))`，注册是**显式**的：
   [RegisterBuiltinBindings](../../../electron/shell/common/node_bindings.cc#L602) 逐个调
   `_register_##modname()`，[GetLinkedBinding](../../../electron/shell/common/node_bindings.cc#L621)
   逐个比对 `name == #modname` 返回 `node_module*`。
3. **JS 侧 `lib/<process>/init.ts` 用 `process._linkedBinding('electron_browser_app')` 取回 C++ 造的
   exports 对象**，再由 `lib/<process>/api/module-list.ts`（40/6/2/4 条）映射成对外名字。
4. **`require('electron')` 是第 3 步之上的一层惰性包装**：`lib/common/init.ts` 往
   `Module._cache` 里塞一个假 `electron` 模块，其 `exports` 由 `module-list` 逐条
   `Object.defineProperties` 成 **getter**，`electron/main|renderer|common|utility`
   全部被 `Module._resolveFilename` 改写指向同一个 `'electron'`。

**三层之间唯一的接口是「名字字符串」，而且手写了 4 份 + 派生 1 份**（第 4.1 节）。
拼错的暴露时机取决于错在哪一份：**宏名 ↔ 表名**错 → 链接期；
**表名 ↔ `_linkedBinding()` 字符串**错 → 首次 require（或启动期，浏览器进程无 try/catch 包裹）。

绑定表是**进程级**的、bundle 是**环境级**的，两者是**两条平行链路**，不要混为一谈：
绑定表决定「这个进程里有哪些 C++ 模块可查」，
`js2c` bundle 决定「这个 isolate 里跑哪段 JS 启动脚本」。

---

## 2. 时序图

```mermaid
sequenceDiagram
  autonumber
  participant B as 构建期<br/>electron_natives_codecache
  participant G as GN<br/>electron_bundle + electron_js2c
  participant C as C++ 启动<br/>NodeBindings
  participant N as Node<br/>BuiltinLoader / linked registry
  participant J as JS<br/>lib/<type>/init.ts
  participant U as 用户代码<br/>require('electron')

  rect rgb(238, 245, 255)
  Note over G: ① 构建期：JS 先变成 C++ 字符串
  G->>G: lib/<target>/init.ts + module-list.ts<br/>rolldown → <type>_init.js
  G->>G: node_js2c → electron_natives.cc<br/>id = "internal/electron/js2c/<type>_init"
  B->>B: 用同一 id + kInitBundleParams<br/>CreateCodeCacheForFunction
  B-->>G: electron_natives_code_cache_<flavor>.cc
  end

  rect rgb(240, 255, 240)
  Note over C,N: ② 启动期：C++ 把绑定登记进 Node
  C->>C: Initialize(isolate, context)<br/>node_bindings.cc:689
  C->>N: RegisterBuiltinBindings()<br/>按进程类型调 _register_<name>()
  C->>N: InstallProcessCodeCache()<br/>喂入构建期 code cache
  C->>C: SetUpIsolate / CreateEnvironment<br/>process.type = ProcessType()
  end

  rect rgb(255, 248, 235)
  Note over C,N: ③ 执行 init bundle
  C->>C: bundle_id = "internal/electron/js2c/"<br/>+ ProcessType() + "_init"
  C->>N: CompileBundle(context, bundle_id, kInitBundleParams)
  N-->>C: v8::Function（code cache 命中则反序列化）
  C->>J: bundle->Call(process, require)
  end

  rect rgb(250, 240, 250)
  Note over J,U: ④ JS 侧取 C++ 对象并包装
  J->>N: process._linkedBinding('electron_browser_app')
  N-->>J: C++ 造的 exports 对象（EventEmitter 原型已挂好）
  J->>J: module-list.ts 建 name→loader 表
  U->>J: require('electron').app
  J-->>U: 惰性 getter 触发 loader → 拿到 C++ 对象或其 JS 包装类
  end
```

---

## 3. 分阶段详解

### 3.1 第 1 层：一行宏展开成两个 C++ 符号

宏定义在 [node_includes.h:48](../../../electron/shell/common/node_includes.h#L48)：

```
#define NODE_LINKED_BINDING_CONTEXT_AWARE(modname, regfunc)                \
  NODE_BINDING_CONTEXT_AWARE_CPP(modname, regfunc, nullptr, NM_F_LINKED)  \
  node::node_module* get_linked_module_##modname() {                      \
    return &_module;                                                      \
  }
```

三个设计点，每一个都有原因：

- **用 `NODE_BINDING_CONTEXT_AWARE_CPP` 而不是 `NODE_BINDING_CONTEXT_AWARE`**：
  后者会把模块塞进 `__attribute__((constructor))` 的自动注册链表，Electron 不能用它。
  注释写明理由（[node_includes.h:44](../../../electron/shell/common/node_includes.h#L44)）：
  「Allows to explicitly register builtin bindings instead of using
  `__attribute__((constructor))`, and to look one up without a `node::Environment`」。
  后半句是关键 —— 沙箱渲染进程里**没有 `node::Environment`**，
  但 preload 仍然要 `process._linkedBinding()`，所以必须有一条不依赖 Environment 的查表路径
  （第 3.5 节）。
- **`NM_F_LINKED` 标志**：让 Node 把该模块视为「linked binding」而不是 addon，
  从而绕开 `--allow-addons` 权限模型。这一条在
  [node_bindings.cc:884](../../../electron/shell/common/node_bindings.cc#L884) 有对应开关
  `kNoAddonPermissionForLinkedBindings`。
- **再导出一个 `get_linked_module_##modname()`**：`nm_context_register_func` 需要被
  **外部主动调用**，光有 `_register_*` 不够。`_register_*` 负责「登记进 Node」，
  `get_linked_module_*` 负责「不经过 Node 直接拿到模块指针」。

**全库 54 处定义**，按目录分布（`grep -rn "NODE_LINKED_BINDING_CONTEXT_AWARE(" --include=*.cc shell/`
再剔除 `#define` 那行）：

| 目录 | 处数 | 例子 |
| --- | ---: | --- |
| `shell/browser/api/` | 36 | [electron_api_app.cc:2314](../../../electron/shell/browser/api/electron_api_app.cc#L2314) |
| `shell/common/api/` + `shell/common/` | 11 | [electron_api_events.cc:22](../../../electron/shell/common/api/electron_api_events.cc#L22)、[features.cc:57](../../../electron/shell/common/api/features.cc#L57) |
| `shell/renderer/api/` | 5 | [electron_api_web_frame.cc](../../../electron/shell/renderer/api/electron_api_web_frame.cc) |
| `shell/services/node/` | 1 | [parent_port.cc](../../../electron/shell/services/node/parent_port.cc) |
| `shell/utility/api/` | 1 | [electron_api_local_ai_handler.cc](../../../electron/shell/utility/api/electron_api_local_ai_handler.cc) |
| **合计** | **54** | |

`regfunc` 全部叫 `Initialize`，签名固定四个参数
（`exports / unused / context / priv`），见 [features.cc:41](../../../electron/shell/common/api/features.cc#L41)。
`Initialize` 的职责只有一个：**往 `exports` 上挂成员**，自己不做任何进程判断。

### 3.2 第 2 层：五张表被展开两次

五张表都在 `node_bindings.cc` 顶部：

| 表 | 行号 | 字面量条数 | 注册条件 |
| --- | --- | ---: | --- |
| `ELECTRON_BROWSER_BINDINGS(V)` | [66](../../../electron/shell/common/node_bindings.cc#L66) | 37 | `IsBrowserProcess()` |
| `ELECTRON_COMMON_BINDINGS(V)` | [105](../../../electron/shell/common/node_bindings.cc#L105) | 9 | **无条件**（所有有 Node 的进程） |
| `ELECTRON_RENDERER_BINDINGS(V)` | [116](../../../electron/shell/common/node_bindings.cc#L116) | 5 | `IsRendererProcess()` |
| `ELECTRON_UTILITY_BINDINGS(V)` | [130](../../../electron/shell/common/node_bindings.cc#L130) | 4 + 1 嵌套 | `IsUtilityProcess()` |
| `ELECTRON_TESTING_BINDINGS(V)` | [137](../../../electron/shell/common/node_bindings.cc#L137) | 1 | `DCHECK_IS_ON()` |

**同一份 `V(...)` 列表被展开三次**，这是本文件最值得注意的技巧：

1. **前向声明**（[node_bindings.cc:144](../../../electron/shell/common/node_bindings.cc#L144)）：
   ```c
   #define V(modname) void _register_##modname(); \
                          node::node_module* get_linked_module_##modname();
   ```
   展开后 54 个 `_register_*` / `get_linked_module_*` 的**声明**。
   ⚠️ 这一步决定了「宏名 ↔ 表名」错配的失败时机是**链接期**：
   表里写了 `V(electron_browser_foo)` 但没有任何 .cc 定义 `_register_electron_browser_foo`
   → `undefined reference`。**编译期不会报，因为声明是表自己生成的。**
2. **注册**（[RegisterBuiltinBindings:602](../../../electron/shell/common/node_bindings.cc#L602)）：
   `#define V(modname) _register_##modname();` 无条件罗列。
3. **查表**（[GetLinkedBinding:621](../../../electron/shell/common/node_bindings.cc#L621)）：
   `#define V(modname) if (name == #modname) return get_linked_module_##modname();`
   —— 这里 `#modname` 把名字**字符串化**，也就是三层契约里第 2 份手写副本的物理来源。

**两层门控的条件必须逐字一致**：`RegisterBuiltinBindings`（L604-L616）与
`GetLinkedBinding`（L625-L637）用的是同一组 `if`。
不一致的后果是「注册了但查不到」或「查得到但没注册」，两者都是运行期才炸。

两个容易读漏的细节：

- **`ELECTRON_COMMON_BINDINGS` 无条件执行**，所以 utility / renderer / worker 都有那 9 个
  （`asar`、`command_line`、`crashpad_support`、`events`、`features`、`native_image`、
  `shared_texture`、`shell`、`v8_util`）。00-overview 3.2 表格里「+ common」就是这个意思。
- **门控看的是「进程」而不是「环境」**。`IsRendererProcess()` 读的是命令行 `--type`
  （[process_util.cc:28](../../../electron/shell/common/process_util.cc#L28)）。
  一个跑在渲染进程里的 **Web Worker** 的 `BrowserEnvironment` 是 `kWorker`
  （[web_worker_observer.cc:60](../../../electron/shell/renderer/web_worker_observer.cc#L60)），
  但它所在**进程**仍是 `--type=renderer`，所以 worker 里**也能拿到 `ELECTRON_RENDERER_BINDINGS`**。
  同理 Node service 跑在 `--type=utility` 进程里，能拿到 utility 表。

### 3.3 第 2 层与第 3 层之间的「环境」：isolate / Environment 就绪

绑定表注册完之后，还有三件事必须在跑 JS 之前完成：

| 顺序 | 代码 | 做了什么 |
| ---: | --- | --- |
| 1 | [node_bindings.cc:701](../../../electron/shell/common/node_bindings.cc#L701) | `RegisterBuiltinBindings()` —— 3.2 节的注册 |
| 2 | [node_bindings.cc:708](../../../electron/shell/common/node_bindings.cc#L708) | `InstallProcessCodeCache()` —— 把构建期 V8 code cache 设为**进程默认**，让此后每个 `BuiltinLoader` 都从它开始（[node_util.cc:88](../../../electron/shell/common/node_util.cc#L88)） |
| 3 | [SetUpIsolate:765](../../../electron/shell/common/node_bindings.cc#L765) → [node::SetIsolateUpForNode:826](../../../electron/shell/common/node_bindings.cc#L826) | 装 Node 需要的 isolate 级回调（fatal/OOM、WASM codegen、ESM、import.meta、microtask 策略） |
| 4 | [CreateEnvironment:834](../../../electron/shell/common/node_bindings.cc#L834) | 建 `node::Environment`，并把 `process.type` 设成 `ProcessType()`（[L933](../../../electron/shell/common/node_bindings.cc#L933)） |

`process.type` 是**第 3 层 JS 判断分支的唯一依据**：
[lib/common/init.ts:58](../../../electron/lib/common/init.ts#L58) 用 `process.type === 'utility'`
决定挂哪些 timer 包装，[lib/common/init.ts:93](../../../electron/lib/common/init.ts#L93) 用它决定
注册 `electron/main` 还是 `electron/utility` 别名。

`process.type` 的取值来自 [ProcessType():1050](../../../electron/shell/common/node_bindings.cc#L1050)：

```
kBrowser  → "browser"
kRenderer → "renderer"
kWorker   → "worker"
kUtility  → "utility"
```

**只有 4 个值**，而 bundle 有 7 个 —— 这是第 4.4 节映射表的全部张力来源。

### 3.4 第 2 层到第 3 层：拼 bundle id 并执行

[LoadEnvironment:1001](../../../electron/shell/common/node_bindings.cc#L1001) 是入口脚本的发射点，
流程是：

```
bundle_id = "internal/electron/js2c/" + std::string(ProcessType()) + "_init"   // L1022-L1023
params    = js2c::MakeBundleParams(isolate, js2c::kInitBundleParams)          // L1036 → {"process","require"}
CompileBundle(context, bundle_id, &params)                                    // L1039
bundle->Call(context, null, {info.process_object, require})                   // L1043
```

值得注意的四个决定：

1. **先 `FeedEnvironmentCodeCache(env)`**（[L1010](../../../electron/shell/common/node_bindings.cc#L1010)）。
   注释解释了原因：从 Node startup snapshot 启动时，`Environment` 构造过程会把自己内嵌的
   同 id cache 合并进来并**覆盖**掉构建期的那份；`RefreshCodeCache` 是 `insert_or_assign`，
   所以这里要把构建期（eager 编译）的条目重新压回顶部。
2. **不用 `CompileAndCall` 而直接 `CompileBundle` + `Call`**。因为 init bundle
   「like Node's own runMain **runs without a v8::TryCatch**」（L1012-L1014）：
   用户在 `main` 脚本里抛的异常要能被 `process.on('uncaughtException')` 接到，
   不能被 `CompileAndCall` 内部那个 `v8::TryCatch` 吞掉。
3. **临时关掉 `break_first_line`**（L1019-L1021、L1031-L1033），
   让 `--inspect-brk` 停在用户脚本而不是 init bundle 的第一行。
4. **跑完发 `loaded` 事件**（[L1047](../../../electron/shell/common/node_bindings.cc#L1047)），
   这是 `lib/renderer/init.ts` 等待的时机（[lib/renderer/init.ts:145](../../../electron/lib/renderer/init.ts#L145) 之后）。

`node_init` 走的是**另一条路径**：[OnNodePreload:1218](../../../electron/shell/common/node_bindings.cc#L1218)，
它是 Node 的 embedder preload 回调，在 `ELECTRON_RUN_AS_NODE` 子进程和 utility 进程的
Node 环境里被调用（[node_main.cc:401](../../../electron/shell/app/node_main.cc#L401)），
且**只对 principal realm 生效**（[L1222-L1226](../../../electron/shell/common/node_bindings.cc#L1222)，
ShadowRealm bootstrap 会被跳过）。它做的事是给 `process` 补 `resourcesPath`/`helperExecPath`/
`versions`，然后
[CompileAndCall(kNodeInitId)](../../../electron/shell/common/node_bindings.cc#L1248) 执行 `lib/node/init.ts`
（ASAR 支持 + `child_process.fork` 改写）。

### 3.5 第 3 层：`_linkedBinding` → `module-list` → `require('electron')`

**第一步：`process._linkedBinding(name)` 拿到 C++ exports。**
Node 有 Environment 时走 Node 自己的 linked 注册表；**没有** Environment 的
沙箱渲染进程走 Electron 自己实现的
[preload_utils::GetBinding:64](../../../electron/shell/renderer/preload_utils.cc#L64)：

```
auto* const mod = NodeBindings::GetLinkedBinding(binding_key);   // L74
if (!mod) throw Error("No such binding: " + binding_key);        // L77
mod->nm_context_register_func(exports, null, context, mod->nm_priv);  // L84
cache.Set(binding_key, exports);                                 // L86
```

它带一个 **per-context 隐藏缓存** `native-binding-cache`
（[preload_utils.cc:46](../../../electron/shell/renderer/preload_utils.cc#L46)），
所以同一个 name 在同一个 context 里 `Initialize` 只跑一次。
`lib/webview/process.ts` 给无 Node 的 bundle 造的 `process` shim 就是把这个 `get`
直接当 `_linkedBinding`（[lib/webview/process.ts:10](../../../electron/lib/webview/process.ts#L10)）。

**第二步：`module-list.ts` 把「绑定名」翻译成「对外名」。**
四张清单（条数用 `grep -c "name: '"` 核对）：

| 文件 | 符号 | 条数 |
| --- | --- | ---: |
| [lib/browser/api/module-list.ts:4](../../../electron/lib/browser/api/module-list.ts#L4) | `browserModuleList` | 40 |
| [lib/renderer/api/module-list.ts:2](../../../electron/lib/renderer/api/module-list.ts#L2) | `rendererModuleList` | 6 |
| [lib/common/api/module-list.ts:2](../../../electron/lib/common/api/module-list.ts#L2) | `commonModuleList` | 2 |
| [lib/utility/api/module-list.ts:2](../../../electron/lib/utility/api/module-list.ts#L2) | `utilityNodeModuleList` | 4 |

外加 `lib/utility/api/module-list.ts:6` 一条指向
`@electron/internal/browser/api/system-preferences`（浏览器侧的同一个模块被 utility 复用）。

**每条的 `loader` 是三选一**，这个区分决定了「多包装了什么」：

| 形态 | 例子 | 说明 |
| --- | --- | --- |
| 直接返回绑定 | [module-list.ts:13](../../../electron/lib/browser/api/module-list.ts#L13) `crashReporter` | `() => process._linkedBinding('electron_browser_crash_reporter')` |
| 取绑定的一个成员 | [module-list.ts:18](../../../electron/lib/browser/api/module-list.ts#L18) `ImageView` | `._linkedBinding('...').ImageView` |
| `require('./xxx')` 走 JS 包装 | [module-list.ts:5](../../../electron/lib/browser/api/module-list.ts#L5) `app` | `require('./app')` → [lib/browser/api/app.ts:1](../../../electron/lib/browser/api/app.ts#L1) 里再解构 `const { app } = process._linkedBinding('electron_browser_app')` |

**第三步：`require('electron')` 是惰性 + 进程视图。**

- 假模块注入：`makeElectronModule`（[lib/common/init.ts:80](../../../electron/lib/common/init.ts#L80)）
  往 `Module._cache` 塞 `electron` / `electron/common` / `electron/main|renderer|utility`，
  其 `exports` 是个 getter，`get: () => require('electron')` —— 自引用，真正的填充发生在
  `electron.ts`。
- 别名归一：`Module._resolveFilename`（[lib/common/init.ts:116](../../../electron/lib/common/init.ts#L116)）
  把 `electron`/`electron/main`/`electron/renderer`/`electron/common`/`electron/utility`
  五个名字全部解析成 `'electron'`。所以从主进程 `require('electron/renderer')` **也能成功**，
  只是拿到的是主进程那份（注释 L103-L108 明确说这是为 TypeScript 服务的表面区分）。
- 汇总：`lib/<type>/api/exports/electron.ts` 只做两/三行
  （[browser 版:8](../../../electron/lib/browser/api/exports/electron.ts#L8)
  = `commonModuleList` + `browserModuleList`；
  [renderer 版:8](../../../electron/lib/renderer/api/exports/electron.ts#L8)
  = common + renderer；
  [utility 版:6](../../../electron/lib/utility/api/exports/electron.ts#L6) 只有 utility 那 4 条，
  **不并 common** —— 这是它和另两个进程的实质差别）。
- 惰性：`defineProperties`（[lib/common/define-properties.ts:22](../../../electron/lib/common/define-properties.ts#L22)）
  为每条建 `get:` 描述符，值由 `handleESModule` 缓存一次；
  所以 `require('electron')` **不会**在启动时把所有 40 个模块都实例化，
  只有真的读 `electron.app` 才触发 `loader()`。

**`exports/electron.ts` 是谁塞进去的？** 构建期由 `bundle.mjs` 的
`exactAliases` 把 5 个模块名 alias 到
`lib/<target>/api/exports/electron.ts`
（[bundle.mjs:54](../../../electron/build/bundle/bundle.mjs#L54) 算路径、
[L94](../../../electron/build/bundle/bundle.mjs#L94) 建表），
`loadElectronFromAlternateTarget` 让 worker/webview 借用 renderer 那一份
（[targets.mjs:34](../../../electron/build/bundle/targets.mjs#L34)、
[L41](../../../electron/build/bundle/targets.mjs#L41)）。

### 3.6 `gin_helper` 三件套：C++ 类怎么「长成」JS 对象

第 1 层的 `Initialize` 拿到的 `exports` 只是个裸对象；真正让
`const w = new BrowserWindow()` 能用的是 `gin_helper`（59 个文件）与
`gin::Wrappable` 家族。三件套各解决一个**裸 `ObjectTemplate` 解决不了**的问题：

#### `Wrappable` —— 对象身份与生命周期

[wrappable_base.h:33](../../../electron/shell/common/gin_helper/wrappable_base.h#L33) 的注释把契约写死了：

> If clients fail to create a wrapper for a wrappable object, the object will **leak**
> because we use the weak callback from the wrapper as the signal to delete the wrapped object.

也就是说 **wrapper 的 GC 就是 C++ 对象的析构信号**。裸 `ObjectTemplate` 只能描述属性形状，
要做到这一点必须手工做三件事：`SetInternalFieldCount(1)`、把裸指针存进 internal field、
注册 `v8::WeakCallbackInfo`。`gin_helper::Wrappable<T>`
（[wrappable.h:22](../../../electron/shell/common/gin_helper/wrappable.h#L22)）把这三件事变成
`Init(isolate)` 一次调用（[L51](../../../electron/shell/common/gin_helper/wrappable.h#L51)），
并用 `kTemplateKey`（[L69](../../../electron/shell/common/gin_helper/wrappable.h#L69)）
**按类缓存** `FunctionTemplate`，避免每实例新建一个模板。

配套的 `gin::Converter<T*>` 特化（[wrappable.h:76](../../../electron/shell/common/gin_helper/wrappable.h#L76)）
让「C++ 指针 ↔ V8 对象」在**所有回调参数和返回值上自动生效** ——
这是「API 里能直接 `Session*` 当参数」的原因。

⚠️ **当前代码库里有两个 Wrappable 家族并存**，不要混淆：

| 家族 | 计数 | 所有权模型 |
| --- | ---: | --- |
| `gin::Wrappable<T>` | 45 处（`.h`） | **cppgc** 托管，`Trace()` + `cppgc::Member` |
| `gin_helper::Wrappable<T>` | 5 处（含 `event_emitter.h`、`trackable_object.h` 自身） | 裸 `delete this` + weak callback，`wrapper_` 是**弱** `v8::Global`（[wrappable_base.h:58](../../../electron/shell/common/gin_helper/wrappable_base.h#L58)） |

主进程 API 现在基本都走 cppgc 那支（例如
[electron_api_app.h:62](../../../electron/shell/browser/api/electron_api_app.h#L62)
`class App final : public gin::Wrappable<App>`），
`gin_helper::Wrappable` 残留在 `TrackableObject` 这条老路径上
（[electron_api_base_window.h:40](../../../electron/shell/browser/api/electron_api_base_window.h#L40)）。

#### `EventEmitter` —— C++ 能 emit，还能读到 `preventDefault()`

[event_emitter.h:19](../../../electron/shell/common/gin_helper/event_emitter.h#L19) 的
`Emit()`（[L23](../../../electron/shell/common/gin_helper/event_emitter.h#L23)）做两件裸
`ObjectTemplate` 做不到的事：

1. **造一个真的 Electron `Event` 对象**（`internal::Event::New`），带
   `preventDefault()` / `defaultPrevented`；
2. **把 `defaultPrevented` 读回 C++**（[L36](../../../electron/shell/common/gin_helper/event_emitter.h#L36)
   `return event->GetDefaultPrevented();`）。
   `close()` 要能知道 `e.preventDefault()` 被调过，就靠这个返回值。

而且它必须让 C++ 造出来的对象**就是** JS 的 `EventEmitter` 实例，否则用户的
`app.on('ready', ...)` 不会生效。这条链是**跨语言**的，共三步：

```
lib/browser/init.ts:12 / lib/utility/init.ts:29
  process._linkedBinding('electron_browser_event_emitter')
         .setEventEmitterPrototype(EventEmitter.prototype)
        ↓  存进 static v8::Global
electron_api_event_emitter.cc:19 SetEventEmitterPrototype → Reset(isolate, info[0])
        ↓  取出来
electron_api_event_emitter.cc:42 GetEventEmitterPrototype
        ↓  挂到每个 C++ 类的构造函数 prototype 上
event_emitter_template.cc:15 GetEventEmitterTemplate
  func->Get("prototype")->SetPrototype(context, eventemitter_prototype)
        ↓  由 Constructible 自动继承
constructible.h:100  else if (std::is_base_of<EventEmitterMixin<T>, T>::value)
                     constructor->Inherit(GetEventEmitterTemplate(isolate));
```

注意**顺序依赖**：`GetEventEmitterPrototype` 里有
`CHECK(!...IsEmpty())`（[L43](../../../electron/shell/browser/api/electron_api_event_emitter.cc#L43)）。
如果 init bundle 忘了调 `setEventEmitterPrototype`，任何走
`EventEmitterMixin` 的类第一次建实例都会 **CHECK 崩溃**，
而不是优雅报错 —— 这是「JS 必须先给 C++ 喂原型」的硬约束。

当前主用的 mixin 是 [event_emitter_mixin.h:20](../../../electron/shell/browser/event_emitter_mixin.h#L20)
（27 处继承），它和 `gin_helper::EventEmitter<T>` 的差别是：它不拥有对象，
只通过 `static_cast<T*>(this)->GetWrapper(isolate)` 借 wrapper，
因此可以和 cppgc 的 `gin::Wrappable<T>` 混用。

**沙箱渲染进程没有 Node，所以没有 `events` 模块**：
[lib/common/node-events.ts](../../../electron/lib/common/node-events.ts) 被 bundler
用 alias 顶替（[bundle.mjs:101](../../../electron/build/bundle/bundle.mjs#L101)），
其底层是 C++ 重写的 1,566 行 EventEmitter
（[node_event_emitter.cc](../../../electron/shell/common/gin_helper/node_event_emitter.cc)），
提供 `on/once/off/emit/...` 与 `defaultMaxListeners`，并按 context 缓存在 global 的
`electron:EventEmitter` 私有槽里
（[node_event_emitter.cc:1514](../../../electron/shell/common/gin_helper/node_event_emitter.cc#L1514)
`GetNodeEventEmitterConstructor`）。`electron_common_events` 这个绑定就是把它暴露给 JS
（[electron_api_events.cc:22](../../../electron/shell/common/api/electron_api_events.cc#L22)）。

#### `ObjectTemplateBuilder` —— 往**已存在的**原型上挂，且认 gin_helper 的转换器

[object_template_builder.h:23](../../../electron/shell/common/gin_helper/object_template_builder.h#L23)
的注释直接点明了两条与 `gin::ObjectTemplateBuilder` 的差别：

> This class works like `gin::ObjectTemplateBuilder`, but operates on **existing prototype
> template** instead of creating a new one. It also uses `gin_helper::CreateFunctionTemplate`
> for function templates to support **gin_helper types**.

为什么要「已存在的模板」：Electron 的类往往要先往模板上挂
`destroy`/`isDestroyed`（`gin_helper::Destroyable`，见
[electron_api_web_contents.cc:6669](../../../electron/shell/browser/api/electron_api_web_contents.cc#L6669)），
再挂业务方法。源码里有一句直接对应用途的注释
（[electron_api_web_contents.cc:6669](../../../electron/shell/browser/api/electron_api_web_contents.cc#L6669)）：

> We use `gin_helper::ObjectTemplateBuilder` instead of `gin::ObjectTemplateBuilder` here
> to handle the fact that WebContents is destroyable.

用法上是链式 + **编译期方法指针**
（[object_template_builder.h:51](../../../electron/shell/common/gin_helper/object_template_builder.h#L51)
`SetMethod<&Class::Method>`），注释说明这样「goes straight from V8 to it, with no
callback object to store, unwrap and run through」。
`SetProperty<&Get, &Set>`（[L64](../../../electron/shell/common/gin_helper/object_template_builder.h#L64)）
生成真正的 `SetAccessorProperty`
（[object_template_builder.cc:25](../../../electron/shell/common/gin_helper/object_template_builder.cc#L25)），
不是两个普通方法。

**规模对照**（说明这不是「全用 gin_helper」）：`gin::ObjectTemplateBuilder` 70 处、
`gin_helper::ObjectTemplateBuilder` 12 处。后者集中在「可 destroy / 需要 cppgc 预终结器」的类上：
`WebContents`、`Session`、`BaseWindow`、`BrowserWindow`、`View`、`WebContentsView`、
`WebFrameMain`、`WebFrameRenderer`、`ServiceWorkerMain`、`ImageView`。

`gin_converters/`（46 个文件）是这套机制的另一半：每个
`gin::Converter<T>` 特化只写 `ToV8`/`FromV8` 两个静态函数，
就能让 `T` 出现在任意 API 签名里。代表三例：

- [file_path_converter.h](../../../electron/shell/common/gin_converters/file_path_converter.h)：
  `base::FilePath`，含**控制字符拒绝**（`< 0x20` 直接失败）。
- [callback_converter.h:13](../../../electron/shell/common/gin_converters/callback_converter.h#L13)：
  `base::RepeatingCallback<Sig>` ↔ JS 函数，注释解释了为什么
  **不能**用 `CreateFunctionTemplate`（每次新建模板被 V8 缓存 → 泄漏），
  改走 `CreateFunctionFromTranslator`。
- [std_converter.h](../../../electron/shell/common/gin_converters/std_converter.h)：
  基础类型，`file_path_converter.h` 反过来依赖它做字符转换。

### 3.7 V8 code cache：为什么 bundle id + params 必须逐字一致

构建期有一个 host 工具
[electron_natives_codecache_main.cc](../../../electron/shell/common/electron_natives_codecache_main.cc)，
把每个 bundle 预编译成 V8 code cache 并生成 `electron::internal::Js2cCache<Flavor>()`
（[BUILD.gn:1076](../../../electron/BUILD.gn#L1076)、[L1106](../../../electron/BUILD.gn#L1106)）。
运行时 `CompileBundle` 用 `loader->RefreshCodeCache(cache)`
（[node_util.cc:41](../../../electron/shell/common/node_util.cc#L41)）喂进去，
于是启动时是**反序列化**而不是解析+编译。

**V8 的 code cache key 由三部分组成**，任何一项不同就整份失效：

| 组成 | 来源 | 不一致的后果 |
| --- | --- | --- |
| **源码文本** | `js2c` 生成的 `<type>_init.js` | 改 `lib/` 必然整份失效 |
| **参数名（params hash）** | `CompileAndCall` 传给 `LookupAndCompileFunction` 的参数 | 见下 |
| **snapshot 只读校验和 + `FlagList::Hash()`** | 该 flavor 的 isolate 与 V8 flag 集 | 见下 |

`js2c_bundle_ids.h` 的头注释把前两项的因果关系写得很直白
（[js2c_bundle_ids.h:15](../../../electron/shell/common/js2c_bundle_ids.h#L15)）：

> The ids and params feed V8's code-cache key (source + params hash), so the build-time
> codecache generator must compile each bundle with the **exact same params** its runtime
> `CompileAndCall` site uses -- this header keeps both sides in sync.

这就是为什么 params 不是就地写字面量，而是抽成三个 `constexpr` 数组：
`kWebViewBundleParams`（`{"binding"}`）、`kIsolatedBundleParams`（`{"isolatedApi"}`）、
`kInitBundleParams`（`{"process", "require"}`）——
构建工具（[BundlesForFlavor:49](../../../electron/shell/common/electron_natives_codecache_main.cc#L49)）
和运行时（[LoadEnvironment](../../../electron/shell/common/node_bindings.cc#L1022)）
`#include` 同一个头文件，**由构造保证一致**，而不是靠人记。

后两项决定了「一个进程一种 flavor」。见
[node_natives_code_cache.h:16](../../../electron/shell/common/node_natives_code_cache.h#L16)：

> V8's code cache key includes the non-default flag set and the snapshot's read-only
> checksum, both of which differ per process type, so one cache variant is generated per
> flavor and each process consumes the matching one.

五个 flavor（[node_natives_code_cache.h:19](../../../electron/shell/common/node_natives_code_cache.h#L19)）：
`kSandbox` / `kRenderer` / `kBrowser` / `kUtility` / `kWorker`，
运行时选择器是
[CurrentProcessJs2cCacheFlavor:15](../../../electron/shell/common/node_natives_code_cache.cc#L15)，
GN 侧每 flavor 的 V8 flag 串在 [BUILD.gn:1137](../../../electron/BUILD.gn#L1137)。
注释里还记了一个非显然的 flag：Node.js 在每个初始化它的进程里都会加
`--external-memory-max-reasonable-size=0`（[BUILD.gn:1127](../../../electron/BUILD.gn#L1127)
原文：「Node.js adds `--external-memory-max-reasonable-size=0` in every process that
initializes it (`ProcessGlobalArgsInternal` in `src/node.cc`)」）。

**关键点：不一致不会崩，只会静默变慢。** 头文件写明
「V8 also gracefully falls back to compiling from source on a stale/mismatched blob」
（[node_natives_code_cache.h:42](../../../electron/shell/common/node_natives_code_cache.h#L42)）。
所以需要一个专门的测试来「断言 cache 被消费」而不是「断言程序能跑」：
[spec/api-js2c-code-cache.spec.ts:50](../../../electron/spec/api-js2c-code-cache.spec.ts#L50)
对每个 id 断言 `status[id] === true`。
这个 spec 还有一个必须知道的副作用说明：它**必须另起一个 app 进程**跑，
因为 `spec/index.js` 全局注入 `--js-flags=--expose_gc` 会改变 `FlagList::Hash`，
在 spec runner 内部跑时生产 flavor 的 cache 会（正确地）被拒绝（L14-L20 注释）。

---

## 4. 字符串契约、gin_helper 边界与规模口径

### 4.1 三层之间的字符串契约：4 份手写 + 1 份派生 + 1 份类型声明

以 `electron_browser_web_contents` 为例，同一个名字在**六个**地方出现，
其中 4 处是手写的、1 处是派生出来的、1 处只影响类型：

| # | 层 | 位置 | 写法 | 错配的发现时机 |
| ---: | --- | --- | --- | --- |
| 1 | C++ 定义 | 每个 `electron_api_*.cc` 末尾 | `NODE_LINKED_BINDING_CONTEXT_AWARE(electron_browser_web_contents, Initialize)` | — |
| 2 | C++ 声明 | [node_bindings.cc:144](../../../electron/shell/common/node_bindings.cc#L144) 的 `V` | `void _register_##modname();`（由表**生成**） | **链接期** `undefined reference` |
| 3 | C++ 注册/查表 | [node_bindings.cc:66](../../../electron/shell/common/node_bindings.cc#L66) 的 `V(...)` | `V(electron_browser_web_contents)` | 见下 |
| 4 | JS 取用 | `lib/**/*.ts` | `process._linkedBinding('electron_browser_web_contents')` | **运行期（首次读该导出）** |
| 5 | JS 对外名 | `lib/*/api/module-list.ts` | `{ name: 'webContents', loader: ... }` | **运行期（读属性得 undefined）** |
| 6 | 类型 | [typings/internal-ambient.d.ts:234](../../../electron/typings/internal-ambient.d.ts#L234) 起 43 条重载 | `_linkedBinding(name: 'electron_browser_app'): {...}` | **`tsc` 期**（只覆盖 43/53） |

第 3 份与第 4 份之间的字符串比较发生在
[GetLinkedBinding:621](../../../electron/shell/common/node_bindings.cc#L621) 的
`if (name == #modname)` —— `#modname` 是**唯一的**「表 → 字符串」翻译点，
所以第 3 份其实不是手写字符串，而是**宏参数**。真正的两份手写字符串是
**第 1 份的宏参数** 与 **第 4 份的 `_linkedBinding()` 实参**。

第 6 份只覆盖 53 个名字里的 43 个（差 10 个：
`electron_browser_base_window`、`content_tracing`、`dialog`、`msix_updater`、
`protocol`、`utility_process`、`web_contents`、`window`、
`electron_renderer_web_utils`、`electron_utility_local_ai_handler`），
所以**类型检查抓不到所有拼写错误**，这 10 个只能靠运行期。

另外还有**第 5 处派生契约**容易被忽略：bundle id 不是随意命名的，
它等于「GN `out_file` 相对 `root_gen_dir` 的路径去掉 `.js`」：

```
BUILD.gn:265   out_file = "$root_gen_dir/internal/electron/js2c/browser_init.js"
                     ↓  去掉 .js
js2c_bundle_ids.h:29   kBrowserInitId[] = "internal/electron/js2c/browser_init"
```

改 GN 里的输出路径而不同步改 `js2c_bundle_ids.h`，`CompileBundle` 会拿一个不存在的 id
去查 `BuiltinLoader`，报 `Failed to compile electron script (...)`（
[node_util.cc:49](../../../electron/shell/common/node_util.cc#L49)）而不是缺绑定。
（id 由 `node_js2c` 从路径派生这一点属推断，见 `open_questions`。）

### 4.2 拼错在哪一步暴露：三档

把上面的表压缩成「错在哪 → 何时炸 → 报什么」：

| 错配 | 时机 | 现象 | 定位 |
| --- | --- | --- | --- |
| 宏名 ↔ 表里的 `V(...)` 不一致 | **链接期** | `undefined reference to _register_electron_browser_foo()` | 编译日志，最好定位 |
| 表里有、但 JS 里没人用 | 永不报错 | 死绑定（多注册了一个模块） | 只能靠人工交叉核对 |
| 表名 ↔ `_linkedBinding()` 实参不一致 | **首次 require / 首次求值** | Node 路径：`No such binding was linked: <name>`（[spec/process-binding.spec.ts:20](../../../electron/spec/process-binding.spec.ts#L20) 断言了该文案）<br>沙箱路径：`No such binding: <name>`（[preload_utils.cc:77](../../../electron/shell/renderer/preload_utils.cc#L77)） | 报错文案里带名字，grep 即可 |
| 该绑定**不属于本进程类型** | 首次 require | 同上文案，但**代码本身没错** —— 是「用错了进程」 | [node_bindings.cc:604](../../../electron/shell/common/node_bindings.cc#L604) 的门控 |
| `module-list` 的 `name` 拼错 | 用户读属性时 | `require('electron').xxx` 是 `undefined`，**不抛错** | 最隐蔽，无任何日志 |
| bundle id 拼错 | 启动期 | `Failed to compile electron script (internal/electron/js2c/xxx)` | LOG(ERROR)，进程继续但行为异常 |

**为什么「表名 ↔ JS 实参」不可能是编译期错误**：C++ 侧字符串只在 `GetLinkedBinding`
里比较，JS 侧字符串只在运行时生成，两棵树没有任何构建期交叉引用。

**启动期 vs 首次 require 的差别值得单独记住**，因为 bundle 的 try/catch 策略是**按 bundle 分**的：

- `browser` bundle 在 [targets.mjs:24](../../../electron/build/bundle/targets.mjs#L24) **只有**
  `alwaysHasNode: true`，**没有** `wrapInitWithTryCatch`。
  所以 `lib/browser/init.ts` 里 `_linkedBinding('electron_common_v8_util')`
  （[L64](../../../electron/lib/browser/init.ts#L64)）写错 → **进程启动即失败**。
- `renderer` / `worker` / `webview` / `isolated_renderer` 都带 `wrapInitWithTryCatch`
  （[targets.mjs:31](../../../electron/build/bundle/targets.mjs#L31)、
  [L37](../../../electron/build/bundle/targets.mjs#L37)、
  [L42](../../../electron/build/bundle/targets.mjs#L42)、
  [L46](../../../electron/build/bundle/targets.mjs#L46)），
  失败被「log 而不是 throw」（[targets.mjs:21](../../../electron/build/bundle/targets.mjs#L21)），
  进程能起来但功能缺失 —— **更难查**。

### 4.3 `_linkedBinding` 与 `require('electron')` 的差别

一句话：**前者给「一个 C++ 造的裸 exports 对象」，后者给「这个进程应该看到的那部分 API 的惰性视图」。**

| 维度 | `process._linkedBinding('name')` | `require('electron').xxx` |
| --- | --- | --- |
| 输入 | 绑定名（`electron_browser_*` / `electron_common_*` / ...） | 对外名（`app` / `BrowserWindow` / `net` / ...） |
| 名字来源 | C++ 宏第一个参数 | `module-list.ts` 的 `name` 字段 |
| 粒度 | **一个 C++ `Initialize` 一次**，返回该文件挂上去的全部成员 | **一个逻辑模块**，可能是一个成员、一个类、或一个 JS 包装 |
| 时机 | 调用即执行 `Initialize`（同一 context 内缓存） | **惰性**，`defineProperties` 建的是 getter，读属性才触发 |
| 可见性 | 受**进程类型**门控（5 张表） | 受**目标 bundle** 的 `exports/electron.ts` 门控（40+2 / 6+2 / 4） |
| 有无包装 | 无。`exports` 就是 C++ 直接 `Set` 的那个对象 | 有。可能套一层 JS 类（`BrowserWindow`、`Session`）、也可能只解构成员 |
| 稳定性 | 内部契约，名字随时可改（`typings` 里 43 条是「内部 ambient」） | 公开契约，受 semver 约束 |
| 谁能用 | 有 `process` 的 bundle；无 Node 的 bundle 靠 [lib/webview/process.ts:10](../../../electron/lib/webview/process.ts#L10) 的 shim | 所有 bundle（`electron` 别名在 bundler 层就固定了） |

**「多包装了什么」的三个具体层次**，按包装厚度递增：

1. **零包装**：`{ name: 'crashReporter', loader: () => process._linkedBinding('electron_browser_crash_reporter') }`
   （[module-list.ts:13](../../../electron/lib/browser/api/module-list.ts#L13)）。
   两者完全同一对象。
2. **取成员**：`ImageView` / `MessageChannelMain` / `Notification` 等
   （[module-list.ts:18](../../../electron/lib/browser/api/module-list.ts#L18)、
   [L24](../../../electron/lib/browser/api/module-list.ts#L24)），
   多了一层「从 exports 里挑一个键」。
3. **JS 类包装**：`require('./browser-window')` 之类
   （[module-list.ts:9](../../../electron/lib/browser/api/module-list.ts#L9)）——
   这里 JS 侧可以加参数校验、默认值、把 `new` 转发给 C++ 构造器。
   这是「为什么 `new BrowserWindow()` 的签名能和 C++ 不完全一一对应」的原因。

**为什么不全用 `require('electron')`**：主进程 37 个绑定里，`module-list` 只暴露 40 个名字，
且有些名字是纯 JS 模块（`net-log`、`share-menu`）；反过来 `electron_browser_ipc_dispatch`
这类绑定**根本不该出现在公开 API 面上**（它是 `lib/browser/ipc-dispatch.ts` 的内部通道）。
两层分开，才使得「内部绑定改名」不影响公开 API。

### 4.4 7 个 bundle × 4 种进程类型的映射

7 个 id 全在 [js2c_bundle_ids.h:24-33](../../../electron/shell/common/js2c_bundle_ids.h#L24)：

| bundle id（省略 `internal/electron/js2c/`） | 常量 | 谁执行 | 触发点 | params |
| --- | --- | --- | --- | --- |
| `browser_init` | `kBrowserInitId` | 主进程 | [LoadEnvironment:1022](../../../electron/shell/common/node_bindings.cc#L1022) 拼 id | `kInitBundleParams` |
| `renderer_init` | `kRendererInitId` | 渲染进程（有 Node） | 同上 | `kInitBundleParams` |
| `worker_init` | `kWorkerInitId` | Web Worker / AudioWorklet | 同上（`ProcessType()`=`worker`） | `kInitBundleParams` |
| `utility_init` | `kUtilityInitId` | utility 进程（Node service） | 同上 | `kInitBundleParams` |
| `node_init` | `kNodeInitId` | 所有需要 ASAR/`fork` 的 Node 环境 | [OnNodePreload:1218](../../../electron/shell/common/node_bindings.cc#L1218) → [L1248](../../../electron/shell/common/node_bindings.cc#L1248) | `kInitBundleParams` |
| `isolated_bundle` | `kIsolatedBundleId` | 渲染进程的 isolated world | [renderer_client_base.cc:762](../../../electron/shell/renderer/renderer_client_base.cc#L762) | `kIsolatedBundleParams` = `{isolatedApi}` |
| `webview_bundle` | `kWebViewBundleId` | 沙箱渲染进程（`webviewTag` 开启时） | [electron_sandboxed_renderer_client.cc:132](../../../electron/shell/renderer/electron_sandboxed_renderer_client.cc#L132) | `kWebViewBundleParams` = `{binding}` |

**`ProcessType()` 只能产出 4 个字符串，却在 `LoadEnvironment` 里拼出 4 个 id** ——
也就是说 **7 个里有 3 个不经过这条拼接**：

```
ProcessType() ∈ {browser, renderer, worker, utility}
        ↓  "internal/electron/js2c/" + typ + "_init"
     ┌──────────┬─────────────┬────────────┬─────────────┐
  browser_init  renderer_init  worker_init  utility_init     ← 4 个，靠字符串拼接
     ↑
  另有 3 个靠常量直接引用：
  node_init / isolated_bundle / webview_bundle
```

这解释了为什么 `JoinAppCode` 的 `browser_env_ != kBrowser` 早退
（[node_bindings.cc:1113](../../../electron/shell/common/node_bindings.cc#L1113)）：
只有主进程需要「等用户 main 脚本同步跑完」。

按进程类型汇总「一个进程到底跑几个 bundle」：

| 进程（`--type`） | BrowserEnvironment | init bundle | 额外 bundle |
| --- | --- | --- | --- |
| 空（主进程） | `kBrowser` | `browser_init` | `node_init`（若 fork 子 Node 进程则在对侧）；contextIsolation 下另跑 `isolated_bundle` |
| `renderer`（有 Node） | `kRenderer` | `renderer_init` | `node_init`、`isolated_bundle`、`webview_init`（`webviewTag` 开启时） |
| `renderer`（沙箱） | `kRenderer` | 无（无 Node 环境） | `webview_bundle`、preload 由 C++ 直接注入 |
| `renderer` 里的 Worker | `kWorker` | `worker_init` | `node_init` |
| `utility` | `kUtility` | `utility_init` | `node_init` |
| `utility` + `--utility-sub-type=node.mojom.NodeService` | `kUtility` | `utility_init` | `node_init` |
| `gpu-process` | 不创建 `NodeBindings` | — | — |

> **沙箱渲染进程是唯一「注册了绑定、但不执行 init bundle」的分支。** 这条差异很容易读错：
>
> - 它**确实**注册绑定 —— `ElectronSandboxedRendererClient` 的构造函数里直接调
>   [NodeBindings::RegisterBuiltinBindings()](../../../electron/shell/renderer/electron_sandboxed_renderer_client.cc#L41)。
>   这就是第 3.1 节「显式注册而非 `__attribute__((constructor))`」的**全部价值兑现点**：
>   不需要 `NodeBindings` 实例、不需要 `uv_loop`、不需要 `node::Environment`。
> - 它**不**调 `CreateEnvironment`，因此没有 `node::Environment`、没有 `ProcessType()` 可拼，
>   也就**没有 `<type>_init`**。它的 JS 全部由 C++ 在 `DidCreateScriptContext` 里注入
>   （`webview_bundle` + preload）。
> - 绑定查询走 [preload_utils::GetBinding](../../../electron/shell/renderer/preload_utils.cc#L64)
>   那条「无 Environment」路径（`NodeBindings::GetLinkedBinding` 直接查表），
>   而不是 Node 的 linked 注册表。
>
> 换句话说：**注册走静态表，执行走 bundle，两者互不依赖** —— 沙箱渲染进程正是
> 把这两件事拆开之后才能成立的配置。

### 4.5 规模数字与口径（含与 00-overview 的三处出入）

| 指标 | 本文实测 | 复现命令 / 口径 |
| --- | ---: | --- |
| 宏定义处数 | **54** | `grep -rn "NODE_LINKED_BINDING_CONTEXT_AWARE(" --include=*.cc shell/ \| grep -v define \| wc -l` → 54（36 browser / 11 common / 5 renderer / 1 services / 1 utility） |
| 表字面量 `V(...)` 条数 | **56** | 37 + 9 + 5 + 4 + 1；utility 表里那 1 条是嵌套宏 `ELECTRON_UTILITY_PROMPT_API_BINDINGS(V)`（[L134](../../../electron/shell/common/node_bindings.cc#L134)） |
| 展开后声明条数 | **57** | 嵌套宏在 `ENABLE_PROMPT_API` 为真时展开出 `electron_utility_local_ai_handler`（[L124-L125](../../../electron/shell/common/node_bindings.cc#L124)）；该 flag 默认 `true`（[buildflags.gni:15](../../../electron/buildflags/buildflags.gni#L15)） |
| 唯一声明名 | **54** | 57 − 3 条跨表重复（`electron_browser_event_emitter`、`electron_browser_system_preferences`、`electron_common_net` 同时出现在 browser 与 utility 表） |
| `lib/` 下 `_linkedBinding(` 调用点 | **74** | 正则需跨行（`\s*` + `re.S`），有 3 处调用写成两行 |
| `lib/` 下唯一名字 | **53** | 74 次调用去重；涉及 57 个文件 |
| 出现次数最高 | **6 次（并列）** | `electron_common_v8_util` 与 `electron_renderer_web_frame` 各 6 次 |
| `typings` 重载条数 | **43** | `grep -c "_linkedBinding(name: '" typings/internal-ambient.d.ts` |
| `module-list` 条数 | **40 / 6 / 2 / 4** | browser / renderer / common / utility |
| bundle id 个数 | **7** | [js2c_bundle_ids.h:24](../../../electron/shell/common/js2c_bundle_ids.h#L24) 起 |
| code cache flavor 个数 | **5** | `kSandbox / kRenderer / kBrowser / kUtility / kWorker` |
| `gin_helper` / `gin_converters` 文件数 | **59 / 46** | `ls \| wc -l` |

**闭合关系（这是最有价值的一张表，说明契约真的自洽）**：

```
宏定义 54  ==  展开后唯一声明名 54        → 声明但未定义 0，定义但未声明 0
                  └─ 其中 53 个被 lib/ 引用（53 个唯一名）
                  └─ 剩下 1 个 electron_common_testing 只被 spec/ 使用
                     （spec/process-binding.spec.ts 以外，spec/api-js2c-code-cache.spec.ts:66
                       用 isTestingBindingAvailable() 门控）
```

即：**54 定义 = 54 声明；53 被产品代码消费；1 个仅在测试构建里被消费。**

#### 与 00-overview 3.3 节的三处出入（已核对，本文为准）

| # | 00-overview 说法 | 本文实测 | 差异原因 |
| ---: | --- | --- | --- |
| 1 | 「56 条声明，**53 个唯一名**」 | 字面量 56 条 → 唯一 **53** ✅；但**展开后**是 57 条 → 唯一 **54** | 00-overview 的 53 是「字面量 56 去重」的结果，没展开 utility 表里的嵌套宏。两个数都对，但必须标口径 |
| 2 | 「定义但不在表里 **1 个**：`electron_utility_local_ai_handler`（嵌套宏没展开，属统计口径差异）」 | **0 个** | 结论方向正确但数字应为 0：展开嵌套宏后它与 54 条定义**完全闭合**。建议改成「展开后 0 差异」 |
| 3 | 「`lib/` 下 `_linkedBinding(` 74 次、**49 个唯一名字**」 | 74 次 ✅，唯一名 **53** | 49 来自「单行 + `process.` 前缀」的正则口径，漏掉了 3 处跨行调用（`crash-reporter.ts`、`msix-update-win.ts`、`desktop-capturer.ts`）和 1 处 `process\n  ._linkedBinding`（[lib/browser/init.ts:63](../../../electron/lib/browser/init.ts#L63)）。三种口径：49（单行+前缀）/ 50（单行任意接收者）/ **53（跨行感知）** |
| 4 | 「最多 `electron_renderer_web_frame` 6 次」 | 6 次 ✅，但**并列** | `electron_common_v8_util` 也是 6 次 |

> **口径建议**：以后写「N 条声明」时，明确是「字面量」还是「预处理展开后」。
> 前者 56、后者 57，唯一名分别是 53 / 54。三个数字都不错，混用就会得出
> 假的「定义与声明不闭合」结论。

### 4.6 为什么 `ELECTRON_UTILITY_BINDINGS` 里混着 3 个 `electron_browser_*`

utility 表 4 条里有 3 条与 browser 表重复：
`electron_browser_event_emitter`、`electron_browser_system_preferences`、`electron_common_net`
（[node_bindings.cc:130](../../../electron/shell/common/node_bindings.cc#L130)）。

**前缀 `electron_browser_` 指的是「实现放在 `shell/browser/api/`」，不是「只有浏览器进程能用」。**
utility 进程（Node service）确实需要这三样：

- `event_emitter`：utility 进程的 `lib/utility/init.ts:29` 也要
  `setEventEmitterPrototype(EventEmitter.prototype)`，否则
  `parentPort`（[lib/utility/init.ts:31](../../../electron/lib/utility/init.ts#L31)）没法 emit 事件；
- `system_preferences`：`module-list` 里 utility 把 browser 那份直接复用
  （[lib/utility/api/module-list.ts:6](../../../electron/lib/utility/api/module-list.ts#L6)）；
- `common_net`：utility 的 `net` 模块需要 `isOnline` / `resolveHost`
  （[lib/utility/api/net.ts:6](../../../electron/lib/utility/api/net.ts#L6)）。

代价是**同一份 `_register_*` 只能被注册一次**（Node 的 linked 注册表不允许同 id 重复），
所以这两个进程**不可能同时存在** —— 这没问题，因为它们是不同进程。
真正的风险在反向：如果哪天把 utility 表改成「引用 browser 表」，
会因为 `#modname` 字符串化生成重复的 `if` 分支而静默只命中第一个。
现在的写法（各表独立列全名）就是为了让每个进程的注册集合显式可读。

### 4.7 三个「反向设计」的代价与收益

| 决策 | 做法 | 代价 | 收益 |
| --- | --- | --- | --- |
| 绑定用「字符串名字」而不是 IDL | 宏参数 == `V(...)` == `_linkedBinding()` 实参，**4 份手写** | 拼错只在链接期/运行期暴露，**无编译期检查**；`module-list` 的 `name` 拼错完全静默 | 加一个 API 只需在 3 处各加一行，**不动任何构建系统**；改名不必改 IDL/重新生成 |
| 显式注册而非 `__attribute__((constructor))` | `RegisterBuiltinBindings()` 手写调用 | 必须维护两张同步的 `if` 门控（注册 + 查表） | 能按进程类型精确裁剪；能在**没有 `node::Environment`** 的沙箱里查表（[preload_utils.cc:74](../../../electron/shell/renderer/preload_utils.cc#L74)） |
| JS 预先打成 7 个 bundle 嵌进二进制 + code cache | `js2c` + `Js2cCache<Flavor>` | 改 `lib/` 必须重建二进制（`npm start` 看不到效果）；5 份 cache 各约 6.5 MB | 启动时**零文件 IO**；bundle 内容被 try/catch 包裹（除 browser）使得渲染进程启动容错 |
| `EventEmitter` 原型由 JS 反向喂给 C++ | `setEventEmitterPrototype` + `CHECK(!IsEmpty())` | 顺序耦合：init bundle 漏调 → **CHECK 崩溃**而非优雅降级 | C++ 对象拿到的是**真正的 Node `EventEmitter` 原型**，`app.on(...)` 天然可用，不需要在 C++ 里重实现整套 `_events` 语义 |

---

## 5. 排查手段

按「现象」索引。**全部只读命令，禁用 `npx`**（仓库 `CLAUDE.md` 硬规则）。

| 现象 | 先看 | 说明 |
| --- | --- | --- |
| `No such binding was linked: <name>` | [node_bindings.cc:621](../../../electron/shell/common/node_bindings.cc#L621) | 名字不在本进程的表里，或宏参数与之拼写不一致 |
| `No such binding: <name>`（沙箱渲染进程） | [preload_utils.cc:77](../../../electron/shell/renderer/preload_utils.cc#L77) | 走的是 `GetLinkedBinding` 而非 Node 的注册表；同样先查表 |
| `undefined reference to _register_<name>` | [node_bindings.cc:144](../../../electron/shell/common/node_bindings.cc#L144) | 表里有 `V(name)` 但没有任何 .cc 定义该宏 → **链接期**错配 |
| `require('electron').xxx` 是 `undefined`，无报错 | [module-list.ts:4](../../../electron/lib/browser/api/module-list.ts#L4) | `name` 字段拼错，或该模块不在**本进程**的 `exports/electron.ts` 里 |
| `Failed to compile electron script (internal/electron/js2c/...)` | [node_util.cc:49](../../../electron/shell/common/node_util.cc#L49) | bundle id 不存在：查 [js2c_bundle_ids.h:24](../../../electron/shell/common/js2c_bundle_ids.h#L24) 与 [BUILD.gn:265](../../../electron/BUILD.gn#L265) 是否同步 |
| 用户 `main` 脚本里的异常没进 `uncaughtException` | [node_bindings.cc:1012](../../../electron/shell/common/node_bindings.cc#L1012) | init bundle 故意不套 `v8::TryCatch`；若被别的层套住就会吞 |
| `app.on(...)` 完全不触发（自定义 emitter 无效） | [electron_api_event_emitter.cc:43](../../../electron/shell/browser/api/electron_api_event_emitter.cc#L43) | `setEventEmitterPrototype` 没被调用 → `CHECK` 会崩；若只是没生效，查 [event_emitter_template.cc:15](../../../electron/shell/common/gin_helper/event_emitter_template.cc#L15) 的模板缓存是否命中旧模板 |
| 渲染进程启动后功能缺失但进程活着 | [targets.mjs:31](../../../electron/build/bundle/targets.mjs#L31) | `wrapInitWithTryCatch: true` 把 init bundle 的异常降级成 log |
| 改了 `lib/` 但 `npm start` 没变化 | [BUILD.gn:304](../../../electron/BUILD.gn#L304) | `lib/` 被 `electron_js2c` 打进二进制，必须重建 |
| 启动变慢但功能正常 | [node_natives_code_cache.cc:15](../../../electron/shell/common/node_natives_code_cache.cc#L15) | code cache flavor 选错或 flag 集变了 → V8 静默从源码编译 |
| 想确认某个绑定是否被消费 | [spec/api-js2c-code-cache.spec.ts:48](../../../electron/spec/api-js2c-code-cache.spec.ts#L48) | 该 spec 断言「cache 被 **consumed**」而非「程序能跑」 |

**可复制的只读命令**：

```bash
cd /home/edwin/SourceCode/electron

# 某个名字定义在哪、被哪张表登记、被哪些 JS 引用（三处一次看全）
grep -rn "electron_browser_web_contents" \
  shell/browser/api/electron_api_web_contents.cc \
  shell/common/node_bindings.cc \
  lib/

# 某个绑定在哪些进程可用（看它出现在哪几张表）
awk '/^#define ELECTRON_(BROWSER|COMMON|RENDERER|UTILITY|TESTING)_BINDINGS/,/^$/' \
  shell/common/node_bindings.cc | grep -n "electron_common_net"

# 交叉核对：表里声明了但没人定义（应为空 → 说明链接不会失败）
comm -23 \
  <(grep -ho "V(electron_[a-z_]*)" shell/common/node_bindings.cc | sed 's/V(//;s/)//' | sort -u) \
  <(grep -rho "NODE_LINKED_BINDING_CONTEXT_AWARE(electron_[a-z_]*" shell/ \
      | sed 's/.*(//' | sort -u)

# lib/ 下所有 _linkedBinding 调用点（跨行感知，得 53 个唯一名）
python3 -c "
import re,glob
names=set()
for p in glob.glob('lib/**/*.ts',recursive=True)+glob.glob('lib/**/*.js',recursive=True):
    names|=set(re.findall(r\"_linkedBinding\(\s*'([A-Za-z0-9_]+)'\s*\)\",open(p).read(),re.S))
print(len(names)); print('\n'.join(sorted(names)))"

# bundle id 与 GN 输出路径是否一致（应逐行对应）
grep -n 'out_file = "\$root_gen_dir/internal/electron/js2c' BUILD.gn
grep -n 'internal/electron/js2c' shell/common/js2c_bundle_ids.h
```

---

## 6. 与其他流程的衔接

| 本文提到 | 深入阅读 |
| --- | --- |
| `content::ContentMain`、`ElectronMainDelegate` hooks、`ElectronBrowserMainParts` 生命周期、`PostEarlyInitialization` 里建 Node 环境、`LoadEnvironment` 的调用者 | FLOW-01 启动时序（`01-boot-sequence.md`） |
| 37 条 browser 绑定背后的业务语义（`app` / `session` / `net` / `protocol`） | FLOW-03 主进程 API（`03-main-api-app-session.md`） |
| `electron_browser_base_window` / `_window` / `_view` / `_tray` / `_menu` 的 C++ 类层次 | FLOW-04 窗口与 UI（`04-window-ui.md`） |
| `electron_browser_web_contents`（7,119 行实现）与 `_web_contents_view` | FLOW-05 webContents 与导航（`05-webcontents-navigation.md`） |
| `electron_browser_ipc_dispatch` / `_message_port` / `electron_renderer_ipc` / `electron_utility_parent_port` | FLOW-06 进程模型与 IPC（`06-process-model-ipc.md`） |
| `electron_renderer_context_bridge` / `_web_frame` / `_web_utils`、`isolated_bundle`、`webview_bundle`、沙箱无 Environment 路径 | FLOW-07 渲染进程与 preload（`07-renderer-preload.md`） |
| `electron_bundle` / `electron_js2c` / rolldown / `build/js2c.py` / `Js2cCache<Flavor>` 的构建侧细节 | FLOW-08 构建与 patches（`08-build-patches.md`） |
| 三层绑定的盒图与进程模型总表 | [00-overview](./00-overview.md) 第 3.2 / 3.3 节 |
| 全部 anchor_id 与切分依据 | [plan.md](../plan/plan.md) 第三节 |

**本文发出的两个 handoff（都是广播型，单向发出，不要求对端回执）**：

| anchor | 方向 | 声明的 peer | 实际消费方 | 本文交付什么 |
| --- | --- | --- | --- | --- |
| `H-BINDING-TABLE` | out（广播） | FLOW-06（代表消费方登记） | FLOW-03 / 04 / 05 / 06 / 07 各自按需引用 | 5 张表的**完整成员清单**与进程门控规则（3.2）、名字字符串契约与三档失败时机（4.1 / 4.2）、`GetLinkedBinding` 这个唯一翻译点。下游读某个 `electron_api_*.cc` 时，用这里的规则判断「它在我的进程里可见吗」 |
| `H-JS2C-BUNDLE` | out（广播） | FLOW-08 | FLOW-08（构建侧展开） | 7 个 bundle id 的常量与字面量（3.4 / 4.4）、`<type>_init` 的拼接规则、5 个 code cache flavor 与「id + params 必须逐字一致」的约束（3.7）、`js2c_bundle_ids.h` 作为构建期与运行期的**唯一同步点** |

> `H-BINDING-TABLE` 之所以是广播而不是 `in`：它由本文（FLOW-02）**产出**，不是从 FLOW-01 接收的。
> 一个文档无法对五个对端做双向闭合，故按广播处理（`verify_structure.py` 的广播白名单）。
>
> 本文**不**声明对 FLOW-01 的 handoff 依赖。本文只用到 `node_bindings.cc` 内部行号；
> `PostEarlyInitialization` 里 `NodeBindings` 四个方法的具体调用行
> （[electron_browser_main_parts.cc:310](../../../electron/shell/browser/electron_browser_main_parts.cc#L310)
> `Initialize`、[L323](../../../electron/shell/browser/electron_browser_main_parts.cc#L323)
> `CreateEnvironment`、[L332](../../../electron/shell/browser/electron_browser_main_parts.cc#L332)
> `SetUpIsolate`、[L371](../../../electron/shell/browser/electron_browser_main_parts.cc#L371)
> `LoadEnvironment`）属于 FLOW-01 的叙事线，本文只在需要时引用其结果，不展开论证。

**本文从 FLOW-08 反向依赖、但已自行确认的部分**（避免重复劳动）：
`build/bundle/bundle.gni:9` 的 `electron_bundle` 模板、`BUILD.gn:262` 的 7 个 target、
`BUILD.gn:304` 的 `electron_js2c` action、`build/js2c.py` 的 18 行转发脚本。

---

## 7. 锚点表

| 符号 | 文件:行号 | 作用 |
| --- | --- | --- |
| `NODE_LINKED_BINDING_CONTEXT_AWARE` | [node_includes.h:48](../../../electron/shell/common/node_includes.h#L48) | 第 1 层宏定义，展开成 `_register_*` + `get_linked_module_*` |
| `get_linked_module_` | [node_includes.h:50](../../../electron/shell/common/node_includes.h#L50) | 不经 `node::Environment` 直接取 `node_module*` 的入口 |
| `ELECTRON_BROWSER_BINDINGS` | [node_bindings.cc:66](../../../electron/shell/common/node_bindings.cc#L66) | 主进程绑定表，字面量 37 条 |
| `ELECTRON_COMMON_BINDINGS` | [node_bindings.cc:105](../../../electron/shell/common/node_bindings.cc#L105) | 跨进程公共表 9 条，所有有 Node 的进程无条件注册 |
| `ELECTRON_RENDERER_BINDINGS` | [node_bindings.cc:116](../../../electron/shell/common/node_bindings.cc#L116) | 渲染进程表 5 条 |
| `ELECTRON_UTILITY_PROMPT_API_BINDINGS` | [node_bindings.cc:124](../../../electron/shell/common/node_bindings.cc#L124) | 嵌套宏：`ENABLE_PROMPT_API` 为真才展开出 1 条 |
| `ELECTRON_UTILITY_BINDINGS` | [node_bindings.cc:130](../../../electron/shell/common/node_bindings.cc#L130) | utility 表 4 条 + 1 条嵌套，含 3 个 `electron_browser_*` |
| `ELECTRON_TESTING_BINDINGS` | [node_bindings.cc:137](../../../electron/shell/common/node_bindings.cc#L137) | 仅 `DCHECK_IS_ON()` 编译，1 条 |
| `_register_` | [node_bindings.cc:145](../../../electron/shell/common/node_bindings.cc#L145) | 前向声明展开点，决定「表名 vs 宏名」错配在链接期暴露 |
| `RegisterBuiltinBindings` | [node_bindings.cc:602](../../../electron/shell/common/node_bindings.cc#L602) | 按进程类型逐个调 `_register_##modname()` |
| `GetLinkedBinding` | [node_bindings.cc:621](../../../electron/shell/common/node_bindings.cc#L621) | `name == #modname` —— 三层契约唯一的「表→字符串」翻译点 |
| `NodeBindings::Initialize` | [node_bindings.cc:689](../../../electron/shell/common/node_bindings.cc#L689) | 注册绑定 + 装进程默认 code cache 的入口 |
| `InstallProcessCodeCache` | [node_bindings.cc:708](../../../electron/shell/common/node_bindings.cc#L708) | 把构建期 cache 设为进程默认，覆盖此后所有 `BuiltinLoader` |
| `SetUpIsolate` | [node_bindings.cc:765](../../../electron/shell/common/node_bindings.cc#L765) | 装 Node 需要的 isolate 级回调（fatal/OOM/WASM/ESM/microtask） |
| `node::SetIsolateUpForNode` | [node_bindings.cc:826](../../../electron/shell/common/node_bindings.cc#L826) | 真正把上面那套 settings 应用给 V8 |
| `CreateEnvironment` | [node_bindings.cc:834](../../../electron/shell/common/node_bindings.cc#L834) | 建 `node::Environment`，`process.type` 在此设定 |
| `kNoAddonPermissionForLinkedBindings` | [node_bindings.cc:884](../../../electron/shell/common/node_bindings.cc#L884) | 让 linked binding 豁免 `--allow-addons` 权限门 |
| `process.type` | [node_bindings.cc:933](../../../electron/shell/common/node_bindings.cc#L933) | 第 3 层 JS 分支的唯一依据 |
| `LoadEnvironment` | [node_bindings.cc:1001](../../../electron/shell/common/node_bindings.cc#L1001) | 执行本进程 init bundle 的发射点 |
| `bundle_id` | [node_bindings.cc:1022](../../../electron/shell/common/node_bindings.cc#L1022) | `"internal/electron/js2c/" + ProcessType() + "_init"` 拼接 |
| `ProcessType` | [node_bindings.cc:1050](../../../electron/shell/common/node_bindings.cc#L1050) | 4 种 `BrowserEnvironment` → 4 个字符串 |
| `JoinAppCode` | [node_bindings.cc:1111](../../../electron/shell/common/node_bindings.cc#L1111) | 仅主进程，等用户 `main` 脚本同步跑完 |
| `OnNodePreload` | [node_bindings.cc:1218](../../../electron/shell/common/node_bindings.cc#L1218) | `node_init` 的独立入口，只对 principal realm 生效 |
| `kNodeInitId` | [node_bindings.cc:1248](../../../electron/shell/common/node_bindings.cc#L1248) | `node_init` bundle 的实际调用点 |
| `NodeBindings` | [node_bindings.h:132](../../../electron/shell/common/node_bindings.h#L132) | 绑定层与 Node 的核心桥接类 |
| `BrowserEnvironment` | [node_bindings.h:134](../../../electron/shell/common/node_bindings.h#L134) | 4 种环境枚举，是 bundle 与表门控的输入 |
| `kWebViewBundleId` | [js2c_bundle_ids.h:24](../../../electron/shell/common/js2c_bundle_ids.h#L24) | 7 个 bundle id 起始处 |
| `kNodeInitId` | [js2c_bundle_ids.h:28](../../../electron/shell/common/js2c_bundle_ids.h#L28) | `node_init` id，唯一不靠 `ProcessType()` 拼的 `_init` |
| `kBrowserInitId` | [js2c_bundle_ids.h:29](../../../electron/shell/common/js2c_bundle_ids.h#L29) | `browser_init` id，必须与 GN `out_file` 一致 |
| `kWorkerInitId` | [js2c_bundle_ids.h:33](../../../electron/shell/common/js2c_bundle_ids.h#L33) | `worker_init` id |
| `kInitBundleParams` | [js2c_bundle_ids.h:43](../../../electron/shell/common/js2c_bundle_ids.h#L43) | `{"process","require"}`：构建期与运行期共享的 params 定义 |
| `MakeBundleParams` | [js2c_bundle_ids.h:49](../../../electron/shell/common/js2c_bundle_ids.h#L49) | 把 `constexpr` 数组转成 `v8::LocalVector<v8::String>` |
| `CompileBundle` | [node_util.cc:25](../../../electron/shell/common/node_util.cc#L25) | 用 `BuiltinLoader::LookupAndCompileFunction` 编译 bundle |
| `RefreshCodeCache` | [node_util.cc:41](../../../electron/shell/common/node_util.cc#L41) | 把构建期 cache 喂给 `BuiltinLoader`（`insert_or_assign`） |
| `CompileAndCall` | [node_util.cc:53](../../../electron/shell/common/node_util.cc#L53) | 编译 + 调用 + `TryCatch`（init bundle 刻意不用它） |
| `InstallProcessCodeCache` | [node_util.cc:88](../../../electron/shell/common/node_util.cc#L88) | `SetProcessDefaultCodeCache`，进程级一次 |
| `CurrentProcessJs2cCacheFlavor` | [node_natives_code_cache.cc:15](../../../electron/shell/common/node_natives_code_cache.cc#L15) | 运行时按进程类型选 5 个 flavor 之一 |
| `GetNativesCodeCache` | [node_natives_code_cache.cc:42](../../../electron/shell/common/node_natives_code_cache.cc#L42) | flavor → 具体 cache 向量的分发 |
| `Js2cCacheFlavor` | [node_natives_code_cache.h:19](../../../electron/shell/common/node_natives_code_cache.h#L19) | 5 个 flavor 的枚举与各自语义注释 |
| `BundlesForFlavor` | [electron_natives_codecache_main.cc:49](../../../electron/shell/common/electron_natives_codecache_main.cc#L49) | 构建期决定每个 flavor 编译哪些 bundle |
| `SetEagerCompile` | [electron_natives_codecache_main.cc:207](../../../electron/shell/common/electron_natives_codecache_main.cc#L207) | 连内层函数一起预编译，避免运行时惰性编译 |
| `CreateCodeCacheForFunction` | [electron_natives_codecache_main.cc:226](../../../electron/shell/common/electron_natives_codecache_main.cc#L226) | 真正产出 code cache blob |
| `GetBinding` | [preload_utils.cc:64](../../../electron/shell/renderer/preload_utils.cc#L64) | 无 `node::Environment` 时的绑定查找实现 |
| `GetLinkedBinding` | [preload_utils.cc:74](../../../electron/shell/renderer/preload_utils.cc#L74) | 沙箱渲染进程直接查表的调用点 |
| `No such binding` | [preload_utils.cc:77](../../../electron/shell/renderer/preload_utils.cc#L77) | 沙箱路径的报错文案，带名字便于 grep |
| `kIsolatedBundleId` | [renderer_client_base.cc:762](../../../electron/shell/renderer/renderer_client_base.cc#L762) | `isolated_bundle` 的执行点（contextIsolation） |
| `kWebViewBundleId` | [electron_sandboxed_renderer_client.cc:132](../../../electron/shell/renderer/electron_sandboxed_renderer_client.cc#L132) | `webview_bundle` 的执行点（沙箱 + webviewTag） |
| `electron_renderer_ipc` | [electron_sandboxed_renderer_client.cc:120](../../../electron/shell/renderer/electron_sandboxed_renderer_client.cc#L120) | 沙箱渲染进程预取 `ipcRenderer` 的绑定名 |
| `BrowserEnvironment` | [web_worker_observer.cc:60](../../../electron/shell/renderer/web_worker_observer.cc#L60) | Worker 用 `kWorker` 建 `NodeBindings`，但所在进程仍是 renderer |
| `Wrappable` | [wrappable.h:22](../../../electron/shell/common/gin_helper/wrappable.h#L22) | C++ 对象 ↔ V8 wrapper 的身份绑定 |
| `WrappableBase` | [wrappable_base.h:33](../../../electron/shell/common/gin_helper/wrappable_base.h#L33) | 弱 `v8::Global` wrapper + 弱回调作为析构信号 |
| `EventEmitter` | [event_emitter.h:19](../../../electron/shell/common/gin_helper/event_emitter.h#L19) | C++ 侧 `Emit()`，返回 `defaultPrevented` |
| `EventEmitterMixin` | [event_emitter_mixin.h:20](../../../electron/shell/browser/event_emitter_mixin.h#L20) | 当前主用的 emitter mixin，可与 cppgc `gin::Wrappable` 混用 |
| `ObjectTemplateBuilder` | [object_template_builder.h:23](../../../electron/shell/common/gin_helper/object_template_builder.h#L23) | 往**已存在的**原型模板上挂方法，且认 gin_helper 转换器 |
| `SetMethod` | [object_template_builder.h:42](../../../electron/shell/common/gin_helper/object_template_builder.h#L42) | 链式 `SetMethod<&Class::Method>`，无回调对象中转 |
| `GetEventEmitterTemplate` | [event_emitter_template.cc:15](../../../electron/shell/common/gin_helper/event_emitter_template.cc#L15) | 把 JS `EventEmitter.prototype` 接到 C++ 构造函数的 prototype 上 |
| `SetEventEmitterPrototype` | [electron_api_event_emitter.cc:19](../../../electron/shell/browser/api/electron_api_event_emitter.cc#L19) | JS 反向喂原型的接住点 |
| `GetEventEmitterPrototype` | [electron_api_event_emitter.cc:42](../../../electron/shell/browser/api/electron_api_event_emitter.cc#L42) | `CHECK(!IsEmpty())`：漏调 `setEventEmitterPrototype` 会崩 |
| `GetNodeEventEmitterConstructor` | [node_event_emitter.cc:1514](../../../electron/shell/common/gin_helper/node_event_emitter.cc#L1514) | 无 Node 环境下 C++ 重写的 EventEmitter，按 context 缓存 |
| `browserModuleList` | [module-list.ts:4](../../../electron/lib/browser/api/module-list.ts#L4) | 主进程 40 条「对外名 → loader」 |
| `rendererModuleList` | [module-list.ts:2](../../../electron/lib/renderer/api/module-list.ts#L2) | 渲染进程 6 条 |
| `commonModuleList` | [module-list.ts:2](../../../electron/lib/common/api/module-list.ts#L2) | 两进程共享 2 条（`nativeImage` / `shell`） |
| `utilityNodeModuleList` | [module-list.ts:2](../../../electron/lib/utility/api/module-list.ts#L2) | utility 4 条，**不并 common** |
| `defineProperties` | [define-properties.ts:22](../../../electron/lib/common/define-properties.ts#L22) | 每条模块变 getter，实现 `require('electron')` 的惰性 |
| `makeElectronModule` | [init.ts:80](../../../electron/lib/common/init.ts#L80) | 往 `Module._cache` 塞假 `electron` 模块 |
| `_resolveFilename` | [init.ts:116](../../../electron/lib/common/init.ts#L116) | 5 个模块名全部改写指向 `'electron'` |
| `setEventEmitterPrototype` | [init.ts:12](../../../electron/lib/browser/init.ts#L12) | 主进程把 JS `EventEmitter.prototype` 交给 C++ |
| `setEventEmitterPrototype` | [init.ts:29](../../../electron/lib/utility/init.ts#L29) | utility 进程同样要做，否则 `parentPort` 无事件 |
| `_linkedBinding` | [process.ts:10](../../../electron/lib/webview/process.ts#L10) | 无 Node bundle 的 `process` shim 把 `binding.get` 当 `_linkedBinding` |
| `alwaysHasNode` | [targets.mjs:25](../../../electron/build/bundle/targets.mjs#L25) | 决定 bundle 是否真的拿到 `process`/`require` 两个参数 |
| `loadElectronFromAlternateTarget` | [targets.mjs:34](../../../electron/build/bundle/targets.mjs#L34) | worker/webview 借用 renderer 的 `exports/electron.ts` |
| `electronAPIFile` | [bundle.mjs:54](../../../electron/build/bundle/bundle.mjs#L54) | `require('electron')` 在 bundler 层被固定到哪个文件 |
| `electron_bundle` | [bundle.gni:9](../../../electron/build/bundle/bundle.gni#L9) | 7 个 bundle 的 GN 模板 |
| `out_file` | [BUILD.gn:265](../../../electron/BUILD.gn#L265) | `browser_init` 的输出路径，派生 bundle id |
| `electron_js2c` | [BUILD.gn:304](../../../electron/BUILD.gn#L304) | 7 个 bundle 合成 `electron_natives.cc` |
| `_linkedBinding` | [internal-ambient.d.ts:234](../../../electron/typings/internal-ambient.d.ts#L234) | 43 条类型重载，是第 6 份（仅类型）名字副本 |
| `expectConsumed` | [api-js2c-code-cache.spec.ts:48](../../../electron/spec/api-js2c-code-cache.spec.ts#L48) | 断言 code cache 被**消费**而非仅仅程序能跑 |
| `No such binding was linked` | [process-binding.spec.ts:20](../../../electron/spec/process-binding.spec.ts#L20) | Node 侧缺绑定文案的唯一可验证来源 |
