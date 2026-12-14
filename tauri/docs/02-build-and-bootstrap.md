---
doc_id: 02-bootstrap
title: 构建期生成与进程启动
owner: bootstrap
status: done
confidence: medium
generated_at: 2026-12-14
---

# 构建期生成与进程启动（02 · bootstrap）

## 一、一句话定位

本文讲清 **`tauri.conf.json` 如何被"烧进"二进制**（`tauri-build` → `tauri-codegen` → `tauri-macros` 三段），
以及 **进程启动的最初一公里**：`Builder::default()` → 各 setter 累积 → `Builder::build` 造出
`AppManager`/`App`/`AppHandle` → `App::run` → `Runtime::run`。

**不讲**：事件循环内部的 `Message` 泵与 `run_on_main_thread` 的死锁语义（03）、窗口/视图对象的创建细节（04）、
IPC 与 ACL 的运行时判定（01）、插件系统细节（07）。本文定义的 `Context` / `App` / `AppHandle` / `AppManager` /
`Runtime` 是其余 11 篇的公共词汇表。

> **confidence = medium 的原因**：三段走查与所有结构体定义均为逐行读源码所得（源码行号已机械校验），
> 但"改配置为何必须重新编译"这一条依赖 cargo fingerprint 规则，本机无 `cargo` 无法实证（见第七节）。
> 其余步骤按 high 读。

---

## 二、主时序图

```mermaid
sequenceDiagram
    autonumber
    participant Cargo as cargo
    participant BS as build.rs<br/>(tauri-build)
    participant CG as tauri-codegen
    participant MC as tauri-macros
    participant Bin as 应用二进制
    participant B as Builder<R>
    participant M as AppManager<R>
    participant RT as Runtime (Wry)

    Note over Cargo,BS: 编译期：build script 先跑
    Cargo->>BS: 执行 build.rs → tauri_build::build() → try_build(Attributes)
    BS->>BS: read_from(tauri.conf.json + tauri.linux.conf.json)
    BS->>BS: 合并 TAURI_CONFIG(JSON Patch)
    BS-->>Cargo: cargo:rerun-if-changed=<conf 路径><br/>cargo:rustc-cfg=dev/desktop<br/>cargo:rustc-env=TAURI_ENV_TARGET_TRIPLE
    BS->>BS: acl::build() → OUT_DIR/{acl-manifests,capabilities}.json

    Note over Cargo,Bin: 编译期：宏在应用 crate 内展开
    Cargo->>MC: 展开 generate_context!()
    MC->>CG: get_config(path) 再次读盘
    MC->>CG: context_codegen(ContextData)
    CG->>CG: 打包 assets / 图标 / ACL / Config → TokenStream
    CG-->>Bin: quote!{ Context::new(Config{..}, ..) }（在 8MiB 线程里构造）
    Bin->>Bin: Context<R> 成为常量级数据

    Note over B,RT: 运行期：进程启动
    Bin->>B: Builder::default() 然后 .manage()/.invoke_handler()/.setup()..
    Bin->>B: run(context) → build(context)
    B->>M: AppManager::with_handlers(context, ..)
    B->>RT: R::new(RuntimeInitArgs{..})（必须主线程）
    B->>B: 组装 App{ runtime, setup, manager, handle }
    B->>M: register_core_plugins() / manage(Env, Scopes, ..) / initialize_plugins()
    Bin->>RT: App::run(cb) → Runtime::run(make_run_event_loop_callback(cb))
    RT-->>B: RunEvent::Ready（首次 NewEvents(StartCause::Init)）
    B->>B: fn setup(app)：先建 app.windows 里的窗口 → assets.setup → 用户 setup hook
```

---

## 三、关键数据结构

