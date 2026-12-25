---
doc_id: FLOW-01
title: 公共 API、注册队列与 /proc/self/maps 刷新总控
owner: api-refresh
status: done
confidence: high
generated_at: 2026-12-24
source_root: /home/edwin/SourceCode/xHook
source_rev: 391d0c410362
---

# FLOW-01 · 公共 API、注册队列与 /proc/self/maps 刷新总控

## 1. 一句话总览

本文讲 xHook 的「控制器」：`xhook_register/xhook_ignore` 如何把规则放进两个队列，
`xhook_refresh` 如何初始化全局状态、同步/异步扫描 `/proc/self/maps`、为每个匹配 ELF
建立 `xh_core_map_info_t` 并调用 `xh_core_hook` → `xh_elf_init`/`xh_elf_hook`，以及
`xhook_clear` 如何释放全部状态。ELF 内部解析见 FLOW-02，GOT 改写见 FLOW-03，
SFP/日志细节见 FLOW-04。

## 2. 时序图

```mermaid
sequenceDiagram
    autonumber
    participant App as 调用方
    participant API as xhook.c
    participant CORE as xh_core.c
    participant MAPS as /proc/self/maps
    participant ELF as xh_elf.c

    App->>API: xhook_register(regex, symbol, new_func, old_func)
    API->>CORE: xh_core_register(...)
    CORE->>CORE: 校验参数 + xh_core_inited/regcomp/分配/入队
    App->>API: xhook_ignore(regex, symbol)
    API->>CORE: xh_core_ignore(...) -> ignore 队列
    App->>API: xhook_refresh(async)
    API->>CORE: xh_core_refresh(async)
    CORE->>CORE: xh_core_init_once() 首次注册 SFP handler
    alt async = 0
        CORE->>CORE: xh_core_refresh_impl()
    else async != 0
        CORE->>CORE: init_async_once + cond_signal -> 后台线程
        CORE->>CORE: xh_core_refresh_impl() 在 refresh 锁内
    end
    CORE->>MAPS: fopen/fgets 扫描映射
    loop 每个匹配的 ELF
        CORE->>CORE: xh_core_check_elf_header(base)
        CORE->>CORE: RB_FIND 旧 map_info / 更新或新建
        CORE->>CORE: xh_core_hook(mi)
        CORE->>ELF: xh_elf_init(base, pathname)
        CORE->>ELF: 对每个匹配 hook: xh_elf_hook(symbol,...)
    end
    CORE->>CORE: 移除旧树中已不存在的 map_info，保存新树
```

## 3. 分阶段详解

### 3.1 公共 API 只是转调

