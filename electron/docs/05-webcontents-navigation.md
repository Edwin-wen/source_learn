---
doc_id: FLOW-05
title: webContents —— 全仓库最大单文件（7,119 行）、加载状态机、导航拦截与 <webview> 双轨
owner: electron-contents
status: done
confidence: high
repo: /home/edwin/SourceCode/electron
version: main (0.0.0-development)
commit: ef0697109f
scope_in:
  - "electron_api_web_contents.cc（7,119 行）的 wrapper/peer 分层、六种 Type、四条 content::WebContents::Create 分支、加载状态机（did-start-loading→did-finish-load/did-fail-load）、载入与导航事件、NavigationThrottle 里 will-frame-navigate/will-navigate/will-redirect 的精确顺序、executeJavaScript/sendInputEvent 两条到 renderer 的路、WebContentsView/View、<webview> 的 guest-view-manager + web_view_manager 双轨、OSR 与普通窗口的差异"
scope_out:
  - "网络栈与 session 层（协议、cookie、代理、ElectronURLLoaderFactory，见 FLOW-03）；渲染进程内部如何执行脚本、preload 与 contextBridge（见 FLOW-07）；ElectronApiIPC 的五个 method 与 IPC 分发（见 FLOW-06）"
entry_anchor: "class WebContents @ shell/browser/api/electron_api_web_contents.h:129"
exit_anchor:  "content::WebContents::Create @ shell/browser/api/electron_api_web_contents.cc:1830"
handoff:
  - anchor: H-WEB-CONTENTS
    peer: FLOW-04
    dir: out
  - anchor: H-BROWSER-CONTEXT
    peer: FLOW-03
    dir: in
  - anchor: H-NATIVE-WINDOW
    peer: FLOW-04
    dir: in
open_questions:
  - "`will-navigate` 的 gate 之一是 `is_renderer_initiated`（electron_navigation_throttle.cc:42），而该值还要经过 47-53 行的「Chrome 内部页总是被标成 browser-initiated」例外修正。`ui::PageTransitionIsWebTriggerable` 的返回值集合在 Chromium 树内（本机 `/home/edwin/SourceCode/src` 只有 `build/`，上游源码未 checkout），哪些 transition 会被归为 web-triggerable 未逐一确认，只能依据 spec/api-browser-window.spec.ts:871 的 `chrome://gpu` 用例反证该分支确实生效。"
  - "任务书把 `content::WebContents::Create` 的两条分支记为 1830/1833。实测该函数在 1666-1863 区间共 **4 个**调用点：1830（guest 且 embedder 为 OSR）、1833（guest 且 embedder 普通）、1853（Type::kOffScreen）、1862（普通窗口）。`new BrowserWindow()` 走的是 **1862**，不是任务书列的两条。任务书那两条对应的是 `<webview>` guest 分支。已按实测记录。"
  - "子 frame 导航的「可取消性」只在 renderer 侧发起时成立；spec/api-browser-window.spec.ts:1113 是 `it('can cancel when a cross-origin iframe navigates itself', async () => {});` —— **空函数体，即未实现/未验证**。本树没有用例能证明跨源 iframe 自导航时 `will-frame-navigate` 的 `preventDefault()` 真的生效，只能从 throttle 的 `return CANCEL`（第 57 行）推断应当生效，标记「未确认」。"
  - "`WebContents::NativeLifecycle`（cc:968）同时继承 `content::WebContentsDelegate` 与 `content::WebContentsObserver`，而 wrapper `api::WebContents` 也继承 `content::WebContentsDelegate`（h:133）。两者谁的虚函数会先被 Chromium 调用，取决于 `SetDelegate(native_lifecycle_.get())`（cc:2037）与 wrapper 自身是否也被设为 delegate；wrapper 仅作为 `InspectableWebContentsDelegate` 等使用，未在 `content::WebContents` 上注册，故 delegate 回调只到 peer。此结论由代码路径推断，未做运行期断点验证。"
  - "H-BROWSER-CONTEXT 与 H-NATIVE-WINDOW 这对一对一锚点**已闭合**：FLOW-03 在其 front-matter 声明了 `H-BROWSER-CONTEXT -> FLOW-05/out`（docs/03 第 17-19 行），FLOW-04 声明了 `H-NATIVE-WINDOW -> FLOW-05/out`（docs/04 第 17-19 行），本文两条 `in` 与之配对。`python3 plan/verify_structure.py` 全量模式下本文 0 问题。注意 `--doc 05` 单文档模式仍会报 1 条 `H-IPC-MOJOM`，那是 FLOW-06 → FLOW-07 的遗留（FLOW-07 本轮未产出），与本文无关；该脚本会把「全部文档的 handoff 并集」纳入 declared 后再判闭合，所以这个外来问题会出现在任何 `--doc NN` 的输出里（02/03/04/06/08 同样各报 1 条），不是本文引入的。"
  - "OSR 的 `paint` 事件里 `texture` 只在 `useSharedTexture` 时存在（cc:5619-5621）；`useSharedTexture` 之外的两条渲染路径（`OffScreenVideoConsumer` 与 `OffScreenHostDisplayClient`）各自在哪些平台被选中，本文只按 lib/browser/osr/README.md 的分层描述记录，未逐平台确认 BUILDFLAG 分派。"
---

# webContents：全仓库最大单文件、加载状态机与导航拦截

> 源码根 `/home/edwin/SourceCode/electron`，`main` 分支，commit `ef0697109f`，
> Chromium `161.0.8214.0`，Node `v26.15.0`。
>
> 本文只讲**主进程侧的页面宿主**：`api::WebContents` 这个 JS 可见对象、它背后真正干活的
> native peer、`content::WebContents` 的四条创建分支、加载/导航事件的转换、
> `<webview>` 的两侧协作、以及离屏渲染的差异。
>
> 锚点写法 `[文件名:行号](../../../electron/相对路径#L行号)`，VSCode 内 Ctrl+点击可跳转。
> 路径前缀 `../../../electron/` 从 `source_learn/electron/docs/` 起算。
>
> **本文修正了任务书与 [00-overview](./00-overview.md) 的三处说法**，逐条给证据：
> ① `content::WebContents::Create` 是 **4 条**分支不是 2 条，且 `BrowserWindow` 走的是第 4 条（见 4.2）；
> ② `will-navigate` / `will-redirect` 的 emit 点**不在** `electron_api_web_contents.cc` 里，
> 在 navigation throttle（见 3.4，这是本文核心）；
> ③ 观察者回调（`DidFinishLoad` 等）挂在 `WebContents::NativeLifecycle` 上，不是 `api::WebContents`
> 上（见 3.1）。

---

## 1. 一句话总览

`webContents` 是**一个 JS 对象套着一台 Chromium 页面引擎**，但真正把两边缝起来的不是那个
JS 对象本身，而是它内部一个叫 `NativeLifecycle` 的 native peer：

```
JS 可见的 api::WebContents            cppgc 管理的 gin::Wrappable，持有 V8 身份（id / 事件 / 方法表）
        │  weak ref
        ▼
WebContents::NativeLifecycle          真正的 content::WebContentsObserver + WebContentsDelegate
        │  owns
        ▼
InspectableWebContents                ── owns ──▶ content::WebContents（Chromium 的页面本体）
```

