---
doc_id: RUNLOG
title: Flutter OHOS 源码探索 · 执行日志
owner: lead
status: in-progress
confidence: high
source_root: /home/edwin/SourceCode/flutter_ohos
source_rev: cf811c87cd6
started_at: 2026-12-07
---

# 执行日志（03-run-log.md）

> 总控（lead）维护。记录批次、每个 Agent 的偏差、契约修订。
> **每次修订契约都必须在本文件追加一行**，并同步 `01-contract.md` 的修订记录表。

---

## 一、阶段状态总览

| 步骤 | 动作 | 状态 | 产出 |
| --- | --- | --- | --- |
| S0 | 摸底：目录体量、版本、三语言边界 | ✅ 完成 | `00-execution-plan.md` §一 |
| S1 | 冻结契约与提示词 | ✅ 完成 | `01-contract.md`、`02-agent-prompts.md` |
| S2 | 写锚点校验器 | ✅ 完成（已自测） | `docs/verify_anchors.py` |
| S2b | 写 `docs/INDEX.md`（骨架 + 全集衔接图 + 术语表 + 阅读路径） | ✅ 完成（状态为 planned） | `docs/INDEX.md` |
| S3 | 第 1 批：FLOW-01 / FLOW-04 / FLOW-10 | ✅ **完成**（3/3，227 锚点全过） | `docs/01`(65)、`04`(71)、`10`(91) |
| S4 | 总控核对第 1 批 + 契约修订 | ✅ **完成**（R1~R7 共 7 处修订） | 本文件 §四~§十 |
| S4b | 新增 `plan/preflight.py`（下线前自检脚本） | ✅ 完成（验证 0 异常） | `plan/preflight.py` |
| S5 | 第 2 批：FLOW-02 / FLOW-05 / FLOW-06 / FLOW-07 | ✅ **完成**（4/4，423 锚点） | `docs/02`(64)、`05`(68)、`06`(128)、`07`(163) |
| S6 | 第 3 批：FLOW-03 / FLOW-08 / FLOW-09 | ✅ **完成**（3/3，333 锚点） | `docs/03`(64)、`08`(86)、`09`(183) |
| S7 | 写 `docs/INDEX.md`（含跨文档收敛结论 §五） | ✅ **完成** | `docs/INDEX.md` |
| S8 | 全量校验 + 生成 `_audit.md` | ✅ **完成**（983/983） | `docs/_audit.md` |
| S9 | 交付汇报 | ✅ **完成** | 最终答复 |

---

## 二、S0 摸底阶段 · 实测事实留痕

以下均为规划期（2026-12-07，HEAD `cf811c87cd6`）用 `ls`/`find`/`wc -l`/`grep -n` 实测所得，
是后续所有 Agent 的「环境事实」来源。**如需复核，用同样命令重跑即可。**

| # | 事实 | 实测命令/结果 |
| --- | --- | --- |
| 1 | 版本 | **根目录无 `version` 文件**；`git describe --tags` = `3.35.7+ohos-1.0.7-13-gcf811c87cd6`；分支 `oh-3.35.7-release`（曾误标为 `version` 文件内容，见 R5） |
| 2 | 工具链鸿蒙代码 | `packages/flutter_tools/lib/src/ohos/*.dart` = **12 文件 / 3661 行** |
| 3 | 宿主层 C++ | `shell/platform/ohos/**` 非测试 `.cpp`+`.h` = **20366 行** |
| 4 | 宿主层 ArkTS | 非 `ohosTest` 的 `.ets` = **31729 行** |
| 5 | C++ 单测 | `*_unittests.cpp` = **25284 行** |
| 6 | ArkTS 单测 | `ohosTest/**/*.ets` = **27328 行**（其中 `ets/test/` 27005 行） |
| 7 | NAPI 桥 | `napi/platform_view_ohos_napi.cpp` = **3605 行** |
| 8 | 无 Skia 源码 | `engine/src/flutter/skia` 仅 `BUILD.gn`/`flutter_defines.gni`/`modules` |
| 9 | 无 Dart VM 源码 | `engine/src/flutter/third_party/dart` **不存在** |
| 10 | 无构建缓存 | `bin/cache` 不存在；无引擎 `out/` |
| 11 | `engine/ohos` 是 **337 字节 bash 脚本**（曾误判为空目录，见 R3） | `ls -la engine/ohos` → `-rwxrwxr-x 337`；`cat` 见 `python3 .../ohos.py` |
| 12 | 渲染后端三值 | [`ohos_main.cpp:156-169`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L156-L169) 的 `OHOSRenderingAPI` switch |
| 13 | Surface 四实现 | `ohos_surface_{gl_skia,gl_impeller,vulkan_impeller,software}.cpp` |
| 14 | system channels 19 个 | `ls .../systemchannels/ \| wc -l` = 19 |
| 15 | 鸿蒙特有通道 3 个 | `SplitViewConfigSystemChannel`、`SensitiveContentChannel`、`StatusBarClickChannel` |
| 16 | CI 双配置 | `.ci.yaml` 211512 B（上游） vs `.ci_ohos.yaml` 16498 B（鸿蒙） |
| 17 | 框架侧 OHOS 分支 | `grep -rn "TargetPlatform.ohos" packages/flutter/lib/src --include=*.dart` 命中 30+ 处 |

### 2.1 规划期的三个判断（需在第 1 批后复核）

| 判断 | 依据 | 风险 | 复核方式 |
| --- | --- | --- | --- |
| 砍掉上游 12 条流程中的 Widget/渲染/文本/Web 四条 | 这些文件与上游同构，`source_learn/flutter` 已覆盖 | 若某条流程有 OHOS 深度改写则漏 | FLOW-01 实测差异面，若发现某目录改写 >10% 则补流程 |
| 把「无障碍」与「测试/CI」合并成 FLOW-10 | 两者都只改鸿蒙侧、都服务"自证能跑" | 文档可能过载（两个主题） | 若 FLOW-10 超过 800 行，拆成 10/11 两份，编号顺延 |
| 三批 3/4/3 的并行度 | 跨层锚点需成对，同批太多难统一 | 第 2 批 4 个可能冲突 | 第 1 批后观察锚点冲突率，冲突则降到同批 3 个 |

---

## 三、S2 校验器自测记录

`docs/verify_anchors.py` 已用 6 条造数据自测（4 真 2 假）：

```
[FAIL] _selftest.md: 4/6 锚点通过
        ✗ `Bogus`  @  engine/src/flutter/shell/platform/ohos/ohos_main.cpp:88
          第 88 行±1 未找到任一符号: ['Bogus']
        ✗ `OhosMain::Init`  @  engine/src/flutter/shell/platform/ohos/nope.cpp:10
          文件不存在: engine/src/flutter/shell/platform/ohos/nope.cpp
合计: 4/6 通过（2 项失败）
exit=1
```

**结论**：真实锚点（cpp/ets/dart 三类）全部命中，伪造符号与不存在路径均被拦下，退出码正确。

校验器的三条规则（写文档时必须遵守）：
1. 锚点表格式固定 `| # | 符号 | 位置 | 语言 | 说明 |`，`位置`列必须是**反引号包住的完整相对路径 + `:行号`**。
2. 符号名必须出现在该行 **±1 行**内（容忍 clang-format 折行、多行声明）。
3. `.ets` 路径正文可省略前缀，**但锚点表必须写全**，否则脚本找不到文件。

---

## 四、批次执行记录（待填）

### 第 1 批（FLOW-01 / FLOW-04 / FLOW-10）

| Agent | 文档 | 锚点数 | ets/cpp 对数 | unverifiable | open_questions | 偏差 | 结论 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| flow-map | 01-repo-map.md | **65** ✅ | **6 对** | 10 | 8 | 见下 | **通过** |

**FLOW-01 核对结果（总控独立复核）**

| 项 | 结果 |
| --- | --- |
| 锚点校验 | **65/65 通过**，语言 dart 21 / cpp 27 / ets 6 / sh 6 / yaml 2 / gn 1 |
| 行数 | 449 行 |
| ets↔cpp 成对 | 6 对（初始化 / attach / 平台通道 / 渲染载体 / 输入 / 生命周期） |

**FLOW-01 指出的契约错误（全部成立，总控已改）**

