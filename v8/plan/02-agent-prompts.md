---
doc_id: PROMPTS
title: V8 源码探索 · 14 个子 Agent 提示词
owner: lead
status: frozen
confidence: high
source_root: /home/edwin/SourceCode/v8
source_rev: db3346ac740
v8_version: 16.1.0
frozen_at: 2026-12-07
---

# 14 个子 Agent 提示词（02-agent-prompts.md）

> 每条提示词都**自包含**：子 Agent 不共享本会话上下文，路径、规则、验收标准必须全部写进提示词。
> 使用方式：总控按批次把 **§0 通用前缀 + §N 任务块**拼成一次 `subagent` 调用。
> 提示词里出现的所有行号都是规划期实测值（见 `docs/_seed-anchors.md`），子 Agent 仍须二次实测。

---

## §0 通用前缀（每条提示词前面必须拼上这一段）

```text
你是 V8 源码探索项目的子 Agent，代号 {AGENT_NAME}，负责 {FLOW_ID}（{FLOW_TITLE}）。

## 环境事实（总控已实测，不要重复验证）
- 源码根：/home/edwin/SourceCode/v8（**只读**，禁止修改任何文件）
- 版本：include/v8-version.h = 16.1.0（V8_IS_CANDIDATE_VERSION 1）；
  git HEAD = db3346ac740，分支 main，2026-12-02，git describe = 3.29.86-88919-gdb3346ac740
- 历史完整（107,702 commits、47,195 tags，非 shallow）→ git log -S / git blame 可用
- 规模：src/ = 3,444 文件 / 1,896,145 行（.cc 1254 / .h 1800 / .tq 244）；src/ 下 49 个子目录
- 树完整性（**这条最重要**）：
  * 有：src/、test/、tools/、include/、docs/、agents/、bazel/、experimental/
  * **没有** build/、buildtools/、out/  → 所以 **gn gen / ninja / gm.py / run-tests.py / d8 全部跑不了**
  * third_party/ 只有 19 个子目录，**没有 icu、没有 zlib** → ICU/国际化相关只能读代码
- 仓库自带文档：docs/ 下 103 篇 md / 13,230 行，含 compiler/ heap/ wasm/ objects/ parsing/
  runtime/ codegen/ builtins/ interpreter/ snapshot/ regexp/ torque/ sandbox/ 子目录。
  **先查 docs/ 建立框架，再读 src/ 验证**；两者冲突时以 src/ 为准，并在正文注明冲突。
- 仓库自带 agent 资产：agents/skills/ 35 个技能，其中 v8-structure、v8-understanding、
  v8-turboshaft、torque、v8-testing 与本项目直接相关，**可以读它们作为导航**（但不要照抄结论）。

## 你的产出（唯一允许写的文件）
/home/edwin/SourceCode/source_learn/v8/docs/{DOC_FILE}

**只写这一个文件。** 禁止改 plan/ 下任何文件，禁止改别人的 docs，禁止改动源码仓库，
禁止 git checkout/commit/stash/clean/switch/worktree，禁止任何构建或执行。

## 契约（违反即打回）
1. 行号必须是你亲自 `grep -n` 出来的；符号名必须出现在该行 ±1 行内。
2. 禁止编造；查不到写进 open_questions，**不许用"应该/通常/一般来说"把不确定写成陈述**。
3. 禁止声称"编译过/跑过/测过/性能是 X"——本树无法构建运行。
4. 只允许使用契约里冻结的 anchor_id（见下），不得自创。
5. 架构范围：只写 x64（必要时一句话对照 arm64）。ia32/arm/mips64/ppc/riscv/s390/loong64 不展开。
6. 正文中文；代码标识符、路径、flag 保持原样不翻译。

## 文档格式（强制，从第一行开始）

---
doc_id: {FLOW_ID}
title: <中文标题>
owner: {AGENT_NAME}
status: done
confidence: high            # 关键结论依赖推断时改 medium，并在 open_questions 说明原因
source_root: /home/edwin/SourceCode/v8
source_rev: db3346ac740
v8_version: 16.1.0
scope_in:
  - "..."
scope_out:
  - "..."
entry_anchor: "符号 @ src/xxx.cc:123"
exit_anchor:  "符号 @ src/yyy.cc:456"
handoff:
  - peer: FLOW-0Y
    direction: out
    anchor_id: "H-XXX"
    from: "..."
    to:   "符号 @ src/zzz.cc:789"
unverifiable: ["无法编译运行验证（本树无 build/ 与 out/）", "..."]
open_questions: ["..."]
---

正文必须依次包含这 7 节，一节不能少：

## 1. 一句话总览
一段话说清从哪个符号进、到哪个符号出、中间跨了几层（层 = 解析/字节码/优化/后端/运行时/堆）。

## 2. 时序图
一个 mermaid 图（sequenceDiagram 或 flowchart），节点必须是**真实符号名**。
不允许"用户代码"这类空节点当主体；可以有一个"JS 源"作为起点。

## 3. 分阶段正文
按阶段分 ###。每阶段固定四段式：
- **做什么**：一段话
- **关键锚点**：bullet 列表，格式 `符号 @ 路径:行号`
- **为什么这么设计**：结合代码注释/提交历史/设计取舍，不要空泛
- **常见误解**：一条这条流程里最容易被人搞反的点

## 4. 锚点表
铁律格式，**至少 {MIN_ANCHORS} 条**：

| # | 符号 | 位置 | 说明 |
|---|------|------|------|
| 1 | `TieringManager::OnInterruptTick` | `src/execution/tiering-manager.cc:602` | 分层判定入口 |

规则：
- 行号必须实测；路径相对源码根，不带 ./ 前缀、不加 L 前缀
- {ANCHOR_MIX}

## 5. 多实现说明（V8 特有，必须有）
V8 里同一件事常有多份实现。**必须在本文写清：本文覆盖了哪几条、哪条不覆盖、为什么不覆盖。**
（例：builtins 有 Torque / CSA / C++ / 平台汇编四种；JS 执行有 Ignition / Sparkplug / Maglev /
TurboFan / Turboshaft 五级；正则解释器与 native code 两条路。）

## 6. 与其他流程的衔接
只允许用契约冻结的 anchor_id，逐个说明 from / to，并给 to 的实测行号：
{HANDOFFS}

## 7. open_questions
查不到的、本树没有的（ICU/build/out/平台 SDK）、需要运行时才能确认的，全列这里。

## 工作方法（照做）
1. 先 `grep -n` 定位，再按 offset 读片段。**不要整文件读**这些大文件：
   src/codegen/code-stub-assembler.cc (22060)、src/maglev/maglev-graph-builder.cc (18239)、
   src/wasm/interpreter/wasm-interpreter.cc (13738)、src/api/api.cc (12715)、
   src/maglev/maglev-ir.h (12658)、src/wasm/baseline/liftoff-compiler.cc (12070)、
   src/compiler/turboshaft/operations.h (11489)、src/compiler/backend/x64/code-generator-x64.cc (9488)、
   src/heap/heap.cc (7502)、src/execution/isolate.cc (8669)。
2. 规划期已实测的锚点见 source_learn/v8/docs/_seed-anchors.md，**能复用就复用**，别重找。
3. 写完自检（必须 0 失败）：
   cd /home/edwin/SourceCode/source_learn/v8/docs && python3 -B verify_anchors.py {DOC_FILE} --strict
   必须 0 失败。**注意 `--strict` 关闭 ±1 行漂移窗口**——第 2 批曾因此抓出 11 处 off-by-one，
   不要用不带 `--strict` 的宽松模式蒙混过关。
4. 版本相关结论用 `git -C /home/edwin/SourceCode/v8 log -S '<符号>'` 或 `git blame -L` 佐证，
   并注明"历史上曾是"。

## 回报格式（≤200 字，直接给总控）
文档路径 / 锚点条数 / 校验通过率 / unverifiable 条数 / open_questions 条数 / 与契约不符之处
```

---

## §1 FLOW-01 解析：源码 → AST

```text
{§0 通用前缀，AGENT_NAME=flow-parsing，FLOW_ID=FLOW-01，FLOW_TITLE=解析：源码 → AST，
 DOC_FILE=01-parsing-pipeline.md，MIN_ANCHORS=14}

## 任务：FLOW-01 解析链路

### 必答问题
1. 一行 JS 源码从 Scanner 到 FunctionLiteral，依次经过哪些符号？每一跳的输入输出是什么类型？
2. 惰性解析（preparser）在什么**判据**下决定不完整解析函数体？跳过的部分凭什么不改变作用域结论？
3. `Scope` / `DeclarationScope` 链是在哪一步建的？`Rewrite` 阶段改写了哪些 AST 节点（为什么必须有这一步）？
4. 后台解析（parse task）与主线程解析的边界在哪？哪些情况下不能后台解析？
5. 语法错误在什么阶段被抛出、复用什么异常通道？（与 FLOW-04 的 `Isolate::Throw` 交界）

### scope_in
src/parsing/（scanner.cc 1389 行、parser.cc、parser-base.h 7297 行、preparser.cc、preparser.h、
parse-info.h、rewriter.cc、ast-value-factory.h、scanner-character-streams 等）
src/ast/（ast.h 的 FunctionLiteral @ :2343、scopes.h、ast-value-factory、variables.h）
docs/parsing/ 6 篇（lazy-parsing-and-preparser.md 必读）

### scope_out
字节码生成（FLOW-04）；builtins 的 .tq/.js 如何被当脚本编译（FLOW-03）；正则/JSON 自己的解析器（FLOW-10）。

### 入口 / 出口
entry: PreParser::PreParseProgram @ src/parsing/preparser.cc:64
exit:  FunctionLiteral @ src/ast/ast.h:2343

### 种子锚点（已实测，可直接用）
| `Parser::ParseProgram` | `src/parsing/parser.cc:724` |
| `PreParser::PreParseProgram` | `src/parsing/preparser.cc:64` |
| `Scanner::Initialize` | `src/parsing/scanner.cc:246` |
| `FunctionLiteral` | `src/ast/ast.h:2343` |
| `Parser::ParseFunctionLiteral` | `src/parsing/parser.cc:2842` |
| `Parser::ParseFunction` | `src/parsing/parser.cc:1076` |
| `ParseInfo` | `src/parsing/parse-info.h:229` |
| `Parser` | `src/parsing/parser.h:134` |
| `ParserBase` | `src/parsing/parser-base.h:203` |
| `Scanner` | `src/parsing/scanner.h:283` |
| `Scope` | `src/ast/scopes.h:128` |
| `DeclarationScope` | `src/ast/scopes.h:1005` |
| `Rewriter::Rewrite` | `src/parsing/rewriter.cc:392` |

### handoff
- 出 → FLOW-04：H-PARSE-TO-BYTECODE（`BytecodeGenerator::GenerateBytecode` @ src/interpreter/bytecode-generator.cc:1788）
- 出 → FLOW-03：H-PARSE-TO-BUILTIN（`Compiler::GetSharedFunctionInfoForScript` @ src/codegen/compiler.cc:4439）

### 额外要求
- 锚点至少 14 条，其中**必须包含**：Scanner 层的 1 条 token 推进、preparser 的 1 条、
  parser 的 1 条函数字面量、Scope 构建的 1 条、Rewriter 的 1 条。
- 必须有一小节讲"`docs/parsing/lazy-parsing-and-preparser.md` 的描述与 src/ 是否一致"。
```

