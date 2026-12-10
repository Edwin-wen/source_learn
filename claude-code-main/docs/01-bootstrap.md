---
doc_id: FLOW-01
title: 进程启动与初始化
owner: flow-boot
status: done
confidence: high
source_root: /home/edwin/SourceCode/claude-code-main
source_rev: no-git
scope_in:
  - "src/main.tsx 顶部三个前置副作用（profileCheckpoint / startMdmRawRead / startKeychainPrefetch）"
  - "src/entrypoints/cli.tsx 快速路由与 main.js 动态导入"
  - "src/main.tsx main()（585）/ run()（884）的分工与 Commander 组装"
  - "Commander preAction 钩子：MDM+keychain 汇合 → init() → 迁移 → 远程设置"
  - "默认 action handler 内的分支判定（init-only / 无头 print / continue / resume / direct-connect / ssh / assistant / 默认 REPL）"
  - "setup()（src/setup.ts:56）与并发加载（commands / agents / MCP config / session hooks）"
  - "Ink root 创建 → showSetupScreens → launchRepl → renderAndRun → 首帧"
  - "src/utils/startupProfiler.ts 打点体系与 PHASE_DEFINITIONS"
  - "startDeferredPrefetches()（388）的延迟预取清单与门控"
  - "退出路径：gracefulShutdown / cleanupRegistry 的注册时机"
scope_out:
  - "配置项语义与优先级（FLOW-02）"
  - "REPL 内部渲染与交互（FLOW-09）"
  - "桥接协议与无头消息流细节（FLOW-11）"
entry_anchor: "profileCheckpoint @ src/utils/startupProfiler.ts:65"
exit_anchor: "launchRepl @ src/replLauncher.tsx:12"
handoff:
  - peer: FLOW-02
    direction: out
    anchor_id: "H-BOOT-TO-CONFIG"
    from: "preAction 里第二次配置读取前必须先汇合 MDM/keychain：`await Promise.all([ensureMdmSettingsLoaded(), ensureKeychainPrefetchCompleted()])` @ src/main.tsx:914"
    to:   "getGlobalConfig @ src/utils/config.ts:1044"
  - peer: FLOW-03
    direction: out
    anchor_id: "H-BOOT-TO-LOOP"
    from: "启动分支判定完成，把 root/props/renderAndRun 交给 REPL 挂载：`launchRepl` @ src/replLauncher.tsx:12"
    to:   "launchRepl @ src/replLauncher.tsx:12"
  - peer: FLOW-09
    direction: out
    anchor_id: "H-BOOT-TO-UI"
    from: "Ink 根实例由 createRoot 建立，首帧渲染函数为 wrappedRender @ src/ink/root.ts:107"
    to:   "wrappedRender @ src/ink/root.ts:107"
  - peer: FLOW-11
    direction: out
    anchor_id: "H-BOOT-TO-FRONTEND"
    from: "无头分支：`void runHeadless(...)` @ src/main.tsx:2829；桥接分支：`runBridgeLoop` @ src/bridge/bridgeMain.ts:141（由 cli.tsx 的 BRIDGE_MODE 快速路径进入）"
    to:   "runHeadless @ src/cli/print.ts:455"
unverifiable:
  - "依赖版本与运行时版本（本树无 package.json / lockfile）"
  - "演化史与提交意图（本树不是 git 仓库，git log / git blame 均不可用）"
  - "运行时真实耗时（本树不可运行，注释里的 ms 数值只能当作者实测引用，不能复现）"
  - "构建产物形态（无 dist、无打包分块、无 bunfig/tsconfig，feature() 的 DCE 结果不可见）"
  - "Bun 对「import 声明与模块体语句」的实际求值顺序（ESM 规范与注释主张存在张力，见 open_questions）"
  - "测试覆盖情况（本树无任何测试文件）"
open_questions:
  - "Q1（时序）：main.tsx:1-8 的注释声称三个副作用「must run before all other imports」，但按 ESM 规范 import 声明先于模块体语句求值；若如此，startMdmRawRead()/startKeychainPrefetch() 实际发生在全部 ~135ms import 求值之后，与注释「run in parallel with the remaining ~135ms of imports」矛盾。Bun 打包/加载是否有额外处理无法从本树确认。"
  - "Q2（耗时口径）：注释里的 ~135ms（imports）、~65ms（keychain 串行）、~28ms（setup）、~20ms（socket bind）、~65ms（子命令注册）、p99 76s（claude.ai 连接）均无实测环境可复现，只能作为作者口径引用。"
  - "Q3（IDE 桥接分支）：任务契约把「IDE 桥接」列为启动互斥分支，但本树中未找到以 IDE 为条件的独立顶层启动分支；`--ide` 只是透传给 REPL 的布尔（autoConnectIdeFlag @ src/main.tsx:3076），真正的桥接启动路径是 `claude remote-control`（BRIDGE_MODE @ src/entrypoints/cli.tsx:112）与 REPL 内的 replBridge* 状态。是否还有未在本树出现的 IDE 专用入口未知。"
  - "Q4（init 失败语义）：init 用 memoize 包裹，缓存的是 Promise 本身；首个调用 reject 后，后续调用会拿到同一个已 reject 的 Promise 而不是重试。是否有调用方依赖「失败后可重试」无法确认。"
  - "Q5（-p 早退范围）：run() 在 isPrintMode && !isCcUrl 时提前 parseAsync 并 return（不注册 ~52 个子命令）。`claude -p mcp list` 这类组合是否会因早退而拿不到子命令，需结合实际 commander 行为验证，本树不可运行。"
  - "Q6（feature 编译期全貌）：本树只能看到 feature('X') 的源码分支，无法知道某个官方构建实际打开了哪些 flag，因此「某步骤是否存在于用户手里那份二进制」不可判定。"
  - "Q7（main_after_run 重复打点）：run() 尾部（`src/main.tsx:4508`）与 main() 尾部（`src/main.tsx:855`）各打一次 main_after_run，PHASE_DEFINITIONS 的 total_time 取的是哪个 mark 取决于 perf.mark 重名时的 entries 顺序，未验证。"
  - "Q8（进程入口符号）：源码树里没有 package.json 的 bin 字段，`void main()`（src/entrypoints/cli.tsx:302）与构建入口之间是否还有一层 wrapper 未知。"
---

## 1. 一句话总览

`exec` 之后，进程先走 `src/entrypoints/cli.tsx` 的零成本快速路由（`--version` 连模块都不加载），命中不了才 `await import('../main.js')`；`src/main.tsx` 在模块求值期就把三个「必须和后续求抢时间」的副作用甩出去（启动打点、MDM 子进程、macOS keychain 双读），然后 `main()` 只做**进程级**决策（信号、argv 重写、isInteractive、clientType、settings 早读），把**参数与命令树**整包交给 `run()` 组装的 Commander；真正的初始化不在 `main()` 里，而在 Commander 的 `preAction` 钩子里串行发生——先把模块期甩出去的子进程**汇合**（`await Promise.all([ensureMdmSettingsLoaded(), ensureKeychainPrefetchCompleted()])`）再 `await init()`，接着跑迁移、拉起远程设置；进入默认 action 后，`setup()` 与 commands/agents/MCP 配置四条线并发，等信任对话框（`showSetupScreens`）过完才 `createRoot` + `launchRepl`，`renderAndRun` 里 `root.render()` 之后**立刻**调用 `startDeferredPrefetches()`，最后 `await root.waitUntilExit()`。谁等谁的核心是三条：**子进程等 import**（省串行 keychain 的 ~65ms）、**init 等子进程**（否则 init 第一次读 settings 会回落到 sync execSync）、**首帧不等 hooks/MCP**（hooks 的 ~500ms 推迟到第一次 API 调用前）。

## 2. 时序图

```mermaid
sequenceDiagram
    autonumber
    participant OS as OS exec
    participant CLI as "cli.tsx / main"
    participant MOD as "main.tsx 模块求值"
    participant M as "main()"
    participant R as "run()"
    participant PA as "program.hook preAction"
    participant INIT as "entrypoints/init.ts init"
    participant ACT as "program.action"
    participant INK as "createRoot / launchRepl"
    participant DEF as "startDeferredPrefetches"

    OS->>CLI: process.argv
    CLI->>CLI: main() 快速路由判定
    Note over CLI: --version 直接 console.log 后 return，零 import
    CLI->>CLI: profileCheckpoint('cli_entry')
    CLI->>CLI: startCapturingEarlyInput()
    CLI->>MOD: await import('../main.js')
    MOD->>MOD: profileCheckpoint('main_tsx_entry')
    MOD->>MOD: startMdmRawRead()
    MOD->>MOD: startKeychainPrefetch()
    MOD->>MOD: ...其余 ~150 条 import 求值...
    MOD->>MOD: profileCheckpoint('main_tsx_imports_loaded')
    CLI->>M: await cliMain()
    M->>M: NoDefaultCurrentDirectoryInExePath / 信号处理器
    M->>M: argv 重写（cc:// / --handle-uri / assistant / ssh）
    M->>M: isNonInteractive 判定 + setIsInteractive + initializeEntrypoint
    M->>M: clientType 判定 + setClientType
    M->>M: eagerLoadSettings()
    M->>R: await run()
    R->>R: new CommanderCommand() + 选项链 + 子命令树
    Note over R: -p 且非 cc:// 时提前 parseAsync 并 return
    R->>PA: parseAsync 派发
    PA->>PA: await Promise.all([ensureMdmSettingsLoaded(), ensureKeychainPrefetchCompleted()])
    PA->>INIT: await init()
    INIT->>INIT: enableConfigs / applySafeConfigEnvironmentVariables / setupGracefulShutdown
    PA->>PA: runMigrations()
    PA->>PA: loadRemoteManagedSettings() / loadPolicyLimits()（void）
    PA->>ACT: 进入默认 action handler
    ACT->>ACT: setup() 与 getCommands / getAgentDefinitions / mcpConfig 并发
    ACT->>INK: createRoot(ctx.renderOptions)（仅交互）
    INK->>INK: showSetupScreens（onboarding / trust）
    ACT->>INK: launchRepl(root, appProps, replProps, renderAndRun)
    INK->>INK: await import(App) + await import(REPL)
    INK->>DEF: renderAndRun: root.render(element) 后立即 startDeferredPrefetches()
    INK->>INK: await root.waitUntilExit()
    INK->>INK: await gracefulShutdown(0)
```

## 3. 分阶段正文

### 阶段 0：cli.tsx 快速路由（exec → main.js）

**做什么**
`src/entrypoints/cli.tsx` 是唯一在源码里可见的进程入口：文件末尾直接 `void main()`。它先做零模块加载的 `--version/-v/-V` 短路，然后才 `await import('../utils/startupProfiler.js')` 打 `cli_entry`，接着串联十几条**互斥**快速路径（`--dump-system-prompt`、`--claude-in-chrome-mcp`、`--chrome-native-host`、`--computer-use-mcp`、`--daemon-worker`、`remote-control/rc/remote/sync/bridge`、`daemon`、`ps/logs/attach/kill/--bg`、`new/list/reply`、`environment-runner`、`self-hosted-runner`、`--worktree --tmux`），一条都不命中才 `startCapturingEarlyInput()` → `await import('../main.js')` → `await cliMain()`。文件头注释直接说明了设计意图：

> "Bootstrap entrypoint - checks for special flags before loading the full CLI. All imports are dynamic to minimize module evaluation for fast paths. Fast-path for --version has zero imports beyond this file."
>
> 译：引导入口——在加载完整 CLI 之前先检查特殊 flag。所有 import 都是动态的，以最小化快速路径的模块求值成本。`--version` 这条快速路径除本文件外零 import。

