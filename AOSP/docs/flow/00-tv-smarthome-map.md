---
doc_id: FLOW-TVGUIDE
title: Android TV 与智能家居：源码研究地图
owner: lead
status: done
confidence: high
scope_in:
  - "本树中 Android TV 相关的全部模块位置与代码量"
  - "TV 服务的 system feature 门控机制（决定是否启用）"
  - "TIF（Tuner Framework）四层结构"
  - "HDMI / CEC 控制链路"
  - "智能家居在本树的真实边界（Matter 缺失、Thread 仅壳）"
  - "可用的构建目标与研究路线建议"
scope_out:
  - "具体功能的代码级分析（本文是地图，不是详解）"
  - "闭源部分（GMS、Google Home、Matter SDK）"
  - "厂商 TV 定制实现（如 Sony/TPV 的 vendor 代码）"

entry_anchor: "SystemServer TV 服务门控 @ frameworks/base/services/java/com/android/server/SystemServer.java:2530"
exit_anchor:  "atv_base.mk @ device/google/atv/products/atv_base.mk"

handoff:
  - peer: FLOW-07
    direction: in
    anchor_id: "H-BUILD-TO-BOOT"
    from: "ATV 构建目标 sdk_atv_x86 / aosp_tv_arm64 编译出 TV 镜像"
    to:   "烧录后 services 按 feature 门控启动 TV 服务"

open_questions:
  - "本树为 android-14.0.0_r75，TV 部分的实现与后续版本（尤其 tuner HAL 2.x、HDMI AIDL 完整化）差异较大，升级后需重新核对。"
  - "vendor 侧 HWC/tuner/cec 的 HAL 实现不在本树，实际硬件行为无法从 AOSP 源码推断。"
  - "Google TV 的推荐算法、Assistant 语音控制、Matter 控制器均在 GMS 闭源包里，AOSP 只有框架接口。"
---

## 1. 一句话总览

如果你的目标是**研究 Android TV 与智能家居**，那你现在这套流程文档（boot/zygote/activity/binder/render/input/build）只覆盖了「Android 平台底座」，**还差三块**：

1. **TV 专属服务层**——`TvInputManagerService`（4697 行）、`HdmiControlService`（79 个文件 28188 行）、`TunerResourceManager`（3632 行）。这三块**不在你已写的 7 条流程里**，且都由 system feature 门控，非 TV 设备上根本不启动。
2. **TIF（Tuner Framework）四层栈**——从 App 的 `TvInputManager` 到 HAL 的 `ITuner`，中间跨 Java/native/HIDL 三层，是 TV 最复杂也最独特的架构。
3. **智能家居**——**Matter 完全不在本树，但 Thread 在**。`packages/modules/ThreadNetwork/` 确为空壳（README 写明已迁走），**真实现已迁到 `packages/modules/Connectivity/thread/`（103 个文件，含 1338 行的 ThreadNetworkControllerService）**，配合 `external/ot-br-posix`（ot-daemon）与 `external/openthread`（协议栈），构成完整的 AOSP Thread 实现。

**关键提醒**：智能家居功能（Matter 配网、Google Home 控制）**绝大多数在 GMS 闭源包里**，AOSP 只提供框架接口。如果研究目标是「智能家居产品实现」，AOSP 能给的东西有限；如果目标是「设备端如何接入」，那 AOSP 的 `CompanionDeviceManager` + BLE + Thread 是起点。

---

## 2. 本树的可研究范围（实测）

### 2.1 TV 相关模块的代码量

| 模块 | 位置 | 代码量 | 是否在已写流程里 |
| --- | --- | ---: | --- |
| `TvInputManagerService` | `frameworks/base/services/core/java/com/android/server/tv/` | **4697 行** | ❌ |
| `HdmiControlService` 全家 | `frameworks/base/services/core/java/com/android/server/hdmi/` | **28188 行 / 79 文件** | ❌ |
| `TunerResourceManager` | `.../server/tv/tunerresourcemanager/` | **3632 行** | ❌ |
| TV 媒体框架 | `frameworks/base/media/java/android/media/tv/` | **21609 行 / 74 文件** | ❌ |
| Tuner native 服务 | `frameworks/av/services/tuner/` | 1586 行 | ❌ |
| TV JNI 层 | `frameworks/base/media/jni/tuner/` | 多个 Client 类 | ❌ |
| `TvProvider` | `packages/providers/TvProvider/` | 2736 行 | ❌ |
| `TvSettings` | `packages/apps/TvSettings/` | **788 个源文件** | ❌ |
| `TvSystemUI` | `packages/apps/TvSystemUI/` | 39 个源文件 | ❌ |
| `TvInteractiveApp` | `packages/apps/TV/` | 159 个源文件（tuner 子目录） | ❌ |

