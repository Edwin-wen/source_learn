# Electron 源码探索计划（plan.md）

> 目标：把 `/home/edwin/SourceCode/electron`（Electron `main` 分支 / commit `ef0697109f` /
> Chromium `161.0.8214.0` / Node `v26.15.0`）用多 Agent 并行拆解成互相衔接的流程文档。
> 规则来源：[source_learn/prompt.md](../../prompt.md)；文档落地位置
> `source_learn/electron/{plan,docs}`。
>
> **本轮范围**：用户选定「整体架构总览」优先。
> 因此本计划先冻结全量切分方案，**本轮只交付 `docs/00-overview.md`**，
> 其余 8 份流程文档由后续批次按本计划执行。

---

## 一、结论先行：为什么是 8 个流程 Agent + 1 份总览

先给实测数据（总控已跑，非估计）：

| 指标 | 数值 | 怎么来的 |
| --- | ---: | --- |
| 仓库内非 `.git` 文件总数 | 3,178 | `find . -path ./.git -prune -o -type f -print \| wc -l` |
| 仓库体积（不含 `.git`） | 44 MB | `du -sh --exclude=.git .` |
| C++（`shell/` 下 `.cc/.h/.mm`） | 172,879 行 | `find shell -name '*.cc' -o ... \| xargs cat \| wc -l` |
| JS/TS（`lib/` 下） | 10,252 行 | 同上，94 个文件 |
| 测试（`spec/`） | 100,128 行 / 124 个 `.ts`（其中 93 个 `*.spec.ts`） | 同上 |
| 文档（`docs/` 306 个 `.md`，其中 `docs/api/` 81 个） | — | `find docs -name '*.md' \| wc -l` |

`shell/` 内部各区的真实权重（这是切分依据）：

| 区 | 文件 | 行数 | 占比 | 说明 |
| --- | ---: | ---: | ---: | --- |
| `shell/browser/api/` | 130 | 42,590 | 24.6% | 主进程 API 的 C++ 实现，单文件最大 `electron_api_web_contents.cc` 7,119 行 |
| `shell/browser/`（根目录散文件） | 125 | 29,745 | 17.2% | `ElectronBrowserClient`(2,465) / `ElectronBrowserContext`(1,302) / `native_window_views`(2,142) 等 |
| `shell/common/` | 235 | 26,941 | 15.6% | Node 绑定、gin_helper、ASAR、IPC 通道 |
| `shell/browser/ui/` | 152 | 22,852 | 13.2% | 窗口、菜单、DevTools、对话框、平台壳 |
| `shell/renderer/` | 59 | 10,139 | 5.9% | 渲染进程、preload、contextBridge |
| `shell/app/` | 27 | 3,409 | 2.0% | 进程入口、`ContentMainDelegate` |
| `shell/utility/` + `shell/services/` | 14 | 2,635 | 1.5% | utility 进程与 Node service |

**切分原则**（照搬 AOSP / Vue / deepseek-harness 三套已验证经验）：

1. **一个 Agent = 一条能独立画成时序图的链路**，不是「一个目录一个 Agent」。
   `shell/browser/api` 一个目录 4.2 万行，塞给一个 Agent 必然写浅。
