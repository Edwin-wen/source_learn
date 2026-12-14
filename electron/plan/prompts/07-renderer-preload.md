# 提示词 FLOW-07 · electron-renderer

你是 `electron-renderer` agent。**只读，不改源码。**

## 你的唯一任务

写 `docs/07-renderer-preload.md`，讲清渲染进程：沙箱 vs 非沙箱、preload 执行、contextBridge。

## 必读文件

1. `shell/renderer/renderer_client_base.h:42` + `renderer_client_base.cc`（重点
   `ShouldLoadPreload` L244、`DidCreateScriptContext` 附近、`isolated_bundle` 调用 L756-763）
2. `shell/renderer/electron_renderer_client.cc/.h`
3. `shell/renderer/electron_sandboxed_renderer_client.cc/.h` —— `SetUpPreloadEnvironment` @ L46、
   `HasScriptsToInject`、`RunScriptsAtDocumentStart` @ L86、`DidCreateScriptContext` @ L98
4. `shell/renderer/preload_environment.h`（`Flavor` @ L30、`CreateElectronModule` @ L33、
   `CreateProcessObject` @ L39、`RunPreloadScripts` @ L48）+ `preload_environment.cc`
5. `shell/renderer/preload_realm_context.*`、`preload_realm_global_scope.*`（含 `.idl`）
6. `shell/renderer/api/context_bridge/`（`object_cache.cc`）+ `electron_api_context_bridge.cc`
7. `shell/browser/preload_script.cc/.h`、`preload_code_cache.cc/.h`（主进程侧下发 preload）
8. `shell/renderer/preload_utils.cc`、`window_setup.cc`、`electron_render_frame_observer.*`
9. `lib/renderer/init.ts`（`Module.wrapper` @ L35、`Module._load` @ L12）、
   `lib/renderer/common-init.ts`、`lib/renderer/api/*`、`lib/isolated_renderer/init.ts`（11 行）、
   `lib/webview/`、`lib/worker/init.ts`

## 必须回答的问题

- `contextIsolation: true/false` 分别改哪几处分支？为什么沙箱下要用**独立 bundle**
  `isolated_bundle`（`renderer_client_base.cc:762`）而不是主 renderer bundle？
- preload 脚本的三种运行环境（无沙箱 Node 环境 / 沙箱 isolated world / service worker）
  各自由哪个函数准备 `process` 对象？
- `Module.wrapper` 的改写（`init.ts:35`）到底在防什么？注释里的 Note 1/2/3 分别指什么？
- `contextBridge` 如何保证只传可序列化对象？`object_cache.cc` 解决什么问题？
- `<webview>` 元素在 `lib/webview/` 与 `lib/isolated_renderer/` 两侧的关系
  （`isolated_renderer/init.ts:6` 的 `guestViewInternal` 判断）。
- Web Worker 里的 Electron（`lib/worker/init.ts`，1 个文件）与渲染进程的差别
  （`targets.mjs:33` 里 `worker` 的 `loadElectronFromAlternateTarget`）。

## 输出格式

同 `plan/plan.md` 第四节。交回前跑 `verify_anchors.py --doc 07`，必须 0 失败。
