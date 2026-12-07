---
doc_id: AUDIT
title: V8 源码探索 · 锚点校验报告
owner: lead
status: done
source_root: /home/edwin/SourceCode/v8
source_rev: db3346ac740
generated_at: 2026-12-07
total_anchors: 3111
docs_checked: 15
strict_failures: 0
---

# 锚点校验报告（_audit.md）

> 由 `verify_anchors.py` 机械生成，**不由任何 Agent 手写**。
> 校验方式：重新读取磁盘上的源码，检查每条锚点的「符号」是否真出现在记录的「路径:行」上。
> **标准为零漂移（`--strict`）**：符号必须出现在该行本身，不接受 ±1 行。
> `_` 前缀文件（本报告与 `_seed-anchors.md`）不参与默认扫描，避免自指。

## 总结果：**3111** 条锚点 / **15** 份文档 / **0** 失败

| 文档 | 锚点数 | 严格模式失败 |
| --- | ---: | ---: |
| `01-parsing-pipeline.md` | 59 | 0 |
| `02-startup-and-isolate.md` | 100 | 0 |
| `03-builtins-and-torque.md` | 178 | 0 |
| `04-ignition-and-execution.md` | 163 | 0 |
| `05-tiering-and-compilers.md` | 246 | 0 |
| `06-codegen-backend.md` | 308 | 0 |
| `07-objects-and-ic.md` | 131 | 0 |
| `08-pointer-compression-and-sandbox.md` | 245 | 0 |
| `09-garbage-collection.md` | 316 | 0 |
| `10-regexp-json-bigint-strings.md` | 207 | 0 |
| `11-webassembly.md` | 562 | 0 |
| `12-debug-inspector-profiler.md` | 76 | 0 |
| `13-testing-build-snapshot.md` | 239 | 0 |
| `14-public-api-and-embedding.md` | 251 | 0 |
| `INDEX.md` | 30 | 0 |
| **合计** | **3111** | **0** |

## 校验器能力

1. 跳过 ``` 围栏代码块（提示词模板里的占位锚点不参与校验）；
2. 支持三种锚点写法：行内 `` `符号 @ 路径:行` ``、锚点表 `` | `符号` | `路径:行` | ``、handoff 表第四列；
3. 符号匹配三级回退：全名 → `::` 末段 → 去括号后末段 token（因此 `int main`、`v8_executable("d8")` 也能匹配）；
4. `--strict` 关闭 ±1 漂移窗口。**本项目第 2 批起以此为标准**——该窗口实测曾掩盖 11 处 off-by-one（见 `plan/03-run-log.md` §S5）；
5. 负向对照已验证：越界行号、不存在符号均报 FAIL。

## 附：`_seed-anchors.md`

规划期实测的 81 条种子锚点（19 个 handoff + 62 条补充），单独校验结果同样是 81/81 通过。
