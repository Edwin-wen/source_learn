---
doc_id: 12-build-test
title: 构建开关（feature / cfg）与本仓库的测试与发布机器
owner: build-test
status: done
confidence: medium
generated_at: 2026-12-14
---

# 构建开关与本仓库的测试与发布机器

## 一句话定位

本文只回答一个问题：**「这段源码在当前 feature + target + 环境变量的组合下，到底有没有被编译进去」**，
以及围绕这条主线，本仓库用哪些测试层与 CI 任务去证明它。不讲任何业务逻辑。
全部结论来自静态阅读（仓库无 `target/`，本机无 cargo/rustc，**未编译未运行**），行号已逐条 `sed -n` 核对。

## 主决策图

只有 `target_os` / `windows` 是 rustc 内建；`desktop` / `mobile` / `dev` 是 **build 脚本注入**的。

```mermaid
flowchart TD
    A["一段被 #[cfg(...)] 包住的代码"] --> B{"谓词是什么?"}
    B -->|'feature = xxx'| C{"是 default 之一?"}
    C -->|是| C2["wry / compression / common-controls-v6<br/>dynamic-acl / x11 / dbus<br/>不写 --no-default-features 就在"]
    C -->|否| C3["tray-icon / devtools / isolation / protocol-asset<br/>image-ico / image-png / specta / url-pattern<br/>必须显式 enable"]
    C3 --> C4{"右侧前缀形态?"}
    C4 -->|'dep:xxx'| C5["直接激活 optional 依赖"]
    C4 -->|'pkg?/feat'| C6["转发下游同名 feature<br/>但不激活该依赖"]
    B -->|'desktop / mobile / dev'| D["都不是 cargo 内建 cfg<br/>由 tauri-build 的 cfg_alias() 注入<br/>desktop = !(target_os 是 ios/android)<br/>dev = DEP_TAURI_DEV"]
    B -->|'target_os / windows'| E["rustc 内建<br/>由 --target 决定，与 feature 正交"]
    B -->|'test'| F{"cfg(test) 还是 feature = test"}
    F -->|'cfg(test)'| F1["只在 cargo test 编的那份 lib 里"]
    F -->|'feature = test'| F2["test 模块对下游库也可见"]
```

## 关键配置表

### 表 1 · `crates/tauri` 的 31 个 feature

