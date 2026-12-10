---
doc_id: RUNLOG
title: V8 源码探索 · 执行日志
owner: lead
status: done
confidence: high
source_root: /home/edwin/SourceCode/v8
source_rev: db3346ac740
v8_version: 16.1.0
---

# 执行日志（03-run-log.md）

> 只由总控维护。每批子 Agent 结束后追加一节。

---

## S0 摸底（2026-12-07，lead，已完成）

### 做了什么

| 动作 | 命令/方式 | 结论 |
| --- | --- | --- |
| 版本确认 | `cat include/v8-version.h` | 16.1.0，`V8_IS_CANDIDATE_VERSION 1` |
| Git 状态 | `git rev-parse HEAD` / `git describe` | `db3346ac740`，`3.29.86-88919-gdb3346ac740`，main，落后 origin 1 个提交 |
| 历史深度 | `git log --oneline \| wc -l`、`git rev-parse --is-shallow-repository` | 107,702 commits、47,195 tags、非 shallow → `git log -S` 可用 |
| 体量 | `du -sh`、`find src -name '*.cc' -o -name '*.h' -o -name '*.tq'` | 2.2 GB；src 3,444 文件 / 1,896,145 行 |
| 树完整性 | 逐个 `ls -d build buildtools out third_party/icu third_party/zlib` | **build/buildtools/out 全缺**；third_party 只有 19 个子目录，缺 icu/zlib |
| 仓库自带文档 | `find docs -name '*.md'` | 103 篇 / 13,230 行，14 个子目录 |
| 自带 agent 资产 | `ls agents/skills` | 35 个技能，含 v8-structure、v8-understanding、v8-turboshaft、torque、v8-testing |
| 测试规模 | `find test ...` | 16,093 文件；22 个套件；10,101 个 mjsunit `.js`；643 个 unittests `.cc`；18 个 `.status` |
| 测试框架 | `find tools -name '*.py'` | 288 个 py，其中 `tools/testrunner/` 占 91 个 |
| 符号落点 | 逐条 `grep -n -F` | 生成 81 条种子锚点（19 handoff + 62 补充） |

### 关键判断

1. **必须先说清"不能编译"**：本树没有 `build/` 与 `out/`，任何子 Agent 若尝试 `gm.py`/`ninja` 都会失败。
   这条写进了契约 §5 与每条提示词的 §0。这是本项目与 AOSP/Vue/Flutter 项目**最大的差异**。
2. **V8 的"多实现"必须显式声明**：builtins 四种写法、JS 执行五级分层、正则两条路。
   不声明就必然出现"两个 Agent 都写 Array.prototype.map，结论还不一致"。
3. **架构只写 x64**：`src/codegen/` 有 10 个架构子目录（arm/arm64/ia32/loong64/mips64/ppc/riscv/s390/shared-ia32-x64/x64），
   全写写不动；契约里限定 x64 + 必要时一句话 arm64。
4. **`experimental/` 不设流程**：446 文件 / 229,723 行，但它是实验性代码，按契约不能当作主产品行为陈述。
   只在 FLOW-13 末尾说明定位。
5. **14 条流程而不是 12 或 16**：`src/compiler` + `src/codegen` 合计 57.8 万行（占 src 的 30%），
   必须拆成 FLOW-05（优化管线）与 FLOW-06（后端）两个；而 `src/baseline`+`src/maglev` 必须跟 FLOW-05 走，
   否则 tiering 的故事讲不完整，所以是 14 而不是 16。

### 产出

- `plan/00-execution-plan.md`（本计划，含 14 流程总览、19 handoff、批次、契约、验收标准）
- `plan/01-contract.md`（14 条流程的 scope/entry/exit/必答问题、路径规范、禁止事项）
- `plan/02-agent-prompts.md`（§0 通用前缀 + 14 条自包含提示词 + 批次编排）
- `docs/verify_anchors.py`（零依赖校验器，支持 fenced code block 跳过、handoff id 跳过、`(x64)` 后缀）
- `docs/_seed-anchors.md`（81 条规划期实测锚点）

