---
doc_id: 00-overview
title: Tauri v2 全链路总览
owner: lead
status: done
confidence: medium
generated_at: 2026-12-14
repo: /home/edwin/SourceCode/tauri
version: 2.13.1
commit: f5702eddf
---

# Tauri v2 全链路总览（00-overview）

> 本文**不产生新结论**，只做路由：把 12 份流程文档按「一次 invoke 的真实生命周期」和
> 「一次构建的真实生命周期」两条时间线串起来，每个节点标注「详见 0X」。
> 要看论证与行号，请跳到对应文档。
> 源码根 `/home/edwin/SourceCode/tauri`，Tauri `2.13.1`，`dev` @ `f5702eddf`。

---

## 0. 读之前必须知道的三件事

1. **本仓库没有编译过，也跑不起来。** 无 `target/`，本机 `cargo`/`rustc`/`pnpm` 均不在 PATH
   （只有 node v24.15.0）。所以这 12 篇全部是**静态阅读**的产物，
   没有一行「实测表明」。凡是没有实证的结论都标了 `confidence: medium`，
   并在各自的「坑」小节里注明是推断。
   这与 [`../vue/docs/10-reactivity-playground.md`](../../vue/docs/10-reactivity-playground.md)
   那套「再开一个 Agent 真跑实验」的做法不同——本仓库的实验成本是整套系统 WebView 依赖，故明确放弃。
2. **有两类完全不同的时间线，混起来必错。** `tauri.conf.json` 是**编译期**输入（详见 [02](./02-build-and-bootstrap.md)）；
   `invoke` 是**运行期**行为（详见 [01](./01-ipc-and-acl.md)）。
   把「改配置要重新编译」和「改命令实现要重新编译」当成一回事，会得出错误的心智模型。
3. **`desktop` / `mobile` 不是 cargo 内建 cfg。** 它们由 `tauri-build` 在 build script 里用
   `rustc-cfg` 注入（详见 [12](./12-build-features-and-ci.md)）。
   所以在 `ra_ap_*` / rust-analyzer 里看到这些 cfg 未解析是正常的，不是代码坏了。

---

## 1. 一句话总览

Tauri 用一句话概括：**一个 Rust 进程，内嵌一个系统 WebView，两者之间走「自定义协议 + JSON」通信，
权限由编译期生成的 ACL 表在运行期逐条判定。**

它没有 localhost HTTP 服务器（资源经 `tauri://` / `asset://` 进程内响应，详见 [05](./05-protocol-and-assets.md)），
没有 JS 运行时（前端是你自己的打包产物，详见 [05](./05-protocol-and-assets.md)），
也没有虚拟化层（直接调 tao/wry，详见 [03](./03-runtime-and-eventloop.md)）。

---

## 2. 两棵时间线

### 2.1 构建期（`cargo build` 时，在开发者机器上）

```mermaid
flowchart TD
  A["tauri.conf.json"] --> B["tauri-build 的 build script<br/>try_build()"]
  B --> C["tauri-codegen::context_codegen()<br/>把配置与资源编译成 TokenStream"]
  C --> D["塞进 OUT_DIR<br/>Config 字面量 + include_bytes!(资源)"]
  D --> E["generate_context! 展开<br/>得到 Context&lt;R&gt;"]
  E --> F["用户 main() 里<br/>Builder::default().run(generate_context!())"]

  G["前端 dist/ 目录"] --> C
  H["capabilities/*.json<br/>+ permissions/*.toml"] --> C
  C --> I["RuntimeAuthority<br/>的 Resolved 常量"]

  style C fill:#ffeaa7
  style E fill:#74b9ff
```

**关键点**：`tauri-codegen` 是一个 **proc-macro 协作层**，它真正跑在 rustc 展开宏的时机，
不是在 build script 里。资源被 blake3 命名后 `include_bytes!` 进二进制。
这意味着**改一次 HTML 也要重新编译**（详见 [02](./02-build-and-bootstrap.md) 坑 1 与 [05](./05-protocol-and-assets.md) 步骤 3）。

| 阶段 | 负责 crate | 文档 |
| --- | --- | --- |
| build script 钩子 | `tauri-build` | [02](./02-build-and-bootstrap.md) |
| 配置/资源 → TokenStream | `tauri-codegen` | [02](./02-build-and-bootstrap.md) / [05](./05-protocol-and-assets.md) |
| 宏展开 | `tauri-macros` | [02](./02-build-and-bootstrap.md) |
| 权限表生成 | `tauri-utils::acl` | [01](./01-ipc-and-acl.md) / [07](./07-plugin-system.md) |

### 2.2 运行期（进程启动后）