`features` 段起于 [Cargo.toml:184](../../../tauri/crates/tauri/Cargo.toml#L184)，到 `[[example]]` 之前的
[Cargo.toml:235](../../../tauri/crates/tauri/Cargo.toml#L235) 结束，共 **31 行 `name = [...]`**（脚本逐行正则统计）。

| 组 | feature（默认 ✅/❌） | 实际作用点 |
|---|---|---|
| 运行时 | `wry` ✅ | [Cargo.toml:205](../../../tauri/crates/tauri/Cargo.toml#L205) 一次拉入 `webview2-com`、`webkit2gtk`、`tauri-runtime-wry` |
| 平台 | `x11` ✅ / `dbus` ✅ | [Cargo.toml:194](../../../tauri/crates/tauri/Cargo.toml#L194)、[Cargo.toml:195](../../../tauri/crates/tauri/Cargo.toml#L195) 仅转发 `tauri-runtime-wry?/xxx` |
| 平台 | `common-controls-v6` ✅ | [Cargo.toml:196-200](../../../tauri/crates/tauri/Cargo.toml#L196-L200) 转发 `tray-icon?`、`muda`、`tauri-runtime-wry?` |
| 功能 | `tray-icon` ❌ | [Cargo.toml:201](../../../tauri/crates/tauri/Cargo.toml#L201) `dep:tray-icon` |
| 功能 | `devtools` ❌ / `isolation` ❌ | [Cargo.toml:217](../../../tauri/crates/tauri/Cargo.toml#L217)、[Cargo.toml:211](../../../tauri/crates/tauri/Cargo.toml#L211)（isolation 三路：utils / macros / `uuid`） |
| 功能 | `protocol-asset` ❌ | [Cargo.toml:227](../../../tauri/crates/tauri/Cargo.toml#L227) 裸名，激活 optional `http-range` |
| 配置格式 | `config-json5` ❌ / `config-toml` ❌ | [Cargo.toml:228](../../../tauri/crates/tauri/Cargo.toml#L228)、[Cargo.toml:229](../../../tauri/crates/tauri/Cargo.toml#L229) 只转发 `tauri-macros` |
| 图像 | `image-ico` ❌ / `image-png` ❌ | [Cargo.toml:230](../../../tauri/crates/tauri/Cargo.toml#L230)、[Cargo.toml:231](../../../tauri/crates/tauri/Cargo.toml#L231) |
| 其它 | `specta` ❌ / `url-pattern` ❌ / `tracing` ❌ | [Cargo.toml:234](../../../tauri/crates/tauri/Cargo.toml#L234)、[Cargo.toml:235](../../../tauri/crates/tauri/Cargo.toml#L235)、[Cargo.toml:202](../../../tauri/crates/tauri/Cargo.toml#L202) |
| 其它 | `unstable` ❌ / `custom-protocol` ❌ | [Cargo.toml:193](../../../tauri/crates/tauri/Cargo.toml#L193)、[Cargo.toml:212](../../../tauri/crates/tauri/Cargo.toml#L212) 纯转发 |
| 其它 | `compression` ✅ / `dynamic-acl` ✅ / `test` ❌ | [Cargo.toml:204](../../../tauri/crates/tauri/Cargo.toml#L204)、[Cargo.toml:233](../../../tauri/crates/tauri/Cargo.toml#L233)、[Cargo.toml:203](../../../tauri/crates/tauri/Cargo.toml#L203) —— 后两者是**空列表**的纯开关 |
| 其它 | `webview-data-url` ❌ / `macos-proxy` ❌ / `macos-private-api` ❌ | [Cargo.toml:226](../../../tauri/crates/tauri/Cargo.toml#L226)、[Cargo.toml:232](../../../tauri/crates/tauri/Cargo.toml#L232)、[Cargo.toml:222-225](../../../tauri/crates/tauri/Cargo.toml#L222-L225) |
| 其它 | `process-relaunch-dangerous-allow-symlink-macos` ❌ | [Cargo.toml:218-220](../../../tauri/crates/tauri/Cargo.toml#L218-L220) |
| TLS | `native-tls` / `-vendored` / `rustls-tls` ❌ | 转发 `reqwest`（mobile 依赖段） |
| 空壳/衍生 | `objc-exception` ❌ / `linux-libxdo` ❌ / `linux-ksni` ❌ | [Cargo.toml:207](../../../tauri/crates/tauri/Cargo.toml#L207)、[Cargo.toml:209](../../../tauri/crates/tauri/Cargo.toml#L209) 为 `= []` 且注释写明 wry 已无此 feature；[Cargo.toml:210](../../../tauri/crates/tauri/Cargo.toml#L210) 依赖 `tray-icon?` |

`default` 是 **6 个**：`wry`(186)、`compression`(187)、`common-controls-v6`(188)、`dynamic-acl`(189)、
`x11`(190)、`dbus`(191)，见 [Cargo.toml:185-192](../../../tauri/crates/tauri/Cargo.toml#L185-L192)。容易数成 7 个，
因为紧邻的 `unstable`（[Cargo.toml:193](../../../tauri/crates/tauri/Cargo.toml#L193)）视觉上属于同一段却**不在 default**。
另一坑：`[package.metadata.docs.rs]` 是另一份清单，开了 11 项且 `no-default-features = true`
（[Cargo.toml:15-29](../../../tauri/crates/tauri/Cargo.toml#L15-L29)、[Cargo.toml:16](../../../tauri/crates/tauri/Cargo.toml#L16)）——
**docs.rs 的 API 面 ≠ 默认构建的 API 面**。

### 表 2 · 三大类 cfg 的分布（`crates/tauri/src`，`grep -rF` 计数）

| 类别 | 语法 | 次数 | 判定依据 |
|---|---|---|---|
| feature | `#[cfg(feature = "…")]` | 104（`feature = "` 共 282，余为 `cfg_attr(docsrs,…)`） | cargo 解析 |
| 别名 | `cfg(desktop)` 152 + `cfg(all(desktop…` 49 | 201 | **build 脚本注入** |
| 别名 | `cfg(mobile)` 19 + `cfg(any(mobile…` 1；`cfg(dev)` 10 | 30 | 同上 |
| 目标 | `cfg(target_os…)` 218 + `cfg(windows)` 77 | 295 | rustc 内建 |

### 表 3 · 测试分层

| 层 | 位置 | 规模 | 要真窗口? |
|---|---|---|---|
| ① 单元 + MockRuntime | `crates/tauri/src/test/` | `mod.rs` 340 + `mock_runtime.rs` 1449 = **1789 行** | 否 |
| ② 集成 crate | `crates/tests/{restart,acl}` | 两个 workspace 成员 | acl 否 / restart 是 |
| ③ WebDriver e2e | `packages/api-e2e` | 细节归 11 | 是 |
| ④ 示例 | `examples/` 13 目录 | 10 个 `[[example]]` + 3 个独立 crate | 视示例 |

### 表 4 · 24 个 workflow 分组（`ls .github/workflows | wc -l` = 24）

| 组 | 数 | 文件 |
|---|---|---|
| lint / 静态检查 | 6 | `fmt`、`lint-js`、`lint-rust`、`check-license-header`、`check-generated-files`、`check-change-tags` |
| test | 9 | `test-core`、`test-bundler`、`test-cli-js`、`test-cli-rs`、`test-cli-xcode-script`、`test-android`、`test-api-e2e`、`test-api-e2e-mobile`、`bench` |
| publish / release | 6 | `publish-cli-js`、`publish-cli-rs`、`covector-version-or-publish`、`covector-status`、`covector-comment-on-fork`、`deploy-schema-worker` |
| audit | 2 | `audit`、`supply-chain` |
| 其它 | 1 | `docker`（仅 `workflow_dispatch`） |

## 逐步走查

### 1. 先定位 feature 声明，并读懂右侧的四种前缀形态

[Cargo.toml:184](../../../tauri/crates/tauri/Cargo.toml#L184)–235 能回答 90% 的问题。右侧四种形态语义完全不同：
`"dep:xxx"`（[Cargo.toml:201](../../../tauri/crates/tauri/Cargo.toml#L201)）显式激活 optional 依赖并**阻止**隐式 feature 生成；
`"pkg/feat"` 转发下游同名 feature **同时**激活该依赖；`"pkg?/feat"` 转发但**不**激活依赖，只在该依赖已被别的
feature 打开时生效；裸名（[Cargo.toml:227](../../../tauri/crates/tauri/Cargo.toml#L227) 的 `"http-range"`、
[Cargo.toml:205](../../../tauri/crates/tauri/Cargo.toml#L205) 的 `"webview2-com"`）是老语法，等价 `dep:`，
且依赖名会隐式成为同名 feature。

### 2. workspace 层面的传播与 `?` 的真实含义

`tauri` → `tauri-runtime-wry` 是 optional 依赖（[Cargo.toml:56](../../../tauri/crates/tauri/Cargo.toml#L56)），而
workspace 统一声明时**关掉了它的默认 feature**（[Cargo.toml:51](../../../tauri/Cargo.toml#L51)），尽管该 crate
自己的默认值是 `default = ["x11", "dbus"]`（[Cargo.toml:62](../../../tauri/crates/tauri-runtime-wry/Cargo.toml#L62)）。
结论：**`x11`/`dbus` 最终由 `tauri` 自己的同名 feature 决定**，靠 `tauri-runtime-wry?/x11`
（[Cargo.toml:194](../../../tauri/crates/tauri/Cargo.toml#L194)）传下去。`?` 意味着：若 `--no-default-features`
且不开 `wry`，该依赖根本不编译，这条转发是**空操作且不报错**——这正是「feature 名打错却静默通过」的来源。

### 3. `unstable` 改的是可见性，不是功能

`tauri` 侧只转发（[Cargo.toml:193](../../../tauri/crates/tauri/Cargo.toml#L193)），真正决定 API 面的是宏 `unstable_struct!`：
`window/mod.rs` 在 [mod.rs:106-116](../../../tauri/crates/tauri/src/window/mod.rs#L106-L116) 用
`#[cfg(feature = "unstable")] … pub`（[mod.rs:108](../../../tauri/crates/tauri/src/window/mod.rs#L108)）vs
`#[cfg(not(feature = "unstable"))] … pub(crate)`（[mod.rs:113](../../../tauri/crates/tauri/src/window/mod.rs#L113)）；
`webview/mod.rs` 在 [mod.rs:261-271](../../../tauri/crates/tauri/src/webview/mod.rs#L261-L271) 用更宽的
`#[cfg(any(test, feature = "unstable"))]`（[mod.rs:263](../../../tauri/crates/tauri/src/webview/mod.rs#L263)）——
**跑测试时 `WebviewBuilder` 自动是 `pub`**。struct **两种情况下都被编译**，只差 `pub`/`pub(crate)`：
所以关掉 `unstable` 时 `cargo build` 正常，只有下游 `use tauri::WebviewBuilder` 才报 private；配套是
`#[cfg_attr(not(feature = "unstable"), allow(dead_code))]`（[mod.rs:146](../../../tauri/crates/tauri/src/window/mod.rs#L146)）。
但**不能一概而论**：重导出 [lib.rs:246-248](../../../tauri/crates/tauri/src/lib.rs#L246-L248)、`Manager` 的
`get_window`/`windows`（[lib.rs:570-596](../../../tauri/crates/tauri/src/lib.rs#L570-L596)）、
`Window::builder`（[mod.rs:1166](../../../tauri/crates/tauri/src/window/mod.rs#L1166)）是真的删代码。

### 4. `desktop` / `mobile` / `dev` 的定义入口

**都不是 cargo 内建 cfg。** 唯一定义是 `fn cfg_alias` ——
[lib.rs:302-309](../../../tauri/crates/tauri-build/src/lib.rs#L302-L309)：先发
`cargo:rustc-check-cfg=cfg({alias})`（[lib.rs:305](../../../tauri/crates/tauri-build/src/lib.rs#L305)），再按布尔值发
`cargo:rustc-cfg={alias}`（[lib.rs:307](../../../tauri/crates/tauri-build/src/lib.rs#L307)）。调用点全在
`try_build()`（[lib.rs:665](../../../tauri/crates/tauri-build/src/lib.rs#L665)）：
`desktop`=[lib.rs:672](../../../tauri/crates/tauri-build/src/lib.rs#L672)、
`mobile`=[lib.rs:673](../../../tauri/crates/tauri-build/src/lib.rs#L673)，两者判据都是
[lib.rs:671](../../../tauri/crates/tauri-build/src/lib.rs#L671) 的 `mobile`（`target_os` 是 `ios`/`android`）；
`dev`=[lib.rs:727](../../../tauri/crates/tauri-build/src/lib.rs#L727)，读 `is_dev()`
（[lib.rs:619-623](../../../tauri/crates/tauri-build/src/lib.rs#L619-L623)）→ `DEP_TAURI_DEV`
（[lib.rs:620](../../../tauri/crates/tauri-build/src/lib.rs#L620)）。该变量由 `tauri` 的 build 脚本用
`cargo:dev={dev}` 广播（[build.rs:265](../../../tauri/crates/tauri/build.rs#L265)），所以**只有依赖了会发这条
指令的 `tauri` 版本**，`is_dev()` 才不 panic。

### 5. `tauri` 自己也注入了一份同名别名

最易读漏处：`crates/tauri/build.rs` 有功能重复的实现。`has_feature()` 在
[build.rs:240-247](../../../tauri/crates/tauri/build.rs#L240-L247)（读 `CARGO_FEATURE_<SHOUTY_SNAKE>`），
`alias()` 在 [build.rs:251-256](../../../tauri/crates/tauri/build.rs#L251-L256)，`main()` 在
[build.rs:258](../../../tauri/crates/tauri/build.rs#L258)：`custom_protocol`/`dev` 在
[build.rs:260-263](../../../tauri/crates/tauri/build.rs#L260-L263) 并反向广播 `cargo:dev={dev}`
（[build.rs:265](../../../tauri/crates/tauri/build.rs#L265)），`desktop`/`mobile` 在
[build.rs:269-270](../../../tauri/crates/tauri/build.rs#L269-L270)。为什么两份？`build.rs` 属于 `tauri` crate，
`tauri-build` 的 `try_build()` 属于**下游 app**；workspace 内 `cargo test` 不走 app 的 `build.rs`，只有前者生效。
`desktop/mobile` 判据一致，但 `dev` 来源不同——前者用 `cfg!(feature = "custom-protocol")` 取反，后者用
`DEP_TAURI_DEV`，**二者不一致就会让 `#[cfg(dev)]` 互相矛盾**。还有第三份纯编译期版本：
[lib.rs:319-321](../../../tauri/crates/tauri/src/lib.rs#L319-L321)。

### 6. 三类 cfg 的典型读法

`feature` 控制整模块存在性（`protocol::asset` 见 [mod.rs:10](../../../tauri/crates/tauri/src/protocol/mod.rs#L10)，
`isolation` 见 [mod.rs:12](../../../tauri/crates/tauri/src/protocol/mod.rs#L12)）；`desktop`/`mobile` 控制跨平台
API 面（`menu` 仅桌面 [lib.rs:113-115](../../../tauri/crates/tauri/src/lib.rs#L113-L115)，`plugin::mobile`
[plugin.rs:33-34](../../../tauri/crates/tauri/src/plugin.rs#L33-L34)，`mobile_response` 是 `any(mobile, test)`
[plugin.rs:36-37](../../../tauri/crates/tauri/src/plugin.rs#L36-L37)）；`target_os`/`windows` 与 feature 正交
（`vibrancy` 二选一 [mod.rs:11-14](../../../tauri/crates/tauri/src/vibrancy/mod.rs#L11-L14)，`path` 两套
[mod.rs:20-23](../../../tauri/crates/tauri/src/path/mod.rs#L20-L23)）。反例要点：`devtools` 几乎不单独出现，
标准写法 `#[cfg(any(debug_assertions, feature = "devtools"))]`
（[mod.rs:2416](../../../tauri/crates/tauri/src/webview/mod.rs#L2416)、
[mock_runtime.rs:607](../../../tauri/crates/tauri/src/test/mock_runtime.rs#L607)）——
**debug 构建下即使 feature 关着，devtools API 也在**。

### 7. 【必答】`--no-default-features --features wry` 时哪些模块整体消失

该组合意味着 `compression`/`common-controls-v6`/`dynamic-acl`/`x11`/`dbus` **全关**，只留 `wry`；`desktop`
仍为真（由 target 派生），所以 `menu` 依然存在。

| 消失的模块/文件 | 证据锚点 | 规模 |
|---|---|---|
| `pub mod tray`（`tray/` 整目录） | [lib.rs:123-125](../../../tauri/crates/tauri/src/lib.rs#L123-L125) `cfg(all(desktop, feature = "tray-icon"))` | 915 行 |
| `manager::tray` | [mod.rs:40-41](../../../tauri/crates/tauri/src/manager/mod.rs#L40-L41) 同条件 | 89 行 |
| `ipc::capability_builder` | [mod.rs:27](../../../tauri/crates/tauri/src/ipc/mod.rs#L27) `cfg(feature = "dynamic-acl")` | 170 行 |
| `protocol::asset` | [mod.rs:10](../../../tauri/crates/tauri/src/protocol/mod.rs#L10) `cfg(feature = "protocol-asset")` | 330 行 |
| `protocol::isolation` | [mod.rs:12](../../../tauri/crates/tauri/src/protocol/mod.rs#L12) `cfg(feature = "isolation")` | 112 行 |
| `pub mod test`（非 `cargo test`） | [lib.rs:1113-1115](../../../tauri/crates/tauri/src/lib.rs#L1113-L1115) `cfg(any(test, feature = "test"))` | 340 行 |

前三行正对应 `tray-icon` 与 `dynamic-acl` 两个默认 feature——**默认构建时在，一 `--no-default-features` 就全没**。
除模块消失，还有**类型形状**变化：`Manager::add_capability` 整个 trait 方法消失
（[lib.rs:842-843](../../../tauri/crates/tauri/src/lib.rs#L842-L843)）、`Pattern::Isolation` variant 消失
（[pattern.rs:21-22](../../../tauri/crates/tauri/src/pattern.rs#L21-L22)）、`Error` 的 variant 消失
（[error.rs:75](../../../tauri/crates/tauri/src/error.rs#L75)、[error.rs:113](../../../tauri/crates/tauri/src/error.rs#L113)）、
`Image::from_bytes`/`from_path` 消失（[mod.rs:215](../../../tauri/crates/tauri/src/image/mod.rs#L215)、
[mod.rs:230](../../../tauri/crates/tauri/src/image/mod.rs#L230)）；`runtime_authority!` 宏**参数个数**也变了——
两参版 [authority.rs:77](../../../tauri/crates/tauri/src/ipc/authority.rs#L77) 的 cfg 是
`any(feature = "dynamic-acl", debug_assertions)`，一参版
[authority.rs:94](../../../tauri/crates/tauri/src/ipc/authority.rs#L94) 是它的否定，
于是 **release + no-default** 下 `generate_handler!` 展开的形式都会变。

### 8. 测试分层 ①：MockRuntime，不开窗口测 IPC

入口 `pub mod test`（[lib.rs:1113-1115](../../../tauri/crates/tauri/src/lib.rs#L1113-L1115)），两个开启条件：
`cfg(test)`（crate 内）或 `feature = "test"`（给下游）。仓库里唯一显式开它的是 api 示例的 dev-dependencies
（[Cargo.toml:48](../../../tauri/examples/api/src-tauri/Cargo.toml#L48)）。

`mock_context`（[mod.rs:109](../../../tauri/crates/tauri/src/test/mod.rs#L109)）手写全空 `Config`，含
`#[cfg(dev)] config_parent`（[mod.rs:147-148](../../../tauri/crates/tauri/src/test/mod.rs#L147-L148)）——该字面量
**在 `dev` 与 `!dev` 下字段数不同**；`mock_builder`（[mod.rs:167](../../../tauri/crates/tauri/src/test/mod.rs#L167)）
造 `Builder<MockRuntime>` 并把 `invoke_key` 设成固定 `INVOKE_KEY`
（[mod.rs:73](../../../tauri/crates/tauri/src/test/mod.rs#L73)）、填好 `invoke_initialization_script`
（[mod.rs:170-180](../../../tauri/crates/tauri/src/test/mod.rs#L170-L180)）；`mock_app`
（[mod.rs:186-188](../../../tauri/crates/tauri/src/test/mod.rs#L186-L188)）即
`mock_builder().build(mock_context(noop_assets()))`；`get_ipc_response`
（[mod.rs:298-315](../../../tauri/crates/tauri/src/test/mod.rs#L298-L315)）走 `webview.on_message(...)`
（[mod.rs:303](../../../tauri/crates/tauri/src/test/mod.rs#L303)）+ `sync_channel(1)` 把异步 responder 变同步
（[mod.rs:310](../../../tauri/crates/tauri/src/test/mod.rs#L310)）；`assert_ipc_response`
（[mod.rs:234](../../../tauri/crates/tauri/src/test/mod.rs#L234)）只是它 + `assert_eq`。

**边界（读代码得出，非运行验证）**：
① `invoke_key` 必须自己填对——`Webview::on_message` 先校验
（[mod.rs:2163](../../../tauri/crates/tauri/src/webview/mod.rs#L2163)），不匹配就 `return` 且**不调用 responder**，
于是 `get_ipc_response` 卡在 `rx.recv()`，表现为测试**挂住**而非失败。
② `MockRuntime::run` 是真循环（[mock_runtime.rs:1377](../../../tauri/crates/tauri/src/test/mock_runtime.rs#L1377)），
`#[cfg(test)]` 的 `run_app`（[mod.rs:317-339](../../../tauri/crates/tauri/src/test/mod.rs#L317-L339)）
必须另起线程延时 `close()`，否则不退出。
③ `open_devtools`/`close_devtools` 受 `any(debug_assertions, feature = "devtools")` 控制
（[mock_runtime.rs:607-615](../../../tauri/crates/tauri/src/test/mock_runtime.rs#L607-L615)），
release 且不开 `devtools` 时这几个 trait 方法与真 runtime 一起收窄。
④ `mock_context` 不读 `tauri.conf.json`，要读真配置得
`mock_builder().build(generate_context!("..."))`（[mod.rs:163](../../../tauri/crates/tauri/src/test/mod.rs#L163)）。

### 9. 测试分层 ②：两个集成测试 crate

都在 workspace 成员里（[Cargo.toml:22-23](../../../tauri/Cargo.toml#L22-L23)）。
`crates/tests/acl` 包名 `acl-tests`、`publish = false`（[Cargo.toml:11](../../../tauri/crates/tests/acl/Cargo.toml#L11)），
只有 dev-dependencies，测试在 `src/lib.rs` 的 `#[cfg(test)] mod tests`
（[lib.rs:5-6](../../../tauri/crates/tests/acl/src/lib.rs#L5-L6)），比 `fixtures/` 下的 `insta` 快照。
`crates/tests/restart`（[Cargo.toml:8-9](../../../tauri/crates/tests/restart/Cargo.toml#L8-L9)）的
`restart_symlinks`（[restart.rs:103-104](../../../tauri/crates/tests/restart/tests/restart.rs#L103-L104)）
把测试二进制自己复制/软链出去再执行；`build.rs` 是空的 `fn main() {}`。

**注意**：restart crate 在 24 个 workflow 里**找不到执行点**——
`grep -rn "crates/tests" .github/workflows/` 只命中 acl
（[test-core.yml:130](../../../tauri/.github/workflows/test-core.yml#L130)）；
`crates/tauri/tests/restart.rs` 则被 `#![cfg(target_os = "macos")]`
（[restart.rs:13](../../../tauri/crates/tauri/tests/restart.rs#L13)）整文件限定 macOS。

### 10. 测试分层 ③④：e2e 与 13 个示例

e2e 自述「driven against the examples/api app via WebdriverIO」
（[package.json:5](../../../tauri/packages/api-e2e/package.json#L5)），`e2e` = `wdio run ./wdio.conf.ts`
（[package.json:9](../../../tauri/packages/api-e2e/package.json#L9)），根入口 `pnpm test:api-e2e`
（[package.json:25](../../../tauri/package.json#L25)），CI 就这一行
（[test-api-e2e.yml:153](../../../tauri/.github/workflows/test-api-e2e.yml#L153)）；要一个带 `automation`
feature 的 api 示例（[Cargo.toml:52-53](../../../tauri/examples/api/src-tauri/Cargo.toml#L52-L53)）。细节归 11。

示例共 13 目录：**10 个**是 `crates/tauri/Cargo.toml` 注册的 `[[example]]`
（起点 [Cargo.toml:237](../../../tauri/crates/tauri/Cargo.toml#L237)），`api`/`file-associations`/`resources`
是带 `src-tauri/` 的独立 crate 且也在 workspace（[Cargo.toml:32-35](../../../tauri/Cargo.toml#L32-L35)）。
两个带 `required-features`：`multiwebview` 要 `unstable`（[Cargo.toml:252](../../../tauri/crates/tauri/Cargo.toml#L252)）、
`isolation` 要 `isolation`（[Cargo.toml:277](../../../tauri/crates/tauri/Cargo.toml#L277)）。
**「全功能手册」是 `examples/api`**：README 自称 main validation app / testbed
（[README.md:3](../../../tauri/examples/api/README.md#L3)），依赖一次开齐 `protocol-asset`、`image-ico`、
`image-png`、`isolation`、`macos-private-api`、`tray-icon`
（[Cargo.toml:37-44](../../../tauri/examples/api/src-tauri/Cargo.toml#L37-L44)），外加自有 `prod`/`automation`
（[Cargo.toml:50-53](../../../tauri/examples/api/src-tauri/Cargo.toml#L50-L53)）。

### 11. CI 核心：`test-core.yml` 的真实矩阵

矩阵只有**两个轴**：`platform`（5 项，[test-core.yml:42](../../../tauri/.github/workflows/test-core.yml#L42)）
× `features`（2 项，[test-core.yml:78-80](../../../tauri/.github/workflows/test-core.yml#L78-L80)）→ **10 个 job**。
**`command` 不是矩阵轴**，是每个 platform 条目里的字段：三个桌面平台 `command: 'test'`，
`aarch64-apple-ios` 与 `aarch64-linux-android` 是 `build`（后者带 `cargo: cross`），
见 [test-core.yml:43-77](../../../tauri/.github/workflows/test-core.yml#L43-L77)——「test 还是 build」由平台决定。

`--manifest-path` 出现 6 次、覆盖 5 个不同 manifest：`crates/tauri-utils/Cargo.toml`
（[test-core.yml:126](../../../tauri/.github/workflows/test-core.yml#L126)）、`crates/tests/acl/Cargo.toml`
（仅 all-features × 桌面，[test-core.yml:129-130](../../../tauri/.github/workflows/test-core.yml#L129-L130)）、
`crates/tauri/Cargo.toml`（**no-default 时降级为 `check`**，
[test-core.yml:133](../../../tauri/.github/workflows/test-core.yml#L133)）、`crates/tauri-runtime-wry/Cargo.toml`
（[test-core.yml:136](../../../tauri/.github/workflows/test-core.yml#L136)）、`crates/tauri`（`--examples`）+
`examples/api/src-tauri`（仅 all-features × 桌面，
[test-core.yml:139-142](../../../tauri/.github/workflows/test-core.yml#L139-L142)）。关键：no-default 组合
**从不跑 tauri 测试，只做类型检查**，examples 与 acl 两步直接跳过
（[test-core.yml:129](../../../tauri/.github/workflows/test-core.yml#L129)、
[test-core.yml:139](../../../tauri/.github/workflows/test-core.yml#L139)）。

### 12. 发布：covector 变更文件与 8 个标签

变更文件是 `.changes/*.md`，front-matter 写 `包名: bump:tag`（模板
[README.md:11-18](../../../tauri/.changes/README.md#L11-L18)，例子 [README.md:13](../../../tauri/.changes/README.md#L13)）；真实文件如
[codegen-out-dir-lock.md:1-4](../../../tauri/.changes/codegen-out-dir-lock.md#L1-L4) 同时列了 `tauri-codegen`
与 `tauri`；标签前缀语法见 [README.md:32](../../../tauri/.changes/README.md#L32)。
`changeTags` 在 [config.json:3-12](../../../tauri/.changes/config.json#L3-L12)，**8 个**：`feat`(4)、
`enhance`(5)、`bug`(6)、`perf`(7)、`changes`(8)、`sec`(9)、`deps`(10)、`breaking`(11)；
缺省 `changes`（[config.json:13](../../../tauri/.changes/config.json#L13)）。语义只有一个用途：
**发布时把条目分到 changelog 的不同小节**，不影响版本号——版本号只看 `major/minor/patch`。

标签被 CI 强制校验：[check-change-tags.yml:46](../../../tauri/.github/workflows/check-change-tags.yml#L46) 调
[check-change-tags.js:1](../../../tauri/.scripts/ci/check-change-tags.js#L1)，取 `Object.keys(changeTags)`
（[check-change-tags.js:20](../../../tauri/.scripts/ci/check-change-tags.js#L20)），逐包检查是否有 tag
（[check-change-tags.js:34](../../../tauri/.scripts/ci/check-change-tags.js#L34)）与是否合法（[check-change-tags.js:40](../../../tauri/.scripts/ci/check-change-tags.js#L40)）。
**但**脚本里有 `ignorePackages` 白名单（`tauri-macros`、`tauri-codegen`、`tauri-runtime`、`tauri-runtime-wry`、
`tauri-driver`），这 5 个包**允许不写 tag**。

### 13. `sync-cli-metadata.js` 与那份硬编码版本表

`crates/tauri-cli/metadata-v2.json` 是**硬编码版本表**
（[metadata-v2.json:1-9](../../../tauri/crates/tauri-cli/metadata-v2.json#L1-L9)），四个版本号 + `node` 引擎要求，
被 `include_str!` **编进二进制**，用于：① `tauri init` 渲染新项目 `Cargo.toml`——`init.rs:198` 读它，
在 `tauri_dependencies_data` 拼成 `{ version = "…" }`
（[init.rs:335](../../../tauri/crates/tauri-cli/src/init.rs#L335)）；② `tauri info` 报 JS CLI 版本
（[mod.rs:41](../../../tauri/crates/tauri-cli/src/info/mod.rs#L41)）；③ **JSON schema 的 `$id`**——
`crates/tauri-schema-generator/build.rs:44-45` 读 `metadata.tauri` 拼成 `https://schema.tauri.app/config/{tauri_ver}`。
因为它是普通 JSON、不在任何 crate 的 `version` 字段里，`cargo publish` 的 bump **不会碰它**，所以在
covector 的 `postversion` 钩子里手动同步：`tauri-plugin`（[config.json:182](../../../tauri/.changes/config.json#L182)）、
`tauri-build`（[config.json:188](../../../tauri/.changes/config.json#L188)）、
`tauri`（[config.json:201](../../../tauri/.changes/config.json#L201)）、
`@tauri-apps/cli`（[config.json:210](../../../tauri/.changes/config.json#L210)）。脚本本身：定位文件
（[sync-cli-metadata.js:18](../../../tauri/.scripts/ci/sync-cli-metadata.js#L18)）→ 读 JSON
（[sync-cli-metadata.js:60](../../../tauri/.scripts/ci/sync-cli-metadata.js#L60)）→ bump 映射成数组下标（`major→0`/`minor→1`/`patch→2`，
[sync-cli-metadata.js:22-39](../../../tauri/.scripts/ci/sync-cli-metadata.js#L22-L39)）→ 写回
（[sync-cli-metadata.js:72](../../../tauri/.scripts/ci/sync-cli-metadata.js#L72)）；`@tauri-apps/cli` 写 `cli.js` 这个 key
（[sync-cli-metadata.js:64-66](../../../tauri/.scripts/ci/sync-cli-metadata.js#L64-L66)），其余用包名当 key
（[sync-cli-metadata.js:68](../../../tauri/.scripts/ci/sync-cli-metadata.js#L68)）；注释直接承认是权宜之计
（[sync-cli-metadata.js:8-11](../../../tauri/.scripts/ci/sync-cli-metadata.js#L8-L11)）。

**漏同步的后果是硬性的**：schema 的 `$id` 会指向旧版本，`tauri init` 生成的新项目会钉到上一版
`tauri`/`tauri-build`。schema 侧有 CI 兜底：重新生成后
（[check-generated-files.yml:82](../../../tauri/.github/workflows/check-generated-files.yml#L82)）用 `has-diff.sh`
断言工作区干净（[check-generated-files.yml:85](../../../tauri/.github/workflows/check-generated-files.yml#L85)、
[has-diff.sh:7-8](../../../tauri/.scripts/ci/has-diff.sh#L7-L8)）。

### 14. 供应链：`supply-chain/` 与 `audits/` 是两件不同的事

`supply-chain/` 是 **cargo-vet** 配置目录：`config.toml` 声明版本 `0.9`
（[config.toml:4-5](../../../tauri/supply-chain/config.toml#L4-L5)）与 6 个外部审计源
（`bytecode-alliance` 起于 [config.toml:7-8](../../../tauri/supply-chain/config.toml#L7-L8)）；`audits.toml`
是**本仓库签发的信任条目**，145 条全是 `[[trusted.<crate>]]`（第一条
[audits.toml:6](../../../tauri/supply-chain/audits.toml#L6)），而 `[audits]` 段是空的
（[audits.toml:4](../../../tauri/supply-chain/audits.toml#L4)）——**没有一条是自己审的，全部 trust 上游**；
`imports.lock`（约 2983 行）是 6 个远程源的快照。`cargo vet --locked` 被**注释掉了**
（[supply-chain.yml:43-45](../../../tauri/.github/workflows/supply-chain.yml#L43-L45)），实际只跑
`cargo vet suggest`（[supply-chain.yml:48](../../../tauri/.github/workflows/supply-chain.yml#L48)）——**只出建议，不卡 CI**。
`audits/` 则是**两份第三方渗透测试 PDF**（`Radically_Open_Security-v1/-v2-report.pdf`），与 cargo-vet
无配置文件层面的关联，不能当作机器可校验的审计证据；仓库内 `grep` 不到任何脚本或 workflow 引用它们
（是否有外部文档站点链接：未确认）。第三条独立链路是 `cargo audit`（漏洞库比对）：`audit.yml` 与
covector 的 `prepublish`（[config.json:23-41](../../../tauri/.changes/config.json#L23-L41)）各跑一次，
忽略清单在 `.cargo/audit.toml`。

### 15. `[workspace.lints]` 的真实约束力

`[workspace.lints.clippy]` 起于 [Cargo.toml:87](../../../tauri/Cargo.toml#L87)，`collapsible_if = "allow"` 在
[Cargo.toml:89](../../../tauri/Cargo.toml#L89)；`[workspace.lints.cargo]` 在 [Cargo.toml:95](../../../tauri/Cargo.toml#L95)，
`unused_dependencies = "deny"` 在 [Cargo.toml:96](../../../tauri/Cargo.toml#L96)。生效前提是成员写
`[lints] workspace = true`（[Cargo.toml:279-280](../../../tauri/crates/tauri/Cargo.toml#L279-L280)）；逐个检查
24 个 manifest，**只有 `crates/tauri-schema-worker/Cargo.toml` 没有这一行**，即 `deny` 对它不生效。

`unused_dependencies` 是 cargo 的**实验性 lint**，需 nightly 或 `cargo-lints`；但 24 个 workflow 里
`grep` 不到 `cargo-lints`，也没有 `RUSTC_BOOTSTRAP`（唯一的 `-Z` 是 `bench.yml:86` 的 `-Zunstable-options`，
与 lint 无关）。结论：**这条 `deny` 在 CI 中实际不被检查**，是「本地或未来启用后立刻失败」的声明式约束。
反之 `collapsible_if = "allow"` 真实生效——`lint-rust.yml:89` 用 `--all-targets --all-features -- -D warnings`
全量 clippy，这条 allow 是唯一能压住新版 clippy 的地方。

### 16. 贡献约束

**commit 必须签名**：[CONTRIBUTING.md:32](../../../tauri/.github/CONTRIBUTING.md#L32)；发布机器人自己也遵守——
`create-pull-request` 带 `sign-commits: true`
（[covector-version-or-publish.yml:184](../../../tauri/.github/workflows/covector-version-or-publish.yml#L184)）。
**AI Tool Policy**：[CONTRIBUTING.md:108](../../../tauri/.github/CONTRIBUTING.md#L108) 整节，两条——LLM 产出必须
自审自测（[CONTRIBUTING.md:113](../../../tauri/.github/CONTRIBUTING.md#L113)）、禁止用 AI 回 review（翻译除外，[CONTRIBUTING.md:114](../../../tauri/.github/CONTRIBUTING.md#L114)）；
违规 PR 会被打 `ai-slop` 标签关闭（[CONTRIBUTING.md:116](../../../tauri/.github/CONTRIBUTING.md#L116)）。

## handoff：怎么验证「我读的代码确实在被编译」

交给 02 / 04 / 08 自查。只依赖 `grep`/`read`，不需编译。

1. **先问 feature 从哪来。** 任何 `#[cfg(feature = "x")]`，先查
   [Cargo.toml:184-235](../../../tauri/crates/tauri/Cargo.toml#L184-L235) 里 `x` 在不在
   `default`（[Cargo.toml:185-192](../../../tauri/crates/tauri/Cargo.toml#L185-L192)）。不在 → 默认构建下这段代码**不存在**，
   你看到的 API 很可能是 docs.rs 那份 11 个 feature 的。
2. **`?` 转发要追两层。** 见 `pkg?/feat` 就去 `pkg` 的 `Cargo.toml` 确认它有 `feat`，再确认 workspace
   有没有关掉 `pkg` 的 default（本仓库关了两处：[Cargo.toml:49](../../../tauri/Cargo.toml#L49)、[Cargo.toml:51](../../../tauri/Cargo.toml#L51)）。
3. **别名一律先找 build 脚本。** 唯一可信来源是
   [lib.rs:304](../../../tauri/crates/tauri-build/src/lib.rs#L304) 与调用点
   [lib.rs:672-673](../../../tauri/crates/tauri-build/src/lib.rs#L672-L673)、[lib.rs:727](../../../tauri/crates/tauri-build/src/lib.rs#L727)，
   以及 `tauri` 的独立副本 [build.rs:269-270](../../../tauri/crates/tauri/build.rs#L269-L270)。
4. **区分 `cfg` 与 `cfg_attr`。** `cfg_attr(docsrs, doc(cfg(…)))` 只影响文档，真正开关是紧邻的 `#[cfg(...)]`；
   本仓库两行几乎总是成对（[lib.rs:113-114](../../../tauri/crates/tauri/src/lib.rs#L113-L114)），极易看成两重条件。
5. **模块级与单项级分开查。** 模块级用「往回看三行内有没有 `cfg` 属性」扫；单项级则用
   `grep -rn 'cfg(feature = "x")'` 数命中。**命中数为 0 也是信息**：`compression`/`x11`/`dbus`/`common-controls-v6`
   在 `crates/tauri/src` 各 **0 处**，效果全在别的 crate。
6. **类型形状也算「被编译」。** 枚举 variant（[pattern.rs:21](../../../tauri/crates/tauri/src/pattern.rs#L21)）、
   trait 方法（[lib.rs:842](../../../tauri/crates/tauri/src/lib.rs#L842)）、宏参数个数
   （[authority.rs:77](../../../tauri/crates/tauri/src/ipc/authority.rs#L77) vs [authority.rs:94](../../../tauri/crates/tauri/src/ipc/authority.rs#L94)）都随 cfg 变。
7. **交叉验证两个自检测试。** 怀疑 feature 名写错时看
   [lib.rs:1179-1190](../../../tauri/crates/tauri/src/lib.rs#L1179-L1190) 的 `aliased_features_exist`（比对
   build 脚本写出的 `checked_features`，[build.rs:274-277](../../../tauri/crates/tauri/build.rs#L274-L277)）；
   [lib.rs:1167-1177](../../../tauri/crates/tauri/src/lib.rs#L1167-L1177) 强制每个 feature 都在 `lib.rs` 文档里出现——
   所以**新增 feature 必须同时写文档**。
8. **别忘了 `cfg(test)` 这一层。** `pub mod test` 的条件是
   [lib.rs:1113](../../../tauri/crates/tauri/src/lib.rs#L1113) 的 `any(test, feature = "test")`；下游用 mock
   必须在 dev-dependencies 里显式开 `test`（范例 [Cargo.toml:46-48](../../../tauri/examples/api/src-tauri/Cargo.toml#L46-L48)）。

## 读源码时的坑

1. **`default` 里 4 个 feature 在 `crates/tauri/src` 一处 `cfg` 都没有。**
   `compression`/`x11`/`dbus`/`common-controls-v6` 的 `grep -rn 'feature = "…"' crates/tauri/src` 命中各为 **0**
   （只有 `dynamic-acl` 有 15 处）。效果全在下游：`compression` →
   [Cargo.toml:84](../../../tauri/crates/tauri-utils/Cargo.toml#L84)、
   [Cargo.toml:27](../../../tauri/crates/tauri-macros/Cargo.toml#L27)、
   [Cargo.toml:37](../../../tauri/crates/tauri-codegen/Cargo.toml#L37)；`x11`/`dbus` →
   [Cargo.toml:64](../../../tauri/crates/tauri-runtime-wry/Cargo.toml#L64)、
   [Cargo.toml:73](../../../tauri/crates/tauri-runtime-wry/Cargo.toml#L73)。
   「在 tauri 源码里 grep 不到 = 这 feature 没用」是错的。
2. **`tray-icon` 不是默认 feature，`tray` 模块默认就不编译。**
   直觉上 tray 是核心功能，但 `default` 只到 `dbus`（[Cargo.toml:185-192](../../../tauri/crates/tauri/Cargo.toml#L185-L192)），
   `tray-icon` 是 [Cargo.toml:201](../../../tauri/crates/tauri/Cargo.toml#L201) 的独立项。默认构建下
   [lib.rs:123-125](../../../tauri/crates/tauri/src/lib.rs#L123-L125) 的 `pub mod tray` 整个 915 行不存在，
   `EventLoopMessage` 也少一个 variant（[lib.rs:269-271](../../../tauri/crates/tauri/src/lib.rs#L269-L271)）。
   开启它通常不靠 Cargo，而是 `tauri.conf.json` 里有 `trayIcon` 配置由 CLI 注入。
3. **`test-core.yml` 只有 2 个矩阵轴，`command` 是平台字段不是轴。**
   5 个平台条目各带 `command`（[test-core.yml:43-77](../../../tauri/.github/workflows/test-core.yml#L43-L77)），
   「iOS/Android 只 build、三个桌面 test」写死在平台定义里；`--no-default-features`/`--all-features`
   是正交值，合计 10 job。更隐蔽的是 no-default 下 tauri 那步降级成 `check`
   （[test-core.yml:133](../../../tauri/.github/workflows/test-core.yml#L133)）、examples 与 acl 直接跳过
   （[test-core.yml:129](../../../tauri/.github/workflows/test-core.yml#L129)、[test-core.yml:139](../../../tauri/.github/workflows/test-core.yml#L139)）：
   **`--no-default-features` 这条路径在全仓库没有任何运行时测试，只有编译检查**。
4. **`[target.'cfg(false)'.build-dependencies]` 是永不编译的依赖。**
   [Cargo.toml:169-171](../../../tauri/crates/tauri/Cargo.toml#L169-L171)，注释明说「never built，只为让 app
   解析到与 `tauri` 兼容的 `tauri-build` 版本」。它影响 `Cargo.lock` 与版本解析，但不在任何构建图里——
   在 `cargo tree` 里看到别以为它被编译了。
5. **`unstable` 是可见性开关，但它的转发目标是空 feature。**
   `tauri` 只发 `tauri-runtime-wry?/unstable`（[Cargo.toml:193](../../../tauri/crates/tauri/Cargo.toml#L193)），
   而 `tauri-runtime-wry` 的 `unstable = []`（[Cargo.toml:71](../../../tauri/crates/tauri-runtime-wry/Cargo.toml#L71)）
   是空列表。它在下游只用于少量**运行时早退**，如 `add_webview_container` 直接
   `if !cfg!(feature = "unstable") { return None; }`
   （[linux.rs:111-113](../../../tauri/crates/tauri-runtime-wry/src/window/linux.rs#L111-L113)）——
   这里用的是 `cfg!` 宏而不是 `#[cfg]`，**函数体永远编译，只是走不到**；两种写法对「是否参与编译」答案相反。
6. **`mock_context` 的字段随 `dev` 变化。**
   [mod.rs:147-148](../../../tauri/crates/tauri/src/test/mod.rs#L147-L148) 的 `#[cfg(dev)] config_parent`
   与 [lib.rs:362](../../../tauri/crates/tauri/src/lib.rs#L362) 的字段一一对应；`dev` 又来自 `DEP_TAURI_DEV`
   （[lib.rs:619-620](../../../tauri/crates/tauri-build/src/lib.rs#L619-L620)），即「是否开了 `custom-protocol`」。
   于是**同一份源码在 `cargo test` 与开了 `prod`（如 api 示例）的构建下结构体形状不同**，
   改字段必须同时改两处，而 CI 只跑前者。