这个分层不是为了好看，是为了**生命周期**：JS 对象随时可能被 GC 掉，而 Chromium 的
`DidFinishLoad` 之类的回调还在路上。注释写得很直白（[electron_api_web_contents.cc:966](../../../electron/shell/browser/api/electron_api_web_contents.cc#L966)）：
「Native registrations and resources outlive an unreachable API wrapper until deferred cleanup runs」。
所以 `Destroy()` 是**延迟**销毁（[cc:2140](../../../electron/shell/browser/api/electron_api_web_contents.cc#L2140)），
`DestroyNow()` 才是同步销毁且注释要求只能在独立 task 里调（[cc:2155](../../../electron/shell/browser/api/electron_api_web_contents.cc#L2155)）。

规模（实测，口径写在括号里）：

| 指标 | 数值 | 口径 |
| --- | ---: | --- |
| `electron_api_web_contents.cc` 行数 | 7,119 | `wc -l`，全仓库最大单文件 |
| `Class::Method` 定义数 | 316 | `grep -c "^[A-Za-z_].*WebContents::"` |
| `SetMethod` 注册数 | 134 | 其中 130 条在 `FillObjectTemplate` 的 6659–6847 区间，另 4 条是模块级静态方法（[cc:7111](../../../electron/shell/browser/api/electron_api_web_contents.cc#L7111) 起） |
| `SetProperty` 注册数 | 16 | 全部在 `FillObjectTemplate` 内 |
| 本文件发出的**唯一**事件名 | 58 | 55 个 `Emit`/`EmitWithoutEvent` 字面量 + 3 个 `EmitNavigationEvent`（`did-start-navigation` / `did-redirect-navigation` / `-ready-to-commit-navigation`） |
| **只**由 throttle 发出的导航事件 | 3 | `will-frame-navigate` / `will-navigate` / `will-redirect`，合计 61 个唯一事件名 |
| `Type` 枚举分支 | 6 | `kBackgroundPage` / `kBrowserWindow` / `kBrowserView` / `kRemote` / `kWebView` / `kOffScreen`（[h:140](../../../electron/shell/browser/api/electron_api_web_contents.h#L140)） |
| `content::WebContents::Create` 调用点 | 4 | 1830 / 1833 / 1853 / 1862 |

**一句话结论**：读这个文件只要抓住三件事就不会迷路 ——
（a）**wrapper 与 peer 分离**，所有 `content::*` 虚函数都在 peer 上；
（b）**四条 Create 分支**决定了拿到的是普通 view、OSR view 还是 guest delegate；
（c）**导航事件有三个不同的发出点**：`content` 回调（`did-start-navigation` 等）、
`NavigationThrottle`（`will-*` 三个）、以及 `LoadURL` 的提前失败路径（`did-fail-load` 可同步发）。

---

## 2. 时序图

```mermaid
sequenceDiagram
  autonumber
  participant U as 用户 JS<br/>new BrowserWindow()
  participant BW as api::BrowserWindow<br/>electron_api_browser_window.cc
  participant WV as api::WebContentsView<br/>+ WebContentsView::New
  participant WC as api::WebContents<br/>(cppgc wrapper)
  participant NL as NativeLifecycle<br/>(observer + delegate)
  participant C as content::WebContents<br/>(页面本体)
  participant R as 渲染进程
  participant TH as ElectronNavigationThrottle

  rect rgb(238, 245, 255)
  Note over U,C: ① 建对象：第 6 跳才到 content::WebContents::Create
  U->>BW: new BrowserWindow(options)<br/>BrowserWindow::New ctor L29
  BW->>BW: BaseWindow(isolate, options) L31<br/>→ NativeWindow::Create base_window.cc:152
  BW->>WV: WebContentsView::Create(isolate, prefs) L76
  WV->>WV: 跑 JS 构造 new WebContentsView({webPreferences})<br/>view.cc:504 → NewInstance:517 → New:524
  WV->>WC: CreateFromWebPreferences cc:574 → 6962
  WC->>WC: WebContents::New cc:7012→6880<br/>→ 第 3 个 ctor cc:1734
  WC->>C: content::WebContents::Create(params)<br/>普通窗口 cc:1862 / OSR cc:1853 / guest cc:1830 or 1833
  WC->>NL: InitWithSessionAndOptions cc:1923<br/>→ InitWithWebContents cc:2033
  NL->>C: SetDelegate(native_lifecycle_.get()) cc:2037
  WC->>WC: SetUserData(kElectronApiWebContentsKey) cc:2003<br/>InitializeJS cc:6888 → _init cc:6908 → emit web-contents-created cc:6919
  BW->>WC: SetOwnerWindow(window()) L99
  end

  rect rgb(240, 255, 240)
  Note over R,TH: ② 载入：LoadURL → 网络 → commit
  U->>WC: webContents.loadURL(url)<br/>注册于 cc:6689，实现 cc:4102
  WC->>WC: LoadURLParams 组装 + is_safe_to_delete_ 检查
  WC->>C: LoadURLWithParams cc:4175<br/>controller.LoadURLWithParams
  C->>TH: WillStartRequest() throttle:27
  Note right of TH: 只有 renderer-initiated 才发 will-*<br/>（47-53 行有 WebUI 例外修正）
  TH-->>WC: EmitNavigationEvent("will-frame-navigate") throttle:56
  WC-->>U: 同步 emit（监听器内 preventDefault 才有效）<br/>返回 GetDefaultPrevented()
  alt 任一事件 preventDefault
    TH->>C: CANCEL（不发请求，URL 不变）
  end
  TH-->>WC: EmitNavigationEvent("will-navigate") throttle:60<br/>仅 IsInMainFrame()
  TH->>C: PROCEED（未被取消）
  C->>R: 发起请求
  R-->>C: 302 → WillRedirectRequest() throttle:67
  TH-->>WC: EmitNavigationEvent("will-redirect") throttle:82<br/>每个 hop 一次，无 main-frame gate
  WC->>WC: DidRedirectNavigation cc:3498<br/>emit did-redirect-navigation cc:3501
  WC->>WC: ReadyToCommitNavigation cc:3577<br/>emit -ready-to-commit-navigation cc:3580
  end

  rect rgb(255, 248, 235)
  Note over C,U: ③ 加载状态机（content 回调 → JS 事件）
  C-->>NL: DidStartLoading (observer cc:1416)
  NL-->>WC: cc:3338 → emit did-start-loading cc:3339
  C-->>NL: DidFinishNavigation (observer cc:1436)
  NL-->>WC: cc:3602 → did-frame-navigate cc:3642 / did-navigate cc:3648
  C-->>NL: DOMContentLoaded
  NL-->>WC: cc:3271 → emit dom-ready cc:3278
  C-->>NL: DidFinishLoad (observer cc:1405)
  NL-->>WC: cc:3281 → did-frame-finish-load cc:3288<br/>主帧且 wrapper 还活着 → did-finish-load cc:3296
  alt 提交失败
    C-->>NL: DidFinishNavigation 的 error page 分支
    NL-->>WC: did-fail-provisional-load cc:3670<br/>(code != ERR_ABORTED) → did-fail-load cc:3333
  end
  C-->>NL: DidStopLoading (observer cc:1420)
  NL-->>WC: cc:3342 → emit did-stop-loading cc:3360
  end
```

---

## 3. 分阶段详解

### 3.1 对象分层：为什么观察者回调不在 `api::WebContents` 上

这是读这个文件最容易读错的一点。`api::WebContents` 的继承列表（[h:129](../../../electron/shell/browser/api/electron_api_web_contents.h#L129) 起）里确实有
`content::WebContentsDelegate`：

```cpp
class WebContents final : public gin::Wrappable<WebContents>,
                          public ExclusiveAccessContext,
                          public gin_helper::EventEmitterMixin<WebContents>,
                          public gin_helper::Constructible<WebContents>,
                          public content::WebContentsDelegate,
                          private content::RenderWidgetHost::InputEventObserver,
                          public content::JavaScriptDialogManager,
                          ...
```

但**真正注册到 `content::WebContents` 上的是 peer**：

- `class WebContents::NativeLifecycle final` 定义在
  [cc:968](../../../electron/shell/browser/api/electron_api_web_contents.cc#L968)，
  同时继承 `content::WebContentsObserver`（[cc:970](../../../electron/shell/browser/api/electron_api_web_contents.cc#L970)）、
  `content::WebContentsDelegate`、`InspectableWebContentsDelegate` 等 8 个基类。
- 注册点只有一个：[cc:2037](../../../electron/shell/browser/api/electron_api_web_contents.cc#L2037)
  `web_contents->SetDelegate(native_lifecycle_.get());`，紧接着 2038-2040 装
  `WebContentsPermissionHelper` 与 `FileSystemAccessWebContentsHelper`。
- `Observe()` 也是转给 peer：[cc:2107](../../../electron/shell/browser/api/electron_api_web_contents.cc#L2107)。

于是所有 `content::` 回调都在 peer 里出现一次，然后在**第一行**做 `contents_.Get()` 的弱引用检查，
再转给 wrapper。以加载相关的六个为例（这就是「谁在收 content 回调」的完整答案）：

| content 回调 | peer 里的 override | 检查后转给 | wrapper 里的实现 |
| --- | --- | --- | --- |
| `DidFinishLoad` | [cc:1405](../../../electron/shell/browser/api/electron_api_web_contents.cc#L1405) | `contents->DidFinishLoad(frame, url)` | [cc:3281](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3281) |
| `DidFailLoad` | [cc:1410](../../../electron/shell/browser/api/electron_api_web_contents.cc#L1410) | `contents->DidFailLoad(...)` | [cc:3300](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3300) |
| `DidStartLoading` | [cc:1416](../../../electron/shell/browser/api/electron_api_web_contents.cc#L1416) | `contents->DidStartLoading()` | [cc:3338](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3338) |
| `DidStopLoading` | [cc:1420](../../../electron/shell/browser/api/electron_api_web_contents.cc#L1420) | `contents->DidStopLoading()` | [cc:3342](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3342) |
| `DidStartNavigation` | [cc:1424](../../../electron/shell/browser/api/electron_api_web_contents.cc#L1424) | `contents->DidStartNavigation(nav)` | [cc:3489](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3489) |
| `DidRedirectNavigation` | [cc:1428](../../../electron/shell/browser/api/electron_api_web_contents.cc#L1428) | `contents->DidRedirectNavigation(nav)` | [cc:3498](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3498) |
| `DidFinishNavigation` | [cc:1436](../../../electron/shell/browser/api/electron_api_web_contents.cc#L1436) | `contents->DidFinishNavigation(nav)` | [cc:3602](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3602) |
| `WebContentsDestroyed` | [cc:1450](../../../electron/shell/browser/api/electron_api_web_contents.cc#L1450) | `DisposeWebFrames()` + `contents->WebContentsDestroyed()` | [cc:3900](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3900) |

**为什么要这样分**：`DisposeNative()`（[cc:1609](../../../electron/shell/browser/api/electron_api_web_contents.cc#L1609)）
里逐个 `reset()` 掉 `inspectable_web_contents_`、`guest_delegate_`、`frame_subscriber_` 等
native 资源，最后 `contents_.Clear()`。这些动作**不能**发生在 cppgc 的 sweeping 阶段
（析构函数不许碰其它 GC 托管对象），所以必须由一个原生 peer 承担，且只在
`MicrotasksRunner` 或 UI 线程的延迟清理里跑（`~WebContents()` 用
`DeleteSoon` 把 peer 推迟到自己的 task，[cc:2070](../../../electron/shell/browser/api/electron_api_web_contents.cc#L2070) 起）。

同一个 `id` 有两套注册表，别混淆：

- **peer 侧**：`web_contents->SetUserData(kElectronApiWebContentsKey, ...)`（[cc:2003](../../../electron/shell/browser/api/electron_api_web_contents.cc#L2003)），
  让 `content::WebContents*` 能反查 wrapper —— `WebContents::From()` 就靠它（[cc:6938](../../../electron/shell/browser/api/electron_api_web_contents.cc#L6938)）。
  这个 key 定义在 [cc:822](../../../electron/shell/browser/api/electron_api_web_contents.cc#L822)。
- **全局表**：`using WebContentsMap = base::IDMap<cppgc::WeakPersistent<WebContents>>;`（[cc:766](../../../electron/shell/browser/api/electron_api_web_contents.cc#L766)），
  `GetAllWebContents()`（[cc:768](../../../electron/shell/browser/api/electron_api_web_contents.cc#L768)）是它的单例访问器，
  构造时 `id_(GetAllWebContents().Add(...))` 就分配了 JS 侧看到的 `webContents.id`。

### 3.2 从 `new BrowserWindow()` 到 `content::WebContents`：9 跳调用链

要求「≥5 跳、每跳给行号」，实际有 9 跳。注意第 5 跳是**绕回 JS 再进 C++** 的，这是最容易漏的一跳。

| # | 位置 | 发生了什么 |
| ---: | --- | --- |
| 1 | [browser-window.ts:4](../../../electron/lib/browser/api/browser-window.ts#L4) | JS：`const { BrowserWindow } = process._linkedBinding('electron_browser_window')`，`new BrowserWindow(...)` 直接落到 C++ 构造函数。模块由 [module-list.ts:9](../../../electron/lib/browser/api/module-list.ts#L9) 注册 |
| 2 | [electron_api_browser_window.cc:367](../../../electron/shell/browser/api/electron_api_browser_window.cc#L367) | C++：`BrowserWindow::New` 校验 `app` 已 ready、窗口名唯一、parent/appShim 合法，然后 `return new BrowserWindow(args, options)`（第 [396](../../../electron/shell/browser/api/electron_api_browser_window.cc#L396) 行） |
| 3 | [electron_api_browser_window.cc:29](../../../electron/shell/browser/api/electron_api_browser_window.cc#L29) | `BrowserWindow::BrowserWindow` 构造函数，第一件事是调基类：`BaseWindow(args->isolate(), options)`（第 [31](../../../electron/shell/browser/api/electron_api_browser_window.cc#L31) 行） |
| 4 | [electron_api_base_window.cc:130](../../../electron/shell/browser/api/electron_api_base_window.cc#L130) → [152](../../../electron/shell/browser/api/electron_api_base_window.cc#L152) | `BaseWindow::BaseWindow(isolate, options)` 里 `window_ = NativeWindow::Create(GetID(), options, parent_native)`。平台实现在 [native_window_views.cc:2135](../../../electron/shell/browser/native_window_views.cc#L2135) / [native_window_mac.mm:1888](../../../electron/shell/browser/native_window_mac.mm#L1888)（`H-NATIVE-WINDOW` 的落点，FLOW-04 产出） |
| 5 | [electron_api_browser_window.cc:76](../../../electron/shell/browser/api/electron_api_browser_window.cc#L76) | 回到 `BrowserWindow` 构造函数：先 `SetHidden(kOwnedByWindow, true)`（[第 72 行](../../../electron/shell/browser/api/electron_api_browser_window.cc#L72)），再 `WebContentsView::Create(isolate, web_preferences)` |
| 6 | [electron_api_web_contents_view.cc:504](../../../electron/shell/browser/api/electron_api_web_contents_view.cc#L504) | **这一跳绕回 JS**：`WebContentsView::Create` 用 `gin_helper::Constructible<WebContentsView>::GetConstructor` 拿到 JS 构造函数，`constructor->NewInstance(context, 1, &arg)`（第 [517](../../../electron/shell/browser/api/electron_api_web_contents_view.cc#L517) 行）跑一次 `new WebContentsView({webPreferences})`，再 `gin::ConvertFromV8` 换回 C++ 指针。JS 构造体内是 `WebContentsView::New`（[第 524](../../../electron/shell/browser/api/electron_api_web_contents_view.cc#L524) 行） |
| 7 | [electron_api_web_contents_view.cc:574](../../../electron/shell/browser/api/electron_api_web_contents_view.cc#L574) → [electron_api_web_contents.cc:6962](../../../electron/shell/browser/api/electron_api_web_contents.cc#L6962) | `WebContentsView::New` → `WebContents::CreateFromWebPreferences(isolate, web_preferences)`。该函数先查隐藏项 `webContents`：**有**就复用既有对象（只回灌 prefs/zoom），**没有**才 `WebContents::New`（[cc:7012](../../../electron/shell/browser/api/electron_api_web_contents.cc#L7012)） |
| 8 | [electron_api_web_contents.cc:6880](../../../electron/shell/browser/api/electron_api_web_contents.cc#L6880) → [1734](../../../electron/shell/browser/api/electron_api_web_contents.cc#L1734) | `WebContents::New` 里 `cppgc::MakeGarbageCollected<WebContents>(handle, isolate, options)`（第 6882 行）命中**第 3 个构造函数**（options 版，[cc:1734](../../../electron/shell/browser/api/electron_api_web_contents.cc#L1734)）。它读 `offscreen` 决定 `Type::kOffScreen`（1762-1769）、读 `partition`/`session` 拿 `ElectronBrowserContext`（1800-1808），然后在 1810-1863 分四支创建 `content::WebContents`（见 4.2），普通窗口走 [cc:1862](../../../electron/shell/browser/api/electron_api_web_contents.cc#L1862) |
| 9 | [electron_api_web_contents.cc:1865](../../../electron/shell/browser/api/electron_api_web_contents.cc#L1865) → [1923](../../../electron/shell/browser/api/electron_api_web_contents.cc#L1923) → [2033](../../../electron/shell/browser/api/electron_api_web_contents.cc#L2033) | `InitWithSessionAndOptions` → `InitWithWebContents`：`SetDelegate(native_lifecycle_.get())`（[2037](../../../electron/shell/browser/api/electron_api_web_contents.cc#L2037)）、装 `InspectableWebContents`（[2064](../../../electron/shell/browser/api/electron_api_web_contents.cc#L2064)）、写 `SetUserData`（[2003](../../../electron/shell/browser/api/electron_api_web_contents.cc#L2003)） |
| 10 | [electron_api_web_contents.cc:6888](../../../electron/shell/browser/api/electron_api_web_contents.cc#L6888) → [6908](../../../electron/shell/browser/api/electron_api_web_contents.cc#L6908) → [6919](../../../electron/shell/browser/api/electron_api_web_contents.cc#L6919) | 回到 `WebContents::New`：`InitializeJS(isolate)`。它先给 wrapper 定义只读 `id` 属性（6896-6902），再用 `node::CallbackScope` + `TryCatch` 调 JS 的 `_init`（[6908](../../../electron/shell/browser/api/electron_api_web_contents.cc#L6908)，JS 实现 [web-contents.ts:202](../../../electron/lib/browser/api/web-contents.ts#L202)），最后在 `app` 上 emit `web-contents-created`（[6919](../../../electron/shell/browser/api/electron_api_web_contents.cc#L6919)） |
| 11 | [electron_api_browser_window.cc:85](../../../electron/shell/browser/api/electron_api_browser_window.cc#L85) → [99](../../../electron/shell/browser/api/electron_api_browser_window.cc#L99) | 回到 `BrowserWindow` 构造函数：`web_contents_view->GetWebContents()` 拿到刚建好的 wrapper，`SetOwnerWindow(window())`（第 [99](../../../electron/shell/browser/api/electron_api_browser_window.cc#L99) 行）。此时 `owned_by_window_` 从 72 行埋的标记被消费（消费点在 [cc:1754](../../../electron/shell/browser/api/electron_api_web_contents.cc#L1754)） |

**两个易错点**：

1. **第 6 跳是 C++ → JS → C++**。`WebContentsView::Create` 不是普通工厂，它跑 JS 构造函数。
   这意味着 `new BrowserWindow()` 期间会执行 JS，所以顺序上 `web-preferences` 的 hidden 项必须在
   第 5 跳之前埋好，否则 `web-contents-created` 的监听器看到的状态就不对（源码注释就是这么解释
   `kOwnedByWindow` 的，[electron_api_browser_window.cc:70-72](../../../electron/shell/browser/api/electron_api_browser_window.cc#L72)）。
2. **`_init` 在 C++ 构造函数返回之前就跑完了**，且 `web-contents-created` 在 `_init` 之后。
   所以监听器能拿到一个「JS 侧已初始化完毕」的 webContents，`ipc`、`navigationHistory`、
   `_windowOpenHandler` 这些都在（[web-contents.ts:205](../../../electron/lib/browser/api/web-contents.ts#L205) 起）。

### 3.3 加载状态机：`did-start-loading` → `did-finish-load` / `did-fail-load`

三条主线，各有自己的 emit 点。

#### (a) loading 三兄弟（最短，直接转发）

| JS 事件 | wrapper 实现 | emit 行 | 触发源 |
| --- | --- | --- | --- |
| `did-start-loading` | [cc:3338](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3338) | [cc:3339](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3339) | `content::WebContentsObserver::DidStartLoading` |
| `did-stop-loading` | [cc:3342](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3342) | [cc:3360](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3360) | `content::WebContentsObserver::DidStopLoading` |

`DidStopLoading` 比 `DidStartLoading` 复杂得多，因为它要处理**渲染进程在加载中死亡**：

```cpp
// cc:3342 起（节选）
const bool in_renderer_teardown =
    std::exchange(navigation_discarded_by_process_gone_, false) ||
    !web_contents()->GetPrimaryMainFrame()->GetProcess()->IsInitializedAndNotDead();
base::AutoReset<bool> defer(&in_renderer_teardown_, in_renderer_teardown);
native_lifecycle_->load_url_promises_.DidStopLoading();
Emit("did-stop-loading");
```

即在 `did-stop-loading` 的监听器里再发起导航，会被 `PostNavigationInRendererTeardown`
（[cc:3363](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3363)）转到 UI 线程的
下一个 task，避免替换掉正在拆的 frame host。这是「在 `did-stop-loading` 里 loadURL 偶发白屏」
这类问题的根因所在。

#### (b) 成功路径：`did-finish-load` 有**主帧闸门**

`DidFinishLoad`（[cc:3281](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3281)）先无条件发
`did-frame-finish-load`（[cc:3288](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3288)，
带 `is_main_frame` 与 frame id），然后**只有主帧**才发 `did-finish-load`：

```cpp
// cc:3291-3297
// ⚠️WARNING!⚠️
// Emit() triggers JS which can call destroy() on |this|.
if (is_main_frame && weak_this->Get() && web_contents()) {
  native_lifecycle_->load_url_promises_.DidFinishLoad();
  Emit("did-finish-load");     // cc:3296
}
```

`WeakRef()` 是 3287 行取的 —— 因为 `Emit()` 里的 JS 可能调 `destroy()`。这个模式在本文件里
反复出现（`LoadURL`、`LoadURLWithParams` 都有），是一等公民级的防御。

#### (c) 失败路径：**两个入口**

入口一：`content::WebContentsObserver::DidFailLoad`（peer [cc:1410](../../../electron/shell/browser/api/electron_api_web_contents.cc#L1410)）
→ wrapper [cc:3300](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3300)。它先过滤掉
「媒体文档的 `ERR_ABORTED`」这种假失败（`media::IsSupportedMediaMimeType`，[cc:3309](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3309)），
再交给 `EmitDidFailLoad`（[cc:3321](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3321)）。
后者有**两种参数形状**：

```cpp
// cc:3326-3335
native_lifecycle_->load_url_promises_.DidFailLoad(error_code, error_description, spec, is_main_frame);
if (frame_process_id == -1)
  Emit("did-fail-load", error_code, error_description, spec, is_main_frame);        // 3331 旧签名
else
  Emit("did-fail-load", error_code, error_description, url, is_main_frame,
       frame_process_id, frame_routing_id);                                        // 3333 新签名
```

入口二：**导航已 commit 但结果是 error page**。这时 `DidFailLoad` 不会被调，
走的是 `DidFinishNavigation`（[cc:3602](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3602)）的
`IsErrorPage()` 分支：先发 `did-fail-provisional-load`（[cc:3670](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3670)），
再在 `code != net::ERR_ABORTED` 时调 `EmitDidFailLoad`（[cc:3679](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3679)）。

入口三（容易忽略）：**根本没进网络**。`LoadURL` 自己就能同步发 `did-fail-load`：

- URL 非法或超长 → `EmitDidFailLoad(net::ERR_INVALID_URL, ...)`（[cc:4111](../../../electron/shell/browser/api/electron_api_web_contents.cc#L4111)）；
- 当前处在「不安全删除」状态（`!is_safe_to_delete_` 或 controller 正在 navigate）→
  `EmitDidFailLoad(net::ERR_FAILED, ...)`（[cc:4160](../../../electron/shell/browser/api/electron_api_web_contents.cc#L4160)）。

所以「`loadURL()` 立刻 reject 但没发出任何请求」不是 bug，是这三个短路之一。

#### (d) 完整顺序（含 `dom-ready` 与 `did-navigate`）

| 顺序 | JS 事件 | emit 行 | 说明 |
| ---: | --- | --- | --- |
| 1 | `did-start-navigation` | [cc:3495](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3495) | 走 `EmitNavigationEvent`，带 frame/initiator |
| 2 | `will-frame-navigate` | throttle [56](../../../electron/shell/browser/electron_navigation_throttle.cc#L56) | 见 3.4 |
| 3 | `will-navigate` | throttle [60](../../../electron/shell/browser/electron_navigation_throttle.cc#L60) | 仅主帧 |
| 4 | `will-redirect` | throttle [82](../../../electron/shell/browser/electron_navigation_throttle.cc#L82) | 每个 3xx hop 一次 |
| 5 | `did-redirect-navigation` | [cc:3501](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3501) | |
| 6 | `-ready-to-commit-navigation` | [cc:3580](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3580) | 内部事件，`-` 前缀 |
| 7 | `did-start-loading` | [cc:3339](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3339) | 首次导航才发 |
| 8 | `did-frame-navigate` | [cc:3642](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3642) | 任何帧 |
| 9 | `did-navigate` | [cc:3648](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3648) | 仅主帧 |
| 10 | `dom-ready` | [cc:3278](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3278) | 来自 `DOMContentLoaded`（[cc:3271](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3271)），仅无 parent 的帧 |
| 11 | `did-frame-finish-load` | [cc:3288](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3288) | 任何帧 |
| 12 | `did-finish-load` | [cc:3296](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3296) | 仅主帧 |
| 13 | `did-stop-loading` | [cc:3360](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3360) | |

第 7–13 的先后由 Chromium 决定，本文件只负责转发；第 1–6 的顺序**由 Electron 自己的代码**
（peer → throttle → peer）决定，所以能被 spec 精确断言（见 3.4 末）。

### 3.4 导航拦截：`will-*` 三个事件的精确顺序（本文核心）

#### (a) 先破除最常见的误读

`will-navigate` / `will-redirect` 这两个字符串**在 `electron_api_web_contents.cc` 里 grep 不到**。
实测：`grep -c "will-navigate\|will-redirect" shell/browser/api/electron_api_web_contents.cc` = **0**；
全 `shell/` 下只有三处字面量，全在 throttle：

```
shell/browser/electron_navigation_throttle.cc:56   EmitNavigationEvent("will-frame-navigate", handle)
shell/browser/electron_navigation_throttle.cc:60   EmitNavigationEvent("will-navigate", handle)
shell/browser/electron_navigation_throttle.cc:82   EmitNavigationEvent("will-redirect", handle)
```

而 `EmitNavigationEvent` 本体的三个调用点发的全是**别的**事件：
`did-start-navigation`（[cc:3495](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3495)）、
`did-redirect-navigation`（[cc:3501](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3501)）、
`-ready-to-commit-navigation`（[cc:3580](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3580)）。

**这就是「为什么 `will-navigate` 和 `did-navigate` 不在同一个函数里」的原因**：
`did-*` 是「已发生」的通知，源在 content 的 observer 回调；
`will-*` 是「能不能发生」的裁决，源必须在 content 的 `NavigationThrottle` 机制里 ——
只有 throttle 能返回 `CANCEL`。

#### (b) throttle 挂在哪

[electron_browser_client.cc:1302](../../../electron/shell/browser/electron_browser_client.cc#L1302) 的
`CreateThrottlesForNavigation` 里第一行就把 Electron 的 throttle 加上：

```cpp
void ElectronBrowserClient::CreateThrottlesForNavigation(
    content::NavigationThrottleRegistry& registry) {
  registry.AddThrottle(std::make_unique<ElectronNavigationThrottle>(registry));  // 1304
  ...
```

类声明在 [electron_navigation_throttle.h:12](../../../electron/shell/browser/electron_navigation_throttle.h#L12)，
只 override 两个方法：`WillStartRequest`（[cc:27](../../../electron/shell/browser/electron_navigation_throttle.cc#L27)）与
`WillRedirectRequest`（[cc:67](../../../electron/shell/browser/electron_navigation_throttle.cc#L67)）。
注意**没有** `WillProcessResponse`、没有 `WillPerformServerRedirect`。

#### (c) `WillStartRequest` 的三层 gate

```cpp
// electron_navigation_throttle.cc:42-63
bool is_renderer_initiated = handle->IsRendererInitiated();

// Chrome's internal pages always mark navigation as browser-initiated. Let's ignore that.
if (!is_renderer_initiated && ui::PageTransitionIsWebTriggerable(handle->GetPageTransition())) {
  auto* rfh_impl = static_cast<content::RenderFrameHostImpl*>(contents->GetPrimaryMainFrame());
  is_renderer_initiated = rfh_impl && rfh_impl->web_ui();
}

if (is_renderer_initiated &&
    api_contents->EmitNavigationEvent("will-frame-navigate", handle)) {   // 56
  return CANCEL;
}
if (is_renderer_initiated && handle->IsInMainFrame() &&
    api_contents->EmitNavigationEvent("will-navigate", handle)) {         // 60
  return CANCEL;
}
return PROCEED;
```

三层 gate，缺一层就不是现在的行为：

| gate | 位置 | 作用 | 去掉会怎样 |
| --- | --- | --- | --- |
| ① `api::WebContents::From(contents)` 非空 | [36](../../../electron/shell/browser/electron_navigation_throttle.cc#L36) | 没有 JS wrapper 的 contents（扩展页、某些内部页）不发事件 | 会对着空 wrapper 发事件崩溃 |
| ② `is_renderer_initiated` | [42](../../../electron/shell/browser/electron_navigation_throttle.cc#L42)、例外修正 [47-53](../../../electron/shell/browser/electron_navigation_throttle.cc#L47) | 程序化导航（`loadURL` / `back` / 首帧导航）不发 `will-frame-navigate` 与 `will-navigate` | 官方语义就是「`will-navigate` 只对用户/页面发起的导航触发」，见 [docs/api/web-contents.md:391](../../../electron/docs/api/web-contents.md#L391) |
| ③ `handle->IsInMainFrame()` | [59](../../../electron/shell/browser/electron_navigation_throttle.cc#L59) | `will-navigate` 只对主帧 | 子帧导航会同时收到 `will-frame-navigate` 与 `will-navigate` 两份，语义重复 |

**例外修正（47-53）为什么存在**：Chromium 把 `chrome://` 等 WebUI 页的导航一律标成
browser-initiated（源码注释引了 Chromium 的 `navigator.cc` 行号）。如果不修正，
`chrome://gpu` 里的链接点到 http: 就永远不会发 `will-navigate`。
spec 里有一个专门用例锁这个行为（[api-browser-window.spec.ts:871](../../../electron/spec/api-browser-window.spec.ts#L871)，
「is triggered when navigating from chrome: to http:」）。

#### (d) `WillRedirectRequest` 没有 gate

```cpp
// electron_navigation_throttle.cc:82-85
if (api_contents->EmitNavigationEvent("will-redirect", handle)) {
  return CANCEL;
}
return PROCEED;
```

只有一个「wrapper 存在」检查（[76](../../../electron/shell/browser/electron_navigation_throttle.cc#L76)），
**既不看 renderer-initiated，也不看是否主帧**。这是三个事件里唯一「不挑发起方、不挑帧」的：
任何帧、任何来源的 3xx 跳转都会发。

#### (e) 精确顺序（这是要求回答的核心）

链路上有 5 个 emit 点，按时间顺序：

```
① DidStartNavigation（peer:1424 → wrapper:3489）
      └─ emit did-start-navigation .............. cc:3495
② WillStartRequest（throttle:27）
      ├─ emit will-frame-navigate ............... throttle:56   ← 任何帧
      └─ emit will-navigate ..................... throttle:60   ← 仅主帧
③ 网络发出 → 收到 3xx
④ WillRedirectRequest（throttle:67）
      └─ emit will-redirect ..................... throttle:82   ← 每个 hop 一次
⑤ DidRedirectNavigation（peer:1428 → wrapper:3498）
      └─ emit did-redirect-navigation ........... cc:3501
⑥ ReadyToCommitNavigation（wrapper:3577）→ commit → DidFinishNavigation（wrapper:3602）
```

对应的 spec 断言（`spec/api-browser-window.spec.ts`，直接抄期望数组）：

| 场景 | spec 位置 | 期望顺序 |
| --- | --- | --- |
| 首次导航（程序化） | [1329](../../../electron/spec/api-browser-window.spec.ts#L1329) | `did-start-navigation` → `did-frame-navigate` → `did-navigate`（**没有** `will-*`，因为 gate ②） |
| 第二次导航（点链接，渲染端发起） | [1340](../../../electron/spec/api-browser-window.spec.ts#L1340) | `did-start-navigation` → `will-frame-navigate` → `will-navigate` → `did-frame-navigate` → `did-navigate` |
| 带 302 的导航 | [1357](../../../electron/spec/api-browser-window.spec.ts#L1357) | `did-start-navigation` → `will-frame-navigate` → `will-navigate` → `will-redirect` → `did-redirect-navigation` → `did-frame-navigate` → `did-navigate` |
| 页内导航（hash） | [1376](../../../electron/spec/api-browser-window.spec.ts#L1376) | 只有 `did-start-navigation` → `did-navigate-in-page`（**不经过 throttle**） |
| `will-navigate` 先于 `will-redirect` | [1143](../../../electron/spec/api-browser-window.spec.ts#L1143) | 「is emitted after will-navigate on redirects」 |
| `will-redirect` 先于 `did-stop-loading` | [1154](../../../electron/spec/api-browser-window.spec.ts#L1154) | 「is emitted before did-stop-loading on redirects」 |

#### (f) `preventDefault()` 到底在什么时机生效

关键在返回值是怎么来的。`EmitNavigationEvent` 造一个 `gin_helper::internal::Event`，
挂上 `preventDefault` / `defaultPrevented` 两个属性，emit 之后**读那个 bool**：

```cpp
// cc:3407-3409
EmitWithoutEvent(event_name, event_object, url, is_same_document,
                 is_main_frame, frame_process_id, frame_routing_id);
return event->GetDefaultPrevented();
```

- `preventDefault` 的实现就是一个 bool 赋值：[gin_helper/event.h:31](../../../electron/shell/common/gin_helper/event.h#L31)
  `void PreventDefault() { default_prevented_ = true; }`；
- `defaultPrevented` 作为只读属性暴露（[gin_helper/event.cc:26](../../../electron/shell/common/gin_helper/event.cc#L26)）；
- emit 走 `EmitWithoutEvent`（[event_emitter_mixin.h:45](../../../electron/shell/browser/event_emitter_mixin.h#L45)），
  它是**同步**的：`EmitNavigationEvent` 返回时所有监听器已经跑完。

于是语义是：**在监听器函数体内同步调用 `preventDefault()`，throttle 立刻返回 `CANCEL`，
导航在发起网络请求之前被取消**。具体时机：

| 事件 | 可取消的时机 | 取消的后果 |
| --- | --- | --- |
| `will-frame-navigate` | `WillStartRequest` 内，网络请求前 | 该帧**这次**导航取消；URL 不变 |
| `will-navigate` | 同上，但仅主帧 | 同上（主帧） |
| `will-redirect` | `WillRedirectRequest` 内，**已收到 3xx、尚未请求新 URL** | 取消该 hop；页面停在**重定向前**的地址 |

`will-redirect` 的「停在重定向前」有一个精确的 spec 用例：把 `navigate-302` 里的
`window.location='.../302'` 拦掉后，`getURL()` 仍然是 `.../navigate-302`
（[api-browser-window.spec.ts:1172](../../../electron/spec/api-browser-window.spec.ts#L1172)，
断言在 1183-1185 行）。

异步 `preventDefault()` 无效 —— 因为 `EmitNavigationEvent` 早就返回了，
throttle 已经 `PROCEED`。这是「`await` 之后再 `preventDefault()` 不生效」的原因。

#### (g) `IsInMainFrame()` 那个 gate：子 frame 到底能拿什么

要求回答「子 frame 只能拿 `will-frame-navigate` 吗」，答案是**取决于发起方**：

| 子 frame 的导航 | `will-frame-navigate` | `will-navigate` | 能否阻止 |
| --- | --- | --- | --- |
| 子 frame 自己发起（`iframe.contentWindow.location=`、iframe 内点链接） | ✅（`isMainFrame: false`） | ❌（gate ③） | 可以，但 spec 是空实现（见 open_questions） |
| 子 frame 用 `target=_top` 导航主帧 | ✅（`isMainFrame: true`，`initiator` 指向子 frame） | ✅ | 可以 |
| 主 frame 程序化导航（`loadURL`） | ❌（gate ②） | ❌ | 不适用 |

第二种情况有专门用例（[api-browser-window.spec.ts:855](../../../electron/spec/api-browser-window.spec.ts#L855)），
断言 `e.initiator` 就是那个子 frame（867-868 行）。这也解释了为什么
`EmitNavigationEvent` 要费劲解析 `initiator`（[cc:3382-3388](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3382)）：
**事件发在主帧上，但肇事者可能是子帧**，不给 `initiator` 就没法追责。

`will-navigate` 要 `IsInMainFrame()` 的根本原因在 API 契约：
[docs/api/web-contents.md:358](../../../electron/docs/api/web-contents.md#L358) 的标题就是
「Emitted when a user or the page wants to start navigation on the **main frame**」，
而 [web-contents.md:428](../../../electron/docs/api/web-contents.md#L428) 明确写
「Unlike `will-navigate`, `will-frame-navigate` is fired when the main frame or **any of its subframes** attempts to navigate」。
两个事件是**互补**关系，不是包含关系。

### 3.5 `<webview>`：为什么必须 JS + C++ 两侧协作

`<webview>` 不是一个普通 DOM 元素 —— 它要在**渲染进程里长得像 DOM**，在**主进程里长得像
一个独立的 WebContents**。这两件事分属两个进程、两套语言，所以天然是双轨。

#### (a) 渲染进程侧：自定义元素 + 一条 IPC

```
lib/webview/init.ts:10            webview bundle 里调 webViewInit(getWebPreference('webviewTag'), ...)
  → lib/renderer/web-view/web-view-init.ts:7   webViewInit()
      → web-view-element.ts:112                setupWebView()（等 readystatechange 后注册）
          → web-view-element.ts:88             registerWebViewElement()
              → customElements.define('webview', WebViewElement)
```

元素被挂到 DOM 时 `connectedCallback` 注册事件监听（[web-view-element.ts:57](../../../electron/lib/renderer/web-view/web-view-element.ts#L57)），
`src` 属性被 parse 后触发建 guest：

```
web-view-impl.ts:106  createGuest()
  → guest-view-internal.ts:24   createGuest(iframe, elementInstanceId, params)
      → ipcRendererInternal.invoke(GUEST_VIEW_MANAGER_CREATE_AND_ATTACH_GUEST,
                                   embedderFrame.frameToken, ...)   ← 第 40 行
```

注意它先 `webFrame._findFrameByWindow(iframe.contentWindow)` 把 iframe 换成 **frame token**
（[guest-view-internal.ts:33](../../../electron/lib/renderer/web-view/guest-view-internal.ts#L33)）——
后面所有鉴权都基于这个 token。

#### (b) 主进程 JS 侧：`guest-view-manager.ts` 管身份与白名单

`guest-view-manager.ts` 是**唯一**接收这 5 个 IPC 的地方，核心是一张表 + 一套白名单：

- `const guestInstances = new Map<number, GuestInstance>();`（[第 36 行](../../../electron/lib/browser/guest-view-manager.ts#L36)），
  key 是 `guestInstanceId`（等于 `guest.id`），value 记 `elementInstanceId` / `embedder` / `embedderFrame` / `guest`。
- `createGuest`（[第 95 行](../../../electron/lib/browser/guest-view-manager.ts#L95)）的流程：
  `makeWebPreferences` → emit `will-attach-webview`（[113](../../../electron/lib/browser/guest-view-manager.ts#L113)，可被 preventDefault 否决）
  → `webContents.create({ type: 'webview', embedder })`（[118](../../../electron/lib/browser/guest-view-manager.ts#L118)，
  **这就是 3.2 里 `Type::kWebView` 那条分支的入口**）→ 登记 map → `webViewManager.addGuest`（[221](../../../electron/lib/browser/guest-view-manager.ts#L221)）
  → `guest.attachToIframe(embedder, embedderFrameToken)`（[222](../../../electron/lib/browser/guest-view-manager.ts#L222)）
  → `guest.setEmbedder(embedder)`（[217](../../../electron/lib/browser/guest-view-manager.ts#L217)）。
- 事件**回送**有两个方向：
  ① 通用的 32 个事件（[web-view-events.ts:1](../../../electron/lib/browser/web-view-events.ts#L1)）在一个循环里
  统一转发（[guest-view-manager.ts:170](../../../electron/lib/browser/guest-view-manager.ts#L170) 起的 `for`），
  通过 `embedder._sendInternal(\`${channel}-${guest.viewInstanceId}\`)`（[157](../../../electron/lib/browser/guest-view-manager.ts#L157)）
  发回渲染进程，渲染进程的 `registerEvents`（[guest-view-internal.ts:11](../../../electron/lib/renderer/web-view/guest-view-internal.ts#L11)）
  按 `${channel}-${viewInstanceId}` 收；
  ② `will-frame-navigate` 额外单独挂了一个处理器（[197](../../../electron/lib/browser/guest-view-manager.ts#L197)），
  把 `processId`/`routingId` 改名成 `frameProcessId`/`frameRoutingId` 再发。
- **鉴权**：`getGuestForFrame`（[379](../../../electron/lib/browser/guest-view-manager.ts#L379)）要求
  `guest.hostWebContents === event.sender` **且** `event.senderFrame === guestInstance.embedderFrame`，
  否则抛 `Access denied`。再加上 `makeSafeHandler`（[277](../../../electron/lib/browser/guest-view-manager.ts#L277)）的
  `event.type !== 'frame'` 早退 + `webviewTag` 偏好检查（`isWebViewTagEnabled`，[268](../../../electron/lib/browser/guest-view-manager.ts#L268)），
  三重保险。这是 `<webview>` 历史上被当成安全洞修过之后留下的形状。

#### (c) 主进程 C++ 侧：`WebViewManager` 是给 Chromium 看的

C++ 侧只有 51 行（[electron_api_web_view_manager.cc](../../../electron/shell/browser/api/electron_api_web_view_manager.cc)），
绑定名 `electron_browser_web_view_manager`（[第 51 行](../../../electron/shell/browser/api/electron_api_web_view_manager.cc#L51)，
注册在 [node_bindings.cc:101](../../../electron/shell/common/node_bindings.cc#L101)），
只导出两个方法：`addGuest`（[45](../../../electron/shell/browser/api/electron_api_web_view_manager.cc#L45)）、
`removeGuest`（[46](../../../electron/shell/browser/api/electron_api_web_view_manager.cc#L46)）。

真正存数据的类是 `WebViewManager`（[web_view_manager.h:14](../../../electron/shell/browser/web_view_manager.h#L14)），
它**继承 `content::BrowserPluginGuestManager`**，内部一张
`base::flat_map<int, WebContentsWithEmbedder>`（[web_view_manager.h:40](../../../electron/shell/browser/web_view_manager.h#L40)）。
`AddGuest` 就是一行插入（[web_view_manager.cc:16](../../../electron/shell/browser/web_view_manager.cc#L16)）。

**为什么非要有这一份 C++ 表**，三个理由都能指到代码：

1. **Chromium 要按接口查**。`content::BrowserContext::GetGuestManager()` 的返回值就是它 ——
   `ElectronBrowserContext::GetGuestManager()` 懒创建 `WebViewManager`
   （[electron_browser_context.cc:577](../../../electron/shell/browser/electron_browser_context.cc#L577)），
   而 `WebViewManager::GetWebViewManager(web_contents)` 反查时就是
   `context->GetGuestManager()` 加 `static_cast`（[web_view_manager.cc:41](../../../electron/shell/browser/web_view_manager.cc#L41)）。
   没有它，`AttachInnerWebContents`（[web_view_guest_delegate.cc:50](../../../electron/shell/browser/web_view_guest_delegate.cc#L50)）
   这类 Chromium 侧机制找不到 guest 集合。
2. **C++ 侧要按 embedder 遍历 guest**。`ForEachGuest`（[web_view_manager.cc:26](../../../electron/shell/browser/web_view_manager.cc#L26)）
   被两处用到：`SetOwnerWindow` 迁移时让所有 guest 跟着换窗
   （[cc:3839](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3839)），
   以及退出 HTML 全屏时让所有子 webview 一起退出
   （[cc:6650](../../../electron/shell/browser/api/electron_api_web_contents.cc#L6650)）。
   这两件事发生在 C++，JS 侧的 map 在那时可能已经不在了。
3. **JS 侧只持 id，不持所有权**。guest 的 `content::WebContents` 由 Chromium 的
   inner-contents 机制持有，`api::WebContents` 用 `native_lifecycle_->externally_owned_ = true`
   + `keep_alive_ = this` 表态（[cc:5597](../../../electron/shell/browser/api/electron_api_web_contents.cc#L5597)）。

#### (d) 五个 `GUEST_VIEW_MANAGER_*` channel 各做什么

定义在 [ipc-messages.ts:7-11](../../../electron/lib/common/ipc-messages.ts#L7)，
主进程处理器全在 `guest-view-manager.ts`：

| channel | 定义 | 主进程处理器 | 同步/异步 | 做什么 |
| --- | --- | --- | --- | --- |
| `GUEST_VIEW_MANAGER_CREATE_AND_ATTACH_GUEST` | [7](../../../electron/lib/common/ipc-messages.ts#L7) | [305](../../../electron/lib/browser/guest-view-manager.ts#L305)（`handleMessage`，第 306 行是 channel 常量） | 异步 invoke | **唯一会创建 guest 的**。入参 `(embedderFrameToken, elementInstanceId, params)`，返回 `guestInstanceId`；内部走 `will-attach-webview` → `webContents.create` → `addGuest` → `attachToIframe` |
| `GUEST_VIEW_MANAGER_DETACH_GUEST` | [8](../../../electron/lib/common/ipc-messages.ts#L8) | [312](../../../electron/lib/browser/guest-view-manager.ts#L312)（`handleMessageSync`） | 同步 | 摘掉 embedder↔guest 关系；guest 已被 DOM 拆除时静默返回（`!guestInstances.has` 早退，注释解释了为什么） |
| `GUEST_VIEW_MANAGER_CALL` | [9](../../../electron/lib/common/ipc-messages.ts#L9) | [321](../../../electron/lib/browser/guest-view-manager.ts#L321)（异步）+ [333](../../../electron/lib/browser/guest-view-manager.ts#L333)（同步），**同一 channel 名** | 双份 | 在 guest 上调方法。异步只允许 `asyncMethods`（12 条），同步只允许 `syncMethods`（运行时 54 条）；histor 方法被重定向到 `navigationHistory`（341-347 行） |
| `GUEST_VIEW_MANAGER_PROPERTY_GET` | [10](../../../electron/lib/common/ipc-messages.ts#L10) | [354](../../../electron/lib/browser/guest-view-manager.ts#L354) | 同步 | 读 `properties` 白名单（6 条：`audioMuted`/`userAgent`/`zoomLevel`/`zoomFactor`/`zoomMode`/`frameRate`，[web-view-methods.ts:63](../../../electron/lib/common/web-view-methods.ts#L63)） |
| `GUEST_VIEW_MANAGER_PROPERTY_SET` | [11](../../../electron/lib/common/ipc-messages.ts#L11) | [366](../../../electron/lib/browser/guest-view-manager.ts#L366) | 同步 | 同上，只写这 6 个 |

白名单本身在 [web-view-methods.ts](../../../electron/lib/common/web-view-methods.ts)：
`syncMethods` 字面量 46 条 + spread 进 8 条 `navigationHistorySyncMethods` = 运行时 54 条
（[第 13 行](../../../electron/lib/common/web-view-methods.ts#L13)、[第 60 行](../../../electron/lib/common/web-view-methods.ts#L60) 是 `...navigationHistorySyncMethods`），
`asyncMethods` 12 条（[第 65 行](../../../electron/lib/common/web-view-methods.ts#L65)），
`properties` 6 条。**白名单是 `<webview>` 能调什么 API 的唯一真相**：不在名单里的方法
连 `Invalid method: xxx` 都不会出现在页面上 —— 直接抛错（`throw new Error`，325-327 行）。

另外还有一个**反方向**的 channel，不属于 manager：
`GUEST_VIEW_INTERNAL_DISPATCH_EVENT`（[ipc-messages.ts:5](../../../electron/lib/common/ipc-messages.ts#L5)），
主进程 → 渲染进程，事件名后缀 `-${viewInstanceId}` 做隔离（[guest-view-manager.ts:157](../../../electron/lib/browser/guest-view-manager.ts#L157)）。

#### (e) 挂载的最后一跳：`AttachInnerWebContents`

`guest.attachToIframe(...)`（JS）→ `WebContents::AttachToIframe`（[cc:5581](../../../electron/shell/browser/api/electron_api_web_contents.cc#L5581)）：
把字符串 token 反序列化成 `blink::LocalFrameToken`（5585-5591），设 `externally_owned_ = true`，
然后调 `guest_delegate_->AttachToIframe`（[5599](../../../electron/shell/browser/api/electron_api_web_contents.cc#L5599)）。
delegate 里（[web_view_guest_delegate.cc:31](../../../electron/shell/browser/web_view_guest_delegate.cc#L31)）：
校验 embedder frame 属于同一个 WebContents（`DCHECK_EQ`，44-46 行）→
`embedder_web_contents->AttachInnerWebContents(...)`（[50](../../../electron/shell/browser/web_view_guest_delegate.cc#L50)）→
同步 zoom controller → `api_web_contents_->Emit("did-attach")`（[67](../../../electron/shell/browser/web_view_guest_delegate.cc#L67)）。

JS 侧 `guest.once('did-attach')`（[140](../../../electron/lib/browser/guest-view-manager.ts#L140)）收到后
才 `loadURL(params.src)` 并发 `did-attach-webview`（[152](../../../electron/lib/browser/guest-view-manager.ts#L152)）。
**这就是「`<webview src>` 什么时候才开始加载」的答案**：不是 DOM 挂载时，
而是 Chromium 的 inner-contents 附着完成之后。

### 3.6 `executeJavaScript` 与 `sendInputEvent`：一条走 V8，一条走 input

两者都是「让页面做点什么」，但**在 browser 侧的终点完全不同**。

#### (a) `executeJavaScript`：Mojo → renderer → Blink 脚本执行

| 跳 | 位置 | 说明 |
| ---: | --- | --- |
| 1 | [web-contents.ts:56](../../../electron/lib/browser/api/web-contents.ts#L56) | JS 包装：`await waitTillCanExecuteJavaScript(this)` |
| 2 | [web-contents.ts:44](../../../electron/lib/browser/api/web-contents.ts#L44) → [48](../../../electron/lib/browser/api/web-contents.ts#L48) | 若已在加载则挂一次性 `did-stop-loading` 监听等它跑完 —— **这是 JS 层的等待，不是 C++ 的** |
| 3 | [web-contents.ts:58](../../../electron/lib/browser/api/web-contents.ts#L58) | `this._executeJavaScript(0, [{ code: String(code) }], !!hasUserGesture)` |
| 4 | [cc:6825](../../../electron/shell/browser/api/electron_api_web_contents.cc#L6825) | 注册名 `_executeJavaScript` → `ExecuteJavaScriptInRenderer` |
| 5 | [cc:6128](../../../electron/shell/browser/api/electron_api_web_contents.cc#L6128) | 把 `{code,url}` 转成 `std::vector<mojom::ScriptSourcePtr>` |
| 6 | [cc:6095](../../../electron/shell/browser/api/electron_api_web_contents.cc#L6095) | `MainFrameRenderer()` 取主帧的 `mojom::ElectronFrame*` |
| 7 | [cc:6158](../../../electron/shell/browser/api/electron_api_web_contents.cc#L6158) | 若有 `hasUserGesture`，先在 browser 侧 `UpdateUserActivationState(...)`（注释解释：避免脚本自己的 Mojo 请求先到而因缺少 user activation 被拒） |
| 8 | [cc:6162](../../../electron/shell/browser/api/electron_api_web_contents.cc#L6162) | `renderer->ExecuteJavaScript(world_id, sources, has_user_gesture, BindPromiseToReply(...))` |
| 9 | [api.mojom:59](../../../electron/shell/common/api/api.mojom#L59) | `ElectronFrame.ExecuteJavaScript(world_id, sources, has_user_gesture) => (success, result, error)` |
| 10 | [electron_api_service_impl.cc:269](../../../electron/shell/renderer/electron_api_service_impl.cc#L269) | renderer 侧实现：`frame->RequestExecuteScript(...)`，`EvaluationTiming::kSynchronous`、`WantResultOption::kWantResult`、`PromiseResultOption::kAwait` |

**特征**：走 `mojom::ElectronFrame`（主进程 ↔ 单个 frame 的专用接口），
结果是 `SerializedValue` 回来，`world_id=0` 是主 world。
**不经过 input 管线，不产生 `before-input-event`，不受焦点影响。**

#### (b) `sendInputEvent`：直接注入 renderer 的 input 管线

| 跳 | 位置 | 说明 |
| ---: | --- | --- |
| 1 | [cc:6765](../../../electron/shell/browser/api/electron_api_web_contents.cc#L6765) | 注册名 `sendInputEvent` → `SendInputEvent` |
| 2 | [cc:5394](../../../electron/shell/browser/api/electron_api_web_contents.cc#L5394) | 取 `web_contents()->GetRenderWidgetHostView()`；拿不到就**静默 return**（5398-5399） |
| 3 | [cc:5406](../../../electron/shell/browser/api/electron_api_web_contents.cc#L5406) | `input_router->IsActive()` 为假则 `MakeActive()`（注释：导航后首帧前 input 被挂起，显式事件不该因此丢掉） |
| 4 | [cc:5416](../../../electron/shell/browser/api/electron_api_web_contents.cc#L5416) | 鼠标 → `rwh->ForwardMouseEvent(mouse_event)`；OSR 走 `GetOffScreenRenderWidgetHostView()->SendMouseEvent`（[5414](../../../electron/shell/browser/api/electron_api_web_contents.cc#L5414)） |
| 5 | [cc:5428](../../../electron/shell/browser/api/electron_api_web_contents.cc#L5428) | 键盘 → `ForwardKeyboardEvent`；为兼容把 `kKeyDown` 改写成 `kRawKeyDown`（[5427](../../../electron/shell/browser/api/electron_api_web_contents.cc#L5427)） |
| 6 | [cc:5443](../../../electron/shell/browser/api/electron_api_web_contents.cc#L5443) | 滚轮 → `ForwardWheelEvent`，且**补发一个 phaseEnded 合成事件**（5446-5452），因为 Chromium 对 wheel 有 phase DCHECK |
| 7 | [cc:5458](../../../electron/shell/browser/api/electron_api_web_contents.cc#L5458) | 都不是 → `ThrowException("Invalid event object")` |

**特征**：走 `content::RenderWidgetHost` 的 input 转发，**绕过 browser 侧一切输入逻辑**
（不经过 `PreHandleKeyboardEvent`，也就是不会触发 `before-input-event`），
直接以渲染进程「原生输入」的形态送达。所以：不发 `did-*`，无返回值，失败只有两种表现 ——
静默 return（无 view）或抛异常（对象不合法）。

#### (c) 差异汇总

| 维度 | `executeJavaScript` | `sendInputEvent` |
| --- | --- | --- |
| browser 侧终点 | `mojom::ElectronFrame`（IPC 到 renderer） | `content::RenderWidgetHost`（input 管线） |
| 目标粒度 | 主帧 + world（`world_id`） | 整个 RenderWidgetHost（不限帧） |
| 返回 | `Promise`（结果序列化回来） | 无（`void`） |
| 是否受加载状态影响 | 是，JS 层等 `did-stop-loading` | 否，只看 view 存不存在 |
| 失败表现 | promise reject / `Invalid 'code'`（6141 附近） | 静默 return 或 `Invalid event object` 异常 |
| 触发 `before-input-event` | 否 | **否**（两都不走 browser 输入链） |
| OSR 分支 | 无差别 | 鼠标/滚轮分叉到 `SendMouseEvent`/`SendMouseWheelEvent` |
| 典型用途 | 注入脚本、取页面数据 | 模拟点击/键盘（含 IME 之外的自动化） |

补一条对照：`insertCSS` 与 `executeJavaScript` 同族（也走 `mojom::ElectronFrame`，
[api.mojom:63](../../../electron/shell/common/api/api.mojom#L63)），但它返回的是 CSS key，
不是脚本结果 —— 这条差异解释了为什么 `insertCSS` 的 promise 里拿不到字符串。

### 3.7 OSR（`shell/browser/osr/`）：同一个 WebContents，不同的 view

规模：14 个文件 / 2,563 行（`wc -l shell/browser/osr/*.cc *.h *.mm`）。

#### (a) 差异只在两处：`Type` 与 `CreateParams.view`

- **类型**：`webPreferences.offscreen` 为真时 `type_ = Type::kOffScreen`
  （[cc:1766](../../../electron/shell/browser/api/electron_api_web_contents.cc#L1766)、[1769](../../../electron/shell/browser/api/electron_api_web_contents.cc#L1769)），
  判定函数就一行 `return type_ == Type::kOffScreen;`（[cc:5603](../../../electron/shell/browser/api/electron_api_web_contents.cc#L5603)）。
- **view**：普通路径只给 `browser_context`，OSR 路径额外塞 `params.view` / `params.delegate_view`
  = `new OffScreenWebContentsView(...)`（[cc:1845-1850](../../../electron/shell/browser/api/electron_api_web_contents.cc#L1844)），
  创建完再 `view->SetWebContents(...)`（[1854](../../../electron/shell/browser/api/electron_api_web_contents.cc#L1854)）。
  这个类（[osr_web_contents_view.h:34](../../../electron/shell/browser/osr/osr_web_contents_view.h#L34)）
  同时实现 `content::WebContentsView` 与 `content::RenderViewHostDelegateView`。

**没有原生窗口的 widget**，所以 `Focus()` / `Resize()` / `SetInitialFocus()` / `StoreFocus()` /
`RestoreFocus()` / `CreateView()` 全是空实现（[osr_web_contents_view.h:61-69](../../../electron/shell/browser/osr/osr_web_contents_view.h#L61)），
`GetNativeView()` 只能转发给 `native_window_`（[osr_web_contents_view.cc:86](../../../electron/shell/browser/osr/osr_web_contents_view.cc#L86)），
没窗口时为 null。

#### (b) 像素怎么出来

普通窗口靠 `views::Widget` 直接把 compositor 的帧贴到窗口；OSR 必须**主动抓帧**：

```
GPU/renderer 的 frame sink
  → OffScreenVideoConsumer（osr_video_consumer.cc）
      → 回调 → OffScreenRenderWidgetHostView（osr_render_widget_host_view.h:55）
          → OffScreenWebContentsView::callback_
              → WebContents::OnPaint(...)          cc:5607
                  → EmitWithoutEvent("paint", ...)  cc:5625
```

`OnPaint` 里有个分支：`offscreen_use_shared_texture_` 为真时把 `tex` 塞进事件对象的
`texture` 字段（[cc:5620](../../../electron/shell/browser/api/electron_api_web_contents.cc#L5620)），
否则只给 `dirty_rect` + `gfx::Image`。走 GPU 共享纹理的完整一生
（含 handle 跨进程、`release` 语义、为什么不能缓存 texture）在
[README.md](../../../electron/shell/browser/osr/README.md) 里有官方说明，此处不重复。

#### (c) 只有 OSR 才有效的方法

`StartPainting`（[cc:5630](../../../electron/shell/browser/api/electron_api_web_contents.cc#L5630)）、
`StopPainting`、`IsPainting`、`SetFrameRate`（[cc:5647](../../../electron/shell/browser/api/electron_api_web_contents.cc#L5647)）、
`GetFrameRate`、`Invalidate`（[cc:5658](../../../electron/shell/browser/api/electron_api_web_contents.cc#L5658)）
全部通过 `GetOffScreenWebContentsView()` 取 view —— 而该函数在非 OSR 上返回 `nullptr`：

```cpp
// electron_api_web_contents_impl.cc:31
OffScreenWebContentsView* WebContents::GetOffScreenWebContentsView() const {
  if (IsOffScreen()) { ... return static_cast<OffScreenWebContentsView*>(impl->GetView()); }
  else { return nullptr; }
}
```

所以对普通窗口调 `setFrameRate(30)` 是**静默无效**（不是报错）。`Invalidate` 是唯一有回退的：
非 OSR 时改调 `owner_window()->Invalidate()`（[cc:5664](../../../electron/shell/browser/api/electron_api_web_contents.cc#L5660) 起）。

#### (d) 与普通窗口的差异清单

| 维度 | 普通 `BrowserWindow` | OSR |
| --- | --- | --- |
| `CreateParams.view` | 不设（用 Chromium 默认） | `OffScreenWebContentsView` |
| 窗口边框 | 按 `frame` 选项 | **强制 frameless**：[electron_api_base_window.cc:147](../../../electron/shell/browser/api/electron_api_base_window.cc#L147) `Set(kFrame, false)` |
| 像素到达 JS | 无（走屏幕） | `paint` 事件（`dirty_rect` + `Image`，可选 `texture`） |
| 鼠标输入 | `rwh->ForwardMouseEvent` | `GetOffScreenRenderWidgetHostView()->SendMouseEvent`（[cc:5414](../../../electron/shell/browser/api/electron_api_web_contents.cc#L5414)） |
| 滚轮输入 | `ForwardWheelEvent` | `SendMouseWheelEvent`（[cc:5435](../../../electron/shell/browser/api/electron_api_web_contents.cc#L5435)） |
| `startPainting`/`setFrameRate` | 静默无效 | 生效 |
| `invalidate()` | 转发给原生窗口 | 转发给 OSR RWHV |
| 新窗口继承 | `MaybeOverrideCreateParamsForNewWindow` 什么都不做 | 给子窗口挂 OSR view，但**先给 `base::DoNothing()`**（[cc:2329](../../../electron/shell/browser/api/electron_api_web_contents.cc#L2329)），真正的回调在 `AddNewContents` 里 rebind（[cc:2371](../../../electron/shell/browser/api/electron_api_web_contents.cc#L2371)） |
| 键盘事件 | 走 `HandleKeyboardEvent` → 原生窗口 | 同样走，但 `owner_window()` 存在时由窗口处理（[cc:2620](../../../electron/shell/browser/api/electron_api_web_contents.cc#L2620)） |
| guest（`<webview>`） | embedder 普通 → 普通 guest | embedder 是 OSR → **也给 guest 挂 OSR view**（[cc:1821](../../../electron/shell/browser/api/electron_api_web_contents.cc#L1821) 起） |

---

## 4. 分层、四条 Create 分支、三个导航事件与双轨 guest 的横向对比

### 4.1 wrapper vs peer：谁该有什么

| 职责 | `api::WebContents`（wrapper） | `WebContents::NativeLifecycle`（peer） |
| --- | --- | --- |
| JS 身份（`id`、方法表、事件） | ✅ 全部 | ❌ |
| `content::WebContentsObserver` 回调 | ❌ | ✅（首个基类就是它，[cc:970](../../../electron/shell/browser/api/electron_api_web_contents.cc#L970)） |
| `content::WebContentsDelegate` 虚函数 | 类继承里有（h:133），但**没注册** | ✅ `SetDelegate` 注册（[cc:2037](../../../electron/shell/browser/api/electron_api_web_contents.cc#L2037)） |
| 持有 `InspectableWebContents` | ❌（只有访问器 [cc:2068](../../../electron/shell/browser/api/electron_api_web_contents.cc#L2068)） | ✅ |
| 持有 `WebViewGuestDelegate` | ❌ | ✅ |
| GC 回收时机 | cppgc 决定 | 析构时 `DeleteSoon` 推迟（[cc:2070](../../../electron/shell/browser/api/electron_api_web_contents.cc#L2070)） |
| 显式销毁 | `Destroy()` 延迟 / `DestroyNow()` 同步（[cc:2140](../../../electron/shell/browser/api/electron_api_web_contents.cc#L2140) / [2155](../../../electron/shell/browser/api/electron_api_web_contents.cc#L2155)） | `DisposeNative()`（[cc:1609](../../../electron/shell/browser/api/electron_api_web_contents.cc#L1609)） |

一句话记法：**`api::` 是脸，`NativeLifecycle` 是身体；Chromium 只认识身体。**

### 4.2 四条 `content::WebContents::Create` 分支

| # | 行号 | 触发条件 | `CreateParams` 关键字段 | 后续 |
| ---: | --- | --- | --- | --- |
| 1 | [1830](../../../electron/shell/browser/api/electron_api_web_contents.cc#L1830) | `is_guest()` 且 embedder 是 OSR | `site_instance`（`chrome-guest://fake-host`，[1815](../../../electron/shell/browser/api/electron_api_web_contents.cc#L1815)）+ `guest_delegate` + `view`/`delegate_view` | `view->SetWebContents`（1831） |
| 2 | [1833](../../../electron/shell/browser/api/electron_api_web_contents.cc#L1833) | `is_guest()` 且 embedder 普通 | `site_instance` + `guest_delegate`，**无自定义 view** | 无 |
| 3 | [1853](../../../electron/shell/browser/api/electron_api_web_contents.cc#L1853) | `IsOffScreen()` | `view`/`delegate_view` = `OffScreenWebContentsView` | `view->SetWebContents`（1854） |
| 4 | [1862](../../../electron/shell/browser/api/electron_api_web_contents.cc#L1862) | **其余（`new BrowserWindow()` 走这条）** | `initially_hidden` + `enable_wake_locks` + `spare_renderer_compatible` 临时开关 | 无 |

任务书把「两条分支」记成 1830/1833 —— 那两条都是 **guest** 分支。
普通窗口是第 4 条（1862），这可以通过 3.2 第 8 跳的路径反推：
`new BrowserWindow()` 传的 prefs 里 `type` 不是 `webview`、`offscreen` 也没开，
所以 `is_guest()`（h:362 的 `type_ == Type::kWebView`）与 `IsOffScreen()` 都为假。

`CreateParams` 的组装还有个细节值得记：**只有普通分支会动 `spare_renderer_compatible`**
（[cc:1859-1861](../../../electron/shell/browser/api/electron_api_web_contents.cc#L1859) 的 `base::AutoReset`），
它决定这个 contents 能不能复用 Chromium 的 spare renderer。OSR 与 guest 都不参与。

### 4.3 三个导航事件与它们的 `did-*` 对照

| 事件 | emit 点 | 何时发 | 帧范围 | 每个 hop | 可 `preventDefault` |
| --- | --- | --- | --- | --- | --- |
| `will-frame-navigate` | throttle:[56](../../../electron/shell/browser/electron_navigation_throttle.cc#L56) | renderer 发起 | **任何帧** | 1 次（每个导航起点） | ✅ → `CANCEL` |
| `will-navigate` | throttle:[60](../../../electron/shell/browser/electron_navigation_throttle.cc#L60) | renderer 发起 | **仅主帧** | 1 次 | ✅ → `CANCEL` |
| `will-redirect` | throttle:[82](../../../electron/shell/browser/electron_navigation_throttle.cc#L82) | **任何来源** | **任何帧** | **每个 3xx hop 各 1 次** | ✅ → `CANCEL` |
| `did-start-navigation` | cc:[3495](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3495) | 任何 | 任何帧 | 1 次 | ❌（已发生） |
| `did-redirect-navigation` | cc:[3501](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3501) | 任何 | 任何帧 | 每个 hop | ❌ |
| `did-frame-navigate` | cc:[3642](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3642) | 任何 | 任何帧 | commit 时 1 次 | ❌ |
| `did-navigate` | cc:[3648](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3648) | 任何 | 仅主帧 | commit 时 1 次 | ❌ |
| `did-navigate-in-page` | cc:[3631](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3631) | 任何 | 任何帧 | 同文档导航 | ❌ |

**三条判据记住就能推**：
① `will-*` 全在 throttle（在 `shell/browser/electron_navigation_throttle.cc`，不在 web_contents.cc）；
② `did-*` 全在 observer 回调链；
③ 「帧范围」在 `will-navigate` / `did-navigate` 上都是**仅主帧**，其余不限。

### 4.4 `<webview>` 双轨职责矩阵

| 职责 | JS 侧（`guest-view-manager.ts`） | C++ 侧（`WebViewManager`） |
| --- | --- | --- |
| 存 `guestInstanceId → (embedder, elementInstanceId, frame)` | ✅ `guestInstances`（[36](../../../electron/lib/browser/guest-view-manager.ts#L36)） | ✅ 也存一份（[web_view_manager.cc:16](../../../electron/shell/browser/web_view_manager.cc#L16)） |
| 鉴权（哪个 frame 能操作这个 guest） | ✅ `getGuestForFrame`（[379](../../../electron/lib/browser/guest-view-manager.ts#L379)）+ `makeSafeHandler`（[277](../../../electron/lib/browser/guest-view-manager.ts#L277)） | ❌（只按 id 存，鉴权不在 C++） |
| API 白名单（能调什么方法/属性） | ✅ [web-view-methods.ts](../../../electron/lib/common/web-view-methods.ts) | ❌ |
| 让 Chromium 认这个 guest | ❌ | ✅ 实现 `BrowserPluginGuestManager`（[web_view_manager.h:14](../../../electron/shell/browser/web_view_manager.h#L14)） |
| C++ 侧遍历 guest（换窗/全屏） | ❌ | ✅ `ForEachGuest`（[web_view_manager.cc:26](../../../electron/shell/browser/web_view_manager.cc#L26)） |
| guest 生命周期 | ❌（只持 id 与 JS 引用） | ✅ `externally_owned_ = true` + `keep_alive_`（[cc:5597](../../../electron/shell/browser/api/electron_api_web_contents.cc#L5597)） |
| 事件回送渲染进程 | ✅ 通用循环（[170](../../../electron/lib/browser/guest-view-manager.ts#L170)）+ 特殊（[197](../../../electron/lib/browser/guest-view-manager.ts#L197)） | ❌ |

**一句话**：JS 侧管「谁能做什么」，C++ 侧管「Chromium 怎么看待它」。
两边的 map 靠 `addGuest`（[221](../../../electron/lib/browser/guest-view-manager.ts#L221)）/
`removeGuest`（[237](../../../electron/lib/browser/guest-view-manager.ts#L237)）保持同步，
**这是唯一的一致性约束点**：漏调 `addGuest`，`<webview>` 能显示但换窗/全屏时不会跟着走；
漏调 `removeGuest`，会留下悬挂的 C++ 指针（`ForEachGuest` 里用 `web_contents &&` 兜了一层，
但那是防御不是设计）。

### 4.5 三条「browser → renderer」的路

| 路 | 入口 | 通道 | 用来做什么 |
| --- | --- | --- | --- |
| 脚本执行 | `ExecuteJavaScriptInRenderer`（[cc:6128](../../../electron/shell/browser/api/electron_api_web_contents.cc#L6128)） | `mojom::ElectronFrame::ExecuteJavaScript`（[api.mojom:59](../../../electron/shell/common/api/api.mojom#L59)） | 注入脚本 / 取返回值 |
| 输入注入 | `SendInputEvent`（[cc:5394](../../../electron/shell/browser/api/electron_api_web_contents.cc#L5394)） | `content::RenderWidgetHost::Forward*Event` | 模拟鼠标键盘滚轮 |
| IPC 消息 | `WebContents::Send`（[cc:6056](../../../electron/shell/browser/api/electron_api_web_contents.cc#L6056)） | `mojom::ElectronRenderer`（FLOW-06 的接口） | `webContents.send(channel, ...)` |

`_sendInternal`（[cc:6843](../../../electron/shell/browser/api/electron_api_web_contents.cc#L6843)）是第三条路的私有变体，
`<webview>` 的事件回送就走它（[guest-view-manager.ts:157](../../../electron/lib/browser/guest-view-manager.ts#L157)）。

### 4.6 「尺寸/可见性」的三个来源

容易混淆，单独列：

| 概念 | 谁提供 | 读法 |
| --- | --- | --- |
| `GetContainerBounds()` | `content::WebContentsView` | 普通：`InspectableWebContentsView` 的 bounds；OSR：`native_window_` 的 size（[osr_web_contents_view.cc:86](../../../electron/shell/browser/osr/osr_web_contents_view.cc#L86) 同一来源） |
| `SetContentsBounds` | `content::WebContentsDelegate` | wrapper [cc:2559](../../../electron/shell/browser/api/electron_api_web_contents.cc#L2559)，转给 peer 里的 `contents->SetContentsBounds`（[cc:1042](../../../electron/shell/browser/api/electron_api_web_contents.cc#L1042)） |
| 新 render view 的初始尺寸 | `WebContents::GetSizeForNewRenderView` | OSR 用 owner window 的 size，其余返回空（[cc:5670](../../../electron/shell/browser/api/electron_api_web_contents.cc#L5670)） |

---

## 5. 排查手段

### 5.1 按现象索引

| 现象 | 先看 | 说明 |
| --- | --- | --- |
| `will-navigate` 完全不触发 | throttle [42](../../../electron/shell/browser/electron_navigation_throttle.cc#L42) | 程序化导航（`loadURL`/`back`/首次导航）被 gate ② 挡掉；要点链接或用 `executeJavaScript` 改 `location` |
| `will-navigate` 只在主帧触发，iframe 里没反应 | throttle [59](../../../electron/shell/browser/electron_navigation_throttle.cc#L59) | 设计如此，子帧用 `will-frame-navigate` |
| `will-navigate` 里 `await` 之后 `preventDefault()` 无效 | cc [3409](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3409) | 返回值是同步读 bool，异步已太晚 |
| `will-redirect` 发了多次 | throttle [82](../../../electron/shell/browser/electron_navigation_throttle.cc#L82) | 每个 3xx hop 一次；A→B→C 会发两次 |
| `chrome://` 页面里的链接不触发 `will-navigate` | throttle [47-53](../../../electron/shell/browser/electron_navigation_throttle.cc#L47) | WebUI 例外修正没生效（`GetPrimaryMainFrame()->web_ui()` 为空） |
| `did-finish-load` 不触发，但页面画出来了 | cc [3294](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3294) | 只对**主帧**发；子帧只有 `did-frame-finish-load` |
| `loadURL()` 立刻 reject，没有任何请求 | cc [4111](../../../electron/shell/browser/api/electron_api_web_contents.cc#L4111) / [4160](../../../electron/shell/browser/api/electron_api_web_contents.cc#L4160) | URL 非法，或 `!is_safe_to_delete_`（正在导航中被重入） |
| `did-fail-load` 只来了 `ERR_ABORTED` 却又没有错误页 | cc [3674](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3674) | `ERR_ABORTED` 被显式跳过；看 `did-fail-provisional-load` |
| 在 `did-stop-loading` 里 `loadURL` 偶发白屏/丢导航 | cc [3352](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3352) | 渲染进程正在拆时导航被 post 到下一个 task；不是 bug |
| `executeJavaScript` 一直不返回 | [web-contents.ts:44](../../../electron/lib/browser/api/web-contents.ts#L44) | 它等 `did-stop-loading`；若页面从未停止加载（长轮询/一直 pending），promise 就悬着。用 `_executeJavaScript` 或等 `dom-ready` |
| `executeJavaScript` 报 `Invalid 'code'` | cc [6142](../../../electron/shell/browser/api/electron_api_web_contents.cc#L6141) | `sources[i].code` 取不到（传了 `{}` 而不是 `{code}`） |
| `sendInputEvent` 毫无反应 | cc [5398](../../../electron/shell/browser/api/electron_api_web_contents.cc#L5398) | `GetRenderWidgetHostView()` 为空（contents 还没 attach / 已 destroyed），静默 return，不报错 |
| `sendInputEvent` 报 `Invalid event object` | cc [5458](../../../electron/shell/browser/api/electron_api_web_contents.cc#L5458) | `type` 不在 mouse/keyboard/wheel 三类，或字段类型不对 |
| `sendInputEvent` 滚轮只滚一点 | cc [5446](../../../electron/shell/browser/api/electron_api_web_contents.cc#L5446) | 它自己补发 phaseEnded；连续调用时你自己的 phase 会被覆盖 |
| `<webview>` 建不出来 / `Invalid guestInstanceId` | [guest-view-manager.ts:379](../../../electron/lib/browser/guest-view-manager.ts#L379) | guest 已 detach，或 IPC 来自非 embedderFrame（`Access denied`） |
| `<webview>` 上某个方法报 `Invalid method: xxx` | [web-view-methods.ts:13](../../../electron/lib/common/web-view-methods.ts#L13) | 不在白名单；`<webview>` 只暴露 `syncMethods`/`asyncMethods` 里的方法 |
| `<webview>` 能显示但换窗后不跟着走 | [guest-view-manager.ts:221](../../../electron/lib/browser/guest-view-manager.ts#L221) | `webViewManager.addGuest` 没跑到（`will-attach-webview` 被 preventDefault 是最常见原因） |
| 对普通窗口 `setFrameRate`/`startPainting` 无效 | cc [5631](../../../electron/shell/browser/api/electron_api_web_contents.cc#L5631) | `GetOffScreenWebContentsView()` 返回 null；这些 API 只对 OSR 有意义 |
| OSR `paint` 里 `texture` 是 `undefined` | cc [5620](../../../electron/shell/browser/api/electron_api_web_contents.cc#L5620) | 没开 `webPreferences.offscreen.useSharedTexture` |
| OSR 窗口有边框 | [electron_api_base_window.cc:147](../../../electron/shell/browser/api/electron_api_base_window.cc#L147) | offscreen 被强制 `frame: false`，传了也没用 |
| `webContents.fromId()` 拿不到对象 | cc [7111](../../../electron/shell/browser/api/electron_api_web_contents.cc#L7111) | 全局表是 `WeakPersistent`（[cc:766](../../../electron/shell/browser/api/electron_api_web_contents.cc#L766)），JS 侧没有引用时已被回收 |
| 想在 `web-contents-created` 里就 `openDevTools()` | cc [1754](../../../electron/shell/browser/api/electron_api_web_contents.cc#L1754) | 此时还没有 owner window；`kOwnedByWindow` 标记就是为了让它**等**（[electron_api_browser_window.cc:72](../../../electron/shell/browser/api/electron_api_browser_window.cc#L72)） |

### 5.2 只读排查命令（禁用 `npx`，见仓库 `CLAUDE.md`）

```bash
cd /home/edwin/SourceCode/electron

# 1) 确认 will-* 三个事件不在 web_contents.cc（本文件核心结论）
grep -n 'will-navigate\|will-redirect\|will-frame-navigate' shell/browser/electron_navigation_throttle.cc
grep -c 'will-navigate\|will-redirect' shell/browser/api/electron_api_web_contents.cc   # 应为 0

# 2) 列出某个 WebContents 方法的所有出现位置（声明/实现/注册）
grep -n 'LoadURL\b' shell/browser/api/electron_api_web_contents.{h,cc}

# 3) 看某条 content 回调是怎么被转发的（observer → wrapper）
grep -n 'DidFinishLoad\|DidFailLoad\|DidStopLoading' shell/browser/api/electron_api_web_contents.cc

# 4) 四条 Create 分支各自的条件（一次性看清）
sed -n '1810,1863p' shell/browser/api/electron_api_web_contents.cc

# 5) 方法注册表里有没有漏（C++ 有实现但没 SetMethod）
grep -n 'SetMethod<&WebContents::' shell/browser/api/electron_api_web_contents.cc | wc -l   # 134

# 6) <webview> 的白名单到底有多大
grep -c "^  '" lib/common/web-view-methods.ts
grep -n 'GUEST_VIEW_MANAGER' lib/common/ipc-messages.ts lib/browser/guest-view-manager.ts

# 7) 导航事件顺序的「官方断言」（比读代码快）
sed -n '1329,1386p' spec/api-browser-window.spec.ts

# 8) 文档自检（本项目的两个校验脚本）
cd /home/edwin/SourceCode/source_learn/electron
python3 plan/verify_anchors.py --doc 05
python3 plan/verify_structure.py --doc 05
```

---

## 6. 与其他流程的衔接

| 衔接点 | 上游/下游 | 说明 |
| --- | --- | --- |
| `H-WEB-CONTENTS`（本文 → FLOW-04/06/07，广播） | 本文产出 `api::WebContents` 的完整语义：`Type` 六态、`id` 注册表、事件面、`_init` 之后 JS 可用的东西 | FLOW-04 用它解释 `BrowserWindow.webContents` 怎么来（本文 3.2 第 11 跳）；FLOW-06 用它解释 `event.sender` / `webContents.send`（本文 4.5 第三条路）；FLOW-07 用它解释 `<webview>` 内部页面为何是独立 contents（本文 3.5） |
| `H-BROWSER-CONTEXT`（FLOW-03 → 本文，一对一） | 本文**消费** `ElectronBrowserContext`：3.2 第 8 跳用 `session->browser_context()` 拿它（[cc:1807](../../../electron/shell/browser/api/electron_api_web_contents.cc#L1807)）、4.2 四条分支都拿它当 `CreateParams` 的第一参、3.5(c) 用 `GetGuestManager()`（[electron_browser_context.cc:577](../../../electron/shell/browser/electron_browser_context.cc#L577)）拿 `WebViewManager` | partition/session 的语义、`BrowserContext` 里还存了什么，见 [FLOW-03](./03-main-api-app-session.md)。本文只当它是「profile 宿主 + guest manager 宿主」 |
| `H-NATIVE-WINDOW`（FLOW-04 → 本文，一对一） | 本文**消费** `NativeWindow`：3.2 第 4 跳的 `NativeWindow::Create`、`SetOwnerWindow`（[cc:3796](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3796)）把窗口挂到 contents 上、OSR 的 `GetNativeView` 转发 | `NativeWindow` 家族、`InspectableWebContentsView` 怎么贴进 `views::Widget`，见 [FLOW-04](./04-window-ui.md)。本文只用到「contents 需要 owner window」这一点 |
| `H-BINDING-TABLE`（FLOW-02 → 本文，广播） | 本文涉及 4 个绑定名：`electron_browser_web_contents`（[node_bindings.cc:98](../../../electron/shell/common/node_bindings.cc#L98)）、`electron_browser_web_contents_view`（[99](../../../electron/shell/common/node_bindings.cc#L99)）、`electron_browser_web_view_manager`（[101](../../../electron/shell/common/node_bindings.cc#L101)）、`electron_browser_window`（[102](../../../electron/shell/common/node_bindings.cc#L102)） | 宏展开、`_linkedBinding` 解析、`module-list` 包装机制见 [FLOW-02](./02-native-js-bridge.md)。本文只引用名字 |
| `H-MAIN-PARTS`（FLOW-01 → 本文，广播） | `webContents` 依赖 `app` 已 ready（[electron_api_browser_window.cc:369](../../../electron/shell/browser/api/electron_api_browser_window.cc#L369) 会抛 `Cannot create BrowserWindow before app is ready`）、依赖 `browser_init` bundle 已跑完（否则 `_init` 不存在） | 「ready 什么时候发」见 [FLOW-01](./01-boot-sequence.md) |
| `H-SESSION`（FLOW-03 → 本文，广播） | 3.2 第 8 跳的 1800-1805 行：`options.session` → `options.partition` → 默认 session 三选一 | 三种来源的语义见 FLOW-03 |
| FLOW-06 IPC | `<webview>` 的 5 个 `GUEST_VIEW_MANAGER_*` 走的是 `ipcMainInternal` / `handleSync`（[ipc-main-internal-utils.ts:5](../../../electron/lib/browser/ipc-main-internal-utils.ts#L5)），**不是** `ipcMain` | 为什么内部 channel 不暴露给用户、`_sendInternal` 怎么落地，见 [FLOW-06](./06-process-model-ipc.md) 第 4 节 |
| FLOW-07 渲染进程 | 3.5(a) 的 `<webview>` 元素注册在渲染进程；3.6(a) 的脚本执行最终在渲染进程的 Blink 里跑 | `webview_bundle` 怎么被加载、`allowGuestViewElementDefinition` 为什么要特殊 scope、preload/contextBridge，见 FLOW-07（`07-renderer-preload.md`，本轮未产出） |
| FLOW-08 构建 | `<webview>` 的 JS 侧（`lib/webview/init.ts`、`lib/renderer/web-view/*`）被打进 `webview_bundle` / `renderer_init`，改它必须重建二进制 | bundle 打包与 js2c 见 [FLOW-08](./08-build-patches.md) |
| 与 [00-overview](./00-overview.md) 的关系 | 00 的第 3.0 节把「页面内容与导航」标为第 10 步、指向本文；本文 3.2 把它展开成 11 跳，并修正了 00 里「两条 Create 分支」以外的口径 | 00 是路由文档，不重复本文论证 |

---

## 7. 锚点表

| 符号 | 文件:行号 | 作用 |
| --- | --- | --- |
| `class WebContents final` | [electron_api_web_contents.h:129](../../../electron/shell/browser/api/electron_api_web_contents.h#L129) | JS 可见的 webContents 包装类（本文 entry anchor） |
| `enum class Type` | [electron_api_web_contents.h:140](../../../electron/shell/browser/api/electron_api_web_contents.h#L140) | 六种类型：backgroundPage/window/browserView/remote/webview/offscreen |
| `is_guest` | [electron_api_web_contents.h:362](../../../electron/shell/browser/api/electron_api_web_contents.h#L362) | `type_ == Type::kWebView`，四条 Create 分支的判据之一 |
| `EmitNavigationEvent` | [electron_api_web_contents.h:462](../../../electron/shell/browser/api/electron_api_web_contents.h#L462) | 声明：带 preventDefault 语义的事件发入口 |
| `GetOffScreenWebContentsView` | [electron_api_web_contents.h:805](../../../electron/shell/browser/api/electron_api_web_contents.h#L805) | OSR view 访问器声明（非 OSR 返回 null） |
| `WebContentsMap` | [electron_api_web_contents.cc:766](../../../electron/shell/browser/api/electron_api_web_contents.cc#L766) | 全局 id→wrapper 表，`WeakPersistent` |
| `GetAllWebContents` | [electron_api_web_contents.cc:768](../../../electron/shell/browser/api/electron_api_web_contents.cc#L768) | 上表的单例访问器 |
| `kElectronApiWebContentsKey` | [electron_api_web_contents.cc:822](../../../electron/shell/browser/api/electron_api_web_contents.cc#L822) | `content::WebContents*` → wrapper 的 UserData key |
| `NativeLifecycle` | [electron_api_web_contents.cc:968](../../../electron/shell/browser/api/electron_api_web_contents.cc#L968) | 真正的 observer/delegate（native peer） |
| `WebContentsObserver` | [electron_api_web_contents.cc:970](../../../electron/shell/browser/api/electron_api_web_contents.cc#L970) | peer 的首个基类，所有 `Did*` 回调从这来 |
| `WebContents`（remote 构造） | [electron_api_web_contents.cc:1666](../../../electron/shell/browser/api/electron_api_web_contents.cc#L1666) | 第 1 个构造函数：包装既有 contents，`Type::kRemote` |
| `WebContents`（take 构造） | [electron_api_web_contents.cc:1713](../../../electron/shell/browser/api/electron_api_web_contents.cc#L1713) | 第 2 个构造函数：接管 `unique_ptr`，`CreateAndTake` 用 |
| `WebContents`（options 构造） | [electron_api_web_contents.cc:1734](../../../electron/shell/browser/api/electron_api_web_contents.cc#L1734) | 第 3 个构造函数：`new BrowserWindow()` / `<webview>` 走这条 |
| `SetUserData` | [electron_api_web_contents.cc:2003](../../../electron/shell/browser/api/electron_api_web_contents.cc#L2003) | 把 wrapper 挂到 content 对象上，`From()` 的反查依据 |
| `content::WebContents::Create`（guest+OSR） | [electron_api_web_contents.cc:1830](../../../electron/shell/browser/api/electron_api_web_contents.cc#L1830) | Create 分支 1：guest 且 embedder 为 OSR |
| `content::WebContents::Create`（guest 普通） | [electron_api_web_contents.cc:1833](../../../electron/shell/browser/api/electron_api_web_contents.cc#L1833) | Create 分支 2：guest 且 embedder 普通 |
| `content::WebContents::Create`（OSR） | [electron_api_web_contents.cc:1853](../../../electron/shell/browser/api/electron_api_web_contents.cc#L1853) | Create 分支 3：OSR，挂 `OffScreenWebContentsView` |
| `CreateParams`（普通窗口） | [electron_api_web_contents.cc:1856](../../../electron/shell/browser/api/electron_api_web_contents.cc#L1856) | Create 分支 4 的参数组装（spare renderer + initially_hidden） |
| `WebContents::Create` | [electron_api_web_contents.cc:1862](../../../electron/shell/browser/api/electron_api_web_contents.cc#L1862) | **`new BrowserWindow()` 真正创建页面本体的那一行** |
| `InitWithSessionAndOptions` | [electron_api_web_contents.cc:1923](../../../electron/shell/browser/api/electron_api_web_contents.cc#L1923) | 收尾第一段：Observe + 语言/字体/光标偏好 + zoom + UA |
| `InitWithWebContents` | [electron_api_web_contents.cc:2033](../../../electron/shell/browser/api/electron_api_web_contents.cc#L2033) | 收尾第二段：`SetDelegate`、权限助手、InspectableWebContents |
| `SetDelegate` | [electron_api_web_contents.cc:2037](../../../electron/shell/browser/api/electron_api_web_contents.cc#L2037) | 把 peer 注册成 delegate —— 3.1 的核心证据 |
| `InspectableWebContents` | [electron_api_web_contents.cc:2064](../../../electron/shell/browser/api/electron_api_web_contents.cc#L2064) | 创建 contents 的「视图 + DevTools」容器 |
| `~WebContents`（延迟销毁） | [electron_api_web_contents.cc:2070](../../../electron/shell/browser/api/electron_api_web_contents.cc#L2070) | 用 `DeleteSoon` 把 peer 推迟到独立 task |
| `Observe` | [electron_api_web_contents.cc:2107](../../../electron/shell/browser/api/electron_api_web_contents.cc#L2107) | 转发给 peer 的 `Observe` |
| `Dispose` | [electron_api_web_contents.cc:2115](../../../electron/shell/browser/api/electron_api_web_contents.cc#L2115) | 显式释放 native 资源（可跑 JS 的路径） |
| `Destroy` | [electron_api_web_contents.cc:2140](../../../electron/shell/browser/api/electron_api_web_contents.cc#L2140) | 延迟销毁（不要求独立 task） |
| `DestroyNow` | [electron_api_web_contents.cc:2155](../../../electron/shell/browser/api/electron_api_web_contents.cc#L2155) | 同步销毁，注释要求只在独立 task 调 |
| `-will-add-new-contents` | [electron_api_web_contents.cc:2259](../../../electron/shell/browser/api/electron_api_web_contents.cc#L2259) | `window.open` 的拦截点（`setWindowOpenHandler` 的 C++ 侧） |
| `MaybeOverrideCreateParamsForNewWindow` | [electron_api_web_contents.cc:2311](../../../electron/shell/browser/api/electron_api_web_contents.cc#L2311) | 给子窗口的 CreateParams 挂 OSR view |
| `AddNewContents` | [electron_api_web_contents.cc:2343](../../../electron/shell/browser/api/electron_api_web_contents.cc#L2343) | 子 contents 落地：`CreateAndTake` + OSR 回调 rebind |
| `OpenURLFromTab` | [electron_api_web_contents.cc:2414](../../../electron/shell/browser/api/electron_api_web_contents.cc#L2414) | `target=_blank` 与同标签跳转的 C++ 入口 |
| `SetContentsBounds` | [electron_api_web_contents.cc:2559](../../../electron/shell/browser/api/electron_api_web_contents.cc#L2559) | delegate 侧尺寸变更 |
| `DOMContentLoaded` | [electron_api_web_contents.cc:3271](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3271) | `dom-ready` 的来源 |
| `dom-ready` | [electron_api_web_contents.cc:3278](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3278) | 仅无 parent 的帧发 |
| `DidFinishLoad` | [electron_api_web_contents.cc:3281](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3281) | 成功路径的 wrapper 实现 |
| `did-frame-finish-load` | [electron_api_web_contents.cc:3288](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3288) | 任何帧都发 |
| `did-finish-load` | [electron_api_web_contents.cc:3296](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3296) | 仅主帧，且 wrapper 还活着才发 |
| `DidFailLoad` | [electron_api_web_contents.cc:3300](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3300) | 失败路径入口 1（observer） |
| `EmitDidFailLoad` | [electron_api_web_contents.cc:3321](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3321) | 统一发 `did-fail-load`，两个签名分支 |
| `did-fail-load` | [electron_api_web_contents.cc:3333](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3333) | 带 frame id 的新签名 |
| `DidStartLoading` | [electron_api_web_contents.cc:3338](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3338) | 状态机起点 |
| `did-start-loading` | [electron_api_web_contents.cc:3339](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3339) | 状态机起点事件 |
| `DidStopLoading` | [electron_api_web_contents.cc:3342](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3342) | 含渲染进程死亡时的导航延迟 |
| `did-stop-loading` | [electron_api_web_contents.cc:3360](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3360) | 状态机终点 |
| `PostNavigationInRendererTeardown` | [electron_api_web_contents.cc:3363](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3363) | 把 teardown 期间的导航 post 到下一个 task |
| `EmitNavigationEvent` | [electron_api_web_contents.cc:3370](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3370) | 造事件对象、填 frame/initiator、同步 emit、返回是否被阻止 |
| `EmitWithoutEvent` | [electron_api_web_contents.cc:3407](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3407) | 同步 emit（事件对象由调用方提供） |
| `GetDefaultPrevented` | [electron_api_web_contents.cc:3409](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3409) | throttle 判 `CANCEL` 的唯一依据 |
| `DidStartNavigation` | [electron_api_web_contents.cc:3489](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3489) | 导航生命周期第一个回调 |
| `did-start-navigation` | [electron_api_web_contents.cc:3495](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3495) | 顺序表第 1 位 |
| `DidRedirectNavigation` | [electron_api_web_contents.cc:3498](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3498) | 重定向已发生 |
| `did-redirect-navigation` | [electron_api_web_contents.cc:3501](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3501) | 紧跟 `will-redirect` 之后 |
| `ReadyToCommitNavigation` | [electron_api_web_contents.cc:3577](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3577) | commit 前最后一站（含 preload 数据推送、focus 决策） |
| `-ready-to-commit-navigation` | [electron_api_web_contents.cc:3580](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3580) | 内部事件 |
| `DidFinishNavigation` | [electron_api_web_contents.cc:3602](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3602) | commit 后总入口（did-navigate / error page 都在这） |
| `did-navigate-in-page` | [electron_api_web_contents.cc:3631](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3631) | 同文档导航 |
| `did-frame-navigate` | [electron_api_web_contents.cc:3642](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3642) | 任何帧 commit |
| `did-navigate` | [electron_api_web_contents.cc:3648](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3648) | 仅主帧 commit |
| `did-fail-provisional-load` | [electron_api_web_contents.cc:3670](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3670) | error page 路径，先于 `did-fail-load` |
| `ERR_ABORTED` | [electron_api_web_contents.cc:3674](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3674) | 被取消的请求不发 `did-fail-load` |
| `SetOwnerWindow` | [electron_api_web_contents.cc:3796](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3796) | 把 contents 挂到 NativeWindow（并带动 guest/devtools） |
| `ForEachGuest` | [electron_api_web_contents.cc:3839](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3839) | C++ 侧遍历 guest 的用法 1（换窗） |
| `WebContentsDestroyed` | [electron_api_web_contents.cc:3900](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3900) | 页面本体销毁后的收尾 |
| `LoadURL` | [electron_api_web_contents.cc:4102](../../../electron/shell/browser/api/electron_api_web_contents.cc#L4102) | `loadURL` 实现（含三处短路失败） |
| `ERR_INVALID_URL` | [electron_api_web_contents.cc:4111](../../../electron/shell/browser/api/electron_api_web_contents.cc#L4111) | 短路 1：URL 非法/超长，同步发 `did-fail-load` |
| `ERR_FAILED` | [electron_api_web_contents.cc:4160](../../../electron/shell/browser/api/electron_api_web_contents.cc#L4160) | 短路 2：`!is_safe_to_delete_`（重入） |
| `LoadURLWithParams` | [electron_api_web_contents.cc:4175](../../../electron/shell/browser/api/electron_api_web_contents.cc#L4175) | 真正交给 `NavigationController` |
| `SendInputEvent` | [electron_api_web_contents.cc:5394](../../../electron/shell/browser/api/electron_api_web_contents.cc#L5394) | input 注入实现（走 RenderWidgetHost） |
| `IsActive` | [electron_api_web_contents.cc:5406](../../../electron/shell/browser/api/electron_api_web_contents.cc#L5406) | 导航后首帧前让 input router 生效 |
| `ForwardMouseEvent` | [electron_api_web_contents.cc:5416](../../../electron/shell/browser/api/electron_api_web_contents.cc#L5416) | 普通路径的鼠标转发 |
| `SendMouseEvent` | [electron_api_web_contents.cc:5414](../../../electron/shell/browser/api/electron_api_web_contents.cc#L5414) | OSR 路径的鼠标投递 |
| `kRawKeyDown` | [electron_api_web_contents.cc:5427](../../../electron/shell/browser/api/electron_api_web_contents.cc#L5427) | 为兼容把 keyDown 改写 |
| `ForwardKeyboardEvent` | [electron_api_web_contents.cc:5428](../../../electron/shell/browser/api/electron_api_web_contents.cc#L5428) | 键盘转发 |
| `SendMouseWheelEvent` | [electron_api_web_contents.cc:5435](../../../electron/shell/browser/api/electron_api_web_contents.cc#L5435) | OSR 路径的滚轮投递 |
| `ForwardWheelEvent` | [electron_api_web_contents.cc:5443](../../../electron/shell/browser/api/electron_api_web_contents.cc#L5443) | 普通路径滚轮（含合成 phaseEnded） |
| `Invalid event object` | [electron_api_web_contents.cc:5459](../../../electron/shell/browser/api/electron_api_web_contents.cc#L5459) | 唯一会抛异常的路径 |
| `AttachToIframe` | [electron_api_web_contents.cc:5581](../../../electron/shell/browser/api/electron_api_web_contents.cc#L5581) | `<webview>` 挂载入口（token 反序列化） |
| `externally_owned_` | [electron_api_web_contents.cc:5597](../../../electron/shell/browser/api/electron_api_web_contents.cc#L5597) | guest 的所有权归 embedder frame |
| `guest_delegate_` | [electron_api_web_contents.cc:5599](../../../electron/shell/browser/api/electron_api_web_contents.cc#L5599) | 转给 `WebViewGuestDelegate` |
| `IsOffScreen`（实现） | [electron_api_web_contents.cc:5603](../../../electron/shell/browser/api/electron_api_web_contents.cc#L5603) | 一行类型判断 |
| `OnPaint` | [electron_api_web_contents.cc:5607](../../../electron/shell/browser/api/electron_api_web_contents.cc#L5607) | OSR 帧回调 → `paint` 事件 |
| `texture` | [electron_api_web_contents.cc:5620](../../../electron/shell/browser/api/electron_api_web_contents.cc#L5620) | 共享纹理模式下才有的字段 |
| `StartPainting` | [electron_api_web_contents.cc:5630](../../../electron/shell/browser/api/electron_api_web_contents.cc#L5630) | 仅 OSR 有效 |
| `SetFrameRate` | [electron_api_web_contents.cc:5647](../../../electron/shell/browser/api/electron_api_web_contents.cc#L5647) | 仅 OSR 有效 |
| `Invalidate` | [electron_api_web_contents.cc:5658](../../../electron/shell/browser/api/electron_api_web_contents.cc#L5658) | OSR/窗口两条分支 |
| `GetSizeForNewRenderView` | [electron_api_web_contents.cc:5670](../../../electron/shell/browser/api/electron_api_web_contents.cc#L5670) | OSR 用 owner window 尺寸 |
| `SetZoomLevel` | [electron_api_web_contents.cc:5686](../../../electron/shell/browser/api/electron_api_web_contents.cc#L5686) | zoom 走独立 controller |
| `SetEmbedder` | [electron_api_web_contents.cc:5781](../../../electron/shell/browser/api/electron_api_web_contents.cc#L5781) | 记录 embedder 并沿用其 owner window |
| `Send` | [electron_api_web_contents.cc:6056](../../../electron/shell/browser/api/electron_api_web_contents.cc#L6056) | `webContents.send` 实现 |
| `MainFrameRenderer` | [electron_api_web_contents.cc:6095](../../../electron/shell/browser/api/electron_api_web_contents.cc#L6095) | 取主帧的 `mojom::ElectronFrame*` |
| `ExecuteJavaScriptInRenderer` | [electron_api_web_contents.cc:6128](../../../electron/shell/browser/api/electron_api_web_contents.cc#L6128) | 脚本执行实现（走 Mojo） |
| `UpdateUserActivationState` | [electron_api_web_contents.cc:6158](../../../electron/shell/browser/api/electron_api_web_contents.cc#L6158) | `hasUserGesture` 时先在 browser 侧激活 |
| `ExecuteJavaScript`（mojom） | [electron_api_web_contents.cc:6162](../../../electron/shell/browser/api/electron_api_web_contents.cc#L6162) | 调到 `mojom::ElectronFrame` |
| `LoadURLPromises`（成员） | [electron_api_web_contents.cc:1644](../../../electron/shell/browser/api/electron_api_web_contents.cc#L1644) | `loadURL()` 返回的 promise 与加载事件的对接点 |
| `FillObjectTemplate` | [electron_api_web_contents.cc:6659](../../../electron/shell/browser/api/electron_api_web_contents.cc#L6659) | 134 个 SetMethod + 16 个 SetProperty 的注册表 |
| `loadURL` | [electron_api_web_contents.cc:6689](../../../electron/shell/browser/api/electron_api_web_contents.cc#L6689) | JS 名字 → `LoadURL` 的注册行 |
| `_goBack` | [electron_api_web_contents.cc:6700](../../../electron/shell/browser/api/electron_api_web_contents.cc#L6700) | 历史 API 以 `_` 前缀暴露，由 JS 层包成 `navigationHistory` |
| `sendInputEvent` | [electron_api_web_contents.cc:6765](../../../electron/shell/browser/api/electron_api_web_contents.cc#L6765) | JS 名字 → `SendInputEvent` 的注册行 |
| `_executeJavaScript` | [electron_api_web_contents.cc:6825](../../../electron/shell/browser/api/electron_api_web_contents.cc#L6825) | 私有入口，公开 API 在 JS 层包装 |
| `_sendInternal` | [electron_api_web_contents.cc:6843](../../../electron/shell/browser/api/electron_api_web_contents.cc#L6843) | `<webview>` 事件回送用的私有通道 |
| `Build`（模板收尾） | [electron_api_web_contents.cc:6846](../../../electron/shell/browser/api/electron_api_web_contents.cc#L6846) | `FillObjectTemplate` 结束 |
| `WebContents::New` | [electron_api_web_contents.cc:6880](../../../electron/shell/browser/api/electron_api_web_contents.cc#L6880) | 静态工厂：`MakeGarbageCollected` + `InitializeJS` |
| `InitializeJS` | [electron_api_web_contents.cc:6888](../../../electron/shell/browser/api/electron_api_web_contents.cc#L6888) | 定义 `id`、跑 `_init`、发 `web-contents-created` |
| `_init`（调用点） | [electron_api_web_contents.cc:6908](../../../electron/shell/browser/api/electron_api_web_contents.cc#L6908) | `gin_helper::CallMethod(isolate, this, "_init")` |
| `web-contents-created` | [electron_api_web_contents.cc:6919](../../../electron/shell/browser/api/electron_api_web_contents.cc#L6919) | 在 `app` 上 emit，最后一个建对象侧事件 |
| `CreateAndTake` | [electron_api_web_contents.cc:6923](../../../electron/shell/browser/api/electron_api_web_contents.cc#L6923) | 接管 `unique_ptr` 的工厂（子窗口/guest 用） |
| `From` | [electron_api_web_contents.cc:6938](../../../electron/shell/browser/api/electron_api_web_contents.cc#L6938) | `content::WebContents*` → wrapper 的唯一反查 |
| `FromOrCreate` | [electron_api_web_contents.cc:6947](../../../electron/shell/browser/api/electron_api_web_contents.cc#L6947) | 没有 wrapper 时就地造一个（remote 语义） |
| `CreateFromWebPreferences` | [electron_api_web_contents.cc:6962](../../../electron/shell/browser/api/electron_api_web_contents.cc#L6962) | 区分「复用既有 webContents」与「新建」 |
| `WebContents::New`（调用点） | [electron_api_web_contents.cc:7012](../../../electron/shell/browser/api/electron_api_web_contents.cc#L7012) | 3.2 第 7 跳的落点 |
| `fromId` | [electron_api_web_contents.cc:7111](../../../electron/shell/browser/api/electron_api_web_contents.cc#L7111) | 模块级静态方法（其余 3 个在 7112-7114） |
| `GetOffScreenWebContentsView`（实现） | [electron_api_web_contents_impl.cc:31](../../../electron/shell/browser/api/electron_api_web_contents_impl.cc#L31) | 非 OSR 返回 null —— OSR-only API 静默无效的原因 |
| `WillStartRequest` | [electron_navigation_throttle.cc:27](../../../electron/shell/browser/electron_navigation_throttle.cc#L27) | 导航拦截第一站（`will-*` 两个都在这） |
| `From`（throttle） | [electron_navigation_throttle.cc:36](../../../electron/shell/browser/electron_navigation_throttle.cc#L36) | gate ①：没有 JS wrapper 就不发事件 |
| `IsRendererInitiated` | [electron_navigation_throttle.cc:42](../../../electron/shell/browser/electron_navigation_throttle.cc#L42) | gate ②：程序化导航不发 `will-*` |
| `PageTransitionIsWebTriggerable` | [electron_navigation_throttle.cc:48](../../../electron/shell/browser/electron_navigation_throttle.cc#L48) | WebUI 例外修正的判据 |
| `IsInMainFrame`（will-navigate） | [electron_navigation_throttle.cc:59](../../../electron/shell/browser/electron_navigation_throttle.cc#L59) | gate ③：`will-navigate` 仅主帧 |
| `will-frame-navigate` | [electron_navigation_throttle.cc:56](../../../electron/shell/browser/electron_navigation_throttle.cc#L56) | 先于 `will-navigate` 发出，任何帧 |
| `will-navigate` | [electron_navigation_throttle.cc:60](../../../electron/shell/browser/electron_navigation_throttle.cc#L60) | 仅主帧、仅 renderer 发起，`preventDefault` → CANCEL |
| `WillRedirectRequest` | [electron_navigation_throttle.cc:67](../../../electron/shell/browser/electron_navigation_throttle.cc#L67) | 重定向拦截（每个 3xx hop 一次） |
| `will-redirect` | [electron_navigation_throttle.cc:82](../../../electron/shell/browser/electron_navigation_throttle.cc#L82) | 无 main-frame / renderer-initiated gate |
| `ElectronNavigationThrottle` | [electron_navigation_throttle.h:12](../../../electron/shell/browser/electron_navigation_throttle.h#L12) | 只 override 两个方法（无 WillProcessResponse） |
| `CreateThrottlesForNavigation` | [electron_browser_client.cc:1302](../../../electron/shell/browser/electron_browser_client.cc#L1302) | throttle 的挂载点 |
| `AddThrottle` | [electron_browser_client.cc:1304](../../../electron/shell/browser/electron_browser_client.cc#L1304) | Electron throttle 是第一个被加上的 |
| `PreventDefault` | [gin_helper/event.h:31](../../../electron/shell/common/gin_helper/event.h#L31) | 只是把 bool 置 true |
| `defaultPrevented` | [gin_helper/event.cc:26](../../../electron/shell/common/gin_helper/event.cc#L26) | 只读属性，暴露给 JS |
| `WebContentsView::Create` | [electron_api_web_contents_view.cc:504](../../../electron/shell/browser/api/electron_api_web_contents_view.cc#L504) | 3.2 第 6 跳：跑 JS 构造函数的工厂 |
| `NewInstance` | [electron_api_web_contents_view.cc:517](../../../electron/shell/browser/api/electron_api_web_contents_view.cc#L517) | C++ → JS → C++ 的那次绕行 |
| `WebContentsView::New` | [electron_api_web_contents_view.cc:524](../../../electron/shell/browser/api/electron_api_web_contents_view.cc#L524) | JS 构造体，校验 `webContents` 未挂到别的窗口 |
| `CreateFromWebPreferences`（调用） | [electron_api_web_contents_view.cc:574](../../../electron/shell/browser/api/electron_api_web_contents_view.cc#L574) | 3.2 第 7 跳 |
| `class WebContentsView` | [electron_api_web_contents_view.h:31](../../../electron/shell/browser/api/electron_api_web_contents_view.h#L31) | 继承 `View`，多一个 `webContents` 属性 |
| `class View` | [electron_api_view.h:54](../../../electron/shell/browser/api/electron_api_view.h#L54) | 所有 JS 视图的基类（cppgc wrapper + native peer `Host`） |
| `BrowserWindow::New` | [electron_api_browser_window.cc:367](../../../electron/shell/browser/api/electron_api_browser_window.cc#L367) | 3.2 第 2 跳 |
| `BrowserWindow::BrowserWindow` | [electron_api_browser_window.cc:29](../../../electron/shell/browser/api/electron_api_browser_window.cc#L29) | 3.2 第 3 跳（`BaseWindow` 基类构造） |
| `kOwnedByWindow` | [electron_api_browser_window.cc:72](../../../electron/shell/browser/api/electron_api_browser_window.cc#L72) | 告诉 `web-contents-created` 监听器「owner 马上来」 |
| `WebContentsView::Create`（调用点） | [electron_api_browser_window.cc:76](../../../electron/shell/browser/api/electron_api_browser_window.cc#L76) | 3.2 第 5 跳 |
| `SetOwnerWindow`（调用点） | [electron_api_browser_window.cc:99](../../../electron/shell/browser/api/electron_api_browser_window.cc#L99) | 3.2 最后一跳 |
| `BaseWindow::BaseWindow` | [electron_api_base_window.cc:130](../../../electron/shell/browser/api/electron_api_base_window.cc#L130) | 3.2 第 4 跳 |
| `NativeWindow::Create` | [electron_api_base_window.cc:152](../../../electron/shell/browser/api/electron_api_base_window.cc#L152) | 平台窗口工厂调用点（`H-NATIVE-WINDOW`） |
| `kFrame`（OSR 强制无边框） | [electron_api_base_window.cc:147](../../../electron/shell/browser/api/electron_api_base_window.cc#L147) | offscreen 时把 `frame` 强制设为 false |
| `class WebViewManager` | [web_view_manager.h:14](../../../electron/shell/browser/web_view_manager.h#L14) | 实现 `content::BrowserPluginGuestManager` |
| `WebContentsWithEmbedder` | [web_view_manager.h:35](../../../electron/shell/browser/web_view_manager.h#L35) | C++ 侧 guest 表的 value 结构 |
| `WebViewManager::AddGuest` | [web_view_manager.cc:16](../../../electron/shell/browser/web_view_manager.cc#L16) | 一行插入 |
| `ForEachGuest`（实现） | [web_view_manager.cc:26](../../../electron/shell/browser/web_view_manager.cc#L26) | 按 embedder 遍历 guest |
| `GetWebViewManager` | [web_view_manager.cc:41](../../../electron/shell/browser/web_view_manager.cc#L41) | 从 `BrowserContext` 反查（即 Chromium 的那条路） |
| `GetGuestManager` | [electron_browser_context.cc:577](../../../electron/shell/browser/electron_browser_context.cc#L577) | `WebViewManager` 的懒创建点（`H-BROWSER-CONTEXT`） |
| `addGuest`（C++ 导出） | [electron_api_web_view_manager.cc:45](../../../electron/shell/browser/api/electron_api_web_view_manager.cc#L45) | 暴露给 JS 的两个方法之一 |
| `NODE_LINKED_BINDING_CONTEXT_AWARE` | [electron_api_web_view_manager.cc:51](../../../electron/shell/browser/api/electron_api_web_view_manager.cc#L51) | 绑定名 `electron_browser_web_view_manager` |
| `AttachToIframe`（delegate） | [web_view_guest_delegate.cc:31](../../../electron/shell/browser/web_view_guest_delegate.cc#L31) | 校验 embedder frame 后挂载 |
| `AttachInnerWebContents` | [web_view_guest_delegate.cc:50](../../../electron/shell/browser/web_view_guest_delegate.cc#L50) | 真正把 guest 变成 inner contents |
| `did-attach` | [web_view_guest_delegate.cc:67](../../../electron/shell/browser/web_view_guest_delegate.cc#L67) | 挂载完成后通知 JS |
| `GUEST_VIEW_MANAGER_CREATE_AND_ATTACH_GUEST` | [ipc-messages.ts:7](../../../electron/lib/common/ipc-messages.ts#L7) | 唯一会创建 guest 的 channel |
| `GUEST_VIEW_MANAGER_DETACH_GUEST` | [ipc-messages.ts:8](../../../electron/lib/common/ipc-messages.ts#L8) | 同步摘除 |
| `GUEST_VIEW_MANAGER_CALL` | [ipc-messages.ts:9](../../../electron/lib/common/ipc-messages.ts#L9) | 方法调用（同 channel 名有 sync/async 两份） |
| `GUEST_VIEW_MANAGER_PROPERTY_GET` | [ipc-messages.ts:10](../../../electron/lib/common/ipc-messages.ts#L10) | 读 6 个白名单属性 |
| `GUEST_VIEW_MANAGER_PROPERTY_SET` | [ipc-messages.ts:11](../../../electron/lib/common/ipc-messages.ts#L11) | 写 6 个白名单属性 |
| `GUEST_VIEW_INTERNAL_DISPATCH_EVENT` | [ipc-messages.ts:5](../../../electron/lib/common/ipc-messages.ts#L5) | 反方向：主进程 → 渲染进程的事件回送 |
| `_linkedBinding`（webViewManager） | [guest-view-manager.ts:24](../../../electron/lib/browser/guest-view-manager.ts#L24) | JS 侧取回 C++ 导出的 `addGuest`/`removeGuest` |
| `guestInstances` | [guest-view-manager.ts:36](../../../electron/lib/browser/guest-view-manager.ts#L36) | JS 侧的 guest 表（身份 + 鉴权基准） |
| `createGuest`（主进程） | [guest-view-manager.ts:95](../../../electron/lib/browser/guest-view-manager.ts#L95) | 建 guest 的全流程 |
| `will-attach-webview` | [guest-view-manager.ts:113](../../../electron/lib/browser/guest-view-manager.ts#L113) | 挂载前可否决 |
| `create`（webContents） | [guest-view-manager.ts:118](../../../electron/lib/browser/guest-view-manager.ts#L118) | `type: 'webview'` → 3.7 的 `Type::kWebView` |
| `did-attach`（JS） | [guest-view-manager.ts:140](../../../electron/lib/browser/guest-view-manager.ts#L140) | 挂载完成 → 才开始 `loadURL(src)` |
| `did-attach-webview` | [guest-view-manager.ts:152](../../../electron/lib/browser/guest-view-manager.ts#L152) | 发给 embedder 的公开事件 |
| `_sendInternal`（JS） | [guest-view-manager.ts:157](../../../electron/lib/browser/guest-view-manager.ts#L157) | 事件回送的实际发送口 |
| `supportedWebViewEvents` | [guest-view-manager.ts:170](../../../electron/lib/browser/guest-view-manager.ts#L170) | 32 个事件的统一转发循环 |
| `will-frame-navigate`（特殊转发） | [guest-view-manager.ts:197](../../../electron/lib/browser/guest-view-manager.ts#L197) | 唯一单独处理的事件（frame id 改名） |
| `addGuest`（调用点） | [guest-view-manager.ts:221](../../../electron/lib/browser/guest-view-manager.ts#L221) | JS/C++ 两张表同步的唯一约束点 |
| `attachToIframe` | [guest-view-manager.ts:222](../../../electron/lib/browser/guest-view-manager.ts#L222) | 触发 C++ 侧 inner-contents 挂载 |
| `makeSafeHandler` | [guest-view-manager.ts:277](../../../electron/lib/browser/guest-view-manager.ts#L277) | 鉴权第 1 层：必须是 frame + webviewTag 开启 |
| `getGuestForFrame` | [guest-view-manager.ts:379](../../../electron/lib/browser/guest-view-manager.ts#L379) | 鉴权第 2 层：hostWebContents + embedderFrame 双匹配 |
| `registerEvents` | [guest-view-internal.ts:11](../../../electron/lib/renderer/web-view/guest-view-internal.ts#L11) | 渲染进程按 `${channel}-${viewInstanceId}` 收事件 |
| `createGuest`（渲染进程） | [guest-view-internal.ts:24](../../../electron/lib/renderer/web-view/guest-view-internal.ts#L24) | iframe → frameToken → invoke |
| `detachGuest` | [guest-view-internal.ts:47](../../../electron/lib/renderer/web-view/guest-view-internal.ts#L47) | 同步摘除 |
| `invoke`（同步/异步） | [guest-view-internal.ts:51](../../../electron/lib/renderer/web-view/guest-view-internal.ts#L51) | 两种 CALL 的入口 |
| `propertyGet` | [guest-view-internal.ts:59](../../../electron/lib/renderer/web-view/guest-view-internal.ts#L59) | 属性读的渲染侧入口 |
| `setupWebView` | [web-view-element.ts:112](../../../electron/lib/renderer/web-view/web-view-element.ts#L112) | 等 readystatechange 后注册自定义元素 |
| `registerWebViewElement` | [web-view-element.ts:88](../../../electron/lib/renderer/web-view/web-view-element.ts#L88) | `customElements.define('webview', ...)` |
| `webViewInit` | [web-view-init.ts:7](../../../electron/lib/renderer/web-view/web-view-init.ts#L7) | 带 `!isWebView` 防递归 |
| `syncMethods` | [web-view-methods.ts:13](../../../electron/lib/common/web-view-methods.ts#L13) | 同步方法白名单（运行时 54 条） |
| `properties` | [web-view-methods.ts:63](../../../electron/lib/common/web-view-methods.ts#L63) | 属性白名单（6 条） |
| `asyncMethods` | [web-view-methods.ts:65](../../../electron/lib/common/web-view-methods.ts#L65) | 异步方法白名单（12 条） |
| `webViewEvents` | [web-view-events.ts:1](../../../electron/lib/browser/web-view-events.ts#L1) | 32 个 `<webview>` 事件的参数形状 |
| `waitTillCanExecuteJavaScript` | [web-contents.ts:44](../../../electron/lib/browser/api/web-contents.ts#L44) | 脚本执行前的加载等待（JS 层） |
| `executeJavaScript` | [web-contents.ts:56](../../../electron/lib/browser/api/web-contents.ts#L56) | 公开 API，包一层等待后调私有入口 |
| `_init`（JS） | [web-contents.ts:202](../../../electron/lib/browser/api/web-contents.ts#L202) | 建 `ipc` / `navigationHistory` / 窗口打开处理器 |
| `create`（模块级） | [web-contents.ts:436](../../../electron/lib/browser/api/web-contents.ts#L436) | `webContents.create` —— `<webview>` 用的就是它 |
| `ExecuteJavaScript`（mojom） | [api.mojom:59](../../../electron/shell/common/api/api.mojom#L59) | 主进程 → 单帧的脚本接口 |
| `ExecuteJavaScript`（renderer） | [electron_api_service_impl.cc:269](../../../electron/shell/renderer/electron_api_service_impl.cc#L269) | 落到 Blink 的 `RequestExecuteScript` |
| `OffScreenWebContentsView` | [osr_web_contents_view.h:34](../../../electron/shell/browser/osr/osr_web_contents_view.h#L34) | 自定义 `content::WebContentsView` |
| `GetNativeView`（OSR） | [osr_web_contents_view.cc:86](../../../electron/shell/browser/osr/osr_web_contents_view.cc#L86) | 只能转发给 `native_window_` |
| `OffScreenRenderWidgetHostView` | [osr_render_widget_host_view.h:55](../../../electron/shell/browser/osr/osr_render_widget_host_view.h#L55) | OSR 的 RWHV（帧捕获的落点） |
| `kOffscreen`（选项） | [options_switches.h:199](../../../electron/shell/common/options_switches.h#L199) | `webPreferences.offscreen` 的常量名 |
| `is_webview_` | [web_contents_preferences.cc:307](../../../electron/shell/browser/web_contents_preferences.cc#L307) | prefs 侧的 `type == "webview"` 记录 |
| `webContents`（模块导出） | [module-list.ts:45](../../../electron/lib/browser/api/module-list.ts#L45) | `require('electron').webContents` |
| `WebContentsView`（模块导出） | [module-list.ts:47](../../../electron/lib/browser/api/module-list.ts#L47) | `WebContentsView` 直接暴露为绑定对象 |
| `event order is consistent`（无重定向） | [api-browser-window.spec.ts:1340](../../../electron/spec/api-browser-window.spec.ts#L1340) | 官方断言的事件顺序（无 3xx） |
| `when navigating with redirection` | [api-browser-window.spec.ts:1357](../../../electron/spec/api-browser-window.spec.ts#L1357) | 官方断言的完整顺序（含 `will-redirect`） |
| `is emitted after will-navigate on redirects` | [api-browser-window.spec.ts:1143](../../../electron/spec/api-browser-window.spec.ts#L1143) | `will-navigate` 先于 `will-redirect` |
| `is emitted before did-stop-loading on redirects` | [api-browser-window.spec.ts:1154](../../../electron/spec/api-browser-window.spec.ts#L1154) | `will-redirect` 早于 `did-stop-loading` |
| `can be prevented`（will-redirect） | [api-browser-window.spec.ts:1172](../../../electron/spec/api-browser-window.spec.ts#L1172) | 取消后 URL 停在重定向前 |
| `can be prevented`（will-navigate） | [api-browser-window.spec.ts:807](../../../electron/spec/api-browser-window.spec.ts#L807) | 取消后 URL 不变 |
| `navigates _top` | [api-browser-window.spec.ts:855](../../../electron/spec/api-browser-window.spec.ts#L855) | 子帧导航主帧时 `will-navigate` 的 `initiator` |
| `Event: 'will-navigate'` | [web-contents.md:358](../../../electron/docs/api/web-contents.md#L358) | 官方语义：仅主帧、程序化导航不发 |
| `Event: 'will-frame-navigate'` | [web-contents.md:400](../../../electron/docs/api/web-contents.md#L400) | 官方语义：任何帧 |
| `Event: 'will-redirect'` | [web-contents.md:472](../../../electron/docs/api/web-contents.md#L472) | 官方语义：重定向时发 |