```mermaid
sequenceDiagram
  participant U as 用户 main()
  participant B as Builder
  participant A as App / AppManager
  participant RT as Runtime(Wry)
  participant W as WebView
  participant JS as 前端 JS
  participant ACL as RuntimeAuthority

  U->>B: Builder::default()...run(context)
  B->>A: build(context) → App
  Note over A: 插件 initialize 在这里（早于窗口）
  B->>RT: App::run → Runtime::run（取走 runtime）
  RT->>RT: 事件循环启动，抛 RunEvent::Ready
  A->>W: 建配置里的窗口 + webview
  A->>A: 跑用户 setup hook（晚于建窗口）
  W->>JS: 加载 tauri://localhost/index.html
  JS->>W: fetch("ipc://localhost/<cmd>", POST)
  W->>A: handle_ipc_message（严格按源文件顺序 token 校验）
  A->>ACL: resolve_access(cmd, webview_label)
  alt 被拒
    ACL-->>JS: 403 / 静默挂起（两种不同失败形态）
  else 放行
    A->>A: run_invoke_handler → 命令体
    A-->>JS: HTTP body（大响应走 Channel 截流）
  end
```

**关键点**：`App::run` 会把 `App.runtime` 变成 `None`，此后同一份代码走
`RuntimeOrDispatch` 的不同分支（详见 [02](./02-build-and-bootstrap.md) 坑 3）。
这是理解「为什么某些 API 在 setup 里能调、在事件回调里不能调」的钥匙。

| 环节 | 文档 |
| --- | --- |
| `Builder` → `App` → `Runtime` 移交 | [02](./02-build-and-bootstrap.md) |
| 事件循环与 `Message<T>` 单通道 | [03](./03-runtime-and-eventloop.md) |
| 窗口/webview 创建顺序 | [04](./04-window-and-webview.md) |
| 资源与协议 | [05](./05-protocol-and-assets.md) |
| `invoke` → 命令体 → ACL | [01](./01-ipc-and-acl.md) |
| Rust → 前端的推送 | [06](./06-events-and-channels.md) |
| TS 侧怎么发的 | [11](./11-js-api-surface.md) |

---

## 3. 12 篇的阅读顺序（不是编号顺序）

编号是按链路排的，但**读起来有依赖**。建议：

**第一圈（建立骨架，约 2 小时）**
[02](./02-build-and-bootstrap.md) → [03](./03-runtime-and-eventloop.md) → [04](./04-window-and-webview.md) → [01](./01-ipc-and-acl.md)

这四篇回答「进程怎么起来的、主线程怎么转、窗口怎么建、命令怎么进来」。
读完这一圈，你已经能在脑中跑通一次 `invoke`。

**第二圈（补齐横向，约 2 小时）**
[05](./05-protocol-and-assets.md) → [06](./06-events-and-channels.md) → [07](./07-plugin-system.md) → [11](./11-js-api-surface.md)

这一圈是「资源怎么到 WebView、Rust 怎么主动推消息、第三方怎么接入、JS 侧长什么样」。
[11](./11-js-api-surface.md) 最好紧接 [01](./01-ipc-and-acl.md) 读，二者是同一协议的两端。

**第三圈（器官与工具链，按需）**
[08](./08-menu-and-tray.md) / [09](./09-cli-dev-and-build.md) / [10](./10-bundler-and-mobile.md) / [12](./12-build-features-and-ci.md)

[08](./08-menu-and-tray.md) 是独立器官，随时可读。
[09](./09-cli-dev-and-build.md) + [10](./10-bundler-and-mobile.md) 是「怎么跑起来 / 怎么发出去」两条产品化路径。
[12](./12-build-features-and-ci.md) 建议留到最后，它教你**怎么验证前面读的代码确实在被编译**。

---

## 4. 跨文档 handoff 汇总

| ID | 上游 | 下游 | 交付内容 |
| --- | --- | --- | --- |
| H1 | [02](./02-build-and-bootstrap.md) | 全员 | `Context<R>` / `App` / `AppHandle` / `AppManager` 的四分关系 |
| H2 | [02](./02-build-and-bootstrap.md) | [03](./03-runtime-and-eventloop.md) | `RuntimeInitArgs` 的构造；`Builder::run` 回调如何变成 `RunEvent` 消费者 |
| H3 | [03](./03-runtime-and-eventloop.md) | [04](./04-window-and-webview.md) / [08](./08-menu-and-tray.md) | `Message<T>` 是唯一主线程通道；`run_on_main_thread` 的阻塞语义 |
| H4 | [01](./01-ipc-and-acl.md) | [07](./07-plugin-system.md) / [11](./11-js-api-surface.md) | `plugin:<name>\|<cmd>` 的拼装与拆解规则 |
| H5 | [04](./04-window-and-webview.md) | [05](./05-protocol-and-assets.md) / [06](./06-events-and-channels.md) | `Webview` 句柄创建时点；`label` 作为三方共用的键 |
| H6 | [05](./05-protocol-and-assets.md) | [04](./04-window-and-webview.md) / [11](./11-js-api-surface.md) | `tauri://` 与 `asset://` 的分工；`convertFileSrc` 生成的 URL 形态 |
| H7 | [09](./09-cli-dev-and-build.md) | [02](./02-build-and-bootstrap.md) | CLI 如何让 `custom-protocol` 在 dev 下不生效；dev 态经 `cargo:dev=` → `DEP_TAURI_DEV` → `cfg(dev)` 传导（**无 `TAURI_DEV` 环境变量**） |

