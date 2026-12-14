# 提示词 FLOW-01 · electron-boot

你是 Electron 源码探索的 `electron-boot` agent。**只做只读分析，不改 `/home/edwin/SourceCode/electron` 里的任何文件。**

## 你的唯一任务

写 `/home/edwin/SourceCode/source_learn/electron/docs/01-boot-sequence.md`，讲清
「一个 Electron 应用从 `main()` 到 `app.on('ready')` 回调触发」的完整时序。

## 必读文件（按顺序）

1. `shell/app/electron_main_linux.cc`（`main` @ L49）、`electron_main_win.cc`、`electron_main_mac.cc` + `electron_library_main.mm`
2. `shell/app/node_main.cc`（`NodeMain` @ L141）—— `ELECTRON_RUN_AS_NODE` 分支的完整路径
3. `shell/app/electron_main_delegate.cc`（532 行）逐个 hook：
   `BasicStartupComplete` L217 / `PreSandboxStartup` L287 / `PostEarlyInitialization` L415 /
   `CreateContentBrowserClient` L446 / `CreateContentRendererClient` L457 /
   `CreateContentUtilityClient` L470 / `RunProcess` L475 / `ShouldLoadV8Snapshot` L492
4. `shell/browser/electron_browser_client.cc:1135` `CreateBrowserMainParts`
5. `shell/browser/electron_browser_main_parts.cc`（785 行）**全文**，重点
   `PreEarlyInitialization` L256 / `PostEarlyInitialization` L283 / `PreCreateThreads` L405 /
   `PreMainMessageLoopRun` L578 / `WillRunMainMessageLoop` L651 / `PostMainMessageLoopRun` L702
6. `shell/browser/app_package.cc:87` `LoadAppPackage` + `app_package.h:19`
7. `lib/browser/init.ts`（121 行）全文
8. `shell/browser/api/electron_api_app.cc:635` `OnWillFinishLaunching` / L640 `OnFinishLaunching`

## 必须回答的问题

- `ELECTRON_RUN_AS_NODE=1` 时 Chromium 到底有没有被初始化？依据是哪一行？
- 用户 `main` 脚本是在消息循环**之前**还是**之后**跑完的？`app.whenReady()` 为什么不会丢事件？
- `appPackage` 这个 `v8::Private` 键是 C++ 写的、JS 读的，写出**两侧的确切行号**。
- `ready` 事件链：`Browser::DidFinishLaunching` → `App::OnFinishLaunching` → `Emit("ready")`。
- macOS 与 Linux/Windows 的分叉点在 `electron_browser_main_parts.cc:634` 附近的 `#if !BUILDFLAG(IS_MAC)`。
- ESM 入口（`appPackage.esm`）与 CJS 入口（`Module._load`）两条路分别在 `init.ts` 哪一行分叉。

## 输出格式

严格按 `plan/plan.md` 第四节「文档格式契约」的 7 节模板；
所有源码位置写成 `[文件名:行号](../../../electron/相对路径#L行号)`。
写完后自己跑：`python3 /home/edwin/SourceCode/source_learn/electron/plan/verify_anchors.py --doc 01`，
必须 0 失败再交回。
