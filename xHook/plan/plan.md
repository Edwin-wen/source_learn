---
doc_id: PLAN-XHOOK
title: xHook 源码探索计划
owner: lead
status: done
confidence: high
generated_at: 2026-12-24
repo: /home/edwin/SourceCode/xHook
version: 1.2.0
commit: 391d0c4103626bf39d54a1d9c7a10965c82ff8d2
---

# xHook 源码探索计划（plan.md）

> 目标：把 `/home/edwin/SourceCode/xHook`（iQIYI Android PLT hook 库，
> `1.2.0` / `master` @ `391d0c41`）用多 Agent 拆分并输出互相衔接的流程文档。
> 规则来源：[source_learn/prompt.md](../../prompt.md)；文档落地位置
> `source_learn/xHook/{plan,docs}`。

---

## 一、先给硬数据（总控实测，非估计）

| 指标 | 数值 | 怎么来的 |
| --- | ---: | --- |
| 仓库体积（不含 `.git`） | 1.3 MB | `du -sh --exclude=.git .` |
| 非 `.git` 文件数 | 97 | `find . -path ./.git -prune -o -type f -print \| wc -l` |
| `libxhook/jni` C/H | 3,730 行 | `wc -l libxhook/jni/*.{c,h}` |
| 其中实现文件（不含 queue.h/tree.h） | 2,051 行 | `xhook.c` 56、`xh_core.c` 676、`xh_elf.c` 1046、`xh_util.c` 121、`xh_log.c` 27、`xh_jni.c` 59、`xh_version.c` 66 |
| `libbiz` + `libtest` 示例 | 84 行 | 两个 `*.c` |
| `xhookwrapper` Java | 291 行 | `find xhookwrapper -name '*.java'` |
| 支持 ABI | armeabi / armeabi-v7a / arm64-v8a / x86 / x86_64 | [Application.mk:1](../../../xHook/libxhook/jni/Application.mk#L1) |

本机没有 Android NDK（`ndk-build` 不在 PATH）、没有 `gradle`，仓库也没有编译产物；
**本轮只做静态阅读，不做编译/真机实测**。所有结论均以 `master` @ `391d0c41` 为准。

> 所有可点击源码锚点统一下面的 `../../../xHook/` 前缀，详见 `docs/` 与 `plan/` 的写法。

---

## 二、这个仓库的主干是什么

xHook 是一个**不依赖 root、直接改写自身进程 ELF GOT/PLT 槽位**的 PLT hook 库：

```
Java 层 XHook/NativeHandler
  → xh_jni.c（JNI 桥）
    → xhook.c 公共 API
      → xh_core.c：注册/忽略队列 + /proc/self/maps 刷新 + 异步线程 + SFP + 日志
        → xh_elf.c：ELF 头/动态段解析、ELF/GNU hash 符号查找、rel/rela/android packed 枚举
          → xh_util.c：/proc/self/maps 权限查询、mprotect、指令缓存刷新
```

它的核心不是「解析 ELF 文件」，而是**对已经在内存中的 ELF 映射做原地改写**：

1. **注册阶段**只记录 `(pathname 正则, symbol, new_func, old_func)` 和 ignore 规则；
2. **刷新阶段**扫描 `/proc/self/maps`，按可执行映射 + offset==0（或前置映射）求真实
   `base_addr`，对每个新增/变更 base 的 ELF 执行 hook；
3. **ELF 层**从 `base_addr` 读 `Ehdr`/`Phdr`/`DT_DYNAMIC`，找到 `DT_JMPREL`、`DT_REL(A)`、
   `DT_ANDROID_REL(A)`、hash 表和符号表，找到目标符号在各重定位表中的项，改写 GOT 槽位；
4. **SFP** 用 `sigsetjmp/siglongjmp` 包住可能触碰到坏内存的 ELF 解析/改写操作，默认开启。

---

## 三、Agent 编制：1 总控 + 5 流程 Agent

| ID | Agent 代号 | 负责链路 | 主文档 | 主要源码 |
| --- | --- | --- | --- | --- |
| FLOW-00 | `lead` | 分层、总体流程与路由 | `docs/00-overview.md`、`docs/INDEX.md` | 全仓 |
| FLOW-01 | `api-refresh` | 公共 API、注册/ignore 队列、`/proc/self/maps` 刷新、异步线程、clear、配置开关 | `docs/01-api-and-refresh-pipeline.md` | `xhook.c`、`xh_core.c`、`xh_elf.h` |
| FLOW-02 | `elf-resolve` | ELF header/Phdr/Dynamic 解析、ELF_HASH/GNU_HASH 查找、rel/rela/android packed 迭代器 | `docs/02-elf-and-symbol-resolution.md` | `xh_elf.c`（前半）、`xh_elf.h` |
| FLOW-03 | `plt-patch` | 定位符号的重定位项、GOT 槽位改写、内存页读写权限、指令缓存刷新 | `docs/03-plt-got-patching.md` | `xh_elf.c`（后半）、`xh_util.c`、`xh_errno.h` |
| FLOW-04 | `sfp-logging` | SFP 信号保护、日志级别、错误码、版本、并发锁与生命周期 | `docs/04-sigsegv-protection-and-logs.md` | `xh_core.c`（信号/锁部分）、`xh_log.c/.h`、`xh_errno.h`、`xh_version.c` |
| FLOW-05 | `jni-build` | JNI 桥、Java wrapper、biz/test 示例、NDK/Gradle 构建脚本 | `docs/05-jni-wrapper-and-build.md` | `xh_jni.c`、`xhookwrapper/**`、`libbiz/**`、`libtest/**`、`build_libs.sh`、`install_libs.sh` |

**切分原则：**

- **每一层是一个可单独时序化的边界**：`xh_core.c` 负责「哪些 ELF 要 hook / 什么时候刷新」，
  `xh_elf.c` 负责「这个 ELF 长什么样、符号在哪」，`xh_util.c` 负责「怎么改内存权限」。
  若按文件切，`xh_elf.c` 1046 行会同时承担解析、符号查找、补丁、调试 dump 四件事，
  因此把它拆成 FLOW-02（解析/查找）和 FLOW-03（改 GOT）两篇。
- **SFP/日志与主流程分开**：并发的异步刷新线程、sigsetjmp 保护、错误码和日志是横切关注点，
  但也是排障时最常问「为什么 hook 失败但返回 0」的地方，独立成篇。
- **JNI/Wrapper/构建单列**：`xhook_wrapper` 与 `docs/overview` 里的示例回答了「实际 APP
  怎么接入、为什么要在 System.loadLibrary 前后各 refresh 一次」。

---

## 四、冻结的跨流程接口锚点（handoff）

| anchor_id | 符号 | 位置 | 产出方 → 消费方 |
| --- | --- | --- | --- |
| H-API-CORE | `xhook_register` | [xhook.c:27](../../../xHook/libxhook/jni/xhook.c#L27) | 05 → 01 |
| H-CORE-REGISTER | `xh_core_register` | [xh_core.c:137](../../../xHook/libxhook/jni/xh_core.c#L137) | 01 → 01 |
| H-CORE-MAPS | `xh_core_refresh_impl` | [xh_core.c:304](../../../xHook/libxhook/jni/xh_core.c#L304) | 01 → 02 |
| H-MAPS-HOOK | `xh_core_hook_impl` | [xh_core.c:248](../../../xHook/libxhook/jni/xh_core.c#L248) | 01 → 02/03 |
| H-ELF-INIT | `xh_elf_init` | [xh_elf.c:760](../../../xHook/libxhook/jni/xh_elf.c#L760) | 02 → 03 |
| H-ELF-HOOK | `xh_elf_hook` | [xh_elf.c:983](../../../xHook/libxhook/jni/xh_elf.c#L983) | 03 → 03 |
| H-ELF-REPLACE | `xh_elf_replace_function` | [xh_elf.c:448](../../../xHook/libxhook/jni/xh_elf.c#L448) | 03 → 03/04 |
| H-MEM-PROT | `xh_util_get_addr_protect` | [xh_util.c:105](../../../xHook/libxhook/jni/xh_util.c#L105) | 03 → 03 |
| H-SFP-HANDLER | `xh_core_sigsegv_handler` | [xh_core.c:91](../../../xHook/libxhook/jni/xh_core.c#L91) | 04 → 01/02/03 |
| H-JNI-CORE | `JNI_API_DEF(refresh)` | [xh_jni.c:29](../../../xHook/libxhook/jni/xh_jni.c#L29) | 05 → 01 |

---

## 五、文档格式契约

每份 `docs/NN-*.md` 必须满足：

1. YAML front-matter 字段齐：`doc_id / title / owner / status / confidence / generated_at /
   source_root / source_rev`。
2. 固定章节：一句话定位、mermaid 时序图/流程图、分阶段详解、关键数据结构表、
   读源码的坑、与其他流程的衔接、锚点表。
3. 源码位置必须写成相对当前 Markdown 文档可点击的 VSCode 锚点：
   `[文件名:行号](../../../xHook/相对路径#L行号)`，行段写 `#L32-L45`。
4. 行号必须实际读代码确认；拿不准的写「未确认」，不要编。
5. 本仓库无法在本机编译/运行（无 NDK/Gradle），所有结论均为静态阅读；
   运行时行为需明确标注为推断。

---

## 六、校验脚本

| 脚本 | 作用 |
| --- | --- |
| `plan/verify_anchors.py` | 校验 `docs/*.md` 中全部 `../../../xHook/` 链接：目标文件存在、行号在范围内、行段有序，输出统计与 `plan/_audit.md` |

要求 100% 通过后才算完成。

---

## 七、执行顺序

1. 批次 0（总控）：冻结计划与契约，写 `00-overview.md` / `INDEX.md`。
2. 批次 1（并行）：FLOW-02（ELF 解析）、FLOW-01（API/刷新总控）—— 建立地址/符号词汇表。
3. 批次 2（并行）：FLOW-03（GOT 补丁/内存权限）、FLOW-04（SFP/日志/并发）。
4. 批次 3：FLOW-05（JNI/wrapper/构建）。
5. 批次 4（总控）：跑 `verify_anchors.py`，`plan/_audit.md` 0 失败；抽查时序图与源码一致。
