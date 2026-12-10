# TV 服务层与连接层契约（_contract-tv.md）

> 本文件在启动 TV/连接层 Agent **之前**冻结。
> 与主契约 `_contract.md` 并列，前者管平台底座，本文件管 TV 与 IoT 扩展。
> 源码根：`/home/edwin/AOSP/aosp`　版本：`android-14.0.0_r75`

---

## 一、6 份文档与边界

### TV 服务层（3 份）

| ID | Agent | 文档 | scope_in | scope_out |
| --- | --- | --- | --- | --- |
| **TIF-01** | `tv-tif` | `08-tv-input-framework.md` | TvInputManagerService、Session 生命周期、TvInputInfo 管理、回调体系、TvProvider 数据模型 | Tuner 硬件仲裁、HAL 细节 |
| **TIF-02** | `tv-tuner` | `09-tv-tuner-resource.md` | TunerResourceManagerService、优先级模型、资源仲裁与抢占、Frontend/Demux/LNB 分配、HAL 接口契约 | 输入源管理、播放渲染 |
| **TIF-03** | `tv-playback` | `10-tv-playback-hdmi.md` | TvView 播放链路、av/services/tuner、TvInputHardwareManager、HDMI/CEC 控制、EDID/HDCP | 输入源注册、资源仲裁 |

### 连接层（3 份）

| ID | Agent | 文档 | scope_in | scope_out |
| --- | --- | --- | --- | --- |
| **CONN-BLE** | `conn-ble` | `11-ble-connectivity.md` | BLE 协议栈结构、GATT 服务发现、连接参数、广播/扫描、CompanionDeviceManager 配对流程 | Thread、UWB、经典蓝牙音频 |
| **CONN-THREAD** | `conn-thread` | `12-thread-openthread.md` | OpenThread 架构、Mesh 路由、Commissioner/Joiner 入网、Border Router、与 IPv6 的适配 | Android 侧 ThreadNetwork 模块（仅空壳） |
| **CONN-UWB** | `conn-uwb` | `13-uwb-ranging.md` | UWB Mainline 模块结构、Ranging 会话、Controller/Controlee 角色、FiRa 协议、测距算法入口 | BLE/Thread |

---

## 二、冻结的接口锚点

> **只能使用下列 8 个 anchor_id，不得自创。**

| anchor_id | 上游 | 下游 | from | to |
| --- | --- | --- | --- | --- |
| `H-FLOW03-TO-TIF` | FLOW-03 | TIF-01 | Activity 启动完成，TV App 的 Activity 就绪 | TvInputManager.createSession 被调用 |
| `H-TIF-TO-TUNER` | TIF-01 | TIF-02 | Session 需要 Tuner 硬件资源 | TunerResourceManager.requestFrontend |
| `H-TUNER-TO-HAL` | TIF-02 | TIF-03 | 仲裁通过，分配了 Frontend/Demux 句柄 | TunerService 经 HAL 打开硬件 |
| `H-TIF-TO-PLAYBACK` | TIF-01 | TIF-03 | Session 建立，Surface 已提供 | TvView 开始渲染 Tuner 输出 |
| `H-PLAYBACK-TO-HDMI` | TIF-03 | （自环） | 播放中需要切换 HDMI 输入 | HdmiControlService 处理 CEC 消息 |
| `H-FLOW04-TO-CONN` | FLOW-04 | CONN-BLE/THREAD/UWB | Binder 机制就绪，可跨进程调 HAL | 连接层通过 Binder/AIDL 访问硬件服务 |
| `H-CONN-PAIRING` | CONN-BLE | CONN-THREAD | BLE 完成设备发现与初步配对 | Thread 凭据经 BLE 传输并开始入网 |
| `H-CONN-TO-SMARTHOME` | CONN-THREAD、CONN-UWB | （终止于本树外） | Thread 网络就绪 / UWB 测距可用 | 上层智能家居应用（Matter，不在本树） |

