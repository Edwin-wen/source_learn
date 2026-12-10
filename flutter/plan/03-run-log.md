---
doc_id: RUNLOG
title: Flutter 源码探索执行日志
owner: lead
status: done
source_root: /home/edwin/SourceCode/flutter
source_rev: b83ab5fcd42
started_at: 2026-12-07
---

# 执行日志（03-run-log.md）

> 总控维护。记录批次、每个 Agent 的产出与偏差、契约修订。

---

## 一、规划期（S0–S2，2026-12-07）

### 1.1 摸底结论（全部实测）

| 项 | 实测值 | 用于 |
| --- | --- | --- |
| 仓库体积 | 725 MB（其中 `engine/` 77M、`packages/` 92M、`dev/` 32M、`docs/` 3.6M） | 划分流程体量 |
| 分支/版本 | `master`，HEAD `b83ab5fcd42`，`git describe` = `3.33.0-0.0.pre-8984-gb83ab5fcd42` | 文档 `source_rev` 字段 |
| 引擎位置 | `engine/src/flutter`（monorepo 内嵌，非独立仓库） | 全文路径规范 |
| Dart 文件 | 6656 个 | 流程切分 |
| 引擎 C++/头文件 | 3379 个（`engine/` 下 `.cc`+`.h`） | FLOW-04/05/06 |
| 引擎 Java/Kotlin | 277 个 | FLOW-11 |
| `packages/flutter/lib/src` | ≈ 60 万行（material 21 万 / widgets 16.1 万 / rendering 5.3 万 / cupertino 4.8 万 / services 3 万 / painting 2.5 万） | FLOW-06/08 |
| `packages/flutter_tools/lib/src` | 389 文件 / 20.5 万行 | FLOW-01/02/03 |
| `engine/src/flutter/lib/web_ui` | 504 文件 / 20.9 万行 | FLOW-10（第二实现） |
| `engine/src/flutter/impeller` | 906 文件 / 17.9 万行 | FLOW-06 |
| `engine/src/flutter/txt` | 6.3M | FLOW-09 |
| `engine/src/flutter/skia` | **仅有 `BUILD.gn`、`flutter_defines.gni`、`modules/`，无 Skia 源码**；DEPS 里 `skia_revision=4d643caa4c109538b41e5ff54c5af25d0aef0164` | 全局 `unverifiable` 来源 |
| `bin/cache` | **不存在**（未执行过 `flutter` 引导） | 禁止编译的唯一硬依据 |
| `third_party/`（框架根） | 16K，几乎为空 | 不可依赖 |
| 是否存在 `engine.version` | `bin/internal/` 下**没有** `engine.version`，只有 `last_engine_commit.sh`/`update_engine_version.sh` 与 `canvaskit.version`/`flutter_packages.version`/`gradle_wrapper.version` 等 | FLOW-12 关键证据点 |
| 已有官方文档 | `docs/engine/Life-of-a-Flutter-Frame.md`、`docs/engine/impeller/`、`docs/engine/monorepo/` 等 | 只作交叉印证，不作锚点 |

### 1.2 架构决策

1. **按"跨层动作"而非"目录"切流程**：Flutter 的价值在于四层协同（Dart 框架 → dart:ui → 引擎 Shell → 平台宿主），
   按目录切会把跨层证据切碎。
2. **12 条流程，4 批执行**：同批内无 handoff 依赖，可 4 路并发。
3. **Web 单开一条（FLOW-10）**：`web_ui` 是 21 万行的第二实现，与 native 并列，
   塞进任何一条 native 流程都会失真。
4. **工具链拆三条（01/02/03）**：命令生命周期、构建流水线、热重载，三者依赖方向是链式的，
   合成一条会导致单篇 8000 行以上，无法维护。
5. **部分树必须显式声明**：每篇文档强制 `unverifiable` 字段，把「Skia 内部」「构建产物」「平台专有 SDK」
   三类不可得内容集中登记，避免读者误以为已经查证。

### 1.3 落点与工具

