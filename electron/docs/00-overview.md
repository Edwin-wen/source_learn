---
doc_id: FLOW-00
title: 全链路总览（进程模型 → 启动 → native↔JS 绑定 → 构建）
owner: lead
status: done
confidence: high
repo: /home/edwin/SourceCode/electron
version: main (0.0.0-development)
commit: ef0697109f
scope_in:
  - "把 8 份流程文档按一次 Electron 进程启动的真实时间线串起来（路由文档，不产生新结论）"
  - "目录地图、进程模型、三层绑定盒图、构建入口的一句话级索引"
scope_out:
  - "任何链路内部的论证（见各 FLOW 文档）"
entry_anchor: "content::ContentMain @ shell/app/electron_main_linux.cc:67"
exit_anchor:  "electron_bundle @ BUILD.gn:262"
handoff: []
open_questions:
  - "本文为路由文档，不声明 handoff；完整 anchor 表见 plan/plan.md 第三节。"
  - "官方 docs/development/source-code-directory-structure.md 有两处已过时，见第 3.1 节，已保守标注。"
---

# Electron 全链路总览（00-overview）

> 本文**不产生新结论**，只做路由：把 8 份流程文档按「一个 Electron 进程从 `main()` 到窗口出像素」
> 的真实时间线串起来，每个节点标注「详见 FLOW-XX」。要看论证，请跳到对应文档。
> 源码根 `/home/edwin/SourceCode/electron`，分支 `main`，commit `ef0697109f`，
> Chromium `161.0.8214.0`，Node `v26.15.0`（`DEPS`）。

**锚点写法**：`[文件名:行号](../../../electron/相对路径#L行号)`，VSCode 内 Ctrl+点击可直接跳转。
本仓库路径前缀是 `../../../electron/`（从 `source_learn/electron/docs/` 起算）。

---

## 1. 一句话总览

Electron = **Chromium 的 `content` 层** + **Node.js 运行时**，用一个 `ContentMainDelegate`
子类把两者缝进同一套进程模型，再把 C++ 侧的能力用**链接绑定（`_linkedBinding`）**暴露成 JS API。

一次「跑起来」可以切成**三段互不重叠的流水线**：

- **进程启动**（C++ 主导）：`main()` → `content::ContentMain` → `ElectronMainDelegate` 的各个 hook
  → `ElectronBrowserMainParts` 逐阶段初始化 → 在 `PostEarlyInitialization` 里创建 Node 环境
  → 执行 `browser_init` JS bundle → 该 bundle 加载用户 `main` 脚本 → C++ 继续跑消息循环
  （详见 [FLOW-01](./01-boot-sequence.md)）。
- **能力注入**（C++ ↔ JS 边界）：C++ 用 `NODE_LINKED_BINDING_CONTEXT_AWARE(name, Initialize)`
  注册模块，`node_bindings.cc` 用 5 张 `V(...)` 表按进程类型决定注册哪些；
  JS 侧用 `process._linkedBinding('electron_browser_app')` 取回对象，再由
  `lib/*/api/module-list.ts` 包装成 `require('electron')` 的导出
  （详见 [FLOW-02](./02-native-js-bridge.md)）。
- **业务流程**（上层）：窗口（[FLOW-04](./04-window-ui.md)）、Session/网络
  （[FLOW-03](./03-main-api-app-session.md)）、webContents 与导航
  （[FLOW-05](./05-webcontents-navigation.md)）、跨进程 IPC 与 utility 进程
  （[FLOW-06](./06-process-model-ipc.md)）、渲染进程与 preload/contextBridge
  （[FLOW-07](./07-renderer-preload.md)）。

三段之间的接缝只有两个**数据结构**：

