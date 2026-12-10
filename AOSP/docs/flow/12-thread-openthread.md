---
doc_id: CONN-THREAD
title: OpenThread 协议栈与 Thread 入网流程
owner: conn-thread
status: done
confidence: high
scope_in:
  - "OpenThread 的 Instance 单例与 InstanceLocator/Get<T> 组织方式"
  - "MLE 协议与 Router / REED / End Device 角色切换（含 Leader 选举与 Address Solicit）"
  - "入网（Commissioning）三阶段：Discover（Beacon/MLE Discovery）→ DTLS+PSKd 握手 → Joiner Entrust 下发票据"
  - "Active / Pending Operational Dataset 的数据结构与分发（MGMT_ACTIVE_SET / MGMT_PENDING_SET / Delay Timer）"
  - "Mesh 路由表建立与下一跳选择（Route TLV、path cost、REED 升级/降级）"
  - "Border Router 的 IPv6 接入：RoutingManager、OMR/on-link 前缀、RA/RS、NAT64"
  - "802.15.4 MAC 与 radio 抽象的边界（哪些在软件、哪些靠 otPlatRadio）"
  - "OpenThread 在本树的实际集成形态、CLI 与 diags 调试手段"
scope_out:
  - "GMS / vendor 闭源模块中的上层业务（本树不可见，见 §6.1 的边界说明）"
  - "Matter 应用层协议（不在本树）"
  - "RCP 固件内部实现（vendor 二进制，只到 spinel 帧边界）"
  - "Thread 认证测试用例（tests/ 目录，本文未展开）"

entry_anchor: "Instance::Instance @ external/openthread/src/core/instance/instance.cpp:75"
exit_anchor:  "RoutingManager::SendRouterAdvertisement @ external/openthread/src/core/border_router/routing_manager.cpp:569"

handoff:
  - peer: FLOW-04
    direction: in
    anchor_id: "H-FLOW04-TO-CONN"
    from: "Binder 机制就绪，system_server 可跨进程调 HAL / 系统服务"
    to:   "ThreadNetworkControllerService 经 IOtDaemon AIDL 调 ot-daemon，ot-daemon 再经 IThreadChip HAL 取 spinel 帧"
  - peer: CONN-BLE
    direction: in
    anchor_id: "H-CONN-PAIRING"
    from: "BLE 完成设备发现与初步配对，拿到 Thread 凭据（Dataset TLVs）与 PSKd"
    to:   "凭据交给 ot-daemon 走 otDatasetSetActiveTlvs + otThreadSetEnabled，或经 TCAT-over-BLE 反向把凭据灌给 Joiner"
  - peer: CONN-UWB
    direction: out
    anchor_id: "H-CONN-TO-SMARTHOME"
    from: "Thread 网络就绪（本机 attached，OMR 前缀已下发），IPv6 可达"
    to:   "上层智能家居应用（Matter，不在本树）在 Thread mesh 上做设备发现与控制"

open_questions:
  - "本树里 `packages/modules/ThreadNetwork/` 确为 8 文件空壳（README 明写已迁至 `packages/modules/Connectivity/thread`），但**真实实现并不在 GMS 闭源模块里**——`packages/modules/Connectivity/thread/` 有 103 个文件、含完整 ThreadNetworkService（1338 行）与 ot-daemon 的 AIDL 服务端。任务书的前提「真正管理在 GMS 闭源模块」与本树证据不符，已在 §6.1 如实记录；GMS 是否另有叠加层本文无法证实。"
  - "`ot-daemon` 的 SELinux 域 `u:r:ot_daemon:s0` 与 `thread_network` 用户/组的策略定义在 device/ 或 system/sepolicy（本树 device 目录未逐条核对），本文只到 .rc 声明。"
  - "Android 侧未定义 `OPENTHREAD_CONFIG_NAT64_TRANSLATOR_ENABLE` / `NAT64_BORDER_ROUTING_ENABLE`（`src/android/openthread-core-android-config.h` 中无此两项，config 默认值为 0），故 NAT64 编译期未启用；只在 `--enable-nat64` 的通用 POSIX 构建里生效。已在 §3.8 标注。"
  - "`OPENTHREAD_CONFIG_BLE_TCAT_ENABLE` 默认 0 且 Android config 未开启，故 `Ble::BleSecure` 在 Android 产物中是死代码；BLE 传递凭据的实际通路在上层（system_server/NsdManager 之外的 GMS 或配网 App），本文只能给出 §6.2 的两条可能衔接点。"
  - "Joiner Router 的 DTLS 中继依赖 KEK（`KeyManager::ExtractKek`），而 KEK 由 Commissioner 经 RelayTx 下发；首次入网时 KEK 的初始来源（PSKc 派生细节）本文只追到 `SetKek`，未展开 mbedtls ECJPAKE 内部。"
---

## 1. 一句话总览

OpenThread 是一个**单进程、单 `Instance`、全静态组合**的 Thread 协议栈：所有模块（Mle / Mac / MeshForwarder / MeshCoP / BorderRouter…）都是 `Instance` 的**成员变量**，靠 `InstanceLocator` + `Get<T>()` 在任意模块里拿到任意其他模块的引用，没有 IoC 容器、没有虚函数分发、没有独立线程——全部跑在调用方给的**一个 mainloop 线程**上，用 tasklet + timer 做协作式调度。

Thread 入网（Commissioning）的本质是一条**三段式带外信任链**：

1. **发现**：Joiner 用 IEEE 802.15.4 主动扫描（Beacon Request）→ MLE Discovery Request/Response，从 Steering Data（Bloom filter）判断"这个网络收不收我"。
2. **鉴权**：Joiner 与 Commissioner 之间建 **DTLS（ECJPAKE + PSKd）** 会话，DTLS 报文被 Joiner Router 用 CoAP `c/rx` / `c/tx` **透明中继**穿过 mesh。
3. **发票据**：Commissioner 通过 Joiner Router 用 `c/je`（Joiner Entrust）把 **Network Key / PSKc / Mesh-Local Prefix / Channel** 等 Active Dataset TLV 一次性交给 Joiner，Joiner 落盘后自行 attach。

三者定位清晰：**Joiner 是待入网设备、Joiner Router 是 mesh 内的"邮差"、Commissioner 是持有 PSKc 的授权方**。PSKd（设备上的贴纸码）只用于 Joiner↔Commissioner 的 DTLS 鉴权，**Network Key 绝不出现在空口明文里**——它只在这条 DTLS 隧道内传输，且由 Joiner Router 用 KEK 做 MAC 层加密转发。

---

## 2. 时序图

### 2.1 完整入网：Joiner / Joiner Router / Commissioner 三方

![12-thread-openthread 流程图 1](./images/12-thread-openthread-fig1.png)

<details>
<summary>mermaid 源码（点击展开，手机端可不看）</summary>

```mermaid
sequenceDiagram
    autonumber
    participant J as Joiner<br/>(待入网设备)
    participant JR as Joiner Router<br/>(mesh 内 FTD)
    participant L as Leader<br/>(mesh 内)
    participant BA as Border Agent<br/>(FTD, 有 PSKc)
    participant C as Commissioner<br/>(外部/FTD)

    Note over J: otJoinerStart(pskd)<br/>joiner.cpp:124
    J->>J: GenerateRandom ExtAddr<br/>joiner.cpp:143
    J->>J: SecureAgent.Start(kJoinerUdpPort) + SetPsk(pskd)<br/>joiner.cpp:147-148
    J->>J: ComputeJoinerId → SteeringData::CalculateHashBitIndexes<br/>joiner.cpp:157-164

    rect rgb(235,245,255)
    Note over J,JR: 阶段一：发现（Discover）
    J->>JR: 802.15.4 Beacon Request（MAC 主动扫描）<br/>mac.cpp:290 PerformActiveScan
    JR-->>J: Beacon
    J->>JR: MLE Discovery Request（Joiner flag=1）<br/>discover_scanner.cpp:61
    JR-->>J: MLE Discovery Response<br/>含 SteeringDataTlv + JoinerUdpPortTlv<br/>mle_router.cpp:2751
    J->>J: SteeringData 过滤 + CalculatePriority(RSSI)<br/>joiner.cpp:225 / 277
    end

    rect rgb(240,255,240)
    Note over J,BA: 阶段二：DTLS 握手（PSKd 鉴权）
    J->>JR: UDP(kJoinerUdpPort=1000) DTLS ClientHello<br/>joiner.cpp:362 Connect
    JR->>BA: CoAP c/rx (kUriRelayRx)<br/>携带 JoinerIid + JoinerUdpPort + DTLS 字节<br/>joiner_router.cpp:134
    BA->>C: SecureAgent 转发 c/rx
    C-->>BA: DTLS ServerHello...（ECJPAKE, AES-128-CCM-8）<br/>secure_transport.cpp:525 SetPsk
    BA-->>JR: CoAP c/tx (kUriRelayTx)<br/>border_agent.cpp:487
    JR-->>J: UDP 解封装回 DTLS 字节<br/>joiner_router.cpp:168
    Note over J,C: 双方用 PSKd 完成 ECJPAKE，DTLS 建立
    end

    rect rgb(255,245,235)
    Note over J,C: 阶段三：Joiner Finalize + Entrust
    J->>C: CoAP c/jf (kUriJoinerFinalize) over DTLS<br/>含 ProvisioningUrl / VendorName 等<br/>joiner.cpp:466
    C->>C: 校验 ProvisioningUrl<br/>commissioner.cpp:993
    C-->>J: 2.04 Changed + StateTlv(Accept)<br/>commissioner.cpp:1036
    J->>J: state → kStateEntrust<br/>joiner.cpp:511

    C->>BA: c/tx 附带 JoinerRouterKekTlv<br/>commissioner.cpp:1083 SendRelayTransmit
    BA->>JR: c/tx 到 JoinerRouterRloc
    JR->>JR: DelaySendingJoinerEntrust(kek)<br/>joiner_router.cpp:211
    JR->>JR: KeyManager.SetKek(kek) + 组 c/je<br/>joiner_router.cpp:291 PrepareJoinerEntrustMessage
    JR->>J: CoAP c/je (kUriJoinerEntrust)<br/>含 NetworkKey/MeshLocalPrefix/ExtPanId/<br/>NetworkName/ActiveTimestamp/ChannelMask/PSKc/SecurityPolicy<br/>+ NetworkKeySequence
    Note over JR,J: 该帧用 KEK 做 MAC 层加密（kNoLinkSecurity=off）
    J->>J: Tlv::Find<NetworkKeyTlv> → ActiveDatasetManager.Save<br/>joiner.cpp:519
    J-->>JR: 2.04 Changed（c/je 响应）<br/>joiner.cpp:549
    J->>J: 延时后 GenerateRandom ExtAddr（等 DTLS 收尾）<br/>joiner.cpp:572 HandleTimer

    Note over J: 状态 kStateJoined → Finish(OT_ERROR_NONE)<br/>joiner.cpp:201
    J->>JR: MLE Parent Request（正式 attach，见 §3.6）
    JR-->>J: Parent Response → Child ID Response
    Note over J: 成为 Child，入网完成
    end
```

