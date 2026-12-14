---
doc_id: 09-cli
title: Tauri CLI 的 dev 与 build 执行路径
owner: cli
status: done
confidence: high
generated_at: 2026-12-14
---

# Tauri CLI 的 dev 与 build 执行路径（09 · cli）

## 一、一句话定位

讲清 `tauri dev` 与 `tauri build` 从 clap 解析到 cargo 进程被拉起的完整路径：配置如何逐层叠加、
前端 dev server 从哪来、`tauri/custom-protocol` 谁在何时加、watcher 如何重启 app、产物路径如何算出。

**不讲**：移动端（10 号）、`tauri-bundler` 内部与打包器签名（10 号）、
`tauri-build`/`tauri-codegen` 的编译期生成细节（02 号，本文只引用结论）。

> **confidence = high**：阶段、调用关系、feature 注入逻辑均逐行读源码确认，锚点已机械校验
> （`plan/verify_anchors.py`：208/208 通过）。唯一降级项：本机 `cargo`/`rustc` 不在 PATH，
> **未实际编译运行**；凡涉"运行起来看到什么症状"均从代码路径推导，不做"实测表明"式断言。

---

## 二、主时序图

```mermaid
sequenceDiagram
    autonumber
    participant L as lib.rs
    participant D as dev::command
    participant S as dev::setup
    participant IF as AppInterface
    participant DS as builtin_dev_server
    participant CG as cargo
    participant W as run_dev_watcher

    L->>L: Cli::from_arg_matches → enum Commands
    L->>D: dev::command(options)  (lib.rs:279)
    D->>D: resolve_dirs() → Dirs{tauri, frontend}
    D->>D: get_config(target, --config 列表)
    Note over D: 基础 conf → 平台 conf → --config 叠加<br/>结果写入 TAURI_CONFIG
    D->>IF: AppInterface::new(...) → rewrite_manifest() 写回 Cargo.toml
    D->>S: setup(&interface, &mut options, &mut config, &dirs)
    S->>S: set_current_dir(src-tauri) → beforeDevCommand
    alt devUrl 为空 且 frontendDist 是存在的目录
        S->>DS: start(path, ip, port) → SocketAddr（默认 1430 被占则 +1）
        S->>S: push {build.devUrl} 进 --config 再 reload_config
    end
    S->>S: TCP 探活 devUrl，最多 90 次 × 2s
    D->>IF: interface.dev(&mut config, options.into(), on_exit, &dirs)
    IF->>IF: dev_options()：--no-default-features + 过滤 custom-protocol
    IF->>W: run_dev_watcher(...) → 第一次 cargo run（stderr 走管道）
    loop 文件事件（1s debounce）
        W->>W: 丢 access 事件 → 过 ignore matcher
        alt 改的是 tauri.conf.json
            W->>W: reload_config + rewrite_manifest（manifest 真改了则 continue）
        else 其它任意文件
            W->>CG: kill app 子进程，重新 cargo run
        end
    end
    Note over D: 退出：on_app_exit / Ctrl-C → kill_before_dev_process()
```
```

---

## 三、关键数据结构表

| 结构体 / 常量 | 所在文件:行 | 作用 |
| --- | --- | --- |
| `enum Commands` | [lib.rs:145](../../../tauri/crates/tauri-cli/src/lib.rs#L145) | 17 个顶层子命令，`try_run` 里 match 分发 |
| `ConfigValue` | [lib.rs:46-84](../../../tauri/crates/tauri-cli/src/lib.rs#L46-L84) | `--config` 单值；`{` 开头当内联 JSON，否则按后缀读 json/json5/toml |
| `dev::Options` | [dev.rs:43-97](../../../tauri/crates/tauri-cli/src/dev.rs#L43-L97) | dev 全部参数；含 `#[clap(skip)] host`，只能代码写 |
| `ConfigMetadata` | [config.rs:25-34](../../../tauri/crates/tauri-cli/src/helpers/config.rs#L25-L34) | 合并后 `Config` + `target` + `extensions`（记录谁覆盖了哪个键） |
| `Dirs` | [app_paths.rs:25-28](../../../tauri/crates/tauri-cli/src/helpers/app_paths.rs#L25-L28) | `tauri`/`frontend` 两个 `&'static Path`，进程内只解析一次 |
| `Rust` | [rust.rs:126-137](../../../tauri/crates/tauri-cli/src/interface/rust.rs#L126-L137) | `AppInterface` 实际类型；持 `Arc<RustAppSettings>` 与 target 缓存 |
| `RustAppSettings` | [rust.rs:777-787](../../../tauri/crates/tauri-cli/src/interface/rust.rs#L777-L787) | 包信息 + `CargoConfig` + triple/platform + workspace_dir |
| `DevChild` | [desktop.rs:25-44](../../../tauri/crates/tauri-cli/src/interface/rust/desktop.rs#L25-L44) | 被 spawn 的 `cargo run` + `manually_killed_app` 原子标志 |
| `ExitReason` | [mod.rs:92-100](../../../tauri/crates/tauri-cli/src/interface/mod.rs#L92-L100) | `TriggeredKill`/`CompilationFailed`/`NormalExit`，决定 CLI 是否自退 |
| `BEFORE_DEV` / `KILL_BEFORE_DEV_FLAG` | [dev.rs:34-41](../../../tauri/crates/tauri-cli/src/dev.rs#L34-L41) | beforeDevCommand 句柄 + "已杀过"一次性闸门 |

---

## 四、逐步走查

### 4.0 入口与 17 个子命令

`Cli` 只收全局 `--verbose`（`ArgAction::Count`）与必填子命令；`bin_name` 固定 `cargo-tauri` 且
`no_binary_name(true)`，二进制名由调用方剥掉
（[lib.rs:125-142](../../../tauri/crates/tauri-cli/src/lib.rs#L125-L142)）。
`enum Commands`（[lib.rs:145-165](../../../tauri/crates/tauri-cli/src/lib.rs#L145-L165)）17 个变体，
`Ios` 带 `#[cfg(target_os = "macos")]`，故 Linux/Windows 上只有 16 个：

| 子命令 | 帮助文本出处 / 一句话 | 子命令 | 帮助文本出处 / 一句话 |
| --- | --- | --- | --- |
| `init` | [init.rs:33](../../../tauri/crates/tauri-cli/src/init.rs#L33) 在已有目录补出 Tauri 骨架 | `dev` | [dev.rs:45](../../../tauri/crates/tauri-cli/src/dev.rs#L45) **重点**：带 Rust 热重载的开发模式 |
| `build` | [build.rs:24](../../../tauri/crates/tauri-cli/src/build.rs#L24) **重点**：release 构建 + 打包 | `bundle` | [bundle.rs:53](../../../tauri/crates/tauri-cli/src/bundle.rs#L53) 只对已 build 的二进制做打包 |
| `android` | [mobile/android/mod.rs:70](../../../tauri/crates/tauri-cli/src/mobile/android/mod.rs#L70) Android 子命令组（10 号） | `ios` | [mobile/ios/mod.rs:61](../../../tauri/crates/tauri-cli/src/mobile/ios/mod.rs#L61) iOS 组（仅 macOS，10 号） |
| `migrate` | [lib.rs:153-154](../../../tauri/crates/tauri-cli/src/lib.rs#L153-L154) v1→v2 迁移，无 Options | `info` | [info/mod.rs:255](../../../tauri/crates/tauri-cli/src/info/mod.rs#L255) 环境/Rust/Node/配置摘要 |
| `add` | [add.rs:24](../../../tauri/crates/tauri-cli/src/add.rs#L24) 加插件（内部调 `cargo add`） | `remove` | [remove.rs:13](../../../tauri/crates/tauri-cli/src/remove.rs#L13) 移除插件 |
| `plugin` | [plugin/mod.rs:41](../../../tauri/crates/tauri-cli/src/plugin/mod.rs#L41) 管理/新建插件工程 | `icon` | [icon.rs:70](../../../tauri/crates/tauri-cli/src/icon.rs#L70) 生成各平台图标 |
| `signer` | [signer/mod.rs:15](../../../tauri/crates/tauri-cli/src/signer/mod.rs#L15) updater 密钥/签名 | `completions` | [completions.rs:14](../../../tauri/crates/tauri-cli/src/completions.rs#L14) 生成 shell 补全 |
| `permission` | [acl/permission/mod.rs:15](../../../tauri/crates/tauri-cli/src/acl/permission/mod.rs#L15) 管理 ACL permission | `capability` | [acl/capability/mod.rs:12](../../../tauri/crates/tauri-cli/src/acl/capability/mod.rs#L12) 管理 capability |
| `inspect` | [inspect.rs:12](../../../tauri/crates/tauri-cli/src/inspect.rs#L12) 查看 Tauri 内部使用的值 | | |

分发是扁平 match（[lib.rs:276-295](../../../tauri/crates/tauri-cli/src/lib.rs#L276-L295)），注意
[lib.rs:279](../../../tauri/crates/tauri-cli/src/lib.rs#L279) 的 dev **不吃 verbosity**。match 前
`--verbose` 已落两个副作用：写回 `TAURI_CLI_VERBOSITY`
（[lib.rs:224](../../../tauri/crates/tauri-cli/src/lib.rs#L224)，供 xcode-script 等子进程复用）、
`env_logger::try_init`（[lib.rs:226-274](../../../tauri/crates/tauri-cli/src/lib.rs#L226-L274)）。

### 4.1 command → command_internal

`dev::command` 只有一层壳，唯一职责是失败也收尸：`resolve_dirs()` 拿 `Dirs`、调
`command_internal`、返回 `Err` 就 `kill_before_dev_process()`
（[dev.rs:99-107](../../../tauri/crates/tauri-cli/src/dev.rs#L99-L107)）；不 `exit`，错误继续冒到 `run()`。
`command_internal`（[dev.rs:109-134](../../../tauri/crates/tauri-cli/src/dev.rs#L109-L134)）四步：
定 target（[dev.rs:110-114](../../../tauri/crates/tauri-cli/src/dev.rs#L110-L114)）→ `get_config`
（[dev.rs:116-120](../../../tauri/crates/tauri-cli/src/dev.rs#L116-L120)）→ `AppInterface::new`
（[dev.rs:122](../../../tauri/crates/tauri-cli/src/dev.rs#L122)，唯一改盘的一步）→ `setup` 后把控制权交给
`interface.dev`，退出回调是 `on_app_exit(status, reason, exit_on_panic, no_watch)`
（[dev.rs:126-133](../../../tauri/crates/tauri-cli/src/dev.rs#L126-L133)）。

### 4.2 配置合并：顺序写死的四段

`load_config`（[config.rs:144-225](../../../tauri/crates/tauri-cli/src/helpers/config.rs#L144-L225)）
是唯一实现；`get_config`/`reload_config` 只差 `reload` 布尔
（[config.rs:227-243](../../../tauri/crates/tauri-cli/src/helpers/config.rs#L227-L243)）——`reload=true`
时 schema 校验失败**只打日志不退出**。

1. **基础文件** `tauri.conf.json`（退 `.json5`/`Tauri.toml`）解析成 `serde_json::Value`（[config.rs:150-152](../../../tauri/crates/tauri-cli/src/helpers/config.rs#L150-L152)）。
2. **平台专属 conf** `read_platform`（[config.rs:156-162](../../../tauri/crates/tauri-cli/src/helpers/config.rs#L156-L162)），文件名由 `into_platform_file_name` 按 target **只选一个**（[parse.rs:51-58](../../../tauri/crates/tauri-utils/src/config/parse.rs#L51-L58)）。**"何时生效"的准确答案：一开始就生效，无需任何 flag**；target 来自 `--target` 或宿主平台，故 Linux 上 `--target x86_64-pc-windows-msvc` 读的是 `tauri.windows.conf.json`。语义是 JSON Merge Patch（RFC 7396，`json_patch::merge`）。
3. **`--config` 多份：先自己互叠，再整体叠**（[config.rs:164-174](../../../tauri/crates/tauri-cli/src/helpers/config.rs#L164-L174)）。用的是自写 `merge_patches`（[config.rs:270-285](../../../tauri/crates/tauri-cli/src/helpers/config.rs#L270-L285)），与 RFC 唯一区别是**patch 值为 `null` 时不删 key**；`--config a --config b` = `b` 覆盖 `a`。
4. **序列化进进程环境 `TAURI_CONFIG`**（[config.rs:170-171](../../../tauri/crates/tauri-cli/src/helpers/config.rs#L170-L171)）。这是给编译期传话的通道：`tauri-build` 会 `cargo:rerun-if-env-changed=TAURI_CONFIG` 并在解析后 merge（[tauri-build/src/lib.rs:665-697](../../../tauri/crates/tauri-build/src/lib.rs#L665-L697)），`tauri-codegen` 也读同名变量（[tauri-codegen/src/lib.rs:83-90](../../../tauri/crates/tauri-codegen/src/lib.rs#L83-L90)）。**所以 `--config` 的效力不止 CLI 自己，而会渗进 build script 与 proc-macro。**

另两个副作用：每个插件配置塞进 `TAURI_<PLUGIN>_PLUGIN_CONFIG`（连字符→下划线、大写，
[config.rs:204-214](../../../tauri/crates/tauri-cli/src/helpers/config.rs#L204-L214)）；
`build.removeUnusedCommands` 为真时设 `REMOVE_UNUSED_COMMANDS`
（[config.rs:216-218](../../../tauri/crates/tauri-cli/src/helpers/config.rs#L216-L218)）。schema 校验只在
**基础文件后缀是 json/json5** 时做（[config.rs:176-193](../../../tauri/crates/tauri-cli/src/helpers/config.rs#L176-L193)），
`Tauri.toml` 不吃 JSON Schema。

### 4.3 AppInterface::new：读 Cargo.toml，并可能改写它

`Rust::new`（[rust.rs:139-181](../../../tauri/crates/tauri-cli/src/interface/rust.rs#L139-L181)）先用一次性 debouncer "改完 manifest 等 2 秒内的写事件，别当成用户改动"（[rust.rs:141-159](../../../tauri/crates/tauri-cli/src/interface/rust.rs#L141-L159)），再调 `rewrite_manifest`（[manifest.rs:282-341](../../../tauri/crates/tauri-cli/src/interface/rust/manifest.rs#L282-L341)）：把**CLI 托管的 feature** 按当前 `Config` 反写进 `Cargo.toml` 并落盘。托管集合来自 `AppConfig::all_features()`：`tray-icon`、`macos-private-api`、`protocol-asset`、`isolation`（[config.rs:4075-4083](../../../tauri/crates/tauri-utils/src/config.rs#L4075-L4083)）；`inject_features` 保留用户手写的非托管项、删掉不再需要的托管项（[manifest.rs:238-280](../../../tauri/crates/tauri-cli/src/interface/rust/manifest.rs#L238-L280)），依赖写了 `workspace = true` 则不重写只提示（[manifest.rs:252-256](../../../tauri/crates/tauri-cli/src/interface/rust/manifest.rs#L252-L256)）。**"dev 期间 Cargo.toml 被动过"的第一层答案：CLI 自己会改。**

### 4.4 setup：beforeDevCommand

`setup`（[dev.rs:136-141](../../../tauri/crates/tauri-cli/src/dev.rs#L136-L141)）先起线程做版本检查（失败只 `log::error`，不阻塞），再 `set_current_dir(dirs.tauri)`——**此后 CWD 就是 src-tauri**。`beforeDevCommand` 三形态：空串跳过 / 纯脚本 / `{script, cwd, wait}`（[dev.rs:150-157](../../../tauri/crates/tauri-cli/src/dev.rs#L150-L157)），`cwd` 缺省 `dirs.frontend`，命令用 `sh -c` / `cmd /S /C`（[dev.rs:164-184](../../../tauri/crates/tauri-cli/src/dev.rs#L164-L184)），env 为 `command_env(true)` 叠 `interface.env()`（[dev.rs:161-162](../../../tauri/crates/tauri-cli/src/dev.rs#L161-L162)）：`command_env(debug)` 只有 `TAURI_ENV_PLATFORM_VERSION` 与 `debug` 为真时的 `TAURI_ENV_DEBUG=true`（[helpers/mod.rs:35-48](../../../tauri/crates/tauri-cli/src/helpers/mod.rs#L35-L48)），**为假时是"不设置"而不是设成 `false`**；`interface.env()` 从 triple 拆出 `TAURI_ENV_TARGET_TRIPLE`/`_ARCH`/`_PLATFORM`/`_FAMILY`（[rust.rs:304-335](../../../tauri/crates/tauri-cli/src/interface/rust.rs#L304-L335)），triple 按 `-` 切成 3 或 4 段，别的段数只 warn 并返回只有 TRIPLE 的半份 map，`FAMILY` 只分 `windows`/`unix`。

`wait: true` 同步 `piped()` 等结束，非 0 直接 bail（[dev.rs:186-200](../../../tauri/crates/tauri-cli/src/dev.rs#L186-L200)）。
`wait: false` 则 `SharedChild::spawn` 后塞进 `BEFORE_DEV`（[dev.rs:202-223](../../../tauri/crates/tauri-cli/src/dev.rs#L202-L223)），
**`get_or_init` 意味只有第一次生效**，watcher 重建不会重复起前端 server；同时装 Ctrl-C handler →
`kill_before_dev_process()` + `exit(130)`（[dev.rs:225-228](../../../tauri/crates/tauri-cli/src/dev.rs#L225-L228)）。

### 4.5 前端 dev server：探测 or 内置

唯一条件（[dev.rs:239](../../../tauri/crates/tauri-cli/src/dev.rs#L239)）：`!no_dev_server && dev_url.is_none()`，且 `frontendDist` 是 `Directory` 并**真实存在**（[dev.rs:241](../../../tauri/crates/tauri-cli/src/dev.rs#L241)）。启动时 IP 默认 `127.0.0.1`，port 来自 `--port`（也认 env `TAURI_CLI_PORT`，[dev.rs:92](../../../tauri/crates/tauri-cli/src/dev.rs#L92)/[dev.rs:246-251](../../../tauri/crates/tauri-cli/src/dev.rs#L246-L251)）。**端口占用处理在 server 内部**（[builtin_dev_server.rs:30-50](../../../tauri/crates/tauri-cli/src/dev/builtin_dev_server.rs#L30-L50)）：`port = option.unwrap_or(1430)`、`auto_port = port.is_none()`；绑不上时**显式给了 `--port` 就 `bail!`**，只有默认 1430 才 `port += 1` 无限重试。

拿到地址后：拼 `http://{addr}` 写入 `dev_url`；**把自己的选择伪装成一条 `--config`**（[dev.rs:253-257](../../../tauri/crates/tauri-cli/src/dev.rs#L253-L257)）；`reload_config` 重走合并链（[dev.rs:259-263](../../../tauri/crates/tauri-cli/src/dev.rs#L259-L263)）。含义：内置 server 地址与用户 `--config` 走同一条优先级通道、只是排最后所以最优先；也因它进了 `options.config`，watcher reload 时会被 `merge_configs` 带上（[rust.rs:235-249](../../../tauri/crates/tauri-cli/src/interface/rust.rs#L235-L249)）。

server 本体（[builtin_dev_server.rs:63-77](../../../tauri/crates/tauri-cli/src/dev/builtin_dev_server.rs#L63-L77)）：独立线程 + `current_thread` tokio runtime，axum `fallback(handler)` + 一条 `GET /__tauri_cli` 的 WS 路由。请求处理（[builtin_dev_server.rs:82-121](../../../tauri/crates/tauri-cli/src/dev/builtin_dev_server.rs#L82-L121)）先做 Host 校验防 DNS rebinding，再按 `uri → uri.html → uri/index.html → index.html` 四级回退，读盘被 `fs_read_scoped` 限制在 root 内（[builtin_dev_server.rs:241-248](../../../tauri/crates/tauri-cli/src/dev/builtin_dev_server.rs#L241-L248)）。**只有 HTML 响应才注射 reload 脚本**（[builtin_dev_server.rs:110-112](../../../tauri/crates/tauri-cli/src/dev/builtin_dev_server.rs#L110-L112)），方式是把 `{{reload_url}}` 换成 `ws://{addr}/__tauri_cli` 后 append 到 `<head>`（[builtin_dev_server.rs:230-239](../../../tauri/crates/tauri-cli/src/dev/builtin_dev_server.rs#L230-L239)）。`auto-reload.js` 仅 30 行（[auto-reload.js:7-30](../../../tauri/crates/tauri-cli/src/dev/auto-reload.js#L7-L30)）：收到 `{"reload":true}` 就 `location.reload()`；`onclose` 走 5s 重连、`onopen` 再 reload（注释写明为 "CLI 被杀了又起来"兜底）。文件变动由另一个 watcher 广播：递归监视 root、1s debounce、**跳过 `is_access`** 后 `tx.send(())`（[builtin_dev_server.rs:250-271](../../../tauri/crates/tauri-cli/src/dev/builtin_dev_server.rs#L250-L271)），它与 Rust 侧重编译 watcher 是**两个独立 debouncer**，只是看同一批文件。

### 4.6 探活 devUrl

`!no_dev_server_wait` 时（[dev.rs:268-320](../../../tauri/crates/tauri-cli/src/dev.rs#L268-L320)）：host 解析成
`SocketAddr` 列表（Domain 走 `to_socket_addrs`），`connect_timeout(1s)` 轮询，每 2 秒一次、最多 90 次
（=180 秒），超时 `exit(1)`（[dev.rs:299-318](../../../tauri/crates/tauri-cli/src/dev.rs#L299-L318)）；提示日志
只在 `i % 3 == 1` 时打（[dev.rs:306-308](../../../tauri/crates/tauri-cli/src/dev.rs#L306-L308)）。
**这一步只建 TCP 连接**，不发 HTTP、不查状态码——端口上任何能 accept 的东西都算"起来了"。

### 4.7 `--no-default-features` 与 custom-protocol（本篇核心）

**(a) build 走 `build_options`，无条件 push**（[rust.rs:511-520](../../../tauri/crates/tauri-cli/src/interface/rust.rs#L511-L520)，
push 在 [rust.rs:512](../../../tauri/crates/tauri-cli/src/interface/rust.rs#L512)）：

```rust
pub fn build_options(&self, args: &mut Vec<String>, features: &mut Vec<String>, mobile: bool) {
  features.push("tauri/custom-protocol".into());
```

调用点**只有** `build::setup`（[build.rs:277](../../../tauri/crates/tauri-cli/src/build.rs#L277)）与
iOS/Android build 路径（`mobile/*/build.rs`）。**dev 路径一次都没调它。**

**(b) dev 走 `dev_options`，做的是"减法"**（[rust.rs:436-478](../../../tauri/crates/tauri-cli/src/interface/rust.rs#L436-L478)）：
先把 `--` 之后的参数切出来留给 app（[rust.rs:443-454](../../../tauri/crates/tauri-cli/src/interface/rust.rs#L443-L454)），
没显式给 `--no-default-features` 时**自己加上它**，并把 manifest 的 `default` 展开后重新挑一遍
（[rust.rs:460-477](../../../tauri/crates/tauri-cli/src/interface/rust.rs#L460-L477)）：

```rust
if let Some(manifest_feature) = manifest_features.get(feature) {
  !manifest_feature.contains(&"tauri/custom-protocol".into())
} else {
  feature != "tauri/custom-protocol"
}
```

`default = ["a","prod"]` 且 `prod = ["tauri/custom-protocol"]` 时 dev 整个跳过 `prod`；`default` 里直接写
该字符串也跳过；其余 feature 原样用 `--features` 显式传回
（[rust.rs:475-476](../../../tauri/crates/tauri-cli/src/interface/rust.rs#L475-L476)）。

**(c) 标准答案：不是"dev 在哪一刻把它关掉"，而是"dev 从来没打开过"。**
① build 才 push，它是 `tauri build`（及移动端 build）独有的注入项。② dev 不 push，并额外拆掉
"default feature 偷偷带进来"的可能——该 feature 完全可能在 app 自己的 `[features]` 里被定义，
仓库示例就是 [examples/api/src-tauri/Cargo.toml:51](../../../tauri/examples/api/src-tauri/Cargo.toml#L51)
的 `prod = ["tauri/custom-protocol"]`；cargo 的 default feature 会自动开，CLI 只能靠
`--no-default-features` + 手工回填抵消。③ 物理效果是
`tauri/custom-protocol = ["tauri-macros/custom-protocol"]`
（[tauri/Cargo.toml:212](../../../tauri/crates/tauri/Cargo.toml#L212)，叶 feature 在
[tauri-macros/Cargo.toml:26](../../../tauri/crates/tauri-macros/Cargo.toml#L26)），而 `generate_context!`
在宏 crate 里用 `cfg!(not(feature = "custom-protocol"))` 填 `ContextData.dev`
（[context.rs:151-163](../../../tauri/crates/tauri-macros/src/context.rs#L151-L163)，判定在 [context.rs:155](../../../tauri/crates/tauri-macros/src/context.rs#L155)）。④ **本项目没有 `TAURI_DEV` 这个环境变量**（全仓 `grep -rn "TAURI_DEV" --include=*.rs` 只命中 `TAURI_DEV_HOST`/`TAURI_DEV_ROOT_CERTIFICATE` 两个移动端变量，与 dev/prod 判定无关）；dev 态的传导链是 **build script 的 `cargo:dev=` 指令 → 下游 crate 的 `DEP_TAURI_DEV` → `cfg_alias("dev")` → `cfg(dev)`**，见 [tauri/build.rs:258-265](../../../tauri/crates/tauri/build.rs#L258-L265)、[tauri-build/src/lib.rs:603-623](../../../tauri/crates/tauri-build/src/lib.rs#L603-L623)（`is_dev()` 读 `DEP_TAURI_DEV`）与 [tauri-build/src/lib.rs:727](../../../tauri/crates/tauri-build/src/lib.rs#L727)（`cfg_alias("dev", is_dev())`）。

**最终一答**：那个"时刻"就是 `Rust::dev` 调 `dev_options` 的一刻
（[rust.rs:208-214](../../../tauri/crates/tauri-cli/src/interface/rust.rs#L208-L214)）——CLI 决定"不加该
feature，并禁掉 default feature 再逐个回填"，此后直到 `cargo run` 拉起再无任何一步碰它。build 侧的
相反动作在 `build::setup` 末行（[build.rs:270-277](../../../tauri/crates/tauri-cli/src/build.rs#L270-L277)）。

**搞错（dev 时被打开）的症状链是确定的**：`tauri/build.rs` 的 `dev = !custom_protocol` 变 `false`
（[tauri/build.rs:258-265](../../../tauri/crates/tauri/build.rs#L258-L265)）→ `cargo:dev=false` →
`cfg(dev)` 不定义 → `tauri::is_dev()` 返回 false
（[tauri/src/lib.rs:319-321](../../../tauri/crates/tauri/src/lib.rs#L319-L321)）；codegen 不再走"有 devUrl
就不嵌资源"分支而是把 `frontendDist` **烤进二进制**
（[context.rs:176-200](../../../tauri/crates/tauri-codegen/src/context.rs#L176-L200)，目录不存在直接 panic）；
运行时 `get_app_url` 的 `#[cfg(dev)]` 分支消失，改看 `FrontendDist::Url`，于是拿到 `tauri://localhost/`
而非 `devUrl`（[mod.rs:372-386](../../../tauri/crates/tauri/src/manager/mod.rs#L372-L386)）。**用户可见**：
窗口起来了但显示的是**上一次 `frontendDist` 的产物**（或白屏），改前端不生效；内置 dev server 在 1430
上跑着、浏览器打开正常，app 里却是旧页面。同时 CSP 切到生产分支
（[context.rs:162-171](../../../tauri/crates/tauri-codegen/src/context.rs#L162-L171)、
[mod.rs:388-400](../../../tauri/crates/tauri/src/manager/mod.rs#L388-L400)），生产 CSP 更严，故"白屏 +
控制台一片 CSP 报错"是常见组合。反向搞错（build 缺该 feature）则资源没嵌入、app 去加载
`tauri://localhost` 却是空的 → **发布版白屏**，且 `devUrl` 也没了，无兜底。

### 4.8 cargo run 怎么被拉起

`Rust::dev`（[rust.rs:198-251](../../../tauri/crates/tauri-cli/src/interface/rust.rs#L198-L251)）：先 `dev_options(false, ...)`；Linux 上额外调一次 `gst_plugin::install` 且**显式只做一次**（注释在 [rust.rs:216](../../../tauri/crates/tauri-cli/src/interface/rust.rs#L216)）——把 `asset://` 需要的 GStreamer 插件解出来塞进 `GST_PLUGIN_PATH`（[gst_plugin.rs:17-33](../../../tauri/crates/tauri-cli/src/interface/rust/gst_plugin.rs#L17-L33)），失败只 warn。`no_watch` 时直接 `run_dev` 再用 `sync_channel(1)` 等退出（[rust.rs:225-233](../../../tauri/crates/tauri-cli/src/interface/rust.rs#L225-L233)），否则进 `run_dev_watcher`，闭包每次重建都 `options.clone()` 后重新 `run_dev`（[rust.rs:235-249](../../../tauri/crates/tauri-cli/src/interface/rust.rs#L235-L249)）。

拼命令行的是 `cargo_command`（[desktop.rs:233-280](../../../tauri/crates/tauri-cli/src/interface/rust/desktop.rs#L233-L280)）：
runner `cmd()`（默认 `cargo`）→ `run`/`build`
（[desktop.rs:242](../../../tauri/crates/tauri-cli/src/interface/rust/desktop.rs#L242)）→ runner 的
`current_dir`/`args` → `options.args` → `--features`（`config_features` 与 `options.features` 合并逗号连接，
[desktop.rs:261-268](../../../tauri/crates/tauri-cli/src/interface/rust/desktop.rs#L261-L268)）→ `--release`
（仅 `!debug` 且没手写 `--profile`，
[desktop.rs:270-272](../../../tauri/crates/tauri-cli/src/interface/rust/desktop.rs#L270-L272)）→ `--target`
（给了就先 `rustup target list` 校验，[desktop.rs:254-259](../../../tauri/crates/tauri-cli/src/interface/rust/desktop.rs#L254-L259)、
[desktop.rs:282-331](../../../tauri/crates/tauri-cli/src/interface/rust/desktop.rs#L282-L331)）。dev 侧三步
额外动作（[desktop.rs:46-155](../../../tauri/crates/tauri-cli/src/interface/rust/desktop.rs#L46-L155)）：设
`CARGO_TERM_PROGRESS_WIDTH`/`CARGO_TERM_PROGRESS_WHEN=always` + `--color always`
（[desktop.rs:56-72](../../../tauri/crates/tauri-cli/src/interface/rust/desktop.rs#L56-L72)）；stdout 直接
dup 给终端、**stderr 用管道自己收**
（[desktop.rs:74-75](../../../tauri/crates/tauri-cli/src/interface/rust/desktop.rs#L74-L75)）；`--` 加上 app
自己的 `run_args`（[desktop.rs:77-78](../../../tauri/crates/tauri-cli/src/interface/rust/desktop.rs#L77-L78)）。

**CLI 不解析 cargo 的 JSON 输出**：全仓 `grep -rn "message-format" crates/tauri-cli/` 零命中，也没有
`--message-format=json`。唯一被 `serde_json` 解析的 cargo 输出是
`cargo metadata --no-deps --format-version 1`
（[rust.rs:1214-1232](../../../tauri/crates/tauri-cli/src/interface/rust.rs#L1214-L1232)）。收 stderr 只为
一件事：把每行存进 `last_stderr_line`，非 0 退出时看最后一行含不含 `"could not compile"`
（[desktop.rs:101-120](../../../tauri/crates/tauri-cli/src/interface/rust/desktop.rs#L101-L120)、
[desktop.rs:122-149](../../../tauri/crates/tauri-cli/src/interface/rust/desktop.rs#L122-L149)）；退出码 101 +
该子串 → `CompilationFailed`，否则看 `manually_killed_app` 决定 `TriggeredKill` 还是 `NormalExit`。

### 4.9 产物路径：三条来源

`get_cargo_target_dir`：`args` 里有 `--target-dir` 就 `current_dir().join(它)`，否则用 `cargo metadata` 的
`target_directory`（[rust.rs:1287-1299](../../../tauri/crates/tauri-cli/src/interface/rust.rs#L1287-L1299)）；
`get_target_dir` 再补两级 `{target_dir}/{triple?}/{profile_dir}`
（[rust.rs:1303-1317](../../../tauri/crates/tauri-cli/src/interface/rust.rs#L1303-L1317)）；`profile_dir` 由
`get_profile`→`get_profile_dir` 得，`"dev"` 要映射成 `"debug"`
（[rust.rs:1341-1354](../../../tauri/crates/tauri-cli/src/interface/rust.rs#L1341-L1354)）。`--target` 的第三
条来源是 `CargoConfig::build().target()`
（[rust.rs:1179-1184](../../../tauri/crates/tauri-cli/src/interface/rust.rs#L1179-L1184)），
`CargoConfig::load` 优先级为 `CARGO_BUILD_TARGET` → 逐级祖先 `.cargo/config(.toml)` → `CARGO_HOME`
（[cargo_config.rs:96-140](../../../tauri/crates/tauri-cli/src/interface/rust/cargo_config.rs#L96-L140)）；
无后缀与 `.toml` 并存时**优先无后缀**并 warn（指向 `.toml` 的 symlink 除外）。从自由 argv 捞值靠
`get_cargo_option`（[rust.rs:1319-1330](../../../tauri/crates/tauri-cli/src/interface/rust.rs#L1319-L1330)），
只做 `starts_with` + `split_once('=')`，**不看 `--` 分隔符**。产物名由 `app_binary_path` 取
`default-run`/包名对应的 main bin，Windows 补 `.exe`
（[rust.rs:921-939](../../../tauri/crates/tauri-cli/src/interface/rust.rs#L921-L939)）。

### 4.10 watcher：谁在何时触发重编译

`run_dev_watcher`（[rust.rs:537-616](../../../tauri/crates/tauri-cli/src/interface/rust.rs#L537-L616)）先跑
一次 `run(...)` 拿第一个子进程，再建 watcher。监视范围 = src-tauri + 工作区内被依赖的本地 crate +
`additionalWatchFolders`（[rust.rs:480-508](../../../tauri/crates/tauri-cli/src/interface/rust.rs#L480-L508)）；
相对路径**以 tauri_dir 为基准**（不是 CWD），工作区依赖靠 `cargo metadata` 的 `dependencies[].path`
递归找（[rust.rs:1235-1282](../../../tauri/crates/tauri-cli/src/interface/rust.rs#L1235-L1282)）。取
`common_path` 后构 ignore matcher（[rust.rs:552-559](../../../tauri/crates/tauri-cli/src/interface/rust.rs#L552-L559)），
matcher = `.taurignore` + 内置 `tauri-dev-watcher.gitignore`（`node_modules/ target/ gen/ Cargo.lock
.DS_Store`，[rust.rs:355-396](../../../tauri/crates/tauri-cli/src/interface/rust.rs#L355-L396)、
[dev.rs:40-41](../../../tauri/crates/tauri-cli/src/dev.rs#L40-L41)）；`watch_targets` 把每个监视根**往下走
一层**，目录 `Recursive`、文件 `NonRecursive`
（[rust.rs:398-434](../../../tauri/crates/tauri-cli/src/interface/rust.rs#L398-L434)）。事件循环
（[rust.rs:575-614](../../../tauri/crates/tauri-cli/src/interface/rust.rs#L575-L614)）：丢 `is_access` 并过
matcher（[rust.rs:576-581](../../../tauri/crates/tauri-cli/src/interface/rust.rs#L576-L581)）→ 命中
`is_configuration_file`（含各平台 conf）先 `reload_config` + `rewrite_manifest`，**manifest 真被改了就
`continue`**（注释说下一轮事件会再来，避免重建两遍，
[rust.rs:583-594](../../../tauri/crates/tauri-cli/src/interface/rust.rs#L583-L594)）→ 否则打日志、
`kill()`+`wait()`、重新 `run`
（[rust.rs:596-613](../../../tauri/crates/tauri-cli/src/interface/rust.rs#L596-L613)）。

**"改 Cargo.toml / build.rs 会怎样"**：两者都不匹配 `is_configuration_file`，走第三步 → **杀掉 app
重跑 `cargo run`**，由 cargo 的 fingerprint 决定重编范围；改 `build.rs` 会让 cargo 重跑 build script
（`try_build` 重读 `TAURI_CONFIG` 与 conf，
[tauri-build/src/lib.rs:665-697](../../../tauri/crates/tauri-build/src/lib.rs#L665-L697)），再重编 app
crate、链接、重启。`Cargo.lock`/`target/`/`gen/` 在内置 ignore 里，故 cargo 往目标目录写文件不会造成事件
风暴——**但这也意味着只改依赖版本、不动任何源文件时 watcher 不会重建**。

### 4.11 退出清理

`on_app_exit`（[dev.rs:331-339](../../../tauri/crates/tauri-cli/src/dev.rs#L331-L339)）：条件为 `no_watch`
**或**（非 `TriggeredKill` 且（`exit_on_panic` 或 `NormalExit`））；满足就杀 beforeDevCommand 再
`exit(code.unwrap_or(0))`，否则什么都不做让 watcher 继续等——这就是"编译失败不退出 dev"的实现位置。
另一条出口是 Ctrl-C handler（[dev.rs:225-228](../../../tauri/crates/tauri-cli/src/dev.rs#L225-L228)）与
`command` 的 `is_err()` 分支（[dev.rs:103-106](../../../tauri/crates/tauri-cli/src/dev.rs#L103-L106)）。

两者最终都落到 `kill_before_dev_process`（[dev.rs:341-380](../../../tauri/crates/tauri-cli/src/dev.rs#L341-L380)），
用 `KILL_BEFORE_DEV_FLAG.swap(true)` 做**一次性闸门**，多调用者只有一个真杀
（[dev.rs:342-346](../../../tauri/crates/tauri-cli/src/dev.rs#L342-L346)）。Windows 用内联 PowerShell
`Kill-Tree` 递杀进程树（[dev.rs:347-358](../../../tauri/crates/tauri-cli/src/dev.rs#L347-L358)）；Unix 把
`scripts/kill-children.sh` 落到 `$TMPDIR/tauri-stop-dev-processes.sh` 设 `0o770` 再带 `child.id()` 执行
（[dev.rs:359-377](../../../tauri/crates/tauri-cli/src/dev.rs#L359-L377)），最后补一次 `child.kill()`。
Unix 分支只在脚本**不存在时**才写，脚本被改坏不会自愈。

### 4.12 build 与 dev 的差异

`build::command`（[build.rs:92-146](../../../tauri/crates/tauri-cli/src/build.rs#L92-L146)）形状相同，但结尾是 "算产物路径 → 可能打包"：`setup(..., false)`（第五参 `mobile` 传 `false`，移动端复用时传 `true`，[build.rs:148-154](../../../tauri/crates/tauri-cli/src/build.rs#L148-L154)）；`MACOSX_DEPLOYMENT_TARGET` 从 `bundle.macos.minimumSystemVersion` 直接 `set_var` 进进程环境（[build.rs:117-119](../../../tauri/crates/tauri-cli/src/build.rs#L117-L119)）；`out_dir` + `interface.build(...)`（[build.rs:121-128](../../../tauri/crates/tauri-cli/src/build.rs#L121-L128)）；**只有** `!no_bundle && (config.bundle.active || --bundles 给了值)` 才进打包（[build.rs:132-143](../../../tauri/crates/tauri-cli/src/build.rs#L132-L143)）——所以 `--no-bundle` 不是唯一途径，`bundle.active=false` 也一样。

`build::setup` 比 dev 的严格得多：**版本检查阻塞**（失败且无 `--ignore-version-mismatches` 就
`return Err`，[build.rs:157-164](../../../tauri/crates/tauri-cli/src/build.rs#L157-L164)，而 dev 里这坨丢线程
只打日志——这解释"dev 能跑、build 报版本不匹配"）；`identifier` 校验（等于默认 `com.tauri.dev` 直接
bail，[build.rs:172-177](../../../tauri/crates/tauri-cli/src/build.rs#L172-L177)，含非法字符 bail、以 `.app`
结尾只 warn，`productName=="tauri-app"` 也 warn，报错会指出是哪份 conf 覆盖了 identifier）；
`beforeBuildCommand` 走公共 `helpers::run_hook`
（[build.rs:203-211](../../../tauri/crates/tauri-cli/src/build.rs#L203-L211)、
[helpers/mod.rs:68-124](../../../tauri/crates/tauri-cli/src/helpers/mod.rs#L68-L124)），与 dev 手写那段几乎
同构但**不复用代码**、且没有 `wait` 概念与"只起一次"的保护；`frontendDist` 三重检查
（[build.rs:213-268](../../../tauri/crates/tauri-cli/src/build.rs#L213-L268)）：目录必须存在、名字不能是
`src-tauri`、且**不能包含 cargo target 目录 / `node_modules` / `src-tauri`**
（[build.rs:237-267](../../../tauri/crates/tauri-cli/src/build.rs#L237-L267)）；末行
`interface.build_options(...)` 是 4.7 那个 feature 的唯一注入点
（[build.rs:270-277](../../../tauri/crates/tauri-cli/src/build.rs#L270-L277)）。

**环境变量差异**：dev 给 hook 的 env 是 `command_env(true)`（dev 恒 debug），build 传 `options.debug`
（`--debug` 才为真，[build.rs:208](../../../tauri/crates/tauri-cli/src/build.rs#L208)）；`interface.env()`
两边都叠。`TAURI_CONFIG` 早在 `get_config` 就写进进程环境，故 dev/build、hook、cargo、build script、
proc-macro **全都能看到**。

**为什么 build 还要跑一次 codegen**：dev 与 build 是两个**独立编译单元**（feature 集不同 →
fingerprint 不同 → 各自 `OUT_DIR` 与产物）。`generate_context!` 是 proc-macro，编译期必须重新展开，展开
时要重读 conf（含 `TAURI_CONFIG`）、按 `dev` 布尔决定嵌不嵌资源
（[context.rs:176-200](../../../tauri/crates/tauri-codegen/src/context.rs#L176-L200)）、选 CSP 分支
（[context.rs:162-171](../../../tauri/crates/tauri-codegen/src/context.rs#L162-L171)）。**build 那次不是重复
劳动，而是该编译单元唯一的一次**——dev 生成的 `Context` 属于 dev 单元。

### 4.13 interface/rust/** 与 helpers/** 的分工

`interface/rust/` 四个子文件：[desktop.rs:46-155](../../../tauri/crates/tauri-cli/src/interface/rust/desktop.rs#L46-L155) 起收进程（`run_dev`、`cargo_command`、`validate_target`、`rename_app` [desktop.rs:333-350](../../../tauri/crates/tauri-cli/src/interface/rust/desktop.rs#L333-L350)、macOS `lipo` 合并 [desktop.rs:157-205](../../../tauri/crates/tauri-cli/src/interface/rust/desktop.rs#L157-L205)）；[cargo_config.rs:96-140](../../../tauri/crates/tauri-cli/src/interface/rust/cargo_config.rs#L96-L140) 读 `.cargo/config` 的 `build.target`（dev/build 用作 `--target` 兜底）；[manifest.rs:282-341](../../../tauri/crates/tauri-cli/src/interface/rust/manifest.rs#L282-L341) 托管 feature 反写（`Rust::new` 与 watcher 热重载都调）；[installation.rs:12-38](../../../tauri/crates/tauri-cli/src/interface/rust/installation.rs#L12-L38) 用 `rustc --print sysroot` 列已装 target，**dev/build 完全不用**，只被 `mobile/{ios,android}` 消费。

`helpers/**` 共 3,415 行，**被 dev/build 真正用到的只有 3 个**：`app_paths`（`resolve_dirs()`：先 `TAURI_APP_PATH`，再当前目录及 `src-tauri/`，都失败按 `TAURI_CLI_CONFIG_DEPTH`（默认 3）深搜，找不到直接 `panic!`；`OnceLock` 缓存，进程内只解析一次，[app_paths.rs:99-151](../../../tauri/crates/tauri-cli/src/helpers/app_paths.rs#L99-L151)）、`config`（4.2 全节 + `merge_config_with`）、`mod.rs` 的 `command_env`/`run_hook`/`cross_command`（[helpers/mod.rs:35-124](../../../tauri/crates/tauri-cli/src/helpers/mod.rs#L35-L124)）。其余归属别的子系统：`cargo.rs`（**名字骗人**，只有 `cargo add`/`cargo remove`，服务 `add`/`remove`，[cargo.rs:20-66](../../../tauri/crates/tauri-cli/src/helpers/cargo.rs#L20-L66)）、`updater_signature.rs`（只有 `bundle.rs` 的 updater 签名与 `signer`，[bundle.rs:302-312](../../../tauri/crates/tauri-cli/src/bundle.rs#L302-L312)）、`flock`（仅 iOS/Android out_dir 锁）、`npm`/`framework`/`cargo_manifest`/`http`（info/init/migrate）、`template`/`prompts`/`plist`/`pbxproj`（工程生成，10 号）、`plugins`/`fs`。**本仓库没有 `helpers/logger.rs`**——任务书提到的 `logger` 不存在，公共日志能力实际来自 `env_logger`，配置在 [lib.rs:226-274](../../../tauri/crates/tauri-cli/src/lib.rs#L226-L274)。

---

## 五、handoff

**H7（→ 02 号）**：CLI 注入的编译期环境变量清单，请 02 号确认 `tauri-build`/`tauri-codegen` 各自读哪一个。
特别地：`TAURI_CONFIG` 之所以 build script 与 proc-macro 两个不同进程都能读到，是因为它被设进 **CLI 这个
父进程**的环境，再被 cargo 继承给所有子进程。

| 变量 | 谁设 | 谁读 |
| --- | --- | --- |
| `TAURI_CONFIG` | [config.rs:171](../../../tauri/crates/tauri-cli/src/helpers/config.rs#L171)（dev/build 都设） | `tauri-build`（[lib.rs:694](../../../tauri/crates/tauri-build/src/lib.rs#L694)）、`tauri-codegen`（[lib.rs:86](../../../tauri/crates/tauri-codegen/src/lib.rs#L86)） |
| `TAURI_<PLUGIN>_PLUGIN_CONFIG` | [config.rs:204-214](../../../tauri/crates/tauri-cli/src/helpers/config.rs#L204-L214) | 各插件自己的 build script / codegen |
| `REMOVE_UNUSED_COMMANDS` | [config.rs:216-218](../../../tauri/crates/tauri-cli/src/helpers/config.rs#L216-L218) | ACL 裁剪逻辑（01 号相关） |
| `TAURI_ENV_PLATFORM_VERSION`、`TAURI_ENV_DEBUG` | [helpers/mod.rs:35-48](../../../tauri/crates/tauri-cli/src/helpers/mod.rs#L35-L48)，只给 **hook 子进程** | `beforeDevCommand`/`beforeBuildCommand`/`beforeBundleCommand` |
| `TAURI_ENV_TARGET_TRIPLE`/`_ARCH`/`_PLATFORM`/`_FAMILY` | [rust.rs:304-335](../../../tauri/crates/tauri-cli/src/interface/rust.rs#L304-L335)，叠给 hook | 同上；且 `tauri-build` 会**重算一遍** `_TARGET_TRIPLE` 并经 `cargo:rustc-env` + `set_var` 给 codegen（[tauri-build/src/lib.rs:740-743](../../../tauri/crates/tauri-build/src/lib.rs#L740-L743)） |
| `MACOSX_DEPLOYMENT_TARGET` | [build.rs:118](../../../tauri/crates/tauri-cli/src/build.rs#L118)（**仅 build**） | 链接器 / `cc` |
| `TAURI_CLI_VERBOSITY` | [lib.rs:224](../../../tauri/crates/tauri-cli/src/lib.rs#L224) | 被 CLI 自己拉起的子 CLI 调用 |
| `TAURI_CLI_PORT` / `TAURI_CLI_NO_DEV_SERVER_WAIT` / `TAURI_CLI_WATCHER_IGNORE_FILENAME` / `TAURI_CLI_CONFIG_DEPTH` | 用户设，CLI 只读 | [dev.rs:79](../../../tauri/crates/tauri-cli/src/dev.rs#L79)、[dev.rs:92](../../../tauri/crates/tauri-cli/src/dev.rs#L92)、[rust.rs:401](../../../tauri/crates/tauri-cli/src/interface/rust.rs#L401)、[app_paths.rs:65](../../../tauri/crates/tauri-cli/src/helpers/app_paths.rs#L65) |

**给 02 号的具体待确认项**：`tauri-macros/src/context.rs:155` 用的是宏 crate 自己的
`cfg!(not(feature = "custom-protocol"))`，而 `tauri/build.rs:260-265` 用的是 build script 里
`CARGO_FEATURE_CUSTOM_PROTOCOL` 算出的 `cargo:dev=`。两者**同源但不同路径**，请确认在"app 在
`[features]` 里自定义了 feature 但没走 CLI"这类场景下会不会分叉。

**H7 的另一半（→ 10 号）**：`build::setup(..., mobile=true)` 与 `dev::setup` 都被移动端复用
（`mobile/*/build.rs`、`mobile/*/dev.rs`），10 号应把这两个函数当**共享入口**，不要另起一套。

**→ 00/总控**：本文确认 `helpers/logger` 在本仓库**不存在**，若其它任务书提到它，请按实际文件名修正。

---

## 六、读源码时的坑

**坑 1（最反直觉）：dev 不是"关掉 custom-protocol"，而是"从来没加，还要防着 Cargo.toml 自己加"。**
源码里没有任何"关闭"动作——`dev_options`（[rust.rs:436-478](../../../tauri/crates/tauri-cli/src/interface/rust.rs#L436-L478)）做的是 `--no-default-features` + 逐个回填。只读 `build_options`（[rust.rs:512](../../../tauri/crates/tauri-cli/src/interface/rust.rs#L512)）就下结论"CLI 无条件加它"，会得出 "dev 也有 custom-protocol" 的错误推论——**关键在于它的调用点只有 build 侧**。该设计只有在"用户把该 feature 塞进自己的 `default`"时才有可观察差异，仓库自己的 `examples/api` 就是 `prod = ["tauri/custom-protocol"]` 这种写法（[examples/api/src-tauri/Cargo.toml:51](../../../tauri/examples/api/src-tauri/Cargo.toml#L51)）。

**坑 2：`tauri build` 会把 `config.build.features` 加两遍。**
`build::setup` 先 `options.features.extend_from_slice(config.build.features)`（[build.rs:274-276](../../../tauri/crates/tauri-cli/src/build.rs#L274-L276)），而 `cargo_command` 又把 `config_features`（同一个 `config.build.features`，来自 [rust.rs:177](../../../tauri/crates/tauri-cli/src/interface/rust.rs#L177)）与 `options.features` 合并（[desktop.rs:263-268](../../../tauri/crates/tauri-cli/src/interface/rust/desktop.rs#L263-L268)）。cargo 对重复 feature 幂等、功能上无害，但你在 `--features` 上做字符串匹配/断言会莫名失败。dev 侧没有这个重复。

**坑 3：`beforeDevCommand` 的"纯字符串写法"默认不等待，而 CLI 紧接着就去探活 devUrl。**
`BeforeDevCommand::Script(s)` 匹配到 `(Some(s), None, false)`（[dev.rs:152-153](../../../tauri/crates/tauri-cli/src/dev.rs#L152-L153)），
`wait=false`。于是 `"beforeDevCommand": "npm run dev"` 这种最常见写法下，CLI 在前端 server 还没 listen
时就开始 TCP 轮询；不会立刻失败（90×2s 重试，[dev.rs:295-318](../../../tauri/crates/tauri-cli/src/dev.rs#L295-L318)），
但 "Waiting for your frontend dev server" 会先出现，容易被误判成配置错了。

**坑 4：显式 `--port` vs 不指定，端口占用的行为完全相反。**
[builtin_dev_server.rs:36-50](../../../tauri/crates/tauri-cli/src/dev/builtin_dev_server.rs#L36-L50)：
`auto_port = port.is_none()`；绑不上时 `if !auto_port { bail! }`，否则 `port += 1` 无限重试。故
`tauri dev`（不写 `--port`）在 1430 被占时**静默切到 1431**，而 `tauri dev --port 1430` 会**直接报错退出**。
排查"为什么前端拿到 1431"时这是唯一原因（`TAURI_CLI_PORT` 等价于显式指定）。

**坑 5：cargo 的 profile 叫 `dev`，目录叫 `debug`；而 `tauri dev --release` 是第三种状态。**
`get_profile` 默认返回 `"dev"`/`"release"`，`get_profile_dir` 专门把 `"dev"` 映射成 `"debug"`
（[rust.rs:1341-1354](../../../tauri/crates/tauri-cli/src/interface/rust.rs#L1341-L1354)）。更绕的是
`tauri dev --release` 存在（[dev.rs:71-73](../../../tauri/crates/tauri-cli/src/dev.rs#L71-L73)），映射成
`interface::Options.debug = !release_mode`（[rust.rs:94-108](../../../tauri/crates/tauri-cli/src/interface/rust.rs#L94-L108)），
于是跑的是 **release 产物 + 仍然没有 custom-protocol**（`dev_options` 的减法照做）——既非典型 dev 也非
典型 build。

**坑 6：`helpers/cargo.rs` 不是"调 cargo 的地方"。**
它只有 `cargo add`/`cargo remove`，服务 `add`/`remove` 子命令
（[cargo.rs:20-66](../../../tauri/crates/tauri-cli/src/helpers/cargo.rs#L20-L66)）。真正拼 `cargo run`/
`cargo build` 的是 `interface/rust/desktop.rs` 的 `cargo_command`
（[desktop.rs:233-280](../../../tauri/crates/tauri-cli/src/interface/rust/desktop.rs#L233-L280)）。按文件名找
"CLI 怎么调 cargo"会走错方向。

**坑 7：CLI 完全不解析 cargo 的 JSON 输出。**
`grep -rn "message-format" crates/tauri-cli/` 全仓零命中，也没有 `--message-format=json`。产物路径是
**算出来的**（`cargo metadata` + `--target-dir`/`--profile` 推导），不是解析来的。stderr 被管道接住只为
看最后一行含不含 `"could not compile"`
（[desktop.rs:131-136](../../../tauri/crates/tauri-cli/src/interface/rust/desktop.rs#L131-L136)）——纯字符串
匹配，cargo 输出格式一变就失效。

**坑 8：watcher 的"配置改动"与"普通改动"走两条完全不同的分支。**
改 `tauri.conf.json`/`tauri.<platform>.conf.json` 会先 `reload_config` + `rewrite_manifest`，若 manifest
被改则 `continue` **不再重建**（[rust.rs:583-594](../../../tauri/crates/tauri-cli/src/interface/rust.rs#L583-L594)），
所以**一次配置改动可能触发两轮事件**——"为什么重建了两次/为什么这次没重建"都能用这条解释。而改
`Cargo.toml`/`build.rs` 直接走 `kill + run`
（[rust.rs:609-613](../../../tauri/crates/tauri-cli/src/interface/rust.rs#L609-L613)），由 cargo 的
fingerprint 决定重编范围。
