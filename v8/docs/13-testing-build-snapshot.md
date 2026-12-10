---
doc_id: FLOW-13
title: 测试体系、构建与快照
owner: flow-build-test
status: done
confidence: high
source_root: /home/edwin/SourceCode/v8
source_rev: db3346ac740
v8_version: 16.1.0
scope_in:
  - "tools/testrunner/（91 个 .py：standard_runner / base_runner / local/testsuite / local/statusfile / objects/testcase / testproc/*）"
  - "tools/run-tests.py（20 行转发器）"
  - "test/（22 个目录、18 个 .status、18 个 testcfg.py）"
  - "tools/dev/gm.py（974 行，gn/ninja + run-tests.py 封装）"
  - "BUILD.gn 的目标结构（v8_executable / v8_static_library / v8_source_set / v8_component / group）"
  - "src/snapshot/（Snapshot::Create / Snapshot::Initialize / 各 serializer / mksnapshot main / code cache）"
  - "test/unittests（gtest 643 个 .cc）与 test/fuzzer、test/fuzzilli"
scope_out:
  - "CI/bot 配置（infra/、Swarming、mb 配置）——只在正文说明测试运行器的 swarming 分支存在，不展开"
  - "third_party/ 依赖（ICU、zlib、googletest 源码本树缺失）"
  - "实际执行任何构建或测试（本树无 build/、buildtools/、out/）"
  - "experimental/（446 文件，只在最后一小节说明定位，本项目 14 条流程都不覆盖）"
entry_anchor: "StandardTestRunner @ tools/testrunner/standard_runner.py:69"
exit_anchor:  "Snapshot::Create @ src/snapshot/snapshot.cc:406"
handoff:
  - peer: FLOW-02
    direction: in
    anchor_id: "H-BOOT-TO-BUILTINS"
    from: "Isolate::Init 在 create_heap_objects=false 时走反序列化分支，不编译 builtins"
    to:   "SetupIsolateDelegate::SetupBuiltins @ src/init/setup-isolate-full.cc:23"
  - peer: FLOW-03
    direction: in
    anchor_id: "H-BOOT-TO-BUILTINS"
    from: "builtins 的“编译 vs 反序列化”分叉就在 SetupBuiltins 的 compile_builtins 形参上"
    to:   "SetupIsolateDelegate::SetupBuiltins @ src/init/setup-isolate-full.cc:23"
  - peer: FLOW-02
    direction: in
    anchor_id: "H-BOOT-TO-HEAP"
    from: "同一分叉的另一半：Heap::SetUp 是否要现场造堆"
    to:   "Heap::SetUp @ src/heap/heap.cc:5276"
unverifiable:
  - "无法编译运行验证（本树无 build/、buildtools/、out/，无 d8、无 v8_unittests、无 mksnapshot 可执行文件）"
  - "无法实测任何套件的用例数/耗时：test/test262/data、test/mozilla/data、test/benchmarks/data、test/wasm-js/tests、test/wasm-spec-tests/tests 在本树均缺失（由 DEPS/gclient sync 拉取），因此这些套件在运行期会 0 用例"
  - "无法验证 .status 文件里条件表达式的**运行期**取值：变量来自 out/<arch>.<mode>/v8_build_config.json，该文件由 GN 构建期生成，本树没有 out/"
  - "无法验证 snapshot 的字节级布局与体积：只能读序列化代码，不能生成 blob"
  - "无法确认 testsuite 在 Android/iOS 上的行为（local/context.py 的 AndroidOSContext 只是静态阅读）"
open_questions:
  - "test/torque/ 与 test/memory/ 两个目录既无 testcfg.py，也不被 tools/testrunner 任何代码列出：前者是 Torque 源码（test/torque/test-torque.tq 被 BUILD.gn:2496 编进 torque_files），后者是 test/memory/Memory.json 性能配置 + run.js，由 tools/run_perf.py 的 suite 位置参数驱动。二者算不算“测试套件”取决于定义口径，本文按“目录 + 是否有 testcfg.py”如实标注，未强行归并"
  - "test/js-perf-test 同样无 testcfg.py，靠 tools/run_perf.py 跑（docs/test.md 记为 microbenchmark）；它是否属于 22 个“套件”之一，契约未规定，本文按目录存在即列出"
  - "SnapshotCreatorImpl::CreateBlob 之前调用了 Snapshot::ClearReconstructableDataForSerialization，导致默认快照里函数没有已编译代码（kClear）。若嵌入者传 FunctionCodeHandling::kKeep，快照里会保留顶层函数代码——本树没有能验证体积差异的构建产物，体积与收益未能实测"
  - "V8_ENABLE_GEARBOX / V8_STATIC_ROOTS 等编译期开关会改变 ReadOnlySerializer 与 mksnapshot 的行为；本树无 out/，无法确认这些开关在这份源码的默认取值，只按 #if 分支分别注明"
  - "gm.py 在缺 build/ 的树里具体在哪一行首次失败：静态阅读显示需要 gn gen，但 gn 依赖 //build/config/BUILDCONFIG.gn（.gn:18），该路径由 depot_tools/Chromium 提供、本树没有；究竟报“找不到 BUILD.gn 导入”还是先报 gclient 缺失，需要实际执行才能确定，本文只给代码路径推断"
  - "PresubmitCheck 的触发条件未确认：它被 tools/v8_presubmit.py:767 调用、能抓“status 里写了不存在的测试名”与“重复 key”，但抓不到“漏写”；何时被调起由 depot_tools 决定，本树无 infra/"
  - "test/debugging 的 d8 依赖强度：PYTestCase._get_cmd_params 把 shell_dir/d8 塞进参数，但 debugging.status 只有 1 处 SKIP，它默认跑还是整体跳过取决于条件表达式，本树无 v8_build_config.json 无法求值"
  - "5 个套件（test262/mozilla/benchmarks/wasm-js/wasm-spec-tests）的数据目录缺失，其真实用例规模无法统计；JSTestLoader 对不存在目录的 os.walk 返回空，推测会静默产出空集合而非报错，未实测"
---

# FLOW-13 测试体系、构建与快照

## 1. 一句话总览

