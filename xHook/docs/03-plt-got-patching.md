---
doc_id: FLOW-03
title: PLT/GOT 槽位定位、改写与内存页权限处理
owner: plt-patch
status: done
confidence: high
generated_at: 2026-12-24
source_root: /home/edwin/SourceCode/xHook
source_rev: 391d0c410362
---

# FLOW-03 · PLT/GOT 槽位定位、改写与内存页权限处理

## 1. 一句话总览

本文讲 `xh_elf_hook` 的写半场：它根据符号下标在 `.rel(a).plt`、`.rel(a).dyn`、
`.rel(a).android` 三类重定位表中找目标符号的重定位项，转成 GOT 槽位地址
`bias_addr + r_offset`，再由 `xh_elf_replace_function` 临时把所在页改成可写、
保存旧指针到 `*old_func`、写入 `new_func`、恢复权限并清指令缓存；页权限查询和
`mprotect` 在 `xh_util.c`。本文不重复 ELF 表解析和符号哈希（FLOW-02）。

## 2. 时序图

```mermaid
sequenceDiagram
    autonumber
    participant CORE as xh_core.c
    participant ELF as xh_elf_hook
    participant FR as xh_elf_find_and_replace_func
    participant REP as xh_elf_replace_function
    participant UTIL as xh_util.c

    CORE->>ELF: xh_elf_hook(self, symbol, new_func, old_func)
    ELF->>ELF: xh_elf_find_symidx_by_name(symbol) -> symidx
    alt relplt != 0
        ELF->>ELF: plain_iter(.rel(a).plt) 逐项
        ELF->>FR: is_plt=1, 要求 JUMP_SLOT, 仅找到第一项就 break
        FR->>REP: addr = bias_addr + r_offset
    end
    alt reldyn != 0
        ELF->>FR: plain_iter(.rel(a).dyn), 允许 GLOB_DAT/ABS
    end
    alt relandroid != 0
        ELF->>FR: packed_iter(.rel(a).android), 允许 GLOB_DAT/ABS
    end
    FR->>UTIL: get_addr_protect(addr, pathname)
    UTIL-->>FR: old_prot
    alt old_prot != RW
        FR->>UTIL: set_addr_protect(addr, RW) -> mprotect
    end
    FR->>FR: *old_func = *(void**)addr；*(void**)addr = new_func
    FR->>UTIL: set_addr_protect(addr, old_prot) 恢复
    FR->>UTIL: flush_instruction_cache(addr)
    FR-->>ELF: 0 / errno
```

## 3. 分阶段详解

### 3.1 架构相关的重定位类型