- 目录：`source_learn/flutter/{plan,docs}`（rules.md 第 1 条要求）
- 校验脚本：`docs/verify_anchors.py`，零依赖 Python 3，支持 `--verbose` / `--write-audit` / `--include-fenced`
- 脚本自测（2026-12-07）：
  - 正例：`SchedulerBinding.handleBeginFrame @ ...binding.dart:1229` → 通过
  - 反例 1：故意写错符号 → `第 275 行未见符号`，拦下
  - 反例 2：不存在的文件 → `文件不存在`，拦下
  - 反例 3：行号越界 → `行号越界（文件共 1255 行）`，拦下
  - 修过的两个 bug：
    - 去重键未含符号，导致同一行上「正确符号 + 错误符号」只校验第一条 → 已修
    - 表格里 `H-XXX @ path:line` 会把 anchor_id 当符号 → 已改为按 path 配对取符号，并跳过 anchor_id 与纯行号
  - 规划文档自检：`00-execution-plan.md` 48 条锚点 100% 通过、`01-contract.md` 18 条 100% 通过。

---

## 二、批次执行记录

### B1（2026-12-07 17:0x 启动）并发 4 个

| Agent | 流程 | 目标文档 | 状态 | 锚点数 | 通过率 | 偏差 |
| --- | --- | --- | --- | ---: | --- | --- |
| `flow-tool` | FLOW-01 | `docs/01-tool-lifecycle.md` | running | — | — | — |
| `flow-widget` | FLOW-08 | `docs/08-widget-element-tree.md` | running | — | — | — |
| `flow-web` | FLOW-10 | `docs/10-web-engine.md` | **done** | 166 | 100% | 2 处契约偏差（已修订为 v2） |
| `flow-test` | FLOW-12 | `docs/12-test-and-ci.md` | **done** | 98 | 100% | 4 处 prompt 事实错误（文档已按实测写） |

**B1 核对结论（总控实测复核）**