> **关于 `H-CONN-TO-SMARTHOME` 的特殊说明（v1.1 补充）**
>
> 这是**唯一的「终止型」锚点**，不构成上下游配对：
> - CONN-THREAD 与 CONN-UWB 是**并列的两条路径**，各自独立通向智能家居应用层
> - 两者**都声明 `direction: out`**，指向同一个本树外的终点（Matter / GMS）
> - 双向校验时**豁免**这一条（不要求 peer 侧有反向 `in` 声明）
>
> 之所以不拆成两个 anchor_id：终点是同一个（不存在的 Matter 层），拆分反而制造虚假的区分。

---

## 三、front-matter 契约

```yaml
---
doc_id: TIF-01 | TIF-02 | TIF-03 | CONN-BLE | CONN-THREAD | CONN-UWB
title: <中文标题>
owner: <agent名>
status: done
confidence: high | medium | low
scope_in:  [...]
scope_out: [...]
entry_anchor: "符号 @ 相对路径:行号"
exit_anchor:  "符号 @ 相对路径:行号"
handoff:
  - peer: <doc_id 或 FLOW-XX>
    direction: in | out | both
    anchor_id: "H-XXX"
    from: "..."
    to:   "..."
open_questions: [...]
---
```

### 各文档必填 handoff

| 文档 | 必填 |
| --- | --- |
| TIF-01 | `H-FLOW03-TO-TIF`(in)、`H-TIF-TO-TUNER`(out)、`H-TIF-TO-PLAYBACK`(out) |
| TIF-02 | `H-TIF-TO-TUNER`(in)、`H-TUNER-TO-HAL`(out) |
| TIF-03 | `H-TUNER-TO-HAL`(in)、`H-TIF-TO-PLAYBACK`(in)、`H-PLAYBACK-TO-HDMI`(both) |
| CONN-BLE | `H-FLOW04-TO-CONN`(in)、`H-CONN-PAIRING`(out) |
| CONN-THREAD | `H-FLOW04-TO-CONN`(in)、`H-CONN-PAIRING`(in)、`H-CONN-TO-SMARTHOME`(out) |
| CONN-UWB | `H-FLOW04-TO-CONN`(in)、`H-CONN-TO-SMARTHOME`(out) |

---

## 四、正文结构（7 节，标题固定）

```
## 1. 一句话总览
## 2. 时序图            ← 必须 mermaid
## 3. 分阶段详解        ← 每步：做什么 / file:line / 为什么这样设计
## 4. 关键数据结构 / 线程模型
## 5. 排查手段
## 6. 与其他流程的衔接  ← 逐一呼应 front-matter 的每个 handoff
## 7. 锚点表            ← | 符号 | 文件:行号 | 作用 |
```

**深度：正文 400–600 行**（详细版，不限上限）。

---

## 五、绝对纪律

1. **每条结论必须带 `file:line`**，路径相对 `/home/edwin/AOSP/aosp`
2. **锚点表每一行必须有 `:行号`**（无行号的行会被校验器丢弃）
3. **禁止编造行号**：总控用脚本逐条校验
4. **禁止整文件读长文件**：先 grep 定位，再 read ±60 行
   - `TvInputManagerService.java` 4697 行
   - `TunerResourceManagerService.java` 2373 行
   - `CompanionDeviceManager.java`
   - OpenThread 的 `src/core/` 227 个 cpp
5. **不改源码**，只写自己那一份文档
6. **不编译、不烧录、不连设备**
7. **查不到写进 open_questions**，不要用「通常」蒙混
8. **明确标注闭源边界**：Matter、GMS、vendor HAL 实现都不在本树

---

## 六、产出位置

```
/home/edwin/AOSP/aosp/AOSP_Learn/docs/flow/
├── _contract-tv.md              ← 本文件
├── 08-tv-input-framework.md     ← TIF-01
├── 09-tv-tuner-resource.md      ← TIF-02
├── 10-tv-playback-hdmi.md       ← TIF-03
├── 11-ble-connectivity.md       ← CONN-BLE
├── 12-thread-openthread.md      ← CONN-THREAD
└── 13-uwb-ranging.md            ← CONN-UWB
```

---

## 七、已核实的关键入口（供各 Agent 直接用）

### TIF-01

