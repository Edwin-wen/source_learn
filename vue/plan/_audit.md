# 锚点校验报告（_audit.md）

> 由 `plan/verify_anchors.py` 机械生成，未使用 LLM。
> 校验方式：读取每个 `文件:行号` 的第 N 行，检查是否包含声明的符号标识符。

- 源码根：`/home/edwin/SourceCode/vue`
- 文档目录：`/home/edwin/SourceCode/source_learn/vue/docs`

## 汇总

| 文档 | 锚点数 | 通过 | 失败 | 跳过 | 窗口通过 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 00-overview.md | 2 | 2 | 0 | 0 | 0 |
| 01-reactivity-system.md | 74 | 74 | 0 | 0 | 0 |
| 02-scheduler-nexttick.md | 82 | 82 | 0 | 0 | 0 |
| 03-compiler-pipeline.md | 67 | 67 | 0 | 0 | 0 |
| 04-renderer-vnode.md | 166 | 166 | 0 | 0 | 1 |
| 05-component-lifecycle.md | 201 | 201 | 0 | 0 | 0 |
| 06-runtime-dom-patch.md | 133 | 133 | 0 | 0 | 0 |
| 07-sfc-compiler.md | 69 | 69 | 0 | 0 | 0 |
| 08-ssr-hydration.md | 89 | 89 | 0 | 0 | 0 |
| 09-build-test-toolchain.md | 50 | 50 | 0 | 0 | 0 |
| 10-reactivity-playground.md | 92 | 92 | 0 | 0 | 1 |
| **合计** | **1025** | **1025** | **0** | **0** | **2** |

**通过率：100.0%**（1025/1025）

## 窗口通过的锚点

> 声明行是 `if (`、`const x =` 这类多行表达式开头，符号实际出现在随后 5 行内。

| 文档 | 位置 | 标签 | 声明 | 说明 |
| --- | --- | --- | --- | --- |
| 04-renderer-vnode.md | L406 | ``if (n2.dynamicChildren &&`` | `packages/runtime-core/src/renderer.ts:413` | 符号在 414 行（声明行为多行表达式开头） |
| 10-reactivity-playground.md | L2334 | ``hasChanged(value, computed._value)`` | `packages/reactivity/src/effect.ts:417` | 符号在 418 行（声明行为多行表达式开头） |

## 跳过的描述性锚点

无。

## 失败明细

全部锚点校验通过，未发现编造行号。
