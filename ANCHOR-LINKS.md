---
doc_id: ANCHOR-LINKS
title: 源码位置锚点可点击化 · 转换报告
owner: lead
status: done
generated_at: 2026-12-10
---

# 源码位置锚点可点击化 · 转换报告

> 本报告记录把 `docs/` 里「源码位置」索引统一改写为 VSCode 可点击跳转链接的过程与结果。
> 由脚本机械生成，仅列出**无法自动确定**的少数锚点；其余全部已转换。

## 一、改写后的写法

| 位置 | 改写前 | 改写后 |
| --- | --- | --- |
| 正文 / 表格 | `packages/reactivity/src/dep.ts:240` | [packages/reactivity/src/dep.ts:240](../../../vue/packages/reactivity/src/dep.ts#L240) |
| 带符号 | `Dep.track`（`dep.ts:108`） | `Dep.track`（[dep.ts:108](../../../vue/packages/reactivity/src/dep.ts#L108)） |
| 行段 | `dep.ts:32-45` | [dep.ts:32-45](../../../vue/packages/reactivity/src/dep.ts#L32-L45) |

- 链接目标是**相对当前 Markdown 文档**的路径 + `#L行号`（VSCode 原生支持，Ctrl/Cmd+点击跳转并定位到该行）。
- **显示文字保持原样**，因此原有的 `path:line` 文本、符号名、可机械校验的锚点格式全部不变。
- **未改动**：front-matter 的 `entry_anchor`/`exit_anchor`（YAML，属性值里不能放链接）、
  围栏代码块与 mermaid 图（内部不是 Markdown 链接语法）。

## 二、总体结果

| 仓库 | 已转换锚点 | 未转换 | 校验脚本结果（改写前后一致） |
| --- | ---: | ---: | --- |
| AOSP | 3200 | 16 | 1206/1206 通过 |
| claude-code-main | 3714 | 7 | 1543/1543 通过 |
| deepseek-harness | 3307 | 10 | 2638/2638 通过 |
| flutter | 4755 | 8 | 1922/1922 通过 |
| flutter_ohos | 2162 | 33 | 983/983 通过 |
| v8 | 4923 | 2 | 3111/3111 通过 |
| vue | 3392 | 2 | 1025/1025 通过 |
| **合计** | **25453** | **78** | **全部 100% 通过** |

> 所有链接均机械校验：目标文件存在、行号在文件范围内。
> 各仓库原有的 `verify_anchors.py` 锚点校验脚本结果与改写前**完全一致**（锚点总数不变、0 失败）。

## 三、未转换的锚点（78 条）

这些锚点**保持原样文本**（未加链接），因为无法唯一确定目标文件 —— 宁可不可点，也不链接到错误的文件。


### AOSP（16）

| 锚点 | 原因 | 出现文档 |
| --- | --- | --- |
| `Android.bp:341` | 同名文件多个，无法唯一确定 | `AOSP/docs/flow/01-boot-init.md` |
| `Android.bp:399` | 同名文件多个，无法唯一确定 | `AOSP/docs/flow/01-boot-init.md` |
| `Android.bp:450` | 同名文件多个，无法唯一确定 | `AOSP/docs/flow/01-boot-init.md` |
| `Android.bp:588` | 同名文件多个，无法唯一确定 | `AOSP/docs/flow/12-thread-openthread.md` |
| `IDescrambler.aidl:48` | 同名文件多个，无法唯一确定 | `AOSP/docs/flow/10-tv-playback-hdmi.md` |
| `ITvInputCallback.aidl:30` | 同名文件多个，无法唯一确定 | `AOSP/docs/flow/10-tv-playback-hdmi.md` |
| `ProcessState.cpp:50` | 同名文件多个，无法唯一确定 | `AOSP/docs/flow/04k3-binder-buffer.md` |
| `UwbAddress.java:33` | 同名文件多个，无法唯一确定 | `AOSP/docs/flow/13-uwb-ranging.md` |
| `UwbService.java:31` | 同名文件多个，无法唯一确定 | `AOSP/docs/flow/13-uwb-ranging.md` |
| `UwbServiceCore.java:99` | 同名文件多个，无法唯一确定 | `AOSP/docs/flow/13-uwb-ranging.md` |
| `fira_android/UwbVendorGidAndroidOids.aidl:30-39` | 同名文件多个，无法唯一确定 | `AOSP/docs/flow/13-uwb-ranging.md` |
| `fira_android/UwbVendorReasonCodes.aidl:33-35` | 同名文件多个，无法唯一确定 | `AOSP/docs/flow/13-uwb-ranging.md` |
| `le_scanning_manager.cc:515-537` | 同名文件多个，无法唯一确定 | `AOSP/docs/flow/11-ble-connectivity.md` |
| `le_scanning_manager.cc:558-560` | 同名文件多个，无法唯一确定 | `AOSP/docs/flow/11-ble-connectivity.md` |
| `le_scanning_manager.cc:607` | 同名文件多个，无法唯一确定 | `AOSP/docs/flow/11-ble-connectivity.md` |
| `le_scanning_manager.cc:638-640` | 同名文件多个，无法唯一确定 | `AOSP/docs/flow/11-ble-connectivity.md` |

### claude-code-main（7）

| 锚点 | 原因 | 出现文档 |
| --- | --- | --- |
| `client.ts:119` | 同名文件多个，无法唯一确定 | `claude-code-main/docs/10-extensions.md` |
| `executePreToolHooks@hooks.ts:3394` | 源码树中不存在该文件 | `claude-code-main/plan/01-contract.md` |
| `pluginAgents@loadAgentsDir.ts:355` | 源码树中不存在该文件 | `claude-code-main/plan/01-contract.md` |
| `runPreToolUseHooks@toolHooks.ts:435` | 源码树中不存在该文件 | `claude-code-main/plan/01-contract.md` |
| `setup.ts:166` | 同名文件多个，无法唯一确定 | `claude-code-main/docs/10-extensions.md` |
| `setup.ts:322` | 同名文件多个，无法唯一确定 | `claude-code-main/docs/08-commands.md` |
| `setup.ts:326` | 同名文件多个，无法唯一确定 | `claude-code-main/docs/10-extensions.md` |

### deepseek-harness（10）

| 锚点 | 原因 | 出现文档 |
| --- | --- | --- |
| `authorization/index.ts:189` | 同名文件多个，无法唯一确定 | `deepseek-harness/docs/13-permission-approval-sandbox.md` |
| `index.ts:661-681` | 同名文件多个，无法唯一确定 | `deepseek-harness/docs/07-system-prompt-assembly.md` |
| `index.ts:697-702` | 同名文件多个，无法唯一确定 | `deepseek-harness/docs/07-system-prompt-assembly.md` |
| `index.ts:709-715` | 同名文件多个，无法唯一确定 | `deepseek-harness/docs/07-system-prompt-assembly.md` |
| `ptc/index.ts:43-210` | 同名文件多个，无法唯一确定 | `deepseek-harness/docs/06-tool-registry-and-pipeline.md` |
| `remotes/index.ts:64-72` | 同名文件多个，无法唯一确定 | `deepseek-harness/docs/13-permission-approval-sandbox.md` |
| `sandbox-policy/index.ts:212` | 同名文件多个，无法唯一确定 | `deepseek-harness/plan/03-run-log.md` |
| `sandbox/index.ts:73-77` | 同名文件多个，无法唯一确定 | `deepseek-harness/docs/13-permission-approval-sandbox.md` |
| `windows-acl/index.ts:27-29` | 同名文件多个，无法唯一确定 | `deepseek-harness/docs/13-permission-approval-sandbox.md` |
| `windows-acl/runner.ts:55-56` | 同名文件多个，无法唯一确定 | `deepseek-harness/docs/13-permission-approval-sandbox.md` |

### flutter（8）

| 锚点 | 原因 | 出现文档 |
| --- | --- | --- |
| `binding.dart:1166` | 同名文件多个，无法唯一确定 | `flutter/docs/12-test-and-ci.md` |
| `binding.dart:1229` | 同名文件多个，无法唯一确定 | `flutter/docs/05-frame-lifecycle.md` |
| `binding.dart:184` | 同名文件多个，无法唯一确定 | `flutter/docs/05-frame-lifecycle.md` |
| `binding.dart:392` | 同名文件多个，无法唯一确定 | `flutter/docs/05-frame-lifecycle.md` |
| `dart_microtask_queue.cc:66` | 源码树中不存在该文件 | `flutter/docs/04-engine-init.md` |
| `engine.cc:514` | 同名文件多个，无法唯一确定 | `flutter/plan/01-contract.md` |
| `gestures/binding.dart:392` | 同名文件多个，无法唯一确定 | `flutter/plan/01-contract.md` |
| `scheduler/binding.dart:254` | 同名文件多个，无法唯一确定 | `flutter/docs/04-engine-init.md` |

### flutter_ohos（33）

| 锚点 | 原因 | 出现文档 |
| --- | --- | --- |
| `FlutterDartProject.mm:81` | 同名文件多个，无法唯一确定 | `flutter_ohos/docs/04-engine-init.md` |
| `FlutterEngine.mm:749-756` | 同名文件多个，无法唯一确定 | `flutter_ohos/docs/04-engine-init.md` |
| `FlutterViewController.mm:575-587` | 同名文件多个，无法唯一确定 | `flutter_ohos/docs/09-platform-channels.md` |
| `adapter.cpp:180-181` | 源码树中不存在该文件 | `flutter_ohos/docs/06-render-and-surface.md` |
| `adapter.cpp:494` | 源码树中不存在该文件 | `flutter_ohos/docs/06-render-and-surface.md` |
| `adapter.cpp:500-501` | 源码树中不存在该文件 | `flutter_ohos/docs/06-render-and-surface.md` |
| `adapter.cpp:507-509` | 源码树中不存在该文件 | `flutter_ohos/docs/06-render-and-surface.md` |
| `adapter.cpp:513` | 源码树中不存在该文件 | `flutter_ohos/docs/06-render-and-surface.md` |
| `adapter.cpp:522` | 源码树中不存在该文件 | `flutter_ohos/docs/06-render-and-surface.md` |
| `adapter.cpp:522-524` | 源码树中不存在该文件 | `flutter_ohos/docs/06-render-and-surface.md` |
| `adapter.cpp:525` | 源码树中不存在该文件 | `flutter_ohos/docs/06-render-and-surface.md` |
| `adapter.cpp:530` | 源码树中不存在该文件 | `flutter_ohos/docs/06-render-and-surface.md` |
| `adapter.cpp:536` | 源码树中不存在该文件 | `flutter_ohos/docs/06-render-and-surface.md` |
| `adapter.cpp:552` | 源码树中不存在该文件 | `flutter_ohos/docs/06-render-and-surface.md` |
| `adapter.cpp:556-568` | 源码树中不存在该文件 | `flutter_ohos/docs/06-render-and-surface.md` |
| `adapter.cpp:64` | 源码树中不存在该文件 | `flutter_ohos/docs/06-render-and-surface.md` |
| `adapter.cpp:644` | 源码树中不存在该文件 | `flutter_ohos/docs/06-render-and-surface.md` |
| `adapter.cpp:656` | 源码树中不存在该文件 | `flutter_ohos/docs/06-render-and-surface.md` |
| `adapter.cpp:664` | 源码树中不存在该文件 | `flutter_ohos/docs/06-render-and-surface.md` |
| `adapter.cpp:680` | 源码树中不存在该文件 | `flutter_ohos/docs/06-render-and-surface.md` |
| `adapter.cpp:689` | 源码树中不存在该文件 | `flutter_ohos/docs/06-render-and-surface.md` |
| `adapter.cpp:704` | 源码树中不存在该文件 | `flutter_ohos/docs/06-render-and-surface.md` |
| `adapter.cpp:721` | 源码树中不存在该文件 | `flutter_ohos/docs/06-render-and-surface.md` |
| `adapter.cpp:96` | 源码树中不存在该文件 | `flutter_ohos/docs/06-render-and-surface.md` |
| `binding.dart:1341` | 同名文件多个，无法唯一确定 | `flutter_ohos/docs/07-vsync-and-frame.md` |
| `build.dart:71-74` | 同名文件多个，无法唯一确定 | `flutter_ohos/docs/02-tool-build-pipeline.md` |
| `build.dart:73` | 同名文件多个，无法唯一确定 | `flutter_ohos/docs/02-tool-build-pipeline.md` |
| `gl_skia.cpp:244-267` | 源码树中不存在该文件 | `flutter_ohos/docs/06-render-and-surface.md` |
| `gl_skia.cpp:258-261` | 源码树中不存在该文件 | `flutter_ohos/docs/06-render-and-surface.md` |
| `runner.py:148` | 同名文件多个，无法唯一确定 | `flutter_ohos/docs/10-accessibility-and-ci.md` |
| `runner.py:164-195` | 同名文件多个，无法唯一确定 | `flutter_ohos/docs/10-accessibility-and-ci.md` |
| `task_runner.cc:59-61` | 同名文件多个，无法唯一确定 | `flutter_ohos/docs/07-vsync-and-frame.md` |
| `template.dart:277` | 同名文件多个，无法唯一确定 | `flutter_ohos/docs/02-tool-build-pipeline.md` |

### v8（2）

| 锚点 | 原因 | 出现文档 |
| --- | --- | --- |
| `parser.cc:2283` | 同名文件多个，无法唯一确定 | `v8/plan/03-run-log.md` |
| `parser.cc:937` | 同名文件多个，无法唯一确定 | `v8/plan/03-run-log.md` |

### vue（2）

| 锚点 | 原因 | 出现文档 |
| --- | --- | --- |
| `dep.ts:468` | 同名文件多个，无法唯一确定 | `vue/docs/01-reactivity-system.md` |
| `index.ts:44` | 同名文件多个，无法唯一确定 | `vue/docs/08-ssr-hydration.md` |

## 四、为什么这些锚点无法确定

1. **同名文件多个**：文档里写的是裸文件名（如 flutter 的 `binding.dart`，树里有 8 个同名的
   `framework`/`scheduler`/`rendering`/…… `binding.dart`），仅凭文件名无法判断指哪一个。
2. **源码树中不存在**：文档写的文件名在该源码版本里确实没有（如 flutter_ohos 的 `adapter.cpp`
   在树中只有 `ohos_xcomponent_adapter.cpp` 等相近名字）。这类属于原文档的路径缩写/笔误，
   未擅自改指到"看起来像"的文件。

## 五、如何补全

对上述锚点，只要在文档里把裸文件名补成完整相对路径（例如 `binding.dart:1341` →
`packages/flutter/lib/src/scheduler/binding.dart:1341`），再跑一次转换即可自动加链接。

