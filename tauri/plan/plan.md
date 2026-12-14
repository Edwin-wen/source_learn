---
doc_id: PLAN-TAURI
title: Tauri v2 源码探索计划
owner: lead
status: done
confidence: high
generated_at: 2026-12-14
repo: /home/edwin/SourceCode/tauri
version: 2.13.1
commit: f5702eddf
---

# Tauri v2 源码探索计划（plan.md）

> 目标：把 `/home/edwin/SourceCode/tauri`（Tauri **2.13.1** / 分支 `dev` / commit `f5702eddf`）
> 的**核心链路**用多 Agent 并行拆解成 12 份互相衔接的流程文档，外加 1 份总览与 1 份索引。
> 规则来源：[`../../prompt.md`](../../prompt.md)（用户点名的 `~/SourceCode/rules.md` 在磁盘上不存在，见附录 A）。

---

## 一、先给硬数据（总控实测，非估计）

| 指标 | 数值 | 命令 |
| --- | --- | --- |
| 仓库 | Tauri 2.13.1，`dev` @ `f5702eddf` | `git describe --tags` / `git log -1` |
| Rust 文件数（含测试/示例） | **337** | `find . -name '*.rs' -not -path './target/*'` |
| Rust 总行数 | **115,460** | 同上 `-exec cat {} + \| wc -l` |
| TS/TSX 行数 | **12,820** | `find packages examples -name '*.ts'` |
| 是否已编译过 | **否**（无 `target/`） | `ls -d target` |
| 本机工具链 | node v24.15.0；**cargo/rustc/pnpm 均不在 PATH** | `cargo --version` → exit 127 |

分 crate（Rust，排除 `tests/` 目录，这是切分粒度的唯一依据）：

| crate | 文件 | 行数 | 性质 |
| --- | ---: | ---: | --- |
| `tauri` | 68 | **37,766** | 应用运行时主体（最大的单体） |
| `tauri-cli` | 103 | **26,406** | 全部命令行子命令 |
| `tauri-utils` | 28 | **17,557** | 配置解析 + ACL + 资源 + HTML 处理 |
| `tauri-bundler` | 30 | **11,176** | 各平台安装包产出 |
| `tauri-runtime-wry` | 17 | **7,103** | WRY 实现（`lib.rs` 单文件 5,233） |
| `tauri-runtime` | 7 | 2,981 | 运行时抽象 trait |
| `tauri-build` | 6 | 2,492 | build.rs 阶段 |
| `tauri-macos-sign` | 8 | 1,971 | macOS 签名/公证 |
| `tauri-codegen` | 6 | 1,819 | 编译期代码生成 |
| `tauri-macros` | 8 | 1,763 | 宏 |
| `tauri-plugin` | 4 | 545 | 插件开发辅助 |
| `tauri-driver` | 4 | 423 | WebDriver 桥 |
| `tauri-schema-worker` | 2 | 222 | schema 部署 worker |
| `tauri-schema-generator` | 2 | 70 | schema 生成 |

`crates/tauri` 内部二级分布（决定它必须拆成多个 Agent）：

| 模块 | 行数 | 归属 |
| --- | ---: | --- |
| `webview/`（含 `webview_window.rs` 2,931） | 6,338 | 04 |
| `menu/` | 4,983 | 08 |
| `ipc/`（`authority.rs` 1,617 + `protocol.rs` 788） | 4,596 | 01 |
| `app.rs` | 3,080 | 02 |
| `window/` | 2,988 | 04 |
| `manager/` | 2,441 | 02 / 05 / 06 共用 |
| `test/`（`MockRuntime`） | 1,789 | 12 |
| `path/` | 1,673 | 11 |
| `lib.rs` | 1,269 | 02 |
| `tray/` | 1,240 | 08 |
| `plugin.rs` + `plugin/` | 1,827 | 07 |
| `event/` | 949 | 06 |
| `protocol/` | 821 | 05 |
| `scope/` | 819 | 05 |
| `image/` `resources/` `vibrancy/` `state.rs` `async_runtime.rs` 等 | 3,113 | 按归属分散 |

