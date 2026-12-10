---
doc_id: FLOW-08
title: 能力缝（seam）全景
owner: flow-seams
status: done
confidence: high
source_root: /home/edwin/SourceCode/deepseek-harness
source_rev: da0d984253
scope_in: ["缝的三角判定法", "fs/shell/subprocess/sandbox/lsp/skill/web/ssh/terminal/jobs/compaction/workflow/spill/storage 共 14 条缝", "共享执行世界", "角色违例识别", "ctx.get 与 ctx.<key> 的拓扑后果"]
scope_out: ["单条缝的实现深度(sandbox→FLOW-13、tools→FLOW-06、session→FLOW-04)"]
entry_anchor: "`FileSystem` @ packages/fs/fs/src/index.ts:115"
exit_anchor: "`SkillRegistry` @ packages/skill/skill/src/index.ts:365"
handoff:
  - peer: FLOW-02
    direction: in
    anchor_id: "H-CTX-TO-PLUGIN"
    from: "Loader 装载插件，插件向 ctx 贡献服务/事件"
    to: "`Loader` @ vendor/loader/src/index.ts:77"
  - peer: FLOW-02
    direction: in
    anchor_id: "H-CTX-TO-SERVICE"
    from: "Service 基类提供 ctx.<key> 代理与生命周期"
    to: "`Service` @ vendor/cordis/src/service.ts:12"
  - peer: FLOW-13
    direction: out
    anchor_id: "H-SEAM-TO-SANDBOX"
    from: "缝的消费者在 spawn 前包一层沙箱策略"
    to: "`SandboxProvider` @ packages/sandbox/sandbox/src/index.ts:209"
unverifiable: ["运行时行为（本树无依赖，不可执行）"]
conflicts:
  - claim: "`SERVICE_ROLES` 把 `compaction` 缝的 Consumer 记成 `compaction-basic` 自己（生成文档同形）"
    doc: "`consumers` @ scripts/gen-doc-graphs.ts:1033"
    code: "`inject` @ packages/compaction/compaction-basic/src/index.ts:138"
    resolution: "以代码为准：`compaction-basic` 的 inject 是 `['llm','tokenMeter','sessions','sessionProjections']`，源码零处 `ctx.compaction`，它是 provider 兼事件消费者，不是本缝消费者；真实消费者是 `command-compact`（`inject` @ packages/compaction/command-compact/src/index.ts:13，调用 `ctx.compaction.compactNow` @ packages/compaction/command-compact/src/index.ts:68），而它未出现在 `SERVICE_ROLES` 任何条目。缝的三角仍成立，但生成的 consumer 列不成立。"
  - claim: "生成文档把 `ssh` 归为 `core`，其余 13 条归 `seam`"
    doc: "`mode: 'core'` @ scripts/gen-doc-graphs.ts:935"
    code: "`Config` @ packages/ssh/ssh/src/index.ts:60"
    resolution: "不构成事实冲突但需说明：`ssh` 的 Definition 自带实现（`SshConnection` 由 `static Config` 直构，无抽象基类、无 provider 包、仓库内无 `extends SshConnection`），所以生成器按「有没有可替换实现族」判成 core。按本文三角判定法它是「Definition + 内建实现 + 3 个 Consumer」，Provider 角色无独立包，主表显式标注为「缺 Provider」。"
open_questions:
  - "`compaction` 的 consumer 列与代码不符的成因未查实：是分类时误把 provider 当 consumer，还是 `command-compact` 属「未登记消费者」？`assertServiceRolesComplete`（`assertServiceRolesComplete` @ scripts/gen-doc-graphs.ts:1252）只比对 key 覆盖、不校验该列，故该错误不会被任何门禁拦住——是否有意为之，代码与注释均未交代。"
  - "`ssh` 是否应算「缺 Provider」：本文按「无独立 provider 包、无 `extends SshConnection`」判定为缺；但 `SshConnection` 是唯一实现且被三消费者依赖，功能上等价于「Provider 与 Definition 同包」。`SERVICE_ROLES` 中 `ssh` 条目根本不写 `implementations` 字段，仓库也没有规则说明这种形态该怎么记。若出现第二个 SSH 传输实现，此判定需重做。"
  - "「同世界」是否会补运行时检查：当前只有文档约定（`one execution world` @ .agents/notes/implemented/architecture/2026-07-28-portable-execution-world-consumers.md:17、`packages/api/workspace-files/README.md:169`）。`terminal-bash` 在 sandbox 缺失时会 fail-before-spawn（`NO_SANDBOX` @ packages/terminal/terminal-bash/src/index.ts:108），但 fs 与 subprocess 世界不一致时无任何一处报错——典型症状是 cwd 能解析却 spawn 不到。是否有 provider 身份对账计划，代码里无迹象。"
  - "`ctx.get` 的 strict 语义在 HMR 半拆卸期的可观测边界：`_getImpl` 要求提供方 fiber ACTIVE（`_getImpl` @ vendor/cordis/src/reflect.ts:284），而 `provide` 的 disposer 先通知再等 dependents 清空（`provide` @ vendor/cordis/src/reflect.ts:324）。窗口期内 `ctx.get` 读到 undefined、已注入方重新 PENDING 的组合行为只能静态推断，本树不可执行验证。"
  - "「注册表型 Definition」（`Lsp`/`SkillRegistry`/`WebRuntime`/`TerminalSessionService`/`Storage`，一 key 多实例并存）与「抽象类型 Definition」（fs/shell/subprocess/sandbox/jobs/spill/compaction/workflow，一 key 一实现、重复注册即抛）是否应有不同三角判定标准。文档把它们都称 Service Definition（`seam` @ docs/glossary.md:9 举 `WebRuntime` 为例），未再区分。"
---
# 能力缝（seam）全景

## 1. 一句话总览

一条**缝**是可替换能力的三元组：**Service Definition**（持有 `ctx.<key>` 的 Cordis `Service` 类或具体注册表）、至少一个 **Service Provider**（用 `super(ctx, '<key>')` 或 `register*()` 提供实现）、至少一个 **Consumer**（把 `<key>` 写进 `inject`，或按需 `ctx.get('<key>')` 读取）；判断一条缝是否成立，看这三条边是否都落在代码里，而不是看包名或文档标题。

## 2. 判定图（真实符号名）

```mermaid
flowchart LR
  subgraph def["Service Definition（持有 ctx.key）"]
    FS["FileSystem<br/>packages/fs/fs/src/index.ts:115"]
    SH["ShellExecutor<br/>packages/shell/shell/src/index.ts:64"]
    SP["SubprocessRuntime<br/>packages/subprocess/subprocess/src/index.ts:124"]
    SB["SandboxProvider<br/>packages/sandbox/sandbox/src/index.ts:209"]
    LSP["Lsp<br/>packages/lsp/lsp/src/index.ts:93"]
    SK["SkillRegistry<br/>packages/skill/skill/src/index.ts:365"]
    WEB["WebRuntime<br/>packages/web/web/src/index.ts:104"]
    SSH["SshConnection<br/>packages/ssh/ssh/src/index.ts:59"]
    TERM["TerminalSessionService<br/>packages/terminal/terminal/src/index.ts:87"]
    JOB["JobRegistry<br/>packages/jobs/jobs/src/index.ts:89"]
    CMP["CompactionEngine<br/>packages/compaction/compaction/src/index.ts:119"]
    WF["WorkflowEngine<br/>packages/workflow/workflow/src/index.ts:163"]
    SPILL["SpillStore<br/>packages/spill/spill/src/index.ts:45"]
    ST["Storage<br/>packages/storage/storage/src/index.ts:47"]
  end
  subgraph prov["Service Provider（至少一个）"]
    FSL["LocalFileSystem"]
    FSS["SandboxedFileSystem"]
    BL["LocalBashExecutor"]
    SPL["LocalSubprocessRuntime"]
    SBL["LocalSandboxProvider"]
    LS["Lsp + lsp-stdio 注册"]
    SF["FileSystemSkillProvider"]
    WD["web-search-deepseek 等"]
    FSSH["SshFileSystem"]
    TB["BashTerminalBackend"]
    JL["LocalJobRegistry"]
    BC["BasicCompactionEngine"]
    WP["PtcWorkflowEngine"]
    SL["LocalSpillStore"]
    SJ["storage-json / storage-sqlite"]
  end
  subgraph cons["Consumer（至少一个）"]
    TFS["tool-fs / tool-str-replace-editor"]
    TBASH["tool-bash / tool-pwsh / hooks-*"]
    TLSP["lsp-stdio（同时是 subprocess 消费者）"]
    TTERM["tool-terminal / tool-bash-persistent"]
    TSK["tool-skill"]
    TWEB["tool-web"]
    TJOB["tool-jobs / api-job-controller"]
    TWF["tool-workflow / tool-ralph"]
    SPLP["spill-policy / tool-fs-search"]
    STD["storage-domain"]
    CC["command-compact"]
    WT["working-directory / llm / ptc-runtime-node"]
  end
  FSL --> FS
  FSS --> FS
  FSSH --> FS
  BL --> SH
  SBL --> SB
  SPL --> SP
  TB --> TERM
  SF --> SK
  JL --> JOB
  BC --> CMP
  WP --> WF
  SL --> SPILL
  SJ --> ST
  LS --> LSP
  WD --> WEB
  FS --> TFS
  FS --> WT
  SH --> TBASH
  SP --> TLSP
  SP --> TB
  SP --> BL
  SB --> SBx["bash-sandbox / terminal-bash / api-terminal-controller"]
  LSP --> TLSP
  SK --> TSK
  WEB --> TWEB
  TERM --> TTERM
  JOB --> TJOB
  CMP --> CC
  WF --> TWF
  SPILL --> SPLP
  ST --> STD
```

图中左侧 14 个节点是本文的 14 条缝，中间是每条的**至少一个** Provider，右侧是**至少一个** Consumer。`ssh` 这条缝的形状与其余 13 条不同（见 §3.8）。

## 3. 分阶段正文

### 3.1 判定法：缝 = 定义 + 提供者 + 消费者，三角缺一不成缝

**做什么**。仓库把这条规则写在两处权威位置，且措辞一致：`AGENTS.md` 的常驻条款和 `docs/glossary.md` 的词条。规则本体：

- **Service Definition** 是持有 `ctx.<key>` 的 Cordis `Service`，可以是抽象类（`ShellExecutor`、`FileSystem`、`SubprocessRuntime`、`SandboxProvider`、`SpillStore`、`JobRegistry`、`CompactionEngine`、`WorkflowEngine`），也可以是具体注册表类（`Lsp`、`SkillRegistry`、`WebRuntime`、`TerminalSessionService`、`Storage`），**永远不是 TypeScript `interface`**（`seam` @ docs/glossary.md:9）。
- **Service Provider** 提供或注册实现；**Consumer** 注入该 key，且**不得导入 provider 私有类型**。
- 三者合起来才叫缝；单独一个角色不是缝（`A **seam** is the whole capability` @ .agents/notes/implemented/architecture/2026-06-13-capability-seams.md:29）。

**代码锚点**。定义角色的落地方式是构造函数里的 `super(ctx, name)`——它立刻写进反射层：

```ts
// vendor/cordis/src/service.ts:60
self.ctx.reflect.provide(name, self, this[symbols.check])
```

