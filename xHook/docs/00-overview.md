---
doc_id: 00-overview
title: xHook 源码总览与阅读地图
owner: lead
status: done
confidence: high
generated_at: 2026-12-24
source_root: /home/edwin/SourceCode/xHook
source_rev: 391d0c410362
---

# xHook 源码总览（00-overview）

> 路由文档：串起 5 条流程，不产生新结论。版本 `1.2.0` / `master` @ `391d0c410362`。

## 1. 一句话总览

xHook 是一个面向 Android ELF 的 PLT hook 库。调用方通过 `xhook_register(pathname_regex,
symbol, new_func, old_func)` 登记 hook 需求，再调用 `xhook_refresh(async)` 扫描
`/proc/self/maps`；对每个匹配的已加载 ELF，`xh_elf_init` 解析内存中的
`Ehdr/Phdr/Dynamic` 与符号表，`xh_elf_hook` 在各重定位表里找到目标符号的 GOT 槽位，
`xh_util_*` 临时修改页权限后把槽位改写为 `new_func`，并把原地址保存到 `*old_func`。

## 2. 分层与全景图

```mermaid
flowchart TD
    JAVA["Java: XHook / NativeHandler"]
    JNI["xh_jni.c: JNI 导出"]
    API["xhook.c: 公共 API"]
    CORE["xh_core.c: 队列/maps/刷新/线程/SFP"]
    ELF["xh_elf.c: ELF 解析/符号/重定位/改写"]
    UTIL["xh_util.c: 内存权限/缓存刷新"]
    LOG["xh_log.c / xh_errno.h / xh_version.c"]

    JAVA -->|"System.loadLibrary / JNI"| JNI
    JNI --> API
    API --> CORE
    CORE -->|"遍历匹配 ELF"| ELF
    ELF -->|"读写 GOT 槽位"| UTIL
    CORE --> LOG
    ELF --> LOG
```

## 3. 源码地图

