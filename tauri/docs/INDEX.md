# Tauri v2 源码关键流程 · 总索引（INDEX）

> 源码根：`/home/edwin/SourceCode/tauri`
> 版本：`2.13.1` · 分支 `dev` · commit `f5702eddf`
> 产出时间：2026-12-14　编排方式：1 总控 + 12 流程 Agent（分 5 批并行）
> 计划与提示词：[`../plan/plan.md`](../plan/plan.md) · [`../plan/prompts/agents.md`](../plan/prompts/agents.md)
> 机械校验：[`../plan/verify_anchors.py`](../plan/verify_anchors.py) —— **1964 个锚点，1964 通过，0 失败**

---

## 一、十二条链路一览

| ID | 链路 | 文档 | 主入口 | 上游 | 下游 | 状态 | 置信度 | 锚点 |
| --- | --- | --- | --- | --- | --- | --- | --- | ---: |
| FLOW-01 | IPC 调用链与 ACL 授权 | [01-ipc-and-acl.md](./01-ipc-and-acl.md) | `invoke` [`core.ts:443`](../../../tauri/packages/api/src/core.ts#L443) | 02 | 07 / 11 | done | medium | 175 |
| FLOW-02 | 构建期生成与进程启动 | [02-build-and-bootstrap.md](./02-build-and-bootstrap.md) | `try_build` [`lib.rs:665`](../../../tauri/crates/tauri-build/src/lib.rs#L665) | 09 | 全员 | done | medium | 146 |
| FLOW-03 | Runtime 抽象与事件循环 | [03-runtime-and-eventloop.md](./03-runtime-and-eventloop.md) | `Runtime` trait [`lib.rs:464`](../../../tauri/crates/tauri-runtime/src/lib.rs#L464) | 02 | 04 / 08 | done | high | 170 |
| FLOW-04 | 窗口与视图对象模型 | [04-window-and-webview.md](./04-window-and-webview.md) | `WebviewBuilder` [`mod.rs:275`](../../../tauri/crates/tauri/src/webview/mod.rs#L275) | 02 / 03 | 05 / 06 | done | high | 149 |
| FLOW-05 | 协议、资源嵌入与 CSP | [05-protocol-and-assets.md](./05-protocol-and-assets.md) | `protocol::get` [`tauri.rs:27`](../../../tauri/crates/tauri/src/protocol/tauri.rs#L27) | 02 / 04 | 04 / 11 | done | medium | 126 |
| FLOW-06 | 事件系统与 Channel | [06-events-and-channels.md](./06-events-and-channels.md) | `EventTarget` [`mod.rs:25`](../../../tauri/crates/tauri/src/event/mod.rs#L25) | 04 | 11 | done | medium | 118 |
| FLOW-07 | 插件体系 | [07-plugin-system.md](./07-plugin-system.md) | `Plugin` trait [`plugin.rs:40`](../../../tauri/crates/tauri/src/plugin.rs#L40) | 01 / 02 | 01 / 11 | done | high | 135 |
| FLOW-08 | 菜单与托盘 | [08-menu-and-tray.md](./08-menu-and-tray.md) | `MenuEvent` [`mod.rs:28`](../../../tauri/crates/tauri/src/menu/mod.rs#L28) | 03 / 04 | 06 | done | high | 108 |
| FLOW-09 | CLI 的 dev 与 build | [09-cli-dev-and-build.md](./09-cli-dev-and-build.md) | `enum Commands` [`lib.rs:145`](../../../tauri/crates/tauri-cli/src/lib.rs#L145) | — | 02 / 10 | done | high | 208 |
| FLOW-10 | 打包器与移动端 | [10-bundler-and-mobile.md](./10-bundler-and-mobile.md) | `bundle_project` [`bundle.rs:115`](../../../tauri/crates/tauri-bundler/src/bundle.rs#L115) | 09 | 02 / 07 | done | high | 132 |
| FLOW-11 | JS API 表面 | [11-js-api-surface.md](./11-js-api-surface.md) | `invoke` [`core.ts:443`](../../../tauri/packages/api/src/core.ts#L443) | 01 / 04 | 01 / 07 | done | high | 258 |
| FLOW-12 | 构建开关、测试与 CI | [12-build-features-and-ci.md](./12-build-features-and-ci.md) | feature 矩阵 [`Cargo.toml`](../../../tauri/crates/tauri/Cargo.toml) | 全员 | 全员 | done | medium | 222 |
| FLOW-00 | 全链路总览（路由） | [00-overview.md](./00-overview.md) | — | — | — | done | medium | 9 |

> 锚点数为 `verify_anchors.py` 机械统计口径（含 front-matter 之外的正文全部链接）。
> **合计 1964 条锚点，1964 通过 / 0 失败。**

---

## 二、六条核心结论速查

这些是本树**与流传最广的老教程/直觉不一致**的地方，也是这套文档最该被读的部分。
每条都能在对应文档里找到完整论证与行号。

| # | 结论 | 出处 |
| --- | --- | --- |
| 1 | **`Builder::run` 会丢弃你的回调**：内部是 `self.build(context)?.run(\|_, _\| {})`。用它收不到 `ExitRequested`，无法 `prevent_exit` | [02](./02-build-and-bootstrap.md) |
| 2 | **`invoke_key` 不匹配是静默挂起**：不 reject 不 resolve，前端 `await` 永远挂着；而同一凭证「缺头」却是标准 HTTP 500 —— 一个凭证两种失败形态 | [01](./01-ipc-and-acl.md) |
| 3 | **ACL 的 `deny` 命中时窗口白名单完全失效**：`denied_on` 只看 `ExecutionContext`，不看 `windows`/`webviews`。给 A 窗口写的 deny 会连带干掉 B 窗口的同名命令 | [01](./01-ipc-and-acl.md) |
| 4 | **顶层 `listen()` 是全 app 广播嗅探器**：默认 target 是 `Any`，`match_any_or_filter` 对 `Any` 直接短路，filter 根本不执行。所以 `emitTo` 做窗口隔离在存在顶层 listen 时**不成立** | [06](./06-events-and-channels.md) / [11](./11-js-api-surface.md) |
| 5 | **`Window::on_menu_event` 是全局广播**：遍历所有窗口监听器，无归属判断（`MenuEvent` 只有 `id` 字段）。点一次菜单，三个窗口的回调都跑 | [08](./08-menu-and-tray.md) |
| 6 | **交叉编译结构上不可能且静默失败**：`mod linux`/`mod macos` 在 `#[cfg(target_os)]` 下，跨编时分支不存在，全掉进 `_ => warn!`，`bundles` 为空却返回 `Ok` | [10](./10-bundler-and-mobile.md) |

### 二之二、另外六条高价值发现

| # | 结论 | 出处 |
| --- | --- | --- |
| 7 | **`tauri.conf.json` 是纯编译期输入**：`Config` 被 `ToTokens` 写成字面量，资源 blake3 命名后 `include_bytes!`。改一次 HTML 也要重新编译 | [02](./02-build-and-bootstrap.md) / [05](./05-protocol-and-assets.md) |
| 8 | **`custom-protocol` 的判定发生在 `tauri-macros` 自己的 cfg 里**：`cfg!(not(feature = "custom-protocol"))` 求值的是 macros crate 的 feature。不经 CLI 直接 `cargo build --release`，`dev` 仍为 true | [02](./02-build-and-bootstrap.md) / [09](./09-cli-dev-and-build.md) |
| 9 | **`send_user_message` 在主线程上是同步内联执行**（有线程 id 快路径）。所以主线程调 getter 反而不会死锁；但 `RequestExit`/`Close`/`Destroy` 三个分支是 `panic!`，所以这三个 API 刻意绕开它 | [03](./03-runtime-and-eventloop.md) |
| 10 | **`unstable` feature 不只解锁 API，它改变 `WebviewWindow` 的底层实现**：`WebviewKind` 由 feature 决定，Linux 上 webview 被塞进 `gtk::Fixed` 而非 `default_vbox` | [04](./04-window-and-webview.md) |
| 11 | **插件 `extend_api` 返回 `false` 在移动端是降级不是失败**：桌面端 reject `Command not found`，移动端用改名后的命令继续打进原生插件 | [07](./07-plugin-system.md) |
| 12 | **`getAllWebviews()` 的 `windowLabel` 实际是 `undefined`**：Rust `WebviewRef` 无 camelCase 属性，序列化出 `window_label`，TS 却读 `windowLabel`，泛型断言把不一致藏了起来 | [11](./11-js-api-surface.md) |

---

## 三、按问题找文档

| 你想知道 | 去看 |
| --- | --- |
| 改 `tauri.conf.json` 为什么必须重新编译 | [02](./02-build-and-bootstrap.md) §坑1 |
| 为什么我的命令返回 403 / 一直挂着不返回 | [01](./01-ipc-and-acl.md) §逐步走查 + §坑 |
| 为什么 `capabilities` 配了还是不生效 | [01](./01-ipc-and-acl.md) §ACL + [11](./11-js-api-surface.md) §映射表 |
| 为什么窗口 A 的权限配置影响了窗口 B | [01](./01-ipc-and-acl.md) §坑（deny 不看 windows） |
| 事件发出去没人收 / 收多了 | [06](./06-events-and-channels.md) §坑 + [11](./11-js-api-surface.md) §坑1 |
| 怎么把 Rust 的数据流式推给前端 | [06](./06-events-and-channels.md) §Channel |
| 为什么 `asset://` 读不到文件 | [05](./05-protocol-and-assets.md) §scope + §坑 |
| CSP 为什么拦了我的内联脚本 | [05](./05-protocol-and-assets.md) §坑4 |
| 多窗口/多 webview 怎么开 | [04](./04-window-and-webview.md) §unstable |
| 菜单点击为什么触发了三次 | [08](./08-menu-and-tray.md) §坑1 |
| 托盘图标在 Linux 上不显示 / 点击无反应 | [08](./08-menu-and-tray.md) §libappindicator vs ksni |
| `tauri dev` 为什么不走 dev server | [09](./09-cli-dev-and-build.md) §must-answer |
| 为什么 `--bundles` 加了新格式没反应也没日志 | [10](./10-bundler-and-mobile.md) §坑2 |
| 这段代码到底有没有被编译进去 | [12](./12-build-features-and-ci.md) §must-answer |
| 怎么不开真窗口测 IPC | [12](./12-build-features-and-ci.md) §MockRuntime |
| 想给 Tauri 提 PR 要注意什么 | [12](./12-build-features-and-ci.md) §贡献约束 |

---

## 四、每篇的固定结构

12 篇正文统一按七段排布，便于横向对照：

1. **YAML front-matter**：`doc_id` / `title` / `owner` / `status` / `confidence` / `generated_at`
2. **一句话定位**：讲什么、明确不讲什么
3. **主时序图**（mermaid）：链路的主干
4. **关键数据结构表**：结构体 / 所在文件:行 / 作用
5. **逐步走查**：编号步骤，每步带锚点，讲清「谁调用谁、传了什么、返回什么」
6. **handoff**：交给下游什么、对应符号
7. **读源码时的坑**：至少 3 条**实际读出来**的反直觉之处

---

## 五、本轮的限制（必读）

1. **没有任何运行时实测。** 本仓库无 `target/`，本机 `cargo`/`rustc`/`pnpm` 均不在 PATH
   （只有 node v24.15.0）。全部结论来自静态阅读。
   所以 `confidence: medium` 的 5 篇（01/02/05/06/12）都有未闭环项，
   完整清单见 [00-overview.md](./00-overview.md) §7「未确认项清单」。
2. **平台以 Linux/X11 为主线。** Windows/macOS 的差异只做点状说明，没有逐平台铺开。
   涉及平台分叉的地方（如 [03](./03-runtime-and-eventloop.md) §Windows 焦点事件、[05](./05-protocol-and-assets.md) §Linux scheme 注册）
   都明确标了平台。
3. **`confidence` 字段只有 `high` / `medium` 两档。** 约定：
   `high` = 关键行号均二次核对、链路闭合；`medium` = 链路闭合但存在需运行才能确认的环节，
   或有关键外部依赖（wry / tao / muda）不在本仓库内。

---

## 六、与既有仓库文档的一致性

`source_learn/` 下已有 9 个仓库的文档树，本树沿用同一结构：

```
source_learn/tauri/
├── plan/
│   ├── plan.md                 # 计划：硬数据、切分原则、12 Agent 编制、契约、批次
│   ├── prompts/agents.md       # 12 份子 Agent 提示词（共享契约 + 各自范围）
│   └── verify_anchors.py       # 锚点机械校验
└── docs/
    ├── 00-overview.md          # 总览（路由文档，不产生新结论）
    ├── 01..12-*.md             # 12 条链路
    └── INDEX.md                # 本文件
```

锚点写法与 [`../../ANCHOR-LINKS.md`](../../ANCHOR-LINKS.md) 记录的规则一致：
`[文件名:行号](../../../tauri/相对路径#L行号)`，行段用 `#L32-L45`，
显示文字保留 `文件名:行号` 以便肉眼阅读与机械校验。