1. `flow-test`（FLOW-12，98 条锚点全过）
   - 抽查 [`TestWidgetsFlutterBinding @ packages/flutter_test/lib/src/binding.dart:1157`](../../../flutter/packages/flutter_test/lib/src/binding.dart#L1157) → 实测命中。
   - 抽查 [`_selectWeightedToolTests @ dev/bots/test.dart:247`](../../../flutter/dev/bots/test.dart#L247) → 实测命中。
   - 抽查「`dev/bots/bot.sh` 不存在」→ `ls dev/bots | grep bot.sh` 无结果，确认属实。
   - 该 Agent 给出的最有价值发现：**`bin/internal/engine.version` 与 `dart_sdk.version` 在本树均不存在**；
     monorepo 后引擎版本改为 `content_aware_hash.sh` 现算的对象哈希（本树实测 `a1b929ed02c1...`）；
     `last_engine_commit.sh` 因缺 `release-candidate-branch.version` 已不可用（exit 1）。
     此结论与本会话规划期实测（`bin/internal` 无 `engine.version`）一致，交叉印证成立。
2. `flow-web`（FLOW-10，166 条锚点全过）
   - 复核 `configuration.dart` → 只有 `flutterWebUseSkwasm:194`、`useSkia:201`，**确无 `Renderer` 枚举**。
   - 复核 `enum Renderer` → 全仓库仅 [`engine/src/flutter/lib/web_ui/dev/felt_config.dart:11`](../../../flutter/engine/src/flutter/lib/web_ui/dev/felt_config.dart#L11)，确认。
   - 复核 `lib/web_ui` 目录 → 无 `bin/`，有 `dev/` 与 `lib/`，确认。
   - 三处偏差均属**规划期表述错误**而非 Agent 越界，已据此把契约升到 **v2**（见 §三）。
   - 该 Agent 额外确认：`EngineFlutterDisplay.refreshRate` 硬编码 60（[`display.dart:19`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/display.dart#L19)，带 TODO）。

### B2（2026-12-07 17:30 启动）并发 4 个

| Agent | 流程 | 目标文档 | 状态 | 锚点数 | 通过率 | 偏差 |
| --- | --- | --- | --- | ---: | --- | --- |
| `flow-build` | FLOW-02 | `docs/02-build-pipeline.md` | running | — | — | — |
| `flow-engine-init` | FLOW-04 | `docs/04-engine-init.md` | running | — | — | — |
| `flow-render` | FLOW-06 | `docs/06-render-pipeline.md` | running | — | — | — |
| `flow-platform` | FLOW-11 | `docs/11-platform-embedding.md` | **done** | 121 | 100% | 1 处契约错误（H-INPUT-TO-PLATFORM，已修订 v3） |

**flow-platform 核对（总控实测复核）**
- 抽查 exit_anchor [`FlutterViewHandlePlatformMessage @ platform_view_android_jni_impl.cc:1376`](../../../flutter/engine/src/flutter/shell/platform/android/platform_view_android_jni_impl.cc#L1376) → 实测命中。
- 抽查「darwin 源码存在」→ `ls engine/src/flutter/shell/platform/darwin/` 有 `common/ios/macos/graphics`，
  且 `FlutterEngine.mm`/`FlutterViewController.mm`/`FlutterPlatformPlugin.mm` 均在，确认非编造。
- **其提出的契约错误成立**：语义树上报不经 `sendPlatformMessage`。实测
  [`PlatformDispatcher.updateSemantics @ lib/ui/platform_dispatcher.dart:982`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L982) →
  [`PlatformConfigurationNativeApi::UpdateSemantics @ lib/ui/window/platform_configuration.cc:720`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L720)；
  `sendPlatformMessage`（:678）只承载 `flutter/accessibility` 等通道消息。已修订 v3。

### B3（2026-12-07 17:58 启动）并发 4 个 —— 最后一批

| Agent | 流程 | 目标文档 | 状态 | 锚点数 | 通过率 | 偏差 |
| --- | --- | --- | --- | ---: | --- | --- |
| `flow-hotreload` | FLOW-03 | `docs/03-compile-hotreload.md` | **done** | 112 | 100% | 2 处任务书前提错误（已修订 v4） |
| `flow-frame` | FLOW-05 | `docs/05-frame-lifecycle.md` | **done** | 264 | 100% | 4 处措辞/符号名错误（已修订 v5） |
| `flow-input` | FLOW-07 | `docs/07-input-and-semantics.md` | **done** | 149 | 100% | 1 处类名归属 + 1 处跨文档冲突（已修 FLOW-11） |
| `flow-text` | FLOW-09 | `docs/09-text-layout.md` | **done** | 148 | 100% | 2 处任务书路径错误（文档已按实测写） |

**B3 核对结论（总控实测复核）**

1. `flow-hotreload`（FLOW-03）
   - **其主张成立**：`grep -rn "ReloadSources" engine/src/flutter/runtime/` → 零命中；
     引擎 service protocol 白名单 `shell/common/service_protocol.cc` 的 11 个 `_flutter.*` 不含 `reloadSources`；
     `engine/src/flutter/third_party/dart` **目录不存在**；[`resident_runner.dart:1129`](../../../flutter/packages/flutter_tools/lib/src/resident_runner.dart#L1129) 确为 `main.dart.incremental.dill`。
   - 这是我提示词中的**根本性错误**（要求 Agent 去找一个不存在的引擎实现），Agent 正确顶住了并给出真相。
2. `flow-frame`（FLOW-05）
   - **四条全部复核成立**：
     - `OnPlatformViewRender` 全树零命中 → 实际链为 `RuntimeController::Render`(:422) → `Engine::Render`(:522) → `Animator::Render`(:214)。
     - `scheduler/binding.dart` 无 `sort()`；`_transientCallbacks` 为 Map（:565），遍历 `forEach`（:1264），即注册序。
     - [`animator.h:121`](../../../flutter/engine/src/flutter/shell/common/animator.h#L121) 是 `waiter_`（单数），无 `vsync_waiters`。
     - 帧号走 `hooks.dart` 的独立通道，`SchedulerBinding` 看不到。
3. `flow-input`（FLOW-07）
   - **类名归属成立**：[`arena.dart:43`](../../../flutter/packages/flutter/lib/src/gestures/arena.dart#L43) 是 `class GestureArenaEntry`，`:54` 是其 `resolve`；
     `GestureArenaManager` 的解析入口是私有 `_resolve @ :226`。
   - **跨文档冲突成立**：FLOW-11 的 front-matter `to` 仍为旧值。总控已直接修正 FLOW-11 的
     front-matter 与 §6.3，与契约 v3 对齐，两侧现在一致。
4. `flow-text`（FLOW-09）
   - **两条主张成立**：`txt/src/txt/paragraph_builder.cc` 实测 **27 行**；[`paragraph_skia.cc:297`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_skia.cc#L297) 确为
     `paragraph_->layout(width);`（shaping 边界）；native 侧确无 `FontFallbackManager`（仅 web 侧有）。

### 全部 12 份产出汇总

| 文档 | 行数 | 锚点 | 通过 | unverifiable | open_questions |
| --- | ---: | ---: | ---: | ---: | ---: |
| 01-tool-lifecycle.md | 569 | 117 | 117 | 5 | 5 |
| 02-build-pipeline.md | 1171 | 233 | 233 | 9 | 12 |
| 03-compile-hotreload.md | 550 | 112 | 112 | 5 | 4 |
| 04-engine-init.md | 882 | 157 | 157 | 7 | 7 |
| 05-frame-lifecycle.md | 1166 | 264 | 264 | 7 | 10 |
| 06-render-pipeline.md | 974 | 171 | 171 | 8 | 9 |
| 07-input-and-semantics.md | 765 | 149 | 149 | 9 | 8 |
| 08-widget-element-tree.md | 867 | 185 | 185 | 5 | 7 |
| 09-text-layout.md | 642 | 148 | 148 | 8 | 6 |
| 10-web-engine.md | 474 | 166 | 166 | 5 | 6 |
| 11-platform-embedding.md | 518 | 122 | 122 | 10 | 6 |
| 12-test-and-ci.md | 612 | 98 | 98 | 8 | 8 |
| **合计** | **9215** | **1922** | **1922** | **86** | **88** |

### 收尾（S7–S9，2026-12-07 18:2x）

| 步骤 | 结果 |
| --- | --- |
| S7 写 `docs/INDEX.md` | 完成：四层架构图、handoff 衔接图、9 条按目标阅读路径、8 条"纠正流行说法"清单、核心事实速查 |
| S8 全量校验 | `python3 verify_anchors.py --write-audit` → **1922/1922，0 失败**，报告已生成 |
| S9 交付 | 12 份正文 + INDEX + _audit + verify_anchors.py；plan 下 4 份 |

**收尾期额外动作**
- INDEX.md 表格里 20 处路径原为简写（[`commands/create.dart:321`](../../../flutter/packages/flutter_tools/lib/src/commands/create.dart#L321) 之类），导致脚本只校验到 3 条；
  已全部展开为完整相对路径，现在 INDEX 的 13 条锚点也 100% 通过。
- 源码树 `git status --porcelain` 输出 **0 行**，全流程未改动被探索仓库。

---

## 三、契约修订

| 版本 | 时间 | 触发 | 内容 |
| --- | --- | --- | --- |
| v1 | 2026-12-07 | 规划期 | 首版冻结：12 条流程、14 个 handoff、文档契约 |
| v3 | 2026-12-07 | B2 核对后 | 依 flow-platform 实测修订 `H-INPUT-TO-PLATFORM` 的 `to`：语义树走 `PlatformDispatcher.updateSemantics`(:982) → `PlatformConfigurationNativeApi::UpdateSemantics`([platform_configuration.cc:720](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L720))，不经 `sendPlatformMessage`。同时修订 FLOW-09 exit_anchor 为 `ParagraphBuilderSkia::Build`([paragraph_builder_skia.cc:82](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc#L82))（原指向纯虚声明）。 |
| v2 | 2026-12-07 | B1 核对后 | 修订 FLOW-10 边界：删除「Renderer 枚举」「HTML 后端」「web_ui/bin 打包脚本」三处错误表述，改为实测事实。14 个 handoff 锚点**未变**（H-FRAME-TO-WEB 两侧行号实测有效）。 |

---

## 四、待办与风险

| 风险 | 影响 | 应对 |
| --- | --- | --- |
| 子 Agent 整文件读大文件导致超时/成本高 | 进度慢 | 提示词已明令「先 grep 再按 offset 读」；总控在批次核对时抽查 |
| 行号在探索期间漂移 | 合并后校验失败 | 全仓库只读、无并发写；HEAD 固定，漂移风险为零 |
| 某篇只写框架层、不写引擎层 | 跨层证据缺失 | §4.4 红线：FLOW-05/06/09 必须两侧锚点，否则打回 |
| `unverifiable` 被写成陈述句 | 误导读者 | 校对时 grep 文档里的「应该」「通常」，逐个确认 |
