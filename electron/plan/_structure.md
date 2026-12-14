# 结构与 handoff 校验报告（_structure.md）

> 由 `plan/verify_structure.py` 机械生成，未使用 LLM。

## 文档概览

| 文档 | doc_id | 锚点表数据行 | handoff | 结构类型 | 问题数 |
| --- | --- | ---: | ---: | --- | ---: |
| 00-overview.md | FLOW-00 | 53 | 0 | exempt | 0 |
| 01-boot-sequence.md | FLOW-01 | 82 | 3 | 7 节 | 0 |
| 02-native-js-bridge.md | FLOW-02 | 78 | 2 | 7 节 | 0 |
| 03-main-api-app-session.md | FLOW-03 | 128 | 4 | 7 节 | 0 |
| 04-window-ui.md | FLOW-04 | 229 | 2 | 7 节 | 0 |
| 05-webcontents-navigation.md | FLOW-05 | 207 | 3 | 7 节 | 0 |
| 06-process-model-ipc.md | FLOW-06 | 80 | 3 | 7 节 | 0 |
| 07-renderer-preload.md | FLOW-07 | 123 | 4 | 7 节 | 0 |
| 08-build-patches.md | FLOW-08 | 97 | 2 | 7 节 | 0 |

共 9 份文档，handoff 声明 23 条。

## handoff 声明

| 声明方 | anchor | 对端 | 方向 |
| --- | --- | --- | --- |
| FLOW-01 | `H-APP-READY` | FLOW-03 | out |
| FLOW-01 | `H-MAIN-PARTS` | FLOW-03 | out |
| FLOW-01 | `H-PROC-ENTRY` | FLOW-02 | out |
| FLOW-02 | `H-BINDING-TABLE` | FLOW-06 | out |
| FLOW-02 | `H-JS2C-BUNDLE` | FLOW-08 | out |
| FLOW-03 | `H-APP-READY` | FLOW-01 | in |
| FLOW-03 | `H-BROWSER-CONTEXT` | FLOW-05 | out |
| FLOW-03 | `H-MAIN-PARTS` | FLOW-01 | in |
| FLOW-03 | `H-SESSION` | FLOW-06 | out |
| FLOW-04 | `H-MAIN-PARTS` | FLOW-01 | in |
| FLOW-04 | `H-NATIVE-WINDOW` | FLOW-05 | out |
| FLOW-05 | `H-BROWSER-CONTEXT` | FLOW-03 | in |
| FLOW-05 | `H-NATIVE-WINDOW` | FLOW-04 | in |
| FLOW-05 | `H-WEB-CONTENTS` | FLOW-04 | out |
| FLOW-06 | `H-BINDING-TABLE` | FLOW-02 | in |
| FLOW-06 | `H-IPC-MOJOM` | FLOW-07 | out |
| FLOW-06 | `H-PRELOAD` | FLOW-07 | in |
| FLOW-07 | `H-BINDING-TABLE` | FLOW-02 | in |
| FLOW-07 | `H-IPC-MOJOM` | FLOW-06 | in |
| FLOW-07 | `H-JS2C-BUNDLE` | FLOW-02 | in |
| FLOW-07 | `H-PRELOAD` | FLOW-06 | out |
| FLOW-08 | `H-JS2C-BUNDLE` | FLOW-02 | in |
| FLOW-08 | `H-PATCH-ALL` | FLOW-00 | out |

## 待对端交付的 handoff

无。所有 handoff 双向闭合。

## 问题清单

全部通过。
