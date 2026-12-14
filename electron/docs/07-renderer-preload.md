---
doc_id: FLOW-07
title: 渲染进程：沙箱 vs 非沙箱、preload 执行、contextBridge 与 <webview>
owner: electron-renderer
status: done
confidence: high
repo: /home/edwin/SourceCode/electron
version: main (0.0.0-development)
commit: ef0697109f
scope_in:
  - "两个 ContentRendererClient（ElectronRendererClient / ElectronSandboxedRendererClient）与共同基类 RendererClientBase 的分叉点；preload 在「无沙箱 Node 环境 / 沙箱 isolated world / service worker preload realm」三种宿主里的准备与执行；contextBridge 的跨 world 值传递规则与 object_cache；isolated_bundle 与 <webview> 的双侧注册；Web Worker 的 worker_init 与 bundle target 差异"
scope_out:
  - "主进程侧：preload 列表如何注册（Session/WebPreferences，见 FLOW-03）、SetStartupData 的发送者（见 FLOW-05）、ipcRenderer 的 Mojo 分发语义（见 FLOW-06）、rolldown/GN 的构建细节（见 FLOW-08）"
entry_anchor: "`RendererClientBase` @ shell/renderer/renderer_client_base.h:42"
exit_anchor:  "`RunPreloadScripts` @ shell/renderer/preload_environment.h:48"
handoff:
  - anchor: H-IPC-MOJOM
    peer: FLOW-06
    dir: in
  - anchor: H-PRELOAD
    peer: FLOW-06
    dir: out
  - anchor: H-BINDING-TABLE
    peer: FLOW-02
    dir: in
  - anchor: H-JS2C-BUNDLE
    peer: FLOW-02
    dir: in
open_questions:
  - "沙箱渲染进程里 `.mjs` preload 的实际行为「未确认」：`preload_environment::RunPreloadScripts`（用 `v8::ScriptCompiler::CompileFunction`，参数表固定为 require/process/exports/module/global）不区分扩展名，而官方 `docs/tutorial/esm.md` 第 30 行声明「Sandboxed preload scripts can't use ESM imports」。按代码推断 `.mjs` 会被当普通脚本编译（import 语法会直接编译失败并走 `ReportPreloadError`），但本树没有对应 spec 断言，未实测。"
  - "dedicated Web Worker 里 `require('electron').ipcRenderer` 的失败形态「未确认」：`worker_init` 的 `loadElectronFromAlternateTarget: 'renderer'` 会让 `require('electron')` 解析到 renderer 的 module-list（[bundle.mjs:54](../../../electron/build/bundle/bundle.mjs#L54)），但 `electron_renderer_ipc` 的 worker 分支只实现了 service worker 的 `IPCServiceWorker`，其构造函数对 `ServiceWorkerData` 做 `DCHECK`（[electron_api_ipc_renderer.cc:276](../../../electron/shell/renderer/api/electron_api_ipc_renderer.cc#L276)）。dedicated worker 里该指针为空 → Debug 构建应 DCHECK 失败、Release 构建应是解引用空指针。官方 `docs/tutorial/multithreading.md` 只说「none of Electron's built-in modules can be used in a multi-threaded environment」，没有给失败形态，本树无 spec 覆盖，未实测。"
  - "`process.sandboxed` 在**非沙箱** Node 环境里由谁设置「未确认」：沙箱路径显式 `process.Set(\"sandboxed\", true)`（[electron_sandboxed_renderer_client.cc:57](../../../electron/shell/renderer/electron_sandboxed_renderer_client.cc#L57)）与 [preload_realm_context.cc:181](../../../electron/shell/renderer/preload_realm_context.cc#L181)，但非沙箱路径的 `BindProcess`/`ElectronBindings::BindTo`（[renderer_client_base.cc:232](../../../electron/shell/renderer/renderer_client_base.cc#L232)、[electron_bindings.cc:47](../../../electron/shell/common/api/electron_bindings.cc#L47)）只设 isMainFrame/contextIsolated/contextId。推断非沙箱下 `process.sandboxed` 为 undefined（与历史行为一致），但本树未找到赋值点，标注未确认。"
  - "`kContextBridgeMutability`（[electron_api_context_bridge.cc:37](../../../electron/shell/renderer/api/electron_api_context_bridge.cc#L37)）默认 DISABLED，开启后 `exposeInMainWorld` 不再 DeepFreeze、且用可写的 `Set`（[第 765 行](../../../electron/shell/renderer/api/electron_api_context_bridge.cc#L765)）。该 feature 目前没有对应的 `BUILDFLAG`/命令行开关证据说明它是为未来 API 预留还是已废弃，未追溯 git 历史。"
  - "沙箱渲染进程是否会为 **subframe** 发 `RendererStartupData` 由主进程决定（`MaybeSendRendererStartupData` 的 `main_frame || allow_subframes || is_devtools_like` 判断，[electron_api_web_contents.cc:3507](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3507) 起）。因此「subframe 里 preload 不跑」有两个独立原因（渲染侧 `ShouldLoadPreload` 与主进程侧不推送），二者在代码里是**分别**写的、没有共享常量；本次只做了逐字比对，未做运行时验证。"
---

# 渲染进程：沙箱 vs 非沙箱、preload 执行、contextBridge 与 `<webview>`（07-renderer-preload）

