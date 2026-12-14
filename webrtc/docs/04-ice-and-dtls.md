---
doc_id: 04-ice-and-dtls
title: ICE 与 DTLS 连接建立
owner: p2p-ice
status: done
confidence: high
generated_at: 2026-12-14
---

# ICE 与 DTLS 连接建立

## 一句话定位

从「手上有一堆候选地址」到「有一条可用的加密传输」：`P2PTransportChannel` 用 `PortAllocator` 按 **每个 network interface 一个 `AllocationSequence`** 收集候选，用 `Connection` 逐对发 STUN Binding 检查并靠 `BasicIceController`（被 `WrappingActiveIceController` 包装）挑出 selected pair，ICE writable 之后 `DtlsTransportInternalImpl` 启动 DTLS 握手，握手完成瞬间 `DtlsSrtpTransport::ExtractParams` 用 RFC 5705/5764 导出密钥并装进 `SrtpSession`——此后每个 RTP 包在 `SrtpTransport::ProtectRtp` 处变成密文。

基线：commit `66bfea4895`（2026-12-14）。本文只写这一版代码里实际存在的符号。

---

## 主时序图

```mermaid
sequenceDiagram
    participant PC as PeerConnection (signaling)
    participant JTC as JsepTransportController (network)
    participant PTC as P2PTransportChannel (network)
    participant BAS as BasicPortAllocatorSession (network)
    participant Seq as AllocationSequence (network)
    participant Port as Port/UDPPort/TurnPort (network)
    participant Conn as Connection (network)
    participant IC as WrappingActiveIceController + BasicIceController (network)
    participant DTLS as DtlsTransportInternalImpl (network)
    participant SRTP as SrtpTransport/DtlsSrtpTransport (network)

    PC->>JTC: SetLocalDescription → MaybeStartGathering
    JTC->>PTC: MaybeStartGathering()
    PTC->>BAS: CreateSession + StartGettingPorts
    BAS->>Seq: 每个 network 一个 AllocationSequence, Start()
    Seq->>Seq: Process(epoch) PHASE_UDP → PHASE_RELAY → PHASE_TCP (step_delay=1000ms)
    Seq->>Port: CreateUDPPorts / CreateStunPorts / CreateRelayPorts / CreateTCPPorts
    Port->>Port: AddAddress() 算 priority (type<<24 | local<<8 | 256-comp)
    Port-->>PTC: candidate_ready → OnCandidatesReady → 上层发 a=candidate

    Note over PTC: 对端 a=candidate 到达
    PTC->>PTC: AddRemoteCandidate → FinishAddingRemoteCandidate → CreateConnections
    PTC->>Conn: new Connection (candidate pair)
    PTC->>IC: OnConnectionAdded

    IC->>IC: MaybeStartPinging → SelectAndPingConnection (自调度 delayed task)
    IC->>PTC: SendPingRequest(conn)
    PTC->>Conn: Ping() — BINDING_REQUEST + ICE_CONTROLLING + PRIORITY(+USE_CANDIDATE)
    Conn->>Port: requests_.Send → socket

    Note over Port: 对端 STUN Binding Request 到达
    Port->>PTC: OnUnknownAddress (未知地址 → prflx)
    Port->>Conn: OnReadPacket → HandleStunBindingOrGoogPingRequest
    Conn-->>PTC: 收到 RESPONSE → write_state = STATE_WRITABLE

    PTC->>IC: OnSortAndSwitchRequest(CONNECT_STATE_CHANGE)
    IC->>PTC: SwitchSelectedConnection(conn)
    PTC->>PTC: UpdateTransportState → SetWritable(true) → 状态变更通知

    PTC-->>DTLS: 订阅 writable → OnWritableState (state kNew)
    DTLS->>DTLS: MaybeStartDtls → StartSSL (role=client/server)
    DTLS->>DTLS: OnDtlsEvent(SE_OPEN) → kConnected, set_writable(true)

    DTLS-->>SRTP: OnDtlsState(kConnected)
    SRTP->>DTLS: AppendSrtpKeyingMaterial (RFC 5705 exporter / RFC 5764 label)
    SRTP->>SRTP: SetRtpParams → CreateSrtpSessions → SetSend
    Note over SRTP: IsSrtpActive() 从此为 true

    SRTP->>SRTP: SendRtpPacket → ProtectRtp (明文→SRTP 密文)
    SRTP->>DTLS: RtpTransport::SendPacket(flags=PF_SRTP_BYPASS)
    DTLS->>DTLS: SendPacket → 已是密文，透传给 ICE
```

---

## 关键数据结构