---

## §2 FLOW-02 启动：d8 → Platform → Isolate → Context

```text
{§0 通用前缀，AGENT_NAME=flow-boot，FLOW_ID=FLOW-02，FLOW_TITLE=进程启动：d8 → Platform → Isolate → Context，
 DOC_FILE=02-startup-and-isolate.md，MIN_ANCHORS=16}

## 任务：FLOW-02 启动链路

### 必答问题
1. `Shell::Main`（d8）里，flag 解析、Platform 创建、Isolate 创建、Context 创建、脚本执行的**先后顺序**
   与依赖是什么？`V8::InitializePlatform` 与 `V8::Initialize` 谁必须在谁之前、被什么约束？
2. `Isolate::New` → `Isolate::Allocate` → `Isolate::Init` 各自负责什么？`Isolate::Init` 内部
   "从快照反序列化"与"现场建堆（InitWithoutSnapshot）"的分叉点在哪一行？
3. `Genesis` 到底造了什么？`CreateRoots` / `InitializeGlobal` 的先后关系，以及为什么必须先有 roots。
4. `Heap::SetUp` 在启动链里的确切位置，它之前/之后分别不能做什么？
5. 一次 `d8 -e '1+1'` 从 `Shell::Main` 到真正执行，最少要经过哪些函数？（给出可验证的调用链）

### scope_in
src/d8/d8.cc（16179 行，重点 Shell::Main @ :8651 与 4 处 Isolate 创建 @ :6817 / :7150 / :8912 / :9047）
src/init/v8.cc（InitializePlatform @ :116、Initialize @ :201）
src/libplatform/（default-platform.cc 的 NewDefaultPlatform @ :49、worker-thread.cc @ :22）
src/api/api.cc（Isolate::New @ :10305、Context::New @ :6868）
src/execution/isolate.cc（Allocate @ :4717、Init @ :6149、InitWithoutSnapshot）
src/init/bootstrapper.cc（CreateEnvironment @ :353、CreateRoots @ :1240、InitializeGlobal @ :2052）
src/init/setup-isolate-full.cc / -deserialize.cc
src/heap/heap.cc（Heap::SetUp @ :5276）
docs/embed.md、docs/build.md

### scope_out
snapshot 的序列化格式细节（FLOW-13）；builtins 的生成细节（FLOW-03）；GC 内部（FLOW-09）。

### 入口 / 出口
entry: int Shell::Main @ src/d8/d8.cc:8651
exit:  Context::New @ src/api/api.cc:6868

### 种子锚点（已实测）
| `Shell::Main` | `src/d8/d8.cc:8651` |
| `V8::InitializePlatform` | `src/init/v8.cc:116` |
| `V8::Initialize` | `src/init/v8.cc:201` |
| `NewDefaultPlatform` | `src/libplatform/default-platform.cc:49` |
| `WorkerThread::Run` | `src/libplatform/worker-thread.cc:22` |
| `Isolate::New` | `src/api/api.cc:10305` |
| `Isolate::Allocate` | `src/execution/isolate.cc:4717` |
| `Isolate::Init` | `src/execution/isolate.cc:6149` |
| `Heap::SetUp` | `src/heap/heap.cc:5276` |
| `SetupIsolateDelegate::SetupHeap` | `src/init/setup-isolate-full.cc:14` |
| `SetupIsolateDelegate::SetupBuiltins` | `src/init/setup-isolate-full.cc:23` |
| `Snapshot::Initialize` | `src/snapshot/snapshot.cc:180` |
| `Sandbox::Initialize` | `src/sandbox/sandbox.cc:436` |
| `Sandbox::InitializeDefaultOncePerProcess` | `src/sandbox/sandbox.cc:645` |
| `Bootstrapper::CreateEnvironment` | `src/init/bootstrapper.cc:353` |
| `Genesis::CreateRoots` | `src/init/bootstrapper.cc:1240` |
| `Genesis::InitializeGlobal` | `src/init/bootstrapper.cc:2052` |
| `Context::New` | `src/api/api.cc:6868` |

### handoff
- 出 → FLOW-04：H-BOOT-TO-EXEC（`ScriptCompiler::Compile` @ src/api/api.cc:2701）
- 出 → FLOW-03：H-BOOT-TO-BUILTINS（`SetupIsolateDelegate::SetupBuiltins` @ src/init/setup-isolate-full.cc:23）
- 出 → FLOW-09：H-BOOT-TO-HEAP（`Heap::SetUp` @ src/heap/heap.cc:5276）
- 出 → FLOW-08：H-BOOT-TO-SANDBOX（`Sandbox::Initialize` @ src/sandbox/sandbox.cc:436）
- 出 → FLOW-14：H-ISOLATE-TO-API（`Isolate::New` @ src/api/api.cc:10305）

### 额外要求
- 必须画一张"进程级"时序图（Platform / Isolate / Heap / Context 四方），节点用真实符号。
- 必须有一节讲 `d8` 的多 Isolate 路径（d8.cc 里有 **4 处** `Isolate::New`：
  :6817 `--isolate` 子线程、:7150 Web Worker、:8912 主 Isolate、:9047 `--cache=code` 临时 Isolate，
  行号已由第 1 批实测校正），说明它们分别是干什么的。
- 必须列出启动链上**依赖快照**与**不依赖快照**的两套路径。
```

---

## §3 FLOW-03 Builtins：Torque / CSA / C++ / 汇编

```text
{§0 通用前缀，AGENT_NAME=flow-builtins，FLOW_ID=FLOW-03，FLOW_TITLE=Builtins：Torque/CSA/C++/汇编，
 DOC_FILE=03-builtins-and-torque.md，MIN_ANCHORS=16}

## 任务：FLOW-03 Builtins 生成与注册

### 必答问题
1. `src/builtins/builtins-definitions.h` 的宏族（`BUILTIN_LIST_BASE_TIER0` / `BUILTIN_LIST` /
   `BUILTIN_LIST_FROM_TORQUE` / `BUILTIN_LIST_BYTECODE_HANDLERS` …）各自喂给谁？为什么用宏而不是注册表？
2. `.tq` 文件到可执行代码是**构建期**还是**运行期**完成？链路是 torque 编译器 → CSA C++ → 再编译，
   中间产物在哪个目录（构建后才存在）？
3. `TF_BUILTIN`（CSA）、C++ `BUILTIN`、平台汇编 `Generate_*`、Torque builtin 四者的差别是什么？
   能不能互换？各自由谁编译、能否被优化器内联？
4. 选 3 个样板打通：`Array.prototype.map`（Torque：找到 .tq 与生成的 builtin 名）、
   一个 `TF_BUILTIN`（例如 array 或 string 相关）、一个 `Generate_*`（x64）。
5. builtins 在启动时什么时候被"编译"？有快照时怎么跳过？（与 FLOW-13 交界）

### scope_in
src/builtins/builtins-definitions.h（2143 行，重点 :82 BUILTIN_LIST_BASE_TIER0、:2044 BUILTIN_LIST、
:16 BUILTIN_LIST_FROM_TORQUE）
src/builtins/*.tq（157 个）、src/builtins/*.cc（74 个，含 TF_BUILTIN 与 C++ builtin）、
src/builtins/x64/builtins-x64.cc（6410 行）
src/torque/（60 文件：torque.cc 的 main @ :104、implementation-visitor.h:449、csa-generator.h:14、
cc-generator、ast、cfg）
src/codegen/code-stub-assembler.h:71 / .cc（22060 行，只按需读片段）
src/builtins/builtins.cc（InitializeIsolateDataTables @ :448）
docs/builtins/（architecture.md、torque-tutorial.md）、docs/codegen/csa-tutorial.md、docs/torque/
agents/skills/torque/SKILL.md（**建议先读**）

### scope_out
后端的指令选择/寄存器分配（FLOW-06）；runtime 函数实现（本流程只讲"何时调 runtime"）；
内置对象的方法语义（那些归 ECMAScript，不在源码探索范围）。

### 入口 / 出口
entry: BUILTIN_LIST_BASE_TIER0 @ src/builtins/builtins-definitions.h:82
exit:  Builtins::InitializeIsolateDataTables @ src/builtins/builtins.cc:448

### 种子锚点（已实测）
| `BUILTIN_LIST_BASE_TIER0` | `src/builtins/builtins-definitions.h:82` |
| `BUILTIN_LIST` | `src/builtins/builtins-definitions.h:2044` |
| `BUILTIN_LIST_FROM_TORQUE` | `src/builtins/builtins-definitions.h:16` |
| `Builtins::InitializeIsolateDataTables` | `src/builtins/builtins.cc:448` |
| `Builtins::TearDown` | `src/builtins/builtins.cc:172` |
| `Builtins::Generate_InterpreterEntryTrampoline` | `src/builtins/x64/builtins-x64.cc:1208` |
| `CodeStubAssembler` | `src/codegen/code-stub-assembler.h:71` |
| `CodeStubAssembler::HandleBreakOnNode` | `src/codegen/code-stub-assembler.cc:97` |
| `ImplementationVisitor` | `src/torque/implementation-visitor.h:449` |
| `CSAGenerator` | `src/torque/csa-generator.h:14` |
| `int main`（torque） | `src/torque/torque.cc:104` |
| `SetupIsolateDelegate::SetupBuiltins` | `src/init/setup-isolate-full.cc:23` |

### handoff
- 入 ← FLOW-02：H-BOOT-TO-BUILTINS
- 入 ← FLOW-01：H-PARSE-TO-BUILTIN
- 出 → FLOW-06：H-BUILTINS-TO-BACKEND（`CodeStubAssembler` @ src/codegen/code-stub-assembler.h:71）

### 额外要求
- 第 5 节"多实现说明"必须做成**四列对照表**：Torque / TF_BUILTIN(CSA) / C++ BUILTIN / 平台汇编，
  对照维度：源文件扩展名、编译时机、能否内联、能否进快照、典型例子、调试难度。
- 必须明确写出：`src/gen/` 下的 4 个目录是什么（**先自己去看**），以及生成产物在构建树里的位置
  （`out/<config>/gen/torque-generated/`）——这条是**构建产物，标 unverifiable**。
- 必须说明为什么"改一个 .tq 需要重新跑 torque"，并指出 torque 编译器在 BUILD.gn 里的位置。
```