### 4.1 我（总控）独立复核过的四处契约

这四处是最容易「两篇文档各说各话」的地方，我逐条回源码核对过：

| 契约 | 三处/两处落点 | 结论 |
| --- | --- | --- |
| H4 `plugin:` 命名 | 生成 [resolved.rs:196](../../../tauri/crates/tauri-utils/src/acl/resolved.rs#L196)、解析 [mod.rs:2220](../../../tauri/crates/tauri/src/webview/mod.rs#L2220)、拼串 [core.ts:248](../../../tauri/packages/api/src/core.ts#L248) | ✅ 一致。生成侧拼 `plugin:{key}\|{cmd}`，运行期 `strip_prefix("plugin:")` + 按 `\|` 切分 |
| H6 协议注册 | [mod.rs:2146](../../../tauri/crates/tauri/src/webview/mod.rs#L2146) 过滤 `"tauri"`、[mod.rs:568](../../../tauri/crates/tauri/src/webview/mod.rs#L568) 判定 scheme | ✅ 一致，但 `tauri` scheme 若被用户自行注册，`on_web_resource_request` 会被静默丢弃（见 [04](./04-window-and-webview.md) 坑） |
| H7 `custom-protocol` | [rust.rs:512](../../../tauri/crates/tauri-cli/src/interface/rust.rs#L512) 无条件 push；[rust.rs:469](../../../tauri/crates/tauri-cli/src/interface/rust.rs#L469) dev 路径剔除 | ⚠️ **逻辑比想象绕**：dev 靠 `--no-default-features` 并过滤掉 default 里含 `tauri/custom-protocol` 的 feature 来关闭，不是简单不 push |
| `RunEvent` 变体 | [lib.rs:216](../../../tauri/crates/tauri-runtime/src/lib.rs#L216) 定义；[app.rs:1562](../../../tauri/crates/tauri/src/app.rs#L1562) 翻译 | ✅ 一致，但 `Builder::run` 会**丢弃**用户回调（见 [02](./02-build-and-bootstrap.md) 坑 3） |

---

## 5. 术语表（跨文档统一口径）

| 术语 | 准确含义 | 常见误解 |
| --- | --- | --- |
| `Context<R>` | 编译期生成、运行期传入 `Builder::run` 的东西：`Config` + `PackageInfo` + `Assets` + `RuntimeAuthority` | 以为它是运行期从磁盘读的配置文件 |
| `App` / `AppHandle` / `AppManager` | `App` 拥有 runtime；`AppHandle` 是 clone-able 的弱引用；`AppManager` 是两者背后的实际状态机 | 三者混用；以为 `AppHandle` 能拿到 runtime 本体 |
| `label` | 窗口/webview 的唯一字符串键，**同时**是 ACL 匹配键、事件路由键、`get_webview` 查表键 | 以为只是个显示名 |
| `RuntimeOrDispatch` | 运行期持有 `Runtime` 或退化后的 `RuntimeHandle` | 以为它总是能同步调 |
| `Message<T>` | `tauri-runtime-wry` 里唯一通往主线程的枚举通道 | 以为跨线程会走 mpsc 或 channel |
| `Anchor` / 锚点 | 本文档体系里指 `[文件名:行号](相对路径#L行号)` 这种 VSCode 可跳转链接 | 与 Web 的 `<a>` 锚点混淆 |
| `feature 矩阵` | 31 个 cargo feature 的组合空间，决定哪些模块被编译 | 以为 `unstable` 是「功能开关」——它同时改变可见性 |
| `cfg(dev)` | 由 `tauri-build` 注入，值取决于 `custom-protocol` feature | 以为等于 `debug_assertions` |

---

## 6. 六条最值得先知道的结论

这 12 篇里，下面六条是**最容易反直觉、且最能纠正错误心智模型**的。每条都能在对应文档里找到完整论证与锚点。

| # | 结论 | 出处 |
| --- | --- | --- |
| 1 | **`Builder::run` 会丢弃你的回调**——它内部是 `self.build(context)?.run(\|_, _\| {})`。用它就收不到 `ExitRequested`，无法 `prevent_exit` | [02](./02-build-and-bootstrap.md) |
| 2 | **`invoke_key` 不匹配是静默挂起**，不 reject 也不 resolve，前端 `await` 永远挂着；而同一凭证「缺头」却是标准 HTTP 500 | [01](./01-ipc-and-acl.md) |
| 3 | **`deny` 命中时窗口白名单完全失效**——`denied_on` 只按 ExecutionContext 过滤，不看 `windows`/`webviews`。给 A 窗口写的 deny 会连带干掉 B 窗口 | [01](./01-ipc-and-acl.md) |
| 4 | **顶层 `listen()` 是全 app 广播嗅探器**——默认 target 是 `Any`，而 `match_any_or_filter` 对 `Any` 直接短路返回 true，filter 根本不执行。用 `emitTo` 做窗口隔离在存在顶层 listen 时不成立 | [06](./06-events-and-channels.md) / [11](./11-js-api-surface.md) |
| 5 | **`Window::on_menu_event` 是全局广播**，遍历所有窗口的监听器且没有任何归属判断（`MenuEvent` 只有 `id` 一个字段）。三个窗口各注册一个，点一次三个都跑 | [08](./08-menu-and-tray.md) |
| 6 | **交叉编译不是「支持不好」，是结构上不可能且静默失败**——`mod linux`/`mod macos` 本身就在 `#[cfg(target_os)]` 下，跨编时分支不存在，全掉进 `_ => warn!`，最终 `bundles` 为空却返回 `Ok` | [10](./10-bundler-and-mobile.md) |

---

## 7. 未确认项清单（诚实标注）

各篇文档在「坑」与正文中标注了若干无法在本仓库内闭环的事实。汇总如下：

| # | 未确认内容 | 为何无法确认 | 出处 |
| --- | --- | --- | --- |
| 1 | `invoke_key` 不匹配时 wry/WebKitGTK 最终是否给 fetch 兜一个网络错误 | 需读 wry 0.58.2 源码，本机无 registry 缓存 | [01](./01-ipc-and-acl.md) |
| 2 | `on_page_load` 是否可能在 `build()` 返回前由 wry 同步触发 | wry 内部信号时序不在本仓库 | [04](./04-window-and-webview.md) |
| 3 | muda 内部接的是 GTK 哪个信号 | 本仓库无 muda 源码，只有 `Cargo.lock` 记录 `muda 0.22.0` | [08](./08-menu-and-tray.md) |
| 4 | libappindicator 图标落盘后如何交给 indicator 进程 | tray-icon 内部实现 | [08](./08-menu-and-tray.md) |
| 5 | `IosBundle` 与真实 `tauri ios build` 路径的关系 | `tauri-cli` 下 `grep IosBundle` 无命中，`macos/ios.rs` 自称 experimental | [10](./10-bundler-and-mobile.md) |
| 6 | `getAllWebviews` 的 `windowLabel` 缺失是否真会导致 `undefined` | 需运行验证；当前是静态推断（Rust 结构无 camelCase 属性 + TS 读 camelCase） | [11](./11-js-api-surface.md) |
| 7 | 8MiB 栈的 spawn 线程（`context.rs:432-474`）为何需要 | 源码未给理由，仅 `inner` 函数那层注释提到 rust-analyzer | [02](./02-build-and-bootstrap.md) |
| 8 | **`dev` 判定存在两个不同来源，是否会在异常配置下分叉** | macros 用自身 `cfg!(not(feature="custom-protocol"))`；`tauri/build.rs` 用本 crate 的 `CARGO_FEATURE_CUSTOM_PROTOCOL` 算出 `cargo:dev=`；`tauri-build` 读 `DEP_TAURI_DEV`。同源但不同路径，需实际构造冲突配置才能验证 | [02](./02-build-and-bootstrap.md) / [09](./09-cli-dev-and-build.md) |

---

## 8. 这套文档的结构与校验

- 12 篇正文在 [`./`](./) 下，索引见 [INDEX.md](./INDEX.md)。
- 计划与子 Agent 提示词在 [`../plan/plan.md`](../plan/plan.md) 与 [`../plan/prompts/agents.md`](../plan/prompts/agents.md)。
- 锚点校验脚本 [`../plan/verify_anchors.py`](../plan/verify_anchors.py)，机械校验四项：
  ① 目标文件存在 ② 行号 ≤ 文件行数 ③ 行段有序 ④ 显示行号与链接行号一致（含单行/行段同形）。
- 当前状态：**1964 个锚点，1964 通过，0 失败**。