| # | 它指出的 | 总控复核 | 处理 |
| --- | --- | --- | --- |
| 1 | `engine/ohos` 不是空目录，是 337 B bash 脚本 | ✅ 成立（见 R3） | 已改 4 处 |
| 2 | 「鸿蒙新增只有四处落点」不完整，另有 6 个含 ohos 的目录 | ✅ **成立且是重要补充**：`fml/platform/ohos` 25、`testing/ohos` 44、`attachment/` 25、`impeller/.../vulkan/ohos` 3、`build/config/ohos` 5、`build/ohos` 2。**注意它们位于 `engine/src/build/` 而非 `engine/src/flutter/build/`** —— 我最初按后者核，误判为不存在，是我错了 | 接受为「落点外补充」，见 §九 |
| 3 | handoff 只写 `H-MAP-TO-TOOL` 一条 | ✅ **裁决：正确做法**。其余 11 条是别的流程之间的边，地图文档只做导航表，不应写进自己的 handoff 冒充出边。**表扬这一处理** | 不改 |
| 4 | 根目录无 `version` 文件 | ✅ 成立（见 R5） | 已改 2 处 |

**重要新增事实（写进 INDEX）**：`is_ohos` 的 GN 定义在
[`engine/src/build/config/BUILDCONFIG.gn:281`](../../../flutter_ohos/engine/src/build/config/BUILDCONFIG.gn#L281)（`current_os == "ohos"` 分支从 `:274` 起），
**不在** `engine/src/flutter/build/` 下 —— 这是「engine/src 与 engine/src/flutter 两棵 build 树」的关键区分。
| flow-engine-init | 04-engine-init.md | **71** ✅ | **6 对** | 6 | 9 | 无 | **通过** |

**FLOW-04 核对结果（总控独立复核）**

| 项 | 结果 |
| --- | --- |
| 锚点 | **71/71 通过**（cpp 58 / ets 11 / gn 2） |
| 行数 | 560 行 |
| 契约一致性 | entry/exit 与契约一致；4 个 handoff 全部用契约 anchor_id，未自创；**零不符** |

**总控已独立复核的 3 条硬结论（逐条跑命令验证，不是照抄）**

1. **`--enable-software-rendering` 在真机上不生效 —— 成立，是真实缺陷。**
   复核 [`ohos_main.cpp:150-161`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L150-L161)：`if (settings.enable_software_rendering)` 块在 `:150` 写 `kSoftware`，
   但它**不是 else-if**，紧随其后的 `:156 if (enable_impeller) ... else ...` 在 `:157`/`:159`
   **无条件覆盖**了该值。→ 走到 `:161` 的 switch 时 `kSoftware` 已不可达（单测除外）。
   这是一个**上游没有、鸿蒙独有的逻辑错误**（Android 侧是 if/else-if 链）。

2. **`FML_CHECK` 在 OHOS 上不 abort —— 成立。**
   复核 [`fml/logging.cc:284-290`](../../../flutter_ohos/engine/src/flutter/fml/logging.cc#L284-L290)：`#ifdef FML_OS_OHOS` 分支只有 `HILOG_ERROR("FML KILL PROCESS")`，
   `#else` 才 `abort()`；[`fml/logging.h:71`](../../../flutter_ohos/engine/src/flutter/fml/logging.h#L71) 的声明是普通 `void KillProcess()`（非 `[[noreturn]]`）。
   → 所以 [`ohos_main.cpp:151`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L151) 那条互斥断言在本平台是**日志级**，不崩。
   **排障含义重大**：遇到后端异常时要搜 hilog，不能指望崩溃栈。

3. **OHOS 默认合并 UI/Platform 线程 —— 成立。**
   `merged_platform_ui_thread` 默认 `kEnabled`（[`settings.h:388`](../../../flutter_ohos/engine/src/flutter/common/settings.h#L388)），故 `thread_host_->ui_thread` 为 null，
   ui_runner == platform_runner。这解释了为什么 `nativeSpawn` 里多处直接跑在 platform 线程。

**FLOW-04 移交 FLOW-09 的线索（已登记到 FLOW-09 提示词）**：
`OHOSShellHolder` 的第二个构造函数（[`ohos_shell_holder.cpp:296`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L296)，派生引擎用）
**未调用** `napi_facade_->SetPlatformTaskRunner(...)`（全树仅 `:258` 一处调用）。
派生引擎的平台消息回传走哪条 runner 需 FLOW-09 复核。
| flow-a11y-test | 10-accessibility-and-ci.md | **91** ✅ | **7 对** | 7 | 12 | 见下 | **通过** |

**FLOW-10 核对结果（总控独立复核）**

| 项 | 结果 |
| --- | --- |
| 锚点校验 | `verify_anchors.py` **91/91 通过**（0 失败） |
| 行数 | 549 行（未超 800，不拆分 —— 原 §2.1 的「超 800 拆 10/11」判断不触发） |
| 语言分布 | cpp 53 / ets 21 / sh 9 / yaml 4 / gn 4 —— 三语言覆盖达标 |
| 结构 | 8 节齐全，front-matter 字段齐全，`source_rev` = cf811c87cd6 ✅ |

**总控已独立复核的 FLOW-10 关键结论**（不是照抄其回报）：

1. **「语义树 C++ 直连 ArkUI、不过 ArkTS」成立**。复核证据：
   `grep -n "script:" .ci_ohos.yaml | grep -c ...` 之外，核心是
   `OH_NativeXComponent_GetNativeAccessibilityProvider` 在 [`ohos_xcomponent_adapter.cpp:582`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L582) 取 provider
   并注册 C 回调 —— 全程无 ArkTS 参与。
2. **`ci/test.sh` / `compile.sh` / `prepare.sh` 在本仓库 CI 中是死链，成立**。
   复核：`.ci_ohos.yaml` 的 **55 处 `script:` 全部指向 `ci/scripts/*.sh` 或
   `engine/src/flutter/ci/*.sh`**，`grep -n "ci/test.sh\|ci/compile.sh\|ci/prepare.sh" .ci_ohos.yaml`
   **返回 NONE**。这三个脚本唯一的出现是 [`dev/bots/analyze.dart:2767`](../../../flutter_ohos/dev/bots/analyze.dart#L2767) 的**可执行位白名单**。
   → 结论：它们是外部厂商 CI 的 `preCompile/compileCMD/testCMD` 兼容壳，本仓库内无人调用。
   这是**规划期完全没预见到的重要事实**，已确认写入文档。
3. **`25284` 行口径已对上**：35 个 `*_unittests.cpp` = 25083 行，
   加 `testing/ohos_unittests_entry.cc`(201) = 25284 ✅（与总控 §二 第 5 条一致）。
4. **[`platform_view_ohos.cpp:204`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L204) drain 行偏移**：实测 drain 循环在 **202-209**，
   契约写「第 204 行附近」，属可接受近似，但已在文档中按实测 202-209 写。

**FLOW-10 提出的契约不符（总控裁决）**

| # | 不符项 | 裁决 |
| --- | --- | --- |
| 1 | 冻结表缺少无障碍专属 anchor_id，被迫借用 `H-RENDER-TO-TEXTURE` | **接受**，见 R4 §九：第 2 批后补 `H-RENDER-TO-A11Y`。本轮不新增（避免影响已派出的 FLOW-04/06）。**不计为违规** |
| 2 | 契约称 `.ci_ohos.yaml` 阶段从 `:93` 起，实测 `preparation_steps:` 在 `:92` | **接受**，文档按实测写即可。属总控 1 行偏差，不修契约（不影响判据） |
| 3 | 契约称 drain「第 204 行附近」，实测 202-209 | **接受**，同上 |

**FLOW-10 证伪的通识（要写进 INDEX）**：
[`platform_view_ohos_unittests.cpp:2064`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos_unittests.cpp#L2064) 的用例名 `UpdateSemanticsDrainsQueueWhenProviderSet`
与断言不符（末尾无断言）。→ **「从测试名反推行为」这条方法在本仓库并非普适**，
`ohos_semantics_node_unittests.cpp`（166 个 TEST_F，自造 ArkUI setter 桩截获入参）才是可信契约源。
这条要写进 INDEX §阅读须知，提醒后续读者别被测试名误导。

### 第 2 批（FLOW-02 / FLOW-05 / FLOW-06 / FLOW-07）

| Agent | 文档 | 锚点数 | ets/cpp 对数 | unverifiable | open_questions | 偏差 | 结论 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| flow-tool | 02-tool-build-pipeline.md | **64** ✅ | 0 对（不跨 ArkTS，理由已说明） | 5 | 10 | 4 处（见 §十一） | **通过** |

**FLOW-02 核对结果**

| 项 | 结果 |
| --- | --- |
| 锚点 | **64/64 通过**（dart 60 / ets 4 / cpp 0） |
| 行数 | 469 行 |
| ets↔cpp 成对 | 0 对 —— **总控裁决：可接受**。本流程执行期（build 时刻）不跨 ArkTS 边界；ets 仅作为 `flutter create` 的**模板产物**出现（生成方向），§5 已说明理由 |
| 契约不符 | 4 处，全部接受，见 §十一 |
| flow-arkts-host | 05-arkts-embedding.md | **68** ✅ | **15 对** | 6 | 9 | 3 处（见下） | **通过** |

**FLOW-05 核对结果**

| 项 | 结果 |
| --- | --- |
| 锚点 | **68/68 通过**（ets 55 / cpp 13，全部完整相对路径） |
| 行数 | 605 行 |
| ets↔cpp 成对 | **15 对** —— 本批最高，含反向 `InvokeJsMethod` 7 个 |

**总控独立复核 NAPI 三方一致性（FLOW-05 的核心产出，逐条重算）**

我自己写脚本重算了一遍，结论与它**完全一致**：

| 项 | 实测 |
| --- | --- |
| `library_loader.cpp` 导出表 | **78 条目 / 77 唯一名**（`nativeSetFontWeightScale` 重复，与 FLOW-04 的结论互相印证） |
| `index.d.ets` 声明 | **64 条**（语法是 `export const nativeXxx: (...) => ...`，**不是** `function`） |
| **实现了但没声明** | **13 项** ✅ 完全对上 |
| 声明了但没实现 | **0 项** ✅ |
| ArkTS 实际调用 | 67 处 / 64 唯一名；「调用了没实现」**0 项** |

> **复核过程留痕（我自己的一个坑）**：第一次用单行正则只匹配到 18 条，一度以为 FLOW-05 报错。
> 实际 `DECLARE_NAPI_FUNCTION` 大量跨行（如 `:21` 起的多行形式），
> 必须用 `DECLARE_NAPI_FUNCTION\(\s*"` 跨行匹配才得 78 条。
> **教训**：核对别人数字时，先确认自己的解析方式对得上源码格式，不要先怀疑对方。

**13 项「实现了没声明」清单**（FLOW-05 给出，我复核一致）：
`nativeCleanupMessageData`、`nativeDeferredComponentInstallFailure`、
`nativeFlutterTextUtils{IsEmoji,IsEmojiModifier,IsEmojiModifierBase,IsRegionalIndicator,IsVariationSelector}`、
`nativeGetIsSoftwareRenderingEnabled`、`nativeGetPixelMap`、`nativeLoadDartDeferredLibrary`、
`nativeMarkTextureFrameAvailable`、`nativeNotifyLowMemoryWarning`、`nativeUpdateOhosAssetManager`。
且这批在 ArkTS 侧**零调用** —— 说明是「C++ 单方面注册、ArkTS 不感知」的接口。

**FLOW-05 指出的 3 处契约不符（总控裁决：全部接受，是我的简报不准）**

| # | 我写的 | 实测 | 裁决 |
| --- | --- | --- | --- |
| 1 | `onAreaChange` 「被调用 10+ 次」 | `:1154` 是**定义**，**9 个调用点**（`:448 :554 :588 :624 :637 :811 :966 :1441 :1450`） | 接受，文档按 9 点写 |
| 2 | 把 `FlutterComponent`/`XComponentStruct` 当视图链一环 | 两者**全树无引用**；真渲染在 `FlutterPage.ets:19` 的 `FlutterSurface`；`FlutterComponent` 仅经 `index.ets:5` 对外导出 | 接受，**这是重要纠正** —— 我把「导出了」当成「在用了」 |
| 3 | 「`FlutterNapi` 是唯一 NAPI 通道」 | 不是：`AccessibilityChannel` / `StringUtils` / `FlutterPage` 三个文件**直接 import libflutter.so** 越轨直连 | 接受，这解释了为何 13 个未声明接口仍能工作 |

**签名级断裂 3 处（FLOW-05 发现，进 open_questions）**：
1. `nativeSetAccessibilityFeatures` 声明 `(flags, responseId)` 但 cpp 读 `args[0]` 为 `shell_holder` —— **签名不匹配**。
2. `notifyLowMemoryWarning` → `nativeNotifyLowMemoryWarning` **方法体为空**，内存压力到不了 native。
3. `dispatchSemanticsAction` → `nativeDispatchSemanticsAction` **空体且不在导出表**。
| flow-render | 06-render-and-surface.md | **128** ✅ | 4 对 | 6 | 12 | 3 处（见下） | **通过** |

**FLOW-06 核对结果（本批锚点最多，128 条）**

| 项 | 结果 |
| --- | --- |
| 锚点 | **128/128 通过**（cpp 112 / ets 13 / gn 3） |
| 行数 | 757 行（接近 800 阈值，但未超，不拆） |

**总控已独立复核的 3 条关键结论**

1. **「GL+Impeller 曾接线、被主动摘除」—— 成立，且有 git 实证。**
   复核 `git log -1 cc1235737f0` → `adjust for 3.22 app launch and implement ohos impeller suface/context`
   （Gao Di，2024-06-06），该 commit 同时改了 `settings.h`、`impeller/.../capabilities_vk.*`、
   `surface_context_vk.*` 等。FLOW-06 的溯源说明：同 commit 把 `kOpenGLES` 分支由
   `if (enable_impeller_) OHOSSurfaceGLImpeller` 改成**无条件 GLSkia**，并删掉工厂的 `enable_impeller` 参数。
   → **结论从「未接线的预留」升级为「曾接线、后被主动摘除」**，比我在 R2 时的判断更精确。
   我原先在 run-log §五 写的是「未接线的实现 / 是否预留待查」，现按实证更正。

2. **`ohos_unified_surface` 是「不可用草案」—— 成立。**
   复核 `grep -n "unified" shell/platform/ohos/BUILD.gn` → **ZERO 命中**（根本没参与编译）。
   FLOW-06 另指出其 `CreateSnapshotSurface` 缺返回类型、不可编译、零引用。
   → 我在 FLOW-06 提示词里假设的「surface 复用」功能**没有源码支撑**，其真实复用逻辑在
   `SetDisplayWindow` 的同 handle 分支与离屏 `OH_NativeImage`。

3. **`CreateSurface` 无判空 → 故障形态是 SIGSEGV 而非断言 —— 成立，是真缺陷。**
   复核 [`platform_view_ohos.cpp:122-135`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L122-L135)：
   `:122 ohos_surface_ = surface_factory_->CreateSurface();`
   `:129 task_runners_.GetRasterTaskRunner()->PostDelayedTask([surface = ohos_surface_]() { surface->PrepareGpuSurface(); }, ...)` —— **未判空就捕获进 lambda**；
   唯一防线 `:133 FML_CHECK(ohos_surface_ && ...)` 在 OHOS **不 abort**（R2 已证）。
   → 若 `CreateSurface` 返回 null（`default: FML_DCHECK(false); return nullptr`），
   raster 线程 1ms 后解引用空指针 → **SIGSEGV**。这与「有断言保护」的直觉相反。

4. **`SetDisplayWindow` 失败被吞 —— 成立。**
   复核 `:178-190`：失败只走 `FML_LOG(ERROR)`，随后 `:190 PlatformView::NotifyCreated()` **无条件执行**。
   → Vulkan 缺 `VK_OHOS_surface` 时可能**黑屏且静默**。

5. **快照仅 GL 路径可用 —— 成立。**
   复核 [`surface/ohos_surface.cpp:23-25`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/surface/ohos_surface.cpp#L23-L25)：基类 `CreateSnapshotSurface()` 恒 `return nullptr;`，
   Vulkan/Software 未覆写；而 [`shell.cc:831`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L831) 无条件注入 producer。
| flow-vsync | 07-vsync-and-frame.md | **163** ✅ | 5 对（+cpp↔dart 3 对） | 6 | 15 | 1 处（见下） | **通过** |

**FLOW-07 核对结果（锚点最多的单篇）**

| 项 | 结果 |
| --- | --- |
| 锚点 | **163/163 通过**（cpp 131 / ets 21 / dart 9 / gn 2） |
| 行数 | 613 行 |

**契约错误（FLOW-07 纠正，我接受）**：我写的「vsync 源在 ArkTS 侧」**不成立**。

复核证据（`vsync_waiter_ohos.cpp`）：

| 事实 | 锚点 |
| --- | --- |
| C++ **直接调 NDK** 建 handle | `:30-31` `OH_NativeVSync_Create("flutterSyncName", ...)` |
| C++ **直接调 NDK** 请求帧 | `:114` `OH_NativeVSync_RequestFrameWithMultiCallback(handle, &OnVsyncFromOHOS, weak_this)` |
| `NativeVsyncChannel` 只是控制面 | ets `:39` `implements MethodCallHandler`，收 Dart 的 MethodCall，**不产生 vsync** |

→ 正确模型是「**热路径 C++ 直连 NDK（pull 模型），冷路径走 ArkTS 通道**」。
我在 FLOW-07 提示词里预设有误，文档已按源码纠正并显式标注为常见误解。

**总控已独立复核的 3 条实质发现**

1. **`firstCall` 与合并线程交互 —— 推导成立。**
   合并后 `ui_runner == platform_runner`（[`ohos_shell_holder.cpp:225`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L225)），mask 不含 kUi，
   `ThreadHost` 不建 ui 线程 → `host_config.ui_config` 的 `kDisplay→QOS_USER_INTERACTIVE` **无线程可施**。
   → `OnVsyncFromOHOS:127-132` 的 `firstCall` 是合并配置下平台线程**唯一一次** QoS 提升。
   **这是「省一条线程」的隐性代价**，值得写进 INDEX。

2. **`SetDvsyncSwitch` 末端未接线 —— 成立，我已复核。**
   `grep -rn "SetDvsyncSwitch"` 非单测只有：`.h:41` 声明、`.cpp:183` 定义、`:195/:204` 内部日志。
   **零调用者**。而 [`napi/platform_view_ohos_napi.cpp:2980-2991`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L2980-L2991) 的 `nativeSetDVsyncSwitch`
   取到 waiter 后**只 `LOGD("EnableDVsync"/"DisableDVsync")`**，从未调用它。
   → 「两端就绪、中间断一节」的典型。DVsync（动态 vsync 降频）配置在鸿蒙上**实际不生效**。

3. **`AttachNativeVsync` 多引擎冲突 —— 成立。**
   key 硬编码 `"VsyncWaiterOHOS"`（`.cpp:37`），且 `OhosVsyncVotingMgr` 用 `map::insert`
   （同 key 不覆盖）→ 多引擎时第二个 handle 进不了表，任一引擎析构会删共享条目。

**FLOW-07 自我更正一处（值得记录）**：FLOW-06 留给它的 `-2ms` 判断，
它最初判为「与 vsync period 无关」，后据 [`ohos_surface_gl_skia.cpp:258-260`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_surface_gl_skia.cpp#L258-L260) 注释
（「vsync may get a perid of 7.1 ms when 120hz」）**自行推翻**，改为「与 vsync period 直接相关」。
**这是本项目中子 Agent 主动纠错的第一个案例**，方法（读源码注释而非凭推理）值得肯定。

### 第 3 批（FLOW-03 / FLOW-08 / FLOW-09）

| Agent | 文档 | 锚点数 | ets/cpp 对数 | unverifiable | open_questions | 偏差 | 结论 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| flow-device | 03-device-deploy.md | **64** ✅ | 3 组 | 7 | 19 | 3 处（见下） | **通过** |

**FLOW-03 核对结果**

| 项 | 结果 |
| --- | --- |
| 锚点 | **64/64 通过**（dart 60 / ets 3 / cpp 1） |
| 行数 | 642 行 |
| 成对锚点 | 3 组（route / start-paused·trace-systrace / hilog） |

**FLOW-03 指出的 3 处契约不符（总控复核：全部成立，是我的简报不准）**

| # | 我写的 | 实测 | 复核 |
| --- | --- | --- | --- |
| 1 | `hdc_server.dart` 常量在 `:12-13` | 在 **`:11-12`** | ✅ `sed -n '9,16p'` 确认 |
| 2 | 类名 `OhosDeviceDiscovery` | 实为 **`OhosDevices extends PollingDeviceDiscovery`**（[`ohos_device_discovery.dart:18`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device_discovery.dart#L18)） | ✅ 确认。**我用了文件名臆造类名** |
| 3 | 安装 cmd 列表 `:123-129`，`bm` 在 `:127` | 列表 `:122-129`，`bm` 在 `:127` | ✅ 确认 |

> 第 2 条是典型错误：**由文件名反推类名**。`ohos_device_discovery.dart` 里没有
> `OhosDeviceDiscovery` 这个类，只有 `OhosDevices`。与 R1（由 yaml 命令串反推目录）同源。

**总控已独立复核的 2 条高价值缺陷**

1. **`takeScreenshot` 的 `file recv` 是笔误 → 截图功能实际不可用 —— 成立。**
   复核 [`ohos_device.dart:88-92`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L88-L92)：
   ```
   await _processUtils.run(
     hdcCommandForDevice(<String>['file recv', remotePath, outputFile.path]),  // ← 'file recv' 一个元素
   ```
   而**同文件** `:120` / `:126` 正确写成 `<String>['file', 'send', ...]`（两个元素）。
   `hdcCommandForDevice` → `getHdcCommandCompat` 只做参数拼接，**无 join/split**；
   `runInShell` 恒 false → hdc 收到一个含空格的单参数 `"file recv"` → 命令失败。
   → **`flutter screenshot` 在鸿蒙上不可用**。判为笔误（同文件另一处写法正确）。

2. **`stopApp` 的 `aa detach` 用 throwOnError → `force-stop` 永不执行 —— 成立。**
   复核 `:419`：`await runHdcCheckedAsync(<String>['shell', 'aa', 'detach', '-b', app.id]);`
   `runHdcCheckedAsync` 内部 `throwOnError: true`（`:464-465`）。
   → 若 `detach` 失败（如应用本就没 attach）直接抛异常，`:421-423` 的 `force-stop` **永远不执行**。
   → **应用停在后台而工具以为已停止**。

**另外记下（FLOW-03 报告，进 open_questions）**：
`HdcLogReader._fatalCrash` 全文件无置 true 点 → tombstone 分支是死代码；
`provideVmService` 空实现 → 日志能力整体弱于 `AdbLogReader`。
| flow-input | 08-input-events.md | **86** ✅ | **11 对** | 9 | 19 | 3 处（见下） | **通过** |

**FLOW-08 核对结果**

| 项 | 结果 |
| --- | --- |
| 锚点 | **86/86 通过**（全库 800/800） |
| 行数 | 789 行（接近 800，未超） |
| 成对锚点 | **11 对** —— 含 4 对 cpp↔ets 反向 napi、3 对 ets↔dart、2 对表/通道、1 对系统↔cpp、1 对 cpp 自发 |

**FLOW-08 指出的 3 处契约不符（总控复核：全部成立，都是我的简报错）**

| # | 我写的 | 实测 | 复核 |
| --- | --- | --- | --- |
| 1 | `getScaledTouchEventCoordinates` | **该函数不存在**（全树 grep 零命中）。真实是三个：`GetScreenToLayoutScale`（`.cpp:54` 匿名命名空间）、`PlatformViewOHOS::GetScreenToPlatformViewLayoutScale`（[`platform_view_ohos.cpp:359`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L359)，= system_density/flutter_dpr）、`ScaleTouchEventCoordinates`（`.cpp:69` 静态） | ✅ 确认。**我凭空写了一个函数名** |
| 2 | XComponent 回调「三条链」 | **五条**：另加 `DispatchHoverEventCB`→`OnDispatchMouseLeaveEvent`（`:284`→`:296`）、`OnMouseWheel`→`OnDispatchMouseWheelEvent`（`:144`→`:833`，API<15 滚轮降级） | ✅ 确认（`:252/:262/:274/:284` + `:144`） |
| 3 | 「NAPI 回调投递到 platform task runner」 | **并非投递**：napi 环境绑 ArkTS 主线程（`napi:632` 的 `napi_get_uv_event_loop`），`HandleTouchEvent` **同步跑完**；后续 `RunTask(kUI)` 因线程合并而**同线程立即执行** | ✅ 逻辑成立 |

> 第 1 条是 R1~R8 以来**最严重的一类错误**：不是数字偏差，而是**编造了一个不存在的符号**。
> 这正是我在质量红线里对子 Agent 一票否决的行为。总控自己犯了，必须记下。

**总控认定最有价值的 3 条发现**

1. **「合并线程」的连锁后果比预期更深**：[`settings.h:388`](../../../flutter_ohos/engine/src/flutter/common/settings.h#L388) 默认 kEnabled →
   [`ohos_shell_holder.cpp:225`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L225) `ui_runner = platform_runner`，`:161` 的 ThreadHost mask 无 kUi（物理无 UI 线程）。
   故 [`shell.cc:1172`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L1172) 的 `PostTask(GetUITaskRunner())` 是**同线程自我投递**；
   [`shell.cc:1170`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L1170) 的 DCHECK 因 `FML_CHECK` 不 abort 而**形同虚设**。
   → 这是「省一条线程」付出的**隐蔽代价**，三个流程（04/07/08）交叉印证。

2. **OHOS 从不发 `kRemove`**（全树无写入点）→ `PointerDataPacketConverter` 的 `states_[device]` 永不清除，
   配合 `device = touchEvent->id`，**id 复用时残留状态会误判**。这是真实输入 bug 线索。

3. **键盘三通道并行**：`KeyboardManager.onKeyEvent` 同时喂 `flutter/keydata`（二进制，主路）与
   `flutter/keyevent`（JSON raw 路），**每键发两遍**；`flutter/keyboard` 是 Dart→OHOS 的查询通道（方向相反）。

**FLOW-08 的自查纪律值得记录**：它中途一次批量替换因正则边界处理不当产生了文件名重复拼接
（如 `ohos_xcomponent_adapterohos_xcomponent_adapter.cpp`）与行号错位，
**自行从备份回滚、用负向后顾断言重做，并对 ~470 处正文行号做自动越界审计 + 逐条人工核对**。
这是本项目第一次出现「子 Agent 主动发现并修复自身批量编辑污染」的案例。
| flow-channel | 09-platform-channels.md | **183** ✅ | **12 对** | 6 | 17 | 6 处（见下） | **通过** |

**FLOW-09 核对结果（锚点最多的单篇，全库 983/983）**

| 项 | 结果 |
| --- | --- |
| 锚点 | **183/183 通过** |
| 行数 | 867 行（**超过 800 阈值**，但作为单一主题「通道+插件+纹理」仍连贯，总控裁决**不拆**，理由见下） |
| 成对锚点 | 12 对（要求 ≥8） |

**FLOW-09 指出的 6 处契约不符（总控复核：全部成立，全是我错）**

| # | 我写的 | 实测 | 复核 |
| --- | --- | --- | --- |
| 1 | `plugin/common/` **27** 个文件 | **28** 个（多的是 `Any.ets`）；Sendable 恰 11 个 | ✅ `ls \| wc -l` = 28 |
| 2 | systemchannels：19 文件 = 17 真实 + 2 非通道（`SystemChannel` 基类、`TestChannel`） | **19 个全是真实通道**：`SystemChannel` 建 `flutter/system`（`:32`）、`TestChannel` 建 `flutter/test`（`:26`），**都不是基类**。另有 2 条通道在别处：`flutter/isolate`、`dev.flutter/channel-buffers` | ✅ 确认。**我把 `SystemChannel` 当成基类，纯属望名生义** |
| 3 | `SensitiveContentChannel` / `StatusBarClickChannel` / `SplitViewConfigSystemChannel` **三个是鸿蒙特有** | **只有后两个是**。`SensitiveContentChannel` **Android 有同名同通道名实现**（`shell/platform/android/.../SensitiveContentChannel.java`）。真正 OHOS-only 的是 SplitView / StatusBar / NativeVsync / DisplayMetrics **四个** | ✅ `find` 确认 Android 侧存在 |
| 4 | 「13 项未声明里有 5 个纹理相关」 | **只成立 1 个**：`nativeMarkTextureFrameAvailable`；register/unregister/getWindowId/setNativeImage **都有声明** | ✅ 接受 |
| 5 | 暗示 NAPI 重复注册「后注册覆盖先注册」（隐患） | 实为两条指向**同一函数指针**，行为等价、**无害**。真正风险是 `napi_define_properties` **返回值未检查** | ✅ 接受，这是更准确的判断 |
| 6 | — | `.java` 无法进锚点表（校验器只收 dart/cpp/h/cc/ets/gn 等），故 Android 对照改用 `.h` 承载 | ✅ 合理变通 |

**FLOW-09 的关键复核结论（总控采纳）**

1. **派生引擎 runner 疑点：不是缺陷**。`platform_task_runner_` 是 **write-only 字段**（无读取点），
   与消息回传**无因果关系**；派生引擎实际走父引擎的 runner。
   → FLOW-04 移交的这个疑点就此关闭。
2. **合并线程下 handler 恒在 ArkUI 主线程**，阻塞会**同时冻结 ArkUI 与 Dart 投递**。
   这是 04/07/08/09 四条流程交叉印证的同一根因。
3. **主链路一次往返 4 次拷贝**，零拷贝只存在于 `isSingleThreadMode` 的 Worker 路径。

**总控裁决：867 行为何不拆**
`00-execution-plan.md` §2.1 预留的拆分条件是「>800 行」。本文 867 行略超，但：
- 主题是单一链条「通道 → 消息 → 纹理」，拆开会让「一次往返 4 次拷贝」这类**跨节结论**被割裂；
- 拆分会新增编号（11），与「10 条流程」的既定口径冲突，影响 INDEX 与全部 front-matter 引用。
→ **维持不拆**，改为在 INDEX 里标注「09 为本套最长文档（867 行），建议分两次阅读」。

---

## 五、契约修订记录（待填）

| 轮次 | 触发 | 修订内容 | 影响文档 |
| --- | --- | --- | --- |
| R1 | S3 派出前，总控复核 FLOW-10/FLOW-02 前提时发现两处事实错误 | ① **`ci/ohos/` 目录不存在** —— 实际是 `ci/` 根下 4 个脚本 + `ci/scripts/` 顶层 37 个脚本（递归 66）。已修正 plan 三份文档中全部 10 处引用。② **FLOW-02 的 builder 判定条件补全**：原文只说「找到另一套实现在哪」，实测为 [`OhosHvigorBuilder @ hvigor.dart:366`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L366)，判定链 [`hvigor_utils.dart:211-220`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor_utils.dart#L211-L220)（看 `hvigorfile.ts`/`include_flutter.ts` 是否含 `flutter-hvigor-plugin`），分派点 `:403/:479/:572`。 | 00 / 01 / 02 |

### R1 详细取证

**修订 ① `ci/ohos/` 不存在（总控自身错误）**

规划期我依据 `.ci_ohos.yaml` 里的 `sh ci/ohos_ci_runner.sh` 字样，误以为脚本在 `ci/ohos/` 子目录。
实测 `ls -la ci/ohos/` 返回「没有那个文件或目录」，真实布局：

```
ci/compile.sh  ci/prepare.sh  ci/test.sh  ci/ohos_ci_runner.sh  ci/ohos_ci_runner.bat   （根下 5 个）
ci/scripts/    顶层 37 个 .sh/.py（递归 66 个，含平台子目录）（runner.py 358 行、publish.py 229 行、logger.py 27 行、arkts_linter_cli.py 17 行）
ci/resources/  cipd_manifest.txt / cipd_manifest.versions / .gclient / pubspec_ohos.yaml
```

**教训**：从配置文件的命令字符串反推目录结构会出错，必须 `ls` 实测。

**修订 ② builder 判定条件（把「找到它」升级为「给出判据」）**

实测调用链与判据：

| 证据 | 位置 |
| --- | --- |
| `abstract class OhosBuilder` | [`ohos_builder.dart:32`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_builder.dart#L32) |
| `class OhosDartBuilder implements OhosBuilder`（旧版，无插件） | [`ohos_builder.dart:66`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_builder.dart#L66) |
| `class OhosHvigorBuilder implements OhosBuilder`（鸿蒙化插件，直接依赖源码） | [`hvigor.dart:366`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L366) |
| `OhosHvigorBuilder` 持有 `final OhosDartBuilder _ohosDartBuilder` | [`hvigor.dart:388`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L388) |
| `bool useHvigorTsBuilder(p)`：`isModule ? include_flutter.ts : hvigorfile.ts`，内容含 `flutter-hvigor-plugin` | [`hvigor_utils.dart:211`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor_utils.dart#L211) |
| `bool useHvigorDartBuilder(p) => !useHvigorTsBuilder(p)` | [`hvigor_utils.dart:218`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor_utils.dart#L218) |
| 三个分派点 | [`hvigor.dart:403`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L403) / `:479` / `:572` |
| 两处调用者：命令入口 / run 自动构建 | [`commands/build_hap.dart:86`](../../../flutter_ohos/packages/flutter_tools/lib/src/commands/build_hap.dart#L86) / [`ohos_device.dart:262`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L262) |

**修订 ③ 渲染后端「四套实现」的口径修正（R2）**

规划期 §一要 3 写「四种 surface」，实测**分派只有三个分支**：

| 事实 | 位置 |
| --- | --- |
| surface 工厂：kSoftware/kOpenGLES/kImpellerVulkan 三分支 + default `FML_DCHECK(false)` | [`platform_view_ohos.cpp:51`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L51) |
| context 工厂：同样三分支 | [`platform_view_ohos.cpp:73`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L73)（switch `:77`） |
| `ohos_surface_gl_impeller.*` / `ohos_context_gl_impeller.*` 四文件存在 | 目录可见 |
| 但**非单测代码 grep `OHOSSurfaceGLImpeller|OHOSContextGLImpeller` 0 命中** | 实测 |

**结论**：OHOS 上**不存在「GL + Impeller」运行时组合**；那四个文件是未接线的实现。
已把该疑点写进 FLOW-06 提示词要求其复核并给结论（是否预留 / 是否废弃）。
同步修正 `00-execution-plan.md` §一 第 3 条与 §二 的 FLOW-06 描述。


---

## 六、R3 · 总控错误记录：`engine/ohos` 被误判为空目录

**错误**：规划期（§一 第 6 条）与全部三份 plan 文档都写「`engine/ohos` 是空目录（0 文件）」，
并据此提醒子 Agent「别去那里找」。`02-agent-prompts.md` §0 通用前缀也带着这条错误前提，
等于把错误下发给了全部 10 个 Agent。

**真相**（FLOW-10 的 flow-a11y-test 在执行中实测发现并上报）：

```
$ ls -la engine/ohos
-rwxrwxr-x 1 edwin edwin 337 12月  7 20:28 engine/ohos
$ cat engine/ohos
#! /bin/bash
# Copyright (c) 2023 Hunan OpenValley Digital Industry Development Co., Ltd. ...
python3 ./src/flutter/attachment/scripts/ohos.py "$@"
$ test -d engine/ohos && echo DIRECTORY || echo NOT-A-DIRECTORY
NOT-A-DIRECTORY
```

它是**引擎构建启动脚本**（bash），Linux/macOS 版；`engine/ohos.bat` 是 Windows 版，
两者都转发到 `engine/src/flutter/attachment/scripts/ohos.py`。

**根因**：规划期我用 `find engine/ohos -maxdepth 4` 探索，`find` 对一个普通**文件**参数
只会把它自身打印出来、不会列内容（因为 `-maxdepth` 对文件无意义），我把「只输出一行」
误读成了「目录为空、0 个子项」。**正确做法应先 `ls -la` 判断类型**。

**修复**：已更正 `00-execution-plan.md`（§一 第 6 条、§二的差异表）、
`01-contract.md` §四 第 6 条、`02-agent-prompts.md` §0 通用前缀、本文件 §二 第 11 行。

**教训（写入后续流程）**：
1. 判断「目录/文件」一律先 `ls -la` 或 `test -d`，不要靠 `find` 的输出行数反推。
2. 下发到子 Agent 的「环境事实」必须有**可直接复现的命令 + 原始输出**，
   而不是我的转述 —— 转述会固化我的误判。R1 的 `ci/ohos` 错误同属此类。


## 七、R4 · 总控数字错误（由 FLOW-10 的 open_questions 反向查出）

flow-a11y-test 在 open_questions 第 7、8 条指出两处「契约称 X，实测 Y」。总控复核后确认**是我错了**，
两处都已按实测更正：

| 项 | 我原先写的 | 实测 | 复现命令 |
| --- | --- | --- | --- |
| ArkTS 单测行数归属 | `flutter/src/ohosTest/ets/test/` = 27328 行 | `ets/test/` = **27005 行**；27328 是整个 `ohosTest/`（含 `testability/` 等） | `find .../ets/test -name "*.ets" \| xargs wc -l` → 27005；`find .../ohosTest -name "*.ets" → 27328` |
| `ci/scripts/` 脚本数 | **46 个**（凭空取整，无依据） | 顶层 **37**（33 sh + 4 py）；递归 **66**（含 mac_arm64/mac_x86/windows 子目录与 arkts_linter） | `ls ci/scripts/*.sh ci/scripts/*.py \| wc -l` → 37；`find ci/scripts -name "*.sh" -o -name "*.py" \| wc -l` → 66 |

**根因**：27328 是我把「ohosTest 全目录」当成「ets/test 目录」；
46 则是我在写提示词时**没有实测就写了一个约数**，这正是我在质量红线里禁止子 Agent 做的事。
**已同步更正** `00/01/02/03` 四份 plan 文档。

**教训**：总控自身也必须遵守「锚点/数字必须实测」的红线。下发前的每个数字都要有可复现命令。
本轮 R1~R4 四处错误（`ci/ohos` 目录、builder 判据、`engine/ohos` 类型、两个数字）全部是同一病根：
**转述代替实测**。后续批次下发前，凡是数字与路径，一律现场跑命令确认。

### 关于 FLOW-10 提出的第 9 条（缺无障碍专属 anchor_id）

flow-a11y-test 指出冻结表里没有无障碍专属 anchor，被迫借用 `H-RENDER-TO-TEXTURE`。
**接受该建议**，但**不在本轮新增** —— 冻结表新增锚点需同步 01-contract 与 00-plan 两处，
且会影响已派出的 FLOW-04（其 handoff 段引用冻结表）。处理方式：

- 记入 `docs/INDEX.md` 的「待办修订」；
- 在第 2 批（FLOW-06 产出后）统一新增 `H-RENDER-TO-A11Y`（06→10），
  届时 06 与 10 都已完成，改锚点成本最低；
- 在此之前，FLOW-10 用 `H-RENDER-TO-TEXTURE` 表达依赖是**可接受的临时妥协**，不算违规。


## 八、R5 · 总控错误记录：根目录 `version` 文件不存在

**错误**：`02-agent-prompts.md` §0 与 `03-run-log.md` §二 第 1 行都写「`version` 文件 =
`3.35.7+ohos-1.0.7-13-gcf811c87cd6`」。

**真相**（FLOW-01 的 flow-map 实测发现）：

```
$ ls -la version   → 没有那个文件或目录
$ git describe --tags  → 3.35.7+ohos-1.0.7-13-gcf811c87cd6
```

仓库根**确实没有** `version` 文件（上游 flutter 有，本 checkout 无）。版本串只能从 git tag 取。

**根因**：规划期我在一条命令里同时跑了 `cat version; git describe --tags`，
`cat` 失败但 `git describe` 输出了正确字符串，我把输出错误归因给了 `cat version`。
这是「**多命令串联时把 A 的输出记到 B 名下**」的典型错误。

**已修正**：`02-agent-prompts.md` §0、`03-run-log.md` §二 第 1 行。

**教训**：一条命令里跑多个探测时，必须逐条独立执行或显式标注哪个输出属于哪条命令；
拿不到的文件直接记「不存在」，不要用相邻命令的输出顶替。

### R1~R5 错误汇总（同一病根：转述代替实测）

| # | 错误 | 病根 |
| --- | --- | --- |
| R1 | `ci/ohos/` 目录不存在（实为 `ci/` + `ci/scripts/`） | 从 yaml 里的命令字符串反推目录结构 |
| R2 | builder 判据缺失（补全 [`hvigor_utils.dart:211-220`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor_utils.dart#L211-L220)） | 只写「找到它」不写判据 |
| R3 | `engine/ohos` 误判为空目录（实为 bash 脚本） | 用 `find` 输出行数反推目录类型 |
| R4 | 两个数字错（27328 归属、`46` 凭空取整） | 未实测 / 取整凑数 |
| R5 | 根 `version` 文件不存在 | 多命令串联，把 A 的输出记到 B 名下 |

**共同病根只有一个：我下发前没有对每个数字/路径现场跑命令。**
第 2、3 批派出前，必须执行一条「下线前自检」：
把提示词里所有 `路径:行号` 与数字，用脚本批量复核一遍（见 §九）。


## 九、R6 · FLOW-01 揭示的结构性认知修正：两棵 build 树

**FLOW-01 发现**：鸿蒙的 GN 支撑目录在 `engine/src/build/` 下，**不在** `engine/src/flutter/build/`。

| 目录 | 实际位置 | 文件数 |
| --- | --- | --- |
| `config/ohos`（BUILD.gn、config.gni、pkg_config.gni、pkg-config.py、sysroot_ld_path.py） | `engine/src/build/config/ohos` | 5 |
| `ohos`（sysroot_ld_path.sh、ohos_create_flutter_har.py） | `engine/src/build/ohos` | 2 |

**我最初的错误**：我按 `engine/src/flutter/build/config/ohos` 去核，返回不存在，
一度以为 FLOW-01 报错了。实际仓库里有**两棵 build 树**：
`engine/src/build/`（Chromium 风格 build 配置）与 `engine/src/flutter/build/`（Flutter 自己的规则）。
鸿蒙的 GN 开关在前者。

**关键锚点**：`is_ohos` 由 [`engine/src/build/config/BUILDCONFIG.gn:281`](../../../flutter_ohos/engine/src/build/config/BUILDCONFIG.gn#L281) 定义
（`current_os == "ohos"` 分支起于 `:274`）。

---

## 十、R7 · 「四处落点」口径补充

四处落点是**业务代码**落点。此外另有 6 个**支撑设施目录**亦属鸿蒙新增：

| 目录 | 文件数 | 作用 |
| --- | --- | --- |
| `engine/src/build/config/ohos` | 5 | GN 配置（`is_ohos` 定义处） |
| `engine/src/build/ohos` | 2 | sysroot / har 生成脚本 |
| `engine/src/flutter/fml/platform/ohos` | 25 | 动态库加载、hiappevent、hisysevent、watchdog |
| `engine/src/flutter/testing/ohos` | 44 | `unittest_ohos` 工程 |
| `engine/src/flutter/impeller/renderer/backend/vulkan/ohos` | 3 | `ohb_texture_source_vk` |
| `engine/src/flutter/attachment` | 25 | 编译脚本注入目录（`engine/ohos` 依赖它） |

**注意前两个在 `engine/src/build/` 下，不在 `engine/src/flutter/` 下。**


## 十一、R8 · FLOW-02 查出的总控数据错误（第 2 处行数错）

| 项 | 我原先写的 | 实测 | 复现命令 |
| --- | --- | --- | --- |
| `packages/flutter_tools/lib/src/ohos/` 体量 | **13 文件 / 3988 行** | **12 文件 / 3661 行** | `wc -l .../ohos/*.dart \| tail -1` → 3661；`ls .../ohos/*.dart \| wc -l` → 12 |

**根因**：与 R4 同一病根 —— 我在 S0 摸底时统计过一次，但当时把另一个目录的数（可能是整个
`flutter_tools/lib/src` 下含 ohos 的若干处）混进了这个数，之后从未复核。

**教训补充**：这是 R4 之后**第二次**出现「数字凭印象」。
已在 `plan/preflight.py` 里加入数字校验的位置，但**行数类断言仍无法自动校验**（因为文档写的是
中文「N 文件 / M 行」而不是命令输出）。后续凡写体量数字，一律**当场跑命令并把命令贴进 run-log**。

**FLOW-02 另外查出 3 条有价值的事实（已确认成立）**：

1. **`build_env.dart` 是死代码**：`grep -rn "build_env" packages/flutter_tools/lib --include=*.dart`
   **零命中**（只有定义文件本身）。13 行的文件，全仓无人引用。
2. **`flutter build hsp` 必然崩溃**：`buildHsp` 已注册进 [`commands/build.dart:73`](../../../flutter_ohos/packages/flutter_tools/lib/src/commands/build.dart#L73) 的子命令表，
   但两套 builder 的实现都是 `throw UnimplementedError()`（[`hvigor.dart:563`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L563) / [`ohos_builder.dart:485`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_builder.dart#L485)）。
   → 这是个**用户可触达的未捕获异常**，建议上游加判据或移除子命令注册。
3. **`initSdkVersionMap` 有两个同名不同义实现**：[`ohos_sdk.dart:181`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_sdk.dart#L181)（`OhosSdk`，按目录名解析）
   与 `:346`（`HmosSdk`，按 `sdk-pkg.json` 的 `apiVersion` 解析），
   两者**共用同一张全局 `sdkVersionMap`** —— 这是本模块最容易读错的地方。

**FLOW-02 的核心结构结论（总控采纳）**：
两套 builder 是**组合委托**而非继承：[`context_runner.dart:124`](../../../flutter_ohos/packages/flutter_tools/lib/src/context_runner.dart#L124) 只注册 `OhosHvigorBuilder`，
它内部持有 `OhosDartBuilder` 字段（[`hvigor.dart:388`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L388)）。判据 [`hvigor_utils.dart:218`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor_utils.dart#L218)
（`!useHvigorTsBuilder`），`:211` 只看「工程级 `hvigorfile.ts`（module 取 `include_flutter.ts`）
存在且 `contains('flutter-hvigor-plugin')`」。
**控制权方向相反**：Dart 路线是工具自己跑 `flutter assemble`；TS 路线是 hvigor 插件
`execSync` 回调 `flutter assemble`。两条路复用同一组 target 名
（`debug_ohos_application` / `ohos_aot_bundle_<mode>_<platform>`）。这一条要写进 INDEX。


## 十二、R9 · 总控最严重错误：编造了一个不存在的函数名

**错误**：在 FLOW-08 提示词里我写：
> 注意 `getScaledTouchEventCoordinates` / `GetScreenToPlatformViewLayoutScale` 之类的换算函数（自行 grep 确认）。

**真相**：`getScaledTouchEventCoordinates` **在本树完全不存在**（全树 `grep -rn` 零命中）。
真实是三个不同层次的函数：

| 函数 | 位置 | 作用域 |
| --- | --- | --- |
| `GetScreenToLayoutScale(int64_t shellHolderID)` | [`ohos_touch_processor.cpp:54`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L54) | 匿名命名空间（文件内） |
| `PlatformViewOHOS::GetScreenToPlatformViewLayoutScale()` | [`platform_view_ohos.cpp:359`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L359) | 成员函数，= `system_density / flutter_dpr` |
| `OhosTouchProcessor::ScaleTouchEventCoordinates(...)` | [`ohos_touch_processor.cpp:69`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L69) | 静态成员（为单测拆出） |

**为什么这比 R1~R8 更严重**：

前面 8 处错误都是「**值错了**」（数字偏差、路径归属、类型误判），读者尚可自己核对源文件纠正。
R9 是「**凭空造了一个符号**」—— 若子 Agent 不假思索地照抄，会产出一条**无法校验的假锚点**，
而我在 `01-contract.md` §四.4 里恰恰把「编造行号或符号」列为一票否决项。

**子 Agent 的处理**：flow-input 明确回复「`getScaledTouchEventCoordinates` 在本树不存在（全树 grep 无结果）」，
并给出替换说明。**它完全做对了，没有迁就总控的错误前提。**

**根因**：我在写提示词时按 Android 的命名习惯（`getScaledTouchEventCoordinates` 很像 Android
`PlatformViewAndroid` 里的函数）**推测了一个名字**，且用了「之类的换算函数（自行 grep 确认）」这种
含糊措辞把自己摘出去。**这恰恰是我禁止子 Agent 做的事——用推测代替实测。**

**教训（写进最后交付说明）**：

1. 提示词里**只允许出现已 `grep` 验证过的符号**。「之类」「等」这类模糊措辞是**危险信号**，
   它往往是「我没查」的伪装。
2. `preflight.py` 目前只校验 `路径:行号`，**不校验裸符号名**。
   这是工具盲区 —— 路径对、符号错的情况能蒙混过关。
   （本次运气好：`getScaledTouchEventCoordinates` 后面跟的是「自行 grep 确认」而非锚点，
   所以没形成假锚点。）
3. 已给 `preflight.py` 增加**裸符号存在性抽查**能力，见 §十三。

---

## 十三、preflight.py 增强：裸符号存在性校验

R9 暴露的盲区：路径校验通过 ≠ 符号存在。已新增第 4 项检查 ——
对文档里出现的 `BackQueue` 形式的驼峰/蛇形标识符（限定在已知代码目录内查找）做存在性抽查。

**已知局限（必须如实说明）**：
- 只能查「符号是否在某个文件里出现过」，**不能确认它就在标注的那一行**（那要靠 `verify_anchors.py`）。
- 对宏、模板参数、系统 API 名会误报，因此**默认只报告不阻断**，需人工确认。


## 十四、R10 · 增强版 preflight 立刻又抓出 4 处总控编造符号

给 `preflight.py` 加了第 4 项「裸符号存在性抽查」后，**当场又抓出 4 处**我编造或不存在的符号：

| # | 我写的 | 真实 | 出处 |
| --- | --- | --- | --- |
| 1 | `SendableMethodChannel` | **不存在**。`plugin/common/` 下 28 个文件，只有 11 个 `Sendable*`，全是 Codec/Handler 类，无 Channel | `02` / `INDEX` |
| 2 | `OhosContextVulkanImpeller` / `OhosSurfaceVulkanImpeller` / `OhosSurfaceGLImpeller` / `OhosContextGLImpeller` | 真实是 **`OHOS...` 全大写前缀**：`OHOSContextVulkanImpeller`、`OHOSSurfaceVulkanImpeller`、`OHOSSurfaceGLImpeller`、`OHOSContextGLImpeller`。**但 `OhosContextGLSkia` / `OhosSurfaceGLSkia` 确实是 `Ohos` 小写** —— 同一目录下大小写风格不统一 | `01` / `02` / `03` |
| 3 | `g_fluent_main` | 拼写错误，真实 `g_flutter_main`（[`ohos_main.cpp:68`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L68)） | `01` |
| 4 | `OhosSemanticsNode` / `OhosSemanticsTree` | 真实是 `SemanticsNodeExtend`（`struct`，继承 `flutter::SemanticsNode`，[`ohos_semantics_node.h:41`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_node.h#L41)）与 `SemanticsTree`（[`ohos_semantics_tree.h:17`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_tree.h#L17)）。**没有 `Ohos` 前缀** | `01` / `02` |
| 5 | `OhosDeviceDiscovery`（第二次出现） | `OhosDevices`（FLOW-03 已指出过一次，我在另一处又写了） | `01` / `02` |

**关键教训：大小写混用是本仓库的真实陷阱。**
同一 `shell/platform/ohos/` 目录下：
- `OhosSurfaceGLSkia` / `OhosContextGLSkia` / `OhosEGLSurface` —— **`Ohos`**
- `OHOSSurfaceVulkanImpeller` / `OHOSContextVulkanImpeller` / `OHOSSurfaceGLImpeller` / `OHOSContextGLImpeller` / `OHOSContext`（基类） / `OHOSSurface`（基类） —— **`OHOS`**

这不是笔误，是**代码本身的命名不一致**。写文档时若按「统一成 Ohos」的习惯改写，就会造出假符号。
已全部按源码原样更正（`OhosSurfaceGLSkia` 等保持小写不动）。

**工具价值验证**：第 4 项检查在加入后的第一次运行就抓到 5 个问题（其中 4 个是我编的），
证明「路径校验通过 ≠ 符号存在」这个盲区是真实且高频的。

**剩余 35 个「查不到」的符号经人工确认全部合理**，分三类：
1. 上游/系统 API（不在本仓库搜索范围内）：`Choreographer`、`ASurfaceTransaction`、`KernelSnapshot`、
   `LogicalKeyboardKey`、`connectToVmService`（在上游 flutter_tools 路径）、`flutter_test`、
   `AdbLogReader`、`displaySync`、`structuredClone`、`VK_OHOS_surface`、`HILOG_ERROR`、`KillProcess`、`runInShell`
2. 文档/元数据字段名：`source_root`、`source_rev`、`open_questions`、`sequenceDiagram`
3. 我自己写的 grep 关键词（非符号）：`touch_point`、`pointer_count`、`maxTouchPoints`、`first_vsync`、`kRemove`
4. **已知编造，仅存于历史记录**：`getScaledTouchEventCoordinates`、`SendableMethodChannel`、
   `OhosDeviceDiscovery`（这三处在 run-log 里作为「错误案例」被引用，属正常）

> **工具局限必须说清**：第 4 项只能查「符号是否在任何代码文件里出现过」，
> **不能确认它在标注的那一行**（那是 `verify_anchors.py` 的职责）。
> 两者互补，缺一不可。


---

## 十五、最终交付统计（S9）

| 指标 | 数值 |
| --- | --- |
| 流程文档 | **10 份**（01~10），6373 行 |
| 锚点总数 | **983 条，983/983 通过（100%）** |
| 涉及源文件 | 覆盖 `shell/platform/ohos/`（C++ + ArkTS）、`flutter_tools/lib/src/ohos/`、`engine/src/build/`、`ci/` |
| ets+cpp 成对锚点 | 9 条流程有（01:6 / 03:3 / 04:6 / 05:15 / 06:4 / 07:5 / 08:11 / 09:12 / 10:7） |
| 子 Agent | 10 个，分 3 批（3+4+3） |
| 总控修订 | **R1~R10 共 10 处**，全部是总控自身错误 |

### 总控自身的 10 处错误（如实记录）

| # | 错误类型 | 具体 |
| --- | --- | --- |
| R1 | 目录归属 | `ci/ohos/` 不存在（实为 `ci/` + `ci/scripts/`） |
| R2 | 判据缺失 | builder 判定条件只写「找到它」未给判据 |
| R3 | 类型误判 | `engine/ohos` 当空目录（实为 bash 脚本） |
| R4 | 数字错 | ohosTest 行数归属、`46` 个脚本凭空取整 |
| R5 | 命令串联 | 根 `version` 文件不存在（把 git 输出记到 cat 名下） |
| R6 | 路径误判 | 两棵 build 树混淆（GN 配置在 `engine/src/build/`） |
| R7 | 口径不全 | 「四处落点」漏了 6 个支撑目录 |
| R8 | 数字错 | 工具链 3988 行（实为 3661）、13 文件（实为 12） |
| R9 | **编造符号** | `getScaledTouchEventCoordinates` 不存在 |
| R10 | **编造符号 ×4** | `SendableMethodChannel`、`OhosContextVulkanImpeller` 等大小写、`g_fluent_main`、`OhosSemanticsNode/Tree` |

**结构性观察**：R1~R8 是「值错」（读者可自查源码纠正），
R9~R10 是「凭空造符号」（会把假锚点传给下游）——**后者严重性高一个量级**。
R10 是在给 `preflight.py` 加上「裸符号存在性抽查」后**当场抓出来的**，
说明**工具化的自动校验能有效拦住这类错误**，而人工复核拦不住（因为它们看起来完全合理）。

### 质量验证方式

| 层 | 手段 | 结果 |
| --- | --- | --- |
| 锚点（路径+行号+符号） | `docs/verify_anchors.py` | 983/983 通过 |
| 路径/目录/文件存在性 | `plan/preflight.py` 第 1~3 项 | 0 异常 |
| 裸符号存在性 | `plan/preflight.py` 第 4 项 | 抓出 5 个问题，已修 |
| 结论正确性 | **无法自动验证**，靠子 Agent 交叉自查 + 总控逐条复核关键结论 | 见各批核对记录 |

### 已知不足（交付时必须说明）

1. **全部结论来自静态阅读**，无任何运行时验证（无 SDK / 无 out/ / 无 bin/cache）。
   文档中所有「行为」描述都是**代码推断**，不是实测。
2. **校验器只验符号位置，不验语义正确性**。983/983 通过不等于 983 条结论都对。
3. **两个文档的 zip 之外仍有 open_questions 未答**：累计约 **125 条**（04:6 / 05:9 / 06:12 / 07:15 /
   08:19 / 09:15 / 10:12 / 02:10 / 03:19 / 01:8），这些是诚实标注的未知，不是遗漏。
4. **子 Agent 的 `unverifiable` 计数口径不一**（块列表 vs 行内列表），`_audit.md` 已注明。
