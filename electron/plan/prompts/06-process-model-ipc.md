# 提示词 FLOW-06 · electron-ipc

你是 `electron-ipc` agent。**只读，不改源码。**

## 你的唯一任务

写 `docs/06-process-model-ipc.md`，讲清「进程间通信」与「utility 进程」。

## 必读文件

1. `shell/common/api/api.mojom`（`ElectronFrame` @ L52、`ElectronRenderer` @ L80、
   `ElectronApiIPC` @ L108，五个 method：`Message` / `Invoke` / `ReceivePostMessage` /
   `MessageSync` / `MessageHost`）
2. `shell/browser/api/electron_api_ipc_dispatch.cc`（918 行）—— `Setup` @ L889、
   `NODE_LINKED_BINDING_CONTEXT_AWARE` @ L918、`DispatchScope`、service worker 目标收集
3. `lib/browser/ipc-dispatch.ts`（7 行）、`lib/browser/ipc-main-impl.ts`、
   `lib/browser/ipc-main-internal.ts`、`lib/browser/ipc-main-internal-utils.ts`、`lib/browser/rpc-server.ts`
4. `shell/renderer/electron_ipc_native.cc` + `electron_api_ipc_renderer.cc`
5. `lib/renderer/api/ipc-renderer.ts`、`lib/renderer/ipc-renderer-internal.ts`、
   `lib/renderer/ipc-renderer-internal-utils.ts`、`lib/common/ipc-messages.ts`
6. `shell/browser/api/electron_api_message_port.cc`、`electron_api_utility_process.cc`
7. `shell/services/node/node_service.cc`（`NodeService::NodeService` @ L103）+
   `node_service.mojom` + `parent_port.cc`
8. `lib/utility/init.ts`、`lib/utility/api/module-list.ts`（4 条）
9. `shell/common/process_util.cc:18` `GetProcessType`

## 必须回答的问题

- `ipcRenderer.send` 一路到 `ipcMain.on` 的**完整跳数**（JS → Mojo → C++ → 注册表 → JS），
  每跳给行号。为什么中间需要 `ipc_dispatch` 这个「先 setup 再 dispatch」的反转？
- `Message` / `Invoke` / `MessageSync` / `MessageHost` 四个 method 的适用场景与实现差异
  （同步那条为什么标 `[Sync]`，代价是什么）。
- `internal=true` 这条布尔参数是干什么的？`ipcMainInternal` 与 `ipcMain` 为什么分开？
- `MessagePort` / `MessageChannelMain` 与普通 IPC 的区别（是否走 Mojo 消息、能否跨进程直连）。
- `utilityProcess.fork()` 的进程是怎么起的？`NodeService` 在里面的角色是什么？
  `--utility-sub-type=node.mojom.NodeService` 这个命令行在哪判断（`electron_main_win.cc:233` 有线索）？
- service worker 的 IPC 与普通 renderer 的 IPC 差异在哪（`CollectServiceWorkerTargets`）。

## 输出格式

同 `plan/plan.md` 第四节。交回前跑 `verify_anchors.py --doc 06`，必须 0 失败。
