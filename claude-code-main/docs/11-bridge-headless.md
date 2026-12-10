---
doc_id: FLOW-11
title: IDE 桥接与无头模式
owner: flow-frontend
status: done
confidence: high
source_root: /home/edwin/SourceCode/claude-code-main
source_rev: no-git
scope_in:
  - "src/bridge/ 全量 31 文件 12,613 行：bridgeMain.ts（runBridgeLoop:141、bridgeMain:1980、runBridgeHeadless:2810）、bridgeMessaging.ts、bridgePermissionCallbacks.ts、bridgeConfig.ts、bridgeApi.ts、bridgePointer.ts、bridgeStatusUtil.ts、bridgeUI.ts、bridgeDebug.ts、bridgeEnabled.ts、capacityWake.ts、codeSessionApi.ts、createSession.ts、envLessBridgeConfig.ts、flushGate.ts、inboundAttachments.ts、inboundMessages.ts、initReplBridge.ts、jwtUtils.ts、pollConfig.ts、pollConfigDefaults.ts、remoteBridgeCore.ts、replBridge.ts、replBridgeHandle.ts、replBridgeTransport.ts、sessionIdCompat.ts、sessionRunner.ts、trustedDevice.ts、types.ts、workSecret.ts"
  - "src/cli/ 19 文件 12,353 行：print.ts（runHeadless:455、runHeadlessStreaming:976、createCanUseToolWithPermissionPrompt:4149、getCanUseToolFn:4267、handleMcpSetServers:5353）、structuredIO.ts、ndjsonSafeStringify.ts、remoteIO.ts、transports/、handlers/、exit.ts、update.ts"
  - "src/entrypoints/：sdk/（controlSchemas.ts、coreSchemas.ts、coreTypes.ts）、agentSdkTypes.ts、cli.tsx、mcp.ts"
  - "src/remote/ 4 文件 1,127 行：RemoteSessionManager.ts、remotePermissionBridge.ts、sdkMessageAdapter.ts、SessionsWebSocket.ts"
  - "src/server/ 3 文件 358 行：directConnectManager.ts、createDirectConnectSession.ts、types.ts"
  - "src/utils/teleport.tsx、teleport/（api.ts、gitBundle.ts、environments.ts、environmentSelection.ts）、deepLink/、ide.ts、jetbrains.ts"
  - "src/utils/mailbox.ts、concurrentSessions.ts、sessionIngressAuth.ts"
  - "src/commands/bridge/、ide/、teleport/、desktop/、mobile/"
scope_out:
  - "主循环内部（queryLoop / query.ts）—— 见 FLOW-03"
  - "终端 Ink 渲染与键盘输入管线 —— 见 FLOW-09"
  - "IDE 扩展侧实现（VS Code / JetBrains 插件本体不在本树）"
  - "API 出站链路与 SSE 解析本身 —— 见 FLOW-12"
entry_anchor: "runBridgeLoop @ src/bridge/bridgeMain.ts:141"
exit_anchor: "runHeadless @ src/cli/print.ts:455"
handoff:
  - peer: FLOW-01
    direction: in
    anchor_id: "H-BOOT-TO-FRONTEND"
    from: "void runHeadless(...) @ src/main.tsx:2829"
    to:   "runHeadless @ src/cli/print.ts:455"
  - peer: FLOW-03
    direction: in
    anchor_id: "H-LOOP-TO-FRONTEND"
    from: "ask @ src/QueryEngine.ts:1186"
    to:   "submitMessage @ src/QueryEngine.ts:209"
unverifiable:
  - "依赖版本（无 package.json / lockfile）：zod、axios、@anthropic-ai/sdk、@modelcontextprotocol/sdk、ws、qrcode 的实际版本与 API 契约"
  - "演化史（无 git）：任何「为什么某次改成 poll / 为什么拆出 remoteBridgeCore」的因果都不可考"
  - "缺失模块（见 docs/_missing-modules.md）：src/ssh/ 整目录、entrypoints/sdk/{controlTypes,runtimeTypes,toolTypes,coreTypes.generated,sdkUtilityTypes,settingsTypes.generated}.ts、cli/transports/Transport.ts 均被引用但不存在"
  - "运行时真实行为（本树不可运行）：轮询间隔、JWT 过期时长、WS 超时、~10-14s 控制请求超时等数值只能引用注释口径"
  - "协议对端（服务端 / IDE 扩展 / mobile app）的实现：本树只有客户端"
  - "feature() 的编译期取值集合：本树只见源码分支，无法判定某个发布二进制里哪些前端分支存在"
open_questions:
  - "Q1（ssh 实现缺失）：`src/ssh/` 整目录不存在，但调用点在：`src/main.tsx:3203` 值引用 `await import('./ssh/createSSHSession.js')` 并解构 `createSSHSession` / `createLocalSSHSession` / `SSHSessionError`；`src/screens/REPL.tsx:65` 与 `src/hooks/useSSHSession.ts:23` 另有 `import type { SSHSession }`、`import type { SSHSessionManager }`。按规则：类型缺失只能标 inferred，值引用缺失不得推测行为。因此「`claude ssh` 到底如何 probe 远端、如何部署二进制、如何用 `-R` 转发 unix socket」在本树中**不可验证**，`main.tsx:3195` 的三行注释只是作者口径，不是可核对的实现。gate 为 `feature('SSH_REMOTE')`（`src/main.tsx:577`、`src/main.tsx:3193`）。"
  - "Q2（SDK 类型载体缺失）：`src/entrypoints/agentSdkTypes.ts` 是类型门面 + 桩函数的组合：它 `export * from './sdk/coreTypes.js'`（后者 `export * from './coreTypes.generated.js'`，文件不存在）、`export * from './sdk/runtimeTypes.js'`（不存在）、`export * from './sdk/toolTypes.js'`（不存在）、`export type { Settings } from './sdk/settingsTypes.generated.js'`（不存在）；`query`（:112）、`unstable_v2_createSession`、`getSessionMessages`、`listSessions`、`connectRemoteControl`（:439）、`watchScheduledTasks` 全部 `throw new Error('not implemented')`。所以在**本树内**无法确定 SDK 暴露的完整类型集合与 query() 的真实语义，只能由消费者反推（inferred）。真正的实现应在 npm 包 `@anthropic-ai/claude-agent-sdk` 里（`src/cli/print.ts:131` 从该包 `import type { PermissionMode }`），但包本体不在树里。"
  - "Q3（服务端缺失）：`claude server` 分支（`src/main.tsx:3961`，gate `feature('DIRECT_CONNECT')`）动态 import 的 `./server/server.js`、`./server/sessionManager.js`、`./server/backends/dangerousBackend.js`、`./server/serverBanner.js`、`./server/serverLog.js`、`./server/lockfile.js`、`./server/parseConnectUrl.js`、`./server/connectHeadless.js` **全部不在树里**（已逐一 stat 确认；注意它们是动态 import，未被 `_missing-modules.md` 的静态扫描收录）。`src/server/` 只剩客户端侧 3 个文件。因此 direct-connect 的**服务端**协议（`POST /sessions` 与 `ws_url` 之后的消息形状）只能从客户端 `DirectConnectSessionManager` 的解析逻辑反推，服务端一侧不可验证。"
  - "Q4（daemon 缺失，桥接无头入口无调用者）：`runBridgeHeadless`（`src/bridge/bridgeMain.ts:2810`）的注释说它是「`remoteControl` daemon worker 的非交互入口」，但 `src/daemon/` 整目录不存在（`src/entrypoints/cli.tsx:103` 引 `../daemon/workerRegistry.js`、:177 引 `../daemon/main.js`，均缺失），全树 grep 除自身定义与注释外**没有任何调用点**。因此「谁在调 runBridgeHeadless、`BridgeHeadlessPermanentError` 如何映射退出码」只能按注释理解为设计意图，不能当作已实现事实。"
  - "Q5（桥接父进程不代答权限，是否为有意设计）：`createSessionSpawner` 的 `onPermissionRequest` 回调在 `bridgeMain` 里只写了 `logForDebugging(... '(not auto-approving)')`（`src/bridge/bridgeMain.ts:2586`），不转发、不回复；`bridgeApi` 的 `sendPermissionResponseEvent`（`src/bridge/bridgeApi.ts:419`）全树只有定义、无调用者。真实权限往返走的是子进程 `RemoteIO` 那条 sdkUrl 通道（`src/cli/print.ts:802` 在 `--sdk-url` 下强制 `'stdio'` 权限工具）。这与「bridge 是控制面、子 CLI 是数据面」的分层一致，但本树无法证实 `sendPermissionResponseEvent` 是否曾用于某些已删除路径。"
  - "Q6（协议无版本协商）：控制协议与事件协议都没有版本字段——`SDKControlRequestSchema`（`src/entrypoints/sdk/controlSchemas.ts:578`）只有 `type` / `request_id` / `request`，`StdoutMessageSchema`（同文件 :642）是纯判别联合。唯一的版本约束是 (a) 应用版本下限 `checkBridgeMinVersion`（`src/bridge/bridgeEnabled.ts:160`）与 env-less 路径独立的 `min_version`（`src/bridge/envLessBridgeConfig.ts:144`），(b) work secret 的 `version === 1`（`src/bridge/workSecret.ts:6` 校验，`src/bridge/types.ts:33` 有 `version: number` 字段），(c) 会话 ID 的 `cse_`/`session_` 双标签用 GrowthBook gate 切换（`src/bridge/sessionIdCompat.ts:38`）。是否存在服务端强制的消息级版本协商，本树不可判定。"
  - "Q7（remote 与 bridge 的关系是否为「演进前后」）：两者不互相 import（已 grep：`src/remote/*` 不引 `bridge/*`，`src/bridge/*` 不引 `remote/*` 或 `server/*`），共享的只有 `src/cli/transports/`（SSE/WS/CCR）与 `src/entrypoints/sdk/` 的协议类型。注释里 `--remote`/`--teleport` 被描述为「创建/恢复 Claude Code Web (CCR) 会话」（`src/main.tsx:3401`），而 bridge 被描述为「把本机当 bridge environment 服务」（`src/entrypoints/cli.tsx:108-109`）。二者是同一协议族的两个角色，还是新旧两条独立链路，缺少提交史无法判定。"
  - "Q8（`capacityWake` 的饥饿边界）：`createCapacityWake`（`src/bridge/capacityWake.ts:28`）在 at-capacity 睡眠中合并「outer abort」与「session done」两个信号，但 `wake()` 只 abort 当前 controller 并立即换新的（同文件 :31-34）。若 `wake()` 与 `signal()` 之间存在其它 await 点，是否会丢失一次唤醒，本树只有调用顺序可读（`src/bridge/bridgeMain.ts:673` 先取信号再 heartbeat），无运行时无法证伪。"
  - "Q9（`--ide` 与 IDE 前端的关系）：`--ide` 到 REPL 只是布尔透传（`autoConnectIdeFlag`，`src/main.tsx:3076`），由 `useIDEIntegration`（`src/hooks/useIDEIntegration.tsx:15`）读取，并受 `globalConfig.autoConnectIde` / `isSupportedTerminal()` / `CLAUDE_CODE_SSE_PORT` / `CLAUDE_CODE_AUTO_CONNECT_IDE` 多个条件共同决定（同文件 :33）。所以「IDE 前端」在本树里是**工具与权限层的一个接入点**，不是启动分支；是否存在独立的 IDE 专用进程入口（不走 main.tsx）未知。"
  - "Q10（desktop / mobile 命令的边界）：`src/commands/desktop/desktop.tsx` 只渲染 `DesktopHandoff` 组件，`src/commands/mobile/mobile.tsx` 只渲染下载二维码（`PLATFORMS.ios/android` 指向应用商店），二者都不含会话协议逻辑。`getDownloadUrl` / QR 的真实跳转目标与鉴权参数不在本树，无法确认它们与 bridge 的 `connect_url`（`src/bridge/bridgeStatusUtil.ts:39`）是否同一构建块。"
---

## 1. 一句话总览

