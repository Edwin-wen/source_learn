---
doc_id: FLOW-01
title: 启动时序：从 main() 到 app.on('ready') 回调触发
owner: electron-boot
status: done
confidence: high
repo: /home/edwin/SourceCode/electron
version: main (0.0.0-development)
commit: ef0697109f
scope_in:
  - "三个平台的 main() 入口分流、ElectronMainDelegate 各 hook、ElectronBrowserMainParts 全生命周期、LoadAppPackage 与 lib/browser/init.ts 加载用户脚本、App::OnFinishLaunching 发射 ready"
scope_out:
  - "渲染进程侧启动与 preload（FLOW-07）、JS bundle 的构建与 js2c 打包（FLOW-08）、ready 之后的窗口/会话/IPC 业务语义（FLOW-03/04/05/06）"
entry_anchor: "main @ shell/app/electron_main_linux.cc:49"
exit_anchor:  "App::OnFinishLaunching @ shell/browser/api/electron_api_app.cc:640"
handoff:
  - anchor: H-PROC-ENTRY
    peer: FLOW-02
    dir: out
  - anchor: H-MAIN-PARTS
    peer: FLOW-03
    dir: out
  - anchor: H-APP-READY
    peer: FLOW-03
    dir: out
open_questions:
  - "Chromium 侧 `content::ContentMain` → `BrowserMainLoop` 的主循环体（`content/browser/browser_main_loop.cc`）不在本仓库内：`/home/edwin/SourceCode/src` 只有 `build/config` 子集，`shell/` 之外的 `content/` 源码不可读。因此「BrowserMainParts 各 hook 的调用顺序」在本文中**只能依据 Electron 侧重写函数的语义与 Chromium 公开顺序约定**（PreEarlyInitialization → PostEarlyInitialize → PreCreateThreads → ToolkitInitialized → PreMainMessageLoopRun → WillRunMainMessageLoop → PostMainMessageLoopRun），未逐行核对上游源码，标注「未确认（上游不在本树）」。
  - "与 `00-overview.md` §3.4 第 3 点不一致（已核对代码，本文以代码为准）：该处称 `BasicStartupComplete` 做「解析 `--js-flags`、注册 scheme、初始化 fuses」，但 `BasicStartupComplete`（`shell/app/electron_main_delegate.cc:217-285`）里三件都没有——① `--js-flags` 的真正读取在 `JavascriptEnvironment::Initialize`（`shell/browser/javascript_environment.cc:298-300`）；② scheme 注册在 `ElectronContentClient::AddAdditionalSchemes`（`shell/app/electron_content_client.cc:309`）与 JS 侧 `Protocol::RegisterSchemesAsPrivileged`；③ fuses 是从 `build/fuses/fuses.json5` 由 `build/fuses/build.py` 生成 `fuses.h/.cc`（`kFuseWire` 只读字节数组，`IsXxxEnabled()` 就是读某一位，见 [build.py:73-87](../../../electron/build/fuses/build.py#L73-L87)，GN 目标 [BUILD.gn:508](../../../electron/BUILD.gn#L508)），运行时没有「初始化」动作，只有读位。`BasicStartupComplete` 实际做的是 path provider、`ELECTRON_ENABLE_STACK_DUMPING`/`ELECTRON_DISABLE_SANDBOX`、Linux root 检查、tracing sampler。"
  - "`ExecuteModule` 这个符号在本仓库不存在（全仓 grep 无命中），`00-overview.md` 锚点表里 `ExecuteModule → LoadEnvironment` 的写法只是把 `LoadEnvironment` 当作匹配符号；本文该行改用 `NodeBindings::LoadEnvironment` 表述。"
  - "ESM 入口下 `appCodeLoaded` 由 `import()` 的完成回调触发（`lib/browser/init.ts:108-116`），`JoinAppCode` 靠 `uv_run` 泵循环等待；若用户脚本顶层 await 一个永远不 settle 的 Promise，主线程会停在 `JoinAppCode` 里不进入消息循环。这是设计使然，但「此时 Ctrl+C / 信号处理是否已可用」未实测，标注「未确认」。"
  - "macOS 上 `NSApplication` 的 finishLaunching（进而 `applicationDidFinishLaunching:`）由哪个上游函数驱动、以及它相对 `PreMainMessageLoopRun` 的确切先后，取决于 Chromium 的 `content/browser/browser_main_loop.cc` 与 Cocoa 的交互，上游不在本树，标注「未确认」。可确定的是 Electron 侧：macOS 的 `ready` 只由 `ElectronApplicationDelegate` 的两个 Cocoa 回调触发（`#if !BUILDFLAG(IS_MAC)` 整块跳过，见 `shell/browser/electron_browser_main_parts.cc:634-638`）。"
---

# 启动时序：从 `main()` 到 `app.on('ready')`

> 范围：一次 Electron **浏览器进程**启动的完整 C++/JS 接力（不含渲染进程与构建）。
> 所有行号均在 `/home/edwin/SourceCode/electron`（`main` / `ef0697109f`）grep 确认过。
> 锚点写法 `[文件名:行号](../../../electron/相对路径#L行号)`，VSCode 内 Ctrl+点击可跳转。
> 与 [00-overview.md](./00-overview.md) 的关系：总览给路线，本文给每一站的代码位置与分支条件；
> 绑定层机制见 [02-native-js-bridge.md](./02-native-js-bridge.md)，构建侧见
> [08-build-patches.md](./08-build-patches.md)。

---

## 1. 一句话总览

**Electron 的 `main()` 只做两件事：判断「是不是纯 Node 模式」，不是就把控制权交给
Chromium 的 `content::ContentMain`；然后由 `ElectronBrowserMainParts` 在
`PostEarlyInitialization` 里同步建好 V8 + Node 环境、把 app 包信息塞进 global 的
私有槽 `appPackage`、执行 `browser_init` bundle 并把用户 `main` 脚本**跑完**，
最后在 `PreMainMessageLoopRun` 里（Linux/Windows）调用
`Browser::DidFinishLaunching` → `App::OnFinishLaunching` → `Emit("ready")`，
这时消息循环还没转起来。**

换句话说：**用户脚本在消息循环之前同步跑完；`ready` 在消息循环入口之前发射；
两者之间靠 `Browser::is_ready_` 与 `ready_promise_` 兜住乱序。**

---

## 2. 时序图

```mermaid
sequenceDiagram
  autonumber
  participant OS as 操作系统
  participant L as main()<br/>electron_main_linux.cc:49
  participant D as ElectronMainDelegate<br/>electron_main_delegate.cc
  participant C as content::ContentMain<br/>Chromium 上游
  participant BC as ElectronBrowserClient<br/>electron_browser_client.cc:1135
  participant MP as ElectronBrowserMainParts<br/>electron_browser_main_parts.cc
  participant JE as JavascriptEnvironment<br/>+ Node Environment
  participant AP as LoadAppPackage<br/>app_package.cc:87
  participant BI as browser_init bundle<br/>lib/browser/init.ts
  participant U as 用户 main 脚本
  participant B as Browser<br/>browser.cc
  participant A as App<br/>electron_api_app.cc

  OS->>L: exec(electron app)
  L->>L: FixStdioStreams / CommandLine::Init (L50-57)
  alt 命中 run-as-node（fuse 开启 且 环境变量非空）
    L->>L: NodeMain()  ← L63，完全不进 Chromium
  else 正常启动
    L->>D: 构造 delegate (L66)
    L->>C: ContentMain(params) (L70)
    C->>D: BasicStartupComplete (L217)
    C->>D: PreSandboxStartup (L287)
    C->>D: PreBrowserMain (L389)
    C->>D: CreateContentBrowserClient (L446)
    D-->>BC: make_unique<ElectronBrowserClient>
    C->>BC: CreateBrowserMainParts (L1135)
    BC-->>MP: make_unique<ElectronBrowserMainParts>
    C->>MP: PreEarlyInitialization (L256)
    C->>D: PostEarlyInitialization (L415，内存系统)
    C->>MP: PostEarlyInitialization (L283)
    MP->>JE: JavascriptEnvironment + CreateEnvironment (L300/L323)
    MP->>AP: LoadAppPackage() (L344)
    AP-->>MP: path · main · esm · v8Flags
    MP->>MP: SetPrivate(global, appPackage) (L352-357)
    MP->>MP: CreateMicrotasksRunner (L361)
    MP->>BI: node_bindings_->LoadEnvironment (L371)
    BI->>U: Module._load(appPackage.main) (init.ts:120)
    Note over U: CJS 同步跑完<br/>ESM 走 import 后置 appCodeLoaded
    MP->>MP: node_bindings_->JoinAppCode (L374)<br/>泵 uv_run 直到 appCodeLoaded
    Note over C,MP: Chromium 依次回调 PreCreateThreads (L405) /<br/>ToolkitInitialized (L527) / PreCreateMainMessageLoop (L748)<br/>三者相对顺序由上游决定，本树不可见
    C->>MP: PreMainMessageLoopRun (L578)
    MP->>B: WillFinishLaunching (L636, !IS_MAC)
    MP->>B: DidFinishLaunching (L637, !IS_MAC)
    B->>B: is_ready_ 置 true，ready_promise_ resolve (L266-268)
    B->>A: OnFinishLaunching (browser.cc:271 → app.cc:640)
    A->>U: Emit("ready") (app.cc:646)
    MP->>B: PreMainMessageLoopRun 通知 (L641)
    C->>MP: WillRunMainMessageLoop (L651)
    Note over C,MP: 消息循环真正开始跑
    C->>MP: PostMainMessageLoopRun (L702)
  end
```

