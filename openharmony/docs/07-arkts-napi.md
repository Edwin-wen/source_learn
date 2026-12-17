---
doc_id: FLOW-07
title: ArkTS/JS 运行时与 NAPI 桥
owner: flow-runtime
status: done
confidence: high
source_root: /home/edwin/SourceCode/openharmony
source_rev: manifest f61cde98
scope_in:
  - "arkcompiler/ets_frontend：es2abc（es2panda）编译入口（.ets/.ts → .abc）与产物形式（Panda 文件）"
  - "arkcompiler/ets_frontend + developtools/ace_ets2bundle：es2abc 的调用方与 requireNapi 注入"
  - "arkcompiler/ets_runtime：JSNApi::Execute → JSPandaFileExecutor → EcmaInterpreter 三层执行主链"
  - "foundation/arkui/napi：napi_module_register、NativeModuleManager 的按 moduleName 查找/加载/调用、napi_value 转换、napi_env 生命周期、ReferenceManager 与 scope 机制"
  - "arkcompiler/jsvm：JSVM-API 的定位（基于 V8 的另一套接口壳）"
  - "foundation/ability/ability_runtime：JsUIAbility/JsRuntime 如何经 NAPI 加载系统模块并调用 ArkTS 侧 Ability 代码"
scope_out:
  - "逐条字节码指令语义（只到 EcmaInterpreter::Execute 与 RunInternal 分派层）"
  - "GC、AOT/JIT 编译器优化细节（只点名存在哪些层）"
  - "Node.js 兼容层（libuv 事件循环之外的 Node 模块兼容、npm 生态）"
  - "Lite 版（JS 引擎 JerryScript / lite 运行时）"
  - "ArkTS 1.2（ets2panda/静态核心）的完整语义与标准库验证"
entry_anchor: "napi_module_register @ foundation/arkui/napi/native_engine/native_node_api.cpp:35"
exit_anchor: "LoadNativeModule @ foundation/arkui/napi/module_manager/native_module_manager.cpp:1423"
handoff:
  - peer: FLOW-05
    direction: in
    anchor_id: "H-ABILITY-TO-RUNTIME"
    from: "Ability::OnStart @ foundation/ability/ability_runtime/frameworks/native/ability/native/ability.cpp:163"
    to: "napi_module_register @ foundation/arkui/napi/native_engine/native_node_api.cpp:35"
unverifiable:
  - "jsvm 的 V8 实体未在本树 checkout：third_party/ 现已部分 checkout（含 node、skia 等 128 个子仓），但仍无 V8 源码/头文件（third_party 下无 v8.h，jsvm copy_v8.sh 从外部 v8_path 拷预置 libv8_shared.so）；本机只能静态读到 jsvm 的 C 接口壳与它调用 v8::* 的事实，无法验证所链接 V8 的版本与编译参数。"
  - "NAPI 模块的 napi_module 结构体本体（nm_version/nm_flags/nm_filename/nm_register_func/nm_modname/nm_priv/reserved）定义在 Node 头文件 node_api.h 中；third_party/node 现已 checkout（2026-12-18），third_party/node/src/node_api.h:34 即 `typedef struct napi_module`、:38 为 nm_register_func、:83 为 NAPI_MODULE 宏；本文结构描述按该权威头文件订正。"
  - "es2abc 的实际编译产物没有在 out/ 下生成（本机无 out/、无 SDK），无法用十六进制/读取器实测 .abc 的版本字节与段布局；产物格式结论来自 runtime_core 的 File::MAGIC / File::Header 定义与 es2abc 调用 AsmEmitter::Emit 的静态路径。"
  - "ets2panda（ArkTS 1.2 / static_core 静态前端）是否已接入目标产品的 HAP 构建：本机只能看到 `ets2panda/aot/BUILD.gn` 定义了同名的 `es2panda` 可执行目标与 build/config 里的 ets2abc 变量，具体由 hvigor/CI 选用哪个前端（ArkTS 1.0 的 es2abc 还是 ets2panda 的 es2abc）取决于未 checkout 的开发者工具配置，无法确认。"
  - "NativeModuleManager 的默认模块搜索路径与产品实际安装目录的对应关系：代码里的路径前缀是编译宏分支（/system/lib64/module、/system/etc/abc 等），缺 out/ 与镜像无法确认目标产品的安装位置；且节点里的 dlopen 成功与否依赖运行时 seccomp/命名空间，未实跑。"
  - "能力边界：本机不能运行任何 .abc 或测试；执行模型结论均来自静态调用链，未做运行时验证。"
open_questions:
  - "产生 .abc 的上游工具到底是谁：对标准应用而言，README_zh.md 给的用法是 `./es2abc [options] file.js`，而 ets2bundle 的 initCmdEnv 在 es2abc 模式下只加 `--debug-info` 后由模块模式 `--merge-abc` 生成一个 modules.abc；但 .ets 不是 es2abc 的合法 --extension（VALID_EXTENSIONS 只有 js/ts/as/abc），.ets 在 ets2bundle 里先被 ts.transpileModule 转成 js。是否有产品/构建链直接让 es2abc 吃 .ets（或走 ets2panda 的 ats/ets 语言模式）未能从本机确认。"
  - "ts2abc 的历史定位：本树里 ts2abc 只剩 legacy_bin 的 API8 预置件与 es2panda/scripts/ts2abc.js 这个对 es2abc 的 Node 包装；旧版真正的 ts2abc 编译器（TypeScript → abc 的独立工具）在本树找不到源码，无法确认当前标准产品的构建是否还会走 ts2abc 路径。"
  - "requireNapi 的注入时机到底在哪个插件：ets2bundle 的 rollup-plugin-system-api 的 processLibso 会把 `import x from 'libx.so'` 改写成 `globalThis.requireNapi(...)`；但 ArkTS 1.0 的 @ohos.* 系统 API 生成 requireNapi 的还有别的插件/阶段（如 ets_ui 的 etsTransform 用 ts.transpileModule 做 TS→JS 与 UI 语法处理），完整顺序没有逐插件追完。"
  - "napi_value 与 C++ 值转换只追到\"指针/句柄 reinterpret_cast + Local<JSValueRef> 包装\"这一层：ArkNativeReference 的全局句柄槽、弱引用回调与 GC 的精确交互（何时从 global handle 表移除）未逐行核实。"
  - "napi_load_module / napi_load_module_with_info 走的是 Runtime 内部模块系统（NapiLoadModule → JSNApi::ExecuteNativeModule），和 requireNapi 走 NativeModuleManager 是两条不同的加载路径；两条路径的缓存与模块单例语义（同名模块是否会加载两次）未做运行时验证。"
  - "napi_env 的多线程语义：NativeCreateEnv 只保存注册回调（g_createNapiEnvCallback/g_destroyNapiEnvCallback），真正创建 env 的工厂回调由谁注册（推测是 AbilityRuntime/JsEnvironment 或 ArkUI）未在全仓 grep 中确认注册点。"
---

# FLOW-07 ArkTS/JS 运行时与 NAPI 桥

> 本文回答两个问题：**.ets/.ts 怎样变成可执行的字节码 `.abc`，以及 `.abc` 怎样在方舟 VM 上跑起来**；**JS 怎样经 NAPI 调用 C++，C++ 又怎样回到 JS**。
> 源码位置按相对路径链接，行号已用 `plan/verify_anchors.py` 机械校验。

---

## 1. 一句话总览

