---
doc_id: FLOW-07
title: 系统提示词装配
owner: flow-prompt
status: done
confidence: high
source_root: /home/edwin/SourceCode/deepseek-harness
source_rev: da0d984253
scope_in: ["SystemPrompt 服务与 section 注册排序", "每次 request 的 system 快照与 systemUpdates 增量", "工具 schema 并入", "agent-instructions 与 skills 注入", "运行时上下文(时间/工作目录/引用)", "compaction 摘要对 system 的处理", "前缀缓存影响"]
scope_out: ["模型历史投影(FLOW-04)", "各 section 的业务实现(FLOW-08 各 seam)"]
entry_anchor: "`SystemPrompt` @ packages/core/system-prompt/src/index.ts:488"
exit_anchor: "`sectionAdmissionsDefinition` @ packages/core/system-prompt/src/projection.ts:67"
handoff:
  - peer: FLOW-06
    direction: in
    anchor_id: "H-TOOL-TO-PROMPT"
    from: "工具 schema 参与系统提示词装配"
    to: "`SystemPrompt` @ packages/core/system-prompt/src/index.ts:488"
  - peer: FLOW-04
    direction: in
    anchor_id: "H-LOG-TO-PROMPT"
    from: "模型历史由日志投影而来，含 compaction 摘要"
    to: "`Session` @ packages/core/session/src/session.ts:31"
unverifiable: ["运行时行为（本树无依赖，不可执行）", "各 section 文本在真实部署中的最终字节：personaPrefix/personaSuffix/toolOrder 由 cordis.yml 配置，本树不含 shipped profile 的最终取值", "provider 侧前缀缓存命中率：仓库只把 `cacheReadTokens` 作为观测信号，代码与 Note 都不做断言（.agents/notes/implemented/feature/2026-09-02-in-history-system-prompt-replacement.md）"]
conflicts:
  - claim: "first-party section order 表把 `harness:source` 记为 -900、`app:web-surface` 记为 -800、`deployment:persona` 记为 0"
    doc: ".agents/notes/archived/architecture/2026-08-25-sparse-first-party-prompt-section-orders.md:24"
    code: "`SECTION_ORDERS` @ packages/core/system-prompt/src/index.ts:191"
    resolution: "以代码为准：`HARNESS_SOURCE = 10000`、`WEB_SURFACE = 10100`、`DEPLOYMENT_PERSONA_SUFFIX = 10200`，`DEPLOYMENT_PERSONA_PREFIX = 0`。该 archived note 发布于 2026-08-25，其顺序在 2026-09-06 被环境后缀决策改动（`.agents/notes/archived/bug-fix/2026-09-06-environment-prompt-suffix.md:14` 明确写 `HARNESS_SOURCE` 10000 / `WEB_SURFACE` 10100 / `DEPLOYMENT_PERSONA_SUFFIX` 10200）。archived note 已冻结，仍与现行代码冲突。"
  - claim: "repository prompt context 的分配是 `SANDBOX_POLICY` 110、`APPROVAL_POLICY` 115、`SUBAGENT_DELEGATION` 120，且每个 repository 贡献方都必须通过 `getContextOrder()` 取值"
    doc: ".agents/notes/archived/architecture/2026-08-25-sparse-first-party-prompt-section-orders.md:32"
    code: "`getContextOrder` @ packages/core/system-prompt/src/index.ts:582"
    resolution: "以代码为准：`packages/experimental/timeline/src/guidance.ts:51` 用字面量 `order: 120` 注册 `timeline:state`，既没走 `getContextOrder()`，也与 `SUBAGENT_DELEGATION` 撞号。context 排序只有 `a.order - b.order`（`comparePromptSections` 的 context 排序 @ packages/core/system-prompt/src/index.ts:796），没有 section 那样的 name tiebreak，因此该并列的最终顺序取决于 `merge()` 的插入顺序（即插件注册顺序），不由任何显式分配决定。见 open_questions #1。"
open_questions:
  - "`timeline:state` 用字面量 120 与 `SUBAGENT_DELEGATION` 撞号，而 context 排序无 name tiebreak（`comparePromptSections` 的 context 排序 @ packages/core/system-prompt/src/index.ts:796 只比较 order）。`Array.prototype.sort` 稳定，故并列顺序等于 `ScopedLayers.merge` 的插入顺序，即插件注册顺序。是否有任何测试或快照 pin 了这两种 context 并列时的相对顺序，未查实：`packages/experimental/timeline/tests/` 下未取得断言该并列顺序的证据。"
  - "`SECTION_ORDERS.TOOL_REPORT = 2900` 在整棵树的非测试代码里没有消费者：grep `'TOOL_REPORT'` 只命中 `SECTION_ORDERS`（packages/core/system-prompt/src/index.ts:218）与 `packages/core/system-prompt/tests/system-prompt.spec.ts:26` 的名字清单。是否存在未挂载、或已移除的 report 工具曾经占用该槽，未查实（`git log -S` 命中 43ac97b554 一次性集中分配）。"
  - "`PromptSection.order` 变大会不会触发整段重发：`assembleSystemAdmission` 在 `committed.order !== section.order` 时把该 section 计入 updates（`assembleSystemAdmission` @ packages/core/system-prompt/src/admission.ts:87），但只有 text 也变化时才加 replacement notice（admission.ts:128）。仓库没有解释『仅 order 变化』在模型侧是否可观测（文本块顺序会变，但 notice 省略）。是否有意为之，代码注释只写 'New sections and order-only updates need no replacement notice'（admission.ts:129），未说明模型如何理解无 notice 的纯重排。"
  - "`includeRuntimeContext: false` 与 `suppressRuntimeContext()` 的双重入口语义差异未查实：`Config.includeRuntimeContext` 在构造期调用一次 `suppressRuntimeContext()`（`suppressRuntimeContext` 调用 @ packages/core/system-prompt/src/index.ts:533），而 `persona` 插件在配置为 false 时也调用（packages/preset/persona/src/index.ts:66）。两者叠加时只是多一个 suppressor，语义相同；但 `refreshContext` 里 `suppressed` 判定同时看 global 与 scope chain（index.ts:663-664），一个 scope 的 suppressor 会否影响兄弟 scope 的 refresh，未有测试或注释说明。"
---

# 系统提示词装配（FLOW-07）

## 1. 一句话总览

