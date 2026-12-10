---
doc_id: FLOW-01
title: 解析：源码 → AST（Scanner / PreParser / Parser / Scope / Rewriter）
owner: flow-parsing
status: done
confidence: high
source_root: /home/edwin/SourceCode/v8
source_rev: db3346ac740
v8_version: 16.1.0
scope_in:
  - "src/parsing/：scanner、scanner-character-streams、preparser、parser、parser-base、parse-info、rewriter、preparse-data、pending-compilation-error-handler"
  - "src/ast/：ast.h 的 FunctionLiteral、scopes.h 的 Scope/DeclarationScope、ast-value-factory"
  - "惰性解析判据与 PreparseData 的序列化/恢复"
  - "后台解析（BackgroundCompileTask / LazyCompileDispatcher）与主线程解析的边界"
  - "语法错误经 PendingCompilationErrorHandler 到 Isolate::ThrowAt 的通道"
scope_out:
  - "字节码生成（FLOW-04）"
  - "builtins 的 .tq/.js 如何被当脚本编译（FLOW-03，只提交界）"
  - "正则/JSON 自带的解析器（FLOW-10）"
entry_anchor: "PreParser::PreParseProgram @ src/parsing/preparser.cc:64"
exit_anchor:  "FunctionLiteral @ src/ast/ast.h:2343"
handoff:
  - peer: FLOW-04
    direction: out
    anchor_id: "H-PARSE-TO-BYTECODE"
    from: "FunctionLiteral（本文第 5 阶段产出，含 scope 与 body）"
    to:   "BytecodeGenerator::GenerateBytecode @ src/interpreter/bytecode-generator.cc:1788"
  - peer: FLOW-03
    direction: out
    anchor_id: "H-PARSE-TO-BUILTIN"
    from: "Parser::ParseProgram（脚本级解析由 Compiler 调起）"
    to:   "Compiler::GetSharedFunctionInfoForScript @ src/codegen/compiler.cc:4439"
unverifiable:
  - "无法编译运行验证（本树无 build/、buildtools/、out/，无 d8）：所有「某段代码会被怎么执行」的结论都只是读代码推断"
  - "无法用 --trace-parse / --log-function-events / RuntimeCallStats 观察实际 eager vs lazy 比例"
  - "无法观察后台解析在真实流式编译中的 chunk 切分时机"
  - "无法验证各 flag 在真实进程里的默认组合效果（只能读 flag-definitions.h 的声明值）"
open_questions:
  - "docs/parsing/lazy-parsing-and-preparser.md 把 eager/lazy 启发式归到一个叫 MustEagerlyCompile 的东西，但 src/ 全树 grep 不到该符号（只在该 md 里出现），无法对应到具体函数"
  - "同一文档提到 track_unresolved_variables_ 开关，src/ 全树 grep 不到该成员；实际区分由 Scope::AllowsLazyParsingWithoutUnresolvedVariables 完成，文档描述与代码不符"
  - "文档说「!function(){}() 与 +function(){}() 都会 eager」，代码只在 op == Token::kNot 处设 hint（src/parsing/parser-base.h:3811），未找到一元 + 的分支"
  - "src/parsing/rewriter.h:30 的注释说「Assumes code has been parsed and scopes have been analyzed」，但 src/parsing/parser.cc:937 的实际顺序是 Rewriter::Rewrite 先于 DeclarationScope::Analyze；哪一个是权威语义无法从代码确认"
  - "src/parsing/preparser.cc:138 的注释仍引用 Parser::SkipLazyFunctionBody，该函数在当前树不存在（实际为 Parser::SkipFunction），属陈旧注释"
  - "无法确认 --max-lazy 与 --lazy-* 组合下真实脚本的 lazy 覆盖率；需要运行期统计"
---

# 解析：源码 → AST（FLOW-01）

## 1. 一句话总览

