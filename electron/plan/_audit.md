# 锚点校验报告（_audit.md）

> 由 `plan/verify_anchors.py` 机械生成，未使用 LLM。

- 源码根：`/home/edwin/SourceCode/electron`
- 文档目录：`/home/edwin/SourceCode/source_learn/electron/docs`

## 两类校验的定义

| 类别 | 适用范围 | 检查内容 | 强度 |
| --- | --- | --- | --- |
| **语义** | 第 7 节锚点表的 `| `符号` | [文件:行号](link) | 作用 |` 行 | 读第 N 行，确认含该符号（多行声明允许后 5 行内） | 强，能抓错行号 |
| **结构** | 正文所有 `[文件名:行号](相对路径#L行号)` | 文件存在、显示文件名与目标一致、行号在范围内、该行非空 | 弱，抓改名/越界 |

## 汇总

| 文档 | 语义锚点 | 语义通过 | 语义失败 | 结构锚点 | 结构通过 | 结构失败 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 00-overview.md | 53 | 53 | 0 | 105 | 105 | 0 |
| 01-boot-sequence.md | 81 | 81 | 0 | 213 | 213 | 0 |
| 02-native-js-bridge.md | 78 | 78 | 0 | 229 | 229 | 0 |
| 03-main-api-app-session.md | 128 | 128 | 0 | 361 | 361 | 0 |
| 04-window-ui.md | 229 | 229 | 0 | 438 | 438 | 0 |
| 05-webcontents-navigation.md | 207 | 207 | 0 | 511 | 511 | 0 |
| 06-process-model-ipc.md | 80 | 80 | 0 | 250 | 250 | 0 |
| 07-renderer-preload.md | 123 | 123 | 0 | 394 | 394 | 0 |
| 08-build-patches.md | 86 | 86 | 0 | 225 | 225 | 0 |
| plan/plan.md | 0 | 0 | 0 | 15 | 15 | 0 |
| **合计** | **1065** | **1065** | **0** | **2741** | **2741** | **0** |

- 语义校验通过率：**100.0%**（1065/1065，其中 4 条走多行窗口容错）
- 结构校验通过率：**100.0%**（2741/2741，跳过 33 条非源码链接）

## 走多行窗口容错的锚点

| 文档 | 位置 | 符号 | 目标 | 说明 |
| --- | --- | --- | --- | --- |
| 00-overview.md | L355 | `_init` | `../../../electron/shell/common/node_bindings.cc` | 符号在 1023 行（声明为多行表达式） |
| 00-overview.md | L383 | `isolated_bundle` | `../../../electron/shell/renderer/renderer_client_base.cc` | 符号在 763 行（声明为多行表达式） |
| 04-window-ui.md | L1108 | `InitPrimaryWebContentsView` | `../../../electron/shell/browser/native_window.h` | 符号在 422 行（声明为多行表达式） |
| 06-process-model-ipc.md | L573 | `parentPort` | `../../../electron/lib/utility/init.ts` | 符号在 34 行（声明为多行表达式） |

## 语义校验失败

无。未发现编造或错位的行号。

## 结构校验失败

无。