`xhook.h` 暴露六个函数：register / ignore / refresh / clear / enable_debug /
enable_sigsegv_protection，都带 `XHOOK_EXPORT`（`visibility("default")`）：
[xhook.h:31-44](../../../xHook/libxhook/jni/xhook.h#L31-L44)。
`xhook.c` 每个函数都只是一行 `return xh_core_*`（或 void 转调）：
[xhook.c:27-56](../../../xHook/libxhook/jni/xhook.c#L27-L56)。

### 3.2 注册与 ignore 队列

- `xh_core_hook_info_t` 保存 `regex_t pathname_regex`、`char *symbol`、`new_func`、
  `old_func` 和 TAILQ link；`xh_core_ignore_info_t` 多一个「symbol 为 NULL 表示忽略该
  pathname 全部符号」的语义：
  [xh_core.c:45-83](../../../xHook/libxhook/jni/xh_core.c#L45-L83)。
- `xh_core_register` 的参数检查：`pathname_regex_str/symbol/new_func` 任一为 NULL 返回
  `XH_ERRNO_INVAL`；若 `xh_core_inited` 已为真则打 error log 并返回 `XH_ERRNO_INVAL`；
  `regcomp(..., REG_NOSUB)` 失败返回 INVAL；malloc/strdup 失败返回 NOMEM；最后加锁
  `TAILQ_INSERT_TAIL`：
  [xh_core.c:137-176](../../../xHook/libxhook/jni/xh_core.c#L137-L176)。
- `xh_core_ignore` 逻辑相同，但 `symbol==NULL` 时不 `strdup` 并保留 NULL：
  [xh_core.c:178-221](../../../xHook/libxhook/jni/xh_core.c#L178-L221)。

### 3.3 `xh_core_refresh_impl`：扫描 `/proc/self/maps`

主体在 [xh_core.c:304-483](../../../xHook/libxhook/jni/xh_core.c#L304-L483)：

1. `fopen("/proc/self/maps","r")`，逐行 `fgets`，`sscanf` 解析
   `base_addr-perm-offset-...pathname`；
2. 跳过 `perm[3] != 'p'`（非私有映射）、`---`（无权限）和 `[` 开头（特殊区域），
   还要有非空 pathname；
3. 对非可执行映射保存为 `prev_*`；只有 `perm[2]=='x'` 的可执行映射才处理：
   - 若 offset != 0，必须 `prev_pathname` 与当前相同、`prev_offset==0`、`prev_perm[0]=='r'`，
     且把 base_addr 回退到 `prev_base_addr`；
   - 后续同 pathname 的可执行段也走此逻辑；
4. `match`：遍历 hook 队列，regex 命中 pathname 后再查 ignore 队列；若有
   `symbol==NULL` 的 ignore 命中 pathname 则 `goto check_finished` 跳过整个 ELF；
   有同 symbol 的 ignore 则该 hook 跳过；
5. 对命中且通过 `xh_core_check_elf_header` 的映射：
   - `RB_FIND` 旧 `xh_core_map_info_tree`；存在则先从旧树 `RB_REMOVE`，插入新临时树
     `map_info_refreshed`；若插入重复（同 pathname 的第二条映射）就释放并 continue；
     若 `base_addr` 变化则更新并 `xh_core_hook(mi)`；
   - 不存在则 malloc/strdup/base_addr 并插入新树，然后 `xh_core_hook(mi)`；
6. 扫描结束后把旧树中不在新树的所有 `map_info` 释放（对应 dlclose/卸载），
   最后 `xh_core_map_info = map_info_refreshed`。

`xh_core_hook_impl` 对每个 map 调 `xh_elf_init(&(mi->elf), base_addr, pathname)`，再遍历
hook 队列：regex 命中则遍历 ignore 队列，若 `symbol==NULL` 的 ignore 命中则直接 `return`
（放弃该 ELF 剩余 hook），同 symbol 的 ignore 则跳过当前 hook；否则调用
`xh_elf_hook(&(mi->elf), symbol, new_func, old_func)`：
[xh_core.c:248-281](../../../xHook/libxhook/jni/xh_core.c#L248-L281)。

### 3.4 初始化、同步/异步刷新与线程

- `xh_core_init_once()` 用 `xh_core_inited` 做一次性初始化：加锁后先 `xh_core_inited=1`，
  打版本日志，调用 `xh_core_add_sigsegv_handler()`；成功才 `xh_core_init_ok=1`：
  [xh_core.c:516-547](../../../xHook/libxhook/jni/xh_core.c#L516-L547)。
- `xh_core_init_async_once()` 创建 `xh_refresh_loop` 线程（`pthread_create`），设置
  `xh_core_async_init_ok=1`：
  [xh_core.c:549-572](../../../xHook/libxhook/jni/xh_core.c#L549-L572)。
- `xh_core_refresh(async)`：
  - 先 `xh_core_init_once()`，失败返回 `XH_ERRNO_UNKNOWN`；
  - `async` 为真：`xh_core_init_async_once` → 加 `xh_core_mutex` 设
    `xh_core_refresh_thread_do=1` → `pthread_cond_signal`；
  - 同步：加 `xh_core_refresh_mutex` → `xh_core_refresh_impl()` → 解锁；
  - 成功返回 0：
  [xh_core.c:574-601](../../../xHook/libxhook/jni/xh_core.c#L574-L601)。
- 后台线程 `xh_core_refresh_thread_func` 循环：锁 `xh_core_mutex` 等待
  `xh_core_refresh_thread_do`，置回 0 后解锁，再在 `xh_core_refresh_mutex` 保护下调用
  `xh_core_refresh_impl()`：
  [xh_core.c:485-514](../../../xHook/libxhook/jni/xh_core.c#L485-L514)。
- `xh_core_clear` 的顺序：若 async 初始化过，加锁设 running=0 + cond_signal，
  `pthread_join` 后台线程；注销 sigsegv handler；`xh_core_inited=0`；然后加
  `xh_core_mutex` 再 `xh_core_refresh_mutex`，释放 map_info 红黑树、hook 队列、ignore 队列
  （含 `regfree`/`free`）：
  [xh_core.c:603-666](../../../xHook/libxhook/jni/xh_core.c#L603-L666)。
- `xh_core_enable_debug(flag)` 把 `xh_log_priority` 设为 DEBUG（否则 WARN）；
  `xh_core_enable_sigsegv_protection(flag)` 设 `xh_core_sigsegv_enable`：
  [xh_core.c:668-676](../../../xHook/libxhook/jni/xh_core.c#L668-L676)。

## 4. 关键数据结构

| 结构/字段 | 所在文件:行 | 作用 |
| --- | --- | --- |
| `xh_core_hook_info_t` | [xh_core.c:45](../../../xHook/libxhook/jni/xh_core.c#L45) | 一条 hook 规则（regex/symbol/new/old） |
| `xh_core_ignore_info_t` | [xh_core.c:59](../../../xHook/libxhook/jni/xh_core.c#L59) | 一条 ignore 规则（symbol=NULL 忽略全部） |
| `xh_core_map_info_t` | [xh_core.c:71](../../../xHook/libxhook/jni/xh_core.c#L71) | 已加载 ELF 的 pathname/base_addr/xh_elf_t |
| `xh_core_map_info_tree` | [xh_core.c:82](../../../xHook/libxhook/jni/xh_core.c#L82) | 按 pathname 比较的红黑树 |
| `xh_core_sigsegv_enable` | [xh_core.c:87](../../../xHook/libxhook/jni/xh_core.c#L87) | SFP 总开关，默认 1 |
| `xh_core_refresh_thread_do` | [xh_core.c:134](../../../xHook/libxhook/jni/xh_core.c#L134) | 异步刷新请求标记 |

## 5. 读源码时的坑

1. **`xh_core_hook_impl` 调用 `xh_elf_hook` 时没有检查返回值**：`xh_elf_hook` 在符号不存在时
   返回 0（`xh_elf_find_symidx_by_name` 失败直接 return 0），在替换失败时返回错误码；但
   caller 忽略返回值，因此 `xhook_refresh` 仍返回 0，调用方无法从 SDK 返回值判断是否
   真的改了槽位。
   证据：[xh_core.c:268-280](../../../xHook/libxhook/jni/xh_core.c#L268-L280)、
   [xh_elf.c:1003-1004](../../../xHook/libxhook/jni/xh_elf.c#L1003-L1004)。
2. **`xh_core_inited` 在首次 refresh 时置 1 且失败也不回滚**：`xh_core_init_once` 先把
   `xh_core_inited=1`，若 `xh_core_add_sigsegv_handler` 失败则 `xh_core_init_ok` 保持 0；
   此后 register/ignore 都会因为 `xh_core_inited` 为真而失败，而 refresh 也会一直返回
   `XH_ERRNO_UNKNOWN`（要恢复只能 `xhook_clear`）。
   证据：[xh_core.c:516-545](../../../xHook/libxhook/jni/xh_core.c#L516-L545)。
3. **重复工作的语义**：同一 pathname 在 `/proc/self/maps` 里出现多次时，只有第一条会进入
   `map_info_refreshed`；`base_addr` 变化时才会重新 `xh_core_hook`，同一 base 不重复 hook
   （但 `xh_core_hook` 内部仍会重新 `xh_elf_init` 并遍历所有 hook 规则）。
   证据：[xh_core.c:408-462](../../../xHook/libxhook/jni/xh_core.c#L408-L462)。
4. **async refresh 只是把任务丢给单线程**：`xh_core_refresh(1)` 立刻返回，不等待刷新完成；
   线程用条件变量唤醒，且 `xh_core_refresh_mutex` 与 `xh_core_mutex` 不是同一把锁。
   证据：[xh_core.c:485-514](../../../xHook/libxhook/jni/xh_core.c#L485-L514)、
   [xh_core.c:580-596](../../../xHook/libxhook/jni/xh_core.c#L580-L596)。

## 6. 与其他流程的衔接

| 方向 | 对方 | 传递内容 | 锚点 |
| --- | --- | --- | --- |
| out | FLOW-02 | `xh_core_hook_impl` 把 pathname/base_addr 交给 `xh_elf_init` | H-MAPS-HOOK / H-ELF-INIT |
| out | FLOW-03 | 对每个匹配规则调用 `xh_elf_hook` | H-ELF-HOOK |
| out | FLOW-04 | `xh_core_hook`/`check_elf_header` 被 SFP 包裹 | H-SFP-HANDLER |
| in | FLOW-05 | JNI/Java wrapper 通过 `xhook_*` 到达此处 | H-JNI-CORE |

## 7. 锚点表

| 符号 | 文件:行号 | 作用 |
| --- | --- | --- |
| `xhook_register` | [xhook.c:27](../../../xHook/libxhook/jni/xhook.c#L27) | 公共注册 API |
| `xh_core_register` | [xh_core.c:137](../../../xHook/libxhook/jni/xh_core.c#L137) | 注册队列入队 |
| `xh_core_ignore` | [xh_core.c:178](../../../xHook/libxhook/jni/xh_core.c#L178) | ignore 队列入队 |
| `xh_core_hook_impl` | [xh_core.c:248](../../../xHook/libxhook/jni/xh_core.c#L248) | 遍历 hook/ignore 并调 ELF 层 |
| `xh_core_refresh_impl` | [xh_core.c:304](../../../xHook/libxhook/jni/xh_core.c#L304) | maps 扫描与树更新 |
| `xh_core_refresh` | [xh_core.c:574](../../../xHook/libxhook/jni/xh_core.c#L574) | 同步/异步刷新入口 |
| `xh_core_clear` | [xh_core.c:603](../../../xHook/libxhook/jni/xh_core.c#L603) | 停线程/注销 handler/释放全部队列 |
| `xh_core_refresh_thread_func` | [xh_core.c:485](../../../xHook/libxhook/jni/xh_core.c#L485) | 异步刷新线程 |
