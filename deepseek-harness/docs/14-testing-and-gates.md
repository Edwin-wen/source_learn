---
doc_id: FLOW-14
title: 测试体系与质量门
owner: flow-quality
status: done
confidence: high
source_root: /home/edwin/SourceCode/deepseek-harness
source_rev: da0d984253
scope_in: ["测试分层与 vitest 配置", "覆盖率门槛", "test-support testkit 与 REAL-composition", "snapshots 回放", "run-gates gate 模型", "97 个 verify-* 分类", "doc-sync/test:docs/hygiene/duplication", "并发与 flake 约束", "CI 与本地分工"]
scope_out: ["被测功能的业务语义(归各流程)", "CI 平台配置内部"]
entry_anchor: "`Gate` @ scripts/run-gates.ts:50"
exit_anchor: "`defineConfig` @ vitest.config.ts:262"
handoff:
  - peer: FLOW-02
    direction: in
    anchor_id: "H-PLUGIN-TO-EFFECT"
    from: "注册类改动必须证明可回收"
    to: "`Fiber` @ vendor/cordis/src/fiber.ts:214"
unverifiable:
  - "运行时行为（本树无依赖，不可执行）：所有 vitest 配置、gate 图、覆盖率门槛均只做静态推断，未实跑"
  - "CI 平台侧实际耗时、runner 规格与分片权重，需读 workflow 与实际运行记录，本轮仅按 yml 与脚本静态核对"
  - "docs/cordis-api/ 与 docs/cordis-catalog/ 的生成字节是否新鲜：需执行 gen-cordis-catalog --check，本轮禁止构建/执行"
conflicts:
  - "`.agents/notes/archived/process/2026-07-21-doc-sync-through-gate-scheduler.md:16` 称 `docSyncLeafGates` 包含 `verify-cordis-api`；代码中不存在该 leaf，提交 c269febc9a 删除了 `pnpmScript('cordis-api', ...)`。以代码为准。"
  - "`.agents/notes/archived/process/2026-08-18-in-job-partitioned-coverage.md:16` 称 Linux coverage CI 固定 `DSH_COVERAGE_PARTITIONS=4`；`.github/workflows/ci.yml:182` 只在 `DSH_CI_FAILOVER_LINUX == 'selfhosted'` 且非 dependabot 时给 4，其余为 `''`，即托管 runner 上不分片。以 workflow 为准。"
  - "`packages/extensions/cordis-host-runner/src/api-catalog.ts:4` 的生成横幅仍写「freshness-gated by `pnpm run verify-cordis-api` in doc-sync」；`doc-sync` 的 leaf 列表里没有它，实际由 `verify-cordis-catalog` 覆盖同一 `main()`。文案过时，门禁事实以 `scripts/gen-cordis-catalog.ts:1698` 的 `main` 为准。"
open_questions:
  - "`pnpm run test:gui`、`test:web:perf`、`test:web:stress` 在 `.github/workflows/` 中无任何引用，本树无法确认它们是有意留给本地/诊断，还是 CI 覆盖缺口；需 owner 确认。"
  - "`scripts/verify-ssh-helper-artifact.ts`、`scripts/verify-ssh-helper-ssh.ts`、`scripts/verify-version-sync.ts` 三个 `verify-*` 实现没有对应 `package.json` 脚本（前两者由 ssh-helper workflow 直接 `tsx`，后者由 `scripts/pre-merge-check.ts:33` 的 `preMergeSteps` 直接 `node`），是否是刻意的「发布期/合并前专用」分类，需 owner 确认。"
  - "`verify-v3-event-vocabulary` 需要显式 `--source-ref`，本树无法确认这个 ref 由谁、在什么时机提供，因而无法判定 V3 词表对齐是否真有人跑。"
  - "`coverage.exclude` 中大量 `TODO(gui)`/`TODO(inspector)`/`TODO(webworker)` 条目是已知债务而非「无需覆盖」，但没有任何门禁统计债务规模或阻止其增长；是否需要一条「豁免条目只减不增」的守卫，无法从现有脚本得出结论。"
---

# 测试体系与质量门

## 1. 一句话总览

DSH 的质量体系是「一个 gate 调度器 + 多条互不重叠的 vitest lane + 一层生成物/契约校验脚本」：`scripts/run-gates.ts` 用同一套 `Gate` 图模型跑本地聚合和全部 CI lane，`vitest.config.ts` 用 per-file 100% 覆盖率和两个强制 fork 的 project 守住 `packages/*/*/src`，`snapshots/` 用 keyless 回放把「真实 profile + 真实进程 + 录制的模型流」变成可复现的期望输出，而 76 个 `verify-*` 包脚本守的是「生成物新鲜度、包契约、架构边界、i18n、文档标准」这些单测测不出来的东西。

## 2. 时序图

图里是一次 PR 从本地证据到 CI 门槛的主路径，节点名都是真实符号。

```mermaid
sequenceDiagram
    autonumber
    participant Dev as 贡献者终端
    participant Hook as lefthook
    participant Gates as run-gates.ts (main)
    participant GF as gatesForMode
    participant Sched as runGates
    participant Child as runGate (spawn)
    participant VC as vitest.config.ts
    participant Cov as coverage-partitions.ts
    participant Snap as vitest.snapshot.config.ts

    Dev->>Hook: git commit
    Hook->>Hook: verify-translation-pairing --cached
    Dev->>Gates: pnpm run doc-sync / test / test:coverage
    Gates->>GF: parseMode(args[0])
    GF-->>Gates: Gate[]（docSyncLeafGates / coverageGates / …）
    Gates->>Sched: runAggregate(name, gates, defaultConcurrency)
    Sched->>Sched: validateGateGraph(gates)
    loop 每个可运行 gate（受 maxActive / predecessorsReady 约束）
        Sched->>Child: execute(gate, failFastSignal)
        Child-->>Sched: GateResult{passed|failed|skipped}
        Sched->>Sched: observe → printResult
    end
    Sched-->>Gates: results
    Gates->>Gates: printSummary + 退出码（allowFailure 不阻断）

    Note over Child,VC: 覆盖率 lane 内部
    Child->>VC: vitest run --coverage（DSH_COVERAGE_EXEMPT_HEAVY=1）
    VC->>VC: thresholds{perFile, statements/branches/functions/lines: 100}
    alt DSH_COVERAGE_PARTITIONS 已设置
        VC->>Cov: test:coverage:partitioned
        Cov->>Cov: selectCoverageShardFiles / 分片命令
        Cov->>Cov: mergeCoverageShards 后统一判阈值
    end

    Note over Child,Snap: 快照 lane 内部
    Child->>Snap: test:snapshot（DSH_EXAMPLE_MODE=lib）
    Snap->>Snap: DSH_SNAPSHOT=replay 时不读 .env
    Snap->>Snap: llm-replay 按录制流回放 + normalizeSessionSnapshot 比对
```

## 3. 分阶段正文

### 3.1 分层：一个包脚本 = 一个可复现的证据等级

每层都有自己的配置文件和 include 规则，互不重叠：

| 层 | 命令 | 配置入口 | include / 范围 |
|---|---|---|---|
| 单元 | `pnpm run test` | `vitest.config.ts` | `packages/*/*/tests/**/*.spec.{ts,tsx}`、`vendor/*/tests`、`apps/*/tests`、`scripts/**/*.spec.ts`、`website/tests` |
| 覆盖率门槛 | `pnpm run test:coverage` | 同上 + `coverage` 块 | `packages/*/*/src/**/*.{ts,tsx}` |
| 真实 API e2e | `pnpm run test:e2e` | `vitest.e2e.config.ts` | `**/*.e2e.ts`（apps/cli、apps/desktop、packages） |
| owner 本地期望输出 | `pnpm run test:expected` | `vitest.expected.config.ts` | `**/*.expected.e2e.ts` |
| 会话快照回放 | `pnpm run test:snapshot` | `vitest.snapshot.config.ts` | `snapshots/**/*.snapshot.ts` + 语料守卫 |
| Web 浏览器 | `pnpm run test:web` | `vitest.web.config.ts` | `apps/web/tests/**/*.e2e.ts` / `*.snapshot.ts` |
| 性能门槛 | `pnpm run test:bench` | `vitest.bench.config.ts` | `benchmarks/**/*.bench.ts` |