**合计新增可研究代码约 8 万行**，比你已写的 7 条流程加起来还多。

### 2.2 智能家居的真实边界（重要）

| 技术 | 本树状态 | 说明 |
| --- | --- | --- |
| **Matter** | ❌ **完全没有** | 全树搜 `matter` / `connectedhomeip` / `chip` 无结果 |
| **Thread** | ✅ **完整（位置特殊）** | `packages/modules/ThreadNetwork/` 是空壳（README 指向新位置），实现在 `packages/modules/Connectivity/thread/`（103 文件）+ `external/ot-br-posix`（ot-daemon）+ `external/openthread`（协议栈） |
| **OpenThread 协议栈** | ✅ **完整** | `external/openthread/` 620 个源文件 |
| **BLE** | ✅ 完整 | `packages/modules/Bluetooth/` |
| **CompanionDeviceManager** | ✅ 完整 | `frameworks/base/core/java/android/companion/` 14 个类 |
| **UWB** | ✅ 有 | `hardware/interfaces/uwb/`、`android/uwb/` |

**结论**：智能家居的「应用层协议」（Matter）不在 AOSP；但「底层连接能力」（BLE / Thread / UWB）都在。研究方向应该是**连接层**而非应用层。

---

## 3. TV 服务的 feature 门控（最重要的机制）

这是理解 TV 代码的第一把钥匙。**所有 TV 服务都不是无条件启动的**，而是由 system feature 决定：