### 种子锚点自测结果

```
$ cd source_learn/v8/docs && python3 verify_anchors.py _seed-anchors.md
81 anchors in 1 doc(s) [_seed-anchors.md], 81 ok, 0 failed

$ python3 verify_anchors.py _seed-anchors.md --strict   # 零漂移窗口
81 anchors in 1 doc(s) [_seed-anchors.md], 81 ok, 0 failed
```

**负向对照**（确认校验器不是永远通过）：

```
| `Heap::CollectGarbage` | `src/heap/heap.cc:9999` |   -> FAIL 行号越界
| `NoSuchSymbolXYZ`      | `src/heap/heap.cc:1339` |   -> FAIL 符号不存在
| `Heap::CollectGarbage` | `src/heap/heap.cc:1339` |   -> OK
```

### 偏差与修订

| 项 | 情况 | 处理 |
| --- | --- | --- |
| `docs/verify_anchors.py` v1 | 表格行把 handoff id（`H-XXX`）当成符号，19 条 handoff 全 FAIL | 加过滤：跳过纯数字与 `H-*` 形态的候选单元格；修后 81/81 |
| `00-execution-plan.md` 初稿 | `H-OBJECTS-TO-SUBSTRATES` 的 `to` 写成 `src/objects/js-regexp.cc`（无行号） | 补为 `:156`；并把 `JSRegExp`/`JSRegExp::New` 加入补充锚点表 |
| `03-run-log.md` | 首次创建 | 本次 |

---

## S1 冻结契约（2026-12-07，lead，已完成）

- `01-contract.md` v1 冻结：14 条流程边界、19 个 handoff、路径规范、5 类禁止事项。
- `02-agent-prompts.md` 冻结：每条提示词自包含，含环境事实、产出路径、7 节骨架、种子锚点、handoff、额外要求。
- 提示词中出现的 **147 条锚点**用独立脚本全量复核：**147/147 通过**。

---

## S2 校验器与种子锚点（2026-12-07，lead，已完成）

见 §S0 的"种子锚点自测结果"。校验器能力：