「四前端」**不是同一个入口分出来的**，而是三条独立的进程级入口 + 一个不占入口的接入点：终端交互走 `src/entrypoints/cli.tsx` 启动全量 CLI → `launchRepl` → `query()`；无头 / SDK / 桥接子进程走 [`src/main.tsx:2829`](../../../claude-code-main/src/main.tsx#L2829) 的 `void runHeadless(...)`（或桥接直接 spawn 的 `--print --sdk-url` 子进程）；桥接控制面走 [`src/entrypoints/cli.tsx:112`](../../../claude-code-main/src/entrypoints/cli.tsx#L112) 的 `feature('BRIDGE_MODE')` 快速路径 → `bridgeMain`，**完全不经过 main.tsx**；而「IDE 扩展」根本不占进程入口，它是把 `{ type: 'sse-ide' | 'ws-ide' }` 塞进 `dynamicMcpConfig.ide`、让 IDE 以 MCP server 的身份长在工具层与权限层上。四个前端真正共享的是**同一套内核**：`query()`（[`src/query.ts:219`](../../../claude-code-main/src/query.ts#L219)）/ `QueryEngine.submitMessage()`（[`src/QueryEngine.ts:209`](../../../claude-code-main/src/QueryEngine.ts#L209)）、同一份工具表、同一套 `hasPermissionsToUseTool`（[`src/utils/permissions/permissions.ts:473`](../../../claude-code-main/src/utils/permissions/permissions.ts#L473)）、以及同一个 `StdoutMessage` 协议族（[`src/entrypoints/sdk/controlSchemas.ts:642`](../../../claude-code-main/src/entrypoints/sdk/controlSchemas.ts#L642)）。**边界**只有两种：进程内用 `CanUseToolFn` 直接返回 `PermissionDecision`；跨进程一律压成 `control_request` / `control_response` 的 JSON 行。

## 2. 时序图

### 2.1 四前端拓扑（内核在中间）

```mermaid
flowchart TB
  subgraph FE1["前端 A：终端交互（同进程）"]
    A1["launchRepl<br/>replLauncher.tsx:12"]
    A2["REPL.tsx query()<br/>screens/REPL.tsx:2793"]
    A3["useCanUseTool → handleInteractivePermission<br/>useCanUseTool.tsx:28 / interactiveHandler.ts:57"]
  end

  subgraph FE2["前端 B：IDE 扩展（工具层接入，非入口）"]
    B1["--ide → autoConnectIdeFlag<br/>main.tsx:3076"]
    B2["useIDEIntegration<br/>useIDEIntegration.tsx:15"]
    B3["dynamicMcpConfig.ide<br/>{type:'sse-ide'|'ws-ide'}"]
    B4["MCP client sse-ide/ws-ide<br/>services/mcp/client.ts:678 / :708"]
  end

  subgraph FE3["前端 C：无头 SDK / print（跨进程）"]
    C1["runHeadless<br/>cli/print.ts:455"]
    C2["getStructuredIO → StructuredIO / RemoteIO<br/>print.ts:5199 / structuredIO.ts:135"]
    C3["getCanUseToolFn → createCanUseTool<br/>print.ts:4267 / structuredIO.ts:533"]
    C4["ndjsonSafeStringify + stdout<br/>ndjsonSafeStringify.ts:30"]
  end

  subgraph FE4["前端 D：远程会话（跨机，两个角色）"]
    D1["bridgeMain → runBridgeLoop<br/>bridgeMain.ts:1980 / :141"]
    D2["sessionRunner spawn 子 CLI<br/>sessionRunner.ts:248"]
    D3["RemoteSessionManager → SessionsWebSocket<br/>RemoteSessionManager.ts:95 / SessionsWebSocket.ts:82"]
  end

  subgraph KERNEL["内核（同一套）"]
    K1["query<br/>query.ts:219"]
    K2["QueryEngine.submitMessage<br/>QueryEngine.ts:209"]
    K3["hasPermissionsToUseTool<br/>permissions.ts:473"]
    K4["SDKMessage / control 协议<br/>coreSchemas.ts:1854 + controlSchemas.ts:642"]
  end

  A1 --> A2 --> K1
  A2 --> K3
  A3 -.-> K3
  B1 --> B2 --> B3 --> B4
  B4 -. 工具 + 权限请求 .-> K3
  C1 --> C2 --> C4
  C1 --> C3
  C3 -. control_request/response .-> K4
  C1 --> K2 --> K1
  D1 --> D2 --> C1
  D1 -. work/poll + work secret .-> K4
  D3 --> K4
  D3 -. POST /v1/sessions/{id}/events .-> K4
  K2 --> K1
  K1 --> K3
  B4 --> A2
```

### 2.2 时序：从按键到四种 sink

```mermaid
sequenceDiagram
    autonumber
    participant U as 用户/宿主
    participant CLI as "cli.tsx main"
    participant M as "main.tsx run()"
    participant RH as "runHeadless"
    participant SIO as "StructuredIO/RemoteIO"
    participant QE as "QueryEngine.submitMessage"
    participant Q as "query/queryLoop"
    participant BM as "bridgeMain/runBridgeLoop"
    participant SR as "createSessionSpawner"
    participant RS as "RemoteSessionManager"

    alt 终端交互
        U->>CLI: argv（无 BRIDGE_MODE / 无 -p）
        CLI->>M: await import('../main.js') → cliMain()
        M->>M: launchRepl → REPL 渲染
        U->>M: 键盘 → handlePromptSubmit
        M->>Q: for await query({...})（REPL.tsx:2793）
    else 无头 print / SDK
        U->>M: -p / --input-format stream-json
        M->>RH: void runHeadless(...)（main.tsx:2829）
        RH->>SIO: getStructuredIO(inputPrompt, {sdkUrl})
        SIO-->>RH: structuredInput（逐行 JSON）
        RH->>QE: ask({...}) → engine.submitMessage()
        SIO-->>U: NDJSON（stdout 或 WS/SSE）
    else 桥接控制面（被远程控制）
        U->>CLI: claude remote-control
        CLI->>BM: feature('BRIDGE_MODE') 快速路径（cli.tsx:112）
        BM->>BM: registerBridgeEnvironment
        loop while !aborted
            BM->>BM: pollForWork（GET .../work/poll）
            BM->>BM: decodeWorkSecret → ack
            BM->>SR: spawn(--print --sdk-url ... stream-json)
            SR-->>BM: SessionHandle（stdout NDJSON）
        end
        Note over SR: 子进程内部再走一次「无头 print」时序
    else 远程会话（观察/代言）
        U->>M: claude remote --resume / --teleport
        M->>RS: createRemoteSessionConfig + useRemoteSession
        RS->>RS: SessionsWebSocket /v1/sessions/{id}/subscribe
        U->>RS: POST /v1/sessions/{id}/events（sendEventToRemoteSession）
        RS-->>U: control_request can_use_tool → respondToPermissionRequest
    end
```

## 3. 分阶段正文

### 阶段 0：入口分叉 —— 三条路，不是一个「前端选择器」

**做什么**
进程只从 `src/entrypoints/cli.tsx` 进来：文件末尾 `void main()`（[`src/entrypoints/cli.tsx:302`](../../../claude-code-main/src/entrypoints/cli.tsx#L302)），`main`（同文件 :33）先做零 import 的 `--version` 短路，然后按 args 串联一串**互斥**快速路径，一条都不命中才 `await import('../main.js')`。与前端直接相关的只有两条：

1. `feature('BRIDGE_MODE')` 且 `args[0] ∈ {remote-control, rc, remote, sync, bridge}`（[`src/entrypoints/cli.tsx:112`](../../../claude-code-main/src/entrypoints/cli.tsx#L112)）。这条分支自己 `enableConfigs()`、查 OAuth、查 GrowthBook 门（`getBridgeDisabledReason`）、查版本下限（`checkBridgeMinVersion`）、查组织策略（`isPolicyAllowed('allow_remote_control')`），全部通过后 `await bridgeMain(args.slice(1))`（同文件 :160）并 `return`。**它不 import main.tsx**。
2. 其余情况 `await import('../main.js')` → `await cliMain()`（同文件 :295-297），进入 `src/main.tsx` 的 Commander action，再按 `feature('DIRECT_CONNECT')` / `feature('SSH_REMOTE')` / `remote|teleport` / `-p` 等分支选出「终端 REPL / direct connect / ssh / 远程会话 / 无头 print」。

**关键锚点**
`main`（[`src/entrypoints/cli.tsx:33`](../../../claude-code-main/src/entrypoints/cli.tsx#L33)）、桥接快速路径（[`src/entrypoints/cli.tsx:112`](../../../claude-code-main/src/entrypoints/cli.tsx#L112)）、`await bridgeMain`（[`src/entrypoints/cli.tsx:160`](../../../claude-code-main/src/entrypoints/cli.tsx#L160)）、`void main()`（[`src/entrypoints/cli.tsx:302`](../../../claude-code-main/src/entrypoints/cli.tsx#L302)）、`void runHeadless(...)`（[`src/main.tsx:2829`](../../../claude-code-main/src/main.tsx#L2829)）、`launchRepl`（[`src/replLauncher.tsx:12`](../../../claude-code-main/src/replLauncher.tsx#L12)）、`_pendingConnect`（[`src/main.tsx:548`](../../../claude-code-main/src/main.tsx#L548)）、`_pendingSSH`（[`src/main.tsx:577`](../../../claude-code-main/src/main.tsx#L577)）。

**为什么这么设计**
桥接是「长驻、无 UI、要自管 stdin 原始模式与信号」的进程，而 main.tsx 的 action 里塞满了 TUI 相关的一次性工作（信任对话框、Ink 根实例、hooks、MCP 预取）。把它放在快速路径里，桥接就能在**不加载 main.tsx 那一百多条 import** 的前提下启动——[`src/bridge/bridgeMain.ts:2038`](../../../claude-code-main/src/bridge/bridgeMain.ts#L2038) 的注释把代价写得很直白：bridge 绕过了 `init.ts`，所以必须自己 `enableConfigs()` + `initSinks()`；绕过了 main.tsx，所以必须自己 `checkHasTrustDialogAccepted()`，否则就无条件信任了。

**常见误解**
- 误以为「四种前端」是 main.tsx 里一个 switch 出来的。桥接**根本不在 main.tsx 里**；它是 cli.tsx 的兄弟分支。
- 误以为 `--ide` 是启动分支。它只是个布尔透传给 REPL（`autoConnectIdeFlag`，[`src/main.tsx:3076`](../../../claude-code-main/src/main.tsx#L3076)），见阶段 2。
- 误以为 `cli.tsx` 的快速路径是「可选优化」。`return` 在每条分支末尾，命中即终结进程，不是 fallthrough。

### 阶段 1：终端交互（REPL）——进程内直连内核，权限走本地对话框

**做什么**
main.tsx 的 action 在 `launchRepl`（[`src/replLauncher.tsx:12`](../../../claude-code-main/src/replLauncher.tsx#L12)）里把 `initialState` / `replProps` 交给 Ink；REPL 渲染后，用户提交由 `handlePromptSubmit` 进入 `for await (const event of query({...}))`（[`src/screens/REPL.tsx:2793`](../../../claude-code-main/src/screens/REPL.tsx#L2793)）。注意它调用的是 `query`，**不是** `QueryEngine`——`src/QueryEngine.ts` 只被 [`src/cli/print.ts:91`](../../../claude-code-main/src/cli/print.ts#L91) 引用（全树唯一消费者）。权限走 `useCanUseTool`（[`src/hooks/useCanUseTool.tsx:28`](../../../claude-code-main/src/hooks/useCanUseTool.tsx#L28)）→ `handleInteractivePermission`（[`src/hooks/toolPermission/handlers/interactiveHandler.ts:57`](../../../claude-code-main/src/hooks/toolPermission/handlers/interactiveHandler.ts#L57)），把 `ToolUseConfirm` 推进 `toolUseConfirmQueue`，由 Ink 画对话框。

**关键锚点**
`query`（[`src/query.ts:219`](../../../claude-code-main/src/query.ts#L219)）、`launchRepl`（[`src/replLauncher.tsx:12`](../../../claude-code-main/src/replLauncher.tsx#L12)）、`query` 调用点（[`src/screens/REPL.tsx:2793`](../../../claude-code-main/src/screens/REPL.tsx#L2793)）、`useCanUseTool`（[`src/hooks/useCanUseTool.tsx:28`](../../../claude-code-main/src/hooks/useCanUseTool.tsx#L28)）、`handleInteractivePermission`（[`src/hooks/toolPermission/handlers/interactiveHandler.ts:57`](../../../claude-code-main/src/hooks/toolPermission/handlers/interactiveHandler.ts#L57)）、`hasPermissionsToUseTool`（[`src/utils/permissions/permissions.ts:473`](../../../claude-code-main/src/utils/permissions/permissions.ts#L473)）、`CanUseToolFn` 类型（[`src/hooks/useCanUseTool.tsx:27`](../../../claude-code-main/src/hooks/useCanUseTool.tsx#L27)）。

**为什么这么设计**
终端是唯一「用户就在键盘前」的前端，所以只有它拥有**同步可等待的对话框**：`handleInteractivePermission` 不发 Promise 返回值，而是把回调（`onAllow` / `onReject` / `recheckPermission` / `onUserInteraction`）挂到队列项上，由 UI 在用户操作时调 `resolveOnce`。这让「一次权限请求」可以同时被四路竞争：本地对话框、PermissionRequest hook、bash classifier、桥接远端——[`interactiveHandler.ts:234`](../../../claude-code-main/src/hooks/toolPermission/handlers/interactiveHandler.ts#L234) 的注释把 bridge 列为 Race 4，写明「Whichever side (CLI or CCR) responds first wins via claim()」。

**常见误解**
- 误以为 REPL 也走 `QueryEngine`。`QueryEngine` 的注释说「One QueryEngine per conversation」，但本树里只有 print 用它；REPL 直接用 `query()`。二者共享的是 `queryLoop`，不是共享同一个入口函数。
- 误以为队列项是「阻塞等 UI」。它是回调注册；`claim()` 是原子的「检查并标记已解决」，用来防止本地与远端双答。

### 阶段 2：IDE 扩展 —— 接在工具/权限层，不在进程层

**做什么**
IDE 侧不新增入口。`--ide` 变成 `autoConnectIdeFlag`（[`src/main.tsx:3076`](../../../claude-code-main/src/main.tsx#L3076) 透传到 `replProps`），`useIDEIntegration`（[`src/hooks/useIDEIntegration.tsx:15`](../../../claude-code-main/src/hooks/useIDEIntegration.tsx#L15)）在**同时**满足 `globalConfig.autoConnectIde || autoConnectIdeFlag || isSupportedTerminal() || CLAUDE_CODE_SSE_PORT || ideToInstallExtension || CLAUDE_CODE_AUTO_CONNECT_IDE`（同文件 :33）时，往 `dynamicMcpConfig` 里塞一个 `ide` 项：`{ type: ide.url.startsWith('ws:') ? 'ws-ide' : 'sse-ide', url, authToken, scope: 'dynamic' }`。之后 MCP 客户端按类型建传输：`sse-ide` 用 `SSEClientTransport`（[`src/services/mcp/client.ts:678`](../../../claude-code-main/src/services/mcp/client.ts#L678)），`ws-ide` 用带 `X-Claude-Code-Ide-Authorization` 头的 WS（同文件 :708）；连上后发 `ide_connected` 通知（[`src/utils/ide.ts:829`](../../../claude-code-main/src/utils/ide.ts#L829)）。IDE 提供的工具于是以普通 MCP 工具出现在工具表里，IDE 的「权限/差异预览」也就复用同一条 `canUseTool` 链（例如 `openDiff` / `close_tab`，[`src/hooks/useDiffInIDE.ts:285`](../../../claude-code-main/src/hooks/useDiffInIDE.ts#L285)、`:339`）。

**关键锚点**
`autoConnectIdeFlag: ide`（[`src/main.tsx:3076`](../../../claude-code-main/src/main.tsx#L3076)）、`useIDEIntegration`（[`src/hooks/useIDEIntegration.tsx:15`](../../../claude-code-main/src/hooks/useIDEIntegration.tsx#L15)）、自动连接判据（[`src/hooks/useIDEIntegration.tsx:33`](../../../claude-code-main/src/hooks/useIDEIntegration.tsx#L33)）、`initializeIdeIntegration`（[`src/utils/ide.ts:1288`](../../../claude-code-main/src/utils/ide.ts#L1288)）、`maybeNotifyIDEConnected`（[`src/utils/ide.ts:829`](../../../claude-code-main/src/utils/ide.ts#L829)）、`sse-ide` 传输（[`src/services/mcp/client.ts:678`](../../../claude-code-main/src/services/mcp/client.ts#L678)）、`ws-ide` 传输（[`src/services/mcp/client.ts:708`](../../../claude-code-main/src/services/mcp/client.ts#L708)）、`--ide` 选项定义（[`src/main.tsx:1000`](../../../claude-code-main/src/main.tsx#L1000)）。

**为什么这么设计**
把 IDE 做成 MCP server 而不是第二个 RPC 协议，可以复用三样已经存在的东西：工具注册（`mcp__ide__*` 与内置工具同表）、权限判定（IDE 的工具也过 `hasPermissionsToUseTool`）、以及「谁连着」的状态（`getConnectedIdeName`，[`src/utils/ide.ts:1179`](../../../claude-code-main/src/utils/ide.ts#L1179)）。代价是 IDE 的能力被压成 MCP 的 tools/notifications 语法——这也是为什么 `openDiff` 是工具调用而不是专用通道。

**常见误解**
- 误以为「IDE 桥接」和 `claude remote-control` 是同一件事。前者是**本地 MCP 直连**（进程内到 IDE 的 127.0.0.1 端口），后者是**服务端中转的远程控制**（`bridge/`）。名字都叫 bridge，代码路径毫不相干。
- 误以为 IDE 场景没有独立身份。它有两个：`CLAUDE_CODE_ENTRYPOINT=claude-vscode` → `clientType='claude-vscode'`（[`src/main.tsx:823`](../../../claude-code-main/src/main.tsx#L823)），且该 clientType 会影响认证策略（`preferThirdPartyAuthentication` 对它特判，[`src/bootstrap/state.ts:1236`](../../../claude-code-main/src/bootstrap/state.ts#L1236)）；以及 SDK 侧的内置 MCP server 名 `claude-vscode`（[`src/cli/print.ts:1457`](../../../claude-code-main/src/cli/print.ts#L1457) 调 `setupVscodeSdkMcp`）。
- 误以为 `sse-ide` 会走鉴权。[`src/services/mcp/client.ts:680`](../../../claude-code-main/src/services/mcp/client.ts#L680) 的注释写明「IDE servers don't need authentication」，authToken 只对 `ws-ide` 生效。

### 阶段 3：无头 print / SDK —— NDJSON 边界，权限变成一问一答

**做什么**
`runHeadless`（[`src/cli/print.ts:455`](../../../claude-code-main/src/cli/print.ts#L455)）先决定 I/O 载体：`getStructuredIO(inputPrompt, { sdkUrl })`（[`src/cli/print.ts:5199`](../../../claude-code-main/src/cli/print.ts#L5199)）——有 `--sdk-url` 就 `new RemoteIO(...)`（[`src/cli/remoteIO.ts:35`](../../../claude-code-main/src/cli/remoteIO.ts#L35)，走 WS/SSE），否则 `new StructuredIO(...)`（[`src/cli/structuredIO.ts:135`](../../../claude-code-main/src/cli/structuredIO.ts#L135)，走 stdin/stdout）。输入侧：`--print` 的字符串 prompt 被包装成单条 `SDKUserMessage` 再转成流（[`print.ts:5205-5221`](../../../claude-code-main/src/cli/print.ts#L5205-L5221)），`--input-format stream-json` 则把 `process.stdin` 当 `AsyncIterable<string>`（[`src/main.tsx:857`](../../../claude-code-main/src/main.tsx#L857) 的 `getInputPrompt`），由 `StructuredIO.read()` 按 `\n` 切行 `jsonParse`（[`structuredIO.ts:215`](../../../claude-code-main/src/cli/structuredIO.ts#L215) 的 `read()`）。输出侧：`runHeadlessStreaming`（[`src/cli/print.ts:976`](../../../claude-code-main/src/cli/print.ts#L976)）返回 `output` 流（[`print.ts:1022`](../../../claude-code-main/src/cli/print.ts#L1022) 拿到 `structuredIO.outbound`），`runHeadless` 逐条 `await structuredIO.write(message)`（[`print.ts:885`](../../../claude-code-main/src/cli/print.ts#L885)），而 `write` 的实现就一行 `writeToStdout(ndjsonSafeStringify(message) + '\n')`（[`structuredIO.ts:465`](../../../claude-code-main/src/cli/structuredIO.ts#L465)）。`--output-format` 三态在 [`src/cli/print.ts:917-955`](../../../claude-code-main/src/cli/print.ts#L917-L955) 分流：`json` 只打最后一条 `result`（verbose 时打整条数组），`stream-json` 已经逐条打过、这里不再打，`text` 取 `result.result`。

**关键锚点**
`runHeadless`（[`src/cli/print.ts:455`](../../../claude-code-main/src/cli/print.ts#L455)）、`runHeadlessStreaming`（[`src/cli/print.ts:976`](../../../claude-code-main/src/cli/print.ts#L976)）、`getStructuredIO`（[`src/cli/print.ts:5199`](../../../claude-code-main/src/cli/print.ts#L5199)）、`StructuredIO`（[`src/cli/structuredIO.ts:135`](../../../claude-code-main/src/cli/structuredIO.ts#L135)）、`StructuredIO.write`（[`src/cli/structuredIO.ts:465`](../../../claude-code-main/src/cli/structuredIO.ts#L465)）、`ndjsonSafeStringify`（[`src/cli/ndjsonSafeStringify.ts:30`](../../../claude-code-main/src/cli/ndjsonSafeStringify.ts#L30)）、`RemoteIO`（[`src/cli/remoteIO.ts:35`](../../../claude-code-main/src/cli/remoteIO.ts#L35)）、`getInputPrompt`（[`src/main.tsx:857`](../../../claude-code-main/src/main.tsx#L857)）、`installStreamJsonStdoutGuard`（[`src/utils/streamJsonStdoutGuard.ts:49`](../../../claude-code-main/src/utils/streamJsonStdoutGuard.ts#L49)）、`--input-format` 选项（[`src/main.tsx:976`](../../../claude-code-main/src/main.tsx#L976)）、stream-json 必须 verbose 的强制（[`src/cli/print.ts:788`](../../../claude-code-main/src/cli/print.ts#L788)）。

**为什么这么设计**
「一行一条 JSON」是最省的跨语言契约：宿主不必实现流式解析器，逐行 `JSON.parse` 即可。因此有两处不显眼但必要的防御：`ndjsonSafeStringify` 把 `U+2028`/`U+2029` 转成 `\uXXXX`（[`ndjsonSafeStringify.ts:4-18`](../../../claude-code-main/src/cli/ndjsonSafeStringify.ts#L4-L18) 的注释：任何按 ECMA-262 行终止符语义切流的接收方都会把 JSON 切成两半）；`installStreamJsonStdoutGuard`（[`print.ts:595`](../../../claude-code-main/src/cli/print.ts#L595) 调用）把任何非 JSON 的 stdout 写入改道 stderr，因为「调试打印、依赖的 console.log、库 banner 都会破坏客户端的逐行解析器」。`--output-format stream-json` 强制 `--verbose`（[`print.ts:787`](../../../claude-code-main/src/cli/print.ts#L787)）看似苛刻，实际是让「逐条 emit」这条路径只有一种打开方式。

**常见误解**
- 误以为 `--print` 与 `--input-format stream-json` 是两种前端。它们是**同一个** `runHeadless` 的两种 I/O 装配；`text`/`json`/`stream-json` 只是 sink 的三态。
- 误以为没 UI 时权限会被「自动允许」。`getCanUseToolFn`（[`src/cli/print.ts:4267`](../../../claude-code-main/src/cli/print.ts#L4267)）在 `--sdk-url` 下把工具名强设为 `'stdio'`（[`print.ts:802`](../../../claude-code-main/src/cli/print.ts#L802)），于是 `StructuredIO.createCanUseTool`（[`structuredIO.ts:533`](../../../claude-code-main/src/cli/structuredIO.ts#L533)）发 `can_use_tool` 的 `control_request` 并等 `control_response`；**没有** sdkUrl 也没有 `--permission-prompt-tool` 时，它只是把 `hasPermissionsToUseTool` 的结果原样返回——若结果是 `ask`，下游 `toolExecution` 的 `if (permissionDecision.behavior !== 'allow')`（[`src/services/tools/toolExecution.ts:995`](../../../claude-code-main/src/services/tools/toolExecution.ts#L995)）把它当**拒绝**处理。所以「无 UI 的默认行为是拒绝，不是放行」。
- 误以为被拒绝的 `ask` 会补一条「请用户确认」。不会：`ask` 只带 `message` / `contentBlocks`（[`src/types/permissions.ts:202`](../../../claude-code-main/src/types/permissions.ts#L202)），在 headless 里以 `tool_result` + `is_error: true` 的形式回到对话（[`toolExecution.ts:1032-1050`](../../../claude-code-main/src/services/tools/toolExecution.ts#L1032-L1050)）。

### 阶段 4：桥接（remote-control）——poll 分发 + spawn 子 CLI

**做什么**
`bridgeMain`（[`src/bridge/bridgeMain.ts:1980`](../../../claude-code-main/src/bridge/bridgeMain.ts#L1980)）先做本地准备：`parseArgs`（同文件 :1737）校验 `--permission-mode` 等，`enableConfigs()` + `initSinks()`（因为它绕过了 `init.ts`），`checkHasTrustDialogAccepted()`（因为绕过了 main.tsx 的信任对话框），`getBridgeAccessToken()`（[`src/bridge/bridgeConfig.ts:38`](../../../claude-code-main/src/bridge/bridgeConfig.ts#L38)），首次运行还要 readline 征得 `remoteDialogSeen` 同意（[`src/bridge/bridgeMain.ts:2117`](../../../claude-code-main/src/bridge/bridgeMain.ts#L2117)）。然后 `createSessionSpawner`（[`sessionRunner.ts:248`](../../../claude-code-main/src/bridge/sessionRunner.ts#L248)）建 spawner、`createBridgeLogger`（[`bridgeUI.ts:42`](../../../claude-code-main/src/bridge/bridgeUI.ts#L42)）建状态行、`createBridgeApiClient`（[`bridgeApi.ts:68`](../../../claude-code-main/src/bridge/bridgeApi.ts#L68)）建 API 客户端，最后 `await runBridgeLoop(...)`（[`bridgeMain.ts:2732`](../../../claude-code-main/src/bridge/bridgeMain.ts#L2732)；无头版在 `:2953`）。

`runBridgeLoop`（[`bridgeMain.ts:141`](../../../claude-code-main/src/bridge/bridgeMain.ts#L141)）是**纯 poll**：`while (!loopSignal.aborted)`（同文件 :600）里每轮先 `getPollIntervalConfig()`（`bridgePollConfig` 走 GrowthBook `tengu_bridge_poll_interval_config`，5 分钟刷新一次，失败回 `DEFAULT_POLL_CONFIG`），再 `await api.pollForWork(environmentId, environmentSecret, loopSignal, reclaim_older_than_ms)`（同文件 :607，即 `GET /v1/environments/{id}/work/poll`）。返回 `null` 表示无活：按 `activeSessions.size` 与 `config.maxSessions` 选睡眠时长；到达容量上限时进入「heartbeat-while-at-capacity」内层循环（内层调的是 `heartbeatActiveWorkItems`，同文件 :202），并在 `pollDeadline`（`atCapMs`）到点后跳出去再 poll 一次当 liveness 信号。有活则 `decodeWorkSecret(work.secret)`（同文件 :790）→ `switch (work.data.type)`（:853）→ `acknowledgeWork`（[`bridgeApi.ts:249`](../../../claude-code-main/src/bridge/bridgeApi.ts#L249)）→（v2 时）`registerWorker`（[`workSecret.ts:97`](../../../claude-code-main/src/bridge/workSecret.ts#L97)）→ `spawner.spawn(...)`（经 `safeSpawn`，[`bridgeMain.ts:133`](../../../claude-code-main/src/bridge/bridgeMain.ts#L133)）。

子进程的命令行是把无头前端**再启动一次**（[`sessionRunner.ts:288-303`](../../../claude-code-main/src/bridge/sessionRunner.ts#L288-L303)）：`--print --sdk-url <ws(s)://…/session_ingress/ws/{id}> --session-id <id> --input-format stream-json --output-format stream-json --replay-user-messages`，外加 `--permission-mode`（若指定）。环境变量里塞 `CLAUDE_CODE_ENVIRONMENT_KIND=bridge`（[`sessionRunner.ts:311`](../../../claude-code-main/src/bridge/sessionRunner.ts#L311)，`RemoteIO` 靠它开 keep_alive，见 [`remoteIO.ts:96`](../../../claude-code-main/src/cli/remoteIO.ts#L96)）、`CLAUDE_CODE_SESSION_ACCESS_TOKEN=opts.accessToken`（:313），并显式把 `CLAUDE_CODE_OAUTH_TOKEN: undefined`（:310，注释在 :308-309：让子进程用会话令牌而非父进程 OAuth）。

**关键锚点**
`runBridgeLoop`（[`src/bridge/bridgeMain.ts:141`](../../../claude-code-main/src/bridge/bridgeMain.ts#L141)）、poll 调用（[`src/bridge/bridgeMain.ts:607`](../../../claude-code-main/src/bridge/bridgeMain.ts#L607)）、`decodeWorkSecret`（[`src/bridge/workSecret.ts:6`](../../../claude-code-main/src/bridge/workSecret.ts#L6)）、`buildSdkUrl`（[`src/bridge/workSecret.ts:41`](../../../claude-code-main/src/bridge/workSecret.ts#L41)）、`registerWorker`（[`src/bridge/workSecret.ts:97`](../../../claude-code-main/src/bridge/workSecret.ts#L97)）、`bridgeMain`（[`src/bridge/bridgeMain.ts:1980`](../../../claude-code-main/src/bridge/bridgeMain.ts#L1980)）、`createSessionSpawner`（[`src/bridge/sessionRunner.ts:248`](../../../claude-code-main/src/bridge/sessionRunner.ts#L248)）、spawn 参数（[`src/bridge/sessionRunner.ts:288`](../../../claude-code-main/src/bridge/sessionRunner.ts#L288)）、`createBridgeApiClient`（[`src/bridge/bridgeApi.ts:68`](../../../claude-code-main/src/bridge/bridgeApi.ts#L68)）、`pollForWork`（[`src/bridge/bridgeApi.ts:199`](../../../claude-code-main/src/bridge/bridgeApi.ts#L199)）、`getPollIntervalConfig`（[`src/bridge/pollConfig.ts:102`](../../../claude-code-main/src/bridge/pollConfig.ts#L102)）、`capacityWake`（[`src/bridge/bridgeMain.ts:194`](../../../claude-code-main/src/bridge/bridgeMain.ts#L194)）、`createCapacityWake`（[`src/bridge/capacityWake.ts:28`](../../../claude-code-main/src/bridge/capacityWake.ts#L28)）、`onPermissionRequest` 只记日志（[`src/bridge/bridgeMain.ts:2586`](../../../claude-code-main/src/bridge/bridgeMain.ts#L2586)）、`onSessionTimeout`（[`src/bridge/bridgeMain.ts:1678`](../../../claude-code-main/src/bridge/bridgeMain.ts#L1678)）、`DEFAULT_SESSION_TIMEOUT_MS`（[`src/bridge/types.ts:2`](../../../claude-code-main/src/bridge/types.ts#L2)）。

**为什么这么设计**
poll 而不是 push，换来的是**服务端不需要知道 worker 的地址**：worker 只出站。代价是空转与延迟，于是有三层补偿：`not_at_capacity` 2s（[`pollConfigDefaults.ts:13`](../../../claude-code-main/src/bridge/pollConfigDefaults.ts#L13)）、`at_capacity` 600s（同文件 :30，注释在 :21 给出的理由是「Redis 里 `BRIDGE_LAST_POLL_TTL=4h`，10 分钟留 24 倍余量」）、以及 capacity 心跳（`non_exclusive_heartbeat_interval_ms`，默认 0 = 关）。`capacityWake`（[`capacityWake.ts:28`](../../../claude-code-main/src/bridge/capacityWake.ts#L28)）解决的正是 poll 模型的固有延迟：at-capacity 时 sleep 600s，但只要有会话结束（[`bridgeMain.ts:467`](../../../claude-code-main/src/bridge/bridgeMain.ts#L467) 调 `capacityWake.wake()`），睡眠立刻中止、马上再 poll，新工作不用等 10 分钟。它的实现是把「外部 abort」与「内部 wake」两个 `AbortSignal` 合成一个（同文件 :43-53），sleep 拿合成信号。

**常见误解**
- 误以为桥接自己跑主循环。**不跑**。`src/bridge/*` 全树 grep 不到 `QueryEngine` / `ask(` / `query(` 的任何引用；桥接只 spawn 子 CLI，循环在子进程里。父进程管的是 work 生命周期（ack / stop / heartbeat / 超时 watchdog / worktree）。
- 误以为 `capacityWake` 是「推送通道」。它是**本地 AbortSignal 触发器**，只用来提前结束一次 sleep；跨进程仍然只有 poll。
- 误以为桥接父进程会代替用户点「允许」。[`bridgeMain.ts:2586`](../../../claude-code-main/src/bridge/bridgeMain.ts#L2586) 的 `onPermissionRequest` 只有一行日志，注释里写着 `(not auto-approving)`；`bridgeApi.sendPermissionResponseEvent`（[`bridgeApi.ts:419`](../../../claude-code-main/src/bridge/bridgeApi.ts#L419)）全树无调用者。权限往返由子进程自己完成（因为 `--sdk-url` 让 [`print.ts:802`](../../../claude-code-main/src/cli/print.ts#L802) 强制 `'stdio'`）。
- 误以为 `--permission-mode` 是父进程在用。它只是拼进子进程命令行（[`sessionRunner.ts:301`](../../../claude-code-main/src/bridge/sessionRunner.ts#L301)），真正生效在子进程的 `AppState`。

### 阶段 5：远程会话（remote / server）——本机当观察者，循环在别处

**做什么**
`claude remote ... / --teleport` 走 main.tsx 的 `if (remote !== null || teleport)`（[`src/main.tsx:3403`](../../../claude-code-main/src/main.tsx#L3403)）：查策略 `allow_remote_sessions`，然后 `createRemoteSessionConfig(sessionId, getAccessToken, orgUUID, hasInitialPrompt)`（[`src/remote/RemoteSessionManager.ts:329`](../../../claude-code-main/src/remote/RemoteSessionManager.ts#L329)，调用点 [`src/main.tsx:3467`](../../../claude-code-main/src/main.tsx#L3467)）并交给 `launchRepl`。REPL 里 `useRemoteSession`（[`src/hooks/useRemoteSession.ts:76`](../../../claude-code-main/src/hooks/useRemoteSession.ts#L76)）new 一个 `RemoteSessionManager`（[`RemoteSessionManager.ts:95`](../../../claude-code-main/src/remote/RemoteSessionManager.ts#L95)），后者建 `SessionsWebSocket`（[`SessionsWebSocket.ts:82`](../../../claude-code-main/src/remote/SessionsWebSocket.ts#L82)），连 `wss://{BASE_API_URL}/v1/sessions/{sessionId}/subscribe?organization_uuid={orgUuid}`（同文件 :100 起），带 `Authorization: Bearer` 与 `anthropic-version: 2023-06-01`。**输入不是 WS**：用户消息走 `POST /v1/sessions/{id}/events`（`sendEventToRemoteSession`，[`src/utils/teleport/api.ts:361`](../../../claude-code-main/src/utils/teleport/api.ts#L361)），并带 `anthropic-beta: ccr-byoc-2025-07-29` 与 `x-organization-uuid`。**权限是 WS 反向请求**：服务端发 `control_request`（`subtype: 'can_use_tool'`）→ 本地入队 → 用户决定 → `respondToPermissionRequest`（[`RemoteSessionManager.ts:247`](../../../claude-code-main/src/remote/RemoteSessionManager.ts#L247)）把 `control_response` 从 WS 发回。渲染侧把 SDKMessage 转回 REPL 消息用 `convertSDKMessage`（[`src/remote/sdkMessageAdapter.ts:168`](../../../claude-code-main/src/remote/sdkMessageAdapter.ts#L168)），缺本地工具定义时用 `createSyntheticAssistantMessage` + `createToolStub`（[`src/remote/remotePermissionBridge.ts:12`](../../../claude-code-main/src/remote/remotePermissionBridge.ts#L12)）造桩。

direct connect（`claude connect cc://`）是第三条：`feature('DIRECT_CONNECT')` 分支（`src/main.tsx:3156`）→ `parseConnectUrl`（缺失）→ `createDirectConnectSession`（[`src/server/createDirectConnectSession.ts:26`](../../../claude-code-main/src/server/createDirectConnectSession.ts#L26)，`POST {serverUrl}/sessions`，zod 校验 `{session_id, ws_url, work_dir?}`，[`src/server/types.ts:5`](../../../claude-code-main/src/server/types.ts#L5)）→ `DirectConnectSessionManager`（[`src/server/directConnectManager.ts:40`](../../../claude-code-main/src/server/directConnectManager.ts#L40)）连 `ws_url`，按 `\n` 切 NDJSON、`can_use_tool` 回调本地、其余消息转发。

**关键锚点**
`createRemoteSessionConfig`（[`src/remote/RemoteSessionManager.ts:329`](../../../claude-code-main/src/remote/RemoteSessionManager.ts#L329)）、`RemoteSessionManager`（[`src/remote/RemoteSessionManager.ts:95`](../../../claude-code-main/src/remote/RemoteSessionManager.ts#L95)）、`respondToPermissionRequest`（[`src/remote/RemoteSessionManager.ts:247`](../../../claude-code-main/src/remote/RemoteSessionManager.ts#L247)）、`SessionsWebSocket`（[`src/remote/SessionsWebSocket.ts:82`](../../../claude-code-main/src/remote/SessionsWebSocket.ts#L82)）、`convertSDKMessage`（[`src/remote/sdkMessageAdapter.ts:168`](../../../claude-code-main/src/remote/sdkMessageAdapter.ts#L168)）、`sendEventToRemoteSession`（[`src/utils/teleport/api.ts:361`](../../../claude-code-main/src/utils/teleport/api.ts#L361)）、`useRemoteSession`（[`src/hooks/useRemoteSession.ts:76`](../../../claude-code-main/src/hooks/useRemoteSession.ts#L76)）、`createDirectConnectSession`（[`src/server/createDirectConnectSession.ts:26`](../../../claude-code-main/src/server/createDirectConnectSession.ts#L26)）、`DirectConnectSessionManager`（[`src/server/directConnectManager.ts:40`](../../../claude-code-main/src/server/directConnectManager.ts#L40)）、`connectResponseSchema`（[`src/server/types.ts:5`](../../../claude-code-main/src/server/types.ts#L5)）、remote 分支（[`src/main.tsx:3403`](../../../claude-code-main/src/main.tsx#L3403)）、viewer 模式（[`src/main.tsx:3329`](../../../claude-code-main/src/main.tsx#L3329)）。

**为什么这么设计**
WS 是**单向广播**、HTTP POST 是**可靠投递**，两者分开才能各自最优：读方向要低延迟、可重放（服务端按 `lastEventId`/`seq` 补发），写方向要「一次成功或明确失败」（`sendEventToRemoteSession` 返回 boolean，超时 30s，注释说冷启动约 2.6s）。`viewerOnly` 模式（[`RemoteSessionManager.ts:56-60`](../../../claude-code-main/src/remote/RemoteSessionManager.ts#L56-L60)）进一步说明这个前端可以是纯观察者：不转发 interrupt、不超时重连、不改标题。

**常见误解**
- 误以为远程会话在本机执行工具。本机没有循环：`useRemoteSession` 只做「转消息 + 收集权限决定」，工具在 CCR 容器里跑（[`remotePermissionBridge.ts:10-11`](../../../claude-code-main/src/remote/remotePermissionBridge.ts#L10-L11) 注释：「in remote mode we don't have a real one — the tool use runs on the CCR container」）。
- 误以为 remote 与 bridge 是同一套代码。**不是**。已 grep 确认：`src/remote/*` 不 import `src/bridge/*`，`src/bridge/*` 也不 import `src/remote/*` 或 `src/server/*`。共享的只有 `src/cli/transports/`（`SSETransport:162`、`CCRClient:262`、`HybridTransport:54`、`WebSocketTransport:74`）与协议类型。
- 误以为 direct-connect 的服务端在树里。不在：`src/server/` 只剩 3 个客户端文件，`server.ts`/`sessionManager.ts`/`lockfile.ts`/`parseConnectUrl.ts`/`connectHeadless.ts` 全部缺失（见 Q3）。

### 阶段 6：teleport / ssh —— 跨机搬运的是「代码 + 事件日志」

**做什么**
`teleportToRemote`（[`src/utils/teleport.tsx:730`](../../../claude-code-main/src/utils/teleport.tsx#L730)）把本机会话搬到远端：优先 `git source`（GitHub url + branch），失败/无远端时退到 **git bundle**——`createAndUploadGitBundle`（[`src/utils/teleport/gitBundle.ts:152`](../../../claude-code-main/src/utils/teleport/gitBundle.ts#L152)）按 `git stash create` → `update-ref refs/seed/stash` → `git bundle create --all` → `POST /v1/files` 上传 → 清理 ref 的顺序走，把 `seed_bundle_file_id` 放进 session context（同文件 :873）。反方向 `teleportResumeCodeSession`（[`teleport.tsx:430`](../../../claude-code-main/src/utils/teleport.tsx#L430)）先 `fetchSession`（[`src/utils/teleport/api.ts:289`](../../../claude-code-main/src/utils/teleport/api.ts#L289)）拿会话元数据、`validateSessionRepository` 校验 cwd 是否对应同一 repo，再 `checkOutTeleportedSessionBranch`（[`teleport.tsx:315`](../../../claude-code-main/src/utils/teleport.tsx#L315)）切分支，最后 `pollRemoteSessionEvents`（[`teleport.tsx:633`](../../../claude-code-main/src/utils/teleport.tsx#L633)）从 `/v1/sessions/{id}/events` 按 `after_id` 增量拉事件（`MAX_EVENT_PAGES = 50` 防卡死游标），把事件当消息重建对话。**状态载体是 git 对象 + 事件流，不是进程内存**。无头模式下同一套逻辑在 [`src/cli/print.ts:4989`](../../../claude-code-main/src/cli/print.ts#L4989) 的 `if (options.teleport)` 里复用（`validateGitState` → `teleportResumeCodeSession` → `checkOutTeleportedSessionBranch` → `processMessagesForTeleportResume`）。

ssh 是第四条跨机路径，但实现缺失：`claude ssh <host> [dir]` 的 argv 解析在 [`src/main.tsx:706`](../../../claude-code-main/src/main.tsx#L706)（gate `feature('SSH_REMOTE')`），真正的分支在 [`src/main.tsx:3193`](../../../claude-code-main/src/main.tsx#L3193)，`await import('./ssh/createSSHSession.js')`（:3203）并解构 `createSSHSession` / `createLocalSSHSession` / `SSHSessionError`；成功后 `setOriginalCwd(sshSession.remoteCwd)`、`setDirectConnectServerUrl(...)`，再造一条 system message 交给 `launchRepl`（:3242）。REPL 侧用 `useSSHSession`（[`src/hooks/useSSHSession.ts:48`](../../../claude-code-main/src/hooks/useSSHSession.ts#L48)）建 manager，走的是和 remote 一样的 `convertSDKMessage` + 权限桩路径。

**关键锚点**
`teleportToRemote`（[`src/utils/teleport.tsx:730`](../../../claude-code-main/src/utils/teleport.tsx#L730)）、`teleportResumeCodeSession`（[`src/utils/teleport.tsx:430`](../../../claude-code-main/src/utils/teleport.tsx#L430)）、`pollRemoteSessionEvents`（[`src/utils/teleport.tsx:633`](../../../claude-code-main/src/utils/teleport.tsx#L633)）、`createAndUploadGitBundle`（[`src/utils/teleport/gitBundle.ts:152`](../../../claude-code-main/src/utils/teleport/gitBundle.ts#L152)）、`fetchSession`（[`src/utils/teleport/api.ts:289`](../../../claude-code-main/src/utils/teleport/api.ts#L289)）、`updateSessionTitle`（[`src/utils/teleport/api.ts:425`](../../../claude-code-main/src/utils/teleport/api.ts#L425)）、teleport print 分支（[`src/cli/print.ts:4989`](../../../claude-code-main/src/cli/print.ts#L4989)）、ssh 分支（[`src/main.tsx:3193`](../../../claude-code-main/src/main.tsx#L3193)）、ssh 动态导入（[`src/main.tsx:3203`](../../../claude-code-main/src/main.tsx#L3203)）、`useSSHSession`（[`src/hooks/useSSHSession.ts:48`](../../../claude-code-main/src/hooks/useSSHSession.ts#L48)）。

**为什么这么设计**
会话的状态其实是三样：工作区文件、对话历史、以及「正在跑的 turn」。teleport 只搬前两样，且用 git 表达第一样——因为 bundle 能连未提交的 WIP 一起打包（`refs/seed/stash`），不需要远端仓库权限，也不需要用户先 commit。第三样不搬，所以 resume 之后是「从事件日志重放历史、再继续」而不是「接着那个 turn」。

**常见误解**
- 误以为 teleport 搬的是内存里的会话对象。搬的是 git 对象 + `/v1/sessions/{id}/events` 的事件序列。
- 误以为 bundle 一定成功。[`gitBundle.ts:47-49`](../../../claude-code-main/src/utils/teleport/gitBundle.ts#L47-L49) 注释的三档回退（`--all` → `HEAD` → squashed-root）和 `DEFAULT_BUNDLE_MAX_BYTES = 100MB`（:26）说明它有大小上限与失败分支。
- 误以为本树能跑 `claude ssh`。**不能**：`src/ssh/` 目录不存在，类型与值都缺；[`main.tsx:3195`](../../../claude-code-main/src/main.tsx#L3195) 的三行注释（probe remote / deploy binary / `-R` 转发 unix socket）是作者口径，不是可核对实现。见 Q1。

## 4. 锚点表

| # | 符号 | 位置 | 说明 |
| --- | --- | --- | --- |
| 1 | `main` | [`src/entrypoints/cli.tsx:33`](../../../claude-code-main/src/entrypoints/cli.tsx#L33) | 进程引导入口；全部 import 动态化以服务快速路径 |
| 2 | `feature('BRIDGE_MODE')` | [`src/entrypoints/cli.tsx:112`](../../../claude-code-main/src/entrypoints/cli.tsx#L112) | `BRIDGE_MODE` 快速路径：`remote-control`/`rc`/`remote`/`sync`/`bridge` 五个别名 |
| 3 | `bridgeMain` | [`src/entrypoints/cli.tsx:160`](../../../claude-code-main/src/entrypoints/cli.tsx#L160) | 桥接分支的终点；随后 `return`，不进 main.tsx |
| 4 | `main` | [`src/entrypoints/cli.tsx:302`](../../../claude-code-main/src/entrypoints/cli.tsx#L302) | 模块尾部 `void main()`，源码树里可见的进程入口 |
| 5 | `runHeadless` | [`src/main.tsx:2829`](../../../claude-code-main/src/main.tsx#L2829) | 无头分支的调用点，`void` 前缀（不 await） |
| 6 | `launchRepl` | [`src/replLauncher.tsx:12`](../../../claude-code-main/src/replLauncher.tsx#L12) | 四条「带 UI」路径（REPL / direct connect / ssh / remote）的共同出口 |
| 7 | `autoConnectIdeFlag` | [`src/main.tsx:3076`](../../../claude-code-main/src/main.tsx#L3076) | `--ide` 的唯一去处：透传给 REPL 的布尔，不是启动分支 |
| 8 | `runBridgeLoop` | [`src/bridge/bridgeMain.ts:141`](../../../claude-code-main/src/bridge/bridgeMain.ts#L141) | 桥接控制面主循环（poll 分发 + spawn） |
| 9 | `loopSignal` | [`src/bridge/bridgeMain.ts:600`](../../../claude-code-main/src/bridge/bridgeMain.ts#L600) | poll 循环头 `while (!loopSignal.aborted)`；`loopSignal` 由本地 controller 与外部 signal 联动 |
| 10 | `pollForWork` | [`src/bridge/bridgeMain.ts:607`](../../../claude-code-main/src/bridge/bridgeMain.ts#L607) | 每轮唯一的取活动作（`GET .../work/poll`） |
| 11 | `decodeWorkSecret` | [`src/bridge/bridgeMain.ts:790`](../../../claude-code-main/src/bridge/bridgeMain.ts#L790) | work secret（base64url JSON）解码入口 |
| 12 | `capacityWake` | [`src/bridge/bridgeMain.ts:194`](../../../claude-code-main/src/bridge/bridgeMain.ts#L194) | at-capacity 睡眠的提前唤醒器；会话结束时 `wake()` |
| 13 | `bridgeMain` | [`src/bridge/bridgeMain.ts:1980`](../../../claude-code-main/src/bridge/bridgeMain.ts#L1980) | 桥接进程主函数（本地准备 + 建 api/spawner/logger + 进循环） |
| 14 | `runBridgeHeadless` | [`src/bridge/bridgeMain.ts:2810`](../../../claude-code-main/src/bridge/bridgeMain.ts#L2810) | daemon worker 用的非交互桥接入口；本树无调用者（见 Q4） |
| 15 | `BridgeHeadlessPermanentError` | [`src/bridge/bridgeMain.ts:2778`](../../../claude-code-main/src/bridge/bridgeMain.ts#L2778) | 「不可重试」分类：信任未接受 / worktree 不可用 / 非 https |
| 16 | `onPermissionRequest` | [`src/bridge/bridgeMain.ts:2586`](../../../claude-code-main/src/bridge/bridgeMain.ts#L2586) | 桥接父进程收到 `can_use_tool` 只记日志，注释标明 `not auto-approving` |
| 17 | `createSessionSpawner` | [`src/bridge/sessionRunner.ts:248`](../../../claude-code-main/src/bridge/sessionRunner.ts#L248) | 子 CLI 的 spawner 工厂 |
| 18 | `scriptArgs` | [`src/bridge/sessionRunner.ts:288`](../../../claude-code-main/src/bridge/sessionRunner.ts#L288) | 子进程参数起点：`--print --sdk-url ... stream-json --replay-user-messages` |
| 19 | `decodeWorkSecret` | [`src/bridge/workSecret.ts:6`](../../../claude-code-main/src/bridge/workSecret.ts#L6) | 校验 `version === 1` 与 `session_ingress_token` / `api_base_url` |
| 20 | `buildSdkUrl` | [`src/bridge/workSecret.ts:41`](../../../claude-code-main/src/bridge/workSecret.ts#L41) | 由 api base 拼 `ws(s)://host/{v1|v2}/session_ingress/ws/{id}` |
| 21 | `registerWorker` | [`src/bridge/workSecret.ts:97`](../../../claude-code-main/src/bridge/workSecret.ts#L97) | CCR v2 `POST /worker/register`，返回 `worker_epoch` |
| 22 | `createBridgeApiClient` | [`src/bridge/bridgeApi.ts:68`](../../../claude-code-main/src/bridge/bridgeApi.ts#L68) | environments API 客户端；`getHeaders` 注入 Bearer 与 `X-Trusted-Device-Token` |
| 23 | `pollForWork` | [`src/bridge/bridgeApi.ts:199`](../../../claude-code-main/src/bridge/bridgeApi.ts#L199) | `GET /v1/environments/{id}/work/poll`，`null` 表示无活 |
| 24 | `acknowledgeWork` | [`src/bridge/bridgeApi.ts:249`](../../../claude-code-main/src/bridge/bridgeApi.ts#L249) | `POST .../work/{id}/ack` 后子进程才开始跑 |
| 25 | `reconnectSession` | [`src/bridge/bridgeApi.ts:358`](../../../claude-code-main/src/bridge/bridgeApi.ts#L358) | `POST .../bridge/reconnect`：JWT 过期 / v2 刷新时让服务端重派 |
| 26 | `heartbeatWork` | [`src/bridge/bridgeApi.ts:387`](../../../claude-code-main/src/bridge/bridgeApi.ts#L387) | `POST .../work/{id}/heartbeat`，用 JWT 而非 environment secret |
| 27 | `sendPermissionResponseEvent` | [`src/bridge/bridgeApi.ts:419`](../../../claude-code-main/src/bridge/bridgeApi.ts#L419) | 仅定义、全树无调用者（见 Q5） |
| 28 | `BridgeApiClient` | [`src/bridge/types.ts:133`](../../../claude-code-main/src/bridge/types.ts#L133) | 上面七个方法的接口契约 |
| 29 | `WorkSecret` | [`src/bridge/types.ts:33`](../../../claude-code-main/src/bridge/types.ts#L33) | `version` / `session_ingress_token` / `api_base_url` / `use_code_sessions` |
| 30 | `createCapacityWake` | [`src/bridge/capacityWake.ts:28`](../../../claude-code-main/src/bridge/capacityWake.ts#L28) | 两个 AbortSignal 合一：outer abort + 容量释放 |
| 31 | `FlushGate` | [`src/bridge/flushGate.ts:16`](../../../claude-code-main/src/bridge/flushGate.ts#L16) | 初次历史 flush 期间把新消息排队，避免与历史交错 |
| 32 | `getPollIntervalConfig` | [`src/bridge/pollConfig.ts:102`](../../../claude-code-main/src/bridge/pollConfig.ts#L102) | GrowthBook `tengu_bridge_poll_interval_config`，5 分钟刷新 |
| 33 | `DEFAULT_POLL_CONFIG` | [`src/bridge/pollConfigDefaults.ts:55`](../../../claude-code-main/src/bridge/pollConfigDefaults.ts#L55) | 2s / 600000ms / heartbeat 0 / keepalive 120000ms |
| 34 | `initBridgeCore` | [`src/bridge/replBridge.ts:260`](../../../claude-code-main/src/bridge/replBridge.ts#L260) | REPL 内 bridge（v1）：注册环境、建会话、进 poll |
| 35 | `initReplBridge` | [`src/bridge/initReplBridge.ts:110`](../../../claude-code-main/src/bridge/initReplBridge.ts#L110) | `/remote-control` 与 SDK `remote_control` 控制请求的共同入口；v1/v2 分支在 :410 |
| 36 | `initEnvLessBridgeCore` | [`src/bridge/remoteBridgeCore.ts:140`](../../../claude-code-main/src/bridge/remoteBridgeCore.ts#L140) | v2（env-less）：建 code session + 取 worker JWT + 连 SSE |
| 37 | `createV2ReplTransport` | [`src/bridge/replBridgeTransport.ts:119`](../../../claude-code-main/src/bridge/replBridgeTransport.ts#L119) | v2 传输：`SSETransport` 读 + `CCRClient` 写 |
| 38 | `handleIngressMessage` | [`src/bridge/bridgeMessaging.ts:132`](../../../claude-code-main/src/bridge/bridgeMessaging.ts#L132) | 入站 WS 消息唯一路由：控制类 → 回调，`user` → onInboundMessage，其余丢弃 |
| 39 | `handleServerControlRequest` | [`src/bridge/bridgeMessaging.ts:243`](../../../claude-code-main/src/bridge/bridgeMessaging.ts#L243) | 服务端 `control_request` 五类回复；`outboundOnly` 时除 initialize 全回 error |
| 40 | `BoundedUUIDSet` | [`src/bridge/bridgeMessaging.ts:429`](../../../claude-code-main/src/bridge/bridgeMessaging.ts#L429) | 环形缓冲去重（回显 / 重投递），容量恒定 |
| 41 | `isEligibleBridgeMessage` | [`src/bridge/bridgeMessaging.ts:77`](../../../claude-code-main/src/bridge/bridgeMessaging.ts#L77) | 只有 user / assistant / system.local_command 三类上行 |
| 42 | `getBridgeAccessToken` | [`src/bridge/bridgeConfig.ts:38`](../../../claude-code-main/src/bridge/bridgeConfig.ts#L38) | ant override 优先，否则 keychain OAuth accessToken |
| 43 | `getTrustedDeviceToken` | [`src/bridge/trustedDevice.ts:54`](../../../claude-code-main/src/bridge/trustedDevice.ts#L54) | 受 `tengu_sessions_elevated_auth_enforcement` 门控，供 `X-Trusted-Device-Token` |
| 44 | `createTokenRefreshScheduler` | [`src/bridge/jwtUtils.ts:72`](../../../claude-code-main/src/bridge/jwtUtils.ts#L72) | 提前 5 分钟刷新；失败 3 次放弃；v1 换 token / v2 触发重派 |
| 45 | `decodeJwtExpiry` | [`src/bridge/jwtUtils.ts:38`](../../../claude-code-main/src/bridge/jwtUtils.ts#L38) | 只解 `exp`，不验签；`sk-ant-si-` 前缀先剥离 |
| 46 | `runHeadless` | [`src/cli/print.ts:455`](../../../claude-code-main/src/cli/print.ts#L455) | 无头主函数：装配 IO、加载初始消息、跑流、按格式落 sink |
| 47 | `runHeadlessStreaming` | [`src/cli/print.ts:976`](../../../claude-code-main/src/cli/print.ts#L976) | 返回 `Stream<StdoutMessage>`；权限模式变更等事件在此 enqueue |
| 48 | `getStructuredIO` | [`src/cli/print.ts:5199`](../../../claude-code-main/src/cli/print.ts#L5199) | 有 `--sdk-url` 用 `RemoteIO`，否则 `StructuredIO` |
| 49 | `getCanUseToolFn` | [`src/cli/print.ts:4267`](../../../claude-code-main/src/cli/print.ts#L4267) | 三分支：`stdio` / 无 prompt tool（原样返回）/ MCP 工具（懒解析） |
| 50 | `createCanUseToolWithPermissionPrompt` | [`src/cli/print.ts:4149`](../../../claude-code-main/src/cli/print.ts#L4149) | 把 MCP 权限工具包成 `CanUseToolFn`，并与 abort 信号竞速 |
| 51 | `handleMcpSetServers` | [`src/cli/print.ts:5353`](../../../claude-code-main/src/cli/print.ts#L5353) | `mcp_set_servers` 控制请求的实现：企业策略过滤 + sdk/process 分流 |
| 52 | `StructuredIO` | [`src/cli/structuredIO.ts:135`](../../../claude-code-main/src/cli/structuredIO.ts#L135) | stdin NDJSON 解析 + `outbound` 单 FIFO + 待决请求表 |
| 53 | `createCanUseTool` | [`src/cli/structuredIO.ts:533`](../../../claude-code-main/src/cli/structuredIO.ts#L533) | SDK 权限：hooks 与 `can_use_tool` 请求**并发竞速**，先到者胜 |
| 54 | `injectControlResponse` | [`src/cli/structuredIO.ts:283`](../../../claude-code-main/src/cli/structuredIO.ts#L283) | 把外部（桥接/CCR）拿到的权限决定注入回待决表 |
| 55 | `write` | [`src/cli/structuredIO.ts:465`](../../../claude-code-main/src/cli/structuredIO.ts#L465) | 全部 stdout 输出的唯一出口：`ndjsonSafeStringify + '\n'` |
| 56 | `ndjsonSafeStringify` | [`src/cli/ndjsonSafeStringify.ts:30`](../../../claude-code-main/src/cli/ndjsonSafeStringify.ts#L30) | 转义 `U+2028`/`U+2029`，防止接收方按行终止符切坏 JSON |
| 57 | `RemoteIO` | [`src/cli/remoteIO.ts:35`](../../../claude-code-main/src/cli/remoteIO.ts#L35) | `--sdk-url` 版本的 StructuredIO：传输换成 WS/SSE，含 keep_alive |
| 58 | `installStreamJsonStdoutGuard` | [`src/utils/streamJsonStdoutGuard.ts:49`](../../../claude-code-main/src/utils/streamJsonStdoutGuard.ts#L49) | 把非 JSON 的 stdout 改道 stderr，保住 NDJSON 流 |
| 59 | `SDKControlPermissionRequestSchema` | [`src/entrypoints/sdk/controlSchemas.ts:106`](../../../claude-code-main/src/entrypoints/sdk/controlSchemas.ts#L106) | `can_use_tool` 的完整字段集（tool_name / input / suggestions / tool_use_id …） |
| 60 | `SDKControlRequestSchema` | [`src/entrypoints/sdk/controlSchemas.ts:578`](../../../claude-code-main/src/entrypoints/sdk/controlSchemas.ts#L578) | 控制请求外壳：`type` / `request_id` / `request`，**无版本字段** |
| 61 | `SDKControlResponseSchema` | [`src/entrypoints/sdk/controlSchemas.ts:605`](../../../claude-code-main/src/entrypoints/sdk/controlSchemas.ts#L605) | `success` / `error` 二选一；error 可携带 `pending_permission_requests` |
| 62 | `StdoutMessageSchema` | [`src/entrypoints/sdk/controlSchemas.ts:642`](../../../claude-code-main/src/entrypoints/sdk/controlSchemas.ts#L642) | 出站行的判别联合 = SDKMessage ∪ control ∪ keep_alive |
| 63 | `SDKMessageSchema` | [`src/entrypoints/sdk/coreSchemas.ts:1854`](../../../claude-code-main/src/entrypoints/sdk/coreSchemas.ts#L1854) | 二十余种事件类型的总联合（assistant/user/result/system/stream_event/task…） |
| 64 | `ask` | [`src/QueryEngine.ts:1186`](../../../claude-code-main/src/QueryEngine.ts#L1186) | print 唯一使用的循环入口；内部 `engine.submitMessage` |
| 65 | `submitMessage` | [`src/QueryEngine.ts:209`](../../../claude-code-main/src/QueryEngine.ts#L209) | `H-LOOP-TO-FRONTEND` 的接口行：`AsyncGenerator<SDKMessage>` |
| 66 | `query` | [`src/query.ts:219`](../../../claude-code-main/src/query.ts#L219) | REPL 使用的主循环；与 print 的 `ask` 共享 `queryLoop` |
| 67 | `query` | [`src/entrypoints/agentSdkTypes.ts:112`](../../../claude-code-main/src/entrypoints/agentSdkTypes.ts#L112) | SDK 的 `query()` 在本树是 `throw new Error(...)` 桩（见 Q2） |
| 68 | `connectRemoteControl` | [`src/entrypoints/agentSdkTypes.ts:439`](../../../claude-code-main/src/entrypoints/agentSdkTypes.ts#L439) | daemon 侧桥接原语；同样只是桩 |
| 69 | `RemoteSessionManager` | [`src/remote/RemoteSessionManager.ts:95`](../../../claude-code-main/src/remote/RemoteSessionManager.ts#L95) | 远程会话客户端：WS 读 + HTTP 写 + 权限待决表 |
| 70 | `respondToPermissionRequest` | [`src/remote/RemoteSessionManager.ts:247`](../../../claude-code-main/src/remote/RemoteSessionManager.ts#L247) | 把本地决定包成 `control_response` 从 WS 发回 |
| 71 | `SessionsWebSocket` | [`src/remote/SessionsWebSocket.ts:82`](../../../claude-code-main/src/remote/SessionsWebSocket.ts#L82) | `wss://.../v1/sessions/{id}/subscribe?organization_uuid=`；4003 永久、4001 限次重试 |
| 72 | `convertSDKMessage` | [`src/remote/sdkMessageAdapter.ts:168`](../../../claude-code-main/src/remote/sdkMessageAdapter.ts#L168) | SDKMessage → REPL 消息；`viewerOnly` 时开 `convertToolResults` |
| 73 | `createSyntheticAssistantMessage` | [`src/remote/remotePermissionBridge.ts:12`](../../../claude-code-main/src/remote/remotePermissionBridge.ts#L12) | 远端权限请求没有真实 assistant 消息，造一个给 `ToolUseConfirm` |
| 74 | `sendEventToRemoteSession` | [`src/utils/teleport/api.ts:361`](../../../claude-code-main/src/utils/teleport/api.ts#L361) | 用户消息的唯一写路径：`POST /v1/sessions/{id}/events` |
| 75 | `useRemoteSession` | [`src/hooks/useRemoteSession.ts:76`](../../../claude-code-main/src/hooks/useRemoteSession.ts#L76) | REPL 侧 remote 接线；回显去重、60s 无响应重连 |
| 76 | `DirectConnectSessionManager` | [`src/server/directConnectManager.ts:40`](../../../claude-code-main/src/server/directConnectManager.ts#L40) | `cc://` 直连：WS NDJSON 解析 + `can_use_tool` 本地回调 |
| 77 | `createDirectConnectSession` | [`src/server/createDirectConnectSession.ts:26`](../../../claude-code-main/src/server/createDirectConnectSession.ts#L26) | `POST {serverUrl}/sessions`，zod 校验返回 |
| 78 | `teleportResumeCodeSession` | [`src/utils/teleport.tsx:430`](../../../claude-code-main/src/utils/teleport.tsx#L430) | 恢复远端会话：策略 → repo 校验 → checkout → 重放事件 |
| 79 | `pollRemoteSessionEvents` | [`src/utils/teleport.tsx:633`](../../../claude-code-main/src/utils/teleport.tsx#L633) | 按 `after_id` 增量拉事件，`MAX_EVENT_PAGES=50` |
| 80 | `createAndUploadGitBundle` | [`src/utils/teleport/gitBundle.ts:152`](../../../claude-code-main/src/utils/teleport/gitBundle.ts#L152) | `git bundle --all` + 上传 `/v1/files`，100MB 上限 |
| 81 | `teleportToRemote` | [`src/utils/teleport.tsx:730`](../../../claude-code-main/src/utils/teleport.tsx#L730) | 本机 → 远端：git source 优先，bundle 兜底 |
| 82 | `useIDEIntegration` | [`src/hooks/useIDEIntegration.tsx:15`](../../../claude-code-main/src/hooks/useIDEIntegration.tsx#L15) | IDE 接入的实现点：往 `dynamicMcpConfig` 塞 `ide` 项 |
| 83 | `initializeIdeIntegration` | [`src/utils/ide.ts:1288`](../../../claude-code-main/src/utils/ide.ts#L1288) | 探测/安装/连接编排；lockfile 目录 `~/.claude/ide/*.lock` |
| 84 | `maybeNotifyIDEConnected` | [`src/utils/ide.ts:829`](../../../claude-code-main/src/utils/ide.ts#L829) | 连接成功后发 `ide_connected` 通知（带 pid） |
| 85 | `handleInteractivePermission` | [`src/hooks/toolPermission/handlers/interactiveHandler.ts:57`](../../../claude-code-main/src/hooks/toolPermission/handlers/interactiveHandler.ts#L57) | 终端权限：四路竞速（本地 / hook / classifier / bridge），`claim()` 原子定胜 |
| 86 | `hasPermissionsToUseTool` | [`src/utils/permissions/permissions.ts:473`](../../../claude-code-main/src/utils/permissions/permissions.ts#L473) | 四个前端共享的权限判定入口 |
| 87 | `permissionPromptToolResultToPermissionDecision` | [`src/utils/permissions/PermissionPromptToolResultSchema.ts:84`](../../../claude-code-main/src/utils/permissions/PermissionPromptToolResultSchema.ts#L84) | 把「权限工具的输出」规约成 `PermissionDecision` |
| 88 | `useSSHSession` | [`src/hooks/useSSHSession.ts:48`](../../../claude-code-main/src/hooks/useSSHSession.ts#L48) | ssh 前端的 REPL 接线（实现侧缺失，见 Q1） |

## 5. 数据结构与消息形态

### 5.1 一张表看懂「四前端边界」

| 维度 | 终端交互（REPL） | IDE 扩展 | 无头 SDK / print | 远程会话（remote） |
| --- | --- | --- | --- | --- |
| **进程形态** | 1 个进程，UI 与循环同体 | 无独立进程；CLI 进程 + IDE 自己的进程，二者用 MCP 连 | 1 个短命进程（`-p` 跑完退出）；桥接下是**长驻子进程** | 1 个进程，只当客户端；循环在 CCR 容器 |
| **输入源** | Ink 键盘事件 → `handlePromptSubmit` | MCP tools/call 与 notifications（IDE → CLI） | `--print` 字符串 / stdin 文本 / `--input-format stream-json` 的 stdin NDJSON | WS 广播（读）+ `POST /v1/sessions/{id}/events`（写） |
| **输出 sink** | Ink 渲染树（终端） | 终端 Ink + MCP 工具调用（`openDiff` 等）落到 IDE | stdout：`text` / `json` / `stream-json`（NDJSON）；或 WS/SSE | Ink 渲染树；消息经 `convertSDKMessage` 转形 |
| **权限交互** | `useCanUseTool` → 本地对话框（`toolUseConfirmQueue`） | 无独立权限层，复用宿主进程那一条 | `can_use_tool` 的 `control_request` → `control_response`；**无 prompt tool 时 `ask` = 拒绝** | 服务端下发 `control_request` → `respondToPermissionRequest` 回 WS |
| **状态承载** | `AppState`（React store）+ transcript JSONL | `dynamicMcpConfig.ide`（AppState 内） | `AppState` + `StructuredIO.pendingRequests` + 会话 JSONL / CCR 内部事件 | `AppState`（不含 transcript 权威副本）+ WS 游标 |
| **启动入口** | [`cli.tsx:33`](../../../claude-code-main/src/entrypoints/cli.tsx#L33) → `main.tsx` action → `launchRepl` | `--ide`（[`main.tsx:3076`](../../../claude-code-main/src/main.tsx#L3076)）→ `useIDEIntegration`；或扩展自己 spawn CLI | [`main.tsx:2829`](../../../claude-code-main/src/main.tsx#L2829) → [`print.ts:455`](../../../claude-code-main/src/cli/print.ts#L455)；桥接下由 [`sessionRunner.ts:288`](../../../claude-code-main/src/bridge/sessionRunner.ts#L288) spawn | [`main.tsx:3403`](../../../claude-code-main/src/main.tsx#L3403)（`remote`/`teleport`）→ `createRemoteSessionConfig` |

### 5.2 桥接与远程会话：是不是同一套东西？

**结论：不是同一套代码，但是同一套协议 + 同一套传输层。**依据是三条 grep 事实，不是推测：

1. **零互相 import**。`src/remote/*.ts` 里没有一处 `from '…/bridge/…'`；`src/bridge/*.ts` 里没有一处 `from '…/remote/…'` 或 `from '…/server/…'`。更要紧的是**连传输层都不共用**：`src/cli/transports/` 全树只有 `src/bridge/replBridge.ts`、`src/bridge/replBridgeTransport.ts` 两个 bridge 侧消费者（外加 `src/utils/userAgent.ts`），`src/remote/*.ts` 一处都不引——`SessionsWebSocket` 自己声明 `WebSocketLike` 结构类型（[`src/remote/SessionsWebSocket.ts:68`](../../../claude-code-main/src/remote/SessionsWebSocket.ts#L68)），Bun 下用 `globalThis.WebSocket`（:123），Node 下 `await import('ws')`。两边共享的**只有协议类型**：`src/remote/*` 与 `src/bridge/*` 都 `import type` 自 `src/entrypoints/sdk/controlTypes.js` 与 `coreTypes.js`。
2. **角色相反**。bridge 是「本机当 worker，把 work 拉下来，spawn 一个**自己**跑循环」：`bridgeApi.pollForWork`（[`bridgeApi.ts:199`](../../../claude-code-main/src/bridge/bridgeApi.ts#L199)）→ `sessionRunner` spawn `--print --sdk-url`（[`sessionRunner.ts:288`](../../../claude-code-main/src/bridge/sessionRunner.ts#L288)）。remote 是「本机当 viewer，循环在别处，我只收发消息」：`sendEventToRemoteSession`（[`teleport/api.ts:361`](../../../claude-code-main/src/utils/teleport/api.ts#L361)）+ `convertSDKMessage`（[`sdkMessageAdapter.ts:168`](../../../claude-code-main/src/remote/sdkMessageAdapter.ts#L168)），本机不 spawn 任何 CLI（[`remotePermissionBridge.ts:8-11`](../../../claude-code-main/src/remote/remotePermissionBridge.ts#L8-L11) 直言 tool use 在 CCR 容器里跑）。
3. **数据面方向不同**。bridge 的「读」是 session-ingress 的 WS/SSE（在子进程里，`RemoteIO` → `getTransportForUrl` → `SSETransport`/`HybridTransport`），「写」也是子进程（`RemoteIO.write` → transport，[`remoteIO.ts:231`](../../../claude-code-main/src/cli/remoteIO.ts#L231)）；remote 的「读」是 `SessionsWebSocket` 的 `/v1/sessions/{id}/subscribe`，「写」是独立的 HTTP `POST /v1/sessions/{id}/events`（`sendEventToRemoteSession`）。两者最终都落到 `/v1/sessions/{id}/events` 这个资源上，所以**在服务端看是同一族**，在**客户端是两套互不 import 的实现**。

一句话记法：**bridge 是「我被远程控制」，remote 是「我在看别人跑」；前者 spawn，后者订阅。**

### 5.3 桥接消息协议（`bridgeMessaging.ts` + sdk 两层）

**类型枚举**——没有单一 enum，是三层判别联合：

- 出站一行 = `StdoutMessageSchema`（[`controlSchemas.ts:642`](../../../claude-code-main/src/entrypoints/sdk/controlSchemas.ts#L642)）= `SDKMessageSchema` ∪ `SDKStreamlinedTextMessage` ∪ `SDKStreamlinedToolUseSummary` ∪ `SDKPostTurnSummary` ∪ `control_response` ∪ `control_request` ∪ `control_cancel_request` ∪ `keep_alive`。
- `SDKMessageSchema`（[`coreSchemas.ts:1854`](../../../claude-code-main/src/entrypoints/sdk/coreSchemas.ts#L1854)，机器数为 **24 个成员**）按 `type` 判别：`assistant` / `user` / `user(isReplay:true)` / `result` / `system`（`system` 再按 `subtype`：`init` / `status` / `compact_boundary` / `hook_started|progress|response` / `task_started|progress|notification` / `session_state_changed` / `api_retry` / `auth_status` / `files_persisted` …）/ `stream_event` / `tool_progress` / `rate_limit_event`。
- `control_request.request.subtype`（[`controlSchemas.ts:578`](../../../claude-code-main/src/entrypoints/sdk/controlSchemas.ts#L578) 的 `SDKControlRequestInnerSchema` 联合，机器数为 **21 个成员**）共 21 种：`initialize`、`interrupt`、`can_use_tool`、`set_permission_mode`、`set_model`、`set_max_thinking_tokens`、`mcp_status`、`get_context_usage`、`hook_callback`、`mcp_message`、`rewind_files`、`cancel_async_message`、`seed_read_state`、`mcp_set_servers`、`reload_plugins`、`mcp_reconnect`、`mcp_toggle`、`stop_task`、`apply_flag_settings`、`get_settings`、`elicitation`。
- 控制类不走 `SDKMessageSchema`，`handleIngressMessage` 靠三个独立类型谓词分流：`isSDKControlResponse`（[`bridgeMessaging.ts:46`](../../../claude-code-main/src/bridge/bridgeMessaging.ts#L46)）→ 权限回执，`isSDKControlRequest`（:59）→ 服务端指令，`isSDKMessage`（:36）→ 只认 `type === 'user'` 的入站提示。

**序列化格式**：一行一个 JSON，`ndjsonSafeStringify`（[`ndjsonSafeStringify.ts:30`](../../../claude-code-main/src/cli/ndjsonSafeStringify.ts#L30)）转义行分隔符后 `+ '\n'`。入站侧 `jsonParse` 单行（[`bridgeMessaging.ts:142`](../../../claude-code-main/src/bridge/bridgeMessaging.ts#L142)），失败只 `logForDebugging` 不抛（同文件 :213-218）。**没有任何二进制 / protobuf / 分帧**——桥接父进程读子进程 stdout 也是按行切（[`sessionRunner.ts:370`](../../../claude-code-main/src/bridge/sessionRunner.ts#L370) 的 `createInterface`）。

**版本协商**：**消息层没有**。可查的只有三类「软版本」：

| 机制 | 锚点 | 粒度 | 失效行为 |
| --- | --- | --- | --- |
| 应用版本下限（v1） | `checkBridgeMinVersion` @ [`src/bridge/bridgeEnabled.ts:160`](../../../claude-code-main/src/bridge/bridgeEnabled.ts#L160) | 整个 CLI 二进制 | 低于 `tengu_bridge_min_version` 直接 `exitWithError` |
| 应用版本下限（v2） | `min_version` @ [`src/bridge/envLessBridgeConfig.ts:144`](../../../claude-code-main/src/bridge/envLessBridgeConfig.ts#L144) | v2 独立 | 同上，两套下限互不影响 |
| work secret 版本 | `decodeWorkSecret` @ [`src/bridge/workSecret.ts:6`](../../../claude-code-main/src/bridge/workSecret.ts#L6) | 单条 secret | `version !== 1` 抛 `Unsupported work secret version` |
| 会话 ID 标签 | `toCompatSessionId` @ [`src/bridge/sessionIdCompat.ts:38`](../../../claude-code-main/src/bridge/sessionIdCompat.ts#L38) | 单次调用 | GrowthBook gate 关时不做 `cse_ → session_` 转换 |

另外有一个**向后兼容 shim** 而不是版本协商：`normalizeControlMessageKeys`（[`src/utils/controlMessageCompat.ts:13`](../../../claude-code-main/src/utils/controlMessageCompat.ts#L13)）把老 iOS 客户端发错的 camelCase `requestId` 就地改成 `request_id`（注释说明否则 `isSDKControlRequest` 会静默丢消息）；`handleIngressMessage` 也接受任意 `type` 字符串并在不认识时丢弃而非报错（[`bridgeMessaging.ts:198-215`](../../../claude-code-main/src/bridge/bridgeMessaging.ts#L198-L215)）。

**去重形态**：`BoundedUUIDSet`（[`bridgeMessaging.ts:429`](../../../claude-code-main/src/bridge/bridgeMessaging.ts#L429)）——环形缓冲 + Set，容量固定；两份实例分别处理「自己发的回显」（`recentPostedUUIDs`）与「重投递的入站」（`recentInboundUUIDs`）。初连时的历史冲刷另有 `FlushGate`（[`flushGate.ts:16`](../../../claude-code-main/src/bridge/flushGate.ts#L16)）保证新消息不和历史交错。

### 5.4 NDJSON 事件结构（无头前端）

一条 `stream_event`（`--include-partial-messages` 打开时）：

```
{"type":"stream_event","event":{...原始 RawMessageStreamEvent...},"parent_tool_use_id":null,"uuid":"…","session_id":"…"}
```

一条 `result`（每次 turn 结束必发，也是退出码来源）：

```
{"type":"result","subtype":"success","duration_ms":…,"duration_api_ms":…,"is_error":false,
 "num_turns":…,"result":"…","stop_reason":null,"total_cost_usd":…,"usage":{…},"modelUsage":{},
 "permission_denials":[],"session_id":"…","uuid":"…"}
```

一条权限往返（`--sdk-url` 或 `--permission-prompt-tool` 时）：

```
→ {"type":"control_request","request_id":"…","request":{"subtype":"can_use_tool","tool_name":"Bash",
   "input":{…},"permission_suggestions":[…],"blocked_path":"…","tool_use_id":"…","agent_id":"…"}}
← {"type":"control_response","response":{"subtype":"success","request_id":"…","response":{"behavior":"allow"}}}
```

注意 `control_response` **不是** `SDKMessage`，所以 `handleIngressMessage` 必须在 `isSDKMessage` 之前判它（[`bridgeMessaging.ts:146-152`](../../../claude-code-main/src/bridge/bridgeMessaging.ts#L146-L152)）。`StructuredIO` 侧的对应结构是 `pendingRequests: Map<request_id, {request, resolve, reject, schema}>`（[`structuredIO.ts:137`](../../../claude-code-main/src/cli/structuredIO.ts#L137)），并在 `inputClosed` / abort 时全部 reject（[`structuredIO.ts:254-259`](../../../claude-code-main/src/cli/structuredIO.ts#L254-L259)）。

### 5.5 鉴权与「不变量」

**token 从哪来、多久过期、怎么刷新**

| 令牌 | 来源 | 用途 | 过期/刷新 |
| --- | --- | --- | --- |
| OAuth access token | keychain（`getBridgeAccessToken`，[`bridgeConfig.ts:38`](../../../claude-code-main/src/bridge/bridgeConfig.ts#L38)） | environments API 的 `Authorization: Bearer` | 401 时 `withOAuthRetry` 刷新并重试一次（[`bridgeApi.ts:106`](../../../claude-code-main/src/bridge/bridgeApi.ts#L106)）；桥接每轮 poll 前可给 `getAccessToken` 闭包重新读（[`bridgeMain.ts:2745`](../../../claude-code-main/src/bridge/bridgeMain.ts#L2745) 的 `clearOAuthTokenCache()` + `checkAndRefreshOAuthTokenIfNeeded()`） |
| session ingress JWT | work secret 的 `WorkSecret`（[`src/bridge/types.ts:33`](../../../claude-code-main/src/bridge/types.ts#L33)）里 base64url 编码的 `session_ingress_token` 字段 | 子进程推理/事件；heartbeat 的 auth | `createTokenRefreshScheduler`（[`jwtUtils.ts:72`](../../../claude-code-main/src/bridge/jwtUtils.ts#L72)）提前 5 分钟（`TOKEN_REFRESH_BUFFER_MS`，:52）；v1 → `handle.updateAccessToken`，v2 → `reconnectSession` 让服务端重派；失败 3 次（`MAX_REFRESH_FAILURES`，:58）放弃，重试间隔 60s |
| trusted device token | secureStorage 或 `CLAUDE_TRUSTED_DEVICE_TOKEN` | `X-Trusted-Device-Token` 头（[`bridgeApi.ts:86`](../../../claude-code-main/src/bridge/bridgeApi.ts#L86)、[`codeSessionApi.ts:103`](../../../claude-code-main/src/bridge/codeSessionApi.ts#L103)） | 注释口径：持久、90 天滚动过期、`/login` 时 enroll（[`trustedDevice.ts:98`](../../../claude-code-main/src/bridge/trustedDevice.ts#L98)）；GrowthBook 门关时返回 `undefined` |

**两个必须记住的不变量**（跨流程时会被踩）：
1. **`session_*` 与 `cse_*` 是同一 UUID 的两套标签**，写错标签得到的是「Session not found」而不是权限错误（[`sessionIdCompat.ts:38`](../../../claude-code-main/src/bridge/sessionIdCompat.ts#L38) 与 `:54` 两个方向的转换函数注释各给了一个真实调用点）。
2. **`control_request` 必须回**。服务端等不到回复会在约 10–14 秒杀掉 WS（[`bridgeMessaging.ts:151`](../../../claude-code-main/src/bridge/bridgeMessaging.ts#L151)；`handleServerControlRequest` 的 `default` 分支也专门回 error）。

## 6. 与其他流程的衔接

**H-BOOT-TO-FRONTEND（← FLOW-01）**
启动流程把两样东西交给本流程：无头分支的「已装配依赖」（`headlessStore`、`tools`、`commandsHeadless`、`sdkMcpConfigs`、`agentDefinitions.activeAgents`、`sessionStartHooksPromise`）经 `void runHeadless(...)`（[`src/main.tsx:2829`](../../../claude-code-main/src/main.tsx#L2829)）递进 `runHeadless`（[`src/cli/print.ts:455`](../../../claude-code-main/src/cli/print.ts#L455)）；桥接分支则**完全不经过 main.tsx**，由 [`cli.tsx:112`](../../../claude-code-main/src/entrypoints/cli.tsx#L112) 的 `BRIDGE_MODE` 快速路径直接进 `bridgeMain`。因此 FLOW-01 与 FLOW-11 的接口其实是「一条函数调用 + 一条旁路」。

**H-LOOP-TO-FRONTEND（← FLOW-03）**
主循环对本流程暴露的唯一稳定接口是 `QueryEngine.submitMessage`（[`src/QueryEngine.ts:209`](../../../claude-code-main/src/QueryEngine.ts#L209)，`AsyncGenerator<SDKMessage>`），print 侧经 `ask`（[`src/QueryEngine.ts:1186`](../../../claude-code-main/src/QueryEngine.ts#L1186)，调用点 [`src/cli/print.ts:2147`](../../../claude-code-main/src/cli/print.ts#L2147)）进入；REPL 侧不经 `QueryEngine`，直接用 `query`（[`src/query.ts:219`](../../../claude-code-main/src/query.ts#L219)，调用点 [`src/screens/REPL.tsx:2793`](../../../claude-code-main/src/screens/REPL.tsx#L2793)）。两者共享 `queryLoop`，所以「同一套内核」在代码上的准确落点是 `queryLoop` 与 `hasPermissionsToUseTool`，而不是某一个入口函数。

**到 FLOW-04（权限）**
本流程只描述「权限请求怎么跨边界」，判定算法在 FLOW-04。四个前端的边界分别是：终端 → `handleInteractivePermission` 的队列项回调；IDE → 复用宿主进程那一条；无头 → `StructuredIO.createCanUseTool` 的 `control_request`；remote → WS 上的 `control_request`。共性锚点 `hasPermissionsToUseTool`（[`src/utils/permissions/permissions.ts:473`](../../../claude-code-main/src/utils/permissions/permissions.ts#L473)）。

**到 FLOW-09（终端 UI）**
桥接自己有一套**非 Ink** 的状态行：`createBridgeLogger`（[`src/bridge/bridgeUI.ts:42`](../../../claude-code-main/src/bridge/bridgeUI.ts#L42)）用 `chalk` + `stringWidth` 直接 `process.stdout.write` 写 ANSI（含 QR、OSC-8 链接、shimmer），不使用 Ink。所以 `claude remote-control` 的界面与 REPL 的渲染管线是两套东西。

**到 FLOW-12（API/遥测）**
桥接与无头都直接打 `logEvent`（`tengu_bridge_*`、`tengu_teleport_*`），且桥接因绕过 `init.ts` 要自己 `initSinks()`；`bridgeMain.ts` 里有多处「`logEventAsync` 只入队，`process.exit()` 会丢事件」的显式 flush（例如多会话门被拒时 `Promise.race([shutdown1PEventLogging(), shutdownDatadog()])` 竞速 500ms 兜底，[`src/bridge/bridgeMain.ts:2062`](../../../claude-code-main/src/bridge/bridgeMain.ts#L2062)）。

**到缺失模块（见 `_missing-modules.md` 与本文 open_questions）**
本文范围内被引用但不存在的模块，按「类型缺失 → inferred / 值缺失 → 不推测」处理：`src/ssh/`（整目录）、`entrypoints/sdk/{controlTypes,runtimeTypes,toolTypes,coreTypes.generated,sdkUtilityTypes,settingsTypes.generated}.ts`、`cli/transports/Transport.ts`（4 个文件 `import type`）、`server/{server,sessionManager,backends/dangerousBackend,serverBanner,serverLog,lockfile,parseConnectUrl,connectHeadless}.ts`、`daemon/`（整目录）、`assistant/daemonBridge.ts`。

## 7. open_questions

1. **ssh 实现整体缺失（Q1）**：`src/ssh/` 不存在；值引用 `createSSHSession` / `createLocalSSHSession` / `SSHSessionError`（[`src/main.tsx:3203`](../../../claude-code-main/src/main.tsx#L3203)）与类型引用 `SSHSession` / `SSHSessionManager`（[`src/screens/REPL.tsx:65`](../../../claude-code-main/src/screens/REPL.tsx#L65)、[`src/hooks/useSSHSession.ts:23-24`](../../../claude-code-main/src/hooks/useSSHSession.ts#L23-L24)）都在。所以「probe / deploy / `-R` 转发 unix socket」只能当作者注释，不能当实现描述；`useSSHSession` 的调用链只能标 inferred。
2. **SDK 类型载体缺失（Q2）**：`agentSdkTypes.ts` 的 5 个 re-export 目标中 4 个不存在，函数体全是 `throw new Error('not implemented')`。SDK 对外暴露的完整类型集合与 `query()` 语义不可判定；只能确认它对 `src/cli/print.ts` 的 `PermissionMode` 类型有反向依赖（[`print.ts:131`](../../../claude-code-main/src/cli/print.ts#L131) 从 npm 包 import）。
3. **direct-connect 服务端缺失（Q3）**：`src/server/` 只剩客户端 3 文件；`server.ts` / `sessionManager.ts` / `parseConnectUrl.ts` / `connectHeadless.ts` 等 8 个动态 import 目标全部不存在，且因是动态 import 未被静态扫描收录。`POST /sessions` 之后的服务器行为不可验证。
4. **`runBridgeHeadless` 无调用者（Q4）**：`src/daemon/` 整目录缺失，全树 grep 无调用点。`BridgeHeadlessPermanentError` 到退出码的映射只能按注释理解。
5. **桥接父进程不代答权限是否有意（Q5）**：[`bridgeMain.ts:2586`](../../../claude-code-main/src/bridge/bridgeMain.ts#L2586) 只记日志，`sendPermissionResponseEvent` 无调用者。真实往返依赖子进程 `RemoteIO`。是否存在已删除的父进程代答路径不可判定。
6. **协议无版本协商（Q6）**：`SDKControlRequestSchema`（[`controlSchemas.ts:578`](../../../claude-code-main/src/entrypoints/sdk/controlSchemas.ts#L578)）与 `StdoutMessageSchema`（:642）都无版本字段；只有应用级 `min_version` 与 work secret 的 `version===1`。服务端是否另做消息级协商不可判定。
7. **remote 与 bridge 的谱系（Q7）**：零互相 import，共享 transport 与协议类型。是同一协议族的两个角色，还是新旧两代实现，缺 git 史不可判定。本文按「代码事实」描述为两套实现，不做演化判断。
8. **`capacityWake` 的唤醒丢失边界（Q8）**：`wake()` 立即换新 controller（[`capacityWake.ts:33-36`](../../../claude-code-main/src/bridge/capacityWake.ts#L33-L36)），若 `wake()` 与 `signal()` 之间存在其它 await，是否漏一次唤醒，只能靠 [`bridgeMain.ts:673`](../../../claude-code-main/src/bridge/bridgeMain.ts#L673) 的「先取信号再 heartbeat」顺序保证，无法运行时证伪。
9. **`--ide` 与「IDE 前端」的边界（Q9）**：`--ide` 只是布尔（[`main.tsx:3076`](../../../claude-code-main/src/main.tsx#L3076)），实际连接由 [`useIDEIntegration.tsx:33`](../../../claude-code-main/src/hooks/useIDEIntegration.tsx#L33) 的六条件或运算决定；是否存在不经 main.tsx 的 IDE 专用入口未知。
10. **`feature()` 编译期全貌**：本流程涉及的 gate 至少有 `BRIDGE_MODE`、`SSH_REMOTE`、`DIRECT_CONNECT`、`KAIROS`、`KAIROS_CHANNELS`、`CCR_MIRROR`、`CCR_AUTO_CONNECT`、`DAEMON`、`BG_SESSIONS`、`TRANSCRIPT_CLASSIFIER`、`STREAMLINED_OUTPUT`、`UDS_INBOX`、`CHICAGO_MCP`、`FILE_PERSISTENCE`、`HISTORY_SNIP`、`COMMIT_ATTRIBUTION`、`EXTRACT_MEMORIES`、`BASH_CLASSIFIER`、`POWERSHELL_AUTO_MODE`。任一发布构建打开了哪些，本文无法判定，因此「某前端是否存在于用户手里那份二进制」一律不可断言。
11. **desktop / mobile 的实际协议（Q10）**：`commands/desktop/desktop.tsx` 只渲染 `DesktopHandoff`，`commands/mobile/mobile.tsx` 只渲染商店二维码；它们与 bridge 的 `connect_url`（[`bridgeStatusUtil.ts:39`](../../../claude-code-main/src/bridge/bridgeStatusUtil.ts#L39)，`/code?bridge={environmentId}`）是否共用同一跳转契约不可确认。
12. **刷新与续期的真实时长**：5 分钟刷新缓冲、30 分钟兜底、3 次失败、60 秒重试、90 天 trusted device、4 小时 bridge pointer TTL（[`bridgePointer.ts:40`](../../../claude-code-main/src/bridge/bridgePointer.ts#L40)）、`DEFAULT_SESSION_TIMEOUT_MS = 24h`（[`src/bridge/types.ts:2`](../../../claude-code-main/src/bridge/types.ts#L2)）全部是常量或注释口径；服务端是否按同口径实现不可验证。