> 范围：`shell/renderer/`（59 个文件 = 57 个 `.cc/.h/.mm` + 1 个 `.idl` + 1 个 `Info.plist`；`.cc/.h/.mm/.idl` 合计 10,151 行）
> + `lib/{renderer,isolated_renderer,webview,worker}/`（22 个文件 / 1,068 行）。
> 只讲**渲染进程内部**：谁来准备 JS 环境、preload 在哪个 world 里跑、`contextBridge` 如何跨 world 传值、
> `<webview>` 元素为什么要在两个 world 各注册一次。主进程侧的 preload 列表注册、`SetStartupData`
> 的发送、`ipcRenderer` 的 Mojo 语义分别属于 FLOW-03/05/06，本文只引用其结论。
>
> 源码根 `/home/edwin/SourceCode/electron`，`main` 分支，commit `ef0697109f`，
> Chromium `161.0.8214.0`，Node `v26.15.0`（`DEPS`）。
>
> **锚点写法**：`[文件名:行号](../../../electron/相对路径#L行号)`，VSCode 内 Ctrl+点击可跳转。
> 本仓库路径前缀是 `../../../electron/`（从 `source_learn/electron/docs/` 起算）。
>
> **本文对 00-overview 的两处补充**（不是修正，是补上它没有的那一层）：
> ① 00-overview 只写了「沙箱是渲染进程的二分之一个分支」，本文补上**分支发生在哪一行、
> 分支后各自缺什么**；② 00-overview 把 `isolated_bundle` 列在「contextIsolation 下的 isolated world 注入」，
> 本文补上它的**真实用途只有 `<webview>` 元素注册**（[renderer_client_base.cc:729](../../../electron/shell/renderer/renderer_client_base.cc#L729)
> 的 `if (!prefs.webview_tag) return;` 就是证据）。

---

## 1. 一句话总览

渲染进程里**没有「Electron 渲染进程」这种东西**，只有 `content::ContentRendererClient` 的两个实现：

- **非沙箱**：`ElectronRendererClient` —— 进程级 `NodeBindings` + **每帧一个 `node::Environment`**，
  preload 由 **Node 自己的模块加载器**执行（`Module._load`），`renderer_init` bundle 是它的入口脚本。
- **沙箱**：`ElectronSandboxedRendererClient` —— **没有 `node::Environment`、没有 `uv_loop`、没有 `<type>_init` bundle**，
  绑定表在构造函数里**静态注册**（[electron_sandboxed_renderer_client.cc:41](../../../electron/shell/renderer/electron_sandboxed_renderer_client.cc#L41)），
  preload 由 C++ **直接编译成 `v8::Function` 并在目标 context 里调用**（`preload_environment::RunPreloadScripts`）。

两者由 `IsSandboxEnabled()` 在**进程启动的极早期**二选一（[electron_main_delegate.cc:460](../../../electron/shell/app/electron_main_delegate.cc#L460) →
[command_line_args.cc:57](../../../electron/shell/app/command_line_args.cc#L57)），此后**整个进程**都走同一条路，
不再按 frame 回退。共同基类 `RendererClientBase` 提供的是**帧级门控**
（`ShouldLoadPreload` / `HasScriptsToInject`）与 world 选择（`GetContext`），不提供执行能力。

一个反直觉但必须记住的事实：

> **沙箱渲染进程确实注册了链接绑定。** [electron_sandboxed_renderer_client.cc:41](../../../electron/shell/renderer/electron_sandboxed_renderer_client.cc#L41)
> 直接调 `NodeBindings::RegisterBuiltinBindings()`，用的就是 FLOW-02 那 4 张按进程类型门控的表。
> 因为注册是**显式函数调用**而不是 `__attribute__((constructor))`（[node_bindings.cc:602](../../../electron/shell/common/node_bindings.cc#L602)），
> 它不需要 `NodeBindings` 实例、不需要 `uv_loop`、更不需要 `node::Environment`。
> 「注册」与「执行 init bundle」是**两件互不依赖的事** —— 这正是同一个 `ELECTRON_RUN_AS_NODE`
> 分支（[node_main.cc:216](../../../electron/shell/app/node_main.cc#L216)）能复用同一套绑定表、
> 而沙箱渲染进程只需要前者不需要后者的全部原因。查表走
> `NodeBindings::GetLinkedBinding`（[node_bindings.cc:621](../../../electron/shell/common/node_bindings.cc#L621)）
> 那条「无 Environment」路径，由 [preload_utils.cc:74](../../../electron/shell/renderer/preload_utils.cc#L74) 调用。

第二件必须记住的事：**渲染进程的三条 JS 执行路径各自有不同的 `process` 对象来源**，且三者互不复用：

| 运行环境 | 谁造 `process` | 长什么样 |
| --- | --- | --- |
| 无沙箱（有 Node） | Node 自己的 `process` 对象 + `ElectronBindings::BindTo` + `RendererClientBase::BindProcess` | 完整 Node `process`，含 `require`/`Buffer`/`module.paths` |
| 沙箱 isolated world | `ElectronSandboxedRendererClient::SetUpPreloadEnvironment` 手造 + `preload_environment::CreateProcessObject` | 只有 arch/platform/version/versions/env/execPath/argv/pid/uptime/getProcessMemoryInfo |
| service worker preload realm | `PreloadRealmLifetimeController::RunInitScript` 手造 + 同一个 `CreateProcessObject` | 同上，额外 `type: 'service-worker'`、`contextIsolated: true` |

---

## 2. 时序图

### 2.1 一个 frame 的 script context 到 preload 跑完（两个 client 的分叉）

```mermaid
sequenceDiagram
  autonumber
  participant B as Blink/content
  participant O as ElectronRenderFrameObserver
  participant C as RendererClientBase<br/>(基类门控)
  participant S as ElectronSandboxedRendererClient
  participant N as ElectronRendererClient
  participant P as preload_environment
  participant U as preload 脚本

  B->>O: DidInstallConditionalFeatures(context, world_id)
  Note over O: 先清 isolated_worlds_ 缓存（仅 main world）<br/>再判 ShouldNotifyClient(world_id)
  O->>C: ShouldLoadPreload(isolate, context, frame)
  C-->>O: (mainFrame || devtools || nodeIntegrationInSubFrames) && !IsWebViewFrame
  O->>C: SetUpWindow(frame, context) → prompt/close
  O->>S: DidCreateScriptContext (沙箱进程)
  S->>C: RendererClientBase::DidCreateScriptContext → 装 OOM 栈回调
  S->>S: ShouldLoadPreload && HasScriptsToInject
  alt webviewTag 且是主帧
    S->>S: CompileAndCall(kWebViewBundleId, 参数 binding)<br/>在「Electron 的 context」里注册 webview 元素
  end
  S->>S: preload_utils::GetBinding("electron_renderer_ipc")<br/>先把 ipcRenderer 造出来
  S->>P: SetUpPreloadEnvironment(isolate, context, frame, startup_data)
  P->>P: CreateProcessObject → 挂 hidden "electron:preload-process"
  P->>P: CreateElectronModule(Flavor::kRenderer) → 7 个惰性 getter
  P->>U: RunPreloadScripts → CompileFunction + Call(require, process, exports, module, global)
  U-->>P: 抛错则 console.error + ipcRendererInternal.send(BROWSER_PRELOAD_ERROR)
  S->>S: EmitProcessEvent(context, "loaded")

  O->>C: should_create_isolated_context ?
  Note over O: context_isolation && main world &&<br/>(main frame || nodeIntegrationInSubFrames) && HasScriptsToInject
  O->>O: CreateIsolatedWorldContext() → SetIsolatedWorldInfo(999, "Electron Isolated Context")
  O->>C: SetupMainWorldOverrides(isolate, mainWorldContext, frame)
  C->>C: 取 Electron world 里 hidden 的 guestViewInternal，跨 world 传过去
  C->>C: CompileAndCall(kIsolatedBundleId, 参数 isolatedApi)<br/>← 注意参数在 main world 里执行

  O->>N: DidCreateScriptContext (非沙箱进程)
  N->>N: node_bindings_->Initialize / SetUpIsolate（进程内一次）
  N->>N: FrameEnvironment: 主帧借用进程级 loop，其余帧自建 NodeBindings
  N->>N: CreateEnvironment → 每帧一个 node::Environment
  N->>N: ElectronBindings::BindTo + BindProcess + 塞 hidden "preloadPaths"
  N->>N: LoadEnvironment(env) → 执行 renderer_init bundle
  N->>U: lib/renderer/init.ts: Module._load(preload)（CJS）<br/>或 runEntryPointWithESMLoader（.mjs）
```

### 2.2 bundle 与 target 的职责分工（谁被塞进哪种进程）

```mermaid
flowchart TD
  subgraph T["build/bundle/targets.mjs 的 7 个 target"]
    B["browser<br/>alwaysHasNode"]
    R["renderer<br/>alwaysHasNode + 删 Node 全局 + tryCatch"]
    W["worker<br/>loadElectronFromAlternateTarget: renderer"]
    WV["webview<br/>no Node + process shim"]
    IR["isolated_renderer<br/>no Node + process shim"]
    ND["node"]
    UT["utility"]
  end

  R -->|"renderer_init<br/>LoadEnvironment"| R1["非沙箱渲染进程<br/>有 node::Environment"]
  R -->|"lib/renderer/api/exports/electron.ts"| W
  R -->|"lib/renderer/api/exports/electron.ts"| WV
  W -->|"worker_init<br/>ProcessType()=worker"| W1["Web Worker / AudioWorklet<br/>仍是 --type=renderer 进程"]
  WV -->|"webview_bundle<br/>CompileAndCall"| WV1["沙箱渲染进程里 Electron 的 context<br/>(contextIsolation 时是 world 999)"]
  IR -->|"isolated_bundle<br/>CompileAndCall"| IR1["同一个 frame 的 main world<br/>(world 0，无 Node 无 process)"]
  B --> B1["主进程 browser_init"]
  ND --> ND1["node_init：ASAR + fork 改写"]
  UT --> UT1["utility_init：NodeService"]

  IR1 -.->|"setupWebView(hooks)"| IR2["customElements.define('webview')"]
  WV1 -.->|"v8Util.setHiddenValue(window,'guestViewInternal')"| IR1
```

---

## 3. 分阶段详解

### 3.1 阶段 0：二选一发生在进程启动，不在 frame

```cpp
// shell/app/electron_main_delegate.cc:457
content::ContentRendererClient*
ElectronMainDelegate::CreateContentRendererClient() {
  auto* command_line = base::CommandLine::ForCurrentProcess();
  if (IsSandboxEnabled(command_line)) {                    // :460
    renderer_client_ = std::make_unique<ElectronSandboxedRendererClient>();
  } else {
    renderer_client_ = std::make_unique<ElectronRendererClient>();
  }
  return renderer_client_.get();
}
```

`IsSandboxEnabled` 的定义只有三行（[command_line_args.cc:57](../../../electron/shell/app/command_line_args.cc#L57)）：

```
IsSandboxEnabled = HasSwitch(kEnableSandbox) || !HasSwitch(kNoSandbox)
```

也就是说**默认是沙箱**，除非主进程显式加了 `--no-sandbox`。这个开关由主进程按
`webPreferences.sandbox` 决定（[web_contents_preferences.cc:136](../../../electron/shell/browser/web_contents_preferences.cc#L136)，
`sandboxed || can_sandbox_frame` → `--enable-sandbox`，否则 `--no-sandbox` + `--no-zygote`），
所以**同一个 app 的不同窗口可以落在不同进程类型上**，但一个渲染进程内部只有一种 client。

三个直接推论，都是读代码时最容易踩的：

1. **`sandbox` 不是「per-frame 的运行时开关」，是「per-process 的启动开关」**。
   主进程可以在 `ReadyToCommitNavigation` 之前把 preload 数据推给 frame
   （[electron_api_web_contents.cc:3507](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3507)），
   但无法在 frame 级别让一个沙箱进程临时获得 Node。
2. **`IsFrameInSandboxedRenderer` 是「查进程」不是「查 WebContents」**
   （[renderer_startup_data.cc:71](../../../electron/shell/browser/renderer_startup_data.cc#L71)）：注释写明
   「a subframe or DevTools extension frame of a `sandbox: false` WebContents can be placed in a sandboxed process」。
   所以主进程构造 `RendererStartupData` 时要按 **RenderProcessHost** 而非 WebPreferences 判断要不要把
   **preload 内容**也塞进去（`read_contents` 参数，[renderer_startup_data.cc:80](../../../electron/shell/browser/renderer_startup_data.cc#L80)）。
3. **两种 client 共享完全相同的 `RendererClientBase` 实现**，基类里没有任何 `if (sandbox)`；
   分叉全部落在**三个虚函数**上：`DidCreateScriptContext`、`HasScriptsToInject`、`GetEnvironmentContext`
   （[renderer_client_base.h:60](../../../electron/shell/renderer/renderer_client_base.h#L60)、
   [第 71 行](../../../electron/shell/renderer/renderer_client_base.h#L71)、
   [第 88 行](../../../electron/shell/renderer/renderer_client_base.h#L88)）。

### 3.2 阶段 1：帧级门控 —— 哪些 frame 值得注入

三个函数名字很像、职责完全不同，必须分清：

| 函数 | 位置 | 回答的问题 | 沙箱实现 | 非沙箱实现 |
| --- | --- | --- | --- | --- |
| `ShouldLoadPreload` | [renderer_client_base.cc:244](../../../electron/shell/renderer/renderer_client_base.cc#L244) | **这个 frame 该不该有 Electron API**（含 Node） | 继承（共用） | 继承（共用） |
| `HasScriptsToInject` | 基类 [第 450 行](../../../electron/shell/renderer/renderer_client_base.cc#L450) / 沙箱 [electron_sandboxed_renderer_client.cc:70](../../../electron/shell/renderer/electron_sandboxed_renderer_client.cc#L70) | **这个 frame 有没有东西要注入**（决定是否创建 world 999） | 有 `webviewTag` **或** 有非空 preload 列表 | 恒 `true` |
| `ShouldNotifyClient` | [electron_render_frame_observer.cc:254](../../../electron/shell/renderer/electron_render_frame_observer.cc#L254) | **这个 world 该不该收到 `DidCreateScriptContext`** | 继承（共用） | 继承（共用） |

`ShouldLoadPreload` 的实现只有一行表达式：

```
(is_main_frame || is_devtools || node_integration_in_sub_frames)
  && !IsWebViewFrame(...)
```

四个点值得单独记：

- **`IsWebViewFrame` 是在排除 `<webview>` 的 placeholder iframe**
  （[renderer_client_base.cc:703](../../../electron/shell/renderer/renderer_client_base.cc#L703)）：
  它先 `GetContext(...)->Global()` 取 `frameElement`，再看 hidden 属性 `isWebView`
  （由 [第 144 行](../../../electron/shell/renderer/renderer_client_base.cc#L144) 的 `SetIsWebView` 打上）。
  **`isWebView` 是 hidden 属性而不是普通属性**，所以页面脚本无法伪造它 ——
  这是「guest 里的页面不能把自己伪装成 embedder」的唯一防线。
- **DevTools 走特例**：`IsDevTools` 判 `devtools:` 协议，
  `IsDevToolsExtension` 判「`chrome-extension:` 且顶层是 `devtools:`」
  （[第 160 行](../../../electron/shell/renderer/renderer_client_base.cc#L160)、
  [第 168 行](../../../electron/shell/renderer/renderer_client_base.cc#L168)）。
  注释明确：普通页面里嵌的 web-accessible extension 资源**不算** devtools。
- **`DidClearWindowObject` 会强制创建 main world context**
  （[第 455 行](../../../electron/shell/renderer/renderer_client_base.cc#L455)）：
  因为 Blink 只在页面真的跑脚本时才建 main world，而「preload 必须在一个不跑脚本的页面里也能跑」。
  代价是**每个被注入的 frame 都会多一个 context**。
- **`ShouldNotifyClient` 一旦有了 Environment 就锁死在那个 world**
  （[electron_render_frame_observer.cc:254](../../../electron/shell/renderer/electron_render_frame_observer.cc#L254)）：
  否则 WebPreferences 变化时会「建出第二个 Environment」或「漏掉第一个的释放」。

### 3.3 阶段 2：非沙箱路径 —— 每帧一个 `node::Environment`

`ElectronRendererClient` 的构造函数先建**进程级** `NodeBindings`（绑 `uv_default_loop()`）：

```cpp
// shell/renderer/electron_renderer_client.cc:67
ElectronRendererClient::ElectronRendererClient()
    : node_bindings_{NodeBindings::Create(
          NodeBindings::BrowserEnvironment::kRenderer, uv_default_loop())},
      electron_bindings_{std::make_unique<ElectronBindings>(node_bindings_->uv_loop())} {}
```

然后 `DidCreateScriptContext`（[第 141 行](../../../electron/shell/renderer/electron_renderer_client.cc#L141)）做七件事：

| # | 代码 | 做什么 |
| ---: | --- | --- |
| 1 | [第 153 行](../../../electron/shell/renderer/electron_renderer_client.cc#L153) | `ShouldLoadPreload` 门控 |
| 2 | [第 158 行](../../../electron/shell/renderer/electron_renderer_client.cc#L158) | 进程内一次：`NodeBindings::Initialize` + `SetUpIsolate` + 把 Blink 的 WASM streaming 回调装回去 |
| 3 | [第 166 行](../../../electron/shell/renderer/electron_renderer_client.cc#L166) | `FrameEnvironment`：**主帧借用进程级 loop，其余帧自建 `NodeBindings`**（[第 34 行](../../../electron/shell/renderer/electron_renderer_client.cc#L34) 的结构体注释写明） |
| 4 | [第 181 行](../../../electron/shell/renderer/electron_renderer_client.cc#L181) | `SetDefersLoading(kStrict)` —— 冻住 body 解析，等 preload 跑完（ESM preload 用它避免 race） |
| 5 | [第 184 行](../../../electron/shell/renderer/electron_renderer_client.cc#L184) | `CreateEnvironment(...)`，回调里 `UndeferLoad` |
| 6 | [第 199 行](../../../electron/shell/renderer/electron_renderer_client.cc#L199) | `ElectronBindings::BindTo` + `BindProcess`（写 `isMainFrame`/`contextIsolated`/`contextId`） |
| 7 | [第 214 行](../../../electron/shell/renderer/electron_renderer_client.cc#L214) | 把 preload **路径**塞进 `process.preloadPaths`（hidden），随后 `LoadEnvironment`（[第 233 行](../../../electron/shell/renderer/electron_renderer_client.cc#L233)）执行 `renderer_init` |

`preloadPaths` 是**非沙箱路径的关键节约**：主进程在 `BuildForFrame` 里对非沙箱 frame
**只填路径不读内容**（`read_contents = sandboxed`，
[renderer_startup_data.cc:80](../../../electron/shell/browser/renderer_startup_data.cc#L80) 起的 `ReadPreloadScript`，
注释：「A frame with Node.js integration loads its preloads through Node's own module loader and only needs
to be told which files」）。于是 preload 的内容、编译、code cache **全部交给 Node**，
Electron 侧不参与 —— 这也是非沙箱 preload **能 `require()` 任意 CommonJS 模块**的原因，
代价是**每个 frame 都要付一次 Node 模块解析**。

preload 的实际执行在 JS 侧（[lib/renderer/init.ts:145](../../../electron/lib/renderer/init.ts#L145)）：

```ts
const preloadPaths: string[] = v8Util.getHiddenValue(process, 'preloadPaths') ?? [];
const cjsPreloads = preloadPaths.filter((p) => path.extname(p) !== '.mjs');
const esmPreloads  = preloadPaths.filter((p) => path.extname(p) === '.mjs');
// CJS：Module._load(preloadScript)  —— :152
// ESM：runEntryPointWithESMLoader(...) —— :165
```

两条分支的**错误处理一致**：`console.error` + `ipcRendererInternal.send(BROWSER_PRELOAD_ERROR, path, error)`
（[第 157 行](../../../electron/lib/renderer/init.ts#L157)、[第 174 行](../../../electron/lib/renderer/init.ts#L174)）。
而且 `onPreloadsLoaded`（[第 130 行](../../../electron/lib/renderer/init.ts#L130)）在 ESM 分支里是 `.finally()` 挂的，
意味着**ESM preload 是异步的**（官方 `esm.md` 里「会晚于 page load」的那条限制）。

还有一个只在这一侧出现的收尾：`shouldDeleteRendererNodeGlobals = !nodeIntegration && !process.contextIsolated`
（[第 125 行](../../../electron/lib/renderer/init.ts#L125)）为真时，preload 跑完就把
`process`/`Buffer`/`setImmediate`/`global`/`root`/`GLOBAL` 从 global 上删掉（[第 130 行](../../../electron/lib/renderer/init.ts#L130) 起）。
注释解释了为什么不能挂在 `'loaded'` 事件上：那是「init 返回后的下一个 tick」，
早于异步 ESM preload 完成，会让 preload 的代码拿不到 `process`（issue #46142）。

> ⚠️ **`nodeIntegration=false` + `contextIsolation=false` 是最尴尬的组合**：
> 既有 Node（所以 preload 能 `require`），又必须把 Node 全局删掉（因为页面和 preload 共享 main world）。
> 这一段删除逻辑就是为它存在的。

### 3.4 阶段 3：沙箱路径 —— 绑定是静态表，preload 是 C++ 直接调

#### 3.4.1 构造函数只做一件事

```cpp
// shell/renderer/electron_sandboxed_renderer_client.cc:39
ElectronSandboxedRendererClient::ElectronSandboxedRendererClient() {
  // Explicitly register electron's builtin bindings.
  NodeBindings::RegisterBuiltinBindings();     // :41
}
```

**为什么不需要 `NodeBindings` 实例/`uv_loop`/`Environment`**：

`RegisterBuiltinBindings` 展开 `V(modname) _register_##modname();`
（[node_bindings.cc:602](../../../electron/shell/common/node_bindings.cc#L602)），
而那个宏（[node_includes.h:48](../../../electron/shell/common/node_includes.h#L48)）走的是
`NODE_BINDING_CONTEXT_AWARE_CPP(..., NM_F_LINKED)` 并**额外导出一个
`get_linked_module_##modname()`**。两者都是**纯静态函数**，签名里不出现 `node::Environment`：

```
_register_<name>()                  → 把 node_module 登记进 Node 的静态链表
get_linked_module_<name>()          → 不经 Node，直接返回 node_module*
 */
```

所以查表路径是 `preload_utils::GetBinding` → `NodeBindings::GetLinkedBinding`
（[node_bindings.cc:621](../../../electron/shell/common/node_bindings.cc#L621)）→
`mod->nm_context_register_func(exports, ...)`（[preload_utils.cc:84](../../../electron/shell/renderer/preload_utils.cc#L84)），
全程没有 Environment。FLOW-02 第 3.1 节把这条称为「显式注册的全部价值兑现点」，本文是它在**沙箱**里的落地。

同一个 `RegisterBuiltinBindings()` 还出现在 `node_main.cc:216`（`ELECTRON_RUN_AS_NODE` 分支）。
两处都在**没有任何 Environment** 的时刻注册，这是「一张表，多处复用」的直接证据。

#### 3.4.2 `DidCreateScriptContext`：四段，顺序不能换

```cpp
// shell/renderer/electron_sandboxed_renderer_client.cc:98
RendererClientBase::DidCreateScriptContext(...);            // ① 装 OOM 栈回调
if (!ShouldLoadPreload(...) || !HasScriptsToInject(...))    // ② 门控（:107）
  return;
injected_frames_.insert(render_frame);                      // ③ 记住「这帧注过」，用于 no-op 清理
preload_utils::GetBinding("electron_renderer_ipc");         // ④ 先把 ipcRenderer 造出来（:119）
if (prefs.webview_tag && IsMainFrame) CompileAndCall(kWebViewBundleId, 参数 binding);  // ⑤ :125-134
if (startup_data && !preload_scripts.empty())
  SetUpPreloadEnvironment(...);                             // ⑥ :142
EmitProcessEvent(context, "loaded");                        // ⑦ :146
```

四个「顺序为什么不能换」：

- **④ 必须在 ⑥ 之前**：`ipcRenderer` 要在 preload **还没要它**的时候就已经存在，
  否则 browser 在 preload 执行期间推来的消息会**无处可去**（注释原文：「so that messages from the
  browser have somewhere to go before a preload script asks for it」）。
  这条约束在非沙箱侧由 [lib/renderer/common-init.ts:10](../../../electron/lib/renderer/common-init.ts#L10)
  的 `process._linkedBinding('electron_renderer_ipc')` 承担，位置完全相同（bundle 的第一件事）。
- **⑤ 在 ⑥ 之前**：`<webview>` 元素注册只依赖 `preload_utils::GetBinding` 和 `prefs`，
  不依赖 preload；但**它必须在 preload 之前**，因为 preload 里就可能 `document.createElement('webview')`。
- **⑦ 在最后**：`'loaded'` 是 preload 全部跑完之后的事件；`EmitProcessEvent` 从 context 的
  hidden 槽 `electron:preload-process`（[preload_environment.cc:29](../../../electron/shell/renderer/preload_environment.cc#L29)）里取 `process`
  （[第 300 行](../../../electron/shell/renderer/preload_environment.cc#L300)），
  取不到就**静默返回**（这就是「没有 preload 的 context 收不到 document-start」的原因）。
- **③ 与 `WillReleaseScriptContext` 配对**（[第 149 行](../../../electron/shell/renderer/electron_sandboxed_renderer_client.cc#L149)）：
  `injected_frames_.erase(frame) == 0` 就直接 return，避免对没注入过的帧发 `'exit'`。

`RunScriptsAtDocumentStart` / `RunScriptsAtDocumentEnd`
（[第 86 行](../../../electron/shell/renderer/electron_sandboxed_renderer_client.cc#L86)、
[第 92 行](../../../electron/shell/renderer/electron_sandboxed_renderer_client.cc#L92)）
都是「基类 + `EmitProcessEvent`」，**不创建任何东西**；非沙箱侧的对应实现则是
`gin_helper::EmitEvent(env->process_object(), "document-start")` 并显式套 `MicrotasksScope`
（[electron_renderer_client.cc:90](../../../electron/shell/renderer/electron_renderer_client.cc#L90)）——
因为那一侧有真实的 Node 事件循环，`process.nextTick` 队列需要在正确的时机跑。

#### 3.4.3 沙箱 preload 的编译与调用

`RunPreloadScripts`（[preload_environment.cc:246](../../../electron/shell/renderer/preload_environment.cc#L246)）的契约写在头文件里
（[preload_environment.h:44](../../../electron/shell/renderer/preload_environment.h#L44)）：

> Compiles and runs each preload script in `data` as
> `(require, process, exports, module, global) => { ... }`. A script that fails to load or throws
> is reported to the console and to the browser (`'preload-error'` on the WebContents); the others still run.

五个参数名写死在 [第 266 行](../../../electron/shell/renderer/preload_environment.cc#L266)，与
`CreatePreloadScript`（[preload_utils.cc:116](../../../electron/shell/renderer/preload_utils.cc#L116)）的
`v8::ScriptCompiler::CompileFunction` 一一对应。三个工程细节：

1. **内容不进 V8**：`contents` 只在此处做**一次** `NewFromUtf8`
   （[preload_utils.cc:140](../../../electron/shell/renderer/preload_utils.cc#L140) 起），
   注释：「Contents/cache stay in native buffers; only the single NewFromUtf8 copy for the compile touches V8」。
2. **`//# electronPreloadParameters=` 后缀**（[第 150 行](../../../electron/shell/renderer/preload_utils.cc#L150)）：
   V8 的 code cache 只校验源码、**不校验参数名**，所以把参数名拼进源码尾部，
   让「用旧 Electron 生成的同 V8 缓存」被正确判为 stale 而不是拿老参数名跑新参数。
3. **code cache 回传由主进程验签**（[第 186 行](../../../electron/shell/renderer/preload_utils.cc#L186) 起 →
   `SetPreloadCodeCache`，[electron_web_contents_utility_handler_impl.cc:96](../../../electron/shell/browser/electron_web_contents_utility_handler_impl.cc#L96)）：
   renderer 上报 `sha256(源码)` + blob，但主进程**只签自己发出去的那份 hash**
   （`RecordServedPreloads`，[preload_code_cache.cc:209](../../../electron/shell/browser/preload_code_cache.cc#L209)，
   写入校验在 [第 222 行](../../../electron/shell/browser/preload_code_cache.cc#L222)）。
   头文件注释把设计意图写得很直白：「the renderer never supplies the metadata that future loads validate against」
   （[preload_code_cache.h:41](../../../electron/shell/browser/preload_code_cache.h#L41) 起的 `Scope` 注释）。
   **这是本文唯一一处「渲染进程主动向主进程写东西」且带安全边界的地方**。

失败路径统一收口到 `ReportPreloadError`（[preload_environment.cc:173](../../../electron/shell/renderer/preload_environment.cc#L173)）：
`console.error` 两行（固定文案 `Unable to load preload script: <path>` + error 本身），
再 `ipcRendererInternal.send("BROWSER_PRELOAD_ERROR", path, error)`。
**注意用的是 `ipcRendererInternal`（internal 通道）而不是 `ipcRenderer`** ——
所以应用代码在 `ipcMain.on('BROWSER_PRELOAD_ERROR')` **能收到**（它确实是 `ipcMainInternal` 的目标，见 FLOW-06 4.3），
但无法伪造来自渲染侧的 preload 错误以外的东西… 实际上同一个 channel 名在
[lib/common/ipc-messages.ts:1](../../../electron/lib/common/ipc-messages.ts#L1) 是公开常量，
所以「不可伪造」这点**不成立**，只是「不可被应用误当成自己的 channel」。

### 3.5 preload 的三种运行环境：三个 `process` 工厂

这是任务书要求的核心对比，逐个给落点。

#### 环境 A：无沙箱（有 Node `Environment`）

`process` 就是 **Node 自己的 process 对象**（`env->process_object()`），Electron 只往上挂：

```cpp
// shell/renderer/electron_renderer_client.cc:199
frame_env->electron_bindings->BindTo(env->isolate(), env->process_object());
gin_helper::Dictionary process_dict(env->isolate(), env->process_object());
BindProcess(env->isolate(), &process_dict, render_frame);   // :201
```

- `ElectronBindings::BindTo`（[electron_bindings.cc:73](../../../electron/shell/common/api/electron_bindings.cc#L73)）挂
  `crash`/`hang`/`getCreationTime`/`getHeapStatistics`/`getBlinkMemoryInfo`/`getSystemMemoryInfo`/
  `getSystemVersion`/`getCPUUsage`/`takeHeapSnapshot`/`setFdLimit`/`activateUvLoop`。
- `RendererClientBase::BindProcess`（[renderer_client_base.cc:232](../../../electron/shell/renderer/renderer_client_base.cc#L232)）挂
  `isMainFrame`/`contextIsolated`/`contextId`，其中 `contextId` 是
  `"<renderer_client_id>-<自增序号>"`（[第 235 行](../../../electron/shell/renderer/renderer_client_base.cc#L235)）。
- `appCodeLoaded` 由 `NodeBindings` 在 `CreateEnvironment` 里挂上，**只给 `kBrowser` 和 `kRenderer`**
  （[node_bindings.cc:935](../../../electron/shell/common/node_bindings.cc#L935) 起的 `if (browser_env_ == kBrowser || kRenderer)`）。
  这就是 `lib/renderer/init.ts:127` 能 `const { appCodeLoaded } = process;` 的原因 ——
  worker 里没有它（`kWorker` 不满足条件）。

#### 环境 B：沙箱 isolated world（无 Node）

`SetUpPreloadEnvironment`（[electron_sandboxed_renderer_client.cc:46](../../../electron/shell/renderer/electron_sandboxed_renderer_client.cc#L46)）
**从零手造**，六步：

```cpp
auto process = gin_helper::Dictionary::CreateEmpty(isolate);   // :51 空字典
ElectronBindings::BindProcess(isolate, &process);              // :52 与 A 共享的那批方法
BindProcess(isolate, &process, render_frame);                  // :53 isMainFrame/contextIsolated/contextId
process.SetMethod<&preload_utils::Uptime>("uptime");           // :54
process.Set("argv", CommandLine::ForCurrentProcess()->argv()); // :55
process.Set("pid", GetCurrentProcId());                        // :56
process.Set("sandboxed", true);                                // :57
process.Set("type", "renderer");                               // :58
auto preload_process = preload_environment::CreateProcessObject(context, process, startup_data); // :60
auto electron_module = preload_environment::CreateElectronModule(context, Flavor::kRenderer);    // :62
RunPreloadScripts(...);                                        // :65
```

`CreateProcessObject`（[preload_environment.cc:209](../../../electron/shell/renderer/preload_environment.cc#L209)）做四件事：

| 步骤 | 代码 | 说明 |
| ---: | --- | --- |
| 1 | [第 214 行](../../../electron/shell/renderer/preload_environment.cc#L214) | `gin_helper::NewNodeEventEmitter(context)` —— **C++ 重写的 EventEmitter**，所以 `process.on('loaded')` 可用（无 Node `events`） |
| 2 | [第 218 行](../../../electron/shell/renderer/preload_environment.cc#L218) 起（注释在 [第 217 行](../../../electron/shell/renderer/preload_environment.cc#L217)） | 手工 `Object.assign(process, base)`（逐 key `CreateDataProperty`） |
| 3 | [第 229 行](../../../electron/shell/renderer/preload_environment.cc#L229) | `preload_utils::SetProcessProperties`：`arch`/`platform`/`version`/`versions`/`env`/`execPath` |
| 4 | [第 231 行](../../../electron/shell/renderer/preload_environment.cc#L231) | 挂 `getProcessMemoryInfo`（走 `ipcRendererInternal.invoke(BROWSER_GET_PROCESS_MEMORY_INFO)`） |

第 3 步的 `versions` 值得单独看（[preload_utils.cc:219](../../../electron/shell/renderer/preload_utils.cc#L219) 起的 `BuildVersions`）：
它从 `node::per_process::metadata` 的 `pairs()` 逐条读，但 **`cldr`/`tz` 两个值要现场从 ICU 算**
（`ulocdata_getCLDRVersion` / `TimeZone::getTZDataVersion`），
注释点明原因：「the sandboxed renderer doesn't run Node bootstrap (which would call `InitializeIntlVersions()`)」。
——**沙箱里连 `process.versions` 都不是免费的**，这是读这段代码最值钱的一个细节。

还有一个**安全开关**：`_linkedBinding` **默认不给沙箱 preload**
（[preload_environment.cc:236](../../../electron/shell/renderer/preload_environment.cc#L236)）：

```cpp
if (CommandLine::ForCurrentProcess()->HasSwitch(
        "unsafely-expose-electron-internals-for-testing")) {
  dict.SetMethod<&preload_utils::GetBinding>("_linkedBinding");
}
```

开关名里带 `unsafely`。也就是说沙箱 preload 正常情况下**只能通过那 7 个模块名**拿到能力，
不能任意 `_linkedBinding('electron_browser_app')` ——即便绑定表已经注册了（3.4.1）。
**「注册了」不等于「可达」**，这是沙箱的第二道门。

`CreateElectronModule`（[preload_environment.cc:191](../../../electron/shell/renderer/preload_environment.cc#L191)）把
`kModules`（[第 42 行](../../../electron/shell/renderer/preload_environment.cc#L42)）7 条装成
`SetLazyDataProperty(ReadOnly | DontDelete)` 的惰性 getter：

| 模块 | 绑定名 | 取哪个成员 | `renderer_only` |
| --- | --- | --- | :-: |
| `contextBridge` | `electron_renderer_context_bridge` | `contextBridge` | ✗ |
| `crashReporter` | `electron_renderer_crash_reporter` | 整个 exports | ✓ |
| `ipcRenderer` | `electron_renderer_ipc` | `ipcRenderer` | ✗ |
| `nativeImage` | `electron_common_native_image` | `nativeImage` | ✗ |
| `sharedTexture` | `electron_common_shared_texture` | 特例：`{subtle, setSharedTextureReceiver}` | ✓ |
| `webFrame` | `electron_renderer_web_frame` | `mainFrame` | ✓ |
| `webUtils` | `electron_renderer_web_utils` | 整个 exports | ✓ |

`renderer_only` 在 [第 196 行](../../../electron/shell/renderer/preload_environment.cc#L196) 被用来裁剪：
**service worker 的 preload realm 只拿到 contextBridge / ipcRenderer / nativeImage 三个**。
`crashReporter`/`webFrame`/`sharedTexture`/`webUtils` 都依赖 `RenderFrame` 或进程级 UI 状态，SW 里没有。

`require` 的实现更严格（[第 93 行](../../../electron/shell/renderer/preload_environment.cc#L93)）：
只有 `electron` / `electron/common`（以及 `renderer` flavor 下的 `electron/renderer`）返回模块对象，
其余一律 `throw new Error("module not found: <name>")`（[第 113 行](../../../electron/shell/renderer/preload_environment.cc#L113)）。
**这是「沙箱 preload 不能用 CommonJS 拆文件」这条官方限制的物理实现**
（`docs/tutorial/sandbox.md` 的 Preload scripts 一节）。

#### 环境 C：service worker 的 preload realm

service worker 没有 frame、没有 isolated world（`ISOLATED_WORLD_ID` 是 frame 概念），
于是 Electron **自己造了一个 realm**：`preload_realm::OnCreatePreloadableV8Context`
（[preload_realm_context.cc:245](../../../electron/shell/renderer/preload_realm_context.cc#L245)）。

- 触发点：`ElectronSandboxedRendererClient::WillEvaluateServiceWorkerOnWorkerThread`
  ——**只有 `context_proxy->ElectronPreloadData().has_value()` 时才建**
  （[electron_sandboxed_renderer_client.cc:194](../../../electron/shell/renderer/electron_sandboxed_renderer_client.cc#L194)），
  即「session 里注册过 SW preload」才有这个 realm。
- 三个物件（[preload_realm_context.cc:257](../../../electron/shell/renderer/preload_realm_context.cc#L257) 起）：
  `DOMWrapperWorld::Create(kWorkerOrWorklet)` + `MakeGarbageCollected<PreloadRealmGlobalScope>` +
  `v8::Context::New(..., initiator_execution_context->GetMicrotaskQueue())`。
  **微任务队列跟 initiator 共用**，这是它和 frame isolated world 最大的语义差异。
- Global 只暴露 `[Exposed=PreloadRealm]` / `[Exposed=*]` 的接口
  （[preload_realm_global_scope.idl:10](../../../electron/shell/renderer/preload_realm_global_scope.idl#L10)），
  其余全部 defer 给 initiator（[preload_realm_global_scope.h:21](../../../electron/shell/renderer/preload_realm_global_scope.h#L21) 的类注释）。
- `process` 由 `RunInitScript`（[preload_realm_context.cc:151](../../../electron/shell/renderer/preload_realm_context.cc#L151)）造：
  与沙箱渲染路径**同一个** `CreateProcessObject`，差别只有三个字段 ——
  `type: "service-worker"`（[第 182 行](../../../electron/shell/renderer/preload_realm_context.cc#L182)）、
  `contextIsolated: true`（[第 183 行](../../../electron/shell/renderer/preload_realm_context.cc#L183)）、
  以及 `Flavor::kServiceWorker`（[第 197 行](../../../electron/shell/renderer/preload_realm_context.cc#L197)）裁掉 4 个模块。
- 启动数据不在 frame 的 `ElectronApiServiceImpl` 上，而是从
  `proxy()->ElectronPreloadData()` 反序列化后**存进 `ServiceWorkerData`**
  （[第 167 行](../../../electron/shell/renderer/preload_realm_context.cc#L167) 起 → `SetWorkerStartupData`）。
  于是 `preload_utils::LookupPreloadScript` 有两个来源：frame 的 `startup_data()` 或
  `service_worker_data->worker_startup_data()`（[preload_utils.cc:94](../../../electron/shell/renderer/preload_utils.cc#L94)）。
- **SW realm 没有 code cache 回传通道**：`CreatePreloadScript` 只在 `render_frame` 非空时回传
  （[preload_utils.cc:186](../../../electron/shell/renderer/preload_utils.cc#L186)），
  头文件也写明「Only the frame path produces and ships a cache（the worker realm has no per-frame channel）」
  （[preload_utils.h:38](../../../electron/shell/renderer/preload_utils.h#L38)）。

### 3.6 contextBridge：跨 world 传值的完整规则

#### 3.6.1 入口与前置条件

`contextBridge` 对象只在 `contextIsolation` 下可用，两个 API 都先过 `CheckContextIsolated`
（[electron_api_context_bridge.cc:1148](../../../electron/shell/renderer/api/electron_api_context_bridge.cc#L1148)）：

```
execution_context && !IsWindow()          → 真（不在 window 里 ⇒ 一定在隔离环境/预载 realm）
否则读 render_frame->GetBlinkPreferences().context_isolation
两者都不满足 → throw "contextBridge API can only be used when contextIsolation is enabled"
```

**注意第一个分支**：不在 window 里（service worker 的 preload realm）**直接判定为隔离**，
不再查 WebPreferences —— 这解释了为什么 SW preload 里 `contextBridge` 不需要额外开关。

`ExposeInMainWorld`（[第 1165 行](../../../electron/shell/renderer/api/electron_api_context_bridge.cc#L1165)）
→ `ExposeAPIInWorld`（[第 815 行](../../../electron/shell/renderer/api/electron_api_context_bridge.cc#L815)）
→ `GetTargetContext`（[第 782 行](../../../electron/shell/renderer/api/electron_api_context_bridge.cc#L782)）：
- window 环境：`world_id == 0` 走 `frame->MainWorldScriptContext()`，否则 `GetScriptContextFromWorldId`；
- preload realm：只能到 initiator（`GetInitiatorContext`），且**显式拒绝非 0 world**
  （「Isolated worlds are not supported in preload realms.」）。

`ExposeAPI`（[第 742 行](../../../electron/shell/renderer/api/electron_api_context_bridge.cc#L742)）三步：

```cpp
if (global.Has(key)) throw "Cannot bind an API on top of an existing property on the window object";  // :751
auto proxy = PassValueToOtherContext(...);   // :754
if (kContextBridgeMutability) { global.Set(key, proxy); return; }        // :765
if (proxy->IsObject() && !IsTypedArray && !DeepFreeze(proxy, target))    // :771
  return;
global.SetReadOnlyNonConfigurable(key, proxy);                          // :774
```

`DeepFreeze`（[第 71 行](../../../electron/shell/renderer/api/electron_api_context_bridge.cc#L71)）是**递归**的，
且用 `std::set<int>` 存 `GetIdentityHash()` 防环（[第 73 行](../../../electron/shell/renderer/api/electron_api_context_bridge.cc#L73)），
每个属性读取都用 `ToLocal` 检查（注释：DOM 元素上的 accessor 可能抛）。
最终 `SetIntegrityLevel(kFrozen)`。

> **所以 `exposeInMainWorld` 暴露出去的对象在默认配置下是深冻结 + 只读不可配置的**。
> 页面**不能**给它加方法、不能替换属性。这条限制的官方说法见 `contextBridge` 文档；
> 代码证据就是上面三行。想改行为只能开 `kContextBridgeMutability`（默认 disabled，见 `open_questions`）。

#### 3.6.2 「只传可序列化对象」是怎么保证的

答案是**它不是「保证」，而是「分类处理 + 兜底尝试结构化克隆」**。
`PassValueToOtherContextInner`（[第 161 行](../../../electron/shell/renderer/api/electron_api_context_bridge.cc#L161)）
按**固定顺序**逐类判定，第一个命中就返回：

| # | 判定 | 处理 | 代码 |
| ---: | --- | --- | --- |
| 0 | `recursion_depth >= 1000` | throw `TypeError`（"Nested objects deeper than 1000 are not supported"） | [第 172 行](../../../electron/shell/renderer/api/electron_api_context_bridge.cc#L172) |
| 1 | primitive（string/number/null/undefined/boolean/symbol/bigint） | **直接返回原值**（同 isolate，跨 context 安全） | [第 189 行](../../../electron/shell/renderer/api/electron_api_context_bridge.cc#L189) |
| 2 | 命中 `ObjectCache` | 返回同一份 proxy（保 identity） | [第 195 行](../../../electron/shell/renderer/api/electron_api_context_bridge.cc#L195) |
| 3 | function | 造 `ProxyFunctionWrapper`，状态放 `v8::Function` 的 data（`kProxiedFunction`/`kProxiedFunctionReceiver`/`kSupportsDynamicProperties`），原函数存 private key | [第 202 行](../../../electron/shell/renderer/api/electron_api_context_bridge.cc#L202) 起 |
| 4 | Promise | `gin_helper::Promise` + `shared_ptr` + 两个 **weak** `v8::Global<Context>`（防悬挂） | [第 245 行](../../../electron/shell/renderer/api/electron_api_context_bridge.cc#L245) 起 |
| 5 | `NativeError` | 只搬 `message`，在目标 context **重建** `Error`（注释：errors 当前不可序列化） | [第 355 行](../../../electron/shell/renderer/api/electron_api_context_bridge.cc#L355) |
| 6 | plain array | 逐元素递归（这样数组里的函数/套 promise 才被 proxy） | [第 381 行](../../../electron/shell/renderer/api/electron_api_context_bridge.cc#L381) |
| 7 | Blink API wrapper（Element / Blob / VideoFrame） | 用 `ToV8Value` / `ToV8Traits` 在目标 context 重建 | [第 410 行](../../../electron/shell/renderer/api/electron_api_context_bridge.cc#L410) 起 |
| 8 | plain object（`IsPlainObject`） | `CreateProxyForAPI`：**逐 key 建新对象**，不是引用 | [第 443 行](../../../electron/shell/renderer/api/electron_api_context_bridge.cc#L443) |
| 9 | 其余全部 | **兜底结构化克隆**：`blink::CloneableMessage ret; gin::ConvertFromV8(...)`，失败即 throw | [第 453 行](../../../electron/shell/renderer/api/electron_api_context_bridge.cc#L453) |

第 9 条是「只传可序列化对象」的真正执行者：注释只有一句
「V8 serializer will throw an error if required」，异常被 `TryCatch` 捕获后
`return {}`，最终在 `ExposeAPI` / `ProxyFunctionWrapper` 里转成调用方看到的错误。

`IsPlainObject`（[第 100 行](../../../electron/shell/renderer/api/electron_api_context_bridge.cc#L100)）的**反向定义**很长
（30 多个 `Is*` 否证），本质上只放过「`{}` 或 `Object.create(null)`」这一种对象。
所以 `Map`/`Set`/`Date`/`RegExp`/`ArrayBuffer`/`Proxy`/`WeakMap` 全部落到第 9 条走结构化克隆 ——
**它们能过去，但过法是「复制一份」，不是「代理」**。这是 `contextBridge` 里 `Map` 之类对象
「改了不会同步」的根因。

`ProxyFunctionWrapper`（[第 497 行](../../../electron/shell/renderer/api/electron_api_context_bridge.cc#L497)）
的调用约定值得单独记：

```
主 world 调 proxyFn(a, b)
  → 取 data 里的原函数 + receiver
  → 每次调用**新建一个 ObjectCache**（:527）    ← 只在本次调用内保 identity
  → 参数逐个 PassValueToOtherContext(调用方 context → 函数所属 context)
  → func->Call(func_owning_context, recv, proxied_args)
  → 返回值再反向传回来；抛错则只搬 message 并在调用方 context 重抛（[第 575 行](../../../electron/shell/renderer/api/electron_api_context_bridge.cc#L575) 起）
```

也就是说**跨 world 的函数调用是「参数/返回值各过一次桥」，函数本体从没离开原 context**。
这也是 `contextBridge` 能安全暴露 `ipcRenderer.invoke` 这类函数的机制 ——
它们在 Electron 的 world 里执行，只有参数和结果跨界。

#### 3.6.3 `object_cache` 解决什么

`ObjectCache`（[object_cache.h:19](../../../electron/shell/renderer/api/context_bridge/object_cache.h#L19)）是一个
**`v8::Local` → `v8::Local` 的哈希表**，key 的 hash 是 `obj->GetIdentityHash()`
（[第 31 行](../../../electron/shell/renderer/api/context_bridge/object_cache.h#L31)）。

它解决三个**不同**的问题，缺一个都会坏：

1. **identity 保持**：`const a = {}; expose({ x: a, y: a })` —— 主 world 里必须拿到 `x === y`。
   没有缓存就是两份 proxy，`===` 不成立。
2. **环与共享子树不爆炸**：`const o = {}; o.self = o;` 或一个对象被 100 处引用，
   递归会无限展开或指数级展开。`CacheProxiedObject` 在**开始递归子项之前**就写入
   （`CreateProxyForAPI` 第 648 行先 `CacheProxiedObject(api, proxy)` 再遍历 key），
   所以环在第二次到达时直接命中缓存。
3. **一次调用的参数互认**：`ProxyFunctionWrapper` 每次调用新建 cache（[第 527 行](../../../electron/shell/renderer/api/electron_api_context_bridge.cc#L527)），
   于是同一次调用里参数中重复出现的对象也是同一份 —— 但**不同调用之间不共享**。

两个实现细节：

- 头文件有一条**硬约束**的警告（[object_cache.h:14](../../../electron/shell/renderer/api/context_bridge/object_cache.h#L14)）：
  「Since it's a `v8::Local`-to-`v8::Local` cache, be careful to destroy it before destroying the
  `HandleScope` that keeps the locals alive.」
  `PassValueToOtherContext` 里的 `local_object_cache` 是栈上对象（[第 481 行](../../../electron/shell/renderer/api/electron_api_context_bridge.cc#L481)），
  正好在 `HandleScope` 之内析构。**改这段代码时最容易犯的错就是把 cache 提到外层的 longer-lived 位置。**
- `insert_or_assign`（[object_cache.cc:18](../../../electron/shell/renderer/api/context_bridge/object_cache.cc#L18)）：
  同一个 `from` 第二次过桥会**覆盖**旧 proxy。对函数（每次调用可能来自不同 context）这是必需的。

### 3.7 `<webview>`：两个 world、两个 bundle 的分工

`<webview>` 是整个渲染进程里**唯一需要同时在 main world 和 Electron world 存在代码**的特性。
原因写在 [lib/renderer/web-view/web-view-element.ts:1](../../../electron/lib/renderer/web-view/web-view-element.ts#L1) 的注释里：

> When using context isolation, the `WebViewElement` and the custom element methods have to be defined
> in the main world to be able to be registered.

也就是说：**`customElements.define('webview', ...)` 必须发生在页面自己的 world**
（`<webview>` 标签是页面写的，元素类必须在页面的 `customElements` 注册表里），
但元素的行为需要 IPC 与 `_linkedBinding`（只能在 Electron 的 world 里）。

于是切成两半：

| 侧 | bundle | 在哪个 world | 干什么 |
| --- | --- | --- | --- |
| Electron 侧 | `webview_bundle`（`lib/webview/init.ts`） | Electron 的 context（contextIsolation 时是 world 999） | 拿到 `guestViewInternal` 与 `webFrame.allowGuestViewElementDefinition`，把它们**藏进 window 的 hidden 槽**或直接 `setupWebView` |
| 页面侧 | `isolated_bundle`（`lib/isolated_renderer/init.ts`，11 行） | **main world**（world 0） | 从参数 `isolatedApi` 里取 hooks，调 `setupWebView(hooks)` 真正 `customElements.define` |

#### 3.7.1 `contextIsolation = false`：只有一半，不需要桥

`webViewInit`（[web-view-init.ts:7](../../../electron/lib/renderer/web-view/web-view-init.ts#L7)）：

```ts
export function webViewInit(webviewTag: boolean, isWebView: boolean) {
  if (webviewTag && !isWebView) {            // :9  防递归 <webview>
    const guestViewInternal = require('@electron/internal/renderer/web-view/guest-view-internal');
    if (process.contextIsolated) {
      v8Util.setHiddenValue(window, 'guestViewInternal', guestViewInternal);   // :13
    } else {
      const { setupWebView } = require('@electron/internal/renderer/web-view/web-view-element');
      setupWebView({                                                         // :17
        guestViewInternal,
        allowGuestViewElementDefinition: webFrame.allowGuestViewElementDefinition,
        setIsWebView: (iframe) => v8Util.setHiddenValue(iframe, 'isWebView', true)
      });
    }
  }
}
```

`contextIsolation = false` 时**同一个 world**，所以直接 `setupWebView`，
hooks 就地构造（`allowGuestViewElementDefinition` 直接取 `webFrame` 上的方法）。
**此时 `isolated_bundle` 根本不会被编译** —— 因为 `SetupMainWorldOverrides`（`virtual` 但两个子类都没重写，只有基类这一份实现）只在
`should_create_isolated_context` 为真时被调用（[electron_render_frame_observer.cc:200](../../../electron/shell/renderer/electron_render_frame_observer.cc#L200) 起）。

#### 3.7.2 `contextIsolation = true`：C++ 负责把 hooks 搬过去

第 1 步（Electron world）：`webViewInit` 只做
`v8Util.setHiddenValue(window, 'guestViewInternal', guestViewInternal)`（[第 13 行](../../../electron/lib/renderer/web-view/web-view-init.ts#L13)）。
**注意 hidden 属性只能同 context 读写**，所以 `guestViewInternal` 必须先落在 Electron world 的 window 上，
等 C++ 去取。

第 2 步（C++）：`RendererClientBase::SetupMainWorldOverrides`
（[renderer_client_base.cc:723](../../../electron/shell/renderer/renderer_client_base.cc#L723)）：

```cpp
if (!prefs.webview_tag) return;                         // :729  ← 唯一用途就是 webview
auto isolated_api = gin_helper::Dictionary::CreateEmpty(isolate);   // :738
isolated_api.SetMethod<&AllowGuestViewElementDefinition>("allowGuestViewElementDefinition");
isolated_api.SetMethod<&SetIsWebView>("setIsWebView");
// 从 Electron 的 context 里取 hidden 的 guestViewInternal
if (global.GetHidden("guestViewInternal", &guest_view_internal)) {    // :747
  auto result = api::PassValueToOtherContext(isolate, source_context, context,
                                             guest_view_internal, ..., false,
                                             api::BridgeErrorTarget::kSource);
  if (!result.IsEmpty()) isolated_api.Set("guestViewInternal", result.ToLocalChecked());
}
util::CompileAndCall(isolate, context, js2c::kIsolatedBundleId, &params, &args);  // :762
```

三处必须注意：

- **`!prefs.webview_tag` 直接 return**：`isolated_bundle` 与 `<webview>` **强绑定**，
  不开 `webviewTag` 的应用永远不付这份成本。（00-overview 把它描述成「contextIsolation 下的
  isolated world 注入」，容易让人以为它与 contextIsolation 有关 —— 它确实**只在** contextIsolation 下跑，
  但**动机**是 webview。）
- **`guestViewInternal` 走的是 `contextBridge` 自己的 `PassValueToOtherContext`**：
  所以它和用户调 `contextBridge.exposeInMainWorld` 走**完全相同**的传值规则。
  `guestViewInternal` 是个普通对象（`{registerEvents, deregisterEvents, createGuest, detachGuest, invoke, ...}`），
  会被逐 key 代理成新对象 + 函数代理。
- **`CompileAndCall` 的 `context` 参数是 main world**（`context` 来自 `DidInstallConditionalFeatures` 的 main world 回调）。
  bundle 本体被编译成 `(isolatedApi) => {...}`，参数名 `isolatedApi` 与
  `kIsolatedBundleParams`（[js2c_bundle_ids.h:39](../../../electron/shell/common/js2c_bundle_ids.h#L39)）逐字对应，
  和构建期 code cache 生成器共享同一份 `constexpr`（FLOW-02 3.7）。

第 3 步（main world）：`lib/isolated_renderer/init.ts` 全文只有 11 行：

```ts
declare const isolatedApi: WebViewImplHooks;      // :4  ← 来自 CompileAndCall 的参数名
if (isolatedApi.guestViewInternal) {              // :6  ← 唯一的门控
  const { setupWebView } = require('@electron/internal/renderer/web-view/web-view-element');
  setupWebView(isolatedApi);                      // :10
}
```

`isolatedApi.guestViewInternal` 只在 C++ 成功跨 world 传值时才存在
（`if (global.GetHidden(...))` + `if (!result.IsEmpty())`）。
**所以那一行 `if` 的实际语义是「Electron world 那边有没有成功把 guestViewInternal 交出来」**，
不是「功能开关」。这也是为什么它在 sandbox 与非 sandbox 下都能工作：
非沙箱下 `webViewInit` 直接建元素、**不写 hidden 槽**，于是 main world 侧拿到空的 `isolatedApi`，
`isolated_renderer/init.ts` 这一侧的 `if` 为假、什么也不做（此时元素已在同一 world 里注册过）。

#### 3.7.3 为什么必须是**独立 bundle**

这是任务书的重点问题，答案有四层，每一层都能在代码里指到：

1. **平台不同**：`renderer` target 是 `alwaysHasNode: true`（[targets.mjs:25](../../../electron/build/bundle/targets.mjs#L25)），
   rolldown 用 `platform: 'node'`，Node 内置模块留成运行期 `require`（`nodeExternalsPlugin`，
   [bundle.mjs:152](../../../electron/build/bundle/bundle.mjs#L152)）。
   主 world **没有 `require`**，把 renderer bundle 扔进去会立刻炸。
2. **`process`/`global` 的来源不同**：非 Node bundle 由 bundler **注入**一个假 `process`
   （`inject.process = ['@electron/internal/webview/process', 'default']`，[第 139 行](../../../electron/build/bundle/bundle.mjs#L139)），
   它只有 `_linkedBinding`/`contextIsolated`/`sandboxed`/`type` 四个字段
   （[lib/webview/process.ts:9](../../../electron/lib/webview/process.ts#L9)）；
   并把 `global` 定义成 `globalThis`（[第 144 行](../../../electron/build/bundle/bundle.mjs#L144)），
   因为「沙箱渲染进程里没有 Node 的 `global`」。
   **`isolated_renderer` 是 `alwaysHasNode: false`**（[targets.mjs:45](../../../electron/build/bundle/targets.mjs#L45)），
   于是 `events` 被 alias 到 C++ 重写的 EventEmitter（[bundle.mjs:101](../../../electron/build/bundle/bundle.mjs#L101)）。
3. **安全边界**：main world 是**不受信任页面**的地盘。如果在那里跑完整的 renderer bundle，
   等于把 `ipcRenderer`、`webFrame`、`crashReporter` 全部直接塞给页面脚本。
   独立 bundle 让「进入 main world 的东西」**只有 `isolatedApi` 一个对象**
   （[renderer_client_base.cc:738](../../../electron/shell/renderer/renderer_client_base.cc#L738)–[741](../../../electron/shell/renderer/renderer_client_base.cc#L741) 只有两个方法 + 一个对象）。
   `filenames.auto.gni` 的 `isolated_bundle_deps` 只有 **9 个文件**（含 3 个 tsconfig/package.json），
   `renderer_bundle_deps` 是 **29 个** —— 规模差就是攻击面差。
4. **code cache flavor**：沙箱进程的 flavor 是 `kSandbox`，它只预编译 `{webview_bundle, isolated_bundle}`
   （[electron_natives_codecache_main.cc:59](../../../electron/shell/common/electron_natives_codecache_main.cc#L59)），
   而 `renderer` flavor 预编译 `{renderer_init, node_init, isolated_bundle}`
   （[第 62 行](../../../electron/shell/common/electron_natives_codecache_main.cc#L62)）。
   **`isolated_bundle` 是唯一同时出现在两个 flavor 里的 bundle** —— 因为它确实
   在两种进程里都要跑（非沙箱进程也会因 `contextIsolation` 而跑它）。

| 维度 | `renderer_init`（主 bundle） | `isolated_bundle` |
| --- | --- | --- |
| target | `renderer` | `isolated_renderer` |
| `alwaysHasNode` | `true` | `false` |
| 依赖文件数 | 29 | 9 |
| 执行者 | `NodeBindings::LoadEnvironment`（[node_bindings.cc:1001](../../../electron/shell/common/node_bindings.cc#L1001)） | `RendererClientBase::SetupMainWorldOverrides`（[renderer_client_base.cc:762](../../../electron/shell/renderer/renderer_client_base.cc#L762)） |
| 参数 | `{process, require}` | `{isolatedApi}` |
| world | Electron 的 context（= Node 的 context） | **main world** |
| 何时跑 | 每个有 Node 的 frame 一次 | 每个「contextIsolation + 主帧/子帧集成 + 有东西要注入」的 frame 一次 |
| 失败后果 | try/catch 包住，log 不抛（[targets.mjs:31](../../../electron/build/bundle/targets.mjs#L31)） | 同（[targets.mjs:46](../../../electron/build/bundle/targets.mjs#L46)） |
| 内容 | 整个 Electron 渲染侧 JS | 只有 `<webview>` 元素注册 |

### 3.8 Web Worker：比渲染进程少了什么

`lib/worker/init.ts` 42 行，做的事情是 `renderer_init` 的**真子集**：

| 步骤 | worker | renderer |
| --- | --- | --- |
| `require('@electron/internal/common/init')` | ✅ [第 6 行](../../../electron/lib/worker/init.ts#L6) | ✅ [第 44 行](../../../electron/lib/renderer/init.ts#L44) |
| `_linkedBinding('electron_common_command_line')` | ✅ [第 9 行](../../../electron/lib/worker/init.ts#L9) | ✅ [第 54 行](../../../electron/lib/renderer/init.ts#L54) |
| `global.module` + `global.require` | ✅ [第 14 行](../../../electron/lib/worker/init.ts#L14)–[15](../../../electron/lib/worker/init.ts#L15) | ✅ 仅 `nodeIntegration` 时（[第 64 行](../../../electron/lib/renderer/init.ts#L64) 起） |
| `__filename`/`__dirname` 伪造 | ✅ [第 19 行](../../../electron/lib/worker/init.ts#L19) 起（`self.location`，含 AudioWorklet 的 `typeof self` 保护） | ✅ [第 71 行](../../../electron/lib/renderer/init.ts#L71) 起（`window.location`） |
| `Module.wrapper` 改写 | ❌ **不做** | ✅ [第 35 行](../../../electron/lib/renderer/init.ts#L35) |
| 删 Node 全局 | ❌ 不做 | ✅ 条件性（[第 125 行](../../../electron/lib/renderer/init.ts#L125)） |
| 跑 preload | ❌ **没有 preload 概念** | ✅ [第 145 行](../../../electron/lib/renderer/init.ts#L145) |
| `window.onerror` → `uncaughtException` | ❌ | ✅ [第 105 行](../../../electron/lib/renderer/init.ts#L105) |

**worker 不删 Node 全局**，因为 worker 的 global 就是 worker 自己的，不存在「页面共享同一 world」的问题。
**worker 不改 `Module.wrapper`**，因为 worker 里 `process`/`global`/`Buffer` 不会被人删。

bundle 侧的差别只有一行（[targets.mjs:33](../../../electron/build/bundle/targets.mjs#L33)–[38](../../../electron/build/bundle/targets.mjs#L38)）：

```js
worker: {
  loadElectronFromAlternateTarget: 'renderer',   // :34
  alwaysHasNode: true,
  targetDeletesNodeGlobals: true,
  wrapInitWithTryCatch: true
}
```

`loadElectronFromAlternateTarget` 的作用在 `bundle.mjs` 里算路径
（[bundle.mjs:54](../../../electron/build/bundle/bundle.mjs#L54)）：

```js
const electronAPIFile = path.resolve(
  libDir,
  target.loadElectronFromAlternateTarget ?? args.target,
  'api', 'exports', 'electron.ts');
```

即 **`require('electron')` 被 alias 到 `lib/renderer/api/exports/electron.ts`**
（[第 94 行](../../../electron/build/bundle/bundle.mjs#L94) 的 `exactAliases` 把 5 个名字都指到它）。
原因很直接：`lib/worker/` 下**没有 `api/` 目录**（只有 `init.ts`），
而 `lib/renderer/api/exports/electron.ts` 正好是 `commonModuleList + rendererModuleList`
（[lib/renderer/api/exports/electron.ts:7](../../../electron/lib/renderer/api/exports/electron.ts#L7)）。
所以 worker 里 `require('electron')` 能拿到**渲染侧那份模块清单**（6 条 renderer 模块）。

> ⚠️ **但这不等于它们能用。** `worker_init` 的 `ProcessType()` 是 `worker`
> （[node_bindings.cc:1050](../../../electron/shell/common/node_bindings.cc#L1050)），
> 绑定表按**进程**门控（`--type=renderer`），所以 `ELECTRON_RENDERER_BINDINGS` 仍然注册
> （FLOW-02 3.2 的结论）；但 `ipcRenderer` 的 worker 分支只实现了 service worker
> （`IPCServiceWorker`，[electron_api_ipc_renderer.cc:276](../../../electron/shell/renderer/api/electron_api_ipc_renderer.cc#L276)），
> 其构造函数 `DCHECK(service_worker_data)`。官方 `docs/tutorial/multithreading.md` 的说法是
> 「none of Electron's built-in modules can be used in a multi-threaded environment」。
> **「模块能 require 到」与「模块能用」在 worker 里是两件事**，见 `open_questions` 第 2 条。

Worker 的 C++ 侧是 `WebWorkerObserver`：

- 构造（[web_worker_observer.cc:58](../../../electron/shell/renderer/web_worker_observer.cc#L58)）：
  `NodeBindings::Create(kWorker, nullptr)` —— **没有 uv loop**，之后 `SetUpIsolate` + 装回 Blink 的 WASM 回调。
- `WorkerScriptReadyForEvaluation`（[第 72 行](../../../electron/shell/renderer/web_worker_observer.cc#L72)）：
  第一个 context 走完整初始化（`CreateEnvironment` + `LoadEnvironment` 执行 `worker_init`），
  后续 context（AudioWorklet 线程池复用）走 `ShareEnvironmentWithContext`（[第 120 行](../../../electron/shell/renderer/web_worker_observer.cc#L120)）——
  因为「Node.js cannot be re-initialized on the same thread（the allocator shim only loads once）」
  （[第 27 行](../../../electron/shell/renderer/web_worker_observer.cc#L27) 的注释）。
  共享时手工把 `global`/`process`/`require`/`Buffer`/`fetch` 等**逐个搬到新 global**，
  且读旧的用 `ToLocal` 检查（注释：脚本可能用会抛的 accessor 重定义这些全局）。
- 触发门控在渲染 client 侧：`WorkerHasNodeIntegration`（[electron_renderer_client.cc:347](../../../electron/shell/renderer/electron_renderer_client.cc#L347)）
  **排除** service worker / shared worker / 主线程 worklet（[第 354 行](../../../electron/shell/renderer/electron_renderer_client.cc#L354) 的注释给了原因：
  「inability to customize sandbox policies in these workers given that they're run out-of-process」），
  再由 `CreateWorkerContentSettingsClient`（[第 372 行](../../../electron/shell/renderer/electron_renderer_client.cc#L372)）把
  `nodeIntegrationInWorker && (isMainFrame || nodeIntegrationInSubFrames)` 传下去。

### 3.9 `wrapInitWithTryCatch`：哪些 target 有、为什么

| target | `alwaysHasNode` | `wrapInitWithTryCatch` | `targetDeletesNodeGlobals` | 谁执行 |
| --- | :-: | :-: | :-: | --- |
| `browser` | ✅ | ❌ | ❌ | `LoadEnvironment` |
| `renderer` | ✅ | ✅ [targets.mjs:31](../../../electron/build/bundle/targets.mjs#L31) | ✅ | `LoadEnvironment` |
| `worker` | ✅ | ✅ [第 37 行](../../../electron/build/bundle/targets.mjs#L37) | ✅ | `LoadEnvironment` |
| `webview` | ❌ | ✅ [第 42 行](../../../electron/build/bundle/targets.mjs#L42) | ❌ | `CompileAndCall` |
| `isolated_renderer` | ❌ | ✅ [第 46 行](../../../electron/build/bundle/targets.mjs#L46) | ❌ | `CompileAndCall` |
| `node` | ✅ | ❌ | ❌ | `CompileAndCall`（[node_bindings.cc:1247](../../../electron/shell/common/node_bindings.cc#L1247)） |
| `utility` | ✅ | ❌ | ❌ | `LoadEnvironment` |

包装本身（[bundle.mjs:262](../../../electron/build/bundle/bundle.mjs#L262)）就是把整段代码塞进
`try { ... } catch (err) { console.error('Electron <file> script failed to run'); console.error(err); }`。

**没有的那三个，理由是同一个：它们是「进程/环境入口脚本」，失败必须向上暴露。**

- **`browser`**：`LoadEnvironment` 刻意**不套 `v8::TryCatch`**
  （[node_bindings.cc:1012](../../../electron/shell/common/node_bindings.cc#L1012) 的注释：
  「like Node's own runMain it runs without a v8::TryCatch, so an exception thrown while it loads the app
  reaches `process.on('uncaughtException')` through V8's message listener」）。
  如果 JS 层再加 try/catch，用户 `main` 脚本里的异常就**永远进不了 `uncaughtException`**，
  整个 app 会「启动后静默什么都没发生」。FLOW-02 4.2 称这类错误「进程启动即失败」，
  正是这条设计的**目的**。
- **`node` / `utility`**：`node_init` 是 ASAR + `fork` 改写，`utility_init` 是 NodeService 的入口
  （FLOW-06 3.5）。它们失败时错误要交给 Node 层（`uncaughtException` / `LOG(ERROR)`）而不是被吞成一行 console。

**有 try/catch 的四个，理由也是同一个：它们在「页面还活着」的时候跑，失败应当降级为日志。**

- `renderer`/`worker`：环境已经建好，JS 入口失败只意味着「这个 frame/worker 的 Electron 功能缺失」，
  页面本身还能跑。
- `webview`/`isolated_renderer`：由 `CompileAndCall` 调用，而 `CompileAndCall` **自己也有一层 `TryCatch`**
  （[node_util.cc:59](../../../electron/shell/common/node_util.cc#L59)）并 `LOG(ERROR)`
  （[第 76 行](../../../electron/shell/common/node_util.cc#L76)）。
  两层保护是刻意的：C++ 那层保证「不把异常漏到 Blink 的 context 创建流程里」，
  JS 那层保证「`console.error` 里有可读的 bundle 名」。

代价写在 FLOW-02 4.2 里，这里补一句**现象级**的：`renderer_init` 失败时
**进程活着、窗口能出、页面能加载、只是 `require('electron').xxx` 全是 `undefined`**，
控制台里只有一行 `Electron renderer_init.js script failed to run` ——
这是渲染侧最难查的一类故障。

### 3.10 `Module.wrapper` 到底在防什么

[lib/renderer/init.ts:35](../../../electron/lib/renderer/init.ts#L35)：

```ts
Module.wrapper = [
  '(function (exports, require, module, __filename, __dirname, process, global, Buffer) { ' +
    'return function (exports, require, module, __filename, __dirname) { ',
  '\n}.call(this, exports, require, module, __filename, __dirname); });'
];
```

它把 Node 的模块包装器从
`(function (exports, require, module, __filename, __dirname) {` 改成
**「外层多收 3 个参数（`process`/`global`/`Buffer`）→ 返回内层 5 参数函数 → 外层立刻 `.call(this, ...)`」**。

#### 三个 Note 分别指什么

- **Note 1**（[第 24 行](../../../electron/lib/renderer/init.ts#L24)）：
  「We rely on a Node patch to actually pass `process` and `global` and other arguments to the wrapper.」
  → 指 `patches/node/pass_all_globals_through_require.patch`。该 patch 在
  `lib/internal/modules/cjs/loader.js` 的 `Module.prototype._compile` 里把
  `FunctionPrototypeCall(compiledWrapper, thisValue, exports, require, module, filename, dirname)`
  改成**多传三个实参** `process, localGlobal, localBuffer`
  （[pass_all_globals_through_require.patch:26](../../../electron/patches/node/pass_all_globals_through_require.patch#L26) 起的 hunk），
  并在文件顶部先把 `global`/`Buffer` 抓成局部常量（[第 16 行](../../../electron/patches/node/pass_all_globals_through_require.patch#L16)），
  这样**即使全局的 `global`/`Buffer` 已经被删掉，`_compile` 仍然持有它们**。
  **没有这个 patch，`Module.wrapper` 里那三个形参就是 `undefined`。**
  两者是**必须成对修改**的契约。
- **Note 2**（[第 27 行](../../../electron/lib/renderer/init.ts#L27)）：
  「Node introduced a new code path to use **native code** to wrap module code, which does not work with
  this hack. However by modifying `Module.wrapper` we can force Node to use the **old code path** to wrap
  module code with JavaScript.」
  → 指 Node 内部的 `wrapSafe`/`compileFunction` 快路径：它把包装器写死在 C++ 里，
  **既不读 `Module.wrapper`、也不能多传参数**。而 Node 的实现里有
  「`Module.wrapper` 被改过 ⇒ 退回到 `wrapScript`（JS 拼接字符串 + `vm` 编译）」的分支，
  所以**这次赋值本身就是一个开关**：赋一个不同的数组，Node 就会走 JS 路径。
  这也是为什么**改这两个字符串里的任何字符（哪怕只是空格）都会改变行为**，
  而不只是「改了个常量」。
- **Note 3**（[第 32 行](../../../electron/lib/renderer/init.ts#L32)）：
  「We provide the equivalent extra variables internally by injecting `lib/common/node-globals.ts`
  (see `inject` in `build/bundle/bundle.mjs`). If you add any extra variables to this wrapper please
  ensure to update that as well.」
  → 指 `targetDeletesNodeGlobals` 的 target 在 bundler 层把**自由引用**的
  `process`/`global`/`Buffer` 重写成从 `lib/common/node-globals.ts` 导入
  （[bundle.mjs:130](../../../electron/build/bundle/bundle.mjs#L130) 的 `Object.assign(inject, {...})`），
  那个文件在模块求值时就抓好了副本（[lib/common/node-globals.ts:10](../../../electron/lib/common/node-globals.ts#L10) 起）。
  **两套机制解决的是同一个问题（全局被删后内部代码还能用），但受众不同**：
  `Module.wrapper` 保护**用户 preload 脚本**，`node-globals.ts` 的 `inject` 保护**Electron 自己的 bundle 代码**。

#### 「在防什么」——三层，一层比一层具体

1. **防 `process` 丢失**（最主要的动机，注释第 21–22 行的原文：
   「Make sure globals like `process` and `global` are always available in preload scripts
   **even after they are deleted in `loaded` script**」）。
   非 `nodeIntegration` + 非 `contextIsolation` 时，preload 跑完会把 `process`/`global`/`Buffer` 从 global 删掉
   （[第 130 行](../../../electron/lib/renderer/init.ts#L130) 起）。而 preload 里常写
   `const { contextBridge } = require('electron')` 之后再异步用 `process.xxx` ——
   靠 wrapper 把 `process` 作为**函数形参**传进来，模块作用域里始终有一份。
2. **防模块代码改写同名局部变量**（内层闭包的注释，[第 37 行](../../../electron/lib/renderer/init.ts#L37)）：
   「By running the code in a new closure, it would be possible for the module code to override
   `process` and `Buffer` with local variables.」
   注意这句是**反讽/记录权衡**：正因为多了一层内层函数，模块作者**可以**用
   `const process = ...` 遮蔽它。外层 `.call(this, ...)` 保证的是**模块顶层**（内层函数的实参）
   一定有值，内层函数体内部的遮蔽是 Node 的常规语义、不打算阻止。
3. **防 Node 的快路径绕过 patch**（Note 2）：如果 `Module.wrapper` 保持原样，
   `pass_all_globals_through_require.patch` 改的那三行实参就**根本没机会被传进去**，
   Note 1 的 patch 会变成死代码。**两处必须同时生效**。

---

## 4. 沙箱 / 非沙箱 / contextIsolation 的四处分支与两个 bundle 的分工

这一节把前文的分散结论压成一张「改哪几处」的对照表 —— 这是读代码时最实用的部分。

### 4.1 `contextIsolation: true/false` 到底改哪几处分支

**只有四处**，且都在渲染侧（主进程侧的 `contextIsolation` 只影响 WebPreferences 传递）：

| # | 分支 | 位置 | `true` 的行为 | `false` 的行为 |
| ---: | --- | --- | --- | --- |
| 1 | **是否创建 world 999** | [electron_render_frame_observer.cc:200](../../../electron/shell/renderer/electron_render_frame_observer.cc#L200) `should_create_isolated_context`（四个合取项：`context_isolation` && main world && (主帧 ‖ `nodeIntegrationInSubFrames`) && `HasScriptsToInject`）→ [第 206 行](../../../electron/shell/renderer/electron_render_frame_observer.cc#L206) `CreateIsolatedWorldContext()` | 创建，命名 "Electron Isolated Context"（[第 241 行](../../../electron/shell/renderer/electron_render_frame_observer.cc#L241)），`ISOLATED_WORLD_ID = 999`（[world_ids.h:17](../../../electron/shell/common/world_ids.h#L17)）；`GetContext` 返回 999（[renderer_client_base.cc:686](../../../electron/shell/renderer/renderer_client_base.cc#L686)） | 不创建，全部用 main world |
| 2 | **`DidCreateScriptContext` 收到哪个 world** | [electron_render_frame_observer.cc:271](../../../electron/shell/renderer/electron_render_frame_observer.cc#L271) `ShouldNotifyClient` | 只通知 `is_isolated_world`（999）；`GetContext` 也指 999，**Node 环境建在 999 里** | 只通知 `is_main_world`（0） |
| 3 | **`<webview>` 元素在哪注册** | [web-view-init.ts:12](../../../electron/lib/renderer/web-view/web-view-init.ts#L12) | Electron world stash hidden → C++ 跨 world 传 hooks → `isolated_bundle` 在 main world `customElements.define` | 就地 `setupWebView`（同一 world），`isolated_bundle` 不跑 |
| 4 | **`process` 全局是否要删** | [lib/renderer/init.ts:125](../../../electron/lib/renderer/init.ts#L125) `shouldDeleteRendererNodeGlobals` | **不删**（页面看不到 Electron world 的 global，没必要删） | 且 `nodeIntegration=false` 时**删**（页面与 preload 共享 global，必须清干净） |

还有一处**容易数错**的：`contextBridge` 本身不算「分支」——
它在 `contextIsolation=false` 时**直接抛错**（[electron_api_context_bridge.cc:1148](../../../electron/shell/renderer/api/electron_api_context_bridge.cc#L1148)），
而不是降级。所以枚举「contextIsolation 影响的代码」时，它属于**守卫**不属于**分支**。

`process.contextIsolated` 这个**给 JS 看的标志**由 `BindProcess` 写
（[renderer_client_base.cc:239](../../../electron/shell/renderer/renderer_client_base.cc#L239)），
三条路径都调用它（非沙箱 [electron_renderer_client.cc:201](../../../electron/shell/renderer/electron_renderer_client.cc#L201)、
沙箱 [electron_sandboxed_renderer_client.cc:53](../../../electron/shell/renderer/electron_sandboxed_renderer_client.cc#L53)、
SW realm 直接写 `true`）。**所以 `process.contextIsolated` 在沙箱渲染进程的 preload 里恒等于 WebPreferences 的值，
而在 SW preload realm 里恒为 `true`。**

### 4.2 为什么沙箱下要用独立 bundle `isolated_bundle` 而不是主 renderer bundle

任务书问的是「沙箱下」，但**准确答案要分两问**：独立 bundle 解决的是「**main world**」的问题，
不是「沙箱」的问题。两者交叉但并不重合：

| 场景 | 有 Node？ | 跑 `renderer_init`？ | 跑 `isolated_bundle`？ |
| --- | :-: | :-: | :-: |
| 非沙箱 + `contextIsolation=false` | ✅ | ✅ | ❌ |
| 非沙箱 + `contextIsolation=true` + `webviewTag` | ✅ | ✅ | ✅（**两个都跑**） |
| 沙箱 + `contextIsolation=false` | ❌ | ❌ | ❌ |
| 沙箱 + `contextIsolation=true` + `webviewTag` | ❌ | ❌ | ✅ |
| 沙箱 + `webviewTag=false` | ❌ | ❌ | ❌ |

也就是说 **`renderer` flavor 的 code cache 里同时有 `renderer_init` 和 `isolated_bundle`**
（[electron_natives_codecache_main.cc:62](../../../electron/shell/common/electron_natives_codecache_main.cc#L62)）——
非沙箱 + contextIsolation 的进程**两个都要**。所以「沙箱所以要用独立 bundle」这个因果链是**错的**；
正确的因果链是：

```
isolated_bundle 要跑在 main world
   → main world 没有 Node（哪怕是非沙箱进程，world 0 也没有 require/process）
   → 必须是一个 alwaysHasNode: false 的 bundle
   → 必须是独立 target（renderer bundle 的 alwaysHasNode 是 true，一个 bundle 只能有一种）
```

沙箱在这个链条里只是**让「没有 Node」变得更彻底**（连 Electron world 里也没有），
从而多了一个后果：沙箱进程的 flavor 变成 `kSandbox`，它**只**预编译 `{webview, isolated}`
（[第 59 行](../../../electron/shell/common/electron_natives_codecache_main.cc#L59)），
连 `renderer_init` 都不在里面 —— 因为沙箱进程根本不跑它。

四个「必须独立」的理由（前一节 3.7.3 已展开，这里只留一句结论）：

1. **平台不兼容**：`platform: 'node'` + 运行期 `require` 在 main world 不可用。
2. **全局注入不同**：非 Node bundle 才有 `process` shim（[bundle.mjs:139](../../../electron/build/bundle/bundle.mjs#L139)）与 `global → globalThis`（[第 144 行](../../../electron/build/bundle/bundle.mjs#L144)）。
3. **安全边界**：进入 main world 的只有一个 `isolatedApi` 对象（两个方法 + 一个对象），不是整套 API。
4. **构建期约束**：`alwaysHasNode` 是 **per-target** 的常量，一个 bundle 无法同时「有 Node」和「没 Node」。

### 4.3 两个 bundle 的职责分工（一句话版）

| bundle | 一句话职责 | 不该做什么 |
| --- | --- | --- |
| `renderer_init`（`lib/renderer/init.ts`，180 行） | 建 Node 环境后的**全部 Electron 渲染侧 JS**：`Module.wrapper` 改写、`electron` 模块别名、**跑 preload**、删/保留 Node 全局、`appCodeLoaded` 握手 | 不碰 main world；不注册 `<webview>` 元素（只把 hooks 塞进 hidden 槽） |
| `isolated_bundle`（`lib/isolated_renderer/init.ts`，11 行） | **只做一件事**：在 main world 里 `customElements.define('webview', ...)` | 不建环境、不跑 preload、不暴露任何 Electron API |

`webview_bundle`（`lib/webview/init.ts`，10 行）是第三块拼图，只在**沙箱**进程用
（`CompileAndCall`，[electron_sandboxed_renderer_client.cc:132](../../../electron/shell/renderer/electron_sandboxed_renderer_client.cc#L132)）：
因为沙箱进程没有 `renderer_init`，所以「把 hooks 塞进 hidden 槽」这件事没有归处，
只能由这个 10 行 bundle 完成（它 `_linkedBinding` 两次：`electron_common_v8_util` 与 `electron_renderer_web_frame`，
[lib/webview/init.ts:8](../../../electron/lib/webview/init.ts#L8)）。
非沙箱进程的同一件事由 [lib/renderer/common-init.ts:13](../../../electron/lib/renderer/common-init.ts#L13) 起完成 ——
**两份代码做同一件事，因为一个在 Node 环境里、一个不在**。

### 4.4 `HasScriptsToInject` 为什么必须在沙箱侧被重写

基类返回 `true`（[renderer_client_base.cc:450](../../../electron/shell/renderer/renderer_client_base.cc#L450)），
沙箱版返回「`webviewTag` 或 有 preload」（[electron_sandboxed_renderer_client.cc:70](../../../electron/shell/renderer/electron_sandboxed_renderer_client.cc#L70)）。

原因是**沙箱进程里「创建一个 context」比非沙箱贵得多**：

- 非沙箱：context 里总要建 Node 环境（`nodeIntegration` 与否都建，见
  [electron_renderer_client.cc:148](../../../electron/shell/renderer/electron_renderer_client.cc#L148) 的 TODO），
  所以「有没有东西注入」不影响成本。
- 沙箱：不建 Node 环境，**如果既没有 `webviewTag` 又没有 preload，创建 context 纯属浪费**。
  `DidClearWindowObject`（[renderer_client_base.cc:455](../../../electron/shell/renderer/renderer_client_base.cc#L455)）
  里的 `HasScriptsToInject(render_frame)` 就是为了**避免为一个空 frame 强制创建 main world context**。
  头文件注释把这条写死了（[renderer_client_base.h:68](../../../electron/shell/renderer/renderer_client_base.h#L68)）：
  「When it does not, no context or isolated world is created on the frame's behalf.」

---

## 5. 排查手段

### 5.1 按现象索引

| 现象 | 先看 | 说明 |
| --- | --- | --- |
| preload 里 `process` 是 `undefined` | [lib/renderer/init.ts:35](../../../electron/lib/renderer/init.ts#L35) | `Module.wrapper` 改写没生效或 Node 侧 patch 丢了（Note 1/2），见 3.10 |
| preload 里 `require('fs')` 报 `module not found` | [preload_environment.cc:113](../../../electron/shell/renderer/preload_environment.cc#L113) | 这是**沙箱**路径：`require` 只认 `electron`/`electron/common`(/`electron/renderer`)。要拆文件必须自己 bundle |
| 沙箱 preload 里 `_linkedBinding` 是 `undefined` | [preload_environment.cc:236](../../../electron/shell/renderer/preload_environment.cc#L236) | 设计如此：只有 `unsafely-expose-electron-internals-for-testing` 开关才给 |
| `Unable to load preload script: <path>` | [preload_environment.cc:173](../../../electron/shell/renderer/preload_environment.cc#L173)（沙箱）/ [lib/renderer/init.ts:154](../../../electron/lib/renderer/init.ts#L154)（非沙箱） | 两处文案完全相同但**代码路径不同**：前者是 C++ `ReportPreloadError`，后者是 JS `catch`。看有没有 `BROWSER_PRELOAD_ERROR` IPC 就能区分 |
| preload 完全没跑，且没有任何日志 | [electron_render_frame_observer.cc:254](../../../electron/shell/renderer/electron_render_frame_observer.cc#L254) → [renderer_client_base.cc:244](../../../electron/shell/renderer/renderer_client_base.cc#L244) | 帧级门控：非主帧且没开 `nodeIntegrationInSubFrames`、或这是 `<webview>` 的 placeholder iframe（`isWebView`） |
| subframe 里 preload 不跑，但主帧正常 | [electron_api_web_contents.cc:3507](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3507) | **两个原因之一在主进程**：`MaybeSendRendererStartupData` 对非主帧直接 return（除非 `AllowsNodeIntegrationInSubFrames` 或 devtools）。渲染侧门控与主进程推送是**两处独立判断** |
| `contextBridge API can only be used when contextIsolation is enabled` | [electron_api_context_bridge.cc:1148](../../../electron/shell/renderer/api/electron_api_context_bridge.cc#L1148) | `contextIsolation: false` 下调用必抛，没有降级 |
| `Cannot bind an API on top of an existing property on the window object` | [electron_api_context_bridge.cc:751](../../../electron/shell/renderer/api/electron_api_context_bridge.cc#L751) | key 已被占用（**包括上一次 `exposeInMainWorld` 的只读属性**，因为 `SetReadOnlyNonConfigurable`） |
| 暴露出去的对象在页面里改不动 | [electron_api_context_bridge.cc:774](../../../electron/shell/renderer/api/electron_api_context_bridge.cc#L774) | `DeepFreeze` + `SetReadOnlyNonConfigurable`。要可变只能开 `kContextBridgeMutability` |
| `contextBridge recursion depth exceeded` | [electron_api_context_bridge.cc:172](../../../electron/shell/renderer/api/electron_api_context_bridge.cc#L172) | 1000 层。常见于 DOM 树或循环引用被当普通对象递归 |
| `exposeInMainWorld` 之后页面里 `Map` 改了不生效 | [electron_api_context_bridge.cc:452](../../../electron/shell/renderer/api/electron_api_context_bridge.cc#L452) | `Map`/`Date`/`Set` 走兜底结构化克隆（**复制**），不是代理 |
| `<webview>` 标签在页面里是未知元素 | [web-view-init.ts:9](../../../electron/lib/renderer/web-view/web-view-init.ts#L9) | 三个前置条件任一不满足：`webviewTag` 未开、这是 `<webview>` 内部（`isWebView`，防递归）、或 `isolated_bundle` 没跑（见下一行） |
| `<webview>` 在 `contextIsolation` 下注册失败但 `false` 时正常 | [renderer_client_base.cc:747](../../../electron/shell/renderer/renderer_client_base.cc#L747) | `guestViewInternal` 没跨 world 传成功 → `isolated_renderer/init.ts:6` 的 `if` 为假。查 Electron world 里有没有 `setHiddenValue(window,'guestViewInternal')` |
| `Electron renderer_init.js script failed to run` | [bundle.mjs:266](../../../electron/build/bundle/bundle.mjs#L266) | `wrapInitWithTryCatch` 把异常降级成日志：**进程活着、窗口能出、API 全 undefined**。这是渲染侧最难查的故障（3.9） |
| Worker 里 `require('electron').ipcRenderer` 崩 | [electron_api_ipc_renderer.cc:276](../../../electron/shell/renderer/api/electron_api_ipc_renderer.cc#L276) | worker 只实现了 service worker 的 transport，`DCHECK(service_worker_data)`；官方说法是 worker 里不能用 Electron 内置模块（`open_questions` 第 2 条） |
| Worker 里没有 `process.appCodeLoaded` | [node_bindings.cc:935](../../../electron/shell/common/node_bindings.cc#L935) | 只给 `kBrowser`/`kRenderer` 挂，`kWorker` 不挂 |
| 沙箱渲染进程 `process.versions.cldr` 是空串 | [preload_utils.cc:219](../../../electron/shell/renderer/preload_utils.cc#L219) | 从 ICU 现算，ICU 未初始化时为空。注释说明了原因（不跑 Node bootstrap） |
| preload 改了但行为没变（code cache 疑似陈旧） | [preload_utils.cc:150](../../../electron/shell/renderer/preload_utils.cc#L150) | 源码尾部的 `//# electronPreloadParameters=` 后缀是判 stale 的依据；改了参数表却没改这里会拿旧缓存 |
| 主进程 `ipcMain` 收到 `BROWSER_PRELOAD_ERROR` | [lib/common/ipc-messages.ts:1](../../../electron/lib/common/ipc-messages.ts#L1) | 这是**公开常量**，不是隐藏 channel；preload 报错走 `ipcRendererInternal`（FLOW-06 4.3） |
| `prompt() is not supported` | [window_setup.cc:45](../../../electron/shell/renderer/window_setup.cc#L45) | Electron 把 `prompt` 换成抛错版本（[第 109 行](../../../electron/shell/renderer/window_setup.cc#L109) 的 `SetUpWindow` 里 `SetFunction`），devtools/chrome/chrome-extension 页面除外（[第 103 行](../../../electron/shell/renderer/window_setup.cc#L103)） |
| 沙箱窗口里 `window.close()` 无效 | [window_setup.cc:104](../../../electron/shell/renderer/window_setup.cc#L104) | `close` 只在「非 sandbox + 主帧 + 非 webview」时安装（[第 118 行](../../../electron/shell/renderer/window_setup.cc#L118) 起；注释原文「frames and sandboxed renderers keep Blink's behaviour」） |

### 5.2 只读排查命令（禁用 `npx`，见仓库 `CLAUDE.md`）

```bash
cd /home/edwin/SourceCode/electron

# 某个 preload 相关符号在渲染侧的全部落点（沙箱 / 非沙箱 / SW realm 三条路一次看全）
grep -rn "RunPreloadScripts\|CreateProcessObject\|CreateElectronModule" \
  shell/renderer/ lib/

# 三个 process 工厂的调用点（本文 3.5 的三行结论就是这么来的）
grep -rn "BindProcess\|ElectronBindings::BindTo\|CreateProcessObject" shell/renderer/

# contextIsolation 影响的所有分支（应只有 4 处 + 1 个守卫）
grep -rn "context_isolation\|contextIsolated" shell/renderer/ lib/ | grep -v Binary

# 哪些 target 带 try/catch、哪些带 Node、哪些借 renderer 的 electron 导出
python3 -c "
import re
t=open('build/bundle/targets.mjs').read()
for name in ['browser','renderer','worker','webview','isolated_renderer','node','utility']:
    m=re.search(r'\b'+name+r':\s*\{(.*?)\n  \}', t, re.S)
    body=m.group(1) if m else ''
    print(f'{name:18} tryCatch={\"wrapInitWithTryCatch\" in body!s:5} '
          f'hasNode={\"alwaysHasNode: true\" in body!s:5} '
          f'alt={\"loadElectronFromAlternateTarget\" in body}')"

# 每个 bundle 实际打包了哪些 lib 文件（规模差 = 攻击面差）
python3 -c "
import re
t=open('filenames.auto.gni').read()
for name in ['renderer_bundle_deps','webview_bundle_deps','isolated_bundle_deps','worker_bundle_deps']:
    m=re.search(name+r'\s*=\s*\[(.*?)\]', t, re.S)
    print(name, len(re.findall(r'\"lib/', m.group(1))))"

# 沙箱进程到底注册了哪些绑定（与 --type 门控逐字对照）
sed -n '60,140p' shell/common/node_bindings.cc | grep -n "V(electron_renderer\|V(electron_common"

# 哪些 bundle 进哪个 code cache flavor（本文 4.2 的表）
sed -n '49,72p' shell/common/electron_natives_codecache_main.cc

# 文档自检（两个校验脚本，任一失败返回 1）
cd /home/edwin/SourceCode/source_learn/electron
python3 plan/verify_anchors.py --doc 07
python3 plan/verify_structure.py --doc 07
```

---

## 6. 与其他流程的衔接

| 衔接点 | 上游/下游 | 说明 |
| --- | --- | --- |
| **`H-IPC-MOJOM`（FLOW-06 → 本文，`dir: in`）** | FLOW-06 已交付并声明 `H-IPC-MOJOM -> FLOW-07/out`（[06-process-model-ipc.md](./06-process-model-ipc.md)）。本文**回执**：消费它来解释三件事 ——① `ipcRenderer` 为什么在 preload **之前**就要造好（[electron_sandboxed_renderer_client.cc:119](../../../electron/shell/renderer/electron_sandboxed_renderer_client.cc#L119)、[lib/renderer/common-init.ts:10](../../../electron/lib/renderer/common-init.ts#L10)），因为 `ipcNative` 是「从 global 私有键取 emitter」的（[electron_ipc_native.cc:21](../../../electron/shell/renderer/electron_ipc_native.cc#L21)）；② 为什么没跑过 preload 的 context **收不到**任何 IPC（[第 33 行](../../../electron/shell/renderer/electron_ipc_native.cc#L33) 的 `value.IsEmpty()` 早退）；③ service worker 的 IPC 只在 **preload realm** 里可见（[service_worker_data.cc:38](../../../electron/shell/renderer/service_worker_data.cc#L38)、`GetPreloadRealmContext` 为空即静默返回） | 本文只回答「哪个 context 里有哪些 emitter」，Mojo 接口语义、`internal` 双表、`MessageHost` 分流全在 FLOW-06 |
| **`H-PRELOAD`（本文 → FLOW-06，`dir: out`）** | 一对一。本文交付的契约是 `preload_environment::RunPreloadScripts`（[preload_environment.h:48](../../../electron/shell/renderer/preload_environment.h#L48)）的**调用约定**：`(require, process, exports, module, global)` 五个参数（[preload_environment.cc:266](../../../electron/shell/renderer/preload_environment.cc#L266)）、`require` 只认 3 个名字、失败走 `BROWSER_PRELOAD_ERROR`。FLOW-06 需要它来解释「preload 报错为什么能在 `ipcMainInternal` 上收到」以及「preload 里 `ipcRenderer.send` 与页面里发的**语义相同、可达性不同**」 | 反过来，本文**不**声明对 FLOW-06 的内容依赖以外的 handoff；`ipcRendererInternal` 的对象身份归 FLOW-06 |
| `H-BINDING-TABLE`（FLOW-02 → 本文，`dir: in`，广播型） | 本文只消费两条结论：① 5 张表按**进程**门控（所以沙箱渲染进程注册 `ELECTRON_RENDERER_BINDINGS` 5 条）；② 注册是**显式**的，不依赖 `node::Environment` | 见 3.4.1。表成员清单、`GetLinkedBinding` 的字符串比较、链接期/运行期的失败档位见 [02-native-js-bridge.md](./02-native-js-bridge.md) 3.2 / 4.1 |
| `H-JS2C-BUNDLE`（FLOW-02 → 本文，`dir: in`，广播型） | 本文消费 `kIsolatedBundleId`（[js2c_bundle_ids.h:26](../../../electron/shell/common/js2c_bundle_ids.h#L26)）与 `kIsolatedBundleParams`（[第 39 行](../../../electron/shell/common/js2c_bundle_ids.h#L39)）、`kWebViewBundleId` / `kWebViewBundleParams`（[第 24 行](../../../electron/shell/common/js2c_bundle_ids.h#L24) 起），以及「id + params 必须逐字一致」这条 code cache 约束 | 本文只用它们，不重复论证；`ProcessType()` 只能拼 4 个 id 而 bundle 有 7 个的映射见 FLOW-02 4.4 |
| FLOW-05 webContents | `MaybeSendRendererStartupData`（[electron_api_web_contents.cc:3507](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3507)）是本文全部「preload 数据从哪来」的**唯一上游**。它在 `ReadyToCommitNavigation` 里推 `SetStartupData`（[第 3574 行](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3574)），靠「关联接口与 `content.mojom.Frame` 同序」保证**先于** `CommitNavigation` 到达 | 导航时机、`RendererStartupData` 的构造（`BuildForFrame`）与 URL 过滤规则归 FLOW-05；本文只消费「数据到了渲染进程之后」 |
| FLOW-03 session | preload 列表的来源（`Session.setPreloads` 的 `session_prefs->preload_scripts()`，[renderer_startup_data.cc:127](../../../electron/shell/browser/renderer_startup_data.cc#L127)）与 `webPreferences.preload` 的优先级（session 先、per-WC 后，[第 179 行](../../../electron/shell/browser/renderer_startup_data.cc#L179) 起）归 FLOW-03 | 本文不碰注册路径，只消费「已经排好序的 `preload_scripts` 数组」 |
| FLOW-01 启动时序 | `ELECTRON_RUN_AS_NODE` 分支（[node_main.cc:216](../../../electron/shell/app/node_main.cc#L216)）与本文 3.4.1 是**同一处** `RegisterBuiltinBindings()`；`ElectronBrowserMainParts` 如何创建 `ElectronMainDelegate` → `CreateContentRendererClient` 属 FLOW-01 | 本文只讲这个分支**为什么能复用绑定表**，不讲它在启动栈里的位置 |
| FLOW-08 构建 | `targets.mjs` 的 7 个 target、`bundle.mjs` 的 `alwaysHasNode`/`inject`/`wrapInitWithTryCatch`、`filenames.auto.gni` 的 `*_bundle_deps` 是本文第 3.7–3.9 节与第 4 节的**全部依据** | GN 模板、rolldown 细节、`electron_js2c`、code cache flavor 的构建侧见 [08-build-patches.md](./08-build-patches.md)；本文只讲「产物在运行时被谁、在哪个 world 里执行」 |
| [00-overview](./00-overview.md) | 目录地图与三条流水线；本文对应它 3.0 表里的第 12 行「渲染进程 + preload」 | 本文对 3.2 的补充见文首「本文对 00-overview 的两处补充」 |

**本文发出的两个 handoff（一个一对一、一个广播）**：

| anchor | 方向 | 声明的 peer | 基数 | 本文交付什么 |
| --- | --- | --- | --- | --- |
| `H-PRELOAD` | `out` | FLOW-06 | **一对一**（需 FLOW-06 侧回 `H-PRELOAD -> FLOW-07/in` 才闭合；**目前 FLOW-06 只声明了 `H-IPC-MOJOM`/`H-BINDING-TABLE`，该回执缺失**，见文末说明） | `RunPreloadScripts` 的五参数调用约定（3.5 环境 B）、三种宿主各自的 `process` 形状（3.5 A/B/C）、preload 失败的 `BROWSER_PRELOAD_ERROR` 通道（3.4.3） |
| `H-BINDING-TABLE` / `H-JS2C-BUNDLE` | `in` | FLOW-02 | 广播（不要求对端回执） | 只声明**消费**：沙箱进程复用绑定表的具体行（3.4.1）与两个 bundle id / params 的使用点（3.7.2、4.2） |

> **关于 `H-IPC-MOJOM` 的双向闭合**：FLOW-06 的 front-matter 声明
> `H-IPC-MOJOM -> FLOW-07/out`，本文 front-matter 声明 `H-IPC-MOJOM -> FLOW-06/in`，
> 两条 anchor 名、peer、方向逐字配平，`verify_structure.py` 的 `declared` 集合因此闭合。
> 这是一对一锚点（`plan.md` 第三节「基数」列），**不允许广播豁免**，
> 所以本文必须显式回执而不是「默认收到」。
>
> **关于 `H-PRELOAD` 目前仍未闭合（已知、非本文可单方解决）**：它是 `plan.md` 第三节标注的
> **一对一**锚点（07 → 06），且**不在** `verify_structure.py` 的 `BROADCAST_ANCHORS` 白名单里，
> 因此必须**两个方向都出现**才通过。本文已按任务书要求声明
> `H-PRELOAD -> FLOW-06/out`；闭合还差 FLOW-06 在 front-matter 补一条
> `H-PRELOAD -> FLOW-07/in`。**FLOW-06 当前只声明了 `H-IPC-MOJOM` 与 `H-BINDING-TABLE` 两条**
> （[06-process-model-ipc.md](./06-process-model-ipc.md) 的 front-matter），所以
> `python3 plan/verify_structure.py --doc 07` 会且只会报这一条：
>
> ```
> [07-renderer-preload.md] (handoff) FLOW-07 声明 H-PRELOAD -> FLOW-06/out，
> 但 FLOW-06 没有对应的 H-PRELOAD -> FLOW-07/in
> ```
>
> 这个缺口**不是我方内容缺失，也不能靠本文自证闭合**：`verify_structure.py` 的双向校验只读
> 两侧 front-matter，本文无论怎么写都只能贡献「out」那一半。处置建议由总控在 FLOW-06 侧补两行
> （`anchor: H-PRELOAD` / `peer: FLOW-07` / `dir: in`），一处改动即可让全文 9 份文档 0 失败。
> 已就此事单独通报总控。

**本文没有做的三件事**（避免与对端重复）：

1. **不展开 `RendererStartupData` 的字段语义**（`PreloadScriptData` 的 `contents`/`code_cache`/`error`）：
   [api.mojom:10](../../../electron/shell/common/api/api.mojom#L10)、[第 28 行](../../../electron/shell/common/api/api.mojom#L28) 有定义，
   构造逻辑在 FLOW-05，本文只在需要时说「`startup_data` 里有这些才跑 preload」。
2. **不解释 `ipcRenderer` 的 Mojo 跳数**：preload 里 `ipcRenderer.send` 走的是
   `IPCRenderFrame`/`IPCServiceWorker`（[electron_api_ipc_renderer.cc:276](../../../electron/shell/renderer/api/electron_api_ipc_renderer.cc#L276)），
   但 7 跳的完整路径归 FLOW-06 3.2。
3. **不评估 `ghost`/`webview` 的 embedder 侧管理**：`guest-view-internal.ts` 的 6 个 RPC
   （[lib/renderer/web-view/guest-view-internal.ts:24](../../../electron/lib/renderer/web-view/guest-view-internal.ts#L24) 起）在主进程侧由
   `guest-view-manager.ts` 接管，属 FLOW-05。

---

## 7. 锚点表

| 符号 | 文件:行号 | 作用 |
| --- | --- | --- |
| `RendererClientBase` | [renderer_client_base.h:42](../../../electron/shell/renderer/renderer_client_base.h#L42) | 两个渲染 client 的共同基类（本文 entry anchor） |
| `HasScriptsToInject` | [renderer_client_base.h:71](../../../electron/shell/renderer/renderer_client_base.h#L71) | 虚函数：这帧有没有东西要注入（决定是否建 context） |
| `GetContext` | [renderer_client_base.h:80](../../../electron/shell/renderer/renderer_client_base.h#L80) | 「Electron API 跑在哪个 context」的声明 |
| `ShouldLoadPreload` | [renderer_client_base.h:108](../../../electron/shell/renderer/renderer_client_base.h#L108) | 帧级门控的声明，注释写明「never a `<webview>`'s placeholder iframe」 |
| `RendererClientBase::ShouldLoadPreload` | [renderer_client_base.cc:244](../../../electron/shell/renderer/renderer_client_base.cc#L244) | 门控实现：mainFrame / devtools / nodeIntegrationInSubFrames 且非 webview 帧 |
| `IsWebViewFrame` | [renderer_client_base.cc:703](../../../electron/shell/renderer/renderer_client_base.cc#L703) | 靠 hidden 属性 `isWebView` 识别 `<webview>` 的 placeholder iframe |
| `SetIsWebView` | [renderer_client_base.cc:144](../../../electron/shell/renderer/renderer_client_base.cc#L144) | 用 `SetHidden` 打 `isWebView`，页面脚本无法伪造 |
| `GetContext` | [renderer_client_base.cc:676](../../../electron/shell/renderer/renderer_client_base.cc#L676) | Node 环境 context 优先，其次按 contextIsolation 选 999 或 main world |
| `DidClearWindowObject` | [renderer_client_base.cc:455](../../../electron/shell/renderer/renderer_client_base.cc#L455) | 强制为被注入的 frame 创建 main world context |
| `HasScriptsToInject` | [renderer_client_base.cc:450](../../../electron/shell/renderer/renderer_client_base.cc#L450) | 基类默认恒 `true`（非沙箱不省这个成本） |
| `BindProcess` | [renderer_client_base.cc:232](../../../electron/shell/renderer/renderer_client_base.cc#L232) | 写 `isMainFrame`/`contextIsolated`/`contextId`，三条路径共用 |
| `SetupMainWorldOverrides` | [renderer_client_base.cc:723](../../../electron/shell/renderer/renderer_client_base.cc#L723) | 唯一编译 `isolated_bundle` 的地方（声明为 `virtual` 但**两个子类都没有 override**，grep 可证），`webview_tag` 为假直接 return |
| `AllowGuestViewElementDefinition` | [renderer_client_base.cc:767](../../../electron/shell/renderer/renderer_client_base.cc#L767) | 在 `EmbedderNamesAllowedScope` 里执行注册回调（`customElements` 的特殊作用域） |
| `kIsolatedBundleId` | [renderer_client_base.cc:762](../../../electron/shell/renderer/renderer_client_base.cc#L762) | `isolated_bundle` 的执行点（在 main world 里） |
| `RegisterBuiltinBindings` | [electron_sandboxed_renderer_client.cc:41](../../../electron/shell/renderer/electron_sandboxed_renderer_client.cc#L41) | 沙箱进程静态注册绑定表：不需要实例/loop/Environment 的全部证据 |
| `SetUpPreloadEnvironment` | [electron_sandboxed_renderer_client.cc:46](../../../electron/shell/renderer/electron_sandboxed_renderer_client.cc#L46) | 沙箱 preload 的 `process` + `electron` 模块 + 执行，三步在一个函数里 |
| `HasScriptsToInject` | [electron_sandboxed_renderer_client.cc:70](../../../electron/shell/renderer/electron_sandboxed_renderer_client.cc#L70) | 沙箱版：`webviewTag` 或非空 preload 才建 context |
| `RunScriptsAtDocumentStart` | [electron_sandboxed_renderer_client.cc:86](../../../electron/shell/renderer/electron_sandboxed_renderer_client.cc#L86) | 只 `EmitProcessEvent`，不创建任何东西 |
| `DidCreateScriptContext` | [electron_sandboxed_renderer_client.cc:98](../../../electron/shell/renderer/electron_sandboxed_renderer_client.cc#L98) | 沙箱注入主流程：门控 → ipcRenderer → webview bundle → preload → loaded |
| `GetBinding` | [electron_sandboxed_renderer_client.cc:119](../../../electron/shell/renderer/electron_sandboxed_renderer_client.cc#L119) | 先把 `electron_renderer_ipc` 造出来，避免 preload 期间消息无处可去 |
| `kWebViewBundleId` | [electron_sandboxed_renderer_client.cc:132](../../../electron/shell/renderer/electron_sandboxed_renderer_client.cc#L132) | 沙箱进程里 `webview_bundle` 的唯一调用点 |
| `EmitProcessEvent` | [electron_sandboxed_renderer_client.cc:146](../../../electron/shell/renderer/electron_sandboxed_renderer_client.cc#L146) | preload 全部跑完后发 `'loaded'` |
| `Flavor` | [preload_environment.h:30](../../../electron/shell/renderer/preload_environment.h#L30) | 两种 flavor 决定 `kModules` 里哪些模块可见 |
| `CreateElectronModule` | [preload_environment.h:33](../../../electron/shell/renderer/preload_environment.h#L33) | 惰性 `electron` 模块的声明 |
| `CreateProcessObject` | [preload_environment.h:39](../../../electron/shell/renderer/preload_environment.h#L39) | 沙箱/SW 两条路径共用的 `process` 工厂 |
| `RunPreloadScripts` | [preload_environment.h:48](../../../electron/shell/renderer/preload_environment.h#L48) | 五参数调用约定（本文 exit anchor） |
| `kModules` | [preload_environment.cc:42](../../../electron/shell/renderer/preload_environment.cc#L42) | 7 个模块 → 绑定名的静态表，每行带 `renderer_only` |
| `Require` | [preload_environment.cc:93](../../../electron/shell/renderer/preload_environment.cc#L93) | 沙箱 `require`：只认 `electron`/`electron/common`(/`electron/renderer`) |
| `CreateElectronModule` | [preload_environment.cc:191](../../../electron/shell/renderer/preload_environment.cc#L191) | `SetLazyDataProperty` 带 `ReadOnly` + `DontDelete` 属性造惰性 getter |
| `CreateProcessObject` | [preload_environment.cc:209](../../../electron/shell/renderer/preload_environment.cc#L209) | `NewNodeEventEmitter` + assign base + `SetProcessProperties` + hidden 槽 |
| `RunPreloadScripts` | [preload_environment.cc:246](../../../electron/shell/renderer/preload_environment.cc#L246) | 逐脚本 `CompileFunction` + `Call`，单个失败不影响其余 |
| `EmitProcessEvent` | [preload_environment.cc:300](../../../electron/shell/renderer/preload_environment.cc#L300) | 从 hidden 槽取 `process` 再 `emit`，取不到静默返回 |
| `ReportPreloadError` | [preload_environment.cc:173](../../../electron/shell/renderer/preload_environment.cc#L173) | `console.error` 两行 + `BROWSER_PRELOAD_ERROR` IPC |
| `kProcessKey` | [preload_environment.cc:29](../../../electron/shell/renderer/preload_environment.cc#L29) | `"electron:preload-process"`：process 对象的 per-context 隐藏锚点 |
| `GetBinding` | [preload_utils.cc:64](../../../electron/shell/renderer/preload_utils.cc#L64) | 无 Environment 的绑定查找 + per-context 缓存 |
| `GetLinkedBinding` | [preload_utils.cc:74](../../../electron/shell/renderer/preload_utils.cc#L74) | 直接查静态表的调用点（沙箱路径的核心） |
| `kBindingCacheKey` | [preload_utils.cc:46](../../../electron/shell/renderer/preload_utils.cc#L46) | `"native-binding-cache"`：同一 context 里 `Initialize` 只跑一次 |
| `CreatePreloadScript` | [preload_utils.cc:116](../../../electron/shell/renderer/preload_utils.cc#L116) | 源码只在编译时进 V8 一次；code cache 的消费与产出都在这 |
| `SetProcessProperties` | [preload_utils.cc:256](../../../electron/shell/renderer/preload_utils.cc#L256) | arch/platform/version/versions/env/execPath 的填充 |
| `SetPreloadCodeCache` | [preload_utils.cc:198](../../../electron/shell/renderer/preload_utils.cc#L198) | renderer → browser 回传 code cache（主进程验签） |
| `FrameEnvironment` | [electron_renderer_client.cc:34](../../../electron/shell/renderer/electron_renderer_client.cc#L34) | 每帧一个 Node 环境；主帧借用进程级 loop |
| `DidCreateScriptContext` | [electron_renderer_client.cc:141](../../../electron/shell/renderer/electron_renderer_client.cc#L141) | 非沙箱注入主流程（7 步，见 3.3） |
| `CreateEnvironment` | [electron_renderer_client.cc:184](../../../electron/shell/renderer/electron_renderer_client.cc#L184) | 建 `node::Environment`，回调里 `UndeferLoad` |
| `preloadPaths` | [electron_renderer_client.cc:215](../../../electron/shell/renderer/electron_renderer_client.cc#L215) | 只传路径不传内容（非沙箱由 Node 自己读文件） |
| `LoadEnvironment` | [electron_renderer_client.cc:233](../../../electron/shell/renderer/electron_renderer_client.cc#L233) | 执行 `renderer_init`；外面套 `keep_ticks_queued` |
| `WorkerHasNodeIntegration` | [electron_renderer_client.cc:347](../../../electron/shell/renderer/electron_renderer_client.cc#L347) | 排除 SW/shared worker/主线程 worklet，只给 dedicated worker |
| `DidInstallConditionalFeatures` | [electron_render_frame_observer.cc:124](../../../electron/shell/renderer/electron_render_frame_observer.cc#L124) | world 级分发：装窗口、通知 client、决定建不建 world 999 |
| `should_create_isolated_context` | [electron_render_frame_observer.cc:200](../../../electron/shell/renderer/electron_render_frame_observer.cc#L200) | contextIsolation 的四处分支之一 |
| `CreateIsolatedWorldContext` | [electron_render_frame_observer.cc:236](../../../electron/shell/renderer/electron_render_frame_observer.cc#L236) | 设 world 999 的 info 并 `void 0` 触发 context 创建 |
| `ShouldNotifyClient` | [electron_render_frame_observer.cc:254](../../../electron/shell/renderer/electron_render_frame_observer.cc#L254) | 有 Environment 后锁死 world；否则按 contextIsolation 选 999 或 0 |
| `PreloadRealmGlobalScope` | [preload_realm_global_scope.h:21](../../../electron/shell/renderer/preload_realm_global_scope.h#L21) | SW preload realm 的 Global，只暴露 `[Exposed=PreloadRealm]` |
| `PreloadRealmGlobalScope` | [preload_realm_global_scope.h:21](../../../electron/shell/renderer/preload_realm_global_scope.h#L21) | 类注释：只暴露 `[Exposed=PreloadRealm]`/`[Exposed=*]`，其余 defer 给 initiator（IDL 见 [第 7 行](../../../electron/shell/renderer/preload_realm_global_scope.idl#L7)） |
| `OnCreatePreloadableV8Context` | [preload_realm_context.cc:245](../../../electron/shell/renderer/preload_realm_context.cc#L245) | 造 SW realm：world + Global + `v8::Context`（共用 initiator 的微任务队列） |
| `RunInitScript` | [preload_realm_context.cc:151](../../../electron/shell/renderer/preload_realm_context.cc#L151) | SW 的 `process` 工厂：与沙箱同函数、只差 type/contextIsolated/Flavor |
| `GetPreloadRealmContext` | [preload_realm_context.cc:226](../../../electron/shell/renderer/preload_realm_context.cc#L226) | SW 的 IPC 只在这个 context 里 emit |
| `DeepFreeze` | [electron_api_context_bridge.cc:71](../../../electron/shell/renderer/api/electron_api_context_bridge.cc#L71) | 递归冻结 + `GetIdentityHash` 防环；暴露对象的不可变性来源 |
| `IsPlainObject` | [electron_api_context_bridge.cc:100](../../../electron/shell/renderer/api/electron_api_context_bridge.cc#L100) | 30 多个 `Is*` 否证，只放过 `{}`/`Object.create(null)` |
| `PassValueToOtherContextInner` | [electron_api_context_bridge.cc:161](../../../electron/shell/renderer/api/electron_api_context_bridge.cc#L161) | 跨 world 传值的分类器（9 档，见 3.6.2） |
| `kMaxRecursion` | [electron_api_context_bridge.cc:62](../../../electron/shell/renderer/api/electron_api_context_bridge.cc#L62) | 1000 层上限，超了 throw `TypeError` |
| `ProxyFunctionWrapper` | [electron_api_context_bridge.cc:497](../../../electron/shell/renderer/api/electron_api_context_bridge.cc#L497) | 跨 world 函数调用：参数/返回值各过一次桥，本体不离原 context |
| `CreateProxyForAPI` | [electron_api_context_bridge.cc:633](../../../electron/shell/renderer/api/electron_api_context_bridge.cc#L633) | 逐 key 建新对象；先缓存 proxy 再递归（环安全） |
| `ExposeAPI` | [electron_api_context_bridge.cc:742](../../../electron/shell/renderer/api/electron_api_context_bridge.cc#L742) | key 冲突检查 → 传值 → 冻结 → 只读不可配置 |
| `SetReadOnlyNonConfigurable` | [electron_api_context_bridge.cc:774](../../../electron/shell/renderer/api/electron_api_context_bridge.cc#L774) | 页面无法改写已暴露的 API |
| `CheckContextIsolated` | [electron_api_context_bridge.cc:1148](../../../electron/shell/renderer/api/electron_api_context_bridge.cc#L1148) | `contextIsolation=false` 时直接抛错；非 window 环境视为隔离 |
| `ExposeInMainWorld` | [electron_api_context_bridge.cc:1165](../../../electron/shell/renderer/api/electron_api_context_bridge.cc#L1165) | `contextBridge.exposeInMainWorld` 的 C++ 实现 |
| `exposeInMainWorld` | [electron_api_context_bridge.cc:1227](../../../electron/shell/renderer/api/electron_api_context_bridge.cc#L1227) | 挂到 `contextBridge` 对象上的对外方法名 |
| `NODE_LINKED_BINDING_CONTEXT_AWARE` | [electron_api_context_bridge.cc:1246](../../../electron/shell/renderer/api/electron_api_context_bridge.cc#L1246) | `electron_renderer_context_bridge` 的绑定注册 |
| `ObjectCache` | [object_cache.h:19](../../../electron/shell/renderer/api/context_bridge/object_cache.h#L19) | `v8::Local`→`v8::Local` 缓存，保 identity / 防环 / 防指数展开 |
| `CacheProxiedObject` | [object_cache.h:24](../../../electron/shell/renderer/api/context_bridge/object_cache.h#L24) | 写入点；`HandleScope` 生命周期约束写在类注释里 |
| `proxy_map_` | [object_cache.h:38](../../../electron/shell/renderer/api/context_bridge/object_cache.h#L38) | 哈希表本体，key 的 hash 用 `GetIdentityHash()` |
| `CacheProxiedObject` | [object_cache.cc:15](../../../electron/shell/renderer/api/context_bridge/object_cache.cc#L15) | `insert_or_assign`：同一对象二次过桥会覆盖 proxy |
| `Module._load` | [init.ts:12](../../../electron/lib/renderer/init.ts#L12) | 拦 `vm` 模块（与 Blink 的 V8 context 冲突） |
| `Module.wrapper` | [init.ts:35](../../../electron/lib/renderer/init.ts#L35) | 双层闭包注入 `process`/`global`/`Buffer`，顺手强制 Node 走 JS 包装路径 |
| `shouldDeleteRendererNodeGlobals` | [init.ts:125](../../../electron/lib/renderer/init.ts#L125) | 非 Node 集成且非隔离时删全局（contextIsolation 的第四处分支） |
| `onPreloadsLoaded` | [init.ts:130](../../../electron/lib/renderer/init.ts#L130) | preload 全跑完的收尾：删全局 + `appCodeLoaded()` |
| `preloadPaths` | [init.ts:145](../../../electron/lib/renderer/init.ts#L145) | 从 hidden 值取路径，按扩展名分 CJS/ESM 两路 |
| `guestViewInternal` | [init.ts:6](../../../electron/lib/isolated_renderer/init.ts#L6) | `isolated_bundle` 的唯一门控：Electron world 有没有把 hooks 交出来 |
| `setupWebView` | [init.ts:10](../../../electron/lib/isolated_renderer/init.ts#L10) | main world 里真正注册 `<webview>` 的一行 |
| `webViewInit` | [web-view-init.ts:7](../../../electron/lib/renderer/web-view/web-view-init.ts#L7) | 两个 world 的岔路口：stash hidden（隔离）或就地 setup（不隔离） |
| `customElements.define` | [web-view-element.ts:95](../../../electron/lib/renderer/web-view/web-view-element.ts#L95) | 必须在 `allowGuestViewElementDefinition` 的特殊作用域里调用 |
| `setupWebView` | [web-view-element.ts:112](../../../electron/lib/renderer/web-view/web-view-element.ts#L112) | 等 `readystatechange` 再注册（避免 `loading` 期间注册失败） |
| `WebViewImplHooks` | [web-view-impl.ts:14](../../../electron/lib/renderer/web-view/web-view-impl.ts#L14) | 跨 world 传递的那「一个对象」的完整形状（3 个成员） |
| `contextIsolated` | [process.ts:11](../../../electron/lib/webview/process.ts#L11) | 非 Node bundle 的 `process` shim：只有 4 个字段 |
| `_linkedBinding` | [init.ts:9](../../../electron/lib/worker/init.ts#L9) | worker 侧唯一的绑定取用（`command_line`）；注意 worker 不取 renderer 绑定 |
| `require` | [init.ts:15](../../../electron/lib/worker/init.ts#L15) | worker 的 `global.require`（无条件，不像 renderer 要 `nodeIntegration`） |
| `alwaysHasNode` | [targets.mjs:25](../../../electron/build/bundle/targets.mjs#L25) | 决定 bundle 有没有真 `process`/`require`（平台也随之切换） |
| `wrapInitWithTryCatch` | [targets.mjs:31](../../../electron/build/bundle/targets.mjs#L31) | renderer/worker/webview/isolated 有、browser/node/utility 无（3.9） |
| `loadElectronFromAlternateTarget` | [targets.mjs:34](../../../electron/build/bundle/targets.mjs#L34) | worker 借 renderer 的 `exports/electron.ts`（`lib/worker/` 没有 `api/` 目录） |
| `isolated_renderer` | [targets.mjs:44](../../../electron/build/bundle/targets.mjs#L44) | 唯一同时进 `renderer` 与 `sandbox` 两个 code cache flavor 的 bundle |
| `exactAliases` | [bundle.mjs:94](../../../electron/build/bundle/bundle.mjs#L94) | 5 个 `electron*` 模块名 → 目标 target 的 `exports/electron.ts` |
| `inject` | [bundle.mjs:127](../../../electron/build/bundle/bundle.mjs#L127) | `targetDeletesNodeGlobals` 时把 `process`/`global`/`Buffer` 重写成 `node-globals.ts` 的副本 |
| `_global` | [node-globals.ts:10](../../../electron/lib/common/node-globals.ts#L10) | 模块求值时就抓好的 `global`/`process`/`Buffer` 副本 |
| `kIsolatedBundleParams` | [js2c_bundle_ids.h:39](../../../electron/shell/common/js2c_bundle_ids.h#L39) | `{isolatedApi}`：与 `isolated_renderer/init.ts:4` 的 `declare const` 逐字对应 |
| `CompileAndCall` | [node_util.cc:53](../../../electron/shell/common/node_util.cc#L53) | 带 `TryCatch` 的编译+调用，`isolated`/`webview` 两个 bundle 的宿主 |
| `IsSandboxEnabled` | [command_line_args.cc:57](../../../electron/shell/app/command_line_args.cc#L57) | 三行决定整个渲染进程走哪条路 |
| `CreateContentRendererClient` | [electron_main_delegate.cc:457](../../../electron/shell/app/electron_main_delegate.cc#L457) | 两个 client 的二选一发生地 |
| `PreloadScriptData` | [api.mojom:10](../../../electron/shell/common/api/api.mojom#L10) | 单个 preload 的线上表示（id/path/contents/error/code_cache） |
| `RendererStartupData` | [api.mojom:28](../../../electron/shell/common/api/api.mojom#L28) | 一次推送的全部内容（preload 列表 + env + helperExecPath） |
| `SetStartupData` | [api.mojom:53](../../../electron/shell/common/api/api.mojom#L53) | `ElectronFrame` 上的推送方法，与导航同序 |
| `BuildForFrame` | [renderer_startup_data.cc:160](../../../electron/shell/browser/renderer_startup_data.cc#L160) | 主进程侧构造：session preload 先、per-WC preload 后 |
| `IsFrameInSandboxedRenderer` | [renderer_startup_data.cc:71](../../../electron/shell/browser/renderer_startup_data.cc#L71) | 按**进程**而非 WebContents 判断要不要把内容一起推 |
| `MaybeSendRendererStartupData` | [electron_api_web_contents.cc:3507](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3507) | 推送时机与帧级条件（subframe 不推，除非 nodeIntegrationInSubFrames/devtools） |
| `IdForWebPreferencesPreload` | [preload_code_cache.cc:159](../../../electron/shell/browser/preload_code_cache.cc#L159) | `webPreferences.preload` 的稳定 cache id |
| `ScopeForFrame` | [preload_code_cache.cc:173](../../../electron/shell/browser/preload_code_cache.cc#L173) | cache 的安全边界：BrowserContext data dir + renderer process lock |
| `RecordServedPreloads` | [preload_code_cache.cc:209](../../../electron/shell/browser/preload_code_cache.cc#L209) | 记下「到底发了哪份源码」，供回传校验 |
| `SetFromRenderer` | [preload_code_cache.cc:222](../../../electron/shell/browser/preload_code_cache.cc#L222) | 只接受匹配 id/hash 的 cache 写入；持久化的是**主进程的** hash |
| `kEnableSandbox` | [web_contents_preferences.cc:137](../../../electron/shell/browser/web_contents_preferences.cc#L137) | 主进程按 `sandboxed` 决定给渲染进程加哪个沙箱开关 |
| `CurrentProcessJs2cCacheFlavor` | [node_natives_code_cache.cc:15](../../../electron/shell/common/node_natives_code_cache.cc#L15) | 5 个 flavor 的运行期选择；`has_node_env` 决定 renderer/sandbox |
| `BundlesForFlavor` | [electron_natives_codecache_main.cc:49](../../../electron/shell/common/electron_natives_codecache_main.cc#L49) | 每个 flavor 预编译哪些 bundle（`sandbox` → webview+isolated，见 [第 60 行](../../../electron/shell/common/electron_natives_codecache_main.cc#L60)） |
| `ELECTRON_RENDERER_BINDINGS` | [node_bindings.cc:116](../../../electron/shell/common/node_bindings.cc#L116) | 沙箱渲染进程注册的那 5 条（含 `electron_renderer_context_bridge`） |
| `RegisterBuiltinBindings` | [node_bindings.cc:602](../../../electron/shell/common/node_bindings.cc#L602) | 显式注册的实现：只依赖静态函数，不依赖 Environment |
| `GetLinkedBinding` | [node_bindings.cc:621](../../../electron/shell/common/node_bindings.cc#L621) | `name == #modname` 的直接查表路径 |
| `bundle_id` | [node_bindings.cc:1022](../../../electron/shell/common/node_bindings.cc#L1022) | `"internal/electron/js2c/" + ProcessType() + "_init"`；沙箱进程没有它 |
| `ProcessType` | [node_bindings.cc:1050](../../../electron/shell/common/node_bindings.cc#L1050) | 4 个字符串；worker 的 `process.type` 就来自这里 |
| `ISOLATED_WORLD_ID` | [world_ids.h:17](../../../electron/shell/common/world_ids.h#L17) | 取 999：Electron 的 isolated world（离 Chrome 自用 ID 很远） |
| `CreateEmitters` | [electron_api_ipc_renderer.cc:476](../../../electron/shell/renderer/api/electron_api_ipc_renderer.cc#L476) | 造 `ipcRenderer`/`ipcRendererInternal` 两个 emitter |
| `ipcNative` | [electron_api_ipc_renderer.cc:492](../../../electron/shell/renderer/api/electron_api_ipc_renderer.cc#L492) | 写 global hidden 槽，`EmitIPCEvent` 从这取（FLOW-06 的接口面） |
| `IPCServiceWorker` | [electron_api_ipc_renderer.cc:276](../../../electron/shell/renderer/api/electron_api_ipc_renderer.cc#L276) | worker 分支唯一实现，`DCHECK(service_worker_data)` → dedicated worker 不可用 |
| `kIpcKey` | [electron_ipc_native.cc:21](../../../electron/shell/renderer/electron_ipc_native.cc#L21) | `"ipcNative"`：入站 IPC 的 per-context 锚点，没跑 preload 就为空 |
| `EmitIPCEvent` | [electron_ipc_native.cc:40](../../../electron/shell/renderer/electron_ipc_native.cc#L40) | 有 Node 才套 `CallbackScope`（[第 69 行](../../../electron/shell/renderer/electron_ipc_native.cc#L69)） |
| `ServiceWorkerData` | [service_worker_data.cc:38](../../../electron/shell/renderer/service_worker_data.cc#L38) | SW 的 `Message` 只在 preload realm 里 emit |
| `WebWorkerObserver` | [web_worker_observer.cc:58](../../../electron/shell/renderer/web_worker_observer.cc#L58) | `kWorker` 的 NodeBindings：没有 uv loop，线程池复用时共享环境 |
| `SetUpWindow` | [window_setup.cc:99](../../../electron/shell/renderer/window_setup.cc#L99) | 注入 `prompt`（抛错版，[第 109 行](../../../electron/shell/renderer/window_setup.cc#L109)）与条件性 `close`（[第 118 行](../../../electron/shell/renderer/window_setup.cc#L118) 起）；devtools/chrome 页面直接 return |