JS 侧：`packages/api/src` 共 **10,456** 行，其中 `window.ts` 3,219 / `webview.ts` 1,108 /
`path.ts` 882 / `tray.ts` 669 / `core.ts` 623 / `dpi.ts` 575；`packages/api-e2e` 1,378 行。

**关键观察：这个仓库是「一个演进得很深的 Rust 核心 + 两套对称的 API 表面」。**
`tauri` crate 的 3.8 万行里，真正的主干只有四条：**构建期生成 → 启动/事件循环 → IPC+ACL → 窗口/视图对象模型**，
其余 `menu`/`tray`/`path`/`image` 都是围着对象模型长的器官。所以切分绝不能按 crate 一一对应——
`tauri-cli` 2.6 万行里 `mobile/` 就占 7,730，和 `dev`/`build` 是两件完全不同的事。

---

## 二、切分原则

1. **一个 Agent = 一条能独立画成时序图的链路**，不是「一个 crate 一个 Agent」。
   依据来自已完成的 vue/ffmpeg 两套文档的同一个教训：按目录切，最大的目录必然被写成流水账。
2. **「表面」与「内核」要对称切开**。Rust 侧 `#[command]` 与 TS 侧 `invoke` 是同一个协议的两端，
   分开写才能各自讲清「我这边怎么序列化、对面怎么解」；合在一起会互相稀释。
3. **`ipc` + `acl` 必须合成一篇**。这是全仓库唯一的安全边界：
   `invoke` 进来先过 `RuntimeAuthority::resolve_access` 才可能触达命令。
   拆成两篇会丢掉「拒绝发生在哪一行」这个最关键的事实。
4. **构建期与运行期必须分开**。`tauri-build` / `codegen` / `macros` 是**编译时**跑在开发者机器上的，
   `app.rs` 之后才是**运行时**。混写会让读者误以为 `tauri.conf.json` 是运行时读取的。
5. **`runtime-wry` 单独成篇**。它是全仓库唯一的 `Runtime` 实现，5,233 行的事件循环与消息泵，
   切给任何模块都会被压缩成一段「然后调用系统 API」。
6. **移动端与打包器合一篇、但不与 `dev` 混**。二者都是「产出可分发物」，
   共享 `interface/` 与 `bundle/settings.rs`；而 `dev` 是「跑起来看效果」，命令模型完全不同。
7. **横切关注点（事件、插件）各自成篇**。`event` 被 window/webview/app 三方同时使用，
   `plugin` 贯穿 build/codegen/runtime/mobile 四个阶段——归给谁都会让那篇超载。

---

## 三、Agent 编制：1 总控 + 12 流程 Agent