`SystemPrompt` 是一个**按 scope 分层的注册表 + 一组纯比较函数**：每个插件在 `apply()` 里用 `section()` / `context()` / `tools()` / `variable()` 往自己 scope 的 `PromptLayer` 里登记条目；AgentLoop 在**每一步开始前**调一次 `assemble()`，把 global 层与 scope 祖先链合并、按 `(order, name)` 排序、求值文本、跑一次 `system-prompt/assemble` waterfall，再把插值后的文本与 Session 已提交的 folded 状态逐名比较；`systemUpdates(retry)` 在**每次模型尝试前**才计算，返回的 `system/message` 写入由 loop 落盘。系统提示词不是请求头字段，而是 surface 上的 `system/message` 事件，node 0 被特殊保护；compaction 只打一个 `needsRebuild` 标记，真正的重建延迟到下一次模型尝试。

## 2. 时序图

```mermaid
sequenceDiagram
    autonumber
    participant AgentLoop as AgentLoop.preStep
    participant Tools as ToolsService
    participant Prompt as SystemPrompt
    participant Layers as ScopedLayers
    participant WF as system-prompt/assemble
    participant Adm as assembleSystemAdmission
    participant Proj as ProjectionHandle
    participant Store as Session.surface
    participant Ctx as RuntimeContextProjection

    AgentLoop->>Tools: ToolStep.capture(tools, agent)
    AgentLoop->>Prompt: assemble(assembleContextFor(agent, signal) + modelSelection + toolStep)
    Prompt->>Proj: stateOf(session) (已提交 sections / complete / needsRebuild)
    Prompt->>Layers: chainLayers(scope) 然后 visibleLayers = global + 祖先链
    Prompt->>Prompt: sectionByName 逐层覆盖 / retained 记录 disposed 定义
    Prompt->>Prompt: comparePromptSections(order, name) 排序
    Prompt->>Prompt: 求值 section.text(context) 与 toolProviders
    Prompt->>Prompt: orderTools(collected, toolOrder, knownNames)
    Prompt->>WF: waterfall(scopeTarget, assembly, context)
    WF-->>Prompt: PromptPresentation (可被改写)
    Prompt->>Prompt: 再排序 / 恢复 completeSection / 过滤被抑制 context
    Prompt->>Prompt: interpolate + trim 然后 assertDistinctSections
    Prompt-->>AgentLoop: PromptAssembly + systemUpdates(retry) 闭包 + tools
    AgentLoop->>Ctx: refreshContext(assembly) 然后 renderContextSections / project
    AgentLoop->>Prompt: assembly.systemUpdates(!firstAttempt)
    Prompt->>Adm: assembleSystemAdmission(state, renderedSections)
    alt needsRebuild (compaction 后)
        Adm-->>Prompt: rebuild 单条 reset 消息
        Prompt->>Store: 先 replace 清空非空 addition，最后 replace node 0
    else 普通增量
        Adm-->>Prompt: append 的 system/message 列表
        Prompt->>Store: session.append('system/message', intent append)
    end
    AgentLoop->>AgentLoop: buildRequest(canonicalHeader + deriveMessages)
```

## 3. 分阶段正文

### 3.1 注册：条目落在「谁的 scope」

`section()` 走 `this.layers.effect(...)`，用 `scopeOf(ctx)` 决定写进 global 层还是某个 scope 层；同名 section 在同一层内是**数组**（`SectionRegistration[]`），因为同一名字可能被多次注册、需要按 disposer 精确回退（`section` @ [packages/core/system-prompt/src/index.ts:547](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L547)）。`context()` / `variable()` 用 `NamedEntries`，同名重复直接抛错（`context` @ [packages/core/system-prompt/src/index.ts:592](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L592)，构造函数里的 duplicateError 在 468-475 行拼了 scope 相关的提示语）。`tools()` 用 `AnonymousEntries`，多注册方**相加**而不是覆盖（`tools` @ [packages/core/system-prompt/src/index.ts:624](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L624)）。

三个内置 section 由服务自己在构造函数里注册：`harness:identity`（`includeHarnessIdentity` 默认 true）、`deployment:persona-prefix`、`deployment:persona-suffix`（`SystemPrompt` 构造 @ [packages/core/system-prompt/src/index.ts:515-532](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L515-L532)）。身份文本是硬编码字面量 `You are an AI agent powered by DeepSeek Harness.`（[index.ts:519](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L519)），不随部署变化——这是「固定开头」的唯一来源。

