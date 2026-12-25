---
doc_id: FLOW-04
title: SFP 段错误保护、日志、错误码与版本清理
owner: sfp-logging
status: done
confidence: high
generated_at: 2026-12-24
source_root: /home/edwin/SourceCode/xHook
source_rev: 391d0c410362
---

# FLOW-04 · SFP 段错误保护、日志、错误码与版本清理

## 1. 一句话总览

xHook 直接按 `base_addr` 和 offset 解引用进程内的 ELF 结构，坏指针会触发 SIGSEGV。
`xh_core.c` 通过 `sigaction(SIGSEGV)` + `sigsetjmp/siglongjmp` 构成 SFP（Segmentation
Fault Protection），默认开启，把 ELF 检查/初始化/hook 过程中的段错误转成
`XH_ERRNO_SEGVERR` 或放弃当前 ELF；日志统一走 `xh_log.h` 的宏，错误码在 `xh_errno.h`，
版本由 `xh_version.c` 常量决定。本文不讲 ELF/GOT 语义（FLOW-02/03）与 JNI（FLOW-05）。

## 2. 时序图

```mermaid
sequenceDiagram
    autonumber
    participant CORE as xh_core_hook / check
    participant SIG as xh_core_sigsegv_handler
    participant ELF as xh_elf_* 解引用
    participant LOG as xh_log.h

    CORE->>CORE: xh_core_sigsegv_flag = 1
    CORE->>CORE: sigsetjmp(env, 1) == 0 ?
    alt 正常
        CORE->>ELF: xh_elf_check_elfheader / xh_elf_init / xh_elf_hook
        ELF-->>CORE: 0 或错误码
        CORE->>CORE: flag = 0
    else 解引用触发 SIGSEGV
        ELF->>SIG: SIGSEGV
        SIG->>SIG: flag != 0 -> siglongjmp(env, 1)
        SIG-->>CORE: sigsetjmp 返回非0
        CORE->>LOG: XH_LOG_WARN("catch SIGSEGV ...")
        CORE->>CORE: 返回 XH_ERRNO_SEGVERR / 放弃
        CORE->>CORE: flag = 0
    end
```

## 3. 分阶段详解

### 3.1 SFP 状态与 handler 安装