---

## §4 FLOW-04 编译与执行：Ignition + 调用栈 + 异常

```text
{§0 通用前缀，AGENT_NAME=flow-interpreter，FLOW_ID=FLOW-04，
 FLOW_TITLE=编译与执行：Ignition + 调用栈 + 异常，DOC_FILE=04-ignition-and-execution.md，MIN_ANCHORS=16}

## 任务：FLOW-04 字节码生成与解释执行

### 必答问题
1. `SharedFunctionInfo` 在"函数已定义但从未执行"时缺什么？第一次调用时谁触发 `CompileLazy`？
   编译产物（BytecodeArray）存在哪、怎么缓存？
2. `BytecodeGenerator::GenerateBytecode` 的结构：register 分配、`BytecodeArrayBuilder`、
   `BytecodeArrayWriter` 各管什么？为什么字节码设计成 register-based 而非 stack-based？
3. `InterpreterEntryTrampoline` 为什么必须存在（为什么不能直接 jump 到字节码首地址）？
   dispatch table 在哪建、怎么被使用？
4. 一次 JS 调用在 `Execution::Call` 之后，帧是怎么压的？`JavaScriptFrame` 与 `StandardFrame`
   的关系是什么，栈回溯靠什么 walked？
5. 异常：`Isolate::Throw` 之后到 `v8::TryCatch` 捕获，中间经过哪些符号？为什么要有
   "pending exception + 返回 sentinel"这套约定？
6. microtask 在什么时机被 drain？与 `Execution::Call` 的边界在哪？

### scope_in
src/codegen/compiler.cc（Compile @ :3245、CompileOptimized @ :3491、GetSharedFunctionInfoForScript @ :4439）
src/interpreter/（bytecode-generator.cc 9622 行：GenerateBytecode @ :1788、GenerateBytecodeBody @ :1842；
interpreter.cc：Interpreter::Initialize @ :334、InterpreterCompilationJob::ExecuteJobImpl @ :172；
interpreter-generator.cc 3703 行；bytecode-array-builder.cc；bytecode-array-writer.cc）
src/builtins/x64/builtins-x64.cc（Generate_InterpreterEntryTrampoline @ :1208）
src/execution/（execution.cc 737 行：Execution::Call @ :587；frames.cc 4662 行：
JavaScriptFrame::GetFunctions @ :2628；microtask-queue.cc 437 行：RunMicrotasks @ :234、
PerformCheckpointInternal @ :142；stack-guard.cc）
src/execution/isolate.cc（Throw @ :2776、ThrowAt @ :2577）
src/api/api.cc（TryCatch::TryCatch @ :3007）
src/objects/bytecode-array.h:26、shared-function-info.h:269
docs/interpreter/interpreter-ignition.md、docs/runtime/（function-architecture.md、exception-handling.md、
stack-walking.md 必读）、docs/parsing/hole-checks-bytecode.md

### scope_out
优化编译器（FLOW-05，只提一处"分层入口"）；调试器协议（FLOW-12，只提断点设置的前提）；
builtins 的生成方式（FLOW-03，只引用其结论）。

### 入口 / 出口
entry: BytecodeGenerator::GenerateBytecode @ src/interpreter/bytecode-generator.cc:1788
exit:  InterpreterCompilationJob::ExecuteJobImpl @ src/interpreter/interpreter.cc:172

### 种子锚点（已实测）
| `BytecodeGenerator::GenerateBytecode` | `src/interpreter/bytecode-generator.cc:1788` |
| `BytecodeGenerator::GenerateBytecodeBody` | `src/interpreter/bytecode-generator.cc:1842` |
| `Interpreter::Initialize` | `src/interpreter/interpreter.cc:334` |
| `InterpreterCompilationJob::ExecuteJobImpl` | `src/interpreter/interpreter.cc:172` |
| `BytecodeArrayBuilder` | `src/interpreter/bytecode-array-builder.h:39` |
| `Builtins::Generate_InterpreterEntryTrampoline` | `src/builtins/x64/builtins-x64.cc:1208` |
| `Compiler::Compile` | `src/codegen/compiler.cc:3245` |
| `Compiler::CompileOptimized` | `src/codegen/compiler.cc:3491` |
| `Compiler::GetSharedFunctionInfoForScript` | `src/codegen/compiler.cc:4439` |
| `Runtime_CompileLazy` | `src/runtime/runtime-compiler.cc:228` |
| `Execution::Call` | `src/execution/execution.cc:587` |
| `JavaScriptFrame::GetFunctions` | `src/execution/frames.cc:2628` |
| `MicrotaskQueue::RunMicrotasks` | `src/execution/microtask-queue.cc:234` |
| `MicrotaskQueue::PerformCheckpointInternal` | `src/execution/microtask-queue.cc:142` |
| `Isolate::Throw` | `src/execution/isolate.cc:2776` |
| `Isolate::ThrowAt` | `src/execution/isolate.cc:2577` |
| `TryCatch::TryCatch` | `src/api/api.cc:3007` |
| `SharedFunctionInfo` | `src/objects/shared-function-info.h:269` |
| `BytecodeArray` | `src/objects/bytecode-array.h:26` |

### handoff
- 入 ← FLOW-01：H-PARSE-TO-BYTECODE
- 入 ← FLOW-02：H-BOOT-TO-EXEC
- 出 → FLOW-05：H-EXEC-TO-TIERING（`TieringManager::OnInterruptTick` @ src/execution/tiering-manager.cc:602）
- 出 → FLOW-12：H-EXEC-TO-DEBUG（`JavaScriptFrame::GetFunctions` @ src/execution/frames.cc:2628）
- 出 → FLOW-10：H-EXEC-TO-SUBSTRATES（`Runtime_StringAdd` @ src/runtime/runtime-strings.cc:158）

### 额外要求
- 必须给出一个**具体字节码例子**：自己挑一个极小的 JS（如 `function f(a){return a+1}`），
  在**不改仓库**的前提下，从 `bytecode-generator.cc` 的对应分支推断会生成哪些字节码，
  并明确标注"这是从生成器代码推断，非实际 dump（无法运行 d8）"。
- 必须解释 `InterpreterEntryTrampoline` 与 `Interpreter::GetBytecodeHandler` / `SetBytecodeHandler` 的关系。
- 异常小节必须画一张"pending exception 在帧间传播"的流程图。
```

---

## §5 FLOW-05 分层优化：Sparkplug → Maglev → TurboFan/Turboshaft