这条流程从 [`tools/testrunner/standard_runner.py:69`](../../../v8/tools/testrunner/standard_runner.py#L69) 的 `StandardTestRunner` 进入（用户敲 `tools/run-tests.py` 时唯一被执行的东西），
向下经 `base_runner.BaseTestRunner.execute` → `testsuite.TestSuite.Load` 把 `test/<suite>/testcfg.py` 当模块动态载入，
由每个 `testcfg.py` 的 `TestSuite` 子类回答"怎么枚举用例、用哪个 shell、怎么判定期望结果"，
再由 `testproc/` 的处理器链（load → filter → variant → shard → timeout → exec）把用例变成进程；
构建侧由 `tools/dev/gm.py` 把 `gn gen` + `autoninja` + `tools/run-tests.py` 串起来；
而"为什么第一次启动不用编译 builtins"由 `src/snapshot/` 回答——[`Snapshot::Create @ src/snapshot/snapshot.cc:406`](../../../v8/src/snapshot/snapshot.cc#L406)
依次驱动 ReadOnly / SharedHeap / Startup / Context 四个序列化器，产出一个自包含的 blob，
启动时 [`Snapshot::Initialize @ src/snapshot/snapshot.cc:180`](../../../v8/src/snapshot/snapshot.cc#L180) 把它拆回 4 段交给 `Isolate::InitWithSnapshot`。
中间跨了 4 层：**测试编排（Python）→ 构建图（GN）→ 快照序列化（C++，进程外工具 mksnapshot）→ Isolate 反序列化（C++ 运行时）**。

## 2. 时序图

```mermaid
sequenceDiagram
    participant U as "tools/run-tests.py"
    participant STR as StandardTestRunner
    participant BR as BaseTestRunner
    participant TS as TestSuite
    participant CFG as "test/*/testcfg.py"
    participant TC as D8TestCase
    participant EX as ExecutionProc
    participant D8 as d8

    U->>STR: execute()
    STR->>BR: _load_build_config()
    Note over BR: 读 out/<arch>.<mode>/v8_build_config.json<br/>base_runner.py:433
    BR->>STR: _load_testsuite_generators()
    STR->>TS: TestSuite.Load(ctx, root, test_config)
    Note over TS: importer 载入 testcfg.py<br/>testsuite.py:248
    TS->>CFG: module.TestSuite(...)
    CFG-->>TS: _test_loader_class / _test_class
    STR->>TS: load_tests_from_disk(variables)
    Note over TS: StatusFile(self.status_file())<br/>testsuite.py:265 / :286
    TS-->>STR: TestGenerator(heavy, slow, remaining)
    STR->>EX: execproc.run(requirement)
    EX->>TC: _create_cmd(ctx, params, env, timeout)
    Note over TC: shell_dir / get_shell()<br/>testcase.py:517
    TC->>D8: d8 --test ... mjsunit.js test.js
    D8-->>TC: exit_code + stdout/stderr
    TC-->>STR: OutProc 判定 PASS/FAIL
```

构建与快照侧的时序（同一流程的另一半，独立于测试运行器）：

```mermaid
sequenceDiagram
    participant GM as "tools/dev/gm.py"
    participant GN as "gn gen"
    participant NJ as autoninja
    participant MS as mksnapshot
    participant SC as Snapshot
    participant IS as Isolate

    GM->>GN: _call("gn gen out/x64.release")
    GM->>NJ: _call("autoninja -C out/x64.release d8")
    NJ->>MS: 运行 mksnapshot（run_mksnapshot 动作）
    MS->>SC: CreateSnapshotDataBlob → SnapshotCreatorImpl::CreateBlob
    SC->>SC: ReadOnlySerializer::Serialize
    SC->>SC: StartupSerializer::SerializeStrongReferences
    SC->>SC: ContextSerializer::Serialize（每个 context 一次）
    SC->>SC: StartupSerializer::SerializeWeakReferencesAndDeferred
    SC->>SC: SharedHeapSerializer::FinalizeSerialization
    SC-->>MS: snapshot_blob.bin（+ embedded.S）
    Note over IS: 运行时：Snapshot::Initialize 抽出 4 段
    IS->>IS: InitWithSnapshot → create_heap_objects=false
    IS->>IS: SetupBuiltins(this, false)  ← 不编译，只反序列化
```

## 3. 分阶段正文

### 3.1 阶段一：测试运行器的三层结构（runner → suite → testcfg）

- **做什么**：`tools/run-tests.py` 是一个 20 行的转发器，全部逻辑在 `tools/testrunner/`。分层是：
  1. **`BaseTestRunner` / `StandardTestRunner`**：处理命令行、找构建产物目录、读 `v8_build_config.json`、决定 suite 列表、装配处理器链。
  2. **`TestSuite`**：每个套件一个子类，由 `testcfg.py` 提供，负责"用例怎么枚举、用例对象是哪个类、变体怎么生成"。
  3. **`TestCase`**：一个用例 = 一条待执行命令 + 一套期望结果判定（`OutProc`）。
- **关键锚点**：
  - [`StandardTestRunner @ tools/testrunner/standard_runner.py:69`](../../../v8/tools/testrunner/standard_runner.py#L69)
  - [`BaseTestRunner.execute @ tools/testrunner/base_runner.py:176`](../../../v8/tools/testrunner/base_runner.py#L176)
  - [`BaseTestRunner._load_testsuite_generators @ tools/testrunner/base_runner.py:639`](../../../v8/tools/testrunner/base_runner.py#L639)
  - [`TestSuite @ tools/testrunner/local/testsuite.py:244`](../../../v8/tools/testrunner/local/testsuite.py#L244)
  - [`TestSuite.Load @ tools/testrunner/local/testsuite.py:246`](../../../v8/tools/testrunner/local/testsuite.py#L246)
  - [`load_module_from_path @ tools/testrunner/local/testsuite.py:248`](../../../v8/tools/testrunner/local/testsuite.py#L248)（`testcfg.py` 就是这样变成模块的）
  - [`TestSuite.load_tests_from_disk @ tools/testrunner/local/testsuite.py:286`](../../../v8/tools/testrunner/local/testsuite.py#L286)
  - [`TestSuite.status_file @ tools/testrunner/local/testsuite.py:265`](../../../v8/tools/testrunner/local/testsuite.py#L265)
  - [`TestProc @ tools/testrunner/testproc/base.py:39`](../../../v8/tools/testrunner/testproc/base.py#L39)
  - [`TestProcFilter @ tools/testrunner/testproc/base.py:169`](../../../v8/tools/testrunner/testproc/base.py#L169)
  - [`StatusFileFilterProc @ tools/testrunner/testproc/filter.py:12`](../../../v8/tools/testrunner/testproc/filter.py#L12)
  - [`NameFilterProc @ tools/testrunner/testproc/filter.py:64`](../../../v8/tools/testrunner/testproc/filter.py#L64)
  - [`LoadProc @ tools/testrunner/testproc/loader.py:7`](../../../v8/tools/testrunner/testproc/loader.py#L7)
  - [`ExecutionProc @ tools/testrunner/testproc/execution.py:25`](../../../v8/tools/testrunner/testproc/execution.py#L25)
- **为什么这么设计**：`TestSuite.Load` 用 `importlib.util.spec_from_file_location` 把 `testcfg.py` 当模块加载，
  意味着**新增一个套件不需要改 runner 的任何代码**——只要 `test/` 下有一个目录、目录里有 `testcfg.py`、里面定义 `TestSuite` 就够了。
  `testcfg.py` 必须实现的钩子只有两个（[`testrunner/local/testsuite.py:272`](../../../v8/tools/testrunner/local/testsuite.py#L272) 的 `_test_loader_class` 与 `:323` 的 `_test_class`），
  可选覆盖 `_variants_gen_class`（`:305`）与 `_test_combiner_class`（`:317`）。
  这套"约定优于注册"的代价是：suite 列表来自 `utils.GetSuitePaths(test_root)` 的 `os.listdir`，
  它**只判断是不是目录、完全不看有没有 testcfg.py**——所以 `test/common`、`test/js-perf-test`、`test/memory`、`test/torque` 也会被列进去，
  但它们没有 `testcfg.py`，一旦被显式指定为 suite 就会在 `load_module_from_path` 处失败。
  [`base_runner.TEST_MAP @ tools/testrunner/base_runner.py:38`](../../../v8/tools/testrunner/base_runner.py#L38) 用白名单把默认/分组套件限制在真正能跑的集合里，绕开了这个坑。
- **常见误解**：以为 `tools/run-tests.py` 是主程序、`tools/testrunner/` 是库。实际相反：
  `run-tests.py` 只有一行有效代码（调用 `StandardTestRunner().execute()`），真正的入口是 `StandardTestRunner`；
  而 `StandardTestRunner` 也不是唯一 runner——[`num_fuzzer.NumFuzzer @ tools/testrunner/num_fuzzer.py:31`](../../../v8/tools/testrunner/num_fuzzer.py#L31) 是同一基类的另一个 runner，
  通过 `--framework=num_fuzzer` 切换，默认套件只有 `mjsunit`/`webkit`/`benchmarks`。

### 3.2 阶段二：22 个套件的实际分工（实测表）

- **做什么**：把 `test/` 下 22 个目录（`ls -d test/*/ | wc -l` 实测 = 22）按"用例形态 / 有无 testcfg.py / 规模 / 是否需要 d8"四个维度实测归类。
  先给结论：**22 个目录里只有 18 个是 testrunner 意义上的套件**（有 `testcfg.py` + `.status`），另 4 个是共享基座、编译期输入或 run_perf 驱动的基准。
  规模一律用 `find test/<suite> -type f | wc -l` 计数（`.js`/`.cc` 列另用 `-name` 过滤单独数）。
- **关键锚点**（每个套件一个"它用什么 shell"的锚点）：
  - [`D8TestCase @ tools/testrunner/objects/testcase.py:667`](../../../v8/tools/testrunner/objects/testcase.py#L667)（`get_shell` 返回 `"d8"`，`_get_shell_flags` 返回 `['--test']`）
  - [`D8TestCase.get_shell @ tools/testrunner/objects/testcase.py:668`](../../../v8/tools/testrunner/objects/testcase.py#L668)
  - [`TestCase.get_shell @ tools/testrunner/objects/testcase.py:503`](../../../v8/tools/testrunner/objects/testcase.py#L503)（基类抛 `NotImplementedError`，子类必须实现）
  - [`SHELL = "v8_unittests" @ test/unittests/testcfg.py:20`](../../../v8/test/unittests/testcfg.py#L20)
  - [`SHELL = 'bigint_shell' @ test/bigint/testcfg.py:9`](../../../v8/test/bigint/testcfg.py#L9)
  - [`SHELL = 'mkgrokdump' @ test/mkgrokdump/testcfg.py:10`](../../../v8/test/mkgrokdump/testcfg.py#L10)
  - [`SHELL = "wasm_api_tests" @ test/wasm-api-tests/testcfg.py:12`](../../../v8/test/wasm-api-tests/testcfg.py#L12)
  - [`TestCase.get_shell @ test/fuzzer/testcfg.py:68`](../../../v8/test/fuzzer/testcfg.py#L68)（拼成 `v8_simple_<subdir>_fuzzer`）
  - [`TestCase.get_shell @ test/fuzzilli/testcfg.py:50`](../../../v8/test/fuzzilli/testcfg.py#L50)（`v8_fuzzilli_test`）
  - [`TestCase.get_shell @ test/inspector/testcfg.py:55`](../../../v8/test/inspector/testcfg.py#L55)（`inspector-test`）
  - [`PYTestCase.get_shell @ test/debugging/testcfg.py:19`](../../../v8/test/debugging/testcfg.py#L19)（`Path(sys.executable).stem`，即 python 自身）
  - [`TestCase._create_cmd @ tools/testrunner/objects/testcase.py:517`](../../../v8/tools/testrunner/objects/testcase.py#L517)（`shell_dir` 拼成的可执行文件路径）
  - [`platform_shell @ tools/testrunner/local/context.py:38`](../../../v8/tools/testrunner/local/context.py#L38)（Linux/mac 是 `outdir / shell`；Windows 加 `.exe`）
  - 各套件 testcfg 的 `TestSuite` 子类：[`TestSuite @ test/mjsunit/testcfg.py:67`](../../../v8/test/mjsunit/testcfg.py#L67)、[`TestSuite @ test/unittests/testcfg.py:93`](../../../v8/test/unittests/testcfg.py#L93)、
    [`TestSuite @ test/test262/testcfg.py:146`](../../../v8/test/test262/testcfg.py#L146)、[`TestSuite @ test/wasm-spec-tests/testcfg.py:63`](../../../v8/test/wasm-spec-tests/testcfg.py#L63)、[`TestSuite @ test/fuzzer/testcfg.py:45`](../../../v8/test/fuzzer/testcfg.py#L45)、
    [`TestSuite @ test/fuzzilli/testcfg.py:26`](../../../v8/test/fuzzilli/testcfg.py#L26)、[`TestSuite @ test/bigint/testcfg.py:37`](../../../v8/test/bigint/testcfg.py#L37)、[`TestSuite @ test/mkgrokdump/testcfg.py:18`](../../../v8/test/mkgrokdump/testcfg.py#L18)、
    [`TestSuite @ test/wasm-api-tests/testcfg.py:58`](../../../v8/test/wasm-api-tests/testcfg.py#L58)、[`TestSuite @ test/debugging/testcfg.py:88`](../../../v8/test/debugging/testcfg.py#L88)、[`TestSuite @ test/inspector/testcfg.py:29`](../../../v8/test/inspector/testcfg.py#L29)、
    [`TestSuite @ test/message/testcfg.py:36`](../../../v8/test/message/testcfg.py#L36)、[`TestSuite @ test/filecheck/testcfg.py:10`](../../../v8/test/filecheck/testcfg.py#L10)、[`TestSuite @ test/benchmarks/testcfg.py:100`](../../../v8/test/benchmarks/testcfg.py#L100)、
    [`TestSuite @ test/intl/testcfg.py:43`](../../../v8/test/intl/testcfg.py#L43)、[`TestSuite @ test/mozilla/testcfg.py:77`](../../../v8/test/mozilla/testcfg.py#L77)、[`TestSuite @ test/webkit/testcfg.py:43`](../../../v8/test/webkit/testcfg.py#L43)、
    [`TestSuite @ test/wasm-js/testcfg.py:39`](../../../v8/test/wasm-js/testcfg.py#L39)

**22 个套件实测表**（规模为 `find test/<suite> -type f | wc -l` 的实测值，"js/cc" 列为同名后缀计数）：

| # | 套件目录 | 用例形态 | testcfg.py | .status | 实测文件数 | .js | .cc | 是否需要 d8 | 说明 |
|---|---------|---------|-----------|---------|-----------|-----|-----|------------|------|
| 1 | `test/mjsunit` | `.js` / `.mjs` | 有（269 行） | 有（3871 行） | 10468 | 10101 | 0 | **需要 d8** | 主力 JS 语义测试；D8TestCase，自动前置 `mjsunit.js` |
| 2 | `test/unittests` | 编译出的 gtest 二进制 | 有（143 行） | 有（1156 行） | 838 | 0 | 643 | 不需要（跑 `v8_unittests`） | C++ 单元测试，用 `--gtest_list_tests` 枚举用例 |
| 3 | `test/inspector` | `.js`（CDP 驱动） | 有（70 行） | 有（441 行） | 1936 | 961 | 6 | 不需要（跑 `inspector-test`） | 走真实 inspector 消息循环，非 `d8 --enable-inspector` |
| 4 | `test/webkit` | `.js` | 有（91 行） | 有（166 行） | 1095 | 548 | 0 | **需要 d8** | 照抄 WebKit 的 LayoutTests 子集；`// Files:` 注释列出附加脚本 |
| 5 | `test/test262` | `.js`（TC39 官方） | 有（286 行） | 有（1060 行） | 37（**数据缺失**） | 18 | 0 | **需要 d8** | 用例主体在 `test/test262/data`，本树无该目录（DEPS 拉取） |
| 6 | `test/message` | `.js`（负例，比对 stderr） | 有（88 行） | 有（207 行） | 796 | 344 | 0 | **需要 d8** | 期望"报错文案"，`outproc/message.py` 比对 |
| 7 | `test/intl` | `.js` | 有（92 行） | 有（124 行） | 325 | 320 | 0 | **需要 d8** | 依赖 ICU；`noi18n` 为真时整个 intl 从 TEST_MAP 移除 |
| 8 | `test/debugging` | `.py`（内含 d8 命令） | 有（94 行） | 有（12 行） | 21 | 4 | 0 | 间接需要（shell 是 python，参数里带 `-- <outdir>/d8`） | Wasm gdb-server 协议测试 |
| 9 | `test/filecheck` | `.js`（LLVM FileCheck 断言） | 有（46 行） | 有（121 行） | 45 | 42 | 0 | **需要 d8** | 2025 年新增；`outproc/filecheck.py` 调 `vpython3 -m filecheck` |
| 10 | `test/fuzzer` | `.cc`（libFuzzer）+ `.wasm` 语料 | 有（74 行） | 有（46 行） | 107 | 1 | 28 | 不需要（跑 `v8_simple_<x>_fuzzer`） | 每个子目录一个 fuzzer 目标；本树 19 个 wasm 语料 |
| 11 | `test/fuzzilli` | 外部 Fuzzilli 生成语料 | 有（51 行） | 有（5 行） | 8 | 0 | 1 | 不需要（跑 `v8_fuzzilli_test`） | REPRL 协议外壳（`libreprl.c`）；仅 `v8_fuzzilli` 开启时构建 |
| 12 | `test/wasm-js` | `.any.js`（WPT 风格） | 有（114 行） | 有（136 行） | 10（**数据缺失**） | 4 | 0 | **需要 d8** | 用 `tests.tar.gz.sha1` 从 bucket 拉 `tests/`，本树无该目录 |
| 13 | `test/wasm-spec-tests` | `.wast`/`.js`（官方 spec） | 有（84 行） | 有（184 行） | 6（**数据缺失**） | 0 | 0 | **需要 d8** | 同上；11 个 proposal 各有独立 flag 映射 |
| 14 | `test/wasm-api-tests` | `.cc`（wasm-c-api） | 有（78 行） | 有（17 行） | 19 | 0 | 14 | 不需要（跑 `wasm_api_tests`） | gtest 风格枚举，链接 `third_party/wasm-api` |
| 15 | `test/benchmarks` | `.js`（kraken/octane/sunspider） | 有（137 行） | 有（191 行） | 20（**数据缺失**） | 0 | 11 | **需要 d8** | 只测**正确性**不产出分数（`docs/test.md` 明说）；`data/` 由 DEPS 拉取 |
| 16 | `test/mozilla` | `.js` | 有（118 行） | 有（1054 行） | 4（**数据缺失**） | 1 | 0 | **需要 d8** | `data/` 由 DEPS 拉取；前缀 `mozilla-shell-emulation.js` |
| 17 | `test/bigint` | 自定义 C++ shell 的内置用例 | 有（50 行） | 有（5 行） | 5 | 0 | 1 | 不需要（跑 `bigint_shell`） | 用例名由 `bigint_shell --list` 输出决定 |
| 18 | `test/mkgrokdump` | 单用例（跑二进制） | 有（45 行） | 有（12 行） | 6 | 0 | 1 | 不需要（跑 `mkgrokdump`） | 输出回写 `tools/v8heapconst.py`（`gm.py` 的 `run_tests` 里特殊处理） |
| 19 | `test/common` | **无 testcfg，不是套件** | **无** | 无 | 29 | 0 | 5 | — | 共享测试基座（`call-tester.h`、`wasm-run-utils.h` 等），被 unittests/fuzzer 引用 |
| 20 | `test/js-perf-test` | `.js` + `*.json` 配置 | **无** | 无 | 312 | 295 | 0 | **需要 d8**（由 `tools/run_perf.py` 驱动） | 微基准，不走 testrunner；本树 14 个 `.json` |
| 21 | `test/torque` | `.tq` 源码 | **无** | 无 | 2 | 0 | 0 | — | 只有 `test-torque.tq` + `OWNERS`；`.tq` 被 `BUILD.gn` 编进 Torque 输入，不是独立套件 |
| 22 | `test/memory` | `.js` + `Memory.json` | **无** | 无 | 2 | 1 | 0 | **需要 d8**（由 `run_perf.py` 驱动） | 只跑 `%ProfileCreateSnapshotDataBlob()`，比对序列化体积 |

> 上表恰好 22 行，对应 `ls -d test/*/` 实测的 22 个目录。三个计数需要分开看，别混：
> **22 个目录**；**18 个有 `testcfg.py`**（恰好等于 18 个 `.status` 文件数——没有 testcfg 就没有 status）；
> **4 个无 `testcfg.py`**（#19 common、#20 js-perf-test、#21 torque、#22 memory），它们不是 testrunner 意义上的套件。
> 其中 5 个目录（#5 test262、#12 wasm-js、#13 wasm-spec-tests、#15 benchmarks、#16 mozilla）的用例数据目录
> 在本树**缺失**（由 DEPS/gclient 或 GCS bucket 拉取），所以"实测文件数"很小且不代表真实用例规模——
> 详见 open_questions 第 5 条。

- **为什么这么设计**：
  - **两种枚举范式**。JS 类套件用 [`JSTestLoader @ tools/testrunner/local/testsuite.py:196`](../../../v8/tools/testrunner/local/testsuite.py#L196)（扫目录找 `.js`/`.mjs`，扩展名可覆盖，
    如 wasm-js 只认 `.any.js`）；C++ 类套件用 `TestLoader` 重写 `_list_test_filenames`，**让被测二进制自己报出用例名**——
    [`test/unittests/testcfg.py:49`](../../../v8/test/unittests/testcfg.py#L49) 用 `--gtest_list_tests`，`test/bigint/testcfg.py` 用 `--list`。
    这样测试列表永远和二进制真实内容一致，代价是**必须先构建成功才能列出用例**（枚举期就要执行二进制）。
  - **"是否需要 d8"的决定点是 `get_shell()` 而不是套件名**。只有继承 `D8TestCase` 的 10 个套件自动拿到 `d8`；
    `test/debugging` 的 shell 是 python 自己，真正的 d8 路径被塞进参数里（`['--', shell_dir / 'd8']`）。
  - **数据与代码分离**。test262/mozilla/benchmarks/wasm-js/wasm-spec-tests 的用例主体不在仓库里，
    由 `DEPS` 的 `gclient sync` 或 GCS bucket 拉取；这也是"22 个目录里有 5 个在本树是空壳"的原因。
- **常见误解**：把 `test/` 下目录数当成"套件数"并以为都能直接 `run-tests.py <name>`。
  实测：`utils.GetSuitePaths` 只判断目录，4 个目录（common/js-perf-test/torque/memory）没有 `testcfg.py`，
  显式点名会在 `TestSuite.Load` 里抛 `FileNotFoundError`；反过来，`TEST_MAP` 里的名字（如 `bot_default`）展开后才是可跑的套件列表。
  另一个常见误解是以为 `test/unittests` 走的是 `d8`——它跑的是 `v8_unittests` 可执行文件，一个用例一条进程（或用 fork server）。

### 3.3 阶段三：`.status` 文件——18 个文件的语法、语义与"跳过"的全部原因

- **做什么**：`.status` 是**期望结果的声明式覆盖层**，格式本身是 Python 字面量（用 `eval` 求值），
  结构是 `[CONDITION, {测试名或前缀: [outcome, ...]}]` 的列表。
- **关键锚点**：
  - [`StatusFile @ tools/testrunner/local/statusfile.py:80`](../../../v8/tools/testrunner/local/statusfile.py#L80)
  - [`StatusFile.get_outcomes @ tools/testrunner/local/statusfile.py:90`](../../../v8/tools/testrunner/local/statusfile.py#L90)
  - [`ReadStatusFile @ tools/testrunner/local/statusfile.py:240`](../../../v8/tools/testrunner/local/statusfile.py#L240)（docstring 里就是语法定义）
  - [`ReadContent @ tools/testrunner/local/statusfile.py:236`](../../../v8/tools/testrunner/local/statusfile.py#L236)（`eval(content, KEYWORDS)`）
  - [`_EvalExpression @ tools/testrunner/local/statusfile.py:162`](../../../v8/tools/testrunner/local/statusfile.py#L162)
  - [`_ParseOutcomeList @ tools/testrunner/local/statusfile.py:193`](../../../v8/tools/testrunner/local/statusfile.py#L193)
  - 关键字常量：[`SKIP @ tools/testrunner/local/statusfile.py:47`](../../../v8/tools/testrunner/local/statusfile.py#L47)、[`SLOW @ tools/testrunner/local/statusfile.py:48`](../../../v8/tools/testrunner/local/statusfile.py#L48)、
    [`NO_VARIANTS @ tools/testrunner/local/statusfile.py:49`](../../../v8/tools/testrunner/local/statusfile.py#L49)、[`FAIL_PHASE_ONLY @ tools/testrunner/local/statusfile.py:50`](../../../v8/tools/testrunner/local/statusfile.py#L50)、
    [`FAIL @ tools/testrunner/local/statusfile.py:36`](../../../v8/tools/testrunner/local/statusfile.py#L36)、[`PASS @ tools/testrunner/local/statusfile.py:37`](../../../v8/tools/testrunner/local/statusfile.py#L37)
  - [`TestCase.do_skip @ tools/testrunner/objects/testcase.py:353`](../../../v8/tools/testrunner/objects/testcase.py#L353)
  - [`TestCase.is_heavy @ tools/testrunner/objects/testcase.py:358`](../../../v8/tools/testrunner/objects/testcase.py#L358)
  - [`TestCase.is_slow @ tools/testrunner/objects/testcase.py:362`](../../../v8/tools/testrunner/objects/testcase.py#L362)
  - [`TestCase.is_pass_or_fail @ tools/testrunner/objects/testcase.py:370`](../../../v8/tools/testrunner/objects/testcase.py#L370)
  - [`TestCase.only_standard_variant @ tools/testrunner/objects/testcase.py:381`](../../../v8/tools/testrunner/objects/testcase.py#L381)
  - [`StatusFileFilterProc._filter @ tools/testrunner/testproc/filter.py:32`](../../../v8/tools/testrunner/testproc/filter.py#L32)
  - 文件头两个 section：`[ALWAYS, { @ test/mjsunit/mjsunit.status:29`、`[ALWAYS, { @ test/unittests/unittests.status:7`

**18 个 `.status` 文件实测规模与内容密度**（`wc -l` + `grep -c` 实测）：

| 文件 | 行数 | `[SKIP]` | `[FAIL]` | `SLOW` | `NO_VARIANTS` |
|------|------|----------|----------|--------|---------------|
| `test/mjsunit/mjsunit.status` | 3871 | 1843 | 94 | 200 | 60 |
| `test/unittests/unittests.status` | 1156 | 464 | 17 | 35 | 10 |
| `test/test262/test262.status` | 1060 | 392 | 199 | 6 | 0 |
| `test/mozilla/mozilla.status` | 1054 | 75 | 27 | 13 | 0 |
| `test/inspector/inspector.status` | 441 | 153 | 3 | 3 | 0 |
| `test/message/message.status` | 207 | 47 | 2 | 2 | 0 |
| `test/benchmarks/benchmarks.status` | 191 | 40 | 0 | 30 | 0 |
| `test/wasm-spec-tests/wasm-spec-tests.status` | 184 | 52 | 7 | 1 | 0 |
| `test/webkit/webkit.status` | 166 | 27 | 1 | 2 | 0 |
| `test/wasm-js/wasm-js.status` | 136 | 17 | 32 | 0 | 0 |
| `test/intl/intl.status` | 124 | 22 | 6 | 0 | 0 |
| `test/filecheck/filecheck.status` | 121 | 39 | 1 | 0 | 0 |
| `test/fuzzer/fuzzer.status` | 46 | 7 | 1 | 3 | 0 |
| `test/wasm-api-tests/wasm-api-tests.status` | 17 | 2 | 0 | 0 | 0 |
| `test/debugging/debugging.status` | 12 | 1 | 0 | 0 | 0 |
| `test/mkgrokdump/mkgrokdump.status` | 12 | 1 | 0 | 0 | 0 |
| `test/bigint/bigint.status` | 5 | 0 | 0 | 0 | 0 |
| `test/fuzzilli/fuzzilli.status` | 5 | 0 | 0 | 0 | 0 |
| **合计** | **8808** | **3182** | **390** | **295** | **70** |

**一个用例"被跳过"的全部可查原因**（按代码路径穷举，不止一种）：

1. **`.status` 显式 `SKIP` 且未传 `--run-skipped`** → [`TestCase.do_skip @ tools/testrunner/objects/testcase.py:353`](../../../v8/tools/testrunner/objects/testcase.py#L353)。
   这是最常见的跳过，3182 处。`StatusFileFilterProc` 第一项就查它。
2. **用例名匹配不到任何 status 规则、但被 `excluded_files` / `excluded_dirs` / `excluded_suffixes` 过滤** →
   这些是**枚举期**就被丢弃的，压根没变成 TestCase。实测的过滤器：
   [`mjsunit.TestLoader.excluded_files @ test/mjsunit/testcfg.py:60`](../../../v8/test/mjsunit/testcfg.py#L60)（排除 `mjsunit.js`、`mjsunit_numfuzz.js` 自身被当测试）、
   [`webkit.TestLoader.excluded_dirs @ test/webkit/testcfg.py:39`](../../../v8/test/webkit/testcfg.py#L39)（排除 `resources`）、
   [`inspector.TestLoader.excluded_files @ test/inspector/testcfg.py:21`](../../../v8/test/inspector/testcfg.py#L21)、
   [`test262.TestLoader.excluded_suffixes @ test/test262/testcfg.py:129`](../../../v8/test/test262/testcfg.py#L129)（排除 `_FIXTURE.js`）、
   [`test262.TestLoader.excluded_dirs @ test/test262/testcfg.py:133`](../../../v8/test/test262/testcfg.py#L133)（`noi18n` 时排除 `intl402`）。
3. **`SLOW` 且 `--slow-tests=skip`**（`--quickcheck` 会隐式设置）→ `StatusFileFilterProc._skip_slow`。
   295 处 `SLOW` 标记 + [`standard_runner.py:186`](../../../v8/tools/testrunner/standard_runner.py#L186) 的 `quickcheck` 分支。
4. **`--pass-fail-tests=skip` 且用例同时标了 `PASS` 和 `FAIL`** → [`TestCase.is_pass_or_fail @ tools/testrunner/objects/testcase.py:370`](../../../v8/tools/testrunner/objects/testcase.py#L370) + `_skip_pass_fail`。
5. **`NO_VARIANTS`** → 该用例只在 `default` 变体下跑，其余变体不生成子测试：
   [`TestCase.only_standard_variant @ tools/testrunner/objects/testcase.py:381`](../../../v8/tools/testrunner/objects/testcase.py#L381) 让 `VariantsGenerator._get_variants` 只返回标准变体。70 处。
6. **`HEAVY`** → 不算跳过但被分到另一条队列（`is_heavy` 的用例走 `heavy_tests` 生成器，`max_heavy_tests` 限流）。
7. **test262 特有的两类**：`_should_filter_by_test` 里的 `SKIPPED_FEATURES` 命中，
   以及"该用例已有 local staging 实现"（[`test262/testcfg.py:137`](../../../v8/test/test262/testcfg.py#L137) 的 `has_local_staging_implementation`）。
8. **套件级排除**：[`standard_runner.py:218`](../../../v8/tools/testrunner/standard_runner.py#L218) 在 `build_config.i18n == False` 时把 `intl` 从 `TEST_MAP` 里 `remove` 掉。
9. **构建配置不支持的套件**：`NumFuzzer` 重写 `_is_testsuite_supported` 过滤（[`num_fuzzer.py:31`](../../../v8/tools/testrunner/num_fuzzer.py#L31) 的类里）。
10. **`FUZZ_RARE`** → 只在 num_fuzzer 框架下按概率随机丢弃。

- **为什么这么设计**：把"期望结果"从测试代码里挪到中心化的 status 文件，是为了让**同一个用例在不同 arch/mode/variant 下有不同的期望**
  而不用改测试本身。条件表达式直接用 Python `eval`，变量表由 `_get_statusfile_variables` 注入
  （`mode`、`arch`、`system`、`variant`、`gc_stress`、`noi18n`、`simulator_run` 等），
  其中**所有构建期开关都来自 `v8_build_config.json`**——这就是为什么 [`base_runner.py:433`](../../../v8/tools/testrunner/base_runner.py#L433) 找不到这个 JSON 就直接抛错。
  设计取舍是"灵活 > 安全"：`eval` 让 status 文件能写任意 Python 表达式，`ReadStatusFile` 的 docstring 本身就是文法定义，
  代价是 status 文件的语法错误只能在运行时暴露（`PresubmitCheck` 是另设的静态检查，不参与日常运行）。
- **常见误解**：以为 `[FAIL]` 意味着"用例如今是坏的"。实际上 `[FAIL]` 是**期望它失败**——如果它开始 PASS，runner 会报 FAIL
  （因为 `expected_outcomes` 里没有 `PASS`）。真正"坏了但允许"是 `FAIL_OK`（本树 mjsunit.status 里 0 处）。
  另一个误解：`SKIP` 与 `NO_VARIANTS` 是同一回事——`SKIP` 是完全不跑，`NO_VARIANTS` 是"跑但只跑 default 变体"。

### 3.4 阶段四：`gm.py` 与 `BUILD.gn`——构建侧的两层封装

- **做什么**：`tools/dev/gm.py`（974 行）是 `gn gen` + `autoninja` + `run-tests.py` 的三明治封装。
  它把命令行参数解析成一组 `(arch, mode) → 构建目录 → 目标集 + 套件集` 的配置，然后逐个配置依次 `build()` 与 `run_tests()`。
- **关键锚点**：
  - [`HELP @ tools/dev/gm.py:130`](../../../v8/tools/dev/gm.py#L130)（三种动作的说明文案）
  - [`ACTIONS @ tools/dev/gm.py:95`](../../../v8/tools/dev/gm.py#L95)（`all` / `tests` / `check` / `checkall` / `clean` 五个动作的 targets+tests 组合）
  - [`TESTSUITES_TARGETS @ tools/dev/gm.py:144`](../../../v8/tools/dev/gm.py#L144)（**套件名 → 需要构建的 GN 目标**的映射，这是 build 与 test 的接缝）
  - [`get_path @ tools/dev/gm.py:473`](../../../v8/tools/dev/gm.py#L473)（`out/<arch>.<mode>` 的命名）
  - [`RawConfig @ tools/dev/gm.py:499`](../../../v8/tools/dev/gm.py#L499)
  - [`RawConfig.build @ tools/dev/gm.py:528`](../../../v8/tools/dev/gm.py#L528)
  - [`RawConfig.run_tests @ tools/dev/gm.py:611`](../../../v8/tools/dev/gm.py#L611)
  - `gn gen` @ [tools/dev/gm.py:559](../../../v8/tools/dev/gm.py#L559)
  - `autoninja` @ [tools/dev/gm.py:568](../../../v8/tools/dev/gm.py#L568)
  - [`ManagedConfig @ tools/dev/gm.py:629`](../../../v8/tools/dev/gm.py#L629)（按 arch/mode 自动生成 args.gn）
  - [`main @ tools/dev/gm.py:943`](../../../v8/tools/dev/gm.py#L943)
  - [`DEFAULT_TESTS @ tools/dev/gm.py:92`](../../../v8/tools/dev/gm.py#L92)（`check` 动作跑哪 5 个套件）
  - [`BUILD_TARGETS_TEST @ tools/dev/gm.py:56`](../../../v8/tools/dev/gm.py#L56)（`tests` 动作构建哪 5 个二进制）
  - [`v8_testrunner @ tools/BUILD.gn:46`](../../../v8/tools/BUILD.gn#L46)（把 `tools/testrunner/` 打包成 data_dep，供 swarming 用）
  - [`group("v8_bot_default") @ test/BUILD.gn:95`](../../../v8/test/BUILD.gn#L95)
  - [`group("v8_default") @ test/BUILD.gn:125`](../../../v8/test/BUILD.gn#L125)
  - [`group("v8_d8_default") @ test/BUILD.gn:164`](../../../v8/test/BUILD.gn#L164)
  - [`group("v8_optimize_for_size") @ test/BUILD.gn:153`](../../../v8/test/BUILD.gn#L153)

- **在没有 `out/`、没有 `build/` 的树里它会在哪一步失败**（**只读代码推断，未执行**）：
  1. `main` @ [tools/dev/gm.py:943](../../../v8/tools/dev/gm.py#L943) 先 `ArgumentParser.parse_arguments`，这一步是纯 Python，能过。
  2. 进入 `RawConfig::build` @ [tools/dev/gm.py:528](../../../v8/tools/dev/gm.py#L528)，检查 `self.path / "build.ninja"` 是否存在。
     `self.path` = `out/x64.release`（`get_path` @ [tools/dev/gm.py:473](../../../v8/tools/dev/gm.py#L473)），本树**没有 `out/`** → `build.ninja` 不存在。
  3. 于是走到 `gn gen` @ [tools/dev/gm.py:559](../../../v8/tools/dev/gm.py#L559)。`gn gen` 需要一个能解析 `.gn` 的构建树：
     `.gn` 第 18 行 `buildconfig = "//build/config/BUILDCONFIG.gn"`、第 5 行 `import("//build/dotfile_settings.gni")`，
     而本树**没有 `build/`**；`.gn` 第 25 行还把 `script_executable` 固定为 `//third_party/cpython3/host/bin/python3`，
     本树 `third_party/` 只有 20 个子目录、没有 `cpython3`。
  4. 所以第一次失败点**在 `gn gen`**（[`gm.py:559`](../../../v8/tools/dev/gm.py#L559)），原因是最初的 `import` 就找不到 `//build/dotfile_settings.gni`。
     注意 `BUILD.gn` 第 7-18 行还 import 了 9 个 `//build/config/*.gni` 与 `//third_party/icu/config.gni`，
     后者同样缺失（`third_party/icu` 不存在）——即使补上 `build/` 也会卡在 ICU。
  5. 此外 `gm.py` 顶部还会做两件事：`v8_root_dir()` 用 `git rev-parse --git-common-dir` 找真正的仓库根（[`gm.py:169`](../../../v8/tools/dev/gm.py#L169)），
     以及当 `V8_DIR != V8_ROOT_DIR` 时跑 `tools/dev/setup_worktree_build.py`。这两步在纯读场景下也可能改变流程。
- **`BUILD.gn` 的目标结构说明了什么"最小可嵌入面"**：

  | 层 | 目标 | 位置 | 作用 |
  |----|------|------|------|
  | 对外静态库 | `v8_static_library("v8_monolith")` | [`BUILD.gn:8550`](../../../v8/BUILD.gn#L8550) | 只 deps `:v8` + `:v8_libbase` + `:v8_libplatform`，**这是嵌入者链接的全部** |
  | 对外组件 | `v8_component("v8")` | [`BUILD.gn:9041`](../../../v8/BUILD.gn#L9041) | 组件构建（`is_component_build`）下的动态库形态 |
  | 对外 group | [`group("v8") @ BUILD.gn:9126`](../../../v8/BUILD.gn#L9126) | 静态构建下 | 只 deps `:v8_base` + `:v8_snapshot`，public_deps 里给头文件与 libplatform |
  | 快照单元 | [`v8_source_set("v8_snapshot") @ BUILD.gn:3779`](../../../v8/BUILD.gn#L3779) | — | public_deps 指向 `:run_mksnapshot_default`，把 blob 声明成下游的 input |
  | 快照生成 | [`template("run_mksnapshot") @ BUILD.gn:3268`](../../../v8/BUILD.gn#L3268) → [`run_mksnapshot("default") @ BUILD.gn:3506`](../../../v8/BUILD.gn#L3506) | — | `action` 里跑 `mksnapshot`，产出 `embedded.S` + `snapshot_blob.bin` |
  | 快照工具 | [`v8_executable("mksnapshot") @ BUILD.gn:8621`](../../../v8/BUILD.gn#L8621) | — | 只在 `v8_snapshot_toolchain` 里构建（交叉编译时给 host 用） |
  | 基础库 | [`v8_component("v8_libbase") @ BUILD.gn:7733`](../../../v8/BUILD.gn#L7733)、[`v8_component("v8_libplatform") @ BUILD.gn:8095`](../../../v8/BUILD.gn#L8095) | — | 平台抽象与基础工具，嵌入者也必须给 |
  | Shell | [`v8_executable("d8") @ BUILD.gn:9197`](../../../v8/BUILD.gn#L9197) | — | deps 里多了 `:v8_internal_headers`、`:v8_simdutf`、`:v8_tracing`——**这些是 d8 独有的，不属于嵌入面** |
  | 测试二进制 | [`v8_executable("v8_unittests") @ test/unittests/BUILD.gn:226`](../../../v8/test/unittests/BUILD.gn#L226) 等 | — | 每个都是独立 target，靠 `test/BUILD.gn` 的 group 聚合 |

  结论（**静态阅读得出的结构性事实**）：`v8_monolith` 的 `deps` 只有 3 项加一个 Windows manifest，
  说明 V8 对外的最小面 = **引擎本体（`v8`）+ 基础库（`v8_libbase`）+ 平台抽象（`v8_libplatform`）**。
  `d8` 比这多出 internal_headers / simdutf / tracing，是因为它要用内部 API、SIMD 工具与 trace 埋点——
  **d8 不是嵌入范例，`samples/hello-world.cc`（[`v8_executable("v8_hello_world") @ BUILD.gn:9293`](../../../v8/BUILD.gn#L9293)）才是**。
  `v8_monolith` 还带两个 `assert`：`!is_component_build` 与 `!v8_use_external_startup_data`——
  即"单态库"必须把快照编译进二进制，不能外挂 `snapshot_blob.bin`。
- **常见误解**：以为 `gm.py` 只调 ninja。实测 `build()` 里有 3 条命令路径（`gn gen` / `gn clean` / `autoninja`），
  且 `run_tests()` 是把 `self.path` 作为 `--outdir` 传给 `tools/run-tests.py`（[`gm.py:611`](../../../v8/tools/dev/gm.py#L611) 的实现），
  **它自己不实现任何测试逻辑**。另一个误解：以为 `gm check` 会跑全部套件——`DEFAULT_TESTS` @ [tools/dev/gm.py:92](../../../v8/tools/dev/gm.py#L92) 只有 5 个
  （filecheck、intl、message、mjsunit、unittests）；要跑更多得用 `checkall` 或显式点名。

### 3.5 阶段五：快照里到底存了什么——四个序列化器的调用顺序

- **做什么**：`mksnapshot` 起一个**真的 Isolate**，把 heap 建起来、builtins 全部编译完，然后把整个堆"拍扁"成字节流。
  这份 blob 在运行时被原样装回去，于是**builtins、内建对象、root map 都不必再编译/再创建**。
- **关键锚点**（按**代码里的实际调用顺序**排列，这是本节的核心证据）：
  1. [`int main(int argc, char** argv) @ src/snapshot/mksnapshot.cc:225`](../../../v8/src/snapshot/mksnapshot.cc#L225) —— 工具入口
  2. [`CreateSnapshotDataBlob @ src/snapshot/mksnapshot.cc:159`](../../../v8/src/snapshot/mksnapshot.cc#L159) —— 包一层计时，传 `FunctionCodeHandling::kClear`
  3. [`CreateSnapshotDataBlobInternal @ src/snapshot/snapshot.cc:819`](../../../v8/src/snapshot/snapshot.cc#L819) —— 建 `v8::Context::New`、跑 embed 脚本、`SetDefaultContext`
  4. [`SnapshotCreatorImpl::CreateBlob @ src/snapshot/snapshot.cc:1069`](../../../v8/src/snapshot/snapshot.cc#L1069) —— 真正的收尾：先 GC、再 [`ReadOnlyPromotion::Promote @ src/heap/read-only-promotion.cc:888`](../../../v8/src/heap/read-only-promotion.cc#L888)、再清可重建数据
  5. [`Snapshot::ClearReconstructableDataForSerialization @ src/snapshot/snapshot.cc:225`](../../../v8/src/snapshot/snapshot.cc#L225) —— **把函数里的已编译代码清成 `CompileLazy`**（kClear 语义）
  6. [`Snapshot::Create @ src/snapshot/snapshot.cc:406`](../../../v8/src/snapshot/snapshot.cc#L406) —— 序列化总调度，下面 7-13 全在它体内
  7. [`ReadOnlySerializer read_only_serializer @ src/snapshot/snapshot.cc:427`](../../../v8/src/snapshot/snapshot.cc#L427) + `read_only_serializer.Serialize() @ :428`
  8. [`SharedHeapSerializer shared_heap_serializer @ src/snapshot/snapshot.cc:434`](../../../v8/src/snapshot/snapshot.cc#L434)（只构造，不立即序列化，作为 startup 的协作对象）
  9. [`StartupSerializer startup_serializer @ src/snapshot/snapshot.cc:436`](../../../v8/src/snapshot/snapshot.cc#L436) + `SerializeStrongReferences(no_gc) @ :437`
  10. [`ContextSerializer context_serializer @ src/snapshot/snapshot.cc:447`](../../../v8/src/snapshot/snapshot.cc#L447) + `context_serializer.Serialize(&contexts->at(i), no_gc) @ :449`（每个 context 一次，循环）
  11. [`startup_serializer.SerializeWeakReferencesAndDeferred() @ src/snapshot/snapshot.cc:460`](../../../v8/src/snapshot/snapshot.cc#L460) —— **必须在所有 context 之后**
  12. [`shared_heap_serializer.FinalizeSerialization() @ src/snapshot/snapshot.cc:469`](../../../v8/src/snapshot/snapshot.cc#L469) —— **必须最后**
  13. [`SnapshotImpl::CreateSnapshotBlob @ src/snapshot/snapshot.cc:532`](../../../v8/src/snapshot/snapshot.cc#L532)（被 `:522` 调用）—— 拼头部 + 可选压缩
  14. 各 serializer 自己的实现：[`ReadOnlySerializer::Serialize @ src/snapshot/read-only-serializer.cc:574`](../../../v8/src/snapshot/read-only-serializer.cc#L574)、
      [`ReadOnlyHeapImageSerializer::Serialize @ src/snapshot/read-only-serializer.cc:576`](../../../v8/src/snapshot/read-only-serializer.cc#L576)、
      [`StartupSerializer::SerializeStrongReferences @ src/snapshot/startup-serializer.cc:183`](../../../v8/src/snapshot/startup-serializer.cc#L183)、
      [`StartupSerializer::SerializeWeakReferencesAndDeferred @ src/snapshot/startup-serializer.cc:167`](../../../v8/src/snapshot/startup-serializer.cc#L167)、
      [`StartupSerializer::SerializeObjectInObjectCache @ src/snapshot/startup-serializer.cc:224`](../../../v8/src/snapshot/startup-serializer.cc#L224)、
      [`ContextSerializer::Serialize @ src/snapshot/context-serializer.cc:40`](../../../v8/src/snapshot/context-serializer.cc#L40)、
      [`SharedHeapSerializer::FinalizeSerialization @ src/snapshot/shared-heap-serializer.cc:55`](../../../v8/src/snapshot/shared-heap-serializer.cc#L55)
  15. 公共机制：[`Serializer::SerializeDeferredObjects @ src/snapshot/serializer.cc:158`](../../../v8/src/snapshot/serializer.cc#L158)、
      [`Serializer::ObjectSerializer::Serialize @ src/snapshot/serializer.cc:966`](../../../v8/src/snapshot/serializer.cc#L966)

**blob 的物理布局**（[`src/snapshot/snapshot.cc:76`](../../../v8/src/snapshot/snapshot.cc#L76) 的注释就是权威定义）：

```
[0] number of contexts N
[1] rehashability
[2] checksum
[3] read-only snapshot checksum
[4] (64 bytes) version string
[5] offset to startup
[6] offset to shared heap
[7..] offset to context 0 .. context N-1
... read-only snapshot data (first, for alignment)
... startup snapshot data
... shared heap snapshot data
... context 0 snapshot data
... context 1 snapshot data
```

对应常量：[`kNumberOfContextsOffset = 0 @ src/snapshot/snapshot.cc:94`](../../../v8/src/snapshot/snapshot.cc#L94)、
[`kVersionStringOffset @ src/snapshot/snapshot.cc:101`](../../../v8/src/snapshot/snapshot.cc#L101)、[`ReadOnlySnapshotOffset @ src/snapshot/snapshot.cc:127`](../../../v8/src/snapshot/snapshot.cc#L127)（注释明说"RO 快照放在头部之后最前面，为了对齐"）。

**分段内容（存了什么 / 没存什么）**：

| 段 | 序列化器 | **存了什么** | **不存什么 / 被清掉什么** |
|----|---------|-------------|------------------------|
| read-only | `ReadOnlySerializer` | 只读堆的**整页镜像**（`ReadOnlyHeapImageSerializer` 先 emit 所有 page 再 emit 对象）、全部 builtin `Code` 对象、root map/oddball、内部化字符串表的一部分 | builtin 的**机器码不在里面**：`PreProcessCode` 会 `ClearInstructionStartForSerialization`，代码在 `embedded.S` 里；source position table 也被清（`PreProcessCode` @ [src/snapshot/read-only-serializer.cc:153](../../../v8/src/snapshot/read-only-serializer.cc#L153) 有明确注释） |
| shared heap | `SharedHeapSerializer` | shared space 里的对象（`shared_string_table` 开启时是全部 internalized 字符串）+ 共享对象缓存（以 `undefined` 结尾） | 不存 RO 对象（DEBUG 下 `CHECK(!ReadOnlyHeap::Contains(obj))`） |
| startup | `StartupSerializer` | isolate 级 roots（先 smi roots 再 immortal immovables，为了落在首页）、startup object cache、weak roots | `SkipRoot::{kUnserializable, kWeak, kTracedHandles, kReadOnlyBuiltins}` 四类被跳过——**weak 引用留到 `SerializeWeakReferencesAndDeferred` 才处理** |
| context | `ContextSerializer` | 每个 native context 的 global object / global proxy 引用（作为 attached reference）、embedder fields 区段 | 函数代码（kClear 已清）、microtask queue（DEBUG 下 DCHECK 为空） |
| **不在快照里的** | — | builtins 的机器码不在快照里，而在 embedded.S：[`WriteEmbeddedFile @ src/snapshot/mksnapshot.cc:194`](../../../v8/src/snapshot/mksnapshot.cc#L194) 写出，上游是 [`EmbeddedFileWriter @ src/snapshot/mksnapshot.cc:265`](../../../v8/src/snapshot/mksnapshot.cc#L265) → [`RegisterEmbeddedFileWriter @ src/snapshot/mksnapshot.cc:285`](../../../v8/src/snapshot/mksnapshot.cc#L285) → [`WriteEmbeddedFile @ src/snapshot/mksnapshot.cc:307`](../../../v8/src/snapshot/mksnapshot.cc#L307)；**顶层函数已编译代码** → kClear 清空；**external reference 的真实地址** → 存索引 |

- **为什么这么设计**：三段式（RO / startup / context）对应三种**生命周期**：
  RO 段**进程内所有 Isolate 共享**（甚至被 mmap 成只读），startup 段**每个 Isolate 一份**，context 段**每个 context 一份**。
  这样 Chrome 开 N 个 frame 时，RO 段只付一次成本。`SerializeStrongReferences` 必须在 context 之前、`SerializeWeakReferencesAndDeferred` 必须在之后，
  原因是 context 序列化过程中会往 `startup_object_cache` 里**追加条目**（[`context-serializer.cc:66`](../../../v8/src/snapshot/context-serializer.cc#L66) 的 `VisitRootPointer(Root::kStartupObjectCache, ...)` 就是在做这件事），
  弱引用区段必须等缓存定稿才能写。同理 [`SharedHeapSerializer::FinalizeSerialization @ src/snapshot/shared-heap-serializer.cc:55`](../../../v8/src/snapshot/shared-heap-serializer.cc#L55) 的注释明说"这是在 startup 与 context 序列化之后调用"。
  另一个设计要点：**builtins 机器码单独放 `embedded.S` 而不是快照**，因为机器码要么需要写保护、要么需要和执行代码共处 `.text`；
  `ReadOnlyDeserializer` 的 [`PostProcessCode @ src/snapshot/read-only-deserializer.cc:395`](../../../v8/src/snapshot/read-only-deserializer.cc#L395) 用
  [`SetInstructionStartForOffHeapBuiltin @ src/snapshot/read-only-deserializer.cc:409`](../../../v8/src/snapshot/read-only-deserializer.cc#L409) 把 RO 里 `Code` 对象的指令起点指向 embedded blob，
  这就是"快照里有 Code 对象、没有 Code 字节"的接缝。
- **常见误解**：以为"有快照 = 完全跳过启动工作"。实测：`Isolate::Init` 仍然会
  `heap_.SetUp` 之外的 `Bootstrapper::Initialize`、`Interpreter::Initialize`、`Builtins::InitializeIsolateDataTables`；
  跳过的是 **`SetupHeap` 的现场造堆**与 **`SetupBuiltins` 的现场编译**这两件最贵的事。
  另一个误解：以为快照里存的是"源码"或"字节码"——对 mksnapshot 的默认快照，函数代码是**被清空**的（kClear），
  只留下 SFI + 位置信息；这正是 code cache 存在的理由（见 3.6）。

### 3.6 阶段六：启动侧反序列化 + code cache 的分工

- **做什么**：启动时把 blob 拆回 4 段，交给 `Isolate::Init`；`create_heap_objects` 这个布尔量就是全局分叉点。
  code cache 则是**另一条正交的缓存**：它缓存的是"某个脚本编译后的 SFI 及其代码"，与进程级快照无关。
- **关键锚点**：
  - [`Snapshot::Initialize @ src/snapshot/snapshot.cc:180`](../../../v8/src/snapshot/snapshot.cc#L180)
  - [`SnapshotImpl::CheckVersion @ src/snapshot/snapshot.cc:184`](../../../v8/src/snapshot/snapshot.cc#L184)（版本串不匹配直接 CHECK 失败）
  - [`VerifyChecksum @ src/snapshot/snapshot.cc:186`](../../../v8/src/snapshot/snapshot.cc#L186)（受 `ShouldVerifyChecksum` 控制，Android 外部快照最多验一次）
  - [`ExtractStartupData @ src/snapshot/snapshot.cc:190`](../../../v8/src/snapshot/snapshot.cc#L190) / `ExtractReadOnlyData @ :192` / `ExtractSharedHeapData @ :194`
  - [`InitWithSnapshot @ src/snapshot/snapshot.cc:202`](../../../v8/src/snapshot/snapshot.cc#L202) → [`Isolate::InitWithSnapshot @ src/execution/isolate.cc:5939`](../../../v8/src/execution/isolate.cc#L5939)
  - [`Isolate::Init @ src/execution/isolate.cc:6149`](../../../v8/src/execution/isolate.cc#L6149)
  - **分叉点**：[`const bool create_heap_objects = (shared_heap_snapshot_data == nullptr) @ src/execution/isolate.cc:6158`](../../../v8/src/execution/isolate.cc#L6158)
  - [`isolate_group()->SetupReadOnlyHeap(this, read_only_snapshot_data, can_rehash) @ src/execution/isolate.cc:6318`](../../../v8/src/execution/isolate.cc#L6318)（RO 堆是**进程级**的，所以走 isolate_group）
  - [`setup_delegate_->SetupHeap(this, create_heap_objects) @ src/execution/isolate.cc:6456`](../../../v8/src/execution/isolate.cc#L6456)
  - [`setup_delegate_->SetupBuiltins(this, true) @ src/execution/isolate.cc:6483`](../../../v8/src/execution/isolate.cc#L6483)（无快照：真编译）
  - [`setup_delegate_->SetupBuiltins(this, false) @ src/execution/isolate.cc:6496`](../../../v8/src/execution/isolate.cc#L6496)（有快照：空实现）
  - [`CreateAndSetEmbeddedBlob @ src/execution/isolate.cc:5826`](../../../v8/src/execution/isolate.cc#L5826)（只在真编译分支跑；被 `:6494` 调用）
  - [`SharedHeapDeserializer @ src/execution/isolate.cc:6515`](../../../v8/src/execution/isolate.cc#L6515)、[`StartupDeserializer @ src/execution/isolate.cc:6519`](../../../v8/src/execution/isolate.cc#L6519)
  - [`SetupIsolateDelegate::SetupHeap @ src/init/setup-isolate-full.cc:14`](../../../v8/src/init/setup-isolate-full.cc#L14)
  - [`SetupIsolateDelegate::SetupBuiltins @ src/init/setup-isolate-full.cc:23`](../../../v8/src/init/setup-isolate-full.cc#L23)
  - [`SetupBuiltinsInternal @ src/builtins/setup-builtins-internal.cc:470`](../../../v8/src/builtins/setup-builtins-internal.cc#L470)（`PopulateWithPlaceholders` 起手，真正逐个生成 builtin）
  - **[`SetupIsolateDelegate::SetupHeap @ src/init/setup-isolate-deserialize.cc:12`](../../../v8/src/init/setup-isolate-deserialize.cc#L12)** 与
    **[`SetupIsolateDelegate::SetupBuiltins @ src/init/setup-isolate-deserialize.cc:20`](../../../v8/src/init/setup-isolate-deserialize.cc#L20)** —— 另有一份**空实现**，
    `CHECK_WITH_MSG(!create_heap_objects, "Heap setup supported only in mksnapshot")`，注释直说"No actual work to be done"
  - `ObjectPostProcessor::Finalize` @ [src/snapshot/read-only-deserializer.cc:209](../../../v8/src/snapshot/read-only-deserializer.cc#L209)（`MarkInitialized()`：builtins 表就算就绪）
  - code cache 生产：[`ScriptCompiler::CreateCodeCache @ src/api/api.cc:2943`](../../../v8/src/api/api.cc#L2943)（→ `CodeSerializer::Serialize`）、
    [`ScriptCompiler::CreateCodeCacheForFunction @ src/api/api.cc:2971`](../../../v8/src/api/api.cc#L2971)
  - [`CodeSerializer::Serialize @ src/snapshot/code-serializer.cc:87`](../../../v8/src/snapshot/code-serializer.cc#L87)
  - [`CodeSerializer::SerializeSharedFunctionInfo @ src/snapshot/code-serializer.cc:141`](../../../v8/src/snapshot/code-serializer.cc#L141)
  - [`CodeSerializer::Deserialize @ src/snapshot/code-serializer.cc:529`](../../../v8/src/snapshot/code-serializer.cc#L529)（消费侧）
  - [`CodeSerializer::SerializeObjectImpl @ src/snapshot/code-serializer.cc:174`](../../../v8/src/snapshot/code-serializer.cc#L174)（把 `InterpreterData` 转成 `BytecodeArray` 再序列化）
  - `ScriptCompiler::kConsumeCodeCache` 分支：[`src/codegen/compiler.cc:4272`](../../../v8/src/codegen/compiler.cc#L4272) / [`src/codegen/compiler.cc:4364`](../../../v8/src/codegen/compiler.cc#L4364)

- **为什么这么设计**：
  - **`setup-isolate-deserialize.cc` 的存在本身就是答案**。V8 编译两份 `SetupIsolateDelegate`：
    全量版与空版。**哪一份进最终产物由 GN 的两个不同 target 决定**，这是可以在 `BUILD.gn` 里逐行核对的硬证据：
    - 空版进 `v8_snapshot`：[`v8_source_set("v8_snapshot") @ BUILD.gn:3779`](../../../v8/BUILD.gn#L3779) 的
      [`sources = [ "src/init/setup-isolate-deserialize.cc" ] @ BUILD.gn:3801`](../../../v8/BUILD.gn#L3801)；
      同一 target 里还并入了 `$target_gen_dir/embedded.S`（非 zos）——**空版与机器码 blobs 在同一个 target**。
    - 全量版进 `v8_init`：[`v8_source_set("v8_init") @ BUILD.gn:4017`](../../../v8/BUILD.gn#L4017) 的 sources 是
      `src/init/setup-isolate-full.cc`（该行在 [`BUILD.gn:4031`](../../../v8/BUILD.gn#L4031)），且 `v8_init` 的
      [`visibility = [ ":*" ] @ BUILD.gn:4018`](../../../v8/BUILD.gn#L4018) 只允许本文件内的 target 依赖它。
    - 唯一依赖 `v8_init` 的是 `mksnapshot`：[`":v8_init" @ BUILD.gn:8654`](../../../v8/BUILD.gn#L8654)。
    于是形成一条干净的推论链：**只有 mksnapshot 链全量版，正式产物（依赖 `:v8_snapshot`）链空版**。
    所以"跳过 builtins 编译"不是运行期 `if`，而是**链接期就不带这份代码**——
    [`setup-isolate-deserialize.cc:20`](../../../v8/src/init/setup-isolate-deserialize.cc#L20) 那两个 `CHECK_WITH_MSG` 的作用只是"万一被调到就崩"，不是控制流。
  - **RO 堆走 isolate_group 而非 isolate**。`SetupReadOnlyHeap` 在 [`isolate.cc:6318`](../../../v8/src/execution/isolate.cc#L6318) 由 `isolate_group()` 调用，
    因为 RO 堆在一个进程内共享；这也解释了为什么 `ReadOnlyArtifacts` 有引用计数。
  - **code cache 与快照的分工**：快照解决"引擎自身启动"，code cache 解决"**用户脚本**第二次加载"。
    二者格式不同（快照是 `SnapshotData` + 头部，code cache 是 `SerializedCodeData`）、生命周期不同
    （快照随二进制走，code cache 由嵌入者持有 `CachedData`）、失效条件不同
    （快照比 version 字符串 + checksum，code cache 比 `SourceHash`，见 `CodeSerializer::Serialize` 里构造 `SerializedCodeData::SourceHash`）。
    [`CodeSerializer::SerializeSharedFunctionInfo @ src/snapshot/code-serializer.cc:141`](../../../v8/src/snapshot/code-serializer.cc#L141) 里那个 `if (!requires_bytecode_for_code_coverage() && !disable_bytecode_flushing())`
    说明：**开了覆盖率就不能序列化字节码**，因为字节码可能是在非 best-effort 覆盖率设置下编出来的。
  - **mksnapshot 为什么要 `--predictable` 与 `--no-use-ic`**：[`mksnapshot.cc:229`](../../../v8/src/snapshot/mksnapshot.cc#L229) 附近连设两个 flag，
    注释写明"Make mksnapshot runs predictable to create reproducible snapshots"与
    "Disable ICs globally in mksnapshot to avoid problems with Code handlers"（附 crbug 345280736）。
    [`BUILD.gn:3268`](../../../v8/BUILD.gn#L3268) 的 `run_mksnapshot` 模板里也重复传了这两个 flag，注释说"mksnapshot 自己也设了，这里再传一次是为了清楚"。
    **`git log -L 225,235:src/snapshot/mksnapshot.cc` 实测**：`use_ic = false` 是 2024-09-11 的 `973faf22a00`
    `[mksnapshot] Work around an issue with IC code handlers` 引入的，2026-10-23 `f1d54e83c76` 只是把赋值改成 `.Set()`。
- **常见误解**：以为 code cache 是快照的一部分。实测二者**代码路径完全不重叠**：
  快照在 `src/snapshot/snapshot.cc` + `*-serializer.cc`，走 `SnapshotCreator`；
  code cache 在 `src/snapshot/code-serializer.cc`，走 `ScriptCompiler::CreateCodeCache`。
  二者唯一共享的是 `Serializer` 基类。另一个误解：以为 `mksnapshot` 的产物只有一个文件——
  它至少写两个：`snapshot_blob.bin`（`--startup_blob`）与 `embedded.S`（`--embedded_src`），
  开了 `V8_STATIC_ROOTS_GENERATION_BOOL` 还会写 `static-roots` 表，开了 `builtins_effects_src` 还会写 builtins 副作用表。
  `test/memory/Memory.json` 里那 5 条 `SnapshotSize*` 正则，抓的就是 [`snapshot.cc:505`](../../../v8/src/snapshot/snapshot.cc#L505) 附近打印的分段体积。

### 3.7 阶段七：改一行 `src/` 代码之后的最小验证集（建议 + 明确不可验证）

- **做什么**：给出"按改动位置选套件"的建议矩阵。**这些建议全部来自静态阅读各套件的用例形态与覆盖对象，
  本树无法执行任何一条。**
- **关键锚点**（矩阵的每一行都对应一个可查的套件入口）：
  - [`StatusFileFilterProc @ tools/testrunner/testproc/filter.py:12`](../../../v8/tools/testrunner/testproc/filter.py#L12)（用 `--run-skipped` 可强制跑被 SKIP 的用例，验证改动是否让某个 SKIP 该解除）
  - [`NameFilterProc @ tools/testrunner/testproc/filter.py:64`](../../../v8/tools/testrunner/testproc/filter.py#L64)（`mjsunit/regress/regress-123` 这种精确定位靠它）
  - [`NameFilterProc.__init__ @ tools/testrunner/testproc/filter.py:71`](../../../v8/tools/testrunner/testproc/filter.py#L71)（glob 与精确匹配两种语义）
  - [`DEFAULT_TESTS @ tools/dev/gm.py:92`](../../../v8/tools/dev/gm.py#L92)（`gm check` 的 5 个套件，是官方给出的"最小集"）
  - `ALWAYS` @ test/mjsunit/mjsunit.status:29（改语义时最容易连带失效的就是这张表）

| 改动位置 | 建议套件（按优先级） | 依据 |
|---------|--------------------|------|
| `src/parsing/`、`src/ast/` | `unittests`（Parser*）→ `mjsunit` → `message` | message 套件比对**语法错误文案**，解析器改动最容易连带 |
| `src/interpreter/`、`src/codegen/compiler.cc` | `unittests`（BytecodeGeneratorTest，有 `.golden`）→ `mjsunit` → `test262` | 字节码变更要重跑 `--rebaseline` 流程（`docs/test.md` 有专门小节） |
| `src/builtins/`（`.tq`/`.cc`） | `unittests`（Torque*）→ `mjsunit` → `inspector` | Torque 改动先过 Torque 单测，再过多套件语义 |
| `src/compiler/`、`src/maglev/`、`src/baseline/` | `mjsunit`（`--variants=stress` 起）→ `unittests` | 分层编译器改动需要多跑变体（`MORE_VARIANTS`） |
| `src/objects/`、`src/ic/` | `mjsunit` → `test262` → `webkit` | 对象语义面最广，test262 覆盖最全 |
| `src/heap/` | `unittests`（Heap*）→ `mjsunit`（`--gc-stress`）→ `mozilla` | GC 改动靠 GC stress 变体放大（`GC_STRESS_FLAGS`） |
| `src/snapshot/` | `unittests`（`test/unittests/snapshot/serialize-unittest.cc`）→ `mjsunit` → 全量 | 快照改动没有快套件，serialize-unittest 是唯一直接覆盖 |
| `src/wasm/` | `wasm-spec-tests` → `wasm-js` → `unittests`（Wasm*） | 先过官方 spec 再过 WPT |
| `tools/testrunner/` 自身 | `unittests` 无关；应跑 `tools/testrunner/*_test.py`（pytest 风格） | 见 `tools/testrunner/` 下 10 个 `*_test.py` |
| `BUILD.gn` / `gni/` | 无测试可跑；只能 `gn gen` 验证 | **本树做不到** |


- **为什么这么设计**：V8 的官方"最小集"是 `gm check`（`DEFAULT_TESTS` @ [tools/dev/gm.py:92](../../../v8/tools/dev/gm.py#L92) 的 5 个套件）+ `x64.optdebug`
  （`docs/test.md` 原话推荐 `gm x64.optdebug.check`，理由是"reasonably fast, with DCHECKs"）。
  这个组合的取舍是：**optdebug 让 DCHECK 生效**（能抓断言类 bug），同时不像 debug 那么慢；
  `unittests` 定位精确但覆盖面窄，`mjsunit` 覆盖语义但慢，`test262` 覆盖最全但最慢。
- **常见误解**：以为改 `src/` 只跑 `mjsunit` 就够。实测 `DEFAULT_TESTS` 是 5 个套件而不是 1 个，
  且 `mjsunit` 只是其中最快的一个；`--variants=stress` 会让用例数乘上 `MORE_VARIANTS` 的 4 倍以上。

> **unverifiable：本树无法实际运行上述任何套件**。没有 `out/`（无 d8 / v8_unittests / mksnapshot），
> 没有 `build/`、`buildtools/`（无法 gn gen），5 个套件的数据目录由 DEPS/gclient 拉取、本树缺失。
> 上表是"应该跑哪些套件"的**结构建议**，不是实测结果。

## 4. 锚点表

| # | 符号 | 位置 | 说明 |
|---|------|------|------|
| 1 | `StandardTestRunner` | [`tools/testrunner/standard_runner.py:69`](../../../v8/tools/testrunner/standard_runner.py#L69) | 本文入口；`run-tests.py` 唯一实例化的 runner |
| 2 | `BaseTestRunner.execute` | [`tools/testrunner/base_runner.py:176`](../../../v8/tools/testrunner/base_runner.py#L176) | 所有 runner 的共同骨架：解析参数→读构建配置→装处理器链 |
| 3 | `BaseTestRunner._load_testsuite_generators` | [`tools/testrunner/base_runner.py:639`](../../../v8/tools/testrunner/base_runner.py#L639) | 逐个 `TestSuite.Load` 并 merge 成一条测试链 |
| 4 | `TestSuite` | [`tools/testrunner/local/testsuite.py:244`](../../../v8/tools/testrunner/local/testsuite.py#L244) | 套件基类；子类只需实现 2 个（可选 4 个）钩子 |
| 5 | `TestSuite.Load` | [`tools/testrunner/local/testsuite.py:246`](../../../v8/tools/testrunner/local/testsuite.py#L246) | 静态方法：把 `testcfg.py` 变成模块再实例化 `TestSuite` |
| 6 | `load_module_from_path` | [`tools/testrunner/local/testsuite.py:248`](../../../v8/tools/testrunner/local/testsuite.py#L248) | 动态载入机制，新增套件无需改 runner |
| 7 | `TestSuite.load_tests_from_disk` | [`tools/testrunner/local/testsuite.py:286`](../../../v8/tools/testrunner/local/testsuite.py#L286) | 构造 StatusFile 并按 heavy/slow/remaining 三路产出 |
| 8 | `TestCase` | [`tools/testrunner/objects/testcase.py:110`](../../../v8/tools/testrunner/objects/testcase.py#L110) | 一个用例 = 一条命令 + 一套期望 |
| 9 | `D8TestCase` | [`tools/testrunner/objects/testcase.py:667`](../../../v8/tools/testrunner/objects/testcase.py#L667) | 10 个 JS 套件的共同基类，`get_shell` 返回 d8 |
| 10 | `TestCase._create_cmd` | [`tools/testrunner/objects/testcase.py:517`](../../../v8/tools/testrunner/objects/testcase.py#L517) | 拼命令：shell_dir + platform_shell + 参数 + 超时 |
| 11 | `TestCase.do_skip` | [`tools/testrunner/objects/testcase.py:353`](../../../v8/tools/testrunner/objects/testcase.py#L353) | "跳过"的第一号原因：status 里 SKIP 且未 `--run-skipped` |
| 12 | `StatusFile` | [`tools/testrunner/local/statusfile.py:80`](../../../v8/tools/testrunner/local/statusfile.py#L80) | 18 个 `.status` 文件的解析结果，按 variant 分桶 |
| 13 | `ReadStatusFile` | [`tools/testrunner/local/statusfile.py:240`](../../../v8/tools/testrunner/local/statusfile.py#L240) | docstring 就是 status 文法定义 |
| 14 | `_ParseOutcomeList` | [`tools/testrunner/local/statusfile.py:193`](../../../v8/tools/testrunner/local/statusfile.py#L193) | outcome 列表语义（含 PASS/FAIL 互斥合并规则） |
| 15 | `StatusFileFilterProc` | [`tools/testrunner/testproc/filter.py:12`](../../../v8/tools/testrunner/testproc/filter.py#L12) | status 驱动的过滤点：do_skip / slow / pass-fail |
| 16 | `NameFilterProc` | [`tools/testrunner/testproc/filter.py:64`](../../../v8/tools/testrunner/testproc/filter.py#L64) | 命令行 `suite/test名`（含 glob）的过滤点 |
| 17 | `TEST_MAP` | [`tools/testrunner/base_runner.py:38`](../../../v8/tools/testrunner/base_runner.py#L38) | 分组名→套件列表；`bot_default`/`default`/`d8_default` 等 |
| 18 | `TestSuite.status_file` | [`tools/testrunner/local/testsuite.py:265`](../../../v8/tools/testrunner/local/testsuite.py#L265) | 套件 status 路径约定：`<root>/<name>.status` |
| 19 | `HELP` | [`tools/dev/gm.py:130`](../../../v8/tools/dev/gm.py#L130) | arch/mode/target 的官方取值清单 |
| 20 | `ACTIONS` | [`tools/dev/gm.py:95`](../../../v8/tools/dev/gm.py#L95) | check/checkall/tests/all/clean 五个动作的目标+测试组合 |
| 21 | `TESTSUITES_TARGETS` | [`tools/dev/gm.py:144`](../../../v8/tools/dev/gm.py#L144) | 套件名 → GN 构建目标的映射（build 与 test 的接缝） |
| 22 | `RawConfig.build` | [`tools/dev/gm.py:528`](../../../v8/tools/dev/gm.py#L528) | gn gen / gn clean / autoninja 三条路径 |
| 23 | `RawConfig.run_tests` | [`tools/dev/gm.py:611`](../../../v8/tools/dev/gm.py#L611) | 把 outdir 传给 `tools/run-tests.py`，自身无测试逻辑 |
| 24 | `DEFAULT_TESTS` | [`tools/dev/gm.py:92`](../../../v8/tools/dev/gm.py#L92) | `gm check` 的 5 个套件 = 官方"最小集" |
| 25 | `main`（gm.py） | [`tools/dev/gm.py:943`](../../../v8/tools/dev/gm.py#L943) | 构建+测试的总入口 |
| 26 | `v8_static_library("v8_monolith")` | [`BUILD.gn:8550`](../../../v8/BUILD.gn#L8550) | 对外静态库，deps 只有 `:v8`/`:v8_libbase`/`:v8_libplatform` |
| 27 | `v8_executable("d8")` | [`BUILD.gn:9197`](../../../v8/BUILD.gn#L9197) | shell；比嵌入面多 internal_headers/simdutf/tracing |
| 28 | `v8_source_set("v8_snapshot")` | [`BUILD.gn:3779`](../../../v8/BUILD.gn#L3779) | public_deps 指向 run_mksnapshot_default，blob 成为下游 input |
| 29 | `template("run_mksnapshot")` | [`BUILD.gn:3268`](../../../v8/BUILD.gn#L3268) | 跑 mksnapshot 的 action 模板（传 predictable / no-use-ic） |
| 30 | `run_mksnapshot("default")` | [`BUILD.gn:3506`](../../../v8/BUILD.gn#L3506) | 默认快照生成实例 |
| 31 | `v8_executable("mksnapshot")` | [`BUILD.gn:8621`](../../../v8/BUILD.gn#L8621) | 快照工具本体，只在 snapshot_toolchain 构建 |
| 32 | `group("v8")` | [`BUILD.gn:9126`](../../../v8/BUILD.gn#L9126) | 静态构建下的对外 group：`v8_base` + `v8_snapshot` |
| 33 | `int main`（mksnapshot） | [`src/snapshot/mksnapshot.cc:225`](../../../v8/src/snapshot/mksnapshot.cc#L225) | 工具入口；起真 Isolate 再拍扁 |
| 34 | `CreateSnapshotDataBlob` | [`src/snapshot/mksnapshot.cc:159`](../../../v8/src/snapshot/mksnapshot.cc#L159) | 传 `FunctionCodeHandling::kClear`，即清掉顶层函数代码 |
| 35 | `CreateSnapshotDataBlobInternal` | [`src/snapshot/snapshot.cc:819`](../../../v8/src/snapshot/snapshot.cc#L819) | 建 context、跑 embed 脚本、SetDefaultContext |
| 36 | `SnapshotCreatorImpl::CreateBlob` | [`src/snapshot/snapshot.cc:1069`](../../../v8/src/snapshot/snapshot.cc#L1069) | GC → ReadOnlyPromotion → 清可重建数据 → 调 Snapshot::Create |
| 37 | `Snapshot::ClearReconstructableDataForSerialization` | [`src/snapshot/snapshot.cc:225`](../../../v8/src/snapshot/snapshot.cc#L225) | 把已编译代码换成 `CompileLazy`（快照不含函数代码的直接证据） |
| 38 | `Snapshot::Create` | [`src/snapshot/snapshot.cc:406`](../../../v8/src/snapshot/snapshot.cc#L406) | 本文出口；四段序列化的总调度 |
| 39 | `ReadOnlySerializer::Serialize` | [`src/snapshot/read-only-serializer.cc:574`](../../../v8/src/snapshot/read-only-serializer.cc#L574) | 顺序第 1：只读堆整页镜像 + builtin Code 对象 |
| 40 | `StartupSerializer::SerializeStrongReferences` | [`src/snapshot/startup-serializer.cc:183`](../../../v8/src/snapshot/startup-serializer.cc#L183) | 顺序第 2：isolate roots（先 smi 再 immortal immovables） |
| 41 | `ContextSerializer::Serialize` | [`src/snapshot/context-serializer.cc:40`](../../../v8/src/snapshot/context-serializer.cc#L40) | 顺序第 3：每个 context 一次 |
| 42 | `StartupSerializer::SerializeWeakReferencesAndDeferred` | [`src/snapshot/startup-serializer.cc:167`](../../../v8/src/snapshot/startup-serializer.cc#L167) | 顺序第 4：必须在所有 context 之后（context 会追加 object cache） |
| 43 | `SharedHeapSerializer::FinalizeSerialization` | [`src/snapshot/shared-heap-serializer.cc:55`](../../../v8/src/snapshot/shared-heap-serializer.cc#L55) | 顺序第 5（最后）：注释明说"在 startup 与 context 之后调用" |
| 44 | `Serializer::SerializeDeferredObjects` | [`src/snapshot/serializer.cc:158`](../../../v8/src/snapshot/serializer.cc#L158) | 延迟对象队列的消费点，每个 section 末尾收尾 |
| 45 | `Serializer::ObjectSerializer::Serialize` | [`src/snapshot/serializer.cc:966`](../../../v8/src/snapshot/serializer.cc#L966) | 单对象序列化；递归过深则入 deferred 队列 |
| 46 | `SnapshotImpl::CreateSnapshotBlob` | [`src/snapshot/snapshot.cc:532`](../../../v8/src/snapshot/snapshot.cc#L532) | 拼头部 + 可选 V8_SNAPSHOT_COMPRESSION |
| 47 | `SnapshotImpl::kNumberOfContextsOffset` | [`src/snapshot/snapshot.cc:94`](../../../v8/src/snapshot/snapshot.cc#L94) | blob 布局的起点；`:76` 注释是权威定义 |
| 48 | `ReadOnlySnapshotOffset` | [`src/snapshot/snapshot.cc:127`](../../../v8/src/snapshot/snapshot.cc#L127) | RO 段放在头部之后最前（为了对齐） |
| 49 | `WriteEmbeddedFile` | [`src/snapshot/mksnapshot.cc:194`](../../../v8/src/snapshot/mksnapshot.cc#L194) | 机器码写 `embedded.S`——builtins 字节不在快照里 |
| 50 | `Snapshot::Initialize` | [`src/snapshot/snapshot.cc:180`](../../../v8/src/snapshot/snapshot.cc#L180) | 启动侧：验版本/校验和，抽 4 段 |
| 51 | `InitWithSnapshot` | [`src/snapshot/snapshot.cc:202`](../../../v8/src/snapshot/snapshot.cc#L202) | 交给 Isolate 的交接点 |
| 52 | `Isolate::InitWithSnapshot` | [`src/execution/isolate.cc:5939`](../../../v8/src/execution/isolate.cc#L5939) | 三个 SnapshotData 非空断言后转 `Init` |
| 53 | `Isolate::Init` | [`src/execution/isolate.cc:6149`](../../../v8/src/execution/isolate.cc#L6149) | 全局分叉点的宿主函数 |
| 54 | `create_heap_objects` 分叉 | [`src/execution/isolate.cc:6158`](../../../v8/src/execution/isolate.cc#L6158) | **"从快照反序列化 vs 现场建堆"的那一行** |
| 55 | `Isolate::CreateAndSetEmbeddedBlob` | [`src/execution/isolate.cc:5826`](../../../v8/src/execution/isolate.cc#L5826) | 只在真编译分支跑：把 builtins 汇编成 off-heap blob |
| 56 | `SetupIsolateDelegate::SetupHeap` | [`src/init/setup-isolate-full.cc:14`](../../../v8/src/init/setup-isolate-full.cc#L14) | 全量版：`create_heap_objects` 为真才真造堆 |
| 57 | `SetupIsolateDelegate::SetupBuiltins` | [`src/init/setup-isolate-full.cc:23`](../../../v8/src/init/setup-isolate-full.cc#L23) | 全量版：`compile_builtins` 为真才编译 |
| 58 | `SetupBuiltinsInternal` | [`src/builtins/setup-builtins-internal.cc:470`](../../../v8/src/builtins/setup-builtins-internal.cc#L470) | 真正逐个生成 builtin 的实现 |
| 59 | `SetupIsolateDelegate::SetupBuiltins`（空版） | [`src/init/setup-isolate-deserialize.cc:20`](../../../v8/src/init/setup-isolate-deserialize.cc#L20) | 有快照构建里链接的空实现——"跳过"是链接期决定 |
| 60 | `ObjectPostProcessor::Finalize` | [`src/snapshot/read-only-deserializer.cc:209`](../../../v8/src/snapshot/read-only-deserializer.cc#L209) | `MarkInitialized()`：反序列化完 builtins 表即就绪 |
| 61 | `PostProcessCode` | [`src/snapshot/read-only-deserializer.cc:395`](../../../v8/src/snapshot/read-only-deserializer.cc#L395) | 把 RO 里的 Code 指向 embedded blob |
| 62 | `SetInstructionStartForOffHeapBuiltin` | [`src/snapshot/read-only-deserializer.cc:409`](../../../v8/src/snapshot/read-only-deserializer.cc#L409) | "有 Code 对象、无 Code 字节"的接缝具体实现 |
| 63 | `CodeSerializer::Serialize` | [`src/snapshot/code-serializer.cc:87`](../../../v8/src/snapshot/code-serializer.cc#L87) | code cache 生产（与快照正交） |
| 64 | `CodeSerializer::SerializeSharedFunctionInfo` | [`src/snapshot/code-serializer.cc:141`](../../../v8/src/snapshot/code-serializer.cc#L141) | 覆盖率开启时**不序列化字节码**的分支 |
| 65 | `CodeSerializer::Deserialize` | [`src/snapshot/code-serializer.cc:529`](../../../v8/src/snapshot/code-serializer.cc#L529) | code cache 消费侧 |
| 66 | `ScriptCompiler::CreateCodeCache` | [`src/api/api.cc:2943`](../../../v8/src/api/api.cc#L2943) | 公共 API 侧入口，内含"快照期间禁用"的 ApiCheck |
| 67 | `Heap::SetUp` | [`src/heap/heap.cc:5276`](../../../v8/src/heap/heap.cc#L5276) | 同一分叉的另一半（H-BOOT-TO-HEAP） |
| 68 | `v8_executable("v8_unittests")` | [`test/unittests/BUILD.gn:226`](../../../v8/test/unittests/BUILD.gn#L226) | 最大套件的二进制目标 |
| 69 | `SHELL`（unittests） | [`test/unittests/testcfg.py:20`](../../../v8/test/unittests/testcfg.py#L20) | 套件用哪个二进制由这个常量决定 |
| 70 | `TestLoader._list_test_filenames`（unittests） | [`test/unittests/testcfg.py:49`](../../../v8/test/unittests/testcfg.py#L49) | 用 `--gtest_list_tests` 让二进制自报用例 |
| 71 | `SHELL`（bigint） | [`test/bigint/testcfg.py:9`](../../../v8/test/bigint/testcfg.py#L9) | `bigint_shell`：用例名由 `--list` 给出 |
| 72 | `TestSuite`（mjsunit） | [`test/mjsunit/testcfg.py:67`](../../../v8/test/mjsunit/testcfg.py#L67) | JS 类套件的标准形态 |
| 73 | `TestCombiner`（mjsunit） | [`test/mjsunit/testcfg.py:148`](../../../v8/test/mjsunit/testcfg.py#L148) | 唯一支持"多用例合并成一个进程"的套件 |
| 74 | `TestCase`（fuzzer） | [`test/fuzzer/testcfg.py:55`](../../../v8/test/fuzzer/testcfg.py#L55) | fuzzer 用例按子目录拼 `v8_simple_*_fuzzer` 名 |
| 75 | `TestCase`（debugging） | [`test/debugging/testcfg.py:17`](../../../v8/test/debugging/testcfg.py#L17) | shell 是 python 自身，d8 走参数（唯一非 d8/非 gtest 形态） |

## 5. 多实现说明（V8 特有）

这条流程里"同一件事多份实现"体现在 **5 个维度**，本文的覆盖情况逐条声明：

1. **测试运行器的两套 framework**：
   - `standard_runner.StandardTestRunner`（默认，本文主体）
   - [`num_fuzzer.NumFuzzer @ tools/testrunner/num_fuzzer.py:31`](../../../v8/tools/testrunner/num_fuzzer.py#L31)（`--framework=num_fuzzer`，跑随机 flag 组合）
   - **本文覆盖**：两者都提到，但只详述 standard；num_fuzzer 的随机 flag 生成器不展开（属 fuzz 基建，且本树无法运行）。
   - 不覆盖的理由：num_fuzzer 的语义依赖 `MORE_VARIANTS` 与随机种子组合，静态阅读无法给出可信结论。

2. **用例枚举的三种范式**：
   - 目录扫描（[`JSTestLoader @ tools/testrunner/local/testsuite.py:196`](../../../v8/tools/testrunner/local/testsuite.py#L196)）—— 14 个 JS 类套件
   - 二进制自报（`--gtest_list_tests` / `--list`）—— unittests、wasm-api-tests、bigint
   - 固定单用例（mkgrokdump）—— `test/mkgrokdump/testcfg.py` 只有一个用例
   - **本文覆盖**：三种都写了（3.2 节的表 + `_list_test_filenames` 锚点）。
   - 不覆盖的理由：无。

3. **`SetupIsolateDelegate` 的两份实现（本文最重要的一条）**：
   - `src/init/setup-isolate-full.cc`（真正造堆 + 编译 builtins）
   - `src/init/setup-isolate-deserialize.cc`（空实现，`CHECK_WITH_MSG` 断言不该被调到）
   - **本文覆盖**：两份都给了锚点，并明确指出"跳过 builtins 编译"是链接期决定而非运行期 if。
   - 不覆盖的理由：无。**哪一份进最终产物已在 BUILD.gn 里定位到**：空版属 `v8_snapshot`
     （[`sources = [ "src/init/setup-isolate-deserialize.cc" ] @ BUILD.gn:3801`](../../../v8/BUILD.gn#L3801)），全量版属 `v8_init`
     （[`src/init/setup-isolate-full.cc @ BUILD.gn:4031`](../../../v8/BUILD.gn#L4031)），而 `v8_init` 只被 `mksnapshot` 依赖（[`:v8_init" @ BUILD.gn:8654`](../../../v8/BUILD.gn#L8654)）。
     两个文件在源码上互斥（[`setup-isolate-deserialize.cc:13`](../../../v8/src/init/setup-isolate-deserialize.cc#L13) 的 `CHECK_WITH_MSG(!create_heap_objects, ...)`）。
     **静态层面这条链是完整的；但"最终链接结果"仍无构建产物可验**——这是 unverifiable，不是 open_question。

4. **快照的两种来源**：
   - 内置快照（`src/snapshot/snapshot.cc` 的 `Snapshot::DefaultSnapshotBlob`，来自 `embedded.S` + blob）
   - 外部快照（`src/snapshot/snapshot-external.cc`，`V8_USE_EXTERNAL_STARTUP_DATA`，运行时从文件读并 `SetSnapshotFromFile`）
   - 无快照（`src/snapshot/snapshot-empty.cc`，`DefaultSnapshotBlob()` 返回 `nullptr`）
   - **本文覆盖**：三份文件都读了，`snapshot-external.cc` 与 `snapshot-empty.cc` 的差异在 3.6 的"常见误解"里点明（`ShouldVerifyChecksum` 的行为不同）。
   - 不覆盖的理由：外部快照的 Android 专用路径（`external_startup_checksum_verified` 只验一次）没有深挖，属平台细节。

5. **测试的 4 类形态**：
   - `.js` 语义测试（mjsunit/test262/webkit/intl/message/filecheck/wasm-js/wasm-spec-tests）
   - C++ gtest（unittests/wasm-api-tests）
   - libFuzzer（fuzzer）+ REPRL（fuzzilli）
   - 自定义 shell（bigint/mkgrokdump）+ python 驱动（debugging）
   - **本文覆盖**：四类都在 3.2 表里标注了"用例形态"与"是否需要 d8"。
   - 不覆盖的理由：fuzzer 的具体 fuzz 目标实现（`test/fuzzer/*.cc` 28 个）不在本文范围，属 fuzz 基建而非 FLOW-13 的编排层。

**明确不覆盖的实现**：`test/js-perf-test` 与 `test/memory` 走 `tools/run_perf.py`（`--outdir` + 位置参数指定 suite 配置 JSON，
见 [`run_perf.py:1410`](../../../v8/tools/run_perf.py#L1410) 的 `parser.add_argument('suite', nargs='+', ...)`），完全不经过 `tools/testrunner/`。
本文只在 3.2 表里给它们定位，**不展开 run_perf 的统计逻辑**（那是性能测量，不是测试编排）。

## 6. 与其他流程的衔接

FLOW-13 在契约里**没有出向 handoff**（§13 原文："无出向 handoff；接收 FLOW-02 的 H-BOOT-TO-BUILTINS 与 FLOW-03 的结论"）。
因此本节只列**入向**引用，全部使用契约冻结的 anchor_id：

| anchor_id | 方向 | from（上游交出什么） | to（本文从哪里接，含实测行号） |
|-----------|------|--------------------|------------------------------|
| `H-BOOT-TO-BUILTINS` | FLOW-02 → 本文 | Isolate 初始化时决定"从快照反序列化 vs 现场编译 builtins" | [`SetupIsolateDelegate::SetupBuiltins @ src/init/setup-isolate-full.cc:23`](../../../v8/src/init/setup-isolate-full.cc#L23) |
| `H-BOOT-TO-HEAP` | FLOW-02/FLOW-09 → 本文 | `Heap::SetUp` 完成，此后分配与 GC 生效 | [`Heap::SetUp @ src/heap/heap.cc:5276`](../../../v8/src/heap/heap.cc#L5276) |

补充说明（不新增 anchor_id，只用已有锚点把 three-way 关系讲清）：

- **`H-BOOT-TO-BUILTINS` 的三种落地形态**：
  1. 无快照：[`Isolate::Init @ src/execution/isolate.cc:6149`](../../../v8/src/execution/isolate.cc#L6149) 里 `create_heap_objects == true` →
     [`SetupBuiltins(this, true) @ src/execution/isolate.cc:6483`](../../../v8/src/execution/isolate.cc#L6483) → full 版真编译 → [`CreateAndSetEmbeddedBlob @ src/execution/isolate.cc:5826`](../../../v8/src/execution/isolate.cc#L5826)。
  2. 有快照：`create_heap_objects == false` → [`SetupBuiltins(this, false) @ src/execution/isolate.cc:6496`](../../../v8/src/execution/isolate.cc#L6496) →
     deserialize 版空实现 [`src/init/setup-isolate-deserialize.cc:20`](../../../v8/src/init/setup-isolate-deserialize.cc#L20)，builtins 由 `ReadOnlyDeserializer` 的
     `ObjectPostProcessor::Finalize` @ [src/snapshot/read-only-deserializer.cc:209](../../../v8/src/snapshot/read-only-deserializer.cc#L209) 收尾。
  3. 生成快照：`mksnapshot` 走第 1 条路径把 builtins 全编译出来，再序列化——所以第 2 条路径才有东西可反序列化。
  **这三条路径共用同一个符号 `SetupIsolateDelegate::SetupBuiltins`，区别只在链接哪份 .cc 与传什么布尔值。**
- **与 FLOW-03 的边界**：builtins 的"怎么生成"（Torque → CSAGenerator → 汇编）属 FLOW-03；
  本文只回答"什么时候生成、生成后放哪、为什么第二次启动不用再生成"。
  [`SetupBuiltinsInternal @ src/builtins/setup-builtins-internal.cc:470`](../../../v8/src/builtins/setup-builtins-internal.cc#L470) 是两边的接缝符号（FLOW-03 讲它体内，
  本文讲它的**调用条件**）。
- **与 FLOW-02 的边界**：`Isolate::Init` 的完整初始化序列属 FLOW-02；本文只截取 `create_heap_objects` 这一个布尔量的使用点
  （[`src/execution/isolate.cc:6158`](../../../v8/src/execution/isolate.cc#L6158)）与它分出的两条支路。
- **与 FLOW-12 的边界**：`--allow-natives-syntax` 是测试侧的观测手段（`%ProfileCreateSnapshotDataBlob()` 就靠它），
  属 FLOW-12 的观测工具集；本文只在 `test/memory/Memory.json` 的 flags 里提到它。

## 7. open_questions

1. **`test/torque` 与 `test/memory` 的套件归属**：两个目录都没有 `testcfg.py`，也不在 `TEST_MAP`、`TESTSUITES_TARGETS`（[`tools/dev/gm.py:144`](../../../v8/tools/dev/gm.py#L144)）
   或 `test/BUILD.gn` 的任何 group 里。`test/torque/test-torque.tq` 被 [`BUILD.gn:2496`](../../../v8/BUILD.gn#L2496) 编进 Torque 输入（即它是**编译期输入**，不是测试）；
   `test/memory` 靠 `test/memory/Memory.json` + `run.js` 由 `tools/run_perf.py` 驱动。**"22 个套件"的口径不清**，本文按目录如实列出，未强行归类。
2. **`test/js-perf-test` 同类问题**：312 文件、14 个 `.json`，`docs/test.md` 称其为 microbenchmark 并给出 `tools/run_perf.py` 调用示例，
   但它也在 `test/` 下、也被 `utils.GetSuitePaths` 列为目录。它算"套件"还是"基准"，契约未定义。
3. **`FunctionCodeHandling::kKeep` 的实际收益未知**：[`mksnapshot.cc:164`](../../../v8/src/snapshot/mksnapshot.cc#L164) 固定传 `kClear`，所以默认快照不含顶层函数代码。
   若嵌入者传 `kKeep`，快照会含代码——但**体积增长多少、启动快多少，本树无法测量**。
4. **编译期开关的默认取值不可确认**：`V8_ENABLE_GEARBOX`（影响 [`ResetGearboxPlaceholderBuiltin @ src/snapshot/read-only-serializer.cc:135`](../../../v8/src/snapshot/read-only-serializer.cc#L135) 附近）、
   `V8_STATIC_ROOTS_GENERATION_BOOL`（影响 [`mksnapshot.cc:311`](../../../v8/src/snapshot/mksnapshot.cc#L311) 分支）、`V8_SNAPSHOT_COMPRESSION`（影响 `CreateSnapshotBlob` 的路径）
   都由 GN args 决定，本树无 `out/`，无法确认这份源码的默认配置。
5. **5 个套件的数据目录缺失**：`test/test262/data`、`test/mozilla/data`、`test/benchmarks/data`、`test/wasm-js/tests`、`test/wasm-spec-tests/tests`
   在本树均不存在（由 `DEPS` 的 `gclient sync` 或 GCS bucket 拉取）。后果：这些套件若真跑起来，`JSTestLoader._list_test_filenames`
   会扫到 0 个文件——**列测试阶段就会静默产出空集合，而不是报错**（`os.walk` 对不存在的目录返回空）。
   这是静态阅读的推断，**未能实测**。
6. **`gm.py` 的首次失败点只能推断**：结论是 `gn gen`（[`tools/dev/gm.py:559`](../../../v8/tools/dev/gm.py#L559)）因 `.gn:18` 的 `//build/config/BUILDCONFIG.gn`
   与 [`BUILD.gn:7`](../../../v8/BUILD.gn#L7) 的 `//build/config/android/config.gni` 等导入缺失而失败，但具体错误文案（GN 是报 "Unable to load" 还是
   先报 `script_executable` 缺失）**需要实际执行才能确定**，本文不给断言。
7. **`.status` 静态检查的覆盖面**：[`PresubmitCheck @ tools/testrunner/local/statusfile.py:328`](../../../v8/tools/testrunner/local/statusfile.py#L328) 被
   [`tools/v8_presubmit.py:767`](../../../v8/tools/v8_presubmit.py#L767) 的 `StatusFilesProcessor.ProcessFiles` 调用，同一循环里还有
   `_CheckStatusFileForDuplicateKeys`。因此 presubmit 会抓"status 里写了不存在的测试名"与"重复 key"两类错误，
   **但不会抓"漏写"**（某测试该被 SKIP 却没写，静态检查无从发现）。
   本文只确认了这条调用链，**没有确认 presubmit 触发条件**（`IsRelevant` 恒返回 True，但何时被调起由 depot_tools 决定，本树无 `infra/`）。
8. **`test/debugging` 的 d8 依赖强度**：[`PYTestCase._get_cmd_params @ test/debugging/testcfg.py:25`](../../../v8/test/debugging/testcfg.py#L25) 把
   `self.test_config.shell_dir / 'd8'` 塞进参数，所以它"间接需要 d8"；但 `.status` 里只有 1 处 SKIP，
   说明它默认是被跑到还是被整体跳过，取决于 `debugging.status` 的条件表达式——**本树无 build_config.json，无法求值**。

---

## 附：`experimental/` 的定位（**本项目 14 条流程都不覆盖**）

实测：`find experimental -type f | wc -l` = **446**；`find experimental -name '*.cc' -o -name '*.h' -o -name '*.js' -o -name '*.py' | xargs wc -l` = **221,892** 行，
加上 24 个 `.md` 的 **7,831** 行，合计 **229,723** 行（与任务书给的数字一致）。

组成（`ls experimental/` 实测 7 个子目录 + 2 个文件）：

| 子目录 | 文件数 | 内容 |
|--------|--------|------|
| `experimental/redline/` | 294 | 最大的一块：变异/最小化/语料生成工具链，含 `skills/` 下的 agent 技能包 |
| `experimental/garage/` | 55 | 负载/工作负载（`fixtures/workloads`）与解析器实验 |
| `experimental/dataflow/` | 41 | 数据流分析原型（含 `webui/`） |
| `experimental/d8/` | 36 | `mock-dom/`（假 DOM 绑定）与 `speedometer-harness/` |
| `experimental/merge_concurrency_model_checker/` | 8 | 并发模型检查器 |
| `experimental/regmole/` | 7 | 正则相关实验 |
| `experimental/fuzztests/` | 3 | fuzz 测试实验 |

`experimental/README.md` 原文（7 行）："This is a directory where anything goes - a place for experiments and tools
which are not code reviewed and/or do not meet the quality standards of the rest of the codebase."

**它会被主产品构建触及吗**：只有一处——[`BUILD.gn:9247`](../../../v8/BUILD.gn#L9247) 的 `if (v8_enable_experimental_mock_dom)` 分支
会把 `experimental/d8/mock-dom/*.cc` 编进 `d8`（[`v8_executable("d8") @ BUILD.gn:9197`](../../../v8/BUILD.gn#L9197) 的 sources）。
该分支由 GN arg 控制，**默认不开启**（本树无 `out/`，无法确认实际取值）。

**声明**：本项目的 14 条流程（FLOW-01…FLOW-14）**全部不覆盖 `experimental/`**。
契约 §五 明确"禁止把 `experimental/` 的行为当作主产品行为陈述"；
本文提及它只是因为 FLOW-13 的 scope 边界需要说清"哪些目录不属于主测试/构建体系"。
`experimental/` 内没有任何 `testcfg.py`，不属于本文 3.2 节的 22 个套件。