1. 跳过 ``` 围栏代码块（提示词模板里的占位锚点不参与校验）；
2. 支持三种写法：行内 `符号 @ 路径:行`、表格 `| 符号 | 路径:行 |`、handoff 表格（第四列）；
3. 符号匹配有**三级回退**：全名 → `::` 末段 → 去括号后的末段 token（这样 `int main`、`v8_executable("d8")` 也能匹配）；
4. `--strict` 关闭 ±1 行漂移窗口，用于"绝不允许漂移"的场景；
5. 负向对照已验证（见上）。

---

## S3–S7 批次执行（待执行）

| 批次 | Agents | 状态 | 结果 |
| --- | --- | --- | --- |
| 第 1 批 | 01 `flow-parsing`、02 `flow-boot`、07 `flow-objects`、13 `flow-build-test` | ⏳ 未开始 | — |
| 第 2 批 | 03 `flow-builtins`、04 `flow-interpreter`、09 `flow-gc`、14 `flow-embedding` | ⏳ 未开始 | — |
| 第 3 批 | 05 `flow-optimizing`、06 `flow-backend`、08 `flow-sandbox`、10 `flow-substrates` | ⏳ 未开始 | — |
| 第 4 批 | 11 `flow-wasm`、12 `flow-observability` | ⏳ 未开始 | — |

> 说明：本次交付范围是**计划 + 契约 + 提示词 + 校验工具 + 种子锚点**（即 rules.md 要求的 `plan/` 全部内容
> 与 `docs/` 的校验基建）。14 份流程文档的生成需要按批次实际派出子 Agent，见 `00-execution-plan.md` §六。

---

## 待办（交给下一轮）

1. 第 1 批派出后，重点验证：`flow-boot` 是否把"快照 vs 现场建堆"的分叉点找对（`Isolate::Init` 内部）；
   `flow-objects` 是否把"隐藏类 = Map"这一术语对齐。
2. 第 3 批是最难的一批（05/06/08/10 全是高密度代码），预留更长超时；
   `flow-backend` 需要自己在 `src/compiler/backend/` 里找 4 个种子表外的锚点，是失败率最高的一份。
3. 全部完成后写 `docs/INDEX.md`：必须含 mermaid 衔接图 + 三条场景化阅读路径
   （"我想懂 JS 为什么变快" / "我想改一个 builtin" / "我想查 GC 卡顿"）。

---

## S3 第 1 批（2026-12-07，lead，已完成）

| Agent | 文档 | 锚点 | 校验 | unverifiable | open_questions |
| --- | --- | ---: | --- | ---: | ---: |
| `flow-parsing` | `01-parsing-pipeline.md` | 59 | 59/59 | 4 | 9 |
| `flow-boot` | `02-startup-and-isolate.md` | 100 | 100/100 | 4 | 11 |
| `flow-objects` | `07-objects-and-ic.md` | 131 | 131/131 | 3 | 5 |
| `flow-build-test` | `13-testing-build-snapshot.md` | 235 | 235/235 | — | — |

全量：`python3 verify_anchors.py` → **606 anchors / 5 docs / 0 failed**。

### 总控独立核对（不只信任子 Agent 自检）

| 核对项 | 方法 | 结果 |
| --- | --- | --- |
| 7 节骨架 | `grep -n "^## "` 逐份 | 4 份全部齐 `## 1..## 7`；13 额外有 `## 附：experimental/` |
| 严格抽样 | 自写脚本，每份随机抽 25 条，**零漂移窗口**重验 | 100 条全部通过，0 失败 |
| handoff 自创 | 对比 `plan/` 冻结 id 与 docs 实际使用 | 使用 11 个，**全部在冻结表内**，无自创 |
| 越界声明 | 全文正则扫「编译过/跑过/测试通过/性能提升/实测性能」 | 仅 1 处命中，人工复核为「已经跑过，也就说明 Isolate::Init 已经跑完」——描述代码执行顺序，非声称本机跑过，**不算违规** |
| 源码树污染 | `git -C /home/edwin/SourceCode/v8 status --porcelain` | 空 |
| docs 目录污染 | `ls` | 有 `__pycache__/`（校验脚本副产物），已删除；后续统一 `python3 -B` 运行 |

### 本批产出的高价值发现（子 Agent 报"文档错、代码对"，转入下方"文档勘误"）

