---
doc_id: INDEX
title: Electron 源码探索 · 文档索引
owner: lead
status: done
generated_at: 2026-12-14
---

# Electron 源码探索 · 文档索引（INDEX）

> 源码根 `/home/edwin/SourceCode/electron`，`main` 分支，commit `ef0697109f`，
> Chromium `161.0.8214.0`，Node `v26.15.0`（`DEPS`）。
> 切分方案与格式契约见 [plan.md](../plan/plan.md)。

---

## 一、文档清单

| 文档 | 主题 | 状态 | 锚点 | 校验 |
| --- | --- | --- | ---: | --- |
| [00-overview.md](./00-overview.md) | 全链路总览（路由文档） | ✅ done | 53 | 100% / 100% |
| [01-boot-sequence.md](./01-boot-sequence.md) | 启动时序：`main()` → `app.on('ready')` | ✅ done | 82 | 100% / 100% |
| [02-native-js-bridge.md](./02-native-js-bridge.md) | native↔JS 绑定：三层字符串契约 + js2c bundle | ✅ done | 78 | 100% / 100% |
| [03-main-api-app-session.md](./03-main-api-app-session.md) | `app` 生命周期与 `session`/网络/权限 | ✅ done | 128 | 100% / 100% |
| [04-window-ui.md](./04-window-ui.md) | `NativeWindow` 家族与 `shell/browser/ui/` | ✅ done | 229 | 100% / 100% |
| [05-webcontents-navigation.md](./05-webcontents-navigation.md) | `webContents`：全仓库最大单文件 | ✅ done | 207 | 100% / 100% |
| [06-process-model-ipc.md](./06-process-model-ipc.md) | Mojo IPC 与 utility 进程 | ✅ done | 80 | 100% / 100% |
| [07-renderer-preload.md](./07-renderer-preload.md) | 沙箱 vs 非沙箱渲染、preload、contextBridge | ✅ done | 123 | 100% / 100% |
| [08-build-patches.md](./08-build-patches.md) | 构建、JS 打包、patches、测试、类型生成 | ✅ done | 86 | 100% / 100% |

> 本表由总控在每批次交付后更新。`锚点` 列是第 7 节的语义校验锚点数。

### 已交付文档的「一句话要害」

读完一份 700+ 行的文档，如果只记一句话，应该是这句：

| 文档 | 一句话要害 |
| --- | --- |
| [02-native-js-bridge.md](./02-native-js-bridge.md) | 三层靠**同一根字符串**咬合，但只有 `typings/internal-ambient.d.ts` 的 43 条重载能挡住拼写错误——**剩下 10 个名字 tsc 抓不到，只能运行期暴露**；且 `module-list.ts` 的 `name` 拼错**完全不报错**（用户拿到 `undefined`）。 |
| [06-process-model-ipc.md](./06-process-model-ipc.md) | **`ipcMain` 不是消息入口**，它是被 C++ 反向持有的「哑」`EventEmitter`；真正的入口是 `api::ipc_dispatch`，启动时把 JS 对象抓进 `v8::Global`，之后由 C++ 主动 `Emit`。以为「在 ipcMain 上加逻辑能拦消息」会得到一个永远为空的表。 |
| [08-build-patches.md](./08-build-patches.md) | 13 个 patch 目录里**只有 11 个真有 patch**（`angle`/`perfetto` 是 0 字节占位），合计 **200 个 `.patch`**；而 `electron_lib` 一个 `source_set` 就装了 **378 个 TU**（Linux+extensions），这是「改一行要重编很久」的根因。 |
| [01-boot-sequence.md](./01-boot-sequence.md) | **`ELECTRON_RUN_AS_NODE=1` 时 Chromium 根本没被初始化**（`electron_main_linux.cc:59-63` 直接 `return NodeMain()`）；而用户 `main` 脚本在**消息循环之前**就跑完了（`LoadEnvironment` → `JoinAppCode`），`whenReady` 不丢事件靠的是 `is_ready_` 先置位再 `Resolve` 的惰性 promise。 |
| [03-main-api-app-session.md](./03-main-api-app-session.md) | `persist:FOO` 与 `persist:foo` 是**两个独立 context**（键是原始字符串，大小写敏感），却写**同一份磁盘 `Preferences`**（目录名经 `ToLowerASCII`+`EscapePath` 折叠）——现有 spec 未覆盖。另外权限请求**没有 JS 事件**，是直接调 `setPermissionRequestHandler` 回调。 |
| [04-window-ui.md](./04-window-ui.md) | `NativeWindow::Create` 有**两份完整定义**（views 版与 mac 版），靠 GN 变量二选一、永不同时编译——看文件名会误判平台。Linux 窗口壳**走 views 不走 gtk**：`ui/gtk/` 只有 607 行，唯一消费者是 Tray 与自绘窗口按钮；`ui/webui/` 更与窗口无关（是 `chrome://accessibility` 宿主）。 |
| [05-webcontents-navigation.md](./05-webcontents-navigation.md) | **`will-navigate` / `will-redirect` 在 `electron_api_web_contents.cc` 里出现 0 次**——它们只在 `ElectronNavigationThrottle` 里 emit，因为只有 throttle 能返回 `CANCEL`。精确顺序（有 spec 逐字背书）：`did-start-navigation` → `will-frame-navigate` → `will-navigate` → `will-redirect` → `did-redirect-navigation`。 |
| [07-renderer-preload.md](./07-renderer-preload.md) | 因果链不是「沙箱 → 独立 bundle」，而是「**main world 没有 Node → 必须 `alwaysHasNode:false` → 必须独立 target**」：非沙箱 + `contextIsolation` 的进程**两个 bundle 都跑**（`renderer_init` 与 `isolated_bundle` 同在 code cache 里）。`isolated_bundle` 全文只有 11 行，只做一件事：main world 里 `customElements.define('webview')`。 |