输入是一段源码，有两种走法：脚本级全量解析从 `Parser::ParseProgram` 进（脚本级解析由 `Compiler::GetSharedFunctionInfoForScript` 调起），惰性函数体走 `PreParser::PreParseProgram` / `PreParser::PreParseFunction`；两条路共用 `ParserBase<Impl>` 同一份递归下降文法（`ParserBase` 是 CRTP 模板，`Parser` 与 `PreParser` 是它的两个实例化），都从 `Utf16CharacterStream` 经 `Scanner::Next` 拿 token，在 `NewScriptScope`/`NewFunctionScope` 上挂出 `Scope`/`DeclarationScope` 树，最后由 `Parser::PostProcessParseResult` 依次做 `AstValueFactory::Internalize`、`Rewriter::Rewrite`、`DeclarationScope::Analyze`，产出 `FunctionLiteral`（[`src/ast/ast.h:2343`](../../../v8/src/ast/ast.h#L2343)）。

按契约的「层」口径（解析 / 字节码 / 优化 / 后端 / 运行时 / 堆），**本文只跨 1 层**：解析层。但层内分 5 个阶段：字符流 → token → AST + Scope → 堆内化 → 完成值改写与作用域分析。第 5 阶段已经把「变量放栈还是放 context」定死，所以它虽然还在解析层里，结论是直接交给 FLOW-04 的字节码生成消费的。

## 2. 时序图

脚本级（全量解析 + 惰性内层函数）路径：

```mermaid
sequenceDiagram
    participant API as Compiler::GetSharedFunctionInfoForScript
    participant PP as Parser::ParseProgram
    participant SC as Scanner::Initialize / Scanner::Next
    participant PB as ParserBase<Parser>
    participant PFL as Parser::ParseFunctionLiteral
    participant SKIP as Parser::SkipFunction
    participant PRE as PreParser::PreParseFunction
    participant PART as DeclarationScope::AnalyzePartially
    participant POST as Parser::PostProcessParseResult
    participant RW as Rewriter::Rewrite
    participant AN as DeclarationScope::Analyze
    participant FL as FunctionLiteral

    API->>PP: ParseInfo + Script
    PP->>SC: scanner_.Initialize()（预取首 token）
    PP->>PB: DoParseProgram → ParseStatementList
    PB->>PFL: 遇到 function 字面量
    PFL->>PFL: 算 eager_compile_hint / can_preparse / should_preparse
    PFL->>SKIP: should_preparse == true
    SKIP->>PRE: 无 PreparseData 时跑 PreParser
    PRE-->>SKIP: ProducedPreparseData + end_position
    SKIP->>PART: AnalyzePartially（迁移未解析变量、存作用域数据）
    PFL->>FL: factory()->NewFunctionLiteral(...)
    PP->>POST: 顶层 body 解析结束
    POST->>RW: Rewriter::Rewrite（.result 完成值）
    POST->>AN: DeclarationScope::Analyze（分配变量位置）
    POST->>FL: info->set_literal(literal)
```

字符流与 token 的细节：

```mermaid
flowchart LR
    SRC["Handle&lt;String&gt; source"] --> SS["ScannerStream::For"]
    SS --> STREAM["Utf16CharacterStream"]
    STREAM --> SCAN["Scanner::Scan（ScanSingleToken）"]
    SCAN --> RING["TokenDesc token_storage_[4]"]
    RING --> NEXT["Scanner::Next"]
    NEXT --> PEEK["scanner()->peek() / PeekAhead()"]
    PEEK --> PB["ParserBase&lt;Impl&gt; 文法规则"]
    PB --> AVF["AstValueFactory（AstRawString 去重）"]
    PB --> SCOPES["Scope / DeclarationScope 树"]
```

## 3. 分阶段正文

### 3.1 阶段一：字符流 → token（Scanner）

**做什么**

`parsing::ParseProgram`（[`src/parsing/parsing.cc:35`](../../../v8/src/parsing/parsing.cc#L35)）先用 `ScannerStream::For` 把 `Script` 的 `source` 包装成 `Utf16CharacterStream`，再塞进 `ParseInfo::set_character_stream`。`Parser::ParseProgram` 里调 `scanner_.Initialize()`，它做三件事：`Init()`、标记第一个 token 的 `after_line_terminator`、`Scan()` 预取一个 token。之后所有取 token 的动作都是 `Scanner::Next()`，它是「旋转 4 槽 `TokenDesc` 环形缓冲」的操作——`ParserBase` 的 `Next()` 只是转发，`peek()`/`PeekAhead()`/`PeekAheadAhead()` 分别读 `next_`/`next_next_`/`next_next_next_`。

**关键锚点**

- `ScannerStream::For` @ [src/parsing/scanner-character-streams.cc:1012](../../../v8/src/parsing/scanner-character-streams.cc#L1012)
- `Utf16CharacterStream` @ [src/parsing/scanner.h:40](../../../v8/src/parsing/scanner.h#L40)
- `Scanner::Initialize` @ [src/parsing/scanner.cc:246](../../../v8/src/parsing/scanner.cc#L246)
- `Scanner::Next` @ [src/parsing/scanner.cc:303](../../../v8/src/parsing/scanner.cc#L303)
- `Scanner::Scan` @ [src/parsing/scanner-inl.h:527](../../../v8/src/parsing/scanner-inl.h#L527)
- `Scanner` @ [src/parsing/scanner.h:283](../../../v8/src/parsing/scanner.h#L283)

**为什么这么设计**

- 字符流被抽成 `Utf16CharacterStream` 基类，最直接的原因是**同一份 Scanner 要能吃三种来源**：整块 `String`（`BufferedCharacterStream`/`UnbufferedCharacterStream`）、外部 chunk（`ChunkedStream`）、以及 relocating/external string。`Scanner` 只依赖 `source_->Advance()` 这类虚函数，不关心内存是不是在堆上。
- 4 槽 ring buffer 而不是「函数返回一个 token」：ECMAScript 有需要 2~3 个 token lookahead 的地方（`async` 是不是箭头函数、`let [` 是声明还是表达式），把这些槽做成固定数组可以让 `Next()` 在无分支的常见路径上只挪指针。
- `Utf16CharacterStream::can_be_cloned_for_parallel_access()` = `can_be_cloned() && !can_access_heap()`。这个判断是后面「能不能后台/并行解析」的**唯一物理依据**：流自己都碰不了堆，解析就能在 worker 线程上跑。

**常见误解**

最容易搞反的是「`Scanner` 做词法分析就顺便把词法错误都报出来了」。实际上 `Scanner` 只把错误记到 parser 的错误处理器里（`ReportScannerError` → `pending_error_handler()->ReportMessageAt` + `scanner()->set_parser_error()`），**真正的 SyntaxError 对象要等到主线程解析结束才创建**。所以后台线程上跑 Scanner 是安全的：它不 new 异常对象，只写一个纯 C++ 结构。

### 3.2 阶段二：AST 与 Scope 树的构建（Parser / ParserBase）

**做什么**

`Parser::ParseProgram` 先 `DeserializeScopeChain`（内部调 `InitializeEmptyScopeChain`）建出 `script_scope`，然后 `DoParseProgram` 在 script scope 下挂 `FunctionState`，按 `Token::kEos` 结束条件跑 `ParseStatementList`。eval 会额外套 `NewEvalScope`，module 套 `NewModuleScope`。遇到函数字面量时 `Parser::ParseFunctionLiteral` 先建 `DeclarationScope`（`NewFunctionScope`，惰性路径下建在 `preparser_zone_` 里），再由 `Parser::ParseFunction` / `ParserBase<Impl>::ParseFunctionBody` 填形参和 body。

`Scope`（[`src/ast/scopes.h:128`](../../../v8/src/ast/scopes.h#L128)）是基类，`DeclarationScope`（[`src/ast/scopes.h:1005`](../../../v8/src/ast/scopes.h#L1005)）是「能承载 var、能成为闭包 scope」的那一支。所有未解析标识符在解析期变成 `VariableProxy` 挂进 `Scope::AddUnresolved`，等 Analyze 阶段再绑定。

**关键锚点**

- `Parser` @ [src/parsing/parser.h:134](../../../v8/src/parsing/parser.h#L134)
- `ParserBase` @ [src/parsing/parser-base.h:203](../../../v8/src/parsing/parser-base.h#L203)
- `Parser::ParseProgram` @ [src/parsing/parser.cc:724](../../../v8/src/parsing/parser.cc#L724)
- `Parser::DoParseProgram` @ [src/parsing/parser.cc:786](../../../v8/src/parsing/parser.cc#L786)
- `Parser::InitializeEmptyScopeChain` @ [src/parsing/parser.cc:653](../../../v8/src/parsing/parser.cc#L653)
- `ParserBase<Impl>::NewScriptScope` @ [src/parsing/parser-base.h:853](../../../v8/src/parsing/parser-base.h#L853)
- `ParserBase<Impl>::NewFunctionScope` @ [src/parsing/parser-base.h:901](../../../v8/src/parsing/parser-base.h#L901)
- `ParserBase<Impl>::ParseStatementList` @ [src/parsing/parser-base.h:5812](../../../v8/src/parsing/parser-base.h#L5812)
- `ParserBase<Impl>::ParseFunctionBody` @ [src/parsing/parser-base.h:4939](../../../v8/src/parsing/parser-base.h#L4939)
- `Scope` @ [src/ast/scopes.h:128](../../../v8/src/ast/scopes.h#L128)
- `DeclarationScope` @ [src/ast/scopes.h:1005](../../../v8/src/ast/scopes.h#L1005)
- `AstValueFactory` @ [src/ast/ast-value-factory.h:340](../../../v8/src/ast/ast-value-factory.h#L340)

**为什么这么设计**

- **`Scope` 树是在解析期建的，不是 Analyze 期**。这一点必须说清：`NewFunctionScope` 在 `ParseFunctionLiteral` 里就被调用（[`src/parsing/parser.cc:2976`](../../../v8/src/parsing/parser.cc#L2976)），`NewScriptScope` 在 `InitializeEmptyScopeChain` 里调。Analyze 只做「绑定 + 分配位置」，不建树。
- 一个模板引擎两个前端：`ParserBase<Impl>` 的 `ParserTypes<Parser>` 把 `ExpressionT` 映射到 `Expression*`，`ParserTypes<PreParser>` 映射到 32 位 bitfield 的 `PreParserExpression`。这样只有一份文法代码，避免两份递归下降解析器漂移。
- `AstRawString` 在 Zone 里去重，所以标识符比较是指针比较；堆内化推迟到 `PostProcessParseResult`，让整段解析不碰 GC 堆。

**常见误解**

最常见的误解是「`Scope` 是作用域链的运行时表示」。不是——运行时那份叫 `ScopeInfo`（挂在 `SharedFunctionInfo` 上），`Scope` 是编译期 Zone 对象，函数编译完就销毁。`Parser::ParseFunction` 一进来就要 `DeserializeScopeChain(..., Scope::DeserializationMode::kIncludingVariables, ...)` 把外层 `ScopeInfo` 反序列化回 `Scope`，正是因为编译期对象已经不在了。

### 3.3 阶段三：惰性解析的判据，以及「跳过为什么不改变作用域结论」

**做什么**

`Parser::ParseFunctionLiteral` 里判据是分层的，按顺序：

1. `eager_compile_hint` 初值（[`src/parsing/parser.cc:2877`](../../../v8/src/parsing/parser.cc#L2877) 起）：只要满足 `function_state_->next_function_is_likely_called()`、`is_wrapped`、`parsing_dynamic_function_declaration_`、`SawMagicCommentCompileHintsAll()`、`HasPerFunctionCompileHint()` 之一就是 `kShouldEagerCompile`，否则取 `default_eager_compile_hint()`。
2. `GetEmbedderCompileHint`（[`src/parsing/parser.h:1107`](../../../v8/src/parsing/parser.h#L1107)）可以把 lazy 升成 eager（embedder 回调）。
3. `is_lazy = (eager_compile_hint == kShouldLazyCompile)`。
4. `can_preparse = parse_lazily()`，即 `mode_ == PARSE_LAZILY`；`mode_` 由 `allow_lazy_` 决定，而 `allow_lazy_ = allow_lazy_compile() && allow_lazy_parsing() && extension() == nullptr && can_compile_lazily`（[`src/parsing/parser.cc:645`](../../../v8/src/parsing/parser.cc#L645)）。
5. `should_preparse = can_preparse && (is_lazy || should_post_parallel_task)`。
6. `SkipFunction` 可能**否决**惰性：preparser 报了「它自己识别不了的错误」时 `allow_lazy_ = false`、`mode_ = PARSE_EAGERLY`、`bookmark.Apply()` 回滚，返回 false，外层退回全量解析。

跳过之后凭什么结论还对？靠两条：

- **PreParser 也建 `Scope` 树、也记 `VariableProxy`**（`PreParser::PreParseFunction` 里 `FunctionState` + `PreparseDataBuilder::DataGatheringScope`），所以它知道「内层函数引用了外层的哪个变量」。
- 如果外层根本不需要这个信息（外层没有需要决定是否 context 分配的变量），`Scope::AllowsLazyParsingWithoutUnresolvedVariables` 返回 true，就退化成「连未解析变量都不记」——`Parser::ParseFunctionLiteral` 用 `AllowsLazyParsingWithoutUnresolvedVariables()` 算出 `is_top_level`，日志里对应 `preparse-no-resolution`；否则是 `preparse-resolution`。
- 需要跨两次编译保留的结论被序列化进 `PreparseData`（每个 Variable 的 `is_used` / `maybe_assigned` / `has_forced_context_allocation`，每个 Scope 的 `inner_scope_calls_eval`），下次编译时 `DeclarationScope::Analyze` 读回来。

**关键锚点**

- `Parser::ParseFunctionLiteral` @ [src/parsing/parser.cc:2842](../../../v8/src/parsing/parser.cc#L2842)
- `Parser::SkipFunction` @ [src/parsing/parser.cc:3081](../../../v8/src/parsing/parser.cc#L3081)
- `PreParser::PreParseProgram` @ [src/parsing/preparser.cc:64](../../../v8/src/parsing/preparser.cc#L64)
- `PreParser::PreParseFunction` @ [src/parsing/preparser.cc:98](../../../v8/src/parsing/preparser.cc#L98)
- `PreParser::ParseFunctionLiteral` @ [src/parsing/preparser.cc:257](../../../v8/src/parsing/preparser.cc#L257)
- `PreParser` @ [src/parsing/preparser.h:866](../../../v8/src/parsing/preparser.h#L866)
- `PreParserExpression` @ [src/parsing/preparser.h:82](../../../v8/src/parsing/preparser.h#L82)
- `Scope::AllowsLazyParsingWithoutUnresolvedVariables` @ [src/ast/scopes.cc:1552](../../../v8/src/ast/scopes.cc#L1552)
- `DeclarationScope::AllowsLazyCompilation` @ [src/ast/scopes.cc:1576](../../../v8/src/ast/scopes.cc#L1576)
- `PreparseDataBuilder` @ [src/parsing/preparse-data.h:99](../../../v8/src/parsing/preparse-data.h#L99)
- `ConsumedPreparseData::GetDataForSkippableFunction` @ [src/parsing/preparse-data.h:300](../../../v8/src/parsing/preparse-data.h#L300)
- `BaseConsumedPreparseData<Data>::RestoreScopeAllocationData` @ [src/parsing/preparse-data.cc:626](../../../v8/src/parsing/preparse-data.cc#L626)

**为什么这么设计**

- 注释写得很直白：「Lazy parsing is different from lazy compilation; we need to parse more eagerly than we compile」（[`src/parsing/parser.cc:2887`](../../../v8/src/parsing/parser.cc#L2887)）。也就是说，「不生成字节码」和「不建 AST」是两件事，V8 允许一个函数有完整 `Scope` 但没有 AST body——这正是 `FunctionLiteral` 能在 `SkipFunction` 返回后仍被 `NewFunctionLiteral` 构造出来的原因（body 为空，`produced_preparse_data` 非空）。
- 为什么不直接「扫到配对的大括号就跳」：`PreParser` 必须建 Scope，否则 `let x` 到底要不要放 `FunctionContext` 无法判断。`src/parsing/preparse-data.h` 顶部注释把这个动机写得很清楚：嵌套 `level1 → level2 → level3` 时，若不缓存，`level2` 每次编译都要重新 preparse `level3`，退化成二次复杂度。
- `PreParser` 明确不负责报错：注释说「Finding errors is not the goal of pre-parsing, rather it is to speed up properly written and correct programs」（[`src/parsing/preparser.cc:252`](../../../v8/src/parsing/preparser.cc#L252) 附近）。所以它报不出具体错误时走 `ReportUnidentifiableError()`，让外层重来。

**常见误解**

最容易被讲反的是「preparser 只做括号计数」。它做的是**完整的语法检查 + Scope 构建**，只是不建 AST 节点。第二个误解是「被跳过的函数体 AST 是空的所以后面要重新扫源码」——不对：带 `PreparseData` 时 `SkipFunction` 走 `consumed_preparse_data_->GetDataForSkippableFunction`，拿到 `end_position` 后 `scanner()->SeekForward(end_position - 1)` 直接跳过，然后再 `Expect(Token::kRightBrace)`，是 O(1) 级的跳过而不是重新解析。

### 3.4 阶段四：堆内化、完成值改写、作用域分析（PostProcessParseResult）

**做什么**

`Parser::PostProcessParseResult` 是解析层的收口，顺序是：

1. `info->set_literal(literal)`、`set_language_mode`。
2. `info->ast_value_factory()->Internalize(isolate)`（仅在 `allow_heap_allocation()` 时）——把 Zone 里的 `AstRawString`/`AstConsString` 一次性映射成堆上的 internalized string。
3. `Rewriter::Rewrite(info, &has_stack_overflow)`——给 script/eval 顶层 body 补「完成值」语义。
4. `DeclarationScope::Analyze(info)`——绑变量、决定 stack/context、算 `ScopeInfo`。
5. 任一步失败就把 `literal` 置空，调用方据此走异常通道。

**关键锚点**

- `Parser::PostProcessParseResult` @ [src/parsing/parser.cc:908](../../../v8/src/parsing/parser.cc#L908)
- `ParseInfo` @ [src/parsing/parse-info.h:229](../../../v8/src/parsing/parse-info.h#L229)
- `Rewriter::Rewrite` @ [src/parsing/rewriter.cc:392](../../../v8/src/parsing/rewriter.cc#L392)
- `Processor::Process` @ [src/parsing/rewriter.cc:125](../../../v8/src/parsing/rewriter.cc#L125)
- `Processor::VisitExpressionStatement` @ [src/parsing/rewriter.cc:156](../../../v8/src/parsing/rewriter.cc#L156)
- `Processor::VisitIterationStatement` @ [src/parsing/rewriter.cc:183](../../../v8/src/parsing/rewriter.cc#L183)
- `DeclarationScope::Analyze` @ [src/ast/scopes.cc:779](../../../v8/src/ast/scopes.cc#L779)
- `DeclarationScope::AllocateVariables` @ [src/ast/scopes.cc:1504](../../../v8/src/ast/scopes.cc#L1504)

**Rewrite 到底改了哪些节点，为什么必须有**

`Rewriter` 不是通用 AST 变换，它只干一件事：**把「语句列表的值」变成显式赋给编译器临时变量 `.result` 的赋值**。具体动作：

- `Processor::VisitExpressionStatement`：`<x>;` → `.result = <x>;`。
- `Processor::VisitIterationStatement`（for/while/do-while/for-in/for-of 共用）：先按 breakable scope 递归改写 body，再在前面插 `.result = undefined`（`AssignUndefinedBefore`），保证「循环没执行完就 break」时完成值是 `undefined` 而不是残留值。
- `Processor::VisitIfStatement` / `VisitWithStatement` / switch 的 case 列表 / try-catch 同理：只有两个分支都必然赋值时才是 `node`，否则包一层 `AssignUndefinedBefore`。
- 早退：`Rewriter::Rewrite` 在 `scope->is_repl_mode_scope() || !(is_script_scope() || is_eval_scope())` 时直接 `return true`（[`src/parsing/rewriter.cc:403-405`](../../../v8/src/parsing/rewriter.cc#L403-L405)），即**函数体和 module 不参与完成值改写**。git 历史里 `db1955942339 [parser] Stop rewriting module bodies`（2024-08-23）把 module scope 加进了这个排除条件，`git blame -L 403,405 src/parsing/rewriter.cc` 可查。

为什么必须有：`eval("1; 2")` 的返回值是 `2`，`eval("if(0){1}")` 是 `undefined`。字节码生成器只会按语句顺序发射，没有「最后一条语句表达式」的概念；把完成值在 AST 上物化成一个真实变量，是让后面的 bytecode/优化器把它当普通赋值处理的唯一低成本做法。代价是 AST 上多一个临时变量，且 REPL 需要特例（`RewriteBody` 被单独抽出来，[`src/parsing/rewriter.h:39`](../../../v8/src/parsing/rewriter.h#L39)）。

**常见误解**

两个坑：其一，「`Rewriter` 会改写整个 AST」——不会，表达式节点在 `Processor` 里是 `UNREACHABLE()`，它只走 statement 层。其二，[`src/parsing/rewriter.h:30`](../../../v8/src/parsing/rewriter.h#L30) 的注释写着「Assumes code has been parsed and scopes have been analyzed」，但 [`src/parsing/parser.cc:937`](../../../v8/src/parsing/parser.cc#L937) 的实际调用顺序是 `Rewrite` 在前、`Analyze` 在后。按代码为准：Rewrite 只要求声明已经进 `Scope`（`NewTemporary` 需要 scope 可用），不要求已完成变量绑定。这条注释自 2010 年 `git blame ea910460bda4` 起未改，属陈旧描述，已记入 open_questions。

### 3.5 阶段五：后台解析的边界

**做什么**

后台解析有两条独立路径，不要混：

1. **整脚本后台/流式编译**。入口是 API 层 `ScriptCompiler::StartStreaming` 建 `BackgroundCompileTask`，或 `Compiler::GetSharedFunctionInfoForScript` 在 `--stress-background-compile` 下走 `CompileScriptOnBothBackgroundAndMainThread`。`BackgroundCompileTask::Run` 起一个 `LocalIsolate(ThreadKind::kBackground)`，自建 `ParseInfo` 与 `Parser`，调 `Parser::ParseOnBackground`。
2. **单函数并行编译**。解析期只在 `FunctionLiteral` 上打一个 `set_should_parallel_compile()` 标记，真正入队发生在字节码生成阶段的 `BytecodeGenerator::AddToEagerLiteralsIfEager` → `LazyCompileDispatcher::Enqueue`。

**关键锚点**

- `BackgroundCompileTask::Run` @ [src/codegen/compiler.cc:1994](../../../v8/src/codegen/compiler.cc#L1994)
- `Parser::ParseOnBackground` @ [src/parsing/parser.cc:3716](../../../v8/src/parsing/parser.cc#L3716)
- `CanBackgroundCompile` @ [src/codegen/compiler.cc:4166](../../../v8/src/codegen/compiler.cc#L4166)
- `Utf16CharacterStream::can_be_cloned_for_parallel_access` @ [src/parsing/scanner.h:188](../../../v8/src/parsing/scanner.h#L188)
- `LazyCompileDispatcher::Enqueue` @ [src/compiler-dispatcher/lazy-compile-dispatcher.cc:161](../../../v8/src/compiler-dispatcher/lazy-compile-dispatcher.cc#L161)
- `BytecodeGenerator::AddToEagerLiteralsIfEager` @ [src/interpreter/bytecode-generator.cc:3701](../../../v8/src/interpreter/bytecode-generator.cc#L3701)

**边界在哪**

- **整脚本后台的硬条件**在 `CanBackgroundCompile`：`!IsModule() && !extension && repl_mode == kNo && compile_options == kNoCompileOptions && natives == NOT_NATIVES_CODE`。注释直说「Remove the module check once background compilation of modules is supported」——也就是说本树上模块不能后台编。另外 `--script-streaming` 是总开关（[`src/flags/flag-definitions.h:3035`](../../../v8/src/flags/flag-definitions.h#L3035)，默认 true）。
- **单函数并行的硬条件**在 `ParseFunctionLiteral`：`can_post_parallel_task = can_preparse && info()->dispatcher() && scanner()->stream()->can_be_cloned_for_parallel_access()`；`should_post_parallel_task` 还要求 `!flags().is_reparse()` 且命中了 `post_parallel_compile_tasks_for_eager_toplevel()` 或 `post_parallel_compile_tasks_for_lazy()`。而 `dispatcher()` 只有 `--lazy-compile-dispatcher` 打开才存在（[`src/execution/isolate.cc:6211`](../../../v8/src/execution/isolate.cc#L6211)），该 flag 是 `DEFINE_EXPERIMENTAL_FEATURE`，**声明值为 false**；两个 `post_parallel_compile_tasks_*` 同样是 experimental feature。所以默认配置下这条路径整体是关的。
- **「哪些事情不能后台做」的判据是 `allow_heap_allocation`**（[`src/parsing/parse-info.h:70`](../../../v8/src/parsing/parse-info.h#L70)）。它 gate 掉了 `Internalize`、`HandleDebugMagicComments`、`MaybeProcessSourceRanges`、sloppy eval 的 `CheckConflictingVarDeclarations`。`Parser::ParseOnBackground` 还把整段解析包在 `isolate->ParkIfOnBackgroundAndExecute(...)` 里，`PostProcessParseResult` 留在 park 之外（因为要 internalize）。

**常见误解**

「后台解析 = 把 `Parser::ParseProgram` 丢到线程池」。不是。后台走的是**另一个函数** `Parser::ParseOnBackground`，它显式把 `parsing_on_main_thread_ = false`，并且顶层脚本分支直接用 `DoParseProgram(/* isolate = */ nullptr, ...)`——isolate 传 nullptr 是编译期强制「你别碰 isolate」的手段。第二个误解是「后台解析结果直接可用」：结果是 `PersistentHandles` 形式，必须回到主线程 `FinalizeBackgroundCompileTask` 才算数。

### 3.6 阶段六：语法错误的抛出通道

**做什么**

解析期从不直接 `isolate->Throw`。所有错误先进 `PendingCompilationErrorHandler`（纯 C++、可后台写），回到主线程后由 `FailWithException` → `PrepareException` 统一物化成 `SyntaxError` 对象并 `isolate->ThrowAt(error, &location)`。

**关键锚点**

- `PendingCompilationErrorHandler::ThrowPendingError` @ [src/parsing/pending-compilation-error-handler.cc:198](../../../v8/src/parsing/pending-compilation-error-handler.cc#L198)
- `PrepareException` @ [src/codegen/compiler.cc:1433](../../../v8/src/codegen/compiler.cc#L1433)
- `Isolate::ThrowAt` @ [src/execution/isolate.cc:2577](../../../v8/src/execution/isolate.cc#L2577)

**为什么这么设计**

- 后台线程不能 new `JSObject`（没有堆权限），所以错误必须先是一个 POD：`MessageTemplate` + 位置 + 参数。`ThrowPendingError` 里才 `factory->NewSyntaxError(...)` 并 `isolate->ThrowAt(error, &location)`——注意 `ThrowAt` 而不是 `Throw`，因为要带上 `MessageLocation`（源码位置），这正是 FLOW-04 里 `Isolate::ThrowAt` @ [src/execution/isolate.cc:2577](../../../v8/src/execution/isolate.cc#L2577) 的同一个通道。
- 栈溢出是另一条路：`ReportErrors` 里 `if (stack_overflow()) isolate->StackOverflow();`，因为栈溢出时连构造错误消息都可能二次溢出。

**常见误解**

「preparser 报的错就是最终错误」。不是。preparser 区分三种状态：无错、`has_error_unidentifiable_by_preparser`（它知道有错但说不出是什么，→ 回滚重解析）、`has_pending_error`（有确切错误，→ 直接采用）。这个三态判断在 `Parser::SkipFunction` 的分支里，也是「惰性解析可以安全否决」的机制来源。

### 3.7 与 `docs/parsing/lazy-parsing-and-preparser.md` 的逐条对照

§1 额外要求「必须有一小节讲该文档与 src/ 是否一致」。逐条核对结果如下（**不一致时以 src/ 为准**）。为避免与锚点表混淆，本节坐标只写「文件:行号」，不写成锚点形式。

- **文档说 eager/lazy 启发式叫 `MustEagerlyCompile`** —— 全树 grep 无此符号，它只出现在该 md 里。代码侧实际是 `Parser::ParseFunctionLiteral`（[src/parsing/parser.cc:2842](../../../v8/src/parsing/parser.cc#L2842)）内 `eager_compile_hint` 的初值计算、`GetEmbedderCompileHint` 回调，再叠加 `can_preparse` / `should_preparse` 两个布尔。**判定：符号不存在，属硬错。**

- **文档说 `PreParser` 由 `track_unresolved_variables_` 控制是否记录未解析变量** —— 全树 grep 无此成员。实际判据是 `Scope::AllowsLazyParsingWithoutUnresolvedVariables`（[src/ast/scopes.cc:1552](../../../v8/src/ast/scopes.cc#L1552)），由 `Parser::AllowsLazyParsingWithoutUnresolvedVariables`（[src/parsing/parser.h:203](../../../v8/src/parsing/parser.h#L203)）包装调用；运行期可从日志事件名 `preparse-no-resolution` / `preparse-resolution`（[src/parsing/parser.cc:3029](../../../v8/src/parsing/parser.cc#L3029)）反推命中了哪一支。**判定：成员不存在，属硬错。**

- **文档说左括号或一元运算符前置会触发 eager** —— 左括号分支在 [src/parsing/parser-base.h:2283](../../../v8/src/parsing/parser-base.h#L2283)，`!` 分支在 [src/parsing/parser-base.h:3811](../../../v8/src/parsing/parser-base.h#L3811)，两者都调 `set_function_is_likely_called()`。**没有找到一元 `+` 的对应分支**；也注意 [src/parsing/parser-base.h:2392](../../../v8/src/parsing/parser-base.h#L2392) 还有一条「逗号分隔的函数列表传递该 flag」的路径。**判定：部分不一致（`+` 未证实）。**

- **文档说 `Parser::SkipFunction` 直接调用 `RestoreScopeAllocationData`** —— `SkipFunction`（[src/parsing/parser.cc:3081](../../../v8/src/parsing/parser.cc#L3081)）实际调用的是 `GetDataForSkippableFunction`。`RestoreScopeAllocationData` 的调用点在 [src/ast/scopes.cc:813](../../../v8/src/ast/scopes.cc#L813)，位于 `DeclarationScope::Analyze`（[src/ast/scopes.cc:779](../../../v8/src/ast/scopes.cc#L779)）内部。**判定：阶段错位，属硬错。**

- **文档说 `PreParserExpression` 是堆外 32 位 bitfield** —— 属实：该类的唯一数据成员是 `uint32_t code_`（[src/parsing/preparser.h:325](../../../v8/src/parsing/preparser.h#L325)）。**判定：一致。**

- **文档说 `ParserBase<Impl>` 用 CRTP 一份文法两个前端** —— 属实：`ParserTypes<Parser>`（[src/parsing/parser.h:101](../../../v8/src/parsing/parser.h#L101)）与 `ParserTypes<PreParser>`（[src/parsing/preparser.h:820](../../../v8/src/parsing/preparser.h#L820)）是同一模板的两个特化。**判定：一致。**

- **文档说序列化/恢复由 `ProducedPreparseData` 与 `ConsumedPreparseData` 完成** —— 流程属实，但类声明位置要注意：`PreparseDataBuilder` 在 [src/parsing/preparse-data.h:99](../../../v8/src/parsing/preparse-data.h#L99)，`ProducedPreparseData` 在同文件 :251，`ConsumedPreparseData` 在同文件 :281；`.cc` 只是实现。**判定：流程一致，文件名引用偏移。**

- **文档说被跳过的内层函数用 Scanner 直接跳到大括号，O(1)** —— 属实：[src/parsing/parser.cc:3115](../../../v8/src/parsing/parser.cc#L3115) 的 `scanner()->SeekForward(end_position - 1)` 之后紧跟 `Expect(Token::kRightBrace)`。**判定：一致。**

- **文档说 `PreParser` 负责报「早期语法错误」** —— 表述过强。注释明说「Finding errors is not the goal of pre-parsing」（[src/parsing/preparser.cc:252](../../../v8/src/parsing/preparser.cc#L252)）；识别不了的错误走 `ReportUnidentifiableError()`，由外层回滚并全量重解析来决定最终错误。**判定：表述需收紧。**

小结：该文档的**架构级描述**（CRTP 单一文法、bitfield 表达式、PreparseData 的存在理由、O(1) 跳过）与 src/ 一致，可以当导航读；但**符号名与调用时序有 3 处硬错、1 处未经证实、1 处表述过强**，照抄会写出错锚点。本文全部锚点以 src/ 实测为准。

## 4. 锚点表

| # | 符号 | 位置 | 说明 |
|---|------|------|------|
| 1 | `ScannerStream::For` | [`src/parsing/scanner-character-streams.cc:1012`](../../../v8/src/parsing/scanner-character-streams.cc#L1012) | 由 source 字符串建字符流 |
| 2 | `Utf16CharacterStream` | [`src/parsing/scanner.h:40`](../../../v8/src/parsing/scanner.h#L40) | 字符流抽象基类 |
| 3 | `Utf16CharacterStream::can_be_cloned_for_parallel_access` | [`src/parsing/scanner.h:188`](../../../v8/src/parsing/scanner.h#L188) | 后台/并行解析的物理判据 |
| 4 | `Scanner` | [`src/parsing/scanner.h:283`](../../../v8/src/parsing/scanner.h#L283) | Scanner 类声明 |
| 5 | `Scanner::Initialize` | [`src/parsing/scanner.cc:246`](../../../v8/src/parsing/scanner.cc#L246) | 初始化并预取首 token |
| 6 | `Scanner::Next` | [`src/parsing/scanner.cc:303`](../../../v8/src/parsing/scanner.cc#L303) | token 推进（旋转 4 槽环） |
| 7 | `Scanner::Scan` | [`src/parsing/scanner-inl.h:527`](../../../v8/src/parsing/scanner-inl.h#L527) | 真正扫描单个 token |
| 8 | `ParserBase` | [`src/parsing/parser-base.h:203`](../../../v8/src/parsing/parser-base.h#L203) | CRTP 文法实现 |
| 9 | `Parser` | [`src/parsing/parser.h:134`](../../../v8/src/parsing/parser.h#L134) | 全量解析特化 |
| 10 | `Parser::ParseProgram` | [`src/parsing/parser.cc:724`](../../../v8/src/parsing/parser.cc#L724) | 脚本解析入口 |
| 11 | `Parser::DoParseProgram` | [`src/parsing/parser.cc:786`](../../../v8/src/parsing/parser.cc#L786) | 建 script/eval/module scope 并解析顶层 |
| 12 | `Parser::InitializeEmptyScopeChain` | [`src/parsing/parser.cc:653`](../../../v8/src/parsing/parser.cc#L653) | Scope 链起点 |
| 13 | `ParserBase<Impl>::NewScriptScope` | [`src/parsing/parser-base.h:853`](../../../v8/src/parsing/parser-base.h#L853) | 建 script scope |
| 14 | `ParserBase<Impl>::NewFunctionScope` | [`src/parsing/parser-base.h:901`](../../../v8/src/parsing/parser-base.h#L901) | 建 FUNCTION_SCOPE |
| 15 | `ParserBase<Impl>::ParseStatementList` | [`src/parsing/parser-base.h:5812`](../../../v8/src/parsing/parser-base.h#L5812) | 语句列表主循环 |
| 16 | `ParserBase<Impl>::ParseFunctionBody` | [`src/parsing/parser-base.h:4939`](../../../v8/src/parsing/parser-base.h#L4939) | 形参初始化块 + body |
| 17 | `Scope` | [`src/ast/scopes.h:128`](../../../v8/src/ast/scopes.h#L128) | 作用域基类 |
| 18 | `DeclarationScope` | [`src/ast/scopes.h:1005`](../../../v8/src/ast/scopes.h#L1005) | 承载 var 的作用域 |
| 19 | `Parser::ParseFunctionLiteral` | [`src/parsing/parser.cc:2842`](../../../v8/src/parsing/parser.cc#L2842) | eager/lazy 判据 + 产出 FunctionLiteral |
| 20 | `Parser::SkipFunction` | [`src/parsing/parser.cc:3081`](../../../v8/src/parsing/parser.cc#L3081) | 消费 PreparseData 或跑 PreParser |
| 21 | `PreParser::PreParseProgram` | [`src/parsing/preparser.cc:64`](../../../v8/src/parsing/preparser.cc#L64) | 惰性路径顶层入口 |
| 22 | `PreParser::PreParseFunction` | [`src/parsing/preparser.cc:98`](../../../v8/src/parsing/preparser.cc#L98) | preparser 函数体入口 |
| 23 | `PreParser::ParseFunctionLiteral` | [`src/parsing/preparser.cc:257`](../../../v8/src/parsing/preparser.cc#L257) | preparser 判定 skippable |
| 24 | `PreParser` | [`src/parsing/preparser.h:866`](../../../v8/src/parsing/preparser.h#L866) | PreParser 类声明 |
| 25 | `PreParserExpression` | [`src/parsing/preparser.h:82`](../../../v8/src/parsing/preparser.h#L82) | 32 位 bitfield 表达式（不建 AST） |
| 26 | `Scope::AllowsLazyParsingWithoutUnresolvedVariables` | [`src/ast/scopes.cc:1552`](../../../v8/src/ast/scopes.cc#L1552) | 决定是否记录未解析变量 |
| 27 | `DeclarationScope::AllowsLazyCompilation` | [`src/ast/scopes.cc:1576`](../../../v8/src/ast/scopes.cc#L1576) | 能否惰性编译 |
| 28 | `PreparseDataBuilder` | [`src/parsing/preparse-data.h:99`](../../../v8/src/parsing/preparse-data.h#L99) | 序列化作用域分配数据 |
| 29 | `ConsumedPreparseData::GetDataForSkippableFunction` | [`src/parsing/preparse-data.h:300`](../../../v8/src/parsing/preparse-data.h#L300) | 取被跳过函数的区间数据 |
| 30 | `BaseConsumedPreparseData<Data>::RestoreScopeAllocationData` | [`src/parsing/preparse-data.cc:626`](../../../v8/src/parsing/preparse-data.cc#L626) | 恢复 context 分配结论 |
| 31 | `PreparseData` | [`src/objects/shared-function-info.h:80`](../../../v8/src/objects/shared-function-info.h#L80) | 堆上的 PreparseData 对象 |
| 32 | `ParseInfo` | [`src/parsing/parse-info.h:229`](../../../v8/src/parsing/parse-info.h#L229) | 跨阶段共享的输入/输出容器 |
| 33 | `Parser::PostProcessParseResult` | [`src/parsing/parser.cc:908`](../../../v8/src/parsing/parser.cc#L908) | Internalize + Rewrite + Analyze |
| 34 | `Rewriter::Rewrite` | [`src/parsing/rewriter.cc:392`](../../../v8/src/parsing/rewriter.cc#L392) | 完成值改写入口 |
| 35 | `Processor::Process` | [`src/parsing/rewriter.cc:125`](../../../v8/src/parsing/rewriter.cc#L125) | 从后往前扫语句列表 |
| 36 | `Processor::VisitExpressionStatement` | [`src/parsing/rewriter.cc:156`](../../../v8/src/parsing/rewriter.cc#L156) | `<x>;` → `.result = <x>;` |
| 37 | `Processor::VisitIterationStatement` | [`src/parsing/rewriter.cc:183`](../../../v8/src/parsing/rewriter.cc#L183) | 循环前置 `.result = undefined` |
| 38 | `DeclarationScope::Analyze` | [`src/ast/scopes.cc:779`](../../../v8/src/ast/scopes.cc#L779) | 绑定变量并分配位置 |
| 39 | `DeclarationScope::AllocateVariables` | [`src/ast/scopes.cc:1504`](../../../v8/src/ast/scopes.cc#L1504) | stack vs context 的最终决定 |
| 40 | `FunctionLiteral` | [`src/ast/ast.h:2343`](../../../v8/src/ast/ast.h#L2343) | 解析层产出 |
| 41 | `BackgroundCompileTask::Run` | [`src/codegen/compiler.cc:1994`](../../../v8/src/codegen/compiler.cc#L1994) | 后台解析任务主体 |
| 42 | `Parser::ParseOnBackground` | [`src/parsing/parser.cc:3716`](../../../v8/src/parsing/parser.cc#L3716) | 后台解析的特化入口 |
| 43 | `CanBackgroundCompile` | [`src/codegen/compiler.cc:4166`](../../../v8/src/codegen/compiler.cc#L4166) | 整脚本后台编译的硬条件 |
| 44 | `LazyCompileDispatcher::Enqueue` | [`src/compiler-dispatcher/lazy-compile-dispatcher.cc:161`](../../../v8/src/compiler-dispatcher/lazy-compile-dispatcher.cc#L161) | 单函数并行编译入队 |
| 45 | `PendingCompilationErrorHandler::ThrowPendingError` | [`src/parsing/pending-compilation-error-handler.cc:198`](../../../v8/src/parsing/pending-compilation-error-handler.cc#L198) | 延迟错误物化点 |
| 46 | `PrepareException` | [`src/codegen/compiler.cc:1433`](../../../v8/src/codegen/compiler.cc#L1433) | 主线程上准备异常 |
| 47 | `Isolate::ThrowAt` | [`src/execution/isolate.cc:2577`](../../../v8/src/execution/isolate.cc#L2577) | 与 FLOW-04 共用的异常通道 |

（共 47 条，全部机械校验通过；其中 Scanner 层 token 推进 = #6/#7，preparser = #21~#25，parser 函数字面量 = #19，Scope 构建 = #12/#13/#14/#17/#18，Rewriter = #34~#37。）

## 5. 多实现说明

解析层是 V8 里「同一件事多份实现」最密集的地方，这里逐组说明本文覆盖到哪一条。

**5.1 全量解析 vs 惰性预解析（本文两条都覆盖）**

| 维度 | `Parser` | `PreParser` |
|---|---|---|
| 产出 | `Expression*`/`Statement*`（Zone AST） | `PreParserExpression`（32 位 bitfield） |
| Scope | 建（主 Zone，或惰性时 `preparser_zone_`） | 建（临时 Zone） |
| 目标 | 生成可用 AST 交给字节码生成 | 语法检查 + 记录变量捕获 |
| 入口 | `Parser::ParseProgram` / `Parser::ParseFunction` | `PreParser::PreParseProgram` / `PreParser::PreParseFunction` |

两者共用 `ParserBase<Impl>` 同一份文法，差别只在 `ParserTypes<Impl>` 的类型映射，所以**不存在「两套文法」**，这也是本文把它们放在同一阶段处理的原因。

**5.2 三种解析驱动方式（本文三条都覆盖，但只有第一种是主线）**

1. 主线程全量解析：`parsing::ParseProgram` → `Parser::ParseProgram`。默认路径。
2. 后台整脚本解析：`BackgroundCompileTask::Run` → `Parser::ParseOnBackground`。受 `CanBackgroundCompile` 限制（模块不行）。
3. 单函数并行编译：解析期只打 `should_parallel_compile` 标记，入队发生在字节码生成期。**默认关闭**（`--lazy-compile-dispatcher` 是 experimental feature，声明 false）。

**5.3 函数字面量有三条构造路径（本文只展开第一条，另两条只提交界）**

1. 源码里的 `function`/箭头函数：`Parser::ParseFunctionLiteral`（普通函数）或 `ParserBase<Impl>::ParseArrowFunctionLiteral`（箭头函数，有自己的 `should_preparse` 计算，[`src/parsing/parser-base.h:5134`](../../../v8/src/parsing/parser-base.h#L5134)）。本文展开普通函数这条，箭头函数只说明它复用 `SkipFunction`。
2. **无源码合成**：`Parser::DefaultConstructor` @ [src/parsing/parser.cc:44](../../../v8/src/parsing/parser.cc#L44)，为没有显式构造函数的 class 合成 `FunctionLiteral`。**本文不展开**——它不经过 Scanner，属于类语义而非解析链路。
3. **类成员初始化器重解析**：`Parser::ParseClassForMemberInitialization` @ [src/parsing/parser.cc:1287](../../../v8/src/parsing/parser.cc#L1287)，会把整个 class body 再扫一遍以收集 function literal id。**本文不展开**——它属于 FLOW-04/FLOW-05 关心的 class fields 落地细节。

**5.4 本文明确不覆盖的相邻解析器**

- `JsonParser`（[`src/json/json-parser.h:331`](../../../v8/src/json/json-parser.h#L331)）**不复用** `ParserBase`，是独立的手写解析器，归 FLOW-10。
- `RegExpParser`（`src/regexp/regexp-parser.cc`）同样是独立的，归 FLOW-10。
- wasm 的 `DecodeWasmModule` 走二进制解码，归 FLOW-11。
- `.tq`/`.js` builtins 被当脚本编译的时序（builtins 在启动期批量编译）归 FLOW-03，本文只在 3.5 提到 `NOT_NATIVES_CODE` 这个后台解析的排除条件。

选这个覆盖面的理由：本文的出口是 `FunctionLiteral`，凡是**不经过 `ParserBase` 也不产出 `FunctionLiteral`** 的解析器都不在这条链上；而合成/重解析路径虽然产出 `FunctionLiteral`，但它们没有「源码 → token」这一段，讲它们会稀释本文「Scanner 到 FunctionLiteral」的主线。

## 6. 与其他流程的衔接

**出 → FLOW-04：`H-PARSE-TO-BYTECODE`**

- from：`Parser::PostProcessParseResult` 结束时通过 `info->set_literal(literal)` 交出的 `FunctionLiteral`（含 `DeclarationScope` 与 body）。
- to：[`BytecodeGenerator::GenerateBytecode @ src/interpreter/bytecode-generator.cc:1788`](../../../v8/src/interpreter/bytecode-generator.cc#L1788)（实测行号与契约一致）。
- 交界的语义：解析层已经把「变量放栈还是放 context」定死（[`DeclarationScope::AllocateVariables @ src/ast/scopes.cc:1504`](../../../v8/src/ast/scopes.cc#L1504)），FLOW-04 的字节码生成直接消费这个结论；`Rewriter` 插入的 `.result` 临时变量在字节码里是一个普通 register/context slot，不是特殊机制。

**出 → FLOW-03：`H-PARSE-TO-BUILTIN`**

- from：脚本级解析由 `Compiler` 调起，`Parser::ParseProgram` 是解析层对外的脚本入口。
- to：[`Compiler::GetSharedFunctionInfoForScript @ src/codegen/compiler.cc:4439`](../../../v8/src/codegen/compiler.cc#L4439)（实测行号与契约一致）。
- 交界的语义：builtins 的 `.tq`/`.js` 在启动期被当作脚本编译，走的是同一条 `GetSharedFunctionInfoForScript` → `parsing::ParseProgram` 链路，但 `NativesFlag` 非 `NOT_NATIVES_CODE`，因此被 `CanBackgroundCompile` 排除在后台解析之外。

**入（无冻结 anchor_id，仅说明上游）**

上游调用者是 [`Compiler::CompileToplevel @ src/codegen/compiler.cc:1607`](../../../v8/src/codegen/compiler.cc#L1607)（脚本级）与 [`Compiler::Compile @ src/codegen/compiler.cc:3245`](../../../v8/src/codegen/compiler.cc#L3245)（单函数惰性编译，由 [`Runtime_CompileLazy @ src/runtime/runtime-compiler.cc:228`](../../../v8/src/runtime/runtime-compiler.cc#L228) 触发）。这两条属于 FLOW-02 / FLOW-04 的范围，本文只在此说明「解析层不是自己启动的」。

## 7. open_questions

1. `docs/parsing/lazy-parsing-and-preparser.md` 第 1 节把 eager/lazy 启发式标注为 `MustEagerlyCompile`，但 `src/` 全树 grep 不到该符号（只在该 md 出现）。无法对应到任何函数，故本文改用 `Parser::ParseFunctionLiteral` 里 `eager_compile_hint` 的实际计算分支来描述。
2. 同一文档提到 `track_unresolved_variables_` 开关。`src/` 全树 grep 不到该成员；实际区分由 [`Scope::AllowsLazyParsingWithoutUnresolvedVariables @ src/ast/scopes.cc:1552`](../../../v8/src/ast/scopes.cc#L1552) 完成（日志事件名 `preparse-no-resolution` / `preparse-resolution` 可佐证）。文档与代码不一致，以代码为准。
3. 同一文档说 `(function(){})()` 与 `!function(){}()`（以及用 `+` 的变体）都会触发 eager。代码里只找到 `op == Token::kNot` 的分支（[`src/parsing/parser-base.h:3811`](../../../v8/src/parsing/parser-base.h#L3811)）和左括号分支（[`src/parsing/parser-base.h:2283`](../../../v8/src/parsing/parser-base.h#L2283)），未找到一元 `+` 的对应判断。
4. 同一文档说「`Parser::SkipFunction` calls `ConsumedPreparseData::RestoreScopeAllocationData`」。实测 `SkipFunction` 调的是 `GetDataForSkippableFunction`（并设 `SetMustUsePreparseData()`、`set_is_skipped_function(true)`），而 `RestoreScopeAllocationData` 是由 [`DeclarationScope::Analyze @ src/ast/scopes.cc:779`](../../../v8/src/ast/scopes.cc#L779) 内部（[`src/ast/scopes.cc:813`](../../../v8/src/ast/scopes.cc#L813)）调起的。两者不在同一个阶段，文档这一句的时序描述不准确。
5. [`src/parsing/rewriter.h:30`](../../../v8/src/parsing/rewriter.h#L30) 注释声称「Assumes code has been parsed and scopes have been analyzed」，但 [`src/parsing/parser.cc:937`](../../../v8/src/parsing/parser.cc#L937) 的实际顺序是 `Rewriter::Rewrite` 先于 `DeclarationScope::Analyze`。注释自 2010 年（`git blame ea910460bda4`）未改，属陈旧描述；无法从代码确认哪一方是权威语义。
6. [`src/parsing/preparser.cc:138`](../../../v8/src/parsing/preparser.cc#L138) 的注释仍写「errors are retrieved separately by Parser::SkipLazyFunctionBody」，该函数在当前树不存在（实际为 `Parser::SkipFunction`），属陈旧注释。
7. 无法确认 `--max-lazy`、`--lazy-eval`、`--lazy-streaming` 等 flag 在真实脚本上的实际 lazy 覆盖率，也无法用 `--log-function-events` 观察 `full-parse` / `preparse-resolution` / `preparse-no-resolution` 三类事件的比例——本树不能运行 d8。
8. 后台流式编译的 chunk 切分与 `ChunkedStream` 的 `ReadBlock` 时机需要运行期观察；本文只能从 `can_be_cloned()` / `can_access_heap()` 两个静态判据说明可行性。
9. `Parser::ParseClassForMemberInitialization`（[`src/parsing/parser.cc:1287`](../../../v8/src/parsing/parser.cc#L1287)）会把 class body 重扫一遍，其与 lazy parsing 的交互（重扫时 `mode_` 被设成什么）本文未展开，留待 FLOW-04/FLOW-05 交叉确认。