> 图上 `PreCreateThreads` / `ToolkitInitialized` / `PreCreateMainMessageLoop` 三者的
> 相对顺序依据 Chromium 的
> `BrowserMainRunnerImpl` 约定，**上游 `content/` 源码不在本树**，未逐行核对，
> 已记入 `open_questions`。Electron 侧的**因果**（谁依赖谁）是确定的：
> `LoadAppPackage` 必须在 `CreateEnvironment` 之后（要用 `node_env_->context()`）、
> `LoadEnvironment` 必须在 `SetPrivate` 之后（`init.ts` 要读 `appPackage`）、
> `ready` 必须在 `ready_promise_` 的 resolve 之后（否则 `whenReady` 会丢事件）。

macOS 的分叉在图上省略，用一条替换路径表示：`PreMainMessageLoopRun` 里
`#if !BUILDFLAG(IS_MAC)` 整块被跳过（[electron_browser_main_parts.cc:634](../../../electron/shell/browser/electron_browser_main_parts.cc#L634)），
`WillFinishLaunching` / `DidFinishLaunching` 改由 Cocoa 的
`applicationWillFinishLaunching:` / `applicationDidFinishLaunching:` 回调触发
（[electron_application_delegate.mm:65](../../../electron/shell/browser/mac/electron_application_delegate.mm#L65)、
[electron_application_delegate.mm:96](../../../electron/shell/browser/mac/electron_application_delegate.mm#L96)）。
因此 **macOS 上 `ready` 不经过 `PreMainMessageLoopRun`**（晚于它），
而 Linux/Windows 上 `ready` 就在 `PreMainMessageLoopRun` 的同步帧里发射（早于消息循环）。

---

## 3. 分阶段详解

### 3.1 阶段 1：进程入口分流（唯一一次「要不要 Chromium」的判断）

三个平台入口形状一致，都是「先设命令行，再看 run-as-node，再进 Chromium」：

| 平台 | 入口 | run-as-node 分支 | 进入 ContentMain |
| --- | --- | --- | --- |
| Linux | [electron_main_linux.cc:49](../../../electron/shell/app/electron_main_linux.cc#L49) `main` | [L59-63](../../../electron/shell/app/electron_main_linux.cc#L59-L63) | [L66-70](../../../electron/shell/app/electron_main_linux.cc#L66-L70) |
| Windows | [electron_main_win.cc:88](../../../electron/shell/app/electron_main_win.cc#L88) `wWinMain` | [L163](../../../electron/shell/app/electron_main_win.cc#L163) | [L228](../../../electron/shell/app/electron_main_win.cc#L228) |
| macOS | [electron_main_mac.cc:70](../../../electron/shell/app/electron_main_mac.cc#L70) `main` | [L73-74](../../../electron/shell/app/electron_main_mac.cc#L73-L74) → `ElectronInitializeICUandStartNode` | [L111](../../../electron/shell/app/electron_main_mac.cc#L111) → `ElectronMain` ([electron_library_main.mm:70](../../../electron/shell/app/electron_library_main.mm#L70)) |

macOS 多一层：`main` 只是壳，真正的 `ContentMain` 在
[electron_library_main.mm:88](../../../electron/shell/app/electron_library_main.mm#L88)（`ElectronMain`）。
这一层存在是因为框架（framework）要能被多个可执行文件复用，且要在 `ContentMain` **之前**
把 bundle 路径覆盖好（`OverrideChildProcessPath` / `OverrideFrameworkBundlePath` /
`SetUpBundleOverrides`，见 [electron_library_main.mm:81-83](../../../electron/shell/app/electron_library_main.mm#L81-L83)）。

**`ELECTRON_RUN_AS_NODE=1` 时 Chromium 到底有没有被初始化？答案：没有，一行都没有。**

依据是三条**结构性**证据，不是注释：

1. 分支在 [electron_main_linux.cc:59](../../../electron/shell/app/electron_main_linux.cc#L59) 判断
   `fuses::IsRunAsNodeEnabled() && IsEnvSet(electron::kRunAsNode)`，命中就
   `return electron::NodeMain();`（[L63](../../../electron/shell/app/electron_main_linux.cc#L63)）——
   **函数直接返回**，`electron::ElectronMainDelegate delegate;`（L66）与
   `content::ContentMain`（[L70](../../../electron/shell/app/electron_main_linux.cc#L70)）都不会被执行。
   `kRunAsNode` 这个常量就是 `"ELECTRON_RUN_AS_NODE"`（
   [electron_constants.h:41](../../../electron/shell/common/electron_constants.h#L41)），
   fuse 的出厂默认在 [fuses.json5:5](../../../electron/build/fuses/fuses.json5#L5)（`"run_as_node": "1"`）。
2. `NodeMain()`（[node_main.cc:141](../../../electron/shell/app/node_main.cc#L141)）内部**只**做
   `node::InitializeOncePerProcess` → `JavascriptEnvironment` → `node::CreateEnvironment` →
   `node::LoadEnvironment`（[L401](../../../electron/shell/app/node_main.cc#L401)）→
   `node::SpinEventLoop`（[L405](../../../electron/shell/app/node_main.cc#L405)）。
   它 include 的 content 头只有 `content/public/common/content_descriptors.h`
   （[node_main.cc:49](../../../electron/shell/app/node_main.cc#L49)），**没有** `content_main.h`，
   全文件不出现 `BrowserMainParts`、`ElectronBrowserClient`、`content::ContentMain`。
   即：没有 browser UI 线程、没有 Mojo core、没有 GPU/zygote/渲染进程。
3. 沙箱化与「绑定注册」是另一回事：`NodeMain` 里照样调
   `NodeBindings::RegisterBuiltinBindings()`（[node_main.cc:216](../../../electron/shell/app/node_main.cc#L216)），
   所以纯 Node 模式下 `process._linkedBinding('electron_common_*')`
   （common 表 9 条，[node_bindings.cc:105](../../../electron/shell/common/node_bindings.cc#L105)）可用，
   但浏览器绑定表（`ELECTRON_BROWSER_BINDINGS`，[node_bindings.cc:66](../../../electron/shell/common/node_bindings.cc#L66)）
   那 37 条不会被注册 —— 逐一数过：36 个 `V(electron_browser_*)` 加末尾 1 个
   `V(electron_common_net)`，所以严格说这 37 条里有一个不是 `electron_browser_` 前缀，
   读代码时别被表名骗了。分派依据是 `RegisterBuiltinBindings` 里的
   `IsBrowserProcess()` 判断（[node_bindings.cc:604](../../../electron/shell/common/node_bindings.cc#L604)）：
   `--type` 为空才算浏览器进程
   （[process_util.cc:18](../../../electron/shell/common/process_util.cc#L18) /
   [process_util.cc:23](../../../electron/shell/common/process_util.cc#L23)）。

> 对照：沙箱渲染进程同样会注册链接绑定，但它**不执行任何 init bundle**。
> `ElectronSandboxedRendererClient` 的构造函数里直接
> `NodeBindings::RegisterBuiltinBindings()`（
> [electron_sandboxed_renderer_client.cc:41](../../../electron/shell/renderer/electron_sandboxed_renderer_client.cc#L41)）。
> 这能成立，是因为绑定是「显式注册 + 查表」而不是 `__attribute__((constructor))`，
> 不需要 `NodeBindings` 实例、不需要 uv loop、不需要 `node::Environment`。宏自己的注释就是这么写的：
> 「Allows to explicitly register builtin bindings instead of using
> `__attribute__((constructor))`, and to look one up **without a `node::Environment`**」
> （[node_includes.h:44-47](../../../electron/shell/common/node_includes.h#L44-L47)）；
> 配套的查表函数是 `NodeBindings::GetLinkedBinding`（
> [node_bindings.cc:621](../../../electron/shell/common/node_bindings.cc#L621)），
> 沙箱 preload 的 `_linkedBinding` 就走它，
> 查不到时才抛 `No such binding`
> （[preload_utils.cc:74-79](../../../electron/shell/renderer/preload_utils.cc#L74-L79)）。
> 三条路径（浏览器 / 纯 Node / 沙箱渲染）的差异因此可以一句话概括：
> **绑定表是「谁需要谁注册」，init bundle 才是「谁有 JS 入口谁执行」。**
>
> 顺带把一个容易连带读错的细节分清：沙箱渲染进程里 preload 看到的
> `process.type === 'renderer'` **不是** `node::Environment` 那个只读属性，
> 而是 `SetUpPreloadEnvironment` 手工造的一个 JS `process` 对象上的普通字段
> （[electron_sandboxed_renderer_client.cc:58](../../../electron/shell/renderer/electron_sandboxed_renderer_client.cc#L58)，
> 再经 `preload_environment::CreateProcessObject` 包装成 preload 可见的 process，
> [preload_environment.cc:209](../../../electron/shell/renderer/preload_environment.cc#L209)）。
> 所以「沙箱渲染进程有没有 `process.type`」的答案取决于你问的是哪一层：
> 造出来的 preload `process` 有；真实的 Node `process` 在不跑
> `NodeBindings::CreateEnvironment` 时根本没有这个属性 —— 纯 Node 模式正是后者
> （官方用例把 `typeof process.type` 断言成 `'undefined'`，
> [node.spec.ts:231](../../../electron/spec/node.spec.ts#L231)）。

### 3.2 阶段 2：`ElectronMainDelegate` 的五个 hook

`content::ContentMain` 按固定顺序回调 delegate。Electron 的重写点（全部在
[electron_main_delegate.cc](../../../electron/shell/app/electron_main_delegate.cc)）：

| hook | 行 | Electron 在这里干什么 | 为什么要这么早/这么晚 |
| --- | --- | --- | --- |
| `BasicStartupComplete` | [217](../../../electron/shell/app/electron_main_delegate.cc#L217) | 注册 path provider（`chrome::RegisterPathProvider` / `electron::RegisterPathProvider`，L242-243）、`ELECTRON_ENABLE_STACK_DUMPING`、`ELECTRON_DISABLE_SANDBOX` → 追加 `--no-sandbox`、Linux 上 root 必须带 `--no-sandbox` 否则 `LOG(FATAL)` | 这是唯一能安全改命令行、注册路径的时点（早于所有线程） |
| `PreSandboxStartup` | [287](../../../electron/shell/app/electron_main_delegate.cc#L287) | 覆盖 `DIR_USER_DATA`、日志 preinit、crash keys、子进程 ResourceBundle、非浏览器进程立刻起 crashpad、Ozone `PreSandboxStartup` | 沙箱一旦启用，很多路径/文件访问就做不了了 |
| `PreBrowserMain` | [389](../../../electron/shell/app/electron_main_delegate.cc#L389) | 建 `FieldTrialList`（故意 leak）、`InitializeFeatureList()`、`content::InitializeMojoCore()` | feature list 必须先于 service manager 读取；Mojo core 必须先于任何 Mojo 使用 |
| `PostEarlyInitialization` | [415](../../../electron/shell/app/electron_main_delegate.cc#L415) | 只做 `InitializeMemorySystem()`（内存观测尽早开始采样） | 这一步与 BrowserMainParts 的同名 hook 是**两个不同的函数**，不要混 |
| `CreateContentBrowserClient` | [446](../../../electron/shell/app/electron_main_delegate.cc#L446) | 产出 `ElectronBrowserClient` | 它才是 `BrowserMainParts` 的工厂 |

其余三个 client 工厂按进程类型各产一个：
`CreateContentRendererClient`（[457](../../../electron/shell/app/electron_main_delegate.cc#L457)，按
`IsSandboxEnabled` 二选一）、`CreateContentUtilityClient`（[470](../../../electron/shell/app/electron_main_delegate.cc#L470)）、
GPU client（L451）。`ShouldLoadV8Snapshot`（[492](../../../electron/shell/app/electron_main_delegate.cc#L492)）
显式给 `gpu-process` 返回 false —— GPU 进程不需要 V8，这是省内存/省启动时间的硬优化。
`RunProcess`（[475](../../../electron/shell/app/electron_main_delegate.cc#L475)）把 `relauncher`
进程拦走，让主进程以外多一种「只做重启」的轻量用途。

**关键一跳**：`CreateBrowserMainParts` 在客户端侧，不在 delegate 侧：
[electron_browser_client.cc:1135](../../../electron/shell/browser/electron_browser_client.cc#L1135)
一行 `return std::make_unique<ElectronBrowserMainParts>();`。
这是 Chromium「每个 embedder 自带一份 BrowserMainParts」约定的落点，
也是 Electron 与 Chrome 在启动路径上**第一个真正分道**的地方（Chrome 用 `ChromeBrowserMainParts`）。

> **与 `00-overview.md` §3.4 第 3 点的一处出入（本文以代码为准）**：该处把
> 「解析 `--js-flags`、注册 scheme、初始化 fuses」记在 `BasicStartupComplete` 名下。
> 实测这三件都不在这个函数里：`--js-flags` 在
> [javascript_environment.cc:298-300](../../../electron/shell/browser/javascript_environment.cc#L298-L300)，
> scheme 在 [electron_content_client.cc:309](../../../electron/shell/app/electron_content_client.cc#L309)（`AddAdditionalSchemes`）
> 与 JS 侧 `Protocol::RegisterSchemesAsPrivileged`，
> fuses 是构建期生成的只读字节数组（[build.py:73-87](../../../electron/build/fuses/build.py#L73-L87)），
> 运行时只有读位、没有初始化动作。详见 `open_questions`。

### 3.3 阶段 3：`ElectronBrowserMainParts` 构造（谁先被建出来）

构造函数（[electron_browser_main_parts.cc:180](../../../electron/shell/browser/electron_browser_main_parts.cc#L180)）
在**任何 hook 之前**就把四件东西备好：

```
fake_browser_process_  = BrowserProcessImpl       // Electron 版 g_browser_process
node_bindings_         = NodeBindings::Create(kBrowser, uv_default_loop())
electron_bindings_     = ElectronBindings(uv_loop)
browser_               = Browser()                // 单例宿主，Browser::Get() 就取它
```

两个细节值得记：

- `self_ = this;`（L189）让 `ElectronBrowserMainParts::Get()` 变成全局可达的单例指针；
  `Browser::Get()` 的实现就是 `ElectronBrowserMainParts::Get()->browser()`
  （[browser.cc:84](../../../electron/shell/browser/browser.cc#L84)）。所以**`ready` 事件的对象
  从进程启动就存在、且只有一个**，`App` 在构造时把它注册为 observer
  （[electron_api_app.cc:577](../../../electron/shell/browser/api/electron_api_app.cc#L577)）。
- uv loop 用的是 `uv_default_loop()`，与 `NodeMain` 里用的是同一个 loop
  （[node_main.cc:206](../../../electron/shell/app/node_main.cc#L206)）。这保证
  「Node 的 `process` 视角」和「libuv 的 poller」是同一份，`JoinAppCode` 才能直接 `uv_run` 泵它。

### 3.4 阶段 4：`PostEarlyInitialization` —— 整条链路的心脏

这是本文最重要的一段，10 行代码决定了整个 Electron 应用的生命周期形状
（[electron_browser_main_parts.cc:283](../../../electron/shell/browser/electron_browser_main_parts.cc#L283)）。
按执行顺序拆成 7 步：

| # | 行 | 动作 | 说明 |
| ---: | --- | --- | --- |
| 1 | [300](../../../electron/shell/browser/electron_browser_main_parts.cc#L300) | `js_env_ = make_unique<JavascriptEnvironment>(uv_loop)` | 建 V8 isolate/platform；同时是 `--js-flags` 的真正解析点（`JavascriptEnvironment::Initialize`，[javascript_environment.cc:298-300](../../../electron/shell/browser/javascript_environment.cc#L298-L300)） |
| 2 | [323](../../../electron/shell/browser/electron_browser_main_parts.cc#L323) | `node_env_ = node_bindings_->CreateEnvironment(...)` | 建 Node `Environment`；`process.type` 在这里被设为只读字符串（[node_bindings.cc:933](../../../electron/shell/common/node_bindings.cc#L933)） |
| 3 | [344](../../../electron/shell/browser/electron_browser_main_parts.cc#L344) | `if (auto pkg = LoadAppPackage())` | 定位 `resources/app.asar` → `app` → `default_app.asar`，并 Apply `name/version/desktopName` |
| 4 | [352-357](../../../electron/shell/browser/electron_browser_main_parts.cc#L352-L357) | `Global()->SetPrivate(ctx, Private::ForApi("appPackage"), dict)` | **C++ 侧写 `appPackage` 的唯一位置** |
| 5 | [361](../../../electron/shell/browser/electron_browser_main_parts.cc#L361) | `js_env_->CreateMicrotasksRunner()` | 给 UI 线程挂 TaskObserver，任务结束后跑 microtask checkpoint |
| 6 | [371](../../../electron/shell/browser/electron_browser_main_parts.cc#L371) | `node_bindings_->LoadEnvironment(node_env_)` | 执行 `internal/electron/js2c/browser_init` |
| 7 | [374](../../../electron/shell/browser/electron_browser_main_parts.cc#L374) | `node_bindings_->JoinAppCode()` | 泵 uv loop，等 JS 侧调 `appCodeLoaded` |

第 6 步的 bundle id 是字符串拼出来的：
`"internal/electron/js2c/" + ProcessType() + "_init"`
（[node_bindings.cc:1023](../../../electron/shell/common/node_bindings.cc#L1023)），
浏览器进程拼出 `browser_init`（常量定义在
[js2c_bundle_ids.h:29](../../../electron/shell/common/js2c_bundle_ids.h#L29)）。
拼好后交给 `node::LoadEnvironment` 的回调里 `CompileBundle` + `bundle->Call`
（[node_bindings.cc:1039-1043](../../../electron/shell/common/node_bindings.cc#L1039-L1043)），
调用参数是两个：Node 的 `process` 对象与内部 `require`
（`kInitBundleParams`，[js2c_bundle_ids.h:43](../../../electron/shell/common/js2c_bundle_ids.h#L43)）。
所以 `browser_init` 里的 `process` **不是全局 process 的副本，就是它本身**。

第 7 步之前还夹了两件「等用户脚本改环境」的活：
重新初始化 feature list（L390-391）与日志（L398-399）。原因写在注释里：
用户脚本可以改命令行开关，而 feature list 在 `PreBrowserMain` 已经初始化过一次。
**这解释了一个常见疑惑：「为什么 `app.commandLine.appendSwitch` 在 `main` 顶部写了还有效」**
—— 因为在 `PostEarlyInitialization` 结束前，feature list/日志会被重建。

### 3.5 阶段 5：`appPackage` 这个 `v8::Private` 键，两侧各在哪儿

它是 C++ 与 JS 之间的**数据通道**，且**不经过 `_linkedBinding` 的 exports 对象**：
C++ 把整个 app 描述挂到 global 对象的私有槽上，JS 再通过 `v8_util` 这个绑定把它读出来。
（同样的 `v8::Private` 手法还被 renderer 的 `preloadPaths`
（[lib/renderer/init.ts:145](../../../electron/lib/renderer/init.ts#L145)）和 webview 的
`guestViewInternal` 使用，但**启动链路上**只有 `appPackage` 这一个。）

**C++ 侧（写）**：[electron_browser_main_parts.cc:344-357](../../../electron/shell/browser/electron_browser_main_parts.cc#L344-L357)

```cpp
if (std::optional<AppPackage> package = LoadAppPackage()) {          // L344
  v8::Local<v8::Context> env_context = node_env_->context();          // L345
  gin_helper::Dictionary app_package = gin::Dictionary::CreateEmpty(isolate);
  app_package.Set("path", package->path);                             // L347
  app_package.Set("main", package->main);                             // L348
  app_package.Set("esm", package->esm);                               // L349
  if (!package->v8_flags.empty())
    app_package.Set("v8Flags", package->v8_flags);                    // L351
  env_context->Global()
      ->SetPrivate(env_context,
                   v8::Private::ForApi(
                       isolate, gin::StringToSymbol(isolate, "appPackage")),  // L355
                   gin::ConvertToV8(isolate, app_package))
      .Check();                                                       // L357
}
```

**JS 侧（读）**：[lib/browser/init.ts:63-65](../../../electron/lib/browser/init.ts#L63-L65)

```ts
const appPackage = process
  ._linkedBinding('electron_common_v8_util')
  .getHiddenValue<{ path: string; main: string; esm: boolean; v8Flags?: string }>(global, 'appPackage');
```

两侧能对上，靠的是同一个 API：`v8::Private::ForApi(isolate, key)`。
- 写侧：`v8::Private::ForApi(isolate, gin::StringToSymbol(isolate, "appPackage"))`（L355）
- 读侧：`GetHiddenValue` 内部同样用 `v8::Private::ForApi(isolate, key)`，再
  `HasPrivate` / `GetPrivate`（[electron_api_v8_util.cc:49-61](../../../electron/shell/common/api/electron_api_v8_util.cc#L49-L61)）；
  该方法在 binding 初始化时被导出为 `getHiddenValue`
  （[electron_api_v8_util.cc:167](../../../electron/shell/common/api/electron_api_v8_util.cc#L167)）。

`v8::Private` 的特性决定了这个通道的语义：**JS 侧不可枚举、不可用字符串索引伪造、
且只在「同一个 key 由 API 重建」时可访问**。所以用户脚本在 `main` 里
`global.appPackage` 是 `undefined`，而 `v8Util.getHiddenValue(global,'appPackage')` 能拿到——
这不是 bug，是隔离手段（同样手法也被
[lib/renderer/init.ts:145](../../../electron/lib/renderer/init.ts#L145) 的 `preloadPaths` 使用）。

`AppPackage` 本身的字段与语义见
[app_package.h:19](../../../electron/shell/browser/app_package.h#L19)：
`path`（app 根目录，可能是 asar 内部路径）、`main`（缺省 `index.js`）、
`esm`、`v8_flags`。`main` 与 `esm` 的推导在
[app_package.cc:124-131](../../../electron/shell/browser/app_package.cc#L124-L131)：

```
main = package.json.main 非空 ? 它 : "index.js"                        // L125
esm  = (type == "module" && !main.endsWith(".cjs")) || main.endsWith(".mjs")  // L129-131
```

### 3.6 阶段 6：用户 `main` 脚本在消息循环之前还是之后？—— 之前

这是最容易读错的一点，因为「用户脚本」在直觉上应该跑在 app 循环里。实际顺序是：

```
PostEarlyInitialization (L283)
  ├─ LoadEnvironment (L371)  ──► executes browser_init bundle (lib/browser/init.ts)
  │     └─ init.ts:120  Module._load(appPackage.main)   ← CJS：同步，返回即跑完
  └─ JoinAppCode (L374)      ──► pumps uv_run until appCodeLoaded
PreCreateThreads (L405)
PreMainMessageLoopRun (L578)  ← 此时用户脚本已 100% 执行完
```

**两条路的分叉就一行 `if`**：`lib/browser/init.ts` 第 104 行
`if (appPackage.esm) {`（[init.ts:104](../../../electron/lib/browser/init.ts#L104)）走 ESM，
对应的 `} else {`（[init.ts:117](../../../electron/lib/browser/init.ts#L117)）走 CJS。
前面 78 行（`app.setAppPath`、protocol/service-worker/web-contents/web-frame-main 的预加载、
`window-all-closed` 默认退出、`v8Flags` 应用）**两条路共用**，所以「ESM/CJS 差异」被压缩到
两个分支各自 5 行以内：ESM 支只有 4 行逻辑（构造 file URL、`runEntryPointWithESMLoader`、
成功/失败各调一次 `appCodeLoaded`），CJS 支只有 2 行。这也解释了为什么
`app.setAppPath()` 在 ESM 下同样生效。

- **CJS**：`Module._load(path, Module, true)` 是同步的
  （[lib/browser/init.ts:120](../../../electron/lib/browser/init.ts#L120)）。
  `appCodeLoaded()` 在 `_load` **之前一行**就被调掉（[init.ts:119](../../../electron/lib/browser/init.ts#L119)，
  源码注释写明「doesn't matter here as _load is synchronous」），因此 CJS 路径**不靠回调通知**，
  而是靠「同步返回」保证用户脚本已跑完；这一步触发
  `NodeBindings::SetAppCodeLoaded()`（
  [node_bindings.cc:1107](../../../electron/shell/common/node_bindings.cc#L1107)）把
  `app_code_loaded_` 置位，`JoinAppCode` 的 while 循环（
  [node_bindings.cc:1129](../../../electron/shell/common/node_bindings.cc#L1129)）立刻退出。
- **ESM**：`runEntryPointWithESMLoader`（[init.ts:108](../../../electron/lib/browser/init.ts#L108)）
  是异步的，`appCodeLoaded()` 在 `import()` 的 then/else 里调
  （[init.ts:111](../../../electron/lib/browser/init.ts#L111) / [init.ts:113](../../../electron/lib/browser/init.ts#L113)）。
  这段异步被 `JoinAppCode` 的 `uv_run(loop, UV_RUN_ONCE)` 泵起来，
  所以**即使是 ESM + 顶层 await，也仍然在 `PreMainMessageLoopRun` 之前跑完**。
- 唯一的例外是「永远不 settle 的顶层 await」或用户在 `main` 里显式起一个
  `while(true)`：`JoinAppCode` 会一直泵循环，主线程停在 `PostEarlyInitialization`，
  消息循环永不开始 —— 行为上表现为「窗口不出现、`ready` 不发射」，而不是崩溃。

**`app.whenReady()` 为什么不会丢事件？** 因为两侧各有一道「补发」：

1. C++ 侧 `Browser::WhenReady`（[browser.cc:274](../../../electron/shell/browser/browser.cc#L274)）
   是**惰性建 Promise**：首次调用时建 `ready_promise_`，
   若此时 `is_ready()` 已为 true 立刻 `Resolve()`（L277-279）。
   而 `Browser::DidFinishLaunching` 在通知 observer **之前**就把
   `is_ready_ = true` 并 resolve 已存在的 promise（
   [browser.cc:266](../../../electron/shell/browser/browser.cc#L266) / [browser.cc:268](../../../electron/shell/browser/browser.cc#L268)）。
   于是「先 `whenReady` 后 `ready`」和「先 `ready` 后 `whenReady`」两种顺序都成立，
   不存在「只支持其中一种」的窗口。
2. JS 侧 `app.whenReady` 只是这个 C++ 方法的直接绑定
   （[electron_api_app.cc:2100](../../../electron/shell/browser/api/electron_api_app.cc#L2100)），
   没有额外的 JS 状态需要同步。
   `is_ready_` 的 getter 同在 `browser.h`
   （[browser.h:339](../../../electron/shell/browser/browser.h#L339)），
   绑成 `app.isReady()`（[electron_api_app.cc:2099](../../../electron/shell/browser/api/electron_api_app.cc#L2099)）。

补一个容易忽略的细节：`ready_promise_->Resolve()` 之后 microtask 何时跑。
浏览器进程里 microtask 由两套机制驱动 —— Node 在 libuv 回调返回时的 checkpoint，
以及 `MicrotasksRunner`（UI 线程 TaskObserver，
[electron_browser_main_parts.cc:361](../../../electron/shell/browser/electron_browser_main_parts.cc#L361)）。
`DidFinishLaunching` 发生在 `PreMainMessageLoopRun` 内、是同步 C++ 帧，
此时没有「任务结束」事件；`gin_helper::Promise` 的 `SettleScope` 析构里补了一手：
如果在 UI 线程但没有当前 task（`CurrentTaskForThread()` 为空），就 post 一个空任务，
让 checkpoint 紧接着发生（[promise.cc:66-70](../../../electron/shell/common/gin_helper/promise.cc#L66-L70)）。
**这就是「在 `ready` 里 resolve 的 Promise 不会拖到下一个事件循环」的原因。**

### 3.7 阶段 7：`ready` 事件的完整链条

```
electron_browser_main_parts.cc:636  Browser::Get()->WillFinishLaunching();       // !IS_MAC
electron_browser_main_parts.cc:637  Browser::Get()->DidFinishLaunching(DictValue());
        ↓
browser.cc:255                      void Browser::DidFinishLaunching(DictValue info)
browser.cc:266                        is_ready_ = true;
browser.cc:268                        ready_promise_->Resolve();                 // whenReady 兑现
browser.cc:270-271                    for (observer) observer.OnFinishLaunching(info.Clone());
        ↓  observers_ 里注册的就是 api::App（ctor 里 AddObserver，app.cc:577）
electron_api_app.cc:640             void App::OnFinishLaunching(DictValue launch_info)
electron_api_app.cc:646               Emit("ready", base::Value(std::move(launch_info)));
```

- `App::OnWillFinishLaunching`（[electron_api_app.cc:635](../../../electron/shell/browser/api/electron_api_app.cc#L635)）
  在 Linux/Windows 上先装默认菜单再 `Emit("will-finish-launching")`，
  所以 `will-finish-launching` 一定在 `ready` 之前。
- `Emit` 是 `gin_helper::EventEmitter` 的模板
  （[event_emitter.h:23](../../../electron/shell/common/gin_helper/event_emitter.h#L23)），
  内部 `internal::Event::New` + `this.emit(name, event, args...)`。
  而 `app` 对象的 prototype 在 binding 初始化时被换成 EventEmitter 的 prototype
  （[electron_api_app.cc:2288-2301](../../../electron/shell/browser/api/electron_api_app.cc#L2288-L2301)），
  这是 `app.on(...)` 能工作的前提。
- `ready` 之后还有一次 `Browser::Get()->PreMainMessageLoopRun()`（
  [electron_browser_main_parts.cc:641](../../../electron/shell/browser/electron_browser_main_parts.cc#L641)），
  通知的是 `App::OnPreMainMessageLoopRun`（`electron_api_app.cc:649`），
  它做的是 child-process observer 注册与 singleton socket 监听，与 `ready` 无关。

**顺序保证的强度**：Linux/Windows 上 `ready` 的发射栈完全在
`PreMainMessageLoopRun` 的同步帧内，因此「`ready` 回调里 `new BrowserWindow()`
能成功」不是因为消息循环在跑，而是因为窗口创建所需的一切
（`ElectronBrowserContext`、`NativeWindow`、`WebContents`）都不依赖消息循环已启动；
真正依赖循环的是后续的渲染与导航。

### 3.8 阶段 8：macOS 与 Linux/Windows 的分叉点

分叉点是 **一个 `#if` 包住的两行调用**：

```cpp
// electron_browser_main_parts.cc:634
#if !BUILDFLAG(IS_MAC)
  // The corresponding call in macOS is in ElectronApplicationDelegate.
  Browser::Get()->WillFinishLaunching();                 // L636
  Browser::Get()->DidFinishLaunching(base::DictValue()); // L637
#endif
```

- **Linux / Windows**：两条调用在这里同步执行 → `ready` 在
  `PreMainMessageLoopRun` 内发射（早于消息循环）。
- **macOS**：整块跳过。`ElectronBrowserMainParts` 在
  `PreCreateMainMessageLoop` 里把 `ElectronApplicationDelegate` 设为 `NSApp` 的 delegate
  （[electron_browser_main_parts_mac.mm:23-26](../../../electron/shell/browser/electron_browser_main_parts_mac.mm#L23-L26)），
  真正的发射发生在 Cocoa 的 `applicationWillFinishLaunching:`（
  [electron_application_delegate.mm:65](../../../electron/shell/browser/mac/electron_application_delegate.mm#L65)）
  与 `applicationDidFinishLaunching:`（
  [electron_application_delegate.mm:96](../../../electron/shell/browser/mac/electron_application_delegate.mm#L96)）。
  这两个回调由 `NSApplication` 派发，而 `NSApplication` 的结尾启动（finishLaunching）
  要等主 run loop 转起来才会发生（`InitializeMainNib` 的注释明确说它
  「Replicates NSApplicationMain, but doesn't start a run loop」，
  [electron_browser_main_parts_mac.mm:59](../../../electron/shell/browser/electron_browser_main_parts_mac.mm#L59)），
  因此 **macOS 上 `ready` 晚于 `PreMainMessageLoopRun` 返回**。
  这一段「谁驱动 Cocoa 的 finishLaunching」在 Chromium 上游（不在本树），
  已记入 `open_questions`；Electron 侧可确定的部分是：`ready` 的**唯一**触发路径
  是这两个 delegate 回调，与 Linux/Windows 的 `PreMainMessageLoopRun` 无关。

这带来一个可观测差异：macOS 上 `ready` 里创建的窗口会直接进入已经跑起来的 Cocoa 循环；
Linux/Windows 上则是「先在 `PreMainMessageLoopRun` 里建窗，再由上层把循环转起来」。
接口层看不到差异，但**如果用户在 `ready` 里同步 `app.quit()`**，
Linux/Windows 走的是 `RunQuitClosure` 的 post 一次任务
（[browser.cc:58-63](../../../electron/shell/browser/browser.cc#L58-L63)，注释明确写了
「ready 在 PreMainMessageLoopRun 发射，必须等循环跑一次」），
macOS 不需要这段兜底。这是那个 `#if` 之所以存在的最实际原因。

---

## 4. 五条设计取舍

| # | 决策 | 做法（代码位置） | 代价 | 收益 |
| ---: | --- | --- | --- | --- |
| 1 | **用户脚本在 `PostEarlyInitialization` 同步跑完，而不是在消息循环里当第一个任务** | [electron_browser_main_parts.cc:371-374](../../../electron/shell/browser/electron_browser_main_parts.cc#L371-L374) | 用户 `main` 里写死循环会挂住启动；ESM 顶层 await 也占着主线程 | `app.whenReady()`、`app.on('ready')` 都能在 `ready` 发射前注册好，语义上「同步注册、异步兑现」，与 Node 脚本直觉一致；也避免 Chromium 早早开始导航空窗 |
| 2 | **`appPackage` 用 `v8::Private` 私有槽而不是全局变量/`_linkedBinding` 导出** | 写 [L352-357](../../../electron/shell/browser/electron_browser_main_parts.cc#L352-L357) / 读 [init.ts:63-65](../../../electron/lib/browser/init.ts#L63-L65) | 两侧都要手写 `ForApi` + 同一个字符串，拼错只会得到 `undefined`（且只在 `init.ts` 那一刻才暴露，运行期无提示） | 入口信息不进 JS 命名空间：`global.appPackage` 为 `undefined`，普通属性枚举/序列化都看不到它；同时 `init.ts` 在用户脚本之前就已读走，用户代码即使后续拿到 `v8Util` 也无法改变本次启动选定的 app 路径 |
| 3 | **`browser_init` bundle 是「进程入口」，用 js2c 嵌进二进制** | [node_bindings.cc:1023-1043](../../../electron/shell/common/node_bindings.cc#L1023-L1043) + [js2c_bundle_ids.h:29](../../../electron/shell/common/js2c_bundle_ids.h#L29) | 改 `lib/browser/init.ts` 必须重新构建二进制（见 [08-build-patches.md](./08-build-patches.md)） | 启动零文件 IO、可用 V8 code cache、asar 完整性校验有基点 |
| 4 | **「是否初始化 Chromium」只在入口判一次，且判在 `ContentMain` 之前** | [electron_main_linux.cc:59](../../../electron/shell/app/electron_main_linux.cc#L59) | 两套启动代码（`NodeMain` 与 `BrowserMainParts`）长期并存，维护成本双份 | `ELECTRON_RUN_AS_NODE` 的进程完全不付 Chromium 的启动开销（无 UI 线程/Mojo/子进程框架），也是 `child_process.fork` 能复用同一二进制的前提（fork 钩子见 [lib/node/init.ts](../../../electron/lib/node/init.ts) 的 `ELECTRON_RUN_AS_NODE=1` 注入） |
| 5 | **绑定注册与 init bundle 执行解耦** | 注册：[node_bindings.cc:602](../../../electron/shell/common/node_bindings.cc#L602)；三条注册路径：浏览器 [electron_browser_main_parts.cc:323](../../../electron/shell/browser/electron_browser_main_parts.cc#L323) 内的 `CreateEnvironment`、纯 Node [node_main.cc:216](../../../electron/shell/app/node_main.cc#L216)、沙箱渲染 [electron_sandboxed_renderer_client.cc:41](../../../electron/shell/renderer/electron_sandboxed_renderer_client.cc#L41) | 三处都要记得注册，漏了只会在运行时报 `No such binding` | 沙箱渲染进程没有 `node::Environment` 也能拿到 `_linkedBinding`；纯 Node 模式只注册 common 表，不污染 `electron_browser_*` 命名空间 |

补充一条**不属于取舍、但常被误读**的点：`ElectronMainDelegate::PostEarlyInitialization`
（[electron_main_delegate.cc:415](../../../electron/shell/app/electron_main_delegate.cc#L415)）与
`ElectronBrowserMainParts::PostEarlyInitialization`
（[electron_browser_main_parts.cc:283](../../../electron/shell/browser/electron_browser_main_parts.cc#L283)）
**同名但不是同一个函数**：前者只初始化内存观测系统，后者建 JS/Node 环境并跑用户脚本。
读代码时按「delegate 的 hook」和「BrowserMainParts 的 hook」两套命名空间区分，就不会把
`LoadAppPackage` 误当成 delegate 的职责。

---

## 5. 排查手段

按「现象 → 先看哪一行」索引（全部只读命令，禁用 `npx`）：

| 现象 | 先看 | 判据 |
| --- | --- | --- |
| 进程秒退、无窗口、无报错 | [electron_main_linux.cc:59](../../../electron/shell/app/electron_main_linux.cc#L59) | 环境里误设了 `ELECTRON_RUN_AS_NODE=1` 且 `runAsNode` fuse 为开（默认开），直接进 `NodeMain` |
| 想验证是否走了纯 Node 分支 | [run-as-node.js:4](../../../electron/spec/fixtures/module/run-as-node.js#L4) + [node.spec.ts:231](../../../electron/spec/node.spec.ts#L231) | 官方用例断言 `typeof process.type === 'undefined'` 且 `typeof window === 'undefined'`：`process.type` 只在 [node_bindings.cc:933](../../../electron/shell/common/node_bindings.cc#L933) 设，纯 Node 路径不经过那里 |
| `Unable to find a valid app` | [lib/browser/init.ts:67-72](../../../electron/lib/browser/init.ts#L67-L72) + [app_package.cc:87](../../../electron/shell/browser/app_package.cc#L87) | `getHiddenValue(global,'appPackage')` 为空 → `LoadAppPackage()` 三个候选都没读到 `package.json`；注意 `app.asar`/`app`/`default_app.asar` 的优先顺序 |
| `ready` 一直不来、窗口不出 | [node_bindings.cc:1129](../../../electron/shell/common/node_bindings.cc#L1129) | 卡在 `JoinAppCode`：用户脚本顶层 await 不 settle，或 `main` 里同步死循环 |
| `app.whenReady()` 回调不执行 | [browser.cc:274](../../../electron/shell/browser/browser.cc#L274) | 若 `is_ready_` 已 true 应立刻 resolve；不执行说明 `DidFinishLaunching` 根本没跑（看是否 macOS 上 Cocoa 回调没来） |
| macOS 独有：`ready` 不发射 | [electron_application_delegate.mm:96](../../../electron/shell/browser/mac/electron_application_delegate.mm#L96) | `NSApp.delegate` 没被设成 `ElectronApplicationDelegate`，或 `NSMainNibFile` 实例化失败 |
| 日志/feature flag 不生效 | [electron_browser_main_parts.cc:390-399](../../../electron/shell/browser/electron_browser_main_parts.cc#L390-L399) | 用户脚本改的命令行在 `PostEarlyInitialization` 末尾才被重新消费；改得更晚（如 `ready` 里）无效 |
| 需要主进程日志 | [logging.cc:87](../../../electron/shell/common/logging.cc#L87) | `--enable-logging` / `ELECTRON_ENABLE_LOGGING`；`--log-file` 或 `ELECTRON_LOG_FILE` 落盘 |
| 需要主进程调试器 | [electron_browser_main_parts.cc:609-620](../../../electron/shell/browser/electron_browser_main_parts.cc#L609-L620) | `--remote-debugging-pipe` / `--remote-debugging-port` 在 `PreMainMessageLoopRun` 里起 |
| 想看 `ready` 的调用栈 | 在 `ready` 回调里 `console.log(new Error().stack)` | Linux/Windows 应能看到 `PreMainMessageLoopRun`；macOS 应能看到 Cocoa 的 `applicationDidFinishLaunching` |

常用只读命令：

```bash
cd /home/edwin/SourceCode/electron

# 确认入口分流条件（fuse 名字 vs 环境变量名）
grep -n "IsRunAsNodeEnabled\|kRunAsNode" shell/app/electron_main_linux.cc shell/common/electron_constants.h

# 确认某个 hook 在 BrowserMainParts 的实现位置
grep -n "^\(int\|void\) ElectronBrowserMainParts::" shell/browser/electron_browser_main_parts.cc

# 确认 appPackage 两侧（写/读）是否仍配对
grep -n "appPackage" shell/browser/electron_browser_main_parts.cc lib/browser/init.ts

# 确认 ready 的发射点
grep -n 'Emit("ready"' shell/browser/api/electron_api_app.cc
```

> 构建产物的坑：`lib/` 下的改动必须重新构建才会生效（`browser_init` 被 js2c 嵌进二进制），
> 详见 [08-build-patches.md](./08-build-patches.md)。

---

## 6. 与其他流程的衔接

| 本文讲到的点 | 往下读 |
| --- | --- |
| `NodeBindings::CreateEnvironment` 里 `process.type`、`appCodeLoaded`、`_linkedBinding` 如何被注册成 JS 可见 | [02-native-js-bridge.md](./02-native-js-bridge.md) |
| `Emit("ready")` 之后：`App` 的其余生命周期事件（`before-quit`/`will-quit`/`quit`）、`session` 与 `partition` 的创建时机 | [FLOW-03 `03-main-api-app-session.md`]（未交付时先看 [00-overview.md](./00-overview.md) §3） |
| `ready` 里 `new BrowserWindow()` 落到哪、macOS/Windows/Linux 窗口壳怎么分叉 | [FLOW-04 `04-window-ui.md`]（未交付时先看 [00-overview.md](./00-overview.md) §3） |
| `WebContents` 创建与导航（窗口建好之后才发生） | [FLOW-05 `05-webcontents-navigation.md`]（未交付时先看 [00-overview.md](./00-overview.md) §3） |
| 主进程 ↔ 渲染进程的 Mojo 边界、utilityProcess | [06-process-model-ipc.md](./06-process-model-ipc.md) |
| 沙箱 vs 非沙箱渲染进程、preload 执行（本文只讲了它们的 client 工厂在哪儿创建） | [FLOW-07 `07-renderer-preload.md`]（未交付时先看 [00-overview.md](./00-overview.md) §3） |
| `browser_init` 等 7 个 bundle 的构建、js2c、code cache | [08-build-patches.md](./08-build-patches.md) |

**对下游最有用的三个坐标**（本文交付的接口）：

1. `H-PROC-ENTRY`：进入 Chromium 的唯一入口
   [electron_main_linux.cc:70](../../../electron/shell/app/electron_main_linux.cc#L70)。
2. `H-MAIN-PARTS`：生命周期宿主
   [electron_browser_main_parts.h:77](../../../electron/shell/browser/electron_browser_main_parts.h#L77)
   （实现文件的 hook 序号见本文 §3.4）。
3. `H-APP-READY`：`ready` 的发射点
   [electron_api_app.cc:640](../../../electron/shell/browser/api/electron_api_app.cc#L640)，
   任何「必须在 ready 之后」的 API 都应以
   [browser.h:339](../../../electron/shell/browser/browser.h#L339) 的 `is_ready_` 为唯一判据。

---

## 7. 锚点表

| 符号 | 文件:行号 | 作用 |
| --- | --- | --- |
| `main` | [electron_main_linux.cc:49](../../../electron/shell/app/electron_main_linux.cc#L49) | Linux 进程入口 |
| `IsRunAsNodeEnabled` | [electron_main_linux.cc:59](../../../electron/shell/app/electron_main_linux.cc#L59) | run-as-node 分流条件（fuse && 环境变量） |
| `NodeMain` | [electron_main_linux.cc:63](../../../electron/shell/app/electron_main_linux.cc#L63) | 纯 Node 分支，直接 return，不进 Chromium |
| `ElectronMainDelegate` | [electron_main_linux.cc:66](../../../electron/shell/app/electron_main_linux.cc#L66) | 构造 delegate（Chromium 启动的第一步） |
| `ContentMain` | [electron_main_linux.cc:70](../../../electron/shell/app/electron_main_linux.cc#L70) | 进入 Chromium 启动流程 |
| `wWinMain` | [electron_main_win.cc:88](../../../electron/shell/app/electron_main_win.cc#L88) | Windows 进程入口 |
| `ContentMain` | [electron_main_win.cc:228](../../../electron/shell/app/electron_main_win.cc#L228) | Windows 侧的 Chromium 入口 |
| `ElectronMain` | [electron_library_main.mm:70](../../../electron/shell/app/electron_library_main.mm#L70) | macOS 框架层的真正启动函数 |
| `ContentMain` | [electron_library_main.mm:88](../../../electron/shell/app/electron_library_main.mm#L88) | macOS 的 Chromium 入口 |
| `ElectronInitializeICUandStartNode` | [electron_library_main.mm:91](../../../electron/shell/app/electron_library_main.mm#L91) | macOS 的纯 Node 分支 |
| `NodeMain` | [node_main.cc:141](../../../electron/shell/app/node_main.cc#L141) | 纯 Node 模式主函数（无 content 主循环） |
| `RegisterBuiltinBindings` | [node_main.cc:216](../../../electron/shell/app/node_main.cc#L216) | 纯 Node 模式也注册链接绑定 |
| `SpinEventLoop` | [node_main.cc:405](../../../electron/shell/app/node_main.cc#L405) | 纯 Node 模式的事件循环 |
| `BasicStartupComplete` | [electron_main_delegate.cc:217](../../../electron/shell/app/electron_main_delegate.cc#L217) | 最早的启动钩子：path provider / 命令行 / 日志 |
| `PreSandboxStartup` | [electron_main_delegate.cc:287](../../../electron/shell/app/electron_main_delegate.cc#L287) | 沙箱前置：user-data-dir、crashpad、ResourceBundle |
| `PreBrowserMain` | [electron_main_delegate.cc:389](../../../electron/shell/app/electron_main_delegate.cc#L389) | 建 FieldTrialList + FeatureList + Mojo core |
| `PostEarlyInitialization` | [electron_main_delegate.cc:415](../../../electron/shell/app/electron_main_delegate.cc#L415) | delegate 侧同名 hook：只建内存观测系统 |
| `CreateContentBrowserClient` | [electron_main_delegate.cc:446](../../../electron/shell/app/electron_main_delegate.cc#L446) | 产出 `ElectronBrowserClient` |
| `CreateContentRendererClient` | [electron_main_delegate.cc:457](../../../electron/shell/app/electron_main_delegate.cc#L457) | 沙箱/非沙箱渲染 client 二选一 |
| `ShouldLoadV8Snapshot` | [electron_main_delegate.cc:492](../../../electron/shell/app/electron_main_delegate.cc#L492) | GPU 进程不加载 V8 snapshot |
| `CreateBrowserMainParts` | [electron_browser_client.cc:1135](../../../electron/shell/browser/electron_browser_client.cc#L1135) | 生命周期对象工厂（与 Chrome 分道的点） |
| `ElectronBrowserMainParts` | [electron_browser_main_parts.h:77](../../../electron/shell/browser/electron_browser_main_parts.h#L77) | 主进程生命周期类（7 个 hook） |
| `ElectronBrowserMainParts` | [electron_browser_main_parts.cc:180](../../../electron/shell/browser/electron_browser_main_parts.cc#L180) | 构造函数：Browser 单例 + NodeBindings + uv loop |
| `PreEarlyInitialization` | [electron_browser_main_parts.cc:256](../../../electron/shell/browser/electron_browser_main_parts.cc#L256) | SIGCHLD、macOS Screen、颜色 provider |
| `PostEarlyInitialization` | [electron_browser_main_parts.cc:283](../../../electron/shell/browser/electron_browser_main_parts.cc#L283) | 建 V8 + Node 环境、加载 app 包、执行 init bundle |
| `JavascriptEnvironment` | [electron_browser_main_parts.cc:300](../../../electron/shell/browser/electron_browser_main_parts.cc#L300) | 建 V8 isolate/platform（`--js-flags` 在这里生效） |
| `CreateEnvironment` | [electron_browser_main_parts.cc:323](../../../electron/shell/browser/electron_browser_main_parts.cc#L323) | 创建 Node Environment 并设 `process.type` |
| `LoadAppPackage` | [electron_browser_main_parts.cc:344](../../../electron/shell/browser/electron_browser_main_parts.cc#L344) | 定位 app 并应用 package.json |
| `SetPrivate` | [electron_browser_main_parts.cc:353](../../../electron/shell/browser/electron_browser_main_parts.cc#L353) | C++ 侧写 `appPackage` 的动作 |
| `appPackage` | [electron_browser_main_parts.cc:355](../../../electron/shell/browser/electron_browser_main_parts.cc#L355) | `v8::Private` 键名（C++ 写侧） |
| `CreateMicrotasksRunner` | [electron_browser_main_parts.cc:361](../../../electron/shell/browser/electron_browser_main_parts.cc#L361) | UI 线程 microtask checkpoint |
| `LoadEnvironment` | [electron_browser_main_parts.cc:371](../../../electron/shell/browser/electron_browser_main_parts.cc#L371) | 执行 `browser_init` bundle |
| `JoinAppCode` | [electron_browser_main_parts.cc:374](../../../electron/shell/browser/electron_browser_main_parts.cc#L374) | 泵 uv loop，等用户脚本跑完 |
| `PreCreateThreads` | [electron_browser_main_parts.cc:405](../../../electron/shell/browser/electron_browser_main_parts.cc#L405) | locale、ResourceBundle、Screen、MediaCapture |
| `PreMainMessageLoopRun` | [electron_browser_main_parts.cc:578](../../../electron/shell/browser/electron_browser_main_parts.cc#L578) | 消息循环前最后一站（remote debugging 也在这） |
| `WillFinishLaunching` | [electron_browser_main_parts.cc:636](../../../electron/shell/browser/electron_browser_main_parts.cc#L636) | 非 macOS 的 `will-finish-launching` 触发点 |
| `DidFinishLaunching` | [electron_browser_main_parts.cc:637](../../../electron/shell/browser/electron_browser_main_parts.cc#L637) | 非 macOS 的 `ready` 触发点 |
| `WillRunMainMessageLoop` | [electron_browser_main_parts.cc:651](../../../electron/shell/browser/electron_browser_main_parts.cc#L651) | 交出 QuitWhenIdleClosure，循环即将开跑 |
| `PostMainMessageLoopRun` | [electron_browser_main_parts.cc:702](../../../electron/shell/browser/electron_browser_main_parts.cc#L702) | 停止 Node、销毁 context、收尾 |
| `PreCreateMainMessageLoop` | [electron_browser_main_parts_mac.mm:23](../../../electron/shell/browser/electron_browser_main_parts_mac.mm#L23) | macOS 设置 NSApp delegate |
| `WillFinishLaunching` | [electron_application_delegate.mm:65](../../../electron/shell/browser/mac/electron_application_delegate.mm#L65) | macOS 的 `will-finish-launching` |
| `DidFinishLaunching` | [electron_application_delegate.mm:96](../../../electron/shell/browser/mac/electron_application_delegate.mm#L96) | macOS 的 `ready`（Cocoa 回调驱动） |
| `LoadAppPackage` | [app_package.cc:87](../../../electron/shell/browser/app_package.cc#L87) | 三个候选目录的探测实现 |
| `AppPackage` | [app_package.h:19](../../../electron/shell/browser/app_package.h#L19) | `path`/`main`/`esm`/`v8_flags` 结构 |
| `esm` | [app_package.cc:129](../../../electron/shell/browser/app_package.cc#L129) | ESM 判定：`type==module` 或 `.mjs`，`.cjs` 例外 |
| `getHiddenValue` | [lib/browser/init.ts:65](../../../electron/lib/browser/init.ts#L65) | JS 侧读 `appPackage` |
| `Module._load` | [lib/browser/init.ts:120](../../../electron/lib/browser/init.ts#L120) | CJS 入口：同步加载用户脚本 |
| `runEntryPointWithESMLoader` | [lib/browser/init.ts:108](../../../electron/lib/browser/init.ts#L108) | ESM 入口：异步加载，完成才 `appCodeLoaded` |
| `appCodeLoaded` | [lib/browser/init.ts:95](../../../electron/lib/browser/init.ts#L95) | JS 侧通知 C++「用户代码跑完了」的句柄 |
| `GetHiddenValue` | [electron_api_v8_util.cc:49](../../../electron/shell/common/api/electron_api_v8_util.cc#L49) | 读私有槽的 C++ 实现（`Private::ForApi` + `HasPrivate`） |
| `getHiddenValue` | [electron_api_v8_util.cc:167](../../../electron/shell/common/api/electron_api_v8_util.cc#L167) | 该实现被导出成 JS 方法名 |
| `LoadEnvironment` | [node_bindings.cc:1001](../../../electron/shell/common/node_bindings.cc#L1001) | 执行 `<type>_init` bundle 的总入口 |
| `ProcessType` | [node_bindings.cc:1023](../../../electron/shell/common/node_bindings.cc#L1023) | bundle id 由进程类型字符串拼出 |
| `RegisterBuiltinBindings` | [node_bindings.cc:602](../../../electron/shell/common/node_bindings.cc#L602) | 三张表按进程类型注册绑定 |
| `SetAppCodeLoaded` | [node_bindings.cc:1107](../../../electron/shell/common/node_bindings.cc#L1107) | `appCodeLoaded()` 的 C++ 落点 |
| `JoinAppCode` | [node_bindings.cc:1111](../../../electron/shell/common/node_bindings.cc#L1111) | 泵 `uv_run` 直到 `app_code_loaded_` |
| `kBrowserInitId` | [js2c_bundle_ids.h:29](../../../electron/shell/common/js2c_bundle_ids.h#L29) | `browser_init` 的 bundle id 常量 |
| `CompileAndCall` | [node_util.cc:53](../../../electron/shell/common/node_util.cc#L53) | 编译并调用 js2c bundle 的通用函数 |
| `OnFinishLaunching` | [electron_api_app.cc:640](../../../electron/shell/browser/api/electron_api_app.cc#L640) | 发射 `ready` 的 C++ 函数 |
| `Emit` | [electron_api_app.cc:646](../../../electron/shell/browser/api/electron_api_app.cc#L646) | 实际 `Emit("ready", ...)` 的行 |
| `AddObserver` | [electron_api_app.cc:577](../../../electron/shell/browser/api/electron_api_app.cc#L577) | `App` 注册为 `Browser` 的 observer |
| `whenReady` | [electron_api_app.cc:2100](../../../electron/shell/browser/api/electron_api_app.cc#L2100) | `app.whenReady` 绑定到 `Browser::WhenReady` |
| `WhenReady` | [browser.cc:274](../../../electron/shell/browser/browser.cc#L274) | 惰性建 Promise，已 ready 则立刻 resolve |
| `is_ready_` | [browser.cc:266](../../../electron/shell/browser/browser.cc#L266) | `ready` 状态置位的唯一位置 |
| `DidFinishLaunching` | [browser.cc:255](../../../electron/shell/browser/browser.cc#L255) | 通知所有 observer（含 `App`） |
| `is_ready` | [browser.h:339](../../../electron/shell/browser/browser.h#L339) | `app.isReady()` 的唯一判据 |
| `GetProcessType` | [process_util.cc:18](../../../electron/shell/common/process_util.cc#L18) | 读 `--type` 判定进程角色 |
| `IsBrowserProcess` | [process_util.cc:23](../../../electron/shell/common/process_util.cc#L23) | 「浏览器进程」= `--type` 为空 |
| `RegisterBuiltinBindings` | [electron_sandboxed_renderer_client.cc:41](../../../electron/shell/renderer/electron_sandboxed_renderer_client.cc#L41) | 沙箱渲染进程也注册绑定（但不执行 init bundle） |
| `NODE_LINKED_BINDING_CONTEXT_AWARE` | [node_includes.h:48](../../../electron/shell/common/node_includes.h#L48) | 显式注册宏：不用 `__attribute__((constructor))`，无需 `node::Environment` 即可查表 |
| `GetLinkedBinding` | [node_bindings.cc:621](../../../electron/shell/common/node_bindings.cc#L621) | 无 Environment 时的绑定查表入口（沙箱 preload 用它） |
| `GetBinding` | [preload_utils.cc:64](../../../electron/shell/renderer/preload_utils.cc#L64) | 沙箱 preload 的 `_linkedBinding` 实现，查不到抛 `No such binding` |
| `CreateProcessObject` | [preload_environment.cc:209](../../../electron/shell/renderer/preload_environment.cc#L209) | 沙箱渲染手工造 preload 可见的 `process` 对象 |
| `type` | [electron_sandboxed_renderer_client.cc:58](../../../electron/shell/renderer/electron_sandboxed_renderer_client.cc#L58) | 沙箱渲染 `process.type='renderer'` 在这里硬写（非 Node 属性） |
| `run_as_node` | [fuses.json5:5](../../../electron/build/fuses/fuses.json5#L5) | run-as-node fuse 的出厂默认值 `1` |
| `Is{name}Enabled` | [build.py:74](../../../electron/build/fuses/build.py#L74) | fuse getter 的生成模板：读 `kFuseWire` 某一位 / DCHECK 下允许 `--set-fuse-*` 覆盖 |
| `kRunAsNode` | [electron_constants.h:41](../../../electron/shell/common/electron_constants.h#L41) | `"ELECTRON_RUN_AS_NODE"` 常量（入口分流的环境变量名） |
| `InitElectronLogging` | [logging.cc:142](../../../electron/shell/common/logging.cc#L142) | 日志初始化函数（`--enable-logging` 的消费在 `GetLoggingSettings`，[logging.cc:87](../../../electron/shell/common/logging.cc#L87)） |
| `applicationDidFinishLaunching` | [electron_application_delegate.mm:73](../../../electron/shell/browser/mac/electron_application_delegate.mm#L73) | macOS 上 `ready` 的真正驱动回调（`{}` 方法名） |
| `PreCreateMainMessageLoop` | [electron_browser_main_parts.h:121](../../../electron/shell/browser/electron_browser_main_parts.h#L121) | `BrowserMainParts` 侧该 hook 的声明 |
| `is_shutting_down` | [browser.h:337](../../../electron/shell/browser/browser.h#L337) | `JoinAppCode` 的退出条件之一（另一个是 `app_code_loaded_`） |
| `RunQuitClosure` | [browser.cc:58](../../../electron/shell/browser/browser.cc#L58) | 「ready 里 quit」要 post 一次任务的兜底 |