**关键锚点**
`main`（[`src/entrypoints/cli.tsx:33`](../../../claude-code-main/src/entrypoints/cli.tsx#L33)）、`profileCheckpoint('cli_entry')`（[`src/entrypoints/cli.tsx:48`](../../../claude-code-main/src/entrypoints/cli.tsx#L48)）、桥接快速路径（[`src/entrypoints/cli.tsx:112`](../../../claude-code-main/src/entrypoints/cli.tsx#L112)）、`startCapturingEarlyInput`（[`src/entrypoints/cli.tsx:291`](../../../claude-code-main/src/entrypoints/cli.tsx#L291)）、`await import('../main.js')`（[`src/entrypoints/cli.tsx:295`](../../../claude-code-main/src/entrypoints/cli.tsx#L295)）、`await cliMain()`（[`src/entrypoints/cli.tsx:297`](../../../claude-code-main/src/entrypoints/cli.tsx#L297)）、`void main()`（[`src/entrypoints/cli.tsx:302`](../../../claude-code-main/src/entrypoints/cli.tsx#L302)）。

**为什么这么设计**
启动成本被拆成「模块求值」与「实际工作」两笔账。`--version` 是 shell 补全、脚本探测的高频调用，任何 import 都是净损耗，所以放在 `profileCheckpoint` 之前、连 profiler 都不加载。其余快速路径（chrome native host、daemon worker、bg 会话）都是**独立进程模型**，走完就 `return`/`process.exit`，不需要背 main.tsx 那一百多条 import 的包袱。`startCapturingEarlyInput()` 放在 import main.js 之前，是为了让用户在 TUI 出现前敲的字符不丢——REPL 起来后能回灌。

**常见误解**
- 误以为 `await import('../main.js')` 表示「main.tsx 是可选/惰性执行」。它是**每次正常启动都必然执行**的，只是被推迟到快速路径判定之后；302 处 `await import()` 里这一处属于主路径，不是可选分支。
- 误以为 `cli_entry` 是进程第一条打点。它前面还有 `--version` 短路，那条路径上根本没有 profiler。
- 误把 `from '../main.js'` 当成文件缺失——树上只有 `src/main.tsx`。

### 阶段 1：main.tsx 模块求值期的三个前置副作用

**做什么**
`src/main.tsx` 在**任何其它 import 之前**插了三条语句（严格说是「模块体最前面三条」，见常见误解）：`profileCheckpoint('main_tsx_entry')`、`startMdmRawRead()`、`startKeychainPrefetch()`。它们各自只做一件事：打一个 perf mark；把 MDM 的 `plutil` / `reg query` 子进程甩出去；把 macOS keychain 的两条 `security find-generic-password` 甩出去。文件头注释（[`src/main.tsx:1-8`](../../../claude-code-main/src/main.tsx#L1-L8)）给出全部理由与数字：

> "These side-effects must run before all other imports:
> 1. profileCheckpoint marks entry before heavy module evaluation begins
> 2. startMdmRawRead fires MDM subprocesses (plutil/reg query) so they run in parallel with the remaining ~135ms of imports below
> 3. startKeychainPrefetch fires both macOS keychain reads (OAuth + legacy API key) in parallel — isRemoteManagedSettingsEligible() otherwise reads them sequentially via sync spawn inside applySafeConfigEnvironmentVariables() (~65ms on every macOS startup)"
>
> 译：这些副作用必须在其它所有 import 之前运行：① profileCheckpoint 在重量级模块求值开始前标记入口；② startMdmRawRead 点燃 MDM 子进程（plutil/reg query），让它们与下面还剩约 135ms 的 import 并行；③ startKeychainPrefetch 并行发起两条 macOS keychain 读取（OAuth + 旧版 API key）——否则 `isRemoteManagedSettingsEligible()` 会在 `applySafeConfigEnvironmentVariables()` 里通过同步 spawn **串行**读它们（每次 macOS 启动约 65ms）。

`keychainPrefetch.ts` 的注释把 65ms 拆得更细：OAuth 条目 `~32ms`、旧版 API key `~33ms`，并说明为何不直接 import `macOsKeychainStorage.ts`：

> "Imports stay minimal: child_process + macOsKeychainHelpers.ts (NOT macOsKeychainStorage.ts — that pulls in execa → human-signals → cross-spawn, ~58ms of synchronous module init)."
>
> 译：import 保持最小：只引 child_process 和 macOsKeychainHelpers.ts（**不引** macOsKeychainStorage.ts——那条链会拉进 execa → human-signals → cross-spawn，约 58ms 的同步模块初始化）。

**关键锚点**
`profileCheckpoint('main_tsx_entry')`（[`src/main.tsx:12`](../../../claude-code-main/src/main.tsx#L12)）、`startMdmRawRead()`（[`src/main.tsx:16`](../../../claude-code-main/src/main.tsx#L16)）、`startKeychainPrefetch()`（[`src/main.tsx:20`](../../../claude-code-main/src/main.tsx#L20)）、打点终点 `profileCheckpoint('main_tsx_imports_loaded')`（[`src/main.tsx:209`](../../../claude-code-main/src/main.tsx#L209)）、`startMdmRawRead`（[`src/utils/settings/mdm/rawRead.ts:120`](../../../claude-code-main/src/utils/settings/mdm/rawRead.ts#L120)）、`startKeychainPrefetch`（[`src/utils/secureStorage/keychainPrefetch.ts:69`](../../../claude-code-main/src/utils/secureStorage/keychainPrefetch.ts#L69)）、`ensureKeychainPrefetchCompleted`（[`src/utils/secureStorage/keychainPrefetch.ts:96`](../../../claude-code-main/src/utils/secureStorage/keychainPrefetch.ts#L96)）、`profileCheckpoint`（[`src/utils/startupProfiler.ts:65`](../../../claude-code-main/src/utils/startupProfiler.ts#L65)）。

**为什么这么设计**
这三件事的共同点是「**延迟极高且不需要早结果**」。MDM 要 spawn 系统命令行工具，keychain 要 spawn `security` 并等钥匙串解锁判定——两者都是几十毫秒级、但结果要到 `init()` 才被消费。而 `init()` 里 `applySafeConfigEnvironmentVariables()` 会触发 `getSettingsForSource('policySettings')` → `isRemoteManagedSettingsEligible()`，那里是**同步** `execSync` 读 keychain。也就是说：不预取，这 65ms 会**整段加在 init 的关键路径上**；预取之后，preAction 里的 `await` 变成「子进程早就跑完了」的近乎免费等待。`startupProfiler` 的采样也有成本理性：模块加载时一次性决定 `SHOULD_PROFILE`（100% ant / 0.5% 外部），非采样用户 `profileCheckpoint` 直接 `return`，几乎零成本。

**常见误解**
- 误以为这三条真的「在 import 之前」执行。按 ESM 规范，import 声明先于模块体语句求值；模块体语句之间的相对顺序是确定的，但**与 import 求值的相对位置取决于打包/加载方式**。因此「子进程与剩余 ~135ms 的 import 并行」这一效果无法从源码直接确认，已进 open_questions Q1。确定无疑的是：这三条在模块体里排最前，且 `preAction` 必须 `await` 它们的结果。
- 误以为预取是「优化可选项」。`ensureMdmSettingsLoaded()` / `ensureKeychainPrefetchCompleted()` 在 `preAction` 里是**硬等待**（`await Promise.all`），不是 fire-and-forget；预取只是把等待挪到并行窗口里。
- 误以为 `startKeychainPrefetch()` 在所有平台都干活。函数第一行就是 `if (process.platform !== 'darwin' || prefetchPromise || isBareMode()) return`——非 macOS 与 `--bare` 下是纯 no-op。
- 误以为超时也预热。keychain 预取对 `timedOut` 的结果**不写入缓存**（"Timed-out prefetch: don't prime. Sync read/spawn will retry with its own (longer) timeout."），避免用「读失败」覆盖掉真实存在的 key。

### 阶段 2：main() —— 进程级决策，不做初始化

**做什么**
`main()`（[`src/main.tsx:585`](../../../claude-code-main/src/main.tsx#L585)）依次做：打 `main_function_start`；设 `NoDefaultCurrentDirectoryInExePath=1`（Windows PATH 劫持防护）；`initializeWarningHandler()`；挂 `process.on('exit')` 复位光标与 `SIGINT` 处理器（print 模式主动让位，让 print.ts 自己的 handler 生效）；四段 **argv 重写**（`cc://` / `cc+unix://` → 交互则剥 URL 走主命令、`-p` 则改写成内部 `open` 子命令；`--handle-uri` 与 macOS Apple Event 走 deep link 后直接 `process.exit`；`assistant [sessionId]` 仅限 position-0；`ssh <host> [dir]` 预抽取 SSH 专用 flag 并把 `ssh` 从 argv 剥掉）；然后判定 `isNonInteractive`（`-p/--print`、`--init-only`、`--sdk-url`、**或 stdout 不是 TTY**），`setIsInteractive`、`initializeEntrypoint`（顺带识别 `mcp serve` → `CLAUDE_CODE_ENTRYPOINT='mcp'`）、`clientType` 判定（github-action / sdk-ts / sdk-py / sdk-cli / claude-vscode / local-agent / claude-desktop / remote / cli）、`eagerLoadSettings()`（提前解析 `--settings` 与 `--setting-sources`），最后 `await run()`。收尾再打 `main_before_run` / `main_after_run`。

**关键锚点**
`main`（[`src/main.tsx:585`](../../../claude-code-main/src/main.tsx#L585)）、`profileCheckpoint('main_function_start')`（[`src/main.tsx:586`](../../../claude-code-main/src/main.tsx#L586)）、`initializeEntrypoint`（[`src/main.tsx:517`](../../../claude-code-main/src/main.tsx#L517)）、`mcp serve` 识别（[`src/main.tsx:526`](../../../claude-code-main/src/main.tsx#L526)）、`isNonInteractive`（[`src/main.tsx:803`](../../../claude-code-main/src/main.tsx#L803)）、`setIsInteractive`（[`src/main.tsx:812`](../../../claude-code-main/src/main.tsx#L812)）、`initializeEntrypoint(isNonInteractive)`（[`src/main.tsx:815`](../../../claude-code-main/src/main.tsx#L815)）、`clientType`（[`src/main.tsx:818`](../../../claude-code-main/src/main.tsx#L818)）、`CLAUDE_CODE_ENVIRONMENT_KIND==='bridge'`（[`src/main.tsx:846`](../../../claude-code-main/src/main.tsx#L846)）、`eagerLoadSettings` 定义（[`src/main.tsx:502`](../../../claude-code-main/src/main.tsx#L502)）与调用（[`src/main.tsx:852`](../../../claude-code-main/src/main.tsx#L852)）、`await run()`（[`src/main.tsx:854`](../../../claude-code-main/src/main.tsx#L854)）、`setIsInteractive` 状态端（[`src/bootstrap/state.ts:1065`](../../../claude-code-main/src/bootstrap/state.ts#L1065)）、`setClientType`（[`src/bootstrap/state.ts:1073`](../../../claude-code-main/src/bootstrap/state.ts#L1073)）。

**为什么这么设计**
`main()` 只碰「必须在任何模块做判断之前就定下来」的东西，理由有三个，注释都写了。

其一是**安全**：`NoDefaultCurrentDirectoryInExePath` 注释是 "SECURITY: Prevent Windows from executing commands from current directory / This must be set before ANY command execution to prevent PATH hijacking attacks"（安全：阻止 Windows 从当前目录执行命令；必须在任何命令执行之前设置，以防 PATH 劫持）。

其二是**遥测正确性**：`isNonInteractive` 的注释是 "Check for -p/--print and --init-only flags early to set isInteractiveSession before init() / This is needed because telemetry initialization calls auth functions that need this flag"（在 init() 之前就要把 isInteractiveSession 定下来，因为遥测初始化会调认证函数，而那些函数依赖这个 flag）。

其三是**配置越早越干净**：`eagerLoadSettings` 的注释是 "Parse and load settings flags early, before init() / This ensures settings are filtered from the start of initialization"（在 init() 之前解析并加载 settings flag；这样从初始化一开始 settings 就是过滤过的）。

还有一条关键约束：所有重写都必须是**写回 `process.argv`**，因为 Commander 稍后读的是 `process.argv`，且 `run()` 里还有一处基于 argv 的早退判定（注释明说 "cc:// URLs are rewritten to `open` at main() line ~851 BEFORE this runs, so argv check is safe here"）。

**常见误解**
- 误以为 `main()` 会调 `init()`。它**不会**。`init()` 只在 `run()` 的 `preAction` 钩子里被调（[`src/main.tsx:916`](../../../claude-code-main/src/main.tsx#L916)）。子命令（doctor / mcp / plugin / auth）根本不走默认 action，靠的正是 preAction。
- 误以为 `isNonInteractive` 只看 `-p`。它还有 `--init-only`、`--sdk-url`、以及 **`!process.stdout.isTTY`** 三个补充条件——管道/重定向启动会被判成非交互，这解释了为什么 `claude | cat` 行为不同。
- 误以为 `--handle-uri` 走的是正常启动。它在 `main()` 里处理完就 `process.exit(exitCode)`，注释写明「should bail out before full init since it only needs to parse the URI and open a terminal」。
- 误以为 `mcp serve` 是 Commander 子命令派发的。`initializeEntrypoint` 里用 `cliArgs.indexOf('mcp') + 1 === 'serve'` 提前把 `CLAUDE_CODE_ENTRYPOINT` 定成 `mcp`，这发生在 Commander 之前。

### 阶段 3：run() —— Commander 组装与 preAction 里的初始化时序

**做什么**
`run()`（[`src/main.tsx:884`](../../../claude-code-main/src/main.tsx#L884)）分两段。**组装段**是纯内存操作：`new CommanderCommand().configureHelp(排序配置).enablePositionalOptions()`、注册 `preAction` 钩子、`program.name('claude')…argument('[prompt]')`、随后一条极长的 `.option(...)/.addOption(...)` 链（约 80 个选项，`--bare`、`--print`、`--resume`、`--teleport`、`--sdk-url`、`--plugin-dir`、`--settings` 等），然后 `.action(async (prompt, options) => {...})` 挂上巨型的默认处理器，再注册 `mcp`（含 `serve`/`add`/`list`/`remove`/`get`/`add-json`/`add-from-desktop`/`reset-project-choices`）、`doctor`、`update`、`server`、`setup-token`、`agents`、`ssh`、`open`、`plugin` 等子命令树，最后 `await program.parseAsync(process.argv)`。中间插了一条**早退**：`isPrintMode && !isCcUrl` 时提前 `parseAsync` 并 `return program`，**跳过全部子命令注册**。**preAction 段**才是初始化：`await Promise.all([ensureMdmSettingsLoaded(), ensureKeychainPrefetchCompleted()])` → `await init()` → `process.title='claude'` → `initSinks()` → `--plugin-dir` 落到 `setInlinePlugins` + `clearPluginCache` → `runMigrations()` → `void loadRemoteManagedSettings()` / `void loadPolicyLimits()` → `feature('UPLOAD_USER_SETTINGS')` 时后台上传 settings。

**关键锚点**
`run`（[`src/main.tsx:884`](../../../claude-code-main/src/main.tsx#L884)）、`run_commander_initialized` 打点（[`src/main.tsx:903`](../../../claude-code-main/src/main.tsx#L903)）、`preAction`（[`src/main.tsx:907`](../../../claude-code-main/src/main.tsx#L907)）、MDM/keychain 汇合（[`src/main.tsx:914`](../../../claude-code-main/src/main.tsx#L914)）、`await init()`（[`src/main.tsx:916`](../../../claude-code-main/src/main.tsx#L916)）、`program.name`（[`src/main.tsx:968`](../../../claude-code-main/src/main.tsx#L968)）、`profileCheckpoint('action_handler_start')`（[`src/main.tsx:1007`](../../../claude-code-main/src/main.tsx#L1007)）、print 早退判定 `isPrintMode`（[`src/main.tsx:3883`](../../../claude-code-main/src/main.tsx#L3883)）与早退 `parseAsync`（[`src/main.tsx:3887`](../../../claude-code-main/src/main.tsx#L3887)）、子命令 `mcp.command('serve')`（[`src/main.tsx:3895`](../../../claude-code-main/src/main.tsx#L3895)）、`doctor` 子命令（[`src/main.tsx:4346`](../../../claude-code-main/src/main.tsx#L4346)）、完整 `parseAsync`（[`src/main.tsx:4504`](../../../claude-code-main/src/main.tsx#L4504)）、`runMigrations`（[`src/main.tsx:326`](../../../claude-code-main/src/main.tsx#L326)）与其调用（[`src/main.tsx:950`](../../../claude-code-main/src/main.tsx#L950)）、`init`（[`src/entrypoints/init.ts:57`](../../../claude-code-main/src/entrypoints/init.ts#L57)）。

**为什么这么设计**

1. **用 preAction 而不是「main 里直接 init」**。注释原文：

   > "Use preAction hook to run initialization only when executing a command, not when displaying help. This avoids the need for env variable signaling."
   >
   > 译：用 preAction 钩子，让初始化只在真正执行命令时发生，而不是在显示 help 时发生。这样就不需要用环境变量做信号。

   `claude --help` 因此不付初始化成本；而 `claude doctor` / `claude mcp list` 这些子命令又会**自动**拿到初始化，不需要各自复制一份。

2. **preAction 里的顺序是硬约束**，注释写得很死：

   > "Await async subprocess loads started at module evaluation (lines 12-20). Nearly free — subprocesses complete during the ~135ms of imports above. Must resolve before init() which triggers the first settings read (applySafeConfigEnvironmentVariables → getSettingsForSource('policySettings') → isRemoteManagedSettingsEligible → sync keychain reads otherwise ~65ms)."
   >
   > 译：等待模块求值期（第 12–20 行）启动的异步子进程加载。几乎免费——子进程在上面那约 135ms 的 import 期间就跑完了。必须在 init() 之前 resolve，因为 init() 会触发第一次 settings 读取（applySafeConfigEnvironmentVariables → getSettingsForSource('policySettings') → isRemoteManagedSettingsEligible → 否则就是约 65ms 的同步 keychain 读）。

3. **sinks 必须显式补挂**：

   > "Attach logging sinks so subcommand handlers can use logEvent/logError. Before PR #11106 logEvent dispatched directly; after, events queue until a sink attaches. setup() attaches sinks for the default command, but subcommands (doctor, mcp, plugin, auth) never call setup() and would silently drop events on process.exit(). Both inits are idempotent."
   >
   > 译：挂上日志 sink，让子命令处理器能用 logEvent/logError。PR #11106 之前 logEvent 直接派发；之后事件会排队直到某个 sink 挂上。默认命令由 setup() 挂 sink，但子命令（doctor、mcp、plugin、auth）从不调 setup()，会在 process.exit() 时静默丢事件。两个 init 都是幂等的。

4. **–plugin-dir 必须在 preAction 补一遍**，因为它是顶层 program 选项，子命令的 action 看不到它（gh-33508）：注释原文 "The default action reads it from its own options destructure, but subcommands (plugin list, plugin install, mcp *) have their own actions and never see it. Wire it up here so getInlinePlugins() works everywhere."

5. **print 模式不注册子命令**是为了省 ~65ms：

   > "The subcommand registration path was measured at ~65ms on baseline — mostly the isBridgeEnabled() call (25ms settings Zod parse + 40ms sync keychain subprocess)."
   >
   > 译：子命令注册路径在基线机上实测约 65ms——主要是 isBridgeEnabled() 调用（25ms 的 settings Zod 解析 + 40ms 的同步 keychain 子进程）。

**常见误解**
- 误以为「参数组装」和「分支判定」在同一步。组装是 `run()` 里从 `program.name('claude')` 到 `parseAsync` 之前的**同步纯内存**构建；分支判定由 `parseAsync` 派发完成：具名子命令走各自 action，没有子命令才落到默认 `.action`，**默认 action 内部再按 options 二次分支**（阶段 5）。
- 误以为 `init()` 在交互路径上被调多次。它是 `memoize` 包裹的（见阶段 4 之后的「init 的 memoize」小节）。
- 误以为 `-p` 也走完整命令树。早退那条分支明确跳过子命令注册。
- 误以为 `runMigrations()` 在 init 里。它在 preAction 里、**init 之后**（[`src/main.tsx:950`](../../../claude-code-main/src/main.tsx#L950)），因为迁移要读已就绪的 global config。

### 阶段 4：action handler 前半段 —— 并发扇出、信任、setup()

**做什么**
默认 action 一进来先处理 `--bare`（写 `CLAUDE_CODE_SIMPLE=1`），把无意义 prompt（单字 `code`）丢掉并提示，然后开始**并行扇出**：`claudeaiConfigPromise`（仅 `-p` 且非 strict/enterprise/bare）、`mcpConfigPromise`（读 `.mcp.json`/settings/plugins 的配置，只读文件不执行）、`setupPromise`（`setup()`，含 cwd/worktree/socket 绑定）、`commandsPromise`（`getCommands`）、`agentDefsPromise`（`getAgentDefinitionsWithOverrides`）、`hooksPromise`（`processSessionStartHooks('startup')`，在 continue/resume/init-only/非交互时置 null）。这些 promise 一路带着，直到需要时才 `await`：`await setupPromise`（[`src/main.tsx:1934`](../../../claude-code-main/src/main.tsx#L1934)）→ 交互路径 `getRenderContext` + `createRoot` → `showSetupScreens`（onboarding/trust/开发渠道/Chrome onboarding）→ `validateForceLoginOrg()` → `initializeLspServerManager()` → 配额/fastMode/passes/bootstrap 预取（受 `skipStartupPrefetches` 门控）→ `await mcpConfigPromise` → MCP 资源预取 → 构建 `AppState` → 分支判定。

中途有一个**信任熔断点**：`if (process.exitCode !== undefined) return;`，注释是 "If gracefulShutdown was initiated (e.g., user rejected trust dialog), process.exitCode will be set. Skip all subsequent operations that could trigger code execution before the process exits (e.g. we don't want apiKeyHelper to run if trust was not established)."（若 gracefulShutdown 已被触发——例如用户拒绝了信任对话框——就跳过后续所有可能触发代码执行的操作，例如在信任未建立时我们不希望 apiKeyHelper 被执行）。LSP 同理：「Initialize LSP manager AFTER trust is established… This prevents plugin LSP servers from executing code in untrusted directories before user consent.」

**关键锚点**
`action_handler_start`（[`src/main.tsx:1007`](../../../claude-code-main/src/main.tsx#L1007)）、`setup()` 调用（[`src/main.tsx:1927`](../../../claude-code-main/src/main.tsx#L1927)）、setup 并行注释（[`src/main.tsx:1913-1919`](../../../claude-code-main/src/main.tsx#L1913-L1919)）、`mcpConfigPromise`（[`src/main.tsx:1809`](../../../claude-code-main/src/main.tsx#L1809)）、信任熔断（[`src/main.tsx:2312`](../../../claude-code-main/src/main.tsx#L2312)）、`skipStartupPrefetches`（[`src/main.tsx:2346`](../../../claude-code-main/src/main.tsx#L2346)）、`runMigrations`（[`src/main.tsx:950`](../../../claude-code-main/src/main.tsx#L950)）、`getRenderContext`（[`src/main.tsx:2219`](../../../claude-code-main/src/main.tsx#L2219)）、`createRoot`（[`src/main.tsx:2229`](../../../claude-code-main/src/main.tsx#L2229)）、`showSetupScreens`（[`src/main.tsx:2241`](../../../claude-code-main/src/main.tsx#L2241)）、`telemetry after trust`（[`src/main.tsx:2597`](../../../claude-code-main/src/main.tsx#L2597)）、`setup`（[`src/setup.ts:56`](../../../claude-code-main/src/setup.ts#L56)）、`showSetupScreens` 定义（[`src/interactiveHelpers.tsx:104`](../../../claude-code-main/src/interactiveHelpers.tsx#L104)）、`getRenderContext` 定义（[`src/interactiveHelpers.tsx:299`](../../../claude-code-main/src/interactiveHelpers.tsx#L299)）。

**为什么这么设计**
启动慢的根因不是「某一步特别慢」，而是「一堆几十毫秒的东西被串起来」。所以作者的选择是：**能并行的全并行，能延后的全延后，能省的全省**。

- setup() 与 commands/agents 并行，注释给了精确理由：

  > "Parallelize setup() with commands+agents loading. setup()'s ~28ms is mostly startUdsMessaging (socket bind, ~20ms) — not disk-bound, so it doesn't contend with getCommands' file reads. Gated on !worktreeEnabled since --worktree makes setup() process.chdir() ([setup.ts:203](../../../claude-code-main/src/setup.ts#L203)), and commands/agents need the post-chdir cwd."
  >
  > 译：让 setup() 与 commands+agents 加载并行。setup() 的约 28ms 主要花在 startUdsMessaging（socket 绑定，约 20ms）——不是磁盘受限，所以不会和 getCommands 的文件读抢。门控条件是 !worktreeEnabled，因为 --worktree 会让 setup() 执行 process.chdir()，而 commands/agents 需要 chdir 之后的 cwd。

- 子进程型的重活（配额、passes、fastMode、bootstrap 数据）有**节流**：`skipStartupPrefetches = isBareMode() || bgRefreshThrottleMs > 0 && Date.now() - lastPrefetched < bgRefreshThrottleMs`，节流窗口来自 GrowthBook 的 `tengu_cicada_nap_ms`，跑过就写 `startupPrefetchedAt`。
- `--bare` 是贯穿全流程的「关掉一切缓存预热」开关，在 action 里就被翻译成 `CLAUDE_CODE_SIMPLE=1`，后续所有 gate 都靠它。
- MCP 明确**不阻塞首帧**：

  > "MCP never blocks REPL render OR turn 1 TTFT. useManageMCPConnections populates appState.mcp async as servers connect (connectToServer is memoized — the prefetch calls above and the hook converge on the same connections)."
  >
  > 译：MCP 既不阻塞 REPL 渲染，也不阻塞第 1 轮的 TTFT。useManageMCPConnections 会在服务器陆续连上时异步填充 appState.mcp（connectToServer 是 memoized 的——上面的预取调用和那个 hook 会收敛到同一批连接）。

- 启动计时打点故意**提前**了：

  > "Log startup time now, before any blocking dialog renders. Logging from REPL's first render (the old location) included however long the user sat on trust/OAuth/onboarding/resume-picker — p99 was ~70s dominated by dialog-wait time, not code-path startup."
  >
  > 译：现在就记录启动时间，在任何阻塞式对话框渲染之前。从 REPL 首帧记录（旧位置）会把用户停在信任/OAuth/onboarding/恢复选择器上的时间也算进去——p99 约 70s 主要被对话框等待时间占据，而不是代码路径启动。

**常见误解**
- 误以为 `showSetupScreens` 只是「信任对话框」。它还会出 onboarding（`!config.theme || !config.hasCompletedOnboarding` 时必出）、开发渠道确认、Claude in Chrome onboarding；非交互会话**完全不进**这个函数。
- 误以为 MCP 配置读出来就连接了。`mcpConfigPromise` 只做文件读与校验（注释：safe - just reads files, no execution），真正的 spawn 在 `prefetchAllMcpResources` / `useManageMCPConnections`，且在信任建立之后。
- 误以为 `--bare` 只影响 UI。它把 `CLAUDE_CODE_SIMPLE=1` 写进环境，从而关掉 claude.ai MCP、plugin 版本同步、启动预取、startDeferredPrefetches、keychain 读取（`startKeychainPrefetch` 自己判 `isBareMode()`）。
- 误以为 hooks 一定在 action 里被 `await`。交互路径不 await，直接把 promise 交给 REPL（见阶段 6）。

### 阶段 5：分支判定 —— 从 init-only 到默认 REPL

**做什么**
决策分两层。**第一层在 Commander**：`mcp serve`/`doctor`/`update`/`server`/`plugin`/`agents`/`ssh`/`open` 等具名子命令各走各的 action，完全不进默认 action。**第二层在默认 action 内部**，按顺序判定：

1. `initOnly` → 应用全量环境变量、跑 Setup hooks（`init` trigger）与 `SessionStart:startup` hooks（都 `forceSyncExecution`），然后 `gracefulShutdownSync(0)` 退出。
2. `isNonInteractiveSession` → 无头：`applyConfigEnvironmentVariables()` → `initializeTelemetryAfterTrust()` → 起 SessionStart hooks promise → `validateForceLoginOrg()` → 构造 headless AppState + `createStore` → `connectMcpBatch`（regular 必等，claude.ai 有 5s 上限的 `Promise.race`）→ `startDeferredPrefetches()` + backgroundHousekeeping → `await import('src/cli/print.js')` → `runHeadless(...)` → `return`。
3. `options.continue` → `loadConversationForResume(undefined)` + `processResumedConversation` → `launchRepl`。
4. `feature('DIRECT_CONNECT') && _pendingConnect?.url` → `createDirectConnectSession` → `launchRepl`。
5. `feature('SSH_REMOTE') && _pendingSSH?.host` → `createSSHSession`/`createLocalSSHSession` → `launchRepl`。
6. `feature('KAIROS') && _pendingAssistantChat`（有 sessionId 或 discover）→ `launchRepl` 或 `launchAssistantSessionChooser`。
7. `options.resume || options.fromPr || teleport || remote !== null` → 一条很长的恢复路径：teleport 优先 `fetchSession`/`validateSessionRepository`/`validateGitState`，然后是 ccshare URL / transcript 文件 / sessionId 三种 `--resume` 形态，再 await `fileDownloadPromise`，有 `resumeData` 就 `launchRepl`，否则 `launchResumeChooser`。
8. **默认** → `maybeActivateProactive` / `maybeActivateBrief` / deep link banner → `launchRepl(root, {getFpsMetrics, stats, initialState}, {...sessionConfig, initialMessages, pendingHookMessages}, renderAndRun)`。

**关键锚点**
`initOnly`（[`src/main.tsx:2572`](../../../claude-code-main/src/main.tsx#L2572)）、`isNonInteractiveSession`（[`src/main.tsx:2585`](../../../claude-code-main/src/main.tsx#L2585)）、`runHeadless` 调用（[`src/main.tsx:2829`](../../../claude-code-main/src/main.tsx#L2829)）、`options.continue`（[`src/main.tsx:3101`](../../../claude-code-main/src/main.tsx#L3101)）、`_pendingConnect`（[`src/main.tsx:3156`](../../../claude-code-main/src/main.tsx#L3156)）、`_pendingSSH`（[`src/main.tsx:3193`](../../../claude-code-main/src/main.tsx#L3193)）、`_pendingAssistantChat`（[`src/main.tsx:3259`](../../../claude-code-main/src/main.tsx#L3259)）、resume/teleport 复合条件（[`src/main.tsx:3355`](../../../claude-code-main/src/main.tsx#L3355)）、默认分支 `else`（[`src/main.tsx:3760`](../../../claude-code-main/src/main.tsx#L3760)）、默认分支 `launchRepl`（[`src/main.tsx:3798`](../../../claude-code-main/src/main.tsx#L3798)）、`runHeadless`（[`src/cli/print.ts:455`](../../../claude-code-main/src/cli/print.ts#L455)）、`initializeTelemetryAfterTrust`（[`src/entrypoints/init.ts:247`](../../../claude-code-main/src/entrypoints/init.ts#L247)）、`mcpServeHandler`（[`src/cli/handlers/mcp.tsx:42`](../../../claude-code-main/src/cli/handlers/mcp.tsx#L42)）、`startMCPServer`（[`src/entrypoints/mcp.ts:35`](../../../claude-code-main/src/entrypoints/mcp.ts#L35)）、`doctorHandler`（[`src/main.tsx:4353`](../../../claude-code-main/src/main.tsx#L4353)）。

**为什么这么设计**
分支顺序本身就是优先级声明：**能尽快结束的排在前面**。`init-only` 最前（跑完 hook 就退），无头次之（`-p` 是脚本高频路径，尽早把交互专属的 root/trust 全跳掉），然后才是四条「交互但连接目标不同」的分支（continue / direct-connect / ssh / assistant），最后是最贵的 resume/teleport 与默认 REPL。resume 放这么后，是因为它可能要跨进程读 transcript、下载文件、甚至 `process.chdir()` 切仓库。

无头路径里也有明确的「为什么这么排」注释：先 `applyConfigEnvironmentVariables()` 再 `initializeTelemetryAfterTrust()`，因为「Initialize telemetry after env vars are applied so OTEL endpoint env vars and otelHeadersHelper (which requires trust to execute) are available」（要在环境变量应用之后再初始化遥测，这样 OTEL endpoint 环境变量与 otelHeadersHelper——后者需要信任才能执行——才可用）。claude.ai 连接带 5s 上限的理由是实测 p99 76s：「#23725 made this blocking so single-turn -p sees connectors, but with 40+ slow connectors tengu_startup_perf p99 climbed to 76s」。

**分支决策图**

```mermaid
graph TD
    A["process exec"] --> B["cli.tsx main"]
    B -->|"--version"| Z1["console.log MACRO.VERSION"]
    B -->|"--dump-system-prompt / --claude-in-chrome-mcp / --chrome-native-host / --computer-use-mcp"| Z2["专用 server，跑完 return"]
    B -->|"--daemon-worker / daemon / ps|logs|attach|kill"| Z3["daemon 或 bg 会话"]
    B -->|"remote-control|rc|remote|sync|bridge"| Z4["runBridgeLoop (BRIDGE_MODE)"]
    B -->|"--worktree --tmux"| Z5["execIntoTmuxWorktree"]
    B -->|"都不命中"| C["await import main.js → main()"]
    C -->|"--handle-uri 或 macOS Apple Event"| Z6["handleDeepLinkUri / handleUrlSchemeLaunch，process.exit"]
    C -->|"cc:// 且 -p"| Z7["argv 改写为 open 子命令"]
    C -->|"其他"| D["isNonInteractive 判定 + eagerLoadSettings"]
    D --> E["run() 组装 Commander"]
    E -->|"isPrintMode 且非 cc://"| E1["提前 parseAsync 并 return（不注册子命令）"]
    E -->|"完整命令树"| F["parseAsync 派发"]
    F -->|"mcp serve"| G1["mcpServeHandler → startMCPServer"]
    F -->|"doctor"| G2["doctorHandler"]
    F -->|"update / server / plugin / agents / ssh / open"| G3["各自 handler"]
    F -->|"无子命令"| H["preAction: MDM+keychain 汇合 → init() → 迁移"]
    H --> I["默认 action"]
    I -->|"initOnly"| J1["Setup+SessionStart hooks → gracefulShutdownSync(0)"]
    I -->|"isNonInteractiveSession"| J2["runHeadless (print.ts:455)"]
    I -->|"options.continue"| J3["loadConversationForResume → launchRepl"]
    I -->|"DIRECT_CONNECT 且 _pendingConnect.url"| J4["createDirectConnectSession → launchRepl"]
    I -->|"SSH_REMOTE 且 _pendingSSH.host"| J5["createSSHSession → launchRepl"]
    I -->|"KAIROS 且 _pendingAssistantChat"| J6["launchRepl 或 launchAssistantSessionChooser"]
    I -->|"resume / fromPr / teleport / remote"| J7["恢复会话 → launchRepl 或 launchResumeChooser"]
    I -->|"默认"| J8["launchRepl → renderAndRun"]
```

**各自判定条件与入口符号（表）**

| 分支 | 入口符号 | 判定条件（实测） |
| --- | --- | --- |
| 版本快速路径 | `console.log` [`src/entrypoints/cli.tsx:40`](../../../claude-code-main/src/entrypoints/cli.tsx#L40) | 恰好一个参数，且为 --version / -v / -V，直接 console.log 后返回 |
| 桥接 server | `bridgeMain` [`src/entrypoints/cli.tsx:160`](../../../claude-code-main/src/entrypoints/cli.tsx#L160) | 编译期 BRIDGE_MODE 打开，且 argv[0] 属于 remote-control / rc / remote / sync / bridge，再叠 auth、GrowthBook、policy 三道运行时检查 |
| deep link | `handleDeepLinkUri` [`src/main.tsx:658`](../../../claude-code-main/src/main.tsx#L658) | 编译期 LODESTONE 打开，且含 --handle-uri，或 macOS 下 __CFBundleIdentifier 为本应用的 url-handler |
| 无头 print | `isNonInteractiveSession` [`src/main.tsx:2585`](../../../claude-code-main/src/main.tsx#L2585) | isNonInteractiveSession，即 -p/--print、--init-only、--sdk-url 任一命中，或 stdout 不是 TTY |
| init-only | `gracefulShutdownSync` [`src/main.tsx:2580`](../../../claude-code-main/src/main.tsx#L2580) | 显式 --init-only；跑完 Setup 与 SessionStart:startup hooks 就退出 |
| MCP server | `startMCPServer` [`src/entrypoints/mcp.ts:35`](../../../claude-code-main/src/entrypoints/mcp.ts#L35) | 具名子命令 mcp serve，由 initializeEntrypoint 提前把 CLAUDE_CODE_ENTRYPOINT 定为 mcp |
| doctor | `doctorHandler` [`src/main.tsx:4353`](../../../claude-code-main/src/main.tsx#L4353) | 具名子命令 doctor；自建 Ink root，不经过 launchRepl |
| resume 恢复 | `processedResume` [`src/main.tsx:3364`](../../../claude-code-main/src/main.tsx#L3364) | options.resume 或 options.fromPr 或 teleport 或 remote !== null，四者任一 |
| 交互 REPL | `launchRepl` [`src/main.tsx:3798`](../../../claude-code-main/src/main.tsx#L3798) | 以上皆否的默认分支 |

> 注意：**没有**独立的「IDE 桥接」顶层分支。`--ide` 只是一个透传布尔 `autoConnectIdeFlag`（[`src/main.tsx:3076`](../../../claude-code-main/src/main.tsx#L3076)），真正的连接发生在 REPL 内部；进程级的桥接入口是 `remote-control`（[`src/entrypoints/cli.tsx:112`](../../../claude-code-main/src/entrypoints/cli.tsx#L112)），会话级的是 `--rc`（action 内 `remoteControlOption`，桥接资格判定推到 `showSetupScreens` 之后，注释："Actual bridge check is deferred to after showSetupScreens() so that trust is established and GrowthBook has auth headers."）。

**常见误解**
- 误以为分支是 `if/else` 平铺在 `main()` 里。`main()` 只做 argv 重写，真正的分支在 `run()` 的默认 action 内部，中间隔着 Commander 派发与一整个 preAction。
- 误以为 `--resume` 只有一条路径。它是复合条件（`resume`/`fromPr`/`teleport`/`remote`），内部再分 teleport 直连、ccshare、transcript 文件、sessionId 四种来源。
- 误以为 `mcp serve` 会走到默认 action。它是以具名子命令派发的，因此**不会**经过 `showSetupScreens`，也**不会**创建 Ink root。
- 误以为无头模式不调 `startDeferredPrefetches()`。它调（[`src/main.tsx:2817`](../../../claude-code-main/src/main.tsx#L2817)），只是函数内部对 `isBareMode()` 提前 return，且注释承认无头没有「用户正在打字」的窗口。

### 阶段 6：createRoot → launchRepl → 首帧

**做什么**
交互路径先 `getRenderContext(false)` 拿到 `{renderOptions, getFpsMetrics, stats}`（内含 `FpsTracker`、`createStatsStore`、以及 `onFrame` 回调里的 flicker 统计与 frame-timing 落盘），再 `await import('./ink.js')` 取 `createRoot`，`root = await createRoot(ctx.renderOptions)`。然后打 `tengu_timer` 启动事件、`await showSetupScreens(...)`、`validateForceLoginOrg()`，再一路走到分支里的 `launchRepl(root, appProps, replProps, renderAndRun)`。`launchRepl`（22 行）只做三件事：`await import('./components/App.js')`、`await import('./screens/REPL.js')`、`await renderAndRun(root, <App {...appProps}><REPL {...replProps} /></App>)`。`renderAndRun` 是真正的首帧点：`root.render(element)` → `startDeferredPrefetches()` → `await root.waitUntilExit()` → `await gracefulShutdown(0)`。

**关键锚点**
`getRenderContext(false)`（[`src/main.tsx:2219`](../../../claude-code-main/src/main.tsx#L2219)）、`createRoot(ctx.renderOptions)`（[`src/main.tsx:2229`](../../../claude-code-main/src/main.tsx#L2229)）、`tengu_timer` 启动事件（[`src/main.tsx:2235`](../../../claude-code-main/src/main.tsx#L2235)）、`showSetupScreens(...)`（[`src/main.tsx:2241`](../../../claude-code-main/src/main.tsx#L2241)）、`launchRepl` 调用（[`src/main.tsx:3798`](../../../claude-code-main/src/main.tsx#L3798)）、`initialMessages`/`pendingHookMessages`（[`src/main.tsx:3765`](../../../claude-code-main/src/main.tsx#L3765)）、`launchRepl` 定义（[`src/replLauncher.tsx:12`](../../../claude-code-main/src/replLauncher.tsx#L12)）、`renderAndRun` 定义（[`src/interactiveHelpers.tsx:98`](../../../claude-code-main/src/interactiveHelpers.tsx#L98)）、`startDeferredPrefetches()` in renderAndRun（[`src/interactiveHelpers.tsx:100`](../../../claude-code-main/src/interactiveHelpers.tsx#L100)）、`waitUntilExit`（[`src/interactiveHelpers.tsx:101`](../../../claude-code-main/src/interactiveHelpers.tsx#L101)）、`createRoot`（[`src/ink/root.ts:129`](../../../claude-code-main/src/ink/root.ts#L129)）、`wrappedRender`（[`src/ink/root.ts:107`](../../../claude-code-main/src/ink/root.ts#L107)）。

**为什么这么设计**
`launchRepl` 刻意保持 22 行并**动态** import App 与 REPL，理由与整条启动链一致：把 React 组件树（全树最大的一块）的求值推迟到最后一刻，让前面所有同步工作都发生在「组件模块尚未求值」的窗口里。`renderAndRun` 的顺序也是刻意的：`root.render()` 之后**先** `startDeferredPrefetches()` 再 `await root.waitUntilExit()`——因为 `waitUntilExit` 会一直挂到进程结束，放前面就永远等不到预取；而放能保证预取在首帧**之后**才启动。

hooks 的处理是这条链上最值得注意的取舍：

> "Pass unresolved hooks promise to REPL so it can render immediately instead of blocking ~500ms waiting for SessionStart hooks to finish. REPL will inject hook messages when they resolve and await them before the first API call so the model always sees hook context."
>
> 译：把尚未 resolve 的 hooks promise 直接交给 REPL，这样它可以立即渲染，而不是阻塞约 500ms 等 SessionStart hooks 完成。REPL 会在 hooks resolve 时注入 hook 消息，并在第一次 API 调用之前 await 它们，保证模型总能看到 hook 上下文。

`createRoot` 里的 `await Promise.resolve()` 也不是装饰：

> "See wrappedRender — preserve microtask boundary from the old WASM await."
>
> 而 `wrappedRender` 说得更细："Preserve the microtask boundary that `await loadYoga()` used to provide. Without it, the first render fires synchronously before async startup work (e.g. useReplBridge notification state) settles, and the subsequent Static write overwrites scrollback instead of appending below the logo."
>
> 译：保留 `await loadYoga()` 过去提供的微任务边界。没有它，首帧会在异步启动工作（例如 useReplBridge 的通知状态）落定之前同步触发，随后的 Static 写入会覆盖 scrollback 而不是追加在 logo 下方。

**常见误解**
- 误以为「首帧 = `launchRepl` 被调用」。`launchRepl` 只是 `await import` 了两个模块并调用 `renderAndRun`；真正的首帧是 `renderAndRun` 里的 `root.render(element)`。
- 误以为 `startDeferredPrefetches()` 由 REPL 组件触发。它由 `renderAndRun` 在 `root.render()` 之后同步调用（[`src/interactiveHelpers.tsx:100`](../../../claude-code-main/src/interactiveHelpers.tsx#L100)）。
- 误以为启动计时在 REPL 首帧打。`tengu_timer` 在 `createRoot` 之后、`showSetupScreens` 之前（[`src/main.tsx:2235`](../../../claude-code-main/src/main.tsx#L2235)），注释明确说这是为了排除对话框等待时间。
- 误以为 `launchRepl` 是薄封装所以无关紧要。它是流程边界：`exit_anchor`。它同时是「谁在等待谁」的收口——`launchRepl` 内两次 `await import()` 会真的阻塞到组件模块求值完成。
- 误以为 Ink root 只有一个。`doctor`（[`src/main.tsx:4352`](../../../claude-code-main/src/main.tsx#L4352)）与 `setup-token`（[`src/main.tsx:4273`](../../../claude-code-main/src/main.tsx#L4273)）各自 `createRoot` 一个独立 root，不走 `launchRepl`。

### 阶段 7：startDeferredPrefetches 与退出路径

**做什么**
`startDeferredPrefetches()`（[`src/main.tsx:388`](../../../claude-code-main/src/main.tsx#L388)）在首帧后启动一批「第 1 轮才消费」的活：`void initUser()`、`void getUserContext()`、`prefetchSystemContextIfSafe()`、`void getRelevantTips()`、Bedrock 时 `prefetchAwsCredentialsAndBedRockInfoIfSafe()`、Vertex 时 `prefetchGcpCredentialsIfSafe()`、`countFilesRoundedRg(cwd, AbortSignal.timeout(3000), [])`、`void initializeAnalyticsGates()`、`void prefetchOfficialMcpUrls()`、`void refreshModelCapabilities()`、`void settingsChangeDetector.initialize()`、非 bare 时 `void skillChangeDetector.initialize()`、ant 构建才有的 event loop stall detector。它自己有两个提前 return：`CLAUDE_CODE_EXIT_AFTER_FIRST_RENDER`（基准测量模式）与 `isBareMode()`。

退出侧：`init()` 里调 `setupGracefulShutdown()`（[`src/entrypoints/init.ts:87`](../../../claude-code-main/src/entrypoints/init.ts#L87)，本身也是 `memoize`），它挂 SIGINT/SIGTERM/SIGHUP，并给 macOS 加了一个 30s 的 TTY 失效巡检（终端被 revoke 但没有 SIGHUP 时主动 `gracefulShutdown(129)`）。`registerCleanup()` 的注册点分散：`init()` 内注册 LSP manager 关闭与团队清理（[`src/entrypoints/init.ts:189`](../../../claude-code-main/src/entrypoints/init.ts#L189) / `:195`），action 里注册「session 退出诊断」（[`src/main.tsx:2493`](../../../claude-code-main/src/main.tsx#L2493)），history 模块注册落盘（[`src/history.ts:421`](../../../claude-code-main/src/history.ts#L421)）。`gracefulShutdown`（[`src/utils/gracefulShutdown.ts:391`](../../../claude-code-main/src/utils/gracefulShutdown.ts#L391)）由 `renderAndRun` 在 `waitUntilExit` 之后调用，内部 `await runCleanupFunctions()` 并设了一个 `Math.max(5000, sessionEndTimeoutMs + 3500)` 的 failsafe 定时器。

**关键锚点**
`startDeferredPrefetches` 定义（[`src/main.tsx:388`](../../../claude-code-main/src/main.tsx#L388)）、无头调用（[`src/main.tsx:2817`](../../../claude-code-main/src/main.tsx#L2817)）、`prefetchSystemContextIfSafe`（[`src/main.tsx:360`](../../../claude-code-main/src/main.tsx#L360)）、`setupGracefulShutdown`（[`src/utils/gracefulShutdown.ts:237`](../../../claude-code-main/src/utils/gracefulShutdown.ts#L237)）、`gracefulShutdown`（[`src/utils/gracefulShutdown.ts:391`](../../../claude-code-main/src/utils/gracefulShutdown.ts#L391)）、`registerCleanup`（[`src/utils/cleanupRegistry.ts:14`](../../../claude-code-main/src/utils/cleanupRegistry.ts#L14)）、`runCleanupFunctions`（[`src/utils/cleanupRegistry.ts:23`](../../../claude-code-main/src/utils/cleanupRegistry.ts#L23)）、`setupGracefulShutdown()` 调用（[`src/entrypoints/init.ts:87`](../../../claude-code-main/src/entrypoints/init.ts#L87)）、`registerCleanup(shutdownLspServerManager)`（[`src/entrypoints/init.ts:189`](../../../claude-code-main/src/entrypoints/init.ts#L189)）、`registerCleanup`（[`src/main.tsx:2493`](../../../claude-code-main/src/main.tsx#L2493)）、`gracefulShutdown(0)`（[`src/interactiveHelpers.tsx:102`](../../../claude-code-main/src/interactiveHelpers.tsx#L102)）、history 注册（[`src/history.ts:421`](../../../claude-code-main/src/history.ts#L421)）。

**为什么这么设计**
函数的 docstring 把定位说得很清楚：

> "Start background prefetches and housekeeping that are NOT needed before first render. These are deferred from setup() to reduce event loop contention and child process spawning during the critical startup path. Call this after the REPL has been rendered."
>
> 译：启动那些「首帧渲染之前并不需要」的后台预取与杂务。它们从 setup() 里挪出来，以减少关键启动路径上的事件循环争用与子进程 spawn。请在 REPL 渲染之后调用。

更微妙的一层是：即便放到首帧之后，这些活仍会污染基准：

> "This function runs after first render, so it doesn't block the initial paint. However, the spawned processes and async work still contend for CPU and event loop time, which skews startup benchmarks (CPU profiles, time-to-first-render measurements). Skip all of it when we're only measuring startup performance."
>
> 译：本函数在首帧之后运行，所以不阻塞初次绘制。但被 spawn 的进程与异步工作仍会抢占 CPU 与事件循环时间，从而扭曲启动基准（CPU profile、首帧耗时测量）。当只是在测启动性能时，全部跳过。

`--bare` 的跳过理由则是「没有可以藏活的窗口」：

> "--bare: skip ALL prefetches. These are cache-warms for the REPL's first-turn responsiveness (initUser, getUserContext, tips, countFiles, modelCapabilities, change detectors). Scripted -p calls don't have a 'user is typing' window to hide this work in — it's pure overhead on the critical path."
>
> 译：--bare 跳过全部预取。这些是为 REPL 第一轮响应速度做的缓存预热（initUser、getUserContext、tips、countFiles、modelCapabilities、变更检测器）。脚本化的 -p 调用没有「用户正在打字」的窗口可以藏这些活——它们是关键路径上的纯开销。

**为什么这三个（阶段 1）不能推后而这里的能**：判断标准是「**消费点在不在首帧之前**」。MDM 与 keychain 的消费点在 `init()` 里（`applySafeConfigEnvironmentVariables`），而 `init()` 在 `preAction`，**早于**任何渲染；更关键的是那两条消费是**同步 spawn**，一旦没预取就会整段堵在 init 上。反观 `initUser`/`getUserContext`/`getRelevantTips`/`countFilesRoundedRg`/`refreshModelCapabilities`/变更检测器，消费点是**第一次 API 调用**（注释原话 "consumed at first API call, user is still typing"），中间隔着用户输入时间，可以安全地挪到首帧后。`prefetchSystemContextIfSafe` 还额外受信任门控——git 命令可以通过 hooks/config 执行任意代码，所以「未建立信任就不预取」。

**常见误解**
- 误以为 `startDeferredPrefetches` 只在 REPL 路径调。无头路径也调（[`src/main.tsx:2817`](../../../claude-code-main/src/main.tsx#L2817)），只是被 `isBareMode()` 短路。
- 误以为延迟预取都是无害的。`prefetchSystemContextIfSafe()` 有明确的信任门控，`--bare` 整段跳过，`CLAUDE_CODE_EXIT_AFTER_FIRST_RENDER` 整段跳过。
- 误以为 `setupGracefulShutdown` 在 `main()` 里注册。它在 `init()` 里（[`src/entrypoints/init.ts:87`](../../../claude-code-main/src/entrypoints/init.ts#L87)），也就是说**只有走过 preAction 的路径**才有优雅退出；`--version`、`--handle-uri` 这类快速路径没有。
- 误以为 `registerCleanup` 是集中注册的。全树 49 处 `registerCleanup(`，启动阶段只是其中几个点；`cleanupRegistry` 只是 `Set` + `Promise.all`。
- 误以为 `gracefulShutdown` 一定等到自然结束。它自带 failsafe 定时器，超时就 `cleanupTerminalModes()` + `printResumeHint()` + `forceExit()`。

### 附：init() 为什么用 memoize

`export const init = memoize(async (): Promise<void> => {...})`（[`src/entrypoints/init.ts:57`](../../../claude-code-main/src/entrypoints/init.ts#L57)）。`init` 是**零参数**函数，lodash `memoize` 的缓存键恒为 `undefined`，所以实际语义是「**单例 + 结果复用**」：第一次调用执行函数体并缓存返回的 Promise；后续任何调用（含并发调用）直接拿到**同一个 Promise**，函数体不再执行第二次。

为什么必须这样：`init()` 内部的副作用天然不允许重复——`setupGracefulShutdown()` 会重复挂信号处理器、`registerCleanup()` 会往 `Set` 里重复塞、`recordFirstStartTime()` 会重复写、`enableConfigs()`/`applySafeConfigEnvironmentVariables()` 会重复改 `process.env`、`preconnectAnthropicApi` 会重复建连、`ensureScratchpadDir()` 会重复 mkdir。而调用方不止一个：`preAction` 里是显式 `await init()`（[`src/main.tsx:916`](../../../claude-code-main/src/main.tsx#L916)），交互与无头路径还会通过 `initializeTelemetryAfterTrust`（[`src/entrypoints/init.ts:247`](../../../claude-code-main/src/entrypoints/init.ts#L247)）等旁路间接依赖 init 已完成的状态。memoize 让「谁先调谁付钱，后面全免费」成为默认行为，不需要每处都写 `if (initialized) return`。

重复调用的确切后果（代码可推）：**同步返回同一个 Promise**；如果第一次成功，后续 `await` 立刻 resolve；如果第一次**抛错**（`ConfigParseError` 之外的异常会被 rethrow），memoize 缓存的是那个已 reject 的 Promise，后续调用拿到的是**同一个 rejection**，不会重试。`telemetryInitialized` 那个布尔是另一套机制（`doInitializeTelemetry` 用），与 init 的 memoize 无关，且它在失败时会**重置为 false 以允许重试**——这恰好反证了 init 的 memoize 没有重试能力。

## 4. 锚点表

| # | 符号 | 位置 | 说明 |
| --- | --- | --- | --- |
| 1 | `profileCheckpoint` | [`src/utils/startupProfiler.ts:65`](../../../claude-code-main/src/utils/startupProfiler.ts#L65) | 启动打点入口；`SHOULD_PROFILE` 为假时直接 return（100% ant / 0.5% 外部采样） |
| 2 | `PHASE_DEFINITIONS` | [`src/utils/startupProfiler.ts:49`](../../../claude-code-main/src/utils/startupProfiler.ts#L49) | 四段 Statsig 相位：import_time / init_time / settings_time / total_time |
| 3 | `main` | [`src/entrypoints/cli.tsx:33`](../../../claude-code-main/src/entrypoints/cli.tsx#L33) | 进程引导入口，全部 import 动态化以服务快速路径 |
| 4 | `profileCheckpoint` | [`src/entrypoints/cli.tsx:48`](../../../claude-code-main/src/entrypoints/cli.tsx#L48) | 打 `cli_entry`，import_time 的起点 |
| 5 | `startCapturingEarlyInput` | [`src/entrypoints/cli.tsx:291`](../../../claude-code-main/src/entrypoints/cli.tsx#L291) | 在 import main.js 之前开始捕获用户提前输入 |
| 6 | `main` | [`src/entrypoints/cli.tsx:302`](../../../claude-code-main/src/entrypoints/cli.tsx#L302) | 模块尾部 `void main()`，源码树里可见的进程入口 |
| 7 | `profileCheckpoint` | [`src/main.tsx:12`](../../../claude-code-main/src/main.tsx#L12) | `main_tsx_entry`：模块体第一条语句 |
| 8 | `startMdmRawRead` | [`src/main.tsx:16`](../../../claude-code-main/src/main.tsx#L16) | 模块体第二条：点燃 MDM 子进程 |
| 9 | `startKeychainPrefetch` | [`src/main.tsx:20`](../../../claude-code-main/src/main.tsx#L20) | 模块体第三条：并行两条 macOS keychain 读 |
| 10 | `profileCheckpoint` | [`src/main.tsx:209`](../../../claude-code-main/src/main.tsx#L209) | `main_tsx_imports_loaded`：import_time 的终点 |
| 11 | `startMdmRawRead` | [`src/utils/settings/mdm/rawRead.ts:120`](../../../claude-code-main/src/utils/settings/mdm/rawRead.ts#L120) | MDM 预取实现，`rawReadPromise` 只发一次 |
| 12 | `startKeychainPrefetch` | [`src/utils/secureStorage/keychainPrefetch.ts:69`](../../../claude-code-main/src/utils/secureStorage/keychainPrefetch.ts#L69) | keychain 预取实现，非 darwin / bare 直接 return |
| 13 | `ensureKeychainPrefetchCompleted` | [`src/utils/secureStorage/keychainPrefetch.ts:96`](../../../claude-code-main/src/utils/secureStorage/keychainPrefetch.ts#L96) | preAction 里的汇合点，非 darwin 立即 resolve |
| 14 | `ensureMdmSettingsLoaded` | [`src/utils/settings/mdm/settings.ts:104`](../../../claude-code-main/src/utils/settings/mdm/settings.ts#L104) | preAction 与 keychain 一起 `Promise.all` |
| 15 | `runMigrations` | [`src/main.tsx:326`](../../../claude-code-main/src/main.tsx#L326) | 版本迁移，`CURRENT_MIGRATION_VERSION=11`，preAction 内 init 之后 |
| 16 | `prefetchSystemContextIfSafe` | [`src/main.tsx:360`](../../../claude-code-main/src/main.tsx#L360) | 延迟预取 git 上下文，受信任门控 |
| 17 | `startDeferredPrefetches` | [`src/main.tsx:388`](../../../claude-code-main/src/main.tsx#L388) | 首帧后的延迟预取清单，两个提前 return |
| 18 | `eagerLoadSettings` | [`src/main.tsx:502`](../../../claude-code-main/src/main.tsx#L502) | init 之前提前解析 `--settings` / `--setting-sources` |
| 19 | `initializeEntrypoint` | [`src/main.tsx:517`](../../../claude-code-main/src/main.tsx#L517) | 定 `CLAUDE_CODE_ENTRYPOINT`，含 `mcp serve` 的提前识别 |
| 20 | `main` | [`src/main.tsx:585`](../../../claude-code-main/src/main.tsx#L585) | 进程级决策：安全 flag、信号、argv 重写、模式判定 |
| 21 | `isNonInteractive` | [`src/main.tsx:803`](../../../claude-code-main/src/main.tsx#L803) | 四个条件：`-p` / `--init-only` / `--sdk-url` / 非 TTY |
| 22 | `clientType` | [`src/main.tsx:818`](../../../claude-code-main/src/main.tsx#L818) | 9 种客户端类型判定，决定遥测与预览格式 |
| 23 | `eagerLoadSettings` | [`src/main.tsx:852`](../../../claude-code-main/src/main.tsx#L852) | 在 `await run()` 之前的调用点 |
| 24 | `run` | [`src/main.tsx:884`](../../../claude-code-main/src/main.tsx#L884) | Commander 组装 + preAction 注册 + parseAsync |
| 25 | `preAction` | [`src/main.tsx:907`](../../../claude-code-main/src/main.tsx#L907) | 初始化真正的入口：子命令与默认 action 共用 |
| 26 | `Promise.all` | [`src/main.tsx:914`](../../../claude-code-main/src/main.tsx#L914) | MDM 与 keychain 汇合，必须在 init 之前 |
| 27 | `init` | [`src/main.tsx:916`](../../../claude-code-main/src/main.tsx#L916) | preAction 里 `await init()` |
| 28 | `runMigrations` | [`src/main.tsx:950`](../../../claude-code-main/src/main.tsx#L950) | init 之后、远程设置之前的迁移调用 |
| 29 | `program.name` | [`src/main.tsx:968`](../../../claude-code-main/src/main.tsx#L968) | 选项链起点，约 80 个顶层选项 |
| 30 | `profileCheckpoint` | [`src/main.tsx:1007`](../../../claude-code-main/src/main.tsx#L1007) | `action_handler_start`：进入默认 action |
| 31 | `setup` | [`src/main.tsx:1927`](../../../claude-code-main/src/main.tsx#L1927) | 与 commands/agents 并行的 setupPromise |
| 32 | `createRoot` | [`src/main.tsx:2229`](../../../claude-code-main/src/main.tsx#L2229) | 交互路径的 Ink root 创建 |
| 33 | `tengu_timer` | [`src/main.tsx:2235`](../../../claude-code-main/src/main.tsx#L2235) | 启动计时，故意放在信任对话框之前 |
| 34 | `showSetupScreens` | [`src/main.tsx:2241`](../../../claude-code-main/src/main.tsx#L2241) | onboarding / trust / 渠道 / Chrome 四个对话框 |
| 35 | `initOnly` | [`src/main.tsx:2572`](../../../claude-code-main/src/main.tsx#L2572) | 跑完 Setup+SessionStart hooks 就退出 |
| 36 | `isNonInteractiveSession` | [`src/main.tsx:2585`](../../../claude-code-main/src/main.tsx#L2585) | 无头分支起点 |
| 37 | `runHeadless` | [`src/main.tsx:2829`](../../../claude-code-main/src/main.tsx#L2829) | 动态 import `src/cli/print.js` 后调用 |
| 38 | `options.continue` | [`src/main.tsx:3101`](../../../claude-code-main/src/main.tsx#L3101) | 分支 1：继续最近会话 |
| 39 | `_pendingConnect` | [`src/main.tsx:3156`](../../../claude-code-main/src/main.tsx#L3156) | 分支 2：`DIRECT_CONNECT` 远端 TUI |
| 40 | `_pendingSSH` | [`src/main.tsx:3193`](../../../claude-code-main/src/main.tsx#L3193) | 分支 3：`SSH_REMOTE` 远端会话 |
| 41 | `_pendingAssistantChat` | [`src/main.tsx:3259`](../../../claude-code-main/src/main.tsx#L3259) | 分支 4：`KAIROS` 助理会话 |
| 42 | `options.resume` | [`src/main.tsx:3355`](../../../claude-code-main/src/main.tsx#L3355) | 分支 5：resume / fromPr / teleport / remote 复合条件 |
| 43 | `launchRepl` | [`src/main.tsx:3798`](../../../claude-code-main/src/main.tsx#L3798) | 默认分支：唯一不带恢复数据的一次调用 |
| 44 | `launchRepl` | [`src/replLauncher.tsx:12`](../../../claude-code-main/src/replLauncher.tsx#L12) | 流程出口：动态 import App/REPL 后交给 renderAndRun |
| 45 | `renderAndRun` | [`src/interactiveHelpers.tsx:98`](../../../claude-code-main/src/interactiveHelpers.tsx#L98) | 首帧点：render → 延迟预取 → 等退出 |
| 46 | `startDeferredPrefetches` | [`src/interactiveHelpers.tsx:100`](../../../claude-code-main/src/interactiveHelpers.tsx#L100) | 首帧之后同步触发延迟预取 |
| 47 | `getRenderContext` | [`src/interactiveHelpers.tsx:299`](../../../claude-code-main/src/interactiveHelpers.tsx#L299) | 组装 renderOptions / fps / stats |
| 48 | `showSetupScreens` | [`src/interactiveHelpers.tsx:104`](../../../claude-code-main/src/interactiveHelpers.tsx#L104) | 信任与 onboarding 的具体实现 |
| 49 | `init` | [`src/entrypoints/init.ts:57`](../../../claude-code-main/src/entrypoints/init.ts#L57) | memoize 包裹的零参数单例初始化 |
| 50 | `setupGracefulShutdown` | [`src/entrypoints/init.ts:87`](../../../claude-code-main/src/entrypoints/init.ts#L87) | 信号处理器注册，也在 init 内 |
| 51 | `registerCleanup` | [`src/entrypoints/init.ts:189`](../../../claude-code-main/src/entrypoints/init.ts#L189) | LSP manager 关闭注册 |
| 52 | `initializeTelemetryAfterTrust` | [`src/entrypoints/init.ts:247`](../../../claude-code-main/src/entrypoints/init.ts#L247) | 信任后遥测，等远程设置（若合格） |
| 53 | `setupGracefulShutdown` | [`src/utils/gracefulShutdown.ts:237`](../../../claude-code-main/src/utils/gracefulShutdown.ts#L237) | memoize 的信号注册器，含 macOS TTY 巡检 |
| 54 | `gracefulShutdown` | [`src/utils/gracefulShutdown.ts:391`](../../../claude-code-main/src/utils/gracefulShutdown.ts#L391) | 清理 + failsafe 定时器 + 退出码 |
| 55 | `registerCleanup` | [`src/utils/cleanupRegistry.ts:14`](../../../claude-code-main/src/utils/cleanupRegistry.ts#L14) | 全局 Set 注册，返回反注册函数 |
| 56 | `runCleanupFunctions` | [`src/utils/cleanupRegistry.ts:23`](../../../claude-code-main/src/utils/cleanupRegistry.ts#L23) | 并发执行全部清理函数 |
| 57 | `setup` | [`src/setup.ts:56`](../../../claude-code-main/src/setup.ts#L56) | cwd / worktree / session / socket 的阶段 |
| 58 | `wrappedRender` | [`src/ink/root.ts:107`](../../../claude-code-main/src/ink/root.ts#L107) | 首帧渲染函数，保留微任务边界 |
| 59 | `createRoot` | [`src/ink/root.ts:129`](../../../claude-code-main/src/ink/root.ts#L129) | 建立 Ink root，不渲染 |
| 60 | `getIsNonInteractiveSession` | [`src/bootstrap/state.ts:1057`](../../../claude-code-main/src/bootstrap/state.ts#L1057) | 全局单例的交互判定读取 |
| 61 | `setClientType` | [`src/bootstrap/state.ts:1073`](../../../claude-code-main/src/bootstrap/state.ts#L1073) | 客户端类型写入全局 STATE |
| 62 | `AppState` | [`src/state/AppStateStore.ts:89`](../../../claude-code-main/src/state/AppStateStore.ts#L89) | REPL 与无头共用的 DeepImmutable 状态形态 |
| 63 | `getDefaultAppState` | [`src/state/AppStateStore.ts:456`](../../../claude-code-main/src/state/AppStateStore.ts#L456) | 无头分支基于它构造 headlessInitialState |
| 64 | `autoConnectIdeFlag` | [`src/main.tsx:3076`](../../../claude-code-main/src/main.tsx#L3076) | `--ide` 的唯一去向：透传给 REPL |
| 65 | `runBridgeLoop` | [`src/bridge/bridgeMain.ts:141`](../../../claude-code-main/src/bridge/bridgeMain.ts#L141) | 桥接主循环，由 BRIDGE_MODE 快速路径进入 |
| 66 | `getGlobalConfig` | [`src/utils/config.ts:1044`](../../../claude-code-main/src/utils/config.ts#L1044) | handoff 至 FLOW-02 的配置读取锚点 |
| 67 | `runHeadless` | [`src/cli/print.ts:455`](../../../claude-code-main/src/cli/print.ts#L455) | handoff 至 FLOW-11 的无头入口 |

## 5. 数据结构与消息形态

**启动期写入的全局单例（`src/bootstrap/state.ts`）**
整个启动链不靠参数传递「我是不是交互式」，而是靠一个模块级 `STATE` 对象。启动期写入的关键字段：`isInteractive`（`setIsInteractive` 在 [`src/main.tsx:812`](../../../claude-code-main/src/main.tsx#L812) 写，`getIsNonInteractiveSession` 在 [`src/bootstrap/state.ts:1057`](../../../claude-code-main/src/bootstrap/state.ts#L1057) 读，注意它是**取反**语义）、`clientType`（[`src/bootstrap/state.ts:1073`](../../../claude-code-main/src/bootstrap/state.ts#L1073)）、`entrypoint`（走 `process.env.CLAUDE_CODE_ENTRYPOINT` 而不是 STATE，见 `initializeEntrypoint`）、`sessionId`、`originalCwd`/`cwd`、`meter`/`meterProvider`（遥测，init 之后才填）、`allowedChannels`/`hasDevChannels`/`sessionTrustAccepted`（信任相关，`showSetupScreens` 里写）。文件顶部有醒目警告 "DO NOT ADD MORE STATE HERE - BE JUDICIOUS WITH GLOBAL STATE"。

**启动期的三种「待办句柄」**
- **Promise 句柄**：`setupPromise`、`commandsPromise`、`agentDefsPromise`、`hooksPromise`、`mcpConfigPromise`、`claudeaiConfigPromise`、`mcpPromise`、`fileDownloadPromise`、`sessionStartHooksPromise`。它们先在 action 前段创建，再在不同时刻 await；`hooksPromise` 会**不 await** 直接交给 REPL（`pendingHookMessages`，[`src/main.tsx:3765`](../../../claude-code-main/src/main.tsx#L3765)）。
- **argv 暂存对象**：`PendingConnect { url, authToken, dangerouslySkipPermissions }`、`PendingSSH { host, cwd, permissionMode, dangerouslySkipPermissions, local, extraCliArgs }`、`PendingAssistantChat { sessionId, discover }`。它们由 `main()` 的 argv 重写填充，由 action 的分支消费——这是「Commander 之前解析、Commander 之后使用」的桥梁。
- **模块级只发一次的预取记录**：MDM 的 `rawReadPromise: Promise<RawReadResult> | null`（`{plistStdouts, hklmStdout, hkcuStdout}`）、keychain 的 `prefetchPromise` 与 `legacyApiKeyPrefetch: { stdout: string | null } | null`。注意 `null` 与 `{stdout: null}` 被刻意区分：「未开始」vs「已完成但没取到」。

**Commander 层的数据形态**
`run()` 的返回类型是 `Promise<CommanderCommand>`（`@commander-js/extra-typings`），所有 `.option()` 的类型是**链式累积**出来的，因此 `preAction` 里 `thisCommand.opts()` 在钩子注册时点是 `{}`，必须用 `thisCommand.getOptionValue('pluginDir')` 这种运行时读取并配 `Array.isArray` 守卫（注释明确解释了 gh-33508 这个坑）。`main()` 里 `await run()` 的返回值只用于 profiling 收尾，不再参与控制流。

**UI 侧数据形态**
`launchRepl` 的签名是三段式：`root: Root`（Ink 实例句柄，只有 `render` / `unmount` / `waitUntilExit` 三个方法）、`appProps: AppWrapperProps { getFpsMetrics, stats?, initialState }`、`replProps: REPLProps`（从 `src/screens/REPL.tsx` 的类型导入，启动期用 `sessionConfig` 展开 + 分支特有的 `initialMessages` / `initialFileHistorySnapshots` / `directConnectConfig` 等拼出来）。`initialState` 是 `AppState`（[`src/state/AppStateStore.ts:89`](../../../claude-code-main/src/state/AppStateStore.ts#L89)，`DeepImmutable` 包装），无头分支则用 `getDefaultAppState()`（[`src/state/AppStateStore.ts:456`](../../../claude-code-main/src/state/AppStateStore.ts#L456)）打底再覆盖 `mcp` / `toolPermissionContext` / `effortValue` / `fastMode` / `advisorModel` / `kairosEnabled`。

**打点数据的消费形态**
`profileCheckpoint` 只做 `perf.mark(name)`（详细模式再 push 一次 `process.memoryUsage()`）。消费端是 `PHASE_DEFINITIONS`（[`src/utils/startupProfiler.ts:49`](../../../claude-code-main/src/utils/startupProfiler.ts#L49)）的四个 `[start, end]` 对：`import_time`（`cli_entry` → `main_tsx_imports_loaded`）、`init_time`（`init_function_start` → `init_function_end`）、`settings_time`（`eagerLoadSettings_start` → `eagerLoadSettings_end`）、`total_time`（`cli_entry` → `main_after_run`）。`profileReport()` 在 `run()` 尾部调用，只有 `CLAUDE_CODE_PROFILE_STARTUP=1` 才输出完整报告。

## 6. 与其他流程的衔接

**H-BOOT-TO-CONFIG（→ FLOW-02）**
配置/认证在启动期被读**两次**：第一次在 `eagerLoadSettings()`（[`src/main.tsx:852`](../../../claude-code-main/src/main.tsx#L852)），只解析 `--settings` / `--setting-sources` 两个 flag 并 `resetSettingsCache()`；第二次在 `init()` 里的 `applySafeConfigEnvironmentVariables()`，此时必须已经 `await Promise.all([ensureMdmSettingsLoaded(), ensureKeychainPrefetchCompleted()])`（[`src/main.tsx:914`](../../../claude-code-main/src/main.tsx#L914)），否则 keychain 会退化成同步 `execSync`（~65ms）。交给 FLOW-02 的实测锚点是 `getGlobalConfig`（[`src/utils/config.ts:1044`](../../../claude-code-main/src/utils/config.ts#L1044)）。本流程**不展开**：settings 多来源优先级、`applyConfigEnvironmentVariables` 的全量注入时机（无头在 action 内、交互在信任之后）、OAuth 与 API key 的解析细节。

**H-BOOT-TO-LOOP（→ FLOW-03）**
流程出口是 `launchRepl`（[`src/replLauncher.tsx:12`](../../../claude-code-main/src/replLauncher.tsx#L12)）。到这一步，一切「启动期决定」都已固化进 `initialState` / `replProps`：交互判定（`setIsInteractive`）、客户端类型、权限模式、模型、effort/fastMode、MCP 预取出来的 clients/tools/commands、以及尚未 resolve 的 `pendingHookMessages`。FLOW-03 从用户提交第一条输入进入 `query()`（[`src/query.ts:219`](../../../claude-code-main/src/query.ts#L219)）。

**H-BOOT-TO-UI（→ FLOW-09）**
Ink 根实例在 `createRoot`（[`src/ink/root.ts:129`](../../../claude-code-main/src/ink/root.ts#L129)）建立，真正的首帧函数是 `wrappedRender`（[`src/ink/root.ts:107`](../../../claude-code-main/src/ink/root.ts#L107)）——它先 `await Promise.resolve()` 保留微任务边界，再同步渲染。`Root` 只暴露 `render`/`unmount`/`waitUntilExit`，启动链在把它交出去之前只用 `render` 渲染过对话框（`showSetupDialog` → `root.render`）。FLOW-09 从这里接手组件树、焦点、输入法与静态输出。

**H-BOOT-TO-FRONTEND（→ FLOW-11）**
两条出口。无头：`void runHeadless(...)`（[`src/main.tsx:2829`](../../../claude-code-main/src/main.tsx#L2829)）→ `runHeadless`（[`src/cli/print.ts:455`](../../../claude-code-main/src/cli/print.ts#L455)），消息形态由 `--output-format`（text/json/stream-json）与 `--input-format` 决定，本流程只负责在此之前把 `headlessStore`、`tools`、`commandsHeadless`、`sdkMcpConfigs`、`agentDefinitions.activeAgents` 准备好并把 `sessionStartHooksPromise` 递下去。桥接：`claude remote-control` 由 [`src/entrypoints/cli.tsx:112`](../../../claude-code-main/src/entrypoints/cli.tsx#L112) 的 `BRIDGE_MODE` 快速路径直接进入 `runBridgeLoop`（[`src/bridge/bridgeMain.ts:141`](../../../claude-code-main/src/bridge/bridgeMain.ts#L141)），**不经过 main.tsx**。

## 7. open_questions

1. **Q1 模块求值顺序**：[`src/main.tsx:1-8`](../../../claude-code-main/src/main.tsx#L1-L8) 声称三个副作用必须在其它 import 之前。按 ESM 规范 import 声明先于模块体求值，若如此则 `startMdmRawRead()`/`startKeychainPrefetch()` 实际发生在全部 import 之后，注释里的「与剩余 ~135ms 的 import 并行」不成立。Bun 的打包/加载是否特殊处理，本树无构建产物、无 bunfig、不可运行，无法判定。
2. **Q2 耗时口径**：`~135ms`（imports）、`~65ms`（keychain 串行，拆成 32ms + 33ms）、`~58ms`（execa→human-signals→cross-spawn 模块初始化）、`~28ms`（setup，其中 ~20ms 是 socket bind）、`~65ms`（子命令注册）、`~500ms`（SessionStart hooks）、p99 `76s`（claude.ai 连接）全部是作者注释口径，无复现环境。
3. **Q3 IDE 桥接分支缺失**：契约把「IDE 桥接」列为启动互斥分支，但本树未发现以 IDE 为条件的顶层启动分支。`--ide` 只是 `autoConnectIdeFlag`（[`src/main.tsx:3076`](../../../claude-code-main/src/main.tsx#L3076)）透传给 REPL；进程级桥接是 `remote-control`（[`src/entrypoints/cli.tsx:112`](../../../claude-code-main/src/entrypoints/cli.tsx#L112)）。是否存在未收录的 IDE 专用入口未知。
4. **Q4 init 失败重试**：`init` 由 memoize 缓存 Promise，首个调用 reject 后后续拿到同一 rejection，不会重试。是否有调用方依赖重试语义无法确认。
5. **Q5 print 早退与子命令组合**：`isPrintMode && !isCcUrl` 时提前 parseAsync 并 return（[`src/main.tsx:3887`](../../../claude-code-main/src/main.tsx#L3887)），跳过 ~52 个子命令注册。`claude -p mcp list` 这类组合的实际行为未验证。
6. **Q6 feature 编译期全貌**：本树只见 `feature('X')` 的源码分支，无法知道任一发布构建实际开启哪些 flag，因此「某步骤是否存在于用户二进制中」不可判定。启动路径涉及的 flag 至少有：`KAIROS`、`KAIROS_BRIEF`、`KAIROS_CHANNELS`、`PROACTIVE`、`DIRECT_CONNECT`、`SSH_REMOTE`、`LODESTONE`、`BRIDGE_MODE`、`COORDINATOR_MODE`、`TRANSCRIPT_CLASSIFIER`、`UDS_INBOX`、`UPLOAD_USER_SETTINGS`、`CCR_MIRROR`、`BG_SESSIONS`、`AGENT_MEMORY_SNAPSHOT`、`CHICAGO_MCP`、`HARD_FAIL`、`DUMP_SYSTEM_PROMPT`、`DAEMON`、`TEMPLATES`、`BYOC_ENVIRONMENT_RUNNER`、`SELF_HOSTED_RUNNER`、`ABLATION_BASELINE`，以及只在 `src/setup.ts` 出现的 `CONTEXT_COLLAPSE`、`COMMIT_ATTRIBUTION`、`TEAMMEM`。
7. **Q7 main_after_run 重复打点**：`run()` 尾部与 `main()` 尾部各打一次 `main_after_run`（[`src/main.tsx:855`](../../../claude-code-main/src/main.tsx#L855) / [`src/main.tsx:4508`](../../../claude-code-main/src/main.tsx#L4508)），`total_time` 取到哪个取决于 `perf.getEntriesByType('mark')` 遇到重名时的顺序，未验证。
8. **Q8 进程入口**：源码树无 `package.json`，`void main()`（[`src/entrypoints/cli.tsx:302`](../../../claude-code-main/src/entrypoints/cli.tsx#L302)）与构建产物的 bin 入口之间是否还有 wrapper（如 shebang 脚本或 native 启动器）未知。

### 附：启动时间线

| 阶段 | 入口符号 | 位置 | 是否并行 | 是否可延迟 |
| --- | --- | --- | --- | --- |
| 进程引导与快速路由 | `main` | [`src/entrypoints/cli.tsx:33`](../../../claude-code-main/src/entrypoints/cli.tsx#L33) | 否 | 否（`--version` 例外） |
| 打 `cli_entry` | `profileCheckpoint` | [`src/entrypoints/cli.tsx:48`](../../../claude-code-main/src/entrypoints/cli.tsx#L48) | 否 | 否 |
| 提前输入捕获 | `startCapturingEarlyInput` | [`src/entrypoints/cli.tsx:291`](../../../claude-code-main/src/entrypoints/cli.tsx#L291) | 是（与 main.js import） | 否 |
| main.tsx 模块求值 | `main` | [`src/main.tsx:585`](../../../claude-code-main/src/main.tsx#L585) | 否 | 否 |
| MDM 子进程预取 | `startMdmRawRead` | [`src/main.tsx:16`](../../../claude-code-main/src/main.tsx#L16) | 是（设计意图，见 Q1） | 否（init 前必须就绪） |
| keychain 双读预取 | `startKeychainPrefetch` | [`src/main.tsx:20`](../../../claude-code-main/src/main.tsx#L20) | 是（两条 keychain 之间也并行） | 否（init 前必须就绪） |
| 模式与客户端判定 | `isNonInteractive` | [`src/main.tsx:803`](../../../claude-code-main/src/main.tsx#L803) | 否 | 否 |
| settings 早读 | `eagerLoadSettings` | [`src/main.tsx:852`](../../../claude-code-main/src/main.tsx#L852) | 否 | 否 |
| Commander 组装 | `program.name` | [`src/main.tsx:968`](../../../claude-code-main/src/main.tsx#L968) | 否（纯内存） | 否 |
| preAction 汇合 | `preAction` | [`src/main.tsx:907`](../../../claude-code-main/src/main.tsx#L907) | 否（等待模块期子进程） | 否 |
| init | `init` | [`src/main.tsx:916`](../../../claude-code-main/src/main.tsx#L916) | 否 | 否 |
| 同步迁移 | `runMigrations` | [`src/main.tsx:950`](../../../claude-code-main/src/main.tsx#L950) | 否 | 否 |
| 默认 action 起点 | `profileCheckpoint` | [`src/main.tsx:1007`](../../../claude-code-main/src/main.tsx#L1007) | 否 | 否 |
| MCP 配置读取 | `mcpConfigPromise` | [`src/main.tsx:1809`](../../../claude-code-main/src/main.tsx#L1809) | 是 | 是（等用到才 await） |
| setup() | `setup` | [`src/main.tsx:1927`](../../../claude-code-main/src/main.tsx#L1927) | 是（与 commands/agents） | 否（cwd 依赖） |
| 信任 / onboarding | `showSetupScreens` | [`src/main.tsx:2241`](../../../claude-code-main/src/main.tsx#L2241) | 否（阻塞等人） | 否 |
| Ink root | `createRoot` | [`src/main.tsx:2229`](../../../claude-code-main/src/main.tsx#L2229) | 否 | 否 |
| 启动计时 | `tengu_timer` | [`src/main.tsx:2235`](../../../claude-code-main/src/main.tsx#L2235) | 否 | 否 |
| 无头分支 | `runHeadless` | [`src/main.tsx:2829`](../../../claude-code-main/src/main.tsx#L2829) | 否 | 否 |
| 交互分支 | `launchRepl` | [`src/main.tsx:3798`](../../../claude-code-main/src/main.tsx#L3798) | 否 | 否 |
| 首帧 | `renderAndRun` | [`src/interactiveHelpers.tsx:98`](../../../claude-code-main/src/interactiveHelpers.tsx#L98) | 否 | 否 |
| 延迟预取 | `startDeferredPrefetches` | [`src/interactiveHelpers.tsx:100`](../../../claude-code-main/src/interactiveHelpers.tsx#L100) | 是（全部 fire-and-forget） | 是（设计上就是延迟） |
| 等待退出 | `gracefulShutdown` | [`src/interactiveHelpers.tsx:102`](../../../claude-code-main/src/interactiveHelpers.tsx#L102) | 否 | 否 |
