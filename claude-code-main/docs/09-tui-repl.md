---
doc_id: FLOW-09
title: 终端 UI：REPL 与自研 Ink
owner: flow-ui
status: done
confidence: high
source_root: /home/edwin/SourceCode/claude-code-main
source_rev: no-git
scope_in:
  - "src/ink/ 全量：ink.tsx、root.ts、reconciler.ts、renderer.ts、render-node-to-output.ts、output.ts、screen.ts、log-update.ts、optimizer.ts、frame.ts、terminal.ts、dom.ts、node-cache.ts、focus.ts、hit-test.ts、selection.ts、parse-keypress.ts、measure-text.ts、wrap-text.ts、squash-text-nodes.ts、styles.ts、colorize.ts、termio/、events/、hooks/、layout/、components/"
  - "src/native-ts/yoga-layout/index.ts（布局引擎，2578 行）与 src/ink/layout/ 适配层"
  - "src/components/：App.tsx、Messages.tsx、Message.tsx、MessageRow.tsx、VirtualMessageList.tsx、OffscreenFreeze.tsx、FullscreenLayout.tsx、Markdown.tsx（StreamingMarkdown）、PromptInput/、design-system/、messageActions.tsx"
  - "src/screens/REPL.tsx 的渲染与输入管线（不做业务语义）"
  - "src/state/（AppStateStore.ts、AppState.tsx、onChangeAppState.ts、store.ts）"
  - "UI 相关 hooks：useTextInput、useVimInput、useHistorySearch、useTypeahead、useVirtualScroll、useTerminalSize、usePasteHandler、useGlobalKeybindings"
  - "src/keybindings/、src/vim/ 与终端 UI 的接线点"
  - "src/utils/theme.ts、src/utils/systemTheme.ts、src/ink/colorize.ts、src/outputStyles/"
scope_out:
  - "业务逻辑（斜杠命令/工具/权限的执行语义）—— 只在 handoff 处点到为止"
  - "IDE 桥接的 UI（bridge/、ide 状态条内部实现）"
  - "voice / buddy / CompanionSprite 这类彩蛋"
  - "API 出站链路与 SSE 解析本身（FLOW-12）"
entry_anchor: "wrappedRender @ src/ink/root.ts:107"
exit_anchor: "REPL @ src/screens/REPL.tsx:572"
handoff:
  - peer: FLOW-01
    direction: in
    anchor_id: "H-BOOT-TO-UI"
    from: "launchRepl @ src/replLauncher.tsx:12"
    to:   "wrappedRender @ src/ink/root.ts:107"
  - peer: FLOW-03
    direction: out
    anchor_id: "H-UI-TO-LOOP"
    from: "handlePromptSubmit @ src/screens/REPL.tsx:3490"
    to:   "handlePromptSubmit @ src/utils/handlePromptSubmit.ts:120"
  - peer: FLOW-08
    direction: out
    anchor_id: "H-UI-TO-COMMAND"
    from: "processSlashCommand @ src/utils/processUserInput/processUserInput.ts:481"
    to:   "getCommands @ src/commands.ts:476"
unverifiable:
  - "依赖版本（无 package.json）"
  - "演化史（无 git）"
  - "react-reconciler / react / @alcalzone/ansi-tokenize / chalk / marked 的具体版本与 API 契约"
  - "真实终端行为（本树不可运行，所有刷屏/闪烁结论只能来自注释与代码路径）"
  - "构建配置（feature flag 的完整取值集合无法枚举）"
open_questions:
  - "src/types/message.ts 在本树中不存在（据 _missing-modules.md：182 个文件引用、0 处值引用；本流程内 152 处写成 import type）。RenderableMessage / NormalizedMessage 等类型的真实定义缺失，第 5 节的消息形态只能从使用侧反推。"
  - "src/ink/devtools.ts 不存在，但 reconciler.ts:38 在 NODE_ENV=development 时 void import('./devtools.js')。它是动态 import，故未被 _missing-modules.md 的静态扫描收录；是裁剪产物还是条件打包，无法确认。"
  - "552 个文件尾部带 base64 inline sourcemap、395 个文件带 react/compiler-runtime 的 _c() 记忆化代码 —— 本树是「源码 + 编译产物」混合体。哪些文件是 React Compiler 之后的形态，无法逐文件确认。"
  - "root.ts:113 注释提到「the subsequent Static write」，但 src/ink/ 下不存在 Static 组件（全树 grep 只命中该注释）。滚动区一次性写入（scrollback append）的实际承载者不明。"
  - "frame.ts:105 的 shouldClearScreen 在本树中只有定义与 renderer.ts:153 的一处注释引用，没有调用点。它是否已被 log-update 内的判据取代，无法确认。"
  - "「与社区 ink 的本质不同」只能以本树代码 + 本树内自述（render-node-to-output.ts:561 的 Upstream Ink 对比注释、reconciler.ts:32 的 issue 链接）为依据；社区 ink 当前实现不可读，故不引用其代码。"
  - "feature('AUTO_THEME')、feature('VOICE_MODE')、feature('PROACTIVE')/feature('KAIROS') 包裹的分支在别的构建里是否整段消失，无法枚举三种加载态。"
---

## 1. 一句话总览

一个 SSE `text_delta` 到屏幕上前景色块变化，要穿过 **7 层**：`handleMessageFromStream`（取增量）→ `setStreamingText`（React 状态）→ 自定义 reconciler 提交（`resetAfterCommit` → `onComputeLayout`）→ Yoga 布局（`calculateLayout`）→ `renderNodeToOutput` 把 DOM 树写成 `Output` 的操作队列 → `Output.get()` 落成 `Screen` 的 packed Int32 单元 → `diffEach` 只比较 damage 区域得出 `Patch[]`，`LogUpdate.render` 翻译成相对光标的 ANSI 序列，`optimize` 合并后 `writeDiffToTerminal` 一次 `stdout.write`。

这套自研 Ink 与社区 ink 的**本质不同**不在「组件更多」，而在三点：①屏幕缓冲是**位打包的 Int32Array + damage 矩形**，不是字符串行数组，因此能 O(改动单元) 做 diff，也能把「未变化的子树」整块 blit 回上一帧的缓冲；②它自带 **DOM + 事件派发器 + 焦点管理 + 命中测试**（`dispatchDiscrete` 两阶段冒泡、`stopImmediatePropagation`），React 事件模型被搬进了终端；③它有**主屏（scrollback 语义）与 alt-screen（全屏语义）两套完全不同的光标/复位不变量**，`log-update.ts` 里 5 处 `fullResetSequence_CAUSES_FLICKER` 就是在两种语义冲突时唯一正确的退路。

---

## 2. 时序图

```mermaid
sequenceDiagram
  autonumber
  participant SSE as handleMessageFromStream<br/>src/utils/messages.ts:2930
  participant REPL as REPL<br/>src/screens/REPL.tsx:572
  participant MSG as Messages / StreamingMarkdown<br/>Messages.tsx:741 / Markdown.tsx:186
  participant REC as reconciler<br/>src/ink/reconciler.ts:224
  participant INK as Ink.onRender<br/>src/ink/ink.tsx:420
  participant YG as yoga calculateLayout<br/>native-ts/yoga-layout/index.ts:927
  participant RNO as renderNodeToOutput<br/>src/ink/render-node-to-output.ts:387
  participant OUT as Output.get<br/>src/ink/output.ts:268
  participant SCR as diffEach<br/>src/ink/screen.ts:1156
  participant LU as LogUpdate.render<br/>src/ink/log-update.ts:123
  participant TERM as writeDiffToTerminal<br/>src/ink/terminal.ts:190

  SSE->>REPL: onStreamingText(t => (t ?? '') + deltaText)
  Note over REPL: messages.ts:3050 text_delta 分支
  REPL->>REPL: setStreamingText(f)  ← React useState
  Note over REPL: visibleStreamingText 截到最后一个换行 (REPL.tsx:1473)
  REPL->>MSG: props.streamingText
  MSG-->>REC: 新的 React 元素树（Messages memo 未命中）
  REC->>REC: resetAfterCommit → rootNode.onComputeLayout()
  Note over REC: reconciler.ts:247 提交期末尾
  REC->>YG: rootNode.yogaNode.calculateLayout(terminalColumns)
  YG-->>REC: 每个节点的 computedLeft/Top/Width/Height
  REC->>INK: rootNode.onRender() → scheduleRender（throttle 16ms）
  INK->>RNO: this.renderer({frontFrame, backFrame, ...})
  RNO->>RNO: 干净且布局未变的子树 → output.blit(prevScreen)
  RNO->>OUT: output.write(x, y, text) / output.clear(region)
  OUT->>OUT: tokenize → StylePool.intern → setCellAt 写 Int32 单元
  OUT-->>INK: renderedScreen
  INK->>SCR: this.log.render(prevFrame, frame, altScreen)
  SCR-->>LU: 只扫 damage 矩形内的单元
  LU-->>INK: Patch[]（cursorMove / styleStr / stdout / clearTerminal）
  INK->>INK: optimize(diff) 合并相邻 patch
  INK->>TERM: writeDiffToTerminal(terminal, optimized)
  TERM-->>TERM: BSU + 序列 + ESU，一次 stdout.write
```

### 一次按键事件的分发图

```mermaid
flowchart TD
  A["stdin 'readable'<br/>App.handleReadable @ src/ink/components/App.tsx:332"] --> B["stdin.read() 循环取 chunk<br/>App.tsx:344"]
  B --> C["App.processInput<br/>src/ink/components/App.tsx:309"]
  C --> D["parseMultipleKeypresses<br/>src/ink/parse-keypress.ts:213"]
  D --> D1["PASTE_START / PASTE_END<br/>→ createPasteKey @ parse-keypress.ts:67"]
  D --> D2["parseTerminalResponse<br/>→ kind:'response'"]
  D --> D3["parseMouseEvent<br/>→ kind:'mouse'"]
  D --> D4["parseKeypress<br/>→ ParsedKey @ parse-keypress.ts:543"]
  C --> E["reconciler.discreteUpdates(processKeysInBatch)<br/>App.tsx:320"]
  E --> F["processKeysInBatch<br/>src/ink/components/App.tsx:444"]
  F -->|kind=response| G1["app.querier.onResponse<br/>App.tsx:458"]
  F -->|kind=mouse| G2["handleMouseEvent<br/>App.tsx:466"]
  F -->|FOCUS_IN/OUT| G3["handleTerminalFocus"]
  F -->|kind=key| H["app.handleInput(sequence)<br/>App.tsx:505"]
  H --> I["internal_eventEmitter.emit('input', InputEvent)<br/>App.tsx:507"]
  I --> J["useInput 的 handleData<br/>src/ink/hooks/use-input.ts:92"]
  J --> K["useKeybinding.handleInput<br/>src/keybindings/useKeybinding.ts:33"]
  K --> L["keybindingContext.resolve<br/>KeybindingContext.tsx:136"]
  L --> M["resolveKeyWithChordState<br/>src/keybindings/resolver.ts:166"]
  M -->|match| N["handler() → stopImmediatePropagation"]
  M -->|chord_started| O["setPendingChord"]
  M -->|chord_cancelled| P["setPendingChord(null)"]
  N --> Q["PromptInput 的 chat:submit<br/>PromptInput.tsx:1647"]
  Q --> R["onSubmit → REPL 的提交闭包<br/>PromptInput.tsx:984"]
  R --> S["handlePromptSubmit<br/>src/utils/handlePromptSubmit.ts:120"]
  F -->|同时| T["app.props.dispatchKeyboardEvent(item)<br/>App.tsx:510"]
  T --> U["Ink.dispatchKeyboardEvent<br/>src/ink/ink.tsx:1269"]
  U --> V["focusManager.activeElement ?? rootNode"]
  V --> W["dispatcher.dispatchDiscrete<br/>src/ink/events/dispatcher.ts:207"]
  W --> X["onKeyDown 捕获→冒泡两阶段"]
  U --> Y["tab 且未 preventDefault → focusNext/focusPrevious"]
```

---

## 3. 分阶段正文

### 3.1 阶段一：根实例挂载（谁创建 Ink，谁把 React 树递进去）

**做什么**  
FLOW-01 收尾时调 `launchRepl(root, appProps, replProps, renderAndRun)`。它 `await import()` 两个模块（`components/App.js`、`screens/REPL.js`，延迟加载，不是启动即执行），拼成 `<App><REPL/></App>`，交给 `renderAndRun`。`renderAndRun` 做三件事：`root.render(element)`、`startDeferredPrefetches()`、`await root.waitUntilExit()`。`root.render` 最终落到 `ink.ts` 的 `render()`，它先用 `ThemeProvider` 包一层（「Ink itself is theme-agnostic」，主题只在 CC 侧注入），再调 `wrappedRender`。

`wrappedRender` 自己不做渲染，只 `await Promise.resolve()` 后转手 `renderSync`；`renderSync` 用 `getInstance(stdout)` 复用/新建 `Ink` 实例，然后 `instance.render(node)`。

