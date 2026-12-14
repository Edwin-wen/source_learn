---
doc_id: 13-build-and-sdk
title: 构建、测试、SDK 绑定与仓库规则
owner: build-test
status: done
confidence: high
generated_at: 2026-12-14
---

# 构建、测试、SDK 绑定与仓库规则

## 一句话定位

本文讲清 WebRTC 的**工程实践层**：GN + Ninja/Siso 构建系统、`DEPS` + `gclient sync` 依赖模型、`BUILD.gn` 的 target 模板语义、测试体系与测试数据占位符机制、Android/ObjC 两套 SDK 绑定，以及本仓库自带的一整套 AI 工作流与代码规范体系（`agents/` + `knowledge_base/`）。

**不讲**：任何运行时链路（PeerConnection 协商、ICE、拥塞控制等，见 01–12 篇）。本文是唯一一篇讲「怎么把它编译出来、怎么跑测试、怎么让 AI 按规矩帮你改代码」的文档。

代码基线：commit `66bfea4895`（2026-12-14）。

> **依赖状态声明（2026-12-14 更新：依赖已全部就绪，构建已实测通过）**
>
> 本文初稿写作时 `third_party/`、`tools/`、`buildtools/linux64/gn` 均缺失、`gclient sync` 仍在运行，
> 因此当时标注为「未实测」。**该状态已结束**：`gclient sync` 已完成，仓库从 162 MB 增长到 **17 GB**，
> `gn` 2669 / `ninja` 1.12.1 可用，`gn gen` 生成 **8211 个 target**，
> 并已实测编译 + 运行 `api:scoped_refptr_unittest_bin`（5 tests PASSED）。
> 文中 §4.1 的命令序列与输出已替换为**真实日志**。
>
> 仍属「未实测」的只有：Android / iOS 交叉构建（`src/ios` 仍缺失，见文末）。

---

## 2. 主流程图

从零到一个能跑的单元测试，以及每个环节的**失败点**（这张图就是本文的骨架）：

```mermaid
flowchart TD
    A["git clone（本仓为 depth=1 shallow）<br/>git rev-parse --is-shallow-repository → true"] --> B{依赖就绪?}
    B -->|"缺 third_party/ tools/"| C["写 .gclient（solution 名必须是 src）"]
    C --> C2["gclient sync --revision src@&lt;commit&gt; --nohooks -j8"]
    C2 -->|"149 个 'src/...' 依赖按 DEPS:76 展开"| D{third_party/ buildtools/linux64/gn 就位?}
    D -->|否| C2
    D -->|是| E["gn gen out/Default --args='...'"]
    E -->|"读 .gn:22 → //build/config/BUILDCONFIG.gn"| F["生成 out/Default/build.ninja + args.gn"]
    F --> G["autoninja -C out/Default &lt;target&gt;"]
    G -->|".gn:107 use_siso=true 且 .sisoenv 存在"| H1["siso"]
    G -->|"否则回退"| H2["ninja"]
    H1 --> I["out/Default/&lt;dir&gt;_&lt;name&gt;_bin"]
    H2 --> I
    I --> J{"测试要读 resources/?"}
    J -->|是| K["421 个 .sha1 只是哈希占位符<br/>真实数据未下载 → 测试 FAIL"]
    J -->|否| L["PASS"]

    subgraph RULES["改代码前应装载的上下文"]
        M["GEMINI.md:3 → agents/prompts/common.md"]
        N["knowledge_base/COMMON_METADATA<br/>按文件路径正则匹配规则"]
    end
    RULES -.->|"再动手改"| G
```

---

## 3. 关键文件与符号