| 结构体 | 所在文件:行 | 作用 |
| --- | --- | --- |
| `ContextData` | [context.rs:34](../../../tauri/crates/tauri-codegen/src/context.rs#L34) | `context_codegen` 的唯一入参：`dev`/`config`/`config_parent`/`root`/`capabilities`/`assets`/`test` |
| `Context<R>` | [lib.rs:360-374](../../../tauri/crates/tauri/src/lib.rs#L360-L374) | 编译期生成、运行期只读（除 `config_mut`）的应用上下文：`config`/`assets`/`default_window_icon`/`app_icon`/`tray_icon`/`package_info`/`pattern`/`runtime_authority`/`plugin_global_api_scripts`，`dev` 下多一个 `config_parent` |
| `PackageInfo` | [lib.rs:50-61](../../../tauri/crates/tauri-utils/src/lib.rs#L50-L61) | `name`/`version`/`authors`/`description`/`crate_name`，其中后三项是 `env!` 常量 |
| `RuntimeAuthority` | [authority.rs:28-35](../../../tauri/crates/tauri/src/ipc/authority.rs#L28-L35) | 编译期解析好的 ACL：`allowed_commands`/`denied_commands`/`scope_manager` |
| `Pattern` | [pattern.rs:17-37](../../../tauri/crates/tauri/src/pattern.rs#L17-L37) | `Brownfield` 或 `Isolation{assets, schema, key, crypto_keys}` |
| `EmbeddedAssets` | [embedded_assets.rs:78-81](../../../tauri/crates/tauri-codegen/src/embedded_assets.rs#L78-L81) | 前端资源的 key →（原始路径，OUT_DIR 内校验和文件）映射 + CSP hashes |
| `Builder<R>` | [app.rs:1684-1749](../../../tauri/crates/tauri/src/app.rs#L1684-L1749) | 启动前所有配置的暂存器；字段即"可配置项清单" |
| `AppManager<R>` | [manager/mod.rs:188-228](../../../tauri/crates/tauri/src/manager/mod.rs#L188-L228) | 运行期真正的全局单例（被 `Arc` 持有）：window/webview/tray/menu 管理器、`plugins`、`state`、`config`、`assets` |
| `App<R>` | [app.rs:858-864](../../../tauri/crates/tauri/src/app.rs#L858-L864) | `runtime: Option<R>` + `setup: Option<SetupHook<R>>` + `manager` + `handle` + `ran_setup` |
| `AppHandle<R>` | [app.rs:410-414](../../../tauri/crates/tauri/src/app.rs#L410-L414) | `runtime_handle: R::Handle` + `Arc<AppManager<R>>` + `event_loop: Arc<Mutex<EventLoop>>`（只存主线程 id） |
| `RuntimeInitArgs` | [lib.rs:450-461](../../../tauri/crates/tauri-runtime/src/lib.rs#L450-L461) | 建运行时所需的一切：Linux 上是 `app_id`，Windows 上是 `msg_hook`，其余平台是空结构 |
| `StateManager` | [state.rs:107-109](../../../tauri/crates/tauri/src/state.rs#L107-L109) | `Mutex<HashMap<TypeId, Box<dyn Any + Send + Sync>>>`，按类型唯一 |
| `Attributes` | [lib.rs:479](../../../tauri/crates/tauri-build/src/lib.rs#L479) | build.rs 可配置项：`config_path`/`capabilities_path_pattern`/`app_manifest`/`inlined_plugins`/`windows_attributes`/`codegen` |

---

## 四、逐步走查

### 第一段：`tauri-build` —— build script（唯一"能被 cargo 听见"的环节）

1. 应用 `build.rs` 只写一行 `tauri_build::build()`。[lib.rs:647](../../../tauri/crates/tauri-build/src/lib.rs#L647)
   它调 `try_build(Attributes::default())`，失败时打印错误并 `std::process::exit(1)`；
   而 [lib.rs:665](../../../tauri/crates/tauri-build/src/lib.rs#L665) 本身返回 `Result`，`Attributes` 可定制。

2. **先定义 cfg 别名**：`desktop` / `mobile` 由 `CARGO_CFG_TARGET_OS` 决定，
   `dev` 由 [lib.rs:619-623](../../../tauri/crates/tauri-build/src/lib.rs#L619-L623) 决定——它读的是
   `DEP_TAURI_DEV`，即 `tauri` crate 的 build script 打印的 `cargo:dev=<bool>`（见
   [build.rs:265](../../../tauri/crates/tauri/build.rs#L265)，其值来自 `custom-protocol` feature 取反）。
   别名通过 [lib.rs:304-309](../../../tauri/crates/tauri-build/src/lib.rs#L304-L309) 打印 `cargo:rustc-check-cfg` + `cargo:rustc-cfg`。

3. **读配置**：config 根目录是 `env::current_dir()`（build script 的 cwd 就是 crate 目录）
   [lib.rs:686-687](../../../tauri/crates/tauri-build/src/lib.rs#L686-L687)，然后
   [lib.rs:689](../../../tauri/crates/tauri-build/src/lib.rs#L689) 读 `tauri.conf.json`
   并合并平台文件（`tauri.linux.conf.json`，命名见 [parse.rs:51-58](../../../tauri/crates/tauri-utils/src/config/parse.rs#L51-L58)）。

4. **注册依赖 + 注入覆盖**：对读到的每个配置文件打印 `cargo:rerun-if-changed`
   [lib.rs:691-693](../../../tauri/crates/tauri-build/src/lib.rs#L691-L693)；若存在 `TAURI_CONFIG`
   环境变量（CLI 的 `--config` 会设），用 `json_patch::merge` 合并
   [lib.rs:694-698](../../../tauri/crates/tauri-build/src/lib.rs#L694-L698)，再 `serde_json::from_value::<Config>`。

5. **ACL 与 capability 落盘**：[acl.rs:408](../../../tauri/crates/tauri-build/src/acl.rs#L408)
   解析插件 manifest、app manifest、`capabilities/` 目录，产出
   `OUT_DIR/acl-manifests.json` 与 `OUT_DIR/capabilities.json`
   （[acl.rs:433](../../../tauri/crates/tauri-build/src/acl.rs#L433)、[acl.rs:473](../../../tauri/crates/tauri-build/src/acl.rs#L473)，
   文件名常量见 [acl/mod.rs:50-52](../../../tauri/crates/tauri-utils/src/acl/mod.rs#L50-L52)）。
   注意 capability 目录也被注册为 watch 路径 [acl.rs:457](../../../tauri/crates/tauri-build/src/acl.rs#L457)。

6. **导出环境变量**：`cargo:rustc-env=TAURI_ENV_TARGET_TRIPLE=...`
   [lib.rs:740](../../../tauri/crates/tauri-build/src/lib.rs#L740)，并额外 `unsafe { env::set_var }`
   让同一进程内的 codegen 路径也能读到 [lib.rs:743](../../../tauri/crates/tauri-build/src/lib.rs#L743)。
   紧接着把 `externalBin` 与 `resources` 拷到 target 目录旁
   [lib.rs:748-775](../../../tauri/crates/tauri-build/src/lib.rs#L748-L775)。

7. **可选：在 build script 里跑 codegen**。仅当 `Attributes::codegen` 被设置（`codegen` feature）
   [lib.rs:935-941](../../../tauri/crates/tauri-build/src/lib.rs#L935-L941)，走
   [context.rs:84](../../../tauri/crates/tauri-build/src/codegen/context.rs#L84)，
   把 TokenStream 写进 `OUT_DIR/tauri-build-context.rs` [context.rs:161-173](../../../tauri/crates/tauri-build/src/codegen/context.rs#L161-L173)，
   应用侧改用 [lib.rs:310-314](../../../tauri/crates/tauri/src/lib.rs#L310-L314) 的 `include!` 引入。
   **这是可选路径**，默认 `build.rs` 并不生成 `Context`——它只准备 ACL/环境变量/资源。

### 第二段：`tauri-codegen` —— 把配置变成 TokenStream

8. 宏入口先取配置。[lib.rs:284](../../../tauri/crates/tauri-macros/src/lib.rs#L284) 解析
   [context.rs:16](../../../tauri/crates/tauri-macros/src/context.rs#L16)（config 路径 / root / capabilities / assets / test），
   默认配置路径是 **`CARGO_MANIFEST_DIR/tauri.conf.json`**
   [context.rs:126-132](../../../tauri/crates/tauri-macros/src/context.rs#L126-L132)。

9. [context.rs:151](../../../tauri/crates/tauri-macros/src/context.rs#L151) 调
   [lib.rs:60](../../../tauri/crates/tauri-codegen/src/lib.rs#L60)：
   再次 `read_from` [lib.rs:83-84](../../../tauri/crates/tauri-codegen/src/lib.rs#L83-L84)、
   再次合并 `TAURI_CONFIG` [lib.rs:86-90](../../../tauri/crates/tauri-codegen/src/lib.rs#L86-L90)。
   **配置在编译期被读了两次**（build script 一次、宏展开一次），两次的输入基本一致但不是同一份内存。

10. 组装 `ContextData`：`dev` 取 `cfg!(not(feature = "custom-protocol"))`
    [context.rs:155](../../../tauri/crates/tauri-macros/src/context.rs#L155)，
    `root` 默认 `::tauri`。然后调
    [context.rs:134](../../../tauri/crates/tauri-codegen/src/context.rs#L134)。

11. `context_codegen` 内部逐块生成 token：

    - **assets**：生产构建把 `frontendDist` 目录/文件列表交给 `EmbeddedAssets::new`
      [context.rs:176-207](../../../tauri/crates/tauri-codegen/src/context.rs#L176-L207)。dev + `devUrl` 时直接给空 `EmbeddedAssets`。
      每个资源在 `ToTokens` 里变成两条 `include_bytes!`
      [embedded_assets.rs:394-407](../../../tauri/crates/tauri-codegen/src/embedded_assets.rs#L394-L407)：
      一条指向原始文件（只为让 cargo 记依赖，靠死代码消除丢弃），一条指向 `OUT_DIR` 里以 blake3 校验和命名的副本
      （[lib.rs:151](../../../tauri/crates/tauri-codegen/src/lib.rs#L151)、[lib.rs:180-185](../../../tauri/crates/tauri-codegen/src/lib.rs#L180-L185)）。
    - **图标**：Windows 用资源内嵌 `default_window_icon_from_app_icon_resource()`，其他平台把 PNG 嵌成 `image::Image`
      [context.rs:211-226](../../../tauri/crates/tauri-codegen/src/context.rs#L211-L226)。
    - **package_info**：`productName`/`version` 缺省时回落到 `env!("CARGO_PKG_*")`
      [context.rs:250-269](../../../tauri/crates/tauri-codegen/src/context.rs#L250-L269)。
    - **ACL**：从 `OUT_DIR` 读回 `acl-manifests.json`/`capabilities.json`，`Resolved::resolve` 后
      生成 `runtime_authority!(acl_tokens, resolved)` [context.rs:377-410](../../../tauri/crates/tauri-codegen/src/context.rs#L377-L410)。
      这个宏在 `dynamic-acl`/`debug_assertions` 下保留整份原始 ACL，release 下只保留 `Resolved`
      [authority.rs:77-101](../../../tauri/crates/tauri/src/ipc/authority.rs#L77-L101)。
    - **Config 本身**：`Config` 实现了 `ToTokens`（[config.rs:5611-5637](../../../tauri/crates/tauri-utils/src/config.rs#L5611-L5637)），
      用 `literal_struct!` 把每个字段写成字面量结构体表达式。这就是"配置固化"的物理形态。

12. 最终拼出 [context.rs:432-474](../../../tauri/crates/tauri-codegen/src/context.rs#L432-L474)：

    ```rust
    fn inner<R: Runtime, A: Assets<R> + 'static>(assets: A) -> Context<R> {
      let thread = std::thread::Builder::new()
        .name("generated tauri context creation".into())
        .stack_size(8 * 1024 * 1024)
        .spawn(move || { /* #context */ })...;
      match thread.join() { Ok(c) => c, Err(_) => std::process::exit(101) }
    }
    inner(#assets)
    ```

    两层包装都反直觉：**外面套一层 `fn inner` 是为了让 rust-analyzer 变快**（源码注释明说），
    **里面套 8MiB 线程是为了防止构造 `Config` 字面量时爆栈**；panic 不 unwinding，直接 `exit(101)`。
    dev 构建还会附上 `context.with_config_parent(...)` [context.rs:423-430](../../../tauri/crates/tauri-codegen/src/context.rs#L423-L430)。

13. 宏失败时不是 panic，而是返回 `quote!(compile_error!(#error))`
    [context.rs:165-168](../../../tauri/crates/tauri-macros/src/context.rs#L165-L168)——所以配置错误表现为普通编译错误。

### 第三段：运行期 —— `Builder` → `App` → `Runtime`

14. `Builder::default()` 等价于 `Builder::<Wry>::new()`
    （[app.rs:1765-1777](../../../tauri/crates/tauri/src/app.rs#L1765-L1777)）。
    [app.rs:1781-1820](../../../tauri/crates/tauri/src/app.rs#L1781-L1820) 全部字段给默认值：

    - `invoke_key`：每次进程启动随机生成（[lib.rs:1265](../../../tauri/crates/tauri/src/lib.rs#L1265)），
      并立刻渲染进 `invoke_initialization_script`；
    - `setup`: `Box::new(|_| Ok(()))`（空 hook）；
    - `invoke_handler`: `Box::new(|_| false)`（不处理任何命令）；
    - `state: StateManager::new()`（空表）。

    **必需步骤只有一步：`.run(context)` 或 `.build(context)`**。其余 setter 全是可选。
    常见组合是 `.manage(...)`（[app.rs:2184-2194](../../../tauri/crates/tauri/src/app.rs#L2184-L2194)，
    重复类型直接 `assert!` panic）+ `.invoke_handler(...)`（[app.rs:1852-1858](../../../tauri/crates/tauri/src/app.rs#L1852-L1858)）
    + `.setup(...)`（[app.rs:1967-1973](../../../tauri/crates/tauri/src/app.rs#L1967-L1973)）+ `.plugin(...)`
    （[app.rs:2091-2103](../../../tauri/crates/tauri/src/app.rs#L2091-L2103)）。
    所有 setter 都是 `mut self -> Self` 的纯状态搬运，不产生任何副作用（`manage` 除外：它当场写进 `StateManager`）。

15. [app.rs:2537](../../../tauri/crates/tauri/src/app.rs#L2537) 是真正的"分水岭"，顺序不可换：

    1. 把 `Context` 和所有 builder 字段交给
       [mod.rs:259](../../../tauri/crates/tauri/src/manager/mod.rs#L259)。这里做的是**字段搬迁**：
       `context.runtime_authority` → `Mutex<RuntimeAuthority>`，`context.state` → `Arc<StateManager>`，
       `context.assets` 装箱保存，`context.pattern` → `Arc<Pattern>`
       （[manager/mod.rs:301-352](../../../tauri/crates/tauri/src/manager/mod.rs#L301-L352)）。
       一个反直觉点：isolation 的 `key` 会在这里**重新随机**覆盖编译期生成的值
       [manager/mod.rs:284-288](../../../tauri/crates/tauri/src/manager/mod.rs#L284-L288)。
    2. 组 `RuntimeInitArgs`（Linux 的 `app_id` 来自 `config.app.enable_gtk_app_id ? identifier : None`）
       [app.rs:2581-2610](../../../tauri/crates/tauri/src/app.rs#L2581-L2610)。
    3. 在建运行时**之前**改环境变量：Windows 的 `WEBVIEW2_BROWSER_EXECUTABLE_FOLDER`、
       Linux 的 `GST_PLUGIN_PATH` / `WEBKIT_GST_ALLOWED_URI_PROTOCOLS`
       （[app.rs:2640-2734](../../../tauri/crates/tauri/src/app.rs#L2640-L2734) 的注释反复强调 "before the Runtime is created"）。
    4. `R::new(runtime_args)`（或 `.any_thread()` 时 `R::new_any_thread`）
       [app.rs:2736-2743](../../../tauri/crates/tauri/src/app.rs#L2736-L2743) —— **这是主线程要求的来源**：
       [lib.rs:475](../../../tauri/crates/tauri-runtime/src/lib.rs#L475) 的文档就是 "Must be used on the main thread"。
    5. 给 muda / tray_icon 装全局事件处理器，通过 `runtime.create_proxy()` 把事件塞回主循环
       [app.rs:2748-2764](../../../tauri/crates/tauri/src/app.rs#L2748-L2764)。
    6. 组装 `App` [app.rs:2770-2782](../../../tauri/crates/tauri/src/app.rs#L2770-L2782)：
       `runtime: Some(runtime)`、`setup: Some(self.setup)`、`manager: manager.clone()`、
       `handle: AppHandle{ runtime_handle, manager, event_loop: Arc::new(Mutex::new(EventLoop{ main_thread_id })) }`、
       `ran_setup: false`。
    7. [app.rs:1387-1400](../../../tauri/crates/tauri/src/app.rs#L1387-L1400) 注册 9 个核心插件
       （path/event/window/webview/app/resources/image 无条件，menu/tray 按平台与 feature 条件编译）。注意 `AppHandle::plugin`
       是**立即初始化**并注册（[app.rs:648-654](../../../tauri/crates/tauri/src/app.rs#L648-L654)），
       而 `Builder::plugin` 只是塞进 `PluginStore`，攒到第 9 步统一初始化。
    8. 补齐内建 managed state：`Env` [app.rs:2802](../../../tauri/crates/tauri/src/app.rs#L2802)、
       `Scopes`（asset protocol 作用域）
       [app.rs:2804-2810](../../../tauri/crates/tauri/src/app.rs#L2804-L2810)、
       `ChannelDataIpcQueue` [app.rs:2812](../../../tauri/crates/tauri/src/app.rs#L2812)。
       然后是配置里的默认 tray 图标 [app.rs:2818-2846](../../../tauri/crates/tauri/src/app.rs#L2818-L2846)。
    9. [app.rs:2848](../../../tauri/crates/tauri/src/app.rs#L2848) →
       [mod.rs:500-506](../../../tauri/crates/tauri/src/manager/mod.rs#L500-L506)，
       逐个调用 `Plugin::initialize`。**插件的 `setup` 回调就是在这里跑的**，所以
       `PathResolver` 这类 state 是插件 setup 里 `app.manage(...)` 进去的
       （例：[path/plugin.rs:243-256](../../../tauri/crates/tauri/src/path/plugin.rs#L243-L256)）。
    10. 返回 `App<R>`。到这一步**窗口还没创建、事件循环还没跑**。

16. [app.rs:2857-2860](../../../tauri/crates/tauri/src/app.rs#L2857-L2860) 是
    `self.build(context)?.run(|_, _| {})` —— 即"build 后立刻 run，且不关心任何事件"。

17. [app.rs:1513-1521](../../../tauri/crates/tauri/src/app.rs#L1513-L1521)：
    先刷新 `main_thread_id`，再 `self.runtime.take().unwrap().run(make_run_event_loop_callback(callback))`。
    回调签名是 `F: FnMut(&AppHandle<R>, RunEvent) + 'static`；
    传给运行时的是 [app.rs:1562-1628](../../../tauri/crates/tauri/src/app.rs#L1562-L1628)
    产出的 `impl FnMut(RuntimeRunEvent<EventLoopMessage>)`——即
    **`tauri_runtime::RunEvent` → `tauri::RunEvent` 的一次翻译**（[app.rs:2945-2949](../../../tauri/crates/tauri/src/app.rs#L2945-L2949)）。
    底层签名见 [lib.rs:586-587](../../../tauri/crates/tauri-runtime/src/lib.rs#L586-L587)，
    Wry 实现是 `event_loop.run(event_handler)`
    （[lib.rs:3333-3337](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L3333-L3337)）。

18. **setup hook 的真正触发点在事件循环里**，不在 `build`。Wry 收到
    `Event::NewEvents(StartCause::Init)` 时回 `RunEvent::Ready`
    （[lib.rs:3851-3853](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L3851-L3853)），
    tauri 侧在 [app.rs:1571-1577](../../../tauri/crates/tauri/src/app.rs#L1571-L1577) 捕获 `Ready` 并调用
    [app.rs:2929-2943](../../../tauri/crates/tauri/src/app.rs#L2929-L2943)。该函数顺序固定：

    1. `ran_setup = true`；
    2. **按 `config.app.windows` 逐个建窗口**（`filter(|w| w.create)`，[app.rs:2932-2934](../../../tauri/crates/tauri/src/app.rs#L2932-L2934)）；
    3. `app.manager.assets.setup(app)`（[app.rs:2936](../../../tauri/crates/tauri/src/app.rs#L2936)）；
    4. 最后才跑用户 `.setup(...)` 闭包，失败即 `panic!("Failed to setup app: {e}")`
       （[app.rs:1572-1574](../../../tauri/crates/tauri/src/app.rs#L1572-L1574)）。

    所以：**用户在 `.setup` 里能拿到窗口，是因为窗口在第 2 步已经建好了；但插件 initialize 早于这一切。**

---

## 五、handoff

| 方向 | 内容 | 对应符号 |
| --- | --- | --- |
| **H1 交出（给 03/04/05/06/07/08/11/12）** | "应用上下文"的完整词汇：编译期产出的不可变 `Context`、运行期单例 `AppManager`、可 `Clone` 的 `AppHandle`、只在主线程存在的 `App`、以及 `Manager`/`ManagerBase` 两层 trait | [lib.rs:360-374](../../../tauri/crates/tauri/src/lib.rs#L360-L374)、[manager/mod.rs:188](../../../tauri/crates/tauri/src/manager/mod.rs#L188)、[app.rs:410](../../../tauri/crates/tauri/src/app.rs#L410)、[app.rs:858](../../../tauri/crates/tauri/src/app.rs#L858)、[lib.rs:553](../../../tauri/crates/tauri/src/lib.rs#L553)、[lib.rs:1089](../../../tauri/crates/tauri/src/lib.rs#L1089) |
| **H2 交出（给 03）** | `RuntimeInitArgs` 的构造点（谁在什么时机填 `app_id` / `msg_hook`） | [app.rs:2581-2610](../../../tauri/crates/tauri/src/app.rs#L2581-L2610)、[lib.rs:450-461](../../../tauri/crates/tauri-runtime/src/lib.rs#L450-L461) |
| **H2 交出（给 03）** | `RunEvent` 的消费点：`RuntimeRunEvent` → `tauri::RunEvent` 的翻译函数，以及 `Ready`/`Exit` 两个被 02 特判的分支 | [app.rs:1562-1628](../../../tauri/crates/tauri/src/app.rs#L1562-L1628)、[app.rs:2945-2949](../../../tauri/crates/tauri/src/app.rs#L2945-L2949) |
| **H2 交出（给 03）** | `Message<T>` 之前的那一层：`create_proxy().send_event(EventLoopMessage::*)` 是 tauri crate 唯一往主循环塞东西的入口（muda/tray 用它） | [app.rs:2748-2764](../../../tauri/crates/tauri/src/app.rs#L2748-L2764)、[lib.rs:264-272](../../../tauri/crates/tauri/src/lib.rs#L264-L272)、[lib.rs:445-447](../../../tauri/crates/tauri-runtime/src/lib.rs#L445-L447) |
| **H1 交出（给 05/12）** | `Context::runtime_authority` 与 `AppManager.runtime_authority` 是同一个东西的两个阶段（编译期 `Resolved` → 运行期 `Mutex`） | [context.rs:410](../../../tauri/crates/tauri-codegen/src/context.rs#L410)、[manager/mod.rs:302](../../../tauri/crates/tauri/src/manager/mod.rs#L302) |
| **收下（来自 09 CLI）** | CLI 注入 `TAURI_CONFIG`（JSON Patch）与 `tauri/custom-protocol` feature，两者都直接改变 `Context` 的内容 | [lib.rs:694-698](../../../tauri/crates/tauri-build/src/lib.rs#L694-L698)、[rust.rs:511-512](../../../tauri/crates/tauri-cli/src/interface/rust.rs#L511-L512) |
| **收下（来自 10 打包）** | `bundle` 段被 build script 消费（`externalBin`/`resources`/`icon`/`frameworks`），不进二进制 | [lib.rs:748-793](../../../tauri/crates/tauri-build/src/lib.rs#L748-L793) |

---

## 六、读源码时的坑

### 坑 1：`tauri.conf.json` 是**纯编译期**输入，运行期连文件都不存在

运行期没有任何代码去读 `tauri.conf.json`：`Context::config` 是宏展开出来的字面量 `Config` 表达式
（[config.rs:5611-5637](../../../tauri/crates/tauri-utils/src/config.rs#L5611-L5637)），
`AppManager.config` 只是把它搬了个家（[manager/mod.rs:339](../../../tauri/crates/tauri/src/manager/mod.rs#L339)）。
唯一在运行期碰磁盘的"配置派生行为"是 dev 模式下按 `frontendDist` 目录直接读前端文件
（[app.rs:367-393](../../../tauri/crates/tauri/src/app.rs#L367-L393)），且它依赖 `config_parent`，
而这个字段本身是 `#[cfg(dev)]` 才存在的（[lib.rs:362-363](../../../tauri/crates/tauri/src/lib.rs#L362-L363)）。

**"改完必须重新 cargo build"的完整因果链**（本仓库未编译，以下为静态推断，标注：medium）：

1. `tauri-build` 把 `tauri.conf.json` / `tauri.linux.conf.json` / `capabilities/` 打成 `cargo:rerun-if-changed`
   （[lib.rs:691-693](../../../tauri/crates/tauri-build/src/lib.rs#L691-L693)、[acl.rs:457](../../../tauri/crates/tauri-build/src/acl.rs#L457)），
   所以配置一变，build script 重跑；
2. build script 重跑后重写 `OUT_DIR/acl-manifests.json`、`OUT_DIR/capabilities.json`，并重新打印
   `cargo:rustc-env` / `cargo:rustc-cfg`；
3. 但**真正把 Config 固化进二进制的是宏展开**：`generate_context!` 在应用 crate 编译时再次 `get_config()` 读盘
   （[lib.rs:60-101](../../../tauri/crates/tauri-codegen/src/lib.rs#L60-L101)），生成新的字面量。
4. 关键点：**proc macro 无法向 cargo 声明文件依赖**。全仓库没有任何 `proc_macro::tracked_path` /
   `tracked_env` 调用（已 grep 确认），`tauri-codegen` 也不打印任何 `cargo:` 指令。
   宏之所以会被重新展开，靠的是第 1~2 步把 build script 变脏从而让 crate 重新编译。

所以：**从文件到二进制，中间被固化成三样东西**——`Config` 的 `TokenStream` 字面量、
`EmbeddedAssets` 里每个资源的一条 `include_bytes!(OUT_DIR/<blake3>)`（资源字节被拷进 `OUT_DIR`，
再由 `include_bytes!` 编进二进制，[embedded_assets.rs:394-407](../../../tauri/crates/tauri-codegen/src/embedded_assets.rs#L394-L407)）、
以及 `RuntimeAuthority` 的 `Resolved` 常量。

**顺带一个真实差异**：build script 从 `env::current_dir()` 找配置
（[lib.rs:686](../../../tauri/crates/tauri-build/src/lib.rs#L686)），
而宏从 `CARGO_MANIFEST_DIR` 找（[context.rs:126-132](../../../tauri/crates/tauri-macros/src/context.rs#L126-L132)）。
正常 `cargo build` 下两者相同；一旦你在 build.rs 里 `set_current_dir`，或把 `generate_context!` 写在
不同 crate 里（Tauri 自己的测试就这么干），两者会指向不同文件。

### 坑 2：`generate_context!` 里的 `dev` 是在 **tauri-macros 自己的 cfg** 下求值的

[context.rs:155](../../../tauri/crates/tauri-macros/src/context.rs#L155) 写的是
`dev: cfg!(not(feature = "custom-protocol"))`。这行代码属于 `tauri-macros` crate，
`feature = "custom-protocol"` 指的是 **tauri-macros 的 feature**
（[tauri-macros/Cargo.toml](../../../tauri/crates/tauri-macros/Cargo.toml) 里 `custom-protocol = []`），
再由 `tauri/custom-protocol = ["tauri-macros/custom-protocol"]`
（[tauri/Cargo.toml:212](../../../tauri/crates/tauri/Cargo.toml#L212)）转发。

推论：`dev` 不是"你的 app crate 有没有开某个 feature"，而是"编译 tauri-macros 时 feature 是否被统一打开"。
而 CLI 的 `tauri build` 正是通过无条件 `features.push("tauri/custom-protocol")`
（[rust.rs:512](../../../tauri/crates/tauri-cli/src/interface/rust.rs#L512)）把 `dev` 关掉的。
**直接 `cargo build --release` 而不经 CLI，`dev` 仍然是 true**——这解释了为什么有人手动 release 构建后
还在跑 devUrl。

### 坑 3：`App`、`AppHandle`、`AppManager` 是三种"所有权阶段"，不是三种"API 风格"

- `AppManager` 才是**唯一存续的实体**（`Arc` 持有，能跨线程共享；[manager/mod.rs:188](../../../tauri/crates/tauri/src/manager/mod.rs#L188)）。
- `AppHandle` = `AppManager` + `R::Handle`（运行时代理）+ 主线程 id（[app.rs:410-414](../../../tauri/crates/tauri/src/app.rs#L410-L414)）。
  它 `Clone`、`Send`，所以命令处理函数里拿到的都是它。
- `App` = `Option<R>`（**运行时的所有者**）+ 尚未执行的 setup hook + 一个 `AppHandle`
  （[app.rs:858-864](../../../tauri/crates/tauri/src/app.rs#L858-L864)）。

反直觉之处在于：`App::run` 会 `runtime.take()` 把运行时**移进** `EventLoop`，此后 `App.runtime == None`，
于是 `ManagerBase::runtime()` 从 `RuntimeOrDispatch::Runtime(r)` 退化成 `self.handle.runtime()`
（[app.rs:891-897](../../../tauri/crates/tauri/src/app.rs#L891-L897)）→ 即
`RuntimeOrDispatch::RuntimeHandle`（[app.rs:835-837](../../../tauri/crates/tauri/src/app.rs#L835-L837)）。
同一段用户代码，在 `run` 之前和之后走的是 `RuntimeOrDispatch` 的不同分支。

`RuntimeOrDispatch` 有三个变体（[lib.rs:1077-1086](../../../tauri/crates/tauri/src/lib.rs#L1077-L1086)）：
`Runtime(&R)`（持有运行时的 `App`）、`RuntimeHandle(R::Handle)`（`AppHandle`）、
`Dispatch(R::WindowDispatcher)`（`Window`/`Webview`/`WebviewWindow`，见
[window/mod.rs:1091-1093](../../../tauri/crates/tauri/src/window/mod.rs#L1091-L1093)）。
"为什么有的 API 只能在主线程调"的答案在这里：窗口对象只握有 `WindowDispatcher`，
它只能把请求**排队**送进主循环；而 `Runtime::new` 要求主线程是因为 tao 的 `EventLoop` 本身有线程亲和性
（[tauri-runtime/src/lib.rs:475](../../../tauri/crates/tauri-runtime/src/lib.rs#L475)）。
例外开关：Linux/Windows 上 `.any_thread()` 会走 `new_any_thread`
（[app.rs:2736-2743](../../../tauri/crates/tauri/src/app.rs#L2736-L2743)），macOS 上该 setter 根本不存在
（[app.rs:1829-1835](../../../tauri/crates/tauri/src/app.rs#L1829-L1835)）。

### 坑 4：`Context` 不是只读的，`config` 虽然在编译期固化，运行期仍可改

`Context::config` 是 `pub(crate)`，但提供了
[lib.rs:440-442](../../../tauri/crates/tauri/src/lib.rs#L440-L442)。文档注释里的用例就是
"在 `Builder` 之前按环境变量改 `appDirectoriesOverride`"。同理
`package_info_mut`、`set_assets`、`set_default_window_icon`、`set_tray_icon` 都存在
（[lib.rs:452-494](../../../tauri/crates/tauri/src/lib.rs#L452-L494)）。
所以准确说法是：**编译期固化的是"默认值"，运行期在 `build()` 之前还有一次改写窗口**。

### 坑 5：managed state 有三条注册路径，panic 行为还不一致

| 路径 | 时机 | 重复注册行为 |
| --- | --- | --- |
| `Builder::manage`（[app.rs:2184-2194](../../../tauri/crates/tauri/src/app.rs#L2184-L2194)） | 编译期之后、build 之前 | **`assert!` panic** |
| `Manager::manage`（[lib.rs:717-722](../../../tauri/crates/tauri/src/lib.rs#L717-L722)） | 任意时刻（setup/命令里） | 返回 `false`，保留旧值 |
| 框架自己（`Env`/`Scopes`/`ChannelDataIpcQueue`/`PathResolver`） | `Builder::build` 第 8 步 或 插件 initialize | 同 `Manager::manage` |

底层都是 [state.rs:118-127](../../../tauri/crates/tauri/src/state.rs#L118-L127)：按 `TypeId` 存，
`contains_key` 命中就什么都不做。`State` guard 的取用是 `try_get`
（[state.rs:149-159](../../../tauri/crates/tauri/src/state.rs#L149-L159)），
里面有一处 `unsafe { &*(value as *const T) }` 把引用生命周期硬拉到 `StateManager` 的整个生命周期——
这就是 `Manager::unmanage` 被标 deprecated + unsafe 的原因
（[lib.rs:740-750](../../../tauri/crates/tauri/src/lib.rs#L740-L750)）。

### 坑 6：`Builder::run` 把回调**直接丢掉**

[app.rs:2857-2860](../../../tauri/crates/tauri/src/app.rs#L2857-L2860) 是
`self.build(context)?.run(|_, _| {})`。所以用 `Builder::run` 时，你**收不到**任何
`RunEvent`（包括 `ExitRequested`，也就无法 `prevent_exit`）。要干预退出必须用
`Builder::build(context)?.run(cb)` 两段式。而且 `App::run` 永不返回
（[app.rs:1493](../../../tauri/crates/tauri/src/app.rs#L1493) 的文档明确写"never returns"），
需要善后代码得用 `run_return`（[app.rs:1552](../../../tauri/crates/tauri/src/app.rs#L1552)）。

---

## 七、未确认项

- **cargo 是否在"build script 重跑但 stdout 未变"时仍然重编 crate**：本文按"build script 变脏 ⇒ crate 重编"
  叙述（坑 1），但这是对 cargo fingerprint 规则的静态推断，本机无 cargo 无法实证。若你的配置改动只影响
  `Config` 字面量而不影响 build script 的任何输出（例如只改 `app.windows[].title`），理论上存在
  "宏未重新展开 → 旧标题"的风险窗口；实践中 Tauri 的 `windows` 段不参与 ACL，属于这类情况。
- **`Context` 构造在 8MiB 线程里的真实必要性**：源码只留了 `spawn` + `stack_size`，没有注释说明是哪个
  字段最深（`Config` 字面量嵌套很深是合理猜测，未确认）。
