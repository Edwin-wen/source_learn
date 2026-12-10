---
doc_id: FLOW-13
title: 权限、审批与沙箱
owner: flow-security
status: done
confidence: high
source_root: /home/edwin/SourceCode/deepseek-harness
source_rev: da0d984253
scope_in: ["PermissionPresetService 权限预设", "ApprovalService 人工审批", "工具管道关卡顺序", "SandboxProvider 各后端与 SandboxPolicyService", "文件写根与工作目录", "凭据与鉴权", "远程访问策略", "loud-failure 落点"]
scope_out: ["seam 全景(FLOW-08)", "工具管道主体(FLOW-06)"]
entry_anchor: "`PermissionPresetService` @ `packages/interaction/permission-presets/src/index.ts:198`"
exit_anchor: "`SandboxProvider` @ `packages/sandbox/sandbox/src/index.ts:209`"
handoff:
  - peer: FLOW-06
    direction: in
    anchor_id: "H-TOOL-TO-APPROVAL"
    from: "工具执行前的审批与权限预设关卡"
    to: "`ApprovalService` @ `packages/interaction/user-approval/src/index.ts:168`"
  - peer: FLOW-08
    direction: in
    anchor_id: "H-SEAM-TO-SANDBOX"
    from: "缝的消费者在 spawn 前包一层沙箱策略"
    to: "`SandboxProvider` @ `packages/sandbox/sandbox/src/index.ts:209`"
unverifiable:
  - "运行时行为（本树无 node_modules、无构建产物，pnpm 未安装，不可执行）"
  - "Windows ACL 后端的实际 enforcement='partial' 边界（需 Windows 主机与 restricted token 运行时）"
  - "各平台 runner 探针（bwrap/landlock/seatbelt/windows-acl）的真实通过结果"
conflicts:
  - claim: "「默认 profile 下审批不可达」——因为全仓只有 experimental 插件在 `tools/pre-execute` 返回 `{ kind: 'ask' }`"
    doc: ".agents/notes/implemented/feature/2026-07-06-approval-seam.md:13"
    code: "`approveEscalation` @ `packages/sandbox/sandbox/src/escalation.ts:223`"
    resolution: "前半句成立，结论不成立。`{ kind:'ask' }` 的生产者确实只有 `hooks-claude-code` 与 `auto-review` 两个 experimental 包（全仓 grep `kind: 'ask'` 仅命中这两处加 `PreToolDecision` 类型声明）；shipped 的两个 `tools/pre-execute` listener（`tool-jobs`、`workspace-changes`）都只 `next()`。但 `ApprovalService` 有第二条入口，完全绕过 `tools/pre-execute`：`approveEscalation()` 在工具 **body 内部**直接调 `approval.approver.request()`（escalation.ts:249），而它的调用方是五个 shipped 位置——`approveBashEscalation`（tool-bash/src/index.ts:299）、pwsh 同构（tool-pwsh/src/index.ts:290）、`FsSandboxController.approvedMode`（tool-fs/src/sandbox.ts:131）、PTC `run_code`（tool-registry-ptc/src/ptc.ts:399）、`plugin_manager`（plugin-manager/src/tools.ts:107）。base bundle 默认为 `workspace-write` + `ask`（cordis.patch.yml:262 与 :278），此时模型一次 `bash` + `sandbox_permissions: 'danger-full-access'` 就会走到 `ApprovalService.request`。因此「默认 profile 下审批不可达」应更正为「默认 profile 下**工具管道 ask 关卡**不可达（只有沙箱越权关卡可达）」。"
  - claim: "`ctx.approval.effectivePolicy(session)` 是消费者读取当前策略的公开方法"
    doc: "docs/subsystems/approval.md:33"
    code: "`effectivePolicy` @ `packages/interaction/user-approval/src/index.ts:271`"
    resolution: "以代码为准：`effectivePolicy()` 声明为 `private`（index.ts:271），消费者无法调用。公开读面只有 `overrideOf(session)`（index.ts:280，只回 session 覆盖、不含部署默认）。文档这句把内部实现当成了公共 API；实际读取「生效策略」需要自己按 `overrideOf() ?? config.policy ?? 'ask'` 复算（`PermissionPresetService.derive()` 就是这么做的，permission-presets/src/index.ts:443）。"
  - claim: "审批只有一次性授权，UI 也没有「始终允许」入口"
    doc: "packages/interaction/user-approval/README.md:157"
    code: "`ApprovalCardInput` @ `packages/client/ui-approval/src/client/contract/slots.ts:206`"
    resolution: "README 的「Only one-shot grants exist」在服务层成立（`ApprovalOutcome` 无 `allow-always`，types.ts:32）。但客户端已带 `allowAlways` 文案（client/ui-approval/src/client/locales.ts:11）与 `onAlways` 可选回调（slots.ts:236、ApprovalCard.tsx:94），唯一的生产渲染者 `ApprovalPanel` 从不传 `onAlways`（ApprovalPanel.tsx:12-19），所以「始终允许」按钮在当前组合下永不出现。结论：一次性授权是**唯一被装配的策略**，但客户端预留了持久授权位；两者不矛盾，只是文档把「未装配」写成了「不存在」。"
open_questions:
  - "CLI（非 Web、非 ACP、非 SDK）没有终端 `approval/request` answerer。全仓 `approval/request` 监听者只有三处：`answerApproval`（client/ui-approval/src/client/index.ts:107，浏览器）、ACP 桥（acp/src/index.ts:158，机器策略）、SDK server（sdk/server/src/server.ts:180）。`packages/bundle/headless` 明确无通道，那么 `dsh --profile headless` 之外的纯终端交互形态是否存在第四种 answerer 未查实；若不存在，终端用户遇到越权重试只会看到 `APPROVAL_UNAVAILABLE`。"
  - "`onAlways`/`allowAlways` 的持久授权是否有后续落地计划未查实。`ApprovalOutcome` 是封闭四值 union（types.ts:32），加第五值会同时改动 SDK 协议（sdk/protocol/src/types.ts:242）与持久化校验（session-format-v0-to-v1/src/payload-validation.ts:41），本树内没有任何为此预留的迁移或版本位。"
  - "`sandbox-ssh` 的远端 confinement 事实（`ConfinedArgv.denialSignatures`、`runnerFailureRules`）由远端 helper 用 zod 校验后回传（ssh/src/helper.ts:156-158、sandbox-ssh/src/index.ts:16），本树不可验证远端返回的签名是否与本地 backend 同源；跨机策略一致性只能靠 `remoteSandboxPolicy` 的字段裁剪保证。"
---

# 权限、审批与沙箱（FLOW-13）

## 1. 一句话总览

一次 `bash` 调用要穿过**两道彼此独立的授权关卡**：第一道在工具管道里（`tools/pre-execute` → 可选 `ask` → `ApprovalService.request` → `guards`），第二道在工具 **body 内部**（`approveEscalation` 遇到严格更宽的 `sandbox_permissions` 时自己再问一次 `ctx.approval`），两道之后才轮到 `SandboxPolicyService.resolve()` 把「模式 + 工作目录写根」解析成一份**逐调用携带**的 `SandboxExecutionPolicy`，交给 `SandboxProvider.confine()` 把 `['bash','-c',command]` 包成 `[runner, ...profile, '--', 'bash','-c',command]`；`PermissionPresetService` 自己**不执行任何策略**，它只是把 `sandbox/mode` 与 `approval/policy` 两个旋钮写成两次 session 事件，执行面和提示面各自去读它们的 fold。

## 2. 关卡顺序图

```mermaid
flowchart TD
  A["模型 tool_call"] --> B["createExecution<br/>source.reject 拒绝"]
  B -->|refused| Z1["final-result<br/>不做 pre-execute / 不审计"]
  B -->|ready| C["tools/pre-execute waterfall<br/>pipeline.ts:314"]
  C --> D{"gate.kind"}
  D -->|"deny / cancel"| Z2["post-result<br/>tool/result isError"]
  D -->|allow| G
  D -->|ask| E["serviceAsk → ApprovalService.request<br/>pipeline.ts:568 / 585"]
  E --> F{"ApprovalPolicy"}
  F -->|never| Z3["rejected 确定性地<br/>不派发任何 answerer"]
  F -->|ask| F2["approval/request waterfall<br/>ui-approval / acp / sdk-server"]
  F2 -->|allowed-once| G["checkGuards<br/>pipeline.ts:328"]
  F2 -->|"rejected / cancelled / unavailable"| Z4["approval/denied<br/>ApprovalError + APPROVAL_*"]
  G -->|deny| Z5["post-result<br/>tool/result isError"]
  G -->|ok| H["tools/execute waterfall<br/>pipeline.ts:426"]
  H --> I["tool body: bash execute<br/>tool-bash/index.ts:601"]
  I --> J["validateBashArgs + approveEscalation<br/>tool-bash/index.ts:605 / 606"]
  J -->|"严格更宽模式"| K["approval.request 第二次<br/>escalation.ts:249"]
  J -->|否| L["sandboxPolicy.resolve<br/>sandbox-policy/index.ts:212"]
  K -->|allowed-once| L
  K -->|"rejected / cancelled / unavailable"| Z6["SandboxEscalationError<br/>body 不执行"]
  L --> M["ctx.shell.execute → SandboxBashExecutor.execute<br/>bash-sandbox/index.ts:89"]
  M --> N["SandboxProvider.confine<br/>sandbox/index.ts:227"]
  N --> O["LocalSandboxProvider.confine<br/>sandbox-local/index.ts:344"]
  O --> P["runner + profile + '--' + 原 argv<br/>sandbox-local/index.ts:358"]
  P --> Q["spawn → 结果分类<br/>denied / runnerFailed"]
  Q --> R["tools/post-execute → tools/result<br/>pipeline.ts:622 / 544"]
  R --> S["tool/result session 事件<br/>batch.ts:256"]
```