[`frameworks/base/services/java/com/android/server/SystemServer.java:2530`](../../../../../AOSP/aosp/frameworks/base/services/java/com/android/server/SystemServer.java#L2530) 起：

```java
// HDMI CEC 控制
if (mPackageManager.hasSystemFeature(PackageManager.FEATURE_HDMI_CEC)) {      // :2529
    mSystemServiceManager.startService(HdmiControlService.class);            // :2531
}

// 交互式电视应用（HbbTV 之类）
if (mPackageManager.hasSystemFeature(PackageManager.FEATURE_LIVE_TV)         // :2534
        || mPackageManager.hasSystemFeature(PackageManager.FEATURE_LEANBACK)) {
    mSystemServiceManager.startService(TvInteractiveAppManagerService.class); // :2537
}

// TV 输入管理（TIF 的核心）
if (mPackageManager.hasSystemFeature(PackageManager.FEATURE_LIVE_TV)
        || mPackageManager.hasSystemFeature(PackageManager.FEATURE_LEANBACK)) {
    mSystemServiceManager.startService(TvInputManagerService.class);         // :2546
}

// Tuner 资源仲裁
if (mPackageManager.hasSystemFeature(PackageManager.FEATURE_TUNER)) {        // :2551
    mSystemServiceManager.startService(TunerResourceManagerService.class);    // :2553
}

// TV 遥控器
if (mPackageManager.hasSystemFeature(PackageManager.FEATURE_LEANBACK)) {     // :2564
    mSystemServiceManager.startService(TvRemoteService.class);               // :2566
}
```

### 3.1 四个 feature 的区别

| feature 常量 | 字符串 | 含义 | 典型设备 |
| --- | --- | --- | --- |
| `FEATURE_LEANBACK` | `android.software.leanback` | 支持 D-pad 导航的 10-foot UI | 所有 Android TV |
| `FEATURE_LIVE_TV` | `android.software.live_tv` | 支持直播电视（含 Tuner） | 电视机、机顶盒 |
| `FEATURE_TUNER` | `android.hardware.tv.tuner` | 有硬件 Tuner | 带天线输入的电视 |
| `FEATURE_HDMI_CEC` | `android.hardware.hdmi.cec` | 支持 CEC 控制 | 电视、部分盒子 |

**研究价值**：这套门控是「一个 Android 系统如何变成 TV」的开关。理解了它，就知道：
- 为什么手机上没有 `TvInputManagerService`（feature 不满足）
- 为什么某些盒子有 `LEANBACK` 但没有 `LIVE_TV`（无 Tuner）
- 哪些 feature 决定 `TvProvider` 是否被初始化

**代码入口**：搜索 `hasSystemFeature` + 这些常量 → 能看到所有 TV 功能的条件分支。

---

## 4. TIF（Tuner Framework）：TV 最核心的架构

这是 Android TV 区别于手机的根本机制。它让「输入源」（HDMI 输入、天线、网络流、录制回放）对上层统一成「一个 TV 频道」。

### 4.1 四层结构（从 App 到 HAL）

```
┌─────────────────────────────────────────────────────────────┐
│ 应用层（App）                                                │
│   packages/apps/TV/          系统 TV 应用（159 个源文件）      │
│   packages/apps/TvSettings/  电视设置（788 个源文件）          │
└────────────────────────┬────────────────────────────────────┘
                         │ TvInputManager API（@SystemApi）
┌────────────────────────▼────────────────────────────────────┐
│ Java 框架层                                                  │
│   frameworks/base/media/java/android/media/tv/  (74 文件)     │
│     TvInputManager / TvInputInfo / TvContentRating ...        │
│     TvView / TvContract / tuner 子包                          │
└────────────────────────┬────────────────────────────────────┘
                         │ Binder
┌────────────────────────▼────────────────────────────────────┐
│ 系统服务层（system_server）                                   │
│   TvInputManagerService.java            (4697 行)             │
│   TunerResourceManagerService.java      (3632 行)  ← 资源仲裁  │
│   TvInputHardwareManager.java                      ← HDMI 接入 │
│   TvInputHal.java                                  ← HAL 桥接  │
│   interactive/                                     ← HbbTV     │
│   tunerresourcemanager/                                       │
└────────────────────────┬────────────────────────────────────┘
                         │ HIDL / AIDL
┌────────────────────────▼────────────────────────────────────┐
│ HAL 层                                                       │
│   hardware/interfaces/tv/tuner/1.0 + 1.1                      │
│     ITuner / IFrontend / IFilter / IDemux / IDvr / ILnb ...   │
│   hardware/interfaces/tv/input/1.0                            │
│   hardware/interfaces/tv/cec/1.0 + 1.1                        │
│   hardware/interfaces/tv/hdmi/connection/aidl                 │
└─────────────────────────────────────────────────────────────┘
                         │ 厂商实现（不在 AOSP）
                    vendor HAL（tuner/cec/hdmi）
```

### 4.2 关键概念

| 概念 | 说明 | 代码位置 |
| --- | --- | --- |
| **TvInputService** | 输入源由第三方 App 实现（HDMI 输入、网络流、录制回放各有自己的 Service） | `android.media.tv.TvInputService` |
| **TunerResourceManager** | **资源仲裁**：多个 App 抢同一个 Tuner/Frontend/Demux 时谁赢 | `tunerresourcemanager/` |
| **Frontend** | 解调器（DVB-T/S/C、ATSC、ISDB） | `hardware/interfaces/tv/tuner/1.0/IFrontend.hal` |
| **Demux / Filter** | 从 TS 流里筛出特定 PID 的数据 | `IDemux.hal` / `IFilter.hal` |
| **Descrambler** | 条件接收（CA）解扰 | `IDescrambler.hal` |
| **DVR** | 时移录制 | `IDvr.hal` |
| **LNB** | 卫星天线控制 | `ILnb.hal` |

### 4.3 为什么 TunerResourceManager 是研究重点

**这是 TV 独有的、手机上完全没有的机制**。一个电视可能只有 1-2 个 Tuner，但同时有：
- 前台正在看的直播
- 后台录制另一个频道
- 画中画（PiP）的第三个
- 系统 EPG 扫描

这些都要抢同一个物理 Tuner。`TunerResourceManagerService`（3632 行）就是**仲裁者**，按优先级分配、支持抢占。

**研究切入点**：
- `UseCasePriorityHints.java`（236 行）——优先级定义
- 谁在 `requestFrontend` 时传什么优先级
- 抢占时如何通知被抢的 Client

---

## 5. HDMI / CEC：TV 的「设备互联」

这块是 28188 行 / 79 个文件，是 TV 服务里最大的单块。

### 5.1 两套不同的机制

| 机制 | 作用 | 代码 | HAL |
| --- | --- | --- | --- |
| **HDMI CEC** | 通过 HDMI 线控制其他设备（一个遥控器控电视+音响+机顶盒） | `server/hdmi/` | `hardware/interfaces/tv/cec/` |
| **HDMI Connection** | 检测 HDMI 端口插拔、EDID 读取、HDCP | 同上 | `hardware/interfaces/tv/hdmi/connection/aidl/` |

### 5.2 CEC 的架构特点

CEC 是一个**低速总线协议**（单线，~400 bit/s），所有设备共享。`HdmiControlService` 实现了：
- **逻辑地址分配**（每个设备在 CEC 总线上有个地址，0-15）
- **消息路由**（谁发的、发给谁）
- **设备发现**（上电时扫描总线上有什么）

**研究价值**：这是「Android 如何与外部硬件设备协同」的完整案例，且**不依赖复杂硬件**（逻辑层可纯软件模拟）。

**关键类**（79 个文件里最重要的几个）：
- `HdmiControlService.java` —— 总入口
- `HdmiCecController.java` —— HAL 桥接
- `HdmiCecLocalDeviceTv.java` / `HdmiCecLocalDevicePlayback.java` —— 角色区分（电视 vs 播放器）
- `HdmiCecMessage` 系列 —— 消息编解码

### 5.3 与智能家居的关联

CEC 是**家庭影音互联**的协议，与智能家居（Matter/Zigbee）是**不同层**的。但如果你想研究「Android 如何控制家庭设备」，CEC 是**唯一在 AOSP 内完整实现**的例子——它的架构（设备发现、地址分配、消息路由）与 Matter 有相似之处，可以作为参考模型。

---

## 6. 智能家居：能在 AOSP 里研究什么

### 6.1 明确不能研究的（闭源）

| 功能 | 在哪 | 为什么不在 AOSP |
| --- | --- | --- |
| Matter 配网与控制 | Google Home / GMS | Matter SDK（connectedhomeip）是独立项目，Google 以闭源方式集成 |
| ~~Thread 网络管理~~ | ~~GMS ThreadNetwork~~ | ❌ **此判断有误，已更正**：Thread 实现在 AOSP 内（`Connectivity/thread`），不在 GMS |
| Google Assistant 语音控制 | GMS | 闭源 |
| 智能家居设备类型定义 | GMS | 闭源 |

### 6.2 可以研究的（开源部分）

#### (1) CompanionDeviceManager —— 设备配对框架

`frameworks/base/core/java/android/companion/`（14 个类）

这是 Android 提供的**「与外部设备建立长期关联」**框架，智能家居配网的第一环：
- 发现设备（BLE / WiFi / 其他）
- 请求关联（用户确认）
- 记住关联（下次自动连接）
- 授予特殊权限（如免打扰、后台运行）

**研究切入点**：`CompanionDeviceManager.java` 的 `associate()` 流程 → 它如何调用 `CompanionDeviceManagerService` → 如何与 BLE 扫描配合。

#### (2) OpenThread —— Thread 协议栈

`external/openthread/`（**620 个源文件**）

这是 Thread 协议的**完整开源实现**（Google 主导的开源项目）。智能家居里 Thread 是 Matter 的主要传输层之一。

**可研究内容**：
- Mesh 路由算法（`src/core/meshcop/`）
- 入网流程（Commissioner / Joiner）
- 与 IPv6 的适配（Thread 是 IPv6-based）

#### (3) BLE —— 蓝牙低功耗

`packages/modules/Bluetooth/`

智能家居设备（尤其是旧设备）大量用 BLE。可研究 GATT 服务发现、连接参数协商。

#### (4) UWB —— 精准测距

`hardware/interfaces/uwb/`、`frameworks/base/core/java/android/uwb/`

用于「设备在哪」类场景（如靠近自动开灯）。

### 6.3 现实判断

**如果你的目标是「做智能家居产品」**：AOSP 能提供的是**设备端连接层**，应用层逻辑（Matter 协议交互、场景联动）必须自己实现或用 GMS。

**如果你的目标是「研究 Android 如何支持智能家居」**：那么 `CompanionDeviceManager` + `OpenThread` + `BLE` 是完整的路径，且这三块都有实质代码可读。

---

## 7. 构建：本树可以直接编 ATV

这是个好消息——**不需要另拉源码**，本树自带 ATV 目标。

### 7.1 可用的 lunch 目标

位置：`device/google/atv/products/`

| 目标 | 架构 | 用途 |
| --- | --- | --- |
| `sdk_atv_x86` | x86_64 | **模拟器**，最快的验证方式 |
| `sdk_atv64_arm64` | arm64 | 64 位 SDK 镜像 |
| `aosp_tv_x86` | x86 | 通用 TV 镜像 |
| `aosp_tv_arm64` | arm64 | ARM TV 镜像 |
| `gsi_tv_arm64` / `gsi_tv_arm` | arm | GSI（通用系统镜像） |

### 7.2 推荐路径

```bash
source build/envsetup.sh
lunch sdk_atv_x86          # 模拟器，改代码后快速验证
make -j$(nproc)
# 产物在 out/target/product/emulator_x86/
```

**为什么从模拟器开始**：
- 你手上的 Pixel 5a 是手机，**没有 Tuner/CEC 硬件**，编 ATV 上去大部分功能跑不起来
- 模拟器可以验证 UI 层（Leanback、TvSettings）
- Tuner 功能需要 vendor HAL，模拟器也没有——但可以研究代码逻辑

### 7.3 如果要在真机上验证 TV 功能

需要一台**真实 Android TV 设备**（如 NVIDIA Shield、小米电视）且能刷 AOSP 镜像。这通常不可能（TV 厂商锁 bootloader）。

**替代方案**：用 `aosp_tv_arm64` 编出镜像，在支持 KVM 的机器上跑 **Cuttlefish**（AOSP 的虚拟设备），它能模拟部分 TV 特性。

---

## 8. 建议的研究路线（按投入产出排序）

### 路线 A：先补 TV 服务层（推荐）

**理由**：你做完了「平台底座」（boot→zygote→activity→render→input），TV 服务层是自然的下一层，且**代码集中、边界清晰**。

建议新增 3 份流程文档：

| 文档 | 内容 | 入口锚点 |
| --- | --- | --- |
| **TIF-01 输入源管理** | `TvInputManagerService` 如何管理多个输入源、EPG 数据如何同步 | [`SystemServer.java:2546`](../../../../../AOSP/aosp/frameworks/base/services/java/com/android/server/SystemServer.java#L2546) |
| **TIF-02 Tuner 资源仲裁** | 多 App 抢 Tuner 时如何分配/抢占，`TunerResourceManager` 的优先级模型 | `TunerResourceManagerService.java` |
| **TIF-03 播放链路** | 从 `TvView` 到 `IFrontend`/`IDemux`/`IFilter` 的完整数据流 | `frameworks/av/services/tuner/TunerService.cpp` |

### 路线 B：HDMI/CEC（适合研究设备互联）

**理由**：28188 行，但**逻辑独立于 TV 播放**，可以单独研究。CEC 的设备发现/地址分配机制对理解智能家居有参考价值。

建议 1-2 份文档：CEC 协议栈 + 设备管理。

### 路线 C：智能家居连接层（如果目标偏 IoT）

**理由**：AOSP 只有连接层，但 `OpenThread`（620 文件）本身是个完整的协议栈实现，研究价值高。

建议 1 份文档：`OpenThread` 入网流程 + `CompanionDeviceManager` 配网流程。

### 不推荐

- ❌ **Matter**：不在本树，无法研究
- ❌ **Google TV 推荐算法**：闭源
- ❌ **TvSettings 的 788 个文件**：主要是 UI，价值密度低

---

## 9. 与你已完成的 7 条流程的衔接

现有文档覆盖「Android 平台如何跑起来」，TV 研究是「平台之上如何变成电视」，衔接点在：

| 已有流程 | 与 TV 的关系 |
| --- | --- |
| FLOW-01 启动 | TV 服务在 `SystemServer` 的 `startOtherServices` 阶段启动（`:2530-2566`） |
| FLOW-02 zygote | TV 应用（TvSettings/TvSystemUI）作为普通进程 fork |
| FLOW-03 Activity | **Leanback Launcher 的 Activity 启动是 TV 的第一屏**，可复用现有分析 |
| FLOW-04 Binder | TIF 四层全靠 Binder 串起来，现有分析直接适用 |
| FLOW-05 渲染 | TV 的 4K/HDR 渲染、`TvView` 的 Surface 传递 |
| FLOW-06 输入 | **TV 的 D-pad 导航是 input 的经典场景**，现有分析直接适用 |
| FLOW-07 构建 | ATV 目标 `sdk_atv_x86` 已在树内，详见 §7 |

**最自然的延伸**：FLOW-03（Activity 启动）→ Leanback Launcher 启动流程；FLOW-06（输入）→ D-pad 焦点导航。这两条**几乎不用重新摸索**，是投入产出比最高的下一步。

---

## 10. 关键文件速查表

| 用途 | 路径 |
| --- | --- |
| TV 服务门控 | [`frameworks/base/services/java/com/android/server/SystemServer.java:2530-2566`](../../../../../AOSP/aosp/frameworks/base/services/java/com/android/server/SystemServer.java#L2530-L2566) |
| TIF 管理服务 | `frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java` |
| Tuner 仲裁 | `frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/` |
| HDMI/CEC 服务 | `frameworks/base/services/core/java/com/android/server/hdmi/` |
| TV API | `frameworks/base/media/java/android/media/tv/` |
| Tuner native | `frameworks/av/services/tuner/` |
| Tuner HAL | `hardware/interfaces/tv/tuner/1.0` + `1.1` |
| CEC HAL | `hardware/interfaces/tv/cec/1.0` + `1.1` |
| HDMI Connection HAL | `hardware/interfaces/tv/hdmi/connection/aidl/` |
| TvProvider | `packages/providers/TvProvider/src/com/android/providers/tv/TvProvider.java` |
| ATV 产品定义 | `device/google/atv/products/` |
| ATV 设备配置 | `device/google/atv/` |
| OpenThread | `external/openthread/` |
| Companion 设备 | `frameworks/base/core/java/android/companion/` |

---

## 11. 锚点表

| 符号 | 文件:行号 | 作用 |
| --- | --- | --- |
| HDMI CEC 服务门控 | [`frameworks/base/services/java/com/android/server/SystemServer.java:2529`](../../../../../AOSP/aosp/frameworks/base/services/java/com/android/server/SystemServer.java#L2529) | `FEATURE_HDMI_CEC` 检查 |
| `startService(HdmiControlService)` | [`frameworks/base/services/java/com/android/server/SystemServer.java:2531`](../../../../../AOSP/aosp/frameworks/base/services/java/com/android/server/SystemServer.java#L2531) | 启动 CEC 服务 |
| TvInteractiveApp 门控 | [`frameworks/base/services/java/com/android/server/SystemServer.java:2534`](../../../../../AOSP/aosp/frameworks/base/services/java/com/android/server/SystemServer.java#L2534) | `LIVE_TV` 或 `LEANBACK` |
| `startService(TvInteractiveAppManagerService)` | [`frameworks/base/services/java/com/android/server/SystemServer.java:2537`](../../../../../AOSP/aosp/frameworks/base/services/java/com/android/server/SystemServer.java#L2537) | 交互式电视应用管理 |
| TvInputManager 门控 | [`frameworks/base/services/java/com/android/server/SystemServer.java:2543`](../../../../../AOSP/aosp/frameworks/base/services/java/com/android/server/SystemServer.java#L2543) | 同上条件 |
| `startService(TvInputManagerService)` | [`frameworks/base/services/java/com/android/server/SystemServer.java:2546`](../../../../../AOSP/aosp/frameworks/base/services/java/com/android/server/SystemServer.java#L2546) | TIF 核心服务 |
| TunerResourceManager 门控 | [`frameworks/base/services/java/com/android/server/SystemServer.java:2551`](../../../../../AOSP/aosp/frameworks/base/services/java/com/android/server/SystemServer.java#L2551) | `FEATURE_TUNER` |
| `startService(TunerResourceManagerService)` | [`frameworks/base/services/java/com/android/server/SystemServer.java:2553`](../../../../../AOSP/aosp/frameworks/base/services/java/com/android/server/SystemServer.java#L2553) | Tuner 资源仲裁 |
| TvRemoteService 门控 | [`frameworks/base/services/java/com/android/server/SystemServer.java:2564`](../../../../../AOSP/aosp/frameworks/base/services/java/com/android/server/SystemServer.java#L2564) | `FEATURE_LEANBACK` |
| `startService(TvRemoteService)` | [`frameworks/base/services/java/com/android/server/SystemServer.java:2566`](../../../../../AOSP/aosp/frameworks/base/services/java/com/android/server/SystemServer.java#L2566) | TV 遥控器 |
| TV product 定义 | [`device/google/atv/products/AndroidProducts.mk:18`](../../../../../AOSP/aosp/device/google/atv/products/AndroidProducts.mk#L18) | lunch 目标定义说明 |
| `PRODUCT_NAME := sdk_atv_x86` | [`device/google/atv/products/sdk_atv_x86.mk:26`](../../../../../AOSP/aosp/device/google/atv/products/sdk_atv_x86.mk#L26) | SDK ATV x86 目标名 |
| `inherit-product` atv_system | [`device/google/atv/products/atv_base.mk:18`](../../../../../AOSP/aosp/device/google/atv/products/atv_base.mk#L18) | TV 公共配置继承 |
| `TARGET_ARCH := x86` | [`device/google/atv/emulator_x86/BoardConfig.mk:18`](../../../../../AOSP/aosp/device/google/atv/emulator_x86/BoardConfig.mk#L18) | 模拟器板级架构 |
| `interface ITuner` | `hardware/interfaces/tv/tuner/1.0/ITuner.hal:28` | 顶层 Tuner 接口 |
| `interface IFrontend` | `hardware/interfaces/tv/tuner/1.0/IFrontend.hal:27` | 解调器（DVB/ATSC/ISDB） |
| `interface IDemux` | `hardware/interfaces/tv/tuner/1.0/IDemux.hal:29` | 解复用 |
| `interface IFilter` | `hardware/interfaces/tv/tuner/1.0/IFilter.hal:25` | PID 过滤 |
| `interface IDvr` | `hardware/interfaces/tv/tuner/1.0/IDvr.hal:25` | 时移录制 |
| `interface IDescrambler` | `hardware/interfaces/tv/tuner/1.0/IDescrambler.hal:25` | 条件接收（CA）解扰 |
| `interface ILnb` | `hardware/interfaces/tv/tuner/1.0/ILnb.hal:26` | 卫星天线控制 |
| `interface ITuner extends @1.0` | `hardware/interfaces/tv/tuner/1.1/ITuner.hal:27` | Tuner HAL 1.1 增量 |
| `interface IHdmiCec` | `hardware/interfaces/tv/cec/1.0/IHdmiCec.hal:24` | CEC 控制接口 |
| `interface IHdmiCec extends @1.0` | `hardware/interfaces/tv/cec/1.1/IHdmiCec.hal:28` | CEC HAL 1.1 增量 |
| `interface IHdmiConnection` | [`hardware/interfaces/tv/hdmi/connection/aidl/aidl_api/android.hardware.tv.hdmi.connection/current/android/hardware/tv/hdmi/connection/IHdmiConnection.aidl:36`](../../../../../AOSP/aosp/hardware/interfaces/tv/hdmi/connection/aidl/aidl_api/android.hardware.tv.hdmi.connection/current/android/hardware/tv/hdmi/connection/IHdmiConnection.aidl#L36) | HDMI 端口管理（AIDL） |
| `interface ITvInput` | `hardware/interfaces/tv/input/1.0/ITvInput.hal:21` | TV 输入设备接口 |
| `class TvProvider` | [`packages/providers/TvProvider/src/com/android/providers/tv/TvProvider.java:88`](../../../../../AOSP/aosp/packages/providers/TvProvider/src/com/android/providers/tv/TvProvider.java#L88) | 频道数据存储（ContentProvider） |
| `class CompanionDeviceManager` | [`frameworks/base/core/java/android/companion/CompanionDeviceManager.java:98`](../../../../../AOSP/aosp/frameworks/base/core/java/android/companion/CompanionDeviceManager.java#L98) | 设备配对框架 |
| `cc_library_static` openthread | [`external/openthread/Android.bp:468`](../../../../../AOSP/aosp/external/openthread/Android.bp#L468) | Thread 协议栈静态库 |