```text
{§0 通用前缀，AGENT_NAME=flow-optimizing，FLOW_ID=FLOW-05，
 FLOW_TITLE=分层优化：Sparkplug → Maglev → TurboFan/Turboshaft，DOC_FILE=05-tiering-and-compilers.md，
 MIN_ANCHORS=18}

## 任务：FLOW-05 分层与优化编译器

### 必答问题
1. interrupt budget 是什么、谁减、减到 0 之后调谁？`TieringManager::OnInterruptTick` 里
   "继续解释 / Sparkplug / Maglev / TurboFan"的决策表在代码里长什么样？
2. Sparkplug（baseline）为什么能做到"几乎不优化、但明显更快"？它的输入是什么？
3. Maglev 的图（`maglev-ir.h` 12658 行）与 TurboFan 的图是什么关系？Maglev 的代码生成
   （`MaglevCodeGenerator::Generate`）复用了后端的哪部分？
4. TurboFan 的 `PipelineImpl::CreateGraph` 与 `PipelineImpl::OptimizeTurbofanGraph` 之间发生了什么？
5. Turboshaft 与 TurboFan 是替代还是并存？在 `src/compiler/turboshaft/` 里，reducer 体系
   （`operations.h` 11489 行、`reducer-traits.h`）解决什么问题？为什么后来要重做一层 IR？
6. 去优化：什么情况下会 deopt？`Deoptimizer::DeoptimizeFunction` 之后函数的层级回到哪？
   `Deoptimizer::DoComputeOutputFrames` 干了什么？
7. 后台编译与并发：编译任务在哪些线程跑、结果如何合并回主线程？

### scope_in
src/execution/tiering-manager.cc（OnInterruptTick @ :602、Optimize @ :145、
MarkForMaglevOptimization @ :152、MarkForTurboFanOptimization @ :161、InterruptBudgetFor）
src/baseline/（30 文件：baseline-compiler.cc GenerateCode @ :333、baseline.cc、baseline-batch-compiler.cc）
src/maglev/（100 文件 / 121156 行：maglev-compiler.cc Compile @ :90、maglev-graph-builder.cc 18239 行、
maglev-code-generator.cc Generate @ :1829、maglev-ir.h 12658 行）
src/compiler/（504 文件 / 356583 行：pipeline.cc CreateGraph @ :1850、OptimizeTurbofanGraph @ :1884；
turboshaft/ 189 文件：operations.h、pipelines.cc、reducer-traits.h）
src/deoptimizer/（25 文件：deoptimizer.cc DeoptimizeFunction @ :527、DeoptimizeAll @ :507、
DoComputeOutputFrames @ :1718）
docs/compiler/（why-cfg.md、concurrency-and-background-compilation.md、maglev/、sparkplug/、
turbofan/compiler-turbofan.md、turboshaft/ 4 篇 **必读**）、docs/runtime/tiering.md、
docs/runtime/deoptimization.md
agents/skills/v8-turboshaft/SKILL.md（建议读）

### scope_out
后端的指令选择/寄存器分配/发射（FLOW-06，只提交界）；IC 的反馈收集（FLOW-07，只引用其结论）；
wasm 的分层（FLOW-11）。

### 入口 / 出口
entry: TieringManager::OnInterruptTick @ src/execution/tiering-manager.cc:602
exit:  PipelineImpl::OptimizeTurbofanGraph @ src/compiler/pipeline.cc:1884

### 种子锚点（已实测）
| `TieringManager::OnInterruptTick` | `src/execution/tiering-manager.cc:602` |
| `TieringManager::Optimize` | `src/execution/tiering-manager.cc:145` |
| `TieringManager::MarkForMaglevOptimization` | `src/execution/tiering-manager.cc:152` |
| `TieringManager::MarkForTurboFanOptimization` | `src/execution/tiering-manager.cc:161` |
| `Runtime_CompileLazy` | `src/runtime/runtime-compiler.cc:228` |
| `BaselineCompiler::GenerateCode` | `src/baseline/baseline-compiler.cc:333` |
| `MaglevCompiler::Compile` | `src/maglev/maglev-compiler.cc:90` |
| `MaglevCodeGenerator::Generate` | `src/maglev/maglev-code-generator.cc:1829` |
| `MaglevGraphBuilder` | `src/maglev/maglev-graph-builder.h:102` |
| `PipelineImpl::CreateGraph` | `src/compiler/pipeline.cc:1850` |
| `PipelineImpl::OptimizeTurbofanGraph` | `src/compiler/pipeline.cc:1884` |
| `Pipeline` | `src/compiler/pipeline.h:70` |
| `Deoptimizer::DeoptimizeFunction` | `src/deoptimizer/deoptimizer.cc:527` |
| `Deoptimizer::DeoptimizeAll` | `src/deoptimizer/deoptimizer.cc:507` |
| `Deoptimizer::DoComputeOutputFrames` | `src/deoptimizer/deoptimizer.cc:1718` |
| `FeedbackVector` | `src/objects/feedback-vector.h:306` |
| `Compiler::CompileOptimized` | `src/codegen/compiler.cc:3491` |

### handoff
- 入 ← FLOW-04：H-EXEC-TO-TIERING
- 入 ← FLOW-07：H-IC-TO-TIERING（`FeedbackVector` @ src/objects/feedback-vector.h:306）
- 出 → FLOW-06：H-TIERING-TO-BACKEND（`CodeGenerator::AssembleCode` @ src/compiler/backend/code-generator.cc:232）
- 出 → FLOW-12：H-TIERING-TO-DEBUG（`Deoptimizer::DoComputeOutputFrames` @ src/deoptimizer/deoptimizer.cc:1718）

### 额外要求
- 必须画一张**层级图**：Ignition → Sparkplug → Maglev → TurboFan/Turboshaft，标出每级的
  "触发信号符号"与"产出类型"，并标出 deopt 的回退箭头。
- 第 5 节必须说清"TurboFan 与 Turboshaft 当前各自负责哪些编译任务"（flag 层面也写，如
  `--turboshaft`、`--maglev`），并明确**哪些结论无法在本树验证**。
- 禁止给性能数字；只能说"代码里的设计意图"。
```

---

## §6 FLOW-06 机器码后端：指令选择 → 寄存器分配 → 发射

```text
{§0 通用前缀，AGENT_NAME=flow-backend，FLOW_ID=FLOW-06，
 FLOW_TITLE=机器码后端：指令选择 → 寄存器分配 → 发射，DOC_FILE=06-codegen-backend.md，MIN_ANCHORS=15}

## 任务：FLOW-06 代码生成后端

### 必答问题
1. 从优化图到机器码，中间的 `InstructionSequence` / `Instruction` / `InstructionOperand` 是什么？
   为什么需要这一层而不是直接从图发射？
2. `InstructionSelector` 如何把图节点映射到指令？为什么它必须在寄存器分配之前？
3. `RegisterAllocator`（register-allocator.h:1349）的寄存器分配算法是什么（线性扫描？图着色？），
   溢出（spill）怎么处理？
4. `CodeGenerator::AssembleCode` 与 `src/compiler/backend/x64/code-generator-x64.cc`（9488 行）
   分工是什么？macro assembler 在这条链的哪一端？
5. safepoint 表、source position 表、handler table 分别给谁用？（分别连到 GC、调试、异常）
6. `CodeStubAssembler` 生成的 builtins 走的是同一条后端吗？差别在哪？

### scope_in
src/compiler/backend/（instruction-selector.h:403 / .cc 4944 行、instruction-scheduler、
register-allocator.h:1349 / .cc 5023 行、code-generator.h / .cc 的 AssembleCode @ :232、
x64/code-generator-x64.cc 9488 行、instruction.h、instruction-sequence.h、safepoint-table）
src/codegen/（assembler.h / assembler-x64.cc、macro-assembler-x64.cc、source-position-table、
handler-table、safepoint-table 的**定义侧**）
docs/codegen/assembler-architecture.md、docs/compiler/turbofan/、docs/runtime/stack-walking.md

### scope_out
优化图的构造与 reducer（FLOW-05）；对象语义（FLOW-07）；wasm 专用后端路径（FLOW-11 只提交界）。

### 入口 / 出口
entry: InstructionSelector @ src/compiler/backend/instruction-selector.h:403
exit:  CodeGenerator::AssembleCode @ src/compiler/backend/code-generator.cc:232

### 种子锚点（已实测）
| `InstructionSelector` | `src/compiler/backend/instruction-selector.h:403` |
| `RegisterAllocator` | `src/compiler/backend/register-allocator.h:1349` |
| `CodeGenerator::AssembleCode` | `src/compiler/backend/code-generator.cc:232` |
| `PipelineImpl::CreateGraph` | `src/compiler/pipeline.cc:1850` |
| `PipelineImpl::OptimizeTurbofanGraph` | `src/compiler/pipeline.cc:1884` |
| `CodeStubAssembler` | `src/codegen/code-stub-assembler.h:71` |
| `MaglevCodeGenerator::Generate` | `src/maglev/maglev-code-generator.cc:1829` |
| `Deoptimizer::DoComputeOutputFrames` | `src/deoptimizer/deoptimizer.cc:1718` |
| `JavaScriptFrame::GetFunctions` | `src/execution/frames.cc:2628` |

### handoff
- 入 ← FLOW-05：H-TIERING-TO-BACKEND
- 入 ← FLOW-03：H-BUILTINS-TO-BACKEND
- 出 → FLOW-11：H-BACKEND-TO-WASM（`WasmCompilationUnit::ExecuteCompilation` @ src/wasm/function-compiler.cc:28）

### 额外要求
- 必须自己 `grep -n` 找到并引用：`InstructionSequence` 的类声明、`InstructionSelector::SelectInstructions`
  或等价的入口、寄存器分配的主循环、`Assembler`/`MacroAssembler` 的 x64 实现入口。**这四个不在种子表里，
  必须自己找，且必须实测行号。**
- 锚点表至少 15 条，其中 **x64 专属不少于 3 条**（写 `(x64)` 后缀）。
- 必须画一张"图 → 指令序列 → 分配后指令序列 → 机器码字节"的转换图，标出每步的数据结构。
- 必须有一节讲"为什么这些元数据表（safepoint/source position/handler）必须和代码一起产出"。
```

---

## §7 FLOW-07 对象模型：Map / Descriptor / Elements / IC