| 接缝 | 数据 | 上游产出 | 下游消费 |
| --- | --- | --- | --- |
| 启动 ↔ 绑定 | `<process_type>_init` 字符串 + `js2c` bundle id | [node_bindings.cc:1022](../../../electron/shell/common/node_bindings.cc#L1022) 拼出 `internal/electron/js2c/<type>_init` | [CompileAndCall](../../../electron/shell/common/node_util.cc#L53) |
| 主进程 ↔ 渲染进程 | `ElectronApiIPC` Mojo interface | [api.mojom:108](../../../electron/shell/common/api/api.mojom#L108) | [ipc-dispatch.ts:7](../../../electron/lib/browser/ipc-dispatch.ts#L7) |

---

## 2. 全链路时序图

```mermaid
flowchart TD
  subgraph BOOT["进程启动（FLOW-01）"]
    B1["main()<br/>electron_main_linux.cc:49"] --> B2{"ELECTRON_RUN_AS_NODE<br/>且 runAsNode fuse 开启？"}
    B2 -- 是 --> B3["NodeMain()<br/>纯 Node 模式，无 Chromium"]
    B2 -- 否 --> B4["ElectronMainDelegate + ContentMain<br/>electron_main_linux.cc:67"]
    B4 --> B5["ContentMainDelegate hooks<br/>BasicStartupComplete / PreSandboxStartup"]
    B5 --> B6["ElectronBrowserClient::CreateBrowserMainParts<br/>electron_browser_client.cc:1135"]
    B6 --> B7["ElectronBrowserMainParts<br/>PreEarlyInitialization / PostEarlyInitialization"]
    B7 --> B8["创建 JS 环境 + Node Environment<br/>JavascriptEnvironment + CreateEnvironment"]
    B8 --> B9["LoadAppPackage()<br/>app_package.cc:87 → 塞进 global 私有属性 appPackage"]
    B9 --> B10["node_bindings_->LoadEnvironment()<br/>执行 browser_init bundle"]
  end

  subgraph BIND["能力注入（FLOW-02）"]
    R1["NODE_LINKED_BINDING_CONTEXT_AWARE<br/>每个 electron_api_*.cc 末尾一行"] --> R2["node_bindings.cc 的 5 张 V(...) 表<br/>37+9+5+4+1 条"]
    R3["lib/*/init.ts<br/>process._linkedBinding(name)"] --> R4["lib/*/api/module-list.ts<br/>名字 → loader"]
    R2 --> R3
    R4 --> R5["require('electron') / electron/main<br/>对外 API 面"]
    B10 --> R3
  end

  subgraph APP["用户 app 与业务（FLOW-03/04/05/06/07）"]
    A1["browser_init bundle<br/>lib/browser/init.ts:63 取 appPackage"] --> A2["Module._load(appPackage.main)<br/>lib/browser/init.ts:120"]
    A2 --> A3["用户脚本：app.whenReady()"]
    A3 --> A4["app.on('ready')<br/>electron_api_app.cc:640"]
    A4 --> A5["new BrowserWindow()<br/>NativeWindow::Create"]
    A5 --> A6["WebContents 创建 + 导航<br/>content::WebContents::Create"]
    A6 --> A7["渲染进程：ElectronRendererClient<br/>或 ElectronSandboxedRendererClient"]
    A7 --> A8["preload 脚本<br/>RunPreloadScripts"]
    A8 --> A9["contextBridge 暴露 API<br/>到 main world"]
    A4 -.-> A10["utilityProcess.fork()<br/>→ NodeService"]
    A1 -.-> A11["renderer_init / worker_init /<br/>isolated_bundle / webview_bundle"]
  end

  subgraph BUILD["构建期（FLOW-08）"]
    C1["lib/<target>/init.ts"] --> C2["build/bundle/bundle.mjs（rolldown）"]
    C2 --> C3["electron_bundle GN 模板<br/>BUILD.gn:262"]
    C3 --> C4["electron_js2c<br/>BUILD.gn:304"]
    C4 --> C5["嵌入二进制的 js2c bundle"]
    C5 -.-> B10
    C6["patches/{chromium,node,v8,...}<br/>13 个目录 / 200 个 .patch"] -.-> C7["e sync → 上游源码"]
  end

  B10 -.-> A1
  C5 -.-> R3
```

---

## 3. 按时间线分解

### 3.0 阶段一览

| # | 阶段 | 主导 | 关键落点 | 详见 |
| --- | --- | --- | --- | --- |
| 1 | 进程入口分流 | C++ | [electron_main_linux.cc:49](../../../electron/shell/app/electron_main_linux.cc#L49) | FLOW-01 |
| 2 | Chromium 启动钩子 | C++ | [electron_main_delegate.cc:217](../../../electron/shell/app/electron_main_delegate.cc#L217) | FLOW-01 |
| 3 | BrowserMainParts 生命周期 | C++ | [electron_browser_main_parts.h:77](../../../electron/shell/browser/electron_browser_main_parts.h#L77) | FLOW-01 |
| 4 | Node 环境 + JS 环境 | C++↔Node | [electron_browser_main_parts.cc:283](../../../electron/shell/browser/electron_browser_main_parts.cc#L283) | FLOW-01 |
| 5 | 绑定表注册 | C++ | [node_bindings.cc:66](../../../electron/shell/common/node_bindings.cc#L66) | FLOW-02 |
| 6 | init bundle 执行 | JS | [node_bindings.cc:1001](../../../electron/shell/common/node_bindings.cc#L1001) | FLOW-01 / 02 |
| 7 | app 包定位 + 入口脚本 | C++→JS | [app_package.cc:87](../../../electron/shell/browser/app_package.cc#L87) | FLOW-01 |
| 8 | `ready` 发射 → 用户建窗 | C++→JS | [electron_api_app.cc:640](../../../electron/shell/browser/api/electron_api_app.cc#L640) | FLOW-03 / 04 |
| 9 | 窗口与 UI | C++ | [native_window.h:73](../../../electron/shell/browser/native_window.h#L73) | FLOW-04 |
| 10 | 页面内容与导航 | C++ | [electron_api_web_contents.h:129](../../../electron/shell/browser/api/electron_api_web_contents.h#L129) | FLOW-05 |
| 11 | 跨进程消息 | Mojo | [api.mojom:108](../../../electron/shell/common/api/api.mojom#L108) | FLOW-06 |
| 12 | 渲染进程 + preload | C++→JS | [preload_environment.h:48](../../../electron/shell/renderer/preload_environment.h#L48) | FLOW-07 |

### 3.1 目录地图（附「官方文档已过时」标注）

| 目录 | 内容 | 规模 | 归属 |
| --- | --- | ---: | --- |
| `shell/app/` | 三个平台的 `main()`、`ElectronMainDelegate`、`NodeMain`、崩溃上报客户端 | 27 文件 / 3,409 行 | FLOW-01 |
| `shell/browser/` | 主进程全部实现；根目录 125 个散文件（`ElectronBrowserClient` 2,465 行、`ElectronBrowserContext` 1,302 行） | 627 文件 / 127,047 行 | FLOW-03~06 |
| ├ `shell/browser/api/` | 主进程 API 的 C++ 实现，单文件最大 `electron_api_web_contents.cc` 7,119 行 | 130 文件 / 42,590 行 | FLOW-03/04/05 |
| ├ `shell/browser/ui/` | 窗口壳、菜单、Tray、对话框、DevTools 视图；六平台子目录 `cocoa/views/win/gtk/x/webui` | 152 文件 / 22,852 行 | FLOW-04 |
| ├ `shell/browser/extensions/` | 可选 extensions 支持（`ENABLE_ELECTRON_EXTENSIONS`） | 47 文件 / 5,270 行 | 第二批 |
| ├ `shell/browser/net/` | `ElectronURLLoaderFactory` 与自定义协议、代理 | 34 文件 / 6,812 行 | FLOW-03 |
| └ `shell/browser/osr/` | 离屏渲染 | 15 文件 / 2,563 行 | 第二批 |
| `shell/common/` | Node 绑定、`gin_helper`(59 文件)、`gin_converters`(46 文件)、ASAR、IPC mojom | 235 文件 / 26,941 行 | FLOW-02 |
| `shell/renderer/` | `ElectronRendererClient`、沙箱渲染客户端、preload 环境、`<webview>` | 59 文件 / 10,139 行 | FLOW-07 |
| `shell/utility/` + `shell/services/node/` | utility 进程与 Node service（Mojo `node_service.mojom`） | 14 文件 / 2,635 行 | FLOW-06 |
| `lib/` | 全部 JS/TS：`browser` 52 / `common` 12 / `renderer` 18 / `utility` 6 / `node` 2 / `webview` 2 / `worker` 1 / `isolated_renderer` 1 | 94 文件 / 10,252 行 | FLOW-02/07 |
| `spec/` | vitest 测试；93 个 `*.spec.ts`，Electron pool 批量跑 | 992 文件 / 100,128 行 | FLOW-08 |
| `docs/api/` | 81 个 API 文档，**是 `electron.d.ts` 的唯一来源**（见 3.6） | 306 个 `.md` 全库 | FLOW-08 |
| `patches/` | 13 个 patch 目录、**200 个 `.patch`**：chromium 142、node 44、v8 3、nan 3、boringssl 2、其余各 1；`angle`/`perfetto` 当前为空目录（仅 0 字节 `.patches` 占位） | 216 文件 | FLOW-08 |
| `build/` | GN 构建配置、`bundle/`（rolldown 打包）、`args/*.gn`、`fuses/` | 142 文件 | FLOW-08 |
| `buildflags/` | `buildflags.gni` 与对应 `BUILD.gn`：哪些特性可条件编译 | 2 文件 | FLOW-08 |
| `chromium_src/` | 只有 `BUILD.gn` + LICENSE：**不是**「拷了 Chromium 源码」，而是用 `//chrome/...` 上游 `.cc` 拼出 `static_library("chrome")` | 2 文件 | FLOW-08 |
| `npm/` | `install.js`/`cli.js`：npm 安装二进制 | 4 文件 | 第二批 |
| `typings/` | `internal-ambient.d.ts`、`internal-electron.d.ts` | 2 文件 | FLOW-02 |

> **两处官方文档已过时**（实测证伪，保守记录）：
> ① `docs/development/source-code-directory-structure.md` 列了 `lib/preload_realm/` 与
> `lib/sandboxed_renderer/`（[第 62 行](../../../electron/docs/development/source-code-directory-structure.md#L62)、
> [第 68 行](../../../electron/docs/development/source-code-directory-structure.md#L68)），
> 但本树 `lib/` 下**两个目录都不存在**；preload 相关逻辑在
> `shell/renderer/preload_environment.*` 与 `lib/isolated_renderer/init.ts`。
> ② 官方文档把 `chromium_src/` 描述成「拷来的 Chromium 源码」，本树实际只有 `BUILD.gn`。
> 处置：以本树代码为准，任务书里的旧描述留痕在本节。

### 3.2 进程模型

Electron 没有自造的进程模型，直接复用 `content` 的四类进程，只靠命令行 `--type` 区分：

| 进程 | `--type` 取值 | 绑定的 C++ delegate / client | 绑定表 |
| --- | --- | --- | --- |
| 浏览器（主进程） | 空（`IsBrowserProcess()`） | `ElectronBrowserClient` + `ElectronBrowserMainParts` | `ELECTRON_BROWSER_BINDINGS`(37) + `ELECTRON_COMMON_BINDINGS`(9) |
| 渲染进程 | `renderer` | `ElectronRendererClient` / `ElectronSandboxedRendererClient` | `ELECTRON_RENDERER_BINDINGS`(5) + common |
| GPU | `gpu-process` | `ElectronGpuClient`；**不加载 V8**（`ShouldLoadV8Snapshot` 显式返回 false） | — |
| utility | `utility` | `ElectronContentUtilityClient` | `ELECTRON_UTILITY_BINDINGS`(4) + common |
| Node service | `utility` + `--utility-sub-type=node.mojom.NodeService` | `shell/services/node/node_service.cc` | 同上 |

判断入口在 [process_util.cc:18](../../../electron/shell/common/process_util.cc#L18)
（`GetProcessType()` 读 `switches::kProcessType`），
delegate 侧的分派在 [electron_main_delegate.cc:457](../../../electron/shell/app/electron_main_delegate.cc#L457)
（`CreateContentRendererClient` 按沙箱开关二选一）。

**沙箱是渲染进程的二分之一个分支**，不是独立进程类型：
[electron_main_delegate.cc:460](../../../electron/shell/app/electron_main_delegate.cc#L460) 用
`IsSandboxEnabled(command_line)` 决定 `ElectronSandboxedRendererClient` 还是
`ElectronRendererClient`，两者都继承 [RendererClientBase](../../../electron/shell/renderer/renderer_client_base.h#L42)。

### 3.3 native ↔ JS 三层绑定

这是整个仓库最容易被读错的地方，必须分清**三层**，每层都有自己的清单：

```
第 1 层（C++ 定义）   每个 shell/**/electron_api_*.cc 末尾一行宏
                      NODE_LINKED_BINDING_CONTEXT_AWARE(electron_browser_app, Initialize)
                      全库 54 处定义
        ↓
第 2 层（C++ 注册）   shell/common/node_bindings.cc 的 5 张 V(...) 表
                      ELECTRON_BROWSER_BINDINGS 37 / COMMON 9 / RENDERER 5 / UTILITY 4 / TESTING 1
                      = 字面量 56 条（唯一名 53）；展开嵌套宏 PROMPT_API 后 57 条（唯一名 54）
        ↓
第 3 层（JS 包装）    lib/<process>/init.ts 里 process._linkedBinding('名字')
                      再由 lib/<process>/api/module-list.ts 映射成对外名字
                      browser 40 条 / renderer 6 条 / common 2 条 / utility 4 条
```

三层的关系是**名字字符串**：C++ 宏的第一个参数 == `V(...)` 里的名字 ==
`_linkedBinding()` 的参数，三者必须逐字一致，编译期不检查，只在运行时报
`No such binding`。

实测交叉核对（总控执行，口径必须写明，否则会得出假的「不闭合」结论）：

| 口径 | 声明 | 唯一名 | 与「定义 54 处」是否闭合 |
| --- | ---: | ---: | --- |
| 字面量（不展开嵌套宏） | 56 | 53 | 差 1 条 → 会误判「有 1 个未登记」 |
| **展开 `ELECTRON_UTILITY_PROMPT_API_BINDINGS` 后** | **57** | **54** | **完全闭合：声明 54 = 定义 54** |

- 结论：**声明与定义完全闭合，0 个漏登记**。唯一需要展开的嵌套宏是
  `ELECTRON_UTILITY_PROMPT_API_BINDINGS`（受 `BUILDFLAG(ENABLE_PROMPT_API)` 条件，
  展开出 `electron_utility_local_ai_handler`）。
- `lib/` 下 `_linkedBinding(` 共 **74 次出现、53 个唯一名字**（单行正则口径只有 49，
  因为漏掉 3 处跨行调用与 1 处 `process\n  ._linkedBinding`，即 `init.ts:63`）。
  被取用最多的是 **并列两个**：`electron_common_v8_util` 与 `electron_renderer_web_frame`，各 6 次。

**JS bundle 侧**是另一条平行链路，不要和绑定表混淆：
7 个 bundle id 定义在 [js2c_bundle_ids.h:24](../../../electron/shell/common/js2c_bundle_ids.h#L24) 起，
运行时由 [node_bindings.cc:1001](../../../electron/shell/common/node_bindings.cc#L1001) 用
`"internal/electron/js2c/" + ProcessType() + "_init"` 拼出 id 交给
`CompileAndCall`。映射关系见 [build/bundle/targets.mjs:23](../../../electron/build/bundle/targets.mjs#L23)。

### 3.4 一次启动的真实顺序（关键 6 个点）

| 顺序 | 代码 | 发生了什么 |
| ---: | --- | --- |
| 1 | [electron_main_linux.cc:59](../../../electron/shell/app/electron_main_linux.cc#L59) | `runAsNode` fuse 开启且 `ELECTRON_RUN_AS_NODE` 置位 → 走 `NodeMain()`，**完全不启动 Chromium** |
| 2 | [electron_main_linux.cc:67](../../../electron/shell/app/electron_main_linux.cc#L67) | 否则构造 `ElectronMainDelegate` 交给 `content::ContentMain` |
| 3 | [electron_main_delegate.cc:217](../../../electron/shell/app/electron_main_delegate.cc#L217) | `BasicStartupComplete`：注册 path provider、读 `ELECTRON_ENABLE_STACK_DUMPING`/`ELECTRON_DISABLE_SANDBOX`、Linux root 检查、起 tracing sampler（**注意：`--js-flags` 不在此处，在 `javascript_environment.cc:298`；fuses 也没有「初始化」动作，只是运行时读位）** |
| 4 | [electron_main_delegate.cc:446](../../../electron/shell/app/electron_main_delegate.cc#L446) | `CreateContentBrowserClient` 产出 `ElectronBrowserClient`；它再产出 `ElectronBrowserMainParts`（[electron_browser_client.cc:1135](../../../electron/shell/browser/electron_browser_client.cc#L1135)） |
| 5 | [electron_browser_main_parts.cc:283](../../../electron/shell/browser/electron_browser_main_parts.cc#L283) | `PostEarlyInitialization`：建 `JavascriptEnvironment` → `CreateEnvironment` → 绑 process 对象 → `LoadAppPackage()` 把 `{path, main, esm, v8Flags}` 塞进 global 的私有槽 `appPackage` |
| 6 | [electron_browser_main_parts.cc:371](../../../electron/shell/browser/electron_browser_main_parts.cc#L371) | `LoadEnvironment()` 执行 `browser_init` bundle；bundle 里 [init.ts:63](../../../electron/lib/browser/init.ts#L63) 取回 `appPackage`，[init.ts:120](../../../electron/lib/browser/init.ts#L120) 用 `Module._load` 加载用户脚本，然后 `JoinAppCode()` 等用户同步代码跑完 |

**关键设计点**：用户 `main` 脚本是在 `PreMainMessageLoopRun` **之前**
（更准确说在 `PostEarlyInitialization` 里）同步跑完的，所以 `app.whenReady()` 之类的
Promise 才来得及注册；`ready` 事件由 C++ 侧
[App::OnFinishLaunching](../../../electron/shell/browser/api/electron_api_app.cc#L640)
在 `Browser::DidFinishLaunching` 之后发射。

### 3.5 构建入口（一句话级，细节见 FLOW-08）

- `BUILD.gn`（2,495 行）只有 7 个 `electron_bundle(...)` + `electron_js2c` + `electron_lib`(416 行) 等少数目标，
  [electron_lib:635](../../../electron/BUILD.gn#L635) 是全部 C++ 的唯一 `source_set`。
- JS 侧：`lib/<target>/init.ts` → rolldown（[bundle.mjs:14](../../../electron/build/bundle/bundle.mjs#L14)）
  → [electron_bundle 模板:262](../../../electron/BUILD.gn#L262) → [electron_js2c:304](../../../electron/BUILD.gn#L304) 转成 C++ 字符串。
- 上游改动：`patches/config.json`（[第 2 行](../../../electron/patches/config.json#L2)）把 13 个
  patch 目录映射到 13 个 repo，`src/electron/patches/chromium` → `src`（即 Chromium 根）。
- **`docs/api/*.md` 是源码**：81 个 API 文档经 `script/create-api-json.mjs` 解析成
  `electron-api.json`，再生成 `electron.d.ts`。改 API 文档等于改类型定义，这是 Electron 特有的
  「文档即代码」，读 `docs/` 时不要当成纯说明。

### 3.6 三条「为什么这样设计」的横向对比

| 决策 | 做法 | 代价 | 收益 |
| --- | --- | --- | --- |
| 绑定用「字符串名字」而不是接口 IDL | 宏名 == `_linkedBinding()` 参数，三处手写 | 拼错只在运行时报错，无编译期检查 | 加一个 API 只需在 3 处各加一行，不用改构建系统 |
| JS 预先打成 7 个 bundle 嵌进二进制 | js2c + V8 code cache | 改 `lib/` 必须重新构建二进制，`npm start` 不能热更 | 启动时零文件 IO、可校验 code cache 命中（`spec/api-js2c-code-cache.spec.ts`） |
| 上游改动全部走 patch | 13 个 patch 目录，`e sync` 应用 | Chromium 滚动时要处理 patch 冲突 | 上游代码树保持干净，能精确 diff 出 Electron 改了什么 |

---

## 4. 排查手段

按「现象」索引到「该看哪个文件」：

| 现象 | 先看 | 说明 |
| --- | --- | --- |
| `persist:FOO` 与 `persist:foo` 行为诡异 | [electron_browser_context.cc:258](../../../electron/shell/browser/electron_browser_context.cc#L258) | **实测边界**：`PartitionKey`（[cc:333](../../../electron/shell/browser/electron_browser_context.cc#L333)）用原始字符串做键（大小写敏感 → 两个独立 context，cookie/storage 互不可见），但磁盘目录名经 `ToLowerASCII` + `EscapePath` 折叠（→ 写同一份 `Preferences`，互相覆盖）。现有 spec 未覆盖此情况。详见 [03-main-api-app-session.md](./03-main-api-app-session.md) §4.2 |
| 启动直接退出，无任何窗口 | [electron_main_linux.cc:59](../../../electron/shell/app/electron_main_linux.cc#L59) | 可能误设了 `ELECTRON_RUN_AS_NODE`，走了纯 Node 分支 |
| `Unable to find a valid app` | [init.ts:67](../../../electron/lib/browser/init.ts#L67) | `LoadAppPackage()` 没找到 `package.json`；回头查 [app_package.cc:87](../../../electron/shell/browser/app_package.cc#L87) |
| `No such binding` / `Cannot read property of undefined` | [node_bindings.cc:66](../../../electron/shell/common/node_bindings.cc#L66) | 该进程类型的 `V(...)` 表里没登记，或宏第一个参数与 `_linkedBinding()` 拼写不一致 |
| JS 改了不生效 | [targets.mjs:23](../../../electron/build/bundle/targets.mjs#L23) + [BUILD.gn:304](../../../electron/BUILD.gn#L304) | `lib/` 是被打进二进制的，必须重建；`npm start` 只是跑已有二进制 |
| `require('vm')` 警告 | [init.ts:12](../../../electron/lib/renderer/init.ts#L12) | 渲染进程替换了 `Module._load`，`vm` 与 Blink 的 V8 context 冲突 |
| preload 里 `process` 是 `undefined` | [init.ts:35](../../../electron/lib/renderer/init.ts#L35) | 靠改写 `Module.wrapper` 强制走 JS 包装路径来注入 `process`/`global`/`Buffer` |
| 主进程崩溃但看不到堆栈 | [electron_main_delegate.cc:287](../../../electron/shell/app/electron_main_delegate.cc#L287) | `PreSandboxStartup` 里的 crashpad 初始化 + `ELECTRON_ENABLE_STACK_DUMPING` |
| 想确认某个 API 是否是 Electron 加的 | [patches/config.json:2](../../../electron/patches/config.json#L2) | `grep -l "文件名" patches/chromium/*.patch` 找对应 patch |

**只读排查命令**（禁用 `npx`，见仓库 `CLAUDE.md`）：

```bash
cd /home/edwin/SourceCode/electron

# 某个绑定在哪些进程可用
grep -n "electron_browser_web_contents" shell/common/node_bindings.cc

# 某个 JS 名字对应哪个 C++ 文件
grep -rn "electron_browser_session" shell/browser/api/ | head

# 某文件被哪个 patch 改过
grep -l "$(basename some_file.cc)" patches/chromium/*.patch

# 锚点/结构自检（本项目的校验脚本）
python3 /home/edwin/SourceCode/source_learn/electron/plan/verify_anchors.py
```

---

## 5. 与其他流程的衔接

| 本文提到 | 深入阅读 |
| --- | --- |
| 入口三分支、delegate hooks、`BrowserMainParts` 全生命周期、app 包加载 | [FLOW-01 启动时序](./01-boot-sequence.md) |
| 54 处宏定义 / 5 张注册表 / `gin_helper` / 7 个 js2c bundle | [FLOW-02 native↔JS 绑定](./02-native-js-bridge.md) |
| `app`、`session`、`ElectronBrowserContext`、网络与权限 | [FLOW-03 主进程 API（app/session）](./03-main-api-app-session.md) |
| `NativeWindow` 家族、菜单/Tray/对话框/DevTools、六平台 `ui/` | [FLOW-04 窗口与 UI](./04-window-ui.md) |
| `electron_api_web_contents.cc`(7,119 行)、导航、`<webview>` | [FLOW-05 webContents 与导航](./05-webcontents-navigation.md) |
| `ElectronApiIPC` 五个 method、IPC 分发、`utilityProcess`/`NodeService` | [FLOW-06 进程模型与 IPC](./06-process-model-ipc.md) |
| 沙箱 vs 非沙箱渲染、preload、`contextBridge`、`isolated_bundle` | [FLOW-07 渲染进程与 preload](./07-renderer-preload.md) |
| GN 目标图、rolldown 打包、13 个 patch 目录、`docs` → `d.ts` 代码生成、vitest | [FLOW-08 构建与 patches](./08-build-patches.md) |
| 全部 anchor_id 与切分依据 | [plan.md](../plan/plan.md) |

---

## 6. 阅读本文后应当能回答的问题

1. `ELECTRON_RUN_AS_NODE=1` 时 Electron 还会创建 Chromium 进程吗？为什么？（3.4 第 1 点）
2. `app.on('ready')` 是哪个 C++ 函数发射的？它和用户 `main` 脚本的执行先后关系是什么？（3.4 第 6 点）
3. 新增一个主进程 API 需要改哪三处？漏掉哪一处会只在运行时报错？（3.3）
4. 为什么改了 `lib/browser/init.ts` 后 `npm start` 看不到效果？（3.5 / 第 4 节）
5. `lib/preload_realm/` 在本仓库存在吗？preload 相关代码实际在哪？（3.1 过时标注）
6. `chromium_src/` 里装的是 Chromium 源码吗？（3.1 过时标注）

---

## 7. 锚点表

| 符号 | 文件:行号 | 作用 |
| --- | --- | --- |
| `main` | [electron_main_linux.cc:49](../../../electron/shell/app/electron_main_linux.cc#L49) | Linux 进程入口 |
| `IsRunAsNodeEnabled` 分支 | [electron_main_linux.cc:59](../../../electron/shell/app/electron_main_linux.cc#L59) | 纯 Node 模式分流点 |
| `content::ContentMain` 调用 | [electron_main_linux.cc:67](../../../electron/shell/app/electron_main_linux.cc#L67) | 进入 Chromium 启动流程 |
| `ElectronMainDelegate::BasicStartupComplete` | [electron_main_delegate.cc:217](../../../electron/shell/app/electron_main_delegate.cc#L217) | 最早的启动钩子 |
| `ElectronMainDelegate::PreSandboxStartup` | [electron_main_delegate.cc:287](../../../electron/shell/app/electron_main_delegate.cc#L287) | 沙箱前置初始化、crashpad |
| `ElectronMainDelegate::CreateContentBrowserClient` | [electron_main_delegate.cc:446](../../../electron/shell/app/electron_main_delegate.cc#L446) | 产出主进程 client |
| `ElectronMainDelegate::CreateContentRendererClient` | [electron_main_delegate.cc:457](../../../electron/shell/app/electron_main_delegate.cc#L457) | 沙箱/非沙箱渲染 client 二选一 |
| `ElectronMainDelegate::CreateContentUtilityClient` | [electron_main_delegate.cc:470](../../../electron/shell/app/electron_main_delegate.cc#L470) | 产出 utility client |
| `ElectronBrowserClient::CreateBrowserMainParts` | [electron_browser_client.cc:1135](../../../electron/shell/browser/electron_browser_client.cc#L1135) | 主进程生命周期对象工厂 |
| `ElectronBrowserMainParts` | [electron_browser_main_parts.h:77](../../../electron/shell/browser/electron_browser_main_parts.h#L77) | 主进程生命周期类 |
| `PostEarlyInitialization` | [electron_browser_main_parts.cc:283](../../../electron/shell/browser/electron_browser_main_parts.cc#L283) | 建 JS/Node 环境、加载 app 包 |
| `NodeBindings::LoadEnvironment` | [electron_browser_main_parts.cc:371](../../../electron/shell/browser/electron_browser_main_parts.cc#L371) | 执行 `browser_init` bundle |
| `PreMainMessageLoopRun` | [electron_browser_main_parts.cc:578](../../../electron/shell/browser/electron_browser_main_parts.cc#L578) | 消息循环前最后一站 |
| `App::OnFinishLaunching` | [electron_api_app.cc:640](../../../electron/shell/browser/api/electron_api_app.cc#L640) | 发射 `ready` |
| `NodeBindings::LoadEnvironment` | [node_bindings.cc:1001](../../../electron/shell/common/node_bindings.cc#L1001) | 拼 `<type>_init` id 并执行 |
| `<type>_init` id 拼接 | [node_bindings.cc:1022](../../../electron/shell/common/node_bindings.cc#L1022) | `ProcessType()` → bundle id |
| `NodeBindings::ProcessType` | [node_bindings.cc:1050](../../../electron/shell/common/node_bindings.cc#L1050) | 四种环境的字符串映射 |
| `ELECTRON_BROWSER_BINDINGS(V)` | [node_bindings.cc:66](../../../electron/shell/common/node_bindings.cc#L66) | 主进程绑定表（37 条） |
| `ELECTRON_COMMON_BINDINGS(V)` | [node_bindings.cc:105](../../../electron/shell/common/node_bindings.cc#L105) | 跨进程公共绑定表（9 条） |
| `ELECTRON_RENDERER_BINDINGS(V)` | [node_bindings.cc:116](../../../electron/shell/common/node_bindings.cc#L116) | 渲染进程绑定表（5 条） |
| `NodeBindings::RegisterBuiltinBindings` | [node_bindings.cc:602](../../../electron/shell/common/node_bindings.cc#L602) | 把绑定表真正注册到 Node |
| `CompileAndCall` | [node_util.cc:53](../../../electron/shell/common/node_util.cc#L53) | 编译并调用 js2c bundle |
| `kWebViewBundleId` | [js2c_bundle_ids.h:24](../../../electron/shell/common/js2c_bundle_ids.h#L24) | 7 个 bundle id 起始处 |
| `targets` | [targets.mjs:23](../../../electron/build/bundle/targets.mjs#L23) | 7 个 bundle 的构建参数 |
| `browserModuleList` | [module-list.ts:4](../../../electron/lib/browser/api/module-list.ts#L4) | 主进程 40 个对外模块 |
| `rendererModuleList` | [module-list.ts:2](../../../electron/lib/renderer/api/module-list.ts#L2) | 渲染进程 6 个对外模块 |
| `appPackage` 读取 | [init.ts:63](../../../electron/lib/browser/init.ts#L63) | JS 侧取回 C++ 塞的 app 信息 |
| `Module._load` | [init.ts:120](../../../electron/lib/browser/init.ts#L120) | `Module._load(appPackage.main)` |
| `Module.wrapper` 改写 | [init.ts:35](../../../electron/lib/renderer/init.ts#L35) | 注入 `process`/`global`/`Buffer` |
| `LoadAppPackage` | [app_package.cc:87](../../../electron/shell/browser/app_package.cc#L87) | 定位 `package.json` 与 `main` |
| `AppPackage` 结构 | [app_package.h:19](../../../electron/shell/browser/app_package.h#L19) | `path`/`main`/`esm`/`v8_flags` |
| `NativeWindow::Create` | [native_window.h:73](../../../electron/shell/browser/native_window.h#L73) | 平台窗口工厂 |
| `NativeWindowViews` | [native_window_views.h:52](../../../electron/shell/browser/native_window_views.h#L52) | Windows/Linux 窗口实现 |
| `class WebContents final` | [electron_api_web_contents.h:129](../../../electron/shell/browser/api/electron_api_web_contents.h#L129) | 主进程 webContents 包装 |
| `content::WebContents::Create` | [electron_api_web_contents.cc:1862](../../../electron/shell/browser/api/electron_api_web_contents.cc#L1862) | 真正创建 content 对象；**普通 `new BrowserWindow()` 走这条**（共 4 条分支：1830/1833 guest、1853 OSR、1862 普通） |
| `ElectronBrowserContext` | [electron_browser_context.h:63](../../../electron/shell/browser/electron_browser_context.h#L63) | profile / session 的宿主 |
| `class Session` | [electron_api_session.h:60](../../../electron/shell/browser/api/electron_api_session.h#L60) | `session` 模块 |
| `interface ElectronApiIPC` | [api.mojom:108](../../../electron/shell/common/api/api.mojom#L108) | 渲染→主进程的 Mojo 接口 |
| `ipc_dispatch` 注入 | [ipc-dispatch.ts:7](../../../electron/lib/browser/ipc-dispatch.ts#L7) | 把 `ipcMain` 交给 C++ |
| `void Setup` | [electron_api_ipc_dispatch.cc:889](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L889) | C++ 侧接住那两个 JS 对象 |
| `class RendererClientBase` | [renderer_client_base.h:42](../../../electron/shell/renderer/renderer_client_base.h#L42) | 两个渲染 client 的共同基类 |
| `SetUpPreloadEnvironment` | [electron_sandboxed_renderer_client.cc:46](../../../electron/shell/renderer/electron_sandboxed_renderer_client.cc#L46) | 沙箱渲染进程 preload 环境 |
| `RunPreloadScripts` | [preload_environment.h:48](../../../electron/shell/renderer/preload_environment.h#L48) | 执行 preload 脚本 |
| `isolated_bundle` 调用 | [renderer_client_base.cc:762](../../../electron/shell/renderer/renderer_client_base.cc#L762) | contextIsolation 下的 isolated world 注入 |
| `NodeService::NodeService` | [node_service.cc:103](../../../electron/shell/services/node/node_service.cc#L103) | utility 进程里的 Node 服务 |
| `GetProcessType` | [process_util.cc:18](../../../electron/shell/common/process_util.cc#L18) | 读 `--type` 判定进程角色 |
| `electron_bundle("electron_browser_bundle")` | [BUILD.gn:262](../../../electron/BUILD.gn#L262) | JS bundle 的 GN 模板调用 |
| `action("electron_js2c")` | [BUILD.gn:304](../../../electron/BUILD.gn#L304) | bundle 转 C++ 字符串 |
| `source_set("electron_lib")` | [BUILD.gn:635](../../../electron/BUILD.gn#L635) | 全部 C++ 的唯一 source_set |
| `static_library("chrome")` | [chromium_src/BUILD.gn:14](../../../electron/chromium_src/BUILD.gn#L14) | 用上游 `//chrome/...` 拼出的库 |
| `patch_dir` 映射 | [config.json:2](../../../electron/patches/config.json#L2) | 13 个 patch 目录 → 13 个 repo |
| `parseDocs` | [create-api-json.mjs:8](../../../electron/script/create-api-json.mjs#L8) | `docs/api/*.md` → `electron-api.json` |
| `getAbsoluteElectronExec` | [vitest.config.ts:16](../../../electron/spec/vitest.config.ts#L16) | 测试用哪个二进制 |