- 全局状态：`xh_core_sigsegv_enable=1`（默认开）、`xh_core_sigsegv_act_old`、
  `xh_core_sigsegv_flag=0`、`xh_core_sigsegv_env`：
  [xh_core.c:85-90](../../../xHook/libxhook/jni/xh_core.c#L85-L90)。
- `xh_core_sigsegv_handler`：若 `xh_core_sigsegv_flag` 为真，`siglongjmp(env,1)`；
  否则 `sigaction(SIGSEGV, &old_act, NULL)`（把旧 handler 装回去；注意没有再次 raise）：
  [xh_core.c:91-98](../../../xHook/libxhook/jni/xh_core.c#L91-L98)。
- `xh_core_add_sigsegv_handler`：先检查开关；`sigemptyset`、设置 handler、`sigaction`
  保存旧 handler 到 `xh_core_sigsegv_act_old`；失败返回 errno/UNKNOWN：
  [xh_core.c:100-112](../../../xHook/libxhook/jni/xh_core.c#L100-L112)。
- `xh_core_del_sigsegv_handler`：若开关为 true，把旧 handler 装回：
  [xh_core.c:114-120](../../../xHook/libxhook/jni/xh_core.c#L114-L120)。
- 安装发生在 `xh_core_init_once()` 中（`xh_core_add_sigsegv_handler()`），并在
  `xh_core_init_ok=1` 之前；卸载发生在 `xh_core_clear()` 中（`xh_core_del_sigsegv_handler()`）：
  [xh_core.c:536-543](../../../xHook/libxhook/jni/xh_core.c#L536-L543)、
  [xh_core.c:618-624](../../../xHook/libxhook/jni/xh_core.c#L618-L624)。

### 3.2 三处被保护的调用

- `xh_core_check_elf_header`：关闭 SFP 时直接调 `xh_elf_check_elfheader`；开启时
  `xh_core_sigsegv_flag=1`，`sigsetjmp(...,1)==0` 分支调 `xh_elf_check_elfheader`，
  longjmp 分支设 `ret=XH_ERRNO_SEGVERR` 并打 WARN，最后 flag=0：
  [xh_core.c:223-246](../../../xHook/libxhook/jni/xh_core.c#L223-L246)。
- `xh_core_hook`：同上模式包住 `xh_core_hook_impl(mi)`；捕获到 SIGSEGV 时 WARN 并放弃该 ELF：
  [xh_core.c:283-302](../../../xHook/libxhook/jni/xh_core.c#L283-L302)。
- 这两个入口分别在 `xh_core_refresh_impl` 中检查 header 和 `xh_core_hook` 中调用：
  [xh_core.c:401-402](../../../xHook/libxhook/jni/xh_core.c#L401-L402)、
  [xh_core.c:431](../../../xHook/libxhook/jni/xh_core.c#L431) 等处。

### 3.3 日志系统

- `xh_log.c` 定义全局 `android_LogPriority xh_log_priority = ANDROID_LOG_WARN`；
  `xh_core_enable_debug(flag)` 把它设为 DEBUG（否则 WARN）：
  [xh_log.c:24-27](../../../xHook/libxhook/jni/xh_log.c#L24-L27)、
  [xh_core.c:668-671](../../../xHook/libxhook/jni/xh_core.c#L668-L671)。
- 宏 `XH_LOG_DEBUG/INFO/WARN/ERROR` 都用 `if(xh_log_priority <= 对应级别)` 调
  `__android_log_print`；TAG 固定 `"xhook"`；级别越低过滤掉越多（WARN 默认只打印 WARN/ERROR）：
  [xh_log.h:33-39](../../../xHook/libxhook/jni/xh_log.h#L33-L39)。
- 日志宏用 `##__VA_ARGS__`，无额外参数时不会报错；日志强度由调用方在编译期用
  `XH_CORE_DEBUG`/`XH_ELF_DEBUG` 控制（当前均为 0）：
  [xh_core.c:42](../../../xHook/libxhook/jni/xh_core.c#L42)、
  [xh_elf.c:40](../../../xHook/libxhook/jni/xh_elf.c#L40)。

### 3.4 错误码与版本

- 错误码：`UNKNOWN=1001`、`INVAL=1002`、`NOMEM=1003`、`REPEAT=1004`、`NOTFND=1005`、
  `BADMAPS=1006`、`FORMAT=1007`、`ELFINIT=1008`、`SEGVERR=1009`：
  [xh_errno.h:27-35](../../../xHook/libxhook/jni/xh_errno.h#L27-L35)。
- 典型返回位置：`xh_elf_init` 参数非法→INVAL，缺少 PT_LOAD/PT_DYNAMIC/APS2 错误→FORMAT，
  `xh_elf_hook` 未初始化→ELFINIT，`xh_util_get_mem_protect` 找不到完整映射→SEGVERR，
  `xh_core_refresh_impl` 的 maps 打开失败只 log 并 return（不是错误码）：
  [xh_elf.c:760-766](../../../xHook/libxhook/jni/xh_elf.c#L760-L766)、
  [xh_elf.c:983-1004](../../../xHook/libxhook/jni/xh_elf.c#L983-L1004)、
  [xh_util.c:44-103](../../../xHook/libxhook/jni/xh_util.c#L44-L103)。
- 版本：`XH_VERSION_MAJOR=1`、`MINOR=2`、`EXTRA=0`；`xh_version()` 返回组合整数，
  `xh_version_str()` 返回 `"1.2.0"` 形式，`xh_version_str_full()` 返回
  `"libxhook 1.2.0 (<arch>)"`，架构按编译宏选择：
  [xh_version.c:26-66](../../../xHook/libxhook/jni/xh_version.c#L26-L66)。

### 3.5 `xh_core_clear` 的释放与并发

`xh_core_clear`（[xh_core.c:603-666](../../../xHook/libxhook/jni/xh_core.c#L603-L666)）会：
1. 若 async 已初始化，锁 `xh_core_mutex`、设 `xh_core_refresh_thread_running=0`、
   `pthread_cond_signal`、解锁，`pthread_join` 等待 refresh 线程退出；
2. 若 init 成功，`xh_core_del_sigsegv_handler()` 并清 `xh_core_init_ok`；
3. `xh_core_inited=0`、`xh_core_async_inited=0`；
4. 锁 `xh_core_mutex` 再锁 `xh_core_refresh_mutex`，释放 map_info 红黑树（移除每个
   pathname）、hook/ignore 队列（`regfree`+free），最后逆序解锁。

## 4. 关键数据结构

| 结构/字段 | 所在文件:行 | 作用 |
| --- | --- | --- |
| `xh_core_sigsegv_enable` | [xh_core.c:87](../../../xHook/libxhook/jni/xh_core.c#L87) | SFP 总开关 |
| `xh_core_sigsegv_act_old` | [xh_core.c:88](../../../xHook/libxhook/jni/xh_core.c#L88) | 原 SIGSEGV handler |
| `xh_core_sigsegv_env` | [xh_core.c:90](../../../xHook/libxhook/jni/xh_core.c#L90) | sigsetjmp 保存点 |
| `xh_core_sigsegv_flag` | [xh_core.c:89](../../../xHook/libxhook/jni/xh_core.c#L89) | 当前是否在保护区内 |
| `xh_log_priority` | [xh_log.h:33](../../../xHook/libxhook/jni/xh_log.h#L33) | 日志过滤级别 |
| `XH_ERRNO_*` | [xh_errno.h:27](../../../xHook/libxhook/jni/xh_errno.h#L27) | 错误码 |

## 5. 读源码时的坑

1. **在 refresh 之后关闭 SFP 会造成危险的不一致**：`xh_core_enable_sigsegv_protection(0)`
   只改 `xh_core_sigsegv_enable`，不会卸载已安装的 SIGSEGV handler；随后
   check/hook 直接访问内存，若发生 SEGV，handler 看到 `xh_core_sigsegv_flag` 为 0
   就只是重新安装旧 handler 并 return（不会 longjmp，也不一定会重新触发原信号）；而
   `xh_core_clear` 因为 `xh_core_del_sigsegv_handler` 先判断 enable 为 false，也不会恢复
   旧 handler。代码注释建议 release 开、debug 关，但按当前实现要在首次 refresh 前决定。
   证据：[xh_core.c:114-120](../../../xHook/libxhook/jni/xh_core.c#L114-L120)、
   [xh_core.c:673-676](../../../xHook/libxhook/jni/xh_core.c#L673-L676)。
2. **SFP 标志是全局 `volatile int`，不是线程局部**：若同时有多个线程进入
   `xh_core_check_elf_header`/`xh_core_hook`，共享同一个 `sigjmp_buf` 和 flag；虽然
   `xh_core_refresh` 用 `xh_core_refresh_mutex` 序列化 refresh_impl，但外部调用可能
   绕过或并发调用同页代码；这是设计层面的限制，不是单次调用的异常。
   证据：[xh_core.c:87-90](../../../xHook/libxhook/jni/xh_core.c#L87-L90)、
   [xh_core.c:574-600](../../../xHook/libxhook/jni/xh_core.c#L574-L600)。
3. **`xh_core_init_once` 先设置 `xh_core_inited=1` 再注册 handler**：如果
   `xh_core_add_sigsegv_handler` 失败，`xh_core_init_ok` 保持 0，但 `xh_core_inited` 已为
   1；之后 register/ignore 都会被拒绝，refresh 返回 UNKNOWN，只有 clear 能重置。
   证据：[xh_core.c:516-544](../../../xHook/libxhook/jni/xh_core.c#L516-L544)。
4. **`xh_core_refresh_impl` 打不开 `/proc/self/maps` 只写日志然后 return**：
   上层 `xh_core_refresh` 仍返回 0，调用方无法发现本次 refresh 实际没有执行。
   证据：[xh_core.c:326-330](../../../xHook/libxhook/jni/xh_core.c#L326-L330)、
   [xh_core.c:574-600](../../../xHook/libxhook/jni/xh_core.c#L574-L600)。

## 6. 与其他流程的衔接

| 方向 | 对方 | 传递内容 | 锚点 |
| --- | --- | --- | --- |
| out | FLOW-01 | SFP 包裹 `xh_core_check_elf_header` / `xh_core_hook` 的调用 | H-SFP-HANDLER |
| in | FLOW-02/03 | `xh_elf_check_elfheader`、`xh_elf_init`、`xh_elf_hook` 的段错误风险 | H-MAPS-HOOK |
| out | FLOW-05 | `enableDebug/enableSigSegvProtection` 从 JNI 暴露到 Java | H-JNI-CORE |

## 7. 锚点表

| 符号 | 文件:行号 | 作用 |
| --- | --- | --- |
| `xh_core_sigsegv_handler` | [xh_core.c:91](../../../xHook/libxhook/jni/xh_core.c#L91) | SIGSEGV 处理 |
| `xh_core_add_sigsegv_handler` | [xh_core.c:100](../../../xHook/libxhook/jni/xh_core.c#L100) | 安装/保存旧 handler |
| `xh_core_del_sigsegv_handler` | [xh_core.c:114](../../../xHook/libxhook/jni/xh_core.c#L114) | 恢复旧 handler |
| `xh_core_check_elf_header` | [xh_core.c:223](../../../xHook/libxhook/jni/xh_core.c#L223) | SFP 包裹 ELF header 检查 |
| `xh_core_hook` | [xh_core.c:283](../../../xHook/libxhook/jni/xh_core.c#L283) | SFP 包裹 init+hook |
| `xh_core_enable_debug` | [xh_core.c:668](../../../xHook/libxhook/jni/xh_core.c#L668) | 日志级别切换 |
| `xh_core_enable_sigsegv_protection` | [xh_core.c:673](../../../xHook/libxhook/jni/xh_core.c#L673) | SFP 开关 |
| `xh_version_str_full` | [xh_version.c:63](../../../xHook/libxhook/jni/xh_version.c#L63) | 完整版本串 |