「为什么这么多配置文件」的答案在 `docs/testing.md:10` 与 `docs/testing.md:21`：不同层的成本结构完全不同（token 花费、浏览器下载、进程创建），混在一个 include 里就只能用最贵的那个超时和并发预算。所以 e2e 单独设 `testTimeout: 120_000`、`retry: 2`（[`vitest.e2e.config.ts:55`](../../../deepseek-harness/vitest.e2e.config.ts#L55)），快照默认 keyless 且 `fileParallelism` 只在 replay 下打开（[`vitest.snapshot.config.ts:76`](../../../deepseek-harness/vitest.snapshot.config.ts#L76)），Web lane 干脆 `fileParallelism: false`（[`vitest.web.config.ts:38`](../../../deepseek-harness/vitest.web.config.ts#L38)）。

所有配置共用两件事，这是刻意的：

- **解析面统一指向源码**：每个 config 都 `tsconfigPaths({ projects: ['./tsconfig.base.json'] })`（[`vitest.config.ts:23`](../../../deepseek-harness/vitest.config.ts#L23)、[`vitest.e2e.config.ts:39`](../../../deepseek-harness/vitest.e2e.config.ts#L39)、[`vitest.snapshot.config.ts:53`](../../../deepseek-harness/vitest.snapshot.config.ts#L53)）。`tsconfig.base.json` 没有 `include`，所以它的 `paths` 是 match-all，裸包名一律落到 `src` 而不是 `lib`，避免加载到第二份模块单例。规则见 `docs/testing.md:45`。
- **共享转换钩子**：`standardDecoratorPlugin`（[`vitest.shared.ts:15`](../../../deepseek-harness/vitest.shared.ts#L15)）先跑标准装饰器转译，`vitestExecArgv`（[`vitest.shared.ts:9`](../../../deepseek-harness/vitest.shared.ts#L9)）在 Node 支持时加 `--no-webstorage`，防止进程级 Web Storage 遮蔽 jsdom 存储。

**常见误解**：`pnpm run test` 不是「CI 门槛的轻量版」。它连覆盖率都不采（`test` 只是 `vitest run`，[`package.json:63`](../../../deepseek-harness/package.json#L63)），所以 CI 从不用它做门槛判断，只用 `test:coverage`。

### 3.2 覆盖率门槛：per-file 100%，且不可分片逃逸

门槛本体只有一处：

```ts
thresholds: coveragePartitionMode ? undefined : { perFile: true, statements: 100, branches: 100, functions: 100, lines: 100 }
```
（[`vitest.config.ts:491`](../../../deepseek-harness/vitest.config.ts#L491)，注释「100% or it doesn't merge」在 [`vitest.config.ts:487`](../../../deepseek-harness/vitest.config.ts#L487)）

四个配套机制让这条规则可执行：

1. **两个 project，全部 fork**：`projects`（[`vitest.config.ts:275`](../../../deepseek-harness/vitest.config.ts#L275)）拆成 `thread-safe` 与 `process-bound`；后者是 `processBoundTests`（[`vitest.config.ts:204`](../../../deepseek-harness/vitest.config.ts#L204)）里 9 个操作进程全局状态/进程 API 的套件，独占 `--experimental-vm-modules`。注释写明 Node 24 在 worker 线程里 CJS lexer 会 abort，所以统一 `pool: 'forks'`。
2. **排除面写死在配置里**：`coverage.exclude`（[`vitest.config.ts:326`](../../../deepseek-harness/vitest.config.ts#L326)）逐条列出自执行 bin/worker、GUI 待补债务、Typert、Windows-only 源码等，每条都带理由与 `TODO(gui)` 追踪。
3. **重套件脱钩但不删测**：`coverageExemptHeavySuites`（[`scripts/coverage-exempt.ts:29`](../../../deepseek-harness/scripts/coverage-exempt.ts#L29)）是唯一名册，`DSH_COVERAGE_EXEMPT_HEAVY=1`（[`scripts/coverage-exempt.ts:26`](../../../deepseek-harness/scripts/coverage-exempt.ts#L26)）让被计入的 gate 把它们排除，同时 `coverageExemptHeavyGate`（[`scripts/run-gates.ts:877`](../../../deepseek-harness/scripts/run-gates.ts#L877)）用同一份 filter 不加桩地再跑一遍。设计理由见 `.agents/notes/archived/process/2026-07-31-coverage-exempt-heavy-suites.md:10`：v8 插桩对这些编译器/子进程套件是纯税，且它们对阈值贡献为零。
4. **分片只在合并处判阈值**：`test:coverage:partitioned`（[`package.json:66`](../../../deepseek-harness/package.json#L66)）→ `run-coverage-partitions.ts`；分片模式下 `thresholds: undefined`、`reporter: []`，`mergeCoverageShards`（[`scripts/coverage-partitions.ts:847`](../../../deepseek-harness/scripts/coverage-partitions.ts#L847)）合并 blob 后才有一条 `vitest --merge-reports` 应用阈值（[`scripts/coverage-partitions.ts:952`](../../../deepseek-harness/scripts/coverage-partitions.ts#L952)）。理由见 `.agents/notes/archived/process/2026-08-18-in-job-partitioned-coverage.md:22`：分片永远不会拿「故意不完整的清单」判绝对阈值。

**分片是按字节权重而非文件数**：`selectCoverageShardFiles`（[`scripts/coverage-partitions.ts:74`](../../../deepseek-harness/scripts/coverage-partitions.ts#L74)）按文件字节从大到小装进当前负载最小的分片，纯读 checkout，因此每个分片算出的分配一致，无需中心协调。CI 侧 `.github/workflows/ci.yml:278` 跑 `check:ci:coverage-shard`，`.github/workflows/ci.yml:362` 跑 `test:coverage:merge-shards` 合并。

**常见误解**：以为「补一个测试把行数打满」就行。`docs/testing.md:10` 明确写了未覆盖的行往往是该死掉的代码，「加测试盖住它」是错误修复方向；反过来，行覆盖是必要不充分条件。

### 3.3 test-support：为什么「手搓 ctx.plugin」不算证据

`packages/test-support/` 是 support-tier 基础设施，8 个包各管一段（`packages/test-support/README.md`）：

- `loader-smoke`：`runLoaderSmoke`（[`packages/test-support/loader-smoke/src/index.ts:213`](../../../deepseek-harness/packages/test-support/loader-smoke/src/index.ts#L213)）在隔离临时 cwd 里跑真实 bin + `cordis.yml`，自带 `DSH_HOME`、deadline、终止与清理；`resolveExampleLaunch`（[`packages/test-support/loader-smoke/src/index.ts:110`](../../../deepseek-harness/packages/test-support/loader-smoke/src/index.ts#L110)）按 `DSH_EXAMPLE_MODE` 选 `src`（tsx + paths 映射）或 `lib`（plain Node + 真实 `exports`）。
- `agent-loop-testkit`：`mountAgentLoopTestHarness`（[`packages/test-support/agent-loop-testkit/src/index.ts:106`](../../../deepseek-harness/packages/test-support/agent-loop-testkit/src/index.ts#L106)）给出真实 AgentLoop 的前置服务拓扑，测试自己拥有 adapter、插件与 dispose。
- `session-snapshot`：见 3.4。
- `llm-replay` / `llm-mock-server` / `remote-mock` / `tool-testkit` / `client-runtime`：分别覆盖回放、故障注入、Remote mock、工具夹具、jsdom slot 台。

REAL-composition 要求写死在两处策略里：`docs/testing.md:39` 与 `packages/AGENTS.md:7`——产品可见插件必须有非单测的 REAL-composition 证据：boot 一份 test-only `cordis.yml`，走 Loader 与 app/process，只 mock 外部服务或不确定输入，断言模型可见请求/日志、持久态或用户可见输出；手写的 `ctx.plugin(...)` 套件不够。理由是 `docs/testing.md:29` 的「prefer the real implementation over a mock」：手搓替身只证明字节搬过去了，不证明发运的工具这样行为。

`docs/testing.md:41` 补上「真入口 = 发布产物」：包 `bin` 要在 plain `node` 下跑 built `lib/bin.js`，这正是 `builtBinSmokeGate`（[`scripts/run-gates.ts:1081`](../../../deepseek-harness/scripts/run-gates.ts#L1081)）在 CI 里跑的那 18 个 built/e2e 文件清单存在的原因。

**常见误解**：认为 `loader-smoke` 和 `agent-loop-testkit` 可互换。前者是**子进程**边界（断言看 stdout、world 状态），后者是**同进程**拓扑（断言看事件、持久态）；用错会把进程级失败伪装成单测通过。

### 3.4 snapshots：keyless 回放凭什么可信

回放三态由 `DSH_SNAPSHOT` 决定：`replay`（默认）、`record`、`refresh`。关键事实是**只有 record 会读 `.env`**：

```ts
if (process.env.DSH_SNAPSHOT === 'record') { ... process.loadEnvFile(...) }
```
（[`vitest.snapshot.config.ts:39`](../../../deepseek-harness/vitest.snapshot.config.ts#L39)，注释「Replay/refresh never load `.env`」在 [`vitest.snapshot.config.ts:34`](../../../deepseek-harness/vitest.snapshot.config.ts#L34)）

**为什么必须 keyless**：`REPLAY_CREDENTIAL_ENV`（[`packages/test-support/session-snapshot/src/harness.ts:55`](../../../deepseek-harness/packages/test-support/session-snapshot/src/harness.ts#L55)）在 replay 时注入一个假 key（`DEEPSEEK_API_KEY: 'snapshot-replay-key'`），配合 `llm-replay` 用录制流顶替真实适配器。这样 PR 上的 CI 不需要 secret 也能跑真实 profile、真实子进程、真实持久化；`docs/testing.md:25` 把「自跳过不是成本信号」限定在 with-key 层，快照层根本不进那条路径。

**fixture 保留了什么、省掉了什么**：

- 保留：完整 Session header 与每条 event 的 payload、父/子角色关系（用 typed token 表达）、事件顺序与 source-event 引用顺序。
- 省掉：顶层 `seq` / `time` 信封——`omitFixtureEnvelope`（[`packages/test-support/session-snapshot/src/normalize.ts:31`](../../../deepseek-harness/packages/test-support/session-snapshot/src/normalize.ts#L31)）直接 `delete record.seq/time/seq0/time0`，replay 时在内存里合成；系统提示词与 tool schema 被 `scrubSystemPrompts`（[`packages/test-support/session-snapshot/src/normalize.ts:549`](../../../deepseek-harness/packages/test-support/session-snapshot/src/normalize.ts#L549)）等换成 `{{system}}` / `{{tools}}` token，正文只留每个 header class 一份 sidecar。
- 独立 oracle：会改工作区的场景提交完整 `workspace.expected/`，record/refresh 从不重写它（`snapshots/AGENTS.md:15`）。本树共 58 个 `workspace.expected/`。

语料规模实测：382 个 `snapshot.yml` 场景目录，分布 `snapshots/session` 241、`snapshots/web` 85、`snapshots/sdk` 47、`snapshots/acp` 9；入口是 9 个适配器（[`scripts/session-snapshot-corpus.corpus.ts:25`](../../../deepseek-harness/scripts/session-snapshot-corpus.corpus.ts#L25)），由 `assertSnapshotCorpusPolicy`（[`scripts/session-snapshot-corpus-policy.ts:41`](../../../deepseek-harness/scripts/session-snapshot-corpus-policy.ts#L41)）守住「当前版本必须是多数、历史版本不超过十个」这类不变量。

**常见误解**：以为 `test:snapshot` 会顺手刷新期望输出。它只读不写（`snapshots/AGENTS.md:17`）；改期望必须显式 `test:snapshot:record`（[`package.json:78`](../../../deepseek-harness/package.json#L78)）或 `test:snapshot:refresh`（[`package.json:79`](../../../deepseek-harness/package.json#L79)），且每一个 diff 都要人工评审。

### 3.5 run-gates：一个 gate 模型覆盖本地与 CI

`Gate` 是唯一的调度单元（[`scripts/run-gates.ts:50`](../../../deepseek-harness/scripts/run-gates.ts#L50)），字段各自承担一种语义：

| # | 符号 | 位置 | 说明 |
|---|------|------|------|
| 1 | `needs` | [`scripts/run-gates.ts:57`](../../../deepseek-harness/scripts/run-gates.ts#L57) | 前置必须全部 passed，否则本 gate 直接 skipped |
| 2 | `after` | [`scripts/run-gates.ts:58`](../../../deepseek-harness/scripts/run-gates.ts#L58) | 前置只要 settle（passed/failed/skipped）就放行，用来让诊断型 gate 在失败后仍跑 |
| 3 | `allowFailure` | [`scripts/run-gates.ts:63`](../../../deepseek-harness/scripts/run-gates.ts#L63) | 失败可见但不阻断聚合退出码 |
| 4 | `retries` | [`scripts/run-gates.ts:65`](../../../deepseek-harness/scripts/run-gates.ts#L65) | 只给「失败可能来自一次远程抓取」的 gate |
| 5 | `retryDelayMs` | [`scripts/run-gates.ts:67`](../../../deepseek-harness/scripts/run-gates.ts#L67) | 重试间隔，默认 0 |
| 6 | `streamOutput` | [`scripts/run-gates.ts:69`](../../../deepseek-harness/scripts/run-gates.ts#L69) | 边跑边写日志，而不是攒完再打 |
| 7 | `quick` | [`scripts/run-gates.ts:61`](../../../deepseek-harness/scripts/run-gates.ts#L61) | 标记进 doc-quick 聚合的无构建子集，即 test:docs 的成员 |

调度语义：`runGates`（[`scripts/run-gates.ts:1202`](../../../deepseek-harness/scripts/run-gates.ts#L1202)）先 `validateGateGraph`（[`scripts/run-gates.ts:1119`](../../../deepseek-harness/scripts/run-gates.ts#L1119)）拒绝空图、重复 id、未知依赖、环；随后循环用 `predecessorsReady`（[`scripts/run-gates.ts:1340`](../../../deepseek-harness/scripts/run-gates.ts#L1340)）找可跑 gate，`needs` 要求全 passed、`after` 只要求 settled。退出码只看「非 allowFailure 的 failed 或 skipped」（[`scripts/run-gates.ts:151`](../../../deepseek-harness/scripts/run-gates.ts#L151)），所以**一个 `needs` 依赖失败会把下游标记 skipped，同样算失败**，不会静默滑过。

进程边界也是自建的：`runGate`（[`scripts/run-gates.ts:1362`](../../../deepseek-harness/scripts/run-gates.ts#L1362)）`spawn` 时不带 shell（[`scripts/run-gates.ts:1372`](../../../deepseek-harness/scripts/run-gates.ts#L1372)），fail-fast 时 detach 并用 `-pid` 杀整组，Windows 走 `taskkillArgs`（[`scripts/run-gates.ts:1845`](../../../deepseek-harness/scripts/run-gates.ts#L1845)）；`close` 之后还要 `confirmGroupGone` 等到组和后代确实消失才 settle。

聚合名（`Mode`，[`scripts/run-gates.ts:20`](../../../deepseek-harness/scripts/run-gates.ts#L20)）由 `gatesForMode`（[`scripts/run-gates.ts:329`](../../../deepseek-harness/scripts/run-gates.ts#L329)）展开。规模实测：`doc-sync` 43 个 leaf，其中 21 个标 `quick`，因此 `test:docs` 是它的无构建子集（`docQuickLeafGates`，[`scripts/run-gates.ts:1077`](../../../deepseek-harness/scripts/run-gates.ts#L1077)）；`hygiene` 由 `hygieneLeafGates`（[`scripts/run-gates.ts:971`](../../../deepseek-harness/scripts/run-gates.ts#L971)）12 个 + `sharedHygieneGates` 15 个 + 2 个架构 leaf 组成。

**常见误解**：以为 `DSH_GATE_FAIL_FAST=1` 是默认。它不是；默认只跳过失败 gate 的下游，把其余独立错误一次性报全。`doc-sync`/`hygiene`/`test:docs`/`check:all` 还额外被 `PROGRAM_MODE_CAP`（[`scripts/run-gates.ts:107`](../../../deepseek-harness/scripts/run-gates.ts#L107)）限制为最多 8 个并发，因为好几个 doc gate 各自构建完整 `ts.Program`。

### 3.6 76 个 verify-*：它们守的不是同一个东西

先纠正一个常见计数口径。「97」是 `scripts/verify-*.ts` 的**文件数**（含 40 个 `*.spec.ts`，所以实现是 57 个）；对外可用的是 `package.json` 里 **76 个** `verify-*` 包脚本，其中 54 个直接对应 `scripts/verify-*.ts`、22 个是「生成器 + `--check`」形态（如 `verify-tool-catalog` → `gen-tool-catalog.ts --check`，[`package.json:196`](../../../deepseek-harness/package.json#L196)）。76 个里有 **70 个**出现在 `run-gates.ts`，6 个不在聚合里。

按主题分组（每组只说明这一组守什么，不逐条复述实现）：

| 主题 | 个数 | 聚合内 | 代表脚本 | 守什么 | 未进聚合的成员 |
|---|---|---|---|---|---|
| 文档内容与结构 | 15 | 14 | `verify-md-wrap`（[`package.json:116`](../../../deepseek-harness/package.json#L116)）、`verify-doc-refs`、`verify-md-links`、`verify-type-equiv`、`verify-mermaid` | 段落必须一行一段、相对链接与锚点可解析、代码块与源码符号等价、Mermaid 能解析、README 三段（Summary/Model Experience/Limitations）合规 | `verify-doc-site-fragments` |
| Agent Note 与技能 | 5 | 5 | `verify-agent-note-format`（[`package.json:138`](../../../deepseek-harness/package.json#L138)）、`verify-archived-agent-notes`、`verify-upgrade-guides` | Note 的 lifecycle/分类/文件名/归档封存不可改、升级指南目录与字数上限 | — |
| i18n 与本地化 | 5 | 5 | `verify-client-ui-i18n`（[`package.json:168`](../../../deepseek-harness/package.json#L168)）、`verify-translation-pairing`、`verify-locale-metadata` | Client 源码里不得有硬编码产品文案；中英成对且逐节哈希对得上；插件 locale 元数据齐全 | — |
| 生成物新鲜度 | 18 | 16 | `verify-tool-catalog`（[`package.json:196`](../../../deepseek-harness/package.json#L196)）、`verify-cordis-catalog`、`verify-session-format-catalog`、`verify-doc-graphs` | 提交的目录/图/清单必须等于「从源码重新生成」的字节 | `verify-cordis-api`、`verify-third-party-notices` |
| 类型与静态卫生 | 20 | 19 | `verify-export-jsdoc`（[`package.json:192`](../../../deepseek-harness/package.json#L192)）、`verify-no-unknown-casts`、`verify-empty-catch`、`verify-client-packages` | 每个导出必须有 JSDoc 契约、不得新增 `unknown` 断言/嵌套三元/空 catch、Client 包面与 NodeNext 可消费性 | `verify-compiler-parity` |
| 架构与包契约 | 8 | 8 | `verify-cordis-config`（[`package.json:176`](../../../deepseek-harness/package.json#L176)）、`verify-runtime-closure`、`verify-product-use`、`verify-application-entrypoints` | Loader 条目元数据与插件解析、部署闭包、包必须有产品用途、`dsh` 是唯一 Node 启动入口 | — |
| 持久化格式 | 4 | 3 | `verify-persistence-changes`（[`package.json:209`](../../../deepseek-harness/package.json#L209)）、`verify-persistence-releases`、`verify-session-format-catalog` | 每个持久化类型变更都要有已确认记录与兼容性说明，历史世代不可改写 | `verify-v3-event-vocabulary` |
| 发布与安装布局 | 1 | 0 | `verify-npm-install-layout`（[`package.json:163`](../../../deepseek-harness/package.json#L163)） | 两个不兼容 DSH 版本的物理安装位置 | `verify-npm-install-layout` |

合计 76（15+5+5+18+20+8+4+1），聚合内 70，聚合外 6。六个「不在主聚合里」都有明确理由，不是遗漏：

- `verify-npm-install-layout` 需要真实 npm 安装树，只在 `.github/workflows/release.yml:92` 的发布演练里跑。
- `verify-doc-site-fragments` 挂在 `docs:build` 的 `&&` 链尾（[`package.json:149`](../../../deepseek-harness/package.json#L149)），由 gate 的 `docs-site-build` leaf 间接执行，不单独成为 leaf。
- `verify-cordis-api` 是 `gen-cordis-catalog.ts` 的兼容入口（[`scripts/gen-cordis-api.ts:7`](../../../deepseek-harness/scripts/gen-cordis-api.ts#L7) 直接转发 `main`），同一份检查已由 `verify-cordis-catalog` 覆盖；提交 c269febc9a 删除了这个 leaf。
- `verify-third-party-notices` 由 `scripts/gen-third-party-notices.spec.ts` 在单元层断言字节一致，因此不进 doc 聚合。
- `verify-v3-event-vocabulary` 需要显式 `--source-ref`（[`scripts/verify-v3-event-vocabulary.ts:100`](../../../deepseek-harness/scripts/verify-v3-event-vocabulary.ts#L100)），无法作为无参聚合 leaf；其判定逻辑由 `verify-v3-event-vocabulary.spec.ts` 在单元层覆盖。
- `verify-compiler-parity` 会删除构建输出，只能单独跑（`docs/development.md:81`）。

另有两个 `verify-*` 实现连包脚本都没有：`scripts/verify-ssh-helper-artifact.ts` 与 `scripts/verify-ssh-helper-ssh.ts`，只在 `.github/workflows/build-exe-for-ssh-helper.yml:108`、`:123` 以 `pnpm exec tsx` 直接调用；`scripts/verify-version-sync.ts` 也没有包脚本，由 `preMergeSteps`（[`scripts/pre-merge-check.ts:33`](../../../deepseek-harness/scripts/pre-merge-check.ts#L33)）在合并前用 `node` 直接跑。

### 3.7 doc-sync / test:docs / hygiene / duplication：四个不同的问题

- **`doc-sync`**（[`package.json:220`](../../../deepseek-harness/package.json#L220)）：文档标准 + 生成物新鲜度 + VitePress 站点构建的完整集合。历史原因见 `.agents/notes/archived/process/2026-07-21-doc-sync-through-gate-scheduler.md:10`：原来的 `&&` 链串行跑 24 个 `pnpm run`，每个都要付一次 pnpm 包装层启动，「脚本本体 34 秒、链式形态约 3 分钟」，而且链和 gate 列表会各自漂移。
- **`test:docs`**（[`package.json:145`](../../../deepseek-harness/package.json#L145)）：只跑标了 `quick` 的 21 个 leaf——不构建、不重新生成、不建站，是「改完 Markdown 立刻能跑」的那一层。
- **`hygiene`**（[`package.json:221`](../../../deepseek-harness/package.json#L221)）：publint + workspace 约束 + 包/依赖/许可证 + NodeNext 消费者检查，回答「这个包发出去能不能被装上」。
- **`duplication`**（[`package.json:62`](../../../deepseek-harness/package.json#L62)）：`jscpd --config .jscpd.json`，阈值 `minTokens: 60` / `minLines: 6`，`ignore` 掉 `**/tests/**`。它回答「有没有该抽掉的跨文件克隆」，属于可维护性而非正确性。

**为什么 doc 门禁最容易互相打架**：`verify-doc-budgets` 读 `scripts/doc-budgets.manifest.json` 的字数上限，超了直接失败并报「relocate or condense」（[`scripts/verify-doc-budgets.ts:42`](../../../deepseek-harness/scripts/verify-doc-budgets.ts#L42)）。实测本树 7 份受预算文档中，`AGENTS.md`（2120/2120）、`docs/testing.md`（1350/1350）、`docs/cordis-primer.md`（600/600）**余量为 0**，`docs/architecture.md` 2408/2410、`docs/AGENTS.md` 1425/1430 也已贴顶。所以「顺手加一句文档」在今天的树上几乎必然打回。

### 3.8 并发与 flake：所有权写在三份 AGENTS 里

同一条规则出现在三个位置，因为三处各自会有读者：`docs/testing.md:21`、`packages/AGENTS.md:21`、`scripts/AGENTS.md:5`。规则是同一句：**只有进程被隔离，端口/可预测路径/外部命名空间/继承的子进程都没有**，所以每个被获取的资源都必须由获取者负责释放；「只有单独跑才通过的 spec」是 spec 的缺陷，不是 runner 不稳。

可执行的细则在 `dsh-ci-test-reliability` 技能里：网络夹具必须 `listen(0)` 后读实际地址，而不是先探测空端口再绑定（`.agents/skills/dsh-ci-test-reliability/SKILL.md:35`）；临时根用 `mkdtemp`；固定 sleep 不是就绪证据（`.agents/skills/dsh-ci-test-reliability/SKILL.md:77`）。

工程上的兜底有三处：`coverage-fork-diagnostics` 报 fork 非正常退出（`docs/testing.md:21` 链接）；`processBoundTests` 把操作进程全局状态的 9 个套件挪进独立 project（[`vitest.config.ts:204`](../../../deepseek-harness/vitest.config.ts#L204)）；`run-gates` 的 fail-fast 用后代采样器 + 5 秒 SIGKILL 升级 + 8 秒静默确认，避免 gate 树泄漏把任务拖到 job 超时（[`scripts/run-gates.ts:1453`](../../../deepseek-harness/scripts/run-gates.ts#L1453)、[`scripts/run-gates.ts:1561`](../../../deepseek-harness/scripts/run-gates.ts#L1561)）。

### 3.9 CI 与本地分工

分工的原则写在 `docs/development.md:166`：hook 有意不跑测试、快照、文档检查、构建或 hygiene；贡献者按 `AGENTS.md:125` 跑与改动面对应的最小证据，CI 拥有穷尽覆盖与平台矩阵。hook 只做四件事：staged 的 i18n 成对记录、归档 Note 封存、staged lint + 空白检查、vendor 清单守卫（[`lefthook.yml:5`](../../../deepseek-harness/lefthook.yml#L5)）。pre-push 只跑 `typecheck`（`docs/development.md:160`）。

CI 侧的 lane 划分（`.github/workflows/`）：PR 主门是 `check:ci`（[`package.json:93`](../../../deepseek-harness/package.json#L93)）、`check:ci:static`（[`package.json:95`](../../../deepseek-harness/package.json#L95)）、`check:ci:coverage-shard`（[`package.json:98`](../../../deepseek-harness/package.json#L98)）、`check:ci:lint:contracts-ready`、`check:ci:bench-prebuilt`、`check:ci:build`、`check:ci:consumers-prebuilt`、`check:ci:web-snapshot-prebuilt`；Windows 与 Python 各有独立 workflow（`docs/development.md:176`）。构建一次、多次读取是主结构：`ciBuildOnceGates`（[`scripts/run-gates.ts:646`](../../../deepseek-harness/scripts/run-gates.ts#L646)）只 `build:artifacts` 一次，下游 restored-artifact 消费者不再构建（`ciPrebuiltConsumerGates`，[`scripts/run-gates.ts:662`](../../../deepseek-harness/scripts/run-gates.ts#L662)）。

并发预算统一在 `scripts/parallelism.ts`：CI 用 runner 的 CPU 数，本地封顶 12（`LOCAL_PARALLELISM_CAP`，[`scripts/parallelism.ts:14`](../../../deepseek-harness/scripts/parallelism.ts#L14)），Vitest fork 封顶 48；所有工具级覆盖变量（`DSH_GATE_CONCURRENCY`、`DSH_COVERAGE_MAX_WORKERS`、`DSH_OXLINT_THREADS`、`--maxWorkers`）优先（`docs/development.md:170`）。

### 3.10 必答五问

派单要求回答的五问，作为第 3 节的延伸。

#### 问 1：改一处 `packages/` 代码，最小可信验证集

原则来自 `AGENTS.md:126`：不要默认全量，也不要重复已通过的检查。下表每行的命令都是 `package.json` 里真实存在的脚本名。

| # | 改动类型 | 最小验证命令 | 主要锚点 |
|---|---|---|---|
| 1 | 新增包 | `pnpm run constraints && pnpm run verify-package-meta && pnpm run verify-product-use && pnpm run doc-sync` | `constraints` @ `docs/cookbook/adding-a-package.md:168` |
| 2 | 改事件（`SessionEventMap` / 声明合并） | `pnpm run typecheck` → `pnpm run test <owning spec>` → `pnpm run test:snapshot` → `pnpm run test:expected` | `Every` @ `docs/testing.md:55` |
| 3 | 改文档 | `pnpm run test:docs`（提交前 `pnpm run doc-sync`） | `test:docs` @ [`package.json:145`](../../../deepseek-harness/package.json#L145) |
| 4 | 改 UI 文案 | `pnpm run verify-client-ui-i18n && pnpm run check:i18n && pnpm run test:gui && pnpm run test:web` | `verify-client-ui-i18n` @ `packages/client/AGENTS.md:132` |
| 5 | 改工具定义（名/描述/schema） | `pnpm run verify-tool-catalog && pnpm run verify-export-jsdoc && pnpm run test:snapshot` | `tool-catalog` @ [`scripts/gen-tool-catalog.ts:2`](../../../deepseek-harness/scripts/gen-tool-catalog.ts#L2) |
| 6 | 改 persisting 类型 | `pnpm run persistence-changes --record <id> --prose <file>` → `pnpm run verify-persistence-changes && pnpm run verify-persistence-catalog && pnpm run verify-persistence-releases && pnpm run test:snapshot` | `persistence-changes` @ `docs/cookbook/reviewing-persistence-type-changes.md:75` |
| 7 | 改 profile / bundle | `pnpm run verify-cordis-config && pnpm run verify-official-bundle-catalog && pnpm run verify-runtime-closure && pnpm run verify-product-use && pnpm run test:snapshot` | `snapshotGate` @ [`scripts/run-gates.ts:938`](../../../deepseek-harness/scripts/run-gates.ts#L938) |
| 8 | 纯内部重构（无外部可见变化） | `pnpm run test <owning spec>` → `pnpm exec vitest run <spec> --coverage --coverage.include='packages/<g>/<p>/src/**/*.ts'` → `pnpm run duplication && pnpm run lint` | `minTokens` @ `.jscpd.json:2` |
| 9 | 改公开导出 / JSDoc | `pnpm run verify-export-jsdoc && pnpm run build && pnpm run publint` | `publint` @ [`package.json:113`](../../../deepseek-harness/package.json#L113) |
| 10 | 改测试/夹具（含并发资源） | 先按 `dsh-ci-test-reliability` 设计，再 `pnpm run test <spec>` + `pnpm run test:coverage` 局部 include | `Specs` @ `packages/AGENTS.md:21` |

每行「为什么」的完整理由：

- **1 新增包**：新包最先死于清单不变量（`private`/version/`type`/`files`/peer 镜像），再由 product-use 判定它是否有产品用途或显式非默认角色，doc-sync 补目录与 README 契约。
- **2 改事件**：事件是模型可见面，必须同时有类型、单测、录制会话、两侧 SDK 期望输出；`test` 覆盖不到 SDK 投影。
- **3 改文档**：quick 子集不构建、不重新生成、不建站，秒级；`doc-sync` 才是完整集合。
- **4 改 UI 文案**：文案必须走 locale 字典，硬编码直接红；`test:gui` 是秒级内环，`test:web` 才验组装后的可见输出。
- **5 改工具定义**：工具 schema 的运行时注册是唯一真源，目录必须重生成；模型可见文本需要录制会话固定。
- **6 改 persisting 类型**：未确认的变更、过期的目录、被改写的历史世代各有独立门禁；快照证明读写仍然自洽。
- **7 改 profile / bundle**：Loader 条目元数据、官方 bundle 目录、部署闭包是三张不同的表；再用快照验证组装后行为。
- **8 纯内部重构**：先证明行为不变，再证明新结构仍 100% 覆盖、没有新增克隆。
- **9 改公开导出 / JSDoc**：JSDoc 是导出契约的一部分；publint + build 才能证明发出去的面是对的。
- **10 改测试/夹具**：资源所有权与清理是设计问题，不是重跑问题。

#### 问 2：最容易被打回的 3 个门

1. **`test:coverage`（per-file 100%）**— 规则：[`vitest.config.ts:491`](../../../deepseek-harness/vitest.config.ts#L491) 的 `{perFile: true, statements/branches/functions/lines: 100}`。任何一行没跑到就红，而且 `coverage.exclude` 是白名单制，加豁免要写理由并留 `TODO`。这是最高频的打回点，因为它是唯一「写代码就得顺手写测试」的硬约束。
2. **`verify-export-jsdoc`**— 规则：每个非 vendor 包的导出必须有描述性 JSDoc，函数与公开方法还要 `@param` / `@returns`，且**未知导出形态 fail closed**（[`scripts/verify-export-jsdoc.ts:371`](../../../deepseek-harness/scripts/verify-export-jsdoc.ts#L371)、[`scripts/verify-export-jsdoc.ts:313`](../../../deepseek-harness/scripts/verify-export-jsdoc.ts#L313)）。新加一个导出就必然触发，且错误信息指向「extend the gate」而不是「你少写了注释」，容易被误读为门禁坏了。
3. **`verify-doc-budgets` / `verify-translation-pairing`**— 规则：前者按 `scripts/doc-budgets.manifest.json` 的 `wc -w` 上限判定，实测 `AGENTS.md`、`docs/testing.md`、`docs/cordis-primer.md` 余量恰好为 0；后者要求中英逐节哈希一致，改一侧就必须 `verify-translation-pairing --write <pair>` 重新记录（[`scripts/verify-translation-pairing.ts:253`](../../../deepseek-harness/scripts/verify-translation-pairing.ts#L253) 的「out of sync — bring the other side along」）。docs 类改动的打回几乎都出自这两个。

（次高：`verify-client-ui-i18n` 对硬编码 UI 文案零容忍，规则见 `AGENTS.md:166`，报错落点见 [`scripts/verify-client-ui-i18n.ts:349`](../../../deepseek-harness/scripts/verify-client-ui-i18n.ts#L349)。）

#### 问 3：为什么 `test:coverage` 而不是 `test` 才是 CI 门槛

因为**门槛只存在于覆盖率配置里**：`test` 的脚本是 `pnpm run build:native-system && vitest run`（[`package.json:63`](../../../deepseek-harness/package.json#L63)），`vitest run` 不采样覆盖率，`thresholds` 整块在 `coverage:` 子树里（[`vitest.config.ts:318`](../../../deepseek-harness/vitest.config.ts#L318)），只有 `--coverage` 才会被应用。`test:coverage` 则是 `... && vitest run --coverage`（[`package.json:64`](../../../deepseek-harness/package.json#L64)）。

CI 侧对应的是 `coverageGates`（[`scripts/run-gates.ts:845`](../../../deepseek-harness/scripts/run-gates.ts#L845)），它同时起两个 gate：加桩的 `coverage`（带 `DSH_COVERAGE_EXEMPT_HEAVY=1`）与不加桩的 `coverage-exempt-heavy`，两者都 `needs: ['native-system']`。`ci-unit`（`ciUnitGates` @ [scripts/run-gates.ts:924](../../../deepseek-harness/scripts/run-gates.ts#L924)）虽然也跑 `vitest run`，但它只在 Sandbox 的 darwin 平价作业里作为整清单参考车道使用（`.github/workflows/sandbox.yml:170`），不是 PR 门槛。作者对这条规则的定义在 `AGENTS.md:127`。

#### 问 4：76 个 verify-* 各守什么

见 3.6 的八组表（合计 76，聚合内 70，聚合外 6）。一句话概括每组：

- 文档组守「人能读对」：链接、锚点、一行一段、代码块与源码等价、README 三段式。
- Note/技能组守「决策史不可篡改」：分类、生命周期、归档封存、升级指南结构。
- i18n 组守「文案有家」：字典齐全、中英同构、源码里不许有裸文案。
- 生成物组守「提交字节 == 重新生成的字节」，这是唯一能防止目录漂移的机制。
- 类型与静态卫生组守「边界显式」：JSDoc 契约、禁止新 `unknown` 断言/嵌套三元/空 catch、NodeNext 可消费。
- 架构与包契约组守「可启动、可部署、有用途」：Loader 元数据、运行时闭包、产品用途、唯一启动入口。
- 持久化组守「历史不可改写、变更必须被确认」。
- 发布组只有一条 `verify-npm-install-layout`：守「装得上」，只在发布演练里跑；版本同源由 `verify-version-sync` 在合并前检查里承担，没有包脚本。

#### 问 5：snapshot 回放为什么必须 keyless，fixture 保留/省掉了什么

必须 keyless 的三个理由，都能在代码里指到：replay 不读 `.env`（[`vitest.snapshot.config.ts:34`](../../../deepseek-harness/vitest.snapshot.config.ts#L34)、`:39`）；replay 注入假凭据（[`packages/test-support/session-snapshot/src/harness.ts:55`](../../../deepseek-harness/packages/test-support/session-snapshot/src/harness.ts#L55)）；模型流来自录制（`llm-replay` 用 `$DSH_SNAPSHOT_FILE`，[`packages/test-support/llm-replay/src/index.ts:1197`](../../../deepseek-harness/packages/test-support/llm-replay/src/index.ts#L1197)）。结果是 fork PR 与无 secret 的 CI 也能验证真实 profile 的组装行为，同时 `record` 需要 key 这件事被隔离在一个显式命令里（[`package.json:78`](../../../deepseek-harness/package.json#L78)）。

保留：header 全文、event payload、父子角色关系（typed token）、事件顺序、工作区最终态（`workspace.expected/`）。
省掉：顶层 `seq`/`time` 信封（[`packages/test-support/session-snapshot/src/normalize.ts:31`](../../../deepseek-harness/packages/test-support/session-snapshot/src/normalize.ts#L31) 删除，replay 时合成）、系统提示词与 tool schema 正文（[`normalize.ts:549`](../../../deepseek-harness/packages/test-support/session-snapshot/src/normalize.ts#L549) 等换成 token，只留每 header class 一份 sidecar）、易变身份（session/message id、cwd、时间）→ 稳定 token。

## 4. 锚点表

| # | 符号 | 位置 | 说明 |
|---|------|------|------|
| 1 | `Gate` | [`scripts/run-gates.ts:50`](../../../deepseek-harness/scripts/run-gates.ts#L50) | gate 模型定义：id/label/command/needs/after/env/quick/allowFailure/retries/streamOutput |
| 2 | `Mode` | [`scripts/run-gates.ts:20`](../../../deepseek-harness/scripts/run-gates.ts#L20) | 24 个聚合名，`package.json` 的 `check:*` 脚本逐个映射到这里 |
| 3 | `gatesForMode` | [`scripts/run-gates.ts:329`](../../../deepseek-harness/scripts/run-gates.ts#L329) | 聚合名 → `Gate[]` 的唯一展开点 |
| 4 | `runGates` | [`scripts/run-gates.ts:1202`](../../../deepseek-harness/scripts/run-gates.ts#L1202) | 调度器主体：验证图、找就绪 gate、收敛结果 |
| 5 | `runGate` | [`scripts/run-gates.ts:1362`](../../../deepseek-harness/scripts/run-gates.ts#L1362) | 单 gate 的无 shell 子进程边界与进程树终止 |
| 6 | `runGateWithRetry` | [`scripts/run-gates.ts:1602`](../../../deepseek-harness/scripts/run-gates.ts#L1602) | 只对声明了 `retries` 的 gate 重试，失败结果取最后一次 |
| 7 | `validateGateGraph` | [`scripts/run-gates.ts:1119`](../../../deepseek-harness/scripts/run-gates.ts#L1119) | 拒绝空图/重复 id/未知依赖/依赖环 |
| 8 | `predecessorsReady` | [`scripts/run-gates.ts:1340`](../../../deepseek-harness/scripts/run-gates.ts#L1340) | `needs` 要求 passed，`after` 只要求 settled |
| 9 | `allowFailure` | [`scripts/run-gates.ts:63`](../../../deepseek-harness/scripts/run-gates.ts#L63) | 失败可见但不影响聚合退出码 |
| 10 | `PROGRAM_MODE_CAP` | [`scripts/run-gates.ts:107`](../../../deepseek-harness/scripts/run-gates.ts#L107) | doc/hygiene 类聚合并发上限 8，防止多个 `ts.Program` 挤爆内存 |
| 11 | `ciWorkerEnvironment` | [`scripts/run-gates.ts:238`](../../../deepseek-harness/scripts/run-gates.ts#L238) | CI lane 的 worker 默认值注入，显式覆盖优先 |
| 12 | `coverageGates` | [`scripts/run-gates.ts:845`](../../../deepseek-harness/scripts/run-gates.ts#L845) | 覆盖率双 gate：加桩 + 不加桩重套件 |
| 13 | `coverageExemptHeavyGate` | [`scripts/run-gates.ts:877`](../../../deepseek-harness/scripts/run-gates.ts#L877) | 用同一份名册 filter 再跑一遍被豁免的套件 |
| 14 | `coverageShardGates` | [`scripts/run-gates.ts:896`](../../../deepseek-harness/scripts/run-gates.ts#L896) | 单分片 lane：缺 `DSH_COVERAGE_SHARD`/`DSH_COVERAGE_PARTITIONS` 直接报错 |
| 15 | `ciUnitGates` | `ciUnitGates` @ [scripts/run-gates.ts:924](../../../deepseek-harness/scripts/run-gates.ts#L924) | 整清单 `vitest run` 参考车道（非 PR 门槛） |
| 16 | `snapshotGate` | [`scripts/run-gates.ts:938`](../../../deepseek-harness/scripts/run-gates.ts#L938) | 快照 gate：`DSH_EXAMPLE_MODE=lib`，可跳 Web 适配器 |
| 17 | `expectedOutputGate` | [`scripts/run-gates.ts:947`](../../../deepseek-harness/scripts/run-gates.ts#L947) | owner 本地期望输出 gate |
| 18 | `builtBinSmokeGate` | [`scripts/run-gates.ts:1081`](../../../deepseek-harness/scripts/run-gates.ts#L1081) | 18 个 built/e2e 文件，证明包名 import 在 plain node 下可达 |
| 19 | `hygieneLeafGates` | [`scripts/run-gates.ts:971`](../../../deepseek-harness/scripts/run-gates.ts#L971) | hygiene 的 12 个组建 leaf |
| 20 | `docSyncLeafGates` | [`scripts/run-gates.ts:996`](../../../deepseek-harness/scripts/run-gates.ts#L996) | doc-sync 的 43 个 leaf（21 个标 quick） |
| 21 | `docQuickLeafGates` | [`scripts/run-gates.ts:1077`](../../../deepseek-harness/scripts/run-gates.ts#L1077) | `test:docs` = quick 子集，不构建不建站 |
| 22 | `ciBuildOnceGates` | [`scripts/run-gates.ts:646`](../../../deepseek-harness/scripts/run-gates.ts#L646) | 构建一次、下游消费的 CI 车道 |
| 23 | `ciPrebuiltConsumerGates` | [`scripts/run-gates.ts:662`](../../../deepseek-harness/scripts/run-gates.ts#L662) | restored-artifact 消费者：不构建、不装浏览器 |
| 24 | `webSnapshotGate` | [`scripts/run-gates.ts:697`](../../../deepseek-harness/scripts/run-gates.ts#L697) | Web 浏览器快照 gate，强制 `DSH_SNAPSHOT=replay` |
| 25 | `electronInstallGate` | [`scripts/run-gates.ts:763`](../../../deepseek-harness/scripts/run-gates.ts#L763) | 唯一带 `retries`/`retryDelayMs` 的 gate（远程归档） |
| 26 | `taskkillArgs` | [`scripts/run-gates.ts:1845`](../../../deepseek-harness/scripts/run-gates.ts#L1845) | Windows 进程树终止参数构造 |
| 27 | `formatGateResultReason` | [`scripts/run-gates.ts:1879`](../../../deepseek-harness/scripts/run-gates.ts#L1879) | 失败原因并列 error/exit/signal，互不遮蔽 |
| 28 | `defineConfig` | [`vitest.config.ts:262`](../../../deepseek-harness/vitest.config.ts#L262) | 单元 + 覆盖率主配置入口 |
| 29 | `pathsPlugin` | [`vitest.config.ts:23`](../../../deepseek-harness/vitest.config.ts#L23) | 所有 lane 共用的源码解析面（paths 优先于 exports） |
| 30 | `testIncludes` | [`vitest.config.ts:164`](../../../deepseek-harness/vitest.config.ts#L164) | 单元清单：packages/vendor/apps/scripts/website |
| 31 | `processBoundTests` | [`vitest.config.ts:204`](../../../deepseek-harness/vitest.config.ts#L204) | 9 个进程全局敏感套件，独占 `process-bound` project |
| 32 | `coverage` | [`vitest.config.ts:318`](../../../deepseek-harness/vitest.config.ts#L318) | 覆盖率子树：provider v8、include/exclude、thresholds、reporter |
| 33 | `thresholds` | [`vitest.config.ts:491`](../../../deepseek-harness/vitest.config.ts#L491) | per-file 100%（分片模式下显式置 undefined） |
| 34 | `defineConfig` | [`vitest.e2e.config.ts:31`](../../../deepseek-harness/vitest.e2e.config.ts#L31) | 真实 API lane：retry 2、120s 超时、无覆盖率 |
| 35 | `defineConfig` | [`vitest.snapshot.config.ts:49`](../../../deepseek-harness/vitest.snapshot.config.ts#L49) | 快照 lane：replay 并行、record/refresh 串行 |
| 36 | `defineConfig` | [`vitest.web.config.ts:18`](../../../deepseek-harness/vitest.web.config.ts#L18) | 浏览器 lane：串行 + 加权分片 sequencer |
| 37 | `defineConfig` | [`vitest.bench.config.ts:13`](../../../deepseek-harness/vitest.bench.config.ts#L13) | 性能 lane：2 workers、600s 超时、globalSetup 出报告 |
| 38 | `standardDecoratorPlugin` | [`vitest.shared.ts:15`](../../../deepseek-harness/vitest.shared.ts#L15) | 标准装饰器预转译，所有源码模式 config 共用 |
| 39 | `vitestExecArgv` | [`vitest.shared.ts:9`](../../../deepseek-harness/vitest.shared.ts#L9) | `--no-webstorage`，防进程级 Web Storage 遮蔽 jsdom |
| 40 | `COVERAGE_PARTITIONS_ENV` | [`scripts/coverage-partitions.ts:16`](../../../deepseek-harness/scripts/coverage-partitions.ts#L16) | `DSH_COVERAGE_PARTITIONS`，分片协调器入口 |
| 41 | `COVERAGE_SHARD_ENV` | [`scripts/coverage-partitions.ts:38`](../../../deepseek-harness/scripts/coverage-partitions.ts#L38) | `DSH_COVERAGE_SHARD=<i>/<n>` 的解析与校验 |
| 42 | `selectCoverageShardFiles` | [`scripts/coverage-partitions.ts:74`](../../../deepseek-harness/scripts/coverage-partitions.ts#L74) | 按字节从大到小的最小堆式分片，纯读 checkout 保证各分片一致 |
| 43 | `mergeCoverageShards` | [`scripts/coverage-partitions.ts:847`](../../../deepseek-harness/scripts/coverage-partitions.ts#L847) | 合并 blob 后才应用 per-file 阈值 |
| 44 | `COVERAGE_SHARD_DIRECTORY` | [`scripts/coverage-partitions.ts:41`](../../../deepseek-harness/scripts/coverage-partitions.ts#L41) | `coverage/shard`，CI 以此目录上传 artifact |
| 45 | `COVERAGE_EXEMPT_ENV` | [`scripts/coverage-exempt.ts:26`](../../../deepseek-harness/scripts/coverage-exempt.ts#L26) | `DSH_COVERAGE_EXEMPT_HEAVY`，加桩 gate 用它剔除被豁免套件 |
| 46 | `coverageExemptHeavySuites` | [`scripts/coverage-exempt.ts:29`](../../../deepseek-harness/scripts/coverage-exempt.ts#L29) | filter/exclude 成对的名册，两个 gate 共用防漂移 |
| 47 | `LOCAL_PARALLELISM_CAP` | [`scripts/parallelism.ts:14`](../../../deepseek-harness/scripts/parallelism.ts#L14) | 本地 12 worker 上限（Vitest fork 另有 48 上限） |
| 48 | `defaultParallelism` | [`scripts/parallelism.ts:26`](../../../deepseek-harness/scripts/parallelism.ts#L26) | CI 用 CPU 数、本地取 cap 的单一判定点 |
| 49 | `omitFixtureEnvelope` | [`packages/test-support/session-snapshot/src/normalize.ts:31`](../../../deepseek-harness/packages/test-support/session-snapshot/src/normalize.ts#L31) | 提交的 fixture 删除 `seq`/`time`/`seq0`/`time0` 信封 |
| 50 | `normalizeSessionSnapshot` | [`packages/test-support/session-snapshot/src/normalize.ts:469`](../../../deepseek-harness/packages/test-support/session-snapshot/src/normalize.ts#L469) | 路径归一 + 身份脱敏后保留完整 header 与 payload |
| 51 | `scrubSystemPrompts` | [`packages/test-support/session-snapshot/src/normalize.ts:549`](../../../deepseek-harness/packages/test-support/session-snapshot/src/normalize.ts#L549) | 系统提示词替成 `{{system}}`，只在 sidecar 保留一份 |
| 52 | `REPLAY_CREDENTIAL_ENV` | [`packages/test-support/session-snapshot/src/harness.ts:55`](../../../deepseek-harness/packages/test-support/session-snapshot/src/harness.ts#L55) | replay 注入假 API key，使回放无需 secret |
| 53 | `defineAcpSnapshotSuite` | [`packages/test-support/session-snapshot/src/suite.ts:1232`](../../../deepseek-harness/packages/test-support/session-snapshot/src/suite.ts#L1232) | 场景表 + 一次工厂调用即注册 record/replay/refresh |
| 54 | `assertSnapshotCorpusPolicy` | [`scripts/session-snapshot-corpus-policy.ts:41`](../../../deepseek-harness/scripts/session-snapshot-corpus-policy.ts#L41) | 语料不变量：当前世代多数、历史世代上限 |
| 55 | `snapshotAdapters` | [`scripts/session-snapshot-corpus.corpus.ts:25`](../../../deepseek-harness/scripts/session-snapshot-corpus.corpus.ts#L25) | 9 个快照适配器入口，语料守卫据此枚举场景 |
| 56 | `runLoaderSmoke` | [`packages/test-support/loader-smoke/src/index.ts:213`](../../../deepseek-harness/packages/test-support/loader-smoke/src/index.ts#L213) | 隔离 cwd 里跑真实 bin + `cordis.yml`，自带 deadline 与清理 |
| 57 | `resolveExampleLaunch` | [`packages/test-support/loader-smoke/src/index.ts:110`](../../../deepseek-harness/packages/test-support/loader-smoke/src/index.ts#L110) | `src`（tsx+paths）/`lib`（plain node+exports）二选一 |
| 58 | `runFixtureTurn` | [`packages/test-support/loader-smoke/src/agent-turn.ts:69`](../../../deepseek-harness/packages/test-support/loader-smoke/src/agent-turn.ts#L69) | 驱动恰好一个 root agent 跑完一轮并返回文本与用量 |
| 59 | `mountAgentLoopTestHarness` | [`packages/test-support/agent-loop-testkit/src/index.ts:106`](../../../deepseek-harness/packages/test-support/agent-loop-testkit/src/index.ts#L106) | 真实 AgentLoop 前置拓扑，测试自持 adapter 与 dispose |
| 60 | `validateEntry` | [`scripts/verify-cordis-config.ts:207`](../../../deepseek-harness/scripts/verify-cordis-config.ts#L207) | Loader 条目元数据逐条校验（表达式只允许 config/disabled） |
| 61 | `cordisConfigFiles` | [`scripts/verify-cordis-config.ts:62`](../../../deepseek-harness/scripts/verify-cordis-config.ts#L62) | 配置面枚举；空/收窄语料要报错而非静默通过 |
| 62 | `Walk` | [`scripts/verify-export-jsdoc.ts:24`](../../../deepseek-harness/scripts/verify-export-jsdoc.ts#L24) | JSDoc 检查的逐文件遍历状态 |
| 63 | `manifest` | [`scripts/verify-doc-budgets.ts:21`](../../../deepseek-harness/scripts/verify-doc-budgets.ts#L21) | 字数上限清单；缺文件与非法上限都失败 |
| 64 | `PROFILES` | [`scripts/verify-product-use.ts:18`](../../../deepseek-harness/scripts/verify-product-use.ts#L18) | 五个 shipped profile 的插件行来源（判定包是否有产品用途） |
| 65 | `preMergeSteps` | [`scripts/pre-merge-check.ts:33`](../../../deepseek-harness/scripts/pre-merge-check.ts#L33) | 合并前检查：版本同源 → install → 升级指南 → host/client 编译 |
| 66 | `parseWebSnapshotShard` | [`scripts/web-snapshot-projects.ts:50`](../../../deepseek-harness/scripts/web-snapshot-projects.ts#L50) | `DSH_WEB_SNAPSHOT_SHARD=<i>/<n>` 的解析 |
| 67 | `WEB_SNAPSHOT_SERIAL_FILES` | [`scripts/web-snapshot-projects.ts:25`](../../../deepseek-harness/scripts/web-snapshot-projects.ts#L25) | 会重写共享构建输出的 3 个文件，必须串行先跑 |
| 68 | `test:coverage` | [`package.json:64`](../../../deepseek-harness/package.json#L64) | 覆盖率门槛的对外命令 |
| 69 | `test` | [`package.json:63`](../../../deepseek-harness/package.json#L63) | 单元层，裸 `vitest run`，不采覆盖率 |
| 70 | `test:snapshot` | [`package.json:77`](../../../deepseek-harness/package.json#L77) | keyless 回放，只读不写 |
| 71 | `test:snapshot:record` | [`package.json:78`](../../../deepseek-harness/package.json#L78) | 唯一需要 key 的快照命令 |
| 72 | `test:docs` | [`package.json:145`](../../../deepseek-harness/package.json#L145) | 文档 quick 聚合 |
| 73 | `doc-sync` | [`package.json:220`](../../../deepseek-harness/package.json#L220) | 文档完整聚合 |
| 74 | `hygiene` | [`package.json:221`](../../../deepseek-harness/package.json#L221) | 发布面与依赖面聚合 |
| 75 | `duplication` | [`package.json:62`](../../../deepseek-harness/package.json#L62) | jscpd 跨文件克隆检测 |
| 76 | `check:ci:coverage-shard` | [`package.json:98`](../../../deepseek-harness/package.json#L98) | CI 覆盖率分片入口 |
| 77 | `check:ci:static` | [`package.json:95`](../../../deepseek-harness/package.json#L95) | CI 静态门禁入口（无构建） |
| 78 | `check:all` | [`package.json:92`](../../../deepseek-harness/package.json#L92) | 贡献者自愿的本地全量聚合 |
| 79 | `verify-tool-catalog` | [`package.json:196`](../../../deepseek-harness/package.json#L196) | 生成器 + `--check` 形态的代表 |
| 80 | `verify-persistence-changes` | [`package.json:209`](../../../deepseek-harness/package.json#L209) | 持久化类型变更的确认门禁 |
| 81 | `verify-npm-install-layout` | [`package.json:163`](../../../deepseek-harness/package.json#L163) | 只在发布演练跑的安装布局门禁 |
| 82 | `minTokens` | `.jscpd.json:2` | 克隆检测阈值（60 token / 6 行），tests 被 ignore |
| 83 | `Ceilings` | `docs/AGENTS.md:60` | 预算规则：至少 5% 余量，抬上限需正当理由 |
| 84 | `Fiber` | [`vendor/cordis/src/fiber.ts:214`](../../../deepseek-harness/vendor/cordis/src/fiber.ts#L214) | 交接锚点：注册类动机必须证明可回收 |

## 5. 边界说明

- **本文只描述「门禁怎么建」，不描述「被测功能语义」**。某个工具为什么这样渲染、某个事件为什么存在，属于各功能流程的 scope。
- **禁止执行**：本树无 `node_modules`、无构建产物、未安装 pnpm，所有 vitest/gate 行为均为静态推断；文中任何「会红/会绿」都是**规则层面**的判定，不是实跑观测。
- **CI 平台内部**（runner 规格、failover、缓存预热）不在本文 scope；只在「哪个脚本在哪个 workflow 被调用」的粒度上引用。
- **归档 Agent Note 不是现行权威**。`.agents/notes/archived/` 下的 note 只用于解释「为什么当初这样设计」，与代码冲突时以代码为准，冲突已记入 frontmatter 的 `conflicts`。
- **计数口径**：97 = `scripts/verify-*.ts` 文件数（含 40 个 spec）；57 = 其中的实现数；76 = `package.json` 的 `verify-*` 包脚本数；70 = 出现在 `run-gates.ts` 的数量。四个数字都在文中标了来源，不要混用。

## 6. 与其他流程的衔接

- **H-PLUGIN-TO-EFFECT（FLOW-02 → 本文，in）**：注册类改动必须证明可回收，其宿主对象是 `Fiber` @ [`vendor/cordis/src/fiber.ts:214`](../../../deepseek-harness/vendor/cordis/src/fiber.ts#L214)。本文这一侧的执行点有两处：`docs/testing.md:9` 要求「每个 registry 都要有 HMR 安全测试（dispose 掉贡献的 fiber，断言清理）」，`packages/AGENTS.md:20` 把这条重复为包级规则；对应的自动化证据落在单元层（`pnpm run test`）与覆盖率层（dispose 分支必须被走到，否则 per-file 100% 不过）。也就是说：FLOW-02 定义「什么算可回收」，本文提供「哪条门禁会抓住不可回收」——即覆盖率门槛加上 registry 的 dispose 单测，二者缺一都会被 `test:coverage` 打回。

## 7. open_questions

1. `pnpm run test:gui`、`test:web:perf`、`test:web:stress` 在 `.github/workflows/` 中没有任何引用。前者被 `packages/client/AGENTS.md:159` 定为「每次 GUI 改动都跑」的内环，但在本树里看不到 CI 兜底；后两者注释自称「manual diagnostics / opt-in」，落 CI 与否需 owner 明确。无法从代码判定这是刻意分层还是覆盖缺口。
2. `scripts/verify-ssh-helper-artifact.ts`、`scripts/verify-ssh-helper-ssh.ts`、`scripts/verify-version-sync.ts` 三个实现没有对应 `package.json` 脚本（分别由 ssh-helper workflow 直接 `tsx` 调用、由 `preMergeSteps` 直接 `node` 调用）。`verify-version-sync` 缺脚本意味着贡献者无法本地复跑合并前检查的第一环，这是否是刻意的「只由 CI 触发」需要确认。
3. `verify-v3-event-vocabulary` 需要显式 `--source-ref <完整 V3 writer commit>`（[`scripts/verify-v3-event-vocabulary.ts:100`](../../../deepseek-harness/scripts/verify-v3-event-vocabulary.ts#L100)），本树无法确认这个 ref 由谁、在什么时机提供，因而无法判定 V3 词表对齐是否真有人跑。
4. 覆盖率 `coverage.exclude` 里有大量 `TODO(gui)` / `TODO(inspector)` / `TODO(webworker)` 条目（[`vitest.config.ts:341`](../../../deepseek-harness/vitest.config.ts#L341) 起）。这些是「已知债务」而非「已判定不需要覆盖」，但没有任何门禁统计债务规模或阻止其增长；是否需要一条「豁免条目只减不增」的守卫，本文无法从现有脚本得出结论。
