# 提示词 FLOW-05 · electron-contents

你是 `electron-contents` agent。**只读，不改源码。** 你的文档是全套里最难的一份，请预留时间。

## 你的唯一任务

写 `docs/05-webcontents-navigation.md`，拆解 `webContents` —— 全仓库最大的单文件。

## 必读文件

1. `shell/browser/api/electron_api_web_contents.cc`（**7,119 行**，最大文件）—— 不要逐行读，
   先 `grep -n "^[a-zA-Z].*WebContents::"` 拉方法清单，再按主题精读：
   构造 L1666/L1713/L1734、`content::WebContents::Create` L1830、所有 `SetMethod` 注册表
2. `shell/browser/api/electron_api_web_contents.h`（`class WebContents final` @ L129）
3. `shell/browser/api/electron_api_web_contents_view.cc`、`electron_api_view.cc`
4. `shell/browser/api/electron_api_web_view_manager.cc`（`<webview>` guest view 主进程侧）
5. `shell/browser/extended_web_contents_observer.h`、`electron_navigation_throttle.h`
6. `shell/browser/api/electron_api_web_frame_main.cc`
7. `lib/browser/api/web-contents.ts`、`lib/browser/web-view-events.ts`、`lib/browser/guest-view-manager.ts`
8. `lib/renderer/web-view/`（渲染进程侧 `<webview>` 元素）

## 必须回答的问题

- 一个 `api::WebContents` 对象从 `new BrowserWindow()` 到 `content::WebContents` 实例化的
  **确切调用链**（≥5 跳，每跳给行号）。
- 加载状态机：`did-start-loading` → `did-finish-load` / `did-fail-load` 分别由哪个
  content 回调转到 JS？（找 `WebContentsObserver` 的 override）
- `will-navigate` 在什么时机可被 `preventDefault()` 拦住？与 `will-redirect` 的顺序。
- `<webview>` 为什么需要 `guest-view-manager`（JS）+ `web_view_manager`（C++）两侧协作？
  `GUEST_VIEW_MANAGER_*` 那几个 IPC channel（`lib/common/ipc-messages.ts`）各做什么？
- `webContents.executeJavaScript` 与 `sendInputEvent` 的实现差异（一个走 V8、一个走 input）。
- OSR（`shell/browser/osr/`，2,563 行）与普通窗口的 `WebContents` 有什么不同？

## 输出格式

同 `plan/plan.md` 第四节。交回前跑 `verify_anchors.py --doc 05`，必须 0 失败。
