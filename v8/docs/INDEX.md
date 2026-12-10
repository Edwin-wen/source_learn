---
doc_id: INDEX
title: V8 源码探索 · 总索引
owner: lead
status: done
confidence: high
source_root: /home/edwin/SourceCode/v8
source_rev: db3346ac740
v8_version: 16.1.0
anchor_count: 3162
doc_count: 14
verified_strict: true
---

# V8 源码探索 · 总索引（INDEX.md）

> 源码根：`/home/edwin/SourceCode/v8`
> 版本：**V8 16.1.0**（`include/v8-version.h`，candidate）；HEAD `db3346ac740`（`main`，2026-12-02）
> 探索时间：2026-12-07　编排：1 总控 + 14 流程 Agent（4 批）
> **全部锚点经 `verify_anchors.py --strict`（零行漂移）校验：3162 条 / 0 失败。**

---

## 一、先读这一节：本树的三个硬约束

任何阅读本套文档的人都必须先知道这三件事，否则会误读结论。

| # | 约束 | 后果 |
| --- | --- | --- |
| 1 | **没有 `build/`、`buildtools/`、`out/`** | `gn gen` / `ninja` / `gm.py` / `run-tests.py` / `d8` **全都跑不了**。所有"运行时表现""性能数字"都不在本套文档的结论范围内，全部标为 `unverifiable` |
| 2 | **`third_party/` 不完整**：有 boringssl/googletest/wasm-api 等 19 个，**缺 icu、zlib**；`fast_float`、`dragonbox` 只有 `BUILD.gn` | ICU 国际化、浮点解析的第三方实现只能读 V8 侧调用代码，看不到实现 |
| 3 | **部分测试数据由 DEPS 拉取，本树没有**：`test262/` 只有 harness 无 `test/`；`wasm-js`、`wasm-spec-tests` 只有 `tests.tar.gz.sha1`；`mozilla/` 无用例目录 | 22 个测试套件里只有 17 个含实际用例；真实用例总数无法统计 |

反过来，本树有一个别处没有的**优势**：**完整 git 历史**（107,702 commits、47,195 tags、非 shallow）。
所以凡涉及"这个行为是什么时候变的"，用 `git log -S` / `git blame` 都能查到——本套文档里
大量"文档说 X、代码是 Y、变更来自提交 Z"的结论，都是靠这一点做出来的。

**并且：本树自带的 `docs/`（103 篇）有 21 处与代码不符**，已整理进 `plan/01-contract.md` §七（E1–E21）。
读 `docs/` 前请先看那张表，能省掉不少弯路。

---

## 二、14 条流程一览

| ID | 流程 | 文档 | 锚点 |
| --- | --- | --- | ---: |
| FLOW-01 | 解析：源码 → AST | [01-parsing-pipeline.md](01-parsing-pipeline.md) | 59 |
| FLOW-02 | 启动：d8 → Platform → Isolate → Context | [02-startup-and-isolate.md](02-startup-and-isolate.md) | 100 |
| FLOW-03 | Builtins：Torque / CSA / C++ / 汇编 | [03-builtins-and-torque.md](03-builtins-and-torque.md) | 178 |
| FLOW-04 | 编译与执行：Ignition + 调用栈 + 异常 | [04-ignition-and-execution.md](04-ignition-and-execution.md) | 163 |
| FLOW-05 | 分层优化：Sparkplug → Maglev → TurboFan/Turboshaft | [05-tiering-and-compilers.md](05-tiering-and-compilers.md) | 246 |
| FLOW-06 | 机器码后端：指令选择 → 寄存器分配 → 发射 | [06-codegen-backend.md](06-codegen-backend.md) | 308 |
| FLOW-07 | 对象模型：Map / Descriptor / Elements / IC | [07-objects-and-ic.md](07-objects-and-ic.md) | 131 |
| FLOW-08 | 内存布局与安全：指针压缩 / 沙箱 / 句柄 | [08-pointer-compression-and-sandbox.md](08-pointer-compression-and-sandbox.md) | 245 |
| FLOW-09 | 垃圾回收：Scavenge / Mark-Compact / 并发 | [09-garbage-collection.md](09-garbage-collection.md) | 316 |
| FLOW-10 | 内建子系统：RegExp / JSON / BigInt / 字符串 / 数字 | [10-regexp-json-bigint-strings.md](10-regexp-json-bigint-strings.md) | 207 |
| FLOW-11 | WebAssembly：解码 → Liftoff → TurboFan → 实例化 | [11-webassembly.md](11-webassembly.md) | 562 |
| FLOW-12 | 调试与观测：Debugger / Inspector / Profiler / Tracing | [12-debug-inspector-profiler.md](12-debug-inspector-profiler.md) | 76 |
| FLOW-13 | 测试体系、构建与快照 | [13-testing-build-snapshot.md](13-testing-build-snapshot.md) | 239 |
| FLOW-14 | 公共 API 与嵌入 | [14-public-api-and-embedding.md](14-public-api-and-embedding.md) | 251 |