2. **主进程 / 渲染进程必须在 Mojo IPC 边界切开**。`ElectronApiIPC` 是天然、唯一、
   不可绕过的缝（[api.mojom:108](../../../electron/shell/common/api/api.mojom#L108)）。
3. **native/JS 绑定层单独成篇**。`NODE_LINKED_BINDING_CONTEXT_AWARE` + `js2c` bundle
   是「C++ 对象如何变成 JS 对象」的唯一入口，任何 API 文档都要引用它，不单列会 8 处重复。
4. **构建与 patches 必须单列**。200 个 `.patch` 文件（chromium 142 / node 44 / v8 3 / nan 3 / boringssl 2 / 其余各 1） + GN 的
   `electron_bundle` 模板，不了解这些会把「Electron 特有的 C++」误判成上游代码。
5. **总览是路由文档，不产生新结论**（同 Vue `FLOW-00` 的做法）。

---

## 二、8 条主线与边界

| ID | Agent | 文档 | scope_in | scope_out |
| --- | --- | --- | --- | --- |
| FLOW-00 | `lead` | `00-overview.md` | 目录地图、进程模型、一次启动的时序、native↔JS 三层绑定盒图、构建入口 | 任何链路内部论证 |
| FLOW-01 | `electron-boot` | `01-boot-sequence.md` | `electron_main_linux/win/mac.cc` 三个入口、`ElectronMainDelegate` 各 hook、`ElectronBrowserClient::CreateBrowserMainParts`、`ElectronBrowserMainParts` 全生命周期、`lib/browser/init.ts` 加载 app 包、`app.on('ready')` 发射 | renderer 侧启动（FLOW-07）、构建（FLOW-09） |
| FLOW-02 | `electron-binding` | `02-native-js-bridge.md` | `NODE_LINKED_BINDING_CONTEXT_AWARE` 宏、`node_bindings.cc` 四张绑定表、`ProcessType()` → `<type>_init` bundle 的映射、`js2c_bundle_ids.h`、`CompileAndCall`、`gin_helper`（`Wrappable`/`EventEmitter`/`ObjectTemplateBuilder`）、`lib/*/api/module-list.ts` 的 `_linkedBinding` 解析 | 各 API 的业务语义（FLOW-03/04/05） |
| FLOW-03 | `electron-api` | `03-main-api-app-session.md` | `electron_api_app.cc`、`electron_api_session.cc`、`electron_browser_context.cc`、cookies/permissions/protocol/DNS、`session` 与 `partition` 模型 | 窗口（FLOW-04）、webContents 内容加载（FLOW-05） |
| FLOW-04 | `electron-window` | `04-window-ui.md` | `NativeWindow`/`NativeWindowViews`/`NativeWindowMac`、`electron_api_base_window.cc`、`electron_api_browser_window.cc`、`shell/browser/ui/*`（菜单、Tray、对话框、DevTools 视图）、`InspectableWebContents` | 页面内容本身（FLOW-05） |
| FLOW-05 | `electron-contents` | `05-webcontents-navigation.md` | `electron_api_web_contents.cc`(7,119 行)、`WebContentsView`、导航/`will-navigate`、`did-finish-load`、页面缩放、`<webview>` guest view、`electron_api_web_view_manager.cc` | 网络栈（FLOW-03 的 session 层）、渲染进程内部（FLOW-07） |
| FLOW-06 | `electron-ipc` | `06-process-model-ipc.md` | `api.mojom` 五个 interface、`electron_api_ipc_dispatch.cc`、`lib/browser/ipc-dispatch.ts`、`ipc-main`/`ipc-renderer`、`MessagePort`/`MessageChannelMain`、`utilityProcess` + `NodeService`、service worker | 绑定层机制（FLOW-02）、preload 执行（FLOW-07） |
| FLOW-07 | `electron-renderer` | `07-renderer-preload.md` | `ElectronRendererClient` vs `ElectronSandboxedRendererClient`、`RendererClientBase`、`preload_environment`、`contextBridge`、`isolated_renderer` bundle、`lib/renderer/*`、`lib/webview/*`、`<webview>` 元素注册 | 主进程侧（FLOW-03~06） |
| FLOW-08 | `electron-build` | `08-build-patches.md` | `BUILD.gn` 目标图（`electron_lib`/`electron_bundle`/`electron_js2c`）、`filenames*.gni`、`build/bundle/bundle.mjs`、`patches/config.json` 与 13 个 patch 目录、`script/*`、`docs/api/*.md` → `electron.d.ts` 的代码生成、`spec/vitest.config.ts` 测试运行 | 运行时代码语义 |

> **可选第二批**：`electron-osr`（离屏渲染 2,563 行）、`electron-extensions`（5,270 行）、
> `electron-net-stack`（`shell/browser/net` 6,812 行 + `ElectronURLLoaderFactory`）、
> `electron-mac`（app_shim / MAS）。第一批不排期，跑完由总控决定。

---

## 三、冻结的跨流程接口锚点（anchor_id）

> **任何 Agent 只能使用下列 anchor_id，不得自创。** 需求确实缺失时，
> 在该文档 `open_questions` 里写 `NEED-ANCHOR: <理由>`，由总控修订契约。

> **闭合规则**：一对一锚点（4 个）必须双向闭合；一对多锚点（10 个）是**广播**，
> 单向发出、不要求对端回执。这个分类是硬约束，`verify_structure.py` 的
> `BROADCAST_ANCHORS` 必须与本节逐条一致。

| anchor_id | 符号 | 位置 | 产出方 → 消费方 | 基数 |
| --- | --- | --- | --- | --- |
| H-PROC-ENTRY | `content::ContentMain` 调用点 | [electron_main_linux.cc:67](../../../electron/shell/app/electron_main_linux.cc#L67) | 01 → 全部 | 广播 |
| H-MAIN-PARTS | `ElectronBrowserMainParts` | [electron_browser_main_parts.h:77](../../../electron/shell/browser/electron_browser_main_parts.h#L77) | 01 → 03/04/05 | 广播 |
| H-APP-READY | `App::OnFinishLaunching` 发 `ready` | [electron_api_app.cc:640](../../../electron/shell/browser/api/electron_api_app.cc#L640) | 01 → 03/04 | 广播 |
| H-BINDING-TABLE | `ELECTRON_BROWSER_BINDINGS(V)` | [node_bindings.cc:66](../../../electron/shell/common/node_bindings.cc#L66) | 02 → 03/04/05/06/07 | 广播 |
| H-JS2C-BUNDLE | `js2c::kBrowserInitId` 等 7 个 bundle id | [js2c_bundle_ids.h:24](../../../electron/shell/common/js2c_bundle_ids.h#L24) | 02 → 07/08 | 广播 |
| H-MODULE-LIST | `browserModuleList` | [module-list.ts:4](../../../electron/lib/browser/api/module-list.ts#L4) | 02 → 03/04/05/06 | 广播 |
| H-BROWSER-CONTEXT | `ElectronBrowserContext` | [electron_browser_context.h:63](../../../electron/shell/browser/electron_browser_context.h#L63) | 03 → 05 | 一对一 |
| H-SESSION | `api::Session` | [electron_api_session.h:60](../../../electron/shell/browser/api/electron_api_session.h#L60) | 03 → 05/06 | 广播 |
| H-NATIVE-WINDOW | `NativeWindow::Create` | [native_window.h:73](../../../electron/shell/browser/native_window.h#L73) | 04 → 05 | 一对一 |
| H-WEB-CONTENTS | `api::WebContents` | [electron_api_web_contents.h:129](../../../electron/shell/browser/api/electron_api_web_contents.h#L129) | 05 → 04/06/07 | 广播 |
| H-IPC-MOJOM | `interface ElectronApiIPC` | [api.mojom:108](../../../electron/shell/common/api/api.mojom#L108) | 06 → 07 | 一对一 |
| H-PRELOAD | `preload_environment::RunPreloadScripts` | [preload_environment.h:48](../../../electron/shell/renderer/preload_environment.h#L48) | 07 → 06 | 一对一 |
| H-BUNDLE-BUILD | `electron_bundle` GN 模板 | [BUILD.gn:262](../../../electron/BUILD.gn#L262) | 08 → 02/07 | 广播 |
| H-PATCH-ALL | `patches/config.json` | [config.json:2](../../../electron/patches/config.json#L2) | 08 → 全部 | 广播 |

---

## 四、文档格式契约

每份 `docs/NN-*.md` 必须满足（机械校验，见 `plan/verify_structure.py`）：

1. **front-matter** 字段齐：`doc_id / title / owner / status / confidence / repo /
   version / commit / scope_in / scope_out / entry_anchor / exit_anchor / handoff /
   open_questions`。
2. **7 个固定二级标题**：
   `## 1. 一句话总览` / `## 2. 时序图` / `## 3. 分阶段详解` / `## 4. <主题对比>` /
   `## 5. 排查手段` / `## 6. 与其他流程的衔接` / `## 7. 锚点表`。
   第 2 节必须含 ```mermaid``` 图；第 7 节表头必须是 `| 符号 | 文件:行号 | 作用 |`。
3. **源码位置一律写 VSCode 可点击锚点**：
   `[文件名:行号](../../../electron/相对路径#L行号)`，
   行段写 `#L32-L45`。显示文字保持 `文件名:行号` 原样。
4. **禁用 `npx`**（仓库 `CLAUDE.md` 硬规则）；命令一律 `node script/xxx.js` 或
   `node_modules/.bin/<tool>` 直呼。

`00-overview.md` 是**路由文档**，豁免第 2 条 7 节模板（同 Vue `FLOW-00`），
但必须保留「第 1 节总览 + 第 2 节 mermaid」两条硬要求。

---

## 五、校验脚本

| 脚本 | 作用 |
| --- | --- |
| `plan/verify_anchors.py` | 逐条读 `文件:行号` 的第 N 行，检查是否含声明符号；输出 `plan/_audit.md` |
| `plan/verify_structure.py` | front-matter 字段 + 7 节结构 + handoff 双向闭合；输出 `plan/_structure.md` |

两者均零 LLM 成本，纯正则 + 文件读。锚点校验通过率要求 **100%**
（`window` 容错允许符号出现在声明行后 5 行内，用于多行声明）。

---

## 六、执行顺序

1. **批次 0（本轮）**：`lead` 冻结本契约 + 交付 `docs/00-overview.md`。✅
2. **批次 1（并行 4）**：FLOW-01、FLOW-02、FLOW-06、FLOW-08。
   —— 先啃「骨架 + 缝 + 构建」，这四条不依赖任何业务语义。
3. **批次 2（并行 4）**：FLOW-03、FLOW-04、FLOW-05、FLOW-07。
   —— 依赖批次 1 交付的 anchor，可安全引用。
4. **批次 3（总控）**：跑两个校验脚本，`_audit.md` 必须 0 失败；
   人工抽查 3 份文档的时序图与代码是否一致。