```text
{§0 通用前缀，AGENT_NAME=flow-objects，FLOW_ID=FLOW-07，
 FLOW_TITLE=对象模型：Map / Descriptor / Elements / IC，DOC_FILE=07-objects-and-ic.md，MIN_ANCHORS=18}

## 任务：FLOW-07 对象模型与内联缓存

### 必答问题
1. `obj.x = 1` 第一次执行与第十次执行分别走哪条路径？把两条路径的符号链都写出来。
2. Map 的 transition tree：什么时候新建 Map、什么时候复用、什么时候退化成 dictionary mode？
   `Map::DeprecateTransitionTree` 是被什么触发的？
3. `LookupIterator` 的状态机有哪些状态？为什么需要一个迭代器而不是递归查找？
4. Elements 有哪些种类（packed/holey × smi/double/object × dictionary）？转换规则在哪实现？
5. IC：LoadIC/StoreIC/KeyedStoreIC 的 `UpdateCaches` 做了什么？monomorphic → polymorphic →
   megamorphic 的判据是什么？handler 是什么、怎么被调用？
6. 反馈向量（`FeedbackVector`）如何被写入、被谁消费？（连到 FLOW-05 的分层）

### scope_in
src/objects/（445 文件 / 168404 行：map.cc 2764 行 DeprecateTransitionTree @ :707、
ConnectTransition @ :1649、CopyReplaceDescriptors @ :1680；descriptor-array.h:108；
lookup.cc 1710 行 Next @ :79 / lookup-inl.h:27；objects.cc GetProperty @ :1332 / SetProperty @ :2389；
elements.cc 6102 行 ElementsAccessorBase @ :665；transitions.cc / transitions.h；
feedback-vector.h:306 / .cc；property.h、field-index.h、keys.h）
src/ic/（23 文件 / 17762 行：ic.cc 4737 行 UpdateCaches @ :1013、KeyedStoreIC::Store @ :3044、
StoreIC::UpdateCaches @ :2391、KeyedLoadIC::UpdateLoadElement @ :1527；handler-configuration；
ic-inl.h）
docs/objects/（fields-and-elements.md、descriptor-and-transition-arrays.md、lookup-iterator.md、
strings.md、holes-and-sentinels.md **全读**）、docs/runtime/hidden-classes-and-ics.md、
docs/runtime/hidden-classes-tutorial.md、docs/heap/objects-and-maps.md

### scope_out
GC 如何搬运这些对象（FLOW-09）；指针压缩/沙箱（FLOW-08）；字符串算法（FLOW-10）。

### 入口 / 出口
entry: Map::DeprecateTransitionTree @ src/objects/map.cc:707
exit:  KeyedStoreIC::Store @ src/ic/ic.cc:3044

### 种子锚点（已实测）
| `Map::DeprecateTransitionTree` | `src/objects/map.cc:707` |
| `Map::ConnectTransition` | `src/objects/map.cc:1649` |
| `Map::CopyReplaceDescriptors` | `src/objects/map.cc:1680` |
| `DescriptorArray` | `src/objects/descriptor-array.h:108` |
| `LookupIterator` | `src/objects/lookup-inl.h:27` |
| `LookupIterator::Next` | `src/objects/lookup.cc:79` |
| `Object::GetProperty` | `src/objects/objects.cc:1332` |
| `Object::SetProperty` | `src/objects/objects.cc:2389` |
| `ElementsAccessorBase` | `src/objects/elements.cc:665` |
| `ElementsAccessor::InitializeOncePerProcess` | `src/objects/elements.cc:6001` |
| `TransitionsAccessor::InsertHelper` | `src/objects/transitions.cc:43` |
| `LoadIC::UpdateCaches` | `src/ic/ic.cc:1013` |
| `KeyedStoreIC::Store` | `src/ic/ic.cc:3044` |
| `StoreIC::UpdateCaches` | `src/ic/ic.cc:2391` |
| `KeyedLoadIC::UpdateLoadElement` | `src/ic/ic.cc:1527` |
| `FeedbackVector` | `src/objects/feedback-vector.h:306` |

### handoff
- 出 → FLOW-09：H-OBJECTS-TO-GC（`Heap::AllocateRaw` @ src/heap/heap-inl.h:215）
- 出 → FLOW-08：H-OBJECTS-TO-SANDBOX（`Sandbox::InitializeConstants` @ src/sandbox/sandbox.cc:608）
- 出 → FLOW-10：H-OBJECTS-TO-SUBSTRATES（`JSRegExp::New` @ src/objects/js-regexp.cc:156）
- 出 → FLOW-05：H-IC-TO-TIERING（`FeedbackVector` @ src/objects/feedback-vector.h:306）

### 额外要求
- 必须画一张 `obj.x` 的**两条并发路径图**：未命中 IC 时走 runtime/LookupIterator 的慢路径，
  命中后走 handler 的快路径，并标出**缓存写回点**（UpdateCaches / 反馈向量写入）。
- 必须自己找到并实测：`Map` 类声明、`JSObject` 的元素访问入口、一个具体的 handler 类型
  （如 `LoadHandler::LoadField` 或等价物）。
- 必须讲清 "hidden class" 这个术语在 V8 代码里对应 `Map`，不要混用。
```

---

## §8 FLOW-08 内存布局与安全：指针压缩 / 沙箱 / 句柄

```text
{§0 通用前缀，AGENT_NAME=flow-sandbox，FLOW_ID=FLOW-08，
 FLOW_TITLE=内存布局与安全：指针压缩 / 沙箱 / 句柄，DOC_FILE=08-pointer-compression-and-sandbox.md，
 MIN_ANCHORS=14}

## 任务：FLOW-08 指针压缩、沙箱与句柄

### 必答问题
1. 指针压缩：对象堆为什么能放进 4GB？压缩指针存的是"偏移"还是"绝对地址的低 32 位"？
   cage 基址存在哪（寄存器/根）？解压在哪几条路径上发生？
2. 沙箱：它防的**具体威胁**是什么（不是"内存安全"这种空话，要说出攻击面）？
   开启沙箱后一次 `obj->external_ptr` 的读要经过几次间接？
3. 外部指针表 / 代码指针表 / CppHeap 指针表各自存什么、为什么必须间接寻址？表项怎么分配与回收？
4. `HandleScope` 为什么能做到 O(1) 分配与 O(1) 释放？`Handle` 与 `DirectHandle` 的差别是什么
   （哪一类是"必须经过这层"）？
5. `GlobalHandles`（持久句柄）与 `LocalHandles` 的生命周期由谁管理？与 GC 怎么交互？
6. `include/cppgc/` 的 C++ GC（Oilpan）与 V8 堆是什么关系？为什么 Node/Blink 需要它？

### scope_in
src/sandbox/（62 文件 / 14859 行：sandbox.cc 685 行 Initialize @ :436、InitializeConstants @ :608、
InitializeDefaultOncePerProcess @ :645；external-pointer-table、code-pointer-table、
cppheap-pointer-table、GLOSSARY.md **必读**、sandboxed-pointer.h）
docs/sandbox/architecture.md、docs/heap/pointer-compression.md、docs/heap/pointer-tagging.md、
docs/heap/handles.md、docs/heap/heap-overview.md
src/handles/（23 文件：handles-inl.h:173、handles.h、global-handles、local-handles、persistent-handles、
traced-handles）
src/common/globals.h（压缩指针的常量）
include/cppgc/（30+ 头文件：heap.h:57 等）
docs/untrusted-code-mitigations.md

### scope_out
GC 的标记/清扫算法（FLOW-09）；具体的 CVE/漏洞分析（不在范围）；平台虚拟内存 API 的实现细节。

### 入口 / 出口
entry: Sandbox::Initialize @ src/sandbox/sandbox.cc:436
exit:  Sandbox::InitializeDefaultOncePerProcess @ src/sandbox/sandbox.cc:645

### 种子锚点（已实测）
| `Sandbox::Initialize` | `src/sandbox/sandbox.cc:436` |
| `Sandbox::InitializeConstants` | `src/sandbox/sandbox.cc:608` |
| `Sandbox::InitializeDefaultOncePerProcess` | `src/sandbox/sandbox.cc:645` |
| `HandleScope::HandleScope` | `src/handles/handles-inl.h:173` |
| `HandleScope` | `src/handles/handles.h:27` |
| `Heap::SetUp` | `src/heap/heap.cc:5276` |
| `cppgc::Heap` | `include/cppgc/heap.h:57` |
| `Isolate::New` | `src/api/api.cc:10305` |

### handoff
- 入 ← FLOW-02：H-BOOT-TO-SANDBOX
- 入 ← FLOW-07：H-OBJECTS-TO-SANDBOX

### 额外要求
- 必须自己找到并实测：`ExternalPointerTable` 类声明、一个具体的表项读写函数、压缩指针的
  解压函数（`DecompressTagged` 一类）、`GlobalHandles::Create`。**这四条不在种子表里。**
- 必须画一张"沙箱内对象 → 外部指针表 → 沙箱外真实指针"的图，标出边界。
- 第 5 节必须说明"沙箱/指针压缩是**编译期 flag 决定**的，本树无法运行验证具体配置"，
  并列出相关 flag（自己 `grep` `src/flags/flag-definitions.h`，1527 个 DEFINE）。
```

---

## §9 FLOW-09 垃圾回收