**图里两个关键点的顺序不是靠 listener 注册顺序保证的**：

- `ask` 关卡与 `guards` 的先后由 [`pipeline.ts:328`](../../../deepseek-harness/packages/core/tools/src/pipeline.ts#L328) 这一行三元表达式固定：`decision.kind === 'allow' ? this.tools.checkGuards(exec) : decision`。只有最终 `allow` 才跑 guards，所以 approval 拒绝永远不会被 guard 的 reason 覆盖。
- `tools/pre-execute` 的 `ask` 与 `approval/request` 的派发先后由 `decide()` 内部固定：`never` 在 dispatch **之前**返回（[user-approval/src/index.ts:302](../../../deepseek-harness/packages/interaction/user-approval/src/index.ts#L302)），因此即使有 `prepend: true` 的 answerer 后注册，也无法越过 `never`。

### 2.1 关卡顺序表（拦截位置 / 拒绝后的事件 / 用户可见提示来源）

| # | 关卡 | 拦截发生的位置锚点 | 拒绝后的事件 | 用户可见提示来源 |
|---|------|------------------|------------|----------------|
| 1 | 注册面拒绝（无可执行定义、程序绑定） | `createExecution` @ [`packages/core/tools/src/pipeline.ts:182`](../../../deepseek-harness/packages/core/tools/src/pipeline.ts#L182) | 只有 `tool/result`；**无** `approval/*`、无 `tools/pre-execute` | 模型侧 tool 错误文本；UI 走普通错误卡 |
| 2 | `tools/pre-execute` 策略 | `tools/pre-execute` @ [`packages/core/tools/src/events.ts:18`](../../../deepseek-harness/packages/core/tools/src/events.ts#L18) | `tool/result`（isError，带 `error.info` 若给出） | 由返回 deny 的插件自己的 reason |
| 3 | `ask` → 审批服务 | `serviceAsk` @ [`packages/core/tools/src/pipeline.ts:568`](../../../deepseek-harness/packages/core/tools/src/pipeline.ts#L568) | `approval/asked` + `approval/decided` 成对落账 | 审批卡：`ApprovalPanel` @ [`packages/client/ui-approval/src/client/ApprovalPanel.tsx:9`](../../../deepseek-harness/packages/client/ui-approval/src/client/ApprovalPanel.tsx#L9) |
| 4 | 会话策略 `never` | `decide` @ [`packages/interaction/user-approval/src/index.ts:294`](../../../deepseek-harness/packages/interaction/user-approval/src/index.ts#L294) | 同上（`outcome: 'rejected'`），不派发 answerer | 模型侧只看到拒绝结果；策略文本来自 `NEVER_SENTENCE` @ [`packages/interaction/user-approval/src/index.ts:75`](../../../deepseek-harness/packages/interaction/user-approval/src/index.ts#L75) |
| 5 | answerer 链 | `approval/request` @ [`packages/interaction/user-approval/src/types.ts:87`](../../../deepseek-harness/packages/interaction/user-approval/src/types.ts#L87) | `approval/decided` 四值之一 | 浏览器：`answerApproval` @ [`packages/client/ui-approval/src/client/index.ts:38`](../../../deepseek-harness/packages/client/ui-approval/src/client/index.ts#L38)；ACP：机器策略；无 answerer → `unavailable` |
| 6 | `guards`（单调） | `checkGuards` @ [`packages/core/tools/src/index.ts:592`](../../../deepseek-harness/packages/core/tools/src/index.ts#L592) | `tool/result` isError | guard 自己的 reason |
| 7 | 沙箱越权（body 内） | `approveEscalation` @ [`packages/sandbox/sandbox/src/escalation.ts:223`](../../../deepseek-harness/packages/sandbox/sandbox/src/escalation.ts#L223) | 第二次 `approval/asked`/`approval/decided`，随后抛 `SandboxEscalationError` | 审批卡标题来自 `escalationDisplayReason` @ [`packages/sandbox/sandbox/src/locales.ts:68`](../../../deepseek-harness/packages/sandbox/sandbox/src/locales.ts#L68) |
| 8 | 沙箱文件效果 | `confine` @ [`packages/sandbox/sandbox/src/index.ts:227`](../../../deepseek-harness/packages/sandbox/sandbox/src/index.ts#L227) | 进程跑完，`result.sandbox.denied` 为真 | `[sandbox: file access denied under <mode> mode]` @ [packages/sandbox/sandbox/src/escalation.ts:108](../../../deepseek-harness/packages/sandbox/sandbox/src/escalation.ts#L108) |
| 9 | 文件工具写栅栏（不 spawn） | `checkedTarget` @ [`packages/fs/fs-sandbox/src/index.ts:177`](../../../deepseek-harness/packages/fs/fs-sandbox/src/index.ts#L177) | `FsError` `FS_SANDBOX_DENIED`，工具层映射成同一 marker | 同上 + `escalationHintMarker` @ [`packages/sandbox/sandbox/src/escalation.ts:121`](../../../deepseek-harness/packages/sandbox/sandbox/src/escalation.ts#L121) |
| 10 | runner 自身失败 | `classifyRunnerFailure` @ [`packages/sandbox/sandbox/src/diagnostics.ts:65`](../../../deepseek-harness/packages/sandbox/sandbox/src/diagnostics.ts#L65) | 抛 `SandboxUnavailableError`（`SANDBOX_UNAVAILABLE`） | `[sandbox: the sandbox runner itself failed under X mode — the command did not run…]` @ [packages/shell/tool-bash/src/render.ts:109](../../../deepseek-harness/packages/shell/tool-bash/src/render.ts#L109) |

## 3. 分阶段正文

### 3.1 权限预设：策略的**记录面**，不是执行面

**做什么。** `PermissionPresetService` 把一个 `PresetSpec`（`sandbox` 模式 + `approval` 策略）展开成两次独立的 session 事件写入。写入路径有三条，全部收敛到私有 `apply()`：

1. `/permission` 命令（`@deepseek-ai/dsh-permission-presets`），handler 在 `apply` 同名文件 :287，approval 一侧走 `ctx.approval.setPolicy(agent, policy)`（:296，因此会额外产生一条模型可见的切换通知）。
2. `permissionPresets/set` Remote（`setPreset` @ :348），approval 一侧直接 `setApprovalPolicy(session, policy)`（:350），**不**产生切换通知。
3. 程序内 `set(session, name)`（:491），同样走 `setApprovalPolicy`。

`apply()` 的语义是「记录意图，再写变化的旋钮」：先 `resolve(name)`，Auto 预设额外跑一次同步准入 `autoAdmit?.()`，然后**只在有效值与目标不一致时**才 append `permission/preset`（:509）并调用 `setSandboxMode` / `setApprovalPolicy`（:502-507）。

**为什么这么设计。** 单一写入点 + 只写变化量，使 replay 能从日志重建「用户选了什么」而不需要旁路状态；而 `permission/preset` 事件本身**不进模型 transcript**，它的存在只为在「两个预设共享同一 bundle」时保留用户意图（`current()` 的 tie-break，:445-448）。模块头注释把这条理由写死了：preset 层「owns no execution policy」，执行面与提示面各自读旋钮 fold（[permission-presets/src/index.ts:2-12](../../../deepseek-harness/packages/interaction/permission-presets/src/index.ts#L2-L12)）。

**常见误解。** 「把 preset 设成 `workspace-write` 就等于沙箱生效」。不成立——preset 只写事件；真正决定一次调用跑在什么模式下的是 `SandboxPolicyService.resolve()` 的优先级：`request.mode`（已批准的越权）> 会话最后一次 `sandbox/mode` > 部署默认（[sandbox-policy/index.ts:212-228](../../../deepseek-harness/packages/sandbox/sandbox-policy/src/index.ts#L212-L228)）。另一条误解是「`ask` 预设会让工具变安全」：`approval: 'ask'` 只是**不阻止** ask 被派发，它本身不产生任何 ask（见 §3.2）。

### 3.2 人工审批：谁是策略、谁是执行

**做什么。** `ApprovalService` 拥有机制，不拥有策略。`request()`（[user-approval/src/index.ts:243](../../../deepseek-harness/packages/interaction/user-approval/src/index.ts#L243)）依次做四件事：校验当前 turn 是否打开（:245，未打开直接抛，避免 `approval/asked`/`approval/decided` 这对审计事件落在 turn 之外成为 reload 时的「崩溃尾巴」）、append `approval/asked`（:253）、调 `decide()` 得到结果、append `approval/decided`（:260）。

`decide()`（:294）是真正的分流点，顺序有严格语义：

```ts
if (signal?.aborted) return 'cancelled'                    // :296
if (this.effectivePolicy(session) === 'never') return 'rejected'  // :302
const answer = Promise.resolve().then(() => this.ctx.waterfall(
  scopeTarget(req.agent, req.agent), 'approval/request', req,
  () => Promise.resolve<ApprovalOutcome>('unavailable'),   // :307-311
)).then(outcome => OUTCOMES.includes(outcome) ? outcome : 'unavailable',
        () => 'unavailable')                                // :315-318
```

四层防御都在同一处：abort 优先于策略；`never` 优先于任何 listener（注释 :298-301 明说 `prepend:true` 也越不过）；**非词表返回值被归一成 `unavailable`**；**抛异常的 answerer 被吞成 `unavailable`**（fail closed，而不是让调用方的 tool call 变成 open）。

**谁是策略、谁是执行。** 策略 = `ApprovalPolicy`（`'ask' | 'never'`，:69）加上 answerer 链；执行 = 消费者自己的映射。消费者只有两个：

- `serviceAsk`（[pipeline.ts:568](../../../deepseek-harness/packages/core/tools/src/pipeline.ts#L568)）把四值映射成 `allow` 或三种带 `APPROVAL_*` code 的 deny（:594-605），并由 `approvalDenial`（:799）统一包成 `{ kind:'deny', info:{ name:'ApprovalError', code } }`。
- `approveEscalation`（[escalation.ts:223](../../../deepseek-harness/packages/sandbox/sandbox/src/escalation.ts#L223)）把四值映射成「更宽模式」或 `SandboxEscalationError`，四种 code 见 :33。

**自动批准的条件在哪个函数判断？** 没有「自动批准」。只有两条确定性的**自动拒绝**：`never` → `rejected`（:302），以及 `signal` 已中止 → `cancelled`（:296）。唯一的「不问就通过」在沙箱越权侧，且**不是审批服务的职责**：`approveEscalation` 在请求模式**不严格更宽**时直接返回当前模式、根本不发问（[escalation.ts:225](../../../deepseek-harness/packages/sandbox/sandbox/src/escalation.ts#L225)）。这是纵深防御的单调性检查——沙箱永不收窄，也永不为「不比现在更宽」的请求打扰用户。

**常见误解。** 「`allowed-once` 是一次会话内的授权」。不是：`approval/decided` 只记录这**一次**请求的结果，服务不存任何 grant 状态；README 的 Known Limitations 明确「Only one-shot grants exist」，且「Pending approvals are process-local」。另一条：「`ask` 策略下没有 answerer 会抛错」。不会——fallback 返回 `unavailable`（:310），消费者把它变成 deny。

### 3.3 工具管道里的关卡顺序（必答 1）

**一次 bash 调用要过几道关卡、顺序如何。** 默认 profile 下，纯 `bash`（不带 `sandbox_permissions`）走 6 道；带越权重试走 7 道：

1. **注册面拒绝** `createExecution`（[pipeline.ts:182](../../../deepseek-harness/packages/core/tools/src/pipeline.ts#L182)）。`source.reject?` 命中即结算成 `final-result`，**不经过** `tools/pre-execute`、approval、guards（:199、:265-268）。
2. **`tools/pre-execute` waterfall**（[pipeline.ts:314-317](../../../deepseek-harness/packages/core/tools/src/pipeline.ts#L314-L317)），默认 `allow`。
3. **`ask` 关卡**（[pipeline.ts:318-319](../../../deepseek-harness/packages/core/tools/src/pipeline.ts#L318-L319)），只在 gate 为 `ask` 时进入 `serviceAsk`。
4. **会话策略闸门**（user-approval:296/302），在 `decide()` 内，位于任何 answerer 之前。
5. **`guards`**（[pipeline.ts:328](../../../deepseek-harness/packages/core/tools/src/pipeline.ts#L328)），同步 for 循环，单调（只能收窄）。
6. **`tools/execute` waterfall**（[pipeline.ts:426](../../../deepseek-harness/packages/core/tools/src/pipeline.ts#L426)）→ body。
7. **沙箱越权**（body 内，tool-bash:606 → escalation:223）→ **第二次** `approval.request`。

**顺序在哪一行被固定。** 三点各一行，缺一不可：

- [`pipeline.ts:318`](../../../deepseek-harness/packages/core/tools/src/pipeline.ts#L318)：`const askResolution = gate.kind === 'ask' ? await this.serviceAsk(exec, gate) : { decision: gate, approvalCancelled: false }` —— 把「ask 必须先解析成 allow/deny」写进 `prepare()` 的同步流程，而不是再开一层 waterfall。
- [`pipeline.ts:328`](../../../deepseek-harness/packages/core/tools/src/pipeline.ts#L328)：`const denial = decision.kind === 'allow' ? this.tools.checkGuards(exec) : decision` —— 用三元短路把 guards 锁在 approval 之后。
- [`pipeline.ts:315/426`](../../../deepseek-harness/packages/core/tools/src/pipeline.ts#L315)：两处 `ctx.waterfall(carrier, 'tools/pre-execute' | 'tools/execute', …)` —— 决定 pre-execute 在 body 之外、execute 包住 body。

第 7 道关卡与前 6 道**不同层**：它发生在 body 内（`dispatchToolBody` 调 `tool.execute`，[pipeline.ts:394](../../../deepseek-harness/packages/core/tools/src/pipeline.ts#L394)），所以 `guards` 已经跑过、`tools/execute` wrapper 已经在栈上。这条「同一调用被问两次」的结构是有意的：第一道问「这个工具能不能跑」，第二道问「这次能不能放宽文件边界」。

**常见误解。** 「approval 是 `tools/pre-execute` 的一个 listener」。不是——它是一个**普通服务调用**，由管道代码显式调（`this.serviceAsk`，不是 `ctx.emit`）。所以「注册一个 listener 就能改审批行为」不成立，只能改「是否 ask」。反过来，`tools/pre-execute` 的 listener 也**无法**观察审批结果：`PreToolDecision` 里没有 outcome 字段（[contracts.ts:481-485](../../../deepseek-harness/packages/core/tools/src/contracts.ts#L481-L485)）。

### 3.4 审批可达性：Q2 的裁决

这是本次探索要裁决的核心问题，结论分两半。

**第一半（FLOW-06 的观察正确）：shipped 组合里没有任何插件在 `tools/pre-execute` 返回 `{ kind: 'ask' }`。**

全仓 grep `kind: 'ask'` 的命中只有三处：类型声明 `PreToolDecision`（[contracts.ts:485](../../../deepseek-harness/packages/core/tools/src/contracts.ts#L485)）、`hooks-claude-code`（:251）、`auto-review`（:719）。后两者均在 `packages/experimental/`。shipped 的两个 listener——`tool-jobs`（:287，为输出配额记账后 `next()`）与 `workspace-changes`（:183，为 diff 捕获登记 recorder 后 `next()`）——都只 `next()`。`hooks-codex` 只做 deny，不产生 ask（:231-236）。

**第二半（结论必须更正）：审批在默认 profile 下**可达**，路径是沙箱越权，不是 `tools/pre-execute`。**

`approveEscalation()`（[escalation.ts:223](../../../deepseek-harness/packages/sandbox/sandbox/src/escalation.ts#L223)）在请求模式严格更宽时，直接调 `approval.approver.request()`（:249）——**绕开整条工具管道关卡**。它的调用方全是 shipped：

| 调用方 | 位置 | 触发条件 |
|--------|------|---------|
| `approveBashEscalation` | [`packages/shell/tool-bash/src/index.ts:299`](../../../deepseek-harness/packages/shell/tool-bash/src/index.ts#L299) | 模型传 `sandbox_permissions` + `justification` 且严格更宽 |
| pwsh 同构 | [`packages/shell/tool-pwsh/src/index.ts:290`](../../../deepseek-harness/packages/shell/tool-pwsh/src/index.ts#L290) | 同上 |
| `FsSandboxController.approvedMode` | [`packages/fs/tool-fs/src/sandbox.ts:121`](../../../deepseek-harness/packages/fs/tool-fs/src/sandbox.ts#L121) | 写类工具（write/edit/apply_patch）带同样两参数 |
| PTC `run_code` | [`packages/core/tool-registry-ptc/src/ptc.ts:399`](../../../deepseek-harness/packages/core/tool-registry-ptc/src/ptc.ts#L399) | 整段程序申请更宽模式 |
| `plugin_manager` 工具 | `approveEscalation` @ [`packages/boot/plugin-manager/src/tools.ts:107`](../../../deepseek-harness/packages/boot/plugin-manager/src/tools.ts#L107) | **无条件**申请 `danger-full-access`，只要当前模式受限 |

base bundle 的组合让这条路径在默认部署下就活着：`sandbox-policy.mode = DSH_PERMISSION_MODE ?? 'workspace-write'`（[cordis.patch.yml:262](../../../deepseek-harness/packages/bundle/base/cordis.patch.yml#L262)），`approval.policy = …=== 'danger-full-access' ? 'never' : 'ask'`（:278），`bash-sandbox` 挂载（:266）。`tool-bash` 在 `ctx.shell.sandboxMode !== undefined` 时把 `escalationModes` 设为 `ESCALATION_TARGETS`（:280），并因此把 `sandbox_permissions`/`justification` 写进工具 schema（:511-515）。于是「workspace-write 会话里一次申请 `danger-full-access` 的 bash」必然走到 `ApprovalService.request`。

**`permission-presets` 的 `policy='ask'` 如何生效？** 它是**闸门**，不是生产者：`derive()` 读到 `state.approval ?? ctx.approval.config.policy ?? 'ask'`（:443）只用于「当前是哪个预设」的计算；真正生效的是 `decide()` 里的 `this.effectivePolicy(session)`（:302）。`ask` 的语义是「不短路，继续派发 answerer」；`never` 的语义是「短路成 rejected」。这与 base bundle 的 `danger-full-access → never` 一致：全权访问会话不再打扰用户，因为它已经不需要放宽任何边界。

**因此更正后的表述是：默认 profile 下「`tools/pre-execute` 的 ask 关卡」不可达（只有显式装载 experimental `auto-review` 或 `hooks-claude-code` 才可达），但「审批服务」可达且被 shipped 代码使用，入口是沙箱越权。** 详见 frontmatter 的 conflicts 第 1 条。

### 3.5 沙箱：argv 在哪一层被 wrap、wrap 成什么（必答 3）

**wrap 发生在 provider，不在 executor，也不在 tool。**

调用链：`tool-bash` 的 body（:601）解析出 `ShellExecSpec`（含 `sandboxPolicy`）→ `ctx.shell.execute(spec)` → `SandboxBashExecutor.execute`（bash-sandbox:89）。后者先看模式：`danger-full-access` 直接 `super.execute`（:91-96，**不调** `ctx.sandbox`），否则 `confine()`（:187）把命令拼成 `['bash', '-c', command]` 交给 provider：

```ts
// packages/shell/bash-sandbox/src/index.ts:188
return this.ctx.sandbox.confine(['bash', '-c', command], policy, signal)
```

`SandboxProvider.confine` 的契约（[sandbox/src/index.ts:227](../../../deepseek-harness/packages/sandbox/sandbox/src/index.ts#L227)）规定入参是**精确 argv，不是 shell 字符串**，并明确「a shell-shaped consumer passes `['bash', '-c', command]`」——正好就是这一行。

`LocalSandboxProvider.confine`（sandbox-local:344）做三件事：第一，`canonicalPath(policy.workspaceRoot)` 把工作目录解析成物理路径（:346）；第二，选 runner——配置了 `runnerCommand` 就用操作员的断言（:348，`enforcement: 'full'`，不探测），否则 `selectRunner(mode)`（:547）；第三，拼 argv：

```ts
// 配置了 runnerCommand 时
argv: [...this.runnerCommand, ...bwrapProfileArgs(policy), '--', ...argv]   // :349
// 平台链时
argv: [...runnerArgv, '--', ...argv]                                        // :358
```

即 **`[runner, ...profile 参数, '--', 'bash', '-c', command]`**。`runnerArgv`（:363-370）按后端分派到四种 profile 方言：bwrap 的挂载参数、Landlock launcher 的 `grantArgs`、Seatbelt 的 SBPL `-p` 串、Windows ACL 的 `--workspace/--temp/--mode[/--write-sid/--temp-write-sid]`。三个 POSIX profile 的写根都来自同一个 `writableRoots()`（[roots.ts:103](../../../deepseek-harness/packages/sandbox/sandbox/src/roots.ts#L103)）：`read-only` 空集、`workspace-write` = 工作目录 + 显式额外根 + `/tmp` + `os.tmpdir()`，由 `workspaceWritableRoots()`（[roots.ts:87](../../../deepseek-harness/packages/sandbox/sandbox/src/roots.ts#L87)）先做 canonical + 去重，并对显式根拒绝「符号链接形式的授权」（[roots.ts:38-53](../../../deepseek-harness/packages/sandbox/sandbox/src/roots.ts#L38-L53)）。

**Windows 做了什么不同的事。** ACL 后端的 argv 前缀直接由 `windowsAclRunnerInvocation()` 给出，而写入能力靠**预先改 DACL**：每 workspace 一个确定的 `workspaceWriteSid`、每 live session 一个**随机**私有 temp 目录与独立 SID（模块头注释 sandbox-local:8-20 与 `windowsAclRunnerArgv` 的注释 sandbox-local:376-389）。runner 自己**不再管理 DACL**（`manageDacls: false`），只在失败时打印 `windows-acl-run: <detail>` 并退出 127（windows-acl/runner.ts:55-56），与 `RUNNER_FAILURE_RULES['windows-acl']`（sandbox-local:260）的 exit-gated 规则配对。

**SSH 后端是「远端解析」。** `SshSandboxProvider.confine`（sandbox-ssh:14-30）把 `{ argv, policy }` 作为一次 `ssh.request('sandbox', …)` 发给远端 helper，由**远端**的 `ctx.sandbox.confine` 生成 argv（[ssh/src/helper.ts:156-158](../../../deepseek-harness/packages/ssh/ssh/src/helper.ts#L156-L158)），返回值用 zod 严格校验后才回传。本地不假设远端用的是哪种 runner——这正是 `ConfinedArgv` 同时携带 `denialSignatures` 与 `runnerFailureRules` 的原因：分类方言必须随结果一起旅行。

**为什么这么设计。** 两条理由写在 seam 定义里：`confine` 的注释要求「must return enforcing argv or fail closed at wrap or runner-execution time; silent unconfined passthrough is forbidden」（[sandbox/index.ts:205](../../../deepseek-harness/packages/sandbox/sandbox/src/index.ts#L205)）——即**不允许**在无法约束时退回原始 argv；而 `SandboxPolicy` 的注释说明策略是**逐调用**携带的（[sandbox/index.ts:88-93](../../../deepseek-harness/packages/sandbox/sandbox/src/index.ts#L88-L93)），因为「bash 在 read-only 而另一个受限子 agent 需要写自己的状态目录」这种并发必须同时成立，且一次已批准的越权重试是**新的一次调用**、带更宽的策略。

**常见误解。** 「沙箱是一个进程级的全局开关」。不是——`confine()` 每次调用都可能选到不同 runner、拿到不同的 profile（`selectRunner` 会按 mode 缓存一次判定，但 profile 参数每次由 policy 现算）。另一条：「`danger-full-access` 也会经过 provider 然后被 provider 放过」。不会——消费者根本不调 provider（bash-sandbox:91）。

### 3.6 文件写根与工作目录

**写根有两个来源，优先级明确。** `SandboxPolicyService.resolve()`（sandbox-policy:212）返回 `{ mode, workspaceRoot, additionalWritableRoots?, sessionId? }`，其中：

- `mode = request.mode ?? session 的最后一次 sandbox/mode ?? config.mode`（:220）。`request.mode` 只由已批准的越权填入。
- `workspaceRoot = workingDirectory.get(session) ?? session.header.cwd ?? config.workspaceRoot`（:230-241）。**会话的工作目录就是 workspace-write 的边界**——Host 把会话搬走，边界跟着搬。
- `additionalWritableRoots` = 配置里的固定列表 + 该会话 `registerWritableRoot()` 注册的目录（:216-219）。注册是**运行时**的：`WeakMap<Session, Map<symbol, string>>`（:157），从不从日志恢复，resume/fork 后必须重新注册（:252 的注释）。

**工作目录由 `WorkingDirectoryService` 独占。** `get(session)`（:185）只读投影状态，不做 I/O；`set()`/`ensure()` 才做校验并 append `workspace-root/change`（:279/:218）。`ensure()` 在任何模型请求前被 `system-prompt/assemble` 的 prepend listener 调用（:165-179），所以「目录被外部删掉」会在下一次请求前被发现并回退到原始项目。

**关卡的最后一米在 `SandboxedFileSystem`。** 文件工具不 spawn 进程，它们的边界是 `checkedTarget()`（fs-sandbox:177）：`read-only` 直接抛 `FS_SANDBOX_DENIED`（:182）；`workspace-write` **重新 canonical 化**目标路径（`resolve` 会 realpath 最深的已存在祖先，以捕捉并发替换的符号链接祖先），再逐个 `writableRoots(policy)` 判包含（:185-196），并返回**这个新鲜 target** 给实际写入——注释明说这是为了避免 check-here-write-there 的 TOCTOU（:171-176）。

**常见误解。** 「`additionalWritableRoots` 在所有后端等效」。不是：Windows 进程约束**忽略**它们（[sandbox/index.ts:57-60](../../../deepseek-harness/packages/sandbox/sandbox-policy/src/index.ts#L57-L60) 与 sandbox-policy:131 都写了），只有 harness 的文件工具会遵守；`/tmp` 与 `os.tmpdir()` 是 Seatbelt 与 fs fence 共享的 `writableRoots()` 给的，而 bwrap 与 Landlock 有各自的临时区表达。

### 3.7 凭据与鉴权边界

**凭据缝只做「引用 → 值」，从不拥有协议。** `CredentialProvider`（[credentials/index.ts:205](../../../deepseek-harness/packages/credentials/credentials/src/index.ts#L205)）声明三个抽象方法：`resolve`（:218，逐操作重解析、不跨操作缓存——这就是热更新的全部机制）、`describe`（:226，永不返回完整值，只给 `configured`/`source`/`writable`/`masked`）、`set`。一条缝级不变量：**空存储值在任何地方都等于不存在**——`resolve` 跳过、`describe` 报未配置（:194-197），所以空白永远不会伪装成已配置的密钥。

**鉴权缝拥有「需要和人对话才能拿到的凭据」。** `AuthorizationService`（authorization/index.ts:189）注册「按 CredentialKey 索引的 flow」（:209），flow 通过一套中性词汇（notice/prompt）与**任何**启动它的界面通信；人拒绝用 `AuthorizationDeclinedError` 表达，它会被结算成 `cancelled`（与信号中止同义），而不是 `failed`——因为「人说不」不是「坏了」。

**权限侧与凭据侧的交点只有一处，而且很窄。** 本流程范围内唯一相关的是 `plugin_manager` 工具：它在执行前无条件申请 `danger-full-access`（[plugin-manager/src/tools.ts:107](../../../deepseek-harness/packages/boot/plugin-manager/src/tools.ts#L107)），理由写进了 justification 文本——「Profile changes persist across sessions; installed Host code runs outside the workspace sandbox」。也就是说，「安装/启用插件」被显式建模成一次**越过沙箱的写操作**，必须由人批准。这是本树里唯一一处把「代码供应链风险」翻译成审批请求的地方。

**常见误解。** 「`ctx.credentials` 会做鉴权」。不会——它只解析引用；鉴权在 `remoteAccess`（见 §3.8）与 `AuthorizationService` 的 flow 里。

### 3.8 网络 / 远程访问策略

这一节要区分两件常被混为一谈的事。

**（a）沙箱不约束网络。** `SandboxMode` 的注释把边界写死：「Network and process visibility are outside this vocabulary」（[sandbox/index.ts:34-39](../../../deepseek-harness/packages/shell/tool-pwsh/src/index.ts#L34-L39)）；windows-acl 的包注释同样声明「writes are restricted; reads, network, and process visibility are NOT」（windows-acl/index.ts:27-29）。所以本树里**不存在**网络白名单/出站策略的沙箱实现。

**（b）远程访问策略是 Host 方法级访问控制，不是网络策略。** `RemoteAccessService`（[remote-access/index.ts:125](../../../deepseek-harness/packages/api/remote-access/src/index.ts#L125)）由 Gateway 在派发**非 owner** 调用前询问 `decide()`（:199），在转发事件给非 owner Peer 前也问同一个函数。规则：owner 与 `remoteAccess/follow` 恒允许（:201）；否则要求 principal 的策略中「某个 binding 命名了该资源、其 role 列出该动作、且 condition 缺失或允许」**在列出的每个资源上都成立**。三种拒绝理由可区分：`no-allow`（无策略或无 binding）、first refusing condition 的 reason、`policy-failed`（bindings/condition/explain 抛了，按策略只记一次日志）。业务包通过 `registerPolicy(kind, policy)`（:153）挂自己的规则，用 `invalidate(principal?)`（:175）通告变化。

**审批如何跨进程到浏览器。** 三步：`approval/request` 被列进转发白名单（[remotes/remote-events.ts:29](../../../deepseek-harness/packages/api/remotes/src/remote-events.ts#L29)，`mode: 'waterfall'`）；`remoteEventSource` 为它注册一个 scoped listener，要求请求**必须直接携带**该 Agent（否则抛 `TypeError`，见 [remotes/index.ts:64-72](../../../deepseek-harness/packages/client/ui-approval/src/client/index.ts#L64-L72)），并用 `forwardWaterfall`（:138）把 peer 的答案 `resolve` 回 Host 的 waterfall；最后 `answerApproval`（[ui-approval/client/index.ts:41](../../../deepseek-harness/packages/client/ui-approval/src/client/index.ts#L41)）把 pending 项注册成待办交互，`ApprovalPanel` 渲染成卡片。

**常见误解。** 「远程访问策略就是审批」。不是——`remoteAccess` 决定「这个 Peer 能不能调这个 Remote / 收这个事件」，`approval` 决定「这次工具动作能不能执行」。两者正交：`permissionPresets/set` 被 liveshare 分类成 `owner-only`（[endpoint-classification.ts:239](../../../deepseek-harness/packages/experimental/liveshare/src/endpoint-classification.ts#L239) 附近），这是 remoteAccess 的判断，与审批无关。

### 3.9 「配置不了就失败」的 loud-failure 落点（必答 4 的前半）

仓库规则是「Misconfiguration fails loud at load when self-contained, otherwise at the earliest resolvable point」（根 AGENTS.md 的 Conventions）。本流程里落点分三档：

**第一档：插件构造期（load 时立即抛）。**

- `PermissionPresetService` 的构造函数有 5 个抛点：预设表里出现保留名 `custom`（permission-presets:234）、`auto`（:237）、挂载的 bash executor **不约束**（`ctx.shell.sandboxMode === undefined`，:239-241）、组合默认值匹配不到任何预设（:244-246）、`defaultPreset` 指向不存在的名字（:250）。
- `SandboxPolicyService` 构造期校验：`additionalWritableRoots` 必须绝对且无 NUL（:55）、`workspaceRoot` 必须绝对且无 NUL（:167-169）。
- `LocalSandboxProvider` 构造期：`runnerFailureSignatures` 与 `runnerCommand` 必须成对（sandbox-local:305、:308），签名必须非空单行（:311），`probeTimeoutMs` 必须正有限（:217）。
- `tool-bash`：executor 约束但 `ctx.sandboxPolicy` 缺失就抛（:282-284）；`tool-fs` 同构（[tool-fs/sandbox.ts:51-53](../../../deepseek-harness/packages/fs/tool-fs/src/sandbox.ts#L51-L53)）。
- `SshSandboxProvider` 的 `inject = ['ssh']`（sandbox-ssh:11）由 Cordis 在拓扑解析时保证。

**第二档：首次可解析点（第一次用到时抛，且形状可诊断）。**

- 没有可用 backend → `SandboxUnavailableError`，code `SANDBOX_UNAVAILABLE`（[sandbox/index.ts:150-166](../../../deepseek-harness/packages/sandbox/sandbox/src/index.ts#L150-L166)），消息直接列出该装什么（bubblewrap / Landlock 内核 / sandbox-exec / ACL runner）或改用 `danger-full-access`。
- provider 准备宿主状态失败 → `SandboxPreparationError`，两种 code：`SANDBOX_PREPARATION_FAILED`、`SANDBOX_INVALID_TEMP_ROOT`（:182-201）。
- 会话工作目录不是绝对路径 → `SandboxInvalidRootError`（`SANDBOX_INVALID_ROOT`，[roots.ts:23](../../../deepseek-harness/packages/sandbox/sandbox/src/roots.ts#L23)），由 `sessionWorkspaceRoot`（sandbox-policy:230-241）抛。
- 前端就绪前就用权限 API → `permission: presets are not ready…`（permission-presets:422）。

**第三档：越权请求本身不合法（模型可自我纠正，不崩）。**

- `validateEscalationArgs`（[escalation.ts:88](../../../deepseek-harness/packages/sandbox/sandbox/src/escalation.ts#L88)）：两个参数必须成对、justification 非空，否则 `SANDBOX_ESCALATION_INVALID_ARGUMENT`。
- 目标模式不在严格更宽表里（`WIDER_MODES`，[escalation.ts:64](../../../deepseek-harness/packages/sandbox/sandbox/src/escalation.ts#L64)）→ 同 code（:228-234）。

### 3.10 三种失败各自的可见报告与日志事件（必答 5）

必答 5 问的「拒绝 / 超时 / 崩溃」在本树是**三条互不重叠的路径**，它们的落点、事件与提示都不一样。把它们混为一谈是这一片最常见的误读。

| 失败种类 | 谁产生 | 落到哪里 | 模型看到什么 | 用户看到什么 | 日志事件 |
|---------|--------|---------|------------|------------|---------|
| **拒绝**（审批不再放行） | `ApprovalService.decide` → `serviceAsk` 映射 | `tool/result`（`isError: true`），带 `error.info = { name: 'ApprovalError', code }` | `Error: the user rejected tool "<name>"` / `…was cancelled` / `…no approval channel is available` | 审批卡消失，工具卡变错误态；**无**额外提示 | `approval/asked` + `approval/decided`（成对，log-only，不进模型 transcript） |
| **拒绝**（沙箱越权） | `approveEscalation` 抛 `SandboxEscalationError` | body 抛出 → 工具层包成错误结果 | `the user rejected escalating this command to "<mode>"; it stays denied…` 等四类 code | 审批卡消失；工具卡错误态 | 第二次 `approval/asked`/`approval/decided`，随后无额外事件 |
| **拒绝**（文件栅栏，不 spawn） | `SandboxedFileSystem.checkedTarget` 抛 `FsError` | 工具层映射成 marker | `[sandbox: file access denied under <mode> mode]` + 可选的越权提示行 | 工具卡显示同一 marker | 无 `approval/*`（没有发问）；只有 `tool/result` |
| **超时** | shell executor 的 deadline | **不是错误**：`result.timedOut = true`，命令结果照常返回 | `[timed out after <N>ms]`（marker 追加在输出末尾） | 终端卡显示同一 marker，非错误态 | 只有 `tool/result`；若开启了后台提升则为 `[still running after <N>ms; moved to background job <id>]` |
| **崩溃**（runner 自身失败） | `classifyRunnerFailure` / `isRunnerSpawnFailure` | 抛 `SandboxUnavailableError`（`SANDBOX_UNAVAILABLE`） | 错误文本点名「no sandbox backend is usable…refusing to run the command unconfined」 | 工具卡错误态 | 只有 `tool/result`；`result.sandbox.runnerFailed = true` 供前台/后台投影使用 |
| **崩溃**（进程异常退出） | 进程本身 | **不是错误**：`exitCode ≠ 0` 照常返回 | `[exit code: N]`（marker，模型须自行判断） | 终端卡显示 exit pill | 只有 `tool/result` |
| **取消** | `exec.signal` 中止 | `toolAbortedResult` / `toolAbortedBeforeDispatchResult` | `Error: tool call aborted before dispatch` 或 ABORTED 文案 | 工具卡中断态 | 只有 `tool/result` |

**三条关键区分，都能从代码直接读出：**

1. **拒绝有审计对，超时和崩溃没有。** 只有走 `ApprovalService.request` 的路径才写 `approval/asked`/`approval/decided`（user-approval:253/260）。文件栅栏与 runner 失败只写 `tool/result`。
2. **runner 失败优先于 denial，二者互斥归因。** `SandboxBashExecutor.execute` 先 `classifyRunnerFailure`，命中就抛 `SANDBOX_UNAVAILABLE`，只有没命中才 `classifyDenial`（bash-sandbox:120-124）。理由写在类型注释里：runner 失败意味着命令**没跑**，denial 意味着约束**起作用了**——把前者报成后者会让基础设施故障看起来像策略成功。
3. **超时不是失败。** `renderResult` 把 `timedOut` 当独立 marker 追加（[render.ts:54](../../../deepseek-harness/packages/shell/tool-bash/src/render.ts#L54)），工具结果仍是成功的 shell 结果；只有基础设施失败（spawn 错误、abort）才升格为 `isError`（render.ts 的模块注释 :18-22 明说）。这条直接落实 defensive-patterns 的「Report orthogonal outcomes independently」——超时、信号、退出码各自独立成立，不能互相嵌套。

**日志侧只有两条。** 本流程涉及的包里 `ctx.logger` 的调用点极少：`tool "…" cannot run:` 的组成失败（[pipeline.ts:120](../../../deepseek-harness/packages/core/tools/src/pipeline.ts#L120)）、`tools/result observer failed`（[pipeline.ts:541](../../../deepseek-harness/packages/core/tools/src/pipeline.ts#L541)）、`permission: catalog-changed listener failed`（permission-presets:559/563）、`sandbox-local` 的 ACL 清理失败（sandbox-local:529-530）。**审批被拒绝本身不打日志**——它靠 session 事件留痕，不靠 logger。这条容易被误答成「拒绝会写 warn 日志」。

## 4. 锚点表

本表是全文结论的机械可核清单：每一行都用 `python3 verify_anchors.py '13-*.md'` 实测通过（符号必须出现在记录行的 ±1 行内）。行号全部以 `da0d984253` 为准。

| # | 符号 | 位置 | 说明 |
|---|------|------|------|
| 1 | `PermissionPresetService` | [`packages/interaction/permission-presets/src/index.ts:198`](../../../deepseek-harness/packages/interaction/permission-presets/src/index.ts#L198) | 权限预设服务：只写 `sandbox/mode` 与 `approval/policy` 两个旋钮，不执行策略 |
| 2 | `Config` | [`packages/interaction/permission-presets/src/index.ts:200`](../../../deepseek-harness/packages/interaction/permission-presets/src/index.ts#L200) | 预设表与 `defaultPreset` 的 schema（保留名 `custom`/`auto` 在构造期拒绝） |
| 3 | `CUSTOM_PRESET` | [`packages/interaction/permission-presets/src/index.ts:234`](../../../deepseek-harness/packages/interaction/permission-presets/src/index.ts#L234) | 保留名检查：配置表不得占用派生状态名 |
| 4 | `ApprovalService` | [`packages/interaction/user-approval/src/index.ts:168`](../../../deepseek-harness/packages/interaction/user-approval/src/index.ts#L168) | 人工审批服务：机制拥有者，不含策略 |
| 5 | `Config` | [`packages/interaction/user-approval/src/index.ts:171`](../../../deepseek-harness/packages/interaction/user-approval/src/index.ts#L171) | 部署默认审批策略 `policy`（默认 `ask`） |
| 6 | `approvalStateOf` | [`packages/interaction/user-approval/src/index.ts:245`](../../../deepseek-harness/packages/interaction/user-approval/src/index.ts#L245) | turn 未打开即拒绝 —— 审计对必须被 turn 包住 |
| 7 | `decide` | [`packages/interaction/user-approval/src/index.ts:294`](../../../deepseek-harness/packages/interaction/user-approval/src/index.ts#L294) | 审批分流：abort → `never` → waterfall → 归一化 |
| 8 | `effectivePolicy` | [`packages/interaction/user-approval/src/index.ts:302`](../../../deepseek-harness/packages/interaction/user-approval/src/index.ts#L302) | `never` 在派发任何 answerer 之前短路 |
| 9 | `OUTCOMES` | [`packages/interaction/user-approval/src/index.ts:315`](../../../deepseek-harness/packages/interaction/user-approval/src/index.ts#L315) | 非词表返回值与抛异常的 answerer 都归一成 `unavailable`（fail closed） |
| 10 | `NEVER_SENTENCE` | [`packages/interaction/user-approval/src/index.ts:75`](../../../deepseek-harness/packages/interaction/user-approval/src/index.ts#L75) | 模型侧看到的 `never` 策略文本 |
| 11 | `ApprovalOutcome` | [`packages/interaction/user-approval/src/types.ts:32`](../../../deepseek-harness/packages/interaction/user-approval/src/types.ts#L32) | 封闭四值；`allowed-once` 是唯一授权 |
| 12 | `approval/request` | [`packages/interaction/user-approval/src/types.ts:87`](../../../deepseek-harness/packages/interaction/user-approval/src/types.ts#L87) | answerer waterfall 的声明点（scoped 派发） |
| 13 | `createExecution` | [`packages/core/tools/src/pipeline.ts:182`](../../../deepseek-harness/packages/core/tools/src/pipeline.ts#L182) | 注册面拒绝：结算成 final-result，不经过 pre-execute/approval/guards |
| 14 | `tools/pre-execute` | [`packages/core/tools/src/events.ts:18`](../../../deepseek-harness/packages/core/tools/src/events.ts#L18) | 第一道可扩展关卡；`ask` 是它能返回的四种决策之一 |
| 15 | `serviceAsk` | [`packages/core/tools/src/pipeline.ts:568`](../../../deepseek-harness/packages/core/tools/src/pipeline.ts#L568) | tools 侧唯一的审批调用点（机会式 `ctx.get('approval')`） |
| 16 | `checkGuards` | [`packages/core/tools/src/index.ts:592`](../../../deepseek-harness/packages/core/tools/src/index.ts#L592) | 单调 guard；只在最终 allow 时运行 |
| 17 | `approveEscalation` | [`packages/sandbox/sandbox/src/escalation.ts:223`](../../../deepseek-harness/packages/sandbox/sandbox/src/escalation.ts#L223) | 沙箱越权关卡：body 内第二次审批，严格更宽才发问 |
| 18 | `WIDER_MODES` | [`packages/sandbox/sandbox/src/escalation.ts:64`](../../../deepseek-harness/packages/sandbox/sandbox/src/escalation.ts#L64) | 严格更宽表：执行期判定，不进 schema |
| 19 | `escalationHintMarker` | [`packages/sandbox/sandbox/src/escalation.ts:121`](../../../deepseek-harness/packages/sandbox/sandbox/src/escalation.ts#L121) | 拒绝后给模型指路的重试提示 |
| 20 | `SandboxProvider` | [`packages/sandbox/sandbox/src/index.ts:209`](../../../deepseek-harness/packages/sandbox/sandbox/src/index.ts#L209) | 沙箱缝的抽象服务；`confine` 是唯一入口 |
| 21 | `confine` | [`packages/sandbox/sandbox/src/index.ts:227`](../../../deepseek-harness/packages/sandbox/sandbox/src/index.ts#L227) | argv 包装契约：精确 argv，禁止未约束直通 |
| 22 | `LocalSandboxProvider` | [`packages/sandbox/sandbox-local/src/index.ts:271`](../../../deepseek-harness/packages/sandbox/sandbox-local/src/index.ts#L271) | 本地后端：选 runner、拼 profile、上报 enforcement 与方言 |
| 23 | `classifyRunnerFailure` | [`packages/sandbox/sandbox/src/diagnostics.ts:65`](../../../deepseek-harness/packages/sandbox/sandbox/src/diagnostics.ts#L65) | runner 失败优先于 denial，二者互斥归因 |
| 24 | `writableRoots` | [`packages/sandbox/sandbox/src/roots.ts:103`](../../../deepseek-harness/packages/sandbox/sandbox/src/roots.ts#L103) | `workspace-write` 的写根唯一派生点（含 `read-only` 空集） |
| 25 | `workspaceWritableRoots` | [`packages/sandbox/sandbox/src/roots.ts:87`](../../../deepseek-harness/packages/sandbox/sandbox/src/roots.ts#L87) | workspace 自有根：canonical + 去重 + 拒绝符号链接授权 |
| 26 | `Config` | [`packages/sandbox/sandbox-policy/src/index.ts:139`](../../../deepseek-harness/packages/sandbox/sandbox-policy/src/index.ts#L139) | 部署默认模式与额外写根 |
| 27 | `workspaceRoot` | [`packages/sandbox/sandbox-policy/src/index.ts:143`](../../../deepseek-harness/packages/sandbox/sandbox-policy/src/index.ts#L143) | agentless / 无 header 会话的写根回退 |
| 28 | `checkedTarget` | [`packages/fs/fs-sandbox/src/index.ts:177`](../../../deepseek-harness/packages/fs/fs-sandbox/src/index.ts#L177) | 文件写栅栏：检查即使用同一个 target（防 TOCTOU） |
| 29 | `CredentialProvider` | [`packages/credentials/credentials/src/index.ts:205`](../../../deepseek-harness/packages/credentials/credentials/src/index.ts#L205) | 凭据缝：引用→值，逐操作重解析；空值等于不存在 |
| 30 | `decide` | [`packages/api/remote-access/src/index.ts:199`](../../../deepseek-harness/packages/api/remote-access/src/index.ts#L199) | Host 方法级访问控制：非 owner 的每个资源都必须被允许 |
| 31 | `approval/request` | [`packages/api/remotes/src/remote-events.ts:29`](../../../deepseek-harness/packages/api/remotes/src/remote-events.ts#L29) | 审批跨进程到浏览器的转发白名单条目 |
| 32 | `answerApproval` | [`packages/client/ui-approval/src/client/index.ts:38`](../../../deepseek-harness/packages/client/ui-approval/src/client/index.ts#L38) | 浏览器侧 answerer：注册待办交互并等待用户决定 |
| 33 | `ApprovalPanel` | [`packages/client/ui-approval/src/client/ApprovalPanel.tsx:9`](../../../deepseek-harness/packages/client/ui-approval/src/client/ApprovalPanel.tsx#L9) | 审批卡的生产渲染者；不传 `onAlways` |
| 34 | `ApprovalCardInput` | [`packages/client/ui-approval/src/client/contract/slots.ts:206`](../../../deepseek-harness/packages/client/ui-approval/src/client/contract/slots.ts#L206) | 卡片入参：含可选 `onAlways`（当前无人传） |
| 35 | `escalationDisplayReason` | [`packages/sandbox/sandbox/src/locales.ts:68`](../../../deepseek-harness/packages/sandbox/sandbox/src/locales.ts#L68) | 越权提示的本地化文本（8 语言） |

## 5. 安全不变量清单（不可配置项 + 代码依据）

这些项**故意不暴露为 Config 字段**——它们要么是跨后端的语义定义，要么是失败方向，改动等于改变安全承诺。仓库规则把这类东西定义为「Protocol constants, external specs, and security invariants stay fixed」（根 AGENTS.md 的 Conventions），与「deployment-varying choices are validated Config fields」相对。

| # | 不变量 | 为什么不可配置 | 代码依据 |
|---|--------|--------------|---------|
| 1 | 失败方向恒为「拒绝」，不存在「无法约束就放行」 | 放开一次就毁掉整个边界；`confine` 契约显式禁止 unconfined passthrough | `SandboxProvider` @ [`packages/sandbox/sandbox/src/index.ts:209`](../../../deepseek-harness/packages/sandbox/sandbox/src/index.ts#L209) |
| 2 | `never` 策略在任何 answerer 之前短路 | 只有服务自己的请求路径能保证「无论注册顺序都确定性拒绝」，listener 形式的闸门做不到 | `effectivePolicy` @ [`packages/interaction/user-approval/src/index.ts:302`](../../../deepseek-harness/packages/interaction/user-approval/src/index.ts#L302) |
| 3 | 审批结果只有四个值，`allowed-once` 是唯一授权；非词表返回值归一成 `unavailable` | 开放返回值会让调用方的封闭 union switch 漏判 | `ApprovalOutcome` @ [`packages/interaction/user-approval/src/types.ts:32`](../../../deepseek-harness/packages/interaction/user-approval/src/types.ts#L32) |
| 4 | 抛异常的 answerer 等于 `unavailable`，不等于放行 | 把回调失败映射成「允许」就是把 bug 变成提权 | `OUTCOMES` @ [`packages/interaction/user-approval/src/index.ts:315`](../../../deepseek-harness/packages/interaction/user-approval/src/index.ts#L315) |
| 5 | 审计对必须成对且被 turn 包住，否则拒绝 | 单独的 `approval/asked` 在 reload 时是「崩溃尾巴」，无法判定结果 | `approvalStateOf` @ [`packages/interaction/user-approval/src/index.ts:245`](../../../deepseek-harness/packages/interaction/user-approval/src/index.ts#L245) |
| 6 | 沙箱只允许「严格更宽」的越权，且只对**本次调用**生效 | 允许同级/更窄会让审批提示出现在不改变边界的请求上，训练用户盲点同意 | `WIDER_MODES` @ [`packages/sandbox/sandbox/src/escalation.ts:64`](../../../deepseek-harness/packages/sandbox/sandbox/src/escalation.ts#L64) |
| 7 | 越权判定在**执行期**，不在 schema 期 | schema enum 是 registry-global，而有效模式是逐调用事实；写进 schema 会让低于部署默认的会话失去杠杆 | `WIDER_MODES` @ [`packages/sandbox/sandbox/src/escalation.ts:229`](../../../deepseek-harness/packages/sandbox/sandbox/src/escalation.ts#L229) |
| 8 | 沙箱永不收窄（请求模式不宽于当前就原样返回） | 「收窄」会在无提示的情况下夺走调用方已拥有的能力 | `approveEscalation` @ [`packages/sandbox/sandbox/src/escalation.ts:223`](../../../deepseek-harness/packages/sandbox/sandbox/src/escalation.ts#L223) |
| 9 | `read-only` 的写根是空集，只有 `/dev/null` 这类必要 sink | 任何「便利性例外」都会让 read-only 名不副实 | `writableRoots` @ [`packages/sandbox/sandbox/src/roots.ts:103`](../../../deepseek-harness/packages/sandbox/sandbox/src/roots.ts#L103) |
| 10 | 符号链接形式的显式写根被拒绝 | 授权路径必须等于物理路径，否则 grant 的比对对象与实际写对象不一致 | `workspaceWritableRoots` @ [`packages/sandbox/sandbox/src/roots.ts:87`](../../../deepseek-harness/packages/sandbox/sandbox/src/roots.ts#L87) |
| 11 | 写栅栏必须「检查即使用同一个 target」 | check-here-write-there 是可被并发替换符号链接利用的 TOCTOU | `checkedTarget` @ [`packages/fs/fs-sandbox/src/index.ts:177`](../../../deepseek-harness/packages/fs/fs-sandbox/src/index.ts#L177) |
| 12 | runner 失败优先于「被拒绝」判定 | 命令**没跑**和命令被**挡住**是两件不同的事，混淆会把基础设施故障报成策略成功 | `classifyRunnerFailure` @ [`packages/sandbox/sandbox/src/diagnostics.ts:65`](../../../deepseek-harness/packages/sandbox/sandbox/src/diagnostics.ts#L65) |
| 13 | 空凭据值等同于不存在 | 允许空白通过会让「配置了但为空」伪装成已配置密钥 | `CredentialProvider` @ [`packages/credentials/credentials/src/index.ts:205`](../../../deepseek-harness/packages/credentials/credentials/src/index.ts#L205) |
| 14 | 非 owner Peer 的动作必须在**每个**列出资源上都被允许 | 多资源操作只要有一个不合法就整体拒绝，否则可用「合法资源」夹带非法资源 | `decide` @ [`packages/api/remote-access/src/index.ts:199`](../../../deepseek-harness/packages/api/remote-access/src/index.ts#L199) |
| 15 | 跨进程转发的 scoped waterfall 必须直接携带 Agent，否则抛错 | 允许间接携带会让审批请求被路由到错误的 answerer | `approval/request` @ [`packages/api/remotes/src/remote-events.ts:29`](../../../deepseek-harness/packages/api/remotes/src/remote-events.ts#L29) |
| 16 | 预设表不能占用 `custom` / `auto` 两个保留名 | 二者是派生状态与运行时注册的身份，被配置占用会让 `current()` 的语义塌陷 | `CUSTOM_PRESET` @ [`packages/interaction/permission-presets/src/index.ts:234`](../../../deepseek-harness/packages/interaction/permission-presets/src/index.ts#L234) |

### 5.1 可配置项对照（便于区分）

| 可配置 | 字段 | 位置 |
|--------|------|------|
| 部署默认沙箱模式 | `mode`（默认 `read-only`） | `Config` @ [`packages/sandbox/sandbox-policy/src/index.ts:139`](../../../deepseek-harness/packages/sandbox/sandbox-policy/src/index.ts#L139) |
| agentless / 无 header 的写根回退 | `workspaceRoot`（默认 `process.cwd()`） | `workspaceRoot` @ [`packages/sandbox/sandbox-policy/src/index.ts:143`](../../../deepseek-harness/packages/sandbox/sandbox-policy/src/index.ts#L143) |
| 额外写根 | `additionalWritableRoots` | `Config` @ [`packages/sandbox/sandbox-policy/src/index.ts:139`](../../../deepseek-harness/packages/sandbox/sandbox-policy/src/index.ts#L139) |
| 部署默认审批策略 | `policy`（默认 `ask`） | `Config` @ [`packages/interaction/user-approval/src/index.ts:171`](../../../deepseek-harness/packages/interaction/user-approval/src/index.ts#L171) |
| 预设表与默认预设 | `presets` / `defaultPreset` | `Config` @ [`packages/interaction/permission-presets/src/index.ts:200`](../../../deepseek-harness/packages/interaction/permission-presets/src/index.ts#L200) |
| runner 覆写与探针超时 | `runnerCommand` / `runnerFailureSignatures` / `probeTimeoutMs` | `LocalSandboxProvider` @ [`packages/sandbox/sandbox-local/src/index.ts:271`](../../../deepseek-harness/packages/sandbox/sandbox-local/src/index.ts#L271) |

## 6. 边界说明

- **本流程止于「一个工具调用的授权与约束」**。工具如何被注册、schema 如何投影、批处理如何并发、`finalizeContent` 如何改写，属于 FLOW-06；seam 的三角色全景属于 FLOW-08。
- **不覆盖 plan-mode 的 `exit_plan_mode` 评审通道**。它虽然也叫「approval」，但走的是 user-questions 的提问缝（`/plan off` 命令与 `exit_plan_mode` 工具在 `packages/plan/plan-mode`），与 `ctx.approval` 无代码级交集。
- **不覆盖 CUA（computer use）的应用授权**。`packages/experimental/cua/src/application-access.ts` 自己造了一套 `kind: 'approval'` 的 intent（:218），走 user-questions 而不是 approval 缝；两者词汇相似、机制不同，不要互相引用。
- **不覆盖插件安装的「构建脚本批准」**。`plugin_manager` 的 `acceptRisk` / `approvedBuilds` 参数是**工具参数级**的二次确认（[plugin-manager/tools.ts:95-96](../../../deepseek-harness/packages/boot/plugin-manager/src/tools.ts#L95-L96) 的描述），与越权审批是两条独立的要求。
- **网络策略不存在**。本树没有出站白名单、域名过滤或代理约束的实现；`SandboxMode` 的注释把网络明确排除在词汇之外。
- **不可验证的部分**：所有运行时断言。本树无 `node_modules`、无构建产物、`pnpm` 未安装，因此「探针是否真的通过」「answerer 是否真的被派发」「ACL 是否真的部分约束」都没有执行证据，只有静态阅读证据。

## 7. 与其他流程的衔接

**H-TOOL-TO-APPROVAL（FLOW-06 → 本流程，in）。** 工具管道在 `prepare()` 中把 `gate.kind === 'ask'` 交给 `serviceAsk()`，后者用 `ctx.get('approval')` **机会式**取服务（`ctx.get` 而非 `inject`，所以未组合时不阻塞加载）。衔接契约有三条：

1. **入参**：`{ agent, toolName, callId, reason?, displayReason?, signal: exec.signal }`——不携带工具参数，answerer 靠 `callId` 关联已流式呈现的 tool call。
2. **出参**：封闭四值；`allowed-once` 是唯一授权。approval **不会**「允许并改写参数」——参数在 approval 之前已快照并冻结。
3. **持久化职责**：`approval/asked` + `approval/decided` 由 `ApprovalService` 自己写；调用方只负责把结果映射成自己的 tool 结果。

反向的一条重要事实需要 FLOW-06 侧知道：`checkGuards` 只在最终 `allow` 时跑（[pipeline.ts:328](../../../deepseek-harness/packages/core/tools/src/pipeline.ts#L328)），因此 **guard 的 reason 永远不会覆盖审批的 reason**。这是可诊断性的前提——模型必须能区分「人说不」与「策略不允许」。

**H-SEAM-TO-SANDBOX（FLOW-08 → 本流程，in）。** 缝的消费者在 spawn 前包一层沙箱策略，具体分工是：

- **谁解析策略**：`SandboxPolicyService.resolve()` 是唯一 home。executor 与 provider **无会话状态**（sandbox-policy 的模块注释 :14-22 明说「The service reads session state once at each operation boundary; executors and providers remain session-free」）。
- **谁调用 provider**：只有 `bash-sandbox` / `pwsh-sandbox` 显式调 `ctx.sandbox.confine`；`sandbox-ssh` 在远端调；`fs-sandbox` **不**调（它用 in-process 栅栏，共享同一个 `writableRoots()` 派生）。
- **跨界契约**：`ConfinedArgv` 必须把 `enforcement`、`denialSignatures`、`runnerFailureRules` 三者一起带回，否则消费方无法区分「命令失败」「被沙箱挡住」「runner 根本没跑」这三种正交结果。这条正好落实 defensive-patterns 的「Report orthogonal outcomes independently」。

## 8. open_questions

1. **CLI 终端形态的 answerer 缺失。** 全仓 `approval/request` 的监听者只有浏览器（`answerApproval`）、ACP、SDK server 三处。`headless` 明确无通道（bundle/headless/README.md 的 Experimental Auto review 段落），但「非 Web、非 ACP 的纯终端交互会话」是否存在第四种 answerer 未查实；若不存在，终端用户遇到越权重试只会看到 `APPROVAL_UNAVAILABLE` 并失去唯一的重试杠杆。
2. **`onAlways` / `allowAlways` 的持久授权是否有落地计划。** 客户端已预留文案与可选回调（client/ui-approval 的 locales 与 `ApprovalCardInput`），但唯一的生产渲染者 `ApprovalPanel` 不传 `onAlways`，所以按钮永不出现。加第五种 outcome 会同时波及 SDK 协议与持久化校验，本树内没有任何版本位或迁移为此预留。
3. **跨机策略一致性无法验证。** `sandbox-ssh` 把 `denialSignatures` 与 `runnerFailureRules` 当数据回传并用 zod 校验形状，但远端实际用哪种 runner、其方言是否与本地同名 backend 同源，本树只能静态阅读、不能执行验证。
4. **`SandboxEnforcement: 'partial'` 的消费方行为未查实。** 类型注释要求「callers requiring an absolute boundary must not treat it as `full`」（sandbox/index.ts:73-77），但本树内没有任何消费者真的按 `partial` 分支降级或告警——`result.sandbox.enforcement` 只是被记录进 shell 结果（bash-sandbox:124）。谁在运行时读它、读了之后做什么，未查实。
5. **`request.mode` 的唯一生产者是否只有 `approveEscalation`。** `SandboxPolicyRequest.mode` 的注释说它是「Explicit approved mode override」（sandbox-policy:118-122），本树内 `resolve({ ..., mode })` 的调用点只在越权路径；是否有本树之外的部署直接构造更宽 `mode` 绕过审批，未查实。
