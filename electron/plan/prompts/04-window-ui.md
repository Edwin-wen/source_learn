# 提示词 FLOW-04 · electron-window

你是 `electron-window` agent。**只读，不改源码。**

## 你的唯一任务

写 `docs/04-window-ui.md`，讲清「窗口」这一层的完整实现：
`BaseWindow` / `BrowserWindow` / `NativeWindow` 家族 + `shell/browser/ui/` 的 UI 组件。

## 必读文件

1. `shell/browser/native_window.h`（`NativeWindow` @ L63，`Create` @ L73）
2. `shell/browser/native_window.cc`（`NativeWindow::NativeWindow` @ L95）
3. `shell/browser/native_window_views.h:52` / `native_window_views.cc`（2,142 行）
   / `native_window_mac.mm`（1,900 行）
4. `shell/browser/api/electron_api_base_window.cc`（1,298 行）+ `.h`
5. `shell/browser/api/electron_api_browser_window.cc`（`BrowserWindow::BrowserWindow` @ L29，
   `NODE_LINKED_BINDING_CONTEXT_AWARE` @ L440）
6. `shell/browser/ui/`（152 文件 / 22,852 行）—— 六个平台子目录 `cocoa/ views/ win/ gtk/ x/ webui/`，
   重点 `inspectable_web_contents.h:38`（DevTools 宿主）、菜单、Tray、对话框
7. `lib/browser/api/base-window.ts`、`browser-window.ts`、`menu.ts`、`tray.ts`
8. `shell/browser/window_list.cc`、`shell/browser/api/electron_api_view.cc`

## 必须回答的问题

- `BaseWindow` 与 `BrowserWindow` 的继承关系：C++ 侧谁是父类？JS 侧谁复用谁？
  `lib/browser/api/browser-window.ts:4` 为什么直接用 `_linkedBinding` 的构造函数？
- `NativeWindowViews` 与 `NativeWindowMac` 的分工；Linux 走 `views` 还是 `gtk`/`x`？
- 窗口 ID（`base_window_id`）是谁分配的？销毁后为什么 `id` 仍可访问
  （`lib/browser/api/browser-window.ts:13` 的 `Object.defineProperty`）？
- `InspectableWebContents` 如何把 DevTools 挂到窗口上？
- 菜单/Tray 在 C++ 与 JS 之间怎么传回调（`Menu::ExecuteCommand` 之类）？
- `window-all-closed` 的 C++ 发射点与 JS 侧默认退出逻辑（`lib/browser/init.ts:89`）。

## 输出格式

同 `plan/plan.md` 第四节。交回前跑 `verify_anchors.py --doc 04`，必须 0 失败。