| 类 / 结构体 | 所在文件:行 | 作用 |
|---|---|---|
| `PortAllocator` | [port_allocator.h:417](../../../webrtc/p2p/base/port_allocator.h#L417) | 候选收集的抽象工厂，持有 flags / step_delay / candidate_filter |
| `BasicPortAllocator` | [basic_port_allocator.h:53](../../../webrtc/p2p/client/basic_port_allocator.h#L53) | 唯一的 `PortAllocator` 实现 |
| `PortAllocatorSession` | [port_allocator.h:192](../../../webrtc/p2p/base/port_allocator.h#L192) | 一次收集会话（ICE restart 会产生新 session） |
| `BasicPortAllocatorSession` | [basic_port_allocator.h:137](../../../webrtc/p2p/client/basic_port_allocator.h#L137) | 实现；持有 `sequences_`、`ports_`、`configs_` |
| `AllocationSequence` | [basic_port_allocator.h:354](../../../webrtc/p2p/client/basic_port_allocator.h#L354) | **每个 Network 一个**；按 phase 定时展开 UDP/RELAY/TCP |
| `Port` | [port.h:153](../../../webrtc/p2p/base/port.h#L153) | 本地通信端点；`AddAddress` 在这里算候选优先级 |
| `UDPPort`/`StunPort` | [stun_port.h:273](../../../webrtc/p2p/base/stun_port.h#L273) | host + srflx（srflx 复用同一个 shared socket） |
| `TurnPort` | [turn_port.h:63](../../../webrtc/p2p/base/turn_port.h#L63) | relay 候选；Allocate/Refresh/Permission/ChannelBind |
| `Candidate` | [candidate.h:47](../../../webrtc/api/candidate.h#L47) | 候选；`GetPriority` / `ComputeFoundation` 在 api/ 层 |
| `Connection` | [connection.h:66](../../../webrtc/p2p/base/connection.h#L66) | 一个 candidate pair；负责 ping、RTT、write_state |
| `IceControllerInterface` | [ice_controller_interface.h:64](../../../webrtc/p2p/base/ice_controller_interface.h#L64) | 旧式「被动」控制器接口（选谁 ping / 选谁用） |
| `BasicIceController` | [basic_ice_controller.h:38](../../../webrtc/p2p/base/basic_ice_controller.h#L38) | **当前唯一实际在用的策略实现** |
| `ActiveIceControllerInterface` | [active_ice_controller_interface.h:32](../../../webrtc/p2p/base/active_ice_controller_interface.h#L32) | 「主动」控制器接口；本仓库**无独立实现** |
| `WrappingActiveIceController` | [wrapping_active_ice_controller.h:32](../../../webrtc/p2p/base/wrapping_active_ice_controller.h#L32) | 把旧控制器包装成 active；**ping 循环的真正驱动者** |
| `P2PTransportChannel` | [p2p_transport_channel.h:100](../../../webrtc/p2p/base/p2p_transport_channel.h#L100) | ICE agent 本体；实现 `IceTransportInternal` |
| `IceTransportInit` | [ice_transport_interface.h:44](../../../webrtc/api/ice_transport_interface.h#L44) | api/ 层的 ICE 构造参数（含两个 controller factory） |
| `DtlsTransportInternalImpl` | [dtls_transport.h:140](../../../webrtc/p2p/dtls/dtls_transport.h#L140) | DTLS 实现；DTLS/SRTP 解复用在这里 |
| `DtlsStunPiggybackController` | [dtls_stun_piggyback_controller.h:32](../../../webrtc/p2p/dtls/dtls_stun_piggyback_controller.h#L32) | DTLS 握手塞进 STUN 的状态机 |
| `DtlsTransport`（pc 层包装） | [dtls_transport.h:30](../../../webrtc/pc/dtls_transport.h#L30) | 对 api/ 暴露 `DtlsTransportInformation` 快照 |
| `DtlsSrtpTransport` | [dtls_srtp_transport.h:33](../../../webrtc/pc/dtls_srtp_transport.h#L33) | DTLS 完成后导出密钥 |
| `SrtpTransport` | [srtp_transport.h:40](../../../webrtc/pc/srtp_transport.h#L40) | 持有 `SrtpSession`，**明文→密文的实际发生处** |

---

## 逐步走查

### 第 0 步：线程约定

几乎全在 **network thread**：`P2PTransportChannel` 断言 `network_thread_`（[p2p_transport_channel.cc:1045](../../../webrtc/p2p/base/p2p_transport_channel.cc#L1045)）、`Connection` 用 `network_thread_`（[connection.cc:1085](../../../webrtc/p2p/base/connection.cc#L1085)）、`Port` 用 `thread_`（[port.cc:225](../../../webrtc/p2p/base/port.cc#L225)）、`DtlsTransportInternalImpl` 用 `thread_checker_`（[dtls_transport.cc:875](../../../webrtc/p2p/dtls/dtls_transport.cc#L875)）。

两处例外值得记：`AllocationSequence::Process` 用**裸比较** `RTC_DCHECK(TaskQueueBase::Current() == session_->network_thread())`（[basic_port_allocator.cc:1382](../../../webrtc/p2p/client/basic_port_allocator.cc#L1382)）；`pc::DtlsTransport` 是跨线程的——`Information()` 加 `MutexLock` 可从 signaling thread 读，`RegisterObserver` 却断言 `owner_thread_`（[pc/dtls_transport.cc:44](../../../webrtc/pc/dtls_transport.cc#L44)）。

### 第 1 步：启动收集（`MaybeStartGathering`）

`PeerConnection` 在 `SetLocalDescription` 里调 `JsepTransportController::MaybeStartGathering`，最终落到 [p2p_transport_channel.cc:1045](../../../webrtc/p2p/base/p2p_transport_channel.cc#L1045)。是否新建 session 由 `IceCredentialsChanged`（[p2p_transport_channel.cc:116](../../../webrtc/p2p/base/p2p_transport_channel.cc#L116)）判定：`(old_ufrag != new_ufrag) || (old_pwd != new_pwd)`——ufrag **或** pwd 变一个就算 ICE restart，为兼容只改一个的对端。重来时先 `StopGettingPorts()` 旧 session，再 `TakePooledSession(...)`，拿不到才 `CreateSession` + `StartGettingPorts`。

`StartGettingPorts`（[basic_port_allocator.cc:367](../../../webrtc/p2p/client/basic_port_allocator.cc#L367)）只置 `state_ = GATHERING` 再 post 一个 `GetPortConfigurations`；分池在后面。

### 第 2 步：按 network 分池（**ICE 性能的关键**）

`BasicPortAllocatorSession::DoAllocate`（[basic_port_allocator.cc:798](../../../webrtc/p2p/client/basic_port_allocator.cc#L798)）遍历 `GetNetworks()`，**对每个 Network 各 `new` 一个 `AllocationSequence` 并 `Start()`**（[basic_port_allocator.cc:846](../../../webrtc/p2p/client/basic_port_allocator.cc#L846)）。

这是最容易被过时资料写错的点：**候选不是「全局一次性收集」，而是每个网卡一条独立时间线**。WiFi + 蜂窝同时在线就有两条 sequence 并行，各有自己的 phase 计数器和定时器。

新建前先跑 `DisableEquivalentPhases`（[basic_port_allocator.cc:1291](../../../webrtc/p2p/client/basic_port_allocator.cc#L1291)）关掉「已有等价 Port」的 phase，判据是 `network == network_` 且 `previous_best_ip_ == network->GetBestIP()`；某网卡 best IP 变了（如 IPv6 临时地址轮换）就重开全部 phase。`Init`（[basic_port_allocator.cc:1261](../../../webrtc/p2p/client/basic_port_allocator.cc#L1261)）只在 `PORTALLOCATOR_ENABLE_SHARED_SOCKET` 时建 shared UDP socket，srflx 就搭在它上面。

### 第 3 步：phase 推进（时间都花在这里）

`Process`（[basic_port_allocator.cc:1381](../../../webrtc/p2p/client/basic_port_allocator.cc#L1381)）按 phase 自调度：`PHASE_UDP`(0) 跑 `CreateUDPPorts()+CreateStunPorts()`、`PHASE_RELAY`(1) 跑 `CreateRelayPorts()`、`PHASE_TCP`(2) 跑 `CreateTCPPorts()` 后置 `kCompleted`；常量见 [basic_port_allocator.cc:61-65](../../../webrtc/p2p/client/basic_port_allocator.cc#L61-L65)。每推进一个 phase 用 `PostDelayedTask` 等 `step_delay()`，默认 `kDefaultStepDelay = 1000`（[port_allocator.h:109](../../../webrtc/p2p/base/port_allocator.h#L109)）。

**「候选何时到」≈ `step_delay × phase 序号`**：host 最先、srflx 同 phase、relay 至少晚一个 tick、TCP 再晚一个。状态机 `kInit → kRunning → {kCompleted|kStopped}`（[basic_port_allocator.h:357-362](../../../webrtc/p2p/client/basic_port_allocator.h#L357-L362)），`epoch_` 用于丢弃旧 epoch 的延迟任务。

### 第 4 步：候选类型与优先级

优先级公式在 **api/ 层** 的 `Candidate::GetPriority`（[api/candidate.cc:496](../../../webrtc/api/candidate.cc#L496)）：

```cpp
int local_preference = ((network_adapter_preference << 8) | addr_pref) + relay_preference;
if (adjust_local_preference && relay_protocol_.empty()) {
  local_preference += kMaxTurnServers;   // 32
}
return (type_preference << 24) | (local_preference << 8) | (256 - component_);
```

`type_preference` 来自 `IcePriorityValue`（[p2p_constants.h:117-127](../../../webrtc/p2p/base/p2p_constants.h#L117-L127)），从高到低：`HOST`=126、`PRFLX`=110、`SRFLX`=100、`HOST_TCP`=90、`PRFLX_TCP`=80、`RELAY_UDP`=3、`RELAY_DTLS`=2、`RELAY_TCP`=1、`RELAY_TLS`=0。

三种来源：

- **host**：`UDPPort` 建好即 `AddAddress(..., IceCandidateType::kHost, ICE_TYPE_PREFERENCE_HOST, ...)`（[stun_port.cc:439](../../../webrtc/p2p/base/stun_port.cc#L439)），不需要任何服务器。
- **srflx**：必须先向 STUN 发 Binding Request 拿到映射地址——`OnStunBindingRequestSucceeded`（[stun_port.cc:608](../../../webrtc/p2p/base/stun_port.cc#L608)）里添加（[stun_port.cc:639](../../../webrtc/p2p/base/stun_port.cc#L639)）；base/related 用 `socket_->GetLocalAddress()`，与 host **共享同一 UDP socket**，不是新开端口。
- **relay**：必须 TURN Allocate 成功——`OnAllocateSuccess`（[turn_port.cc:1150](../../../webrtc/p2p/base/turn_port.cc#L1150)）后添加（[turn_port.cc:1157](../../../webrtc/p2p/base/turn_port.cc#L1157)），type preference 由 `GetRelayPreference(server_address_.proto)`（[turn_port.cc:202](../../../webrtc/p2p/base/turn_port.cc#L202)）按 TURN 服务器传输协议选。

`Port::AddAddress`（[port.cc:225](../../../webrtc/p2p/base/port.cc#L225)）调 `c.set_priority(...)`，其第 4 个参数是 **field trial**（[port.cc:247](../../../webrtc/p2p/base/port.cc#L247)）：`WebRTC-IncreaseIceCandidatePriorityHostSrflx` 打开时给非 relay 候选的 `local_preference` 加 32（`kMaxTurnServers`，[candidate.h:44](../../../webrtc/api/candidate.h#L44)），保证 relay 的 STUN PRIORITY 属性不高于 srflx。**同一候选的 priority 数值会因该 trial 而变**，对比跨版本日志时要留意。

`foundation` 由 `ComputeFoundation`（[api/candidate.cc:586](../../../webrtc/api/candidate.cc#L586)）算：对 `type_name + base_ip + protocol + relay_protocol + tie_breaker` 做 **keyed HMAC-SHA256**，key 进程内生成且从不上线，取前 4 字节。所以 foundation **不能跨进程比较**，这与 RFC 原文的「session 内唯一」不同。

### 第 5 步：候选上报与 remote candidate 落地

`Port` 通过构造时注册的 callbacks 上报（`Port::Callbacks` 见 [port.h:153](../../../webrtc/p2p/base/port.h#L153)）：`candidate_ready` → `BasicPortAllocatorSession::OnCandidateReady` → `P2PTransportChannel::OnCandidatesReady`（[p2p_transport_channel.cc:1149](../../../webrtc/p2p/base/p2p_transport_channel.cc#L1149)），里面只是逐个 `NotifyCandidateGathered`。

要区分两个层级容易混的回调：**Port 级**是 `OnPortReady`（[p2p_transport_channel.cc:1099](../../../webrtc/p2p/base/p2p_transport_channel.cc#L1099)），**候选级**是 `OnCandidatesReady`。之后由 03 号文档负责的 SDP 层把它写成 `a=candidate`。

反向：对端候选从 `AddRemoteCandidate`（[p2p_transport_channel.cc:1427](../../../webrtc/p2p/base/p2p_transport_channel.cc#L1427)）进来——用 ufrag 算 generation（低则丢）、补 username/password、hostname 走 `AddRemoteCandidateWithResult`（[p2p_transport_channel.cc:1508](../../../webrtc/p2p/base/p2p_transport_channel.cc#L1508)）异步解析，最后 `FinishAddingRemoteCandidate`（[p2p_transport_channel.cc:1614](../../../webrtc/p2p/base/p2p_transport_channel.cc#L1614)）。里面先 `MaybeUpdatePeerReflexiveCandidate`（[connection.cc:1694](../../../webrtc/p2p/base/connection.cc#L1694)），把先前推断出的 prflx 就地「升级」成正式候选以免多一条冗余 pair，再 `CreateConnections`。

`OnPortReady`（[p2p_transport_channel.cc:1099](../../../webrtc/p2p/base/p2p_transport_channel.cc#L1099)）有反向动作：新 Port 就绪时**回头**给所有已存在的 remote candidate 建 Connection（[:1141](../../../webrtc/p2p/base/p2p_transport_channel.cc#L1141)）。两个方向谁先到都能成对。

### 第 6 步：谁在驱动 ping（**不是 P2PTransportChannel**）

这是最反直觉的部分。`P2PTransportChannel` 看着像个入口——`FindNextPingableConnection()`（[p2p_transport_channel.cc:2364](../../../webrtc/p2p/base/p2p_transport_channel.cc#L2364)）、`PingConnection()`（[:2401](../../../webrtc/p2p/base/p2p_transport_channel.cc#L2401)）——但前者在生产代码里**零调用**。真正的循环在 `WrappingActiveIceController`，靠**自投递延迟任务**转起来：

```cpp
// wrapping_active_ice_controller.cc:118
void WrappingActiveIceController::SelectAndPingConnection() {
  RTC_DCHECK_RUN_ON(network_thread_);
  agent_.UpdateConnectionStates();                     // 先刷新所有 Connection 的 write_state
  IceControllerInterface::PingResult result =
      wrapped_->GetConnectionToPing(agent_.GetLastPingSent());
  HandlePingResult(result);
}
```

`HandlePingResult`（[wrapping_active_ice_controller.cc:127](../../../webrtc/p2p/base/wrapping_active_ice_controller.cc#L127)）先 `agent_.SendPingRequest(...)`，再 `PostDelayedTask(result.recheck_delay_ms)`。**所以 ping 的节拍完全由 `PingResult::recheck_delay` 决定**，而它由 `BasicIceController::GetConnectionToPing`（[basic_ice_controller.cc:126](../../../webrtc/p2p/base/basic_ice_controller.cc#L126)）算：

间隔取 `(weak() || need_more_pings_at_weak_interval) ? weak_ping_interval() : strong_ping_interval()`，最后 `PingResult(conn, min(ping_interval, check_receiving_interval()))`：

| 常量 | 值 | 触发条件 |
|---|---|---|
| `kStrongPingInterval`（[p2p_constants.h:61](../../../webrtc/p2p/base/p2p_constants.h#L61)） | 480 ms | selected 既 writable 又 receiving |
| `kWeakPingInterval`（[:66](../../../webrtc/p2p/base/p2p_constants.h#L66)） | 48 ms | selected 不 writable 或不 receiving |
| `kMinPingsAtWeakPingInterval`（[:95](../../../webrtc/p2p/base/p2p_constants.h#L95)） | 3 | 前 3 个 ping 强制走 weak 间隔 |

`FindNextPingableConnection`（[basic_ice_controller.cc:154](../../../webrtc/p2p/base/basic_ice_controller.cc#L154)）的 Rule 1~4：

1. selected 且 connected+writable 且过了 ping 间隔 → 选它；
2. channel 弱时，**每个 network 挑一条**最久没 ping 的（网络故障切换的关键）；
3. **triggered check 优先**：`!writable() && LastPingReceived() > LastPingSent()` 的连接（即对端先 ping 了我们，我们还没回）——由 `FindOldestConnectionNeedingTriggeredCheck`（[basic_ice_controller.cc:240](../../../webrtc/p2p/base/basic_ice_controller.cc#L240)）挑最老的；
4. 没 ping 过的优先于 ping 过的，同组内用 `MorePingable` 比较。

发包的 `Connection::Ping`（[connection.cc:1085](../../../webrtc/p2p/base/connection.cc#L1085)）把 `SentPing` 压入 `pings_since_last_response_`、调 `requests_.Send(...)`、置 `state_ = IN_PROGRESS`。`BuildPingRequest` 决定属性：`STUN_ATTR_USERNAME`（`port()->CreateStunUsername(...)`）、`ICE_CONTROLLING`/`ICE_CONTROLLED` + `port_->IceTiebreaker()`、`STUN_ATTR_PRIORITY` = `prflx_priority()`（[connection.cc:1717](../../../webrtc/p2p/base/connection.cc#L1717)，把自己的 type preference 换成 PRFLX 并保留原 local preference 低 24 位，告诉对端「没见过我就按这个优先级建 prflx」）；只有 `ICEROLE_CONTROLLING` 才加 `USE_CANDIDATE` 或 `NOMINATION`。

### 第 7 步：读包与 prflx 发现

包先到 `Port`。已知地址走 `Connection::OnReadPacket`（[connection.cc:488](../../../webrtc/p2p/base/connection.cc#L488)）：先 `port_->GetStunMessage(...)` 解 STUN，**解不出来就当成数据包**直接 `received_packet_callback_` 往上抛。解出来了按类型分派，`STUN_BINDING_REQUEST` 走 `HandleStunBindingOrGoogPingRequest`（[connection.cc:673](../../../webrtc/p2p/base/connection.cc#L673)）。

未知地址走 `Port::OnReadPacket` 的 unknown 分支（[port.cc:370](../../../webrtc/p2p/base/port.cc#L370) 起）：

```cpp
// port.cc:395-399
NotifyUnknownAddress(this, addr, proto, msg.get(), remote_username, false);
if (!MaybeIceRoleConflict(addr, msg.get(), remote_username)) { return; }
```

顺序很关键：**先** `NotifyUnknownAddress`（让 `P2PTransportChannel` 建出 prflx 候选和 Connection，这样才有 pair 承载 487 错误响应），**再** 检查角色冲突。

`OnUnknownAddress`（[p2p_transport_channel.cc:1191](../../../webrtc/p2p/base/p2p_transport_channel.cc#L1191)）在已知 remote candidate 里找同 (ufrag, address, protocol)；找不到就**用请求里的 `STUN_ATTR_PRIORITY` 造一个 `kPrflx` 候选**，`ComputePrflxFoundation()`（RFC 5245 §7.2.1.3 要求 foundation 与其它候选都不同），再 `port->CreateConnection(...)` 并立刻 `connection->HandleStunBindingOrGoogPingRequest(stun_msg)`（[:1341](../../../webrtc/p2p/base/p2p_transport_channel.cc#L1341)）——第一个响应就是从新建的 Connection 发回去的。

**prflx 候选不会出现在 `GetStats()` 的候选列表里**（`SanitizeRemoteCandidate` 对 prflx 抹掉地址与 ufrag），排查时易误以为它不存在。

### 第 8 步：role conflict 与 nomination

`MaybeIceRoleConflict`（[port.cc:667](../../../webrtc/p2p/base/port.cc#L667)）读对端的 `ICE_CONTROLLING`/`ICE_CONTROLLED` 属性与 tie-breaker，规则是：

| 本端角色 | 对端角色 | tie-breaker 比较 | 动作 |
|---|---|---|---|
| CONTROLLING | CONTROLLING | `remote_tiebreaker >= ice_tiebreaker_` | `NotifyRoleConflict()`（本端降级） |
| CONTROLLING | CONTROLLING | 否则 | 回 487 `STUN_ERROR_ROLE_CONFLICT` |
| CONTROLLED | CONTROLLED | `remote_tiebreaker < ice_tiebreaker_` | `NotifyRoleConflict()` |
| CONTROLLED | CONTROLLED | 否则 | 回 487 |

`NotifyRoleConflict` 经 `P2PTransportChannel::NotifyRoleConflictInternal`（[p2p_transport_channel.cc:1362](../../../webrtc/p2p/base/p2p_transport_channel.cc#L1362)）冒到 `JsepTransportController`，后者改角色并 `SetIceRole_n`，注释写明「STUN ping will be sent when SetRole is called」。`SetIceRole`（[p2p_transport_channel.cc:345](../../../webrtc/p2p/base/p2p_transport_channel.cc#L345)）会把新角色同步到**包括已 prune 的**所有 Port。

被控制侧的提名处理在同一个函数的尾部：只看 `STUN_ATTR_NOMINATION`（RENOMINATION 路径）或 `STUN_ATTR_USE_CANDIDATE`（值恒为 1），取较大值，`remote_nomination_` 变大时 `NotifyNominated(this)` → `P2PTransportChannel::OnNominated`（[p2p_transport_channel.cc:1382](../../../webrtc/p2p/base/p2p_transport_channel.cc#L1382)）。

### 第 9 步：连接选择与 ICE controller（**最容易写过时的地方**）

先把结论摆出来，因为这和任务描述里的假设不同：

> 本仓库**没有** `active_ice_controller.{h,cc}`。`p2p/base/` 下只有 `active_ice_controller_interface.h`、`active_ice_controller_factory_interface.h` 和 `wrapping_active_ice_controller.{h,cc}`。真正做决策的仍然是 `BasicIceController`。

选型代码在 `P2PTransportChannel` 构造函数（[p2p_transport_channel.cc:217](../../../webrtc/p2p/base/p2p_transport_channel.cc#L217)）：

```cpp
if (active_ice_controller_factory) {
  ActiveIceControllerFactoryArgs active_args{.legacy_args = args, .ice_agent = this};
  ice_controller_ = active_ice_controller_factory->Create(active_args);
} else {
  ice_controller_ = std::make_unique<WrappingActiveIceController>(
      /* ice_agent= */ this, ice_controller_factory, args);
}
```

而生产环境的 `active_ice_controller_factory` 是 **nullptr**：`PeerConnectionFactory` 只装 `DefaultIceTransportFactory`（[peer_connection_factory.cc:322](../../../webrtc/pc/peer_connection_factory.cc#L322)），后者只调 `set_ice_controller_factory(&factory)`，factory 是 `BasicIceControllerFactory`（[default_ice_transport_factory.cc:30](../../../webrtc/p2p/base/default_ice_transport_factory.cc#L30)、[:48](../../../webrtc/p2p/base/default_ice_transport_factory.cc#L48)）；`set_active_ice_controller_factory`（[ice_transport_interface.h:95](../../../webrtc/api/ice_transport_interface.h#L95)）只有测试会调。

于是实际链路是 `WrappingActiveIceController` 包 `BasicIceController`；若 `ice_controller_factory` 也为空，包装器在构造时兜底造一个 `BasicIceController`（[wrapping_active_ice_controller.cc:50-54](../../../webrtc/p2p/base/wrapping_active_ice_controller.cc#L50-L54)）。分工：

- **`WrappingActiveIceController`**（主动）：管定时器、何时重排、`agent_.UpdateConnectionStates()`、把决定回写到 `IceAgentInterface`（即 `P2PTransportChannel`）。`OnConnectionUpdated` 是**空实现**，因为旧控制器直接持有 `Connection*`。
- **`BasicIceController`**（被动）：纯策略——`SortAndSwitchConnection`、`ShouldSwitchConnection`、`GetConnectionToPing`、`PruneConnections`。只拿 `const Connection*`，改动全靠返回值请 agent 去做。

切换入口是 `IceTransportInit::set_active_ice_controller_factory`，唯一仓库内用例是 `p2p_transport_channel_unittest.cc:7204`。

另有一个**名存实亡**的开关：`WebRTC-IceControllerFieldTrials` 被读进 `IceControllerFactoryArgs::ice_controller_field_trials`（[p2p_transport_channel.cc:214](../../../webrtc/p2p/base/p2p_transport_channel.cc#L214)），但全仓库除这处赋值和字段声明外**再无读取点**；`BasicIceController` 用的是另一个字段 `args.ice_field_trials`（[basic_ice_controller.cc:88-93](../../../webrtc/p2p/base/basic_ice_controller.cc#L88-L93)）。该 trial 当前不改变任何行为。

### 第 10 步：选定 pair 与状态机

连接状态变化 → `OnConnectionStateChange`（[p2p_transport_channel.cc:2436](../../../webrtc/p2p/base/p2p_transport_channel.cc#L2436)）→ `OnSortAndSwitchRequest(CONNECT_STATE_CHANGE)`；`stop_gather_on_strongly_connected`（`IceFieldTrials`）打开且强连接+最新 generation 时先 `MaybeStopPortAllocatorSessions()`。

排序在 `SortAndSwitchToBestConnection`（[wrapping_active_ice_controller.cc:157](../../../webrtc/p2p/base/wrapping_active_ice_controller.cc#L157)）：**先** `agent_.UpdateConnectionStates()`（跑一遍所有 `Connection::UpdateState`），**再** 清 `sort_pending_`，**再**问策略，最后 `UpdateStateOnConnectionsResorted()`（[:212](../../../webrtc/p2p/base/wrapping_active_ice_controller.cc#L212)）做 prune + `agent_.UpdateState()` + `MaybeStartPinging()`。

`SwitchSelectedConnectionInternal`（[p2p_transport_channel.cc:2147](../../../webrtc/p2p/base/p2p_transport_channel.cc#L2147)）里 `++nomination_`（RENOMINATION 用），置 `set_selected(true)`，若 writable 则 `NotifyReadyToSend`，重建 `network_route_`，最后 `NotifyNetworkRouteChanged` 和 `candidate_pair_change_callback_`。

状态有**两套**：内部 `IceTransportStateInternal`（[ice_transport_internal.h:48](../../../webrtc/p2p/base/ice_transport_internal.h#L48)，`STATE_INIT/CONNECTING/COMPLETED/FAILED`）与对外 `IceTransportState`（[enums.h:20](../../../webrtc/api/transport/enums.h#L20)，`kNew/kChecking/kConnected/kCompleted/kFailed/kDisconnected/kClosed`）。

`ComputeState`（[p2p_transport_channel.cc:537](../../../webrtc/p2p/base/p2p_transport_channel.cc#L537)）算内部态：无活跃连接 → `STATE_FAILED`（等新 generation 则 `STATE_CONNECTING`）；每个 network 只剩一条活跃连接 → `STATE_COMPLETED`，否则 `STATE_CONNECTING`。`ComputeIceTransportState`（[p2p_transport_channel.cc:577](../../../webrtc/p2p/base/p2p_transport_channel.cc#L577)）算对外态；`UpdateTransportState`（[p2p_transport_channel.cc:2235](../../../webrtc/p2p/base/p2p_transport_channel.cc#L2235)）在两者都变时才 `NotifyIceTransportStateChanged`。注释坦白：**没有**做标准态直接映射，差异由 `TransportController`/`PeerConnection` 补。

注意 `writable` 有捷径：`PresumedWritable`（[basic_ice_controller.cc:594](../../../webrtc/p2p/base/basic_ice_controller.cc#L594)）——`presume_writable_when_fully_relayed` 打开且 TURN-TURN 时，`STATE_WRITE_INIT` 就算可写，好让媒体早点起。

### 第 11 步：DTLS 启动

`DtlsTransportInternalImpl` 在 `ConnectToIceTransport`（[dtls_transport.cc:800](../../../webrtc/p2p/dtls/dtls_transport.cc#L800)）订阅 ICE 的 writable/received-packet 等信号；ICE 首次 writable 时 `OnWritableState`（[dtls_transport.cc:875](../../../webrtc/p2p/dtls/dtls_transport.cc#L875)）在 `DtlsTransportState::kNew` 分支里调 `MaybeStartDtls()`。

`MaybeStartDtls`（[dtls_transport.cc:1126](../../../webrtc/p2p/dtls/dtls_transport.cc#L1126)）条件是 `ice_transport()->writable() || (dtls_in_stun_configured_ && dtls_in_stun_negotiated_)`，然后 `ConfigureHandshakeTimeout()` + `dtls_->StartSSL()` + `set_dtls_state(kConnecting)`。若之前缓存了对端的 ClientHello（`cached_client_hello_`）且本端是 server，就地喂进去。

**角色**（`a=setup:actpass/active/passive`）在 `JsepTransport::SetNegotiatedDtlsParameters`（[jsep_transport.cc:352](../../../webrtc/pc/jsep_transport.cc#L352)）之前算好，核心在 [jsep_transport.cc:548-622](../../../webrtc/pc/jsep_transport.cc#L548-L622)：offer 侧本端必须是 `actpass`，answer 侧必须是 `active` 或 `passive`，最后

```cpp
*negotiated_dtls_role = (is_remote_server ? SSL_CLIENT : SSL_SERVER);
```

`DtlsTransportInternalImpl::SetDtlsRole`（[dtls_transport.cc:354](../../../webrtc/p2p/dtls/dtls_transport.cc#L354)）在 `dtls_` 已建后**拒绝反转**角色。

**证书**：`SetupDtls`（[dtls_transport.cc:566](../../../webrtc/p2p/dtls/dtls_transport.cc#L566)）里 `SetIdentity(local_certificate_->identity()->Clone())`、`SetMaxProtocolVersion(ssl_max_version_)`、`SetServerRole(*dtls_role_)`、`SetPeerCertificateDigest(...)`（对端 fingerprint）。证书由 `RTCCertificateGenerator::GenerateCertificate`（[rtc_certificate_generator.h:60](../../../webrtc/rtc_base/rtc_certificate_generator.h#L60)）产出，默认有效期 30 天（[ssl_identity.h:40](../../../webrtc/rtc_base/ssl_identity.h#L40)），窗口回拨 1 天以容忍时钟偏差。

**DTLS 1.3**：枚举有 `SSL_PROTOCOL_DTLS_13`（[ssl_stream_adapter.h:107](../../../webrtc/rtc_base/ssl_stream_adapter.h#L107)），但实际能力取决于 BoringSSL 是否定义了 `DTLS1_3_VERSION`（[openssl_stream_adapter.cc:108](../../../webrtc/rtc_base/openssl_stream_adapter.cc#L108)），没有就退回 DTLS 1.2 上限。默认值有两个不一致的地方，**必须分清**：

- `PeerConnectionInterface::Options::ssl_max_version = SSL_PROTOCOL_DTLS_13`（[api/peer_connection_interface.h:1566](../../../webrtc/api/peer_connection_interface.h#L1566)）；
- `JsepTransportController::Config::ssl_max_version = SSL_PROTOCOL_DTLS_12`（[jsep_transport_controller.h:107](../../../webrtc/pc/jsep_transport_controller.h#L107)）；
- `PeerConnection` 把前者覆盖到后者（[peer_connection.cc:633](../../../webrtc/pc/peer_connection.cc#L633)），再经 `CreateDtlsTransport`（[jsep_transport_controller.cc:699](../../../webrtc/pc/jsep_transport_controller.cc#L699)）传下去。

所以正常 PC 路径是 DTLS 1.3 为上限；只有 `DtlsTransportInternalImpl` 构造函数的默认参数是 DTLS 1.2。实际协商版本可用 `GetSslVersionBytes`（与 `kDtls13VersionBytes = 0xfefc` 比对，[ssl_stream_adapter.h:113](../../../webrtc/rtc_base/ssl_stream_adapter.h#L113)）确认。

### 第 12 步：握手完成与 SRTP 密钥导出（**明文→密文的分界点**）

握手完成在 `OnDtlsEvent`（[dtls_transport.cc:1052](../../../webrtc/p2p/dtls/dtls_transport.cc#L1052)）的 `SE_OPEN` 分支：

```cpp
dtls_stun_piggyback_controller_.SetDtlsHandshakeComplete(
    dtls_role_ == SSL_CLIENT, ssl_version_bytes == kDtls13VersionBytes);
set_dtls_state(DtlsTransportState::kConnected);  // 随后 set_writable(true)
```

`set_dtls_state` 通知订阅者 → `DtlsSrtpTransport::OnDtlsState`（[dtls_srtp_transport.cc:327](../../../webrtc/pc/dtls_srtp_transport.cc#L327)）→ `MaybeSetupDtlsSrtp`（[:166](../../../webrtc/pc/dtls_srtp_transport.cc#L166)）→ `SetupRtpDtlsSrtp`（[:178](../../../webrtc/pc/dtls_srtp_transport.cc#L178)）→ `ExtractParams`（[:232](../../../webrtc/pc/dtls_srtp_transport.cc#L232)）：

```cpp
// RFC 5705 exporter using the RFC 5764 parameters
if (!dtls_transport->AppendSrtpKeyingMaterial(dtls_buffer)) { ... }
RTC_DCHECK_EQ(dtls_buffer.size(), 2 * key_len + 2 * salt_len);
// client_write_key|server_write_key|client_write_salt|server_write_salt
```

`AppendSrtpKeyingMaterial` 透传到 `SSLStreamAdapter`（[dtls_transport.cc:561](../../../webrtc/p2p/dtls/dtls_transport.cc#L561)）。按 `GetDtlsRole(&role)` 决定哪半是 send、哪半是 recv（server 拿 server_write_*，client 拿 client_write_*），最终 `SetRtpParams`（[srtp_transport.cc:188](../../../webrtc/pc/srtp_transport.cc#L188)）→ `CreateSrtpSessions()` + `send_session_->SetSend(...)` / `recv_session_->SetReceive(...)`。

**`SrtpTransport::IsSrtpActive()`（[srtp_transport.cc:315](../../../webrtc/pc/srtp_transport.cc#L315)）就是 `send_session_ && recv_session_`** —— 它从 false 变 true 的那一刻，就是「明文→密文」的分界。之前 `SendRtpPacket` 会直接报错返回 false（[srtp_transport.cc:44](../../../webrtc/pc/srtp_transport.cc#L44)）。

### 第 13 步：一个 RTP 包的完整下行/上行路径

上行（发送）四跳，**加密发生在第 2 跳**：

1. `BaseChannel::SendPacket`（[channel.cc:391](../../../webrtc/pc/channel.cc#L391)）先查 `srtp_active()`，再带 `PF_SRTP_BYPASS` 调下去（[channel.cc:439](../../../webrtc/pc/channel.cc#L439)）——进 `SrtpTransport` 的仍是**明文**。
2. `SrtpTransport::SendRtpPacket`（[srtp_transport.cc:44](../../../webrtc/pc/srtp_transport.cc#L44)）→ `ProtectRtp`（[:337](../../../webrtc/pc/srtp_transport.cc#L337)）→ `send_session_->ProtectRtp(buffer)`，**原地**加密。
3. `RtpTransport::SendRtpPacket`（[rtp_transport.cc:208](../../../webrtc/pc/rtp_transport.cc#L208)）→ `SendPacket`（[:226](../../../webrtc/pc/rtp_transport.cc#L226)），转发给 `DtlsTransportInternal`。
4. `DtlsTransportInternalImpl::SendPacket`（[dtls_transport.cc:687](../../../webrtc/p2p/dtls/dtls_transport.cc#L687)）见 `PF_SRTP_BYPASS`，只做 `IsRtpPacket` 校验就**原样透传**给 ICE，不再走 `dtls_->Write`。

下行（接收）：`DtlsTransportInternalImpl::OnReadPacket`（[dtls_transport.cc:948](../../../webrtc/p2p/dtls/dtls_transport.cc#L948)）在 `kConnecting`/`kConnected` 下用 `IsDtlsPacket`（[dtls_utils.cc:33](../../../webrtc/p2p/dtls/dtls_utils.cc#L33)）分流：是 DTLS 就 `HandleDtlsPacket`；不是就要求 `IsRtpPacket` 并标成 `kSrtpEncrypted` 上抛 → `SrtpTransport::OnRtpPacketReceived`（[srtp_transport.cc:88](../../../webrtc/pc/srtp_transport.cc#L88)）→ `UnprotectRtp`。

### 第 14 步：TURN 多出来的几步

relay 候选的获取和普通 UDP 完全不同，`TurnPort` 要做：

1. **Allocate**：`TurnAllocateRequest`（[turn_port.cc:1767](../../../webrtc/p2p/base/turn_port.cc#L1767)）带 `STUN_ATTR_REQUESTED_TRANSPORT`（`IPPROTO_UDP << 24`）；成功回调 `OnAllocateSuccess`（[turn_port.cc:1150](../../../webrtc/p2p/base/turn_port.cc#L1150)）置 `STATE_READY` 并添加 relay 候选。
2. **Refresh**：`LIFETIME` 决定续租，`ScheduleRefresh`（[turn_port.cc:1374](../../../webrtc/p2p/base/turn_port.cc#L1374)）规则为正常 `(lifetime-60)*1000` ms、`<120s` 取 `lifetime/2`、`>3600s` 取 `(3600-60)*1000` ms。失败走 `OnRefreshError`（[turn_port.cc:1187](../../../webrtc/p2p/base/turn_port.cc#L1187)）→ `STATE_RECEIVEONLY` 并 prune 所有 connection——**relay 静默降级为只收不发**，TURN 最典型的隐性故障。
3. **CreatePermission**（`TurnCreatePermissionRequest`，[turn_port.cc:2058](../../../webrtc/p2p/base/turn_port.cc#L2058)）：向某 peer 地址开权限，`STUN_ATTR_XOR_PEER_ADDRESS`。
4. **ChannelBind**（`TurnChannelBindRequest`，[turn_port.cc:2129](../../../webrtc/p2p/base/turn_port.cc#L2129)）：`STUN_ATTR_CHANNEL_NUMBER`，之后可用 4 字节头 + 载荷的高效 **ChannelData** 格式。
5. **数据发送**：`TurnEntry::Send`（[turn_port.cc:2247](../../../webrtc/p2p/base/turn_port.cc#L2247)）——未 `STATE_BOUND` 时只能用 `TURN_SEND_INDICATION` 包一层 STUN，并在首次发真实数据时顺手 `SendChannelBindRequest(0)` 把状态推到 `STATE_BINDING`。
6. **数据接收**：按报文类型分 `HandleDataIndication`（[turn_port.cc:1279](../../../webrtc/p2p/base/turn_port.cc#L1279)）与 `HandleChannelData`（[turn_port.cc:1323](../../../webrtc/p2p/base/turn_port.cc#L1323)），在 [turn_port.cc:936](../../../webrtc/p2p/base/turn_port.cc#L936) 处用 `IsTurnChannelData(msg_type)` 判定。

所以 TURN 相对 host **多出**：Allocate 一次 RTT（鉴权可能两次，`MAX_ALLOCATE_MISMATCH_RETRIES = 2`）、每 peer 的 CreatePermission、ChannelBind，以及长期存在的 Refresh 定时器；且 `GetRelayPreference` 让 relay 的 type preference 只有 0~3，排序恒在 host/srflx 之后。

### 第 15 步：网络变化与 ICE restart

C++ 侧走的是 `NetworkManager`，**不是** `NetworkChangeDetector`：`BasicPortAllocatorSession` 构造时 `network_manager()->SubscribeNetworksChanged(...)` 并 `StartUpdating()`（[basic_port_allocator.cc:273](../../../webrtc/p2p/client/basic_port_allocator.cc#L273)）；回调 `OnNetworksChanged`（[basic_port_allocator.cc:865](../../../webrtc/p2p/client/basic_port_allocator.cc#L865)）对不在新列表里的 sequence 调 `OnNetworkFailed()`（只 `Stop()`）、prune 对应 Port 及候选，然后**重新 `DoAllocate()`**——靠 `DisableEquivalentPhases` 只有真正变化的网卡重开 phase。

`NetworkChangeDetector` 在本仓库只存在于 Android JNI 层（`sdk/android/src/jni/android_network_monitor.cc`、`generated_base_jni/NetworkChangeDetector_jni.h`），C++ 无对应类，引用时须限定 Android 侧。

持续收集的兜底重收集定时器在 `OnStartedPinging`（[p2p_transport_channel.cc:2027](../../../webrtc/p2p/base/p2p_transport_channel.cc#L2027)）里起，间隔 `kRegatherOnFailedNetworksInterval = 5min`（[p2p_constants.h:83](../../../webrtc/p2p/base/p2p_constants.h#L83)），且只在 session 已 `IsCleared()` 时才 `RegatherOnFailedNetworks()`。ICE restart 由 `IceCredentialsChanged`（[:116](../../../webrtc/p2p/base/p2p_transport_channel.cc#L116)）触发新 session 并递增 generation，旧 generation 的 remote candidate 在 `AddRemoteCandidate` 开头即被丢弃。

### 第 16 步：DTLS-in-STUN piggyback（较新的优化）

思路见 [g3doc/dtls_stun_piggyback.md:1](../../../webrtc/g3doc/dtls_stun_piggyback.md#L1)：把 DTLS 首飞塞进打通数据路径的 STUN 交换里，省 RTT。

三个开关必须**同时**满足：

1. `PeerConnection::CanAttemptDtlsStunPiggybacking`（[peer_connection.cc:3324](../../../webrtc/pc/peer_connection.cc#L3324)）= `dtls_enabled_ && SSLStreamAdapter::IsBoringSsl() && field_trials.IsEnabled("WebRTC-IceHandshakeDtls")`；
2. 本地 `IceConfig::dtls_handshake_in_stun` 为真（`ice_transport_internal.h:220`，默认 false）；
3. SDP 层协商出 ice-option：`sped` 或 `googspedv1`（[transport_description.h:99-101](../../../webrtc/p2p/base/transport_description.h#L99-L101)），在 [jsep_transport.cc:469-486](../../../webrtc/pc/jsep_transport.cc#L469-L486) 判定——注释强调「只看本地描述不足以开启，必须两边都有」。

生效后行为变化：

- `SetupDtls` 把 MTU 缩到 900 以便塞进 STUN 属性（[dtls_transport.cc:606](../../../webrtc/p2p/dtls/dtls_transport.cc#L606)），并给 `StreamInterfaceChannel` 挂上 `DtlsStunPiggybackController`；
- `ConfigureHandshakeTimeout`（[dtls_transport.cc:1276](../../../webrtc/p2p/dtls/dtls_transport.cc#L1276)）在没有 ICE RTT 估计时用 `kDisabledHandshakeTimeoutMs`（24 小时，[dtls_transport.cc:127](../../../webrtc/p2p/dtls/dtls_transport.cc#L127)）**关掉 DTLS 自己的重传**，改由 ICE 的节奏重发；
- **DTLS 可以早于 ICE writable 启动**（`MaybeStartDtls` 的条件里多了 `dtls_in_stun_negotiated_`）；
- `Connection::BuildPingRequest` 会带上 `STUN_ATTR_META_DTLS_IN_STUN` / `_ACK`，收侧在 `HandleStunBindingOrGoogPingRequest` 里先解 piggyback。

---

## handoff

**H4 → 06 / 08 / 09**

从 `DtlsTransportInternal`（更准确地说，从 **`DtlsSrtpTransport`**）往外看的 `SendPacket` 契约：

> **进去是 RTP 明文，出来是 SRTP 密文；加密发生在这一层，上层完全无感。**

精确到符号：

- 入口是 `DtlsSrtpTransport::SendRtpPacket` / `SendRtcpPacket`（继承自 `SrtpTransport`，[srtp_transport.cc:44](../../../webrtc/pc/srtp_transport.cc#L44)、[:66](../../../webrtc/pc/srtp_transport.cc#L66)），调用方传 `flags = PF_SRTP_BYPASS`（[channel.cc:439](../../../webrtc/pc/channel.cc#L439)）。
- 加密点：`SrtpTransport::ProtectRtp` / `ProtectRtcp`（[srtp_transport.cc:337](../../../webrtc/pc/srtp_transport.cc#L337) / [:355](../../../webrtc/pc/srtp_transport.cc#L355)），对 `CopyOnWriteBuffer` **原地**操作。
- 之后 `DtlsTransportInternalImpl::SendPacket`（[dtls_transport.cc:687](../../../webrtc/p2p/dtls/dtls_transport.cc#L687)）因 `PF_SRTP_BYPASS` 而**不再做 DTLS 加密**，只是转发给 ICE。

给 06/08/09 的三个约束：

1. **`PF_SRTP_BYPASS` 一定不能漏传**。漏了就会落进 `dtls_->Write(...)` 分支，把已经是 SRTP 的包再套一层 DTLS record——对端会当成 DTLS 记录丢弃，表现为「握手成功但无媒体」。
2. **`IsSrtpActive()` 之前 `SendRtpPacket` 返回 false 而非阻塞**（[srtp_transport.cc:44](../../../webrtc/pc/srtp_transport.cc#L44)）。上层必须把 false 当作「现在不能发」，不要重试同一个包。
3. **`writable` 与 `IsSrtpActive` 是两件事**。`DtlsSrtpTransport::IsWritable`（[srtp_transport.cc:319](../../../webrtc/pc/srtp_transport.cc#L319)）= `IsSrtpActive() && RtpTransport::IsWritable(rtcp)`；只查其中一个会读到错误的可发送状态。

对 SCTP/DataChannel：同一根 `DtlsTransportInternalImpl` 上跑的是**真正的 DTLS**（`PF_NORMAL`），与 SRTP 靠 `IsDtlsPacket` 解复用共存（[dtls_transport.cc:1000](../../../webrtc/p2p/dtls/dtls_transport.cc#L1000)）。

---

## 读源码时的坑

### 坑 1：`P2PTransportChannel::OnReadPacket`（2570）**不是** STUN 处理器

[p2p_transport_channel.cc:2570](../../../webrtc/p2p/base/p2p_transport_channel.cc#L2570) 看着像连通性检查的核心，其实只处理**数据包**：计数、更新时间戳、`NotifyPacketReceived`，以及在 `ICEROLE_CONTROLLED` 且包来自非 selected 连接时请求切换：

```cpp
// p2p_transport_channel.cc:2589-2594
  // May need to switch the sending connection based on the receiving media
  // path if this is the controlled side.
  if (ice_role_ == ICEROLE_CONTROLLED && connection != selected_connection_) {
    ice_controller_->OnImmediateSwitchRequest(IceSwitchReason::DATA_RECEIVED,
                                              connection);
  }
```

STUN 请求/响应全在 `Connection::OnReadPacket`（[connection.cc:488](../../../webrtc/p2p/base/connection.cc#L488)）+ `HandleStunBindingOrGoogPingRequest`（[connection.cc:673](../../../webrtc/p2p/base/connection.cc#L673)）。STUN 包在 `Connection` 层就被拦下，根本到不了 2570。同名的 `OnReadPacket` 有三处——`Port::`、`Connection::`、`P2PTransportChannel::`——语义各不相同。

### 坑 2：不存在 `active_ice_controller.cc`，「新控制器」只是适配层

`p2p/base/` 下同时摆着 `active_ice_controller_interface.h`、`active_ice_controller_factory_interface.h`、`wrapping_active_ice_controller.{h,cc}`、`basic_ice_controller.{h,cc}`、`ice_controller_interface.h`，看似「新旧并存、可 flag 切换」。实际：`ActiveIceControllerInterface`（[active_ice_controller_interface.h:32](../../../webrtc/p2p/base/active_ice_controller_interface.h#L32)）只有 `WrappingActiveIceController` 与 `p2p/test/` 下的 mock/fake 两个实现；策略仍只有 `BasicIceController`；生产路径 `DefaultIceTransportFactory` 只设 legacy factory（[default_ice_transport_factory.cc:48](../../../webrtc/p2p/base/default_ice_transport_factory.cc#L48)），`active_ice_controller_factory` 恒为 nullptr。

所以「默认用 ActiveIceController」在此版本是**错的**；正确表述是「默认 `WrappingActiveIceController` 包 `BasicIceController`，接口已切成 active 形态、策略实现未替换」。切换点指向 `set_active_ice_controller_factory`（[ice_transport_interface.h:95](../../../webrtc/api/ice_transport_interface.h#L95)）并注明仅测试用。另：`WebRTC-IceControllerFieldTrials` 虽被读进 `IceControllerFactoryArgs`（[p2p_transport_channel.cc:214](../../../webrtc/p2p/base/p2p_transport_channel.cc#L214)），**全仓库无消费者**，改它无效果。

### 坑 3：ping 的节拍器在 controller 里，不在 transport channel 里

直觉上 `P2PTransportChannel` 应该有个 `CheckAndPing` 定时器。本版本没有：`FindNextPingableConnection`（[p2p_transport_channel.cc:2364](../../../webrtc/p2p/base/p2p_transport_channel.cc#L2364)）在生产代码里**零调用**，`PingConnection`（[:2401](../../../webrtc/p2p/base/p2p_transport_channel.cc#L2401)）也只被 `SendPingRequestInternal`（[:2384](../../../webrtc/p2p/base/p2p_transport_channel.cc#L2384)）调用。

真正的循环是 `WrappingActiveIceController::SelectAndPingConnection` → `HandlePingResult` → `PostDelayedTask(recheck_delay_ms)` 的自我续期（[wrapping_active_ice_controller.cc:118](../../../webrtc/p2p/base/wrapping_active_ice_controller.cc#L118)、[:127](../../../webrtc/p2p/base/wrapping_active_ice_controller.cc#L127)），起点是 `MaybeStartPinging`（[:104](../../../webrtc/p2p/base/wrapping_active_ice_controller.cc#L104)），而它又由 `UpdateStateOnConnectionsResorted`（[:212](../../../webrtc/p2p/base/wrapping_active_ice_controller.cc#L212)）触发。**推论**：调大/调小 `recheck_delay` 等价于调 ICE 的响应速度；如果只在 `P2PTransportChannel` 里找「谁在发 ping」，会一无所获。

### 坑 4：`AllocationSequence` 不在 `p2p/base/`，而是每个网卡一份

按任务给定的重点文件清单去 `p2p/base/` 找 `allocation_sequence.{h,cc}` 会扑空——它作为 `BasicPortAllocatorSession` 的内部类放在 [basic_port_allocator.h:354](../../../webrtc/p2p/client/basic_port_allocator.h#L354)，实现在 [basic_port_allocator.cc:1244](../../../webrtc/p2p/client/basic_port_allocator.cc#L1244) 起。

更易错的是「一次性全局收集」的旧模型。当前在 [basic_port_allocator.cc:846](../../../webrtc/p2p/client/basic_port_allocator.cc#L846) 处**对每个 Network 各 new 一个 sequence**，各自跑 `PHASE_UDP → PHASE_RELAY → PHASE_TCP` 并各自等 `step_delay`。所以候选到达 ≈ `step_delay × phase_index` 而非一次性全到；多网卡时总耗时不叠加但各自独立计时；`DisableEquivalentPhases`（[:1291](../../../webrtc/p2p/client/basic_port_allocator.cc#L1291)）让「等价」网卡跳过已覆盖 phase——这既解释网络切换后为何不重复收集，也解释 `best IP` 变化时行为为何突变。

### 坑 5：srflx 复用 host 的 socket，`related_address` 语义容易读错

`OnStunBindingRequestSucceeded`（[stun_port.cc:608](../../../webrtc/p2p/base/stun_port.cc#L608)）添加 srflx 时候选的 base 传的是 `socket_->GetLocalAddress()`（[stun_port.cc:639](../../../webrtc/p2p/base/stun_port.cc#L639)），并有「避免重复」判断处理 shared socket 下映射地址等于本地地址的情况。所以：srflx 与 host **不是两个 Port**，同一个 `UDPPort` 会先后产出两种候选；`related_address` 对 srflx 是本地 socket 地址、对 host 为空，不能一律当「base 地址」。结论：**Port 是 socket 级，候选是 Port 的子产物**。

### 坑 6：两套 ICE 状态机，`kCompleted` 在内部态里不存在

内部 `IceTransportStateInternal`（[ice_transport_internal.h:48](../../../webrtc/p2p/base/ice_transport_internal.h#L48)）只有 `INIT/CONNECTING/COMPLETED/FAILED`；对外 `IceTransportState`（[enums.h:20](../../../webrtc/api/transport/enums.h#L20)）有 `kNew/kChecking/kConnected/kCompleted/kFailed/kDisconnected/kClosed`。`ComputeIceTransportState`（[p2p_transport_channel.cc:577](../../../webrtc/p2p/base/p2p_transport_channel.cc#L577)）**从不返回 `kCompleted` 和 `kClosed`**——源码注释承认没做标准映射（`TODO(bugs.webrtc.org/9218)`）。所以看到 `iceConnectionState === 'completed'` 时不必去 `P2PTransportChannel` 找分支。

另外 `ComputeState`（[:537](../../../webrtc/p2p/base/p2p_transport_channel.cc#L537)）有**副作用**：进 COMPLETED 前调 `ice_event_log_.DumpCandidatePairDescriptionToMemoryAsConfigEvents()`，即每次取 stats 都可能写一次 event log。

### 坑 7：DTLS 的「加密」和 SRTP 的「加密」是两个不同的东西

同一个 `DtlsTransportInternalImpl` 上跑两类流量，靠首字节判类型（`IsDtlsPacket` 检查 `u[0] > 19 && u[0] < 64`，[dtls_utils.cc:33](../../../webrtc/p2p/dtls/dtls_utils.cc#L33)）：

| 流量 | flags | 谁加密 | 路径 |
|---|---|---|---|
| RTP/RTCP | `PF_SRTP_BYPASS` | `SrtpSession` (libsrtp) | 透传 DTLS |
| SCTP/DataChannel | `PF_NORMAL` | DTLS record | `dtls_->Write` |

`PF_SRTP_BYPASS` 的定义注释写得很直白：「An encrypted SRTP packet; bypass any additional crypto provided by the transport (e.g. DTLS)」（[dtls_transport_internal.h:40](../../../webrtc/p2p/dtls/dtls_transport_internal.h#L40)）。**所以「DTLS 层负责加密 RTP」是错的**——DTLS 层只是 SRTP 的承载与握手通道。真正的加解密在 `pc/srtp_transport.cc` 与 `pc/srtp_session.cc`。

---

## 必答问题：一条 host candidate 的 P2P 连接，状态迁移几次、在哪个线程、耗时受什么影响？

### 状态迁移序列（全在 **network thread**，除标注外）

| # | 迁移 | 触发符号 | 耗时主要受什么影响 |
|---|---|---|---|
| 1 | gathering: `kIceGatheringNew → kIceGatheringGathering` | `P2PTransportChannel::MaybeStartGathering` [p2p_transport_channel.cc:1045](../../../webrtc/p2p/base/p2p_transport_channel.cc#L1045) | 几乎为 0（只置标志 + post task） |
| 2 | `AllocationSequence`: `kInit → kRunning` | `AllocationSequence::Start` [basic_port_allocator.cc:1362](../../../webrtc/p2p/client/basic_port_allocator.cc#L1362) | post 队列延迟 |
| 3 | host 候选产出 | `AllocationSequence::CreateUDPPorts` [:1444](../../../webrtc/p2p/client/basic_port_allocator.cc#L1444) → `UDPPort::AddAddress` [stun_port.cc:439](../../../webrtc/p2p/base/stun_port.cc#L439) | socket 创建 + mDNS 混淆（若启用要等名字注册）；`step_delay` 决定它排在第几个 tick |
| 4 | `IceTransportStateInternal`: `STATE_INIT → STATE_CONNECTING` | `AddConnection` 置 `had_connection_`，随后 `ComputeState` [p2p_transport_channel.cc:537](../../../webrtc/p2p/base/p2p_transport_channel.cc#L537) | 首个 Connection 创建的时刻（本地候选与远端候选**谁后到**决定） |
| 5 | `Connection::WriteState`: `STATE_WRITE_INIT → STATE_WRITABLE` | `ReceivedPingResponse` [connection.cc:1267](../../../webrtc/p2p/base/connection.cc#L1267) | **一次完整 RTT** + `kWeakPingInterval=48ms` 的调度延迟；首个 ping 由 `MaybeStartPinging` 触发 |
| 6 | selected pair 选定 | `SwitchSelectedConnectionInternal` [p2p_transport_channel.cc:2147](../../../webrtc/p2p/base/p2p_transport_channel.cc#L2147) | 排序延迟；SEMI_AGGRESSIVE 提名还要多一个 RTT |
| 7 | `IceTransportStateInternal`: `CONNECTING → STATE_COMPLETED` | `ComputeState`（每 network 仅剩一条活跃连接） | 其余候选被 prune 的时机 |
| 8 | `DtlsTransportState`: `kNew → kConnecting` | `MaybeStartDtls` [dtls_transport.cc:1126](../../../webrtc/p2p/dtls/dtls_transport.cc#L1126)，由 ICE writable 触发（[dtls_transport.cc:875](../../../webrtc/p2p/dtls/dtls_transport.cc#L875)） | 需 ICE writable；DTLS-in-STUN 时可提前 |
| 9 | `DtlsTransportState`: `kConnecting → kConnected` | `OnDtlsEvent(SE_OPEN)` [dtls_transport.cc:1052](../../../webrtc/p2p/dtls/dtls_transport.cc#L1052) | 1 或 2 个 RTT + 证书校验；重传超时 = `clamp(2×RTT, 50ms, 3000ms)`（[dtls_transport.cc:136](../../../webrtc/p2p/dtls/dtls_transport.cc#L136)） |
| 10 | SRTP 激活（非状态枚举，但是真正的分界） | `ExtractParams` → `SetRtpParams`，`IsSrtpActive()` 变 true [srtp_transport.cc:315](../../../webrtc/pc/srtp_transport.cc#L315) | 纯本地计算，微秒级 |
| 11 | 首个 RTP 被 SRTP 加密发出 | `SrtpTransport::SendRtpPacket` → `ProtectRtp` [srtp_transport.cc:337](../../../webrtc/pc/srtp_transport.cc#L337) | libsrtp 加密开销（GCM/AES-CM）+ 上层 pacing |

### 关键耗时敏感点

- **`step_delay`（默认 1000ms）**：决定 host/srflx/relay/TCP 候选的分批节奏，是收集阶段最大的时间项。
- **STUN RTT**：第一个 ping 的往返决定 `STATE_WRITE_INIT → WRITABLE`。ping 间隔在弱连接时是 48ms、强连接 480ms（[p2p_constants.h:61](../../../webrtc/p2p/base/p2p_constants.h#L61)、[:66](../../../webrtc/p2p/base/p2p_constants.h#L66)），前 3 个 ping 强制走 48ms（`kMinPingsAtWeakPingInterval`，[:95](../../../webrtc/p2p/base/p2p_constants.h#L95)）。
- **提名模式**：默认 `NominationMode::SEMI_AGGRESSIVE`（[ice_transport_internal.h:174](../../../webrtc/p2p/base/ice_transport_internal.h#L174)），controlled 侧要等 USE_CANDIDATE 到达才 `OnNominated` → 多一个单程延迟。
- **`initial_select_dampening`**：`BasicIceController` 会用它延迟首次切换（[basic_ice_controller.cc:448](../../../webrtc/p2p/base/basic_ice_controller.cc#L448) 起），默认未设。
- **DTLS 握手**：`ConfigureHandshakeTimeout`（[dtls_transport.cc:1276](../../../webrtc/p2p/dtls/dtls_transport.cc#L1276)）优先用 ICE 的 RTT 估计，无估计时按默认 200ms 基准 ×2；DTLS 1.3 比 1.2 少一个 flight。
- **易误读：`kConnectionResponseTimeout = 60s`**（[p2p_constants.h:110](../../../webrtc/p2p/base/p2p_constants.h#L110)）只影响 ping 状态保留，**不是**失效判定；失效看 `ice_unwritable_timeout`(5s)/`ice_unwritable_min_checks`(5)/`ice_inactive_timeout`(15s)（[p2p_constants.h:86-91](../../../webrtc/p2p/base/p2p_constants.h#L86-L91)）。

### TURN 场景多出的步骤与耗时

在 host 的 11 步之外多出：

1. **Allocate**（`TurnAllocateRequest`，[turn_port.cc:1767](../../../webrtc/p2p/base/turn_port.cc#L1767)）：1 个到 TURN 服务器的 RTT；若需鉴权 401 挑战，再多 1 个，最多重试 2 次（`MAX_ALLOCATE_MISMATCH_RETRIES`）。
2. **CreatePermission**（[turn_port.cc:2058](../../../webrtc/p2p/base/turn_port.cc#L2058)）：每个 peer 地址 1 个 RTT，可与 ICE 检查并行。
3. **ChannelBind**（[turn_port.cc:2129](../../../webrtc/p2p/base/turn_port.cc#L2129)）：首次发真实数据时才发起（`TurnEntry::Send` 里 [turn_port.cc:2247](../../../webrtc/p2p/base/turn_port.cc#L2247) 的分支），在此之前走 `TURN_SEND_INDICATION`，每包多一层 STUN 头。
4. **Refresh 长跑**：`ScheduleRefresh`（[turn_port.cc:1374](../../../webrtc/p2p/base/turn_port.cc#L1374)）按 lifetime−60s 续租；失败则 `STATE_RECEIVEONLY`（[:1187](../../../webrtc/p2p/base/turn_port.cc#L1187)），表现为「只收不发」。
5. **端口分配延后**：relay 在 `PHASE_RELAY`（phase 1），天然比 host 晚至少一个 `step_delay`。
6. **排序劣势**：relay 的 type preference 只有 0~3，只要有任何 host/srflx 可用就不会被选中；要真正走 TURN 通常得靠 `IceTransportPolicy::kRelay` 把 host/srflx 从候选里过滤掉。

因此 TURN 的额外代价 ≈ **1~2 RTT（Allocate）+ 1 RTT（Permission，可并行）+ 1 个 step_delay（phase 延后）**，且之后每包多 4 字节 ChannelData 头（未 bind 时是完整 STUN 头）。