| 符号 | 位置 |
| --- | --- |
| `TvInputManagerService` | `frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java` |
| `createSession` | `.../TvInputManagerService.java:1570` |
| `SessionState` | `.../TvInputManagerService.java:3399` |
| `SessionCallback` | `.../TvInputManagerService.java:3789` |
| `updateTvInputInfoLocked` | `.../TvInputManagerService.java:1079` |
| `registerCallback` | `.../TvInputManagerService.java:1422` |
| `TvProvider` | [`packages/providers/TvProvider/src/com/android/providers/tv/TvProvider.java:88`](../../../../../AOSP/aosp/packages/providers/TvProvider/src/com/android/providers/tv/TvProvider.java#L88) |

### TIF-02

| 符号 | 位置 |
| --- | --- |
| `TunerResourceManagerService` | `.../tunerresourcemanager/TunerResourceManagerService.java` |
| `requestFrontend` | `.../TunerResourceManagerService.java:286` |
| `requestDemux` | `.../TunerResourceManagerService.java:372` |
| `requestLnb` | `.../TunerResourceManagerService.java:438` |
| `UseCasePriorityHints` | `.../tunerresourcemanager/UseCasePriorityHints.java` |
| 优先级常量表 | `.../UseCasePriorityHints.java:103-107` |
| `ClientProfile` | `.../tunerresourcemanager/ClientProfile.java` |
| `FrontendResource` | `.../tunerresourcemanager/FrontendResource.java` |

### TIF-03

| 符号 | 位置 |
| --- | --- |
| `TunerService.cpp` | `frameworks/av/services/tuner/TunerService.cpp` |
| `TvInputHardwareManager` | `.../server/tv/TvInputHardwareManager.java` |
| `TvInputHal` | `.../server/tv/TvInputHal.java` |
| `UinputBridge` | `.../server/tv/UinputBridge.java` |
| HDMI 服务 | `frameworks/base/services/core/java/com/android/server/hdmi/`（79 文件） |
| `HdmiControlService` | `.../hdmi/HdmiControlService.java` |
| Tuner HAL | `hardware/interfaces/tv/tuner/1.0/` + `1.1/` |
| CEC HAL | `hardware/interfaces/tv/cec/1.0/` + `1.1/` |

### CONN-BLE

| 符号 | 位置 |
| --- | --- |
| Bluetooth 模块 | `packages/modules/Bluetooth/` |
| `CompanionDeviceManager` | [`frameworks/base/core/java/android/companion/CompanionDeviceManager.java:98`](../../../../../AOSP/aosp/frameworks/base/core/java/android/companion/CompanionDeviceManager.java#L98) |
| Companion 类集 | `frameworks/base/core/java/android/companion/`（14 类） |

### CONN-THREAD

| 符号 | 位置 |
| --- | --- |
| OpenThread 根 | `external/openthread/` |
| `src/core/meshcop/` | 入网（Commissioner/Joiner） |
| `src/core/meshcop/commissioner.cpp` | Commissioner 实现 |
| `src/core/meshcop/joiner.cpp` | Joiner 实现 |
| `src/core/meshcop/border_agent.cpp` | Border Agent |
| `src/core/net/` | IPv6 适配 |
| `src/core/mac/` | MAC 层 |
| `src/core/radio/` | 802.15.4 radio |

### CONN-UWB

| 符号 | 位置 |
| --- | --- |
| UWB 模块 | `packages/modules/Uwb/` |
| `UwbService` | `packages/modules/Uwb/service/java/com/android/server/uwb/UwbService.java` |
| `UwbManager` | [`packages/modules/Uwb/framework/java/android/uwb/UwbManager.java:98`](../../../../../AOSP/aosp/packages/modules/Uwb/framework/java/android/uwb/UwbManager.java#L98) |
| `UwbServiceCore` | `packages/modules/Uwb/indev_uwb_adaptation/java/com/android/server/uwb/indev/UwbServiceCore.java` |
| UWB HAL | `hardware/interfaces/uwb/aidl/android/hardware/uwb/` |
| `IUwb.aidl` | `hardware/interfaces/uwb/aidl/android/hardware/uwb/IUwb.aidl` |
