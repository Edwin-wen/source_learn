---
doc_id: INDEX
title: xHook 源码探索 · 总索引
owner: lead
status: done
confidence: high
source_root: /home/edwin/SourceCode/xHook
source_rev: 391d0c410362
generated_at: 2026-12-24
---

# xHook 源码探索 · 总索引（INDEX）

> 源码根：`/home/edwin/SourceCode/xHook`
> 版本：`1.2.0` · `master` @ `391d0c410362`
> 产出时间：2026-12-24　编排方式：1 总控 + 5 流程 Agent
> 计划与提示词：[`../plan/plan.md`](../plan/plan.md) · [`../plan/prompts/agents.md`](../plan/prompts/agents.md)
> 机械校验：[`../plan/verify_anchors.py`](../plan/verify_anchors.py)

---

## 一、五条链路一览

| ID | 链路 | 文档 | 主入口 | 状态 | 置信度 |
| --- | --- | --- | --- | --- | --- |
| FLOW-00 | 分层、总体流程与阅读地图 | [00-overview.md](./00-overview.md) | — | done | high |
| FLOW-01 | 公共 API、注册队列与 `/proc/self/maps` 刷新 | [01-api-and-refresh-pipeline.md](./01-api-and-refresh-pipeline.md) | `xhook_register` [`xhook.c:27`](../../../xHook/libxhook/jni/xhook.c#L27) | done | high |
| FLOW-02 | ELF 解析、符号查找与重定位迭代器 | [02-elf-and-symbol-resolution.md](./02-elf-and-symbol-resolution.md) | `xh_elf_init` [`xh_elf.c:760`](../../../xHook/libxhook/jni/xh_elf.c#L760) | done | high |
| FLOW-03 | GOT 槽位改写与内存页权限 | [03-plt-got-patching.md](./03-plt-got-patching.md) | `xh_elf_hook` [`xh_elf.c:983`](../../../xHook/libxhook/jni/xh_elf.c#L983) | done | high |
| FLOW-04 | SFP 段错误保护、日志、错误码与清理 | [04-sigsegv-protection-and-logs.md](./04-sigsegv-protection-and-logs.md) | `xh_core_sigsegv_handler` [`xh_core.c:91`](../../../xHook/libxhook/jni/xh_core.c#L91) | done | high |
| FLOW-05 | JNI 桥、Java Wrapper、示例与构建 | [05-jni-wrapper-and-build.md](./05-jni-wrapper-and-build.md) | `JNI_API_DEF(refresh)` [`xh_jni.c:29`](../../../xHook/libxhook/jni/xh_jni.c#L29) | done | high |

**锚点校验：`verify_anchors.py` —— 195 条锚点（7 篇文档）全部通过，0 失败**（含本索引后重新统计见 `plan/_audit.md`）。

---

## 二、核心结论速查

| # | 结论 | 出处 |
| --- | --- | --- |
| 1 | **注册/ignore 必须在首次 refresh 之前**：首次 refresh 后 `xh_core_inited=1`，继续 register/ignore 返回 `XH_ERRNO_INVAL`，只有 clear 重置 | [01](./01-api-and-refresh-pipeline.md) |
| 2 | **`xh_core_hook_impl` 不检查 `xh_elf_hook` 返回值**，找不到符号或部分替换失败时公共 refresh 仍可能返回 0 | [01](./01-api-and-refresh-pipeline.md) / [03](./03-plt-got-patching.md) |
| 3 | **同一 pathname 的 `/proc/self/maps` 映射只保留第一个 base**；base 变化才重新 hook，重复映射项被丢弃 | [01](./01-api-and-refresh-pipeline.md) |
| 4 | **GNU hash 先查 defined（bloom+bucket+chain），再线性查 undefined（前 symoffset 项）** | [02](./02-elf-and-symbol-resolution.md) |
| 5 | **Android packed rel 的 r_addend 跨组累积**；`.rel(a).dyn` 和 `.rel(a).android` 会替换所有同符号的 GLOB_DAT/ABS 项，不只第一个 | [02](./02-elf-and-symbol-resolution.md) / [03](./03-plt-got-patching.md) |
| 6 | **SFP 默认开启**；若在 refresh 后禁用，已安装的 SIGSEGV handler 既不卸载也不恢复，存在语义不一致 | [04](./04-sigsegv-protection-and-logs.md) |
| 7 | **Java 层没有 register/ignore 包装**，只暴露 refresh/clear/debug/SFP；且 Java `refresh` 丢弃 native 返回值 | [05](./05-jni-wrapper-and-build.md) |

---

## 三、按问题阅读

| 我想知道 | 去看 |
| --- | --- |
| 为什么 refresh 没把目标 so hook 上 | [01](./01-api-and-refresh-pipeline.md) → [02](./02-elf-and-symbol-resolution.md) |
| 符号在 ELF 里怎么查、rel/rela/android packed 怎么读 | [02](./02-elf-and-symbol-resolution.md) |
| GOT 页面不可写为什么没崩、mprotect 在哪里 | [03](./03-plt-got-patching.md) |
| SIGSEGV 保护怎么工作、何时会失效 | [04](./04-sigsegv-protection-and-logs.md) |
| 自己 APP/NDK 怎么接入、要编译哪些 ABI | [05](./05-jni-wrapper-and-build.md) |

---

## 四、限制

- 本机没有 Android NDK/gradle，未编译、未真机运行；所有结论为静态阅读。
- 仓库原有 `docs/overview/` 是上游教程；本目录是独立的源码流程梳理，和上游教程分工不同。