各流程的入口 / 出口符号（每行一个锚点，便于机械校验）：

- **FLOW-01**
  - 入口：[`PreParser::PreParseProgram @ src/parsing/preparser.cc:64`](../../../v8/src/parsing/preparser.cc#L64)
  - 出口：[`FunctionLiteral @ src/ast/ast.h:2343`](../../../v8/src/ast/ast.h#L2343)
- **FLOW-02**
  - 入口：[`Shell::Main @ src/d8/d8.cc:8651`](../../../v8/src/d8/d8.cc#L8651)
  - 出口：[`Context::New @ src/api/api.cc:6868`](../../../v8/src/api/api.cc#L6868)
- **FLOW-03**
  - 入口：[`BUILTIN_LIST_BASE_TIER0 @ src/builtins/builtins-definitions.h:82`](../../../v8/src/builtins/builtins-definitions.h#L82)
  - 出口：[`Builtins::InitializeIsolateDataTables @ src/builtins/builtins.cc:448`](../../../v8/src/builtins/builtins.cc#L448)
- **FLOW-04**
  - 入口：[`BytecodeGenerator::GenerateBytecode @ src/interpreter/bytecode-generator.cc:1788`](../../../v8/src/interpreter/bytecode-generator.cc#L1788)
  - 出口：[`InterpreterCompilationJob::ExecuteJobImpl @ src/interpreter/interpreter.cc:172`](../../../v8/src/interpreter/interpreter.cc#L172)
- **FLOW-05**
  - 入口：[`TieringManager::OnInterruptTick @ src/execution/tiering-manager.cc:602`](../../../v8/src/execution/tiering-manager.cc#L602)
  - 出口：[`PipelineImpl::OptimizeTurbofanGraph @ src/compiler/pipeline.cc:1884`](../../../v8/src/compiler/pipeline.cc#L1884)
- **FLOW-06**
  - 入口：[`InstructionSelector @ src/compiler/backend/instruction-selector.h:403`](../../../v8/src/compiler/backend/instruction-selector.h#L403)
  - 出口：[`CodeGenerator::AssembleCode @ src/compiler/backend/code-generator.cc:232`](../../../v8/src/compiler/backend/code-generator.cc#L232)
- **FLOW-07**
  - 入口：[`Map::DeprecateTransitionTree @ src/objects/map.cc:707`](../../../v8/src/objects/map.cc#L707)
  - 出口：[`KeyedStoreIC::Store @ src/ic/ic.cc:3044`](../../../v8/src/ic/ic.cc#L3044)
- **FLOW-08**
  - 入口：[`Sandbox::Initialize @ src/sandbox/sandbox.cc:436`](../../../v8/src/sandbox/sandbox.cc#L436)
  - 出口：[`Sandbox::InitializeDefaultOncePerProcess @ src/sandbox/sandbox.cc:645`](../../../v8/src/sandbox/sandbox.cc#L645)
- **FLOW-09**
  - 入口：[`Heap::CollectGarbage @ src/heap/heap.cc:1339`](../../../v8/src/heap/heap.cc#L1339)
  - 出口：[`MarkCompactCollector::CollectGarbage @ src/heap/mark-compact.cc:525`](../../../v8/src/heap/mark-compact.cc#L525)
- **FLOW-10**
  - 入口：[`RegExpImpl::CompileIrregexpFromSource @ src/regexp/regexp.cc:1100`](../../../v8/src/regexp/regexp.cc#L1100)
  - 出口：[`StringToDouble @ src/numbers/conversions.cc:953`](../../../v8/src/numbers/conversions.cc#L953)
- **FLOW-11**
  - 入口：[`DecodeWasmModule @ src/wasm/module-decoder.cc:78`](../../../v8/src/wasm/module-decoder.cc#L78)
  - 出口：[`TriggerTierUp @ src/wasm/module-compiler.cc:1581`](../../../v8/src/wasm/module-compiler.cc#L1581)
- **FLOW-12**
  - 入口：[`Debug::Break @ src/debug/debug.cc:792`](../../../v8/src/debug/debug.cc#L792)
  - 出口：[`SamplingEventsProcessor::Run @ src/profiler/cpu-profiler.cc:308`](../../../v8/src/profiler/cpu-profiler.cc#L308)
- **FLOW-13**
  - 入口：[`StandardTestRunner @ tools/testrunner/standard_runner.py:69`](../../../v8/tools/testrunner/standard_runner.py#L69)
  - 出口：[`Snapshot::Create @ src/snapshot/snapshot.cc:406`](../../../v8/src/snapshot/snapshot.cc#L406)
- **FLOW-14**
  - 入口：[`Isolate::New @ src/api/api.cc:10305`](../../../v8/src/api/api.cc#L10305)
  - 出口：[`Script::Run @ src/api/api.cc:1997`](../../../v8/src/api/api.cc#L1997)

配套文件：

- `_seed-anchors.md` —— 规划期实测的 81 条种子锚点（19 个 handoff + 62 补充），写新文档时可直接复用
- `verify_anchors.py` —— 锚点机械校验器（零依赖）。`python3 -B verify_anchors.py --strict` 全量零漂移校验
- `../plan/00-execution-plan.md` / `01-contract.md` / `02-agent-prompts.md` / `03-run-log.md`

---

## 三、衔接图：14 条流程怎么咬合

```mermaid
flowchart TD
    SRC["JS / wasm 源"] --> F01["FLOW-01<br/>解析 → AST"]
    F01 -->|H-PARSE-TO-BYTEcode| F04["FLOW-04<br/>Ignition 字节码"]
    F01 -->|H-PARSE-TO-BUILTIN| F03["FLOW-03<br/>Builtins(Torque/CSA)"]

    F02["FLOW-02<br/>启动：d8→Isolate→Context"] -->|H-BOOT-TO-EXEC| F04
    F02 -->|H-BOOT-TO-BUILTINS| F03
    F02 -->|H-BOOT-TO-HEAP| F09["FLOW-09<br/>GC"]
    F02 -->|H-BOOT-TO-SANDBOX| F08["FLOW-08<br/>指针压缩/沙箱"]
    F02 -->|H-ISOLATE-TO-API| F14["FLOW-14<br/>公共 API"]

    F04 -->|H-EXEC-TO-TIERING| F05["FLOW-05<br/>分层优化"]
    F04 -->|H-EXEC-TO-DEBUG| F12["FLOW-12<br/>调试观测"]
    F04 -->|H-EXEC-TO-SUBSTRATES| F10["FLOW-10<br/>RegExp/JSON/BigInt"]

    F07["FLOW-07<br/>对象模型 + IC"] -->|H-IC-TO-TIERING| F05
    F07 -->|H-OBJECTS-TO-GC| F09
    F07 -->|H-OBJECTS-TO-SANDBOX| F08
    F07 -->|H-OBJECTS-TO-SUBSTRATES| F10

    F05 -->|H-TIERING-TO-BACKEND| F06["FLOW-06<br/>机器码后端"]
    F05 -->|H-TIERING-TO-DEBUG| F12
    F03 -->|H-BUILTINS-TO-BACKEND| F06
    F06 -->|H-BACKEND-TO-WASM| F11["FLOW-11<br/>WebAssembly"]
    F09 -->|H-GC-TO-WASM| F11

    F13["FLOW-13<br/>测试/构建/快照"] -.说明 builtins 何时编译与反序列化.-> F03
```

**读法**：实线是"数据/控制流真正穿过"，虚线是"概念依赖"。19 条 handoff 全部被下游文档引用过，
无自创、无遗漏（总控已机械核对）。

---

## 四、按场景阅读路径

### 路径 A：「我想懂 JS 为什么变快」——性能主线（推荐先读这条）

```
FLOW-02 启动（先知道 Isolate/Context 怎么来）
  → FLOW-07 对象模型与 IC（快的前提：Map + 内联缓存）
  → FLOW-04 Ignition（基线：字节码怎么来、怎么跑）
  → FLOW-05 分层优化（Sparkplug→Maglev→TurboFan/Turboshaft 什么时候切换）
  → FLOW-06 后端（最后怎么变成 x64 指令）
```

关键结论（都在对应文档里有锚点）：
- `--maglev` 默认 **true**（[`src/flags/flag-definitions.h:605`](../../../v8/src/flags/flag-definitions.h#L605)），Maglev 是默认启用的中间层；
- `--turboshaft` 默认 **true**，但它的描述是 "enable TurboFan's **Turboshaft phases** for JS"（`:1697`）——
  **Turboshaft 接管的是"图之后"，TurboFan 的 Sea-of-Nodes 前端仍在默认路径上**（[`pipeline.cc:807→812→817→824`](../../../v8/src/compiler/pipeline.cc#L807)）。
  `--turbolev` 才是"跳过 SoN 前端"的开关，它默认 **false**（`:1770`）；
- 所以"Turboshaft 已经取代 TurboFan"是错误的说法。详见 `05-tiering-and-compilers.md` §5.3 与
  `plan/01-contract.md` §7.4。

### 路径 B：「我想改 / 加一个 builtin」——动手主线

```
FLOW-03 Builtins（先搞清四种写法的差别与挑选标准）
  → FLOW-07 对象模型（改之前要知道对象/Map 约束）
  → FLOW-13 测试与构建（改完怎么验；注意本树无法编译）
```

必知：
- 四种写法是 **Torque(.tq) / TF_BUILTIN(CSA) / C++ BUILTIN / 平台汇编 Generate_*** ，
  对照表在 `03-builtins-and-torque.md` §5；
- `.tq` 是**构建期**由 torque 编译成 C++（CSA），生成物在 `out/<config>/gen/torque-generated/`
  ——**本树没有这个目录，属 unverifiable**；
- `Array.prototype.map` 的样板链路已打通：`src/builtins/array-map.tq:259` → 生成代码 → `TF_BUILTIN`。

### 路径 C：「我想查 GC 卡顿 / 内存涨」——排障主线

```
FLOW-09 GC（Scavenge vs Mark-Compact、哪段必须 STW、哪段并发）
  → FLOW-08 指针压缩与沙箱（对象为什么在 4GB cage 里、外部指针为什么间接）
  → FLOW-07 对象模型（什么写法会造垃圾：Map 退化成 dictionary、elements 降级）
```

必知：
- 本套文档**刻意不给任何毫秒数字**（无法运行），只给"哪些工作在并发线程、哪些必须在暂停内"；
- `GarbageCollectionReason` 共 29 个枚举值，已全部列在 `09-garbage-collection.md` §4 并标注生产者；
- 注意 `docs/heap/` 三篇还在描述**已被删除的 MinorMS 收集器**（E7），别被误导。

### 路径 D：「我要嵌入 V8（Node/自研 runtime）」——集成主线

```
FLOW-14 公共 API（include/ 的稳定面 vs 进阶面、句柄规则）
  → FLOW-02 启动（Isolate/Platform 的装配顺序）
  → FLOW-13 快照（为什么能跳过 builtins 编译；code cache 怎么用）
```

必知：
- 最小嵌入序列是 9 步，`14-public-api-and-embedding.md` §2.2 给了 **include/ 声明 + src/api/ 实现** 的双侧行号；
- `Local<T>` 不能跨 `HandleScope`；`Persistent` 需显式 `Reset`；`Eternal` 不需（由 EternalHandles 管）；
- 公共句柄类型是 `TracedReference`（**不是** `TracedHandle`，后者在本树不存在）。

### 路径 E：「我想跑 wasm 性能 / 改 wasm」——wasm 主线

```
FLOW-11 WebAssembly（Liftoff→Turboshaft 双层、共用基础设施 6 处）
  → FLOW-06 后端（wasm 和 JS 共用同一套指令选择/寄存器分配/发射）
  → FLOW-09 GC（wasm 的 trusted 空间与代码指针表）
```

必知：
- wasm 是 **Liftoff 先出码（快启）+ 热点再上 Turboshaft（快跑）**；
- 与 JS 共用 6 处基础设施（后端 4 路共用 `GenerateCodeFromTurboshaftGraph`、寄存器集合同源、
  代码空间、trusted 空间、trap handler、SafepointTableBuilder）；
- `DrumBrake` 解释器 `v8_enable_drumbrake` 默认 false，本树 `src/wasm/interpreter/` 默认不参与编译。

### 路径 F：「我要调试 / 做性能分析」——观测主线

```
FLOW-12 调试与观测（三范式：侵入机器码 / 定时中断 / 遍历堆）
  → FLOW-04 帧结构（栈回溯的共同基础）
  → FLOW-05 deopt（为什么优化帧上设断点会掉回解释器）
```

必知：
- **debug break slot 在 2017 年就删了**（提交 `491d94dc335`）。现在断点是在**字节码**上"打洞"
  （[`BytecodeArrayIterator::ApplyDebugBreak @ src/interpreter/bytecode-array-iterator.cc:123`](../../../v8/src/interpreter/bytecode-array-iterator.cc#L123)）；
- `Debug::Break` 的调用者只有 [`src/runtime/runtime-debug.cc:97`](../../../v8/src/runtime/runtime-debug.cc#L97) 与 `:165`，**机器码里没有直接 call**；
- 优化帧上设断点会触发 deopt（[`SBXCHECK(frame->is_unoptimized_js()) @ src/debug/debug.cc:808`](../../../v8/src/debug/debug.cc#L808) 是硬约束）。

---

## 五、跨流程的 6 条"反直觉"结论（建议读完再看代码）

这些是本轮探索里最容易被搞反、且都有一手锚点的点：

| # | 常见误解 | 实际情况 | 出处 |
| --- | --- | --- | --- |
| 1 | Turboshaft 已取代 TurboFan | Turboshaft 是 TurboFan 的**后半段**；SoN 前端仍在默认路径，`--turbolev`（默认 false）才跳过它 | `05` §5.3、契约 §7.4 |
| 2 | hidden class 是独立概念 | V8 代码里**没有 "hidden class" 这个词**（`grep -rin` 0 命中），它就是 `Map` | `07` 术语段 |
| 3 | 正则默认先解释、热点再编译 | **相反**：`--regexp-tier-up-ticks` 默认 0 → 首编即 native（单层流水线） | `10`、E14 |
| 4 | 断点靠机器码里的 debug break slot | 该机制 2017 年已删；现在改的是**字节码** | `12` §3.3 |
| 5 | 沙箱 guard region 是 32GB | 实测 **64GB**：[`kSandboxGuardRegionSize @ include/v8-internal.h:301`](../../../v8/include/v8-internal.h#L301) = 32GB + 32GB + 1；而 src/sandbox/sandbox.h 第 52 行类注释的 ASCII 图仍写 32GB（已过时） | `08`、E17 |
| 6 | Code Pointer Table 还在用 | 文件已删，改为 **Trusted Pointer Table** + `JSDispatchTable`（提交 `bafbb8a8025`） | `08`、E18 |

---

## 六、质量与校验

| 项 | 结果 |
| --- | --- |
| 流程文档 | **14 / 14** 齐全，编号与 `plan/00-execution-plan.md` §1.4 一致 |
| 锚点总数 | **3162**（不含 `_seed-anchors.md` 的 81 条种子） |
| 校验 | `python3 -B verify_anchors.py --strict` → **3162 ok / 0 failed（零行漂移）** |
| 独立抽样复核 | 总控另写脚本随机抽 280 条零漂移重验 → **0 失败** |
| 7 节骨架 | 14 / 14 全部齐 `## 1..## 7` |
| handoff | 19 个冻结 id 全部被引用；无自创、无遗漏 |
| 源码树 | `git status --porcelain` 全程为空（未改动一行） |
| 构建/运行 | **全程未执行**任何 gn/ninja/gm.py/run-tests.py/d8 |

### `unverifiable` 的三大类（各文档 front-matter 有完整清单）

1. **无法构建运行**：一切运行时行为、性能数字、flag 实际生效组合；
2. **third_party 缺失**：ICU（`intl-objects.cc`）、`fast_float`/`dragonbox`（浮点解析）、zlib；
3. **平台/构建专有**：`out/<config>/gen/torque-generated/`、`embedded.S`、目标架构的非 x64 汇编。

---

## 七、本树 `docs/` 的 21 处勘误（E1–E21）速查

完整表格在 `plan/01-contract.md` §七，此处只列最影响阅读的 8 条：

| # | 失效内容 | 真相 |
| --- | --- | --- |
| E7 | `docs/heap/` 三篇仍描述 MinorMS 收集器 | MinorMS 已于 `0db5119fa7a`（2026-12-03）移除，距 HEAD 仅 80 提交 |
| E14 | `docs/regexp/architecture.md` 称默认两层流水线 | 默认单层（首编即 native） |
| E1–E3 | `docs/parsing/lazy-parsing-and-preparser.md` 三个符号/机制不存在 | `MustEagerlyCompile`、`track_unresolved_variables_` 全树 0 命中 |
| E10 | `docs/runtime/` 的异常模型符号 | 实际 `ThreadLocalTop::exception_` + `UnwindAndFindHandler` |
| E17 | [`sandbox.h:52`](../../../v8/src/sandbox/sandbox.h#L52) 注释画 32GB guard | 实际 64GB |
| E18 | 多处引用 Code Pointer Table | 已换 Trusted Pointer Table |
| E19 | `docs/runtime/tiering.md` 三个符号/数值 | `interrupt_budget_for_maglev_`、`TieringState` 不存在；`kMaxOsrUrgency` 是 6 不是 7 |
| E20 | turboshaft 文档把 Turbolev 写成默认 | `--turbolev` 默认 false |

---

## 八、后续可以做的事

1. **补 14 流程之外的主题**（编号从 15 起）：`src/inspector/` 的 CDP 协议细节、`src/d8/` 的测试驱动能力、
   `experimental/`（446 文件 / 229,723 行，本轮明确不覆盖）、`src/torque/` 语言本身的语法。
2. **横向主题**（不属于任一流程）：V8 的所有编译期 flag 全景（1527 个 `DEFINE_*`）、
   `src/base/` 平台抽象、`src/zone/` 分配器、`src/handles/` 句柄体系。
3. **在有构建环境时**：把各文档里的 `unverifiable` 逐条转成实测（尤其 `--trace-turbo`、`--print-bytecode`、
   `--trace-gc` 的输出格式）。
