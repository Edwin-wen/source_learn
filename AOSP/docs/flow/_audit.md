# 锚点校验报告（_audit.md）

> 由 `docs/flow/verify_anchors.py` 机械生成，未使用 LLM。
> 校验方式：读取每个 `文件:行号` 的第 N 行，检查是否包含声明的符号标识符。

## 汇总

| 文档 | 锚点数 | 通过 | 失败 | 备注 |
| --- | ---: | ---: | ---: | --- |
| 00-overview.md | 0 | 0 | 0 |  |
| 00-tv-smarthome-map.md | 29 | 29 | 0 |  |
| 01-boot-init.md | 53 | 53 | 0 |  |
| 02-zygote-process.md | 79 | 79 | 0 |  |
| 03-activity-launch.md | 85 | 85 | 0 |  |
| 04-binder-ipc.md | 74 | 74 | 0 |  |
| 04k1-binder-kernel-arch.md | 19 | 19 | 0 |  |
| 04k2-binder-transaction.md | 23 | 23 | 0 |  |
| 04k3-binder-buffer.md | 22 | 22 | 0 | 另 6 条需人工复核 |
| 04k4-selinux-perfetto.md | 35 | 35 | 0 | 另 4 条需人工复核 |
| 05-display-render.md | 92 | 92 | 0 |  |
| 06-input.md | 47 | 47 | 0 |  |
| 07-build-image.md | 73 | 73 | 0 | 另 2 条需人工复核 |
| 08-tv-input-framework.md | 115 | 115 | 0 |  |
| 09-tv-tuner-resource.md | 99 | 99 | 0 |  |
| 10-tv-playback-hdmi.md | 140 | 140 | 0 |  |
| 11-ble-connectivity.md | 84 | 84 | 0 |  |
| 12-thread-openthread.md | 65 | 65 | 0 |  |
| 13-uwb-ranging.md | 72 | 72 | 0 |  |
| **合计** | **1206** | **1206** | **0** | — |

**通过率：100.0%**（1206/1206）

另有 **12** 条中文描述性锚点（非符号名），无法机械校验，未计入统计。

## 失败明细

全部锚点校验通过，未发现编造行号。

## 跳过的描述性锚点

这些锚点声明的是中文标签而非代码符号，需人工复核：

| 文档 | 标签 | 位置 |
| --- | --- | --- |
| 04k3-binder-buffer.md | 溢出检查（第一处） | `kernel/drivers/android/binder_alloc.c:415` |
| 04k3-binder-buffer.md | 溢出检查（第二处） | `kernel/drivers/android/binder_alloc.c:423` |
| 04k3-binder-buffer.md | 失败诊断日志 | `kernel/drivers/android/binder_alloc.c:453` |
| 04k3-binder-buffer.md | 剩余块插回空闲树 | `kernel/drivers/android/binder_alloc.c:522` |
| 04k3-binder-buffer.md | 插入已分配树 | `kernel/drivers/android/binder_alloc.c:528` |
| 04k3-binder-buffer.md | 低空间告警阈值 | `kernel/drivers/android/binder_alloc.c:542` |
| 04k4-selinux-perfetto.md | 同域报错检查 | `system/core/init/service.cpp:101` |
| 04k4-selinux-perfetto.md | 匹配循环开始 | `external/selinux/libselinux/src/android/android_seapp.c:865` |
| 04k4-selinux-perfetto.md | 域命中赋值 | `external/selinux/libselinux/src/android/android_seapp.c:929` |
| 04k4-selinux-perfetto.md | 无匹配失败保护 | `external/selinux/libselinux/src/android/android_seapp.c:963` |
| 07-build-image.md | $(BUILT_SYSTEMIMAGE): $(FULL_SYSTEMIMAGE_DEPS) ... | `build/make/core/Makefile:3479` |
| 07-build-image.md | $(INSTALLED_BOOTIMAGE_TARGET): $(MKBOOTIMG) $(AVBTOOL) ... | `build/make/core/Makefile:1359` |