---

## 二、按「我想知道什么」索引

| 问题 | 去哪 |
| --- | --- |
| Electron 的整体目录怎么分？哪些目录是死的？ | [00-overview §3.1](./00-overview.md) |
| 为什么不自己造进程模型？几种进程？ | [00-overview §3.2](./00-overview.md) |
| C++ 对象怎么变成 JS API？改哪里？ | [02-native-js-bridge.md](./02-native-js-bridge.md) |
| `ELECTRON_RUN_AS_NODE` 到底跳过了什么？ | [01-boot-sequence.md](./01-boot-sequence.md) |
| 用户 `main` 脚本和消息循环的先后关系？ | [01-boot-sequence.md](./01-boot-sequence.md) |
| `session` / `partition` 到底怎么隔离的？ | [03-main-api-app-session.md](./03-main-api-app-session.md) |
| 窗口在 Linux/macOS/Windows 上怎么分叉？ | [04-window-ui.md](./04-window-ui.md) |
| `will-navigate` 在哪拦住导航？ | [05-webcontents-navigation.md](./05-webcontents-navigation.md) |
| IPC 一次 `send` 要跳几层？ | [06-process-model-ipc.md](./06-process-model-ipc.md) |
| `contextIsolation` 到底隔离了什么？ | [07-renderer-preload.md](./07-renderer-preload.md) |
| 改了 `lib/` 为什么要重新构建？ | [08-build-patches.md](./08-build-patches.md) |
| 某个 API 是不是 Electron 加的？ | [08-build-patches.md](./08-build-patches.md) 的 patches 一节 |

---

## 三、按「我改了代码要跑什么」索引

```bash
cd /home/edwin/SourceCode/source_learn/electron

# 校验全部文档
python3 plan/verify_anchors.py      # 锚点：语义 + 结构
python3 plan/verify_structure.py    # 结构：front-matter / 7 节 / 互链 / handoff

# 只校验某一份
python3 plan/verify_anchors.py --doc 04
python3 plan/verify_structure.py --doc 04
```

两个脚本都零 LLM 成本（纯正则 + 文件读），任一有失败即返回退出码 1，可直接进 CI。

---

## 四、阅读顺序建议

1. **先读 [00-overview.md](./00-overview.md)** —— 拿到全局地图和三条流水线。
2. **再读 01、02** —— 启动时序 + 绑定层，这是后面所有文档的地基。
3. **然后按你关心的方向分支**：窗口类走 04，网络/会话类走 03，页面类走 05，
   跨进程类走 06，注入脚本类走 07。
4. **最后读 08** —— 构建与 patches。它解释「为什么改了看不到效果」这类工程问题，
   放最后读不会被构建细节淹没。

---

## 五、与既有 source_learn 仓库的关系

本目录沿用同一套规则（见 [../../prompt.md](../../prompt.md)）：

- 一个源码仓库 = 一个同名子目录；
- `plan/` 放计划与子 Agent 提示词，`docs/` 放探索结果；
- 源码位置一律 `[文件名:行号](../../../electron/相对路径#L行号)`，VSCode 可点击跳转。

与已完成的 8 个仓库（AOSP / claude-code-main / deepseek-harness / flutter / flutter_ohos /
v8 / vue）相比，Electron 这组的特点：

| 维度 | 其他仓库 | Electron |
| --- | --- | --- |
| 文档间契约 | handoff 双向闭合 | 同（沿用） |
| 锚点校验 | 只校验 `| 符号 | path:line |` 表格 | **两类**：锚点表做语义校验，正文所有链接做结构校验 |
| 源码规模 | 5 万~200 万行 | 17 万行 C++ + 1 万行 JS（不含上游 Chromium） |
| 特殊之处 | — | **文档即代码**：`docs/api/*.md` 生成 `electron.d.ts` |
