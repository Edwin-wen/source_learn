---
doc_id: AUDIT
title: 锚点机械校验报告
owner: lead
generated_by: verify_anchors.py + 总控统计
source_root: /home/edwin/SourceCode/flutter_ohos
source_rev: cf811c87cd6
generated_at: 2026-12-07 22:26
status: pass
---

# 锚点校验报告（_audit.md）

> 由 `verify_anchors.py` 输出 + 总控统计生成。
> 规则：锚点表每行「位置」列必须是 `完整相对路径:行号`，「符号」列必须出现在该行 ±1 行内。

## 一、总结果

```
[OK  ] 01-repo-map.md: 65/65 锚点通过
[OK  ] 02-tool-build-pipeline.md: 64/64 锚点通过
[OK  ] 03-device-deploy.md: 64/64 锚点通过
[OK  ] 04-engine-init.md: 71/71 锚点通过
[OK  ] 05-arkts-embedding.md: 68/68 锚点通过
[OK  ] 06-render-and-surface.md: 128/128 锚点通过
[OK  ] 07-vsync-and-frame.md: 163/163 锚点通过
[OK  ] 08-input-events.md: 86/86 锚点通过
[OK  ] 09-platform-channels.md: 183/183 锚点通过
[OK  ] 10-accessibility-and-ci.md: 91/91 锚点通过
------------------------------------------------------------
合计: 983/983 通过（0 项失败）
```

## 二、逐文档统计

| 文档 | 行数 | 锚点 | 语言分布 | unverifiable | open_questions |
| --- | --- | --- | --- | --- | --- |

| 01-repo-map.md | 449 | 65 | cpp:27 dart:22 sh:6 ets:6 gn:2 yaml:2 | 10 | 8 |
| 02-tool-build-pipeline.md | 469 | 64 | dart:60 ets:4 | 5 | 10 |
| 03-device-deploy.md | 642 | 64 | dart:60 ets:3 cpp:1 | 7 | 19 |
| 04-engine-init.md | 560 | 71 | cpp:58 ets:11 gn:2 | 6 | 6 |
| 05-arkts-embedding.md | 605 | 68 | ets:55 cpp:13 | 6 | 9 |
| 06-render-and-surface.md | 760 | 128 | cpp:112 ets:13 gn:3 | 6 | 12 |
| 07-vsync-and-frame.md | 613 | 163 | cpp:131 ets:21 dart:9 gn:2 | 6 | 15 |
| 08-input-events.md | 789 | 86 | cpp:59 ets:22 dart:5 | 9 | 19 |
| 09-platform-channels.md | 867 | 183 | ets:87 cpp:68 dart:9 | 6 | 15 |
| 10-accessibility-and-ci.md | 549 | 91 | cpp:53 ets:21 sh:9 gn:4 yaml:4 | 7 | 12 |
| **合计** | **6303** | **983** | — | — | — |

## 三、验收标准核对（对照 00-execution-plan.md §七）

| 验收项 | 标准 | 实测 | 结论 |
| --- | --- | --- | --- |
| 文档齐全 | 10 份，编号与 §2 表格一致 | 10 份，01~10 齐全 | ✅ |
| front-matter 完整 | 字段一个不少 | 10/10 齐全，8 大节全有 | ✅ |
| `source_rev` 一致 | 均为 `cf811c87cd6` | 10/10 一致 | ✅ |
| 锚点通过率 | 100% | **983/983 = 100%** | ✅ |
| ets+cpp 成对锚点 | ≥5 条流程 | **9 条流程**（01/03/04/05/06/07/08/09/10） | ✅ |
| unverifiable 显式列出 | 集中 Skia/VM/SDK/产物 | 每文档 6~10 条，逐条具体 | ✅ |
| 宿主层 Android 差异 | 04/05/06/07 必写 | 全部有 §6 专节 | ✅ |
| run-log 记录批次与修订 | 有 | 3 批 + R1~R10 共 10 处修订 | ✅ |

## 四、已知局限（如实声明）

1. **校验器只验「符号在该行 ±1」，不验语义正确性**。符号对、行号对 ≠ 结论对。
2. 不验 front-matter 的 YAML 严格合法性（仅人工抽查）。
3. 不验 mermaid 图能否渲染。
4. 本套结论**全部来自静态阅读**，无任何运行时验证（无 SDK / 无 out/ / 无 bin/cache）。
5. 各文档 front-matter 格式不统一：多数用 YAML 块列表（`- "..."`），FLOW-02 用行内列表（`["..."]`）。
   本表已两种都解析，但计数口径仍可能有 ±1 误差，**以各文档正文为准**。