**构建期**，`developtools/ace_ets2bundle` 的编译器在 `es2abc` 模式下先把 `.ets` 经 TypeScript 转译成 `.js`（`etsTransform` 的 `ts.transpileModule`），再把文件清单与选项交给 [es2abc 的 `main`](../../../openharmony/arkcompiler/ets_frontend/es2panda/aot/main.cpp#L430)（GN 目标名 `es2panda`、输出名 `es2abc`），经 `Options::Parse` → `Compiler::CompileFiles` → `EmitFileQueue` → `AsmEmitter::Emit` 产出一个 **Panda 格式的 `.abc`**（魔数 `PANDA\0\0\0`）；**运行期**，应用进程里 `JsEnvironment::Initialize` 创建 `EcmaVM` + `ArkNativeEngine`，`JsRuntime::RunScript` 经 `JSNApi::Execute` → `JSPandaFileExecutor::ExecuteFromAbcFile` → `EcmaVM::InvokeEcmaEntrypoint` → `EcmaInterpreter::Execute` 解释执行字节码；而 JS 调用 `import x from 'libx.so'` 编译后变成 `globalThis.requireNapi("x")`，`ArkNativeEngine::RequireNapi` 经 [NativeModuleManager::LoadNativeModule](../../../openharmony/foundation/arkui/napi/module_manager/native_module_manager.cpp#L1423) 按模块名拼出 `libx.z.so` 路径、`dlopen`、读取 `.so` 的 constructor 已登记的 `napi_module`，再调用 `nm_register_func(exports)` 得到 JS 导出对象。跨 **TS/JS（构建期）→ C++（前端、VM、NAPI）→ .so 插件**，运行期全部在**应用进程**内，无 IPC。

---

## 2. 时序图

```mermaid
sequenceDiagram
    autonumber
    participant DEV as 构建机：ets2bundle (ts 进程)
    participant E2 as es2abc (cpp, 构建机 host)
    participant APP as ArkTS/JS 应用代码 (ets/js, 应用进程)
    participant JSR as JsRuntime / JsUIAbility (cpp, 应用进程)
    participant ANE as ArkNativeEngine (cpp, 应用进程)
    participant NMM as NativeModuleManager (cpp, 应用进程)
    participant SO as libx.z.so (cpp 动态库, 应用进程)
    participant VM as EcmaVM + EcmaInterpreter (cpp, 应用进程)

    DEV->>DEV: etsTransform: ts.transpileModule(.ets → .js)
    DEV->>E2: initCmdEnv → es2abc --output modules.abc --merge-abc @filesInfo
    E2->>E2: main → Options::Parse → Compiler::CompileFiles
    E2->>E2: EmitFileQueue → AsmEmitter::Emit → PANDA 格式 .abc
    Note over DEV,E2: 产物落到 HAP/module 的 ets/modules.abc

    JSR->>ANE: JsEnvironment::Initialize → JSNApi::CreateJSVM + new ArkNativeEngine
    ANE->>VM: JSNApi::SetEnv / 注册 global.requireNapi(RequireNapi)
    JSR->>JSR: JsUIAbility::Init → UpdateAbilityObj → JsRuntime::LoadModule
    JSR->>ANE: JsRuntime::RunScript → LoadScript → ArkNativeEngine::RunScriptPath
    ANE->>VM: JSNApi::Execute(vm, modules.abc, "_GLOBAL::func_main_0")
    VM->>VM: JspandaFileExecutor::ExecuteFromAbcFile → Execute
    VM->>VM: EcmaVM::InvokeEcmaEntrypoint → EcmaInterpreter::Execute → RunInternal
    Note over APP,VM: 字节码开头执行 requireNapi("x") / 已生成的 import

    APP->>ANE: requireNapi("x") (via globalThis.requireNapi)
    ANE->>NMM: GetInstance → LoadNativeModuleWithErrorInfo("x",...)
    NMM->>NMM: GetNativeModulePath → /system/lib64/module/libx.z.so
    NMM->>SO: dlopen (dlsym 动态符号)
    Note over SO: dlopen 触发 .so 的 __attribute__((constructor))
    SO->>NMM: napi_module_register(&_module) (在 constructor 里)
    NMM->>NMM: Register(&module) 存入 NativeModule 链表
    ANE->>SO: module->registerCallback(env, exports) 即 Init(env, exports)
    SO->>SO: napi_define_properties(env, exports, ...)
    SO-->>ANE: exports (napi_value)
    ANE-->>APP: 导出对象

    APP->>SO: 调用导出对象上的方法 (如 add(1,2))
    SO->>ANE: napi_get_cb_info / napi_get_value_int32 等 NAPI
    ANE-->>SO: 返回结果
    SO-->>APP: JS 值

    Note over JSR,VM: 注入：ability_context_module.cpp 里的 napi_module_register(&_module)
    JSR->>ANE: LoadSystemModuleByEngine("application.AbilityContext", argv)
    ANE->>NMM: requireNapi("application.AbilityContext")
    NMM->>SO: libabilitycontext_napi.so → constructor → napi_module_register
    ANE->>ANE: CallObjectMethod → napi_call_function(onCreate/onStart)
    ANE->>VM: 进入 ArkTS 侧 UIAbility 的 onCreate/onStart
```

图中**进程边界只有一条**：构建机（`ts`/`es2abc`）→ 应用进程；其余全部在应用进程内。**语言边界**：构建期 `ts/ets → cpp(es2abc)`；运行期 `ets/js → cpp(VM, NAPI) → cpp(.so)`。

---

## 3. 分阶段正文

### 3.1 阶段一：es2abc 的入口与 .ets/.ts → .abc

**做什么**：前端工具是 `arkcompiler/ets_frontend`，主可执行目标是 GN 里的 `es2panda`（`ohos_executable("es2panda")`，`output_name = "es2abc"`）。入口是 [es2panda/aot/main.cpp:430](../../../openharmony/arkcompiler/ets_frontend/es2panda/aot/main.cpp#L430) 的 `main`，它调用 [Run](../../../openharmony/arkcompiler/ets_frontend/es2panda/aot/main.cpp#L356)（[main.cpp:356](../../../openharmony/arkcompiler/ets_frontend/es2panda/aot/main.cpp#L356)）；`Run` 里先 [Options::Parse](../../../openharmony/arkcompiler/ets_frontend/es2panda/aot/options.cpp#L537) 解析命令行，再 `Compiler::setExpectedProgsCount` 后调 `Compiler::CompileFiles` 编译全部源文件，最后经 [GenerateAbcFiles](../../../openharmony/arkcompiler/ets_frontend/es2panda/aot/main.cpp#L273) 里的 `EmitFileQueue` 写 `.abc`。

**关键锚点**：
- [main.cpp:430](../../../openharmony/arkcompiler/ets_frontend/es2panda/aot/main.cpp#L430) `main`：`MemManager` 初始化后 `return aot::Run(...)`。
- [main.cpp:356](../../../openharmony/arkcompiler/ets_frontend/es2panda/aot/main.cpp#L356) `Run`：`Options::Parse` → `Compiler::CompileFiles` → `GenerateAbcFiles`。
- [options.cpp:537](../../../openharmony/arkcompiler/ets_frontend/es2panda/aot/options.cpp#L537) `Options::Parse`：定义 `--output`（[options.cpp:581](../../../openharmony/arkcompiler/ets_frontend/es2panda/aot/options.cpp#L581)）、`--extension`（[options.cpp:542](../../../openharmony/arkcompiler/ets_frontend/es2panda/aot/options.cpp#L542)），合法扩展名只有 `js/ts/as/abc`（[options.cpp:43](../../../openharmony/arkcompiler/ets_frontend/es2panda/aot/options.cpp#L43)）。
- [es2panda.cpp:238](../../../openharmony/arkcompiler/ets_frontend/es2panda/es2panda.cpp#L238) `Compiler::CompileFiles`：建 `CompileFileQueue`、`queue->Schedule()/Consume()/Wait()` 并行解析编译各文件。
- [main.cpp:129](../../../openharmony/arkcompiler/ets_frontend/es2panda/aot/main.cpp#L129) `EmitFileQueue`：根据 `mergeAbc` 选单文件 `EmitSingleAbcJob` 或合并 `EmitMergedAbcJob`（[main.cpp:146](../../../openharmony/arkcompiler/ets_frontend/es2panda/aot/main.cpp#L146)）。
- [emitFiles.cpp:85](../../../openharmony/arkcompiler/ets_frontend/es2panda/aot/emitFiles.cpp#L85) `AsmEmitter::Emit`：单个 program 写 `.abc`；[emitFiles.cpp:111](../../../openharmony/arkcompiler/ets_frontend/es2panda/aot/emitFiles.cpp#L111) `AsmEmitter::EmitPrograms`：合并写。
- [emitter.cpp:1336](../../../openharmony/arkcompiler/ets_frontend/es2panda/compiler/core/emitter/emitter.cpp#L1336) `Emitter::Finalize`：编译前端把 AST 生成 `pandasm::Program` 后交给汇编器。
- [BUILD.gn:561](../../../openharmony/arkcompiler/ets_frontend/es2panda/BUILD.gn#L561) `output_name = "es2abc"`；[BUILD.gn:457](../../../openharmony/arkcompiler/ets_frontend/es2panda/BUILD.gn#L457) `ohos_executable("es2panda")`；[BUILD.gn:674](../../../openharmony/arkcompiler/ets_frontend/es2panda/BUILD.gn#L674) `group("es2panda_build")` 按 host 选 toolchain。

**产物是什么**：产物是 **Panda 字节码文件（`.abc`）**。运行期 `arkcompiler/runtime_core` 的 [file.cpp:30](../../../openharmony/arkcompiler/runtime_core/libpandafile/file.cpp#L30) 定义魔数 `File::MAGIC = {'P','A','N','D','A','\0','\0','\0'}`，[file.h:68](../../../openharmony/arkcompiler/runtime_core/libpandafile/file.h#L68) 的 `File::Header` 给出文件头结构（magic/checksum/version/file_size/foreign_off/num_classes/class_idx_off/…）。也就是说 es2abc 的产物是「类表 + 方法表 + 字符串/字面量区 + 字节码」的紧凑二进制，由运行期 `JSPandaFile` 读取。

**为什么这么设计**：① 把 TS/JS 语法糖、ArkTS 类型检查统一在编译期，运行期 VM 只认字节码，既避免每次启动重新解析又便于 AOT/JIT 复用同一 IR；② `mergeAbc`（`--merge-abc`）把多个模块合并成单个 `modules.abc`，减少安装后打开的文件数、也便于按 bundle 做一次 mmap；③ GN 目标叫 `es2panda` 而二进制叫 `es2abc`，是为了让 `group("es2panda_build")` 作为「前端构建」统一入口，对外只用 `es2abc` 名字。

**常见误解**：以为 `.ets` 直接喂给 es2abc。实际上本树中 `.ets` 先在 `developtools/ace_ets2bundle` 的 `etsTransform`（[rollup-plugin-ets-typescript.ts:196](../../../openharmony/developtools/ace_ets2bundle/compiler/src/fast_build/ets_ui/rollup-plugin-ets-typescript.ts#L196)）里经 `ts.transpileModule`（[rollup-plugin-ets-typescript.ts:588](../../../openharmony/developtools/ace_ets2bundle/compiler/src/fast_build/ets_ui/rollup-plugin-ets-typescript.ts#L588)）转成 JS、并把 `.ets` 改名成 `.js`（[ark_utils.ts:949](../../../openharmony/developtools/ace_ets2bundle/compiler/src/ark_utils.ts#L949)）后再交给 es2abc；`VALID_EXTENSIONS` 里没有 `ets`。「ets 由 es2abc 直接编译」只在 ArkTS 1.2 的 `ets2panda` 中成立（见 3.8）。

### 3.2 阶段二：谁真的在调用 es2abc（ets2bundle 的包装与 requireNapi 注入）

**做什么**：标准 ArkUI 应用的构建由 `developtools/ace_ets2bundle` 的编译器驱动（hvigor 侧调用）。它在 `pandaMode` 为 `es2abc` 时用 es2abc 生成合并 abc，在旧模式下用 ts2abc（Node 脚本）。

**关键锚点**：
- [common_mode.ts:83](../../../openharmony/developtools/ace_ets2bundle/compiler/src/fast_build/ark_compiler/common/common_mode.ts#L83) `initCmdEnv`：`isTs2Abc`（[common_mode.ts:86](../../../openharmony/developtools/ace_ets2bundle/compiler/src/fast_build/ark_compiler/common/common_mode.ts#L86)）→ 走 `ts2abcPath` + node；`isEs2Abc`（[common_mode.ts:98](../../../openharmony/developtools/ace_ets2bundle/compiler/src/fast_build/ark_compiler/common/common_mode.ts#L98)）→ 走 `es2abcPath`（[common_mode.ts:100](../../../openharmony/developtools/ace_ets2bundle/compiler/src/fast_build/ark_compiler/common/common_mode.ts#L100)）。
- [module_mode.ts:606](../../../openharmony/developtools/ace_ets2bundle/compiler/src/fast_build/ark_compiler/module/module_mode.ts#L606) `generateEs2AbcCmd`：拼 `--output "…/modules.abc" --file-threads … --merge-abc`（[module_mode.ts:613](../../../openharmony/developtools/ace_ets2bundle/compiler/src/fast_build/ark_compiler/module/module_mode.ts#L613)）；[module_mode.ts:760](../../../openharmony/developtools/ace_ets2bundle/compiler/src/fast_build/ark_compiler/module/module_mode.ts#L760) `generateMergedAbcOfEs2Abc` 用 `childProcess.exec` 执行 es2abc。
- [process_ark_config.ts:351](../../../openharmony/developtools/ace_ets2bundle/compiler/src/fast_build/ark_compiler/common/process_ark_config.ts#L351)：旧模式下 `ts2abcPath` 指向 `legacy_api8/src/index.js`。
- [rollup-plugin-system-api.ts:287](../../../openharmony/developtools/ace_ets2bundle/compiler/src/fast_build/system_api/rollup-plugin-system-api.ts#L287) `processLibso`：把 `import x from 'libx.so'` 改写成 `globalThis.requireNapi("x", true, "bundle/module")`（[rollup-plugin-system-api.ts:295](../../../openharmony/developtools/ace_ets2bundle/compiler/src/fast_build/system_api/rollup-plugin-system-api.ts#L295)）。
- [ts2abc.js:26](../../../openharmony/arkcompiler/ets_frontend/es2panda/scripts/ts2abc.js#L26) 支持 `es2abc=<path>` 覆盖，[ts2abc.js:52](../../../openharmony/arkcompiler/ets_frontend/es2panda/scripts/ts2abc.js#L52) `spawn(es2abc, args)`：这是**历史 ts2abc 名字对 es2abc 的包装**，不是独立编译器。
- [generate_js_bytecode.py:85](../../../openharmony/arkcompiler/ets_frontend/es2panda/scripts/generate_js_bytecode.py#L85)：构建模板 `es2abc_gen_abc` 调用的 Python 包装。
- [legacy_bin/BUILD.gn:38](../../../openharmony/arkcompiler/ets_frontend/legacy_bin/BUILD.gn#L38) `js_ts2abc_api8_linux`：ts2abc 只剩 API8 预置件。

**为什么这么设计**：把「工程构建（hvigor/rollup）」与「单文件编译（es2abc）」分层：ets2bundle 负责模块解析、依赖排序、bundle/module 两种构建模式、`requireNapi` 注入与缓存；es2abc 只负责把一个文件清单编译成 abc，保持命令行工具可独立测试（README 的 `./es2abc [options] file.js`）。这样 SDK 里只发一个 es2abc 二进制，IDE/preview/命令行都复用。

**常见误解**：以为构建期就有 NAPI 的 `.so` 参与。构建期只发生 `import`/`require` 的**文本改写**（变成 `globalThis.requireNapi`），不 dlopen；`.so` 的加载完全发生在运行期。

### 3.3 阶段三：执行链入口（VM 创建与 JSNApi::Execute 三层）

**做什么**：`arkcompiler/ets_runtime` 是方舟 JS/ArkTS VM。它的可执行入口是 [js_vm/main.cpp:300](../../../openharmony/arkcompiler/ets_runtime/ecmascript/js_vm/main.cpp#L300) 的 `main`（GN 目标 `ark_js_vm`，用于命令行/测试）；对**应用**而言，真正的入口是 `foundation/ability/ability_runtime` 调 `JSNApi::CreateJSVM` / `CreateEcmaVM` 和 `JSNApi::Execute`。

**关键锚点**：
- [js_vm/main.cpp:300](../../../openharmony/arkcompiler/ets_runtime/ecmascript/js_vm/main.cpp#L300) `main`：命令行把最后一个参数当 `.abc`，`Main`（[main.cpp:247](../../../openharmony/arkcompiler/ets_runtime/ecmascript/js_vm/main.cpp#L247)）→ `JSNApi::CreateEcmaVM` → `ExecutePandaFile`（[main.cpp:194](../../../openharmony/arkcompiler/ets_runtime/ecmascript/js_vm/main.cpp#L194)）。
- [jsnapi_expo.cpp:5374](../../../openharmony/arkcompiler/ets_runtime/ecmascript/napi/jsnapi_expo.cpp#L5374) `JSNApi::CreateEcmaVM`：直接 `EcmaVM::Create(options)`；头文件声明在 [jsnapi_expo.h:2060](../../../openharmony/arkcompiler/ets_runtime/ecmascript/napi/include/jsnapi_expo.h#L2060)。
- [jsnapi_expo.cpp:6173](../../../openharmony/arkcompiler/ets_runtime/ecmascript/napi/jsnapi_expo.cpp#L6173) `JSNApi::Execute(vm, fileName, entry, …)`：做线程检查后调 `JSPandaFileExecutor::ExecuteFromAbcFile`；声明在 [jsnapi_expo.h:1880](../../../openharmony/arkcompiler/ets_runtime/ecmascript/napi/include/jsnapi_expo.h#L1880)。
- [js_pandafile_executor.cpp:97](../../../openharmony/arkcompiler/ets_runtime/ecmascript/jspandafile/js_pandafile_executor.cpp#L97) `ExecuteFromAbcFile`：解析入口名后 `ExecuteFromFile`（[js_pandafile_executor.cpp:32](../../../openharmony/arkcompiler/ets_runtime/ecmascript/jspandafile/js_pandafile_executor.cpp#L32)）；`ExecuteFromFile` 里 `JSPandaFileManager::GetInstance()->LoadJSPandaFile(...)`（[js_pandafile_executor.cpp:37](../../../openharmony/arkcompiler/ets_runtime/ecmascript/jspandafile/js_pandafile_executor.cpp#L37)）把 `.abc` 载入。
- [js_pandafile_executor.cpp:225](../../../openharmony/arkcompiler/ets_runtime/ecmascript/jspandafile/js_pandafile_executor.cpp#L225) `JSPandaFileExecutor::Execute`：模块型入口走 `HostResolveImportedModule`/`Instantiate`/`Evaluate`；脚本型走 `vm->InvokeEcmaEntrypoint`。
- [ecma_vm.cpp:2848](../../../openharmony/arkcompiler/ets_runtime/ecmascript/ecma_vm.cpp#L2848) `EcmaVM::InvokeEcmaEntrypoint`：`JSPandaFileManager::GenerateProgram`（[ecma_vm.cpp:2858](../../../openharmony/arkcompiler/ets_runtime/ecmascript/ecma_vm.cpp#L2858)）拿到 `program->GetMainFunction`，进 `CommonInvokeEcmaEntrypoint`（[ecma_vm.cpp:2771](../../../openharmony/arkcompiler/ets_runtime/ecmascript/ecma_vm.cpp#L2771)）。

**为什么这么设计**：`JSNApi` 是 VM 对宿主（AbilityRuntime/ArkUI）唯一的 C++ 门面：宿主只需「建 VM → 执行 abc 文件/缓冲区 → 销毁」，不碰 `JSThread`/`JSPandaFile` 内部；把「执行一个文件」和「执行一个缓冲区（HAP 内内存映射，无需落盘）」分成不同重载，便于安全/沙箱场景（`ExecuteSecure*`）。应用入口函数名统一是 `_GLOBAL::func_main_0`（NAPI 层 [ark_native_engine.cpp:105](../../../openharmony/foundation/arkui/napi/native_engine/impl/ark/ark_native_engine.cpp#L105) 的 `PANDA_MAIN_FUNCTION`），这样任意 `.abc` 都能被同一套启动代码拉起。

**常见误解**：以为 `main` 是运行时入口。`js_vm/main.cpp` 只是调试/测试用的 standalone VM；应用路径根本不会执行它，而是 `JsRuntime::RunScript` → `ArkNativeEngine::RunScriptPath` → `JSNApi::Execute`（见 3.9）。

### 3.4 阶段四：字节码执行模型（到解释器分派为止）

**做什么**：`.abc` 被 VM 读成 `Program` 实体，主函数以 `ECMAFunction` 形式调用 `EcmaInterpreter::Execute`；`Execute` 选择解释器形态（C 解释器 / 汇编解释器 / AOT 入口，按编译开关与运行参数），最终 `RunInternal` 用 `dispatch` 表逐条分派 opcode。

**关键锚点**：
- [ecma_vm.cpp:2832](../../../openharmony/arkcompiler/ets_runtime/ecmascript/ecma_vm.cpp#L2832)：`CommonInvokeEcmaEntrypoint` 里 `result = EcmaInterpreter::Execute(info)`（AOT 命中时走 `InvokeEcmaAotEntrypoint`）。
- [interpreter-inl.cpp:673](../../../openharmony/arkcompiler/ets_runtime/ecmascript/interpreter/interpreter-inl.cpp#L673) `EcmaInterpreter::Execute`：若 `thread->IsAsmInterpreter()` 走 [interpreter_assembly.cpp:46](../../../openharmony/arkcompiler/ets_runtime/ecmascript/interpreter/interpreter_assembly.cpp#L46) `InterpreterAssembly::Execute`；否则 C 解释器路径：native 方法走 `ExecuteNative`（[interpreter-inl.cpp:634](../../../openharmony/arkcompiler/ets_runtime/ecmascript/interpreter/interpreter-inl.cpp#L634)），普通 JS 方法压帧后进 `RunInternal`。
- [interpreter-inl.cpp:1063](../../../openharmony/arkcompiler/ets_runtime/ecmascript/interpreter/interpreter-inl.cpp#L1063) `RunInternal`：`opcode = READ_INST_OP(); goto *dispatchTable[opcode]`，即**直接线程化解释器**的 opcode 分派。

**为什么这么设计**：三重实现（C 解释器、汇编解释器、AOT/JIT 编译入口）共用同一份 `bytecode` 与调用约定：C 解释器可移植、适合调试与低端设备；汇编解释器跳过 C 函数调用开销；AOT 把热点方法编译成本地码。`EcmaInterpreter::Execute` 这一层只做「选路 + 压参压帧」，字节码语义全部在 `RunInternal` 的 `HANDLE_OPCODE` 分支里，所以指令集替换不影响上层执行入口。

**常见误解**：以为 VM 是「解释执行整文件」。实际是：`Program`/`SourceTextModule` 负责模块实例化与求值调度，`*EntryPoint` 函数作为普通 `JSFunction` 调用，解释器只按帧执行方法体；模块化入口（`ExecuteFromFile` 的 `SourceTextModule` 分支）甚至不走 `InvokeEcmaEntrypoint`，而是 `Instantiate` + `Evaluate`。

### 3.5 阶段五：NAPI 注册面——napi_module_register 与 napi_module

**做什么**：NAPI 扩展（`lib*.z.so`）被 dlopen 时，动态库里的 `__attribute__((constructor))` 函数调用 [napi_module_register](../../../openharmony/foundation/arkui/napi/native_engine/native_node_api.cpp#L35)，把一个静态的 `napi_module` 描述结构（模块名、注册回调、版本、flag）登记到全局 [NativeModuleManager::GetInstance](../../../openharmony/foundation/arkui/napi/module_manager/native_module_manager.cpp#L161) 的模块链表里。此时**还没加载任何 JS 代码**，只是把「模块名 → 初始化回调」的映射准备好。

**关键锚点**：
- [native_node_api.cpp:35](../../../openharmony/foundation/arkui/napi/native_engine/native_node_api.cpp#L35) `napi_module_register(napi_module* mod)`：取 `NativeModuleManager::GetInstance()`，把 `napi_module` 的 `nm_version/nm_filename/nm_modname/nm_flags/nm_register_func` 拷进内部的 `NativeModule` 结构，再 `moduleManager->Register(&module)`（[native_node_api.cpp:51](../../../openharmony/foundation/arkui/napi/native_engine/native_node_api.cpp#L51)）。
- [native_module_manager.h:58](../../../openharmony/foundation/arkui/napi/module_manager/native_module_manager.h#L58) `struct NativeModule`：`name`（nm_modname）、`moduleName`（加载时请求名）、`registerCallback`（RegisterCallback 回调）、`version/flags/shared`、`jsCode/jsABCCode`、`moduleLoaded` 等。
- [native_node_api.cpp:54](../../../openharmony/foundation/arkui/napi/native_engine/native_node_api.cpp#L54) `napi_shared_module_register`：共享（sendable）模块专用，置 `shared=1`，导出根进程内共享；[native_node_api.cpp:74](../../../openharmony/foundation/arkui/napi/native_engine/native_node_api.cpp#L74) `napi_module_with_js_register`：额外登记 `getJSCode`/`getABCCode` 回调（把 JS/abc 内嵌进 `.so`）。
- [native_module_manager.cpp:340](../../../openharmony/foundation/arkui/napi/module_manager/native_module_manager.cpp#L340) `NativeModuleManager::Register`：按 `g_isLoadingModule`/`loadingModuleName_` 判断是插到链表头还是尾；首次注册成为 head，dlopen 期间（`g_isLoadingModule = true`，[native_module_manager.cpp:977](../../../openharmony/foundation/arkui/napi/module_manager/native_module_manager.cpp#L977)）注册的模块进 tail，供本次加载取用。
- [native_module_manager.cpp:161](../../../openharmony/foundation/arkui/napi/module_manager/native_module_manager.cpp#L161) `GetInstance`：原子指针 + 双检锁的进程级单例。
- 模块描述样例：[napi_calc.cpp:59](../../../openharmony/foundation/arkui/napi/sample/native_module_calc/napi_calc.cpp#L59) `Init`；[napi_calc.cpp:85](../../../openharmony/foundation/arkui/napi/sample/native_module_calc/napi_calc.cpp#L85) `calcModule`；[napi_calc.cpp:97](../../../openharmony/foundation/arkui/napi/sample/native_module_calc/napi_calc.cpp#L97) `__attribute__((constructor))` 里 `napi_module_register`。

**为什么这么设计**：`napi_module` 是「静态描述」而非「运行时对象」：它让模块把元信息写死在 `.so` 的只读数据里、由 constructor 自动往运行期注册，所以加载方（`LoadNativeModule`）只需 `dlopen` + 在链表里按 `moduleName` 找到对应项，**不需要调用固定的导出符号**（不要求 `napi_register_module_v1` 这种约定）。`Register` 用 head/tail 链表而不是哈希表，是因为 NAPI 模块数量有限、且要支持「正在 dlopen 时 constructor 内注册」这个时序（通过 `g_isLoadingModule` 标志区分）。同时 `napi_module_with_js_register` 支持把 JS/abc 内嵌到 `.so`（`NAPI_xxx_GetABCCode` 符号），便于 Har/系统模块单 so 交付。

**常见误解**：以为 `napi_module_register` 会立即创建 env/call Init。实际它只登记；真正的 `nm_register_func`（如 `Init`）是在加载那次调用 `LoadNativeModule` 返回后，由 `ArkNativeEngine::LoadNativeModule` 调 `module->registerCallback(...)`（[ark_native_engine.cpp:985](../../../openharmony/foundation/arkui/napi/native_engine/impl/ark/ark_native_engine.cpp#L985)）执行的。另一个误解是 `napi_module` 只存在于 mock 头——它定义在 Node 的 `third_party/node/src/node_api.h`（:34 `typedef struct napi_module`，未 checkout 时曾只能看 mock 版本），与 `napi_module_with_js`（[native_node_api.h:35](../../../openharmony/foundation/arkui/napi/interfaces/inner_api/napi/native_node_api.h#L35)）字段一致。

### 3.6 阶段六：加载面——按 moduleName 找到 .so、dlopen、再回调 register

**做什么**：JS 运行时 `requireNapi("x")` 触发 [ArkNativeEngine::RequireNapi](../../../openharmony/foundation/arkui/napi/native_engine/impl/ark/ark_native_engine.cpp#L1024) → [CheckAndGetModule](../../../openharmony/foundation/arkui/napi/native_engine/impl/ark/ark_native_engine.cpp#L798) → [NativeModuleManager::LoadNativeModuleWithErrorInfo](../../../openharmony/foundation/arkui/napi/module_manager/native_module_manager.cpp#L847)（[LoadNativeModule](../../../openharmony/foundation/arkui/napi/module_manager/native_module_manager.cpp#L1423) 是它的 6 参数包装）。流程是：查已登记模块缓存 → 未命中则拼搜索路径 → [LoadModuleLibrary](../../../openharmony/foundation/arkui/napi/module_manager/native_module_manager.cpp#L1260) 里 `dlopen`（触发 constructor 注册）→ 找到刚注册的 `NativeModule` → 回 `ArkNativeEngine::LoadNativeModule` 调 `registerCallback`。

**关键锚点**：
- [native_module_manager.cpp:1423](../../../openharmony/foundation/arkui/napi/module_manager/native_module_manager.cpp#L1423) `LoadNativeModule`：直接转发 `LoadNativeModuleWithErrorInfo`。
- [native_module_manager.cpp:847](../../../openharmony/foundation/arkui/napi/module_manager/native_module_manager.cpp#L847) `LoadNativeModuleWithErrorInfo`：null/`..` 校验 → `CheckModuleLoadable` 黑名单（`moduleLoadChecker_`）→ 拼 key → `FindNativeModuleByCache` 查缓存 → 未命中走 `FindNativeModuleByDisk`。
- [native_module_manager.cpp:1024](../../../openharmony/foundation/arkui/napi/module_manager/native_module_manager.cpp#L1024) `GetNativeModulePath`：按平台决定后缀 `soPostfix=".so"`（[native_module_manager.cpp:1046](../../../openharmony/foundation/arkui/napi/module_manager/native_module_manager.cpp#L1046)）、`zfix=".z"`、`sysPrefix="/system/lib64/module"`、`sysAbcPrefix="/system/etc/abc"`；拼 `%s/lib%s%s%s`（[native_module_manager.cpp:1148](../../../openharmony/foundation/arkui/napi/module_manager/native_module_manager.cpp#L1148)）与备选 `lib%s_napi%s%s`（[native_module_manager.cpp:1153](../../../openharmony/foundation/arkui/napi/module_manager/native_module_manager.cpp#L1153)），第三路径是 abc。
- [native_module_manager.cpp:1430](../../../openharmony/foundation/arkui/napi/module_manager/native_module_manager.cpp#L1430) `FindNativeModuleByDisk`：先 `LoadModuleLibrary` 主路径，失败再试次路径；成功后 `Napi_onLoadCallback`（[native_module_manager.cpp:1516](../../../openharmony/foundation/arkui/napi/module_manager/native_module_manager.cpp#L1516)）调 `.so` 里可选的 `napi_onLoad`，再处理 `NAPI_<key>_GetABCCode`（[native_module_manager.cpp:1548](../../../openharmony/foundation/arkui/napi/module_manager/native_module_manager.cpp#L1548)）。
- [native_module_manager.cpp:1260](../../../openharmony/foundation/arkui/napi/module_manager/native_module_manager.cpp#L1260) `LoadModuleLibrary`：空路径返回；Linux/Bionic 用 `dlopen(path, RTLD_LAZY)`（[native_module_manager.cpp:1292](../../../openharmony/foundation/arkui/napi/module_manager/native_module_manager.cpp#L1292)）；OpenHarmony/ARK 分支对 app 模块走 `dlopen_ns(&ns, path, RTLD_LAZY)`（[native_module_manager.cpp:1305](../../../openharmony/foundation/arkui/napi/module_manager/native_module_manager.cpp#L1305)），其余 `sprintf_s` 拼路径后 `dlopen`；结果用 `EmplaceModuleLib` 缓存句柄。
- [ark_native_engine.cpp:1024](../../../openharmony/foundation/arkui/napi/native_engine/impl/ark/ark_native_engine.cpp#L1024) `RequireNapi`：取 `moduleManager`，解析 args（moduleName、isAppModule、path、relativePath），`CheckAndGetModule` 后进入 `LoadNativeModule`；零参返回 undefined，失败返回 `CreateNativeModuleFailureInfo` 对象。
- [ark_native_engine.cpp:798](../../../openharmony/foundation/arkui/napi/native_engine/impl/ark/ark_native_engine.cpp#L798) `CheckAndGetModule`：limited worker 先查白名单；按参数个数（3/4/其他）决定传 path/relativePath 调 `LoadNativeModuleWithErrorInfo`；CJ 模块特判。
- [ark_native_engine.cpp:930](../../../openharmony/foundation/arkui/napi/native_engine/impl/ark/ark_native_engine.cpp#L930) `ArkNativeEngine::LoadNativeModule`：先查 `loadedModules_`（按 `NativeModule*` 缓存导出对象）→ 共享模块走 `LoadSharedNativeModule`；有内嵌 js/abc 走 `LoadArkModule`（[ark_native_engine.cpp:970](../../../openharmony/foundation/arkui/napi/native_engine/impl/ark/ark_native_engine.cpp#L970)）；否则 `registerCallback` 分支（[ark_native_engine.cpp:979](../../../openharmony/foundation/arkui/napi/native_engine/impl/ark/ark_native_engine.cpp#L979)）：新建 `ObjectRef`，`SetModuleName`，调 `module->registerCallback(env, exports)`（[ark_native_engine.cpp:985](../../../openharmony/foundation/arkui/napi/native_engine/impl/ark/ark_native_engine.cpp#L985)），再过 `CheckArkApiAllowList`。
- [ark_native_engine.cpp:530](../../../openharmony/foundation/arkui/napi/native_engine/impl/ark/ark_native_engine.cpp#L530)：引擎构造时把 `RequireNapi` 挂到 global 的 `requireNapi`（名字见 [ark_native_engine.cpp:116](../../../openharmony/foundation/arkui/napi/native_engine/impl/ark/ark_native_engine.cpp#L116)）。

**为什么这么设计**：① **模块名即库名、库名即模块名**的约定（`x` → `libx.z.so`）让 JS 侧 `import 'libx.so'` 无需配置就能解析；② 用 `dlopen` 让模块在需要时加载、进程内共享（同一 `NativeModule` 的 `registerCallback` 结果缓存在 `loadedModules_`），避免重复初始化；③ 安全检查分三层：`CheckModuleLoadable`（应用模块黑名单）、`isLimitedWorker_` + `CheckModuleRestricted`（受限线程白名单）、`CheckArkApiAllowList`（API 白名单）；④ 查找顺序「先缓存（已注册/Disk cache）→ 主 so → 备选 so → abc」保证系统模块、应用模块、纯 abc 模块都能走同一入口。

**常见误解**：以为模块要显式导出某个 `napi_register_module_v1` 符号。OpenHarmony 的注册是 **constructor 自动注册**，加载器不查注册符号；它唯一会额外 `dlsym` 的是可选的 `napi_onLoad` 与 `NAPI_<module>_GetABCCode`。另外 `LoadNativeModule` 的 `path` 参数不是忽略的——app 模块会把 `path + '/' + moduleName` 作为 `moduleKey`（[native_module_manager.cpp:1448](../../../openharmony/foundation/arkui/napi/module_manager/native_module_manager.cpp#L1448)），决定缓存键与搜索路径前缀。

### 3.7 阶段七：napi_value ↔ C++ 值、napi_env 生命周期、ReferenceManager 与 scope

**做什么**：NAPI 只承诺不透明句柄：`napi_env` 就是 `NativeEngine*`，`napi_value` 是 VM 的 `Local<JSValueRef>` 句柄，`napi_ref` 是 `ArkNativeReference*`。运行期由 `ArkNativeEngine`（继承 `NativeEngine`）持有 VM；每个 env 自带 `NativeReferenceManager`（追踪 `runtime` 归属的引用，env 销毁时统一释放）与 `NativeCallbackScopeManager`（callback 作用域计数/async context）。句柄作用域（`napi_open_handle_scope`）则用 `HandleScopeWrapper` 包一层 `LocalScope`。

**关键锚点**：
- [native_engine.h:179](../../../openharmony/foundation/arkui/napi/native_engine/native_engine.h#L179) `class NativeEngine`；[ark_native_engine.h:172](../../../openharmony/foundation/arkui/napi/native_engine/impl/ark/ark_native_engine.h#L172) `class ArkNativeEngine : public NativeEngine`。
- [native_api.cpp:117](../../../openharmony/foundation/arkui/napi/native_engine/native_api.cpp#L117) `auto engine = reinterpret_cast<NativeEngine*>(env);`：**napi_env 强转回引擎指针**，这是 napi_env 身份的全部秘密。
- [native_utils.h:28](../../../openharmony/foundation/arkui/napi/native_engine/native_utils.h#L28) `JsValueFromLocalValue`（`reinterpret_cast<napi_value>(*local)`）与 [native_utils.h:33](../../../openharmony/foundation/arkui/napi/native_engine/native_utils.h#L33) `LocalValueFromJsValue`（把 napi_value 还原成 `Local<JSValueRef>`）：JS 值与 napi_value 之间只做句柄包装，不做拷贝/深转换。
- [native_api.cpp:2544](../../../openharmony/foundation/arkui/napi/native_engine/native_api.cpp#L2544) `napi_create_reference`：`new ArkNativeReference(engine, value, initial_refcount)`，登记到 `NativeReferenceManager`（见 [ark_native_reference.cpp:88](../../../openharmony/foundation/arkui/napi/native_engine/impl/ark/ark_native_reference.cpp#L88)）。
- [native_api.cpp:1505](../../../openharmony/foundation/arkui/napi/native_engine/native_api.cpp#L1505) `napi_call_function`：JS→C++→JS 调用桥的入口。
- [native_api.cpp:2663](../../../openharmony/foundation/arkui/napi/native_engine/native_api.cpp#L2663) `napi_open_handle_scope`：`new HandleScopeWrapper(engine)`（[native_api.cpp:65](../../../openharmony/foundation/arkui/napi/native_engine/native_api.cpp#L65)），并 `engine->openHandleScopes_++`（计数见 [native_engine.h:722](../../../openharmony/foundation/arkui/napi/native_engine/native_engine.h#L722)）。
- [native_engine.cpp:189](../../../openharmony/foundation/arkui/napi/native_engine/native_engine.cpp#L189) `InitWithoutUV`：创建 `NativeReferenceManager`（[native_engine.cpp:192](../../../openharmony/foundation/arkui/napi/native_engine/native_engine.cpp#L192)）与 `NativeCallbackScopeManager`（[native_engine.cpp:193](../../../openharmony/foundation/arkui/napi/native_engine/native_engine.cpp#L193)）；[native_engine.cpp:211](../../../openharmony/foundation/arkui/napi/native_engine/native_engine.cpp#L211) `GetReferenceManager`；[native_engine.cpp:136](../../../openharmony/foundation/arkui/napi/native_engine/native_engine.cpp#L136) `Init` 还会建 libuv loop。
- [native_engine.cpp:121](../../../openharmony/foundation/arkui/napi/native_engine/native_engine.cpp#L121) `~NativeEngine`：走 `Deinit`、清理回调与 uv loop。
- [native_reference_manager.h:22](../../../openharmony/foundation/arkui/napi/reference_manager/native_reference_manager.h#L22) `NativeReferenceManager`：头插/摘链（[native_reference_manager.cpp:28](../../../openharmony/foundation/arkui/napi/reference_manager/native_reference_manager.cpp#L28) `CreateHandler`、`ReleaseHandler`），析构时遍历释放剩余引用。
- [native_callback_scope_manager.h:78](../../../openharmony/foundation/arkui/napi/callback_scope_manager/native_callback_scope_manager.h#L78) `NativeCallbackScopeManager`：维护 `openCallbackScopes_`/`asyncCallbackScopeDepth_`。
- [native_scope_manager.h:19](../../../openharmony/foundation/arkui/napi/scope_manager/native_scope_manager.h#L19)：`// To be delete`——**旧的 ScopeManager 已是空壳**，现在的作用域职责拆到 callback scope 与 `ArkNativeEngine`/`JSNApi::LocalScope`。
- **env 生命周期**：[ark_native_engine.cpp:499](../../../openharmony/foundation/arkui/napi/native_engine/impl/ark/ark_native_engine.cpp#L499) `ArkNativeEngine` 构造时 `JSNApi::SetEnv(vm, this)`、挂 `requireNapi`、`Init()`；销毁时 `JSNApi::SetEnv` 解除并释放引用。创建 env 的工厂入口是 [native_create_env.cpp](../../../openharmony/foundation/arkui/napi/native_engine/native_create_env.cpp#L22) 的 `RegCreateNapiEnvCallback`（只存回调，谁注册见 open_questions）。

**为什么这么设计**：① `napi_env` 不做包装对象而是直接等于引擎指针，所有 API 是「强转 + 方法调用」，零额外分配、内联友好，缺点是对非法 env 没有类型防护（靠 `CHECK_ENV` 判空）；② `napi_value` 是栈上句柄的指针，脱离 handle scope 即失效，这解释了为什么 NAPI 要求必须成对 `open/close_handle_scope`，也解释了 `napi_ref` 为什么需要独立的全局引用表（`ArkNativeReference` 持有 `Global<JSValueRef>`，含弱引用回调）——这是 GC 能回收/不误回收 JS 对象的保证；③ `NativeReferenceManager` 保证「runtime 归属的 ref 在 env 销毁时被逐个 delete」，避免 C++ 侧持有悬空 JS 句柄。

**常见误解**：① 以为 `napi_create_reference` 会复制值——它只建立一个引用，值仍在 JS 堆里；② 以为 napi_value 可以跨 scope/跨线程传递——不能，跨线程只能通过 `napi_threadsafe_function` 或 `napi_sendable` 系列（本树 `napi_shared_module_register`/`napi_create_sendable_*` 就是这类扩展）；③ 以为 `napi_env` 每个模块一个——同一 VM 上通常是主 env + worker/context env（`ArkNativeEngine::New` 支持父子 env），模块加载共用全局 `NativeModuleManager`，但 `loadedModules_` 缓存是 per-env 的。

### 3.8 阶段八：jsvm——另一套引擎 API 壳（不是 NAPI 的上层）

**做什么**：`arkcompiler/jsvm` 提供的是 **`OH_JSVM_*` C API**，即**面向 V8 的 C99 API 外壳**：`jsvm.h` 里的接口全部是 `JSVM_Status OH_JSVM_xxx(JSVM_Env, JSVM_Value…)` 形式；实现 `src/js_native_api_v8.cpp` 里直接 `#include "v8.h"` 并调用 `v8::Isolate`/`v8::V8::InitializePlatform`，且 `BUILD.gn` 依赖预制的 `libv8_shared.so`（`copy_v8` 从 `third_party` 拷来）。所以它是**与 NAPI 平行的第二套嵌入式 JS 引擎接口**：NAPI（`foundation/arkui/napi`）跑在**方舟 ArkTS 引擎**（ArkNativeEngine + 方舟 VM），JSVM-API 跑在**V8** 上，两者互不调用。

**关键锚点**：
- [jsvm.h:323](../../../openharmony/arkcompiler/jsvm/interface/kits/jsvm.h#L323) `OH_JSVM_Init`；[jsvm.h:333](../../../openharmony/arkcompiler/jsvm/interface/kits/jsvm.h#L333) `OH_JSVM_CreateVM`；[jsvm.h:353](../../../openharmony/arkcompiler/jsvm/interface/kits/jsvm.h#L353) `OH_JSVM_DestroyVM`。
- [js_native_api_v8.cpp:1172](../../../openharmony/arkcompiler/jsvm/src/js_native_api_v8.cpp#L1172) `OH_JSVM_Init`：`v8::V8::InitializePlatform`（[js_native_api_v8.cpp:1182](../../../openharmony/arkcompiler/jsvm/src/js_native_api_v8.cpp#L1182)）、`V8::Initialize()`（同函数内）；[js_native_api_v8.cpp:1225](../../../openharmony/arkcompiler/jsvm/src/js_native_api_v8.cpp#L1225) `OH_JSVM_CreateVM` 里 `v8::Isolate::New(createParams)`。
- [jsvm_compat.h:27](../../../openharmony/arkcompiler/jsvm/src/jsvm_compat.h#L27) `#include "v8.h"`；[jsvm_compat.h:31](../../../openharmony/arkcompiler/jsvm/src/jsvm_compat.h#L31) `IsolateAccessScope` 直接操作 `v8::Isolate::TryGetCurrent()`。
- [BUILD.gn:28](../../../openharmony/arkcompiler/jsvm/BUILD.gn#L28) `action("copy_v8")`；[BUILD.gn:97](../../../openharmony/arkcompiler/jsvm/BUILD.gn#L97) `ohos_prebuilt_shared_library("libv8")`；[BUILD.gn:178](../../../openharmony/arkcompiler/jsvm/BUILD.gn#L178) `ohos_prebuilt_shared_library("libjsvm")`。
- [README.md:4](../../../openharmony/arkcompiler/jsvm/README.md#L4)：自述「基于标准 JS 引擎提供一套稳定的 API」。
- 装配证据：`foundation/arkui/napi/bundle.json` 的 inner_kits 把 `//third_party/node/src` 的 `jsvm.h` 列为 `napi_packages` 的头文件（[bundle.json:126](../../../openharmony/foundation/arkui/napi/bundle.json#L126)），说明 **NAPI 与 JSVM 在同一头文件生态里但走不同的实现**；`/arkcompiler/jsvm` 的 `libjsvm` 与 `/foundation/arkui/napi` 的 `libace_napi` 是两个独立共享库。

**为什么这么设计**：ArkTS 应用的主引擎是方舟（AOT/JIT/GC 面向 ArkTS 设计，且要跑 NAPI 模块生态）；但有些场景（ArkWeb/Node 生态兼容、第三方 JS 库、跨端 arkui-x 兼容）需要 **V8 语义**。JSVM-API 因此保留「V8 isolate/context 的手感」但换成 `JSVM_*` 命名和 C99 接口（不用 C++ 模板、不用 Node 的 `napi_*` 符号），避免与 NAPI 符号冲突、也便于在 V8 与方舟之间切换绑定层（源码目录 `src/js_native_api_v8.cpp` 的命名与 v8impl 命名空间直接说明了这一点）。

**常见误解**：① 以为 `native_node_api.h` 的 `napi_*` 和 `jsvm.h` 的 `OH_JSVM_*` 是一套 API 的两个名字——不是，实现引擎和 ABI 都不同；② 以为 NAPI 模块能直接跑在 V8 上——NAPI 模块依赖 `napi_module_register`/`NativeModuleManager`（方舟侧），V8 侧没有这套注册器；③ 以为 JSVM 是方舟的「另一套前端」——它的 VM 是 V8 isolate，不是 `EcmaVM`。

### 3.9 阶段九：Ability 框架 ↔ ArkTS 的 NAPI 衔接（H-ABILITY-TO-RUNTIME）

**做什么**：应用进程里，`JsUIAbility` 通过 `JsRuntime` 执行 `ets/modules.abc`（能力模块代码）拿到 UIAbility 派生类的 JS 对象；之后所有生命周期回调都是 **C++ → NAPI → JS** 的调用。**JS → C++** 方向的入口有两类：① ArkTS 代码里 `import xxx from 'libxxx.so'` 经构建期改写为 `globalThis.requireNapi("xxx")`，由 `ArkNativeEngine::RequireNapi` 处理；② Ability 框架自身用 `LoadSystemModuleByEngine("application.AbilityContext", …)` 通过 `requireNapi` 拿到系统 NAPI 模块（如 `libabilitycontext_napi.so`），再用 `napi_new_instance` 构造，用 `napi_set_named_property`/`napi_call_function` 绑定和回调 JS。

**关键锚点**：
- [ability.cpp:163](../../../openharmony/foundation/ability/ability_runtime/frameworks/native/ability/native/ability.cpp#L163) `Ability::OnStart`：框架生命周期起点（FLOW-05 的出口）。
- [js_ui_ability.cpp:347](../../../openharmony/foundation/ability/ability_runtime/frameworks/native/ability/native/ability_runtime/js_ui_ability.cpp#L347) `JsUIAbility::Init`：按 `abilityInfo` 拼 `srcPath`（api8 兼容路径 `assets/js/…/Name.abc` 或 module.json 形态下 `Name.abc`），再 `SetAbilityContext`（[js_ui_ability.cpp:449](../../../openharmony/foundation/ability/ability_runtime/frameworks/native/ability/native/ability_runtime/js_ui_ability.cpp#L449)）。
- [js_ui_ability.cpp:394](../../../openharmony/foundation/ability/ability_runtime/frameworks/native/ability/native/ability_runtime/js_ui_ability.cpp#L394) `UpdateAbilityObj`：`jsRuntime_.LoadModule(moduleName, srcPath, hapPath, esmodule, false, srcEntrance)` 拿到 `jsAbilityObj_`。
- [js_runtime.cpp:1141](../../../openharmony/foundation/ability/ability_runtime/frameworks/native/runtime/js_runtime.cpp#L1141) `JsRuntime::LoadModule`：ESModule 走 `LoadJsModule`（[js_runtime.cpp:1114](../../../openharmony/foundation/ability/ability_runtime/frameworks/native/runtime/js_runtime.cpp#L1114)），否则 `LoadJsBundle`。
- [js_runtime.cpp:1325](../../../openharmony/foundation/ability/ability_runtime/frameworks/native/runtime/js_runtime.cpp#L1325) `JsRuntime::RunScript`：HAP 内/本地路径定位到 `.abc`（bundle 时 `MERGE_ABC_PATH = "ets/modules.abc"`，[js_module_reader.h:33](../../../openharmony/foundation/ability/ability_runtime/frameworks/native/runtime/js_module_reader.h#L33)），`LoadScript` → 最终到 `JSNApi::Execute`。
- [js_runtime.cpp:1181](../../../openharmony/foundation/ability/ability_runtime/frameworks/native/runtime/js_runtime.cpp#L1181) `esmodule ? LoadJsModule(...) : LoadJsBundle(...)`；[js_runtime.cpp:1651](../../../openharmony/foundation/ability/ability_runtime/frameworks/native/runtime/js_runtime.cpp#L1651) `GetNapiEnv`：`reinterpret_cast<napi_env>(GetNativeEnginePointer())`，即 **JsRuntime 与 NAPI 共用同一 env**。
- [js_environment.cpp:60](../../../openharmony/foundation/ability/ability_runtime/js_environment/frameworks/js_environment/src/js_environment.cpp#L60) `JsEnvironment::Initialize`：`JSNApi::CreateJSVM(pandaOption)`（[js_environment.cpp:63](../../../openharmony/foundation/ability/ability_runtime/js_environment/frameworks/js_environment/src/js_environment.cpp#L63)）+ `new ArkNativeEngine(vm_, jsEngine)`（[js_environment.cpp:69](../../../openharmony/foundation/ability/ability_runtime/js_environment/frameworks/js_environment/src/js_environment.cpp#L69)）；[js_environment.cpp:45](../../../openharmony/foundation/ability/ability_runtime/js_environment/frameworks/js_environment/src/js_environment.cpp#L45) `~JsEnvironment` 先删 engine 再 `DestroyJSVM`；[js_environment.cpp:158](../../../openharmony/foundation/ability/ability_runtime/js_environment/frameworks/js_environment/src/js_environment.cpp#L158) `LoadScript` 里 `napi_open_handle_scope` + `engine_->RunScriptPath`（[js_environment.cpp:173](../../../openharmony/foundation/ability/ability_runtime/js_environment/frameworks/js_environment/src/js_environment.cpp#L173)）。
- [ark_native_engine.cpp:3430](../../../openharmony/foundation/arkui/napi/native_engine/impl/ark/ark_native_engine.cpp#L3430) `RunScriptPath` → `JSNApi::Execute(vm_, path, PANDA_MAIN_FUNCTION)`（[ark_native_engine.cpp:3439](../../../openharmony/foundation/arkui/napi/native_engine/impl/ark/ark_native_engine.cpp#L3439)）。
- [js_runtime.cpp:600](../../../openharmony/foundation/ability/ability_runtime/frameworks/native/runtime/js_runtime.cpp#L600) `LoadSystemModuleByEngine`：取 global 上 `requireNapi` 引用，`napi_call_function`（[js_runtime.cpp:628](../../../openharmony/foundation/ability/ability_runtime/frameworks/native/runtime/js_runtime.cpp#L628)）拿到模块类，再 `napi_new_instance`；[js_ui_ability.cpp:431](../../../openharmony/foundation/ability/ability_runtime/frameworks/native/ability/native/ability_runtime/js_ui_ability.cpp#L431) 用它加载 `"application.AbilityContext"` 模块。
- [ability_context_module.cpp:23](../../../openharmony/foundation/ability/ability_runtime/frameworks/js/napi/ability_context/ability_context_module.cpp#L23) `static napi_module _module` 与 [ability_context_module.cpp:31](../../../openharmony/foundation/ability/ability_runtime/frameworks/js/napi/ability_context/ability_context_module.cpp#L31) `napi_module_register(&_module)`：**这是 Ability 框架自己的 NAPI 模块**，模块名 `application.AbilityContext`，导出 AbilityContext 的 JS 包装类。
- [js_ui_ability.cpp:490](../../../openharmony/foundation/ability/ability_runtime/frameworks/native/ability/native/ability_runtime/js_ui_ability.cpp#L490) `napi_set_named_property(env, obj, "context", contextObj)`：把 C++ 侧构造的 context 包装设置到 JS Ability 对象上；[js_ui_ability.cpp:526](../../../openharmony/foundation/ability/ability_runtime/frameworks/native/ability/native/ability_runtime/js_ui_ability.cpp#L526) `JsUIAbility::OnStart` 里 `napi_set_named_property` 注入 `launchWant` 等，再 `CallObjectMethod("onCreate", …)`。
- [js_ui_ability.cpp:2214](../../../openharmony/foundation/ability/ability_runtime/frameworks/native/ability/native/ability_runtime/js_ui_ability.cpp#L2214) `CallObjectMethod`：`napi_get_named_property` 取 JS 方法，[js_ui_ability.cpp:2254](../../../openharmony/foundation/ability/ability_runtime/frameworks/native/ability/native/ability_runtime/js_ui_ability.cpp#L2254) `napi_call_function` 调用，再检查 `TryCatch` 并 `HandleUncaughtException`。
- 与 `ace_engine` 的关系：声明式 UI 引擎里 `jsi_declarative_engine.cpp:1803` 同样 `new ArkNativeEngine(vm, this)`，共享同一 NAPI 层。

**为什么这么设计**：Ability 框架（`ability_runtime`）与 UI 引擎（`ace_engine`）都是 C++，而应用代码是 ArkTS；NAPI 是唯一稳定的双向桥。当前设计把「JS 对象 → C++」的每条通路都尽量做成「`requireNapi` 系统模块 + `napi_wrap`/`napi_coerce_to_native_binding_object` 绑定 native 指针 + `napi_new_instance` 构造」：这样 Ability 生命周期回调里 C++ 可以拿到 JS 实例并 `napi_call_function`，JS 侧可以拿到 C++ 注入的 `context` 对象（其 `napi_wrap` 的 data 是 `weak_ptr<AbilityContext>`），从而把跨语言调用收敛到一组统一的 NAPI 原子操作上。

**常见误解**：以为 ArkTS 应用靠 `import` 时**静态链接**到框架。实际是运行期通过 `globalThis.requireNapi` 动态加载系统 NAPI `.so`（`libabilitycontext_napi.so` 等），这些模块的 constructor 早于 `RequireNapi` 调用就已经注册到 `NativeModuleManager`，所以 `LoadSystemModuleByEngine` 里 `requireNapi` 基本是查表 + 回调 `Init`。

---

## 4. 锚点表

| # | 符号 | 位置 | 语言 | 说明 |
| --- | --- | --- | --- | --- |
| 1 | `main` | [main.cpp:430](../../../openharmony/arkcompiler/ets_frontend/es2panda/aot/main.cpp#L430) | cpp | es2abc 可执行入口 |
| 2 | `Run` | [main.cpp:356](../../../openharmony/arkcompiler/ets_frontend/es2panda/aot/main.cpp#L356) | cpp | es2abc 主流程：Parse → CompileFiles → GenerateAbcFiles |
| 3 | `Options::Parse` | [options.cpp:537](../../../openharmony/arkcompiler/ets_frontend/es2panda/aot/options.cpp#L537) | cpp | 解析 `--output`/`--extension`/`--merge-abc` 等选项 |
| 4 | `CompileFiles` | [es2panda.cpp:238](../../../openharmony/arkcompiler/ets_frontend/es2panda/es2panda.cpp#L238) | cpp | 建 CompileFileQueue 并行编译源文件 |
| 5 | `EmitFileQueue` | [main.cpp:129](../../../openharmony/arkcompiler/ets_frontend/es2panda/aot/main.cpp#L129) | cpp | 选择单文件或合并写 abc |
| 6 | `AsmEmitter::Emit` | [emitFiles.cpp:85](../../../openharmony/arkcompiler/ets_frontend/es2panda/aot/emitFiles.cpp#L85) | cpp | 把 pandasm Program 落盘为 .abc |
| 7 | `Emitter::Finalize` | [emitter.cpp:1336](../../../openharmony/arkcompiler/ets_frontend/es2panda/compiler/core/emitter/emitter.cpp#L1336) | cpp | 前端产出 pandasm::Program |
| 8 | `es2panda` | [BUILD.gn:457](../../../openharmony/arkcompiler/ets_frontend/es2panda/BUILD.gn#L457) | gn | 前端可执行目标 |
| 9 | `es2abc` | [BUILD.gn:561](../../../openharmony/arkcompiler/ets_frontend/es2panda/BUILD.gn#L561) | gn | GN 目标的输出名 |
| 10 | `main` | [main.cpp:226](../../../openharmony/arkcompiler/ets_frontend/ets2panda/aot/main.cpp#L226) | cpp | ArkTS 1.2 静态前端 es2panda 入口 |
| 11 | `spawn` | [ts2abc.js:52](../../../openharmony/arkcompiler/ets_frontend/es2panda/scripts/ts2abc.js#L52) | ts | ts2abc 名字只是 es2abc 的 Node 包装 |
| 12 | `initCmdEnv` | [common_mode.ts:83](../../../openharmony/developtools/ace_ets2bundle/compiler/src/fast_build/ark_compiler/common/common_mode.ts#L83) | ts | 构建期按 pandaMode 选 ts2abc 或 es2abc |
| 13 | `generateEs2AbcCmd` | [module_mode.ts:606](../../../openharmony/developtools/ace_ets2bundle/compiler/src/fast_build/ark_compiler/module/module_mode.ts#L606) | ts | 拼 `--merge-abc --output modules.abc` 调用 es2abc |
| 14 | `generateMergedAbcOfEs2Abc` | [module_mode.ts:760](../../../openharmony/developtools/ace_ets2bundle/compiler/src/fast_build/ark_compiler/module/module_mode.ts#L760) | ts | childProcess.exec 执行 es2abc |
| 15 | `processLibso` | [rollup-plugin-system-api.ts:287](../../../openharmony/developtools/ace_ets2bundle/compiler/src/fast_build/system_api/rollup-plugin-system-api.ts#L287) | ts | 把 `import x from 'libx.so'` 改成 `requireNapi("x")` |
| 16 | `MAGIC` | [file.cpp:30](../../../openharmony/arkcompiler/runtime_core/libpandafile/file.cpp#L30) | cpp | Panda 文件魔数 `PANDA\0\0\0` |
| 17 | `File::Header` | [file.h:68](../../../openharmony/arkcompiler/runtime_core/libpandafile/file.h#L68) | h | .abc 文件头结构 |
| 18 | `JSNApi::Execute` | [jsnapi_expo.cpp:6173](../../../openharmony/arkcompiler/ets_runtime/ecmascript/napi/jsnapi_expo.cpp#L6173) | cpp | VM 对外「执行一个 abc 文件」入口 |
| 19 | `JSNApi::CreateEcmaVM` | [jsnapi_expo.cpp:5374](../../../openharmony/arkcompiler/ets_runtime/ecmascript/napi/jsnapi_expo.cpp#L5374) | cpp | 创建 EcmaVM |
| 20 | `JSPandaFileExecutor::ExecuteFromAbcFile` | [js_pandafile_executor.cpp:97](../../../openharmony/arkcompiler/ets_runtime/ecmascript/jspandafile/js_pandafile_executor.cpp#L97) | cpp | 解析入口名并执行 abc |
| 21 | `JSPandaFileExecutor::Execute` | [js_pandafile_executor.cpp:225](../../../openharmony/arkcompiler/ets_runtime/ecmascript/jspandafile/js_pandafile_executor.cpp#L225) | cpp | 模块型/脚本型分支，调 InvokeEcmaEntrypoint |
| 22 | `EcmaVM::InvokeEcmaEntrypoint` | [ecma_vm.cpp:2848](../../../openharmony/arkcompiler/ets_runtime/ecmascript/ecma_vm.cpp#L2848) | cpp | 取 program 的 main function 并调用 |
| 23 | `EcmaVM::CommonInvokeEcmaEntrypoint` | [ecma_vm.cpp:2771](../../../openharmony/arkcompiler/ets_runtime/ecmascript/ecma_vm.cpp#L2771) | cpp | 选 AOT/JIT/解释器，最终 EcmaInterpreter::Execute |
| 24 | `EcmaInterpreter::Execute` | [interpreter-inl.cpp:673](../../../openharmony/arkcompiler/ets_runtime/ecmascript/interpreter/interpreter-inl.cpp#L673) | cpp | 解释器入口：asm/native/C 三分支 |
| 25 | `RunInternal` | [interpreter-inl.cpp:1063](../../../openharmony/arkcompiler/ets_runtime/ecmascript/interpreter/interpreter-inl.cpp#L1063) | cpp | 解释器 opcode 分派主循环 |
| 26 | `InterpreterAssembly::Execute` | [interpreter_assembly.cpp:46](../../../openharmony/arkcompiler/ets_runtime/ecmascript/interpreter/interpreter_assembly.cpp#L46) | cpp | 汇编解释器入口 |
| 27 | `main` | [main.cpp:300](../../../openharmony/arkcompiler/ets_runtime/ecmascript/js_vm/main.cpp#L300) | cpp | standalone VM 命令行入口（测试/调试用） |
| 28 | `napi_module_register` | [native_node_api.cpp:35](../../../openharmony/foundation/arkui/napi/native_engine/native_node_api.cpp#L35) | cpp | NAPI 模块注册，转交 NativeModuleManager::Register |
| 29 | `napi_shared_module_register` | [native_node_api.cpp:54](../../../openharmony/foundation/arkui/napi/native_engine/native_node_api.cpp#L54) | cpp | sendable 共享模块注册（shared=1） |
| 30 | `napi_module_with_js_register` | [native_node_api.cpp:74](../../../openharmony/foundation/arkui/napi/native_engine/native_node_api.cpp#L74) | cpp | 带内嵌 js/abc 回调的模块注册 |
| 31 | `NativeModule` | [native_module_manager.h:58](../../../openharmony/foundation/arkui/napi/module_manager/native_module_manager.h#L58) | h | 运行期模块描述结构（name/registerCallback/…） |
| 32 | `GetInstance` | [native_module_manager.cpp:161](../../../openharmony/foundation/arkui/napi/module_manager/native_module_manager.cpp#L161) | cpp | NativeModuleManager 单例 |
| 33 | `Register` | [native_module_manager.cpp:340](../../../openharmony/foundation/arkui/napi/module_manager/native_module_manager.cpp#L340) | cpp | 把 native_module 内容插入模块链表 |
| 34 | `LoadNativeModuleWithErrorInfo` | [native_module_manager.cpp:847](../../../openharmony/foundation/arkui/napi/module_manager/native_module_manager.cpp#L847) | cpp | 校验+缓存查找+落盘加载的完整装载流程 |
| 35 | `GetNativeModulePath` | [native_module_manager.cpp:1024](../../../openharmony/foundation/arkui/napi/module_manager/native_module_manager.cpp#L1024) | cpp | 按 moduleName 拼 libx.z.so / abc 搜索路径 |
| 36 | `LoadModuleLibrary` | [native_module_manager.cpp:1260](../../../openharmony/foundation/arkui/napi/module_manager/native_module_manager.cpp#L1260) | cpp | dlopen/dlopen_ns 加载 .so 并缓存句柄 |
| 37 | `LoadNativeModule` | [native_module_manager.cpp:1423](../../../openharmony/foundation/arkui/napi/module_manager/native_module_manager.cpp#L1423) | cpp | 对外 6 参加载入口（本文 exit_anchor） |
| 38 | `FindNativeModuleByDisk` | [native_module_manager.cpp:1430](../../../openharmony/foundation/arkui/napi/module_manager/native_module_manager.cpp#L1430) | cpp | 主/备路径依次 dlopen，含 NAPI_GetABCCode 处理 |
| 39 | `Napi_onLoadCallback` | [native_module_manager.cpp:1516](../../../openharmony/foundation/arkui/napi/module_manager/native_module_manager.cpp#L1516) | cpp | 调 .so 内可选 napi_onLoad |
| 40 | `RequireNapi` | [ark_native_engine.cpp:1024](../../../openharmony/foundation/arkui/napi/native_engine/impl/ark/ark_native_engine.cpp#L1024) | cpp | JS 侧 requireNapi 的实现 |
| 41 | `CheckAndGetModule` | [ark_native_engine.cpp:798](../../../openharmony/foundation/arkui/napi/native_engine/impl/ark/ark_native_engine.cpp#L798) | cpp | 白名单/参数分支后调 LoadNativeModuleWithErrorInfo |
| 42 | `ArkNativeEngine::LoadNativeModule` | [ark_native_engine.cpp:930](../../../openharmony/foundation/arkui/napi/native_engine/impl/ark/ark_native_engine.cpp#L930) | cpp | per-env 导出对象缓存，调用 registerCallback |
| 43 | `registerCallback` | [ark_native_engine.cpp:985](../../../openharmony/foundation/arkui/napi/native_engine/impl/ark/ark_native_engine.cpp#L985) | cpp | 真正调用 .so 的 Init(env, exports) |
| 44 | `ArkNativeEngine::ArkNativeEngine` | [ark_native_engine.cpp:499](../../../openharmony/foundation/arkui/napi/native_engine/impl/ark/ark_native_engine.cpp#L499) | cpp | env 创建：SetEnv、挂 requireNapi |
| 45 | `napi_create_reference` | [native_api.cpp:2544](../../../openharmony/foundation/arkui/napi/native_engine/native_api.cpp#L2544) | cpp | 创建 ArkNativeReference 并登记 |
| 46 | `napi_call_function` | [native_api.cpp:1505](../../../openharmony/foundation/arkui/napi/native_engine/native_api.cpp#L1505) | cpp | C++ 调用 JS 函数 |
| 47 | `JsValueFromLocalValue` | [native_utils.h:28](../../../openharmony/foundation/arkui/napi/native_engine/native_utils.h#L28) | h | Local<JSValueRef> → napi_value 句柄转换 |
| 48 | `LocalValueFromJsValue` | [native_utils.h:33](../../../openharmony/foundation/arkui/napi/native_engine/native_utils.h#L33) | h | napi_value → Local<JSValueRef> 还原 |
| 49 | `InitWithoutUV` | [native_engine.cpp:189](../../../openharmony/foundation/arkui/napi/native_engine/native_engine.cpp#L189) | cpp | 创建 ReferenceManager/CallbackScopeManager |
| 50 | `NativeReferenceManager` | [native_reference_manager.h:22](../../../openharmony/foundation/arkui/napi/reference_manager/native_reference_manager.h#L22) | h | env 级引用链表 |
| 51 | `NativeCallbackScopeManager` | [native_callback_scope_manager.h:78](../../../openharmony/foundation/arkui/napi/callback_scope_manager/native_callback_scope_manager.h#L78) | h | callback scope 计数与 async 深度 |
| 52 | `OH_JSVM_Init` | [jsvm.h:323](../../../openharmony/arkcompiler/jsvm/interface/kits/jsvm.h#L323) | h | JSVM API 全局初始化 |
| 53 | `OH_JSVM_CreateVM` | [jsvm.h:333](../../../openharmony/arkcompiler/jsvm/interface/kits/jsvm.h#L333) | h | 创建 V8 isolate（JSVM_VM） |
| 54 | `v8.h` | [jsvm_compat.h:27](../../../openharmony/arkcompiler/jsvm/src/jsvm_compat.h#L27) | cpp | JSVM 实现直接依赖 V8 头 |
| 55 | `OH_JSVM_Init` | [js_native_api_v8.cpp:1172](../../../openharmony/arkcompiler/jsvm/src/js_native_api_v8.cpp#L1172) | cpp | 实现体：初始化 V8 平台并打 flag |
| 56 | `copy_v8` | [BUILD.gn:28](../../../openharmony/arkcompiler/jsvm/BUILD.gn#L28) | gn | 从 third_party 拷 libv8_shared.so |
| 57 | `Ability::OnStart` | [ability.cpp:163](../../../openharmony/foundation/ability/ability_runtime/frameworks/native/ability/native/ability.cpp#L163) | cpp | FLOW-05 的出口/本文 handoff 源 |
| 58 | `JsUIAbility::Init` | [js_ui_ability.cpp:347](../../../openharmony/foundation/ability/ability_runtime/frameworks/native/ability/native/ability_runtime/js_ui_ability.cpp#L347) | cpp | 拼 abc 路径并 SetAbilityContext |
| 59 | `UpdateAbilityObj` | [js_ui_ability.cpp:394](../../../openharmony/foundation/ability/ability_runtime/frameworks/native/ability/native/ability_runtime/js_ui_ability.cpp#L394) | cpp | 调 JsRuntime::LoadModule 拿 JS Ability 对象 |
| 60 | `JsUIAbility::SetAbilityContext` | [js_ui_ability.cpp:449](../../../openharmony/foundation/ability/ability_runtime/frameworks/native/ability/native/ability_runtime/js_ui_ability.cpp#L449) | cpp | 创建并绑定 context，注入 JS 对象 |
| 61 | `JsUIAbility::OnStart` | [js_ui_ability.cpp:526](../../../openharmony/foundation/ability/ability_runtime/frameworks/native/ability/native/ability_runtime/js_ui_ability.cpp#L526) | cpp | 注入 launchWant 并调 onCreate |
| 62 | `napi_call_function` | [js_ui_ability.cpp:2254](../../../openharmony/foundation/ability/ability_runtime/frameworks/native/ability/native/ability_runtime/js_ui_ability.cpp#L2254) | cpp | CallObjectMethod 调 JS 生命周期方法 |
| 63 | `JsRuntime::LoadModule` | [js_runtime.cpp:1141](../../../openharmony/foundation/ability/ability_runtime/frameworks/native/runtime/js_runtime.cpp#L1141) | cpp | 加载 Ability JS 模块（esmodule 分支 LoadJsModule） |
| 64 | `JsRuntime::LoadJsModule` | [js_runtime.cpp:1114](../../../openharmony/foundation/ability/ability_runtime/frameworks/native/runtime/js_runtime.cpp#L1114) | cpp | RunScript + GetExportObject 取 default 导出 |
| 65 | `JsRuntime::RunScript` | [js_runtime.cpp:1325](../../../openharmony/foundation/ability/ability_runtime/frameworks/native/runtime/js_runtime.cpp#L1325) | cpp | 定位 HAP 内 abc 并 LoadScript |
| 66 | `GetNapiEnv` | [js_runtime.cpp:1651](../../../openharmony/foundation/ability/ability_runtime/frameworks/native/runtime/js_runtime.cpp#L1651) | cpp | JsRuntime 与 NAPI 共用同一 env |
| 67 | `JsEnvironment::Initialize` | [js_environment.cpp:60](../../../openharmony/foundation/ability/ability_runtime/js_environment/frameworks/js_environment/src/js_environment.cpp#L60) | cpp | CreateJSVM + new ArkNativeEngine |
| 68 | `LoadSystemModuleByEngine` | [js_runtime.cpp:600](../../../openharmony/foundation/ability/ability_runtime/frameworks/native/runtime/js_runtime.cpp#L600) | cpp | 经 requireNapi 拿系统 NAPI 模块并实例化 |
| 69 | `RunScriptPath` | [ark_native_engine.cpp:3430](../../../openharmony/foundation/arkui/napi/native_engine/impl/ark/ark_native_engine.cpp#L3430) | cpp | 最终 JSNApi::Execute(vm, path, "_GLOBAL::func_main_0") |
| 70 | `_module` | [ability_context_module.cpp:23](../../../openharmony/foundation/ability/ability_runtime/frameworks/js/napi/ability_context/ability_context_module.cpp#L23) | cpp | Ability 框架自己的 NAPI 模块描述（application.AbilityContext） |
| 71 | `napi_module` | [node_api.h:34](../../../openharmony/third_party/node/src/node_api.h#L34) | cpp | third_party/node 的 napi_module 结构权威定义 |
| 72 | `nm_register_func` | [node_api.h:38](../../../openharmony/third_party/node/src/node_api.h#L38) | cpp | napi_module 的注册回调字段 |
| 73 | `NAPI_MODULE` | [node_api.h:83](../../../openharmony/third_party/node/src/node_api.h#L83) | cpp | NAPI_MODULE 注册宏定义 |

---

## 5. 多语言/多进程边界说明

**语言边界（成对给出两侧符号）**：

| 边界 | 上游符号 | 下游符号 |
| --- | --- | --- |
| 构建期 `.ets` → `.js` | `etsTransform` 的 `ts.transpileModule`（[rollup-plugin-ets-typescript.ts:196](../../../openharmony/developtools/ace_ets2bundle/compiler/src/fast_build/ets_ui/rollup-plugin-ets-typescript.ts#L196)） | 改名为 `.js` 后交 es2abc（[ark_utils.ts:949](../../../openharmony/developtools/ace_ets2bundle/compiler/src/ark_utils.ts#L949)） |
| 构建期 `.js/清单` → `.abc` | `generateEs2AbcCmd`（[module_mode.ts:606](../../../openharmony/developtools/ace_ets2bundle/compiler/src/fast_build/ark_compiler/module/module_mode.ts#L606)） | es2abc `main` → `AsmEmitter::Emit` |
| 运行期 `ets/js` → `cpp`（NAPI 调用） | `globalThis.requireNapi("x")`（[rollup-plugin-system-api.ts:295](../../../openharmony/developtools/ace_ets2bundle/compiler/src/fast_build/system_api/rollup-plugin-system-api.ts#L295) 生成） | `ArkNativeEngine::RequireNapi` → `NativeModuleManager::LoadNativeModule` |
| 运行期 `cpp` → `ets/js`（生命周期回调） | `JsUIAbility::CallObjectMethod` → `napi_call_function` | JS 侧 `onCreate/onStart` 等 UIAbility 方法 |
| 运行期 `cpp` → `cpp`（NAPI 模块导出） | `.so` 的 `Init(env, exports)`（`nm_register_func`） | `napi_module_register` 登记的 `NativeModule.registerCallback` |
| 两套引擎 API | NAPI `napi_*`（方舟，[native_api.cpp](../../../openharmony/foundation/arkui/napi/native_engine/native_api.cpp#L1505)） | JSVM `OH_JSVM_*`（V8，[js_native_api_v8.cpp](../../../openharmony/arkcompiler/jsvm/src/js_native_api_v8.cpp#L1172)） |

**进程边界**：**无 IPC**。`es2abc`、ets2bundle 在**构建机**（Linux/macOS/Windows host，`es2panda_build` group 用 host toolchain）运行；`EcmaVM`/`ArkNativeEngine`/`NativeModuleManager`/NAPI `.so` 全部在**应用进程**（由 FLOW-02 的 appspawn 孵化、FLOW-05 的 Ability 拉起）内，通过 `dlopen` 加载动态库、通过 `globalThis.requireNapi` 与 `napi_*` 做同进程内 C++↔JS 调用。没有跨进程的 NAPI 调用（跨进程走 FLOW-03 的 IPC，NAPI 模块若要跨进程需自己组 IPC 客户端）。

**其它边界**：`NativeModuleManager` 是**进程级单例**（[native_module_manager.cpp:161](../../../openharmony/foundation/arkui/napi/module_manager/native_module_manager.cpp#L161)），同一进程内多个 `ArkNativeEngine`（主 env + worker/context env）共享模块注册表，但每个 env 有自己的 `loadedModules_` 缓存（[ark_native_engine.cpp:930](../../../openharmony/foundation/arkui/napi/native_engine/impl/ark/ark_native_engine.cpp#L930) 的成员）与 `NativeReferenceManager`。`shared` 模块（`napi_shared_module_register`）的导出根则跨 worker 进程/线程共享——但实现仍是同进程内的 `SendableGlobal`。

---

## 6. 跨子系统协作与设计取舍

**为什么跨这几个仓**：这条流程横跨 4 个子系统：
- `arkcompiler` 子系统（`ets_frontend` 前端、`ets_runtime` VM、`runtime_core` 的 `libpandafile` 文件格式、`jsvm` 的 V8 接口壳）——负责「语言 → 字节码 → 执行」与第二套 JS 引擎 API。
- `arkui` 子系统（`napi`）——NAPI 绑定层与 NativeModuleManager；同时 `ace_engine` 的声明式引擎共用同一 NAPI 层（[jsi_declarative_engine.cpp:1803](../../../openharmony/foundation/arkui/ace_engine/frameworks/bridge/declarative_frontend/engine/jsi/jsi_declarative_engine.cpp#L1803)）。
- `developtools` 子系统（`ace_ets2bundle`）——应用构建期的编译器包装、ets→js 转译、`requireNapi` 注入。
- `ability` 子系统（`ability_runtime`）——应用运行时，创建 VM/env、加载 `modules.abc`、经 NAPI 绑定 AbilityContext、把生命周期回调调进 ArkTS。

**接口怎么定**：
1. **字节码文件格式**是跨仓契约：`ets_frontend` 产出、`runtime_core/libpandafile` 定义（`File::MAGIC`/`File::Header`）、`ets_runtime` 读取；版本由 `--target-api-version` 控制（[options.cpp:43](../../../openharmony/arkcompiler/ets_frontend/es2panda/aot/options.cpp#L43) 附近的 `VALID_EXTENSIONS` 与 es2abc 的选项解析）。
2. **NAPI 头文件**是跨仓契约：`native_api.h` 声明 `napi_*`、`native_node_api.h` 声明 `napi_module_register` 等扩展（含 OpenHarmony 独有的 `napi_load_module`/sendable/critical scope 扩展），`bundle.json` 以 inner_kits 对外发布头文件。
3. **模块名约定**：`moduleName` → `lib<name>.z.so`（系统）或「应用 `path` 前缀 + moduleName」；构建期 `import 'libx.so'` 会被改写成 `requireNapi("x")`，运行期按同一约定拼路径——**构建期与运行期靠字符串约定对齐**，没有版本化的注册表文件。
4. **`nm_register_func` 回调约定**：`napi_value Init(napi_env env, napi_value exports)` 返回导出对象；`native_node_api.h` 的三种注册（普通/shared/with_js）是同一约定的变体。

**设计取舍**：
- **AOT/解释器/API 两层**：`EcmaVM` 与 `ArkNativeEngine` 分属 arkcompiler 与 arkui，中间用 `JSNApi` 稳定 API 隔开（`arkcompiler/ets_runtime` 可独立演进、`foundation/arkui/napi` 不直接依赖内部类）；代价是 `ArkNativeEngine` 要自己维护 `vm_`/`loadedModules_`/`referenceManager_`。
- **constructor 自动注册 vs 显式注册符号**：省掉 dlsym 注册符号、模块作者写 `napi_module + __attribute__((constructor))` 即可（也可 `NAPI_MODULE` 宏）；代价是 dlopen 时会有「constructor 在加载器锁定期间改写全局链表」的时序约束，所以才有 `g_isLoadingModule`/`loadingModuleName_`/`MoudleNameLocker` 这套保护。
- **Panda abc 单文件合并 vs 每模块一个 abc**：`--merge-abc` 把整模块打进 `modules.abc`（`MERGE_ABC_PATH = "ets/modules.abc"`），运行时只需一个文件、便于 mmap/safe memory；代价是每次都要整模块编译、增量构建要依赖 ets2bundle 的文件缓存。
- **NAPI 与 JSVM 并存**：NAPI 只服务方舟 VM；JSVM 服务 V8 场景（V8 isolate/context 语义）。不把 NAPI 做在 V8 上，也不让方舟实现 JSVM API，是「两种引擎、两个 API 表面」的取舍；代价是 Android/arkui-x 等跨端场景需要额外的 bindings（`ets2bundle/compiler/src/interop` 目录即为此存在）。
- **Standard vs Lite**：本文只写 standard。本树 `napi` 的 `bundle.json` 里 `adapted_system_type` 只列 `standard`；Lite 版有独立的 JS 引擎与 NAPI 实现（历史上是 JerryScript，`bundle.json` 的 deps 里仍列 `jerryscript`，[bundle.json:51](../../../openharmony/foundation/arkui/napi/bundle.json#L51)），但其源码不在本仓已 checkout 的目录内。

---

## 7. 与其他流程的衔接

- **H-ABILITY-TO-RUNTIME（与 FLOW-05）**：FLOW-05 的 `Ability::OnStart`（[ability.cpp:163](../../../openharmony/foundation/ability/ability_runtime/frameworks/native/ability/native/ability.cpp#L163)）把控制权交给 `JsUIAbility` 后，应用侧的 ArkTS 代码要经过本文的 `napi_module_register`/`LoadNativeModule`/`requireNapi` 桥才真正进入 Ability 框架：`JsUIAbility::Init` → `JsRuntime::LoadModule` 执行 abc、`JsUIAbility::SetAbilityContext` 通过 `LoadSystemModuleByEngine("application.AbilityContext")` 加载系统 NAPI 模块，之后 `napi_call_function` 调进 JS 生命周期；反方向 JS 通过 `libabilitycontext_napi.so` 等模块经 `requireNapi` 拿到 C++ 能力对象。衔接锚点即 `H-ABILITY-TO-RUNTIME` 的 `to`：[native_node_api.cpp:35](../../../openharmony/foundation/arkui/napi/native_engine/native_node_api.cpp#L35)。

（本文只使用契约允许的 `H-ABILITY-TO-RUNTIME`；FLOW-06 的渲染衔接不在本文范围。）

---

## 8. open_questions

1. **谁真正让 es2abc 吃 `.ets`**：`VALID_EXTENSIONS` 只有 `js/ts/as/abc`（[options.cpp:43](../../../openharmony/arkcompiler/ets_frontend/es2panda/aot/options.cpp#L43)），而 ets2bundle 的 `etsTransform` 先把 `.ets` 经 `ts.transpileModule` 转成 JS 并改名（[ark_utils.ts:949](../../../openharmony/developtools/ace_ets2bundle/compiler/src/ark_utils.ts#L949)）。但仓库里同时存在 `ets2panda` 这个支持 `--extension=ats` 的前端（[ets2panda/README.md](../../../openharmony/arkcompiler/ets_frontend/ets2panda/README.md) 的 CLI 用法）与 build/config 里指向 `ets_frontend:ets2panda` 的 `ets2abc_build_deps`（[ets2abc_config.gni:39](../../../openharmony/build/config/components/ets_frontend/ets2abc_config.gni#L39)）。目标产品/CI 实际走哪条（ArkTS 1.0 的 `.ets→js→es2abc`，还是 ArkTS 1.2 的 `ets2panda` 直接编译）取决于未 checkout 的 hvigor/开发者工具配置，本机无法确认。
2. **ts2abc 的现状**：本树只有 `legacy_bin` 的 API8 预置件（[legacy_bin/BUILD.gn:38](../../../openharmony/arkcompiler/ets_frontend/legacy_bin/BUILD.gn#L38)）和 `es2panda/scripts/ts2abc.js`（对 es2abc 的 Node 包装，[ts2abc.js:26](../../../openharmony/arkcompiler/ets_frontend/es2panda/scripts/ts2abc.js#L26)）。旧版独立 ts2abc 的源码不在本树，无法确认当前标准产品是否还有走 ts2abc 的路径（ets2bundle 的 `isTs2Abc` 仍保留该分支，[common_mode.ts:86](../../../openharmony/developtools/ace_ets2bundle/compiler/src/fast_build/ark_compiler/common/common_mode.ts#L86)）。
3. **requireNapi 注入的完整插件顺序**：`processLibso` 只处理 `lib*.so` 的 import（[rollup-plugin-system-api.ts:287](../../../openharmony/developtools/ace_ets2bundle/compiler/src/fast_build/system_api/rollup-plugin-system-api.ts#L287)）；`@ohos.*` 系统 API 的 requireNapi 注入还经过别的插件/阶段（如 `ets_ui` 处理与 `export function apiTransform` 入口），全部插件链顺序没有逐插件追完。
4. **napi_value 转换与 GC 的精确交互**：`JsValueFromLocalValue`/`LocalValueFromJsValue` 只做句柄包装（[native_utils.h:28](../../../openharmony/foundation/arkui/napi/native_engine/native_utils.h#L28)），`ArkNativeReference` 持有 `Global<JSValueRef>` 并注册弱回调；但 GC 何时回收、弱回调与 `NativeReferenceManager` 链表何时释放，未逐行核实。
5. **napi_load_module 与 requireNapi 两条路径的缓存语义**：`napi_load_module` 走 `engine->NapiLoadModule` → `JSNApi::ExecuteNativeModule`（[native_api.cpp:3537](../../../openharmony/foundation/arkui/napi/native_engine/native_api.cpp#L3537)），与 `requireNapi` 走 `NativeModuleManager` 是两条路径；是否存在重复加载/单例差异未做运行时验证。
6. **谁注册 native_create_env 的工厂回调**：`NativeCreateEnv` 只保存 `g_createNapiEnvCallback`/`g_destroyNapiEnvCallback`（[native_create_env.cpp](../../../openharmony/foundation/arkui/napi/native_engine/native_create_env.cpp#L22)），具体注册调用点未在全仓 grep 中确认（可能在 AbilityRuntime 或 ArkUI 初始化路径）。
7. **napi_module 结构体的权威定义**：`third_party/node` 现已 checkout，权威定义在 [third_party/node/src/node_api.h:34](../../../openharmony/third_party/node/src/node_api.h#L34)（`typedef struct napi_module`），`nm_register_func` 在 :38，`NAPI_MODULE` 宏在 :83；此前只能从 mock 头（[node_api.h:31](../../../openharmony/foundation/arkui/ace_engine/test/mock/ohos_mock/third_party/node/node_api.h#L31)）反推。
8. **模块搜索路径的实际生效值**：`GetNativeModulePath` 的路径前缀按编译宏分支（`/system/lib64/module` 等，[native_module_manager.cpp:1046](../../../openharmony/foundation/arkui/napi/module_manager/native_module_manager.cpp#L1046) 附近），应用模块还会经 `SetAppLibPath`/`dlns_set_module_namespace_lib_path` 动态改写；缺 out/ 与运行时，无法验证目标产品的真实搜索目录与 seccomp/命名空间放行情况。
9. **JSVM 的 V8 版本与 ABI**：`third_party/` 已部分 checkout 但仍无 V8 源码（`third_party` 下无 v8.h），`copy_v8.sh` 从外部路径拷预置 `libv8_shared.so`；只能从 `copy_v8`/`libv8` 的 GN 规则（[BUILD.gn:28](../../../openharmony/arkcompiler/jsvm/BUILD.gn#L28)、[BUILD.gn:97](../../../openharmony/arkcompiler/jsvm/BUILD.gn#L97)）确认它是预置 V8 库，无法确定版本；`OH_JSVM_Init` 的 `std::call_once` 与 `JSVM_API_ENTER_GLOBAL` 的访问控制细节只读到入口层（[js_native_api_v8.cpp:1172](../../../openharmony/arkcompiler/jsvm/src/js_native_api_v8.cpp#L1172)）。
10. **执行模型的运行期验证**：`IsAsmInterpreter()` 分支、AOT 命中（`InvokeEcmaAotEntrypoint`）、JIT（`IsEnableForceJitCompileMain`）的切换条件只读到源码（[ecma_vm.cpp:2771](../../../openharmony/arkcompiler/ets_runtime/ecmascript/ecma_vm.cpp#L2771) 内分支），本机不能运行，无法给出实际命中比例或默认值。
