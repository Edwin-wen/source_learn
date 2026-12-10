---
doc_id: FLOW-10
title: 扩展系统：插件 / 技能 / hooks
owner: flow-ext
status: done
confidence: high
source_root: /home/edwin/SourceCode/claude-code-main
source_rev: no-git
scope_in:
  - "src/utils/plugins/ 全部 44 文件（20,452 行）：pluginLoader.ts、marketplaceManager.ts、schemas.ts、installedPluginsManager.ts、loadPluginCommands.ts、loadPluginHooks.ts、loadPluginAgents.ts、mcpbHandler.ts、mcpPluginIntegration.ts、validatePlugin.ts、refresh.ts、reconciler.ts、dependencyResolver.ts、pluginPolicy.ts、pluginDirectories.ts、officialMarketplace*.ts"
  - "src/skills/：loadSkillsDir.ts（1086 行）、bundledSkills.ts、mcpSkillBuilders.ts、bundled/ 17 个 .ts"
  - "src/utils/hooks.ts（5,022 行）与 src/utils/hooks/ 执行器（execAgentHook.ts、execHttpHook.ts、sessionHooks.ts、registerFrontmatterHooks.ts、registerSkillHooks.ts、hooksConfigSnapshot.ts）"
  - "src/schemas/hooks.ts：HookCommandSchema(176) / HookMatcherSchema(194) / HooksSchema(211)"
  - "src/commands.ts 的扩展合并点：getSkills(353)、loadAllCommands(449)、getCommands(476)、getMcpSkillCommands(547)、getSkillToolCommands(563)"
  - "src/plugins/builtinPlugins.ts（内置插件注册表，与 bundled skill 不同）"
  - "src/tools/SkillTool/（1,477 行）、src/services/plugins/（3 文件）、src/commands/plugin/（7,575 行）只讲契约不讲 UI"
scope_out:
  - "MCP 协议本身、JSON-RPC 握手、transport（FLOW-11）；本文只讲「MCP server 声明的 tool/resource 如何变成 Tool 与 prompt Command」这一层"
  - "命令列表合并后的消费侧行为：斜杠分流、typeahead、REPL 渲染（FLOW-08 / FLOW-09）"
  - "工具调用的权限判定链内部（FLOW-04）；本文只讲 hook 如何插入到该链前后"
  - "子 Agent 编排、swarm、task 生命周期（FLOW-07）；本文只讲 hook 里再起 agent 这一条边"
  - "feature('XXX') 在外部构建中的实际取值（编译期常量，本树不可运行）"
entry_anchor: "loadPluginManifest @ src/utils/plugins/pluginLoader.ts:1147"
exit_anchor: "getMatchingHooks @ src/utils/hooks.ts:1603"
handoff:
  - peer: FLOW-08
    direction: in
    anchor_id: "H-COMMAND-TO-EXT"
    from: "loadAllCommands @ src/commands.ts:449"
    to:   "getPluginCommands @ src/utils/plugins/loadPluginCommands.ts:414"
  - peer: FLOW-07
    direction: out
    anchor_id: "H-EXT-TO-TOOLS"
    from: "runPreToolUseHooks @ src/services/tools/toolHooks.ts:435"
    to:   "executePreToolHooks @ src/utils/hooks.ts:3394"
unverifiable:
  - "依赖版本（无 package.json）：zod/v4、lodash-es/memoize、ignore、axios、@anthropic-ai/mcpb 的具体版本不可知；`z.strictObject`、`z.partialRecord`、`z.discriminatedUnion` 的可用性只能按 zod v4 推断"
  - "演化史（无 git）：所有「为什么这么改」只能读注释里留下的 issue/PR 号（gh-29767、gh-31256、gh-32793、gh-32712、CC-79、INC-3028 等），无法核对 diff"
  - "缺失模块（见 _missing-modules.md，37 类型 + 38 值引用）"
  - "**额外缺失（本流程实测，_missing-modules.md 未收录）**：该清单只扫了 `import`，未扫 `require()`。本树另有 82 个 `require('./x.js')` 的目标文件不存在，其中与本流程直接相关的有 src/skills/mcpSkills.ts、src/skills/bundled/dream.ts、src/skills/bundled/hunter.ts、src/skills/bundled/runSkillGenerator.ts、src/services/skillSearch/remoteSkillLoader.ts"
  - "feature() 分支：KAIROS / KAIROS_DREAM / REVIEW_ARTIFACT / AGENT_TRIGGERS / AGENT_TRIGGERS_REMOTE / BUILDING_CLAUDE_APPS / RUN_SKILL_GENERATOR / MCP_SKILLS / EXPERIMENTAL_SKILL_SEARCH / WORKFLOW_SCRIPTS 打开时扩展表会多出什么，本树不可运行，只能读分支体"
  - "真实交互行为：本树不可运行，所有「会弹出什么 UI / 会打印什么」只能来自 TSX 结构与字符串字面量"
open_questions:
  - "**`_missing-modules.md` 的扫描口径漏了 `require()`。** 我用「本地相对 require 解析 → 目标是否存在」重扫 1902 个文件，得 82 个唯一缺失目标（126 处引用）。其中 `src/skills/mcpSkills.ts` 是 `feature('MCP_SKILLS')` 打开时 MCP 技能的唯一生产者（client.ts:119、useManageMCPConnections.ts:24 两处 `require`），故「MCP resource 如何变成 prompt Command」在本树不可回答；mcpSkillBuilders.ts 只暴露 createSkillCommand/parseSkillFrontmatterFields 两个注入口，调用方实现不可得。同批缺失的还有 `src/skills/bundled/dream.ts`、`hunter.ts`、`runSkillGenerator.ts`，三者分别在 feature('KAIROS'||'KAIROS_DREAM')、feature('REVIEW_ARTIFACT')、feature('RUN_SKILL_GENERATOR') 分支里，「这些 feature 打开后 /dream、/hunter 是否存在」不可判定——既不能断言有，也不能断言无。建议总控把清单口径从「只扫 import」改为「import + 字面量 require」。"
  - "技能内容载体确实缺失且口径需精确：`claudeApiContent.ts` 有 26 条 `from './claude-api/**/*.md'`（含 SKILL.md），`verifyContent.ts` 有 3 条（含 SKILL.md），合计 29 个 `.md` 目标。而 `_missing-modules.md` 列了 28+3=31 条，因为清单把 `SKILL.md` 记成 `SKILL.md.ts` 后仍按模块解析。两个数字差 2：清单对 claude-api 少记了 `shared/live-sources.md`（该文件在 claudeApi.ts 的 import 列表里不存在，只在 SKILL_FILES 映射里以字符串出现）。差异本身说明「清单的行数 ≠ 缺失文件数」，引用时须说明是 29 个 .md 载体。"
  - "`verify` bundled 技能被 `process.env.USER_TYPE !== 'ant'` 提前 return（verify.ts:11-13），`remember` 技能同样（remember.ts:5-7）。但 `verifyContent.ts` 在模块顶层就 `parseFrontmatter(SKILL_MD)`，即无论 USER_TYPE 为何，只要模块被 import 就会读 SKILL_MD 常量。SKILL_MD 由 `import skillMd from './verify/SKILL.md'` 提供，该文件不存在。构建期是 Bun text loader 内联、还是打包后该 import 消失，本树无法判定——这是「内容载体缺失但加载器在」的最尖锐一处，因为它落在模块初始化而非调用期。"
  - "`once: true` 的移除语义只在 skill 侧闭环：registerSkillHooks.ts:36 用 `hook.once` 建 onHookSuccess，hooks.ts:2919 在 `outcome === 'success'` 时调用它。但 `settings.json` 里写的 `once: true`（HookCommandSchema 允许）在本树找不到对应的移除实现——`clearRegisteredPluginHooks`/`pruneRemovedPluginHooks` 都按插件粒度而非按 hook 粒度。设置文件的 once 是否生效，代码里没有答案。"
  - "`matcher` 的匹配对象随事件类型切换（getMatchingHooks:1603 的 switch），但 `HookMatcherSchema`(194) 的 describe 只写了「tool names like Write」。SessionStart 匹配 source、Notification 匹配 notification_type、FileChanged 匹配 basename(file_path)。用户在 Write 语义下写 `matcher: 'startup'` 不会报错也不会命中，schema 层没有任何提示。"
  - "`if` 条件（prepareIfConditionMatcher:1390）只在 Pre/PostToolUse、PostToolUseFailure、PermissionRequest 四类事件可求值；其它事件上有 `if` 的 hook 会被静默丢弃（getMatchingHooks 里 `if (!ifMatcher) return false`，仅 logForDebugging）。会话级 hook 从 agent frontmatter 注册时若带了 if，是否也走这条丢弃路径，取决于注册时的 event，代码没有交叉校验。"
  - "插件 `settings` 字段的 allowlist 注释说「currently: agent」，但 mergePluginSettings(3250) 本身的过滤发生在 load 期（cachePluginSettings:3281）。若两个插件都贡献 settings，后者覆盖前者（注释「Later plugins override earlier」），而 enabled 顺序来自 mergePluginSources 的 session→marketplace→builtin。这个优先级在注释里有说明，但没有测试可核对。"
  - "`--bare` 模式下 getPluginCommands(414) 与 getPluginSkills(840) 都短路成 `[]`（除非有 --plugin-dir），getSkillDirCommands(638) 也跳过目录扫描。但 `initBundledSkills()`（main.tsx:1925）与 `initBuiltinPlugins()` 无条件执行。即 bare 模式仍然有全部 bundled 技能与内置插件技能——「bare」到底 bare 掉的是扩展还是仅磁盘扫描，命名与行为有落差。"
  - "企业策略的 fail-closed 与 Safe 配置读取组合出非直观行为：`loadKnownMarketplacesConfigSafe`(marketplaceManager.ts:309) 在配置损坏时返回 `{}`（为了不让只读路径崩溃），但 `loadPluginsFromMarketplaces`(pluginLoader.ts:1955-1985) 在「有策略 + 来源查不到」时 fail-closed 拒绝加载。结果是 known_marketplaces.json 损坏 + 存在 allowlist → 所有插件被以 `marketplace-blocked-by-policy` 挡掉，错误文案指向「来源不在允许列表」而非「配置文件损坏」。"
  - "[已由总控裁决 rev6.1] `H-EXT-TO-TOOLS` 原混了两种语义，现拆为两条：`H-EXT-TO-AGENTS`（插件 agent 合并，`loadPluginAgents @ loadPluginAgents.ts:231` → `pluginAgents @ loadAgentsDir.ts:355`，归 FLOW-07 登记）与 `H-EXT-TO-TOOLS`（PreToolUse hook 拦截，`runPreToolUseHooks @ toolHooks.ts:435` → `executePreToolHooks @ hooks.ts:3394`，即本文用法）。两端点均已实测存在。"
  - "`getPluginSkills` 用的是 `createPluginCommand`(loadPluginCommands.ts:218) 而非 `createSkillCommand`(loadSkillsDir.ts:270)，两者字段处理高度重合但不共享代码：`allowed-tools` 的 `${CLAUDE_PLUGIN_ROOT}` 替换只在前者、`paths` 条件技能只在后者、hook 注册路径也不同。同一份 SKILL.md 放在 ~/.claude/skills/ 与放在插件的 skills/ 下，得到的 Command 在 paths 与变量替换上行为不同。是否设计意图，代码未说明。"
---

# 扩展系统：插件 / 技能 / hooks

## 1. 一句话总览