| 层 | 文件 | 行数 | 主入口 |
| --- | --- | ---: | --- |
| 公共头文件 | `libxhook/jni/xhook.h` | 50 | [xhook.h:33](../../../xHook/libxhook/jni/xhook.h#L33) |
| API 壳 | `libxhook/jni/xhook.c` | 56 | [xhook.c:27](../../../xHook/libxhook/jni/xhook.c#L27) |
| 核心调度 | `libxhook/jni/xh_core.c` | 676 | [xh_core.c:137](../../../xHook/libxhook/jni/xh_core.c#L137)、[xh_core.c:304](../../../xHook/libxhook/jni/xh_core.c#L304) |
| ELF 解析/改写 | `libxhook/jni/xh_elf.c` | 1046 | [xh_elf.c:760](../../../xHook/libxhook/jni/xh_elf.c#L760)、[xh_elf.c:983](../../../xHook/libxhook/jni/xh_elf.c#L983) |
| 内存/缓存工具 | `libxhook/jni/xh_util.c` | 121 | [xh_util.c:44](../../../xHook/libxhook/jni/xh_util.c#L44) |
| JNI 桥 | `libxhook/jni/xh_jni.c` | 59 | [xh_jni.c:29](../../../xHook/libxhook/jni/xh_jni.c#L29) |
| 日志/错误/版本 | `xh_log.c/.h`、`xh_errno.h`、`xh_version.c` | — | [xh_log.c:27](../../../xHook/libxhook/jni/xh_log.c#L27)、[xh_errno.h:27](../../../xHook/libxhook/jni/xh_errno.h#L27) |
| Java wrapper / demo | `xhookwrapper/**`、`libbiz/**`、`libtest/**` | — | [XHook.java:10](../../../xHook/xhookwrapper/xhook/src/main/java/com/qiyi/xhook/XHook.java#L10) |

## 4. 五条流程速查

| ID | 链路 | 文档 | 入口 |
| --- | --- | --- | --- |
| FLOW-01 | 注册/忽略队列、`/proc/self/maps` 刷新、异步线程、clear/debug | [01-api-and-refresh-pipeline.md](./01-api-and-refresh-pipeline.md) | `xhook_register` / `xhook_refresh` |
| FLOW-02 | ELF header/dynamic 解析、ELF/GNU hash 查符号、rel/rela/packed 迭代 | [02-elf-and-symbol-resolution.md](./02-elf-and-symbol-resolution.md) | `xh_elf_init` |
| FLOW-03 | 定位 GOT 槽位、替换函数指针、mprotect/权限恢复/清指令缓存 | [03-plt-got-patching.md](./03-plt-got-patching.md) | `xh_elf_hook` |
| FLOW-04 | SFP 段错误保护、日志、错误码、版本与清理 | [04-sigsegv-protection-and-logs.md](./04-sigsegv-protection-and-logs.md) | `xh_core_sigsegv_handler` |
| FLOW-05 | JNI 桥、Java wrapper、biz/test 示例、NDK/Gradle 构建 | [05-jni-wrapper-and-build.md](./05-jni-wrapper-and-build.md) | `XHook.init` |

## 5. 先记住的 7 个事实

| # | 事实 | 证据 |
| --- | --- | --- |
| 1 | **注册/ignore 必须在首次 refresh 之前**：`xh_core_inited` 在第一次 `xh_core_refresh` 里被置为 1，之后再 register/ignore 返回 `XH_ERRNO_INVAL`；只有 `xhook_clear` 会把它清 0 | [xh_core.c:144-150](../../../xHook/libxhook/jni/xh_core.c#L144-L150)、[xh_core.c:516-525](../../../xHook/libxhook/jni/xh_core.c#L516-L525)、[xh_core.c:603-625](../../../xHook/libxhook/jni/xh_core.c#L603-L625) |
| 2 | **`xh_core_hook_impl` 忽略了 `xh_elf_hook` 的返回值**：符号不存在或某些替换失败不会让 `xhook_refresh` 返回错误 | [xh_core.c:248-281](../../../xHook/libxhook/jni/xh_core.c#L248-L281)、[xh_elf.c:1003-1004](../../../xHook/libxhook/jni/xh_elf.c#L1003-L1004) |
| 3 | **`/proc/self/maps` 中同一 pathname 只保留第一个 base_addr**；重复映射项在临时树插入失败后被丢弃 | [xh_core.c:408-452](../../../xHook/libxhook/jni/xh_core.c#L408-L452) |
| 4 | **GNU hash 查找先查 defined，再查 undefined（前 symoffset 项）**；bloom filter 命中后仍要逐桶/链比对 | [xh_elf.c:377-438](../../../xHook/libxhook/jni/xh_elf.c#L377-L438) |
| 5 | **Android packed relocation 用 SLEB128 解码，`r_addend` 是跨组累积的**；magic 必须是 `APS2` | [xh_elf.c:111-137](../../../xHook/libxhook/jni/xh_elf.c#L111-L137)、[xh_elf.c:174-206](../../../xHook/libxhook/jni/xh_elf.c#L174-L206)、[xh_elf.c:880-901](../../../xHook/libxhook/jni/xh_elf.c#L880-L901) |
| 6 | **SFP 默认开启**：`xh_core_sigsegv_enable=1`，信号处理只包裹 `xh_elf_check_elfheader`/`xh_elf_init`/`xh_elf_hook` 相关的核心调用；默认 old handler 在 flag=0 时转发 | [xh_core.c:87-120](../../../xHook/libxhook/jni/xh_core.c#L87-L120)、[xh_core.c:223-302](../../../xHook/libxhook/jni/xh_core.c#L223-L302) |
| 7 | **替换后调用方必须自己通过 `old_func` 转发**：`xh_elf_replace_function` 只是把旧槽位的值写到 `*old_func`，不会生成 trampoline | [xh_elf.c:448-488](../../../xHook/libxhook/jni/xh_elf.c#L448-L488) |

## 6. 按问题找文档

| 我想知道 | 去看 |
| --- | --- |
| register 之后为什么 refresh 没生效/返回非0 | 01（注册/ignore、maps、refresh） |
| 为什么二次 refresh 才能 hook 新加载的 so | 01 + 05（MainActivity 为何两次 refresh/周期 refresh） |
| 符号找得到但没替换 / 替换了但程序崩 | 02（hash/重定位）→ 03（mprotect/写入） |
| Android packed rel 是什么、有哪些 relocation type | 02 + 03 |
| 为什么 release 包必须开 SFP | 04（SIGSEGV 保护） |
| 怎么接入自己的 APK / 编译 ABI | 05（JNI/JWrapper/Android.mk） |
| 某个错误码 1001~1009 的含义 | 04 的错误码表 |

## 7. 限制与未验证项

- 本机没有 Android NDK（`ndk-build`/`gradle` 不存在），**未编译、未在真机运行**；
  所有行为都来自静态代码阅读（`xHook` 1.2.0）。
- `docs/overview` 下的原始文档已随仓库提供，本目录文档是**独立复核**；如果与原始文档
  描述冲突，以源码和本文锚点为准，未确认处标在「坑」里。
- `queue.h`/`tree.h` 是第三方宏实现（TAILQ/RB tree），本文不展开其内部算法。

## 8. 计划与校验

- [plan/plan.md](../plan/plan.md)：硬数据、切分原则、5 个 Agent 与 handoff；
- [plan/prompts/agents.md](../plan/prompts/agents.md)：每个 Agent 的完整提示词；
- `plan/verify_anchors.py`：校验 docs 内所有 `../../../xHook/` 锚点。