| # | Agent 代号 | 负责链路 | 主文档 | 主要源码 |
| --- | --- | --- | --- | --- |
| — | `lead`（总控） | 切分、契约、交叉校验、合并 | `docs/00-overview.md` + `docs/INDEX.md` | 全仓 |
| 01 | `ipc-acl` | `invoke` → 协议 → 命令分派 → 权限判定 | `01-ipc-and-acl.md` | `packages/api/src/core.ts`、`crates/tauri/scripts/ipc*.js`、`crates/tauri/src/ipc/**`、`crates/tauri-utils/src/acl/**`、`crates/tauri-macros/src/command/**` |
| 02 | `bootstrap` | 构建期生成 → 启动 → `App` 与 `Manager` | `02-build-and-bootstrap.md` | `tauri-build/src/lib.rs`、`tauri-codegen/src/context.rs`、`tauri-macros/src/lib.rs`、`tauri/src/app.rs`、`tauri/src/manager/mod.rs` |
| 03 | `runtime-wry` | 事件循环与消息泵 | `03-runtime-and-eventloop.md` | `tauri-runtime/src/lib.rs`、`tauri-runtime-wry/src/lib.rs`（+ `Message` 枚举、`undecorated_resizing.rs`） |
| 04 | `window-webview` | 窗口/视图对象模型与创建 | `04-window-and-webview.md` | `tauri/src/window/**`、`tauri/src/webview/**`、`tauri/src/manager/{window,webview}.rs` |
| 05 | `protocol-asset` | 自定义协议、资源嵌入、CSP、isolation | `05-protocol-and-assets.md` | `tauri/src/protocol/**`、`tauri/src/scope/**`、`tauri-utils/src/{assets,html,html2}.rs`、`manager/mod.rs` 的 `get_asset`/`set_csp` |
| 06 | `event-channel` | 事件系统与 IPC Channel | `06-events-and-channels.md` | `tauri/src/event/**`、`tauri/src/ipc/channel.rs`、`manager/mod.rs` 的 `emit*` |
| 07 | `plugin` | 插件体系（含移动端桥） | `07-plugin-system.md` | `tauri/src/plugin.rs`、`tauri/src/plugin/**`、`crates/tauri-plugin/**`、`examples/api/src-tauri/tauri-plugin-sample` |
| 08 | `menu-tray` | 菜单与托盘 | `08-menu-and-tray.md` | `tauri/src/menu/**`、`tauri/src/tray/**`、`tauri/src/manager/{menu,tray}.rs` |
| 09 | `cli` | 命令行：`dev` / `build` / 内置 dev server / watcher | `09-cli-dev-and-build.md` | `tauri-cli/src/{lib,dev,build}.rs`、`dev/`、`interface/rust/**`、`helpers/**` |
| 10 | `bundler-mobile` | 打包器 + Android/iOS 工程生成 | `10-bundler-and-mobile.md` | `tauri-bundler/src/**`、`tauri-cli/src/mobile/**`、`tauri-macos-sign/**` |
| 11 | `api-ts` | `@tauri-apps/api` 与 Rust 命令的对应、e2e | `11-js-api-surface.md` | `packages/api/src/**`、`packages/api-e2e/**`、`tauri/src/{window,webview,path,image}/*/plugin.rs` |
| 12 | `build-test` | feature 矩阵、测试、CI、发布 | `12-build-features-and-ci.md` | 根 `Cargo.toml`、`crates/*/Cargo.toml`、`.github/workflows/**`、`.changes/**`、`supply-chain/**`、`crates/tauri/src/test/**` |

**为什么是 12 个，而不是 8 或 16：**

- **不能再少**：01（安全边界）、02（编译期→运行期的断点）、03（唯一的 Runtime 实现）、
  04（所有器官的宿主）这四条缺任何一条，读者就无法在脑中跑通一次 `invoke`；
  09/10 是两条独立的产品化路径（跑起来 vs 发出去）；11 是 Rust 命令的镜子，缺了 TS 侧全是黑盒。
- **不建议再多**：05 与 06 合计不到 4 千行且都围绕「一个请求怎么落到底层」，
  再拆就与 01 重复；08 的 `menu`+`tray` 共享 `manager/` 的事件分发，拆开会互相引用。
- **明确不进本轮**：`tauri-driver`（423 行，只是 WebDriver 到 IPC 的转接）、
  `tauri-schema-generator`/`-worker`（292 行，产物是 JSON Schema）、`bench/`（3 个基准应用）。
  它们在 `00-overview.md` 里各写一句定位即可。

---

## 四、链路契约（Agent 之间对齐用）

Tauri 有**两条时间线**，必须区分清楚，否则会把编译期行为写到运行时章节里：

