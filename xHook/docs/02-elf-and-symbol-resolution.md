---
doc_id: FLOW-02
title: ELF 解析、符号哈希查找与重定位迭代器
owner: elf-resolve
status: done
confidence: high
generated_at: 2026-12-24
source_root: /home/edwin/SourceCode/xHook
source_rev: 391d0c410362
---

# FLOW-02 · ELF 解析、符号哈希查找与重定位迭代器

## 1. 一句话总览

本文覆盖 `xHook` 的「只读解析」半场：给定内存里的 ELF `base_addr` 和 `pathname`，
`xh_elf_check_elfheader`/`xh_elf_init` 构造 `xh_elf_t`（各表指针），
`xh_elf_find_symidx_by_name` 通过 ELF HASH 或 GNU HASH 找到符号下标，
plain/packed 重定位迭代器把 `.rel(a).plt`/`.rel(a).dyn`/`.rel(a).android` 统一成
`ElfW(Rel)`/`ElfW(Rela)` 视图。真正改写槽位在 FLOW-03。

## 2. 时序图

```mermaid
sequenceDiagram
    autonumber
    participant CORE as xh_core.c
    participant ELF as xh_elf.c
    participant MEM as 进程内存 ELF
    participant HASH as ELF/GNU hash / dynsym

    CORE->>ELF: xh_elf_check_elfheader(base_addr)
    ELF->>MEM: 读 Ehdr(ident/e_type/e_machine/e_version)
    ELF-->>CORE: 0 / XH_ERRNO_FORMAT
    CORE->>ELF: xh_elf_init(self, base_addr, pathname)
    ELF->>MEM: Ehdr -> Phdr -> PT_LOAD(offset=0) -> bias
    ELF->>MEM: PT_DYNAMIC -> DT_STRTAB/DT_SYMTAB/DT_JMPREL/DT_REL(A)/DT_ANDROID_REL(A)
    ELF->>MEM: DT_HASH / DT_GNU_HASH -> bucket/chain/bloom
    ELF->>ELF: APS2 magic 校验 + xh_elf_check
    ELF-->>CORE: 0 / XH_ERRNO_*
    CORE->>ELF: xh_elf_hook(self, symbol, new_func, old_func)
    ELF->>HASH: xh_elf_find_symidx_by_name (GNU/ELF hash)
    HASH-->>ELF: symidx
    ELF->>MEM: plain iterator -> Rel/Rela
    ELF->>MEM: packed iterator -> SLEB128 -> Rel/Rela
```

## 3. 分阶段详解

### 3.1 `xh_elf_t`：一个 ELF 的运行时视图