</details>

角色状态机见 §4.2；本节只画入网时序。

---

## 3. 分阶段详解

### 3.1 架构：`Instance` 是一切的所有者

`Instance` 不是抽象接口，而是**巨型组合根**——100+ 个模块全是它的成员变量，构造函数严格按依赖顺序初始化（[`instance.cpp:75`](../../../../../AOSP/aosp/external/openthread/src/core/instance/instance.cpp#L75)）：

- `mTaskletScheduler` / `mTimerMilliScheduler` 最先，其他对象构造期就要用（[`instance.cpp:70-74`](../../../../../AOSP/aosp/external/openthread/src/core/instance/instance.cpp#L70-L74)）
- `mRadio` 在 `SubMac`/`Mac` 之前——后者构造期就调 radio（[`instance.cpp:80`](../../../../../AOSP/aosp/external/openthread/src/core/instance/instance.cpp#L80)，注释见 [`instance.hpp:472-474`](../../../../../AOSP/aosp/external/openthread/src/core/instance/instance.hpp#L472-L474)）
- `mNotifier` / `mSettings` / `mMessagePool` 在业务模块之前（[`instance.cpp:85-89`](../../../../../AOSP/aosp/external/openthread/src/core/instance/instance.cpp#L85-L89)）

模块间**零硬编码依赖**，靠 `InstanceLocator`（[`common/locator.hpp:104`](../../../../../AOSP/aosp/external/openthread/src/core/common/locator.hpp#L104)，CRTP）打通：`Get<Type>()`（[`locator.hpp:88`](../../../../../AOSP/aosp/external/openthread/src/core/common/locator.hpp#L88)）经 [`locator_getters.hpp:48`](../../../../../AOSP/aosp/external/openthread/src/core/common/locator_getters.hpp#L48) 转发到 `Instance::Get<Type>()`，后者在 [`instance.hpp:719`](../../../../../AOSP/aosp/external/openthread/src/core/instance/instance.hpp#L719) 起逐类型特化。

| 类型 | 返回 | 位置 |
| --- | --- | --- |
| `Radio` | `mRadio` | [`instance.hpp:721`](../../../../../AOSP/aosp/external/openthread/src/core/instance/instance.hpp#L721) |
| `Mle::Mle` | `mMleRouter`（基类引用） | [`instance.hpp:749`](../../../../../AOSP/aosp/external/openthread/src/core/instance/instance.hpp#L749) |
| `Mac::Mac` | `mMac` | [`instance.hpp:772`](../../../../../AOSP/aosp/external/openthread/src/core/instance/instance.hpp#L772) |
| `Mac::SubMac` | `mMac.mLinks.mSubMac`（**嵌套两层**） | [`instance.hpp:774`](../../../../../AOSP/aosp/external/openthread/src/core/instance/instance.hpp#L774) |
| `RouterTable` | `mMleRouter.mRouterTable`（**嵌套两层**） | [`instance.hpp:762`](../../../../../AOSP/aosp/external/openthread/src/core/instance/instance.hpp#L762) |

`RouterTable`/`ChildTable`/`NeighborTable` **不是** `Instance` 直接成员而是 `mMleRouter` 的内部成员，靠特化暴露——这解释了为什么 MLE 是路由表的真正主人。

`Instance::AfterInit()`（[`instance.cpp:369`](../../../../../AOSP/aosp/external/openthread/src/core/instance/instance.cpp#L369)）只做三件事：`Settings.Init()` 恢复持久化、`MleRouter.Restore()` 恢复角色与数据集、TREL 后初始化。**不 Start 任何模块**——各模块由 `otIp6SetEnabled`/`otThreadSetEnabled` 按需拉起，这是 OpenThread "按需启停"的核心。

### 3.2 发现阶段：从 Beacon 到 Steering Data 过滤

`Joiner::Start()`（[`meshcop/joiner.cpp:124`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/joiner.cpp#L124)）做四件事：

1. **换身份**：`GenerateRandom()` + `SetExtAddress()`（[`joiner.cpp:143-144`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/joiner.cpp#L143-L144)）。必须用随机 MAC，否则被邻居表/地址缓存认出，破坏"新设备"语义。
2. **起 DTLS**：`SecureAgent.Start(kJoinerUdpPort)` 后立刻 `SetPsk(joinerPskd)`（[`joiner.cpp:147-148`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/joiner.cpp#L147-L148)）。端口默认 1000（[`config/misc.h:242`](../../../../../AOSP/aosp/external/openthread/src/core/config/misc.h#L242)）。
3. **算 Bloom 索引**：`SteeringData::CalculateHashBitIndexes(mId, ...)`（[`joiner.cpp:161`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/joiner.cpp#L161)），`mId = ComputeJoinerId(EUI64)`（[`meshcop.cpp:292`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/meshcop.cpp#L292)）——**Joiner ID = SHA256(EUI64) 前 8 字节**（[`meshcop.cpp:294-302`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/meshcop.cpp#L294-L302)），并把首字节的本地管理位置 1（`SetLocal(true)`，[`mac_types.hpp:188`](../../../../../AOSP/aosp/external/openthread/src/core/mac/mac_types.hpp#L188)）。
4. **发起扫描**：`DiscoverScanner::Discover(..., aJoiner=true, aEnableFiltering=true, ...)`（[`joiner.cpp:166-168`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/joiner.cpp#L166-L168)）。

`DiscoverScanner::Discover()`（[`thread/discover_scanner.cpp:61`](../../../../../AOSP/aosp/external/openthread/src/core/thread/discover_scanner.cpp#L61)）组装 **MLE Discovery Request**：外层 MLE 消息（`kCommandDiscoveryRequest`）+ 内层 `DiscoveryRequestTlv`（带 Joiner 标志）。发往 `LinkLocalAllRoutersMulticast`；本地 PAN ID 未定时临时 `GenerateRandomPanId()`（[`discover_scanner.cpp:136-142`](../../../../../AOSP/aosp/external/openthread/src/core/thread/discover_scanner.cpp#L136-L142)），因为 Beacon Request 源 PAN 不能是 0xFFFF。

**关键分支在响应侧**——`MleRouter::HandleDiscoveryRequest()`（[`thread/mle_router.cpp:2675`](../../../../../AOSP/aosp/external/openthread/src/core/thread/mle_router.cpp#L2675)）第一句就是 `// only Routers and REEDs respond` 加 `VerifyOrExit(IsRouterEligible(), ...)`。**只有 Router 和 REED 回 Discovery Response**，Child 一律沉默。这是 "REED 是潜在路由" 的直接体现：REED 虽当前是 Child 角色，但 `mRouterEligible == true`（[`mle_router.hpp:736`](../../../../../AOSP/aosp/external/openthread/src/core/thread/mle_router.hpp#L736)），承担"回应发现 + 可升级"双重职责。

响应（[`mle_router.cpp:2751`](../../../../../AOSP/aosp/external/openthread/src/core/thread/mle_router.cpp#L2751) 起）塞三样关键 TLV：`CommissionerUdpPortTlv`（仅当 `mNativeCommissioningEnabled`）、`SteeringDataTlv`（`:2812`）、`JoinerUdpPortTlv`（`:2813`）。

Joiner 走 `HandleDiscoverResult()`（[`joiner.cpp:260`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/joiner.cpp#L260)），用 `SteeringData` 做 Bloom filter 过滤，`CalculatePriority()`（[`joiner.cpp:225`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/joiner.cpp#L225)）给权重：

```
exact match（明确列了我）: 256 + clamp(RSSI,-127,-1) → 129..255
allow-any（全 1）:        128 + clamp(RSSI,-127,-1) → 1..127
0 = 空槽
```

**"被点名"永远优于"谁都收"**，同档内才比信号。结果按优先级插入有序数组 `mJoinerRouters[]`（[`joiner.cpp:295-311`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/joiner.cpp#L295-L311)，`memmove` 腾位）。`TryNextJoinerRouter()`（[`joiner.cpp:323`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/joiner.cpp#L323)）依次重试——入网鲁棒性第一道保险。

### 3.3 Joiner Router：纯中继，但承担加密

`JoinerRouter` 只存在于 FTD（[`instance.hpp:571-573`](../../../../../AOSP/aosp/external/openthread/src/core/instance/instance.hpp#L571-L573)）。启停由 **Network Data 变化**驱动：

```cpp
// joiner_router.cpp:66
if (aEvents.Contains(kEventThreadNetdataChanged)) { Start(); }
```

`Start()`（[`joiner_router.cpp:74`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/joiner_router.cpp#L74)）判 `IsJoiningAllowed()`：允许则 `Open()+Bind(port)+AddUnsecurePort(port)`，否则关闭并**移除免检端口**。**这个 JoiningAllowed 就是入网总闸**，由 Commissioner 写入 Network Data 的 Commissioning Data。

`GetJoinerUdpPort()`（[`joiner_router.cpp:103`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/joiner_router.cpp#L103)）三级回退：本地配置 > Network Data 的 `FindJoinerUdpPort()` > 默认 1000。端口从 Network Data 读，故全 mesh 天然一致。

**上行**（[`joiner_router.cpp:134`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/joiner_router.cpp#L134)）：`FindBorderAgentRloc()` 定目标 → `NewPriorityNonConfirmablePostMessage(kUriRelayRx)` → 依次 append `JoinerUdpPortTlv`(peer port) / `JoinerIidTlv`(peer addr IID) / `JoinerRouterLocatorTlv`(本机 RLOC16) → **整段 DTLS 报文塞进 `ExtendedTlv::kJoinerDtlsEncapsulation`**。

**下行**（[`joiner_router.cpp:168`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/joiner_router.cpp#L168)）：取出 port/IID/DTLS 字节，`SetToLinkLocalAddress(joinerIid)` ——**用 IID 拼 link-local 地址**（Joiner 还没入网），`mSocket.SendTo()`；若带 `JoinerRouterKekTlv` 则 `DelaySendingJoinerEntrust()`（[`joiner_router.cpp:211`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/joiner_router.cpp#L211)）。

**为什么延时？** Entrust 必须等 DTLS Finalize 响应先送达。`kJoinerEntrustTxDelay = 50ms`（[`joiner_router.hpp:89`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/joiner_router.hpp#L89)），存进 `mDelayedJoinEnts` 由 `mTimer` 到点发。这是**协议层时序依赖**：早发会让 Joiner 在 `kStateConnected` 收到 `c/je` 而被 `VerifyOrExit(mState == kStateEntrust)` 丢弃（[`joiner.cpp:524`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/joiner.cpp#L524)）。

组报文的是 `PrepareJoinerEntrustMessage()`（[`joiner_router.cpp:291`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/joiner_router.cpp#L291)），TLV 清单硬编码为 `kNetworkKey, kMeshLocalPrefix, kExtendedPanId, kNetworkName, kActiveTimestamp, kChannelMask, kPskc, kSecurityPolicy` + `NetworkKeySequenceTlv`。即 **JR 从自己的 Active Dataset 挑这 8 个 TLV 原样转发**——不是生成凭据只是搬运，权威在 Commissioner/Leader 侧。

### 3.4 Commissioner：Petition 才拿到上岗证

`Commissioner::Start()`（[`meshcop/commissioner.cpp:278`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/commissioner.cpp#L278)）前置两个条件：`IsAttached()` 且 `mState == kStateDisabled`。然后做一件易忽略的事——**先停 Border Agent**：

```cpp
#if OPENTHREAD_CONFIG_BORDER_AGENT_ENABLE
    Get<BorderAgent>().Stop();          // commissioner.cpp:288
#endif
Get<Tmf::SecureAgent>().Start(SendRelayTransmit, this);
```

**Border Agent 与本地 Commissioner 抢同一 DTLS 监听端口，互斥**。同一节点要么当"被接入的网关"，要么当"主动授权的 Commissioner"。`Stop()`（[`commissioner.cpp:311`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/commissioner.cpp#L311)）反过来再 `BorderAgent.Start()`。

`SendPetition()`（[`commissioner.cpp:752`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/commissioner.cpp#L752)）向 **Leader ALOC**（`SetSockAddrToRlocPeerAddrToLeaderAloc()`）发 `c/lp` + `CommissionerIdTlv`。`Leader::SendPetitionResponse()`（[`meshcop_leader.cpp:100`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/meshcop_leader.cpp#L100)）回 `StateTlv` + `CommissionerSessionIdTlv`。

成功后（[`commissioner.cpp:785`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/commissioner.cpp#L785) 起）三步：`GetCommissionerAloc(...)` 算出 ALOC → `Get<ThreadNetif>().AddUnicastAddress(mCommissionerAloc)` 挂上 → `SetState(kStateActive)` 并按 `kKeepAliveTimeout/2` 起半周期保活。**ALOC 由 session id 算出**（`kAloc16CommissionerStart..End`，[`mle_types.hpp:126-127`](../../../../../AOSP/aosp/external/openthread/src/core/thread/mle_types.hpp#L126-L127)），外部只要知道 session id 就能寻址——Thread "逻辑地址而非物理地址"的典型。

`AddJoiner()`（[`commissioner.cpp:421`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/commissioner.cpp#L421)）把待授权设备（EUI64/Discerner/Any）加入 `mJoiners[]`，`SendCommissionerSet()` → `ComputeBloomFilter()`（[`commissioner.cpp:361`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/commissioner.cpp#L361)）算 Steering Data，经 `c/cs` 写入 Leader 的 Network Data。**这就是 §3.2 里 Joiner 看到的 Bloom filter 的来源**——闭环。

`HandleTmf<kUriJoinerFinalize>()`（[`commissioner.cpp:993`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/commissioner.cpp#L993)）只比对 `ProvisioningUrlTlv`，不匹配则 `kReject`。**PSKd 不在这里校验**——它在 DTLS/ECJPAKE 阶段隐式验证，Finalize 只是业务层确认。

### 3.5 凭据传输：三层保护叠加

Network Key 的传输路径有**三重独立保护**：

| 层 | 机制 | 位置 |
| --- | --- | --- |
| DTLS 隧道 | ECJPAKE + AES-128-CCM-8，PSKd 作共享密钥 | [`secure_transport.cpp:525-534`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/secure_transport.cpp#L525-L534)（`SetPsk` 设 `MBEDTLS_TLS_ECJPAKE_WITH_AES_128_CCM_8`） |
| CoAP 中继 | `c/rx`/`c/tx` 只封装不解析，DTLS 字节原样穿透 | [`joiner_router.cpp:134`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/joiner_router.cpp#L134) / `:168` |
| MAC 层 | Entrust 帧用 **KEK** 加密（独立于 Network Key） | [`key_manager.cpp:471`](../../../../../AOSP/aosp/external/openthread/src/core/thread/key_manager.cpp#L471) `SetKek()`；[`joiner_router.cpp:255`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/joiner_router.cpp#L255) |

**KEK 是第三把钥匙**，由 Commissioner 在 `SendRelayTransmit()`（[`commissioner.cpp:1083`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/commissioner.cpp#L1083)）`ExtractKek(kek)` 取出，塞进 `JoinerRouterKekTlv` 随 `c/tx` 下发；JR 拿到后 `SetKek()` 加密即将发出的 Entrust 帧。完整链条：

```
PSKd（贴纸）──DTLS──> 保护 c/jf，证明"我知道这台设备的码"
PSKc（网络口令）──> 派生 KEK ──MAC──> 保护 c/je 帧本身
Network Key ──> 只存在于 c/je payload 内，双重包裹
```

**任何一层被破 Network Key 都不直接暴露**：破 DTLS 只见 KEK 密文，破 KEK 只见 DTLS 隧道内密文。这是 Thread 有意设计的纵深防御。

Joiner 落盘（[`joiner.cpp:519`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/joiner.cpp#L519)）：`Tlv::Find<NetworkKeyTlv>()` 取出 Network Key，Channel/PAN ID 则用 `Get<Mac::Mac>().GetPanChannel()`/`GetPanId()` 取**本地实际值**，最后 `Get<ActiveDatasetManager>().Save()`。Channel 和 PAN ID **不从报文读**——Joiner 已在这两项上与网络对齐，报文里的可能过期。

### 3.6 入网后：正式 attach（MLE 四步握手）

Entrust 完成后 Joiner 还在 `kStateJoined`，需走正常 attach。`HandleTimer()`（[`joiner.cpp:572`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/joiner.cpp#L572)）在 `kConfigExtAddressDelay` 后**再换一次随机 ExtAddr**（注释："Delay extended address configuration to allow DTLS wrap up"）。attach 状态机在 `Mle::HandleAttachTimer()`（[`thread/mle.cpp:1414`](../../../../../AOSP/aosp/external/openthread/src/core/thread/mle.cpp#L1414)）：

```
kAttachStateIdle → Start（记次数）→ ParentRequest（mle.cpp:1688）
  → Announce（全信道找网络，mle.cpp:2201）→ ChildIdRequest（mle.cpp:1765）→ Reattach() 回退
```

`DetermineParentRequestType()`（[`mle.cpp:1313`](../../../../../AOSP/aosp/external/openthread/src/core/thread/mle.cpp#L1313)）决定 Parent Request 发给谁（枚举 [`mle.hpp:908`](../../../../../AOSP/aosp/external/openthread/src/core/thread/mle.hpp#L908)）：`kToRouters` 先只问 Router，再 `kToRoutersAndReeds`（`kParentRequestReedTimeout=1250ms`，[`mle.hpp:759`](../../../../../AOSP/aosp/external/openthread/src/core/thread/mle.hpp#L759)）。首轮 6 次里 2 次只问 Router（[`mle.hpp:796-797`](../../../../../AOSP/aosp/external/openthread/src/core/thread/mle.hpp#L796-L797)），**优先挂 Router**（路径更短），失败才降级找 REED。

四步握手：`Parent Request`(multicast) → `Parent Response`（[`mle.cpp:3132`](../../../../../AOSP/aosp/external/openthread/src/core/thread/mle.cpp#L3132)）→ 选最优父发 `Child ID Request`(unicast) → 父向 Leader 申请地址回 `Child ID Response` → `HandleChildIdResponse()`（[`mle.cpp:3337`](../../../../../AOSP/aosp/external/openthread/src/core/thread/mle.cpp#L3337)）→ `SetStateChild(rloc16)`（[`mle.cpp:724`](../../../../../AOSP/aosp/external/openthread/src/core/thread/mle.cpp#L724)）。

`SetStateChild()` 里若本机是 FTD 会调 `HandleChildStart(mAttachMode)`（[`mle.cpp:741`](../../../../../AOSP/aosp/external/openthread/src/core/thread/mle.cpp#L741)），后者 `mRouterRoleTransition.StartTimeout()`（[`mle_router.cpp:325`](../../../../../AOSP/aosp/external/openthread/src/core/thread/mle_router.cpp#L325)）——**REED 从成为 Child 第一秒就开始倒计时准备升级**。

### 3.7 Dataset：Active / Pending 与 Delay Timer

结构是 `otOperationalDataset`（[`include/openthread/dataset.h:235`](../../../../../AOSP/aosp/external/openthread/include/openthread/dataset.h#L235)），12 字段 + `otOperationalDatasetComponents`（[`dataset.h:202`](../../../../../AOSP/aosp/external/openthread/include/openthread/dataset.h#L202)）。**标志位是关键**：每个字段可选，靠 12 个 `mIsXxxPresent` 表达存在性，TLV 编码只序列化 present 的字段。C++ 包装是 `MeshCoP::Dataset`（[`meshcop/dataset.hpp:56`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/dataset.hpp#L56)），`Dataset::Info` 继承前者、`Dataset::Components` 继承后者。

**Active vs Pending 的区别只在语义，结构上 Pending 多了 `mDelayTimer`**：`ActiveDatasetManager`（[`dataset_manager.hpp:372`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/dataset_manager.hpp#L372)）立即生效；`PendingDatasetManager`（[`dataset_manager.hpp:514`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/dataset_manager.hpp#L514)）带定时器（[`dataset_manager.cpp:665`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/dataset_manager.cpp#L665)），到点转正。

转正路径 `HandleDelayTimer()`（[`dataset_manager.cpp:764`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/dataset_manager.cpp#L764)）：`dataset.ConvertToActive()` → `Get<ActiveDatasetManager>().Save(dataset)` → `Clear()`。`StartDelayTimer()`（[`dataset_manager.cpp:739`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/dataset_manager.cpp#L739)）从 Dataset 读 `DelayTimerTlv`，用 `mDelayTimer.StartAt(dataset.GetUpdateTime(), delay)` 起算。

**为什么要 Pending？** 换 Network Key 是全网事件：立即生效会让还用旧 key 的节点瞬间失联。Pending 广播出去，全网在**同一绝对时刻**切换，`DelayTimerTlv` 就是那个约定时刻。[`dataset_manager_ftd.cpp:203-216`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/dataset_manager_ftd.cpp#L203-L216) 还有保护：影响 Network Key 时 `delayTimer` 不小于 `kDefaultDelayTimer` 且不小于 Leader 的 `GetDelayTimerMinimal()`。

分发用三个 CoAP URI（[`thread/uri_paths.hpp:52-57`](../../../../../AOSP/aosp/external/openthread/src/core/thread/uri_paths.hpp#L52-L57)）：

| URI | 路径 | 方向 | 处理点 |
| --- | --- | --- | --- |
| `kUriActiveSet` | `c/as` | 节点→Leader | `ActiveDatasetManager::HandleTmf` |
| `kUriPendingSet` | `c/ps` | 节点→Leader | `PendingDatasetManager::HandleTmf`（[`dataset_manager_ftd.cpp:412`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/dataset_manager_ftd.cpp#L412)） |
| `kUriDatasetChanged` | `c/dc` | Leader→全网 | `Leader::SendDatasetChanged`（[`meshcop_leader.cpp:198`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/meshcop_leader.cpp#L198)） |

节点改 Dataset 走 `SendSet()`（[`dataset_manager.cpp:243`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/dataset_manager.cpp#L243)）：先比时间戳，`Timestamp::Compare(...) < 0` 才发（即"本地比 Leader 新"），然后 `c/as` 或 `c/ps` 到 Leader ALOC。Leader 接受后经 `c/dc` 通知全网，各节点再 `SendGetRequest()`（[`dataset_manager.cpp:510`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/dataset_manager.cpp#L510)）拉全量。`Timestamp::Compare()` 规则是 **seconds 优先、ticks 次之、authoritative 位特殊处理**，保证全序，不因分区产生分歧。

持久化在 `DatasetLocal::Save()`（[`dataset_local.cpp:185`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/dataset_local.cpp#L185)）写 `Settings`（Android 路径 `/data/misc/apexdata/com.android.tethering/ot-daemon`）。若开 `PLATFORM_KEY_REFERENCES_ENABLE`，Network Key/PSKc 移进安全存储（[`dataset_local.cpp:247`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/dataset_local.cpp#L247) `MoveKeysToSecureStorage`）。

### 3.8 Mesh 路由：Route TLV 与 path cost

路由表是 `RouterTable`（[`thread/router_table.hpp:52`](../../../../../AOSP/aosp/external/openthread/src/core/thread/router_table.hpp#L52)），每项 `Router`（继承 `Neighbor`）带 `mNextHop` 与 `mCost`。**拓扑靠 MLE Advertisement 里的 Route TLV 传播**，核心算法在 `UpdateRoutes()`（[`router_table.cpp:564`](../../../../../AOSP/aosp/external/openthread/src/core/thread/router_table.cpp#L564)）：

```cpp
cost = aRouteTlv.GetRouteCost(index);
cost = (cost == 0) ? Mle::kMaxRouteCost : cost;    // 0 表示不可达
if ((nextHop == nullptr) || (nextHop == neighbor)) {
    if (cost + linkCostToNeighbor < kMaxRouteCost) router->SetNextHopAndCost(aNeighborId, cost);
} else {
    if (cost + linkCostToNeighbor < router->GetCost() + GetLinkCost(*nextHop))
        router->SetNextHopAndCost(aNeighborId, cost);
}
```

即**"经此邻居"vs"走现有下一跳"取小**。`kMaxRouteCost`：Thread 1.1 是 16、1.2+ 是 127（[`mle_types.hpp:88-90`](../../../../../AOSP/aosp/external/openthread/src/core/thread/mle_types.hpp#L88-L90)）。

**下一跳在发包时才最终决定**，`GetNextHopAndPathCost()`（[`router_table.cpp:404`](../../../../../AOSP/aosp/external/openthread/src/core/thread/router_table.cpp#L404)）分角色：

- **Child（MTD/睡眠端）**：非直连流量全交 parent，`aNextHopRloc16 = parent.GetRloc16()`，cost = `CostForLinkQuality(parent.GetLinkQualityIn())` + （目的非 parent 时）`router->GetCost()`。**End Device 完全不参与路由决策**。
- **Router/Leader**：直连代价 `GetLinkCost(*router)` vs 间接 `router->GetCost() + GetLinkCost(*nextHop)`，取小。
- **目标是 child**：`if (!IsActiveRouter(aDestRloc16)) aPathCost += kCostForLinkQuality3;` ——**假设 child 与其父间是最优链路（LQ3）**，因为 child 链路质量对远端不可知。

调用点在 `UpdateIp6RouteFtd()`（[`thread/mesh_forwarder_ftd.cpp:503`](../../../../../AOSP/aosp/external/openthread/src/core/thread/mesh_forwarder_ftd.cpp#L503)）末尾：
```cpp
mMeshSource = Get<Mac::Mac>().GetShortAddress();
mle.CheckReachability(mMeshDest, aIp6Header);
aMessage.SetMeshDest(mMeshDest);
mMacAddrs.mDestination.SetShort(mle.GetNextHop(mMeshDest));
if (mMacAddrs.mDestination.GetShort() != mMeshDest) {
    mMacAddrs.mSource.SetShort(mMeshSource);
    mAddMeshHeader = true;      // 目的非直连 → 加 Mesh Header
}
```
**下一跳 ≠ 最终目的时加 Mesh Header**，这是 Thread 的两跳寻址：MAC 只管一跳，IPv6 层靠 Mesh Header 的 `mMeshDest` 做多跳转发。

该函数还处理 ALOC 特殊寻址（[`mesh_forwarder_ftd.cpp:519-559`](../../../../../AOSP/aosp/external/openthread/src/core/thread/mesh_forwarder_ftd.cpp#L519-L559)）：`kAloc16Leader`→Leader RLOC；DHCP agent/service→`AnycastRouteLookup`；Commissioner→`FindBorderAgentRloc`；BBR→`GetServer16()`。**ALOC 是"按功能寻址"，mesh 负责解析成具体 RLOC**。

### 3.9 Border Router：把 Thread 接进 IPv6 世界

`RoutingManager`（[`border_router/routing_manager.hpp:81`](../../../../../AOSP/aosp/external/openthread/src/core/border_router/routing_manager.hpp#L81)）四态（`:111`）：`Uninitialized → Disabled → Stopped → Running`。启动条件 `EvaluateState()`（[`routing_manager.cpp:292`](../../../../../AOSP/aosp/external/openthread/src/core/border_router/routing_manager.cpp#L292)）：

```cpp
if (mIsEnabled && Get<Mle::MleRouter>().IsAttached() && mInfraIf.IsRunning()) Start();
else Stop();
```
**三条件缺一不可**：功能开关、已 attach、基础设施接口在跑。`Start()`（[`routing_manager.cpp:304`](../../../../../AOSP/aosp/external/openthread/src/core/border_router/routing_manager.cpp#L304)）拉起一整套子管理器：

| 子模块 | 职责 | 声明 |
| --- | --- | --- |
| `mOmrPrefixManager` | OMR（Off-Mesh Routable）前缀 | [`routing_manager.hpp:902`](../../../../../AOSP/aosp/external/openthread/src/core/border_router/routing_manager.hpp#L902) |
| `mOnLinkPrefixManager` | on-link 前缀（PIO） | `:937` |
| `mRioAdvertiser` | RIO 宣告 mesh 内前缀 | `:1002` |
| `mNat64PrefixManager` | NAT64 前缀 | `:1059` |
| `mRoutePublisher` | 路由发布进 Network Data | `:1104` |
| `mRsSender` | 发 RS | `:1179` |
| `mDiscoveredPrefixTable` | 收集基础设施侧 RA 前缀 | `:606` |

**前缀分发的核心是 `SendRouterAdvertisement()`（[`routing_manager.cpp:569`](../../../../../AOSP/aosp/external/openthread/src/core/border_router/routing_manager.cpp#L569)）**：往基础设施网络发标准 IPv6 RA，携带 `RaFlagsExtOption`（stub router flag，`:604`）、若干 `PrefixInfoOption`（本地 on-link + deprecated 旧前缀）、若干 `RouteInfoOption`（mesh 内 on-mesh 前缀即 OMR）。

反向：`HandleRouterAdvertisement()`（[`routing_manager.cpp:795`](../../../../../AOSP/aosp/external/openthread/src/core/border_router/routing_manager.cpp#L795)）解析基础设施侧 RA，把 PIO/RIO 收进 `mDiscoveredPrefixTable`，再经 `mRoutePublisher` 发布到 Thread Network Data。**Thread 设备因此知道"哪些前缀在 mesh 外、要发给 Border Router"**。

**NAT64 要特别澄清**：`Nat64::Translator`（[`net/nat64_translator.hpp:75`](../../../../../AOSP/aosp/external/openthread/src/core/net/nat64_translator.hpp#L75)）实现 `TranslateFromIp6()`（[`nat64_translator.cpp:114`](../../../../../AOSP/aosp/external/openthread/src/core/net/nat64_translator.cpp#L114)）与 `TranslateToIp6()`（`:201`），做 IPv6↔IPv4 头转换 + 地址映射池。但它**在 Android 构建里没启用**：`OPENTHREAD_CONFIG_NAT64_TRANSLATOR_ENABLE` 默认 0（[`config/nat64.h:55`](../../../../../AOSP/aosp/external/openthread/src/core/config/nat64.h#L55)）、`NAT64_BORDER_ROUTING_ENABLE` 默认 0（`:85`），而 `src/android/openthread-core-android-config.h` 两项都没定义。**结论：本树 Thread 栈不带 NAT64**，IPv4 互通靠上层（Connectivity 的 clatd/464xlat），不在 OpenThread 内。

### 3.10 MAC / radio 边界

分界是 `otPlatRadio*` 一组 C 函数（`include/openthread/platform/radio.h`）。`Radio` 是薄封装，`Transmit()`（[`radio/radio.cpp:101`](../../../../../AOSP/aosp/external/openthread/src/core/radio/radio.cpp#L101)）直接 `return otPlatRadioTransmit(...)`。

**软件侧**：MAC 帧构造/解析（`mac/mac_frame.cpp`）；CSMA/CA 退避 [`sub_mac.cpp:485`](../../../../../AOSP/aosp/external/openthread/src/core/mac/sub_mac.cpp#L485)（radio 报 `OT_RADIO_CAPS_CSMA_BACKOFF` 时下放，[`sub_mac.hpp:596`](../../../../../AOSP/aosp/external/openthread/src/core/mac/sub_mac.hpp#L596)）；重传计数 [`sub_mac.cpp:611`](../../../../../AOSP/aosp/external/openthread/src/core/mac/sub_mac.cpp#L611)（`OT_RADIO_CAPS_TRANSMIT_RETRIES` 时下放）；MAC 层加密 [`mac.cpp:849`](../../../../../AOSP/aosp/external/openthread/src/core/mac/mac.cpp#L849)（`OT_RADIO_CAPS_TRANSMIT_SEC` 时下放）；扫描调度 [`mac.cpp:183`](../../../../../AOSP/aosp/external/openthread/src/core/mac/mac.cpp#L183)/`:290`；6LoWPAN 压缩分片（`thread/lowpan.cpp`、[`mesh_forwarder.cpp:1425`](../../../../../AOSP/aosp/external/openthread/src/core/thread/mesh_forwarder.cpp#L1425)，全软件）；Mesh Header 路由（[`mesh_forwarder_ftd.cpp:503`](../../../../../AOSP/aosp/external/openthread/src/core/thread/mesh_forwarder_ftd.cpp#L503)，全软件）。

**硬件侧**（经 `otPlatRadio*`）：发射/接收 `otPlatRadioTransmit`/`Receive`；精确时间戳 `OT_RADIO_CAPS_TRANSMIT_TIMING` → `otPlatRadioGetNow`（[`radio_platform.cpp:239`](../../../../../AOSP/aosp/external/openthread/src/core/radio/radio_platform.cpp#L239)）；CSL（802.15.4e 低功耗）`OT_RADIO_CAPS_CSL` → `otPlatRadioReceiveAt`（`:315`）；源地址匹配表 `EnableSrcMatch`；FEM（外部 LNA/PA）`otPlatRadioGetFemLnaGain`（`:274`）；区域码 `otPlatRadioSetRegion`（`:299`）。

**Android 特殊之处**：`OT_POSIX_RCP_BUS_VENDOR` 模式下 radio 不在本进程，而在**另一芯片/协处理器**上，通过 **spinel 帧 over Binder HAL** 通信。`HalInterface`（[`src/android/thread_network_hal/hal_interface.hpp:57`](../../../../../AOSP/aosp/external/openthread/src/android/thread_network_hal/hal_interface.hpp#L57)）实现 `SpinelInterface`，`SendFrame()` 调 `mThreadChip->sendSpinelFrame()`（[`hal_interface.cpp:222`](../../../../../AOSP/aosp/external/openthread/src/android/thread_network_hal/hal_interface.cpp#L222)），接收靠 `IThreadChipCallback` 回调（`:237`）。**Android 上 MAC 以下全是远端**，`otPlatRadioTransmit` 实际是往 HAL 写一帧 spinel。

---

## 4. 关键数据结构 / 线程模型

### 4.1 线程模型：单线程 + tasklet + timer

OpenThread **没有自己的线程**。`Instance` 里只有两个调度器：`Tasklet::Scheduler`（[`instance.hpp:432`](../../../../../AOSP/aosp/external/openthread/src/core/instance/instance.hpp#L432)，延到下次主循环）与 `TimerMilli::Scheduler`（[`instance.hpp:433`](../../../../../AOSP/aosp/external/openthread/src/core/instance/instance.hpp#L433)，定时）。

tasklet 的语义是"**保证不在当前调用栈里执行**"，避免递归。典型如 `RouterTable::SignalTableChanged()`（[`router_table.cpp:873`](../../../../../AOSP/aosp/external/openthread/src/core/thread/router_table.cpp#L873)）先 `mChangedTask.Post()`，稍后 `HandleTableChanged()` 统一处理——防止遍历路由表时修改它。

timer 用 `TimerMilliIn<Owner, &Owner::Handler>` 模板绑定（`common/timer.hpp`），[`locator_getters.hpp:60`](../../../../../AOSP/aosp/external/openthread/src/core/common/locator_getters.hpp#L60) 靠 `aTimer.Get<Owner>()` 反查宿主。**这是全栈统一的"定时器→对象"胶水，不需要虚函数**。

Android 上主循环是 `src/posix/platform/mainloop.cpp`（epoll）。`ot-daemon` 是独立进程（`apex/ot-daemon.34rc`）：`-I thread-wpan --auto-attach=0 threadnetwork_hal://binder?none`，`disabled`+`oneshot`+`updatable`，由 system_server 经 AIDL 拉起。

### 4.2 角色状态机（Thread 核心）

`DeviceRole` 只有 **5 个值**（[`thread/mle_types.hpp:112`](../../../../../AOSP/aosp/external/openthread/src/core/thread/mle_types.hpp#L112)）：

```cpp
kRoleDisabled  = OT_DEVICE_ROLE_DISABLED
kRoleDetached  = OT_DEVICE_ROLE_DETACHED
kRoleChild     = OT_DEVICE_ROLE_CHILD
kRoleRouter    = OT_DEVICE_ROLE_ROUTER
kRoleLeader    = OT_DEVICE_ROLE_LEADER
```

**注意：REED 不是独立角色，而是 `kRoleChild` + `IsRouterEligible() == true` 的组合**。这是理解 Thread 角色的关键陷阱。

![12-thread-openthread 流程图 2](./images/12-thread-openthread-fig2.png)

<details>
<summary>mermaid 源码（点击展开，手机端可不看）</summary>

```mermaid
stateDiagram-v2
    [*] --> kRoleDisabled

    kRoleDisabled --> kRoleDetached: Mle：：Enable()<br/>mle.cpp：148
    kRoleDetached --> kRoleChild: Attach 成功<br/>SetStateChild() mle.cpp：724

    state "kRoleChild (End Device / 睡眠端)" as ChildED
    state "kRoleChild + routerEligible (REED)" as ChildREED

    kRoleChild --> ChildED: SetRouterEligible(false)<br/>mle_router.cpp：156
    kRoleChild --> ChildREED: SetRouterEligible(true)<br/>mle_router.cpp：156

    ChildREED --> kRoleRouter: ① routerTransition 超时<br/>② 活跃 Router < kRouterUpgradeThreshold(16)<br/>③ 有好链路邻居<br/>→ BecomeRouter() mle_router.cpp：218<br/>→ SendAddressSolicit() mle_router.cpp：3350
    kRoleRouter --> ChildREED: 活跃 Router > kRouterDowngradeThreshold(23)<br/>→ Attach(kDowngradeToReed) mle_router.cpp：1562

    kRoleRouter --> kRoleLeader: 分区无 Leader → BecomeLeader()<br/>mle_router.cpp：260
    kRoleLeader --> kRoleRouter: 收到更高 weight 的 Leader 通告
    kRoleLeader --> kRoleDetached: !IsRouterEligible()<br/>mle_router.cpp：1569

    kRoleChild --> kRoleDetached: 父失联 / Network ID 超时<br/>mle_router.cpp：1556
    kRoleRouter --> kRoleDetached: Leader 超时 → Attach(kSamePartition)
    kRoleDetached --> [*]: Mle：：Disable()<br/>mle.cpp：169
```

</details>

**升级判定在 `MleRouter::HandleTimeTick()`（[`mle_router.cpp:1497`](../../../../../AOSP/aosp/external/openthread/src/core/thread/mle_router.cpp#L1497)）**，每秒 tick：

```cpp
case kRoleChild:
    if (roleTransitionTimeoutExpired) {
        if (mRouterTable.GetActiveRouterCount() < mRouterUpgradeThreshold   // 16
            && HasNeighborWithGoodLinkQuality()) {
            IgnoreError(BecomeRouter(ThreadStatusTlv::kTooFewRouters));
        } else {
            InformPreviousChannel();      // 决定留下当 REED
        }
        if (!mAdvertiseTrickleTimer.IsRunning()) { SendAdvertisement(); ... }
    }
```

三条件**全部**满足才升级：倒计时到点、活跃 Router < 16、有好链路邻居（`HasNeighborWithGoodLinkQuality()` 要求 `linkMargin >= kLinkRequestMinMargin`，[`mle_router.cpp:1484`](../../../../../AOSP/aosp/external/openthread/src/core/thread/mle_router.cpp#L1484)）。阈值在 [`mle_router.hpp:590-591`](../../../../../AOSP/aosp/external/openthread/src/core/thread/mle_router.hpp#L590-L591)：`kRouterDowngradeThreshold = 23`、`kRouterUpgradeThreshold = 16`，**16~23 的宽区间是迟滞（hysteresis）**，防边界反复升降级致路由震荡。

**升级走 Address Solicit**（`BecomeRouter()` → `SendAddressSolicit()`，[`mle_router.cpp:3350`](../../../../../AOSP/aosp/external/openthread/src/core/thread/mle_router.cpp#L3350)）：
```cpp
message = Get<Tmf::Agent>().NewPriorityConfirmablePostMessage(kUriAddressSolicit);  // a/as
Tlv::Append<ThreadExtMacAddressTlv>(*message, Get<Mac::Mac>().GetExtAddress());
if (IsRouterIdValid(mPreviousRouterId))
    Tlv::Append<ThreadRloc16Tlv>(*message, Rloc16FromRouterId(mPreviousRouterId));  // 想复用旧 Router ID
Tlv::Append<ThreadStatusTlv>(*message, aStatus);                                   // 申请理由
messageInfo.SetSockAddrToRlocPeerAddrToLeaderRloc();
```
**它请求的是 16 位 RLOC 而非 64 位地址**。Router ID 只有 6 bit（`kMaxRouterId = 63`，[`mle_types.hpp:82`](../../../../../AOSP/aosp/external/openthread/src/core/thread/mle_types.hpp#L82)），故一个分区最多 64 个 Router——这就是数量要严格控制在 16~23 的原因。

`HandleAddressSolicitResponse()`（[`mle_router.cpp:3418`](../../../../../AOSP/aosp/external/openthread/src/core/thread/mle_router.cpp#L3418)）：失败则清 children、作废 Router ID（`:3440-3450`）；成功则 `SetStateRouter(...)` 并 `mRouterTable.ClearNeighbors()`——**注释明确说要清掉 REED 时期"以 parent 为唯一下一跳"的邻居表，因为那些邻居会拒绝这个新 Router**（`:3466-3473`）。

### 4.3 关键数据结构速查

| 结构 | 定义 | 作用 |
| --- | --- | --- |
| `otOperationalDataset` | [`include/openthread/dataset.h:235`](../../../../../AOSP/aosp/external/openthread/include/openthread/dataset.h#L235) | Network Key/Name/PSKc/Channel/PAN ID 等 12 字段 |
| `otOperationalDatasetComponents` | [`dataset.h:202`](../../../../../AOSP/aosp/external/openthread/include/openthread/dataset.h#L202) | 12 个 present 标志位 |
| `MeshCoP::Dataset` | [`meshcop/dataset.hpp:56`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/dataset.hpp#L56) | TLV 编解码包装，`kMaxSize=254` |
| `SteeringData` | [`meshcop/meshcop.hpp:242`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/meshcop.hpp#L242) | Bloom filter，`HashBitIndexes` 双 CRC16 索引 |
| `JoinerPskd` | [`meshcop/meshcop.hpp:65`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/meshcop.hpp#L65) | PSKd 校验（长度/字符集） |
| `DeviceRole` | [`thread/mle_types.hpp:112`](../../../../../AOSP/aosp/external/openthread/src/core/thread/mle_types.hpp#L112) | 5 值角色枚举 |
| `RouterTable` | [`thread/router_table.hpp:52`](../../../../../AOSP/aosp/external/openthread/src/core/thread/router_table.hpp#L52) | 路由表，含 `RouterIdMap` |
| `Mle::AttachState` | [`thread/mle.hpp:861`](../../../../../AOSP/aosp/external/openthread/src/core/thread/mle.hpp#L861) | attach 六态 |
| `Joiner::State` | [`meshcop/joiner.hpp:71`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/joiner.hpp#L71) | 入网六态 |
| `Commissioner::State` | [`meshcop/commissioner.hpp:76`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/commissioner.hpp#L76) | disabled / petition / active |
| `BorderAgent::State` | [`meshcop/border_agent.hpp:69`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/border_agent.hpp#L69) | stopped / started / active |
| `RoutingManager::State` | [`border_router/routing_manager.hpp:111`](../../../../../AOSP/aosp/external/openthread/src/core/border_router/routing_manager.hpp#L111) | 四态 |
| `Uri` | [`thread/uri_paths.hpp:47`](../../../../../AOSP/aosp/external/openthread/src/core/thread/uri_paths.hpp#L47) | 全部 CoAP 路径 |

**Joiner 六态**（[`joiner.hpp:71`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/joiner.hpp#L71)）：`Idle → Discover → Connect → Connected → Entrust → Joined`，推进者依次是 `Start()`、`Connect()`、`HandleSecureCoapClientConnect()`、`HandleJoinerFinalizeResponse()`、`SendJoinerEntrustResponse()`。**任何一步超时都走 `HandleTimer()` → `Finish(kErrorResponseTimeout)`，且 `Finish()` 用 switch 精确回收已用资源（DTLS、免检端口、timer）**（[`joiner.cpp:201-240`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/joiner.cpp#L201-L240)）。

---

## 5. 排查手段

### 5.1 CLI（`src/cli/`，22.8k 行）

`ot-ctl` 是客户端（`Android.bp:588`，只编译 `src/posix/client.cpp`），通过 unix socket 连 `ot-daemon`。命令按模块拆文件：

| 命令族 | 文件 | 关键命令 |
| --- | --- | --- |
| `joiner` | `cli_joiner.cpp` | `joiner start <pskd> [url]`（`:153`）、`joiner stop`、`joiner discerner` |
| `commissioner` | `cli_commissioner.cpp` | `commissioner start`、`commissioner joiner add`、`commissioner announce`（`:61`）、`commissioner energy`（`:101`） |
| `dataset` | `cli_dataset.cpp` | `dataset active -x`（hex TLV）、`dataset init`、`dataset commit` |
| `br` | `cli_br.cpp` | `br enable`、`br omrprefix`、`br onlinkprefix` |
| `bbr` | `cli_bbr.cpp` | Backbone Router 配置 |
| `netdata` | `cli_network_data.cpp` | `netdata show`（看 Commissioning Data / Steering Data） |
| `history` | `cli_history.cpp` | 最近事件环形缓冲（`OPENTHREAD_CONFIG_HISTORY_TRACKER_ENABLE`） |
| `diag` | [`cli.cpp:234`](../../../../../AOSP/aosp/external/openthread/src/cli/cli.cpp#L234) | 转发给 `FactoryDiags::Diags` |

**入网排障最短路径**：

```bash
ot-ctl netdata show              # ① Commissioning Data 有无 Steering Data（入网总闸）
ot-ctl commissioner joiner list  # ② Commissioner 侧 joiner 是否已登记（EUI64 或 *）
ot-ctl joiner start PSKD123      # ③ Joiner 侧发起
ot-ctl state                     #    反复看到 discover→connect→connected→entrust→joined
ot-ctl joiner id                 # ④ Joiner ID = SHA256(EUI64)[0:8]，对 Bloom filter
ot-ctl parent                    # ⑤ attach 后：父节点
ot-ctl router table              #    路由表
ot-ctl child table
```

### 5.2 diags（`src/core/diags/factory_diags.cpp`）

**RF 认证/产线专用，不是日常排障**。开关 `OPENTHREAD_CONFIG_DIAG_ENABLE`，Android 已开（`src/android/openthread-core-android-config.h` 注释"Enables diag commands for RF testing"）。支持的命令：

| 命令 | 函数（`factory_diags.cpp`） | 用途 |
| --- | --- | --- |
| `diag start` / `stop` | `ProcessStart()` `:159`/`:338`、`ProcessStop()` `:171`/`:394` | 把 radio 从协议栈抢过来独占 / 归还 |
| `diag channel` / `power` | `:90`/`:217`、`:107`/`:246` | 定频 / 定功率 |
| `diag send` / `repeat` | `ProcessSend()` `:313`、`ProcessRepeat()` `:274` | 定长连续发 / 带间隔循环发 |
| `diag stats` / `echo` | `:366`、`:123` | 收发包计数+RSSI / 回环校验 |
| `diag cw` / `radio` | `ProcessContinuousWave()` `:557`、`:435` | 连续波测试 / radio 状态 |

**进入 diag 模式后协议栈停止工作**（`diag start` 会 disable MAC），所以**不能和正常入网同时用**。这是产线校准和认证测试专用通道。

### 5.3 其他手段

- **`history`**：`Utils::HistoryTracker`（`utils/history_tracker.cpp`）保留最近 N 条事件（角色变化、RX/TX、netdata 变更），**入网失败第一时间该看这个**；**`bufferinfo`**（`instance.hpp`）看 message buffer 水位，耗尽（`kErrorNoBufs`）是入网失败常见原因。
- **`counters`** 给 MLE/MAC 错误计数；**日志**走 `OPENTHREAD_CONFIG_LOG_LEVEL`，Android 为 `OT_LOG_LEVEL_INFO` 且开了动态调整。
- **`otns`/pcap**：`Utils::Otns`（`utils/otns.cpp`）做可视化仿真；`SubMac::mPcapCallback`（[`sub_mac.cpp:576`](../../../../../AOSP/aosp/external/openthread/src/core/mac/sub_mac.cpp#L576)）把空口帧导出 pcap 给 Wireshark。

---

## 6. 与其他流程的衔接

### 6.1 `H-FLOW04-TO-CONN`（in）：Binder 就绪 → 连接层调硬件

这个锚点的落点是**三段 Binder**，全部在本树可查：

```
system_server                      ot-daemon (独立进程)              vendor RCP
─────────────────────────────────────────────────────────────────────────────
ThreadNetworkControllerService
  └─ IOtDaemon (AIDL, oneway)  →  OtDaemonServer::join()
       external/ot-br-posix/src/android/otdaemon_server.cpp:539
                                    └─ otDatasetSetActiveTlvs()   ← OpenThread C API
                                    └─ otThreadSetEnabled()
                                          └─ otPlatRadioTransmit()
                                               └─ HalInterface::SendFrame()
                                                    hal_interface.cpp:222
                                                    └─ IThreadChip::sendSpinelFrame()
                                                         (AIDL HAL → vendor)
```

关键 AIDL 契约：
- `IOtDaemon.aidl`（`external/ot-br-posix/src/android/aidl/com/android/server/thread/openthread/IOtDaemon.aidl`）——`initialize(tunFd, enabled, nsdPublisher)` / `join` / `leave` / `scheduleMigration` / `setThreadEnabled` / `configureBorderRouter`。注释明写"provides access to the core Thread stack for **system_server**"。
- `IThreadChip`（`hardware/interfaces/threadnetwork/`，本树有 `device_manifest.xml` 声明 `IThreadChip/chip`）——spinel 帧通道。
- `TUN_IF_NAME = "thread-wpan"`，与 `ot-daemon.34rc` 的 `-I thread-wpan` 和 `openthread-android-config.h` 的 `OPENTHREAD_POSIX_CONFIG_THREAD_NETIF_DEFAULT_NAME` 三方一致。

**边界说明（重要修正）**：任务书与 `_contract-tv.md` 称"Android 侧 `packages/modules/ThreadNetwork/` 只有 apex 空壳，真正管理在 GMS 闭源模块"。本树核对结果：

| 路径 | 文件数 | 实际内容 |
| --- | --- | --- |
| `packages/modules/ThreadNetwork/` | 8 | **确为空壳**，`README.md` 一句话："This project has been moved to `packages/modules/Connectivity/thread`"；只剩 `apex/Android.bp` + 三个密钥文件 + `apex_manifest.json` |
| `packages/modules/Connectivity/thread/` | **103** | **完整实现**：`ThreadNetworkService.java`(116) / `ThreadNetworkControllerService.java`(**1338**) / `ThreadNetworkCountryCode.java`(590) / `NsdPublisher.java`(335) / `ThreadPersistentSettings.java`(279) / `TunInterfaceController.java`(198) / `InfraInterfaceController.java`(44) + 9 个 framework AIDL + demoapp + 单测 |
| `external/ot-br-posix/` | — | `ot-daemon` 的完整服务端 + `otdaemon_server.cpp`(846) + 遥测 + mDNS publisher |

所以**准确表述是**：`packages/modules/ThreadNetwork` 是历史遗留的空壳，真实 Thread 服务在 `packages/modules/Connectivity/thread`（AOSP，非 GMS），底下是 `external/ot-br-posix` 的 `ot-daemon`，再底下才是 `external/openthread` 的协议栈。**GMS 是否在其上另有闭源叠加层，本树无法证实，不做断言**。本文主体（§1–§5）只研究 `external/openthread` 协议栈本身，符合任务要求。

### 6.2 `H-CONN-PAIRING`（in）：BLE 配对 → Thread 凭据

**Thread 规范里 BLE 不是必需的**——原生配网用的是 §3.2–§3.5 那套 802.15.4 + DTLS/PSKd。BLE 传凭据是**厂商/生态层的便利方案**，OpenThread 里只有一条通道与 BLE 有关：

**`Ble::BleSecure` + TCAT**（[`radio/ble_secure.hpp:54`](../../../../../AOSP/aosp/external/openthread/src/core/radio/ble_secure.hpp#L54)、`meshcop/tcat_agent.hpp`），属 Thread 1.4 的 TCAT（Thread Commissioning over Authenticated TLS）规范——把 **DTLS/TLS 隧道架在 BLE GATT 上**而非 802.15.4：

```cpp
// radio/ble_secure.cpp:76-79
SuccessOrExit(error = otPlatBleEnable(&GetInstance()));
SuccessOrExit(error = otPlatBleGapAdvStart(&GetInstance(), OT_BLE_ADV_INTERVAL_DEFAULT));
SuccessOrExit(error = mTls.Open(&BleSecure::HandleTlsReceive, &BleSecure::HandleTlsConnected, this));
SuccessOrExit(error = mTls.Bind(HandleTransport, this));
```

**衔接点就在 `otPlatBle*` 这组平台函数**（`include/openthread/platform/ble.h`）：`otPlatBleGapAdvStart`(:176) / `otPlatBleGattMtuGet`(:239) / `otPlatBleGattServerIndicate`（[`ble_secure.cpp:505`](../../../../../AOSP/aosp/external/openthread/src/core/radio/ble_secure.cpp#L505)）。OpenThread 侧只管"把 TLS 字节写进 GATT characteristic"，**BLE 控制器/协议栈完全由平台提供**——Android 上就是 Bluetooth 模块（见 `11-ble-connectivity.md`）。

**但这条路径在 Android 上是死代码**：`OPENTHREAD_CONFIG_BLE_TCAT_ENABLE` 默认 0（[`config/misc.h:592`](../../../../../AOSP/aosp/external/openthread/src/core/config/misc.h#L592)），`src/android/openthread-core-android-config.h` 未开启它，`ot-daemon` 产物里 `BleSecure` 被 `#if` 完全裁掉。**凭据传递改在上层完成**：手机 App 经 BLE 从配网设备（或反向）拿到 **Active Operational Dataset 的 TLV 字节数组**，再走 §6.1 的 `IOtDaemon.join(byte[]...)` 直接灌给协议栈——**OpenThread 从头到尾不知道 BLE 存在**，它只看到一串 TLV。这就是 `ActiveOperationalDataset.toThreadTlvs()`（`framework/java/android/net/thread/ActiveOperationalDataset.java`）存在的原因：`TYPE_CHANNEL=0 / PAN_ID=1 / EXTENDED_PAN_ID=2 / NETWORK_NAME=3 / PSKC=4 / NETWORK_KEY=5 / MESH_LOCAL_PREFIX=7 / SECURITY_POLICY=12 / ACTIVE_TIMESTAMP=14 / CHANNEL_MASK=53`，与 `otMeshcopTlvType`（[`dataset.h:274`](../../../../../AOSP/aosp/external/openthread/include/openthread/dataset.h#L274)）逐一对齐。

**handoff 语义**：BLE 层交付"已解析成 Java 对象再序列化成 TLV 的凭据"，Thread 层接手 `otDatasetSetActiveTlvs()` 之后的一切。**PSKd 不走这条路径**——PSKd 属 §3.2–3.5 的"设备自己入网"场景；`join(datasetTlvs)` 属"手机把整份凭据直接给设备"，**跳过整个 Commissioning 流程**，不需要 PSKd/Commissioner/Joiner Router。

### 6.3 `H-CONN-TO-SMARTHOME`（out）：网络就绪 → 上层应用

Thread 网络"就绪"有三个可观测信号，都在本树可查：① **已 attach** —— `otThreadGetDeviceRole() != OT_DEVICE_ROLE_DETACHED`（`OtDaemonServer::join` 的完成判定就用它，[`otdaemon_server.cpp:556`](../../../../../AOSP/aosp/external/ot-br-posix/src/android/otdaemon_server.cpp#L556)）；② **OMR 前缀已发布** —— `GetOmrPrefix()`（[`routing_manager.cpp:155`](../../../../../AOSP/aosp/external/openthread/src/core/border_router/routing_manager.cpp#L155)）/ `GetFavoredOmrPrefix()`（`:190`），设备拿到 OMR 地址才能被 mesh 外访问；③ **SRP 服务已注册** —— `OPENTHREAD_CONFIG_SRP_SERVER_ENABLE=1`（Android 已开），`Srp::Server` 负责 mesh 内服务发现，`NsdPublisher.java`(335 行) 把结果桥到 Android `NsdManager`。

出去之后边界很清楚：**Matter（应用层）不在本树**。OpenThread 只提供"一个能跑 IPv6 的 mesh 网络接口"——`thread-wpan` TUN 设备。上层看到的就是普通 `Network`（`ThreadNetworkControllerService` 注册了 `NetworkAgent`），能跑 UDP/TCP/CoAP 就行，**不需要知道下面是 Thread**。

mDNS/SRP 这条线尤其关键：Matter 用 mDNS 做设备发现，而 Thread mesh 内的 mDNS 由 `Srp::Server` + `Dnssd::Server`（`OPENTHREAD_CONFIG_DNSSD_SERVER_ENABLE=1`）+ Border Router 的 mDNS 代理（`external/ot-br-posix/src/android/mdns_publisher.cpp`）三层接力。**这是 §3.9 之后真正把 Thread 设备"暴露"给智能家居生态的机制**。

---

## 7. 锚点表

| 符号 | 文件:行号 | 作用 |
| --- | --- | --- |
| `Instance::Instance` | [`external/openthread/src/core/instance/instance.cpp:75`](../../../../../AOSP/aosp/external/openthread/src/core/instance/instance.cpp#L75) | 组合根构造函数，按依赖顺序初始化 100+ 模块 |
| `Instance::AfterInit` | [`external/openthread/src/core/instance/instance.cpp:369`](../../../../../AOSP/aosp/external/openthread/src/core/instance/instance.cpp#L369) | 仅做 Settings.Init + MleRouter.Restore，不启动任何模块 |
| `Instance` 类声明 | [`external/openthread/src/core/instance/instance.hpp:166`](../../../../../AOSP/aosp/external/openthread/src/core/instance/instance.hpp#L166) | 所有模块作为成员变量的所有者 |
| `Instance::Get` 特化起点 | [`external/openthread/src/core/instance/instance.hpp:719`](../../../../../AOSP/aosp/external/openthread/src/core/instance/instance.hpp#L719) | `Get<T>()` 逐类型特化，模块解耦的唯一入口 |
| `InstanceLocator` | [`external/openthread/src/core/common/locator.hpp:104`](../../../../../AOSP/aosp/external/openthread/src/core/common/locator.hpp#L104) | CRTP 基类，让任意模块能 `Get<AnyType>()` |
| `GetProvider::Get` | [`external/openthread/src/core/common/locator_getters.hpp:48`](../../../../../AOSP/aosp/external/openthread/src/core/common/locator_getters.hpp#L48) | 转发到 `GetInstance().Get<Type>()` |
| `DeviceRole` 枚举 | [`external/openthread/src/core/thread/mle_types.hpp:112`](../../../../../AOSP/aosp/external/openthread/src/core/thread/mle_types.hpp#L112) | 5 值角色；REED 不是独立角色 |
| `Joiner::Start` | [`external/openthread/src/core/meshcop/joiner.cpp:124`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/joiner.cpp#L124) | 入网入口：换随机 MAC、起 DTLS、设 PSKd、发扫描 |
| `Joiner::Connect` | [`external/openthread/src/core/meshcop/joiner.cpp:362`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/joiner.cpp#L362) | 发往选中 Joiner Router 的 DTLS 连接 |
| `Joiner::HandleTmf<kUriJoinerEntrust>` | [`external/openthread/src/core/meshcop/joiner.cpp:519`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/joiner.cpp#L519) | 收到 Network Key，落盘 Active Dataset |
| `JoinerRouter::HandleUdpReceive` | [`external/openthread/src/core/meshcop/joiner_router.cpp:134`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/joiner_router.cpp#L134) | 上行中继：DTLS 字节封进 c/rx 发 Border Agent |
| `JoinerRouter::HandleTmf<kUriRelayTx>` | [`external/openthread/src/core/meshcop/joiner_router.cpp:168`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/joiner_router.cpp#L168) | 下行中继：解 c/tx 发回 Joiner link-local |
| `JoinerRouter::DelaySendingJoinerEntrust` | [`external/openthread/src/core/meshcop/joiner_router.cpp:211`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/joiner_router.cpp#L211) | 50ms 延时，等 DTLS Finalize 先送达 |
| `JoinerRouter::PrepareJoinerEntrustMessage` | [`external/openthread/src/core/meshcop/joiner_router.cpp:291`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/joiner_router.cpp#L291) | 硬编码 8 个 Dataset TLV + key sequence |
| `Commissioner::Start` | [`external/openthread/src/core/meshcop/commissioner.cpp:278`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/commissioner.cpp#L278) | 先停 Border Agent（端口互斥），再起 SecureAgent |
| `Commissioner::SendPetition` | [`external/openthread/src/core/meshcop/commissioner.cpp:752`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/commissioner.cpp#L752) | 向 Leader ALOC 申请上岗，拿 session id |
| `Commissioner::HandleTmf<kUriJoinerFinalize>` | [`external/openthread/src/core/meshcop/commissioner.cpp:993`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/commissioner.cpp#L993) | 校验 ProvisioningUrl，决定 Accept/Reject |
| `Commissioner::SendRelayTransmit` | [`external/openthread/src/core/meshcop/commissioner.cpp:1083`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/commissioner.cpp#L1083) | 封装 c/tx，附带 KEK 给 Joiner Router |
| `BorderAgent::Start` | [`external/openthread/src/core/meshcop/border_agent.cpp:609`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/border_agent.cpp#L609) | 用 PSKc 起 DTLS 监听，吸收外部 Commissioner |
| `BorderAgent::HandleUdpReceive` | [`external/openthread/src/core/meshcop/border_agent.cpp:352`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/border_agent.cpp#L352) | 本地 UDP → c/ur ProxyRx 转发给 Commissioner |
| `BorderAgent::HandleTmf<kUriRelayTx>` | [`external/openthread/src/core/meshcop/border_agent.cpp:487`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/border_agent.cpp#L487) | 把 c/tx 转给 Joiner Router RLOC |
| `SecureTransport::SetPsk` | [`external/openthread/src/core/meshcop/secure_transport.cpp:525`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/secure_transport.cpp#L525) | 设 ECJPAKE + AES-128-CCM-8，PSKd 鉴权的落点 |
| `SteeringData` 类 | [`external/openthread/src/core/meshcop/meshcop.hpp:242`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/meshcop.hpp#L242) | Bloom filter，Joiner 过滤与排序的唯一依据 |
| `ComputeJoinerId` | [`external/openthread/src/core/meshcop/meshcop.cpp:292`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/meshcop.cpp#L292) | Joiner ID = SHA256(EUI64) 前 8 字节 + `SetLocal(true)` |
| `MleRouter::HandleDiscoveryRequest` | [`external/openthread/src/core/thread/mle_router.cpp:2675`](../../../../../AOSP/aosp/external/openthread/src/core/thread/mle_router.cpp#L2675) | 仅 Router/REED 回应；Joiner 发现的守门人 |
| `MleRouter::SendDiscoveryResponse` | [`external/openthread/src/core/thread/mle_router.cpp:2751`](../../../../../AOSP/aosp/external/openthread/src/core/thread/mle_router.cpp#L2751) | 塞 SteeringData + JoinerUdpPort + CommissionerUdpPort |
| `Mle::HandleAttachTimer` | [`external/openthread/src/core/thread/mle.cpp:1414`](../../../../../AOSP/aosp/external/openthread/src/core/thread/mle.cpp#L1414) | attach 状态机主循环（Idle→Start→ParentReq→Announce→ChildIdReq） |
| `Mle::SendParentRequest` | [`external/openthread/src/core/thread/mle.cpp:1688`](../../../../../AOSP/aosp/external/openthread/src/core/thread/mle.cpp#L1688) | 先问 Router，再退到 Router+REED |
| `Mle::SendChildIdRequest` | [`external/openthread/src/core/thread/mle.cpp:1765`](../../../../../AOSP/aosp/external/openthread/src/core/thread/mle.cpp#L1765) | 选定父节点后申请 child 身份 |
| `Mle::SetStateChild` | [`external/openthread/src/core/thread/mle.cpp:724`](../../../../../AOSP/aosp/external/openthread/src/core/thread/mle.cpp#L724) | 成为 Child；FTD 会启动 REED 升级倒计时 |
| `MleRouter::BecomeRouter` | [`external/openthread/src/core/thread/mle_router.cpp:218`](../../../../../AOSP/aosp/external/openthread/src/core/thread/mle_router.cpp#L218) | REED→Router 入口，按角色分两种申请方式 |
| `MleRouter::BecomeLeader` | [`external/openthread/src/core/thread/mle_router.cpp:260`](../../../../../AOSP/aosp/external/openthread/src/core/thread/mle_router.cpp#L260) | 建分区：随机 partitionId + 分配 leader Router ID |
| `MleRouter::HandleTimeTick` | [`external/openthread/src/core/thread/mle_router.cpp:1497`](../../../../../AOSP/aosp/external/openthread/src/core/thread/mle_router.cpp#L1497) | 每秒判定升级/降级（阈值 16/23 迟滞） |
| `MleRouter::SendAddressSolicit` | [`external/openthread/src/core/thread/mle_router.cpp:3350`](../../../../../AOSP/aosp/external/openthread/src/core/thread/mle_router.cpp#L3350) | c/as 申请 16 位 RLOC（Router ID 仅 6 bit） |
| `RouterTable::UpdateRoutes` | [`external/openthread/src/core/thread/router_table.cpp:564`](../../../../../AOSP/aosp/external/openthread/src/core/thread/router_table.cpp#L564) | Route TLV → 下一跳与 cost，取小者 |
| `RouterTable::GetNextHopAndPathCost` | [`external/openthread/src/core/thread/router_table.cpp:404`](../../../../../AOSP/aosp/external/openthread/src/core/thread/router_table.cpp#L404) | 发包时选下一跳，按 Child/Router 分策略 |
| `MeshForwarder::UpdateIp6RouteFtd` | [`external/openthread/src/core/thread/mesh_forwarder_ftd.cpp:503`](../../../../../AOSP/aosp/external/openthread/src/core/thread/mesh_forwarder_ftd.cpp#L503) | ALOC 解析 + 决定是否加 Mesh Header |
| `MeshForwarder::UpdateIp6Route` | [`external/openthread/src/core/thread/mesh_forwarder.cpp:657`](../../../../../AOSP/aosp/external/openthread/src/core/thread/mesh_forwarder.cpp#L657) | 路由总入口，按角色/地址类型分流 |
| `DatasetManager::SendSet` | [`external/openthread/src/core/meshcop/dataset_manager.cpp:243`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/dataset_manager.cpp#L243) | c/as 或 c/ps 上报 Leader，含时间戳比较 |
| `PendingDatasetManager::StartDelayTimer` | [`external/openthread/src/core/meshcop/dataset_manager.cpp:739`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/dataset_manager.cpp#L739) | 按 DelayTimerTlv 起 Pending 转正计时 |
| `PendingDatasetManager::HandleDelayTimer` | [`external/openthread/src/core/meshcop/dataset_manager.cpp:764`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/dataset_manager.cpp#L764) | Pending → Active 的原子切换点 |
| `DatasetManager::Save` | [`external/openthread/src/core/meshcop/dataset_manager.cpp:115`](../../../../../AOSP/aosp/external/openthread/src/core/meshcop/dataset_manager.cpp#L115) | 时间戳比较 + Network Key 更新检测 |
| `otOperationalDataset` | [`external/openthread/include/openthread/dataset.h:235`](../../../../../AOSP/aosp/external/openthread/include/openthread/dataset.h#L235) | 12 字段 + Components 的规范结构 |
| `otOperationalDatasetComponents` | [`external/openthread/include/openthread/dataset.h:202`](../../../../../AOSP/aosp/external/openthread/include/openthread/dataset.h#L202) | 12 个 present 标志，Dataset 可选性的载体 |
| `RoutingManager::EvaluateState` | [`external/openthread/src/core/border_router/routing_manager.cpp:292`](../../../../../AOSP/aosp/external/openthread/src/core/border_router/routing_manager.cpp#L292) | 三条件（enabled + attached + infra up）启停 |
| `RoutingManager::Start` | [`external/openthread/src/core/border_router/routing_manager.cpp:304`](../../../../../AOSP/aosp/external/openthread/src/core/border_router/routing_manager.cpp#L304) | 拉起 7 个子管理器 |
| `RoutingManager::SendRouterAdvertisement` | [`external/openthread/src/core/border_router/routing_manager.cpp:569`](../../../../../AOSP/aosp/external/openthread/src/core/border_router/routing_manager.cpp#L569) | 向 Wi-Fi 发 RA（PIO/RIO/stub router flag） |
| `RoutingManager::HandleRouterAdvertisement` | [`external/openthread/src/core/border_router/routing_manager.cpp:795`](../../../../../AOSP/aosp/external/openthread/src/core/border_router/routing_manager.cpp#L795) | 收基础设施 RA，喂 DiscoveredPrefixTable |
| `Nat64::Translator` | [`external/openthread/src/core/net/nat64_translator.hpp:75`](../../../../../AOSP/aosp/external/openthread/src/core/net/nat64_translator.hpp#L75) | IPv6↔IPv4 转换（**Android 构建未启用**） |
| `Radio::Transmit` | [`external/openthread/src/core/radio/radio.cpp:101`](../../../../../AOSP/aosp/external/openthread/src/core/radio/radio.cpp#L101) | 软件/硬件分界线：转发到 otPlatRadioTransmit |
| `SubMac::StartCsmaBackoff` | [`external/openthread/src/core/mac/sub_mac.cpp:485`](../../../../../AOSP/aosp/external/openthread/src/core/mac/sub_mac.cpp#L485) | 软件 CSMA（硬件支持时下放） |
| `SubMac::HandleTransmitDone` | [`external/openthread/src/core/mac/sub_mac.cpp:611`](../../../../../AOSP/aosp/external/openthread/src/core/mac/sub_mac.cpp#L611) | 重传判定（硬件支持时下放） |
| `Mac::PerformActiveScan` | [`external/openthread/src/core/mac/mac.cpp:290`](../../../../../AOSP/aosp/external/openthread/src/core/mac/mac.cpp#L290) | 逐信道发 Beacon Request，Joiner 发现的第一跳 |
| `Mac::ProcessTransmitSecurity` | [`external/openthread/src/core/mac/mac.cpp:849`](../../../../../AOSP/aosp/external/openthread/src/core/mac/mac.cpp#L849) | MAC 层加密（Entrust 帧的 KEK 就在这生效） |
| `KeyManager::SetKek` | [`external/openthread/src/core/thread/key_manager.cpp:471`](../../../../../AOSP/aosp/external/openthread/src/core/thread/key_manager.cpp#L471) | KEK 装载点，Entrust 加密的第三把钥匙 |
| `BleSecure::Start` | [`external/openthread/src/core/radio/ble_secure.cpp:65`](../../../../../AOSP/aosp/external/openthread/src/core/radio/ble_secure.cpp#L65) | TCAT-over-BLE 入口（**Android 未编译**） |
| `HalInterface::SendFrame` | [`external/openthread/src/android/thread_network_hal/hal_interface.cpp:216`](../../../../../AOSP/aosp/external/openthread/src/android/thread_network_hal/hal_interface.cpp#L216) | spinel 帧 → IThreadChip HAL（Android 特有） |
| `OtDaemonServer::join` | [`external/ot-br-posix/src/android/otdaemon_server.cpp:539`](../../../../../AOSP/aosp/external/ot-br-posix/src/android/otdaemon_server.cpp#L539) | system_server → 协议栈的落地函数 |
| `IOtDaemon.aidl` | [`external/ot-br-posix/src/android/aidl/com/android/server/thread/openthread/IOtDaemon.aidl:44`](../../../../../AOSP/aosp/external/ot-br-posix/src/android/aidl/com/android/server/thread/openthread/IOtDaemon.aidl#L44) | Thread 栈对 system_server 的完整 AIDL 契约 |
| `ThreadNetworkControllerService.join` | [`packages/modules/Connectivity/thread/service/java/com/android/server/thread/ThreadNetworkControllerService.java:803`](../../../../../AOSP/aosp/packages/modules/Connectivity/thread/service/java/com/android/server/thread/ThreadNetworkControllerService.java#L803) | Java 层入网入口，转 `IOtDaemon.join` |
| `ot-daemon.34rc` | `packages/modules/Connectivity/thread/apex/ot-daemon.34rc:15` | ot-daemon 的 init 声明（thread-wpan / oneshot / updatable） |
| `Diags::ProcessStart` | [`external/openthread/src/core/diags/factory_diags.cpp:159`](../../../../../AOSP/aosp/external/openthread/src/core/diags/factory_diags.cpp#L159) | RF 产测模式入口，抢占 radio |
| `Interpreter::Process<Cmd("diag")>` | [`external/openthread/src/cli/cli.cpp:234`](../../../../../AOSP/aosp/external/openthread/src/cli/cli.cpp#L234) | CLI 把 diag 命令转给 FactoryDiags |
| `Joiner::Process<Cmd("start")>` | [`external/openthread/src/cli/cli_joiner.cpp:153`](../../../../../AOSP/aosp/external/openthread/src/cli/cli_joiner.cpp#L153) | `joiner start <pskd>` CLI 入口 |
| `Uri` 枚举 | [`external/openthread/src/core/thread/uri_paths.hpp:47`](../../../../../AOSP/aosp/external/openthread/src/core/thread/uri_paths.hpp#L47) | 全部 CoAP 路径（c/as, c/ps, c/jf, c/je, c/rx, c/tx） |