```
【编译期 · 在开发者机器上，cargo build 时】
 tauri.conf.json ──► tauri-build::try_build ──► tauri-codegen::context_codegen ──► 生成的 TokenStream
        (02)                    (02)                        (02)                      │
                                                                                     ▼
                                                              generate_context! 展开为 Context<R>
                                                                          (02)

【运行期 · 在用户机器上，进程启动后】
 Builder::run ──► App::run ──► Runtime::run ──► 事件循环 RunEvent
    (02)           (02)           (03)              (03)
                                                    │
             ┌──────────────────────────────────────┴───────────────────────┐
             ▼                                                              ▼
    Webview IPC 请求 (01)                                        Window/Webview 事件 (04)
    parse_invoke_request (01)                                            │
    RuntimeAuthority::resolve_access (01) ──deny──► 403 直接返回          │
             │ allow                                                     │
             ▼                                                           ▼
    run_invoke_handler → 命令体 (01/07)                           emit → Listeners (06)
             │                                                           │
             ▼                                                           ▼
    JS 回调 / Channel (06/11)                                    JS 侧 addEventListener (11)
```

| handoff | 上游交付 | 下游接手 | 必须讲清的符号 |
| --- | --- | --- | --- |
| H1 | 02 → 全员 | 01/03/04/05/06/07/08 | `Context<R>` 里装了什么、`AppManager` 与 `App`/`AppHandle` 的三分关系 |
| H2 | 02 → 03 | 03 | `RuntimeInitArgs` 如何构造；`Builder` 注册的回调如何变成 `RunEvent` 的消费者 |
| H3 | 03 → 04/08 | 04/08 | `Message` 枚举是**唯一**通往主线程的通道；`run_on_main_thread` 的语义 |
| H4 | 01 → 07/11 | 07/11 | 命令名如何变成 `plugin:<name>|cmd`；ACL 允许列表在哪个结构里落地 |
| H5 | 04 → 05/06 | 05/06 | `Webview` 句柄的创建时机；`webview.label` 是 ACL 匹配的关键字 |
| H6 | 05 → 04/11 | 04/11 | `asset://` 与 `tauri://` 两套协议的分工；`convertFileSrc` 生成的是什么 URL |
| H7 | 09/10 → 02 | 02 | CLI 如何让 `custom-protocol` 在 dev 下不生效（`dev` 从不 push，靠 `--no-default-features` + 回填过滤）；dev 态经 `cargo:dev=` → `DEP_TAURI_DEV` → `cfg(dev)` 传导，**不存在 `TAURI_DEV` 环境变量** |

---

## 五、文档规范（强制）

1. **锚点格式**：所有源码位置写成
   `[文件名:行号](../../../tauri/相对路径#L行号)`，行段用 `#L32-L45`。
   - 路径**相对当前 Markdown 文档**：文档在 `source_learn/tauri/docs/`，源码在 `/home/edwin/SourceCode/tauri`，
     二者从 `docs/` 出发的关系是 `../../../tauri/`，故前缀固定。
   - 显示文字保留 `文件名:行号`，便于肉眼阅读与机械校验。
   - `plan/` 下的文档同理，但 `plan/` 比 `docs/` 少一层，前缀为 `../../tauri/`。
2. **front-matter** 必需字段：`doc_id` / `title` / `owner` / `status` / `confidence` / `generated_at`。
3. **每篇必含**：① 一句话定位（讲什么、不讲什么）；② 主时序图（mermaid）；③ 关键数据结构表
   （结构体 / 所在文件:行 / 作用）；④ 逐步走查（每步带锚点，讲清谁调用谁、传了什么、返回什么）；
   ⑤ handoff 小节；⑥ 读源码时的坑（**至少 3 条，必须是实际读出来的反直觉之处**）。
4. **禁止编造**：行号必须来自实际 `grep -n` / `read`。查不到的写「未确认」，不要猜。
   拿不准的地方标注 `confidence: medium`。
5. **不要大段粘贴源码**：用 3~10 行短片段说明问题。篇幅目标 200~450 行。

---

## 六、执行批次与验证