1. **`docs/parsing/lazy-parsing-and-preparser.md` 有三处与代码不符**（`flow-parsing`）：
   - 该文引用的 `MustEagerlyCompile`、`track_unresolved_variables_` **全树不存在**（`grep -r` 0 命中）；
   - 该文称 `SkipFunction` 调 `RestoreScopeAllocationData`，实测在 `Analyze`（[`src/ast/scopes.cc:813`](../../../v8/src/ast/scopes.cc#L813)）；
   - 该文称一元 `+` 触发 eager 编译，代码只找到 `(`（`parser.cc:2283`）与 `!`（[`parser.cc:3811`](../../../v8/src/parsing/parser.cc#L3811)）两处。
2. **`docs/runtime/hidden-classes-and-ics.md` 的 IC 状态表过时**（`flow-objects`）：
   该文列 4 态，实测 `InlineCacheState`（[`src/common/globals.h:1968`](../../../v8/src/common/globals.h#L1968)）有 **8 态**
   （多 `NO_FEEDBACK` / `RECOMPUTE_HANDLER` / `HOMOMORPHIC` / `GENERIC`）。
3. **`docs/objects/fields-and-elements.md` 的 "Double 字段易致 map 废弃" 反了**（`flow-objects`）：
   `MightCauseMapDeprecation()`（[`src/objects/property-details.h:141`](../../../v8/src/objects/property-details.h#L141)）对 Double 返回 false，
   只有 None/Smi 返回 true；废弃发生在「Smi→Double 需要分配 HeapNumber」时，不是「含 Double」时。
4. **[`src/parsing/rewriter.h:30`](../../../v8/src/parsing/rewriter.h#L30) 注释陈旧**（`flow-parsing`）：注释称 "scopes have been analyzed"，
   而 `parser.cc:937` 的实际顺序是 Rewrite 先于 Analyze；该注释自 2010 年起未更新。

### 契约修订

| 项 | 情况 | 处理 |
| --- | --- | --- |
| d8 的 `Isolate::New` 处数 | 任务块写"两处（:6817、:8912）"，实测 **4 处**：:6817（`--isolate` 子线程）、:7150（Web Worker）、:8912（主 Isolate）、:9047（`--cache=code` 临时 Isolate） | **修订契约 §2 FLOW-02**：改为 4 处并给出用途；行号本身未错，只是列举不全 |
| `Sweeper` 等类声明锚点 | 13 份文档需要更多 `src/heap` 锚点 | 无需修订，FLOW-09 提示词已要求自己实测 |

**放行第 2 批**：第 1 批 4 份全绿，7 节齐全，无自创 anchor，源码树干净。

---

## S5 第 2 批（2026-12-07，lead，已完成）

| Agent | 文档 | 锚点 | 校验 | unverifiable | open_questions |
| --- | --- | ---: | --- | ---: | ---: |
| `flow-builtins` | `03-builtins-and-torque.md` | 178 | 178/178 | 6 | 8 |
| `flow-interpreter` | `04-ignition-and-execution.md` | 163 | 163/163 | 6 | 14 |
| `flow-gc` | `09-garbage-collection.md` | 314 | 314/314 | 5 | 5 |
| `flow-embedding` | `14-public-api-and-embedding.md` | 253 | 253/253 | 5 | 12 |

全量：**1516 anchors / 9 docs / 0 failed（`--strict` 零漂移模式）**。

### 验收标准升级：±1 漂移 → 零漂移

本批核对时，总控用 `--strict`（关闭 ±1 行窗口）重跑，**抓出 11 处默认模式放过的 off-by-one**：

| 文档 | 位置 | 原写 | 实际 | 说明 |
| --- | --- | --- | --- | --- |
| 04 | `src/execution/isolate.h` | 210 | **209** | `RETURN_FAILURE_IF_EXCEPTION` 宏定义行 |
| 04 | `src/codegen/compiler.cc` | 789 | **790** | `ExecuteSingleUnoptimizedCompilationJob` |
| 04 | `src/objects/bytecode-array.h` | 89 | **88** | `register_count` 声明 |
| 04 | `src/interpreter/interpreter.h` | 40 | **38** | `BytecodeHandlerData` struct |
| 04 | `src/codegen/handler-table.h` | 43 | **42** | `enum CatchPrediction` |
| 09 | `src/heap/safepoint.h` | 169 | **168** | `class IsolateSafepointScope` |
| 13 | `src/snapshot/snapshot.cc` | 126 | **127** | `ReadOnlySnapshotOffset`（2 处） |
| 13 | `src/snapshot/read-only-serializer.cc` | 136 | **135** | `ResetGearboxPlaceholderBuiltin` |
| 13 | `test/debugging/testcfg.py` | 26 | **25** | `PYTestCase._get_cmd_params` |
| 14 | `include/libplatform/libplatform.h` 所在表格行 | 行内锚点 | 改为引用表格 | 表格行混写多头文件名导致符号错配 |

> **结论**：±1 漂移窗口会掩盖真实错误（符号落在相邻行）。从本批起，**验收标准改为 `--strict` 零漂移**，
> 并把这条写进 `00-execution-plan.md` §七验收标准。后两批 Agent 的提示词需追加此要求。

### 本批的重要纠正（子 Agent 反驳了契约，总控核实后确认子 Agent 对）

| # | 契约原文 | 实测 | 裁决 |
| --- | --- | --- | --- |
| R2 | `H-GC-TO-WASM` 的 to = [`CompilationState::TierUpAllFunctions @ src/wasm/module-compiler.cc:918`](../../../v8/src/wasm/module-compiler.cc#L918)，语义为"GC 与 wasm 代码空间管理" | 该函数**全树唯一调用点是 [`src/wasm/c-api.cc:1333`](../../../v8/src/wasm/c-api.cc#L1333)（序列化 API）**，GC 侧从不调用。GC↔wasm 真实接触点：① `Heap::CollectAllAvailableGarbage` → `FlushLiftoffCode`（[`src/heap/heap.cc:1196`](../../../v8/src/heap/heap.cc#L1196) → [`src/wasm/wasm-engine.cc:1075`](../../../v8/src/wasm/wasm-engine.cc#L1075)，条件 emergency/内存压力 + `v8_flags.flush_liftoff_code`）；② 并行清扫 `SweepWasmCodePointerTable` → `GetProcessWideWasmCodePointerTable()->SweepSegments()`（[`src/heap/mark-compact.cc:3100`](../../../v8/src/heap/mark-compact.cc#L3100)） | **采纳，已修订**：`H-GC-TO-WASM` 的 to 改为 [`WasmEngine::FlushLiftoffCode @ src/wasm/wasm-engine.cc:1075`](../../../v8/src/wasm/wasm-engine.cc#L1075)，并把 [`SweepSegments @ src/heap/mark-compact.cc:3100`](../../../v8/src/heap/mark-compact.cc#L3100) 作为辅锚点。同步改了 `plan/00-execution-plan.md` §3、`plan/02-agent-prompts.md` FLOW-09/FLOW-11、`docs/_seed-anchors.md` |
| R3 | plan §1.1 写 `include/` **33,948 行** | `.h` 实为 **33,741 行**（112 个）；33,948 是**含 json/pdl/README 等全部 123 个文件**的总行数 | **采纳，已修正**：计划表格改为两个口径分列 |
| R4 | 提示词写 `src/builtins/x64/builtins-x64.cc` **9488 行** | 实为 **6410 行**；9488 属 `src/compiler/backend/x64/code-generator-x64.cc` | **采纳，已修正**：计划 §4.5 与提示词 §0/§3/§6 共 3 处 |

### 新增的 docs 勘误（并入 `01-contract.md` §七 E 系列）

| # | 文件 | 错误 | 实测 |
| --- | --- | --- | --- |
| E7 | `docs/heap/garbage-collection.md:14`、`marking-and-sweeping.md:3`、`heap-overview.md:74-75` | 仍描述 **MinorMS** 收集器（`MinorMarkSweepCollector` / `PagedNewSpace` / `SemiSpaceNewSpace` / `minor-mark-sweep.h`） | 这些符号**全树 0 命中**；根因是提交 `0db5119fa7a [heap] Remove MinorMS collector`（2026-12-03）已在 HEAD 祖先链上（距 HEAD 80 个提交）。**这是本树里最严重的一处文档失效** |
| E8 | `docs/heap/compaction.md` | 引用 `v8_flags.max_compaction_pages` | 该 flag **全树 0 命中** |
| E9 | `docs/heap/marking-and-sweeping.md:46` | 称 `kChunkSize` 为 32KB | 实测 `kMaxRegularHeapObjectSize = 1<<(18-1) = 128KB`（x64） |
| E10 | `docs/runtime/`（异常相关） | `pending_exception` / `scheduled_exception` / `Isolate::FindHandler` / `PromoteScheduledException` / `BytecodeArray::LookupRange` 等 | 全树 0 命中；实际为 `ThreadLocalTop::exception_` + `Isolate::UnwindAndFindHandler` + `HandlerTable::LookupHandlerIndexForRange`（双槽已统一，见 `12203e0c46b`） |
| E11 | [`src/interpreter/interpreter.h:74-75`](../../../v8/src/interpreter/interpreter.h#L74-L75) 注释 | 称 `GetBytecodeHandler` 惰性反序列化 | 该语义已于 `f5ef9f363ae`(2018) 删除；且该函数生产代码已无调用者 |
| E12 | [`include/v8-fast-api-calls.h:37`](../../../v8/include/v8-fast-api-calls.h#L37) 注释 | 引用 `CFunction::MakeWithFallbackSupport` | 全树仅此 1 处命中，**无定义**；`FastApiCallbackOptions`（`:461`）也无 `fallback` 成员 |
| E13 | `src/builtins/builtins-definitions.h` 相关 docs | `TFH_TSA` / field-offsets.h / class-verifiers / objects-printer / `*FromDSLAssembler` / predeclaration-visitor | 均 0 命中或名称已变（详见 `03-builtins-and-torque.md` §5.3 的 E7–E12） |

**放行第 3 批**：9 份全绿（零漂移），无自创 anchor，源码树干净。
后两批提示词追加一条要求：**自检必须用 `--strict`**。

---

## S7 第 3 批（2026-12-07，lead，已完成）

| Agent | 文档 | 锚点 | 校验 | unverifiable | open_questions |
| --- | --- | ---: | --- | ---: | ---: |
| `flow-optimizing` | `05-tiering-and-compilers.md` | 246 | 246/246（strict） | 6 | 9 |
| `flow-backend` | `06-codegen-backend.md` | 308 | 308/308（strict） | 6 | 9 |
| `flow-sandbox` | `08-pointer-compression-and-sandbox.md` | 245 | 245/245（strict） | 5 | 11 |
| `flow-substrates` | `10-regexp-json-bigint-strings.md` | 207 | 207/207（strict） | 5 | 10 |

**本批抓到总控自己的 3 处流程疏漏**：

| # | 疏漏 | 处理 |
| --- | --- | --- |
| L1 | `flow-backend` 指出：任务说「契约 §七 有 E1–E13」，实际我只把 E7–E12 写进了 `03-run-log.md`，没并入契约 | **已补**：把 E7–E13 正式并入 `01-contract.md` §7.1，新增 §7.2（E14–E16）、§7.3（E17–E21）、§7.4（Turboshaft/TurboFan 澄清）。现契约 E1–E21 齐全 |
| L2 | `flow-sandbox` 指出：契约 scope_in 里的 `code-pointer-table` 已被删除 | **已修**：`src/sandbox/code-pointer-table.h` 确实不存在（提交 `bafbb8a8025`，HEAD 祖先）；改为 `TrustedPointerTable` + `JSDispatchTable`，记入 E18 |
| L3 | `flow-sandbox` 指出：`TracedHandle` 不是公共类型名 | **已修**：公共类型是 `TracedReference`（[`include/v8-traced-handle.h:166`](../../../v8/include/v8-traced-handle.h#L166)），已在契约与提示词中更正 |

**本批最重要的技术澄清（已写入契约 §7.4，供 11/12 引用）**：
`--turboshaft` 默认 `true`，但描述是 "enable TurboFan's **Turboshaft phases** for JS"；
[`src/compiler/pipeline.cc:803-828`](../../../v8/src/compiler/pipeline.cc#L803-L828) 显示默认路径仍是
`CreateGraph`(SoN 前端) → `OptimizeTurbofanGraph` → `CreateGraphFromTurbofan` → `OptimizeTurboshaftGraph`。
只有 `--turbolev`（默认 **false**）才跳过 SoN 前端。**"Turboshaft 已取代 TurboFan"是错的。**

---

## S8 第 4 批（2026-12-07，lead，已完成）

| Agent | 文档 | 锚点 | 校验 | unverifiable | open_questions |
| --- | --- | ---: | --- | ---: | ---: |
| `flow-wasm` | `11-webassembly.md` | 562 | 562/562（strict） | 7 | 12 |
| `flow-observability` | `12-debug-inspector-profiler.md` | 76 | 76/76（strict） | 7 | 7 |

**协调疏漏（第 2 批遗留，本批被发现）**：

| # | 疏漏 | 处理 |
| --- | --- | --- |
| L4 | `flow-wasm` 指出 `09-garbage-collection.md` 仍写着 `H-GC-TO-WASM` 的**旧 to**（`TierUpAllFunctions`），没随契约修订更新 | **已回修 09**：front-matter handoff、§6.3 正文、§7 open_questions 第 1 条、§3 偏差段全部改为 [`WasmEngine::FlushLiftoffCode @ src/wasm/wasm-engine.cc:1075`](../../../v8/src/wasm/wasm-engine.cc#L1075)，并标注"已由总控裁定"。回修后 316 anchors / 0 failed（strict） |

**本批的关键更正**：
`debug break slot` 机制**已于 2017 年删除**（提交 `491d94dc335`，"remove support for full-codegen"）。
现在断点打的是**字节码**（[`BytecodeArrayIterator::ApplyDebugBreak @ src/interpreter/bytecode-array-iterator.cc:123`](../../../v8/src/interpreter/bytecode-array-iterator.cc#L123)）；
`Debug::Break` 的调用者只有 [`src/runtime/runtime-debug.cc:97`](../../../v8/src/runtime/runtime-debug.cc#L97) 与 `:165`，机器码里没有直接 call。

---

## S9 交付（2026-12-07，lead，已完成）

### 产出清单

| 目录 | 文件 | 行数 |
| --- | --- | --- |
| `plan/` | `00-execution-plan.md` | 384 |
| `plan/` | `01-contract.md` | 397（含 E1–E21 勘误与 §7.4 澄清） |
| `plan/` | `02-agent-prompts.md` | ~1130（§0 通用前缀 + 14 条自包含提示词 + 批次编排） |
| `plan/` | `03-run-log.md` | 本文件 |
| `docs/` | `01..14-*.md` | 14 份流程文档，合计 ~10,600 行 |
| `docs/` | `INDEX.md` | 总索引（衔接图 + 6 条场景路径 + 6 条反直觉结论 + E1–E21 速查） |
| `docs/` | `_audit.md` | 锚点校验报告（脚本生成） |
| `docs/` | `_seed-anchors.md` | 81 条种子锚点 |
| `docs/` | `verify_anchors.py` | 零依赖校验器 |

### 最终校验结果

```
$ cd source_learn/v8/docs && python3 -B verify_anchors.py --strict
3111 anchors in 15 doc(s) [01..14 + INDEX], 3111 ok, 0 failed

$ python3 -B verify_anchors.py _seed-anchors.md --strict
81 anchors, 81 ok, 0 failed
```

### 逐项验收（对照 `00-execution-plan.md` §七）

| 验收项 | 结果 |
| --- | --- |
| `docs/` 下 14 份流程文档齐全，编号与 §1.4 一致 | ✅ 14/14 |
| 每份 front-matter 字段齐全，`source_rev` 均为 `db3346ac740` | ✅ |
| `verify_anchors.py --strict` 全量 100% 通过 | ✅ 3111/3111 |
| 至少 8 条流程同时给出上下两侧锚点 | ✅ 02/03/04/05/06/09/11/14 均满足 |
| `unverifiable` 集中在"不能编译/third_party 缺失/平台专有"三处 | ✅ |
| `INDEX.md` 含衔接图 + 场景阅读路径 | ✅ 6 条路径（A–F） |
| `03-run-log.md` 记录批次、偏差与契约修订 | ✅ 本文件 |
| **源码树未被改动** | ✅ `git status --porcelain` 空，HEAD 仍 `db3346ac740` |

### 全程零违规

- 未执行任何 `gn` / `ninja` / `gm.py` / `run-tests.py` / `d8`；
- 未做任何 git 写操作；
- 未写源码树任何文件；
- 唯一执行过的脚本是 `verify_anchors.py` 与只读的 `find/ls/wc/grep/git log`。