`xh_elf.c` 按编译目标把通用名字映射到具体架构常量：
arm → `R_ARM_JUMP_SLOT/GLOB_DAT/ABS32`；aarch64 → `R_AARCH64_JUMP_SLOT/GLOB_DAT/ABS64`；
i386 → `R_386_JMP_SLOT/GLOB_DAT/32`；x86_64 → `R_X86_64_JUMP_SLOT/GLOB_DAT/64`；同时按
`__LP64__` 选择 `ELF64_R_SYM/R_TYPE` 或 `ELF32_*`：
[xh_elf.c:43-71](../../../xHook/libxhook/jni/xh_elf.c#L43-L71)。

### 3.2 `xh_elf_hook` 遍历三张重定位表

入口 [xh_elf.c:983-1046](../../../xHook/libxhook/jni/xh_elf.c#L983-L1046)：

1. 检查 `self->pathname` 非空（否则返回 `XH_ERRNO_ELFINIT`）、`symbol/new_func` 非空
   （否则 `XH_ERRNO_INVAL`）；
2. `xh_elf_find_symidx_by_name(self, symbol, &symidx)`：失败直接 `return 0`（注意是 0，
   不是 NOTFND）；
3. **`.rel(a).plt`**（`relplt!=0`）：用 `xh_elf_plain_reloc_iterator_init(..., is_use_rela)`
   遍历，调用 `xh_elf_find_and_replace_func(..., is_plt=1, ..., &found)`；`found` 为真则
   break（PLT 表里通常只处理第一个匹配的 JUMP_SLOT）；
4. **`.rel(a).dyn`**（`reldyn!=0`）：同样的 plain 迭代，但 `is_plt=0` 且不传 found，
   会把表里所有同 `symidx` 且类型为 `GLOB_DAT`/`ABS` 的项都替换；
5. **`.rel(a).android`**（`relandroid!=0`）：用 `xh_elf_packed_reloc_iterator_init` 遍历
   packed 表，同样 `is_plt=0`，匹配 `GLOB_DAT`/`ABS` 全部替换。

### 3.3 `xh_elf_find_and_replace_func` 的过滤与地址计算

[xh_elf.c:928-981](../../../xHook/libxhook/jni/xh_elf.c#L928-L981)：

- 按 `is_use_rela` 把 `rel_common` 视作 `ElfW(Rela*)` 或 `ElfW(Rel*)`，取 `r_info/r_offset`；
- `r_sym = XH_ELF_R_SYM(r_info)`，必须等于 `symidx`；
- `r_type = XH_ELF_R_TYPE(r_info)`：`is_plt` 要求 `XH_ELF_R_GENERIC_JUMP_SLOT`；
  非 plt 要求 `GLOB_DAT` 或 `ABS`；
- 命中后把 `addr = bias_addr + r_offset`，校验 `addr >= base_addr`；调用
  `xh_elf_replace_function(...)`；把 `found=1`（如果传入）。

### 3.4 `xh_elf_replace_function` 写入与权限

[xh_elf.c:448-499](../../../xHook/libxhook/jni/xh_elf.c#L448-L499)：

1. `if (*(void **)addr == new_func) return 0;`（幂等；此时不更新 `*old_func`）；
2. `xh_util_get_addr_protect(addr, self->pathname, &old_prot)` 读取当前页权限；
3. 若 `old_prot != PROT_READ|PROT_WRITE`，调用 `xh_util_set_addr_protect(addr, need_prot)`
   临时改页权限；失败返回错误码；
4. 保存 `old_addr=*(void**)addr`，若 `old_func` 非空写 `*old_func=old_addr`；
5. 写 `*(void**)addr = new_func`（注释提醒有时会 SEGFAULT，所以需要 SFP）；
6. 若改过权限则恢复 `old_prot`；恢复失败只 WARN；
7. `xh_util_flush_instruction_cache(addr)`，最后打 `XH_HK_OK` 日志。

### 3.5 `xh_util.c`：权限计算与页操作

- `xh_util_get_mem_protect(addr, len, pathname, *prot)` 打开 `/proc/self/maps`，只考虑
  `perm[3]=='p'`；按 `strstr(line, pathname)` 过滤路径；找到第一个覆盖 `addr` 的段初始化
  `*prot` 为读写执行位，后续段用 `&= ~` 求交（多个 Load 段权限取交集），直到 `end_addr`
  被覆盖；未找到全部返回 `XH_ERRNO_SEGVERR`：
  [xh_util.c:44-103](../../../xHook/libxhook/jni/xh_util.c#L44-L103)。
- `PAGE_START/PAGE_END/PAGE_COVER` 宏（[xh_util.c:40-42](../../../xHook/libxhook/jni/xh_util.c#L40-L42)）；
  `xh_util_get_addr_protect` 用 `sizeof(addr)` 调前者；
  `xh_util_set_addr_protect` 调 `mprotect(PAGE_START(addr), PAGE_COVER(addr), prot)`；
  `xh_util_flush_instruction_cache` 用 `__builtin___clear_cache`：
  [xh_util.c:105-121](../../../xHook/libxhook/jni/xh_util.c#L105-L121)。

## 4. 关键数据结构

| 结构/字段 | 所在文件:行 | 作用 |
| --- | --- | --- |
| `XH_ELF_R_GENERIC_*` | [xh_elf.c:43-61](../../../xHook/libxhook/jni/xh_elf.c#L43-L61) | 架构重定位类型映射 |
| `ElfW(Rela).r_offset/r_info` | [xh_elf.c:940-950](../../../xHook/libxhook/jni/xh_elf.c#L940-L950) | 重定位项字段读取 |
| `xh_elf_replace_function` | [xh_elf.c:448](../../../xHook/libxhook/jni/xh_elf.c#L448) | GOT 槽位写入 |
| `xh_util_get_mem_protect` | [xh_util.c:44](../../../xHook/libxhook/jni/xh_util.c#L44) | 多段权限求交 |
| `xh_util_set_addr_protect` | [xh_util.c:110](../../../xHook/libxhook/jni/xh_util.c#L110) | mprotect 包装 |
| `xh_util_flush_instruction_cache` | [xh_util.c:118](../../../xHook/libxhook/jni/xh_util.c#L118) | 清指令缓存 |

## 5. 读源码时的坑

1. **`.rel(a).dyn` / `.rel(a).android` 会改掉所有匹配的重定位项，不限于一个**：
   `.rel(a).plt` 用 `found` 在命中第一条后 break；后两张表没有 `found`，会把同一 symidx
   的全部 GLOB_DAT/ABS 项都改写。若一个 SO 有多个 GOT 槽位引用同一符号，`old_func` 会
   被最后一个命中覆盖；需要保存所有旧值时，不能只依赖一个 `old_func`。
   证据：[xh_elf.c:1006-1044](../../../xHook/libxhook/jni/xh_elf.c#L1006-L1044)、
   [xh_elf.c:928-981](../../../xHook/libxhook/jni/xh_elf.c#L928-L981)。
2. **`xh_elf_hook` 找不到符号时返回 0**：`xh_elf_find_symidx_by_name` 返回非 0 时直接
   `return 0`；调用方 `xh_core_hook_impl` 不检查返回值，因此「没找到符号」和成功在
   公共 API 上无法区分。若需要确认是否真的 hook 上，只能打开 debug 日志或自己检查
   `*old_func`。
   证据：[xh_elf.c:1003-1004](../../../xHook/libxhook/jni/xh_elf.c#L1003-L1004)、
   [xh_core.c:268-280](../../../xHook/libxhook/jni/xh_core.c#L268-L280)。
3. **`xh_elf_replace_function` 写前没有检查读权限**：它假定 `*(void**)addr` 可读（GOT
   所在页通常可读，但 `xh_util_get_addr_protect` 取到的 `old_prot` 只用于 mprotect，
   并不保证读）；若 GOT 页真的不可读，首次读取会发生 SEGV，只能依赖 SFP 捕获后放弃。
   证据：[xh_elf.c:455-478](../../../xHook/libxhook/jni/xh_elf.c#L455-L478)、
   [xh_util.c:44-101](../../../xHook/libxhook/jni/xh_util.c#L44-L101)。
4. **`xh_util_get_mem_protect` 的路径过滤是 `strstr(line, pathname)` 子串匹配**：
   如果传入的 pathname 是另一个路径的子串，可能匹配到错误的 `/proc/self/maps` 行；
   正常 `/proc/self/maps` 行包含完整绝对路径，但调用方需要知道这一点。
   证据：[xh_util.c:53-57](../../../xHook/libxhook/jni/xh_util.c#L53-L57)。

## 6. 与其他流程的衔接

| 方向 | 对方 | 传递内容 | 锚点 |
| --- | --- | --- | --- |
| in | FLOW-02 | 已解析的 `xh_elf_t` 和符号查找函数 | H-ELF-INIT |
| out | FLOW-04 | `xh_elf_replace_function` 的读写页、SGEGV 风险由 SFP 包住 | H-SFP-HANDLER |
| out | FLOW-05 | `old_func` 供 Java/C 包装层的调用方转发 | H-ELF-REPLACE |
| in | FLOW-01 | `xh_core_hook_impl` 逐条调用 `xh_elf_hook` | H-ELF-HOOK |

## 7. 锚点表

| 符号 | 文件:行号 | 作用 |
| --- | --- | --- |
| `xh_elf_hook` | [xh_elf.c:983](../../../xHook/libxhook/jni/xh_elf.c#L983) | 三张重定位表遍历 |
| `xh_elf_find_and_replace_func` | [xh_elf.c:928](../../../xHook/libxhook/jni/xh_elf.c#L928) | 按 symidx/type 找槽位并替换 |
| `xh_elf_replace_function` | [xh_elf.c:448](../../../xHook/libxhook/jni/xh_elf.c#L448) | 改权限、写槽位、保存旧指针、清缓存 |
| `xh_util_get_mem_protect` | [xh_util.c:44](../../../xHook/libxhook/jni/xh_util.c#L44) | 读 maps 合成权限 |
| `xh_util_set_addr_protect` | [xh_util.c:110](../../../xHook/libxhook/jni/xh_util.c#L110) | mprotect |
| `xh_util_flush_instruction_cache` | [xh_util.c:118](../../../xHook/libxhook/jni/xh_util.c#L118) | 指令缓存刷新 |