```text
{§0 通用前缀，AGENT_NAME=flow-gc，FLOW_ID=FLOW-09，
 FLOW_TITLE=垃圾回收：Scavenge / Mark-Compact / 并发，DOC_FILE=09-garbage-collection.md，MIN_ANCHORS=18}

## 任务：FLOW-09 GC 全链路

### 必答问题
1. 一次 minor GC（Scavenge）的触发条件是什么？新空间满了之后 happens-before 关系是什么？
2. 一次 major GC（Mark-Compact）的触发条件有哪些（堆阈值、显式、内存压力、外部内存）？
   `Heap::CollectGarbage` 的 `GarbageCollectionReason` 有哪些值、各自谁触发？
3. 标记阶段：三色标记在代码里怎么体现？写屏障在哪几条路径上（`src/heap/*barrier*`）？
   remembered set 谁维护、谁消费？
4. 并发标记（`ConcurrentMarking::Run`）与增量标记（`IncrementalMarking::Start`）的关系是什么？
   哪些阶段必须 stop-the-world，为什么？
5. 压缩（compaction）：对象被搬走之后，指向它的指针由谁更新？`Evacuate` / `UpdatePointers` 的顺序？
6. 清扫（`Sweeper`）为什么能并发？它和"空闲列表"的关系是什么？
7. 分配路径：`Heap::AllocateRaw` → `Factory` 之间是什么关系？分配失败怎么触发 GC？

### scope_in
src/heap/（323 文件 / 93784 行：heap.cc 7502 行 CollectGarbage @ :1339、
PerformGarbageCollection @ :2096、Scavenge @ :2443、MarkCompact @ :2390、
CollectAllGarbage @ :1159、CollectAllAvailableGarbage @ :1203；heap.h:280；
mark-compact.cc 6036 行 CollectGarbage @ :525 / MarkLiveObjects @ :2507；
scavenger.cc 2701 行 / scavenger.h:15；concurrent-marking.cc 585 行 Run @ :297；
sweeper.cc 853 行 StartSweeping @ :314 / sweeper.h:36；
incremental-marking.cc Start @ :137 / .h:55；heap-inl.h AllocateRaw @ :215；
factory.h:154；memory-reducer；gc-tracer；object-stats）
docs/heap/（10 篇：heap-overview.md、garbage-collection.md、marking-and-sweeping.md、
compaction.md、roots.md、handles.md **必读**）、docs/runtime/stack-walking.md
tools/gc-nvp-to-csv.py、tools/eval_gc_nvp.py（**只读，不运行**）

### scope_out
对象布局本身（FLOW-07）；沙箱与指针压缩（FLOW-08）；wasm 代码空间（FLOW-11 只提交界）。

### 入口 / 出口
entry: Heap::CollectGarbage @ src/heap/heap.cc:1339
exit:  MarkCompactCollector::CollectGarbage @ src/heap/mark-compact.cc:525

### 种子锚点（已实测）
| `Heap::CollectGarbage` | `src/heap/heap.cc:1339` |
| `Heap::PerformGarbageCollection` | `src/heap/heap.cc:2096` |
| `Heap::CollectAllGarbage` | `src/heap/heap.cc:1159` |
| `Heap::CollectAllAvailableGarbage` | `src/heap/heap.cc:1203` |
| `Heap::Scavenge` | `src/heap/heap.cc:2443` |
| `Heap::MarkCompact` | `src/heap/heap.cc:2390` |
| `Heap::SetUp` | `src/heap/heap.cc:5276` |
| `Heap::AllocateRaw` | `src/heap/heap-inl.h:215` |
| `Heap` | `src/heap/heap.h:280` |
| `MarkCompactCollector::CollectGarbage` | `src/heap/mark-compact.cc:525` |
| `MarkCompactCollector::MarkLiveObjects` | `src/heap/mark-compact.cc:2507` |
| `MarkCompactCollector` | `src/heap/mark-compact.h:59` |
| `ConcurrentMarking::Run` | `src/heap/concurrent-marking.cc:297` |
| `ConcurrentMarking` | `src/heap/concurrent-marking.h:34` |
| `Sweeper::StartSweeping` | `src/heap/sweeper.cc:314` |
| `Sweeper` | `src/heap/sweeper.h:36` |
| `IncrementalMarking::Start` | `src/heap/incremental-marking.cc:137` |
| `IncrementalMarking` | `src/heap/incremental-marking.h:55` |
| `ScavengerCollector` | `src/heap/scavenger.h:15` |
| `Factory` | `src/heap/factory.h:154` |
| `GlobalHandles` | `src/handles/global-handles.h`（自己补行号） |

### handoff
- 入 ← FLOW-02：H-BOOT-TO-HEAP
- 入 ← FLOW-07：H-OBJECTS-TO-GC
- 出 → FLOW-11：H-GC-TO-WASM（`WasmEngine::FlushLiftoffCode` @ src/wasm/wasm-engine.cc:1075，GC 侧调用点 src/heap/heap.cc:1196；辅 `SweepSegments` @ src/heap/mark-compact.cc:3100）

### 额外要求
- 必须画一张**时间轴图**：分配 → 触发 → (STW) → 标记（并发/增量）→ (STW) → 压缩 (STW) → 清扫（并发），
  在每段标出对应的符号与"是否需要暂停"。
- 必须列出 `GarbageCollectionReason` 的全部枚举值（自己 `grep`），并标注哪些是代码内部触发、哪些可从外界驱动。
- 锚点表至少 18 条，**新生代与老生代各不少于 5 条**。
- 禁止写"GC 暂停时间是 X ms"这类数字。可以说"哪些工作在并发线程"。
```

---

## §10 FLOW-10 内建子系统：RegExp / JSON / BigInt / 字符串 / 数字

```text
{§0 通用前缀，AGENT_NAME=flow-substrates，FLOW_ID=FLOW-10，
 FLOW_TITLE=内建子系统：RegExp / JSON / BigInt / 字符串 / 数字，
 DOC_FILE=10-regexp-json-bigint-strings.md，MIN_ANCHORS=15}

## 任务：FLOW-10 五个内建子系统

### 必答问题
1. RegExp：`new RegExp(pattern)` 到能执行，经过哪些符号？为什么同时存在"解释执行"和"编译成 native code"
   两条路？什么时候走哪条？backtrack limit 在哪拦？
2. JSON：`JSON.parse` 的 parser 为什么能比 `eval` 快？它和 JS 的 Parser（FLOW-01）是什么关系（共享吗）？
3. BigInt：从字符串构造与转字符串各走哪条路？乘法/除法算法在什么规模切换（Karatsuba/Toom/FFT、
   schoolbook/Barrett/Burnikel）？判据由谁决定？
4. 字符串：`String::Flatten`、cons string、sliced string、external string 各自解决什么？
   字符串 hash 什么时候算、缓存在哪？
5. 数字：`StringToDouble` 为什么不能直接用 libc 的 `strtod`？（精度/正确舍入）它怎么保证 ECMAScript 语义？

### scope_in
src/regexp/（79 文件 / 50207 行：regexp.cc 2224 行 CompileIrregexpFromSource @ :1100、
CompileIrregexpFromBytecode @ :1265；regexp-parser.cc 3652 行 ParserImpl::ParsePattern @ :1027；
regexp-compiler、regexp-macro-assembler、x64/regexp-macro-assembler-x64.cc、regexp-interpreter、
experimental/、regexp-stack）
src/json/（json-parser.cc 2459 行 JsonParser<Char>::Parse @ :2413、json-stringifier.cc、json-common-inl.h）
src/bigint/（18 文件：fromstring.cc FromStringClassic @ :14、tostring.cc ToString @ :559、
mul-karatsuba/mul-toom/mul-fft、div-schoolbook/div-barrett/div-burnikel、bigint.h、vector-arithmetic-inl.h）
src/strings/（25 文件：string-builder.cc、string-case.cc、string-hasher.cc、unicode.cc、
unicode-decoder.cc、uri.cc、string-search.h）
src/numbers/（14 文件：conversions.cc 1655 行 StringToDouble @ :953、ieee754.cc、hash-seed.cc、math-random.cc）
src/objects/js-regexp.h:31 / .cc:156、string.h / string.cc（**只读需要的片段**）
docs/regexp/architecture.md、docs/objects/strings.md、docs/heap/zone-allocator.md

### scope_out
字符串对象的堆表示与 IC（FLOW-07）；GC 如何搬运（FLOW-09）；wasm 的数值（FLOW-11）。

### 入口 / 出口
entry: RegExpImpl::CompileIrregexpFromSource @ src/regexp/regexp.cc:1100
exit:  StringToDouble @ src/numbers/conversions.cc:953

### 种子锚点（已实测）
| `RegExpImpl::CompileIrregexpFromSource` | `src/regexp/regexp.cc:1100` |
| `RegExpImpl::CompileIrregexpFromBytecode` | `src/regexp/regexp.cc:1265` |
| `ParserImpl<CharT, mode>::ParsePattern` | `src/regexp/regexp-parser.cc:1027` |
| `JSRegExp` | `src/objects/js-regexp.h:31` |
| `JSRegExp::New` | `src/objects/js-regexp.cc:156` |
| `JsonParser<Char>::Parse` | `src/json/json-parser.cc:2413` |
| `ProcessorImpl::FromStringClassic` | `src/bigint/fromstring.cc:14` |
| `ProcessorImpl::ToString` | `src/bigint/tostring.cc:559` |
| `StringToDouble` | `src/numbers/conversions.cc:953` |
| `Factory` | `src/heap/factory.h:154` |

### handoff
- 入 ← FLOW-07：H-OBJECTS-TO-SUBSTRATES
- 入 ← FLOW-04：H-EXEC-TO-SUBSTRATES

### 额外要求
- 五个子系统每个至少 2 条自己实测的锚点（不靠种子表），合计 ≥ 15 条。
- 必须有一节讲"这五个子系统为什么放在一起"：它们的共同点是**绕过常规对象路径、大量使用
  Zone/裸指针/自研数据结构**，与 FLOW-07 的"对象模型"形成对照。
- BigInt 的算法切换必须给出**判据代码位置**（阈值常量在哪），不要只写"规模大时"。
- ICU 相关（`src/objects/intl-objects.cc`、`src/strings/unicode.cc` 的 ICU 分支）只能读代码，
  必须标 `unverifiable`（本树无 `third_party/icu`）。
```

---

## §11 FLOW-11 WebAssembly

```text
{§0 通用前缀，AGENT_NAME=flow-wasm，FLOW_ID=FLOW-11，
 FLOW_TITLE=WebAssembly：解码 → Liftoff → TurboFan → 实例化，DOC_FILE=11-webassembly.md，MIN_ANCHORS=16}

## 任务：FLOW-11 WebAssembly 全链路

### 必答问题
1. 一段 wasm 字节码到能调用，经过哪些阶段？`DecodeWasmModule` → `SyncCompile` → 实例化 → 调用。
2. 为什么要"Liftoff 先编、后台再优化"？Liftoff 的输入与 TurboFan/Turboshaft 的输入是同一份吗？
   `TriggerTierUp` 的触发信号是什么？
3. `TurboshaftGraphBuildingInterface` 与 JS 的 Turboshaft 复用哪些部分？差别在哪？
4. 实例化：`NativeModule`、`WasmInstanceObject`、`WasmTrustedInstanceData` 分别是什么？
   哪些在 JS 堆上、哪些在 native/trusted 空间？
5. wasm 的代码空间怎么管理？与 GC 的关系是什么（代码指针、间接调用表）？
6. 结构体/类型：wasm GC / 引用类型（如果本树有）走哪条路？（若代码太新或 flag 默认关闭，标注）

### scope_in
src/wasm/（162 文件 / 182147 行：module-decoder.cc 699 行 DecodeWasmModule @ :78、
wasm-engine.cc SyncCompile @ :651、module-compiler.cc 4590 行 TierUpAllFunctions @ :918 /
TriggerTierUp @ :1581、function-compiler.cc ExecuteCompilation @ :28、
baseline/liftoff-compiler.cc 12070 行 LiftoffCompiler @ :708、
turboshaft-graph-interface.cc 9688 行 TurboshaftGraphBuildingInterface @ :218、
module-instantiate.cc InstantiateToInstanceObject @ :1102、function-body-decoder、
interpreter/wasm-interpreter.cc 13738 行、wasm-objects、wasm-code-manager）
docs/wasm/（architecture.md、liftoff.md、stack-switching.md）
src/trap-handler/、src/wasm/wasm-features.h（flag）

### scope_out
wasm 规范讨论；`test/wasm-spec-tests` 的用例内容；experimental/ 下的 wasm 实验。

### 入口 / 出口
entry: DecodeWasmModule @ src/wasm/module-decoder.cc:78
exit:  TriggerTierUp @ src/wasm/module-compiler.cc:1581

### 种子锚点（已实测）
| `DecodeWasmModule` | `src/wasm/module-decoder.cc:78` |
| `WasmEngine::SyncCompile` | `src/wasm/wasm-engine.cc:651` |
| `WasmCompilationUnit::ExecuteCompilation` | `src/wasm/function-compiler.cc:28` |
| `CompilationState::TierUpAllFunctions` | `src/wasm/module-compiler.cc:918` |
| `TriggerTierUp` | `src/wasm/module-compiler.cc:1581` |
| `LiftoffCompiler` | `src/wasm/baseline/liftoff-compiler.cc:708` |
| `TurboshaftGraphBuildingInterface` | `src/wasm/turboshaft-graph-interface.cc:218` |
| `InstantiateToInstanceObject` | `src/wasm/module-instantiate.cc:1102` |
| `CodeGenerator::AssembleCode` | `src/compiler/backend/code-generator.cc:232` |

### handoff
- 入 ← FLOW-06：H-BACKEND-TO-WASM
- 入 ← FLOW-09：H-GC-TO-WASM

### 额外要求
- 必须画出"wasm 字节码 → Liftoff 机器码 → (热点) → Turboshaft 机器码"的**双层编译图**，
  标出每层的输入/输出与触发符号。
- 必须有一节讲"wasm 与 JS 的共用基础设施"：列出至少 4 处共用（后端、寄存器分配、代码空间、
  GC 的 trusted 空间、trap handler），并给锚点。
- 必须标注哪些特性在本树是**默认关闭的 flag**（自己 `grep` `src/wasm/wasm-features.h` 或 flag-definitions）。
```

---

## §12 FLOW-12 调试与观测：Debugger / Inspector / Profiler / Tracing

```text
{§0 通用前缀，AGENT_NAME=flow-observability，FLOW_ID=FLOW-12，
 FLOW_TITLE=调试与观测：Debugger / Inspector / Profiler / Tracing，
 DOC_FILE=12-debug-inspector-profiler.md，MIN_ANCHORS=15}

## 任务：FLOW-12 可观测性链路

### 必答问题
1. 断点：`Debug::SetBreakPointForScript` 如何把一个 (script, position) 变成可命中的断点？
   落点是字节码偏移还是机器码地址？为什么要经过 "debug break slot" 这一层？
2. 命中：`Debug::Break` 被谁调用？优化帧上还能不能设断点，为什么？（连到 FLOW-05 的 deopt）
   `Debug::PrepareStep` 的步进语义如何实现？
3. Debug evaluate：在断点处求值走哪条路（`debug-evaluate`）？为什么要另外一套求值而不是直接调 JS？
4. Inspector：`V8InspectorImpl::contextCreated` 之后，协议消息怎么被分派？Inspector 与 Debugger 的分层？
5. Profiler：采样 CPU profiler 采的是什么（PC？栈？）？`SamplingEventsProcessor::Run` 里做符号化吗？
   heap snapshot 与 allocation tracking 分别解决什么问题？
6. Logging/Tracing：`src/logging/log.cc` 的 log 事件与 `src/tracing/` 的 trace event 差别是什么？
   谁的运行时开销更大（从代码结构判断，不要给数字）？

### scope_in
src/debug/（48 文件 / 19724 行：debug.cc 3982 行 Break @ :792、PrepareStep @ :1632、
SetBreakPointForScript @ :1188、debug-evaluate.cc、liveedit.cc、interface.h）
src/inspector/（66 文件 / 21119 行：v8-inspector-impl.cc 664 行 contextCreated @ :296、
v8-debugger、v8-runtime-agent-impl、v8-profiler-agent-impl、protocol/）
src/profiler/（36 文件 / 12776 行：cpu-profiler.cc 796 行 SamplingEventsProcessor::Run @ :308、
profile-generator、heap-profiler、sampling-heap-profiler、allocation-tracker）
src/logging/（20 文件：log.cc 2800 行、log-inl.h、counters）
src/tracing/（21 文件：trace-event.cc 63 行、trace-event.h）
src/execution/frames.cc（栈回溯）、src/deoptimizer/（优化帧）
docs/gdb.md、docs/gdb-jit.md、docs/profile.md、docs/trace.md、docs/inspector.md、
docs/stack-trace-api.md、docs/runtime/stack-walking.md

### scope_out
CDP 协议在 Chromium 侧的实现；DevTools 前端；`tools/` 里的可视化工具用法。

### 入口 / 出口
entry: Debug::Break @ src/debug/debug.cc:792
exit:  SamplingEventsProcessor::Run @ src/profiler/cpu-profiler.cc:308

### 种子锚点（已实测）
| `Debug::Break` | `src/debug/debug.cc:792` |
| `Debug::PrepareStep` | `src/debug/debug.cc:1632` |
| `Debug::SetBreakPointForScript` | `src/debug/debug.cc:1188` |
| `V8InspectorImpl::contextCreated` | `src/inspector/v8-inspector-impl.cc:296` |
| `SamplingEventsProcessor::Run` | `src/profiler/cpu-profiler.cc:308` |
| `JavaScriptFrame::GetFunctions` | `src/execution/frames.cc:2628` |
| `Deoptimizer::DeoptimizeFunction` | `src/deoptimizer/deoptimizer.cc:527` |
| `Isolate::Throw` | `src/execution/isolate.cc:2776` |
| `TryCatch::TryCatch` | `src/api/api.cc:3007` |

### handoff
- 入 ← FLOW-04：H-EXEC-TO-DEBUG
- 入 ← FLOW-05：H-TIERING-TO-DEBUG

### 额外要求
- 必须自己找到并实测：debug break slot 的生成点（builtins 或 codegen 侧）、
  `Debug::Break` 的调用者（谁在机器码里 call 它）、inspector 的协议分派入口、
  CPU profiler 的采样信号/中断安装点。**这四条不在种子表里。**
- 必须有一节讲"断点 vs 采样 profiler vs heap snapshot"三者的**观测范式差异**
  （侵入机器码 / 定时中断 / 遍历堆），并各自给锚点。
- 必须标注：这些能力**无法在本树运行验证**（无 d8、无 out/），全部结论为静态阅读。
```

---

## §13 FLOW-13 测试体系、构建与快照

```text
{§0 通用前缀，AGENT_NAME=flow-build-test，FLOW_ID=FLOW-13，
 FLOW_TITLE=测试体系、构建与快照，DOC_FILE=13-testing-build-snapshot.md，MIN_ANCHORS=15}

## 任务：FLOW-13 测试 / 构建 / 快照

### 必答问题
1. 22 个测试套件分别测什么？`tools/testrunner/` 的 `StandardTestRunner` → `TestSuite` → 各 `testcfg.py`
   的分层是什么？`test/*/testcfg.py` 里 `TestSuite` 子类需要实现哪些钩子？
2. `.status` 文件（18 个）的语法与作用是什么？一个用例"被跳过"有哪几种原因？
3. `tools/dev/gm.py` 做了什么（它封装了 gn/ninja + 跑测试）？在没有 `out/`、没有 `build/` 的树里
   它会在哪一步失败？（**只允许读代码推断，禁止运行**）
4. `BUILD.gn` 的目标结构：`v8_executable("d8")`、`v8_static_library("v8_monolith")` 与各
   `v8_source_set` 的关系说明了什么"最小可嵌入面"？
5. 快照：`mksnapshot` 的 `main` 做了什么？`Snapshot::Create` 序列化了哪几部分
   （read-only / startup heap / startup context）？`Snapshot::Initialize` 在启动时怎么用回去？
   为什么这能让"跳过 builtins 编译"？
6. code cache：`CodeSerializer::Serialize` 与 snapshot 的区别是什么？什么时候用？
7. 单元测试（gtest，643 个 .cc）与 mjsunit（10101 个 .js）的分工？

### scope_in
tools/testrunner/（91 个 .py：standard_runner.py StandardTestRunner @ :69、local/testsuite.py:244、
local/ 下 runner、outproc/、objects/、variants.py、numproc.py）
test/（22 个套件目录、18 个 .status、test/mjsunit/testcfg.py、test/test262/testcfg.py、
test/unittests/testcfg.py、test/common/、test/fuzzer/fuzzer.cc、test/fuzzilli/）
tools/dev/gm.py（943 行附近 main @ :943、HELP 段、arg 解析）
tools/run-tests.py（仅 20 行，转发到 StandardTestRunner）
BUILD.gn（331557 字节：v8_static_library("v8_monolith") @ :8550、v8_executable("d8") @ :9197）
src/snapshot/（73 文件：snapshot.cc 1194 行 Initialize @ :180 / Create @ :406、
mksnapshot.cc 346 行 main @ :225、code-serializer.cc 1112 行 Serialize @ :87、
deserializer.cc、serializer.cc、read-only-serializer、startup-serializer、context-serializer）
docs/build.md、docs/build-gn.md、docs/test.md、docs/snapshot/architecture.md、docs/d8.md
agents/skills/v8-testing/SKILL.md、agents/skills/v8-build-files/SKILL.md（建议读）

### scope_out
CI/bot 配置（infra/）；`experimental/`（只在最后一小节说定位）；实际执行任何测试。

### 入口 / 出口
entry: StandardTestRunner @ tools/testrunner/standard_runner.py:69
exit:  Snapshot::Create @ src/snapshot/snapshot.cc:406

### 种子锚点（已实测）
| `StandardTestRunner` | `tools/testrunner/standard_runner.py:69` |
| `TestSuite` | `tools/testrunner/local/testsuite.py:244` |
| `v8_executable("d8")` | `BUILD.gn:9197` |
| `v8_static_library("v8_monolith")` | `BUILD.gn:8550` |
| `Snapshot::Initialize` | `src/snapshot/snapshot.cc:180` |
| `Snapshot::Create` | `src/snapshot/snapshot.cc:406` |
| `int main`（mksnapshot） | `src/snapshot/mksnapshot.cc:225` |
| `CodeSerializer::Serialize` | `src/snapshot/code-serializer.cc:87` |
| `SetupIsolateDelegate::SetupBuiltins` | `src/init/setup-isolate-full.cc:23` |
| `Isolate::Init` | `src/execution/isolate.cc:6149` |

### handoff
- 无出向 handoff；接收 FLOW-02 的 H-BOOT-TO-BUILTINS（说明"有快照时跳过"）与
  FLOW-03 的结论（builtins 何时编译）。

### 额外要求
- **绝对禁止运行** `gm.py`、`run-tests.py`、`gn`、`ninja`、`python test/...`。只读代码。
- 必须做一张 22 个套件的表：套件名 / 用例形态（.js / .cc / .wasm）/ 是否有 testcfg.py / 大概规模 /
  是否需要 d8。**规模用 `find | wc -l` 实测。**
- 必须说清"快照里到底有什么、没有什么"（用 `src/snapshot/*-serializer.cc` 的 `Serialize` 调用顺序佐证）。
- 必须有一节讲"改一行 `src/` 代码后的最小验证集"——但只能给"应该跑哪些套件"的建议，
  并明确写 `unverifiable：本树无法实际运行`。
- `experimental/` 只在最后一小节：说明它有 446 文件 / 229723 行，包含什么（自己 `ls`），
  并声明**本项目的 14 条流程都不覆盖它**。
```

---

## §14 FLOW-14 公共 API 与嵌入

```text
{§0 通用前缀，AGENT_NAME=flow-embedding，FLOW_ID=FLOW-14，
 FLOW_TITLE=公共 API 与嵌入（include/ + src/api），DOC_FILE=14-public-api-and-embedding.md，
 MIN_ANCHORS=15}

## 任务：FLOW-14 公共 API 与嵌入契约

### 必答问题
1. `include/` 的 112 个头怎么分层？哪些是"嵌入者只需要的"（Isolate/Context/Script/Value/Platform），
   哪些是进阶（serializer、inspector、cppgc、fast API）？
2. `src/api/api.cc`（12715 行）在公共 API 与内部实现之间扮演什么角色？举 3 个例子说明
   "一个 API 调用如何落到内部符号"（如 `Isolate::New`、`Context::New`、`Script::Run`）。
3. 句柄：`Local<T>` 为什么不能跨 `HandleScope`？`Persistent` 与 `Eternal` 的差别是什么
   （谁负责清理、能不能被 GC 移动）？`TracedHandle` 是新方案吗？
4. 平台抽象：`v8::Platform` 需要嵌入者提供哪些能力（task runner、worker、idle task、tracing）？
   不提供会怎样？
5. 稳定性：`docs/api.md` 对 API 稳定性的承诺是什么？`V8_EXPORT_PRIVATE` / `V8_DEPRECATE_*` /
   `V8_ENABLE_CHECKS` 各自含义？为什么"内部符号不承诺 ABI"？
6. V8 的版本号规则（`include/v8-version.h` + `docs/version-numbers.md`）与 release 分支的关系？

### scope_in
include/（112 个 .h / 33741 行：v8-isolate.h、v8-context.h、v8-object.h、v8-script.h、v8-value.h、
v8-template.h、v8-function.h、v8-platform.h、v8-initialization.h、v8-persistent-handle.h、
v8-traced-handle.h、v8-value-serializer.h、v8-message.h、v8-exception.h、v8-cppgc.h、
cppgc/ 与 libplatform/ 子目录）
src/api/（10 文件：api.cc 12715 行、api-arguments.cc、api-natives.cc）
src/libplatform/（default-platform.cc、worker-thread.cc、task-queue、tracing）
src/handles/（handles.h / handles-inl.h:173 / persistent-handles / traced-handles / global-handles）
include/v8-version.h（16.1.0）
docs/api.md、docs/embed.md（438 行 **必读**）、docs/version-numbers.md、docs/node-integration.md、
docs/stack-trace-api.md、docs/source-code.md

### scope_out
V8 内部实现细节（各流程已覆盖）；Node/Chromium 的具体用法；ABI 兼容性工程（不在范围）。

### 入口 / 出口
entry: Isolate::New @ src/api/api.cc:10305
exit:  Script::Run @ src/api/api.cc:1997

### 种子锚点（已实测）
| `Isolate::New` | `src/api/api.cc:10305` |
| `Context::New` | `src/api/api.cc:6868` |
| `ScriptCompiler::Compile` | `src/api/api.cc:2701` |
| `ScriptCompiler::CompileUnboundInternal` | `src/api/api.cc:2629` |
| `Script::Run` | `src/api/api.cc:1997` |
| `TryCatch::TryCatch` | `src/api/api.cc:3007` |
| `HandleScope::HandleScope` | `src/handles/handles-inl.h:173` |
| `NewDefaultPlatform` | `src/libplatform/default-platform.cc:49` |
| `WorkerThread::Run` | `src/libplatform/worker-thread.cc:22` |
| `cppgc::Heap` | `include/cppgc/heap.h:57` |
| `V8::InitializePlatform` | `src/init/v8.cc:116` |
| `V8::Initialize` | `src/init/v8.cc:201` |

### handoff
- 入 ← FLOW-02：H-ISOLATE-TO-API

### 额外要求
- 必须做一张"最小嵌入程序"的**符号级**调用序列（不是代码示例）：`V8::InitializePlatform` →
  `V8::Initialize` → `Isolate::New` → `HandleScope` 构造 → `Context::New` → `Script::Compile` →
  `Script::Run` → 清理，每步给 `include/` 声明位置 + `src/api/` 实现位置。**必须在 `include/` 里
  自己实测声明行号，不能只给 `src/api/` 的。**
- 必须有一节讲"哪些 API 属于稳定面、哪些是进阶面"，并给出判断依据（`V8_EXPORT_PRIVATE`、
  `docs/api.md` 的原文）。
- 必须说明 `include/v8-fast-api-calls.h`（若存在）或等价的高性能嵌入路径，并标注状态。
- 必须标注：`cppgc` 部分需要 `third_party/` 之外的知识，本树只读代码，标 `unverifiable` 的边界。
```

---

## §15 总控侧的批次编排（不是提示词，给 lead 自己看）

| 批次 | 并发 Agent | 放行条件 |
| --- | --- | --- |
| 第 1 批 | `flow-parsing`(01)、`flow-boot`(02)、`flow-objects`(07)、`flow-build-test`(13) | 无 |
| 第 2 批 | `flow-builtins`(03)、`flow-interpreter`(04)、`flow-gc`(09)、`flow-embedding`(14) | 第 1 批 4 份全部 `verify_anchors.py` 0 失败 |
| 第 3 批 | `flow-optimizing`(05)、`flow-backend`(06)、`flow-sandbox`(08)、`flow-substrates`(10) | 第 2 批通过 |
| 第 4 批 | `flow-wasm`(11)、`flow-observability`(12) | 第 3 批通过 |

**每批结束后 lead 必做**：
1. `cd source_learn/v8/docs && python3 verify_anchors.py`（全量，不只本批）；
2. 抽查每份的 front-matter 字段与 7 节完整性；
3. 检查是否误写"跑过/测过"、是否越界写了 `experimental/`；
4. 把偏差与契约修订写进 `plan/03-run-log.md`。