工具 guidance 是一种特殊 section：`ctx.tools.register()` 在同一个 `ctx.effect` 里既注册工具，又用 `systemPrompt.section()` 注册它的 guidance，并用 `guidanceTools` 记录共享同一 section 名的工具列表（`register` @ [packages/core/tools/src/index.ts:168](../../../deepseek-harness/packages/core/tools/src/index.ts#L168)，section 注册在 190-196 行，`guidanceText` 在 208 行按当前 scope 实际可见的工具过滤）。这解释了为什么「工具被 restriction 掉」时它的 schema 和 guidance 一起消失，而用 `section()` 手写的工具说明不会。

**常见误解**：`getSectionOrder()` 不是扩展 API，而是仓库内部的位置分配表；任何第三方插件只要给一个有限数字就能插进任意位置（`.agents/notes/archived/architecture/2026-08-25-sparse-first-party-prompt-section-orders.md` 的 Consequences 明确写 "Named order lookups are repository-owned placements rather than an extension API"）。

### 3.2 装配：五次合并、两次排序

`assemble()` 一次调用里发生的事按代码顺序是（`assemble` @ [packages/core/system-prompt/src/index.ts:693](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L693)）：

1. **快照已提交状态**：`this.admission.stateOf(session)` 读出 fold 后的 `{sections, complete, needsRebuild}`，并取出该 Session 的 `sessionSources`（记录每个名字最后一次可见的注册数组，含已 disposed 的），用于后面判退休（index.ts:697-702）。
2. **合并层**：`chainLayers(scope)` 返回「最远祖先在前、本 scope 在后」的层，`visibleLayers = [global, ...scopeLayers]`（[index.ts:705-706](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L705-L706)）。随后遍历，`sectionByName.set(name, registration.definition)` 让**后出现的层覆盖前面的层**，同一层内以该层数组里最后注册的定义为准（index.ts:709-715）。
3. **合成退休伪 section**：对 `retained` 里每个名字，若所有注册都已 disposed，就用「最后 disposed 的定义」的 `retirement` 文本造一个 `retire: true` 的条目；只有当该名字**曾经被提交过**（`admittedNames`）才保留，否则直接从 `retained` 删掉（[index.ts:721-748](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L721-L748)）。
4. **合并变量**：逐层跑 `variable` provider，后者覆盖前者（[index.ts:752-756](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L752-L756)）。上下文则用 `this.layers.merge(scope, layer => layer.contexts)`，语义是「global 先、然后从远祖到近 scope 依次 set」（[index.ts:757](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L757)）。这里有个不对称：section 是「逐层覆盖」的手写循环，context/variable 用 `merge`/循环，但**都对同名取最近 scope**。
5. **合并工具**：所有可见层的 `toolProviders` 全部求值、`structuredClone(parameters)` 脱壳、累加 `knownNames`（[index.ts:760-774](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L760-L774)）。
6. **排序**：`comparePromptSections` 先比 `order`，再比 code-unit name（`comparePromptSections` @ [packages/core/system-prompt/src/index.ts:306](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L306)，`compareNames` 在 301 行——注释写 "locale-independent, so the order is identical on every machine"）。
7. **互斥检查 + 求值**：超过一个 `complete: true` 直接抛错（[index.ts:777-780](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L777-L780)），然后逐个 `typeof section.text === 'function' ? section.text(context) : section.text` 求值（[index.ts:784](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L784)）。
8. **工具定序**：`orderTools(collected, this.toolOrder, knownNames)`（[index.ts:793](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L793)），`toolOrder` 缺失时按名字字典序（`orderTools` @ [packages/core/system-prompt/src/index.ts:284](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L284)）。
9. **context 排序**：只按 `a.order - b.order`，**没有 name tiebreak**（[index.ts:796](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L796)），这是与 section 排序的关键差异。
10. **waterfall**：`ctx.waterfall(scopeTarget(this, scope), 'system-prompt/assemble', assembly, context, ...)`（[index.ts:799-802](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L799-L802)），监听方可改写 `sections`/`contexts`/`variables`。
11. **waterfall 之后**：再排一次序（[index.ts:806](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L806)）、把预先捕获的 `completeSection` 强制还原成唯一 section（[index.ts:808-811](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L808-L811)，注释 "A registered complete prompt cannot be altered or supplemented by middleware"）、按 `required` 名字过滤被抑制的 context（[index.ts:812-815](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L812-L815)）。
12. **渲染成 admission 输入**：`interpolate`（除 `interpolate: false`）+ `trim`，退休条目变成 `{kind:'retired', notice}`，其余成为 `{kind:'active', text, replacement}`，最后 `assertDistinctSections` 保证名字非空且不重复（[index.ts:820-830](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L820-L830)，`assertDistinctSections` @ [packages/core/system-prompt/src/admission.ts:72](../../../deepseek-harness/packages/core/system-prompt/src/admission.ts#L72)）。
13. **返回闭包**：`systemUpdates: retry => this.systemUpdates(session, renderedSections, retry)`（[index.ts:831](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L831)）。注意此时**没有算出任何写入**，比较推迟到调用时刻。

所以答案是：**注册（1 次）→ 层合并（1 次）→ 退休合成（1 次）→ 变量/上下文合并（1 次）→ 工具合并（1 次）→ 排序（2 次，waterfall 前后各一次）→ waterfall 改写（1 次）→ 渲染（1 次）→ 与已提交状态比较（1 次，在 systemUpdates 调用时）**。

**常见误解**：`assemble()` 不产生任何 Session 写入，也不缓存结果；它对同一 step 只跑一次（`preStep` @ [packages/core/agent-loop/src/agent.ts:286](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L286)），retry 时复用同一份 assembly，注册表在 capture 之后的变化「等到下一次 assemble 才被看见」（`PromptAssembly.systemUpdates` 的 JSDoc，[index.ts:180-189](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L180-L189)）。

### 3.3 systemUpdates：append 还是 rebuild

`systemUpdates()` 第一件事是**重新**读当前 projection 状态（`systemUpdates` @ [packages/core/system-prompt/src/index.ts:835-836](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L835-L836)），因为从 assemble 到真正落盘之间可能发生了 compaction。两个短路条件：

- `retry && !state.needsRebuild` → 返回空数组（[index.ts:838](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L838)）。即：**重试只写 compaction 要求的那一次重建**，别的增量一律等到下一个 step。
- 否则交给 `assembleSystemAdmission(state, sections)`。

`assembleSystemAdmission` 的判定顺序（`assembleSystemAdmission` @ [packages/core/system-prompt/src/admission.ts:87](../../../deepseek-harness/packages/core/system-prompt/src/admission.ts#L87)）：

1. 先过滤掉「committed 里没有该名字」的 retired 条目（[admission.ts:92](../../../deepseek-harness/packages/core/system-prompt/src/admission.ts#L92)）——退休只对曾经生效过的源有意义。
2. `state.needsRebuild` → 直接 `rebuild`（[admission.ts:95-97](../../../deepseek-harness/packages/core/system-prompt/src/admission.ts#L95-L97)）。
3. `complete` 状态翻转 → 走 `replaceSystemPrompt` 加一条全量替换（[admission.ts:98-100](../../../deepseek-harness/packages/core/system-prompt/src/admission.ts#L98-L100)），并生成 supersession 前言（`supersession` @ [packages/core/system-prompt/src/admission.ts:62](../../../deepseek-harness/packages/core/system-prompt/src/admission.ts#L62)）。
4. 否则逐条比较：committed 不存在且（complete 或文本非空）→ 新增；文本或 order 变了 → 变更（[admission.ts:102-114](../../../deepseek-harness/packages/core/system-prompt/src/admission.ts#L102-L114)）。
5. 全都没变 → `{kind:'append', messages: []}`（[admission.ts:115](../../../deepseek-harness/packages/core/system-prompt/src/admission.ts#L115)），**不写任何事件**。
6. 有变更则拼一条含多个 text block 的 system 消息，每个 section 一个 block，变更文本前可插 replacement notice；notice 缺省时按「空文本=撤回」「非空=替换」二选一（[admission.ts:121-146](../../../deepseek-harness/packages/core/system-prompt/src/admission.ts#L121-L146)）。

落盘侧还有两个细节：首次提交即使一个 section 都没有，也会写一条**空 content 的 system head**来占住 node 0（[index.ts:841-845](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L841-L845)）；rebuild 时先把所有非空 addition 逐条 replace 成空，最后再 replace node 0（[index.ts:848-861](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L848-L861)，注释原文 "A head reset completes recovery; write it last so interrupted cleanup stays pending"）。node 0 的这个特殊地位由 surface 层强制：`assertSystemHeadRewrite` 只允许「恰好覆盖 node 0 的 system/message」改写它（`assertSystemHeadRewrite` @ [packages/core/session-store/src/surface.ts:169](../../../deepseek-harness/packages/core/session-store/src/surface.ts#L169)）。compaction 选择区间时也显式拒绝包含 head 的区间（`validateSurfaceRegion` @ [packages/compaction/compaction-basic/src/region.ts:338](../../../deepseek-harness/packages/compaction/compaction-basic/src/region.ts#L338)，抛错文本在 352 行）。

### 3.4 工具 schema 如何并入

工具 schema 与 section 是**两条独立输入**，但在同一次 `assemble()` 里产出：`tools` 不走 waterfall、不被 `complete` section 影响，直接作为 `PromptAssembly.tools` 交给 loop（[index.ts:793](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L793)、831）。真正提供 schema 的是 `ToolsService` 构造时注册的唯一 provider（`systemPrompt.section` 注册 @ [packages/core/tools/src/index.ts:145-153](../../../deepseek-harness/packages/core/tools/src/index.ts#L145-L153)）：它读 `context.toolStep`，若有则用该 step **已冻结**的声明，否则用当前 scope 的可见全集；`knownNames` 则把「被 restriction 掉的名字」也带上，供 `toolOrder` 校验区分「配置写错名字」与「名字合法但此 scope 隐藏」。

`toolStep` 来自 `ToolStep.capture(tools, agent)`，在 `assemble()` **之前**执行（`preStep` @ [packages/core/agent-loop/src/agent.ts:286-296](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L286-L296)）。所以 schema 集合、section 文本、变量都在同一时刻定格，`tools:sdk` 这种依赖 `toolStep` 的 section（[`packages/core/tool-registry-ptc/src/index.ts:187-190`](../../../deepseek-harness/packages/core/tool-registry-ptc/src/index.ts#L187-L190)）与 schema 天然一致。

工具集变化在前缀上的表现与 section 不同：请求头 `canonicalHeader` 记录 tools，`headerEquals` 逐条比较 schema（`headerEquals` @ [packages/core/session-store/src/request-header.ts:45](../../../deepseek-harness/packages/core/session-store/src/request-header.ts#L45)），不同就写一条 `request/header` reason `change`，并在 capability 允许时追加一条 `developer/message` 的 `tool-addition`/`tool-removal`（`buildRequest` @ [packages/core/agent-loop/src/agent.ts:638-687](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L638-L687)）。

### 3.5 运行时上下文：用户角色、尾部、可替换

`renderContextSections(assembly)` 把 context 贡献插值并保留名字（`renderContextSections` @ [packages/core/system-prompt/src/index.ts:391](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L391)），`joinContextSections` 加上固定前言 `Current runtime context. This snapshot supersedes earlier runtime-context snapshots.`（`joinContextSections` @ [packages/core/system-prompt/src/index.ts:375](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L375)）。真正的落盘在 loop：`RuntimeContextProjection.project(sections)` 与上一份保留快照做 deep-equal，不同才生成一条 `user/message`（`project` @ [packages/core/agent-loop/src/runtime-context.ts:76](../../../deepseek-harness/packages/core/agent-loop/src/runtime-context.ts#L76)，前言在 80-84 行，第二次起额外声明 "It replaces earlier versions of this context, including any retained in conversation summaries"）。

这条设计的三个后果都在代码里：

- 上下文**不占系统提示词**，所以它变化不会重写 node 0，只追加尾部；`working-directory` 的正文由 `contextText` 生成（`contextText` @ [packages/session/working-directory/src/index.ts:254](../../../deepseek-harness/packages/session/working-directory/src/index.ts#L254)，文本为 `Current working directory: "<path>".`）。
- 进程/机器相关的值被刻意从 section 挪到 context：`CONTEXT_ORDERS` 上方那行注释写得很直白——`// Process-specific paths and endpoints stay out of the cached system prompt.`（[index.ts:238](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L238)）；`harness-dev-context` 同时注册了「无值」的 section 和「带值」的 context（`apply` @ [packages/context/harness-dev-context/src/index.ts:135](../../../deepseek-harness/packages/context/harness-dev-context/src/index.ts#L135)，section 在 147/160 行，context 在 154/167 行）。
- `required: true` 的 context 不受 `includeRuntimeContext: false` 与 `suppressRuntimeContext()` 影响（[index.ts:665](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L665)、795、813；`refreshContext` 里也重新按 `required` 补回，[index.ts:661-681](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L661-L681)）。

`working-directory` 还示范了如何**在装配过程中**改 context 而不改 section：它监听 `system-prompt/assemble` 并 `{prepend:true}`，先 `await ensure()` 再 `next()`，最后直接改 `assembly.contexts` 里自己那条（[`packages/session/working-directory/src/index.ts:158-172`](../../../deepseek-harness/packages/session/working-directory/src/index.ts#L158-L172)）。这是本树里仅有的两个 waterfall 监听方之一（另一个是 browser-use-runtime 在浏览器未就绪时过滤掉自己的 `mcp:...` section，[`packages/experimental/browser-use-runtime/src/mcp.ts:248`](../../../deepseek-harness/packages/experimental/browser-use-runtime/src/mcp.ts#L248)）。

### 3.6 agent-instructions 与 skills：**不进 system prompt**

这是本节最容易误判的地方。`agent-instructions` 完全不调用 `systemPrompt`（在该包 src 下 grep `systemPrompt` 零命中），它注册的是一个 `agent/pre-step` 监听器（`apply` @ [packages/context/agent-instructions/src/index.ts:90](../../../deepseek-harness/packages/context/agent-instructions/src/index.ts#L90)，监听器在 367 行），最终产出 `source.kind === 'agent-instructions'` 的 **user 角色**消息（`agentInstructionsMessage` @ [packages/context/agent-instructions/src/state.ts:99](../../../deepseek-harness/packages/context/agent-instructions/src/state.ts#L99)）。技能清单同理：tool-skill 的目录也走 `agent/pre-step`（[`packages/skill/tool-skill/src/index.ts:230`](../../../deepseek-harness/packages/skill/tool-skill/src/index.ts#L230)），产出 `source.kind === 'skill-catalog'` 的 user 消息。

发现过程（AGENTS.md 怎么被找到）：

1. `ctx.workingDirectory.environment(session)` 决定「本地」还是「某个非本地环境」，`cwd` 与 `projectRoot` 由 `ensure`/`findProjectRoot` 得到（`findProjectRoot` @ [packages/context/agent-instructions/src/files.ts:240](../../../deepseek-harness/packages/context/agent-instructions/src/files.ts#L240)）。
2. 项目根到 cwd 之间逐级目录按 `ancestorChain`（[files.ts:263](../../../deepseek-harness/packages/context/agent-instructions/src/files.ts#L263)）展开，每级目录再依次试 `instructionFileCandidates` 与 `localInstructionFileCandidates`（[files.ts:373-379](../../../deepseek-harness/packages/context/agent-instructions/src/files.ts#L373-L379)）。候选默认值就是 `['AGENTS.md', 'CLAUDE.md']`（`DEFAULT_INSTRUCTION_FILE_CANDIDATES` @ [packages/context/agent-instructions/src/config.ts:12](../../../deepseek-harness/packages/context/agent-instructions/src/config.ts#L12)）。
3. 用户全局链另算（`dshHome` 与 `agentsHome` 两级），因此总量上界是两倍 `maxBytes`。
4. 之后每次成功的 `read`/`write`/`edit` 触碰会触发 `reconcileInstructionContext`（[files.ts:254](../../../deepseek-harness/packages/context/agent-instructions/src/files.ts#L254) 在 state.ts），按版本/摘要决定是否补一条「新增/更新/移除」消息。

注入时机上，因为 `assemble()` 在 `agent/pre-step` 之前（[agent.ts:296](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L296) vs 299），**这些 pre-step 消息永远无法改变同一步的系统提示词**。这是刻意的：它让高频变化的本地事实待在尾部，不污染系统段。技能目录还有一层增量逻辑——用 digest 与「历史上已发布的 catalog」比较，未变化就只保留原文，变化则发 `renderCatalogUpdate`（[`packages/skill/tool-skill/src/index.ts:245-258`](../../../deepseek-harness/packages/skill/tool-skill/src/index.ts#L245-L258)，两种渲染分别在 268、299 行）。

### 3.7 compaction 之后为什么必须重建 system head

`sectionAdmissionsDefinition` 的 fold 只有两行关键逻辑（`apply` @ [packages/core/system-prompt/src/projection.ts:38](../../../deepseek-harness/packages/core/system-prompt/src/projection.ts#L38)）：

```
if (eventType === 'compaction/summary') → needsRebuild = true      // projection.ts:41-43
if (source.sections === undefined) → 清空 + needsRebuild = true    // projection.ts:49
source.reset ? needsRebuild = false : 保持                          // projection.ts:62
```

原因链条非常具体：compaction 把一段区间用摘要替换（摘要事件在 `commitCompactionBody` @ [packages/compaction/compaction-basic/src/region.ts:477](../../../deepseek-harness/packages/compaction/compaction-basic/src/region.ts#L477) 之后紧跟一条 `user/message` 的 surface replace），**被 shadow 的 system 增量消息已经不在 surface 上了**，而 folded 出来的 `sections` 仍记着它们的文本。此时若还按「只发变化」的增量走，模型看到的历史里既没有那些 notice、也没有对应的旧文本，增量就变成了「无主引用」。所以：

- 重建**丢弃所有 transition notice 与 retired 条目**，只写当前 active 的正文（`rebuildSystemPrompt` @ [packages/core/system-prompt/src/admission.ts:180-193](../../../deepseek-harness/packages/core/system-prompt/src/admission.ts#L180-L193)，循环里 `if (section.kind === 'retired') continue`）。
- 重建**包含未提交的变化**（因为比较对象是「此刻的 live 源」而非「历史端点」）。`.agents/notes/implemented/architecture/2026-11-09-deferred-system-compaction.md` 的 Decision 段明确了这一点，并解释了为什么延迟到下一次模型尝试：idle 时执行 compaction 不能合法写入 `system/message`（released readers 要求在 open step 内），而提前算出的增量会在 compaction 删掉它比较的对象后失效。
- 重建把**当前指令搬到对话最前面**，因此会放弃那一次请求的前缀复用（同一 Note 的 Consequences："forgoes reuse of its cached request prefix for that request"）。

**常见误解**：「压缩会改写 system prompt」不准确。压缩只写 `compaction/summary` 与一条摘要用户消息；system 的任何字节变化都发生在**下一次 `systemUpdates()` 调用**，而且是先清空 later additions、最后 replace node 0 的两步序列（[index.ts:848-861](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L848-L861)）。另一个误解是「重建后 history 里旧指令被删掉」——旧 `system/message` 事件仍在日志里（替换只改 surface 归属），只是不再投影为模型消息。

### 3.8 前缀缓存：什么稳定、什么破坏

仓库里**没有运行时断言**来保护前缀，只有三样东西：排序确定性、位置分配约定、以及一组 pin 住行为的测试。逐条列证据：

**稳定（同一 Session 内不变）**

- `harness:identity` 是字面量（[index.ts:519](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L519)）。
- section 排序对「order 相同」用 code-unit name 兜底（[index.ts:301-308](../../../deepseek-harness/packages/core/tools/src/index.ts#L301-L308)），与插件激活顺序无关——这是 archived note 里记录的一个真实 bug 修复（原先等 order 靠 sort 稳定性，导致不同组合产出不同 prompt）。
- 普通增量只**追加**新 system 节点，不搬动旧节点。`series start` 也不会把未变化的指令搬回 node 0：`.agents/notes/implemented/bug-fix/2026-10-22-series-start-unchanged-prompt-prefix.md` 的 Decision 就是这条，理由是「Moving unchanged system instructions back to node 0 at that request-series start invalidates the provider prefix from the beginning without changing those instructions」。
- 机器相关的路径/端口被移出 section、移入 runtime context（[index.ts:238](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L238) 注释；`.agents/notes/implemented/bug-fix/2026-10-11-process-specific-prompt-values-in-runtime-context.md`；`packages/context/harness-dev-context/README.md` 的 KV Cache 段写 "The system prompt is identical across checkouts, ports, and installations"）。
- 环境相关 section 被排到 10000 之后（`HARNESS_SOURCE` 10000 / `WEB_SURFACE` 10100 / persona suffix 10200），使可复用前缀最大化（`.agents/notes/archived/bug-fix/2026-09-06-environment-prompt-suffix.md:14` 段落，以及测试 `keeps reusable instructions identical across local environments` @ [packages/core/system-prompt/tests/system-prompt.spec.ts:178](../../../deepseek-harness/packages/core/system-prompt/tests/system-prompt.spec.ts#L178)）。

**破坏**

1. 任一已提交 section 的**文本或 order** 变化 → 新 system 节点。文本变化本身只是追加，但**若 route 不支持 in-history**，适配器会把后续 system 消息拼回开头：`inHistory = model?.systemPromptUpdate === 'in-history'`（[`packages/llm/llm-deepseek/src/serialize.ts:65`](../../../deepseek-harness/packages/llm/llm-deepseek/src/serialize.ts#L65)），否则走进 `historySystem = [historySystem, text]...`（[serialize.ts:111-115](../../../deepseek-harness/packages/llm/llm-deepseek/src/serialize.ts#L111-L115)），于是整个前缀作废。pi-ai 的 `<system-reminder>` 回退同理（`.agents/notes/implemented/architecture/2026-10-19-pi-ai-system-reminder-fallback.md`）。
2. compaction 后的 rebuild → 替换 node 0，一定作废。
3. tool schema 集合或顺序变化 → `canonicalHeader` 比较不等（[request-header.ts:45](../../../deepseek-harness/packages/core/session-store/src/request-header.ts#L45)），写 `request/header` reason change；不支持 in-history tool update 的路由要重发完整声明列表。
4. 同一 order 的 section 切换名字或新增第三方 section 插到中间 → 中间位置起全部变化。
5. 会话被**更早版本**写过（无 `source.sections`）→ 第一次模型尝试整篇重建（[projection.ts:49](../../../deepseek-harness/packages/core/system-prompt/src/projection.ts#L49)）。

显式约束只有这些注释与 Note，**没有任何代码强制**。`.agents/notes/archived/bug-fix/2026-09-06-environment-prompt-suffix.md` 自己就写明 "this is a first-party placement policy, not a universal stable-prefix guarantee"，且 "Provider cache sharing and hit-rate improvements are not measured or promised"。

## 4. 系统段落顺序表（来自 `SECTION_ORDERS`，[index.ts:191-228](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L191-L228)）

| order | 段落名 | 来源包 | 是否每步变化 | 是否受压缩影响 |
|---|---|---|---|---|
| -1000 | `harness:identity` | dsh-system-prompt（内置） | 否，字面量 | 是：重建时被重新写到 head |
| 0 | `deployment:persona-prefix` | dsh-system-prompt 默认空 / dsh-persona 覆盖 | 否（配置），但随 agent scope 不同 | 是；`complete: true` 时独占全文 |
| 500 | `plan:policy` | dsh-plan-mode | 是（读 plan 状态） | 是 |
| 600 | `team:policy` | dsh-tool-agent-team | 是（读 team 模式） | 是 |
| 800 | `tools:ptc-only` | dsh-tool-registry-ptc | 是（依赖 `toolStep`） | 是 |
| 900 | `context:file-reference` | dsh-file-reference-local | 否（每 agent 安装一次） | 是 |
| 1000 / 1010 | `tool:bash` / `tool:pwsh` | dsh-tool-bash / dsh-tool-pwsh | 否 | 是 |
| 1100 | `tool:read` | dsh-tool-fs（guidance） | 否 | 是 |
| 1200 | `tool:write` | dsh-tool-fs（guidance） | 否 | 是 |
| 1300 | `tool:edit` | dsh-tool-fs（guidance） | 否 | 是 |
| 1350 | `tool:apply_patch` | dsh-tool-fs（guidance） | 否 | 是 |
| 1400 / 1500 | `tool:glob` / `tool:grep` | dsh-tool-fs-search（guidance） | 否 | 是 |
| 1600 | `tool:jobs` | dsh-tool-jobs | 否 | 是 |
| 1700 / 1710 | `tool:pty` / `tool:pty-panel` | dsh-tool-terminal / dsh-terminal-panel | 否 | 是 |
| 2000 / 2100 | `tool:web_search` / `tool:web_fetch` | dsh-tool-web | 是（可见性为 function 时） | 是 |
| 2200 | `tool:lsp` | dsh-tool-lsp | 否 | 是 |
| 2300 | `tool:session-query` | dsh-tool-session-query | 否 | 是 |
| 2400 | `tool:goal` | dsh-tool-goal | 否（文本由配置定） | 是 |
| 2500 | `tool:schedule` | dsh-tool-schedule（guidance） | 否 | 是 |
| 2600 | `tool:workflow` | dsh-tool-workflow | 否 | 是 |
| 2700 | `tool:ralph` | dsh-tool-ralph | 否 | 是 |
| 2800 | `tool:subagent` | dsh-tool-subagent（guidance） | 是（可用工具名列表作参数） | 是 |
| 2900 | （`TOOL_REPORT` 已分配，无注册方） | 无 | — | — |
| 3000 | `computer-use:*` 多个 | dsh-cua / dsh-computer-use-cua-driver-native / dsh-browser-use-stagehand-native | 是（provider 生命周期） | 是 |
| 3100 | `mcp:${server}` 等 | dsh-mcp-client / dsh-mcp-resources / connectors | 是（`connection.instructions()`） | 是 |
| 5000 | `tools:sdk` | dsh-tool-registry-ptc | 是（`registry.renderSdk(toolStep)`） | 是 |
| 9000 | `ui:deliverable-file-references` | dsh-deliverable-file-references | 否 | 是 |
| 9900 | `tool:structured_output` | dsh-subagent（子 agent scope） | 否 | 是 |
| 10000 | `harness:source` | dsh-harness-dev-context | 否（旧格式会话回放历史段落） | 是 |
| 10100 | `app:web-surface` | dsh-harness-dev-context | 否 | 是 |
| 10200 | `deployment:persona-suffix` | dsh-system-prompt 默认空 / dsh-persona 覆盖 | 否 | 是（`complete` 时被忽略） |

运行时上下文顺序（`CONTEXT_ORDERS`，[index.ts:233-242](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L233-L242)，注意它们**不进**系统提示词）：

| order | 上下文名 | 来源包 | 是否每步变化 | 是否受压缩影响 |
|---|---|---|---|---|
| 100 | `working-directory:current`（required） | dsh-working-directory | 仅在目录变更后 | 是：compaction 删掉快照后重新追加 |
| 101 | `tool-environment:current`（required） | dsh-tool-environment | 仅在切宿主后 | 同上 |
| 110 | `sandbox:policy` | dsh-sandbox-policy | 是（策略变更） | 同上 |
| 115 | `approval:policy` | dsh-user-approval | 是（策略变更） | 同上 |
| 120 | `subagent:delegation` / `tool:subagent:depth` / `subagent:identity` | dsh-subagent、dsh-tool-subagent、dsh-tool-subagent-control | 否（结构稳定） | 同上 |
| 120 | `timeline:state`（字面量，撞号，见 conflicts） | dsh-timeline | 是 | 同上 |
| 200 / 210 | `harness:source` / `app:web-surface` | dsh-harness-dev-context | 否（进程内固定） | 同上 |
| 220 | 各 CLI 路径上下文（required） | dsh-cli-account | 否 | 同上 |

## 5. 锚点表

| # | 符号 | 位置 | 说明 |
|---|------|------|------|
| 1 | `SystemPrompt` | [`packages/core/system-prompt/src/index.ts:488`](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L488) | 提示词装配服务本体 |
| 2 | `SECTION_ORDERS` | [`packages/core/system-prompt/src/index.ts:191`](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L191) | 仓库内 section 位置分配表（顺序表来源） |
| 3 | `CONTEXT_ORDERS` | [`packages/core/system-prompt/src/index.ts:233`](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L233) | 运行时上下文位置分配表 |
| 4 | `section` | [`packages/core/system-prompt/src/index.ts:547`](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L547) | section 注册，返回精确 disposer |
| 5 | `context` | [`packages/core/system-prompt/src/index.ts:592`](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L592) | 动态上下文注册（同名覆盖） |
| 6 | `tools` | [`packages/core/system-prompt/src/index.ts:624`](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L624) | 工具 schema provider 注册（相加） |
| 7 | `variable` | [`packages/core/system-prompt/src/index.ts:640`](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L640) | `{{name}}` 变量 provider 注册 |
| 8 | `getSectionOrder` | [`packages/core/system-prompt/src/index.ts:573`](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L573) | 名字到 order 的查表入口 |
| 9 | `assemble` | [`packages/core/system-prompt/src/index.ts:693`](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L693) | 每步装配主流程（合并/排序/waterfall） |
| 10 | `comparePromptSections` | [`packages/core/system-prompt/src/index.ts:306`](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L306) | order 后按 code-unit name 兜底排序 |
| 11 | `orderTools` | [`packages/core/system-prompt/src/index.ts:284`](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L284) | 工具 schema 定序与 `toolOrder` 校验 |
| 12 | `refreshContext` | [`packages/core/system-prompt/src/index.ts:661`](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L661) | 每次尝试前刷新已注册运行时事实 |
| 13 | `systemUpdates` | [`packages/core/system-prompt/src/index.ts:835`](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L835) | 调用时刻才比较，产出 append 或 rebuild |
| 14 | `renderContextSections` | [`packages/core/system-prompt/src/index.ts:391`](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L391) | 上下文按名字渲染成快照段落 |
| 15 | `joinContextSections` | [`packages/core/system-prompt/src/index.ts:375`](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L375) | 加固定前言拼成模型可见快照 |
| 16 | `renderPrompt` | [`packages/core/system-prompt/src/index.ts:350`](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L350) | 全量渲染（诊断/测试用） |
| 17 | `assembleSystemAdmission` | [`packages/core/system-prompt/src/admission.ts:87`](../../../deepseek-harness/packages/core/system-prompt/src/admission.ts#L87) | 已提交状态与捕获 section 的比较决策 |
| 18 | `rebuildSystemPrompt` | [`packages/core/system-prompt/src/admission.ts:180`](../../../deepseek-harness/packages/core/system-prompt/src/admission.ts#L180) | compaction 后的整篇重建（丢弃 notice/retired） |
| 19 | `replaceSystemPrompt` | [`packages/core/system-prompt/src/admission.ts:153`](../../../deepseek-harness/packages/core/system-prompt/src/admission.ts#L153) | complete 翻转时的全量替换 + supersession 前言 |
| 20 | `assertDistinctSections` | [`packages/core/system-prompt/src/admission.ts:72`](../../../deepseek-harness/packages/core/system-prompt/src/admission.ts#L72) | 名字非空且唯一（admission 前最后一道校验） |
| 21 | `apply` | [`packages/core/system-prompt/src/projection.ts:38`](../../../deepseek-harness/packages/core/system-prompt/src/projection.ts#L38) | fold：compaction/summary 打 needsRebuild |
| 22 | `sectionAdmissionsDefinition` | [`packages/core/system-prompt/src/projection.ts:67`](../../../deepseek-harness/packages/core/system-prompt/src/projection.ts#L67) | `systemSections` 投影定义（stateVersion 4） |
| 23 | `preStep` | [`packages/core/agent-loop/src/agent.ts:286`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L286) | 每步：capture ToolStep 后调 assemble |
| 24 | `buildRequest` | [`packages/core/agent-loop/src/agent.ts:638`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L638) | 请求头记录 tools、派生历史 |
| 25 | `canonicalHeader` | [`packages/core/session-store/src/request-header.ts:23`](../../../deepseek-harness/packages/core/session-store/src/request-header.ts#L23) | 请求头规范化（tools 参与比较） |
| 26 | `headerEquals` | [`packages/core/session-store/src/request-header.ts:45`](../../../deepseek-harness/packages/core/session-store/src/request-header.ts#L45) | 工具 schema 逐条比较，决定是否记 change |
| 27 | `assertSystemHeadRewrite` | [`packages/core/session-store/src/surface.ts:169`](../../../deepseek-harness/packages/core/session-store/src/surface.ts#L169) | node 0 只能被精确覆盖它的 system/message 改写 |
| 28 | `systemNodes` | [`packages/core/session-store/src/surface.ts:405`](../../../deepseek-harness/packages/core/session-store/src/surface.ts#L405) | rebuild 时读现有 system 节点（含空节点） |
| 29 | `RuntimeContextProjection` | [`packages/core/agent-loop/src/runtime-context.ts:37`](../../../deepseek-harness/packages/core/agent-loop/src/runtime-context.ts#L37) | 保留快照追踪与去重 |
| 30 | `project` | [`packages/core/agent-loop/src/runtime-context.ts:76`](../../../deepseek-harness/packages/core/agent-loop/src/runtime-context.ts#L76) | 与上一份快照 deep-equal 后才产 user 消息 |
| 31 | `register` | [`packages/core/tools/src/index.ts:168`](../../../deepseek-harness/packages/core/tools/src/index.ts#L168) | 工具与其 guidance section 同一 effect 注册 |
| 32 | `guidanceText` | [`packages/core/tools/src/index.ts:208`](../../../deepseek-harness/packages/core/tools/src/index.ts#L208) | guidance 按当前 scope 可见工具渲染 |
| 33 | `ToolsService` | [`packages/core/tools/src/index.ts:113`](../../../deepseek-harness/packages/core/tools/src/index.ts#L113) | 唯一 toolProvider 的宿主 |
| 34 | `WorkingDirectoryService` | [`packages/session/working-directory/src/index.ts:102`](../../../deepseek-harness/packages/session/working-directory/src/index.ts#L102) | required 上下文的提供方 |
| 35 | `contextText` | [`packages/session/working-directory/src/index.ts:254`](../../../deepseek-harness/packages/session/working-directory/src/index.ts#L254) | `Current working directory: ...` 文本 |
| 36 | `apply` | [`packages/context/harness-dev-context/src/index.ts:135`](../../../deepseek-harness/packages/context/harness-dev-context/src/index.ts#L135) | 无值 section + 带值 context 的安置 |
| 37 | `apply` | [`packages/context/time-context/src/index.ts:117`](../../../deepseek-harness/packages/context/time-context/src/index.ts#L117) | 时间走 pre-step user 消息而非 system |
| 38 | `renderText` | [`packages/context/time-context/src/index.ts:82`](../../../deepseek-harness/packages/context/time-context/src/index.ts#L82) | 时间读数文本（turn/step/时区/elapsed） |
| 39 | `apply` | [`packages/context/agent-instructions/src/index.ts:90`](../../../deepseek-harness/packages/context/agent-instructions/src/index.ts#L90) | AGENTS.md 装载器（不碰 systemPrompt） |
| 40 | `findProjectRoot` | [`packages/context/agent-instructions/src/files.ts:240`](../../../deepseek-harness/packages/context/agent-instructions/src/files.ts#L240) | 项目根标记发现 |
| 41 | `ancestorChain` | [`packages/context/agent-instructions/src/files.ts:263`](../../../deepseek-harness/packages/context/agent-instructions/src/files.ts#L263) | 项目根到 cwd 的逐级目录链 |
| 42 | `DEFAULT_INSTRUCTION_FILE_CANDIDATES` | [`packages/context/agent-instructions/src/config.ts:12`](../../../deepseek-harness/packages/context/agent-instructions/src/config.ts#L12) | 默认候选 `AGENTS.md`/`CLAUDE.md` |
| 43 | `agentInstructionsMessage` | [`packages/context/agent-instructions/src/state.ts:99`](../../../deepseek-harness/packages/context/agent-instructions/src/state.ts#L99) | 产出 user 角色 instructions 消息 |
| 44 | `reconcileInstructionContext` | [`packages/context/agent-instructions/src/state.ts:254`](../../../deepseek-harness/packages/context/agent-instructions/src/state.ts#L254) | 触碰后的增量/移除裁剪 |
| 45 | `apply` | [`packages/skill/tool-skill/src/index.ts:85`](../../../deepseek-harness/packages/skill/tool-skill/src/index.ts#L85) | 技能工具与目录共享生命周期（见 46/47） |
| 46 | `renderCatalogMessage` | [`packages/skill/tool-skill/src/index.ts:268`](../../../deepseek-harness/packages/skill/tool-skill/src/index.ts#L268) | 首次技能目录（user 消息） |
| 47 | `renderCatalogUpdate` | [`packages/skill/tool-skill/src/index.ts:299`](../../../deepseek-harness/packages/skill/tool-skill/src/index.ts#L299) | 变更后的目录增量 |
| 48 | `FILE_REFERENCE_PROMPT` | [`packages/context/file-reference/src/index.ts:17`](../../../deepseek-harness/packages/context/file-reference/src/index.ts#L17) | `@path` 提及语法的说明文本 |
| 49 | `commitCompactionBody` | [`packages/compaction/compaction-basic/src/region.ts:477`](../../../deepseek-harness/packages/compaction/compaction-basic/src/region.ts#L477) | 写 compaction/summary + 摘要替换 |
| 50 | `validateSurfaceRegion` | [`packages/compaction/compaction-basic/src/region.ts:338`](../../../deepseek-harness/packages/compaction/compaction-basic/src/region.ts#L338) | 拒绝包含 system head 的压缩区间 |
| 51 | `buildSummarizationInput` | [`packages/compaction/compaction-basic/src/region.ts:550`](../../../deepseek-harness/packages/compaction/compaction-basic/src/region.ts#L550) | 摘要输入复用 head + tools 前缀 |
| 52 | `SystemPromptUpdate` | [`packages/llm/llm/src/types.ts:440`](../../../deepseek-harness/packages/llm/llm/src/types.ts#L440) | `'in-history'` 路由能力声明 |
| 53 | `SystemPromptMessageSource` | [`packages/llm/llm/src/message.ts:54`](../../../deepseek-harness/packages/llm/llm/src/message.ts#L54) | `source.sections/reset/complete` 的持久化契约 |
| 54 | `SystemPromptSectionState` | [`packages/llm/llm/src/message.ts:34`](../../../deepseek-harness/packages/llm/llm/src/message.ts#L34) | 单条 section 的 active/retired 记录 |
| 55 | `deriveMessages` | [`packages/core/session-store/src/index.ts:558`](../../../deepseek-harness/packages/core/session-store/src/index.ts#L558) | surface 节点投影成模型历史 |
| 56 | `installPrompt` | [`packages/context/file-reference-local/src/index.ts:58`](../../../deepseek-harness/packages/context/file-reference-local/src/index.ts#L58) | 按 agent 安装 `context:file-reference` |

## 6. 边界说明

- **本节只覆盖「系统提示词如何被装配与落盘」**，不展开各 section 的业务语义（plan 模式、team 板、CUA、MCP 连接等由 FLOW-08 的 seam 负责）。
- **不覆盖模型历史投影**：`deriveMessages` 与 surface fold 的细节归 FLOW-04；本节只用到「system/message 是 surface 节点、node 0 受保护」这两个事实。
- **不覆盖 compaction 的区间选择与摘要生成**：只覆盖「摘要事件如何让 system 侧进入 needsRebuild」。
- **不覆盖适配器序列化**：只指出 in-history 能力影响前缀（`SystemPromptUpdate`），不展开各 provider 的 wire 细节。
- 本树**不可执行**：无 `node_modules`、无构建产物，所有结论来自静态阅读与 `grep`/`git log`，运行时行为（尤其 provider 缓存命中）不可验证。
- 顺序表里「是否每步变化」的判定依据是 provider 是否读取 `AssembleContext`（`toolStep`/`agent`/`signal`）或 `session` 状态；「否」表示该 section 的 `text` 是常量或仅在注册期决定。

## 7. 与其他流程的衔接

| anchor_id | 方向 | 对端 | 交接内容 |
|---|---|---|---|
| `H-TOOL-TO-PROMPT` | in | FLOW-06 | 工具 schema 与 guidance section 如何进入同一次装配 |
| `H-LOG-TO-PROMPT` | in | FLOW-04 | 模型历史由日志投影，compaction 摘要触发 system 重建 |

具体接缝：FLOW-06 的 `ToolStep.capture()` 在 `assemble()` 之前定格声明集（[agent.ts:295](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L295)），`ToolsService` 的 provider 把它投影成 `ToolSchema[]`（[tools/src/index.ts:145](../../../deepseek-harness/packages/core/tools/src/index.ts#L145)）；FLOW-04 的 surface fold 决定 `systemNodes` 的当前集合（[surface.ts:405](../../../deepseek-harness/packages/core/session-store/src/surface.ts#L405)），`sectionAdmissionsDefinition` 从同一条日志 fold 出 `needsRebuild`（[projection.ts:67](../../../deepseek-harness/packages/core/system-prompt/src/projection.ts#L67)），二者在 `systemUpdates()` 里会合。

## 8. open_questions

见 front-matter `open_questions`（4 条）：context 并列顺序无 tiebreak 且 timeline 撞号；`TOOL_REPORT` 无消费者；纯 order 变化不发 notice 的模型侧语义；scope 内 `suppressRuntimeContext` 对兄弟 scope `refreshContext` 的影响未验证。