`xh_elf_t`（[xh_elf.h:35-74](../../../xHook/libxhook/jni/xh_elf.h#L35-L74)）保存：

- `pathname`、`base_addr`（`/proc/self/maps` 给出的基址）、`bias_addr`
  （`base_addr - phdr0->p_vaddr`）、`ehdr`、`phdr`；
- 动态段指针 `dyn/dyn_sz` 及从中解析出的 `strtab`、`symtab`；
- 三类重定位表：`relplt/relplt_sz`（JMPREL）、`reldyn/reldyn_sz`（REL/RELA）、
  `relandroid/relandroid_sz`（ANDROID_REL/RELA）；
- 哈希表字段：`bucket/bucket_cnt/chain/chain_cnt`（ELF HASH）与
  `symoffset/bloom/bloom_sz/bloom_shift`（GNU HASH）；
- 两个模式位 `is_use_rela`、`is_use_gnu_hash`。

`xh_elf_check_elfheader` 只做 `Ehdr` 的格式/架构检查：magic、ELFCLASS32/64、小端、
EI_VERSION、`ET_EXEC/ET_DYN`、目标机器（按编译期 `__arm__/__aarch64__/...`）、
`e_version`；不满足返回 `XH_ERRNO_FORMAT`：
[xh_elf.c:259-300](../../../xHook/libxhook/jni/xh_elf.c#L259-L300)。

### 3.2 `xh_elf_init` 的解析顺序

主体见 [xh_elf.c:760-922](../../../xHook/libxhook/jni/xh_elf.c#L760-L922)：

1. 校验 `base_addr != 0 && pathname != NULL`；`memset` 清空 `xh_elf_t`，写
   `pathname/base_addr/ehdr`，`phdr = base + e_phoff`；
2. 找第一个 `PT_LOAD` 且 `p_offset==0` 的段 `phdr0`，算 `bias_addr=base-phdr0->p_vaddr`
   （非零 vaddr 会调整）；
3. 找 `PT_DYNAMIC`，得到 `dyn` 和 `dyn_sz`，遍历 `ElfW(Dyn)` 直到 `DT_NULL`，按 tag 填：
   - `DT_STRTAB`/`DT_SYMTAB`：`bias+d_ptr`（校验不小于 base）；
   - `DT_PLTREL`：`DT_RELA` → `is_use_rela=1`，否则 0；
   - `DT_JMPREL`/`DT_PLTRELSZ`：`.rel(a).plt`；
   - `DT_REL/DT_RELA` 与 `DT_RELSZ/DT_RELASZ`：`reldyn`；
   - `DT_ANDROID_REL/DT_ANDROID_RELA` 与对应 SZ：`relandroid`；
   - `DT_HASH`：解析 `bucket_cnt/chain/bucket`；如果之前已设置 GNU hash 则跳过；
   - `DT_GNU_HASH`：解析 `bucket_cnt/symoffset/bloom_sz/bloom_shift`，
     `bloom=&raw[4]`、`bucket=&bloom[bloom_sz]`、`chain=&bucket[bucket_cnt]`，置
     `is_use_gnu_hash=1`；
4. 若 `relandroid` 非空：检查前 4 字节为 `APS2`，不透则 `XH_ERRNO_FORMAT`，然后跳过 4 字节；
5. `xh_elf_check` 校验 base/bias/ehdr/phdr/strtab/symtab/bucket/chain（GNU hash 还要求
   bloom 非空）；失败返回 `XH_ERRNO_FORMAT`（或 check 返回 1）；
6. `XH_ELF_DEBUG` 时调用 `xh_elf_dump` 打印 header/phdr/dynamic/rel/symtab。

### 3.3 符号查找：ELF HASH 与 GNU HASH

- ELF hash：`xh_elf_hash` 是传统的 SysV 哈希；`xh_elf_hash_lookup` 通过
  `bucket[hash % bucket_cnt]` 取链头，沿 `chain[i]` 查 `strtab+symtab[i].st_name`：
  [xh_elf.c:302-315](../../../xHook/libxhook/jni/xh_elf.c#L302-L315)、
  [xh_elf.c:356-375](../../../xHook/libxhook/jni/xh_elf.c#L356-L375)。
- GNU hash：`xh_elf_gnu_hash` 是 djb2 风格；`gnu_hash_lookup_def` 先用 bloom filter
  （`word & mask == mask`）快速判否，再检查 `bucket[hash % bucket_cnt] < symoffset` 和
  chain 的哈希比较；`gnu_hash_lookup_undef` 单独线性扫描 `0..symoffset-1`：
  [xh_elf.c:317-326](../../../xHook/libxhook/jni/xh_elf.c#L317-L326)、
  [xh_elf.c:377-438](../../../xHook/libxhook/jni/xh_elf.c#L377-L438)。
- `xh_elf_find_symidx_by_name` 只根据 `is_use_gnu_hash` 二选一：
  [xh_elf.c:440-446](../../../xHook/libxhook/jni/xh_elf.c#L440-L446)。

### 3.4 三类重定位迭代器

- **plain**：`xh_elf_plain_reloc_iterator_init` 设置 cur/end 和 `is_use_rela`；
  `next` 每次按 `sizeof(ElfW(Rela))` 或 `sizeof(ElfW(Rel))` 前进并返回当前项：
  [xh_elf.c:73-95](../../../xHook/libxhook/jni/xh_elf.c#L73-L95)。
- **SLEB128**：`xh_elf_sleb128_decoder_next` 逐字节读 7 位，遇到最高位继续；若移位未满
  `8*sizeof(size_t)` 且符号位（bit 6）为 1，则补高位符号扩展：
  [xh_elf.c:98-136](../../../xHook/libxhook/jni/xh_elf.c#L98-L136)。
- **Android packed**：`xh_elf_packed_reloc_iterator_init` 先读 `relocation_count` 和初始
  `r_offset`；`read_group_fields` 读 `group_size`/`group_flags` 并按 4 个 group flag
  决定是否读 offset delta、r_info、addend；`next` 维护累积的 `r_offset/r_info/r_addend`
  并返回 `self->rela` 或 `self->rel`：
  [xh_elf.c:138-257](../../../xHook/libxhook/jni/xh_elf.c#L138-L257)。

## 4. 关键数据结构

| 结构/字段 | 所在文件:行 | 作用 |
| --- | --- | --- |
| `xh_elf_t` | [xh_elf.h:35](../../../xHook/libxhook/jni/xh_elf.h#L35) | 解析后的 ELF 运行时视图 |
| `xh_elf_plain_reloc_iterator_t` | [xh_elf.c:73](../../../xHook/libxhook/jni/xh_elf.c#L73) | plain Rel/Rela 迭代器 |
| `xh_elf_sleb128_decoder_t` | [xh_elf.c:98](../../../xHook/libxhook/jni/xh_elf.c#L98) | SLEB128 解码器 |
| `xh_elf_packed_reloc_iterator_t` | [xh_elf.c:138](../../../xHook/libxhook/jni/xh_elf.c#L138) | Android packed reloc 状态机 |
| `RELOCATION_GROUP_*` | [xh_elf.c:153-158](../../../xHook/libxhook/jni/xh_elf.c#L153-L158) | packed reloc 的 group 标志位 |

## 5. 读源码时的坑

1. **`DT_HASH` 在 `DT_GNU_HASH` 已出现时会被忽略**：`case DT_HASH` 里先
   `if(1 == self->is_use_gnu_hash) continue;`；由于 dynamic 段是按顺序遍历的，如果
   `DT_HASH` 先出现、`DT_GNU_HASH` 后出现，前期仍会解析 ELF HASH，之后被 GNU HASH 覆盖。
   不要假设「两个 hash 表都会用于查找」；最终只看 `is_use_gnu_hash`。
   证据：[xh_elf.c:852-903](../../../xHook/libxhook/jni/xh_elf.c#L852-L903)。
2. **`xh_elf_check_elfheader` 对 `e_machine` 的期望是编译期宏决定的**：在 32 位 ARM
   编译的库里，所有 64 位 ELF 都会被判 `XH_ERRNO_FORMAT`，反之亦然；xHook 只能 hook
   同 ABI 的 SO。
   证据：[xh_elf.c:277-294](../../../xHook/libxhook/jni/xh_elf.c#L277-L294)。
3. **`xh_elf_init` 的 `self->phdr` 直接按 `e_phoff` 加法**：如果 `/proc/self/maps`
   给出的 base 不是 ELF 真正的映射起点（比如非零 offset 的段），读 `ehdr` 就可能
   段错误；这就是 `xh_core_check_elf_header` 和 `xh_core_hook` 要用 SFP 包裹的原因之一。
   证据：[xh_elf.c:765-772](../../../xHook/libxhook/jni/xh_elf.c#L765-L772)、
   [xh_core.c:223-245](../../../xHook/libxhook/jni/xh_core.c#L223-L245)。
4. **packed reloc 的 `r_addend` 是累积的，不是每条独立**：当 group 没有
   `GROUPED_BY_ADDEND` 时，每个 relocation 的 addend 通过 SLEB128 增量加到 `self->r_addend`；
   如果 group flags 不含 `HAS_ADDEND` 则每组把 `r_addend` 归零。
   证据：[xh_elf.c:174-206](../../../xHook/libxhook/jni/xh_elf.c#L174-L206)、
   [xh_elf.c:225-243](../../../xHook/libxhook/jni/xh_elf.c#L225-L243)。

## 6. 与其他流程的衔接

| 方向 | 对方 | 传递内容 | 锚点 |
| --- | --- | --- | --- |
| in | FLOW-01 | `xh_core_hook_impl` 传入 `base_addr` 和 `pathname` | H-MAPS-HOOK |
| out | FLOW-03 | 填好的 `xh_elf_t` 与 `xh_elf_find_symidx_by_name` 的 symidx | H-ELF-INIT |
| out | FLOW-04 | 所有会读非法内存的调用被 SFP 包裹 | H-SFP-HANDLER |

## 7. 锚点表

| 符号 | 文件:行号 | 作用 |
| --- | --- | --- |
| `xh_elf_check_elfheader` | [xh_elf.c:259](../../../xHook/libxhook/jni/xh_elf.c#L259) | ELF 头校验 |
| `xh_elf_init` | [xh_elf.c:760](../../../xHook/libxhook/jni/xh_elf.c#L760) | 解析 dynamic/符号/重定位表 |
| `xh_elf_hash_lookup` | [xh_elf.c:356](../../../xHook/libxhook/jni/xh_elf.c#L356) | ELF HASH 查符号 |
| `xh_elf_gnu_hash_lookup` | [xh_elf.c:433](../../../xHook/libxhook/jni/xh_elf.c#L433) | GNU HASH 查符号 |
| `xh_elf_sleb128_decoder_next` | [xh_elf.c:111](../../../xHook/libxhook/jni/xh_elf.c#L111) | SLEB128 解码 |
| `xh_elf_packed_reloc_iterator_next` | [xh_elf.c:208](../../../xHook/libxhook/jni/xh_elf.c#L208) | packed reloc 逐项输出 |
| `xh_elf_check` | [xh_elf.c:499](../../../xHook/libxhook/jni/xh_elf.c#L499) | 关键表指针非空检查 |