**关键锚点**  
[`launchRepl @ src/replLauncher.tsx:12`](../../../claude-code-main/src/replLauncher.tsx#L12)、[`renderAndRun @ src/interactiveHelpers.tsx:98`](../../../claude-code-main/src/interactiveHelpers.tsx#L98)、[`render @ src/ink.ts:18`](../../../claude-code-main/src/ink.ts#L18)、[`wrappedRender @ src/ink/root.ts:107`](../../../claude-code-main/src/ink/root.ts#L107)、[`renderSync @ src/ink/root.ts:76`](../../../claude-code-main/src/ink/root.ts#L76)、[`Ink @ src/ink/ink.tsx:76`](../../../claude-code-main/src/ink/ink.tsx#L76)、[`render @ src/ink/ink.tsx:1442`](../../../claude-code-main/src/ink/ink.tsx#L1442)

**为什么这么设计**  
`Ink.render` 并不是把 node 直接交给 reconciler，而是**再包一层 `<App>`**：`App` 是由 Ink 提供的 class 组件（`export default class App extends PureComponent<Props, State>`），它承载 stdin 监听、raw mode、选择状态、鼠标/超链接派发、光标声明等「宿主能力」。业务树（REPL）只拿到 `dispatchKeyboardEvent`、`onCursorDeclaration` 这类回调，不直接碰 stdin。这样同一份 REPL 可以在无头/测试环境换一个 App 宿主，而不改业务代码。`getInstance` 以 stdout 为 key 做实例缓存（`instances.ts`），是为了外部编辑器 pause/resume 时能按 stdout 找回同一个 Ink 实例。

**常见误解**  
- 误以为 `renderSync` 是「同步渲染完成」。它只是**同步提交**（`updateContainerSync` + `flushSyncWork`），真正的绘制被 `scheduleRender` 推到 microtask + 16ms throttle 之后。`renderSync` 返回时画面可能还没刷新。
- 误以为 `await import('./components/App.js')` 是默认加载路径上的必做一步。它是**延迟加载**（全树 302 处 `await import()` 之一），在天真读者眼里会误判为「启动时就加载了 App」。
- 误以为 `ink.ts` 的 `render` 是社区 ink 的 `render`。这里多了 `withTheme` 包装，且 `ThemeProvider` 依赖 `bun:bundle` 的 `feature()`。

---

### 3.2 阶段二：`await Promise.resolve()` 到底修了什么 bug

**做什么**  
`wrappedRender` 第一行有效代码是 `await Promise.resolve()`，随后紧跟三行注释。

**关键锚点**  
[`wrappedRender @ src/ink/root.ts:107`](../../../claude-code-main/src/ink/root.ts#L107)（注释在 111–115 行）、[`createRoot @ src/ink/root.ts:129`](../../../claude-code-main/src/ink/root.ts#L129)（同样的 `await Promise.resolve()` 在 138 行，注释写「See wrappedRender — preserve microtask boundary from the old WASM await.」）

**原文引用与翻译**  

> Preserve the microtask boundary that `await loadYoga()` used to provide.
> Without it, the first render fires synchronously before async startup work
> (e.g. useReplBridge notification state) settles, and the subsequent Static
> write overwrites scrollback instead of appending below the logo.

译：**保留过去由 `await loadYoga()` 提供的那条微任务边界。没有它，首次渲染会在异步启动工作（例如 `useReplBridge` 的通知状态）落定之前就同步触发，随后的一次 Static 写入会覆盖 scrollback，而不是追加在 logo 下方。**

**为什么这么设计**  
这是**时序依赖的遗迹 + 现实约束**的双重结果。`loadYoga()` 现在是纯同步的（`return Promise.resolve(YOGA_INSTANCE)`，即 Yoga 已被改成纯 TS 实现，不再 await WASM 初始化），所以那条「等一个微任务」的边界原本会随 WASM 一起消失。但下游代码（`useReplBridge` 的通知状态、以及首次 Static 写入的位置）已经**依赖了「首帧比同步调用晚一个微任务」这个事实**：提前一帧渲染，屏幕高度还没稳定，Static 区就按错误的高度落位，把已有 scrollback 顶掉。于是用一个空 `await Promise.resolve()` 把这个不变量**显式保留**下来，并写注释说明它不是无意义的空转。

**常见误解**  
- 误以为这是「yield 给事件循环让 UI 不卡」。它不等到下一个 macrotask，只等到**当前微任务队列排空**——同一 tick 内，只保证在它之前排入的 promise 回调先跑完。
- 误以为删掉它无害。删掉会让首帧提前到同步阶段，按注释所述直接导致 logo 上方内容被覆盖（scrollback 被顶掉）；这是**行为回归**，不是性能优化。
- 误以为「Static」是 `src/ink/` 里的一个组件。全树 grep 只在 [`root.ts:113`](../../../claude-code-main/src/ink/root.ts#L113) 这行注释里出现 `Static`，`src/ink/` 下没有 Static 组件（见 open_questions）。

---

### 3.3 阶段三：为什么必须自研 reconciler，它实现了哪些 host config

**做什么**  
`reconciler.ts` 用 `createReconciler<...>({...})` 传入一整套 host config，把 React 的 Fiber 提交动作翻译成对自建 DOM 树（`DOMElement`/`TextNode`）的增删改，并在 `resetAfterCommit` 里顺手跑布局、触发重绘。

**关键锚点**  
[`createReconciler @ src/ink/reconciler.ts:224`](../../../claude-code-main/src/ink/reconciler.ts#L224)、[`getRootHostContext @ src/ink/reconciler.ts:240`](../../../claude-code-main/src/ink/reconciler.ts#L240)、[`prepareForCommit @ src/ink/reconciler.ts:241`](../../../claude-code-main/src/ink/reconciler.ts#L241)、[`clearContainer @ src/ink/reconciler.ts:245`](../../../claude-code-main/src/ink/reconciler.ts#L245)、[`resetAfterCommit @ src/ink/reconciler.ts:247`](../../../claude-code-main/src/ink/reconciler.ts#L247)、[`onComputeLayout @ src/ink/ink.tsx:239`](../../../claude-code-main/src/ink/ink.tsx#L239)、[`getChildHostContext @ src/ink/reconciler.ts:316`](../../../claude-code-main/src/ink/reconciler.ts#L316)、[`createInstance @ src/ink/reconciler.ts:331`](../../../claude-code-main/src/ink/reconciler.ts#L331)、[`createTextInstance @ src/ink/reconciler.ts:360`](../../../claude-code-main/src/ink/reconciler.ts#L360)、[`hideInstance @ src/ink/reconciler.ts:387`](../../../claude-code-main/src/ink/reconciler.ts#L387)、[`finalizeInitialChildren @ src/ink/reconciler.ts:394`](../../../claude-code-main/src/ink/reconciler.ts#L394)、[`commitMount @ src/ink/reconciler.ts:401`](../../../claude-code-main/src/ink/reconciler.ts#L401)、[`removeChildFromContainer @ src/ink/reconciler.ts:420`](../../../claude-code-main/src/ink/reconciler.ts#L420)、[`commitUpdate @ src/ink/reconciler.ts:426`](../../../claude-code-main/src/ink/reconciler.ts#L426)、[`removeChild @ src/ink/reconciler.ts:463`](../../../claude-code-main/src/ink/reconciler.ts#L463)

实现的方法（按源码顺序，可对照上表行号）：`getRootHostContext`、`prepareForCommit`、`preparePortalMount`、`clearContainer`、`resetAfterCommit`、`getChildHostContext`、`shouldSetTextContent`（恒 false）、`createInstance`、`createTextInstance`、`resetTextContent`、`hideTextInstance`、`unhideTextInstance`、`getPublicInstance`、`hideInstance`、`unhideInstance`、`appendInitialChild`、`appendChild`、`insertBefore`、`finalizeInitialChildren`、`commitMount`、`isPrimaryRenderer`、`supportsMutation`（true）、`supportsPersistence`（false）、`supportsHydration`（false）、`scheduleTimeout`/`cancelTimeout`/`noTimeout`、`getCurrentUpdatePriority`、`beforeActiveInstanceBlur`/`afterActiveInstanceBlur`/`detachDeletedInstance`、`getInstanceFromNode`、`prepareScopeUpdate`、`getInstanceFromScope`、`appendChildToContainer`、`insertInContainerBefore`、`removeChildFromContainer`、`commitUpdate`、`commitTextUpdate`、`removeChild`，以及 React 19 新增的 `maySuspendCommit`/`preloadInstance`/`startSuspendingCommit`/`suspendInstance`/`waitForCommitToBeReady`/`NotPendingTransition`/`HostTransitionContext`/`setCurrentUpdatePriority`/`resolveUpdatePriority`/`resetFormInstance`/`requestPostPaintCallback`/`shouldAttemptEagerTransition`/`trackSchedulerEvent`/`resolveEventType`/`resolveEventTimeStamp`。

**为什么这么设计**  
react-dom 的目标宿主是浏览器：它是持久化的、带 CSS 布局引擎的、事件模型由浏览器提供的。终端有三条硬约束让 react-dom 不可用：

1. **布局必须同步可得**。`useLayoutEffect` 里读到的宽高必须反映刚刚提交的树，否则输入框光标会慢一帧。所以 `resetAfterCommit` 里直接调 `rootNode.onComputeLayout()`（[`reconciler.ts:277-278`](../../../claude-code-main/src/ink/reconciler.ts#L277-L278)），由 Ink 在 `onComputeLayout` 中跑 `setWidth` + `calculateLayout`，并 `recordYogaMs` 记耗时。
2. **没有 CSS，样式即 Yoga 属性**。`commitUpdate` 里对 `style` 先做 `diff(oldProps.style, newProps.style)`，再 `applyStyles(node.yogaNode, style, newProps.style)`——只把变化的那几个 flex/margin/position 属性下推给 Yoga。react-dom 没有等价概念。
3. **文本是特殊宿主节点**。`getChildHostContext` 维护 `isInsideText`，`createInstance` 里若 `isInsideText && type === 'ink-box'` 直接**抛错**（`<Box> can't be nested inside <Text>`），`ink-text` 在文本内会被降级成 `ink-virtual-text`；`createTextInstance` 若不在文本内也抛错。这类约束必须在 reconciler 层强制，react-dom 的 DOM 里不成立。

另外 `hostContext.isInsideText` 之外，`finalizeInitialChildren` 返回 `props.autoFocus === true`，`commitMount` 再 `getFocusManager(node).handleAutoFocus(node)`——终端里的「自动聚焦」由此接入 `FocusManager`。

**常见误解**  
- 误以为「自研 reconciler = 自己实现了 diff 算法」。它用的是**官方 `react-reconciler`**（`createReconciler` 从 `react-reconciler` 导入），自研的只是 host config。React 的 Fiber、并发、调度都没重写。
- 误以为 `createInstance` 里循环 `Object.entries(newProps)` 是热路径浪费。它只在**创建**节点时跑；更新走 `commitUpdate` 的 `diff`，两者不是同一条路。
- 误以为 `resetAfterCommit` 只是「通知一下」。它是**布局同步点**：`onComputeLayout()` 在这里跑，`rootNode.onRender?.()` / `onImmediateRender?.()` 也在这里分支（`NODE_ENV==='test'` 走同步直绘，生产走 throttle）。
- 误以为事件处理器挂在 `attributes` 上。`commitUpdate` 里 `EVENT_HANDLER_PROPS.has(key)` 时走 `setEventHandler`，`dom.ts` 的 `_eventHandlers` **独立存储**——注释明说「handler identity changes don't mark dirty and defeat the blit optimization」。挂进 attributes 会让每次 render 都污染 dirty 位。

---

### 3.4 阶段四：调度与节流（16ms 与 microtask 的分工）

**做什么**  
`Ink` 构造时把 `scheduleRender` 定义为 `throttle(deferredRender, FRAME_INTERVAL_MS, {leading:true, trailing:true})`，其中 `deferredRender = () => queueMicrotask(this.onRender)`。

**关键锚点**  
[`scheduleRender @ src/ink/ink.tsx:213`](../../../claude-code-main/src/ink/ink.tsx#L213)、[`FRAME_INTERVAL_MS @ src/ink/constants.ts:2`](../../../claude-code-main/src/ink/constants.ts#L2)（值 16）、[`onRender @ src/ink/ink.tsx:420`](../../../claude-code-main/src/ink/ink.tsx#L420)

**为什么这么设计**  
注释（[`ink.tsx:203-211`](../../../claude-code-main/src/ink/ink.tsx#L203-L211)）说得很直白：`resetAfterCommit` 跑在 React **layout 阶段之前**（ref attach + `useLayoutEffect` 尚未执行）。如果在 `resetAfterCommit` 里同步渲染，`useDeclaredCursor` 在 layout effect 里设置的 `cursorDeclaration` 就会**慢一帧**，原生光标跟不上输入框插入符——表现为「每敲一个字符，光标慢一格」。所以先 `queueMicrotask` 把绘制推到 layout effects 已提交之后，再用 `throttle(…, 16)` 限流。两者是**正交**的：microtask 解决「顺序」，throttle 解决「频率」。注释还特意说明「Same event-loop tick, so throughput is unchanged」。

测试环境用 `rootNode.onImmediateRender`（直连 `onRender`，不 throttle），以保住既有的同步 `lastFrame()` 断言。

**常见误解**  
- 误以为 16ms = 「最高 60fps」。它是 throttle 间隔，`leading:true` 意味着第一次请求立刻进队列；但 microtask + throttle 叠加后，**一次 token 到达未必产生一帧**，多 token 会被合并（这正是流式文本不掉帧的原因）。
- 误以为 `onImmediateRender` 是「更快的生产路径」。它只给 `NODE_ENV==='test'` 用（[`reconciler.ts:292-301`](../../../claude-code-main/src/ink/reconciler.ts#L292-L301)）。
- 误以为滚动也走这条节流。`ScrollBox` 的 `scrollTo/scrollBy` **绕过 React**：直接改 DOM 节点的 `scrollTop`、`markDirty`、再调 root 的 `scheduleRender`；`useVirtualScroll` 的 `useSyncExternalStore` 快照还把 `scrollTop` **量化到 `SCROLL_QUANTUM` 桶**，让大部分滚轮 tick 连 React commit 都不触发。

---

### 3.5 阶段五：DOM 树 → `Output` 操作队列（blit 与 damage）

**做什么**  
`createRenderer(rootNode, stylePool)` 返回一个闭包；每帧调它时，先取 Yoga 的 computedWidth/Height 建/复用 `Output`，然后 `renderNodeToOutput(node, output, {prevScreen})` 递归遍历，最后 `output.get()` 把操作队列落到 `Screen`。

**关键锚点**  
[`createRenderer @ src/ink/renderer.ts:31`](../../../claude-code-main/src/ink/renderer.ts#L31)、[`renderNodeToOutput @ src/ink/render-node-to-output.ts:387`](../../../claude-code-main/src/ink/render-node-to-output.ts#L387)、[`blit @ src/ink/render-node-to-output.ts:470`](../../../claude-code-main/src/ink/render-node-to-output.ts#L470)、[`didLayoutShift @ src/ink/render-node-to-output.ts:40`](../../../claude-code-main/src/ink/render-node-to-output.ts#L40)、[`Output @ src/ink/output.ts:170`](../../../claude-code-main/src/ink/output.ts#L170)、[`write @ src/ink/output.ts:241`](../../../claude-code-main/src/ink/output.ts#L241)、[`getMaxWidth @ src/ink/get-max-width.ts:27`](../../../claude-code-main/src/ink/get-max-width.ts#L27)

**为什么这么设计**  
核心是**避免重绘未变化的子树**。`renderNodeToOutput` 在每个节点上先做一次「快路径判定」：`!node.dirty && cached 且 x/y/width/height 全等 && prevScreen 存在` → `output.blit(prevScreen, fx, fy, fw, fh)` 直接把这矩形从上一帧拷过来，整棵子树不下降。这对流式场景至关重要：新 token 只落在最后一条消息的文本节点上，上面几百条消息全是 blit。

`blit` 不是「重画一遍」，而是往 `Output.operations` 里压一个 `{type:'blit', src, ...}`，在 `get()` 阶段用 `blitRegion` **整块内存拷贝**（单元 + `noSelect` 位图 + `softWrap` 一起拷）。

文本节点是唯一真正做「排版」的分支：`squashTextNodesToSegments` 把嵌套 `<Text>` 拍平成带样式的段，`plainText` 先量宽判断要不要换行（`widestLine(plainText) > maxWidth`），需要时先 `wrapWithSoftWrap` 再按字符位置回填各段样式（多段场景走 `applyStylesToWrappedText` + `buildCharToSegmentMap`）。单段走更快的路径：先 wrap 再整行 `applyTextStyles`。最后 `output.write(x, y, text, softWrap)`。

`ink-raw-ansi` 是逃生口：内容已经是终端就绪的 ANSI，**跳过 squash/measure/wrap/样式重贴**，`output.write` 直接解析进单元。

**常见误解**  
- 误以为 `maxWidth` 可以直接用 `getMaxWidth(yogaNode)`。源码注释（[`render-node-to-output.ts:561`](../../../claude-code-main/src/ink/render-node-to-output.ts#L561)）明确对比：「Upstream Ink uses getMaxWidth(yogaNode) unclamped here」——那个宽度来自 Yoga 的 AtMost 测量遍，**可能超过实际屏幕空间**；不 clamp 的话超出部分会被 `setCellAt` 的边界检查直接丢掉（字符静默消失）。这里用的是 `Math.min(getMaxWidth(yogaNode), output.width - x)`。
- 误以为 dirty 是逐节点精确的。`markDirty` 会**向上走祖先**，所以 root 常常是 dirty 的；真正省下的是「root dirty 但其子节点不 dirty 且布局未变」时的 blit。
- 误以为「终端宽高变了」也走 blit。[`renderer.ts:97`](../../../claude-code-main/src/ink/renderer.ts#L97) 在 alt-screen 下会 clamp `height = terminalRows`，并对 `yogaHeight > terminalRows` 打 warn 日志——这是为了防「有东西渲染在 `<AlternateScreen>` 之外」时整块终端错位。

---

### 3.6 阶段六：`Screen` 的位打包与 `Output.get()`

**做什么**  
`Screen` 是一个矩形 + 两条 `Int32Array` 视图（`cells` 与 `cells64`，同一 ArrayBuffer）。每个单元 2 个 Int32：`word0` = charId（CharPool 索引），`word1` = `styleId[31:17] | hyperlinkId[16:2] | width[1:0]`。`Output.get()` 依次执行 blit、write、clear、noSelect 操作，把结果写进 `cells`，同时把「真正写过的区域」并进 `screen.damage`。

**关键锚点**  
[`Screen @ src/ink/screen.ts:366`](../../../claude-code-main/src/ink/screen.ts#L366)、[`setCellAt @ src/ink/screen.ts:693`](../../../claude-code-main/src/ink/screen.ts#L693)、[`StylePool @ src/ink/screen.ts:112`](../../../claude-code-main/src/ink/screen.ts#L112)、[`createScreen @ src/ink/screen.ts:451`](../../../claude-code-main/src/ink/screen.ts#L451)、[`resetScreen @ src/ink/screen.ts:501`](../../../claude-code-main/src/ink/screen.ts#L501)、[`blitRegion @ src/ink/screen.ts:858`](../../../claude-code-main/src/ink/screen.ts#L858)、[`shiftRows @ src/ink/screen.ts:1057`](../../../claude-code-main/src/ink/screen.ts#L1057)、[`write @ src/ink/output.ts:241`](../../../claude-code-main/src/ink/output.ts#L241)、[`get @ src/ink/output.ts:268`](../../../claude-code-main/src/ink/output.ts#L268)

**为什么这么设计**  
三个池化 + 位打包换来三件事：

1. **diff 变成整数比较**。`findNextDiff` 直接比 `a[w0] !== b[w0] || a[w1] !== b[w1]`，一次比较覆盖字符、样式、超链接、宽度的全部差异。注释说这套布局「halves memory accesses in diffEach (2 int loads vs 4) and enables future SIMD comparison via Bun.indexOfFirstDifference」。
2. **样式串只在「切换」时生成**。`StylePool.intern(styles)` 把 `AnsiCode[]` 去重成 id（key 是各 code 用 `\0` 连接），**偶数 id = 前景类样式，奇数 id = 在空格上也有可见效果的样式**（`hasVisibleSpaceEffect`）。这个奇偶位让渲染时能用一次位掩码判断「这个空格要不要真的写出去」。`StylePool.transition(fromId, toId)` 再按 `(fromId, toId)` 缓存**样式迁移串**（`ansiCodesToString(diffAnsiCodes(...))`），热路径零分配。
3. **宽字符与字素簇安全**。`styledCharsWithGraphemeClustering` 修 ansi-tokenize 把 family emoji 拆成单个 code point 的问题；`writeCellWithStyleStr` 在视口右边界对宽字符做阈值判断（`cell.char.length > 2 ? vw : vw + 1`），避免半个宽字符跨过边界。

**常见误解**  
- 误以为 `Screen` 存的是字符串行。存的是**单元数组**，字符串只在 `log-update` 序列化阶段出现。
- 误以为 `damage` 是精确包围盒。注释说得很清楚：`setCellStyleId`（选择覆盖、搜索高亮）**不追踪 damage**，所以 [`ink.tsx:559`](../../../claude-code-main/src/ink/ink.tsx#L559) 有一句全屏兜底——`didLayoutShift() || selActive || hlActive || prevFrameContaminated` 时把 damage 设成整屏。
- 误以为 `StylePool` 的 id 可以跨屏幕复用。注释明说「IDs are valid across all screens using the same pools」，池被代际重置时（每 5 分钟 `resetPools()`）需要 `migrateScreenPools` 迁移。

---

### 3.7 阶段七：差量刷新的真正引擎（`diffEach` → `LogUpdate` → `optimize` → `write`）

**做什么**  
`Screen.diffEach(prev, next, cb)` 只在 **damage 矩形**内逐单元比较；`LogUpdate.render(prev, next, altScreen, decstbmSafe)` 把差异翻译成 `Patch[]`（相对光标的 `cursorMove`、`styleStr`、`stdout`、`clear`、`clearTerminal`）；`optimize(diff)` 做 7 类合并；`writeDiffToTerminal` 用 BSU/ESU 包住整段序列后一次写出。

**关键锚点**  
[`diffEach @ src/ink/screen.ts:1156`](../../../claude-code-main/src/ink/screen.ts#L1156)、[`render @ src/ink/log-update.ts:123`](../../../claude-code-main/src/ink/log-update.ts#L123)、[`renderFullFrame @ src/ink/log-update.ts:65`](../../../claude-code-main/src/ink/log-update.ts#L65)、[`fullResetSequence_CAUSES_FLICKER @ src/ink/log-update.ts:503`](../../../claude-code-main/src/ink/log-update.ts#L503)、[`optimize @ src/ink/optimizer.ts:16`](../../../claude-code-main/src/ink/optimizer.ts#L16)、[`writeDiffToTerminal @ src/ink/terminal.ts:190`](../../../claude-code-main/src/ink/terminal.ts#L190)、[`SYNC_OUTPUT_SUPPORTED @ src/ink/terminal.ts:183`](../../../claude-code-main/src/ink/terminal.ts#L183)、[`Patch @ src/ink/frame.ts:73`](../../../claude-code-main/src/ink/frame.ts#L73)、[`writeDiffToTerminal @ src/ink/ink.tsx:736`](../../../claude-code-main/src/ink/ink.tsx#L736)

**如何避免全屏重绘**  
四道闸门叠加：

1. **树级**：blit（阶段五）让未变子树根本不写单元。
2. **单元级**：`diffEach` 只走 `next.damage ∪ prev.damage`，并且遇到「尺寸变大」时把新增行列并进比较区。注释点出关键前提：缓冲每帧被 `resetScreen` 清零，所以「新帧是空白」这件事不需要比较，只需比较「曾经写过的地方」。
3. **补丁级**：`optimize` 合并连续 `cursorMove`、折叠连续 `cursorTo`、拼接相邻 `styleStr`（**不能丢前一个**——注释解释：`styleStr` 是迁移差分不是设置器，丢掉第一个会让背景复位泄漏进后续 `\e[2J`）、去重同 URI 超链接、抵消 `cursorHide`/`cursorShow` 对、删零值 `clear`。
4. **写入级**：`writeDiffToTerminal` 在没有 diff 时**直接 return**（零 write）；有 diff 时可用 BSU/ESU（DEC 2026 同步输出）包住，让终端原子提交。

**哪些情况会退化**（`log-update.ts` 里 5 处 `fullResetSequence_CAUSES_FLICKER`，函数名本身就是诅咒）

| 触发条件 | 代码位置 | 原因 |
| --- | --- | --- |
| 视口变矮，或（宽非 0 时）宽度变化 | [`log-update.ts:146`](../../../claude-code-main/src/ink/log-update.ts#L146) | 变宽会让文本重新换行，无法预测新布局 |
| 上一帧有 scrollback、下一帧缩到视口内、且在缩小 | [`log-update.ts:218`](../../../claude-code-main/src/ink/log-update.ts#L218) | 终端 clear 不能把 scrollback 拉回可见区 |
| 稳态下 diff 命中 scrollback 行（`y < viewportY+1`） | [`log-update.ts:242`](../../../claude-code-main/src/ink/log-update.ts#L242) | 滚出视口的行物理上无法局部更新 |
| 收缩需要清掉的行数 > 视口高度 | [`log-update.ts:266`](../../../claude-code-main/src/ink/log-update.ts#L266) | `eraseLines` 只能在视口内工作 |
| 逐行渲染过程中发现 `needsFullReset` | [`log-update.ts:383`](../../../claude-code-main/src/ink/log-update.ts#L383) | 同一原因，延迟到渲染中途才发现 |

**滚动区（scrollback）如何维护**  
主屏模式下 Ink **不维护 scrollback**，而是靠「光标总在内容底部 + 只向下追加」这个不变量：[`renderer.ts:172`](../../../claude-code-main/src/ink/renderer.ts#L172) 设 `cursor.y = screen.height`（内容底部），`log-update` 里所有移动都是**相对**的（注释：「We have to use purely relative operations to manipulate the cursor since we don't know its starting point」）。内容长到超过视口时，末尾的光标恢复会自然触发终端滚动，把顶部行挤进 scrollback。一旦需要改动的行已经在 scrollback 里，就只能整屏重置——这就是那 5 处退化的来源。

alt-screen 模式反过来：`ALT_SCREEN_ANCHOR_CURSOR` 把 `prevFrame.cursor` 强制成 `(0,0)`，每帧开头写 `CSI H` 复位物理光标（自愈 tmux 状态栏刷新之类的外部扰动），并把 `viewport.height` 伪造成 `terminalRows + 1`（[`renderer.ts:160`](../../../claude-code-main/src/ink/renderer.ts#L160)），让 `shouldClearScreen` 的「内容刚好填满即视为溢出」判据永不触发。滚动交给 `ScrollBox` 的 `scrollTop` + `DECSTBM`（`setScrollRegion` + `csiScrollUp/Down`）+ `shiftRows` 硬件滚动，避免重写整个滚动区。

**为什么这么设计**  
终端的「重绘」有两种物理代价完全不同的形态：写一个单元（几十字节）和清整屏（一次 `ED` + 全量重画，用户能看见闪）。差量刷新的目标不是「少写字节」，而是**避免第二种**。这解释了为什么 `optimize` 宁可多做几轮合并也要把补丁压到最少，也解释了为什么 5 处退化判据都写得那么保守——它们宁可多闪一次，也不允许出现「滚动区错位」这种需要用户手动 `clear` 才能恢复的状态。另一条硬约束是**光标位置不可知**：`log-update` 只能假设「上一帧结束时我在 `prev.cursor`」，全部用相对移动；任何外部因素（tmux 状态栏、`Cmd+K`、SSH 重连）扰动物理光标，相对移动就会累积漂移。alt-screen 的每帧 `CSI H` 与主屏的「`prevHadScrollback` 加 1 行补偿」都是在修补这个不可知性。

**常见误解**  
- 误以为「差量刷新 = 只重画变化的行」。粒度是**单元**，不是行；一行里只有一个字符变也只会产生一次 `cursorMove` + 一个字符。
- 误以为全屏 reset 是 bug。它是**正确性兜底**：那些场景下局部更新在物理上不可能，硬做只会让滚动区错位。函数名 `_CAUSES_FLICKER` 是作者在提醒「这里必然闪一下，别以为是性能问题」。
- 误以为 `SYNC_OUTPUT_SUPPORTED` 是「终端一定支持」。`decstbmSafe` 传的是 `SYNC_OUTPUT_SUPPORTED`，注释说明 tmux 不实现 DEC 2026，所以要在「有中间态但字节少」和「无中间态但字节多」之间二选一。
- 误以为 [`frame.ts:105`](../../../claude-code-main/src/ink/frame.ts#L105) 的 `shouldClearScreen` 在跑。本树中它只有定义，唯一提及是 [`renderer.ts:153`](../../../claude-code-main/src/ink/renderer.ts#L153) 的一行注释（见 open_questions）。

---

### 3.8 阶段八：长会话下的组件层（memo、虚拟化、冷冻）

**做什么**  
三层防线：`Messages` 的**自定义 memo 比较函数**挡住大部分无关重渲染；`VirtualMessageList` + `useVirtualScroll` 在 fullscreen 下只挂载可视区 ± overscan 的消息；`OffscreenFreeze` 把滚出视口的子树「冻」在上次可见时的元素引用上，让 React 直接 bail。

**关键锚点**  
[`Messages @ src/components/Messages.tsx:741`](../../../claude-code-main/src/components/Messages.tsx#L741)、[`setsEqual @ src/components/Messages.tsx:734`](../../../claude-code-main/src/components/Messages.tsx#L734)、[`MAX_MESSAGES_WITHOUT_VIRTUALIZATION @ src/components/Messages.tsx:307`](../../../claude-code-main/src/components/Messages.tsx#L307)、[`areMessageRowPropsEqual @ src/components/MessageRow.tsx:342`](../../../claude-code-main/src/components/MessageRow.tsx#L342)、[`MessageRow @ src/components/MessageRow.tsx:382`](../../../claude-code-main/src/components/MessageRow.tsx#L382)、[`VirtualMessageList @ src/components/VirtualMessageList.tsx:289`](../../../claude-code-main/src/components/VirtualMessageList.tsx#L289)、[`useVirtualScroll @ src/hooks/useVirtualScroll.ts:142`](../../../claude-code-main/src/hooks/useVirtualScroll.ts#L142)、[`OffscreenFreeze @ src/components/OffscreenFreeze.tsx:23`](../../../claude-code-main/src/components/OffscreenFreeze.tsx#L23)、[`useTerminalViewport @ src/ink/hooks/use-terminal-viewport.ts:29`](../../../claude-code-main/src/ink/hooks/use-terminal-viewport.ts#L29)、[`InVirtualListContext @ src/components/messageActions.tsx:209`](../../../claude-code-main/src/components/messageActions.tsx#L209)、[`StreamingMarkdown @ src/components/Markdown.tsx:186`](../../../claude-code-main/src/components/Markdown.tsx#L186)、[`FullscreenLayout @ src/components/FullscreenLayout.tsx:270`](../../../claude-code-main/src/components/FullscreenLayout.tsx#L270)

**`OffscreenFreeze` 解决什么**  
注释把因果讲透了：视口之上的任何内容变化都会迫使 `log-update.ts` 做全屏 reset（它无法局部更新已滚出的行）。对**按定时器更新**的内容（spinner、计时器）来说，这意味着每 tick 一次 reset。`OffscreenFreeze` 在 `isVisible === false` 时返回 `useRef` 里缓存的**同一个 ReactElement 引用**——React 的 reconciler 对相同元素引用直接 bail，子树不重渲染，diff 为零。缓存**只有一格深**：滚回可见后的第一次重渲染就会取到实时的 children。

两个反直觉细节：①组件里写了 `'use no memo'`，注释解释「reading cached.current in the return is the entire freeze mechanism — memoizing this component would defeat it」；②`inVirtualList` 时**不冻结**，因为虚拟列表没有终端 scrollback，`ScrollBox` 在视口内裁剪，冻结反而会挡住 click-to-expand（`useTerminalViewport` 的可见性与 ScrollBox 的虚拟滚动位置可能不一致）。

**长会话如何虚拟化**  
`useVirtualScroll(scrollRef, itemKeys, columns)` 维护三样东西：

- `heightCache: Map<itemKey, number>` —— 每个 item 的真实 Yoga 高度，由 `measureRef` 在 `useLayoutEffect` 里回填；未测量的用 `DEFAULT_ESTIMATE = 3`（**故意低估**，注释解释：高估会留白，低估只是多挂几个）。
- `offsets: Float64Array` —— 前缀和，惰性重建（`offsetVersionRef` 版本号比对，`useMemo` 外做，避免 setState 触发的额外 commit）。
- `range = [start, end]` —— 由 `scrollTop`、`pendingDelta`、`viewportH`、`isSticky` 共同决定，两端各留 `OVERSCAN_ROWS = 80` 行余量；`MAX_MOUNTED_ITEMS = 300` 兜底；`SLIDE_STEP = 25` 限制**单次 commit 新挂载的 item 数**（注释：PESSIMISTIC_HEIGHT=1 时一次要挂 194 个，每个新 `MessageRow` ≈1.5ms，合计约 290ms 同步阻塞）。

重渲染闸门是 `useSyncExternalStore`，快照把 `scrollTop + pendingDelta` **量化到 `SCROLL_QUANTUM = OVERSCAN_ROWS >> 1`**（40 行）的桶里，`Object.is` 对同桶的小滚动视为未变 → 大部分滚轮 tick 不触发 React commit，只由 `ScrollBox.forceRender` 让 Ink 用真实 `scrollTop` 重绘。`columns` 变化时高度缓存按 `oldCols/newCols` **缩放**而不是清空（清空会让悲观回退遍历挂载约 190 个 item），并冻结挂载范围 2 帧。

`VirtualMessageList` 还做了两项针对性优化：`keysRef` 增量维护 key 数组（避免 27k 消息每条一次 O(n) 重建），以及**稳定化的 click/hover 回调**——注释记录了实测：per-item 闭包是 `operationNewArrowFunction` 的 leaf，占快速滚动时 GC 时间的 16%（3 闭包 × 60 mounted × 10 commits/s = 1800 闭包/s），改成「按 itemKey 绑定的稳定回调」后 `VirtualItem.memo` 能对约 35 个未变 item bail。

非 fullscreen 路径没有 ScrollBox，走 `MAX_MESSAGES_WITHOUT_VIRTUALIZATION = 200` 的**滑动窗口上限**，且切片边界用 **UUID 锚点**而不是计数（注释：`slice(-200)` 每次追加都会从头部丢一条，导致 scrollback 位移 + 每轮全屏 reset；量化到 50 条仍会在压缩/collapse 重组时抖动）。

**为什么这么设计**  
这三层各自对付一种不同的浪费，不能互相替代。`Messages` 的 memo 对付的是**上游状态抖动**（回调重建、数组重建、Set 重建），它不需要知道屏幕上有什么；`VirtualMessageList` 对付的是**规模**（27k 消息时 fiber 与 Yoga 内存会到 GB 级，注释里记了实测：约 2000 条消息即产生 3000 行屏幕、约 500 MB fiber，并把进程推入 GC 死亡螺旋——观测到 59 GB RSS、每秒 14k 次 mmap/munmap）；`OffscreenFreeze` 对付的是**位置**（内容已在 scrollback，改它就是全屏 reset）。三者叠加后，流式 token 的实际成本只剩「最后一条消息的最后一两行」。

**常见误解**  
- 误以为 `Messages` 的 memo 是浅比较。它是**手写比较函数**：跳过 9 个回调/ref 类 key（`onOpenRateLimitOptions`、`scrollRef`、`trackStickyPrompt`、`setCursor`、`cursorNavRef`、`jumpRef`、`onSearchMatchesChange`、`scanElement`、`setPositions`），并对 4 个 key 做**语义比较**：`streamingToolUses` 只比 `contentBlock` 引用、`inProgressToolUseIDs` 用 `setsEqual`、`unseenDivider` 比 `firstUnseenUuid` + `count`、`tools` 只比 `name`。`streamingThinking` **故意不特殊处理**（注释：「changes frequently - always re-render when it changes」）。
- 误以为 `MessageRow` 也这么宽松。它更严：先 `prev.message !== next.message` 直接 false（必须重渲染），再 `screen`/`verbose`/`columns`/`latestBashOutputUUID` 的**身份变化而非值**比较，最后用 `isMessageStreaming` 与 `allToolsResolved` 判定「只有真正静态的消息才 bail」。`lastThinkingBlockId` 变化**只对该消息确实含 thinking 内容时**才打破 memo（注释标注 CC-941：否则每次 thinking 开始/结束会把整屏 scrollback 全部重渲染）。
- 误以为 `OffscreenFreeze` 是 `React.memo` 的替代。它冻的是**元素引用**，不是 props；而且只在「滚出视口」时生效。
- 误以为 fullscreen 是默认。`isFullscreenEnvEnabled()` 的判定是：显式 `CLAUDE_CODE_NO_FLICKER` 优先，tmux -CC 下自动关闭，否则 `process.env.USER_TYPE === 'ant'` 才默认开。**外部用户默认走非虚拟化的 200 条窗口**。

---

### 3.9 阶段九：流式消息的重渲染边界

**做什么**  
SSE 的 `content_block_delta` / `text_delta` 到达 `handleMessageFromStream`，它把增量同时喂给三个下游：`onUpdateLength`（只更新长度计数器，给 spinner 的 OTPS/吞吐指标用）、`onStreamingText`（拼字符串）、以及 tool_use 增量走 `onStreamingToolUses`。

**关键锚点**  
[`handleMessageFromStream @ src/utils/messages.ts:2930`](../../../claude-code-main/src/utils/messages.ts#L2930)、[`text_delta @ src/utils/messages.ts:3050`](../../../claude-code-main/src/utils/messages.ts#L3050)、[`onUpdateLength @ src/utils/messages.ts:3052`](../../../claude-code-main/src/utils/messages.ts#L3052)、[`onStreamingText @ src/screens/REPL.tsx:1464`](../../../claude-code-main/src/screens/REPL.tsx#L1464)、[`setStreamingText @ src/screens/REPL.tsx:1461`](../../../claude-code-main/src/screens/REPL.tsx#L1461)、[`visibleStreamingText @ src/screens/REPL.tsx:1473`](../../../claude-code-main/src/screens/REPL.tsx#L1473)、[`StreamingMarkdown @ src/components/Markdown.tsx:186`](../../../claude-code-main/src/components/Markdown.tsx#L186)

**哪些重渲染、哪些被 memo 掉**  

| 层 | 行为 | 依据 |
| --- | --- | --- |
| `REPL` | `setStreamingText(f)` 每 delta 一次 setState。注释明说「set state directly per delta (Ink's 16ms render throttle batches rapid updates)」——**靠下游节流吸收频率** | [`REPL.tsx:1458-1466`](../../../claude-code-main/src/screens/REPL.tsx#L1458-L1466) |
| `visibleStreamingText` | 用 `substring(0, lastIndexOf('\n') + 1)` **截掉最后一行**，让文本「逐行」而不是「逐字符」出现；`reducedMotion` 时整段隐藏 | [`REPL.tsx:1473`](../../../claude-code-main/src/screens/REPL.tsx#L1473) |
| `Messages` | 因 `streamingText` prop 变化而重渲染（memo 比较函数里没有为它开特例 → 走 `prev[key] !== next[key]` 返回 false） | [`Messages.tsx:741`](../../../claude-code-main/src/components/Messages.tsx#L741) |
| 已完成的 `MessageRow` | **不重渲染**。`message` 引用未变 + 非 streaming + 工具全部 resolved → `areMessageRowPropsEqual` 返回 true | [`MessageRow.tsx:342`](../../../claude-code-main/src/components/MessageRow.tsx#L342) |
| `StreamingMarkdown` | 重渲染，但**只 lex 不稳定后缀**：`stablePrefixRef` 只在「最后一个非 space token 之前」推进边界，`marked.lexer(stripped.substring(boundary))` 的复杂度是 O(不稳定长度) 而非 O(全文)；`stablePrefix` 交给 `<Markdown>` 的 `useMemo([children, ...])` 缓存，永不重新解析 | [`Markdown.tsx:203-234`](../../../claude-code-main/src/components/Markdown.tsx#L203-L234) |
| spinner / 计时器 | 若已滚入 scrollback，被 `OffscreenFreeze` 冻住，零 diff | [`OffscreenFreeze.tsx:39-42`](../../../claude-code-main/src/components/OffscreenFreeze.tsx#L39-L42) |

`StreamingMarkdown` 也带 `'use no memo'`，理由同样是「reads and writes stablePrefixRef.current during render by design」——React Compiler 无法证明边界单调推进，自动记忆化会拿到过期边界。

**为什么这么设计**  
流式文本的根本矛盾是：每个 token 都要可见（不能等整段），但每个 token 都重新解析全部 Markdown 会 O(n²)。解法是**把「已定型的块」和「正在长的块」切开**——`marked.lexer` 正确处理未闭合代码围栏（当成单个 token），所以「最后一个非 space token 之前」一定是安全边界，且该边界单调前进，ref 变异在 StrictMode 双渲染下幂等。

**常见误解**  
- 误以为每 token 都重排整屏。`visibleStreamingText` 的截断 + blit + damage 三条一起保证只有最后一两行变化。
- 误以为 `streamingText` 进 `AppState`。它是 **REPL 的局部 `useState`**，不进外部 store——否则每次 delta 会让所有 `useAppState` 订阅者重渲染。
- 误以为「截到最后换行」是显示 bug。注释说明这是刻意的：隐藏正在生成的那一行，避免字符级抖动。
- 误以为 `Messages` 的重渲染就等于「重渲染所有消息」。它重渲染的是容器；子 `MessageRow` 各自被 memo 挡住。

---

### 3.10 阶段十：输入框（多行、粘贴、`@` 补全、`!` 模式、历史、光标与选区）

**做什么**  
`PromptInput` 是输入子系统的壳：它把 `TextInput`（或 vim 下的 `VimTextInput`）的受控状态、补全、历史、粘贴、footer 提示、队列消息、stash 组装起来；`useTextInput` 是真正的编辑内核（光标移动、删除、kill ring、换行）；`BaseTextInput` 是渲染层（占位符、高亮、插入符反显）。

**关键锚点**  
[`PromptInput @ src/components/PromptInput/PromptInput.tsx:194`](../../../claude-code-main/src/components/PromptInput/PromptInput.tsx#L194)、[`onSubmit @ src/components/PromptInput/PromptInput.tsx:984`](../../../claude-code-main/src/components/PromptInput/PromptInput.tsx#L984)、[`chat:submit @ src/components/PromptInput/PromptInput.tsx:1647`](../../../claude-code-main/src/components/PromptInput/PromptInput.tsx#L1647)、[`VimTextInput @ src/components/PromptInput/PromptInput.tsx:2243`](../../../claude-code-main/src/components/PromptInput/PromptInput.tsx#L2243)、[`useTextInput @ src/hooks/useTextInput.ts:73`](../../../claude-code-main/src/hooks/useTextInput.ts#L73)、[`getModeFromInput @ src/components/PromptInput/inputModes.ts:16`](../../../claude-code-main/src/components/PromptInput/inputModes.ts#L16)、[`useHistorySearch @ src/hooks/useHistorySearch.ts:15`](../../../claude-code-main/src/hooks/useHistorySearch.ts#L15)、[`useTypeahead @ src/hooks/useTypeahead.tsx:353`](../../../claude-code-main/src/hooks/useTypeahead.tsx#L353)、[`extractCompletionToken @ src/hooks/useTypeahead.tsx:261`](../../../claude-code-main/src/hooks/useTypeahead.tsx#L261)、[`usePasteHandler @ src/hooks/usePasteHandler.ts:30`](../../../claude-code-main/src/hooks/usePasteHandler.ts#L30)、[`maybeTruncateMessageForInput @ src/components/PromptInput/inputPaste.ts:20`](../../../claude-code-main/src/components/PromptInput/inputPaste.ts#L20)、[`PASTE_THRESHOLD @ src/utils/imagePaste.ts:30`](../../../claude-code-main/src/utils/imagePaste.ts#L30)、[`PASTE_START @ src/ink/termio/csi.ts:277`](../../../claude-code-main/src/ink/termio/csi.ts#L277)、[`Cursor @ src/utils/Cursor.ts:151`](../../../claude-code-main/src/utils/Cursor.ts#L151)、[`useDeclaredCursor @ src/ink/hooks/use-declared-cursor.ts:25`](../../../claude-code-main/src/ink/hooks/use-declared-cursor.ts#L25)

**多行**：`useTextInput({ multiline })`（[`useTextInput.ts:84`](../../../claude-code-main/src/hooks/useTextInput.ts#L84) 默认 `false`，PromptInput 传 true）。多行影响的是**上下方向键语义**：光标先尝试按「视觉行」移动，失败才落到历史（注释：`history:previous`/`history:next` 故意**不在** keybinding 里注册，而是作为 `onHistoryUp`/`onHistoryDown` 传给 TextInput，让 `upOrHistoryUp`/`downOrHistoryDown` 先试光标移动再回落历史）。换行输入支持反斜杠+回车（Apple Terminal 等）与 Shift+Enter（依赖 terminal setup 是否安装）。

**粘贴**：三层。
1. **终端层**：`parseMultipleKeypresses` 识别 bracketed paste 标记 `PASTE_START`/`PASTE_END`，把中间内容**整体作为一个** `createPasteKey(buffer)` 发出（[`parse-keypress.ts:233-240`](../../../claude-code-main/src/ink/parse-keypress.ts#L233-L240)）。注释说明**空粘贴也要发**，因为 macOS 的剪贴板图片检测依赖这个空事件。
2. **Hook 层**：`usePasteHandler` 把连续到达的文本 chunk 攒成一次粘贴（`chunks` + `timeoutId`），并提供 `isPasting` 给 footer 显示进度；用 `pastePendingRef` 解决「粘贴与回车落在同一 `discreteUpdates` 批次时提交了旧输入」的竞态。
3. **内容层**：超过 `PASTE_THRESHOLD = 800` 字符或超过 `maxLines` 时走 `maybeTruncateMessageForInput`，把长文替换成 `[Pasted text #N]` 占位符，真实内容进 `pastedContents`（`Record<number, PastedContent>`）。

**`@` 补全**：`useTypeahead` 的 `extractCompletionToken(text, cursorPos, includeAtSymbol)` 有两个快路径——带引号的 `@"..."`（`isQuoted`）和「前一个字符是空白或行首」的 `@token`（`AT_TOKEN_HEAD_RE`），且会**把光标之后的路径字符合并进 token**，避免在 token 中间时补全抖动。替换时 `formatReplacement` 按需补 `@` 前缀与引号（路径含空格）。补全源是 `fileSuggestions` 的后台索引（`startBackgroundCacheRefresh` / `onIndexBuildComplete`）。

**`!` 模式（bash mode）**：`inputModes.ts` 是全部实现——`getModeFromInput` 判 `startsWith('!')` 返回 `'bash'`，`getValueFromInput` 去掉首字符，`isInputModeCharacter` 只认单独一个 `!`，`prependModeCharacterToInput` 反向拼回。模式随输入提交进 `handlePromptSubmit` 的 `mode` 参数，由 `processUserInput` 分流（本流程不展开执行语义）。

**历史搜索**：两种。①**前缀/相关历史**：`useHistorySearch` 订阅输入变化，返回 `historyQuery`/`historyMatch`/`historyFailedMatch`，命中时可直接 `onSubmit(entry.display)` 并恢复 `pastedContents`；②**全文搜索对话框**：`HistorySearchInput` 走独立的模态 UI。方向键历史另走 `useArrowKeyHistory`。

**光标与选中区**：光标是**纯文本偏移量** `cursorOffset`（`useTextInput` 收 `externalOffset` + `onOffsetChange`，内部用 `Cursor.fromText(text, columns, offset)` 把它映射成「第几视觉行、第几列」）。渲染层由 `BaseTextInput` 把插入符位置的字符**反显**（`useDeclaredCursor` 再把终端**物理**光标停到同一处，让 IME 预编辑与读屏器跟上）。终端级拖选是另一套：`SelectionState` + `startSelection`/`extendSelection`/`applySelectionOverlay`，在 **alt-screen 下**把选区直接写成「反转样式单元」（`setCellStyleId`），让 diff 把选区当成普通单元变化搬运；`click`/`drag` 由 `hit-test.ts` 的 `hitTest` 在 Yoga 缓存矩形里命中 DOM 节点，再走 `onClick`/`onMouseEnter` 冒泡。

**为什么这么设计**  
终端没有「输入控件」，只有字节流。所以输入被拆成三个正交职责：**字节→语义键**（`parse-keypress`）、**键→编辑动作**（`useTextInput`/`useVimInput`）、**编辑状态→渲染**（`BaseTextInput`）。光标用偏移量而非坐标，是因为换行/换列会随终端宽度变化，偏移量是唯一稳定的锚。选区走屏幕缓冲而不是 DOM，是因为复制要跨过「已经被 blit 过、没有对应 React 节点」的单元。

**常见误解**  
- 误以为 `!` 模式是斜杠命令的一种。它是**输入模式**（`PromptInputMode`），在 `processUserInput` 里分流到 bash 分支，不经过 `getCommands` 的命令表。
- 误以为粘贴是「把字符一个个塞进输入框」。bracketed paste 一到就是**一个** paste key；超过 800 字符还会被替换成占位符。
- 误以为 vim 模式是另一套输入框实现。[`PromptInput.tsx:2243`](../../../claude-code-main/src/components/PromptInput/PromptInput.tsx#L2243) 只是三元切换 `<VimTextInput>` / `<TextInput>`，而 `VimTextInput` 内部仍调 `useVimInput` → `useTextInput`（[`useVimInput.ts:46`](../../../claude-code-main/src/hooks/useVimInput.ts#L46)），vim 的 motion/operator 是在 `useTextInput` 之上的一层状态机。
- 误以为终端光标位置由 React 决定。`frame.cursor` 恒在内容底部（[`renderer.ts:172`](../../../claude-code-main/src/ink/renderer.ts#L172)）供 `log-update` 的相对移动使用；真正给用户看的物理光标由 `cursorDeclaration` 单独平移（`displayCursor` 单独追踪）。

---

### 3.11 阶段十一：状态管理（为什么是外部 store 而不是 Context）

**做什么**  
`AppState` 是一个 `DeepImmutable<{...}>` 大对象（settings、model、permission context、footer 选中项、bridge 状态、teammate 视图……）。`createStore(initialState, onChange?)` 给出 `getState`/`setState`/`subscribe` 三个方法；`AppStateProvider` 用 `useState(() => createStore(getDefaultAppState(), onChangeAppState))` 建一次 store，再用 `AppStoreContext` 下放；`useAppState(selector)` 用 `useSyncExternalStore` 订阅。

**关键锚点**  
[`AppState @ src/state/AppStateStore.ts:89`](../../../claude-code-main/src/state/AppStateStore.ts#L89)、[`getDefaultAppState @ src/state/AppStateStore.ts:456`](../../../claude-code-main/src/state/AppStateStore.ts#L456)、[`createStore @ src/state/store.ts:10`](../../../claude-code-main/src/state/store.ts#L10)、[`useAppState @ src/state/AppState.tsx:142`](../../../claude-code-main/src/state/AppState.tsx#L142)、[`onChangeAppState @ src/state/onChangeAppState.ts:43`](../../../claude-code-main/src/state/onChangeAppState.ts#L43)、[`App @ src/components/App.tsx:19`](../../../claude-code-main/src/components/App.tsx#L19)（注入 `onChangeAppState`）

**结构**：`getDefaultAppState()` 先 `require('../utils/teammate.js')`（注释：lazy require 避免与 teammate 循环依赖）判定初始权限模式，再返回字面量，包含 `settings`（`getInitialSettings()`）、`tasks`、`toolPermissionContext`、`mainLoopModel`、`verbose`、`expandedView`、`isBriefOnly`、`footerSelection`、`viewSelectionMode`、`coordinatorTaskIndex`、`spinnerTip`、`agent`、`kairosEnabled`、`remoteSessionUrl` 等。只有一个字段是可选的（`showTeammateMessagePreview?`，注释：只在 `ENABLE_AGENT_SWARMS` 为真时存在，为 dead code elimination）。

**为什么是外部 store**  

1. **`useSyncExternalStore` 才能做「按切片订阅」**。`useAppState(s => s.verbose)` 的 selector 结果用 `Object.is` 比较，只有该切片变了才重渲染。Context 的粒度是 Provider 的 value 对象，任何字段变化都会让全部消费者重渲染——在 10 万行 UI 下不可接受。注释还写了两条使用守则：不要返回新对象（`Object.is` 永远不等），要选已有子对象引用。
2. **非 React 代码要读写同一份状态**。`onChangeAppState` 在 store 之外做副作用（`notifySessionMetadataChanged`、`notifyPermissionModeChanged`、`updateSettingsForSource`、清 auth 缓存），这些是普通函数调用，不该由组件 effect 承担。`useSetAppState()` 还刻意**不订阅**，返回 `store.setState` 这个稳定引用，让「只写不读」的组件永不因状态变化重渲染。
3. **`onChangeAppState` 是「所有写的唯一收口」**。注释解释得很具体：权限模式改动原本有 8+ 条变更路径，只有 2 条会通知 CCR，导致 `external_metadata.permission_mode` 长期陈旧；把判定挂在 store 的 `onChange` 上，任何 `setState` 都自动同步，调用点零改动。它还做了**外部化后再比较**（`toExternalPermissionMode`）——`default→bubble→default` 这种内部差异对外部是噪声，不通知。

一次 state 变更的完整链路：`setState(updater)` → `Object.is(next, prev)` 相同则**直接 return**（零成本 bailout）→ 赋新值 → `onChange?.({newState, oldState})` → 逐个 `listener()` → React 侧 `useSyncExternalStore` 触发重渲染 → reconciler 提交 → 阶段三的 `scheduleRender` 排队。

**为什么这么设计**  
根因是**订阅粒度必须小于状态粒度**。终端 UI 里高频变化的状态（spinner、流式长度、footer 高亮、选中 agent）和低频配置（settings、model、permission mode）住在同一个对象里；Context 的下发单位是 value 对象，一次 `setState` 造出新对象 → 所有消费者重渲染。而 `useSyncExternalStore` 允许每个消费者自带 selector，配合 `DeepImmutable` 保证的引用稳定，能做到「只有我关心的那个字段变了才重渲染」。第二条原因是**副作用要能跨 React 边界**：`onChangeAppState` 干的事（通知 CCR、写 settings、清缓存）既不属于某个组件，也不能放进 `useEffect`（会晚一帧、且组件未挂载时丢失）。挂到 store 的 `onChange` 上，它就变成「任何写路径必然经过的同步点」。

**常见误解**  
- 误以为 `onChangeAppState` 是「渲染后副作用」。它在 **`setState` 内部同步执行**，早于任何 React 重渲染。
- 误以为 `setState` 每次都会通知。`Object.is` 相同直接 return，`onChange` 与 listeners 都不会跑。
- 误以为 `DeepImmutable` 只是类型装饰。它是**约束**：正因为没人原地改，`Object.is` 才能当变更判据，memo 才能靠引用比较。
- 误以为 `AppStateProvider` 可以嵌套。[`AppState.tsx:46`](../../../claude-code-main/src/state/AppState.tsx#L46) 检测到 `HasAppStateContext` 就抛错。

---

### 3.12 阶段十二：键位系统与 vim 的切入位置

**做什么**  
三层：`parse-keypress` 把字节流切成 `ParsedKey`/`ParsedMouse`/`ParsedResponse`；`keybindings/` 把「动作名 + 上下文 + 和弦」做成可解析、可校验、可显示的表；`useKeybinding` 把「动作名 → handler」注册进 `KeybindingContext`，并在每次按键时按上下文优先级解析。

**关键锚点**  
[`parseMultipleKeypresses @ src/ink/parse-keypress.ts:213`](../../../claude-code-main/src/ink/parse-keypress.ts#L213)、[`ParsedKey @ src/ink/parse-keypress.ts:543`](../../../claude-code-main/src/ink/parse-keypress.ts#L543)、[`processInput @ src/ink/components/App.tsx:309`](../../../claude-code-main/src/ink/components/App.tsx#L309)、[`processKeysInBatch @ src/ink/components/App.tsx:444`](../../../claude-code-main/src/ink/components/App.tsx#L444)、[`useInput @ src/ink/hooks/use-input.ts:92`](../../../claude-code-main/src/ink/hooks/use-input.ts#L92)、[`useKeybinding @ src/keybindings/useKeybinding.ts:33`](../../../claude-code-main/src/keybindings/useKeybinding.ts#L33)、[`KeybindingProvider @ src/keybindings/KeybindingContext.tsx:59`](../../../claude-code-main/src/keybindings/KeybindingContext.tsx#L59)、[`resolveKeyWithChordState @ src/keybindings/resolver.ts:166`](../../../claude-code-main/src/keybindings/resolver.ts#L166)、[`DEFAULT_BINDINGS @ src/keybindings/defaultBindings.ts:32`](../../../claude-code-main/src/keybindings/defaultBindings.ts#L32)、[`parseBindings @ src/keybindings/parser.ts:191`](../../../claude-code-main/src/keybindings/parser.ts#L191)、[`useVimInput @ src/hooks/useVimInput.ts:34`](../../../claude-code-main/src/hooks/useVimInput.ts#L34)、[`isVimModeEnabled @ src/components/PromptInput/utils.ts:12`](../../../claude-code-main/src/components/PromptInput/utils.ts#L12)、[`resolveMotion @ src/vim/motions.ts:13`](../../../claude-code-main/src/vim/motions.ts#L13)、[`executeOperatorMotion @ src/vim/operators.ts:42`](../../../claude-code-main/src/vim/operators.ts#L42)

**三者关系**  
`parse-keypress` 是**唯一**的字节→语义层，不认识任何动作名；`App.processInput` 把解析结果分派（response → querier、mouse → `handleMouseEvent`、focus → `handleTerminalFocus`、key → `handleInput` + `emit('input')` + `dispatchKeyboardEvent`）；`useInput` 订阅那个 emitter，`useKeybinding` 又建在 `useInput` 之上——所以「键位系统」不是独立监听器，**它就是一层 useInput 消费者**，这也保证了 `stopImmediatePropagation` 的监听顺序稳定（注释：handler 引用必须稳定，否则 `isActive` 切换会让监听器 re-append 到别人后面，破坏优先级）。

解析时的上下文优先级：`[...activeContexts, 自己的 context, 'Global']`，去重保序，**先出现者优先**。`resolveKeyWithChordState` 负责和弦（`ctrl+k ctrl+s`）：ESC 取消 pending；若当前键能延长某个更长和弦则返回 `chord_started`；若和弦已完整则 `match`；`null` 绑定可以**遮蔽**默认绑定（注释：否则 `ctrl+x ctrl+k` 被解绑后 `ctrl+x` 仍会进入 chord-wait，单键绑定永远不触发）。

**vim 在哪切入**  
`isVimModeEnabled()` 读 `getGlobalConfig().editorMode === 'vim'`。命中时 [`PromptInput.tsx:2243`](../../../claude-code-main/src/components/PromptInput/PromptInput.tsx#L2243) 渲染 `<VimTextInput>` 而非 `<TextInput>`；`VimTextInput` 内部 `useVimInput`，而 `useVimInput` 先 `useTextInput({...props, inputFilter: undefined})`（[`useVimInput.ts:46`](../../../claude-code-main/src/hooks/useVimInput.ts#L46)），再在其上叠一层「模式状态机」：`INSERT`/`NORMAL`，`vimStateRef` 存模式与本次插入的文本，`persistentRef` 存 `lastChange`（供 `.` 重放），motion 解析在 `vim/motions.ts`、operator 执行在 `vim/operators.ts`、文本对象在 `textObjects.ts`。

要点：vim **不是**在 keybinding 层做的，而是在 `useTextInput` 之上包一层——因为 vim 的 motion 需要知道「当前光标在第几个字符、行首行尾在哪」，这些只有编辑内核知道。

**为什么这么设计**  
键位分两层，是因为两者的**生命周期与作用域**不同。`parse-keypress` 输出的是「物理按键」，它与界面无关、永不变化；`keybindings/` 输出的是「语义动作」，随界面上下文（Chat / Global / 各模态）变化，且用户可自定义（`loadUserBindings`）。把二者分开，才能做到「用户改了键位表但解析器不动」，也才能让 `useShortcutDisplay` 从同一份表反查出「该显示成什么」。而和弦（chord）必须由 keybinding 层管——它需要「跨多次按键的有状态判定」，这在解析层做会把解析器变成状态机，污染纯函数性。

vim 单独一层的原因更直接：它的语义单位不是「一次按键 = 一个动作」，而是「操作符 + 动作范围」（`d` + `w`），必须知道**文本结构**（词边界、行边界、括号配对），这只有编辑内核能回答。所以 `useVimInput` 站在 `useTextInput` 之上，只在「NORMAL 模式且本次按键不被 vim 消费」时把 `onInput` 透传下去。

**常见误解**  
- 误以为 `useGlobalKeybindings` 是一个 hook 文件。本树里是 `src/hooks/useGlobalKeybindings.tsx`，导出的是**组件** [`GlobalKeybindingHandlers @ src/hooks/useGlobalKeybindings.tsx:36`](../../../claude-code-main/src/hooks/useGlobalKeybindings.tsx#L36)（它渲染 null，只注册 handler），不是 hook。
- 误以为 `Enter` 提交由 keybinding 负责。[`PromptInput.tsx:1637-1642`](../../../claude-code-main/src/components/PromptInput/PromptInput.tsx#L1637-L1642) 注释明确：`chat:submit` **直接注册进 handler registry**（只让 ChordInterceptor 调），默认 Enter 由 `TextInput` 的 `onSubmit` 与 `useTypeahead` 处理；若用 `useKeybindings` 注册，`stopImmediatePropagation` 会挡住补全看到 Enter。
- 误以为所有按键都走 DOM 派发。`dispatchKeyboardEvent`（[`ink.tsx:1269`](../../../claude-code-main/src/ink/ink.tsx#L1269)）是**旁路**：它从 `focusManager.activeElement ?? rootNode` 出发派 `KeyboardEvent`，用于 `onKeyDown`；同时 `emit('input')` 走老的事件发射器路径。两条路都在跑，靠 `preventDefault` 与 `stopImmediatePropagation` 分工。
- 误以为批量按键是逐键处理。`processInput` 把 `keys` 全部塞进**一次** `discreteUpdates(processKeysInBatch, ...)`，注释说明这是为了避免粘贴/连按时触发「Maximum update depth exceeded」。

---

### 3.13 阶段十三：主题与配色如何做到终端兼容

**做什么**  
主题是 6 个具名调色板（`dark`、`light`、`light-daltonized`、`dark-daltonized`、`light-ansi`、`dark-ansi`）+ 一个 `auto` 设置。`ThemeProvider` 把「用户偏好」与「当前实际主题」分开存；`useTheme()` 返回已解析的 `ThemeName`（永不为 `auto`）。颜色最终由 `colorize` 用 chalk 落到 ANSI。

**关键锚点**  
[`Theme @ src/utils/theme.ts:4`](../../../claude-code-main/src/utils/theme.ts#L4)、[`THEME_NAMES @ src/utils/theme.ts:91`](../../../claude-code-main/src/utils/theme.ts#L91)、[`ThemeProvider @ src/components/design-system/ThemeProvider.tsx:43`](../../../claude-code-main/src/components/design-system/ThemeProvider.tsx#L43)、[`getSystemThemeName @ src/utils/systemTheme.ts:24`](../../../claude-code-main/src/utils/systemTheme.ts#L24)、[`colorize @ src/ink/colorize.ts:69`](../../../claude-code-main/src/ink/colorize.ts#L69)、[`applyTextStyles @ src/ink/colorize.ts:176`](../../../claude-code-main/src/ink/colorize.ts#L176)、[`oscColor @ src/ink/terminal-querier.ts:96`](../../../claude-code-main/src/ink/terminal-querier.ts#L96)、[`SYNC_OUTPUT_SUPPORTED @ src/ink/terminal.ts:183`](../../../claude-code-main/src/ink/terminal.ts#L183)、[`getOutputStyleDirStyles @ src/outputStyles/loadOutputStylesDir.ts:26`](../../../claude-code-main/src/outputStyles/loadOutputStylesDir.ts#L26)

**三层兼容策略**  

1. **能力探测 → chalk level**。`colorize.ts` 在模块加载时做两次全局调整：`boostChalkLevelForXtermJs()` 把 xterm.js 系（VS Code / Cursor / code-server / Coder）从 level 2 提到 3（注释：这些终端支持 truecolor 但 `COLORTERM=truecolor` 缺失，chalk 的 supports-color 识别不到），**门槛是 `chalk.level === 2`**，这样 `NO_COLOR` / `FORCE_COLOR=0`（level 0）依然被尊重；`clampChalkLevelForTmux()` 在 `$TMUX` 存在且 level > 2 时**压回 2**（注释：tmux 能正确解析 truecolor 写进自己的 cell buffer，但客户端只在外层终端信任时才转发，否则深色主题上会渲染出错误颜色；`CLAUDE_CODE_TMUX_TRUECOLOR` 是逃生口）。两者按「先 boost 后 clamp」顺序执行，且只算一次（终端/tmux 环境不会中途变）。
2. **颜色语法多形态**。`Color` 是联合类型：`rgb(r,g,b)` / `#hex` / `ansi256(n)` / 具名 ANSI（`ansi:red` 等）。`colorize` 分别用 `chalk.rgb` / `chalk.hex` / `chalk.ansi256` / 对应具名方法；`applyTextStyles` 再叠 dim/bold/italic/underline/strikethrough/inverse。**`light-ansi` / `dark-ansi` 两个主题刻意只用 ANSI 具名色**，让用户自定义的终端调色板生效；`light` 主题则「使用显式 RGB 值以避免用户自定义终端 ANSI 色带来的不一致」（[`theme.ts:112-114`](../../../claude-code-main/src/utils/theme.ts#L112-L114) 的注释）。
3. **`auto` 的解析**。`ThemeProvider` 用 `useState(() => getSystemThemeName())` 种下初值（来自 `$COLORFGBG`，取不到就 `'dark'`），随后在 `feature('AUTO_THEME')` 为真时动态 `import('../../utils/systemThemeWatcher.js')` 起 `watchSystemTheme(internal_querier, setSystemTheme)`，通过 OSC 11 查询终端背景色并持续跟踪——首次轮询会立刻纠正种子值。切换设置到 `auto` 时**重新用缓存种子**，避免 OSC 往返期间闪一下错调色板。

`outputStyles/` 与配色**无关**：`getOutputStyleDirStyles` 加载的是 `.claude/output-styles/*.md` 的 **prompt 文本**（`OutputStyleConfig` 有 `name`/`description`/`prompt`/`source`），是「回答风格」不是「终端样式」。这是本流程最容易误读的一处命名。

**常见误解**  
- 误以为 `outputStyles/` 决定颜色。它加载 Markdown 提示词。
- 误以为 `colorize` 的输出是最终写进终端的字节。`colorize` 产出带 ANSI 的字符串，进 `output.write` 后被 `tokenize` **重新解析成带样式的字符**，再 `StylePool.intern` 成 id——也就是说 ANSI 在这里是**中间表示**，最终写出的是 `StylePool.transition(from, to)` 生成的**最小迁移序列**。
- 误以为 `chalk.level` 调整是局部行为。注释明确：chalk 是单例，这个 clamp **影响整个应用的所有 truecolor 输出**（fg+bg+hex）。
- 误以为 `auto` 只在启动时探测一次。`watchSystemTheme` 是持续订阅（`feature('AUTO_THEME')` 包裹，见 open_questions）。
- 误以为 `ThemeProvider` 由 Ink 提供。`ink.ts` 的 `withTheme` 在 CC 侧包装，注释写着「Ink itself is theme-agnostic」。

**为什么这么设计**  
终端的颜色能力是**运行环境属性**而不是应用属性：同一个二进制在 VS Code 终端、tmux 里、Apple Terminal 里能安全使用的色彩空间完全不同。所以配色决策必须在**模块加载时一次性定档**（`chalk.level` 是单例，改一次全局有效），而不是每次渲染重新探测——探测有成本，且中途变化会撕裂同一帧内不同元素的色彩空间。具名 ANSI 色与显式 RGB 的**双轨**也是同一逻辑：具名色尊重用户自定义调色板（可能被主题/无障碍设置改过），RGB 保证跨终端一致；两个 `-ansi` 主题把选择权交给用户，其余主题自己承担一致性。至于 `auto`，它存在的理由不是「省一次点击」，而是**深色/浅色终端的对比度**——用错底色的调色板会让文字几乎不可读，而用户往往不知道自己终端是深是浅，只能问终端（OSC 11）。

---

## 4. 锚点表

| # | 符号 | 位置 | 说明 |
| --- | --- | --- | --- |
| 1 | `wrappedRender` | [`src/ink/root.ts:107`](../../../claude-code-main/src/ink/root.ts#L107) | 默认导出的异步渲染入口；用空 microtask 保住首帧时序 |
| 2 | `renderSync` | [`src/ink/root.ts:76`](../../../claude-code-main/src/ink/root.ts#L76) | 同步提交：`getInstance` 复用 Ink 实例后 `instance.render` |
| 3 | `render` | [`src/ink.ts:18`](../../../claude-code-main/src/ink.ts#L18) | CC 侧的 render，先用 `ThemeProvider` 包一层再交给 Ink |
| 4 | `Ink` | [`src/ink/ink.tsx:76`](../../../claude-code-main/src/ink/ink.tsx#L76) | Ink 宿主类：样式池、双缓冲 Frame、LogUpdate、reconciler container |
| 5 | `onRender` | [`src/ink/ink.tsx:420`](../../../claude-code-main/src/ink/ink.tsx#L420) | 每帧主流程：renderer → 覆盖层 → log.render → optimize → write |
| 6 | `render` | [`src/ink/ink.tsx:1442`](../../../claude-code-main/src/ink/ink.tsx#L1442) | 把 React 树包进 `<App>` 后 `updateContainerSync` + `flushSyncWork` |
| 7 | `createContainer` | [`src/ink/ink.tsx:262`](../../../claude-code-main/src/ink/ink.tsx#L262) | 用 `ConcurrentRoot` 建 reconciler 容器，根节点是 `ink-root` DOM |
| 8 | `scheduleRender` | [`src/ink/ink.tsx:213`](../../../claude-code-main/src/ink/ink.tsx#L213) | `throttle(queueMicrotask(onRender), 16, {leading,trailing})` |
| 9 | `onComputeLayout` | [`src/ink/ink.tsx:239`](../../../claude-code-main/src/ink/ink.tsx#L239) | 提交期内跑 `setWidth` + `calculateLayout`，保证 layout effect 读到新布局 |
| 10 | `writeDiffToTerminal` | [`src/ink/ink.tsx:736`](../../../claude-code-main/src/ink/ink.tsx#L736) | 帧末唯一写出点，先在 alt-screen 下补 `CSI H` 定位 |
| 11 | `createReconciler` | [`src/ink/reconciler.ts:224`](../../../claude-code-main/src/ink/reconciler.ts#L224) | 自定义 host config 的宿主配置对象入口 |
| 12 | `resetAfterCommit` | [`src/ink/reconciler.ts:247`](../../../claude-code-main/src/ink/reconciler.ts#L247) | 提交期收尾：跑布局、按环境分支触发放射（test 直绘 / 生产 throttle） |
| 13 | `getChildHostContext` | [`src/ink/reconciler.ts:316`](../../../claude-code-main/src/ink/reconciler.ts#L316) | 维护 `isInsideText`，是 `<Box>` 不能嵌在 `<Text>` 里的判据来源 |
| 14 | `createInstance` | [`src/ink/reconciler.ts:331`](../../../claude-code-main/src/ink/reconciler.ts#L331) | 创建 DOM 节点；`ink-text` 在文本内降级为 `ink-virtual-text` |
| 15 | `commitUpdate` | [`src/ink/reconciler.ts:426`](../../../claude-code-main/src/ink/reconciler.ts#L426) | 用 `diff(oldProps,newProps)` 只下推变化的 style 与属性 |
| 16 | `commitMount` | [`src/ink/reconciler.ts:401`](../../../claude-code-main/src/ink/reconciler.ts#L401) | `autoFocus` 的落地：交给 `FocusManager.handleAutoFocus` |
| 17 | `createRenderer` | [`src/ink/renderer.ts:31`](../../../claude-code-main/src/ink/renderer.ts#L31) | 返回帧闭包；复用 `Output` 以保住 charCache |
| 18 | `renderNodeToOutput` | [`src/ink/render-node-to-output.ts:387`](../../../claude-code-main/src/ink/render-node-to-output.ts#L387) | DOM → `Output` 操作的递归遍历，含 blit 快路径 |
| 19 | `blit` | [`src/ink/render-node-to-output.ts:470`](../../../claude-code-main/src/ink/render-node-to-output.ts#L470) | 干净且布局未变的子树整矩形从上一帧拷贝 |
| 20 | `didLayoutShift` | [`src/ink/render-node-to-output.ts:40`](../../../claude-code-main/src/ink/render-node-to-output.ts#L40) | 任意节点缓存位置/尺寸变化或子节点被删即为真，触发全屏 damage |
| 21 | `getMaxWidth` | [`src/ink/get-max-width.ts:27`](../../../claude-code-main/src/ink/get-max-width.ts#L27) | Yoga 的 AtMost 测量宽，需与 `output.width - x` 取 min 才安全 |
| 22 | `Output` | [`src/ink/output.ts:170`](../../../claude-code-main/src/ink/output.ts#L170) | 操作队列 + `charCache`；`get()` 时才真正写单元 |
| 23 | `write` | [`src/ink/output.ts:241`](../../../claude-code-main/src/ink/output.ts#L241) | 只入队，不解析；解析发生在 `get()` 的 `writeLineToScreen` |
| 24 | `get` | [`src/ink/output.ts:268`](../../../claude-code-main/src/ink/output.ts#L268) | 回放 blit/write/clear/noSelect，并累积 `screen.damage` |
| 25 | `Screen` | [`src/ink/screen.ts:366`](../../../claude-code-main/src/ink/screen.ts#L366) | 双 Int32 视图 + 字符/样式/超链接池 + damage + noSelect + softWrap |
| 26 | `StylePool` | [`src/ink/screen.ts:112`](../../../claude-code-main/src/ink/screen.ts#L112) | 样式去重成 id；奇偶位编码「空格上是否可见」 |
| 27 | `transition` | [`src/ink/screen.ts:153`](../../../claude-code-main/src/ink/screen.ts#L153) | 按 `(fromId,toId)` 缓存 ANSI 迁移串，热路径零分配 |
| 28 | `setCellAt` | [`src/ink/screen.ts:693`](../../../claude-code-main/src/ink/screen.ts#L693) | 单元写入 + 边界裁剪 + damage 合并的唯一入口 |
| 29 | `blitRegion` | [`src/ink/screen.ts:858`](../../../claude-code-main/src/ink/screen.ts#L858) | 整块内存拷贝，连带 `noSelect` 与 `softWrap` |
| 30 | `diffEach` | [`src/ink/screen.ts:1156`](../../../claude-code-main/src/ink/screen.ts#L1156) | 只遍历 `next.damage ∪ prev.damage`，尺寸变化时并入新增行列 |
| 31 | `LogUpdate` | [`src/ink/log-update.ts:43`](../../../claude-code-main/src/ink/log-update.ts#L43) | 屏幕差 → `Patch[]`；持有 `VirtualScreen` 做相对光标记账 |
| 32 | `render` | [`src/ink/log-update.ts:123`](../../../claude-code-main/src/ink/log-update.ts#L123) | 5 处退化判据都在这个函数体内，非 TTY 直接全帧 |
| 33 | `fullResetSequence_CAUSES_FLICKER` | [`src/ink/log-update.ts:503`](../../../claude-code-main/src/ink/log-update.ts#L503) | 唯一正确的退路：`clearTerminal` + 全帧重绘 |
| 34 | `optimize` | [`src/ink/optimizer.ts:16`](../../../claude-code-main/src/ink/optimizer.ts#L16) | 7 类补丁合并；`styleStr` 只拼接不丢弃（迁移差分不可逆） |
| 35 | `writeDiffToTerminal` | [`src/ink/terminal.ts:190`](../../../claude-code-main/src/ink/terminal.ts#L190) | 空 diff 直接返回；可用 BSU/ESU 包住实现原子提交 |
| 36 | `Patch` | [`src/ink/frame.ts:73`](../../../claude-code-main/src/ink/frame.ts#L73) | `stdout`/`clear`/`clearTerminal`/`cursorHide`/`cursorMove`/`styleStr` 等 |
| 37 | `FRAME_INTERVAL_MS` | [`src/ink/constants.ts:2`](../../../claude-code-main/src/ink/constants.ts#L2) | 值 16，节流间隔；与 microtask 分工不同 |
| 38 | `calculateLayout` | [`src/native-ts/yoga-layout/index.ts:927`](../../../claude-code-main/src/native-ts/yoga-layout/index.ts#L927) | 纯 TS Yoga 的布局主入口，带同代缓存 |
| 39 | `loadYoga` | [`src/native-ts/yoga-layout/index.ts:2574`](../../../claude-code-main/src/native-ts/yoga-layout/index.ts#L2574) | 已是 `Promise.resolve(YOGA_INSTANCE)`，WASM await 消失 |
| 40 | `createLayoutNode` | [`src/ink/layout/engine.ts:4`](../../../claude-code-main/src/ink/layout/engine.ts#L4) | 布局抽象层：DOM 只依赖 `LayoutNode`，不直接依赖 Yoga |
| 41 | `createNode` | [`src/ink/dom.ts:110`](../../../claude-code-main/src/ink/dom.ts#L110) | 建 DOM 节点并挂上 Yoga 节点与 `measureText` 测量函数 |
| 42 | `markDirty` | [`src/ink/dom.ts:393`](../../../claude-code-main/src/ink/dom.ts#L393) | 向上遍历祖先置脏，是 blit 快路径的反向开关 |
| 43 | `nodeCache` | [`src/ink/node-cache.ts:18`](../../../claude-code-main/src/ink/node-cache.ts#L18) | `WeakMap<DOMElement, CachedLayout>`，blit 与 hitTest 共用 |
| 44 | `measureText` | [`src/ink/measure-text.ts:47`](../../../claude-code-main/src/ink/measure-text.ts#L47) | 单遍同时算宽与高，供 Yoga measureFunc 调用 |
| 45 | `processInput` | [`src/ink/components/App.tsx:309`](../../../claude-code-main/src/ink/components/App.tsx#L309) | 字节 → `ParsedInput[]`；全部键包进一次 `discreteUpdates` |
| 46 | `handleReadable` | [`src/ink/components/App.tsx:332`](../../../claude-code-main/src/ink/components/App.tsx#L332) | stdin `readable` 循环；Bun 下异常后重挂监听防卡死 |
| 47 | `processKeysInBatch` | [`src/ink/components/App.tsx:444`](../../../claude-code-main/src/ink/components/App.tsx#L444) | 按 kind 分流 response/mouse/focus/key，并逐键派发 |
| 48 | `parseMultipleKeypresses` | [`src/ink/parse-keypress.ts:213`](../../../claude-code-main/src/ink/parse-keypress.ts#L213) | 有状态切分器；bracketed paste 与 CSI 序列都在这里归并 |
| 49 | `ParsedKey` | [`src/ink/parse-keypress.ts:543`](../../../claude-code-main/src/ink/parse-keypress.ts#L543) | 按键语义结构（name/ctrl/shift/meta/sequence 等） |
| 50 | `useInput` | [`src/ink/hooks/use-input.ts:92`](../../../claude-code-main/src/ink/hooks/use-input.ts#L92) | 订阅 `internal_eventEmitter` 的 `input` 事件；raw mode 用 layout effect |
| 51 | `useKeybinding` | [`src/keybindings/useKeybinding.ts:33`](../../../claude-code-main/src/keybindings/useKeybinding.ts#L33) | 动作名注册 + 上下文解析；靠 `stopImmediatePropagation` 抢断 |
| 52 | `resolveKeyWithChordState` | [`src/keybindings/resolver.ts:166`](../../../claude-code-main/src/keybindings/resolver.ts#L166) | 和弦状态机：`match` / `chord_started` / `chord_cancelled` |
| 53 | `KeybindingProvider` | [`src/keybindings/KeybindingContext.tsx:59`](../../../claude-code-main/src/keybindings/KeybindingContext.tsx#L59) | 持有 bindings、activeContexts、handlerRegistry 与 pendingChord |
| 54 | `Messages` | [`src/components/Messages.tsx:741`](../../../claude-code-main/src/components/Messages.tsx#L741) | 手写 memo 比较：跳 9 个 key + 4 个语义比较 |
| 55 | `setsEqual` | [`src/components/Messages.tsx:734`](../../../claude-code-main/src/components/Messages.tsx#L734) | `inProgressToolUseIDs` 的集合相等判定 |
| 56 | `MAX_MESSAGES_WITHOUT_VIRTUALIZATION` | [`src/components/Messages.tsx:307`](../../../claude-code-main/src/components/Messages.tsx#L307) | 非虚拟化路径的 200 条滑动窗口上限 |
| 57 | `areMessageRowPropsEqual` | [`src/components/MessageRow.tsx:342`](../../../claude-code-main/src/components/MessageRow.tsx#L342) | 只有「非 streaming 且工具全 resolved」才允许 bail |
| 58 | `MessageRow` | [`src/components/MessageRow.tsx:382`](../../../claude-code-main/src/components/MessageRow.tsx#L382) | `React.memo(MessageRowImpl, areMessageRowPropsEqual)` |
| 59 | `VirtualMessageList` | [`src/components/VirtualMessageList.tsx:289`](../../../claude-code-main/src/components/VirtualMessageList.tsx#L289) | 虚拟列表壳：增量 key、稳定回调、sticky 追踪 |
| 60 | `useVirtualScroll` | [`src/hooks/useVirtualScroll.ts:142`](../../../claude-code-main/src/hooks/useVirtualScroll.ts#L142) | 高度缓存 + 前缀和 + overscan range + 量化快照 |
| 61 | `OffscreenFreeze` | [`src/components/OffscreenFreeze.tsx:23`](../../../claude-code-main/src/components/OffscreenFreeze.tsx#L23) | 滚出视口时返回缓存的元素引用，让 reconciler bail |
| 62 | `useTerminalViewport` | [`src/ink/hooks/use-terminal-viewport.ts:29`](../../../claude-code-main/src/ink/hooks/use-terminal-viewport.ts#L29) | 沿 DOM 祖先链累加 top 并减 scrollTop，判可见性 |
| 63 | `InVirtualListContext` | [`src/components/messageActions.tsx:209`](../../../claude-code-main/src/components/messageActions.tsx#L209) | 虚拟列表内禁用冻结，避免挡住 click-to-expand |
| 64 | `StreamingMarkdown` | [`src/components/Markdown.tsx:186`](../../../claude-code-main/src/components/Markdown.tsx#L186) | 稳定前缀 / 不稳定后缀切分，只 lex 后缀 |
| 65 | `FullscreenLayout` | [`src/components/FullscreenLayout.tsx:270`](../../../claude-code-main/src/components/FullscreenLayout.tsx#L270) | alt-screen 布局壳：ScrollBox + sticky prompt + pill |
| 66 | `ScrollBox` | [`src/ink/components/ScrollBox.tsx:82`](../../../claude-code-main/src/ink/components/ScrollBox.tsx#L82) | 滚动绕过 React 直接改 DOM `scrollTop` 并请求重绘 |
| 67 | `REPL` | [`src/screens/REPL.tsx:572`](../../../claude-code-main/src/screens/REPL.tsx#L572) | 主屏组件：5005 行，组装消息区/输入区/footer/对话框 |
| 68 | `handlePromptSubmit` | [`src/screens/REPL.tsx:3490`](../../../claude-code-main/src/screens/REPL.tsx#L3490) | REPL 内实际发起提交的调用点 |
| 69 | `handlePromptSubmit` | [`src/utils/handlePromptSubmit.ts:120`](../../../claude-code-main/src/utils/handlePromptSubmit.ts#L120) | UI → 主循环的交接函数；参数携带 mode/commands/pastedContents |
| 70 | `getCommands` | [`src/commands.ts:476`](../../../claude-code-main/src/commands.ts#L476) | 命令表加载入口；UI 的斜杠匹配依赖它的结果 |
| 71 | `onStreamingText` | [`src/screens/REPL.tsx:1464`](../../../claude-code-main/src/screens/REPL.tsx#L1464) | `reducedMotion` 为真时直接丢弃增量 |
| 72 | `setStreamingText` | [`src/screens/REPL.tsx:1461`](../../../claude-code-main/src/screens/REPL.tsx#L1461) | 流式文本是 REPL 局部 state，不进 AppState |
| 73 | `visibleStreamingText` | [`src/screens/REPL.tsx:1473`](../../../claude-code-main/src/screens/REPL.tsx#L1473) | 截到最后一个换行，实现逐行而非逐字符 |
| 74 | `handleMessageFromStream` | [`src/utils/messages.ts:2930`](../../../claude-code-main/src/utils/messages.ts#L2930) | SSE 事件 → 多个回调的分发器 |
| 75 | `text_delta` | [`src/utils/messages.ts:3050`](../../../claude-code-main/src/utils/messages.ts#L3050) | 增量文本分支：同时喂长度计数与流式文本 |
| 76 | `onStreamingText` | [`src/utils/messages.ts:2948`](../../../claude-code-main/src/utils/messages.ts#L2948) | 该回调在分发器签名中的位置 |
| 77 | `AppState` | [`src/state/AppStateStore.ts:89`](../../../claude-code-main/src/state/AppStateStore.ts#L89) | `DeepImmutable<{...}>` 全局状态形状 |
| 78 | `getDefaultAppState` | [`src/state/AppStateStore.ts:456`](../../../claude-code-main/src/state/AppStateStore.ts#L456) | 惰性 require teammate 判定初始权限模式 |
| 79 | `createStore` | [`src/state/store.ts:10`](../../../claude-code-main/src/state/store.ts#L10) | `Object.is` bailout + `onChange` + listener 三件套 |
| 80 | `useAppState` | [`src/state/AppState.tsx:142`](../../../claude-code-main/src/state/AppState.tsx#L142) | `useSyncExternalStore` + selector，按切片订阅 |
| 81 | `onChangeAppState` | [`src/state/onChangeAppState.ts:43`](../../../claude-code-main/src/state/onChangeAppState.ts#L43) | 所有写的唯一收口：权限模式外部化后再比较 |
| 82 | `App` | [`src/components/App.tsx:19`](../../../claude-code-main/src/components/App.tsx#L19) | CC 侧根组件：注入 `AppStateProvider` + `onChangeAppState` |
| 83 | `PromptInput` | [`src/components/PromptInput/PromptInput.tsx:194`](../../../claude-code-main/src/components/PromptInput/PromptInput.tsx#L194) | 输入子系统壳：TextInput/补全/历史/粘贴/footer |
| 84 | `onSubmit` | [`src/components/PromptInput/PromptInput.tsx:984`](../../../claude-code-main/src/components/PromptInput/PromptInput.tsx#L984) | 提交前处理：建议接受、stash、pastedContents 展开 |
| 85 | `chat:submit` | [`src/components/PromptInput/PromptInput.tsx:1647`](../../../claude-code-main/src/components/PromptInput/PromptInput.tsx#L1647) | 直接注册进 registry，只让 ChordInterceptor 调 |
| 86 | `VimTextInput` | [`src/components/PromptInput/PromptInput.tsx:2243`](../../../claude-code-main/src/components/PromptInput/PromptInput.tsx#L2243) | vim 模式的组件级切换点 |
| 87 | `useTextInput` | [`src/hooks/useTextInput.ts:73`](../../../claude-code-main/src/hooks/useTextInput.ts#L73) | 编辑内核：cursor offset、多行、kill ring、历史回落 |
| 88 | `useVimInput` | [`src/hooks/useVimInput.ts:34`](../../../claude-code-main/src/hooks/useVimInput.ts#L34) | 在 `useTextInput` 之上叠 INSERT/NORMAL 状态机 |
| 89 | `isVimModeEnabled` | [`src/components/PromptInput/utils.ts:12`](../../../claude-code-main/src/components/PromptInput/utils.ts#L12) | `getGlobalConfig().editorMode === 'vim'` |
| 90 | `resolveMotion` | [`src/vim/motions.ts:13`](../../../claude-code-main/src/vim/motions.ts#L13) | vim motion 解析 |
| 91 | `executeOperatorMotion` | [`src/vim/operators.ts:42`](../../../claude-code-main/src/vim/operators.ts#L42) | vim operator + motion 执行 |
| 92 | `getModeFromInput` | [`src/components/PromptInput/inputModes.ts:16`](../../../claude-code-main/src/components/PromptInput/inputModes.ts#L16) | `!` 前缀 → bash 模式的唯一判定 |
| 93 | `useTypeahead` | [`src/hooks/useTypeahead.tsx:353`](../../../claude-code-main/src/hooks/useTypeahead.tsx#L353) | `@` 文件补全与统一建议源 |
| 94 | `extractCompletionToken` | [`src/hooks/useTypeahead.tsx:261`](../../../claude-code-main/src/hooks/useTypeahead.tsx#L261) | `@token` / `@"quoted"` 双快路径，且并入光标后字符 |
| 95 | `useHistorySearch` | [`src/hooks/useHistorySearch.ts:15`](../../../claude-code-main/src/hooks/useHistorySearch.ts#L15) | 输入驱动的相关历史检索 |
| 96 | `usePasteHandler` | [`src/hooks/usePasteHandler.ts:30`](../../../claude-code-main/src/hooks/usePasteHandler.ts#L30) | 粘贴分块聚合 + 图片剪贴板探测 + 竞态防护 |
| 97 | `maybeTruncateMessageForInput` | [`src/components/PromptInput/inputPaste.ts:20`](../../../claude-code-main/src/components/PromptInput/inputPaste.ts#L20) | 超长粘贴替换成 `[Pasted text #N]` 占位符 |
| 98 | `PASTE_THRESHOLD` | [`src/utils/imagePaste.ts:30`](../../../claude-code-main/src/utils/imagePaste.ts#L30) | 值 800，长粘贴的判定阈值 |
| 99 | `PASTE_START` | [`src/ink/termio/csi.ts:277`](../../../claude-code-main/src/ink/termio/csi.ts#L277) | bracketed paste 起始序列（`CSI 200~`） |
| 100 | `Cursor` | [`src/utils/Cursor.ts:151`](../../../claude-code-main/src/utils/Cursor.ts#L151) | 文本偏移量 ↔ 视觉行列的映射与编辑原语 |
| 101 | `useDeclaredCursor` | [`src/ink/hooks/use-declared-cursor.ts:25`](../../../claude-code-main/src/ink/hooks/use-declared-cursor.ts#L25) | 声明物理光标位置，供 IME 预编辑与读屏器 |
| 102 | `SelectionState` | [`src/ink/selection.ts:19`](../../../claude-code-main/src/ink/selection.ts#L19) | 终端拖选状态（anchor/focus/isDragging/scrolledOff） |
| 103 | `applySelectionOverlay` | [`src/ink/selection.ts:893`](../../../claude-code-main/src/ink/selection.ts#L893) | 把选区写成反转样式单元，让 diff 当普通变化搬运 |
| 104 | `hitTest` | [`src/ink/hit-test.ts:18`](../../../claude-code-main/src/ink/hit-test.ts#L18) | 用 `nodeCache` 的矩形在屏幕坐标上命中 DOM 节点 |
| 105 | `FocusManager` | [`src/ink/focus.ts:15`](../../../claude-code-main/src/ink/focus.ts#L15) | 焦点链、tab 循环、autoFocus、节点移除清理 |
| 106 | `dispatchDiscrete` | [`src/ink/events/dispatcher.ts:207`](../../../claude-code-main/src/ink/events/dispatcher.ts#L207) | 捕获→冒泡两阶段派发，浏览器语义的终端移植 |
| 107 | `colorize` | [`src/ink/colorize.ts:69`](../../../claude-code-main/src/ink/colorize.ts#L69) | 颜色字符串 → chalk 调用；支持 rgb/hex/ansi256/具名 |
| 108 | `applyTextStyles` | [`src/ink/colorize.ts:176`](../../../claude-code-main/src/ink/colorize.ts#L176) | dim/bold/italic/underline/strikethrough/inverse 叠加 |
| 109 | `Theme` | [`src/utils/theme.ts:4`](../../../claude-code-main/src/utils/theme.ts#L4) | 主题调色板类型（semantic key → 颜色字符串） |
| 110 | `THEME_NAMES` | [`src/utils/theme.ts:91`](../../../claude-code-main/src/utils/theme.ts#L91) | 6 个具名主题，`auto` 是设置值不是主题 |
| 111 | `ThemeProvider` | [`src/components/design-system/ThemeProvider.tsx:43`](../../../claude-code-main/src/components/design-system/ThemeProvider.tsx#L43) | 分离「用户偏好」与「已解析主题」 |
| 112 | `getSystemThemeName` | [`src/utils/systemTheme.ts:24`](../../../claude-code-main/src/utils/systemTheme.ts#L24) | 从 `$COLORFGBG` 取初值，OSC 11 后续纠正 |
| 113 | `oscColor` | [`src/ink/terminal-querier.ts:96`](../../../claude-code-main/src/ink/terminal-querier.ts#L96) | 向终端查询颜色（`auto` 主题的能力来源） |
| 114 | `launchRepl` | [`src/replLauncher.tsx:12`](../../../claude-code-main/src/replLauncher.tsx#L12) | FLOW-01 → UI 的交接：延迟 import App/REPL 并拼树 |
| 115 | `renderAndRun` | [`src/interactiveHelpers.tsx:98`](../../../claude-code-main/src/interactiveHelpers.tsx#L98) | `root.render` + 预取 + `waitUntilExit` + 优雅退出 |
| 116 | `renderToScreen` | [`src/ink/render-to-screen.ts:59`](../../../claude-code-main/src/ink/render-to-screen.ts#L59) | 离屏单次渲染（搜索扫描、导出用），复用池但每次卸载 |
| 117 | `scanPositions` | [`src/ink/render-to-screen.ts:149`](../../../claude-code-main/src/ink/render-to-screen.ts#L149) | 在 Screen 上扫查询串的行列位置，供搜索高亮 |

---

## 5. 数据结构与消息形态

### 5.1 `Frame` 与双缓冲

`Frame` 是 `{screen, viewport, cursor, scrollHint?, scrollDrainPending?}`。`Ink` 持有 `frontFrame` / `backFrame` 两个，每帧末 `this.backFrame = this.frontFrame; this.frontFrame = frame`（[`ink.tsx:594`](../../../claude-code-main/src/ink/ink.tsx#L594)）。两个 `Screen` 共用同一套池（`charPool`/`hyperlinkPool`/`stylePool`），所以单元里的 id 可直接跨帧比较——这是 `diffEach` 能用整数比较的前提。

`prevFrameContaminated` 是一个显式的「上一帧缓冲不可信」标记：选区覆盖写过单元、`resetFramesForAltScreen()` 换成了空白、`forceRedraw()` 把它设成 0×0，这三种情况都必须禁用下一帧的 blit，并强制一次全屏 damage。

### 5.2 `Screen` 的单元编码

| 字段 | 类型 | 含义 |
| --- | --- | --- |
| `cells` / `cells64` | `Int32Array` / `BigInt64Array` | 同一 ArrayBuffer 的两个视图；每单元 2 个 Int32 |
| `word0` | int32 | charId，索引进 `CharPool` |
| `word1` | int32 | `styleId[31:17] | hyperlinkId[16:2] | width[1:0]` |
| `damage` | `Rectangle \| undefined` | 本帧**被写**（非 blit）过的包围盒 |
| `noSelect` | `Uint8Array` | 每单元 1 字节，1 = 排除出复制与高亮 |
| `softWrap` | `Int32Array` | 每行一个软换行标记，`>0` 表示该行是上一行的词wrap续行 |
| `charPool` / `hyperlinkPool` | 池对象 | 共享，代际重置时需迁移 |

`StylePool` 的 id 编码还额外用**最低位**区分「前景类样式」与「在空格上有可见效果的样式」（背景、反显、下划线等）。渲染时一次位掩码就能决定空格是否必须写出——这是「大面积空白不产生任何字节」的关键。

### 5.3 `Patch`/`Diff`

`Diff = Patch[]`，`Patch` 有 10 种：`stdout`（原样字节）、`clear{count}`（向上清 N 行）、`clearTerminal{reason, debug?}`（全屏重置，`reason` 是 `'resize'|'offscreen'|'clear'`）、`cursorHide`、`cursorShow`、`cursorMove{x,y}`（相对）、`cursorTo{col}`（绝对列）、`carriageReturn`、`hyperlink{uri}`、`styleStr{str}`（**迁移**差分，不是设置器）。

`styleStr` 的「迁移」语义是 `optimize` 里唯一不能随意合并的特例，源码给了反例：`[\e[49m, \e[2m]` 若丢掉前者，背景复位会泄漏进后续 `\e[2J` / `\e[2K`（因为 BCE 会用当前背景填充）。

### 5.4 键与输入

`ParsedInput = ParsedKey | ParsedMouse | ParsedResponse`。`ParsedKey` 携带 `name`/`ctrl`/`shift`/`meta`/`sequence` 等；`ParsedMouse` 携带 1-based 的 `col`/`row`、`button`（bit 0x20 = 拖动）、`action`（press/release）；`ParsedResponse` 承载终端对查询的应答（DECRPM、DA1、OSC 颜色、xtversion），由 `TerminalQuerier.onResponse` 兑现 promise。

`parseMultipleKeypresses(prevState, input)` 是**有状态**的：`prevState._tokenizer` 跨 chunk 保留，`mode` 记录是否处于 `IN_PASTE`，`incomplete` 表示还有半截转义序列。`App.processInput` 在解析后若 `keyParseState.incomplete` 就挂一个定时器（普通 50ms / 粘贴中更长），到时用 `input=null` 走「flush」路径，避免把半截 `ESC` 当成 Escape 键。fullscreen 下还有一个额外分支：若 `stdin.readableLength > 0`，说明是同一序列的后续字节已经在缓冲里，**重新挂定时器**而不是立刻 flush（注释：Node 事件循环先跑 timers 再跑 poll，重渲染阻塞超过 50ms 时定时器会先于已缓冲的 readable 触发）。

### 5.5 流式消息形态

`StreamEvent` 的 `content_block_delta` 有三种 delta：`text_delta`（追加到 `streamingText`）、`input_json_delta`（追加到某个 `StreamingToolUse` 的 `contentBlock`，按 `event.index` 定位）、thinking delta（追加到 `streamingThinking`）。三者走**三个独立的 setter**，互不合并——因为它们的消费方不同：文本要逐行渲染、tool_use 要触发工具卡片、thinking 要单独可见。

`RenderableMessage` 是「可渲染消息」的联合类型（`attachment` / `user` / `assistant` / `system` / `grouped_tool_use` / `collapsed_read_search` 等），`Messages.tsx` 先做多层 collapse（`collapseTeammateShutdowns` → `collapseHookSummaries` → `collapseReadSearchGroups` → `collapseBackgroundBashNotifications`）再分组，得到 `collapsed`；`buildMessageLookups` 同时产出 `resolvedToolUseIDs` / `inProgressToolUseIDs` 等索引供 memo 与渲染共用。**注意**：`RenderableMessage` 的定义文件 `src/types/message.ts` 在本树缺失（`_missing-modules.md`：182 个文件引用、0 处值引用，纯类型），所以上述形态是从使用侧反推的（见 open_questions）。

### 5.6 `AppState`

`AppState` 是单个 `DeepImmutable` 对象，不是分片 store。这让「一次 `setState` 只有一个 `onChange` 回调」成立——`onChangeAppState` 因此能成为所有写路径的唯一收口。代价是 selector 必须选**已有子对象引用**，不能返回新对象（`Object.is` 会永远判不等），[`AppState.tsx:126-140`](../../../claude-code-main/src/state/AppState.tsx#L126-L140) 的注释把这条规矩写进了文档。

---

## 6. 与其他流程的衔接

### H-BOOT-TO-UI（FLOW-01 → FLOW-09，入）

FLOW-01 的 [`launchRepl @ src/replLauncher.tsx:12`](../../../claude-code-main/src/replLauncher.tsx#L12) 是分界点：它之前是 Commander 解析、配置/认证、命令表加载、MCP 连接；它之后是本流程。`launchRepl` 拿到的是一个**已经建好但还没渲染**的 `Root`（由 `createRoot` 产出，内部 `new Ink(...)` 并注册进 `instances`），然后 `await import()` 两个模块、拼 `<App><REPL/></App>`、交给 `renderAndRun`。

关键约束：`launchRepl` 是 `async`，但 `renderAndRun` 内部是 `root.render(element)` **同步提交** + `await root.waitUntilExit()`。也就是说 React 树的首次提交发生在 `launchRepl` 的 await 链里，而首次**绘制**被 `wrappedRender` 的 microtask 与 `scheduleRender` 的 16ms throttle 继续推后（见 3.2 与 3.4）。FLOW-01 若在 `launchRepl` 返回后立刻假设「画面已出」，会与实际不符。

### H-UI-TO-LOOP（FLOW-09 → FLOW-03，出）

[`REPL.tsx:3490`](../../../claude-code-main/src/screens/REPL.tsx#L3490) 的 `await handlePromptSubmit({...})` 是交接点。它之前是纯 UI：`PromptInput` 的 `onSubmit`（[`PromptInput.tsx:984`](../../../claude-code-main/src/components/PromptInput/PromptInput.tsx#L984)）做建议接受、stash 恢复、`pastedContents` 展开；`chat:submit` handler 只负责把「按了回车」翻译成一次 `onSubmit(input)`。它之后是主循环：`handlePromptSubmit` 组装 `ProcessUserInputContext`、`awaitPendingHooks()`、委托 `processUserInput`，最终驱动 `query()`。

本流程需要交付给 FLOW-03 的输入契约（全部来自 `handlePromptSubmit` 的参数列表）：`input`（已是展开后的字符串）、`mode`（`'prompt' | 'bash'`，由 `inputModes.ts` 判定）、`pastedContents`（占位符 id → 真实内容）、`ideSelection`、`commands`（命令表快照，含 MCP 合并结果）、`messages`（`messagesRef.current`，注意是 **ref 快照**，注释说明有「stale-by-one-render」的权衡）、`queryGuard`、`abortController`、`querySource`。

### H-UI-TO-COMMAND（FLOW-08，出）

斜杠命令的匹配**不发生在 `handlePromptSubmit` 之前**，而在 `processUserInput` 内部：[`processUserInput.ts:481`](../../../claude-code-main/src/utils/processUserInput/processUserInput.ts#L481)（及 539 的第二个分支）`const slashResult = await processSlashCommand(...)`。也就是说 UI 层只负责把原始字符串与 `mode` 交出去，**分流判定在 FLOW-08 侧**。命令表本身由 [`getCommands @ src/commands.ts:476`](../../../claude-code-main/src/commands.ts#L476) 在启动期加载（[`main.tsx:1928`](../../../claude-code-main/src/main.tsx#L1928) 的 `commandsPromise`，最终 [`main.tsx:2029`](../../../claude-code-main/src/main.tsx#L2029) `await Promise.all([...])`），再作为 `REPL` 的 `commands` prop（[`REPL.tsx:527`](../../../claude-code-main/src/screens/REPL.tsx#L527)）传进 UI——所以 UI 拿到的是**一份快照**，`PromptInput` 用它做补全与斜杠高亮，但不重新加载。

这解释了为什么「UI 层先做斜杠匹配」这个说法需要修正：真正的顺序是 `PromptInput`（仅补全/高亮）→ `handlePromptSubmit`（透传 `commands` 与 `mode`）→ `processUserInput`（**在这里**分流 slash / bash / 普通 prompt）。handoff 的 `from` 因此锚在 [`processUserInput.ts:481`](../../../claude-code-main/src/utils/processUserInput/processUserInput.ts#L481) 而不是 PromptInput。

---

## 7. open_questions

1. **`src/types/message.ts` 缺失**。据总控的机械扫描（`_missing-modules.md`）：182 个文件引用它，**0 处值引用**，全部是纯类型（本流程内我数到 152 行 `import type`）。`RenderableMessage`、`NormalizedMessage`、`AssistantMessage` 等的真实定义不可得；第 5.5 节的消息形态是从 `Messages.tsx` / `MessageRow.tsx` 的属性访问反推的，可能存在遗漏的成员。同类缺失还有 `src/types/tools.ts`（15 个文件引用、0 值引用）、`src/types/utils.ts`（15/0）、`src/keybindings/types.ts`（17/0）。`src/ink/devtools.ts` 不在该清单里——因为它是 `void import()` 动态导入，静态扫描抓不到。
2. **本树是「源码 + 编译产物」混合体**。552 个文件尾部带 `//# sourceMappingURL=data:application/json;base64,...`，395 个文件含 `react/compiler-runtime` 的 `_c()` 记忆化代码（`components/` 下 294 个、`ink/` 下 17 个）。这意味着 `Messages.tsx`、`REPL.tsx`、`VirtualMessageList.tsx` 这类文件读到的是 **React Compiler 编译后**的形态：手写代码里的普通局部变量变成了 `$[n]` 缓存槽，原始的控制流结构只能从 `_c(N)` 的下标与 if-else 反推。本文所有涉及这些文件的结论都以「可见的编译产物行为」为准，不能断言原始源码写法。
3. **`Static` 组件不存在**。[`root.ts:113`](../../../claude-code-main/src/ink/root.ts#L113) 的注释提到「the subsequent Static write overwrites scrollback instead of appending below the logo」，但 `src/ink/` 下没有 Static 组件（全树 grep 只命中这一行注释）。社区 ink 的 `<Static>` 在这里由什么承载（是 `FullscreenLayout` 的 scrollable 区？还是被删掉改成 alt-screen？）无法确认。因此本文对「scrollback 如何追加」的解释只基于 `log-update` 的相对光标 + 终端自然滚动的**机制层面**，不指向某个具体组件。
4. **`shouldClearScreen` 是死代码还是被取代**。[`frame.ts:105`](../../../claude-code-main/src/ink/frame.ts#L105) 定义了它，做「resize / offscreen」两种判定；但全树只有 [`renderer.ts:153`](../../../claude-code-main/src/ink/renderer.ts#L153) 的一行注释提及，没有调用点。实际的退化判定在 [`log-update.ts:123`](../../../claude-code-main/src/ink/log-update.ts#L123) 的 `render` 函数体内（5 处 `fullResetSequence_CAUSES_FLICKER`）。两者判据不完全等价（`shouldClearScreen` 用 `>=`，`log-update` 用 `+1` 的 `cursorRestoreScroll` 修正），谁在什么条件下更准确无法确认。
5. **feature flag 的三种加载态无法枚举**。本流程范围内可见的 flag 至少有：`AUTO_THEME`（[ThemeProvider.tsx:65](../../../claude-code-main/src/components/design-system/ThemeProvider.tsx#L65) 包住 OSC 11 watcher 的动态 import）、`VOICE_MODE`（[REPL.tsx:98](../../../claude-code-main/src/screens/REPL.tsx#L98) 决定 `useVoiceIntegration` 是真实现还是空壳）、`PROACTIVE` / `KAIROS` / `KAIROS_BRIEF`（[Messages.tsx:80-82](../../../claude-code-main/src/components/Messages.tsx#L80-L82) 决定三个工具名是否为 null）、`COORDINATOR_MODE`（[REPL.tsx:119](../../../claude-code-main/src/screens/REPL.tsx#L119)）、`MESSAGE_ACTIONS`（[REPL.tsx:606](../../../claude-code-main/src/screens/REPL.tsx#L606)）、`BG_SESSIONS`（[REPL.tsx:1161](../../../claude-code-main/src/screens/REPL.tsx#L1161)）、`HISTORY_MNIP`（Message.tsx 内的消息分支）、`CONNECTOR_TEXT`（Message.tsx 内的内容分支）、`ENABLE_AGENT_SWARMS`（AppStateStore.ts 注释说明可选字段）。本文一律只描述「flag 为真时的分支」，凡涉及之处均已标注 flag 名；但**这些代码在别的构建里是否整段消失**，无法从本树判定。
6. **依赖版本与 API 契约不可得**。`react-reconciler` 的 host config 签名明显是 0.33.0（[`ink.tsx:260-262`](../../../claude-code-main/src/ink/ink.tsx#L260-L262) 的注释：「@types/react-reconciler@0.32.3 declares 11 args with transitionCallbacks, but react-reconciler 0.33.0 source only accepts 10 args」），`@alcalzone/ansi-tokenize` 提供 `tokenize` / `ansiCodesToString` / `diffAnsiCodes`，`marked` 提供 `lexer`，`chalk` 是单例且 `level` 可写。这些都是**从调用侧反推**的接口，没有 `package.json` 佐证版本。
7. **真实终端行为不可验证**。`log-update.ts` 里大量判据（`viewportY+1` 的 `cursorRestoreScroll` 修正、DECSTBM 的 `decstbmSafe`、「tmux 不实现 DEC 2026」）都依赖具体终端实现。本树不可运行，这些只能是「代码作者声明的行为」，不能当作实测结论。同理，`SYNC_OUTPUT_SUPPORTED` 的探测逻辑在 `terminal.ts`，其真值取决于运行环境。
8. **`ink.tsx` 与 `reconciler.ts` 的注释是「作者自述」而非规格**。两份文件里密集的历史注释（`PR #20120`、`CC-941`、`CC-1154`、`CC-1174`、`CC-1155` 等编号）指向外部 issue/PR，本树无 git、无 issue 库，**无法验证这些编号对应的具体改动**。本文在引用时一律标注「注释称」，不把它们当作独立证据。
9. **`render-to-screen.ts` 是一条独立旁路**。它建自己的 `root`/`container`（`LegacyRoot`，全同步）、每次调用后 `updateContainerSync(null, ...)` 卸载，并把 reconcile/yoga/paint 三段耗时累加后每 20 次打一次日志。它服务的是「把某棵子树离屏画成 Screen 再扫描」（搜索高亮、导出）。这条路径与主渲染路径**共享 reconciler 与池，但独立 container**，其与主树的隔离边界（尤其 `StylePool` 共享是否会导致 id 冲突）在静态阅读下无法完全确认。
10. **`outputStyles/` 的命名误导已在 3.13 澄清，但其与 UI 主题的真实耦合点未找到**。`OutputStyleConfig` 只有 `name`/`description`/`prompt`/`source`/`keepCodingInstructions`/`forceForPlugin`，没有任何颜色字段；`getOutputStyleDirStyles` 只做 Markdown 加载。若存在「输出风格影响渲染样式」的路径，不在本流程可见范围内。