这三类扩展**不是三套平行的注册机制，而是同一条流水线的三个汇入点**：所有扩展最终都被规约成同一个 `Command` 对象（`type:'prompt'` 或 `'local'`/`'local-jsx'`）或同一个 `HookMatcher` 对象，然后分别汇入两张全局表——命令表由 `loadAllCommands`([`src/commands.ts:449`](../../../claude-code-main/src/commands.ts#L449)) 在**启动期**拼好并被 `getCommands`([`src/commands.ts:476`](../../../claude-code-main/src/commands.ts#L476)) memoize，hook 表由 `getHooksConfig`([`src/utils/hooks.ts:1492`](../../../claude-code-main/src/utils/hooks.ts#L1492)) 在**每次事件触发时**现场合并五个来源。插件是**唯一的容器**：它自己不产生新机制，只提供「一个目录 + 一份 plugin.json」把 commands/skills/agents/hooks/MCP/LSP/output-styles 七类组件打包，因此「插件技能」与「用户技能」在运行期是同一个 `Command`，差别只在 `loadedFrom` 与 `source` 两个字符串字段。技能是**带 frontmatter 的 Markdown → Command 的转换器**，bundled 技能是它的特例（内容在编译期内联，无磁盘文件）。hooks 与另两者正交：它不进入命令表，而是挂在主循环的 27 个事件点上，靠 `matcher` 做二级过滤。

必答问题的落点：Q1 在 §3.0 对比表，Q2 在 §3.2 与 §5.1，Q3 在 §3.3 与 §5.2，Q4 在 §3.4 与 §5.3，Q5 在 §3.6 与 §5.4，Q6 在 §3.7，Q7 在 §3.8，Q8 在 §3.9，Q9 在 §3.10，Q10 在 §3.11，失败模式集中在 §3.12。

## 2. 时序图

启动期的三条并行汇入，与运行期的两条触发链：

```mermaid
sequenceDiagram
    participant Main as main.tsx:1925
    participant Setup as setup.ts:166
    participant Cmds as loadAllCommands / commands.ts:449
    participant Plug as loadAllPluginsCacheOnly / pluginLoader.ts:3137
    participant Skills as getSkillDirCommands / loadSkillsDir.ts:638
    participant Bundled as getBundledSkills / bundledSkills.ts:107
    participant HooksCfg as captureHooksConfigSnapshot / hooksConfigSnapshot.ts:95
    participant PlugHooks as loadPluginHooks / loadPluginHooks.ts:91
    participant Snap as getHooksConfigFromSnapshot
    participant Exec as executePreToolHooks / hooks.ts:3394
    participant Match as getMatchingHooks / hooks.ts:1603
    participant Trust as shouldSkipHookDueToTrust / hooks.ts:286
    participant Tool as toolHooks.ts:435

    Main->>Bundled: initBundledSkills() 同步注册，纯内存 push
    Main->>Plug: initBuiltinPlugins()
    Main->>Cmds: getCommands(preSetupCwd) 提前 kick
    Setup->>HooksCfg: captureHooksConfigSnapshot() 取 settings 合并后的 hooks
    Setup->>PlugHooks: void loadPluginHooks() 预加载（不阻塞渲染）
    Cmds->>Skills: getSkillDirCommands(cwd) memoize
    Cmds->>Plug: getPluginCommands() / getPluginSkills()
    Cmds->>Bundled: getBundledSkills() 读已注册数组
    Skills-->>Cmds: Command[]（loadedFrom:'skills'）
    Plug-->>Cmds: Command[]（loadedFrom:'plugin'、source:'plugin'）
    Bundled-->>Cmds: Command[]（loadedFrom:'bundled'）
    Cmds-->>Cmds: 拼接顺序 bundled→builtinPlugin→skillDir→workflow→pluginCommands→pluginSkills→COMMANDS

    Note over Tool,Exec: 运行期：每次工具调用前
    Tool->>Exec: executePreToolHooks(tool.name, toolUseID, input, ...)
    Exec->>Exec: hasHookForEvent 快速判空，无 hook 直接 return
    Exec->>Trust: shouldSkipHookDueToTrust()
    Trust-->>Exec: interactive 且未信任 → return（整个 hook 系统静默跳过）
    Exec->>Match: getMatchingHooks(appState, sessionId, 'PreToolUse', input, tools)
    Match->>Snap: getHooksConfigFromSnapshot()[event]
    Match->>Match: 合并 registeredHooks / sessionHooks / functionHooks
    Match->>Match: matchQuery=hookInput.tool_name，走 matchesPattern
    Match->>Match: 按 pluginRoot/skillRoot 前缀去重，再按 if 条件过滤
    Match-->>Exec: MatchedHook[]
    Exec->>Exec: 并行执行，每个 hook 独立 createCombinedAbortSignal(timeout)
    Exec-->>Tool: yield AggregatedHookResult（blockingError / permissionBehavior / additionalContext）
    Tool->>Tool: blockingError → behavior:'deny' 交给权限链
```

## 3. 分阶段正文

### 3.0 三类扩展的对比骨架

**做什么**：先把三类扩展放在同一张表上，其余各节都是这张表的展开。表中「加载时机」一列是本流程最容易被误解的一列——三类扩展的加载时机**互不相同**，且都不是「首次使用时」。

| 维度 | 插件（plugin） | 技能（skill） | hooks |
| --- | --- | --- | --- |
| 载体 | 目录 + `<root>/.claude-plugin/plugin.json`；可选 `commands/`、`skills/`、`agents/`、`hooks/hooks.json`、`output-styles/`、`.mcp.json` | 目录 + `<dir>/<name>/SKILL.md`；或 legacy `commands/**/*.md` | 无独立载体：写在 `settings.json` 的 `hooks` 键、插件 `hooks/hooks.json`、或 skill/agent frontmatter 的 `hooks` 字段 |
| 入口符号 | `loadPluginManifest`([`pluginLoader.ts:1147`](../../../claude-code-main/src/utils/plugins/pluginLoader.ts#L1147)) → `createPluginFromPath`(`:1348`) → `loadAllPlugins`(`:3096`)/`loadAllPluginsCacheOnly`(`:3137`) | `getSkillDirCommands`([`loadSkillsDir.ts:638`](../../../claude-code-main/src/skills/loadSkillsDir.ts#L638)) → `parseSkillFrontmatterFields`(`:185`) → `createSkillCommand`(`:270`)；bundled 走 `registerBundledSkill`([`bundledSkills.ts:53`](../../../claude-code-main/src/skills/bundledSkills.ts#L53)) | `getMatchingHooks`([`hooks.ts:1603`](../../../claude-code-main/src/utils/hooks.ts#L1603)) → `executeHooks`(`:1952`) → `execCommandHook`(`:747`) / `execAgentHook`([`execAgentHook.ts:36`](../../../claude-code-main/src/utils/hooks/execAgentHook.ts#L36)) |
| 加载时机 | **启动期**，memoize 且分两档：`loadAllPluginsCacheOnly` 不触网（启动消费方用），`loadAllPlugins` 会 clone/copy（`/reload-plugins` 用） | **启动期**，`getSkillDirCommands` 按 cwd memoize；bundled 在 [`main.tsx:1925`](../../../claude-code-main/src/main.tsx#L1925) 同步注册；**动态技能**在文件读写时增量发现（`discoverSkillDirsForPaths`:861） | **不预加载内容，只预加载配置**：settings 侧在 `setup.ts:166` 快照；插件侧在 `setup.ts:326` 预注册到 `STATE.registeredHooks`；**匹配发生在每次事件**（`getMatchingHooks`），执行也在当时 |
| 声明的能力 | commands / skills / agents / hooks / mcpServers / lspServers / outputStyles / settings / userConfig / channels | 单个 prompt 模板 + allowedTools + model + hooks + context('fork') + paths（条件技能） | 27 类事件 × 4 种 hook 类型（command / prompt / agent / http）+ callback / function 两种内存态 |
| 隔离级别 | 目录级隔离；命名空间 `<plugin>:<ns>:<cmd>`；env 注入 `CLAUDE_PLUGIN_ROOT`/`CLAUDE_PLUGIN_DATA`/`CLAUDE_PLUGIN_OPTION_*` | 无进程隔离，内容是文本注入主对话；`context:'fork'` 时另起 sub-agent（`executeForkedSkill`，[`SkillTool.ts:122`](../../../claude-code-main/src/tools/SkillTool/SkillTool.ts#L122)） | `command` 起子进程（bash/pwsh）；`agent` 起完整 `query()` 循环；`http` POST 外发；`prompt` 调一次小模型 |
| 失败是否致命 | 不致命：错误进 `PluginError[]`，其余插件继续加载 | 不致命：单个 skill 解析失败只 `logForDebugging` + 返回 null | 不致命（对主循环）：非阻塞错误变成 `hook_non_blocking_error` attachment；只有 `blockingError` 才影响流程 |

**关键锚点**：[`loadAllPluginsCacheOnly @ src/utils/plugins/pluginLoader.ts:3137`](../../../claude-code-main/src/utils/plugins/pluginLoader.ts#L3137)、[`getSkillDirCommands @ src/skills/loadSkillsDir.ts:638`](../../../claude-code-main/src/skills/loadSkillsDir.ts#L638)、[`getHooksConfig @ src/utils/hooks.ts:1492`](../../../claude-code-main/src/utils/hooks.ts#L1492)。

**为什么这么设计**：三类扩展的生命周期完全不同。插件是**资产**（要下载、要版本、要更新），所以必须有两档加载器把「启动不阻塞」与「刷新必须新鲜」分开——`loadAllPluginsCacheOnly` 的注释明说「interactive startup never blocks on git clones for ref-tracked plugins」。技能是**文本**，成本只是磁盘 I/O，可以一次扫完 memoize。hooks 是**代码**（要起进程），既不能预执行也不能缓存结果，只能缓存「有哪些 hook」，把匹配与执行压到事件发生的那一刻——`hasHookForEvent`(`:1582`) 的注释直接说明这是为了在「通常没有 hook」的热路径上省掉 `createBaseHookInput` 的 path join。

**常见误解**：以为「插件里的技能」和「用户技能」是两种东西。运行期它们是同一个 `Command`，`getPluginSkills`([`loadPluginCommands.ts:840`](../../../claude-code-main/src/utils/plugins/loadPluginCommands.ts#L840)) 与 `getSkillDirCommands` 都调 `createSkillCommand` 或 `createPluginCommand`，最终进同一张表，靠 `loadedFrom:'plugin'` 与 `loadedFrom:'skills'` 区分来源。第二个误解是「hooks 在启动时跑」——启动时只跑 `SessionStart`，其余 26 类事件都在各自时机现场匹配。

### 3.1 命令表的拼装：扩展与命令的唯一合并点

**做什么**：`getSkills`([`src/commands.ts:353`](../../../claude-code-main/src/commands.ts#L353)) 并行取四路技能来源，`loadAllCommands`(`:449`) 再把它们与 `getPluginCommands()`、workflow 命令、`COMMANDS()` 按固定顺序拼成一个数组。`getCommands`(`:476`) 在这之上做 `meetsAvailabilityRequirement` + `isCommandEnabled` 过滤，再把 `getDynamicSkills()` 的增量技能插到「内置命令之前」。

拼接顺序是硬编码的：`[...bundledSkills, ...builtinPluginSkills, ...skillDirCommands, ...workflowCommands, ...pluginCommands, ...pluginSkills, ...COMMANDS()]`。这个顺序决定同名命令谁胜出——由于后续消费方多用 `find`/首个匹配，**bundled 技能优先于用户同名技能**。

**关键锚点**：[`getSkills @ src/commands.ts:353`](../../../claude-code-main/src/commands.ts#L353)、[`loadAllCommands @ src/commands.ts:449`](../../../claude-code-main/src/commands.ts#L449)、[`getCommands @ src/commands.ts:476`](../../../claude-code-main/src/commands.ts#L476)、[`getMcpSkillCommands @ src/commands.ts:547`](../../../claude-code-main/src/commands.ts#L547)。

**为什么这么设计**：`getSkills` 把每一路都 `.catch()` 成 `[]`（`:361`、`:368`），注释写「Skill directory commands failed to load, continuing without them」。这是扩展系统的总原则——**任何一路扩展加载失败都不能让命令表整体失败**。`getCommands` 的 memoize key 是 cwd 但 availability/isEnabled 每次重算，注释说明是为了 `/login` 后立刻生效。

**常见误解**：以为 `getCommands` 是「提交时查表」。它是**启动期**构建（调用点 [`main.tsx:1928`](../../../claude-code-main/src/main.tsx#L1928)/`:2029`、[`setup.ts:322`](../../../claude-code-main/src/setup.ts#L322)），提交时的斜杠分流不在这里（FLOW-08）。第二个误解：以为 `getDynamicSkills()` 也在这张表里 memoize——不是，它在 `getCommands` 每次调用时**现场读** `dynamicSkills` Map 并单独拼入，这正是「模型读了一个新文件后，新技能立刻可见」的实现方式。

### 3.2 插件 manifest 的 schema 与校验

**做什么**：`PluginManifestSchema`([`schemas.ts:884`](../../../claude-code-main/src/utils/plugins/schemas.ts#L884)) 是 11 个子 schema 的 `shape` 拼接（metadata / hooks / commands / agents / skills / outputStyles / channels / mcpServers / lspServers / settings / userConfig），每个子项 `.partial()` 后展开，所以除 `name` 外全部可选。`loadPluginManifest`([`pluginLoader.ts:1147`](../../../claude-code-main/src/utils/plugins/pluginLoader.ts#L1147)) 的三条路径各不相同：文件不存在 → 返回 `{name, description:'Plugin from <source>'}` 的最小 manifest（不报错）；JSON 解析失败 → 抛 `corrupt manifest file`；schema 校验失败 → 抛 `invalid manifest file` 并拼接 `err.path.join('.')` 形式的错误列表。

`name` 的约束是 `z.string().min(1).refine(n => !n.includes(' '))`——不能为空、不能含空格，此外无格式限制（kebab-case 只是 describe 里的建议）。`author` 是 `PluginAuthorSchema`(`:251`)，`name` 必填、`email`/`url` 可选。`homepage` 校验 `.url()`，`repository` 不校验。

未知键的处理是**分层**的：顶层 `z.object` 默认 strip（静默丢弃），`userConfig` 选项、`channels` 条目、`lspServers` 用 `z.strictObject`（未知键直接失败）。这个不对称在 `:875-882` 的注释里明确说明：「a typo there is more likely to be an author mistake than a vendor extension」。`validatePluginManifest`([`validatePlugin.ts:129`](../../../claude-code-main/src/utils/plugins/validatePlugin.ts#L129)) 是给 `claude plugin validate` 用的**另一条**路径，它会把 `category`/`source`/`tags`/`strict`/`id` 这五个「marketplace-only 字段」报成 warning——运行时这些字段会被 strip，二者行为不同。

**关键锚点**：[`PluginManifestSchema @ src/utils/plugins/schemas.ts:884`](../../../claude-code-main/src/utils/plugins/schemas.ts#L884)、[`PluginManifestMetadataSchema @ src/utils/plugins/schemas.ts:274`](../../../claude-code-main/src/utils/plugins/schemas.ts#L274)、[`PluginAuthorSchema @ src/utils/plugins/schemas.ts:251`](../../../claude-code-main/src/utils/plugins/schemas.ts#L251)、[`loadPluginManifest @ src/utils/plugins/pluginLoader.ts:1147`](../../../claude-code-main/src/utils/plugins/pluginLoader.ts#L1147)、[`validatePluginManifest @ src/utils/plugins/validatePlugin.ts:129`](../../../claude-code-main/src/utils/plugins/validatePlugin.ts#L129)。

**为什么这么设计**：缺失 manifest 不报错、非法 manifest 报错，这个不对称是为了让「一个只有 `commands/` 目录的裸仓库」也能当插件用——`createPluginFromPath`(`:1348`) 的注释写得很直白：「If no manifest exists, a minimal one is created to allow the plugin to function」。与此配套，`createPluginFromPath` 会在 `!manifest.commands` 时才去探测 `commands/` 目录是否存在（`:1382-1392`），即 manifest 显式声明了就**不再**自动探测默认目录。

**常见误解**：以为 `plugin.json` 必须存在。不存在时用的是 `fallbackName`（目录名）加一句 `Plugin from <source>` 的描述，插件照常工作。第二个误解：以为未知字段会报错——顶层不会，`claude plugin validate` 只给 warning。第三个误解：以为 `strict` 是 manifest 字段——它在 `PluginMarketplaceEntrySchema`(`:1254`) 上，含义是「要求插件目录里必须有 plugin.json」；`strict:false` 时 marketplace 条目的字段直接充当 manifest（`finishLoadingPluginFromPath`(`:2420`) 的 `if (!hasManifest)` 分支）。

### 3.3 插件来源、marketplace 模型与安装状态

**做什么**：插件有四个来源，最终都收敛成 `LoadedPlugin`：

1. **本地目录**：`--plugin-dir` 走 `loadSessionOnlyPlugins`(`:2928`)，source 记为 `<name>@inline`；marketplace 条目里 `source` 是 `./` 开头的相对路径时，相对 marketplace 根解析。
2. **marketplace**：`PluginMarketplaceSchema`([`schemas.ts:1293`](../../../claude-code-main/src/utils/plugins/schemas.ts#L1293)) 声明 `{name, owner, plugins[], forceRemoveDeletedPlugins?, metadata?, allowCrossMarketplaceDependenciesOn?}`，每个条目是 `PluginManifestSchema().partial().extend({name, source, category, tags, strict})`。
3. **官方注册表**：`OFFICIAL_MARKETPLACE_SOURCE`(`officialMarketplace.ts`) 是 `{source:'github', repo:'anthropics/claude-plugins-official'}`；启动时可从 GCS 镜像拉（`fetchOfficialMarketplaceFromGcs`([`officialMarketplaceGcs.ts:47`](../../../claude-code-main/src/utils/plugins/officialMarketplaceGcs.ts#L47))），失败再退回 git clone。
4. **mcpb 包**：`PluginManifestMcpServerSchema`(`:543`) 允许 `McpbPath`（`.mcpb`/`.dxt` 结尾的相对路径或 URL），由 `loadMcpbFile`([`mcpbHandler.ts:698`](../../../claude-code-main/src/utils/plugins/mcpbHandler.ts#L698)) 下载、解压、校验 `manifest.json`，再走 `validateUserConfig` 决定是否需要弹配置框。

`MarketplaceSourceSchema`(`:906`) 是 `z.discriminatedUnion('source', ...)`，7 个变体：`url` / `github` / `git` / `npm` / `file` / `directory` / `hostPattern` / `settings`。`PluginSourceSchema`(`:1062`) 是插件级的 6 个变体：相对路径字符串 / `npm` / `pip` / `url` / `github` / `git-subdir`。

**三重状态存放**（这是「安装/更新/卸载状态存在哪」的答案）：

- **意图**（Layer 1）：`settings.json` 的 `enabledPlugins`（`Record<pluginId, boolean>`）+ `extraKnownMarketplaces`。
- **物化**（Layer 2）：`~/.claude/plugins/known_marketplaces.json` 记 marketplace 装在哪；`~/.claude/plugins/installed_plugins.json` 记插件装在哪。后者是 V2 格式（`InstalledPluginsFileSchemaV2`），`plugins: Record<pluginId, PluginInstallationEntry[]>`，每个条目带 `scope`(`managed|user|project|local`) + `projectPath` + `installPath` + `version` + `gitCommitSha`。`addPluginInstallation`([`installedPluginsManager.ts:406`](../../../claude-code-main/src/utils/plugins/installedPluginsManager.ts#L406)) 按 `scope+projectPath` 做 upsert。
- **活跃**（Layer 3）：`AppState.plugins` 的 `{enabled, disabled, commands, errors, needsRefresh}`，由 `refreshActivePlugins`([`refresh.ts:72`](../../../claude-code-main/src/utils/plugins/refresh.ts#L72)) 写入。

**关键锚点**：[`PluginMarketplaceSchema @ src/utils/plugins/schemas.ts:1293`](../../../claude-code-main/src/utils/plugins/schemas.ts#L1293)、[`PluginSourceSchema @ src/utils/plugins/schemas.ts:1062`](../../../claude-code-main/src/utils/plugins/schemas.ts#L1062)、[`MarketplaceSourceSchema @ src/utils/plugins/schemas.ts:906`](../../../claude-code-main/src/utils/plugins/schemas.ts#L906)、[`reconcileMarketplaces @ src/utils/plugins/reconciler.ts:114`](../../../claude-code-main/src/utils/plugins/reconciler.ts#L114)、[`addMarketplaceSource @ src/utils/plugins/marketplaceManager.ts:1782`](../../../claude-code-main/src/utils/plugins/marketplaceManager.ts#L1782)、[`loadInstalledPluginsV2 @ src/utils/plugins/installedPluginsManager.ts:315`](../../../claude-code-main/src/utils/plugins/installedPluginsManager.ts#L315)。

**为什么这么设计**：三层模型把「用户想要什么」「磁盘上有什么」「本次会话在用什么」彻底分开，`reconciler.ts` 头部注释写明 Layer-2 的职责是「makes known_marketplaces.json consistent with declared intent」。这样 `--plugin-dir` 可以只在会话内生效而不碰磁盘，策略变更可以只重算 Layer 3，后台安装可以只写 Layer 2 而不惊动当前会话——`inMemoryInstalledPlugins`([`installedPluginsManager.ts:70`](../../../claude-code-main/src/utils/plugins/installedPluginsManager.ts#L70)) 的注释明说「This is what the running session uses - it's NOT updated by background operations」。

**常见误解**：以为 `enabledPlugins` 里的 `true` 就等于「会加载」。`loadPluginsFromMarketplaces`(`:1888`) 先按 `PluginIdSchema` 过滤格式，再剔掉 `@builtin`（内置插件另走 `getBuiltinPlugins`），再过企业策略，再解析依赖，任一环失败就变成 disabled 或 error。第二个误解：以为官方 marketplace 就是「官方注册表 API」——它是 GitHub repo，GCS 只是镜像，两者都产出同一份 `marketplace.json`。

### 3.4 技能：SKILL.md → Command

**做什么**：`loadSkillsFromSkillsDir`(`:407`) 只认目录格式 `<dir>/SKILL.md`（单 `.md` 文件在 `skills/` 下**不支持**，`:433` 直接 return null）。读文件 → `parseFrontmatter`([`frontmatterParser.ts:130`](../../../claude-code-main/src/utils/frontmatterParser.ts#L130)) → `parseSkillFrontmatterFields`(`:185`) 解析 17 个字段 → `createSkillCommand`(`:270`) 造 `Command`。

frontmatter 字段全表（`parseSkillFrontmatterFields` 的返回类型 + `createSkillCommand` 的入参）：

| 字段名 | 类型 | 落点 | 说明 |
| --- | --- | --- | --- |
| `name` | string | `displayName`（不是 `Command.name`） | `Command.name` 恒等于目录名 |
| `description` | string | `description` + `hasUserSpecifiedDescription` | 缺失则从正文首段提取 |
| `allowed-tools` | string \| string[] | `allowedTools` | 生效方式是塞进 `alwaysAllowRules.command` |
| `argument-hint` | string | `argumentHint` | 仅 UI 提示 |
| `arguments` | string \| string[] | `argNames` | 命名参数，供 `substituteArguments` 用 |
| `when_to_use` | string | `whenToUse` | 进入技能列表，参与描述预算 |
| `version` | string | `version` | 无校验 |
| `model` | string | `model` | `'inherit'` → undefined |
| `disable-model-invocation` | bool | `disableModelInvocation` | true 则模型看不到，只能用户 `/` 调用 |
| `user-invocable` | bool（默认 true） | `userInvocable` + `isHidden: !userInvocable` | false 则从 typeahead 隐藏 |
| `hooks` | HooksSettings | `hooks` | 调用该技能时注册为 session hooks |
| `context` | `'fork'` | `executionContext` | `'fork'` 才另起 agent，其余按 inline |
| `agent` | string | `agent` | fork 时用哪个 agent 类型 |
| `effort` | string \| int | `effort` | 非法值只 log 不报错 |
| `shell` | `'bash' \| 'powershell'` | `shell` | 影响正文里 `` !`...` `` 的执行 shell |
| `paths` | string \| string[] | `paths` | 条件技能：仅在匹配文件被触碰后可见 |

`createSkillCommand` 产出的 `getPromptForCommand` 做四件事：拼 `Base directory for this skill: <dir>` 前缀；`substituteArguments` 替换 `$ARGUMENTS`/命名参数；替换 `${CLAUDE_SKILL_DIR}` 与 `${CLAUDE_SESSION_ID}`；非 MCP 来源时调 `executeShellCommandsInPrompt`([`promptShellExecution.ts:69`](../../../claude-code-main/src/utils/promptShellExecution.ts#L69)) 执行正文里的 `` !`...` ``。

**bundled 与用户技能的区别**：bundled 走 `registerBundledSkill`([`bundledSkills.ts:53`](../../../claude-code-main/src/skills/bundledSkills.ts#L53))，把 `BundledSkillDefinition` 直接包成 `Command` push 进模块级 `bundledSkills[]`，`contentLength: 0`（注释「Not applicable for bundled skills」），`source:'bundled'`、`loadedFrom:'bundled'`。它没有 frontmatter，所有字段来自 `definition` 对象；`files` 字段会在**首次调用时**把附加参考文件解压到磁盘（`extractBundledSkillFiles`），解压后 memoize Promise 而不是结果，避免并发重复写。注册时机是 [`main.tsx:1925`](../../../claude-code-main/src/main.tsx#L1925) 的 `initBundledSkills()`，纯内存 push（`<1ms`，注释明说是为了赶在 `getCommands` memoize 之前）。

**`src/skills/bundled/**/*.md.ts` 缺失这一事实的准确描述**：树里**一个 `.md` 文件都没有**（`find . -name "*.md"` 只有根 `README.md`）。但加载器完整存在，且分两处：

- `claudeApiContent.ts` 有 26 条 `from './claude-api/**/*.md'`（含 `SKILL.md`），聚合导出 `SKILL_PROMPT` 与 `SKILL_FILES`（25 个键）。
- `verifyContent.ts` 有 3 条 `from './verify/**/*.md'`（含 `SKILL.md`），导出 `SKILL_MD` 与 `SKILL_FILES`（2 个键）。

两处都注明「Each .md file is inlined as a string at build time via Bun's text loader」。所以**缺失的是构建期输入，不是运行期函数**：`registerClaudeApiSkill`([`claudeApi.ts:180`](../../../claude-code-main/src/skills/bundled/claudeApi.ts#L180)) 与 `registerVerifySkill`(`verify.ts`) 的逻辑（语言探测、按语言筛文档、`{{VAR}}` 替换、`<doc path>` 拼装）全部可读，只有被拼接的文本不可得。`claudeApi.ts` 还特意把 `import('./claudeApiContent.js')` 放在 `getPromptForCommand` 内部（注释：「bundles 247KB of .md strings. Lazy-load inside getPromptForCommand so they only enter memory when /claude-api is invoked」）。

**关键锚点**：[`parseSkillFrontmatterFields @ src/skills/loadSkillsDir.ts:185`](../../../claude-code-main/src/skills/loadSkillsDir.ts#L185)、[`createSkillCommand @ src/skills/loadSkillsDir.ts:270`](../../../claude-code-main/src/skills/loadSkillsDir.ts#L270)、[`getSkillsPath @ src/skills/loadSkillsDir.ts:78`](../../../claude-code-main/src/skills/loadSkillsDir.ts#L78)、[`registerBundledSkill @ src/skills/bundledSkills.ts:53`](../../../claude-code-main/src/skills/bundledSkills.ts#L53)、[`initBundledSkills @ src/skills/bundled/index.ts:24`](../../../claude-code-main/src/skills/bundled/index.ts#L24)、[`registerClaudeApiSkill @ src/skills/bundled/claudeApi.ts:180`](../../../claude-code-main/src/skills/bundled/claudeApi.ts#L180)、[`SKILL_FILES @ src/skills/bundled/claudeApiContent.ts:49`](../../../claude-code-main/src/skills/bundled/claudeApiContent.ts#L49)。

**为什么这么设计**：bundled 内容编译进二进制，意味着官方技能不依赖磁盘、不会被用户误删、也不需要网络；代价是内容更新必须发版。`files` 的「首次调用才解压」是为了让「技能可带一堆参考文件」不必付出「启动时写一堆文件」的代价——注释明确说这是为了保持与磁盘技能的同一个契约（模型可以 Read/Grep 这些文件）。语言探测（`detectLanguage`，[`claudeApi.ts:22`](../../../claude-code-main/src/skills/bundled/claudeApi.ts#L22)）则是为了只注入与项目语言相关的文档，把 26 份文档裁成 5-7 份。

**常见误解**：以为 `skills/` 下可以放单个 `.md`。不支持——单文件格式只在 legacy `commands/` 目录里有效（`transformSkillFiles`(`:493`) 处理 `SKILL.md` 覆盖父目录名的情形）。第二个误解：以为 bundled 技能的内容在源码里能读到。读不到，只有描述与逻辑。第三个误解：以为 `paths` 是「只在路径下才加载」——技能在启动时**已经加载并解析**，只是被放进 `conditionalSkills` Map 暂时不给模型看，文件触碰后才移入 `dynamicSkills`（`activateConditionalSkillsForPaths`(`:997`)）。

### 3.5 技能的三种可见性与四种来源

**做什么**：一个 `Command` 是否出现在模型可调用列表里，由 `getSkillToolCommands`([`src/commands.ts:563`](../../../claude-code-main/src/commands.ts#L563)) 决定，条件有四条：`type === 'prompt'` 且 `!disableModelInvocation` 且 `source !== 'builtin'`，且（`loadedFrom` 是 bundled/skills/commands_DEPRECATED **或** 有 `hasUserSpecifiedDescription` **或** 有 `whenToUse`）。这条规则的后果是：**插件技能与 MCP 技能必须自带 description 才会出现在列表里**，而磁盘技能可以靠正文首段自动提取。

`getSlashCommandToolSkills`(`:586`) 是另一个更窄的集合（只 `skills`/`plugin`/`bundled` 或 `disableModelInvocation` 为真）。`getMcpSkillCommands`(`:547`) 单独处理 MCP 技能，且整段被 `feature('MCP_SKILLS')` 包住——关闭时恒返回 `[]`。

`getSkillsPath`([`loadSkillsDir.ts:78`](../../../claude-code-main/src/skills/loadSkillsDir.ts#L78)) 给出四类磁盘来源的路径：`policySettings` → `<managed>/.claude/<dir>`、`userSettings` → `~/.claude/<dir>`、`projectSettings` → `.claude/<dir>`（相对，逐级向上到 home）、`plugin` → 字面量 `'plugin'`（调用方拼真实路径）。

**关键锚点**：[`getSkillToolCommands @ src/commands.ts:563`](../../../claude-code-main/src/commands.ts#L563)、[`getSlashCommandToolSkills @ src/commands.ts:586`](../../../claude-code-main/src/commands.ts#L586)、[`getMcpSkillCommands @ src/commands.ts:547`](../../../claude-code-main/src/commands.ts#L547)、[`getSkillsPath @ src/skills/loadSkillsDir.ts:78`](../../../claude-code-main/src/skills/loadSkillsDir.ts#L78)、[`discoverSkillDirsForPaths @ src/skills/loadSkillsDir.ts:861`](../../../claude-code-main/src/skills/loadSkillsDir.ts#L861)。

**为什么这么设计**：描述预算。`getPrompt`([`SkillTool/prompt.ts:173`](../../../claude-code-main/src/tools/SkillTool/prompt.ts#L173)) 只给技能列表 1% 上下文窗口（`DEFAULT_CHAR_BUDGET = 8_000` 字符兜底），单条描述硬上限 250 字符（`MAX_LISTING_DESC_CHARS`）。`formatCommandsWithinBudget`(`:70`) 在超预算时**保证 bundled 技能的描述不被截断**，只压缩其余条目。这解释了为什么「插件技能必须自带 description」——否则在预算竞争里它连进入列表的资格都没有。

**常见误解**：以为 `disable-model-invocation: true` 会让技能消失。不会，它只是让**模型**看不到；用户仍可 `/skill-name` 调用（`isHidden` 由 `user-invocable` 控制，是另一个开关）。第二个误解：以为 `.claude/skills` 只在 cwd 顶层扫描——`getProjectDirsUpToHome` 会逐级向上，且在文件操作时 `discoverSkillDirsForPaths` 还会从被访问文件所在目录向上补扫（只扫 cwd 以下的嵌套目录），并跳过被 gitignore 的目录。

### 3.6 hooks：27 类事件与 matcher 语法

**做什么**：`HOOK_EVENTS`([`coreTypes.ts:25`](../../../claude-code-main/src/entrypoints/sdk/coreTypes.ts#L25)) 是 27 个字符串的 `as const` 数组，这是全树的权威枚举：

`PreToolUse`、`PostToolUse`、`PostToolUseFailure`、`Notification`、`UserPromptSubmit`、`SessionStart`、`SessionEnd`、`Stop`、`StopFailure`、`SubagentStart`、`SubagentStop`、`PreCompact`、`PostCompact`、`PermissionRequest`、`PermissionDenied`、`Setup`、`TeammateIdle`、`TaskCreated`、`TaskCompleted`、`Elicitation`、`ElicitationResult`、`ConfigChange`、`WorktreeCreate`、`WorktreeRemove`、`InstructionsLoaded`、`CwdChanged`、`FileChanged`。

注意 [`settings.ts:594-607`](../../../claude-code-main/src/utils/settings/settings.ts#L594-L607) 的 `validNestedKeys.hooks` 只列了 13 个（PreToolUse…TaskCompleted），是**子集**，用途是 settings 校验而非事件全集；以 `HOOK_EVENTS` 为准。

每种事件都有对应的执行器（`hooks.ts` 内）：`executePreToolHooks`(`:3394`)、`executePostToolHooks`(`:3450`)、`executePostToolUseFailureHooks`(`:3492`)、`executePermissionDeniedHooks`(`:3529`)、`executeNotificationHooks`(`:3570`)、`executeStopFailureHooks`(`:3594`)、`executeStopHooks`(`:3639`)、`executeTeammateIdleHooks`(`:3709`)、`executeTaskCreatedHooks`(`:3745`)、`executeTaskCompletedHooks`(`:3789`)、`executeUserPromptSubmitHooks`(`:3826`)、`executeSessionStartHooks`(`:3867`)、`executeSetupHooks`(`:3902`)、`executeSubagentStartHooks`(`:3932`)、`executePreCompactHooks`(`:3961`)、`executePostCompactHooks`(`:4034`)、`executeSessionEndHooks`(`:4097`)、`executePermissionRequestHooks`(`:4157`)、`executeConfigChangeHooks`(`:4214`)、`executeEnvHooks`(`:4241`)、`executeCwdChangedHooks`(`:4260`)、`executeFileChangedHooks`(`:4278`)、`executeInstructionsLoadedHooks`(`:4335`)、`executeElicitationHooks`(`:4470`)、`executeElicitationResultHooks`(`:4525`)、`executeWorktreeCreateHook`(`:4928`)、`executeWorktreeRemoveHook`(`:4967`)。

**matcher 语法**（`matchesPattern`，[`hooks.ts:1346`](../../../claude-code-main/src/utils/hooks.ts#L1346)）：三种形态。

1. 空字符串或 `'*'` → 全匹配。
2. 匹配 `/^[a-zA-Z0-9_|]+$/`（纯字母数字下划线加竖线）→ **精确匹配**；含 `|` 时按 `|` 切成多个候选，任一相等即命中。注意这一支会先过 `normalizeLegacyToolName`，所以 `Task` 与 `Agent` 这类别名能互通。
3. 其余一律当**正则**：`new RegExp(matcher).test(matchQuery)`，且额外对 `getLegacyToolNames(matchQuery)` 逐个再试（为了让 `^Task$` 也能命中改名后的工具）。正则编译失败只 `logForDebugging` 并返回 false，不抛错。

**匹配对象随事件切换**（`getMatchingHooks`(`:1603`) 的 switch 是权威）：PreToolUse/PostToolUse/PostToolUseFailure/PermissionRequest/PermissionDenied → `tool_name`；SessionStart → `source`；Setup/PreCompact/PostCompact → `trigger`；Notification → `notification_type`；SessionEnd → `reason`；StopFailure → `error`；SubagentStart/SubagentStop → `agent_type`；Elicitation/ElicitationResult → `mcp_server_name`；ConfigChange → `source`；InstructionsLoaded → `load_reason`；FileChanged → `basename(file_path)`；TeammateIdle/TaskCreated/TaskCompleted → 无 query（不过滤）。

另有第二级过滤 `if`（`IfConditionSchema`，`schemas.ts` 的 `IfConditionSchema`），语法是权限规则形式（`Bash(git *)`、`Read(*.ts)`），由 `prepareIfConditionMatcher`(`:1390`) 用工具的 `preparePermissionMatcher` 求值。只对四类工具事件可求值，其余事件上带 `if` 的 hook 会被**丢弃**。

**关键锚点**：[`getMatchingHooks @ src/utils/hooks.ts:1603`](../../../claude-code-main/src/utils/hooks.ts#L1603)、[`matchesPattern @ src/utils/hooks.ts:1346`](../../../claude-code-main/src/utils/hooks.ts#L1346)、[`prepareIfConditionMatcher @ src/utils/hooks.ts:1390`](../../../claude-code-main/src/utils/hooks.ts#L1390)、[`hasHookForEvent @ src/utils/hooks.ts:1582`](../../../claude-code-main/src/utils/hooks.ts#L1582)、[`HooksSchema @ src/schemas/hooks.ts:211`](../../../claude-code-main/src/schemas/hooks.ts#L211)。

**为什么这么设计**：`hasHookForEvent`(`:1582`) 的注释说明了两级优化的动机：绝大多数会话没配任何 hook，而 `createBaseHookInput` 要做 `getTranscriptPathForSession` 的路径拼接。所以先做一次廉价的「有没有」判断，再走完整的 `getMatchingHooks`。`hasHookForEvent` 刻意**过近似**（「A false positive just means we proceed to the full matching path; a false negative would skip a hook」）。

**常见误解**：以为 matcher 只匹配工具名。它匹配的是**每种事件的 matchQuery**，而 schema 的 describe 只提了工具名，这是文档与实现的落差（已进 open_questions）。第二个误解：以为 `matcher` 是 glob。不是，只有三种形态，`Wri*` 会被当正则（能work），但 `{Write,Edit}` 不会。

### 3.7 hook 的失败、阻塞与超时

**做什么**：hook 的执行结果收敛成 `HookResult`(`:338`)，`outcome` 只有四个值：`'success' | 'blocking' | 'non_blocking_error' | 'cancelled'`。阻塞的判定在 `execCommandHook` 返回处（`:3402-3406`）：`blocked = result.status === 2 || json.decision === 'block'`——即**退出码 2** 或 **JSON 里 `decision:'block'`** 二者之一。

`blockingError` 的形状是 `{blockingError: string, command: string}`（`HookBlockingError`，`:330`）。它如何中断主循环，取决于事件：

- **PreToolUse**：`runPreToolUseHooks`([`toolHooks.ts:435`](../../../claude-code-main/src/services/tools/toolHooks.ts#L435)) 收到 `blockingError` 后 yield 一个 `hookPermissionResult`，内容为 `{behavior:'deny', message: getPreToolHookBlockingMessage(...), decisionReason:{type:'hook', hookName:'PreToolUse:<tool>'}}`（[`toolHooks.ts:483-497`](../../../claude-code-main/src/services/tools/toolHooks.ts#L483-L497)）。它不是「抛异常」，而是**转成权限链的 deny**——所以工具调用被拒，但主循环继续。
- **Stop**：[`stopHooks.ts:257`](../../../claude-code-main/src/query/stopHooks.ts#L257) 把 `blockingError` 包成 `createUserMessage({content: getStopHookMessage(...), isMeta:true})` 塞进 `blockingErrors[]`；[`query.ts:1282`](../../../claude-code-main/src/query.ts#L1282) 看到非空就**带着这条消息重入循环**（`messages: [...messagesForQuery, ...assistantMessages, ...stopHookResult.blockingErrors]`）——这是「Stop hook 打回让模型继续干」的实现。
- **UserPromptSubmit**：`getUserPromptSubmitHookBlockingMessage`(`:1936`)，语义是「这次提交被挡下」。
- **SessionEnd**：**没有**阻塞语义，`executeSessionEndHooks`(`:4097`) 只把失败写到 stderr（Ink 此时已卸载）。

`shouldSkipHookDueToTrust`(`:286`) 防的是**未信任工作区里的 hook 执行**。判定逻辑：非交互会话（SDK）视为隐式信任，直接返回 false；交互会话下 `checkHasTrustDialogAccepted()`([`config.ts:697`](../../../claude-code-main/src/utils/config.ts#L697)) 为假则返回 true，整个 hook 系统静默跳过（只 log）。它在四个位置被调用：`executeHooks`(`:1993`)、`executeHooksOutsideREPL`(`:3031`)、`executeStatusLineCommand`(`:4597`)、`executeFileSuggestionCommand`(`:4687`)——即「所有走执行的入口」。注释举了两个历史漏洞：SessionEnd 在用户拒绝信任对话框后仍执行、SubagentStop 在子 agent 先于信任完成时执行。

**超时的两个时钟**：

- `TOOL_HOOK_EXECUTION_TIMEOUT_MS = 10 * 60 * 1000`（10 分钟，`:166`），是工具类 hook 的默认值。
- `getSessionEndHookTimeoutMs`(`:176`)：环境变量 `CLAUDE_CODE_SESSIONEND_HOOKS_TIMEOUT_MS` 优先，否则 `SESSION_END_HOOK_TIMEOUT_MS_DEFAULT = 1500`（1.5 秒）。注释说明它同时充当「单 hook 默认超时」和「整体 AbortSignal 上限」，因为 SessionEnd hook 并行跑。[`gracefulShutdown.ts:412-424`](../../../claude-code-main/src/utils/gracefulShutdown.ts#L412-L424) 用它算出进程退出的 failsafe：`Math.max(5000, sessionEndTimeoutMs + 3500)`。

单个 hook 的 `timeout`（秒）会覆盖默认值：`const commandTimeoutMs = hook.timeout ? hook.timeout * 1000 : timeoutMs`（`:2195`），再用 `createCombinedAbortSignal(signal, {timeoutMs})` 与父 signal 合并。`execAgentHook` 的默认是 `hook.timeout ? hook.timeout*1000 : 60000`（注释「default 60」）。

超时后的表现是 `outcome:'cancelled'`（`result.aborted` 分支，`:2473-2493`），产出一条 `hook_cancelled` attachment，**不是**错误、不阻塞。

**关键锚点**：[`shouldSkipHookDueToTrust @ src/utils/hooks.ts:286`](../../../claude-code-main/src/utils/hooks.ts#L286)、[`getSessionEndHookTimeoutMs @ src/utils/hooks.ts:176`](../../../claude-code-main/src/utils/hooks.ts#L176)、[`getPreToolHookBlockingMessage @ src/utils/hooks.ts:1882`](../../../claude-code-main/src/utils/hooks.ts#L1882)、[`getStopHookMessage @ src/utils/hooks.ts:1894`](../../../claude-code-main/src/utils/hooks.ts#L1894)、[`HookBlockingError @ src/utils/hooks.ts:330`](../../../claude-code-main/src/utils/hooks.ts#L330)。

**为什么这么设计**：把「阻塞」表达成**权限判定结果**而不是异常，让 hook 与既有权限链共用同一套 deny 表达（FLOW-04 的 `decisionReason.type==='hook'`）。这样 hook 不需要知道工具如何中止，也天然获得「deny 会带消息回给模型」的行为。超时分两档是因为 SessionEnd 在关机路径上，用户已经在等退出——1.5 秒而不是 10 分钟。

**常见误解**：以为 hook 失败会中断会话。不会：非阻塞错误只是 attachment，超时是 cancelled，只有 `blockingError` 且只在特定事件上才影响流程。第二个误解：以为交互模式与 SDK 模式的信任语义一致——恰好相反，SDK 模式**跳过**信任检查（`isInteractive` 为假直接 return false）。

### 3.8 execAgentHook：hook 里再起一个 agent

**做什么**：`AgentHook`（[`schemas.ts:129`](../../../claude-code-main/src/utils/plugins/schemas.ts#L129)）是第四种 hook 类型，字段是 `{type:'agent', prompt, if?, timeout?, model?, statusMessage?, once?}`，注意**没有** `command`——它的动作是起一个完整的 `query()`。`execAgentHook`([`execAgentHook.ts:36`](../../../claude-code-main/src/utils/hooks/execAgentHook.ts#L36)) 的流程：

1. `addArgumentsToPrompt(hook.prompt, jsonInput)` 把 `$ARGUMENTS` 换成 hook 输入的 JSON。
2. **不**走 `processUserInput`，直接 `createUserMessage`——注释写明「would trigger UserPromptSubmit hooks and cause infinite recursion」。这是关键限制之一。
3. 起工具集：父上下文的 tools 过滤掉 `ALL_AGENT_DISALLOWED_TOOLS`([`constants/tools.ts:36`](../../../claude-code-main/src/constants/tools.ts#L36))，再加一个 `StructuredOutputTool`。注释：「prevent stop hook agents from spawning subagents or entering plan mode」。`ALL_AGENT_DISALLOWED_TOOLS` 含 TaskOutput、ExitPlanModeV2、EnterPlanMode、Agent（非 ant 用户）、AskUserQuestion、TaskStop、Workflow（feature 开启时）。
4. 权限模式硬设 `'dontAsk'`，并临时加一条 `Read(/<transcriptPath>)` 的 session 允许规则。
5. `for await (const message of query({...}))`（`:167`）跑多轮，`MAX_AGENT_TURNS = 50`，`querySource: 'hook_agent'`，`thinkingConfig: {type:'disabled'}`，模型用 `hook.model ?? getSmallFastModel()`。
6. 从 attachment 里抓 `structured_output`，`hookResponseSchema()` 校验 `{ok, reason?}`，拿到就 abort 退出。
7. 无结构化输出时：若因超轮数中止 → `outcome:'cancelled'` + 埋点 `tengu_agent_stop_hook_max_turns`；否则也 cancelled（注释「don't show error to user」）。

**用途与限制**：用途是「验证类条件」——systemPrompt 字面写着 `You are verifying a stop condition in Claude Code... The conversation transcript is available at: <path>`，`ok:false` 时带 reason。限制有硬编码的六条：不能再触发 UserPromptSubmit（防递归）、不能开 subagent（除 ant 用户）、不能进 plan mode、最多 50 轮、默认 60 秒、必须用 StructuredOutput 收敛。

**关键锚点**：[`execAgentHook @ src/utils/hooks/execAgentHook.ts:36`](../../../claude-code-main/src/utils/hooks/execAgentHook.ts#L36)、[`query @ src/utils/hooks/execAgentHook.ts:167`](../../../claude-code-main/src/utils/hooks/execAgentHook.ts#L167)、[`ALL_AGENT_DISALLOWED_TOOLS @ src/constants/tools.ts:36`](../../../claude-code-main/src/constants/tools.ts#L36)、[`AgentHookSchema @ src/schemas/hooks.ts:128`](../../../claude-code-main/src/schemas/hooks.ts#L128)。

**为什么这么设计**：让「停止条件」可以用自然语言表达而不只是退出码。命令型 hook 只能给 0/2，agent 型 hook 能读 transcript、翻代码、给理由。代价是延迟与成本，所以用 small-fast 模型 + 50 轮上限 + 默认小超时。

**常见误解**：以为 agent hook 能递归触发 hook 形成「hook 链」。不能——第 2 步刻意绕开 `processUserInput`，而 `query()` 内部的 PreToolUse 等 hook 仍会触发（这个方向没有阻断），只有 UserPromptSubmit 被绕开。第二个误解：以为 `agent` hook 与技能的 `context:'fork'` 是同一机制。不是：`fork` 走 `executeForkedSkill`([`SkillTool.ts:122`](../../../claude-code-main/src/tools/SkillTool/SkillTool.ts#L122))，带 agent 类型与独立的 token 预算；agent hook 是固定 systemPrompt + 结构化输出收敛。

### 3.9 信任模型：什么条件下扩展会被执行

**做什么**：把「执行」拆成四种动作，各自的信任前提不同：

| 动作 | 是否需要工作区信任 | 需要什么额外条件 | 锚点 |
| --- | --- | --- | --- |
| hook 执行（全部 27 类） | **是**（交互模式）；SDK 模式隐式信任 | `!shouldDisableAllHooksIncludingManaged()`；`!CLAUDE_CODE_SIMPLE`；`if` 条件匹配 | [`shouldSkipHookDueToTrust @ src/utils/hooks.ts:286`](../../../claude-code-main/src/utils/hooks.ts#L286) |
| hook 只跑 managed | 不需要（这是策略） | `policySettings.allowManagedHooksOnly===true`，或非 managed 的 `disableAllHooks===true` 导致只剩 managed | [`shouldAllowManagedHooksOnly @ src/utils/hooks/hooksConfigSnapshot.ts:62`](../../../claude-code-main/src/utils/hooks/hooksConfigSnapshot.ts#L62) |
| 插件安装/启用 | 安装是用户主动动作，无额外运行时信任门 | 策略不阻断（`isPluginBlockedByPolicy`）、marketplace 来源在 allowlist、名字不冒充官方 | [`isPluginBlockedByPolicy @ src/utils/plugins/pluginPolicy.ts:17`](../../../claude-code-main/src/utils/plugins/pluginPolicy.ts#L17) |
| 技能调用 | **不额外要求**（技能的 shell 注入走权限链） | `!disableModelInvocation`（模型侧）或用户显式 `/`；`allowedTools` 只放宽、不放宽信任 | [`executeShellCommandsInPrompt @ src/utils/promptShellExecution.ts:69`](../../../claude-code-main/src/utils/promptShellExecution.ts#L69) |

技能正文里的 `` !`cmd` `` 与 ```` ```! ```` 块**不是无条件的**：`[promptShellExecution.ts:98](../../../claude-code-main/src/utils/promptShellExecution.ts#L98)` 先调 `hasPermissionsToUseTool(shellTool, {command}, ...)`，`behavior !== 'allow'` 就抛 `MalformedCommandError`。`allowedTools` 的作用是把自己列出的工具塞进 `alwaysAllowRules.command`（`[SkillTool.ts:779-802](../../../claude-code-main/src/tools/SkillTool/SkillTool.ts#L779-L802)`），**只放宽不收紧**，且不改信任状态。MCP 来源的技能被**硬性禁止**执行内联 shell（`[loadSkillsDir.ts:371](../../../claude-code-main/src/skills/loadSkillsDir.ts#L371)` 注释：「MCP skills are remote and untrusted — never execute inline shell commands」，代码是 `if (loadedFrom !== 'mcp')`）。

三条策略轴（都在 `policySettings`，即 managed settings）：`disableAllHooks`（全禁，含 managed）、`allowManagedHooksOnly`（只跑 managed）、`strictPluginOnlyCustomization`（`isRestrictedToPluginOnly('hooks'|'skills')`，非 managed 的 settings hooks 与磁盘技能被挡，但**插件**提供的 hook 与 agent frontmatter hook 不受影响，注释在 [`hooksConfigSnapshot.ts:38-44`](../../../claude-code-main/src/utils/hooks/hooksConfigSnapshot.ts#L38-L44) 明确划界）。

**关键锚点**：[`shouldSkipHookDueToTrust @ src/utils/hooks.ts:286`](../../../claude-code-main/src/utils/hooks.ts#L286)、[`checkHasTrustDialogAccepted @ src/utils/config.ts:697`](../../../claude-code-main/src/utils/config.ts#L697)、[`shouldAllowManagedHooksOnly @ src/utils/hooks/hooksConfigSnapshot.ts:62`](../../../claude-code-main/src/utils/hooks/hooksConfigSnapshot.ts#L62)、[`shouldDisableAllHooksIncludingManaged @ src/utils/hooks/hooksConfigSnapshot.ts:83`](../../../claude-code-main/src/utils/hooks/hooksConfigSnapshot.ts#L83)、[`executeShellCommandsInPrompt @ src/utils/promptShellExecution.ts:69`](../../../claude-code-main/src/utils/promptShellExecution.ts#L69)。

**为什么这么设计**：注释给的理由是纵深防御——hook 是「arbitrary commands from .claude/settings.json」，且 hook 配置在信任对话框出现**之前**就被 `captureHooksConfigSnapshot()` 抓走了，所以执行侧必须再查一次。技能不设独立信任门，是因为它的危险动作（shell）已经落在既有权限链里，再叠一层会形成两套真源。

**常见误解**：以为「信任工作区」= 允许一切扩展。信任只解锁 **hook 执行**；插件策略、marketplace allowlist、官方名字保护各自独立判定。第二个误解：以为 `--plugin-dir` 能绕过企业策略。不能——`mergePluginSources`(`:3009`) 的注释明确写「Exception: marketplace plugins locked by managed settings cannot be overridden」。

### 3.10 扩展如何影响工具调用链

**做什么**：具体接入行号（`H-EXT-TO-TOOLS`）：

- **进入**：[`toolExecution.ts:800`](../../../claude-code-main/src/services/tools/toolExecution.ts#L800) 的 `for await (const result of runPreToolUseHooks(...))`，在 `tool.call()` **之前**。此时 `processedInput` 已完成 `backfillObservableInput` 的浅拷贝回填（[`toolExecution.ts:783-796`](../../../claude-code-main/src/services/tools/toolExecution.ts#L783-L796)），所以 hook 看到的是「派生字段已补全」的输入。
- **映射**：`runPreToolUseHooks`([`toolHooks.ts:435`](../../../claude-code-main/src/services/tools/toolHooks.ts#L435)) 把 `AggregatedHookResult` 逐条转成三种对主循环有用的 yield：`hookPermissionResult`（allow/deny/ask）、`hookUpdatedInput`（改写入参）、`preventContinuation`/`stopReason`。`blockingError` → `behavior:'deny'`（`:483-497`）。
- **出去**：[`toolHooks.ts:56`](../../../claude-code-main/src/services/tools/toolHooks.ts#L56) 的 `for await (const result of executePostToolHooks(...))`，在工具返回**之后**；`PostToolUse` 的 `updatedMCPToolOutput` 可以替换 MCP 工具的返回值（`processHookJSONOutput`(`:489`) 的 `case 'PostToolUse'`）。
- **不进工具链的**：`Stop`/`SubagentStop` 在 `query/stopHooks.ts`，`SessionStart` 在 `sessionStart.ts`，`UserPromptSubmit` 在提交路径，`PreCompact`/`PostCompact` 在压缩路径。

所以「扩展影响工具调用链」只有两个接入点（Pre 与 Post），但它们的影响面覆盖四件事：**是否允许**（permissionBehavior）、**入参是什么**（updatedInput）、**要不要停下**（preventContinuation）、**给模型补什么上下文**（additionalContext）。

**关键锚点**：[`runPreToolUseHooks @ src/services/tools/toolHooks.ts:435`](../../../claude-code-main/src/services/tools/toolHooks.ts#L435)、[`executePreToolHooks @ src/utils/hooks.ts:3394`](../../../claude-code-main/src/utils/hooks.ts#L3394)、[`executePostToolHooks @ src/utils/hooks.ts:3450`](../../../claude-code-main/src/utils/hooks.ts#L3450)。

**为什么这么设计**：把 hook 插在「输入已回填、权限尚未最终裁定」的位置，让 hook 既是**策略输入**（可 deny/allow）又是**策略对象**（本身受信任门约束）。`updatedInput` 的存在使 hook 可以重写命令（例如强制加 `--dry-run`），而回填发生在 hook 之前保证了 hook 不用自己算派生字段。

**常见误解**：以为 hook 能看到 `tool.call()` 的真实结果再决定阻断 PreToolUse。不能——Pre 在 call 之前，Post 在之后但**没有**阻断能力（它的 `blockingError` 只作为反馈，不撤销已发生的工具效果）。

### 3.11 热重载：`/reload-plugins` 做了什么

**做什么**：命令本体只有两步（`commands/reload-plugins/reload-plugins.ts`）：CCR 远程模式下先 `redownloadUserSettings()` 再 `settingsChangeDetector.notifyChange('userSettings')`；然后 `refreshActivePlugins(context.setAppState)`。

`refreshActivePlugins`([`refresh.ts:72`](../../../claude-code-main/src/utils/plugins/refresh.ts#L72)) 的顺序是有讲究的：

1. `clearAllCaches()`([`cacheUtils.ts:44`](../../../claude-code-main/src/utils/plugins/cacheUtils.ts#L44)) → 先 `clearAllPluginCaches()`(`:26`)，它清 plugin/command/agent/hook/options/outputStyle 六类 memoize，并 fire-and-forget 地 `pruneRemovedPluginHooks()`（只剪不增）。
2. `clearPluginCacheExclusions()` —— 孤儿排除是「会话冻结」的，`/reload-plugins` 是显式「磁盘变了」信号，所以重算。
3. **先** `await loadAllPlugins()`（全量，会 clone/copy），**再**并行 `getPluginCommands()` + `getAgentDefinitionsWithOverrides()`。注释解释了这个顺序：`getPluginCommands` 走 `loadAllPluginsCacheOnly`（另一个 memoize），若并发会读到尚未写盘的 `installed_plugins.json` 而返回 `plugin-cache-miss`；`loadAllPlugins` 完成时会**主动预热** cache-only 那个 memoize（[`pluginLoader.ts:3103`](../../../claude-code-main/src/utils/plugins/pluginLoader.ts#L3103)）。
4. 并行 `loadPluginMcpServers` / `loadPluginLspServers` 填充每个插件的 `mcpServers`/`lspServers` 缓存槽（这两个槽不是 `loadAllPlugins` 填的）。
5. `setAppState` 写入 `plugins.{enabled,disabled,commands,errors,needsRefresh:false}` + `agentDefinitions`，并把 `mcp.pluginReconnectKey + 1`（触发 MCP 连接 effect 重跑）。
6. `reinitializeLspServerManager()` 无条件调用（移除最后一个 LSP 插件也要清配置）。
7. **最后** `await loadPluginHooks()`，单独 try/catch（hook 存 `STATE.registeredHooks`，不在 AppState，失败不丢前面已写的数据）。

返回给用户的是六项计数：plugins / skills / agents / hooks / plugin MCP servers / plugin LSP servers，外加错误数（`error_count = errors.length + (hook_load_failed ? 1 : 0)`）。

**关键锚点**：[`refreshActivePlugins @ src/utils/plugins/refresh.ts:72`](../../../claude-code-main/src/utils/plugins/refresh.ts#L72)、[`clearAllCaches @ src/utils/plugins/cacheUtils.ts:44`](../../../claude-code-main/src/utils/plugins/cacheUtils.ts#L44)、[`loadAllPlugins @ src/utils/plugins/pluginLoader.ts:3096`](../../../claude-code-main/src/utils/plugins/pluginLoader.ts#L3096)、[`clearPluginCache @ src/utils/plugins/pluginLoader.ts:3225`](../../../claude-code-main/src/utils/plugins/pluginLoader.ts#L3225)。

**为什么这么设计**：`refresh.ts` 头部把模型写成三层（intent/材料化/活跃组件），`/reload-plugins` 是**只动 Layer 3** 的操作；`reconciler.ts` 的 `reconcileMarketplaces`(`:114`) 才是 Layer 1→2。注释还特意列了「NOT called from」：`/plugin` 菜单与 `useManagePlugins` 的 needsRefresh effect 都**只设置 `needsRefresh` 标记并提示用户**，不自动 reload。这是刻意的：加载插件可能要 clone，不能在一个 UI 操作后隐式发生。

**常见误解**：以为 `/reload-plugins` 会重新拉 marketplace。不会——它调 `loadAllPlugins()` 但不调 `reconcileMarketplaces()`；marketplace 的更新走 `refreshMarketplace`([`marketplaceManager.ts:2365`](../../../claude-code-main/src/utils/plugins/marketplaceManager.ts#L2365))。第二个误解：以为它会重读 managed settings。注释明确写「Managed settings intentionally NOT re-fetched: it already polls hourly」。

### 3.12 扩展的失败模式

**做什么**：四类失败的完整处置链。

**（1）manifest 非法**。分三个子情况，行为不同：
- **JSON 语法错**：`loadPluginManifest` 抛 `corrupt manifest file ... JSON parse error: ...`（[`pluginLoader.ts:1216`](../../../claude-code-main/src/utils/plugins/pluginLoader.ts#L1216)）。抛出点在 `createPluginFromPath` 内，调用方 `showLoadingState` 那层没有 try/catch，所以异常会向上冒到 `loadPluginsFromMarketplaceEntry` 的 `Promise.allSettled`(`:2038`)，最终变成一条 `{type:'generic-error'}` 而**该插件被跳过**，其余插件不受影响（`allSettled` + 逐条 push）。
- **schema 校验失败**：抛 `invalid manifest file ... Validation errors: a.b: msg, ...`（`:1189`），错误文本把 `err.path.join('.')` 拼进去，所以用户能定位到具体字段。
- **manifest 不存在**：**不失败**，返回最小 manifest（`:1161-1166`）。

`claude plugin validate`（`validatePluginManifest`，[`validatePlugin.ts:129`](../../../claude-code-main/src/utils/plugins/validatePlugin.ts#L129)）是**预检**工具，不参与运行期加载；它额外做路径穿越检查（`checkPathTraversal`，`:92`）并把 marketplace-only 字段报 warning。

**（2）hook 超时**。`outcome:'cancelled'` + `hook_cancelled` attachment（`:2473-2493`），不阻塞、不报错。SessionEnd 路径特殊：超时预算 1.5 秒，且 [`gracefulShutdown.ts:424`](../../../claude-code-main/src/utils/gracefulShutdown.ts#L424) 的 failsafe 是 `Math.max(5000, budget+3500)`，即使 hook 全挂死进程也会退出。

**（3）插件目录缺失**。两条路径的措辞不同：
- **cache-only 档**（启动期）：`loadPluginFromMarketplaceEntryCacheOnly`(`:2098`) 在 `installPath` 不存在时推 `{type:'plugin-cache-miss', source, plugin, installPath}`，**返回 null**，插件被跳过。注释说明这是为了让交互启动不等 git clone。
- **全量档**（`/reload-plugins`）：`loadPluginFromMarketplaceEntry`(`:2191`) 在相对路径不存在时推 `{type:'generic-error', error:'Plugin directory not found at path: ...'}` 并返回 null。
- **`--plugin-dir` 指向不存在的路径**：`loadSessionOnlyPlugins`(`:2928`) 推 `{type:'path-not-found', source:'inline[i]', path, component:'commands'}` 后 `continue`。

组件的子路径缺失则更细：`validatePluginPaths`(`:1265`) 并行 `pathExists` 但**按原顺序**处理结果，缺失的推 `{type:'path-not-found', component:'commands'|'agents'|'skills'|'hooks'|'output-styles'}`，**已存在的照常加载**。所以「一个插件的三个 command 里有一个路径写错」的结果是：两个可用，一条 error。

**（4）marketplace 不可达**。四种降级，都在 `marketplaceManager.ts`：
- `loadKnownMarketplacesConfig`(`:264`) 在文件损坏时抛 `ConfigParseError`；`loadKnownMarketplacesConfigSafe`(`:309`) 捕获后**返回 `{}`**。注释警告：Safe 只能用在只读路径，load→mutate→save 路径必须用抛错版本，否则会用新条目覆盖掉整份损坏文件。
- `getMarketplaceCacheOnly`(`:2081`) 读缓存失败（含 ENOENT）一律返回 `null`，只 `logForDebugging` 到 warn。
- `getMatchingHooks` 外层**整个包在 try/catch 里**，任何异常 → `return []`（[`hooks.ts:1877-1879`](../../../claude-code-main/src/utils/hooks.ts#L1877-L1879)）。这是 hook 系统的兜底：配置再乱也不会让工具调用崩溃。
- 官方 marketplace 的 GCS 拉取失败返回 `null`，`officialMarketplaceStartupCheck.ts` 有 `RETRY_CONFIG` 退避重试，调用方决定是否 fall through 到 git。

**企业策略的 fail-closed 特例**（`loadPluginsFromMarketplaces`(`:1955-1985`)）：若配置了 allowlist 或非空 blocklist，而某个 marketplace 的来源**查不到**（配置损坏或条目缺失），则推 `marketplace-blocked-by-policy` 并**拒绝加载**，而不是跳过策略检查后放行。注释把这个 fail-open 风险写得很明确。

**关键锚点**：[`loadPluginManifest @ src/utils/plugins/pluginLoader.ts:1147`](../../../claude-code-main/src/utils/plugins/pluginLoader.ts#L1147)、[`loadPluginFromMarketplaceEntryCacheOnly @ src/utils/plugins/pluginLoader.ts:2098`](../../../claude-code-main/src/utils/plugins/pluginLoader.ts#L2098)、[`loadKnownMarketplacesConfigSafe @ src/utils/plugins/marketplaceManager.ts:309`](../../../claude-code-main/src/utils/plugins/marketplaceManager.ts#L309)、[`validatePluginPaths @ src/utils/plugins/pluginLoader.ts:1265`](../../../claude-code-main/src/utils/plugins/pluginLoader.ts#L1265)。

**为什么这么设计**：贯穿全部失败模式的一条原则是**「扩展坏了不能拖垮会话」**：`Promise.allSettled` 而非 `all`、`getSkills` 每个来源单独 catch、`getMatchingHooks` 整体 try/catch、`loadPluginHooks` 在 refresh 里单独 try。唯一例外是策略相关的检查，那里刻意反转为 fail-closed——因为「不知道是否被禁」比「错误放行」更危险。

**常见误解**：以为 manifest 写错会让插件完全不可用——JSON 语法错确实会跳过整个插件，但组件路径写错只丢弃那一个组件。第二个误解：以为 `known_marketplaces.json` 损坏会导致启动失败——只读路径用 Safe 版本返回 `{}`，但**有企业策略时**会因此 fail-closed 把插件全部挡掉，这个组合行为不直观。

## 4. 锚点表

| # | 符号 | 位置 | 说明 |
| --- | --- | --- | --- |
| 1 | `loadPluginManifest` | [`src/utils/plugins/pluginLoader.ts:1147`](../../../claude-code-main/src/utils/plugins/pluginLoader.ts#L1147) | 读 `.claude-plugin/plugin.json`；缺失→最小 manifest，非法→抛错 |
| 2 | `createPluginFromPath` | [`src/utils/plugins/pluginLoader.ts:1348`](../../../claude-code-main/src/utils/plugins/pluginLoader.ts#L1348) | 探测 commands/agents/skills/output-styles 默认目录，装载 hooks |
| 3 | `loadAllPlugins` | [`src/utils/plugins/pluginLoader.ts:3096`](../../../claude-code-main/src/utils/plugins/pluginLoader.ts#L3096) | 全量装载（会 clone/copy），供 `/reload-plugins` 等刷新路径 |
| 4 | `loadAllPluginsCacheOnly` | [`src/utils/plugins/pluginLoader.ts:3137`](../../../claude-code-main/src/utils/plugins/pluginLoader.ts#L3137) | 不触网，读 installed_plugins.json 的 installPath，启动消费方用 |
| 5 | `mergePluginSources` | [`src/utils/plugins/pluginLoader.ts:3009`](../../../claude-code-main/src/utils/plugins/pluginLoader.ts#L3009) | session > marketplace > builtin；managed 锁定的不可被 session 覆盖 |
| 6 | `clearPluginCache` | [`src/utils/plugins/pluginLoader.ts:3225`](../../../claude-code-main/src/utils/plugins/pluginLoader.ts#L3225) | 清两个 memoize + 必要时 resetSettingsCache |
| 7 | `PluginManifestSchema` | [`src/utils/plugins/schemas.ts:884`](../../../claude-code-main/src/utils/plugins/schemas.ts#L884) | 11 个子 schema 的 shape 拼接；顶层 strip、嵌套 strict |
| 8 | `PluginManifestMetadataSchema` | [`src/utils/plugins/schemas.ts:274`](../../../claude-code-main/src/utils/plugins/schemas.ts#L274) | name/version/description/author/homepage/repository/license/keywords/dependencies |
| 9 | `PluginHooksSchema` | [`src/utils/plugins/schemas.ts:328`](../../../claude-code-main/src/utils/plugins/schemas.ts#L328) | `hooks.json` 的包装结构 `{description?, hooks}` |
| 10 | `PluginManifestCommandsSchema` | [`src/utils/plugins/schemas.ts:429`](../../../claude-code-main/src/utils/plugins/schemas.ts#L429) | 三形态：单路径 / 路径数组 / name→CommandMetadata 映射 |
| 11 | `PluginManifestSkillsSchema` | [`src/utils/plugins/schemas.ts:484`](../../../claude-code-main/src/utils/plugins/schemas.ts#L484) | 额外 skills 目录，`RelativePath` 必须 `./` 开头 |
| 12 | `PluginManifestMcpServerSchema` | [`src/utils/plugins/schemas.ts:543`](../../../claude-code-main/src/utils/plugins/schemas.ts#L543) | 支持 `.mcp.json` 路径、mcpb 路径/URL、内联 record、数组 |
| 13 | `PluginManifestUserConfigSchema` | [`src/utils/plugins/schemas.ts:632`](../../../claude-code-main/src/utils/plugins/schemas.ts#L632) | 键须匹配 `^[A-Za-z_]\w*$`，会变成 `CLAUDE_PLUGIN_OPTION_<KEY>` |
| 14 | `PluginSourceSchema` | [`src/utils/plugins/schemas.ts:1062`](../../../claude-code-main/src/utils/plugins/schemas.ts#L1062) | 6 变体：相对路径 / npm / pip / url / github / git-subdir |
| 15 | `MarketplaceSourceSchema` | [`src/utils/plugins/schemas.ts:906`](../../../claude-code-main/src/utils/plugins/schemas.ts#L906) | 8 变体 discriminatedUnion，含 hostPattern 与 settings |
| 16 | `PluginMarketplaceEntrySchema` | [`src/utils/plugins/schemas.ts:1254`](../../../claude-code-main/src/utils/plugins/schemas.ts#L1254) | `PluginManifestSchema().partial().extend({name,source,category,tags,strict})` |
| 17 | `PluginMarketplaceSchema` | [`src/utils/plugins/schemas.ts:1293`](../../../claude-code-main/src/utils/plugins/schemas.ts#L1293) | marketplace.json 顶层；name 校验含反冒充与保留名 |
| 18 | `PluginIdSchema` | [`src/utils/plugins/schemas.ts:1339`](../../../claude-code-main/src/utils/plugins/schemas.ts#L1339) | 强制 `plugin@marketplace` 正则 |
| 19 | `InstalledPluginSchema` | [`src/utils/plugins/schemas.ts:1446`](../../../claude-code-main/src/utils/plugins/schemas.ts#L1446) | V1 安装条目：version/installedAt/installPath/gitCommitSha |
| 20 | `PluginInstallationEntrySchema` | [`src/utils/plugins/schemas.ts:1517`](../../../claude-code-main/src/utils/plugins/schemas.ts#L1517) | V2 条目：多 scope、projectPath、installPath 数组化 |
| 21 | `PluginScopeSchema` | [`src/utils/plugins/schemas.ts:1506`](../../../claude-code-main/src/utils/plugins/schemas.ts#L1506) | `managed`/`user`/`project`/`local` 四档 |
| 22 | `getPluginsDirectory` | [`src/utils/plugins/pluginDirectories.ts:53`](../../../claude-code-main/src/utils/plugins/pluginDirectories.ts#L53) | `CLAUDE_CODE_PLUGIN_CACHE_DIR` 覆盖，否则 `~/.claude/plugins` |
| 23 | `reconcileMarketplaces` | [`src/utils/plugins/reconciler.ts:114`](../../../claude-code-main/src/utils/plugins/reconciler.ts#L114) | Layer-1→2：让 known_marketplaces.json 追上 settings 意图 |
| 24 | `addMarketplaceSource` | [`src/utils/plugins/marketplaceManager.ts:1782`](../../../claude-code-main/src/utils/plugins/marketplaceManager.ts#L1782) | 先过策略再触网；源幂等；保留名来源校验 |
| 25 | `getMarketplaceCacheOnly` | [`src/utils/plugins/marketplaceManager.ts:2081`](../../../claude-code-main/src/utils/plugins/marketplaceManager.ts#L2081) | 只读缓存，失败返回 null |
| 26 | `loadKnownMarketplacesConfigSafe` | [`src/utils/plugins/marketplaceManager.ts:309`](../../../claude-code-main/src/utils/plugins/marketplaceManager.ts#L309) | 任何错误返回 `{}`；只允许只读路径使用 |
| 27 | `refreshMarketplace` | [`src/utils/plugins/marketplaceManager.ts:2365`](../../../claude-code-main/src/utils/plugins/marketplaceManager.ts#L2365) | 更新单个 marketplace 的缓存（与 `/reload-plugins` 不同） |
| 28 | `fetchOfficialMarketplaceFromGcs` | [`src/utils/plugins/officialMarketplaceGcs.ts:47`](../../../claude-code-main/src/utils/plugins/officialMarketplaceGcs.ts#L47) | GCS 镜像拉官方 marketplace，失败返 null 由调用方回落 git |
| 29 | `loadInstalledPluginsV2` | [`src/utils/plugins/installedPluginsManager.ts:315`](../../../claude-code-main/src/utils/plugins/installedPluginsManager.ts#L315) | 读 `installed_plugins.json`（V2），带 V1→V2 迁移 |
| 30 | `addPluginInstallation` | [`src/utils/plugins/installedPluginsManager.ts:406`](../../../claude-code-main/src/utils/plugins/installedPluginsManager.ts#L406) | 按 `scope+projectPath` upsert 一条安装记录 |
| 31 | `getInstalledPluginsFilePath` | [`src/utils/plugins/installedPluginsManager.ts:78`](../../../claude-code-main/src/utils/plugins/installedPluginsManager.ts#L78) | `<plugins dir>/installed_plugins.json` |
| 32 | `validatePluginManifest` | [`src/utils/plugins/validatePlugin.ts:129`](../../../claude-code-main/src/utils/plugins/validatePlugin.ts#L129) | `claude plugin validate` 的预检；含路径穿越检查与 warning |
| 33 | `validatePluginContents` | [`src/utils/plugins/validatePlugin.ts:763`](../../../claude-code-main/src/utils/plugins/validatePlugin.ts#L763) | 校验插件目录内的组件文件 |
| 34 | `loadMcpbFile` | [`src/utils/plugins/mcpbHandler.ts:698`](../../../claude-code-main/src/utils/plugins/mcpbHandler.ts#L698) | mcpb/dxt 下载解压、manifest 校验、user_config 判定 |
| 35 | `isPluginBlockedByPolicy` | [`src/utils/plugins/pluginPolicy.ts:17`](../../../claude-code-main/src/utils/plugins/pluginPolicy.ts#L17) | `policySettings.enabledPlugins[id] === false` 即策略禁用 |
| 36 | `detectAndUninstallDelistedPlugins` | [`src/utils/plugins/pluginBlocklist.ts:64`](../../../claude-code-main/src/utils/plugins/pluginBlocklist.ts#L64) | marketplace 里消失的插件按 `forceRemoveDeletedPlugins` 卸载并标记 |
| 37 | `isPluginZipCacheEnabled` | [`src/utils/plugins/zipCache.ts:55`](../../../claude-code-main/src/utils/plugins/zipCache.ts#L55) | 插件以 zip 形态缓存时的开关 |
| 38 | `getSkillDirCommands` | [`src/skills/loadSkillsDir.ts:638`](../../../claude-code-main/src/skills/loadSkillsDir.ts#L638) | 四路磁盘来源 + legacy commands，按 cwd memoize |
| 39 | `parseSkillFrontmatterFields` | [`src/skills/loadSkillsDir.ts:185`](../../../claude-code-main/src/skills/loadSkillsDir.ts#L185) | SKILL.md frontmatter 的 17 字段解析，文件/MCP 共用 |
| 40 | `createSkillCommand` | [`src/skills/loadSkillsDir.ts:270`](../../../claude-code-main/src/skills/loadSkillsDir.ts#L270) | 把解析结果造成 `Command`，内含 shell 注入与变量替换 |
| 41 | `getSkillsPath` | [`src/skills/loadSkillsDir.ts:78`](../../../claude-code-main/src/skills/loadSkillsDir.ts#L78) | 四类来源的目录路径映射；`plugin` 返回字面量 `'plugin'` |
| 42 | `discoverSkillDirsForPaths` | [`src/skills/loadSkillsDir.ts:861`](../../../claude-code-main/src/skills/loadSkillsDir.ts#L861) | 文件触碰时从所在目录向上补扫 `.claude/skills`，跳过 gitignore |
| 43 | `activateConditionalSkillsForPaths` | [`src/skills/loadSkillsDir.ts:997`](../../../claude-code-main/src/skills/loadSkillsDir.ts#L997) | `paths` 匹配后把条件技能移入 dynamicSkills |
| 44 | `registerBundledSkill` | [`src/skills/bundledSkills.ts:53`](../../../claude-code-main/src/skills/bundledSkills.ts#L53) | bundled 技能注册；`files` 首次调用才解压 |
| 45 | `initBundledSkills` | [`src/skills/bundled/index.ts:24`](../../../claude-code-main/src/skills/bundled/index.ts#L24) | 启动期同步注册全部 bundled 技能 |
| 46 | `registerClaudeApiSkill` | [`src/skills/bundled/claudeApi.ts:180`](../../../claude-code-main/src/skills/bundled/claudeApi.ts#L180) | 语言探测 + 按语言筛文档；内容走 lazy import |
| 47 | `getBuiltinPluginSkillCommands` | [`src/plugins/builtinPlugins.ts:108`](../../../claude-code-main/src/plugins/builtinPlugins.ts#L108) | 内置插件贡献的技能（与 bundled 技能不同层） |
| 48 | `SkillTool` | [`src/tools/SkillTool/SkillTool.ts:331`](../../../claude-code-main/src/tools/SkillTool/SkillTool.ts#L331) | 模型侧技能调用入口；`executeForkedSkill` 在 `:122` |
| 49 | `getMcpSkillCommands` | [`src/commands.ts:547`](../../../claude-code-main/src/commands.ts#L547) | MCP 技能筛选，整段被 `feature('MCP_SKILLS')` 包住 |
| 50 | `getSkillToolCommands` | [`src/commands.ts:563`](../../../claude-code-main/src/commands.ts#L563) | 模型可见技能列表的过滤规则（描述/来源四条件） |
| 51 | `loadAllCommands` | [`src/commands.ts:449`](../../../claude-code-main/src/commands.ts#L449) | 扩展与命令的**唯一**拼装点，拼接顺序硬编码 |
| 52 | `getCommands` | [`src/commands.ts:476`](../../../claude-code-main/src/commands.ts#L476) | 启动期命令表，memoize；动态技能在此现场插入 |
| 53 | `getSkills` | [`src/commands.ts:353`](../../../claude-code-main/src/commands.ts#L353) | 四路技能来源并行 + 每路独立 catch 成 `[]` |
| 54 | `getPluginCommands` | [`src/utils/plugins/loadPluginCommands.ts:414`](../../../claude-code-main/src/utils/plugins/loadPluginCommands.ts#L414) | 只读 enabled 插件；`--bare` 且无 `--plugin-dir` 时短路成 `[]` |
| 55 | `getPluginSkills` | [`src/utils/plugins/loadPluginCommands.ts:840`](../../../claude-code-main/src/utils/plugins/loadPluginCommands.ts#L840) | 插件 skills 目录装载，命名空间 `<plugin>:<ns>:<name>` |
| 56 | `loadPluginHooks` | [`src/utils/plugins/loadPluginHooks.ts:91`](../../../claude-code-main/src/utils/plugins/loadPluginHooks.ts#L91) | 把插件 hooks 转成 `PluginHookMatcher` 并原子换入 `STATE.registeredHooks` |
| 57 | `setupPluginHookHotReload` | [`src/utils/plugins/loadPluginHooks.ts:255`](../../../claude-code-main/src/utils/plugins/loadPluginHooks.ts#L255) | 只在 policySettings 变化且快照不同时重载 |
| 58 | `refreshActivePlugins` | [`src/utils/plugins/refresh.ts:72`](../../../claude-code-main/src/utils/plugins/refresh.ts#L72) | `/reload-plugins` 的 Layer-3 刷新主体 |
| 59 | `clearAllCaches` | [`src/utils/plugins/cacheUtils.ts:44`](../../../claude-code-main/src/utils/plugins/cacheUtils.ts#L44) | 六类 plugin memoize + 命令/agent/prompt 缓存全清 |
| 60 | `verifyAndDemote` | [`src/utils/plugins/dependencyResolver.ts:177`](../../../claude-code-main/src/utils/plugins/dependencyResolver.ts#L177) | 依赖不满足的插件在会话内降级为 disabled，**不写设置** |
| 61 | `loadPluginAgents` | [`src/utils/plugins/loadPluginAgents.ts:231`](../../../claude-code-main/src/utils/plugins/loadPluginAgents.ts#L231) | 插件 agent 定义，交 [`loadAgentsDir.ts:355`](../../../claude-code-main/src/tools/AgentTool/loadAgentsDir.ts#L355) 并入 activeAgents |
| 62 | `getMatchingHooks` | [`src/utils/hooks.ts:1603`](../../../claude-code-main/src/utils/hooks.ts#L1603) | 五来源合并 + matchQuery 过滤 + 去重 + `if` 过滤；整体 try/catch |
| 63 | `getHooksConfig` | [`src/utils/hooks.ts:1492`](../../../claude-code-main/src/utils/hooks.ts#L1492) | 快照 + registeredHooks + sessionHooks + functionHooks 的合并 |
| 64 | `matchesPattern` | [`src/utils/hooks.ts:1346`](../../../claude-code-main/src/utils/hooks.ts#L1346) | matcher 三形态：`*`/精确与管道/正则；含遗留工具名回退 |
| 65 | `prepareIfConditionMatcher` | [`src/utils/hooks.ts:1390`](../../../claude-code-main/src/utils/hooks.ts#L1390) | `if` 条件求值器，仅四类工具事件可构造 |
| 66 | `shouldSkipHookDueToTrust` | [`src/utils/hooks.ts:286`](../../../claude-code-main/src/utils/hooks.ts#L286) | 交互模式未信任 → 全部 hook 静默跳过；SDK 模式放行 |
| 67 | `getSessionEndHookTimeoutMs` | [`src/utils/hooks.ts:176`](../../../claude-code-main/src/utils/hooks.ts#L176) | 环境变量优先，默认 1500ms |
| 68 | `createBaseHookInput` | [`src/utils/hooks.ts:301`](../../../claude-code-main/src/utils/hooks.ts#L301) | 所有 hook 输入的公共字段：session_id/transcript_path/cwd/agent_id |
| 69 | `HookBlockingError` | [`src/utils/hooks.ts:330`](../../../claude-code-main/src/utils/hooks.ts#L330) | `{blockingError, command}`，阻塞的唯一载体 |
| 70 | `processHookJSONOutput` | [`src/utils/hooks.ts:489`](../../../claude-code-main/src/utils/hooks.ts#L489) | 把 hook stdout 的 JSON 映射成 permissionBehavior/updatedInput/context |
| 71 | `execCommandHook` | [`src/utils/hooks.ts:747`](../../../claude-code-main/src/utils/hooks.ts#L747) | 子进程 hook；注入 `CLAUDE_PLUGIN_ROOT`/`CLAUDE_ENV_FILE`/option 环境变量 |
| 72 | `getPreToolHookBlockingMessage` | [`src/utils/hooks.ts:1882`](../../../claude-code-main/src/utils/hooks.ts#L1882) | PreToolUse 阻塞的错误文案 |
| 73 | `getStopHookMessage` | [`src/utils/hooks.ts:1894`](../../../claude-code-main/src/utils/hooks.ts#L1894) | Stop hook 打回时给模型的反馈文案 |
| 74 | `hasBlockingResult` | [`src/utils/hooks.ts:2983`](../../../claude-code-main/src/utils/hooks.ts#L2983) | REPL 外 hook 结果的阻塞判定（任一 `blocked`） |
| 75 | `executePreToolHooks` | [`src/utils/hooks.ts:3394`](../../../claude-code-main/src/utils/hooks.ts#L3394) | 先 `hasHookForEvent` 判空，再构造输入交给 `executeHooks` |
| 76 | `executeSessionEndHooks` | [`src/utils/hooks.ts:4097`](../../../claude-code-main/src/utils/hooks.ts#L4097) | 关机路径；失败写 stderr，无阻塞语义 |
| 77 | `executeUserPromptSubmitHooks` | [`src/utils/hooks.ts:3826`](../../../claude-code-main/src/utils/hooks.ts#L3826) | 提交前；阻塞语义是「这次提交被挡」 |
| 78 | `executeStopHooks` | [`src/utils/hooks.ts:3639`](../../../claude-code-main/src/utils/hooks.ts#L3639) | 停止前；阻塞会带消息重入主循环 |
| 79 | `execAgentHook` | [`src/utils/hooks/execAgentHook.ts:36`](../../../claude-code-main/src/utils/hooks/execAgentHook.ts#L36) | 第四种 hook：起完整 query 循环验证条件 |
| 80 | `query` | [`src/utils/hooks/execAgentHook.ts:167`](../../../claude-code-main/src/utils/hooks/execAgentHook.ts#L167) | hook 内起 agent 的那一行；`MAX_AGENT_TURNS=50` |
| 81 | `registerFrontmatterHooks` | [`src/utils/hooks/registerFrontmatterHooks.ts:18`](../../../claude-code-main/src/utils/hooks/registerFrontmatterHooks.ts#L18) | agent/skill frontmatter 的 hooks 注册；子 agent 的 Stop 转 SubagentStop |
| 82 | `registerSkillHooks` | [`src/utils/hooks/registerSkillHooks.ts:20`](../../../claude-code-main/src/utils/hooks/registerSkillHooks.ts#L20) | 技能调用时注册 session hooks；`once` 靠 onHookSuccess 移除 |
| 83 | `addSessionHook` | [`src/utils/hooks/sessionHooks.ts:68`](../../../claude-code-main/src/utils/hooks/sessionHooks.ts#L68) | 写入 `AppState.sessionHooks`，按 sessionId 作用域 |
| 84 | `shouldAllowManagedHooksOnly` | [`src/utils/hooks/hooksConfigSnapshot.ts:62`](../../../claude-code-main/src/utils/hooks/hooksConfigSnapshot.ts#L62) | 只跑 managed hooks 的两种成因 |
| 85 | `shouldDisableAllHooksIncludingManaged` | [`src/utils/hooks/hooksConfigSnapshot.ts:83`](../../../claude-code-main/src/utils/hooks/hooksConfigSnapshot.ts#L83) | 仅 managed 的 `disableAllHooks:true` 才全禁 |
| 86 | `HookCommandSchema` | [`src/schemas/hooks.ts:176`](../../../claude-code-main/src/schemas/hooks.ts#L176) | 四类 hook 的 discriminatedUnion：command/prompt/agent/http |
| 87 | `HookMatcherSchema` | [`src/schemas/hooks.ts:194`](../../../claude-code-main/src/schemas/hooks.ts#L194) | `{matcher?, hooks[]}`，matcher 的 describe 只提工具名 |
| 88 | `HooksSchema` | [`src/schemas/hooks.ts:211`](../../../claude-code-main/src/schemas/hooks.ts#L211) | `z.partialRecord(z.enum(HOOK_EVENTS), HookMatcher[])` |
| 89 | `HOOK_EVENTS` | [`src/entrypoints/sdk/coreTypes.ts:25`](../../../claude-code-main/src/entrypoints/sdk/coreTypes.ts#L25) | 27 类事件的权威枚举 |
| 90 | `runPreToolUseHooks` | [`src/services/tools/toolHooks.ts:435`](../../../claude-code-main/src/services/tools/toolHooks.ts#L435) | 把 hook 结果映射成 deny/allow/updatedInput/preventContinuation |
| 91 | `checkHasTrustDialogAccepted` | [`src/utils/config.ts:697`](../../../claude-code-main/src/utils/config.ts#L697) | 信任判定；false 不缓存以便中途接受能生效 |
| 92 | `executeShellCommandsInPrompt` | [`src/utils/promptShellExecution.ts:69`](../../../claude-code-main/src/utils/promptShellExecution.ts#L69) | 技能正文 `` !`cmd` `` 的执行；先过权限链 |
| 93 | `ALL_AGENT_DISALLOWED_TOOLS` | [`src/constants/tools.ts:36`](../../../claude-code-main/src/constants/tools.ts#L36) | agent hook 与 subagent 的工具黑名单 |
| 94 | `getBuiltinPlugins` | [`src/plugins/builtinPlugins.ts:57`](../../../claude-code-main/src/plugins/builtinPlugins.ts#L57) | `@builtin` 插件注册表，与 marketplace/bundled 三层区分 |

## 5. 数据结构与消息形态

本节给三类 manifest 的**最小可用示例**，全部照抄 schema，不自创字段。

### 5.1 插件 manifest：`<plugin-root>/.claude-plugin/plugin.json`

最小可用（只有 `name` 必填）：

```json
{
  "name": "my-plugin"
}
```

带齐七类组件的形态（每类都对应 `PluginManifestSchema` 的一个子 schema）：

```json
{
  "name": "code-assistant",
  "version": "1.2.0",
  "description": "AI-powered code assistance tools",
  "author": { "name": "John Doe", "email": "john@example.com" },
  "homepage": "https://example.com/code-assistant",
  "keywords": ["coding", "ai"],
  "commands": ["./extra-commands/*.md"],
  "agents": ["./agents/reviewer.md"],
  "skills": ["./extra-skills"],
  "outputStyles": ["./output-styles"],
  "hooks": "./custom-hooks.json",
  "mcpServers": { "my-server": { "command": "node", "args": ["./server.js"] } },
  "lspServers": { "ts": { "command": "typescript-language-server", "args": ["--stdio"] } },
  "userConfig": {
    "API_KEY": {
      "type": "string",
      "title": "API Key",
      "description": "Token used for requests",
      "required": true,
      "sensitive": true
    }
  },
  "channels": [{ "server": "my-server", "displayName": "My Channel" }],
  "settings": { "agent": "general-purpose" },
  "dependencies": ["formatter@tools"]
}
```

字段约束（来自代码，不是推测）：

| 字段 | 类型 | 约束 |
| --- | --- | --- |
| `name` | string | 非空、不含空格（kebab-case 是建议不是校验） |
| `version` | string | 无校验（注释说遵循 semver，但 schema 不检查） |
| `homepage` | string | `.url()` 校验 |
| `repository` | string | 无校验 |
| `hooks` | string \| object \| (string\|object)[] | 字符串须 `./` 开头且 `.json` 结尾 |
| `commands` | string \| string[] \| `Record<name, CommandMetadata>` | 每个路径须 `./` 开头；对象形态的每项必须**恰好**有 `source` 或 `content` 之一 |
| `agents` | string \| string[] | 须 `./` 开头且 `.md` 结尾 |
| `skills` | string \| string[] | 只须 `./` 开头（目录） |
| `outputStyles` | string \| string[] | 只须 `./` 开头 |
| `mcpServers` | string \| object \| array | 字符串须 `./`+`.json` 或是 `.mcpb`/`.dxt` 路径/URL |
| `userConfig` | `Record<key, Option>` | key 须 `^[A-Za-z_]\w*$`；Option 是 **strictObject**（未知键报错） |
| `channels[].server` | string | 非空；须与 `mcpServers` 的某个 key 对应（**运行期**在 `mcpPluginIntegration.ts` 校验，schema 不校验） |
| `settings` | `Record<string, unknown>` | 只有 allowlist 的键被保留（注释：currently `agent`） |
| `dependencies` | string[] | 裸名解析为「声明者自己的 marketplace」 |

`CommandMetadata`（`commands` 的对象形态）是：`{source?, content?, description?, argumentHint?, model?, allowedTools?}`，且 `(source && !content) || (!source && content)` 的 `.refine`——两者**不能同时有**也不能同时无。

**两个实测的注意点**：官方注释里的示例写了 `"commands": ["./extra-commands/*.md"]`（带 glob），但 `RelativeCommandPath` 是 `z.string().startsWith('./')` 与 `.endsWith('.md')` 的联合，**没有 glob 支持**——schema 里还留着 `// TODO (future work): allow globs?`。该示例本身是过时的。同理 `lspServers` 的 `LspServerConfigSchema` 用 `z.strictObject`，未知键会报错。

### 5.2 marketplace：`<marketplace-root>/.claude-plugin/marketplace.json`

```json
{
  "name": "my-marketplace",
  "owner": { "name": "My Org", "email": "plugins@example.com" },
  "metadata": {
    "pluginRoot": "./plugins",
    "version": "1.0.0",
    "description": "Internal plugins"
  },
  "forceRemoveDeletedPlugins": false,
  "allowCrossMarketplaceDependenciesOn": ["claude-plugins-official"],
  "plugins": [
    {
      "name": "code-formatter",
      "source": "./plugins/code-formatter",
      "description": "Formats code",
      "category": "development",
      "tags": ["formatting"],
      "strict": true
    },
    {
      "name": "db-assistant",
      "source": { "source": "github", "repo": "acme/db-assistant", "ref": "main" },
      "strict": true
    }
  ]
}
```

`name` 的校验链（`MarketplaceNameSchema`(`:216`)，五条 refine）：非空、不含空格、不含 `/` `\` `..` 且不等于 `.`、不冒充官方（`isBlockedOfficialName`：非 ASCII 字符直接挡，防 homograph）、不等于 `inline`/`builtin`（保留名）。`ALLOWED_OFFICIAL_MARKETPLACE_NAMES` 是 8 个白名单名；保留名还要求来源是 `OFFICIAL_GITHUB_ORG = 'anthropics'`。

安装状态：`~/.claude/plugins/installed_plugins.json`

```json
{
  "version": 2,
  "plugins": {
    "code-formatter@anthropic-tools": [
      { "scope": "user", "installPath": "/home/u/.claude/plugins/cache/...", "version": "1.0.0", "installedAt": "2024-01-15T10:30:00Z" },
      { "scope": "project", "projectPath": "/path/to/project", "installPath": "...", "version": "1.1.0" }
    ]
  }
}
```

### 5.3 技能：`<skills-dir>/<skill-name>/SKILL.md`

```markdown
---
name: Deploy Helper
description: Deploy the current service to staging or prod.
when_to_use: Use when the user asks to deploy, ship, or release.
allowed-tools: Bash(git push:*), Read, Grep
argument-hint: "[environment]"
arguments: [environment]
model: sonnet
user-invocable: true
disable-model-invocation: false
context: fork
agent: general-purpose
version: 1.0.0
effort: medium
shell: bash
paths:
  - "src/**/*.ts"
hooks:
  PreToolUse:
    - matcher: "Bash"
      hooks:
        - type: command
          command: "./scripts/check-env.sh"
          timeout: 30
---

# Deploy

Base directory is provided by the loader. Use ${CLAUDE_SKILL_DIR}/scripts/deploy.sh.
Session: ${CLAUDE_SESSION_ID}
```

**判定规则（代码事实）**：
- 文件必须是 `<dir>/SKILL.md`（大小写不敏感，`isSkillFile` 用 `/^skill\.md$/i`）。放 `<dir>/foo.md` 在 `skills/` 下**不会**被识别。
- `Command.name` = 目录名；frontmatter 的 `name` 只作为 `userFacingName`（显示名）。这一点与直觉相反。
- `description` 缺失时从正文首段提取；`hasUserSpecifiedDescription` 决定它能否进入模型可见列表（插件技能必须有）。
- 正文里的 `` !`cmd` `` / ```` ```! ```` 会被执行后内联替换，且**先过权限链**；MCP 来源一律跳过。
- `${CLAUDE_SKILL_DIR}`、`${CLAUDE_SESSION_ID}`、`$ARGUMENTS`、命名参数会被替换。

### 5.4 hook 配置：三种载体，同一个 schema

**载体 A：`settings.json` 的 `hooks` 键**（或插件 `hooks/hooks.json`，后者外面多一层 `{description?, hooks}`）

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Write|Edit",
        "hooks": [
          { "type": "command", "command": "./lint.sh", "timeout": 30, "if": "Write(*.ts)" }
        ]
      }
    ],
    "Stop": [
      {
        "matcher": "*",
        "hooks": [
          { "type": "agent", "prompt": "Verify tests ran and passed. $ARGUMENTS", "timeout": 60 }
        ]
      }
    ]
  }
}
```

**载体 B：skill / agent frontmatter 的 `hooks` 字段**（同一 `HooksSchema()`，但注册为 session hooks，作用域是当次会话/该 agent）

**载体 C：代码里注册的 callback / function hook**（`HookCommandSchema` 不覆盖，无法持久化）

四种 `HookCommand` 的字段（`HookCommandSchema`(`:176`) 的 `buildHookSchemas`）：

| type | 必填 | 可选 |
| --- | --- | --- |
| `command` | `command` | `if`, `shell`, `timeout`, `statusMessage`, `once`, `async`, `asyncRewake` |
| `prompt` | `prompt` | `if`, `timeout`, `model`, `statusMessage`, `once` |
| `agent` | `prompt` | `if`, `timeout`, `model`, `statusMessage`, `once` |
| `http` | `url` | `if`, `timeout`, `headers`, `allowedEnvVars`, `statusMessage`, `once` |

`timeout` 一律是**秒**（`z.number().positive()`），运行期 `* 1000` 转毫秒。

### 5.5 hook 的输入与输出形态

**输入**（`createBaseHookInput`(`:301`) + 各事件的判别字段）：`{session_id, transcript_path, cwd, permission_mode?, agent_id?, agent_type?, hook_event_name, ...}`。各事件追加：PreToolUse → `{tool_name, tool_input, tool_use_id}`；SessionStart → `{source}`；SessionEnd → `{reason}`；Notification → `{notification_type}`；FileChanged → `{file_path}`；ConfigChange → `{source}`。

**输出**（`syncHookResponseSchema`）：公共字段 `continue?`、`suppressOutput?`、`stopReason?`、`decision?: 'approve'|'block'`、`reason?`、`systemMessage?`，加上 `hookSpecificOutput` 的判别联合，每个事件有自己的字段：

| `hookSpecificOutput.hookEventName` | 可用字段 |
| --- | --- |
| `PreToolUse` | `permissionDecision`, `permissionDecisionReason`, `updatedInput`, `additionalContext` |
| `PostToolUse` | `additionalContext`, `updatedMCPToolOutput` |
| `PostToolUseFailure` | `additionalContext` |
| `UserPromptSubmit` | `additionalContext` |
| `SessionStart` | `additionalContext`, `initialUserMessage`, `watchPaths` |
| `Setup` / `SubagentStart` / `Notification` | `additionalContext` |
| `PermissionDenied` | `retry` |
| `PermissionRequest` | `decision`（含 `behavior`, `updatedInput`） |
| `Elicitation` / `ElicitationResult` | `action`, `content` |

**消息形态**：hook 结果不直接变成对话消息，而是先包成 attachment，`type` 是六个之一：`hook_success`、`hook_blocking_error`、`hook_non_blocking_error`、`hook_cancelled`、`hook_error_during_execution`、`hook_additional_context`。成功且无内容时刻意把 `content` 设为 `''` 以抑制「X hook success: Success」的系统提醒（`processHookJSONOutput` 末尾注释）。

## 6. 与其他流程的衔接

**← FLOW-08（`H-COMMAND-TO-EXT`，in）**：`loadAllCommands`([`src/commands.ts:449`](../../../claude-code-main/src/commands.ts#L449)) 是命令表与扩展的唯一合并点，它调用 `getPluginCommands`([`src/utils/plugins/loadPluginCommands.ts:414`](../../../claude-code-main/src/utils/plugins/loadPluginCommands.ts#L414))。FLOW-08 讲的是这张表**建好之后**如何被斜杠分流消费；本文讲的是它**如何被填满**。边界很硬：`getCommands` 之后的一切（`processSlashCommand`、typeahead、`builtinCommandNames` 的去重）归 FLOW-08；`getCommands` 之前的四路装载、memoize key、拼装顺序归本文。

需要向 FLOW-08 回填的一处修正：`src/commands.ts` 里 18 个 `name:'stub'` + `isEnabled:()=>false` 的占位模块确实存在且被 `INTERNAL_ONLY_COMMANDS` 收编，但它们**不是扩展**——不经插件/技能/hook 任何一条路径，`loadedFrom` 为空、`source` 为 `builtin`，且被 `isCommandEnabled` 在 `getCommands`(`:480`) 过滤掉。统计扩展数量时不应计入。

**→ FLOW-07（`H-EXT-TO-TOOLS`，out）**：本文给出的接入点是 `runPreToolUseHooks`([`src/services/tools/toolHooks.ts:435`](../../../claude-code-main/src/services/tools/toolHooks.ts#L435)) → `executePreToolHooks`([`src/utils/hooks.ts:3394`](../../../claude-code-main/src/utils/hooks.ts#L3394))，它在 `tool.call()` 之前、权限链裁定之中。序列是 [`toolExecution.ts:800`](../../../claude-code-main/src/services/tools/toolExecution.ts#L800)（调 `runPreToolUseHooks`）→ [`toolHooks.ts:435`](../../../claude-code-main/src/services/tools/toolHooks.ts#L435)（映射 hook 结果）→ [`hooks.ts:3394`](../../../claude-code-main/src/utils/hooks.ts#L3394)（构造输入）→ [`hooks.ts:1952`](../../../claude-code-main/src/utils/hooks.ts#L1952)（并行执行）。FLOW-07 从工具编排侧看到的是「工具调用前有一串可 deny 的拦截器」；本文补充的是「拦截器从哪来、为什么可能一个都没跑（信任/策略/bare/无配置四重短路）」。

**与任务书契约的一处不符（需总控裁定）**：派单时给出的 `H-EXT-TO-TOOLS` 示例是 `to: getCommands @ src/commands.ts`，而 FLOW-07 文档里该 handoff 的既有定义是 [`from: loadPluginAgents @ loadPluginAgents.ts:231`](../../../claude-code-main/src/utils/plugins/loadPluginAgents.ts#L231) → [`to: pluginAgents @ loadAgentsDir.ts:355`](../../../claude-code-main/src/tools/AgentTool/loadAgentsDir.ts#L355)，两条都指向「插件 agent」，不是「hook → 工具链」。我实测后按 `H-EXT-TO-TOOLS` 的**名字**（EXT→TOOLS）理解为「扩展如何进入工具调用链」，因此本文 front-matter 里写的是 [`from: runPreToolUseHooks @ toolHooks.ts:435`](../../../claude-code-main/src/services/tools/toolHooks.ts#L435) → [`to: executePreToolHooks @ hooks.ts:3394`](../../../claude-code-main/src/utils/hooks.ts#L3394)，并把 [`loadPluginAgents → loadAgentsDir.ts:355`](../../../claude-code-main/src/tools/AgentTool/loadAgentsDir.ts#L355) 这条作为**第二条边**在下面正文里交代。三处（任务书 / FLOW-07 / 本文）需要一个统一说法；我的判断依据是：`getCommands` 属于 `H-COMMAND-TO-EXT`（FLOW-08 那条），若 `H-EXT-TO-TOOLS` 也指向 `getCommands` 会与前者重复，而「TOOLS」字面只可能指工具链。

与 FLOW-07 的另一条边是**插件提供 agent**：`loadPluginAgents`([`src/utils/plugins/loadPluginAgents.ts:231`](../../../claude-code-main/src/utils/plugins/loadPluginAgents.ts#L231)) 的返回值在 [`loadAgentsDir.ts:355`](../../../claude-code-main/src/tools/AgentTool/loadAgentsDir.ts#L355) 被并入 `allAgentsList`，顺序是 `[...builtInAgents, ...pluginAgents, ...customAgents]`——即**插件 agent 覆盖内置、被用户自定义覆盖**。这条本文只在 §3.0 的对比表里点了一句，agent 的生命周期归 FLOW-07。

**return/stop 的语义归属**：`Stop` hook 的 `blockingError` 会让 [`query.ts:1282`](../../../claude-code-main/src/query.ts#L1282) 带着消息**重入**主循环，这属于 FLOW-03 的迭代体；本文只负责说明「这条 attachment 是 hook 产出的、它长什么样」。同样 `PreCompact`/`PostCompact` hook 的触发点在压缩阶梯里（FLOW-03），本文只列事件与执行器。

**与 FLOW-04 的边界**：hook 的 `permissionBehavior` 与 `updatedInput` 最终汇入权限判定，但 hook **本身**的信任门（`shouldSkipHookDueToTrust`）与策略门（managed-only）不属于权限规则体系，是独立的一套。技能 `allowedTools` 注入 `alwaysAllowRules.command` 这件事落在权限侧（[`SkillTool.ts:779`](../../../claude-code-main/src/tools/SkillTool/SkillTool.ts#L779)），本文只说明它是「放宽」而非「授权」。

**与 FLOW-11（MCP）的边界**：`PluginManifestMcpServerSchema` 声明 mcpServers，`loadPluginMcpServers`([`mcpPluginIntegration.ts:131`](../../../claude-code-main/src/utils/plugins/mcpPluginIntegration.ts#L131)) 把配置读出来，之后连接与协议归 MCP 流程。MCP 侧的「技能」`feature('MCP_SKILLS')` 生产者 `src/skills/mcpSkills.ts` **在本树缺失**（只被 `require` 引用），所以「MCP resource → skill Command」这一段本文无法给出实现，已进 open_questions。

## 7. open_questions

1. **`_missing-modules.md` 的扫描口径漏了 `require()`，导致 82 个缺失目标未被记录。** 我用「本地相对 `require('./x.js')` 解析 → `x.ts`/`x.tsx`/`x.js` 是否存在」重扫全部 1902 个文件，得 126 处引用 / 82 个唯一缺失目标。与本流程直接相关的五个：`src/skills/mcpSkills.ts`、`src/skills/bundled/dream.ts`、`src/skills/bundled/hunter.ts`、`src/skills/bundled/runSkillGenerator.ts`、`src/services/skillSearch/remoteSkillLoader.ts`。其中 `mcpSkills.ts` 是 `feature('MCP_SKILLS')` 下 MCP 技能的唯一生产者（`client.ts:119`、[`useManageMCPConnections.ts:24`](../../../claude-code-main/src/services/mcp/useManageMCPConnections.ts#L24) 两处 `require`），因此「MCP resource 如何变成 prompt Command」在本树不可回答。同批缺失的还有 `src/skills/bundled/dream.ts`、`hunter.ts`、`runSkillGenerator.ts`，三者分别在 `feature('KAIROS'||'KAIROS_DREAM')`、`feature('REVIEW_ARTIFACT')`、`feature('RUN_SKILL_GENERATOR')` 分支里，因此「这些 feature 打开后 /dream、/hunter 之类技能是否存在」不可判定——既不能断言有，也不能断言无。建议总控把清单口径从「只扫 import」改为「import + 字面量 require」。

2. **bundled 技能内容载体的缺失数量，两个口径差 2。** 代码里是 29 个 `.md` 目标（`claudeApiContent.ts` 26 条含 `SKILL.md`，`verifyContent.ts` 3 条含 `SKILL.md`）；`_missing-modules.md` 记 31 条（28+3），因为它按「`SKILL.md.ts` 模块是否存在」计数，且对 claude-api 少记了 `shared/live-sources.md`（该路径只在 `SKILL_FILES` 映射里以字符串键出现，不在 import 列表中）。引用时应说「29 个 `.md` 载体」，而不是「31 个缺失模块」。

3. **`verifyContent.ts` 在模块顶层就读 `SKILL_MD`，而 `verify` 技能被 `USER_TYPE !== 'ant'` 挡住。** [`verify.ts:11-13`](../../../claude-code-main/src/skills/bundled/verify.ts#L11-L13) 在 `registerVerifySkill()` 入口就 return，但 [`verifyContent.ts:10`](../../../claude-code-main/src/skills/bundled/verifyContent.ts#L10) 的 `parseFrontmatter(SKILL_MD)` 是**模块初始化期**执行，`SKILL_MD` 来自 `import skillMd from './verify/SKILL.md'`。这是「内容载体缺失但加载器在」最尖锐的一处：缺失文件落在初始化路径上而非调用路径上。Bun text loader 是否在非 ant 构建里仍会解析该 import，本树无法判定。

4. **`once: true` 的移除语义只在 skill 侧闭环。** [`registerSkillHooks.ts:36`](../../../claude-code-main/src/utils/hooks/registerSkillHooks.ts#L36) 用 `hook.once` 建 `onHookSuccess`，[`hooks.ts:2919`](../../../claude-code-main/src/utils/hooks.ts#L2919) 在 `outcome === 'success'` 时调用它移除 session hook。但 `settings.json` 里写的 `once: true`（`HookCommandSchema` 允许）在本树找不到对应实现——`clearRegisteredPluginHooks` / `pruneRemovedPluginHooks` 都是按插件粒度。settings 来源的 `once` 是否生效，代码没有答案。

5. **`matcher` 的匹配对象随事件切换，但 schema 的 describe 只说工具名。** `getMatchingHooks`(`:1603`) 的 switch 决定 matchQuery，27 类事件里 12 类有不同的匹配源（`source`/`trigger`/`notification_type`/`reason`/`error`/`agent_type`/`mcp_server_name`/`load_reason`/`basename(file_path)`），`HookMatcherSchema`(`:194`) 的 describe 仍是「String pattern to match (e.g. tool names like \"Write\")」。用户在 SessionStart 上写 `matcher: 'Bash'` 不会报错、也不会命中，schema 层无任何提示。

6. **`if` 条件在非工具事件上会被静默丢弃。** `prepareIfConditionMatcher`(`:1390`) 只对 PreToolUse/PostToolUse/PostToolUseFailure/PermissionRequest 返回匹配器；`getMatchingHooks` 里 `if (!ifMatcher) return false` 只 `logForDebugging`。若某个从 agent frontmatter 注册的 hook 带了 `if` 且事件不是这四类，行为是「永不触发」而不是「报配置错误」。

7. **插件 `settings` 的合并优先级依赖数组顺序，而顺序来自三源合并。** `mergePluginSettings`(`:3250`) 的注释是「Later plugins override earlier for the same key」，enabled 顺序来自 `mergePluginSources`(`:3009`) 的 session→marketplace→builtin。但 `settings` 的 allowlist 过滤发生在 load 期（`cachePluginSettings`:3281），若某插件在 `/reload-plugins` 期间从 enabled 变 disabled，已 merge 的值是否回退，代码里只有 `resetSettingsCache()` 的间接保证。

8. **`--bare` 模式仍然注册全部 bundled 技能与内置插件技能。** `getPluginCommands`(`:414`) 与 `getPluginSkills`(`:840`) 在 bare 且无 `--plugin-dir` 时短路成 `[]`，`getSkillDirCommands`(`:638`) 跳过目录扫描，但 `initBundledSkills()`([`main.tsx:1925`](../../../claude-code-main/src/main.tsx#L1925)) 与 `initBuiltinPlugins()` 无条件执行。所以 bare 掉的是「磁盘与网络来源」，不是「全部扩展」——命名与行为有落差，`--bare` 的语义边界在代码里没有集中定义。

9. **企业策略的 fail-closed 与 Safe 配置读取组合出非直观行为。** `loadKnownMarketplacesConfigSafe`(`:309`) 在配置损坏时返回 `{}`（为了不让只读路径崩溃），但 `loadPluginsFromMarketplaces`(`:1955-1985`) 在「有策略 + 来源查不到」时 fail-closed 拒绝加载。结果是：`known_marketplaces.json` 损坏 + 存在 allowlist → 所有插件被以 `marketplace-blocked-by-policy` 挡掉，错误文案指向「来源不在允许列表」而非「配置文件损坏」。

10. **`H-EXT-TO-TOOLS` 的端点定义三方不一致（任务书 / FLOW-07 / 本文）。** 派单示例写的是 `to: getCommands @ src/commands.ts`；FLOW-07 文档已把它定义成 [`loadPluginAgents @ loadPluginAgents.ts:231`](../../../claude-code-main/src/utils/plugins/loadPluginAgents.ts#L231) → [`pluginAgents @ loadAgentsDir.ts:355`](../../../claude-code-main/src/tools/AgentTool/loadAgentsDir.ts#L355)（两条都指插件 agent）；本文按名字（EXT→TOOLS）取 [`runPreToolUseHooks @ toolHooks.ts:435`](../../../claude-code-main/src/services/tools/toolHooks.ts#L435) → [`executePreToolHooks @ hooks.ts:3394`](../../../claude-code-main/src/utils/hooks.ts#L3394)。理由：`getCommands` 已属 `H-COMMAND-TO-EXT`，重复指向它会与该边冲突，而「TOOLS」字面只可能指工具链。§6 已把这个分歧写在正文，需总控统一口径；若不采纳本文取法，只需改 front-matter 两行，正文另有段落已交代 [`loadPluginAgents → loadAgentsDir.ts:355`](../../../claude-code-main/src/tools/AgentTool/loadAgentsDir.ts#L355) 这条边。

11. **`getPluginSkills` 用的是 `createPluginCommand` 而非 `createSkillCommand`。** 前者在 [`loadPluginCommands.ts:218`](../../../claude-code-main/src/utils/plugins/loadPluginCommands.ts#L218)，后者在 [`loadSkillsDir.ts:270`](../../../claude-code-main/src/skills/loadSkillsDir.ts#L270)，两者字段处理高度重合但不共享代码（`allowed-tools` 的 `${CLAUDE_PLUGIN_ROOT}` 替换只在前者、`paths` 条件技能只在后者、`hook` 注册路径也不同）。同一份 SKILL.md 放在 `~/.claude/skills/` 与放在插件的 `skills/` 下，得到的 `Command` 在 `paths` 与变量替换上行为不同。这是否是设计意图，代码里没有说明。