也就是说「谁是 Definition」不是人为标注，而是「哪个类第一个 `provide` 了这个 key」被运行时记录下来。`provide` 对同一 key 的第二次注册直接抛错（`service "${name}" has been registered at <...>` @ [vendor/cordis/src/reflect.ts:337](../../../deepseek-harness/vendor/cordis/src/reflect.ts#L337)），所以「一条缝一个 Definition」在运行时是硬约束。

**为什么这么设计**。Agent Note 的问题陈述是三个关注点变化速率不同：契约（缝是什么）、实现（怎么跑）、消费者 API（模型和插件面向什么编程）。把三者捆在一个包里，会让「本地执行器换沙箱执行器」这种 provider 级替换去搅动模型可见的 tool schema（`Problem` @ .agents/notes/implemented/architecture/2026-06-13-capability-seams.md:5-11）。`docs/architecture.md` 把这条规则的收益说得更直白：**「Seams are why one provider swap changes the whole product」**（@ docs/architecture.md:146）。

**常见误解 1：「抽象类 = 缝」**。不是。`packages/sandbox/sandbox-windows-acl` 导出的是 `AclSandbox`（`export class AclSandbox` @ [packages/sandbox/sandbox-windows-acl/src/index.ts:163](../../../deepseek-harness/packages/sandbox/sandbox-windows-acl/src/index.ts#L163)），不是 `Service` 子类，也不 `super(ctx, ...)`；它被 `sandbox-local` 当作库 import（`import { AclWriteGrant, ... } from '@deepseek-ai/dsh-sandbox-windows-acl'` @ [packages/sandbox/sandbox-local/src/index.ts:40](../../../deepseek-harness/packages/sandbox/sandbox-local/src/index.ts#L40)）。这个包既不是 Definition 也不是 Provider，是 provider 的**内部机制库**。同理 `fs-patch` 是纯解析库。

**常见误解 2：「有 `ctx.foo` 就是缝」**。`ctx.workingDirectory`、`ctx.sandboxPolicy`、`ctx.sessionProjections` 都有自己的服务和消费者，但生成文档把它们分类为 `core` 而不是 `seam`（`workingDirectory` @ [scripts/gen-doc-graphs.ts:339](../../../deepseek-harness/scripts/gen-doc-graphs.ts#L339)、`sandboxPolicy` @ [scripts/gen-doc-graphs.ts:983](../../../deepseek-harness/scripts/gen-doc-graphs.ts#L983) 附近的同类条目）。区别在于**是否设计成可替换的实现族**：`sandboxPolicy` 明确 `implementations: []`（@ [scripts/gen-doc-graphs.ts:996](../../../deepseek-harness/scripts/gen-doc-graphs.ts#L996) 附近的 approval 条目同形），它的「模式」不是靠换 provider，而是靠 Session 投影里的状态翻页。

**常见误解 3：把角色当包名**。一个包可以同时拥有多个角色（见 §3.10），所以「`dsh-fs-sandbox` 是 provider」这类判断必须落到 `super(ctx,'fs')`（经父类 `FileSystem` 构造）或 `register*()` 调用上，而不是包目录名。

### 3.2 十四条缝 × 三角角色 主表

表的读法：**Definition** 列给符号与位置；**Provider** 列给「包名（注册动作所在行）」；**Consumer** 列给「包名（注入或读取所在行）」。缺角色必须显式写「缺 Provider / 缺 Consumer」，不允许留空。

| # | ctx key | Service Definition | 至少一个 Service Provider | 至少一个 Consumer | 换 provider 时一起搬家的能力 |
|---|---------|--------------------|---------------------------|--------------------|------------------------------|
| 1 | `ctx.fs` | `FileSystem` @ [`packages/fs/fs/src/index.ts:115`](../../../deepseek-harness/packages/fs/fs/src/index.ts#L115) | `LocalFileSystem` @ [`packages/fs/fs-local/src/index.ts:58`](../../../deepseek-harness/packages/fs/fs-local/src/index.ts#L58)；`SandboxedFileSystem` @ [`packages/fs/fs-sandbox/src/index.ts:55`](../../../deepseek-harness/packages/fs/fs-sandbox/src/index.ts#L55)；`SshFileSystem` @ [`packages/ssh/fs-ssh/src/index.ts:16`](../../../deepseek-harness/packages/ssh/fs-ssh/src/index.ts#L16) | `tool-fs`（`inject` @ [`packages/fs/tool-fs/src/index.ts:27`](../../../deepseek-harness/packages/fs/tool-fs/src/index.ts#L27)）；`inject` @ [`packages/fs/tool-str-replace-editor/src/index.ts:508`](../../../deepseek-harness/packages/fs/tool-str-replace-editor/src/index.ts#L508)；`inject` @ [`packages/session/working-directory/src/index.ts:103`](../../../deepseek-harness/packages/session/working-directory/src/index.ts#L103) | 路径命名空间、`processPath`/`fileUrl` 坐标系（因而 bash 的 cwd、PTY 的 cwd、LSP 的 workspace 与 source URI 全部跟着换，§3.4）；`sandboxMode` 这个能力事实（`tool-fs` 的升级提示由它推导：`ctx.fs.sandboxMode` @ [`packages/fs/tool-fs/src/sandbox.ts:48`](../../../deepseek-harness/packages/fs/tool-fs/src/sandbox.ts#L48)） |
| 2 | `ctx.shell` | `ShellExecutor` @ [`packages/shell/shell/src/index.ts:64`](../../../deepseek-harness/packages/shell/shell/src/index.ts#L64) | `LocalBashExecutor` @ [`packages/shell/bash-local/src/index.ts:97`](../../../deepseek-harness/packages/shell/bash-local/src/index.ts#L97)；`SandboxBashExecutor` @ [`packages/shell/bash-sandbox/src/index.ts:45`](../../../deepseek-harness/packages/shell/bash-sandbox/src/index.ts#L45)；`PwshLocalExecutor` @ [`packages/shell/pwsh-local/src/index.ts:123`](../../../deepseek-harness/packages/shell/pwsh-local/src/index.ts#L123)；`SandboxPwshExecutor` @ [`packages/shell/pwsh-sandbox/src/index.ts:52`](../../../deepseek-harness/packages/shell/pwsh-sandbox/src/index.ts#L52) | `inject` @ [`packages/shell/tool-bash/src/index.ts:42`](../../../deepseek-harness/packages/shell/tool-bash/src/index.ts#L42)；`inject` @ [`packages/shell/tool-pwsh/src/index.ts:52`](../../../deepseek-harness/packages/shell/tool-pwsh/src/index.ts#L52)；`inject` @ [`packages/experimental/hooks-claude-code/src/index.ts:51`](../../../deepseek-harness/packages/experimental/hooks-claude-code/src/index.ts#L51)；`inject` @ [`packages/experimental/hooks-codex/src/index.ts:50`](../../../deepseek-harness/packages/experimental/hooks-codex/src/index.ts#L50)；`tmux-context`（`ctx.get('shell')` @ [packages/context/tmux-context/src/index.ts:248](../../../deepseek-harness/packages/context/tmux-context/src/index.ts#L248)） | 命令语义层（shell 方言、超时/到期策略、后台句柄注册）；`shell.sandboxMode` 这个能力事实（`ctx.shell.sandboxMode` @ [`packages/shell/tool-bash/src/index.ts:279`](../../../deepseek-harness/packages/shell/tool-bash/src/index.ts#L279)）随之变化，tool 层据此决定是否暴露升级字段 |
| 3 | `ctx.subprocess` | `SubprocessRuntime` @ [`packages/subprocess/subprocess/src/index.ts:124`](../../../deepseek-harness/packages/subprocess/subprocess/src/index.ts#L124) | `LocalSubprocessRuntime` @ [`packages/subprocess/subprocess-local/src/index.ts:77`](../../../deepseek-harness/packages/subprocess/subprocess-local/src/index.ts#L77)；`SshSubprocessRuntime` @ [`packages/ssh/subprocess-ssh/src/index.ts:229`](../../../deepseek-harness/packages/ssh/subprocess-ssh/src/index.ts#L229) | `bash-local`（`ctx.subprocess.spawn` @ [`packages/shell/bash-local/src/index.ts:259`](../../../deepseek-harness/packages/shell/bash-local/src/index.ts#L259)）；`terminal-bash`（`ctx.subprocess.spawnTerminal` @ [`packages/terminal/terminal-bash/src/index.ts:195`](../../../deepseek-harness/packages/terminal/terminal-bash/src/index.ts#L195)）；`lsp-stdio`（`inject` @ [`packages/lsp/lsp-stdio/src/index.ts:36`](../../../deepseek-harness/packages/lsp/lsp-stdio/src/index.ts#L36)）；`tool-fs-search`（`inject` @ [`packages/fs/tool-fs-search/src/index.ts:75`](../../../deepseek-harness/packages/fs/tool-fs-search/src/index.ts#L75)）；`inject` @ [`packages/ptc-runtime/ptc-runtime-node/src/index.ts:25`](../../../deepseek-harness/packages/ptc-runtime/ptc-runtime-node/src/index.ts#L25)；三个外部 subagent 后端 @ [packages/subagent/subagent-acp/src/index.ts:22](../../../deepseek-harness/packages/subagent/subagent-acp/src/index.ts#L22) 等 | 可执行文件查找（`resolveExecutable`）、进程/进程组生命周期、stdio 处置、PTY 分配（`spawnTerminal`）、kill 升级——**整条执行底座**。换掉它，bash、PTY、LSP、ripgrep 搜索、PTC、外部 subagent 全部换世界 |
| 4 | `ctx.sandbox` | `SandboxProvider` @ [`packages/sandbox/sandbox/src/index.ts:209`](../../../deepseek-harness/packages/sandbox/sandbox/src/index.ts#L209) | `LocalSandboxProvider` @ [`packages/sandbox/sandbox-local/src/index.ts:271`](../../../deepseek-harness/packages/sandbox/sandbox-local/src/index.ts#L271)；`SshSandboxProvider` @ [`packages/ssh/sandbox-ssh/src/index.ts:10`](../../../deepseek-harness/packages/ssh/sandbox-ssh/src/index.ts#L10) | `bash-sandbox`（`static override inject = ['subprocess','sandbox','sandboxPolicy']` @ [packages/shell/bash-sandbox/src/index.ts:46](../../../deepseek-harness/packages/shell/bash-sandbox/src/index.ts#L46)，调用 `this.ctx.sandbox.confine(['bash','-c',command], ...)` @ [packages/shell/bash-sandbox/src/index.ts:188](../../../deepseek-harness/packages/shell/bash-sandbox/src/index.ts#L188)）；`terminal-bash`（`ctx.get('sandbox')` @ [packages/terminal/terminal-bash/src/index.ts:106](../../../deepseek-harness/packages/terminal/terminal-bash/src/index.ts#L106)）；`sandbox` @ [`packages/api/terminal-controller/src/index.ts:504`](../../../deepseek-harness/packages/api/terminal-controller/src/index.ts#L504)；`inject` @ [`packages/shell/pwsh-sandbox/src/index.ts:53`](../../../deepseek-harness/packages/shell/pwsh-sandbox/src/index.ts#L53) | 内核级（argv 包装）限制的实现与执行完整性判定（`SandboxEnforcement` @ [`packages/sandbox/sandbox/src/index.ts:78`](../../../deepseek-harness/packages/sandbox/sandbox/src/index.ts#L78)）；换 provider 会改变 `confine()` 能包住什么，但不改模型可见的 `sandbox_permissions` 词表 |
| 5 | `ctx.lsp` | `Lsp` @ [`packages/lsp/lsp/src/index.ts:93`](../../../deepseek-harness/packages/lsp/lsp/src/index.ts#L93)（接口 `LspService` @ [`packages/lsp/lsp/src/types.ts:113`](../../../deepseek-harness/packages/lsp/lsp/src/types.ts#L113)） | `registerProvider` @ [`packages/lsp/lsp-stdio/src/index.ts:190`](../../../deepseek-harness/packages/lsp/lsp-stdio/src/index.ts#L190)（`lsp-stdio` 注册） | `tool-lsp`（`inject` @ [`packages/lsp/tool-lsp/src/index.ts:46`](../../../deepseek-harness/packages/lsp/tool-lsp/src/index.ts#L46)，调用 `ctx.lsp.query` @ [`packages/lsp/tool-lsp/src/index.ts:189`](../../../deepseek-harness/packages/lsp/tool-lsp/src/index.ts#L189)） | provider 注册表 + 扩展名→路由表 + 归一化查询结果（`registerProvider` @ [`packages/lsp/lsp/src/index.ts:101`](../../../deepseek-harness/packages/lsp/lsp/src/index.ts#L101)）。换后端（本地 stdio / 远程）时，语言服务器进程与 workspace URI 跟着 fs/subprocess 世界换，但四个模型操作的语义不变 |
| 6 | `ctx.skills` | `SkillRegistry` @ [`packages/skill/skill/src/index.ts:365`](../../../deepseek-harness/packages/skill/skill/src/index.ts#L365) | `skill-filesystem`（`registerProvider` @ [`packages/skill/skill-filesystem/src/index.ts:148`](../../../deepseek-harness/packages/skill/skill-filesystem/src/index.ts#L148)，实现类 `FileSystemSkillProvider` @ [`packages/skill/skill-filesystem/src/index.ts:162`](../../../deepseek-harness/packages/skill/skill-filesystem/src/index.ts#L162)）；`registerProvider` @ [`packages/skill/skill-office/src/index.ts:110`](../../../deepseek-harness/packages/skill/skill-office/src/index.ts#L110)；`registerProvider` @ [`packages/experimental/skill-badge/src/index.ts:59`](../../../deepseek-harness/packages/experimental/skill-badge/src/index.ts#L59)；`sandbox-windows-acl` 的 ACL 诊断 skill 经 `sandbox-local` 注册 @ [packages/sandbox/sandbox-local/src/index.ts:321](../../../deepseek-harness/packages/sandbox/sandbox-local/src/index.ts#L321) | `tool-skill`（`inject` @ [`packages/skill/tool-skill/src/index.ts:28`](../../../deepseek-harness/packages/skill/tool-skill/src/index.ts#L28)，读 `ctx.skills.list` @ [`packages/skill/tool-skill/src/index.ts:155`](../../../deepseek-harness/packages/skill/tool-skill/src/index.ts#L155) 与 `ctx.skills.get` @ [`packages/skill/tool-skill/src/index.ts:162`](../../../deepseek-harness/packages/skill/tool-skill/src/index.ts#L162)）；`inject` @ [`packages/extensions/plugin-recommendations/src/index.ts:24`](../../../deepseek-harness/packages/extensions/plugin-recommendations/src/index.ts#L24)；`inject` @ [`packages/extensions/creation-recommendations/src/index.ts:27`](../../../deepseek-harness/packages/extensions/creation-recommendations/src/index.ts#L27)；`inject` @ [`packages/connector/upstream-skills/src/index.ts:52`](../../../deepseek-harness/packages/connector/upstream-skills/src/index.ts#L52) | 目录来源与分层（global/preset 层、`ScopedLayers`）、排名与冲突消解、正文按需加载；换 provider 不影响 `tool-skill` 的 schema |
| 7 | `ctx.web` | `WebRuntime` @ [`packages/web/web/src/index.ts:104`](../../../deepseek-harness/packages/web/web/src/index.ts#L104) | `web-search-deepseek`（`ctx.web.registerSearchProvider` @ [`packages/web/web-search-deepseek/src/index.ts:194`](../../../deepseek-harness/packages/web/web-search-deepseek/src/index.ts#L194)）；`registerSearchProvider` @ [`packages/web/web-deepseek-api/src/index.ts:178`](../../../deepseek-harness/packages/web/web-deepseek-api/src/index.ts#L178)；`web-fetch-http`（`registerFetchProvider` @ [`packages/web/web-fetch-http/src/index.ts:93`](../../../deepseek-harness/packages/web/web-fetch-http/src/index.ts#L93)） | `tool-web`（`inject` @ [`packages/web/tool-web/src/index.ts:28`](../../../deepseek-harness/packages/web/tool-web/src/index.ts#L28)；就绪判定 `ctx.web.searchReady()` / `fetchReady()` @ [packages/web/web/src/index.ts:220](../../../deepseek-harness/packages/web/web/src/index.ts#L220)、:261） | 搜索/抓取的 provider 选择规则（按模型路由会话、`ready()` 参与判断）、超时与大小上限；模型可见的 `web_search`/`web_fetch` 名字与 schema 不动 |
| 8 | `ctx.ssh` | `SshConnection` @ [`packages/ssh/ssh/src/index.ts:59`](../../../deepseek-harness/packages/ssh/ssh/src/index.ts#L59) | **缺 Provider**（`SshConnection` 自带实现，`Config` @ [`packages/ssh/ssh/src/index.ts:60`](../../../deepseek-harness/packages/ssh/ssh/src/index.ts#L60)；仓库内无 `extends SshConnection`，`super(ctx,'ssh')` 的另外三处命中全在 tests/）》 | `inject` @ [`packages/ssh/fs-ssh/src/index.ts:17`](../../../deepseek-harness/packages/ssh/fs-ssh/src/index.ts#L17)（`fs-ssh`）；`inject` @ [`packages/ssh/subprocess-ssh/src/index.ts:230`](../../../deepseek-harness/packages/ssh/subprocess-ssh/src/index.ts#L230)；`inject` @ [`packages/ssh/sandbox-ssh/src/index.ts:11`](../../../deepseek-harness/packages/ssh/sandbox-ssh/src/index.ts#L11) | 一条认证过的 OpenSSH 连接 + 已安装 helper 的身份/摘要校验 + 独立转发流 + 断连清理；换它等于换「哪台远端机器」，三兄弟 provider 必须同时换（否则 fs 与 subprocess 不同世界） |
| 9 | `ctx.terminals` | `TerminalSessionService` @ [`packages/terminal/terminal/src/index.ts:87`](../../../deepseek-harness/packages/terminal/terminal/src/index.ts#L87) | `terminal-bash`（`ctx.terminals.registerBackend(...)` @ [packages/terminal/terminal-bash/src/index.ts:240](../../../deepseek-harness/packages/terminal/terminal-bash/src/index.ts#L240)，后端类 `BashTerminalBackend` @ [`packages/terminal/terminal-bash/src/index.ts:187`](../../../deepseek-harness/packages/terminal/terminal-bash/src/index.ts#L187)）；`registerBackend` @ [`packages/experimental/terminal-panel/src/index.ts:34`](../../../deepseek-harness/packages/experimental/terminal-panel/src/index.ts#L34) | `inject` @ [`packages/experimental/tool-terminal/src/index.ts:30`](../../../deepseek-harness/packages/experimental/tool-terminal/src/index.ts#L30)；`inject` @ [`packages/shell/tool-bash-persistent/src/index.ts:445`](../../../deepseek-harness/packages/shell/tool-bash-persistent/src/index.ts#L445)；`inject` @ [`packages/shell/tool-pwsh-persistent/src/index.ts:455`](../../../deepseek-harness/packages/shell/tool-pwsh-persistent/src/index.ts#L455) | 按 backend type 注册的 PTY 后端族 + 精确 Agent 归属的会话身份、命名、清理；换后端不改 tool 层的 send/read/kill 语义 |
| 10 | `ctx.jobs` | `JobRegistry` @ [`packages/jobs/jobs/src/index.ts:89`](../../../deepseek-harness/packages/jobs/jobs/src/index.ts#L89)（抽象类，直构即抛：`is the abstract job registry seam` @ [packages/jobs/jobs/src/index.ts:95](../../../deepseek-harness/packages/jobs/jobs/src/index.ts#L95)） | `LocalJobRegistry` @ [`packages/jobs/jobs-local/src/index.ts:140`](../../../deepseek-harness/packages/jobs/jobs-local/src/index.ts#L140) | `inject` @ [`packages/jobs/tool-jobs/src/index.ts:34`](../../../deepseek-harness/packages/jobs/tool-jobs/src/index.ts#L34)；`inject` @ [`packages/api/job-controller/src/index.ts:44`](../../../deepseek-harness/packages/api/job-controller/src/index.ts#L44)（Host 面）；`tool-bash`（`ctx.get('jobs')` @ [packages/shell/tool-bash/src/index.ts:668](../../../deepseek-harness/packages/shell/tool-bash/src/index.ts#L668)）；`get` @ [`packages/shell/tool-pwsh/src/index.ts:650`](../../../deepseek-harness/packages/shell/tool-pwsh/src/index.ts#L650)；`tool-terminal`（`ctx.get('jobs')` @ [packages/experimental/tool-terminal/src/index.ts:263](../../../deepseek-harness/packages/experimental/tool-terminal/src/index.ts#L263)）；`tool-workflow`（`ctx.get('jobs')` @ [packages/workflow/tool-workflow/src/index.ts:273](../../../deepseek-harness/packages/workflow/tool-workflow/src/index.ts#L273)） | 任务 id、所有权、轮询、保留窗口与结算、输出环、通知；换 registry 时后台 bash/pwsh/PTY/workflow 的后台化能力一起换 |
| 11 | `ctx.compaction` | `CompactionEngine` @ [`packages/compaction/compaction/src/index.ts:119`](../../../deepseek-harness/packages/compaction/compaction/src/index.ts#L119) | `BasicCompactionEngine` @ [`packages/compaction/compaction-basic/src/index.ts:137`](../../../deepseek-harness/packages/compaction/compaction-basic/src/index.ts#L137) | `command-compact`（`inject` @ [`packages/compaction/command-compact/src/index.ts:13`](../../../deepseek-harness/packages/compaction/command-compact/src/index.ts#L13)，调 `ctx.compaction.compactNow` @ [`packages/compaction/command-compact/src/index.ts:68`](../../../deepseek-harness/packages/compaction/command-compact/src/index.ts#L68)） | 触发策略、保留策略、摘要算法、替换区间（`compactIfNeeded`/`compactNow`/`compactRegion`），以及 `compaction/*` 事件族的产生侧；换引擎时 `/compact` 命令与自动压缩的观感一起换 |
| 12 | `ctx.workflowEngine` | `WorkflowEngine` @ [`packages/workflow/workflow/src/index.ts:163`](../../../deepseek-harness/packages/workflow/workflow/src/index.ts#L163) | `PtcWorkflowEngine` @ [`packages/workflow/workflow-ptc/src/index.ts:105`](../../../deepseek-harness/packages/workflow/workflow-ptc/src/index.ts#L105)（`export default` @ [packages/workflow/workflow-ptc/src/index.ts:195](../../../deepseek-harness/packages/workflow/workflow-ptc/src/index.ts#L195)） | `tool-workflow`（`inject` @ [`packages/workflow/tool-workflow/src/index.ts:43`](../../../deepseek-harness/packages/workflow/tool-workflow/src/index.ts#L43)）；`inject` @ [`packages/experimental/tool-ralph/src/index.ts:19`](../../../deepseek-harness/packages/experimental/tool-ralph/src/index.ts#L19) | 脚本解析与执行、`workflow/*` 生命周期事件、与 `ctx.subagents` 的扇出衔接；换引擎不改 `workflow` 工具的参数形状 |
| 13 | `ctx.spillStore` | `SpillStore` @ [`packages/spill/spill/src/index.ts:45`](../../../deepseek-harness/packages/spill/spill/src/index.ts#L45) | `LocalSpillStore` @ [`packages/spill/spill-local/src/index.ts:66`](../../../deepseek-harness/packages/spill/spill-local/src/index.ts#L66) | `spill-policy`（`ctx.get('spillStore')` @ [packages/spill/spill-policy/src/index.ts:102](../../../deepseek-harness/packages/spill/spill-policy/src/index.ts#L102)）；`tool-fs-search`（`ctx.get('spillStore')` @ [packages/fs/tool-fs-search/src/search-core.ts:387](../../../deepseek-harness/packages/fs/tool-fs-search/src/search-core.ts#L387)）；`get` @ [`packages/context/session-reference/src/index.ts:368`](../../../deepseek-harness/packages/context/session-reference/src/index.ts#L368) | 落盘位置、命名与穿越防护、locator 与 `retrievalHint` 的形态、清理扫描；换后端会改变模型看到的「完整输出在哪」，但不改 spill 阈值策略 |
| 14 | `ctx.storage` | `Storage` @ [`packages/storage/storage/src/index.ts:47`](../../../deepseek-harness/packages/storage/storage/src/index.ts#L47) | `register` @ [`packages/storage/storage-json/src/index.ts:112`](../../../deepseek-harness/packages/storage/storage-json/src/index.ts#L112)（`storage-json`）；`register` @ [`packages/storage/storage-sqlite/src/index.ts:175`](../../../deepseek-harness/packages/storage/storage-sqlite/src/index.ts#L175)（`storage-sqlite`） | `storage-domain`（`inject = ['storage']` @ [packages/storage/storage-domain/src/index.ts:44](../../../deepseek-harness/packages/storage/storage-domain/src/index.ts#L44)，`ctx.storage.mount('domain', facility)` @ [packages/storage/storage-domain/src/index.ts:226](../../../deepseek-harness/packages/storage/storage-domain/src/index.ts#L226)） | 介质（文件树 / SQLite）、单元与表命名规范、原子写与版本戳；`Storage` 本身把「后端表」与「数据形态表」分开（`readonly backend: BackendRegistry` @ [packages/storage/storage/src/index.ts:49](../../../deepseek-harness/packages/storage/storage/src/index.ts#L49)、`mount` @ [`packages/storage/storage/src/index.ts:64`](../../../deepseek-harness/packages/storage/storage/src/index.ts#L64)），换后端不动上层 domain |

**关于第 8 行「缺 Provider」的判定依据**：`SshConnection` 是 `Service` 子类且自身 `super(ctx, 'ssh')`，它同时扮演 Definition 与该 key 的唯一实现；仓库内 `packages/ssh/ssh` 之外没有任何 `extends SshConnection`，`super(ctx, 'ssh')` 的另外三处命中都在 `tests/`。所以严格按三角法，这条缝**当前是「Definition + 内建实现 + 3 个 Consumer」**，即 Provider 角色没有独立包。这与 `approval`（`implementations: []`，answerer 是 listener）同类，但 `ssh` 的实现是具体类而不是 listener 链。生成文档把 `ssh` 标成 `core` 而不是 `seam`（@ [scripts/gen-doc-graphs.ts:931](../../../deepseek-harness/scripts/gen-doc-graphs.ts#L931)），与这个观察一致。

### 3.3 必答 1：换一个 fs provider 为什么让 bash、PTY、LSP 一起搬家

**结论**：因为 `ctx.fs` 与 `ctx.subprocess` 共同定义**一个执行世界（execution world）**，上层 bash / PTY / LSP 只消费这两个接口、从不点名 provider；fs 一换，只要 subprocess 同步换，这套坐标就整体搬走。

**代码证据链**（四层，逐层可查）：

1. **契约层声明「一个执行世界」**。`SubprocessRuntime` 的类注释第一条就是 `Executable paths belong to one execution world shared with the mounted filesystem provider`（@ [packages/subprocess/subprocess/src/index.ts:102](../../../deepseek-harness/packages/subprocess/subprocess/src/index.ts#L102)）。`FileSystem` 的模块注释是 `Filesystem Service Definition for one execution world`（@ [packages/fs/fs/src/index.ts:2](../../../deepseek-harness/packages/fs/fs/src/index.ts#L2)）。
2. **fs 把「别的能力能用的路径」显式导出为方法**，而不是让消费者去猜 target 的内部表示：
   - `abstract processPath(target: FsTarget): string` —— `Return the canonical absolute path a subprocess in this filesystem's execution world can open`（@ [packages/fs/fs/src/index.ts:170](../../../deepseek-harness/packages/fs/fs/src/index.ts#L170)）；
   - `abstract fileUrl(target: FsTarget): string` —— 后端拥有 URI 编码，因为 host 平台可能与执行平台不同（@ [packages/fs/fs/src/index.ts:192](../../../deepseek-harness/packages/fs/fs/src/index.ts#L192)）；
   - `processPathFromHostPath(hostPath)` —— 只有同世界的后端才返回路径，基类返回 `undefined`（@ [packages/fs/fs/src/index.ts:180](../../../deepseek-harness/packages/fs/fs/src/index.ts#L180)、:182）。
3. **上层容器把这三个方法当作「自己的 cwd / URI」**：
   - `working-directory` 用 `fs.resolve` + `fs.stat` 校验目录后，**用 `fs.processPath` 作为 Session 的工作目录**（`return this.ctx.fs.processPath(target)` @ [packages/session/working-directory/src/index.ts:271](../../../deepseek-harness/packages/session/working-directory/src/index.ts#L271)）；
   - `tool-bash` 每次执行前取 `ctx.workingDirectory.ensure(...)`（@ [packages/shell/tool-bash/src/index.ts:612](../../../deepseek-harness/packages/shell/tool-bash/src/index.ts#L612)）填 `workdir`；`terminal-bash` 同样用 `workingDirectory.ensure` 作为 PTY cwd（@ [packages/terminal/terminal-bash/src/index.ts:213](../../../deepseek-harness/packages/terminal/terminal-bash/src/index.ts#L213)）；
   - `lsp-stdio` 把 fs 的路径与 URI 直接塞进 LSP 初始化：`canonicalPath: fs.processPath(target)` 与 `fileUrl: fs.fileUrl(target)`（@ [packages/lsp/lsp-stdio/src/host.ts:63](../../../deepseek-harness/packages/lsp/lsp-stdio/src/host.ts#L63)、:64）。
4. **生产实现证实「同世界」是部署约定，不是建议**。SSH helper 在自己的远端进程里同时挂三件套：`SandboxedFileSystem`、`LocalSubprocessRuntime`、`LocalSandboxProvider`（@ [packages/ssh/ssh/src/helper.ts:32](../../../deepseek-harness/packages/ssh/ssh/src/helper.ts#L32)、:33、:34），随后所有远端请求都打到这三个本地 key 上（`ctx.fs.resolve` @ [packages/ssh/ssh/src/helper.ts:92](../../../deepseek-harness/packages/ssh/ssh/src/helper.ts#L92)、`ctx.subprocess.resolveExecutable` @ [packages/ssh/ssh/src/helper.ts:146](../../../deepseek-harness/packages/ssh/ssh/src/helper.ts#L146)、`ctx.sandbox.confine` @ [packages/ssh/ssh/src/helper.ts:160](../../../deepseek-harness/packages/ssh/ssh/src/helper.ts#L160)）。也就是说「远端世界」= 远端进程里的本地三件套。

**为什么这么设计**。Agent Note 的问题陈述：fs 与 subprocess 两条缝已经能替换，但 PTY 和 LSP 仍直接调 host 的 Node API，于是「远端执行」看起来需要各写一套 PTY/LSP 包——那些包只会是浅适配器，重复已有消费者只为替换文件与进程操作（`Problem` @ .agents/notes/implemented/architecture/2026-07-28-portable-execution-world-consumers.md:7-13）。决策原文：`ctx.fs` 与 `ctx.subprocess` 一起定义一个执行世界，同时挂载的 provider 必须描述同一个路径命名空间、可执行文件、进程与终端会话；更高层能力消费这两个接口而不点名 provider（@ .agents/notes/implemented/architecture/2026-07-28-portable-execution-world-consumers.md:17）。`docs/architecture.md` 把结果压成一句话：文件系统与子进程 provider 共享一个执行世界，所以把它们指向远端沙箱时，Bash、PTY、LSP 一起搬过去，且没有任何 provider fork（@ docs/architecture.md:146）。

**常见误解：以为存在运行时「同世界校验」**。代码里**没有**这样的断言。`bash-sandbox` 只在沙箱不可用时抛错（`requires a ctx.sandbox provider in the execution world` @ [packages/terminal/terminal-bash/src/index.ts:108](../../../deepseek-harness/packages/terminal/terminal-bash/src/index.ts#L108) 是 terminal 的同构检查，不是世界一致性检查），`ptc-runtime-node` 只在 bootstrap 缺失时报 `unavailable in the subprocess execution world`（@ [packages/ptc-runtime/ptc-runtime-node/src/launch.ts:59](../../../deepseek-harness/packages/ptc-runtime/ptc-runtime-node/src/launch.ts#L59)）。一致性靠**部署约定 + 文档**：`packages/api/workspace-files/README.md` 明确写「subprocess provider 必须执行 Host 打包的二进制并共享文件系统工作区；否则搜索失败，包括缺少该路径的 SSH profile」（@ packages/api/workspace-files/README.md:169），`docs/subsystems/ssh.md` 则把整套坐标（文件身份、可执行查找、进程 cwd、沙箱 workspace root、LSP file URL）列成「都指向 SSH host」（@ docs/subsystems/ssh.md:9）。所以「一起搬家」是**能力耦合**，不是运行时强制。

### 3.4 必答 2：哪些包同时扮演三个角色？违例风险与判定脚本

**同一缝内的多角色**（合法，Agent Note 明确允许：`A package may own multiple roles` @ .agents/notes/implemented/architecture/2026-06-13-capability-seams.md:29）：

| 包 | 同缝内角色 | 证据 |
|----|-----------|------|
| `terminal-bash` | Provider + Consumer | 既是 `terminals` 的后端提供者（`registerBackend` @ [packages/terminal/terminal-bash/src/index.ts:240](../../../deepseek-harness/packages/terminal/terminal-bash/src/index.ts#L240)），又注入 `terminals`/`subprocess`/`sandboxPolicy`/`workingDirectory`（@ [packages/terminal/terminal-bash/src/index.ts:28](../../../deepseek-harness/packages/terminal/terminal-bash/src/index.ts#L28)） |
| `terminal-panel` | Provider + Consumer | `registerBackend` @ [packages/experimental/terminal-panel/src/index.ts:34](../../../deepseek-harness/packages/experimental/terminal-panel/src/index.ts#L34) + `inject` 含 `terminals` @ [packages/experimental/terminal-panel/src/index.ts:22](../../../deepseek-harness/packages/experimental/terminal-panel/src/index.ts#L22) |
| `bash-sandbox` | Provider（shell）+ Consumer（sandbox/sandboxPolicy/subprocess） | `extends LocalBashExecutor` @ [packages/shell/bash-sandbox/src/index.ts:45](../../../deepseek-harness/packages/shell/bash-sandbox/src/index.ts#L45)，`static override inject = ['subprocess','sandbox','sandboxPolicy']` @ :46 |
| `pwsh-sandbox` | 同上 | `SandboxPwshExecutor` @ [packages/shell/pwsh-sandbox/src/index.ts:52](../../../deepseek-harness/packages/shell/pwsh-sandbox/src/index.ts#L52)，`inject` @ :53 |
| `fs-sandbox` | Provider（fs）+ Consumer（sandboxPolicy） | `extends LocalFileSystem` @ [packages/fs/fs-sandbox/src/index.ts:55](../../../deepseek-harness/packages/fs/fs-sandbox/src/index.ts#L55)，`static inject = ['sandboxPolicy']` @ :56 |
| `fs-ssh` / `subprocess-ssh` / `sandbox-ssh` | 各自缝的 Provider + `ssh` 缝的 Consumer | `SshFileSystem` @ [packages/ssh/fs-ssh/src/index.ts:16](../../../deepseek-harness/packages/ssh/fs-ssh/src/index.ts#L16) + `inject ['ssh','sandboxPolicy']` @ :17；`SshSubprocessRuntime` @ [packages/ssh/subprocess-ssh/src/index.ts:229](../../../deepseek-harness/packages/ssh/subprocess-ssh/src/index.ts#L229) + `inject ['ssh']` @ :230；`SshSandboxProvider` @ [packages/ssh/sandbox-ssh/src/index.ts:10](../../../deepseek-harness/packages/ssh/sandbox-ssh/src/index.ts#L10) + `inject ['ssh']` @ :11 |
| `lsp-stdio` | Provider（lsp）+ Consumer（fs/subprocess） | `inject = ['fs','lsp','subprocess']` @ [packages/lsp/lsp-stdio/src/index.ts:36](../../../deepseek-harness/packages/lsp/lsp-stdio/src/index.ts#L36) + `registerProvider` @ :190 |
| `storage-json` / `storage-sqlite` | Provider + Consumer（同一 key） | `register('json', backend)` @ [packages/storage/storage-json/src/index.ts:112](../../../deepseek-harness/packages/storage/storage-json/src/index.ts#L112) + `inject = ['storage']` @ :20；SQLite 同形 @ [packages/storage/storage-sqlite/src/index.ts:175](../../../deepseek-harness/packages/storage/storage-sqlite/src/index.ts#L175)、:21 |
| `compaction-basic` | Provider + Consumer（**跨**它的内部事件，而非同 key） | `BasicCompactionEngine extends CompactionEngine` @ [packages/compaction/compaction-basic/src/index.ts:137](../../../deepseek-harness/packages/compaction/compaction-basic/src/index.ts#L137)；它是**事件**消费者（`agent/pre-step` @ :191、`agent/request-error` @ :240），源码中零处 `ctx.compaction` |

**同一个包跨不同缝同时是三件事**——真正容易被忽略的是这一类：

- **`sandbox-local`**：`sandbox` 的 Provider（@ [packages/sandbox/sandbox-local/src/index.ts:271](../../../deepseek-harness/packages/sandbox/sandbox-local/src/index.ts#L271)），同时在 Windows 分支上给 `skills` 缝充当 Provider（`ctx.inject(['skills'], skillsCtx => registerAclDiagnosisSkill(skillsCtx))` @ [packages/sandbox/sandbox-local/src/index.ts:321](../../../deepseek-harness/packages/sandbox/sandbox-local/src/index.ts#L321)），并且它自己 import 了 `sandbox-windows-acl` 的机制库（@ [packages/sandbox/sandbox-local/src/index.ts:40](../../../deepseek-harness/packages/sandbox/sandbox-local/src/index.ts#L40)）。一条缝的 provider 顺手成为另一条缝的 provider，是「能力缝之间的横向依赖」，不是违例，但会让「卸掉 skills 会不会连带影响沙箱」这种问题变成真问题（答案：不会，`ctx.inject` 是可选的）。
- **`ssh`**：`ssh` key 的 Definition + 唯一实现，同时 `helper.ts` 内挂载并使用 `fs`/`subprocess`/`sandbox` 三套本地 provider（@ [packages/ssh/ssh/src/helper.ts:28-34](../../../deepseek-harness/packages/ssh/ssh/src/helper.ts#L28-L34)）。它既是 1 条缝的全部，又是另外 3 条缝的 Consumer——只是这些消费发生在**远端 helper 进程**里，不是 Host 进程。
- **`job-controller`**：Host 面 `api-job-controller` 是 `jobs` 的 Consumer（`static inject = ['jobs','typert']` @ [packages/api/job-controller/src/index.ts:44](../../../deepseek-harness/packages/api/job-controller/src/index.ts#L44)），Client 面 `ClientJobs` 又**自己 `provide` 了一个 `jobs`**（`super(ctx, 'jobs')` @ [packages/api/job-controller/src/client/service.ts:108](../../../deepseek-harness/packages/api/job-controller/src/client/service.ts#L108)）。这是「Host 缝 → 传输 → Client 同名缝」的镜像，两边不是同一个 Service 实例；把它当成「同一个服务跨端」来读会得出错误结论。

**违例风险的三种真实形态**：

1. **Definition 直构（缝被当成插件加载）**。`JobRegistry` 用构造函数里的 `new.target` 检查把这条堵死：`abstract` 在运行时被擦除，若组装行点名抽象包，就会注册一个没有方法实现的 `ctx.jobs` 并在远处失败，所以它在加载期直接抛 `is the abstract job registry seam; load an implementation such as @deepseek-ai/dsh-jobs-local instead`（@ [packages/jobs/jobs/src/index.ts:95](../../../deepseek-harness/packages/jobs/jobs/src/index.ts#L95)）。这是仓库里唯一一条**显式**的缝自检代码。
2. **Provider 泄露给 Consumer**。规则是「Consumers inject the service key and never import provider-specific types」（@ .agents/notes/implemented/architecture/2026-06-13-capability-seams.md:21）。反例形态在仓库里存在但都属于「组合而非消费」：`dingtalk` 直接 `ctx.plugin(SkillFilesystem, {...})`（@ [packages/connector/dingtalk/src/index.ts:96](../../../deepseek-harness/packages/connector/dingtalk/src/index.ts#L96)），`agent-loop-testkit` 直接挂 `FsLocal`（@ [packages/test-support/agent-loop-testkit/src/index.ts:22](../../../deepseek-harness/packages/test-support/agent-loop-testkit/src/index.ts#L22)）。它们是在**装配**provider，不是在消费 provider 的类型，因此不违例；`bash-sandbox` 继承 `LocalBashExecutor` 则是 provider 之间的实现复用，也不违例。真正会违例的是「Consumer 里出现 `instanceof LocalFileSystem` 或 import `dsh-fs-local` 的具体类型」这类写法——本树在 `packages/` 生产代码中未观察到（唯一命中是 `fs-sandbox` 继承父类）。
3. **一个角色都不缺但边错**。`compaction` 是最典型的：Definition 在 `compaction`，Provider 在 `compaction-basic`，而 Consumer 生成文档只列了 `compaction-basic` 自己（`consumers: ['compaction-basic']` @ [scripts/gen-doc-graphs.ts:1028](../../../deepseek-harness/scripts/gen-doc-graphs.ts#L1028) 区块）；但代码里 `compaction-basic` **从不读 `ctx.compaction`**，真正的消费者是 `command-compact`（@ [packages/compaction/command-compact/src/index.ts:13](../../../deepseek-harness/packages/compaction/command-compact/src/index.ts#L13)、:68），而 `command-compact` 在 `SERVICE_ROLES` 里没有出现。也就是说这条缝的三角**成立但被记错**：Provider 被误当成 Consumer，真正的 Consumer 漏登记。这是「文档分类 vs 代码事实」的冲突，本文按代码记录（见 §3.9 与 §7）。

**仓库里的判定脚本**（三处，都是静态检查，不是运行时）：

- `assertServiceRolesComplete`（@ [scripts/gen-doc-graphs.ts:1252](../../../deepseek-harness/scripts/gen-doc-graphs.ts#L1252)）：把「从 Cordis 声明发现的服务 key 集合」与「`SERVICE_ROLES` 人工分类集合」做**双向**比对，缺分类报 `missing service role classification`，多分类报 `stale service role classification`，都直接 `throw`。它由 `renderCapabilitySeams` 在生成文档时调用（@ [scripts/gen-doc-graphs.ts:1266](../../../deepseek-harness/scripts/gen-doc-graphs.ts#L1266)），所以 `docs/capability-seams.md` 的每一行都被这条守卫覆盖。**它只校验「key 有没有被分类」，不校验「implementations/consumers 列得对不对」**——这正是上面 `compaction` 能出错的原因。
- `gen-config-catalog` 的 seam 分类：抽象默认导出的包被归为 `seam`（`kind = 'seam'` @ [scripts/gen-config-catalog.ts:795](../../../deepseek-harness/scripts/gen-config-catalog.ts#L795)），归入「不可直接加载」的 Seam packages 段（`Abstract service classes — a deployment loads a concrete implementation package instead` @ [scripts/gen-config-catalog.ts:981](../../../deepseek-harness/scripts/gen-config-catalog.ts#L981)）。这是**按抽象性**判定，不看三角。
- `verify-plugin-entry-exports` 明确豁免抽象默认类：`a default export that is not a class, and an abstract default class, which defines a capability seam that providers extend`（@ [scripts/verify-plugin-entry-exports.ts:16-17](../../../deepseek-harness/scripts/verify-plugin-entry-exports.ts#L16-L17)）。这是**按导出形态**判定，同样不看三角。

结论：仓库**没有**任何脚本校验「一条缝是否真的有 Provider 和 Consumer」。三条现存判定分别覆盖「key 已分类」「抽象类不可加载」「抽象默认导出不算泄露 API」，三角的第二、三条边靠评审与 Agent Note 约束。

### 3.5 必答 3：`ctx.get(name)` 与 `ctx.<key>` 的拓扑后果差异

**两条路径在 Cordis 里是两套解析**：

- `ctx.<key>` 走 Context 代理的 `get` 陷阱（`static handler: ProxyHandler<Context>` @ [vendor/cordis/src/reflect.ts:187](../../../deepseek-harness/vendor/cordis/src/reflect.ts#L187)）。它先看自有属性，再走 `internal/get` waterfall（@ [vendor/cordis/src/reflect.ts:207](../../../deepseek-harness/vendor/cordis/src/reflect.ts#L207)），兜底 `locate(defSite, prop)`（@ [vendor/cordis/src/reflect.ts:208](../../../deepseek-harness/vendor/cordis/src/reflect.ts#L208)）；找不到就抛 `cannot get property "${prop}" without inject`（@ [vendor/cordis/src/reflect.ts:196](../../../deepseek-harness/vendor/cordis/src/reflect.ts#L196)），服务声明了但 fiber 未激活则改写成 `cannot get required service "${prop}" in inactive context`（@ [vendor/cordis/src/reflect.ts:209](../../../deepseek-harness/vendor/cordis/src/reflect.ts#L209)）。
- `ctx.get(name)` 走 `ReflectService.get`（`get(name: string, strict = true)` @ [vendor/cordis/src/reflect.ts:280](../../../deepseek-harness/vendor/cordis/src/reflect.ts#L280)），实现是 `this._getImpl(name, strict)`（@ [vendor/cordis/src/reflect.ts:284](../../../deepseek-harness/vendor/cordis/src/reflect.ts#L284)）——**直接查 isolate key 对应的全局 store**（`this.store` @ [vendor/cordis/src/reflect.ts:286](../../../deepseek-harness/vendor/cordis/src/reflect.ts#L286)），`strict` 只额外要求提供方 fiber 处于 ACTIVE（@ [vendor/cordis/src/reflect.ts:288](../../../deepseek-harness/vendor/cordis/src/reflect.ts#L288)），否则返回 `undefined`。它**不做 fiber 祖先遍历**。

**`locate` 的遍历是「祖先 + inject 声明」**（@ [vendor/cordis/src/reflect.ts:158](../../../deepseek-harness/vendor/cordis/src/reflect.ts#L158)）：从当前 fiber 起，先看本 fiber 的 provisions，再看 `fiber.committed`，**只有 `name in fiber.inject` 时才承认这个 fiber 有权访问**（`if (impl || name in fiber.inject) return { fiber, impl }` @ [vendor/cordis/src/reflect.ts:173](../../../deepseek-harness/vendor/cordis/src/reflect.ts#L173)），然后才向父 fiber 爬，爬到 `!fiber.runtime` 就返回 `undefined`。

**拓扑后果**（这是必答的核心）：

| 维度 | `ctx.<key>` | `ctx.get('key')` |
|---|---|---|
| 解析范围 | 当前 fiber 的祖先链（`locate` 的 `fiber = fiber.parent.fiber` @ [vendor/cordis/src/reflect.ts:175](../../../deepseek-harness/vendor/cordis/src/reflect.ts#L175)） | 全局 isolate store，与 fiber 位置无关 |
| 是否要求 `inject` | 是。没声明就是运行时抛错，不是编译错误 | 否。这正是「可选服务」的合法读取方式 |
| 缺失时 | 抛 `cannot get property ...` / `... in inactive context` | 返回 `undefined` |
| 跨 shadow 边界 | 会失败。`ctx.get` 返回的是 traceable 代理，方法调用经 `createShadowMethod`（@ [vendor/cordis/src/utils.ts:161](../../../deepseek-harness/vendor/cordis/src/utils.ts#L161)）把 `this` 换成 shadow，shadow 上的 `ctx` 指向定义侧 fiber，于是 `this.ctx.<key>` 从**定义侧**的祖先链开始走 | 不受影响，仍查全局 store |
| 装填时机（拓扑） | 消费者 fiber 会 **PENDING 直到服务出现**：`_refresh()` 遍历 `this.inject`，任何一个缺失就把 epoch 设成 `INACTIVE`（@ [vendor/cordis/src/fiber.ts:639](../../../deepseek-harness/vendor/cordis/src/fiber.ts#L639)、:644），fiber 初始状态是 `FiberState.PENDING`（@ [vendor/cordis/src/fiber.ts:222](../../../deepseek-harness/vendor/cordis/src/fiber.ts#L222)） | 消费者 fiber **不等待**，先以「无该能力」的形态激活，服务后到时靠重新读取或 `ctx.inject([...], cb)` 回调切换 |

**后果的两种落地形态**（都在仓库里有生产代码）：

1. **`ctx.get` + 可选能力降级**。`tool-bash` 在 `ctx.get('jobs') === undefined` 时先注册「仅前台」的工具，然后 `ctx.inject(['jobs'], jobCtx => {...})` 在注册表出现时替换成 job-backed 版本，并在 jobs 卸载时换回（@ [packages/shell/tool-bash/src/index.ts:668-670](../../../deepseek-harness/packages/shell/tool-bash/src/index.ts#L668-L670)）。`tool-fs-search` 把 `spillStore` 写成「可选、用 `ctx.get()` 读」（@ [packages/fs/tool-fs-search/src/index.ts:74](../../../deepseek-harness/packages/fs/tool-fs-search/src/index.ts#L74)，读取 @ [packages/fs/tool-fs-search/src/search-core.ts:387](../../../deepseek-harness/packages/fs/tool-fs-search/src/search-core.ts#L387)），缺失时只 `logger.warn`（@ [packages/fs/tool-fs-search/src/search-core.ts:389](../../../deepseek-harness/packages/fs/tool-fs-search/src/search-core.ts#L389)）。
2. **`ctx.<key>` + 硬依赖**。`tool-fs` 把 `fs` 写进 `inject`（@ [packages/fs/tool-fs/src/index.ts:27](../../../deepseek-harness/packages/fs/tool-fs/src/index.ts#L27)），`tool-jobs` 把 `jobs` 写进 `inject`（@ [packages/jobs/tool-jobs/src/index.ts:34](../../../deepseek-harness/packages/jobs/tool-jobs/src/index.ts#L34)）——它们宁可让整个插件 PENDING 也不做降级，因为「没有文件系统 / 没有 job 注册表」下工具没有可用的语义。

**规则出处**：`packages/AGENTS.md` 把它写成硬规则——「可选服务用 `ctx.get(name)`；`ctx.<name>` 只留给已声明的注入，因为属性代理对拓扑敏感，而严格的 `ctx.get` 读全局服务存储」（@ packages/AGENTS.md:6）。postmortem 0001 记录了这条规则的代价：ACP 的 `session/load` 因为 `AgentLoop` 用 `this.ctx.sessionPersistence` 读一个未注入的兄弟分支服务，经 shadow 后祖先遍历到 root 就抛 `cannot get property "sessionPersistence" without inject`；修复正是改成 `ctx.get('sessionPersistence')`（@ docs/postmortem/0001-acp-default-export-drops-inject.md:111）。

**常见误解 1：「`ctx.get` 更弱/更不安全」**。相反，它是**唯一**能读「不在我 inject 里、但可能已经挂载」的服务的合法方式，且默认 `strict = true` 保证半拆卸期不会拿到已失效实例。反过来，`ctx.<key>` 在「服务确实注入」时更强：它让 fiber 等待并提供编译期类型收窄。

**常见误解 2：「`ctx.get` 能看见一切」**。不能。`isolate` 换 realm 之后，`ctx.get` 也看不见——preset 侧的 meter 就躲在 isolate realm 里，对 `ctx.get` 不可见（@ .agents/notes/implemented/architecture/2026-08-10-host-plane-ownership-after-presets.md:27）。`ctx.get` 解决的是**fiber 拓扑**问题，不是 **isolate 边界**问题。

**常见误解 3：「`ctx.get` 可以用在任意位置」**。可以，但会丢掉「等待 + 自动重挂」这一层：需要「服务出现时切换行为、消失时回退」的场景应配 `ctx.inject([...], cb)`（如 `tool-bash`），只读一次的场景才直接用 `ctx.get`。

### 3.6 必答 4：一条缝「只差一个 Consumer」算不算完成

**文档怎么说**：不算。三处措辞互相印证——`docs/glossary.md`：`The seam is the complete capability, never one role`（@ docs/glossary.md:9）；`AGENTS.md`：`It is complete, never one role; split only when roles evolve independently`（@ AGENTS.md:148）；`docs/architecture.md`：`A package may combine roles, but one role alone is not a seam; adding a capability means designing all three`（@ docs/architecture.md:144）。Agent Note 更进一步给了「先不拆」的阈值：`Don't split preemptively — a capability with one conceivable provider and one Consumer stays one package until a second appears`（@ .agents/notes/implemented/architecture/2026-06-13-capability-seams.md:25）。

**代码怎么写**：仓库用三种方式表达「缺角色」，都不是靠注释：

1. **缺 Provider 时，Definition 自己就是实现，或被登记成 `implementations: []`**。`approval` 的答案是 listener：`One-shot permission decisions dispatched over the approval/request waterfall; answerers are listeners ... absence fails closed to unavailable`（@ [scripts/gen-doc-graphs.ts:992](../../../deepseek-harness/scripts/gen-doc-graphs.ts#L992) 区块，`implementations: []` @ :996）；实现类 `ApprovalService` 与 Definition 同包（`super(ctx, 'approval')` @ [packages/interaction/user-approval/src/index.ts:178](../../../deepseek-harness/packages/interaction/user-approval/src/index.ts#L178)）。
2. **缺 Consumer 时，代码必须自己产生「消费者」**。`sessionTelemetry` 是最干净的例子：`SessionTelemetryBackend` 是抽象 Service（@ [packages/session/session-telemetry/src/index.ts:148](../../../deepseek-harness/packages/session/session-telemetry/src/index.ts#L148)），backends 是 Provider，而**没有任何包注入这个 key**——它的出口是进程外（OTel exporter）。生成文档如实写 `consumers: []`（@ [scripts/gen-doc-graphs.ts:718](../../../deepseek-harness/scripts/gen-doc-graphs.ts#L718)），并用 note 解释「nothing else consumes the service — its output leaves the process」。代码侧的「消费者」在包内：`SessionTelemetryCoordinator` 构造时接收 `SessionTelemetrySink` 并在 `deliver()` 里 `this.backend.emit(pending.record)`（@ [packages/session/session-telemetry/src/coordinator.ts:231](../../../deepseek-harness/packages/session/session-telemetry/src/coordinator.ts#L231)）。也就是说：**这里的「Consumer」是同一能力内部的协调器，而不是外部插件**。
3. **缺边会被生成器判成错**。`assertServiceRolesComplete` 保证每个被发现的 `ctx.<key>` 都出现在 `SERVICE_ROLES` 里（@ [scripts/gen-doc-graphs.ts:1252](../../../deepseek-harness/scripts/gen-doc-graphs.ts#L1252)），但如上所述它只查 key 覆盖率，不查 provider/consumer 列的准确性。

**所以「只差一个 Consumer」的准确答案**：按仓库规则，**这条能力还没成为缝**，它只是「有 Definition、有 Provider 的服务」。可以存在于树上（例如 `sessionTelemetry` 就是这种形态），但必须在生成文档里显式写成 `consumers: []`，并由 note 交代出口在哪里；不能靠留空或含糊表述让它看起来完整。本文主表对 `ssh` 的处理采用同一标准（§3.2 第 8 行）。

**常见误解**：把「工具包」当成 Consumer 就算完成。真正的判据是「有没有代码把 `<key>` 写进 `inject` 或 `ctx.get` 并调用它」。`compaction` 的生成文档行把 `compaction-basic` 同时列成 Provider 与 Consumer（@ [scripts/gen-doc-graphs.ts:1028](../../../deepseek-harness/scripts/gen-doc-graphs.ts#L1028) 区块），但代码里 `compaction-basic` 从不读 `ctx.compaction`；它的 Consumer 是 `command-compact`。这条缝按代码仍成立（`command-compact` 是真实消费者），但**生成文档的 consumer 列在此处不成立**——这属于本必答问题的直接证据：只写「有消费者」而不落锚点，会让分类与事实脱钩。

### 3.7 缝与「核心服务」的分界

生成文档的四种 `mode` 是 `core | seam | bundle | service`（@ [scripts/gen-doc-graphs.ts:42](../../../deepseek-harness/scripts/gen-doc-graphs.ts#L42)）。判据不是「有没有 `ctx.<key>`」，而是**实现族是否被设计成可替换**：

- `seam`：`implementations` 非空，或至少有一条「换 provider 不改消费者」的路径（`fs`/`shell`/`subprocess`/`sandbox`/`lsp`/`skills`/`web`/`terminals`/`jobs`/`compaction`/`workflowEngine`/`spillStore`/`storage`）。
- `core`：单实例、实现不打算替换。`ssh` 被标成 `core`（@ [scripts/gen-doc-graphs.ts:931](../../../deepseek-harness/scripts/gen-doc-graphs.ts#L931)），`workingDirectory` 被标成 `seam` 但 `implementations: ['working-directory']` 只有自己（@ [scripts/gen-doc-graphs.ts:342-345](../../../deepseek-harness/scripts/gen-doc-graphs.ts#L342-L345) 区块）——这说明**这份分类本身是人工判断**，不构成代码事实，遇到冲突以 `super(ctx,'<key>')` 与 `inject` 为准。
- `service` / `bundle`：辅助/组合点，不在本文范围。

### 3.8 `ssh` 这条缝的特殊形状

`ssh` 是 14 条里唯一「Definition 自带实现」的：`SshConnection` 用 `static Config` 直构（@ [packages/ssh/ssh/src/index.ts:59-72](../../../deepseek-harness/packages/ssh/ssh/src/index.ts#L59-L72)），没有抽象基类，也没有 provider 包。它的三个消费者是**成对出现的远程 provider**：`fs-ssh`、`subprocess-ssh`、`sandbox-ssh`（@ [packages/ssh/fs-ssh/src/index.ts:17](../../../deepseek-harness/packages/ssh/fs-ssh/src/index.ts#L17)、@ [packages/ssh/subprocess-ssh/src/index.ts:230](../../../deepseek-harness/packages/ssh/subprocess-ssh/src/index.ts#L230)、@ [packages/ssh/sandbox-ssh/src/index.ts:11](../../../deepseek-harness/packages/ssh/sandbox-ssh/src/index.ts#L11)）。这条缝的设计意图写在 `packages/ssh/README.md`：`A shared OpenSSH connection and installed helper support the existing filesystem, subprocess and sandbox interfaces`，并且明确 `The Harness stays local`（@ packages/ssh/README.md:9-13）。

它提醒两件事：**（a）** 「缝」不要求 Definition 抽象，具体类也可以是 Definition（glossary 举的 `WebRuntime` 同理）；**（b）** 一条缝的消费者可以是**另一条缝的 provider**，此时「换 ssh」与「换 fs/subprocess/sandbox 的远端实现」是同一个动作，单独换其中一半会直接违反 §3.3 的同世界要求。

### 3.9 必答问题的补充：`ctx.get` 在缝消费者里的实际分布

按「14 条缝的 key」扫 `packages/`，两类读法的分布是可统计的：注入（`inject`）占绝大多数，`ctx.get` 出现在**可选能力**与**跨 fiber 位置**两类场景：

- 可选：`spillStore`（@ [packages/spill/spill-policy/src/index.ts:102](../../../deepseek-harness/packages/spill/spill-policy/src/index.ts#L102)、@ [packages/fs/tool-fs-search/src/search-core.ts:387](../../../deepseek-harness/packages/fs/tool-fs-search/src/search-core.ts#L387)）、`jobs`（@ [packages/shell/tool-bash/src/index.ts:668](../../../deepseek-harness/packages/shell/tool-bash/src/index.ts#L668)、@ [packages/workflow/tool-workflow/src/index.ts:273](../../../deepseek-harness/packages/workflow/tool-workflow/src/index.ts#L273)）、`sandbox`（@ [packages/terminal/terminal-bash/src/index.ts:106](../../../deepseek-harness/packages/terminal/terminal-bash/src/index.ts#L106)、@ [packages/api/terminal-controller/src/index.ts:504](../../../deepseek-harness/packages/api/terminal-controller/src/index.ts#L504)）、`shell`（@ [packages/context/tmux-context/src/index.ts:248](../../../deepseek-harness/packages/context/tmux-context/src/index.ts#L248)）。
- 跨 fiber 位置：`fs` 在 `llm` 里只被当结构面读（`const fs = this.ctx.get('fs') as { processPathFromHostPath(...) } | undefined` @ [packages/llm/llm/src/index.ts:1054](../../../deepseek-harness/packages/llm/llm/src/index.ts#L1054)，注释明说「dsh-llm 不能依赖 filesystem 包，只消费这一个映射方法」）；`fs` 在 `skill-filesystem` 里也是可选（`return ctx.get('fs')` @ [packages/skill/skill-filesystem/src/index.ts:912](../../../deepseek-harness/packages/skill/skill-filesystem/src/index.ts#L912)）。

规律：**当能力缺失有合理降级语义时用 `ctx.get`；当缺失意味着插件不该工作时用 `inject`**。这条规律与 `packages/AGENTS.md:6` 的措辞完全一致，也解释了为什么 `tool-fs` 注入 `fs` 而 `tool-fs-search` 只用 `ctx.get('spillStore')`：没有 fs 时文件工具没有意义，没有 spill 时搜索仍可返回截断结果。

## 4. 锚点表

| # | 符号 | 位置 | 说明 |
|---|------|------|------|
| 1 | `FileSystem` | [`packages/fs/fs/src/index.ts:115`](../../../deepseek-harness/packages/fs/fs/src/index.ts#L115) | 缝 1 的 Service Definition（抽象） |
| 2 | `processPath` | [`packages/fs/fs/src/index.ts:170`](../../../deepseek-harness/packages/fs/fs/src/index.ts#L170) | 执行世界路径出口（抽象） |
| 3 | `fileUrl` | [`packages/fs/fs/src/index.ts:192`](../../../deepseek-harness/packages/fs/fs/src/index.ts#L192) | 执行世界 URI 出口（抽象） |
| 4 | `processPathFromHostPath` | [`packages/fs/fs/src/index.ts:180`](../../../deepseek-harness/packages/fs/fs/src/index.ts#L180) | 仅同世界后端可映射 host 路径 |
| 5 | `LocalFileSystem` | [`packages/fs/fs-local/src/index.ts:58`](../../../deepseek-harness/packages/fs/fs-local/src/index.ts#L58) | 缝 1 的 host provider |
| 6 | `SandboxedFileSystem` | [`packages/fs/fs-sandbox/src/index.ts:55`](../../../deepseek-harness/packages/fs/fs-sandbox/src/index.ts#L55) | 缝 1 的沙箱 provider（含 `inject` @ :56） |
| 7 | `SshFileSystem` | [`packages/ssh/fs-ssh/src/index.ts:16`](../../../deepseek-harness/packages/ssh/fs-ssh/src/index.ts#L16) | 缝 1 的远端 provider |
| 8 | `ShellExecutor` | [`packages/shell/shell/src/index.ts:64`](../../../deepseek-harness/packages/shell/shell/src/index.ts#L64) | 缝 2 的 Service Definition |
| 9 | `sandboxMode` | [`packages/shell/shell/src/index.ts:74`](../../../deepseek-harness/packages/shell/shell/src/index.ts#L74) | 能力事实：执行器默认沙箱模式 |
| 10 | `LocalBashExecutor` | [`packages/shell/bash-local/src/index.ts:97`](../../../deepseek-harness/packages/shell/bash-local/src/index.ts#L97) | 缝 2 的 bash provider |
| 11 | `SandboxBashExecutor` | [`packages/shell/bash-sandbox/src/index.ts:45`](../../../deepseek-harness/packages/shell/bash-sandbox/src/index.ts#L45) | 缝 2 的沙箱 provider |
| 12 | `PwshLocalExecutor` | [`packages/shell/pwsh-local/src/index.ts:123`](../../../deepseek-harness/packages/shell/pwsh-local/src/index.ts#L123) | 缝 2 的 PowerShell provider |
| 13 | `SandboxPwshExecutor` | [`packages/shell/pwsh-sandbox/src/index.ts:52`](../../../deepseek-harness/packages/shell/pwsh-sandbox/src/index.ts#L52) | 缝 2 的沙箱 PowerShell provider |
| 14 | `SubprocessRuntime` | [`packages/subprocess/subprocess/src/index.ts:124`](../../../deepseek-harness/packages/subprocess/subprocess/src/index.ts#L124) | 缝 3 的 Service Definition |
| 15 | `LocalSubprocessRuntime` | [`packages/subprocess/subprocess-local/src/index.ts:77`](../../../deepseek-harness/packages/subprocess/subprocess-local/src/index.ts#L77) | 缝 3 的本地 provider |
| 16 | `SshSubprocessRuntime` | [`packages/ssh/subprocess-ssh/src/index.ts:229`](../../../deepseek-harness/packages/ssh/subprocess-ssh/src/index.ts#L229) | 缝 3 的远端 provider |
| 17 | `SandboxProvider` | [`packages/sandbox/sandbox/src/index.ts:209`](../../../deepseek-harness/packages/sandbox/sandbox/src/index.ts#L209) | 缝 4 的 Service Definition |
| 18 | `confine` | [`packages/sandbox/sandbox/src/index.ts:227`](../../../deepseek-harness/packages/sandbox/sandbox/src/index.ts#L227) | argv 包装入口（抽象） |
| 19 | `LocalSandboxProvider` | [`packages/sandbox/sandbox-local/src/index.ts:271`](../../../deepseek-harness/packages/sandbox/sandbox-local/src/index.ts#L271) | 缝 4 的本地 provider |
| 20 | `SshSandboxProvider` | [`packages/ssh/sandbox-ssh/src/index.ts:10`](../../../deepseek-harness/packages/ssh/sandbox-ssh/src/index.ts#L10) | 缝 4 的远端 provider |
| 21 | `SandboxPolicyService` | [`packages/sandbox/sandbox-policy/src/index.ts:137`](../../../deepseek-harness/packages/sandbox/sandbox-policy/src/index.ts#L137) | 两条 enforcing 缝共享的策略家（非 seam） |
| 22 | `Lsp` | [`packages/lsp/lsp/src/index.ts:93`](../../../deepseek-harness/packages/lsp/lsp/src/index.ts#L93) | 缝 5 的 Service Definition（具体注册表） |
| 23 | `registerProvider` | [`packages/lsp/lsp/src/index.ts:101`](../../../deepseek-harness/packages/lsp/lsp/src/index.ts#L101) | 缝 5 的 provider 注册入口 |
| 24 | `LspService` | [`packages/lsp/lsp/src/types.ts:113`](../../../deepseek-harness/packages/lsp/lsp/src/types.ts#L113) | 缝 5 的接口面（消费者看到的类型） |
| 25 | `SkillRegistry` | [`packages/skill/skill/src/index.ts:365`](../../../deepseek-harness/packages/skill/skill/src/index.ts#L365) | 缝 6 的 Service Definition |
| 26 | `registerProvider` | [`packages/skill/skill/src/index.ts:399`](../../../deepseek-harness/packages/skill/skill/src/index.ts#L399) | 缝 6 的 provider 注册入口 |
| 27 | `FileSystemSkillProvider` | [`packages/skill/skill-filesystem/src/index.ts:162`](../../../deepseek-harness/packages/skill/skill-filesystem/src/index.ts#L162) | 缝 6 的本地目录 provider |
| 28 | `WebRuntime` | [`packages/web/web/src/index.ts:104`](../../../deepseek-harness/packages/web/web/src/index.ts#L104) | 缝 7 的 Service Definition（具体注册表） |
| 29 | `registerSearchProvider` | [`packages/web/web/src/index.ts:135`](../../../deepseek-harness/packages/web/web/src/index.ts#L135) | 缝 7 搜索 provider 注册 |
| 30 | `registerFetchProvider` | [`packages/web/web/src/index.ts:146`](../../../deepseek-harness/packages/web/web/src/index.ts#L146) | 缝 7 抓取 provider 注册 |
| 31 | `SshConnection` | [`packages/ssh/ssh/src/index.ts:59`](../../../deepseek-harness/packages/ssh/ssh/src/index.ts#L59) | 缝 8 的 Service Definition（自带实现） |
| 32 | `TerminalSessionService` | [`packages/terminal/terminal/src/index.ts:87`](../../../deepseek-harness/packages/terminal/terminal/src/index.ts#L87) | 缝 9 的 Service Definition |
| 33 | `registerBackend` | [`packages/terminal/terminal/src/index.ts:107`](../../../deepseek-harness/packages/terminal/terminal/src/index.ts#L107) | 缝 9 的 backend 注册入口 |
| 34 | `BashTerminalBackend` | [`packages/terminal/terminal-bash/src/index.ts:187`](../../../deepseek-harness/packages/terminal/terminal-bash/src/index.ts#L187) | 缝 9 的 PTY backend |
| 35 | `JobRegistry` | [`packages/jobs/jobs/src/index.ts:89`](../../../deepseek-harness/packages/jobs/jobs/src/index.ts#L89) | 缝 10 的 Service Definition（抽象） |
| 36 | `LocalJobRegistry` | [`packages/jobs/jobs-local/src/index.ts:140`](../../../deepseek-harness/packages/jobs/jobs-local/src/index.ts#L140) | 缝 10 的唯一 provider |
| 37 | `CompactionEngine` | [`packages/compaction/compaction/src/index.ts:119`](../../../deepseek-harness/packages/compaction/compaction/src/index.ts#L119) | 缝 11 的 Service Definition |
| 38 | `BasicCompactionEngine` | [`packages/compaction/compaction-basic/src/index.ts:137`](../../../deepseek-harness/packages/compaction/compaction-basic/src/index.ts#L137) | 缝 11 的 provider（同时是事件消费者） |
| 39 | `WorkflowEngine` | [`packages/workflow/workflow/src/index.ts:163`](../../../deepseek-harness/packages/workflow/workflow/src/index.ts#L163) | 缝 12 的 Service Definition |
| 40 | `PtcWorkflowEngine` | [`packages/workflow/workflow-ptc/src/index.ts:105`](../../../deepseek-harness/packages/workflow/workflow-ptc/src/index.ts#L105) | 缝 12 的 provider |
| 41 | `SpillStore` | [`packages/spill/spill/src/index.ts:45`](../../../deepseek-harness/packages/spill/spill/src/index.ts#L45) | 缝 13 的 Service Definition |
| 42 | `LocalSpillStore` | [`packages/spill/spill-local/src/index.ts:66`](../../../deepseek-harness/packages/spill/spill-local/src/index.ts#L66) | 缝 13 的唯一 provider |
| 43 | `Storage` | [`packages/storage/storage/src/index.ts:47`](../../../deepseek-harness/packages/storage/storage/src/index.ts#L47) | 缝 14 的 hub（具体类） |
| 44 | `BackendRegistry` | [`packages/storage/storage/src/registry.ts:14`](../../../deepseek-harness/packages/storage/storage/src/registry.ts#L14) | 缝 14 的命名后端表 |
| 45 | `Service` | [`vendor/cordis/src/service.ts:12`](../../../deepseek-harness/vendor/cordis/src/service.ts#L12) | Definition 的基类；构造即 provide |
| 46 | `Loader` | [`vendor/loader/src/index.ts:77`](../../../deepseek-harness/vendor/loader/src/index.ts#L77) | 把 cordis.yml 行变成插件 fiber 的装载器 |
| 47 | `get` | [`vendor/cordis/src/reflect.ts:280`](../../../deepseek-harness/vendor/cordis/src/reflect.ts#L280) | `ctx.get`：全局 store 查询，不遍历 fiber |
| 48 | `locate` | [`vendor/cordis/src/reflect.ts:158`](../../../deepseek-harness/vendor/cordis/src/reflect.ts#L158) | `ctx.<key>` 的祖先链 + inject 判定 |
| 49 | `handler` | [`vendor/cordis/src/reflect.ts:187`](../../../deepseek-harness/vendor/cordis/src/reflect.ts#L187) | Context 属性代理（`ctx.<key>` 的入口） |
| 50 | `createShadowMethod` | [`vendor/cordis/src/utils.ts:161`](../../../deepseek-harness/vendor/cordis/src/utils.ts#L161) | 跨 shadow 调用时 `this` 被重绑的机制 |
| 51 | `_refresh` | [`vendor/cordis/src/fiber.ts:639`](../../../deepseek-harness/vendor/cordis/src/fiber.ts#L639) | inject 缺失 → epoch INACTIVE → fiber PENDING |
| 52 | `assertServiceRolesComplete` | [`scripts/gen-doc-graphs.ts:1252`](../../../deepseek-harness/scripts/gen-doc-graphs.ts#L1252) | 唯一存在的「角色分类完整性」守卫（只查 key） |
| 53 | `SERVICE_ROLES` | [`scripts/gen-doc-graphs.ts:109`](../../../deepseek-harness/scripts/gen-doc-graphs.ts#L109) | 人工维护的缝角色表（含 implementations/consumers） |
| 54 | `GATE` | [`scripts/verify-plugin-entry-exports.ts:41`](../../../deepseek-harness/scripts/verify-plugin-entry-exports.ts#L41) | 该门禁的命名常量；门禁豁免抽象默认类（按其 JSDoc @ :16-17 的形态判定） |
| 55 | `kind` | [`scripts/gen-config-catalog.ts:795`](../../../deepseek-harness/scripts/gen-config-catalog.ts#L795) | 抽象默认类被赋成 `kind = 'seam'`（按抽象性判定） |
| 56 | `inject` | [`packages/shell/tool-bash/src/index.ts:42`](../../../deepseek-harness/packages/shell/tool-bash/src/index.ts#L42) | 缝 2 的消费者（注入 `shell`） |
| 57 | `inject` | [`packages/fs/tool-fs/src/index.ts:27`](../../../deepseek-harness/packages/fs/tool-fs/src/index.ts#L27) | `tool-fs` 是缝 1 的消费者，注入 `fs` |
| 58 | `inject` | [`packages/lsp/tool-lsp/src/index.ts:46`](../../../deepseek-harness/packages/lsp/tool-lsp/src/index.ts#L46) | `tool-lsp` 是缝 5 的消费者，注入 `lsp` |
| 59 | `inject` | [`packages/skill/tool-skill/src/index.ts:28`](../../../deepseek-harness/packages/skill/tool-skill/src/index.ts#L28) | 缝 6 的消费者 |
| 60 | `inject` | [`packages/web/tool-web/src/index.ts:28`](../../../deepseek-harness/packages/web/tool-web/src/index.ts#L28) | `tool-web` 是缝 7 的消费者，注入 `web` |
| 61 | `inject` | [`packages/jobs/tool-jobs/src/index.ts:34`](../../../deepseek-harness/packages/jobs/tool-jobs/src/index.ts#L34) | 缝 10 的消费者 |
| 62 | `inject` | [`packages/experimental/tool-terminal/src/index.ts:30`](../../../deepseek-harness/packages/experimental/tool-terminal/src/index.ts#L30) | `tool-terminal` 是缝 9 的消费者，注入 `terminals` |
| 63 | `inject` | [`packages/workflow/tool-workflow/src/index.ts:43`](../../../deepseek-harness/packages/workflow/tool-workflow/src/index.ts#L43) | 缝 12 的消费者 |
| 64 | `inject` | [`packages/compaction/command-compact/src/index.ts:13`](../../../deepseek-harness/packages/compaction/command-compact/src/index.ts#L13) | 缝 11 的真实消费者 |
| 65 | `spillStore` | [`packages/spill/spill-policy/src/index.ts:102`](../../../deepseek-harness/packages/spill/spill-policy/src/index.ts#L102) | `spill-policy` 用 `ctx.get('spillStore')` 消费缝 13 |
| 66 | `inject` | [`packages/storage/storage-domain/src/index.ts:44`](../../../deepseek-harness/packages/storage/storage-domain/src/index.ts#L44) | `storage-domain` 是缝 14 的消费者，注入 `storage` |
| 67 | `inject` | [`packages/session/working-directory/src/index.ts:103`](../../../deepseek-harness/packages/session/working-directory/src/index.ts#L103) | `working-directory` 是缝 1 的消费者，且是执行世界坐标的中转 |
| 68 | `inject` | [`packages/shell/tool-bash-persistent/src/index.ts:445`](../../../deepseek-harness/packages/shell/tool-bash-persistent/src/index.ts#L445) | 缝 9 的消费者（注入 `terminals`） |
| 69 | `inject` | [`packages/lsp/lsp-stdio/src/index.ts:36`](../../../deepseek-harness/packages/lsp/lsp-stdio/src/index.ts#L36) | `lsp-stdio` 是缝 3/5 双重角色：Provider + Consumer |
| 70 | `SandboxedFileSystem` | [`packages/ssh/ssh/src/helper.ts:32`](../../../deepseek-harness/packages/ssh/ssh/src/helper.ts#L32) | 远端 helper 的 `services()` 里同时挂 fs/subprocess/sandbox 三件套（另见 :33 `LocalSubprocessRuntime`、:34 `LocalSandboxProvider`） |
| 71 | `seam` | `docs/glossary.md:9` | 官方词条：三角定义 + 「never one role」 |
| 72 | `Problem` | `.agents/notes/implemented/architecture/2026-06-13-capability-seams.md:7` | 「Problem」小节：为什么拆三角（变化速率不同） |
| 73 | `subprocess` | `.agents/notes/implemented/architecture/2026-07-28-portable-execution-world-consumers.md:17` | 决策原文：`ctx.fs` 与 `ctx.subprocess` 一起定义一个执行世界 |
| 74 | `seam` | `docs/architecture.md:144` | 架构层规则：三种角色，缺一不成缝 |
| 75 | `ctx.get(name)` | `packages/AGENTS.md:6` | 可选服务必须用 `ctx.get` 的硬规则 |
| 76 | `ctx.get` | `.agents/notes/implemented/architecture/2026-08-10-host-plane-ownership-after-presets.md:27` | `ctx.get` 也看不穿 isolate realm |
| 77 | `topology-independent` | `docs/postmortem/0001-acp-default-export-drops-inject.md:111` | `ctx.get` 与 `ctx.<key>` 差异的事故证据 |

## 5. 边界说明

- **本文只做「缝」的横切面**。每条缝内部的实现语义（bash 的到期策略、PTY 的前台进程组、LSP 的四操作、compaction 的区间平衡）分别属于 FLOW-13、FLOW-06 与各 subsystem 文档，本文只到「谁定义、谁提供、谁消费、换 provider 搬什么」。
- **「换 provider 搬什么」是能力耦合的事实陈述，不是运行时保证**。§3.3 已给出证据：仓库没有 `ctx.fs`/`ctx.subprocess` 同世界断言；一致性靠部署约定与文档（`packages/api/workspace-files/README.md:169`、`docs/subsystems/ssh.md:9`）。
- **生成文档 `docs/capability-seams.md` 不作为代码事实**。它是 `scripts/gen-doc-graphs.ts` 的产物，其 `implementations`/`consumers` 是人工列（`SERVICE_ROLES`），只有 key 覆盖率被 `assertServiceRolesComplete` 守住。本文凡与之冲突处以代码为准。
- **`SERVICE_ROLES` 的 `mode` 是分类标签，不是机制**。`ssh` 标 `core`、`workingDirectory` 标 `seam`，都不改变它们各自「是否有独立 provider 包」的事实。
- **角色数不等于包数**。一个包可同时是多条缝的 provider（`sandbox-local` 兼 `skills` provider），也可以是另一条缝的 consumer（`lsp-stdio`）。本文的「缺 Provider / 缺 Consumer」只针对**单条缝**的三角。
- **本文全部结论为静态阅读**。本树无 `node_modules`、无构建产物，未执行任何代码路径，未运行 `pnpm`/`tsc`/`vitest`；`ctx.get` 与 `ctx.<key>` 的行为差异依据是 vendored Cordis 源码与 postmortem 记录，不是运行时观测。

## 6. 与其他流程的衔接

- **H-CTX-TO-PLUGIN → FLOW-02（in）**：本文把「谁是 Definition」落到 `super(ctx, '<key>')` 上，而这个调用的宿主是 Loader 装载出来的插件 fiber。`Loader` 负责把 `cordis.yml` 的每一行变成 fiber（`Loader` @ [vendor/loader/src/index.ts:77](../../../deepseek-harness/vendor/loader/src/index.ts#L77)），并在这里决定了插件形态（函数插件 vs 默认导出的服务类）——`unwrapExports` 会优先取 `.default`，postmortem 0001 的第一号 bug 就是这么丢掉 `inject` 的。本文不重复装载细节。
- **H-CTX-TO-SERVICE → FLOW-02（in）**：三角里的 Definition 统一继承 `Service`（@ [vendor/cordis/src/service.ts:12](../../../deepseek-harness/vendor/cordis/src/service.ts#L12)），构造函数末尾 `self.ctx.reflect.provide(name, self, this[symbols.check])`（@ [vendor/cordis/src/service.ts:60](../../../deepseek-harness/vendor/cordis/src/service.ts#L60)）决定了「这个 key 从此刻起存在、随 fiber 卸载而消失」。`ctx.get` 的 `strict` 语义、fiber 的 PENDING/ACTIVE 迁移都属于这条链，本文只引用结论。
- **H-SEAM-TO-SANDBOX → FLOW-13（out）**：缝的消费者在 spawn 之前包一层沙箱策略——`bash-sandbox` 调 `this.ctx.sandbox.confine(['bash','-c',command], policy, signal)`（@ [packages/shell/bash-sandbox/src/index.ts:188](../../../deepseek-harness/packages/shell/bash-sandbox/src/index.ts#L188)），`terminal-bash` 在 `danger-full-access` 之外先 `ctx.get('sandbox')` 再 wrap（@ [packages/terminal/terminal-bash/src/index.ts:106](../../../deepseek-harness/packages/terminal/terminal-bash/src/index.ts#L106)），`api-terminal-controller` 同形（@ [packages/api/terminal-controller/src/index.ts:504](../../../deepseek-harness/packages/api/terminal-controller/src/index.ts#L504)）。`SandboxProvider` 的实现深度、`confine` 的执行完整性判定、`sandboxPolicy` 的会话级模式解析由 FLOW-13 负责。

本文不向 FLOW-06（tools）与 FLOW-04（session）发 handoff：tools 是这 14 条缝里大多数 Consumer 的宿主，但 tool 的调用管线、schema 与结果投影有自己的流程；session 与缝的关系只体现在「`seq`/投影不参与缝判定」这一点上，不构成边。

## 7. open_questions

1. **`compaction` 的消费者列与代码不符，成因未查实**。`SERVICE_ROLES` 里 `compaction` 的 `consumers: ['compaction-basic']`（@ [scripts/gen-doc-graphs.ts:1028](../../../deepseek-harness/scripts/gen-doc-graphs.ts#L1028) 区块，生成结果 @ docs/capability-seams.md:901），但 `compaction-basic` 源码零处 `ctx.compaction`（其 `static inject = ['llm','tokenMeter','sessions','sessionProjections']` @ [packages/compaction/compaction-basic/src/index.ts:138](../../../deepseek-harness/packages/compaction/compaction-basic/src/index.ts#L138)），真实消费者是 `command-compact`（@ [packages/compaction/command-compact/src/index.ts:13](../../../deepseek-harness/packages/compaction/command-compact/src/index.ts#L13)），而它**没有出现在 `SERVICE_ROLES` 任何条目里**。是分类时误把 provider 当 consumer，还是 `command-compact` 属于「未登记消费者」？`assertServiceRolesComplete` 只比对 key 覆盖，不校验该列，因此这条错误不会被任何门禁拦住——是否有意为之，代码与注释都没有交代。
2. **`ssh` 该不该算「缺 Provider」**。本文按「无独立 provider 包、无 `extends SshConnection`」判定为缺 Provider；但 `SshConnection` 确实是唯一实现且被三个消费者依赖，功能上等价于「Provider 与 Definition 同包」。仓库没有一条规则说明「Definition 自带实现」时 `implementations` 列该怎么写（`SERVICE_ROLES` 里 `ssh` 的 `implementations` 根本不出现，只有 `consumers`）。若后续出现第二个 SSH 传输实现（如 mux/ControlMaster 变体），这条判定需要重做。
3. **「同世界」是否会补上运行时检查**。当前只有文档约定（§3.3）。`sandbox` 在 `terminal-bash` 缺失时会 fail-before-spawn（`NO_SANDBOX` @ [packages/terminal/terminal-bash/src/index.ts:108](../../../deepseek-harness/packages/terminal/terminal-bash/src/index.ts#L108)），但 fs 与 subprocess 世界不一致时没有任何一处报错——典型症状是 cwd 能解析却 spawn 不到。是否有计划增加 provider 身份对账（例如让 fs provider 暴露一个 world id、由 subprocess provider 校验），代码里没有迹象。
4. **`ctx.get` 的 strict 语义在 HMR 半拆卸期的边界**。`_getImpl(name, strict=true)` 要求提供方 fiber `state === FiberState.ACTIVE`（@ [vendor/cordis/src/reflect.ts:288](../../../deepseek-harness/vendor/cordis/src/reflect.ts#L288)），而 `provide` 的 disposer 在移除实现时会「先通知、再等 dependents 清空」（@ [vendor/cordis/src/reflect.ts:344-352](../../../deepseek-harness/vendor/cordis/src/reflect.ts#L344-L352) 区块）。两者组合下，一个正在被替换的 provider 在窗口期内对 `ctx.get` 是 `undefined`，对已注入方则是重新 PENDING。窗口内的可观测行为本文只能静态推断，无法执行验证。
5. **`storage` 的「一个 hub + 多个命名后端」是否是缝的变体**。`Storage` 用 `backend: BackendRegistry`（@ [packages/storage/storage/src/index.ts:49](../../../deepseek-harness/packages/storage/storage/src/index.ts#L49)）做**多实例并存**，与 fs/shell 的「一个 key 一个实现、重复注册即抛」（@ [vendor/cordis/src/reflect.ts:337](../../../deepseek-harness/vendor/cordis/src/reflect.ts#L337)）方向相反。这种「注册表型 Definition」（`Lsp`、`SkillRegistry`、`WebRuntime`、`TerminalSessionService`、`Storage` 都属于此类）与「抽象类型 Definition」在三角判定上是否需要不同标准，仓库文档只把它们都称为 Service Definition（@ docs/glossary.md:9 举了 `WebRuntime` 为例），未进一步区分。