| 批次 | Agent | 并行度 | 说明 |
| --- | --- | --- | --- |
| B1 | 02 | 1 | 先出 02，因为 `Context`/`App`/`Manager` 是其余 11 篇的共同词汇表 |
| B2 | 01, 03, 04, 05 | 4 | 四条主干，契约由 02 固定 |
| B3 | 06, 07, 08, 11 | 4 | 周边器官与 API 表面 |
| B4 | 09, 10, 12 | 3 | 工具链、打包、构建矩阵 |
| B5 | 总控 | 1 | 写 `00-overview.md` + `INDEX.md`，机械校验全部锚点 |

**机械校验**（`plan/verify_anchors.py`，非 LLM）：逐条解析文档里的链接，
断言 ① 目标文件存在、② 行号 ≤ 文件行数、③ 行段有序、④ 显示行号与链接行号一致。
任何一条失败即视为该文档未完成。

**交叉校验**（人工/总控复核，针对最易错的四处）：

1. `invoke` 的入参在 TS 侧是 `{ cmd, args, options }`，Rust 侧解析出的字段名必须对得上（01 ↔ 11）。
2. `RunEvent` 的枚举变体数量与 `Builder::run` 回调里 match 的分支必须一致（02 ↔ 03）。
3. `tauri://` 与 `asset://` 两条协议各自的 `UriSchemeProtocolHandler` 注册点（05 ↔ 04）。
4. `plugin:<name>|cmd` 这个命名规则必须三处一致：`#[command]` 宏、ACL 匹配、TS 侧 `invoke` 拼串（01 ↔ 07 ↔ 11）。

---

## 附录 A：关于用户点名的 `rules.md`

用户以 `@/home/edwin/SourceCode/rules.md` 指定规则文件，但该路径**在磁盘上不存在**：

- `read /home/edwin/SourceCode/rules.md` → `not found`
- `find /home/edwin -maxdepth 4 -iname 'rules.md'` → 无结果
- `find / -maxdepth 6 -iname 'rules.md'`（排除 `node_modules`/`/proc`/`/sys`）→ 无结果

实际生效的规则在 [`../../prompt.md`](../../prompt.md)：

1. 源码探索文档放 `source_learn/<仓库名>/`，至少含 `plan/`（计划与子 Agent 提示词）与 `docs/`（结果）；
2. 对某源码目录的提问，文档也放对应仓库的 `docs/`；
3. Markdown 中源码位置统一写 `[文件名:行号](相对路径#L行号)` 以便 VSCode 跳转。

本计划完全按这份规则执行。若用户本意是另一份 `rules.md`，需补上该文件或其内容。

## 附录 B：与既有仓库文档的一致性

`source_learn/` 下已有 8 个仓库（AOSP / claude-code-main / deepseek-harness / ffmpeg / flutter /
flutter_ohos / v8 / vue），统一采用 `plan/plan.md` + `plan/prompts/agents.md` + `docs/NN-*.md` +
`docs/INDEX.md` 结构，本计划沿用同一结构。锚点写法与
[`../../ANCHOR-LINKS.md`](../../ANCHOR-LINKS.md) 记录的规则一致。

## 附录 C：本轮的两处已知限制

1. **无法编译验证**：本机 `cargo`/`rustc` 不在 PATH，`pnpm` 未安装，且仓库无 `target/`。
   因此本轮所有结论均来自**静态阅读**，没有运行时行为实测。
   这与 vue 那套文档不同（vue 有 FLOW-10 用 Node 真跑实验）——本仓库的实验成本过高
   （需 WebView2/WebKitGTK 与整套系统依赖），故明确放弃实测，标注 `confidence: medium` 的条目即为未实证部分。
2. **`tauri-runtime-wry` 的平台分支无法全读**：窗口相关代码在 `#[cfg(windows)]`/`#[cfg(target_os = "macos")]`/
   `#[cfg(linux)]` 下分叉，本轮以 Linux/X11 路径为主线，Windows/macOS 差异只做点状说明。
