# 提示词 FLOW-03 · electron-api

你是 `electron-api` agent。**只读，不改源码。**

## 你的唯一任务

写 `docs/03-main-api-app-session.md`，讲清主进程两个最核心的 API 域：
`app` 生命周期 与 `session`/网络/权限。

## 必读文件

1. `shell/browser/api/electron_api_app.cc`（2,314 行）—— `App` 类全部 `SetMethod`/`SetProperty` 注册，
   重点 `OnWillQuit` L600、`OnWillFinishLaunching` L635、`OnFinishLaunching` L640、
   `OnPreMainMessageLoopRun` L649、`isReady` 相关 L1052~L1909 的 ready 前置断言、
   L2314 的 `NODE_LINKED_BINDING_CONTEXT_AWARE`
2. `shell/browser/browser.cc`（354 行）全文 + `browser.h:96`
3. `shell/browser/electron_browser_context.h:63` + `electron_browser_context.cc`（1,302 行）
4. `shell/browser/api/electron_api_session.cc`（2,021 行）+ `electron_api_session.h:60`
5. `shell/browser/electron_permission_manager.h:35`
6. `shell/browser/net/electron_url_loader_factory.h:78` + `shell/browser/net/` 目录（34 文件）
7. `lib/browser/api/app.ts`、`lib/browser/api/session.ts`、`lib/browser/api/protocol.ts`
8. `docs/api/app.md`、`docs/api/session.md`（文档即 API 契约，见 plan 3.5）

## 必须回答的问题

- `partition` 字符串如何映射到 `ElectronBrowserContext` 实例？`persist:` 前缀在哪判断？
- `session.fromPartition()` 与 `session.defaultSession` 的创建时机差在哪？
- `app.quit()` / `app.exit()` / `process.exit()` 三条退出路径分别走到哪个 C++ 函数？
  `lib/browser/init.ts:42` 为什么改写 `process.exit`？
- `app.whenReady()` 在 `is_ready()` 已为 true 时走哪个分支（`electron_api_app.cc:466`）？
- 自定义协议（`protocol.handle`）如何落到 `ElectronURLLoaderFactory`？
- 权限请求链：`ElectronPermissionManager` → 哪个 JS 事件？

## 输出格式

同 `plan/plan.md` 第四节。交回前跑 `verify_anchors.py --doc 03`，必须 0 失败。
