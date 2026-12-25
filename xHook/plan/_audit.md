---
doc_id: AUDIT-xHook
title: xHook 源码文档锚点校验报告
owner: lead
status: done
confidence: high
generated_at: 2026-12-24
---

# xHook 锚点校验报告

运行命令：`python3 plan/verify_anchors.py`

```text
============================================================
文档目录: /home/edwin/SourceCode/source_learn/xHook/docs
扫描文档: 7 篇
源码锚点: 195 条
通过    : 195 条
失败    : 0 条
============================================================
  00-overview.md                                    24/ 24
  01-api-and-refresh-pipeline.md                    33/ 33
  02-elf-and-symbol-resolution.md                   29/ 29
  03-plt-got-patching.md                            26/ 26
  04-sigsegv-protection-and-logs.md                 42/ 42
  05-jni-wrapper-and-build.md                       36/ 36
  INDEX.md                                           5/  5

全部锚点校验通过 ✅
```