| 文件 / 符号 | 位置 | 作用 |
| --- | --- | --- |
| `.gn` 的 `buildconfig` | [.gn:22](../../../webrtc/.gn#L22) | 指向 `//build/config/BUILDCONFIG.gn`；`build/` 不在就 `gn gen` 必挂 |
| `script_executable` | [.gn:25](../../../webrtc/.gn#L25) | 强制用 `//third_party/cpython3/host/bin/python3`，故 `third_party/` 缺失时 `exec_script` 也挂 |
| `is_component_build` | [.gn:62](../../../webrtc/.gn#L62) | 硬编码 `false`，注释说明 WebRTC 不用 `component` 模板 |
| `use_siso` | [.gn:107](../../../webrtc/.gn#L107) | 项目级默认 `true`，但实际是否走 Siso 见 4.1（本仓会回退 Ninja） |
| `check_includes_strict_exceptions` | [.gn:15-19](../../../webrtc/.gn#L15-L19) | `includer = "//*"` 放开所有 includer 的严格检查 |
| `is_component_build` 断言 | [webrtc.gni:16-28](../../../webrtc/webrtc.gni#L16-L28) | 传 `true` 直接 `assert` 失败，不是「静默忽略」 |
| `build_with_chromium` | [build_overrides/build.gni:17](../../../webrtc/build_overrides/build.gni#L17) | standalone 构建为 `false`，决定后面一堆 `!build_with_chromium` 分支 |
| `enable_java_templates` | [build_overrides/build.gni:10](../../../webrtc/build_overrides/build.gni#L10) | 非 Chromium 构建也启用 Java target 模板（Android SDK 需要） |
| `webrtc_root` / `webrtc_default_visibility` | [webrtc.gni:370](../../../webrtc/webrtc.gni#L370) / [webrtc.gni:458](../../../webrtc/webrtc.gni#L458) | 后者 = `[ webrtc_root + "/*" ]`，即**默认全仓可见** |
| `rtc_source_set` | [webrtc.gni:634-653](../../../webrtc/webrtc.gni#L634-L653) | 纯头文件集合；含 `.cc` 直接断言失败 |
| `rtc_library` | [webrtc.gni:855-876](../../../webrtc/webrtc.gni#L855-L876) | 在 `source_set` / `static_library` 间自动切换 |
| `rtc_static_library` / `rtc_shared_library` | [webrtc.gni:748-749](../../../webrtc/webrtc.gni#L748-L749) / [webrtc.gni:1043-1048](../../../webrtc/webrtc.gni#L1043-L1048) | 强制产物类型；shared 在 Android 变成 `shared_library_with_jni` |
| `rtc_cc_test` | [webrtc.gni:1374-1424](../../../webrtc/webrtc.gni#L1374-L1424) | 测试库 + 可选 `<dir>_<name>_bin` 可执行文件 |
| `rtc_test_suite` | [webrtc.gni:1435](../../../webrtc/webrtc.gni#L1435) | CI 用的「mega-target」，聚合多个 `rtc_cc_test` |
| `_rtc_test`（私有） | [webrtc.gni:526-601](../../../webrtc/webrtc.gni#L526-L601) | 所有测试最终依赖 `//test:test_main` 拿 `main()` |
| `agentic_review` | [knowledge_base/COMMON_METADATA:9](../../../webrtc/knowledge_base/COMMON_METADATA#L9) | 规则→路径映射的顶层节点 |
| `path_expression` / `rules` | [COMMON_METADATA:11](../../../webrtc/knowledge_base/COMMON_METADATA#L11) / [COMMON_METADATA:14](../../../webrtc/knowledge_base/COMMON_METADATA#L14) | 正则匹配文件路径，命中则装载对应规则 |
| `CommonChecks` | [PRESUBMIT.py:897](../../../webrtc/PRESUBMIT.py#L897) | upload/commit 共用的检查集合 |
| `CheckChangeOnUpload` | [PRESUBMIT.py:1289-1295](../../../webrtc/PRESUBMIT.py#L1289-L1295) | upload 阶段：CommonChecks + `CheckGnGen` + GN 格式 |
| `RTCPeerConnectionFactory` | [RTCPeerConnectionFactory.h:39](../../../webrtc/sdk/objc/api/peerconnection/RTCPeerConnectionFactory.h#L39) | ObjC 侧工厂，`RTC_OBJC_TYPE` 宏包裹 |
| `RTC_OBJC_DEPRECATED` | [RTCMacros.h:27](../../../webrtc/sdk/objc/base/RTCMacros.h#L27) | ObjC 弃用宏，落到 `__attribute__((deprecated))` |
| `SimulatedNetwork` | [simulated_network.h:45](../../../webrtc/test/network/simulated_network.h#L45) | 测试用网络仿真 |
| `DirectTransport` | [direct_transport.h:53](../../../webrtc/test/direct_transport.h#L53) | 测试用零延迟 transport |
| `CreateTestEnvironment` | [create_test_environment.cc:69](../../../webrtc/test/create_test_environment.cc#L69) | 组装测试用 `Environment` |
| `kResourcesDirName` | [file_utils_override.cc:82](../../../webrtc/test/testsupport/file_utils_override.cc#L82) | 测试找 `resources/` 的根 |

---

## 4. 逐步走查

### 4.1 构建系统：GN 生成，Siso/Ninja 执行

**两层分离**：GN 只负责「生成构建图」，真正编译的是 Siso 或 Ninja。官方文档也是这么写的 ——「Ninja 是默认构建系统」[development/README.md:87](../../../webrtc/docs/native-code/development/README.md#L87)，生成用 `gn gen out/Default`[development/README.md:102](../../../webrtc/docs/native-code/development/README.md#L102)，编译用 `autoninja -C out/Default`[development/README.md:133](../../../webrtc/docs/native-code/development/README.md#L133)。

**Siso 与 Ninja 的实际分派逻辑**（这点最容易被 `.gn` 误导）：

- `.gn` 里 `use_siso = true`[.gn:107](../../../webrtc/.gn#L107) 只是**项目级默认值**。
- `//build/toolchain/siso.gni` 里真正的 `use_siso_default` 还额外要求 `build/config/siso/.sisoenv` 存在 **且** `build_with_chromium` 为真[siso.gni:11-14](../../../webrtc/build/toolchain/siso.gni#L11-L14)。而本仓 `build_with_chromium = false`，所以 `siso.gni` 自己算出来是 `false`。
- `autoninja.py` 的 `_get_use_siso_default()` 走的又是另一套判断（读 `.gn` 正则、看 `.sisoenv`），与 `siso.gni` 注释里承诺「need to match」但实际上**不完全一致**。
- 结论：`autoninja` 看到 `.gn` 的 `use_siso = true` 会尝试 Siso；若 `.sisoenv` 不在（本仓 `build/config/siso/.sisoenv` 当前**不存在**），会落回 Ninja。想强制走 Ninja，就在 args 里显式写 `use_siso = false`（[siso.gni:20](../../../webrtc/build/toolchain/siso.gni#L20) 允许 args 覆盖）。

**可执行命令序列（✅ 已全部实测通过）**：

```bash
# 0) 前置：depot_tools 必须在 PATH（GEMINI.md:5-6 明确要求）
export PATH="$HOME/ENV/depot_tools:$PATH"

# 1) 生成（在 src/ 下，也就是本仓根）
gn gen out/Default --args='is_debug=true rtc_include_tests=true'

# 2) 只编一个测试目标
autoninja -C out/Default api:scoped_refptr_unittest_bin

# 3) 跑
./out/Default/api_scoped_refptr_unittest_bin
```

**实测输出（真实日志，非推断）**：

```
$ gn gen out/Default --root=.
Generating compile_commands took 188ms
Done. Made 8211 targets from 451 files in 607ms

$ autoninja -C out/Default api:scoped_refptr_unittest_bin
[1558/1559] LINK ./api_scoped_refptr_unittest_bin

$ ./out/Default/api_scoped_refptr_unittest_bin
[==========] 5 tests from 1 test suite ran. (0 ms total)
[  PASSED  ] 5 tests.
```

**实测工具版本**：`gn` = `2669 (8bd5f7a61c5b)`（位于 `buildtools/linux64/gn`），
`ninja` = `1.12.1`。`gn gen` 产出 **8211 个 target**、**1228 个 executable**。

**首次构建的两个真实阻塞点（按顺序踩到）**：

1. **缺 sysroot**：
   `ERROR at //build/config/sysroot.gni:60:7: Assertion failed.`
   `Missing sysroot (//build/linux/debian_bullseye_amd64-sysroot)`。
   解决：`python3 build/linux/sysroot_scripts/install-sysroot.py --arch=amd64`（下载 216 MB）。
2. **缺 hermetic Python**：
   `Could not execute interpreter ... third_party/cpython3/host/bin/python3`。
   该路径由 `gclient sync` 的 CIPD 步骤落地（`.gn:24` 的 `script_executable` 指向它）。
   **用 `--nohooks` 时这一步可能被跳过**，需要重新跑 `gclient sync`（不带 `--nohooks`）或等其完成。

**`is_component_build` 的坑**：不要以为传了会被忽略。`.gn:62` 把它设成默认 `false`，而 `webrtc.gni:16-28` 在 `!build_with_chromium && is_component_build` 时先 `print` 解释再 `assert`（实测在 [webrtc.gni:27](../../../webrtc/webrtc.gni#L27)）。所以 `is_component_build=true` 是**硬失败**。原因写在 `.gn:55-61`：WebRTC 不用 Chromium 的 `component` 模板，直接依赖 `rtc_static_library` / `rtc_shared_library`。

### 4.2 依赖模型：`DEPS` + `gclient sync`（本篇最实用的一节）

#### DEPS 的结构

`DEPS` 顶部把 gclient 需要回填的 GN 参数指向 `src/build/config/gclient_args.gni`[DEPS:3](../../../webrtc/DEPS#L3)，真正的主体在 `deps = {`[DEPS:76](../../../webrtc/DEPS#L76)。**关键点：所有 key 都写成 `src/...` 形式**：

```python
deps = {
  'src/build':
    'https://chromium.googlesource.com/chromium/src/build@20e1506...',
  'src/third_party':
    'https://chromium.googlesource.com/chromium/src/third_party@4847689...',
```

见 [DEPS:77-78](../../../webrtc/DEPS#L77-L78) 与 [DEPS:92-93](../../../webrtc/DEPS#L92-L93)。全仓共 **149** 处 `'src/...` 形式的依赖 key。

#### 实际踩过的五个坑

**(1) gclient 的 solution 名必须叫 `src`。** 因为 `DEPS` 里路径前缀写死了 `src/build`、`src/third_party`。gclient 会把「solution 目录」当成 `//` 的根，再据此拼接依赖路径。若 solution 名写成 `webrtc` 或别的，`src/build` 会被展开到 `<root>/webrtc/src/build`，全部路径错位。

**(2) gclient 拒绝 solution 路径经过 symlink。** 这不是建议，是硬检查 —— `gclient.py` 的 `CheckPathHasNoLinks()` 里抛 `Dependency path ... goes through a symlink, which may lead outside the gclient root`。所以不能「先建个软链再 sync」；正确做法是让 gclient 自己把 `src` 建出来，事后再做软链供其他工具访问（本仓当前正是这样：`/home/edwin/SourceCode/webrtc` → `/home/edwin/SourceCode/webrtc_deps/src`，读源码没问题，但不能在软链路径下跑 sync）。

**(3) 用 `--revision` 固定 commit 避免行号漂移。** 后台实际执行的就是 `gclient.py sync --revision src@66bfea4895067dbfbbc4f3983158e6a79d68b9fe --nohooks -j8`。固定 revision 的意义：`third_party/` 与 `build/` 会按 `DEPS` 钉死的 hash 拉取，不会因为拉了新 `main` 导致构建脚本与源码版本错配、进而让本文所有行号失效。

**(4) `checkout_*` 变量控制下载量。** 这些是 `DEPS` 顶部的 `vars`，可在 `.gclient` 的 `custom_vars` 里覆盖：`checkout_clangd`（[DEPS:26](../../../webrtc/DEPS#L26)）、`checkout_clang_tidy`（[DEPS:29](../../../webrtc/DEPS#L29)）、`checkout_clang_coverage_tools`（[DEPS:23](../../../webrtc/DEPS#L23)）、`checkout_fuchsia`（[DEPS:41](../../../webrtc/DEPS#L41)）默认都是 `False`；`checkout_configuration` 默认 `'default'`（[DEPS:16](../../../webrtc/DEPS#L16)），会拉全量 CI 所需依赖。

**(5) `--nohooks` 跳过 hook 加快首次同步。** `hooks = [` 从 [DEPS:929](../../../webrtc/DEPS#L929) 开始，包含 `landmines`、`sysroot_x64`、`win_toolchain`、`configure_reclient_cfgs`、`configure_siso`[DEPS:1152](../../../webrtc/DEPS#L1152) 等十多条。跳过省时间，但**代价**是 `configure_siso` 没跑 → `build/config/siso/.sisoenv` 不会生成 → Siso 不可用（正好回退 Ninja，见 4.1）。后续要补就跑 `gclient runhooks`。

#### `.gclient` 的最小可用内容（本机实际在用的）

```python
solutions = [
  {
    "name": "src",                                   # 必须是 src
    "url": "https://webrtc.googlesource.com/src.git",
    "deps_file": "DEPS",
    "managed": False,
    "custom_vars": {
      "checkout_clangd": False,
      "checkout_clang_tidy": False,
      "checkout_clang_coverage_tools": False,
    },
  },
]
target_os = ["linux"]
```

`solutions` 只需要一条；`custom_vars` 是减小下载量的唯一入口（不要试图改 `DEPS`，那是被 presubmit 管着的）。

#### 为什么 shallow clone 会直接导致 `gn gen` 不可用

本仓 `.git/shallow` 里有 `66bfea4895...`，`git rev-parse --is-shallow-repository` 返回 `true`。shallow 本身不是问题，问题是**依赖目录根本没被检出**：

- `.gn:22` 要 `//build/config/BUILDCONFIG.gn` —— 依赖 `src/build`（[DEPS:77](../../../webrtc/DEPS#L77)）。
- `.gn:25` 要 `//third_party/cpython3/host/bin/python3` —— 依赖 `src/third_party`（[DEPS:92](../../../webrtc/DEPS#L92)）。
- 全仓（排除 `third_party/`、`build/`）有 **198** 个 `.cc/.h/.mm/.cpp` 文件写了 `#include "third_party/..."`（其中 6 个是 `third_party/no_rule/bad.h` 一类**故意的反例**，真实受影响约 191 个）。最密集的是 `jni_zero.h`（50 处）、`libyuv`、`libvpx`、`fuzztest`。

所以顺序是：`gclient sync` → `third_party/` 落地 → 才能 `gn gen`。**已实测**当前状态：`build/` 存在且 `build/config/BUILDCONFIG.gn` 已就位，`buildtools/third_party/` 也在，但 `third_party/`、`tools/`、`ios/`、`base/`、`mojo/` 全部缺失，且 `buildtools/linux64/gn` 不存在 —— 这就是 `gn gen` 现在必挂的直接原因。

### 4.3 `BUILD.gn` 的组织：四种 target 模板的语义差别

本仓自带 `.gn`/`.gni` 里有 169 个 `BUILD.gn`（另有 `build/`、`buildtools/`、`testing/` 等上游树共 320 个）。target 类型分布（仅统计 WebRTC 自有树，已实测）：

| 模板 | 数量 | 产物 | 语义 |
| --- | --- | --- | --- |
| `rtc_cc_test` | 1133 | 静态库 +（可选）可执行文件 | 见 4.4 |
| `rtc_library` | 1013 | **视情况**：`source_set` 或 `static_library` | 首选默认模板 |
| `rtc_source_set` | 273 | **无产物**（仅头文件） | 见下方「常见困惑点」 |
| `rtc_test_suite` | 36 | 聚合 target | CI mega-target |
| `rtc_executable` | 40 | 可执行文件 | 工具/示例 |
| `rtc_android_library` | 25 | AAR / `.jar` | Android SDK |
| `rtc_shared_library` | 5 | `.so` / `.dylib` | 少用 |
| `rtc_static_library` | 3 | `.a` | 根 `:webrtc` 用它 |

**`rtc_library` 到底产出什么**（[webrtc.gni:871-876](../../../webrtc/webrtc.gni#L871-L876)）：纯头文件、`is_component_build`、或 `testonly` 时 → `source_set`，否则 → `static_library`。注释解释了理由（[webrtc.gni:846-854](../../../webrtc/webrtc.gni#L846-L854)）：source_set 的目标文件全部进最终二进制，static_library 允许链接器丢死代码。

**`rtc_source_set` 不产生产物 —— 这是最常被误解的点。** 它被定义为 `source_set(target_name)`（[webrtc.gni:635](../../../webrtc/webrtc.gni#L635)），且**显式断言不许含 `.cc`**：

```gn
nonheader_sources = filter_include(invoker.sources, [ "*.cc" ])
assert(nonheader_sources == [],
       "rtc_source_set shall not contain cc files")
```

见 [webrtc.gni:649-653](../../../webrtc/webrtc.gni#L649-L653)。所以它的唯一作用是**传递头文件搜索路径与 `public_configs`**。若你把实现文件塞进去会立刻断言失败；若你指望它「编译出点什么」则永远不会发生。

**`visibility` 如何限制依赖方**：四个模板在未显式给 `visibility` 时都兜底成 `webrtc_default_visibility`（[webrtc.gni:646](../../../webrtc/webrtc.gni#L646)、[webrtc.gni:760](../../../webrtc/webrtc.gni#L760)、[webrtc.gni:889](../../../webrtc/webrtc.gni#L889)、[webrtc.gni:1061](../../../webrtc/webrtc.gni#L1061)），而该变量是 `[ webrtc_root + "/*" ]` —— **默认整个 WebRTC 树谁都能依赖**。想收紧必须显式写 `visibility = [ ... ]`。注意 `build_with_chromium` 时会额外放开 `webrtc_overrides/*`（[webrtc.gni:459-463](../../../webrtc/webrtc.gni#L459-L463)），standalone 下不放开。

**两条对 `BUILD.gn` 的强制规则**（都在 `knowledge_base/rules/general/`，且 `severity: blocking`）：

1. [explicit-deps-for-included-headers-in-build-gn.md:5](../../../webrtc/knowledge_base/rules/general/explicit-deps-for-included-headers-in-build-gn.md#L5) —— 每个被 `#include` 的头必须**显式**列在 `deps`/`public_deps` 里，禁止依赖传递依赖；Abseil 要用 `//third_party/abseil-cpp/absl/strings:string_view` 这种绝对 label，**禁止已废弃的 `absl_deps`**；条件编译块里的 include 要在同条件块里 `deps +=`，否则加 `// nogncheck`。
2. [omit-redundant-gn-target-names.md:5](../../../webrtc/knowledge_base/rules/general/omit-redundant-gn-target-names.md#L5) —— 当 target 名与所在目录名相同时，**省略 `:target_name` 后缀**，写 `../../api/environment` 而不是 `../../api/environment:environment`。

这两条背后是 `gn check` / `gn gen --check` 的硬约束，也和自动修复工具 `tools_webrtc/gn_check_autofix.py` 对齐。

### 4.4 测试体系

#### (a) 单元测试：956 个 `*unittest.cc`，1133 个 `rtc_cc_test`

`rtc_cc_test`（[webrtc.gni:1374](../../../webrtc/webrtc.gni#L1374)）做两件事：定义测试库，并在 `rtc_build_cc_test_bins` 为真（默认 `true`，[webrtc.gni:304](../../../webrtc/webrtc.gni#L304)）时额外产出一个可执行文件：

```gn
_binary_name = string_replace(_path_from_webrtc_root, "/", "_") + "_" + target_name + "_bin"
```

见 [webrtc.gni:1405-1417](../../../webrtc/webrtc.gni#L1405-L1417)。这就是「`pc:proxy_unittest` 编出来的二进制叫 `pc_proxy_unittest_bin`」的由来 —— **目录名用下划线拼在目标名前面**。官方文档也给了同样的例子[g3doc/testing.md:16](../../../webrtc/g3doc/testing.md#L16)。

`rtc_test_suite`（[webrtc.gni:1435](../../../webrtc/webrtc.gni#L1435)）是 CI 用的聚合 target。规则是**每个 `rtc_cc_test` 必须恰好属于一个 suite**，靠 `metadata.rtc_cc_test`（[webrtc.gni:1394-1401](../../../webrtc/webrtc.gni#L1394-L1401)）来校验。顶层聚合在 `group("test_suites")`[BUILD.gn:114](../../../webrtc/BUILD.gn#L114)，其中最大的是 `rtc_unittests`[BUILD.gn:651](../../../webrtc/BUILD.gn#L651)。

#### (b) 集成测试与端到端

| 层次 | 位置 | 规模 |
| --- | --- | --- |
| 单模块集成 | `pc/*_integrationtest.cc`（`peer_connection_integrationtest.cc`、`data_channel_integrationtest.cc`、`dtls_srtp_transport_integrationtest.cc` 等） | 10 个文件 |
| 端到端（带质量分析） | `test/pc/e2e/`，核心 `DefaultVideoQualityAnalyzer`[default_video_quality_analyzer.h:46](../../../webrtc/test/pc/e2e/analyzer/video/default_video_quality_analyzer.h#L46) | 15 个 `.cc` + 3 篇 g3doc |
| 全栈视频 | `video/full_stack_tests.cc` | 单文件 |
| 通话性能 | `call/call_perf_tests.cc` | 单文件，归 `webrtc_perf_tests` suite[BUILD.gn:943](../../../webrtc/BUILD.gn#L943) |

#### (c) 测试基础设施：`test/` 共 939 个文件（469 个 `.cc/.h`）

| 设施 | 位置 | 用途 |
| --- | --- | --- |
| `FakeEncoder` / `FakeDecoder` | [fake_encoder.h:42](../../../webrtc/test/fake_encoder.h#L42) / [fake_decoder.h:25](../../../webrtc/test/fake_decoder.h#L25) | 不真编码，只造可控码流 |
| `SimulatedNetwork` | [simulated_network.h:45](../../../webrtc/test/network/simulated_network.h#L45) | 可配带宽/延迟/丢包的网络仿真 |
| `DirectTransport` | [direct_transport.h:53](../../../webrtc/test/direct_transport.h#L53) | 零延迟直连，去掉网络变量 |
| `CreateTestEnvironment` | [create_test_environment.cc:69](../../../webrtc/test/create_test_environment.cc#L69) | 一行组装 `Environment`（时钟/任务队列） |

**注意**：`gtest` 头不要直接 `#include`，必须用 `test/gtest.h` 与 `test/gmock.h` 包装头[g3doc/testing.md:71](../../../webrtc/g3doc/testing.md#L71)。

#### (d) 怎么跑

```bash
autoninja -C out/Default pc:proxy_unittest_bin && ./out/Default/pc_proxy_unittest_bin
./out/Default/pc_proxy_unittest_bin --gtest_filter='ProxyTest.*:-ProxyTest.Slow*'
autoninja -C out/Default rtc_unittests          # 整个 suite
```

并行跑用 `tools_webrtc/gtest-parallel-wrapper.py`，它只是 Chromium 基础设施与 `gtest-parallel` 之间的**参数翻译层**（`GTEST_SHARD_INDEX`/`GTEST_TOTAL_SHARDS` → `--shard_index`/`--shard_count`，`--workers=2x` → 每核 2 个 worker），见 [gtest-parallel-wrapper.py:13-36](../../../webrtc/tools_webrtc/gtest-parallel-wrapper.py#L13-L36)；**日常开发直接调 `third_party/gtest-parallel/gtest-parallel`**。

#### 测试数据占位符：为什么「代码是对的但测试跑不起来」

`resources/` 目录里只有 **261 个 `.sha1`**（全仓共 421 个，另 151 个在 `tools_webrtc/`），真实媒体文件**一个都没有**。机制：

- `.gitignore` 里 `!**/*.sha1` 是唯一白名单例外，其余 `*.pcm`、`*.yuv`、`*.wav`、`*.pcap`、`*.tflite` 全被忽略 —— 见 [resources/.gitignore:1-26](../../../webrtc/resources/.gitignore#L1-L26)。
- `.sha1` 存的是文件哈希，真实内容由 `download_from_google_storage.py` 按哈希从 GCS 桶拉取。`download_tools.py` 的 docstring 明说这是**哈希而非文件**，且桶 `chrome-webrtc-resources` 是 **Google 内部桶**，脚本失败时得自己准备数据[tools_webrtc/download_tools.py:12-14](../../../webrtc/tools_webrtc/download_tools.py#L12-L14)。
- 运行时按 `kResourcesDirName = "resources"`[file_utils_override.cc:82](../../../webrtc/test/testsupport/file_utils_override.cc#L82) 定位，找不到就 FAIL。

**结论**：看到 `resources/...yuv` 打不开导致失败，先别怀疑代码 —— 大概率只是没下载测试数据。纯逻辑单元测试（`rtc_base/`、`api/` 的大部分）不受影响。

### 4.5 SDK 绑定

#### (a) Android：`sdk/android/api/` 镜像 C++ `api/`

`find sdk/android -name '*.java'` 共 **220** 个，分布：

| 目录 | 数量 | 角色 |
| --- | --- | --- |
| `sdk/android/api/org/webrtc/` | 116 | **公开** SDK 类（`PeerConnection.java`、`DataChannel.java`、`VideoTrack.java` …） |
| `sdk/android/api/org/webrtc/audio/` | 2 | 公开音频类 |
| `sdk/android/src/java/org/webrtc/` | 40 + 7 | 内部实现，**包级私有** |
| `sdk/android/instrumentationtests/` `tests/` `native_unittests/` | 55 | 测试，不算 SDK |

JNI 层在 `sdk/android/src/jni/`，共 **133** 个文件。C++ 侧的入口是 `rtc_library("libjingle_peerconnection_jni")`[sdk/android/BUILD.gn:88](../../../webrtc/sdk/android/BUILD.gn#L88)，通过 `jni_onload.cc` 注册[sdk/android/BUILD.gn:108](../../../webrtc/sdk/android/BUILD.gn#L108)。Java 侧按功能拆成多个 `rtc_android_library`：`base_java`[sdk/android/BUILD.gn:143](../../../webrtc/sdk/android/BUILD.gn#L143)、`peerconnection_java`[sdk/android/BUILD.gn:271](../../../webrtc/sdk/android/BUILD.gn#L271)、`video_java`、`audio_api_java`、`camera_java` 等 25 个。

**镜像关系**：C++ `api/peer_connection_interface.h` 的 `PeerConnectionInterface` 对应 Java 侧 `PeerConnection`；`api/data_channel_interface.h` 对应 `DataChannel.java`。Java 侧不做业务，只做「持有 native 句柄 + 转发调用」。

**强制规则**：[place-public-android-sdk-classes-under-api.md:2](../../../webrtc/knowledge_base/rules/sdk/place-public-android-sdk-classes-under-api.md#L2)。公开类**必须**在 `sdk/android/api/org/webrtc/` 下；内部 helper 类及其方法**不许**加 `public`。这条规则由 `COMMON_METADATA` 的 `sdk/android/(?:.*/)?[^/]*\.java` 正则自动命中[knowledge_base/COMMON_METADATA:231-232](../../../webrtc/knowledge_base/COMMON_METADATA#L231-L232)。

#### (b) ObjC：`sdk/objc/` 共 367 个 `.m/.mm/.h`

目录分层很清楚：

- `sdk/objc/api/` —— **公开**头文件（`RTCPeerConnectionFactory.h`、`RTCPeerConnectionFactoryOptions.h` …）。
- `sdk/objc/base/` —— 宏与基础设施（`RTCMacros.h`）。
- `sdk/objc/components/` —— 音视频组件（`audio/`、`capturer/`、`network/`、`renderer/`、`video_codec/`、`video_frame_buffer/`）。
- `sdk/objc/helpers/`、`native/`、`unittests/`、`Framework/`。

`RTCPeerConnectionFactory` 是工厂入口，头文件里所有类型都被 `RTC_OBJC_TYPE(...)` 包着[RTCPeerConnectionFactory.h:39](../../../webrtc/sdk/objc/api/peerconnection/RTCPeerConnectionFactory.h#L39)，这是为了允许下游给所有导出符号加自定义前缀（`RTC_OBJC_TYPE_PREFIX`）。弃用用 `RTC_OBJC_DEPRECATED`[RTCMacros.h:27](../../../webrtc/sdk/objc/base/RTCMacros.h#L27)。

注意 `sdk/objc` 有**自己的 `DEPS`**（`include_rules` 里允许 `+base`、`+helpers`、`+sdk`、`+pc`、`+media` 等），这是 Chromium `checkdeps` 体系的边界声明。

#### (c) 两套 SDK 共用的 10 条 `knowledge_base/rules/sdk/` 规则

| 规则文件 | severity | rubric | 要点 |
| --- | --- | --- | --- |
| `check-and-log-fallible-platform-apis.md` | should_fix | correctness | 平台 API 可能失败，必须检查并记日志 |
| `check-responds-to-selector-when-evolving-objc-protocols.md` | should_fix | correctness | 演进 ObjC protocol 时新增方法标 `@optional` 并查 `respondsToSelector:` |
| `match-native-interface-in-wrapper-doc-comments.md` | should_fix | readability | 包装层的文档注释要与 native 接口一致 |
| `objc-assert-nonnull-parameters.md` | should_fix | correctness | 非空参数要断言 |
| `objc-block-parameter-handler-naming.md` | should_fix | readability | block 参数命名以 `handler` 收尾 |
| `objc-group-optional-protocol-methods-at-bottom.md` | should_fix | readability | `@optional` 方法统一放 protocol 末尾 |
| `objc-omit-nullability-in-implementation-files.md` | should_fix | readability | `.m/.mm` 里不重复写 nullability |
| `objc-preallocate-nsmutablearray-capacity.md` | nit | readability | `NSMutableArray` 预分配容量 |
| `place-public-android-sdk-classes-under-api.md` | should_fix | readability | 见 4.5(a) |
| `separate-objc-import-and-include-directives.md` | should_fix | readability | `#import` 与 `#include` 分组分开 |

### 4.6 仓库自带的 AI / 规则体系（本仓特色）

这是本仓最值得抄的一套东西：**它让 AI 改 WebRTC 代码时有据可依，而不是瞎改**。

#### (a) `agents/`

`agents/README.md` 定义结构：`prompts/` 放 system prompt 与公共片段，`skills/` 放全员共享的 skill[agents/README.md:8-9](../../../webrtc/agents/README.md#L8-L9)。新增 skill 的方式是建目录 + `SKILL.md`（带 name/description frontmatter）[agents/README.md:17-19](../../../webrtc/agents/README.md#L17-L19)。

`prompts/` 只有三个文件，但**逐层 `@` 引用**：

- `common.minimal.md`（84 行）：与具体 agent 无关的通用指令。**关键约束**：不许在没有确定 out 目录与 target 前就开编[common.minimal.md:26-30](../../../webrtc/agents/prompts/common.minimal.md#L26-L30)；测试统一用 `tools/autotest.py`，且**不要预先 `autoninja`**（它自己会编）；收尾跑 `git cl format` + `git cl presubmit -u --force`[common.minimal.md:52-56](../../../webrtc/agents/prompts/common.minimal.md#L52-L56)。
- `common.md`（91 行）：首行 `@./common.minimal.md`，末尾 `@./knowledge_base.md`[common.md:91](../../../webrtc/agents/prompts/common.md#L91)。三条铁律：**建文件前必须先搜可复用文件**、**改之前必须读完整文件**（[common.md:15](../../../webrtc/agents/prompts/common.md#L15)）、**未经询问禁止任何可能删文件的操作**（含 `git clean`，[common.md:17](../../../webrtc/agents/prompts/common.md#L17)）。还有一条 8 步强制编辑工作流，第一步是「读每个核心文件全文并陈述理解」[common.md:28](../../../webrtc/agents/prompts/common.md#L28)。
- `knowledge_base.md`（56 行）：meta-prompt，核心原则是**不许凭通用知识回答**，必须先查 `docs/` 与 `g3doc/`[knowledge_base.md:9-12](../../../webrtc/agents/prompts/knowledge_base.md#L9-L12)。里面还内置了 "header not found" 的五步排查法。

10 个 skill（`agents/skills/*/SKILL.md`）：

| skill | 用途 |
| --- | --- |
| `pre-reviewer` | 综合预审（C++ 风格、并发安全、测试质量） |
| `api-compat-reviewer` | 专查 `api/` 头文件的向后不兼容改动 |
| `cl-description` | 起草 / 格式化 CL 描述 |
| `git-cl` | 与 Gerrit CL 交互（`git cl` 封装） |
| `include-cleaner` | 跑 WebRTC include-cleaner（IWYU 替代品）修头文件 |
| `gn-check-autofix` | 自动修 GN check 报的 include/deps 问题 |
| `hta-reviewer` | 按 Harald Alvestrand 的个人标准做评审 |
| `chromium-roll` | 处理 Chromium→WebRTC DEPS 自动滚动 |
| `webrtc-changelog` | 从 git log 生成 HTML changelog |
| `gtest-parallel` | 并行跑 gtest（含 `--gtest_filter`、`--timeout_per_test`、`-d` 日志目录） |

#### (b) `knowledge_base/`：63 条规则 + 路径自动匹配

`knowledge_base/` 下 **63** 条 `.md` 规则，按域分目录：`general/` 36、`sdk/` 10、`modules/` 8、`api/` 4、`net/` 2，`audio/`、`build-gn/`、`pc/` 各 1。

每条规则是固定格式，frontmatter 四字段 + 正文：

```
name: webrtc/sdk/place-public-android-sdk-classes-under-api
description: When declaring Android SDK Java classes ...
rubric: readability
severity: should_fix
```

见 [place-public-android-sdk-classes-under-api.md:2-5](../../../webrtc/knowledge_base/rules/sdk/place-public-android-sdk-classes-under-api.md#L2-L5)。`severity` 实测有 `blocking`、`should_fix`、`nit` 三档。正文结构是 **Rule → Why → Examples（Bad / Good）**，例子是可直接对照的真实代码片段。

**`COMMON_METADATA` —— 这套体系里最有意思的机制。** 主文件 246 行，加上 8 个按域拆分的同名文件，合计 **566** 行。它用**正则把规则映射到文件路径**：顶层节点是 `agentic_review {`[COMMON_METADATA:9](../../../webrtc/knowledge_base/COMMON_METADATA#L9)，每个 `capability_groups { }` 块内是多条 `path_expression`（匹配路径的正则）配一条或多条 `rules`（规则文件路径）。实测统计（主文件）：**38** 个 `capability_groups`、**78** 条 `path_expression`、**19** 条 `path_expression_exclusion`、**63** 条 `rules:` 引用（正好覆盖全部 63 条规则）。

两个真实块的形态：

```yaml
capability_groups {
  path_expression: "api/(?:.*/)?[^/]*\\.(?:h|hpp|java)"
  path_expression: "sdk/(?:.*/)?[^/]*\\.(?:h|hpp|java|m|mm)"
  rules: "knowledge_base/rules/api/annotate-deprecated-public-apis.md"
}
```

（[COMMON_METADATA:10-15](../../../webrtc/knowledge_base/COMMON_METADATA#L10-L15)：改 `api/`、`sdk/` 下的头或 Java 就自动带上「弃用要标注」。）另有 `sdk/android/(?:.*/)?[^/]*\.java` → `place-public-android-sdk-classes-under-api`（[COMMON_METADATA:230-233](../../../webrtc/knowledge_base/COMMON_METADATA#L230-L233)）。

`path_expression_exclusion` 用来排掉测试目录，例如 `.*test.*`、`test/.*`、`testing/.*`、`tests/.*`[COMMON_METADATA:24-27](../../../webrtc/knowledge_base/COMMON_METADATA#L24-L27) 与 `[^/]*Test\.java`[rules/sdk/COMMON_METADATA:12](../../../webrtc/knowledge_base/rules/sdk/COMMON_METADATA#L12)。

> **未确认**：`agentic_review` / `capability_groups` 是一种**自定义文本格式**（不是标准 YAML，也不是 protobuf）。我在全仓（排除 `third_party/`）grep 过 `agentic_review`，除 `knowledge_base/` 自身外没有任何 `.py`/`.proto`/`.md` 引用它，因此**消费方是仓库外的 Google 内部工具，本仓内无法验证**。`PRESUBMIT.py` 的 `CheckSkillFiles`（[PRESUBMIT.py:914](../../../webrtc/PRESUBMIT.py#L914)）只覆盖 skill 文件，`knowledge_base` 本身没有 presubmit 检查。

#### (c) `GEMINI.md` 与 (d) `.agents/skills/`

`GEMINI.md` 只有 30 行，作用是把上下文聚合起来：`@agents/prompts/common.md @agents/README.md`[GEMINI.md:3](../../../webrtc/GEMINI.md#L3)，再声明 `depot_tools` 必须在 `PATH`，然后 `@` 进 5 篇 `g3doc`（`abseil-in-webrtc.md`、`how_to_write_documentation.md`、`implementation_basics.md`、`style-guide.md`、`testing.md`）。

`.agents/skills/` 里目前只有一个 `README.md`，它明确写着「除本 README 外全部默认被忽略」[.agents/skills/README.md:6](../../../webrtc/.agents/skills/README.md#L6)，可以放目录或软链。这是放**私有** skill 的地方 —— 共享的放 `agents/skills/`，私有的放这里，不会污染 CL。

### 4.7 代码质量门禁

| 文件 | 规模 | 作用 |
| --- | --- | --- |
| `PRESUBMIT.py` | **61816 字节 / 1532 行** | 全部 presubmit 检查 |
| `.clang-format` | 628 字节 | C++ 用 Chromium 风格、Java/ObjC 用 Google 风格 |
| `.clang-tidy` | 774 字节 | 只开 8 个 check |
| `.git-blame-ignore-revs` | 22 行 | 大型格式化 CL 的 hash 列表 |
| `codereview.settings` | 5 行 | Gerrit 地址与项目名 |
| `presubmit_test.py` | 341 行 | `PRESUBMIT.py` 自己的单测 |

`PRESUBMIT.py` 61 KB 到底查什么（挑重点）：

- **cpplint**：`CheckApprovedFilesLintClean()`[PRESUBMIT.py:282](../../../webrtc/PRESUBMIT.py#L282) 用最严的 verbosity 级别跑。跳过列表在 `CPPLINT_EXCEPTIONS`[PRESUBMIT.py:22-38](../../../webrtc/PRESUBMIT.py#L22-L38)（`modules/audio_*`、`rtc_base`、`sdk/objc`、`test`、`tools_webrtc` 等整目录豁免）。
- **被主动关掉的 lint 项**：`DISABLED_LINT_FILTERS`[PRESUBMIT.py:64-69](../../../webrtc/PRESUBMIT.py#L64-L69) 关掉 `-readability/todo`（因为 WebRTC 的 TODO 写的是 bug 链接而不是用户名）、`-runtime/references`、`-whitespace/operators`、`-build/c++11`。
- **license 头**：`CheckLicense` 配 `_LicenseHeader()` 正则[PRESUBMIT.py:911](../../../webrtc/PRESUBMIT.py#L911)，模板在 `license_template.txt`。
- **GN 相关**：`CheckGnChanges`[PRESUBMIT.py:612](../../../webrtc/PRESUBMIT.py#L612)、`CheckGnGen`[PRESUBMIT.py:638](../../../webrtc/PRESUBMIT.py#L638)、`CheckNoSourcesAbove`[PRESUBMIT.py:331](../../../webrtc/PRESUBMIT.py#L331)（禁止 `sources` 里的路径往上跑出目录）、`CheckPublicDepsIsNotUsed`[PRESUBMIT.py:565](../../../webrtc/PRESUBMIT.py#L565)、`CheckCheckIncludesIsNotUsed`[PRESUBMIT.py:589](../../../webrtc/PRESUBMIT.py#L589)，外加 canned 的 `CheckGNFormatted`（GN 格式检查，upload 阶段）。
- **api/DEPS 同步**：`CheckApiDepsFileIsUpToDate()`[PRESUBMIT.py:1077](../../../webrtc/PRESUBMIT.py#L1077) 要求 `api/DEPS` 的 `include_rules` 里每个顶层目录都有 deny 规则。
- **API 目录清单**：`NATIVE_API_DIRS`[PRESUBMIT.py:78-84](../../../webrtc/PRESUBMIT.py#L78-L84) 与 `LEGACY_API_DIRS`[PRESUBMIT.py:88-104](../../../webrtc/PRESUBMIT.py#L88-L104)；注释说明这份清单必须与 `native-api.md` 里的表格**保持一致**[PRESUBMIT.py:106-108](../../../webrtc/PRESUBMIT.py#L106-L108)。

阶段划分很关键：**upload 只跑** `CommonChecks` + `CheckGnGen` + GN 格式[PRESUBMIT.py:1289-1295](../../../webrtc/PRESUBMIT.py#L1289-L1295)；**commit 才跑** owner 检查、CL 描述、`Bug:` 字段、以及 tree-is-open[PRESUBMIT.py:1298-1315](../../../webrtc/PRESUBMIT.py#L1298-L1315)。

`.clang-tidy` 只开 8 项：`bugprone-argument-comment`、`llvm-namespace-comment`、`modernize-use-designated-initializers`、`modernize-use-override`、`modernize-use-std-numbers`、`readability-container-size-empty`、`readability-static-definition-in-anonymous-namespace`、`readability-redundant-smartptr-get`、`readability-redundant-declaration`[.clang-tidy:3-12](../../../webrtc/.clang-tidy#L3-L12)。注意 `.clang-format` 里 C++ 段有 `IncludeBlocks: Regroup`[.clang-format:24](../../../webrtc/.clang-format#L24) —— 这就是「头文件要自动分组排序」的来源。

### 4.8 文档体系：最值得读的 7 篇

`g3doc/` 有 **21** 篇 `.md`，`docs/` 有 **24** 篇，总目录是 `g3doc/sitemap.md`（63 行，树状链接）。

| 文档 | 为什么值得读 |
| --- | --- |
| `g3doc/sitemap.md` | **先读这篇**。全仓文档的唯一索引，按「贡献 / Public API / 实现 / 测试 / 实验」分区 |
| `g3doc/testing.md` | 测试写法的唯一权威：`rtc_cc_test`/`rtc_test_suite` 语义、gtest 包装头、`EXPECT_TRUE` 只用于 bool |
| `g3doc/style-guide.md` | C++ 风格基准；配套 `style-guide/h-cc-pairs.md` 讲 `.h/.cc` 成对 |
| `g3doc/implementation_basics.md` | 核心概念（线程、`scoped_refptr`、`Timestamp`）—— 注意线程模型已过时，见文末坑 5 |
| `g3doc/field-trials.md` | field trial 的 key 命名约定（`WebRTC-` 前缀）、`Enabled`/`Disabled` 语义、**必须有结束日期**的政策 |
| `g3doc/abseil-in-webrtc.md` | Abseil 使用边界；与 4.3 的 `explicit-deps` 规则配套 |
| `docs/native-code/development/README.md` | 官方构建步骤（`fetch` → `gclient sync` → `gn gen` → `autoninja`），含磁盘占用与 `--no-history` 说明 |
| `native-api.md` | **权威** API 目录清单，`PRESUBMIT.py` 的 `API_DIRS` 必须与它一致 |

补充：`test/pc/e2e/g3doc/` 下 3 篇（`index.md`、`architecture.md`、`default_video_quality_analyzer.md`）是 E2E 测试框架的一手材料。

---

## 5. 三个必答问题

### (1) 从零到跑起第一个单元测试，完整命令是什么？

```bash
# ---- A. 准备 depot_tools（必须，GEMINI.md 明确要求）----
export PATH="$HOME/ENV/depot_tools:$PATH"

# ---- B. 依赖下载（关键：solution 必须叫 src，路径不能经过 symlink）----
mkdir -p ~/SourceCode/webrtc_deps && cd ~/SourceCode/webrtc_deps
# 写最小 .gclient（内容见 4.2），再：
gclient sync --revision src@66bfea4895067dbfbbc4f3983158e6a79d68b9fe --nohooks -j8
# --nohooks 提速；之后若要 Siso/clang 工具链再补：gclient runhooks

# ---- C. 验证依赖真的就位（缺一个 gn gen 就挂）----
ls src/build/config/BUILDCONFIG.gn      # .gn:22 要求
ls src/buildtools/linux64/gn/gn          # gn 二进制在这
ls src/third_party/cpython3/host/bin/python3   # .gn:25 要求
ls src/third_party/jni_zero              # 被 include 最多的依赖

# ---- D. 生成 ----
cd src
gn gen out/Default --args='is_debug=true rtc_include_tests=true'

# ---- E. 编一个最小测试并跑 ----
autoninja -C out/Default pc:proxy_unittest_bin
./out/Default/pc_proxy_unittest_bin
```

**为什么挑 `pc:proxy_unittest_bin`**：它是真实存在的 `rtc_cc_test("proxy_unittest")`[pc/BUILD.gn:4069](../../../webrtc/pc/BUILD.gn#L4069)，官方 `g3doc/testing.md` 也正好拿它当例子[g3doc/testing.md:16](../../../webrtc/g3doc/testing.md#L16)，且不依赖 `resources/` 里那些没下载的媒体文件。

**已实测部分**（✅ 全部通过）：`.gn` 引用的路径、`DEPS` 的 `src/...` 约定、
`gclient sync` 完成后的 `gn gen`（8211 targets）、`autoninja` 编译
（`api:scoped_refptr_unittest_bin`，1559 steps）、以及该测试二进制实际运行（5 tests PASSED）。
**未实测部分**：仅 Android / iOS 交叉构建（`src/ios` 仍缺失）。

### (2) 只要 H.264 + Opus + DataChannel，哪些 gn args 该关？

先明确一条**容易踩的坑**：H.264 在 standalone 构建下**不是**直接开 `rtc_use_h264` 就行。它的默认值是 `proprietary_codecs && !is_android && !is_ios && !(is_win && !is_clang)`（[webrtc.gni:173-174](../../../webrtc/webrtc.gni#L173-L174)）。而 `proprietary_codecs` 的默认值是 `is_chrome_branded || is_castos || is_cast_android || is_chrome_for_testing_branded`[build/config/features.gni:31-32](../../../webrtc/build/config/features.gni#L31-L32)，**standalone 下为 `false`**。所以必须显式把 `proprietary_codecs` 设为 `true`，`rtc_use_h264` 才会跟着变真。同时注意 `webrtc.gni` 注释的额外要求：FFmpeg 必须带 H.264 支持，否则编译能过但 `H264DecoderImpl` 初始化失败（[webrtc.gni:158-166](../../../webrtc/webrtc.gni#L158-L166)）。

```gn
# out/slim/args.gn
is_debug = false              # 体积第一杀手
symbol_level = 0              # 去掉调试符号
is_component_build = false    # 只能 false（webrtc.gni:16-28 硬断言）
target_os = "linux"
use_siso = false              # 没有 .sisoenv 时强制 Ninja，避免踩空

# ---- 要保留的能力（Opus/SCTP/SSL/SRTP 默认已是 true，列出以示勿关）----
proprietary_codecs = true     # 关键！否则 rtc_use_h264 仍是 false
rtc_use_h264 = true           # webrtc.gni:173-174
rtc_build_opus = true         # webrtc.gni:279
rtc_enable_sctp = true        # webrtc.gni:272，DataChannel 靠它
rtc_build_ssl = true          # webrtc.gni:280，DTLS 必需
rtc_build_libsrtp = true      # webrtc.gni:276，SRTP 必需

# ---- 关掉以减小体积 ----
rtc_build_examples = false    # webrtc.gni:119
rtc_build_tools = false       # webrtc.gni:122
rtc_include_tests = false     # webrtc.gni:299
rtc_use_h265 = false          # webrtc.gni:184，不该被 proprietary_codecs 带开
rtc_build_libvpx = false      # webrtc.gni:277，不要 VP8/VP9
rtc_libvpx_build_vp9 = false  # webrtc.gni:278
enable_libaom = false         # .gn:75 默认值，AV1 不需要
rtc_use_x11 = false           # webrtc.gni:125
rtc_use_pipewire = false      # webrtc.gni:131
rtc_include_pulse_audio = false             # webrtc.gni:283
rtc_include_internal_audio_device = false    # webrtc.gni:287
rtc_enable_protobuf = false   # webrtc.gni:269，只影响 event log 录制
rtc_exclude_audio_processing_module = true   # webrtc.gni:116，不要 APM
```

**注意 `rtc_use_h265` 的连带效应**：它是 `proprietary_codecs`（standalone 分支，[webrtc.gni:184](../../../webrtc/webrtc.gni#L184)）推出来的，所以 `proprietary_codecs = true` 会**顺带打开 H.265**。明确写 `rtc_use_h265 = false` 才能只留 H.264。

**注意 `rtc_enable_protobuf` 的双重作用**：它不仅影响是否 `import("//third_party/protobuf/proto_library.gni")`[BUILD.gn:33](../../../webrtc/BUILD.gn#L33)，还会改编译宏（`WEBRTC_ENABLE_PROTOBUF=1/0`，[BUILD.gn:336-340](../../../webrtc/BUILD.gn#L336-L340)）——**属于编译期分支，不是 field trial**，关掉后 event log 的 protobuf 格式不可用但 RTP/DC 链路无影响。

### (3) `knowledge_base` 规则怎么让我改代码时自动用上？

分三步，全部基于仓库内已存在的机制：

**第一步：把规则装进 agent 的上下文。** 入口是 `GEMINI.md`，它 `@` 了 `agents/prompts/common.md`[GEMINI.md:3](../../../webrtc/GEMINI.md#L3)，而 `common.md` 末尾又 `@./knowledge_base.md`[common.md:91](../../../webrtc/agents/prompts/common.md#L91)。用 Gemini CLI 时这套是自动的；用别的 agent 时，把 `GEMINI.md` + `agents/prompts/common.md` 作为 system prompt 喂进去，并保留 `@` 展开语义（否则链式引用断了）。

**第二步：按你改的文件路径，挑出对应规则。** 这就是 `COMMON_METADATA` 的用途 —— 它把「文件路径正则」映射到「规则文件」，无需你人工记忆。实操：

```bash
# 假设你要改 sdk/android/api/org/webrtc/PeerConnection.java
grep -n "sdk/android" knowledge_base/COMMON_METADATA
# → 命中 :231-232 → 装 place-public-android-sdk-classes-under-api.md
# 再叠加 :49-61 那个「所有 .cc/.cpp/.h/.hpp/.mm 通用」的 11 条 general 规则
```

需要注意两处：`COMMON_METADATA` 是**整文件**（246 行主 + 8 个域文件合计 566 行），以及**同一路径可能命中多个 `capability_groups`，规则要取并集**（例如改 `api/*.h` 会同时命中「弃用标注」与「默认接口方法断言」）。

**第三步：用 skill 做闭环校验，并在提交前跑 presubmit。**

```bash
# 改完 C++ 头文件后
# skill: include-cleaner  → 修 include
# skill: gn-check-autofix → 修 BUILD.gn 的 deps
# skill: pre-reviewer     → 综合自查（风格/并发/测试）
# 最后
git cl format && git cl presubmit -u --force
```

**关键提醒**：`knowledge_base` 规则本身**没有 presubmit 强制**（我 grep 过，`PRESUBMIT.py` 里没有引用 `knowledge_base`），它们是**给 AI 的软约束**；真正硬的只有 `PRESUBMIT.py` 里那些检查。而 `severity: blocking` 的规则（如 `explicit-deps-for-included-headers-in-build-gn`）虽然标记为 blocking，实际拦截你的是 `gn check`，不是 presubmit。

---

## 6. handoff

**接这篇之前你应该已经知道**：仓库是 shallow clone，`third_party/` 与 `build/` 需 `gclient sync` 补齐；`gn gen` 依赖 `build/config/BUILDCONFIG.gn` 与 `buildtools/linux64/gn`。

**给下一位的输入**：

- 若你要继续验证构建，先等后台 `gclient sync --revision src@66bfea... --nohooks -j8` 结束，然后按 5.(1) 的 C 步逐个 `ls` 校验。**不要用 `gclient sync` 的默认 revision**，否则 `DEPS` 拉到的 `build/` 版本可能与源码不匹配、导致本文行号失效。
- 若你要读 SDK 相关代码，`sdk/android/api/org/webrtc/*.java` 是公开面，`sdk/android/src/jni/` 是 JNI 实现，对照看最省力。
- 若你要给 AI 配上下文，`agents/prompts/common.md` + `knowledge_base/COMMON_METADATA` 是必须项，`agents/skills/*/SKILL.md` 按任务挑 1–2 个即可（`pre-reviewer` 的 SKILL.md 有 11488 字节，全装会占掉大量上下文）。

**已知缺口（本文未覆盖 / 未能验证）**：

1. `COMMON_METADATA` 的消费方（`agentic_review` 格式的解析器）**不在本仓**，无法验证其行为。
2. Android / iOS 的完整构建（`gn gen --args='target_os="android"'`、Xcode framework 打包）未实测，依赖 `src/ios`、`src/third_party/android_*` 落地。
3. `docs/native-code/development/README.md` 提到的 `fetch webrtc` 与 `tools/autotest.py` 在本仓当前 `tools/` 缺失状态下未验证。

---

## 7. 读源码时的坑

**坑 1：`use_siso = true` 不等于「一定跑 Siso」。** 三个地方各自算了一遍，结论可能不一致：`.gn:107` 给项目默认 `true`；`//build/toolchain/siso.gni:11-14` 又要求 `.sisoenv` 存在**且** `build_with_chromium` 为真（本仓为 `false`），所以它内部算出 `use_siso_default = false`；`autoninja.py` 的 `_get_use_siso_default()` 是第三套逻辑（正则读 `.gn`）。加上 `DEPS:1152` 的 `configure_siso` hook 被 `--nohooks` 跳过后 `.sisoenv` 根本不存在 —— 实际会回退 Ninja。**要确定性就显式传 `use_siso = false`**。

**坑 2：`rtc_source_set` 不产生产物，且不许含 `.cc`。** 它只是 `source_set` + 头文件传递。塞 `.cc` 会撞上 [webrtc.gni:651-652](../../../webrtc/webrtc.gni#L651-L652) 的断言。反过来，如果你写了个 `rtc_library` 却发现链接时符号丢失，要看它是否被判定成 `source_set`（`testonly = true` 或纯头文件时，[webrtc.gni:871-873](../../../webrtc/webrtc.gni#L871-L873)）——`source_set` 的目标文件**全部**进二进制，而 `static_library` 允许链接器丢弃未被引用的目标文件，这是「改了代码但行为没变」的经典成因。

**坑 3：`resources/` 里 421 个 `.sha1` 是哈希，不是数据。** 看到测试因 `resources/xxx.yuv` 打不开而 FAIL，先查 `find resources -type f ! -name '*.sha1'` —— 实测只有 7 个非 `.sha1` 文件（1 个 `.gitignore`、2 个 `BUILD.gn`、4 个 `README`/`READ.ME`）。真实数据要从 **Google 内部桶** `chrome-webrtc-resources` 拉，外部环境拿不到，`download_tools.py` 的 docstring 自己也这么说（[download_tools.py:12-14](../../../webrtc/tools_webrtc/download_tools.py#L12-L14)）。**这不是代码 bug。**

**坑 4：`rtc_use_h264 = true` 单独写没用。** 它的 standalone 默认值是 `proprietary_codecs && !is_android && !is_ios && ...`[webrtc.gni:173-174](../../../webrtc/webrtc.gni#L173-L174)，而 `proprietary_codecs` 默认 `false`（[features.gni:31-32](../../../webrtc/build/config/features.gni#L31-L32)）。传 `args` 时 GN 的 `declare_args` 语义是「后写覆盖前值」，但你写 `rtc_use_h264 = true` 只是覆盖了**结果**，`proprietary_codecs` 仍是 `false`；一旦某处代码依赖 `proprietary_codecs` 而非 `rtc_use_h264`（例如 FFmpeg branding 相关分支），行为就不一致。**两个都写。** 同理 `proprietary_codecs = true` 会顺带打开 `rtc_use_h265`（[webrtc.gni:184](../../../webrtc/webrtc.gni#L184)），要显式关掉。

**坑 5：`g3doc/implementation_basics.md` 与 `api/g3doc/threading_design.md` 的线程模型已经过时。** 本 commit 里 worker thread 已被删除 —— `PeerConnectionFactoryDependencies` 只剩 `network_thread` 与 `signaling_thread`（`api/peer_connection_interface.h:1471-1477`），并有 `WEBRTC_REMOVED_WORKER_THREAD` 宏标记（同文件 `:1457`）。老文档里带三个线程的描述不要照抄。（本条据其他 agent 已核实的结论转述，**本文未独立复验**这两处行号。）

**坑 6：`is_component_build` 是硬断言，不是「被忽略」。** `.gn:62` 的注释写「this setting will be ignored」，但实际 `webrtc.gni:16-28` 会 `assert(!is_component_build)` **直接失败**。注释描述的是「即使你覆盖了也没用」，不是「程序会帮你改掉」。同理 `.gn:62` 与 `webrtc.gni:16` 各写了一遍，别只改一处。

**坑 7：`PRESUBMIT.py` 的 upload 与 commit 检查集不同。** 本地 `git cl presubmit -u` 只跑 `CommonChecks` + `CheckGnGen` + GN 格式（[PRESUBMIT.py:1289-1295](../../../webrtc/PRESUBMIT.py#L1289-L1295)），**不查** `Bug:` 字段、owner、CL 描述。所以本地全绿也可能在 commit 阶段被挡。要一次跑完，用 `git cl presubmit`（不带 `-u`）。
