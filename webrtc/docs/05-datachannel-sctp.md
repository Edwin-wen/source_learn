---
doc_id: 05-datachannel-sctp
title: DataChannel 与 SCTP
owner: datachannel
status: done
confidence: high
generated_at: 2026-12-14
---

# DataChannel 与 SCTP

## 1. 一句话定位

DataChannel 是 WebRTC 里**与 RTP/媒体链路完全正交的第二条数据通路**：SDP 上表现为一条
`m=application`（`MediaProtocolType::kSctp`），线上是 **SCTP over DTLS**（SCTP 端口 5000），
SCTP 协议栈是 WebRTC 自研的 `net/dcsctp`（242 个文件 / 38,287 行），**不是 usrsctp**。

仓库版本：`66bfea4895`（2026-12-13 提交）。四层分工：
`api/` 是纯接口（`DataChannelInterface`/`DataChannelInit`/`SctpTransportInterface`）；
`pc/` 负责信令↔网络线程代理、DCEP 编解码与 SID 分配（`SctpDataChannel` →
`DataChannelController` → `SctpTransport`）；`media/sctp/` 只有
`DcSctpTransport`（`SctpTransportInternal` 的唯一实现）；`net/dcsctp` 是协议栈本身，
`public/` 与 `socket|tx|rx|packet|timer` 是 API 与内部的分界。
`pc::SctpTransport` 同时继承 `SctpTransportInterface` 和 `DataChannelTransportInterface`，
是对外 API 与对内传输的合流点：
[SctpTransport 声明](../../../webrtc/pc/sctp_transport.h#L40-L41)。

## 2. 主时序图

一次「发 1MB、ordered=false、maxRetransmits=0」的完整链路（正常路径）：

```mermaid
sequenceDiagram
    participant App as 应用
    participant DC as SctpDataChannel
    participant CC as DataChannelController
    participant ST as pc::SctpTransport
    participant DT as DcSctpTransport
    participant SK as dcsctp::DcSctpSocket
    participant TLS as DtlsTransportInternal

    Note over App,TLS: ① 建链（m=application）
    App->>CC: CreateDataChannel → BlockingCall 到 network
    CC->>CC: ReserveOrAllocateSid → OpenChannel（仅登记 stream_states_）
    CC->>SK: Start(SctpOptions) → MaybeConnectSocket → Connect() → INIT
    SK-->>DC: OnConnected → AllocateSctpSids()（此时才真正分配 SID）

    Note over App,TLS: ② 发送
    App->>DC: SendAsync → SendImpl → SendDataMessage
    DC->>SK: SendData → DcSctpTransport::SendData → DcSctpSocket::Send
    SK->>SK: RRSendQueue::Add → GetChunksToSend（cwnd/rwnd 门控、分片）
    SK-->>DT: SendPacketWithStatus 回调
    DT->>TLS: transport_->SendPacket(...)  ← SCTP 报文进 DTLS record

    Note over App,TLS: ③ 接收
    TLS->>DT: OnTransportReadPacket（只收 kDtlsDecrypted）
    DT->>SK: ReceivePacket → Dispatch → HandleDataCommon
    SK->>SK: DataTracker::Observe + ReassemblyQueue::Add
    SK-->>DT: OnMessageReceived（经 CallbackDeferrer 延迟派发）
    DT-->>DC: DataChannelSink::OnDataReceived
    DC-->>App: observer_->OnMessage（ObserverAdapter 回信令线程）
```

## 3. 关键数据结构

| 类 / 结构体 | 所在文件:行 | 作用 |
|---|---|---|
| `DataChannelInit` | [data_channel_interface.h:39](../../../webrtc/api/data_channel_interface.h#L39-L75) | API 层配置：`ordered` / `maxRetransmitTime` / `maxRetransmits` / `protocol` / `negotiated` / `id` / `priority` |
| `DataChannelInterface` | [data_channel_interface.h:124](../../../webrtc/api/data_channel_interface.h#L124-L225) | 应用可见的纯接口；`Send`/`SendAsync`/`buffered_amount`/`MaxSendQueueSize` |
| `DataBuffer` | [data_channel_interface.h:81](../../../webrtc/api/data_channel_interface.h#L81-L93) | `CopyOnWriteBuffer data` + `bool binary`，只区分文本/二进制 |
| `SendDataParams` | [data_channel_transport_interface.h:41](../../../webrtc/api/transport/data_channel_transport_interface.h#L41-L61) | 内部发送参数：`ordered` / `max_rtx_count` / `max_rtx_ms`；**这里是 sematics 降维的地方** |
| `DataChannelSink` | [data_channel_transport_interface.h:64](../../../webrtc/api/transport/data_channel_transport_interface.h#L64-L102) | 传输层 → pc 层的回调集合（`OnDataReceived`/`OnReadyToSend`/`OnBufferedAmountLow`/`OnChannelClosing`） |
| `SctpOptions` | [sctp_transport_interface.h:159](../../../webrtc/api/sctp_transport_interface.h#L159-L179) | SDP 协商结果：`local_port`/`remote_port`/`max_message_size`/`max_sctp_streams`/`local_init` |
| `InternalDataChannelInit` | [sctp_data_channel.h:70-86](../../../webrtc/pc/sctp_data_channel.h#L70-L86) | 在 `DataChannelInit` 上补 `open_handshake_role` 与 `fallback_ssl_role`；`IsValid()` 在这里做互斥校验 |
| `SctpDataChannel` | [sctp_data_channel.h:142](../../../webrtc/pc/sctp_data_channel.h#L142-L339) | 网络线程上的真实实现（全部成员 `RTC_GUARDED_BY(network_thread_)`） |
| `SctpDataChannel::HandshakeState` | [sctp_data_channel.h:278](../../../webrtc/pc/sctp_data_channel.h#L278-L284) | DCEP 握手状态机：`Init`/`ShouldSendOpen`/`ShouldSendAck`/`WaitingForAck`/`Ready` |
| `SctpSidAllocator` | [sctp_data_channel.cc:133](../../../webrtc/pc/sctp_data_channel.cc#L133-L154) | SID 奇偶分配（DTLS client 偶、server 奇） |
| `DataChannelController` | [data_channel_controller.h:43](../../../webrtc/pc/data_channel_controller.h#L43-L195) | 信令/网络线程桥、SID 池、Open 消息入口；同时实现 `DataChannelSink` |
| `DcSctpTransport` | [dcsctp_transport.h:52](../../../webrtc/media/sctp/dcsctp_transport.h#L52-L172) | `SctpTransportInternal` 唯一实现，也是 `dcsctp::DcSctpSocketCallbacks` |
| `DcSctpSocketInterface` | [dcsctp_socket.h:526](../../../webrtc/net/dcsctp/public/dcsctp_socket.h#L526-L680) | **dcsctp 的公开 API 分界线**（`Send`/`ReceivePacket`/`HandleTimeout`/`ResetStreams`/`GetMetrics`） |
| `SendOptions` | [dcsctp_socket.h:46](../../../webrtc/net/dcsctp/public/dcsctp_socket.h#L46-L63) | `IsUnordered` + `lifetime` + `max_retransmissions`（PR-SCTP 的真正开关） |
| `DcSctpSocket::State` | [dcsctp_socket.h:117](../../../webrtc/net/dcsctp/socket/dcsctp_socket.h#L117-L127) | 内部关联状态：`kClosed`/`kCookieWait`/`kCookieEchoed`/`kEstablished`/`kShutdown*` |
| `TransmissionControlBlock` | [transmission_control_block.h:47](../../../webrtc/net/dcsctp/socket/transmission_control_block.h#L47-L205) | TCB：一条关联的全部资源与五个子状态机 |
| `Capabilities` | [capabilities.h:22](../../../webrtc/net/dcsctp/socket/capabilities.h#L22-L63) | 协商结果：`partial_reliability`/`message_interleaving`/`reconfig`/`zero_checksum` |
| `RetransmissionQueue` | [retransmission_queue.h:47](../../../webrtc/net/dcsctp/tx/retransmission_queue.h#L47-L255) | 发送侧：重传 + **SCTP 自己的拥塞控制**（`cwnd_`/`ssthresh_`/`rwnd_`） |
| `RRSendQueue` | [rr_send_queue.h:57](../../../webrtc/net/dcsctp/tx/rr_send_queue.h#L57-L114) | 按流轮转的消息队列，负责分片与 SSN/MID 分配 |
| `OutstandingData` | [outstanding_data.h:42](../../../webrtc/net/dcsctp/tx/outstanding_data.h#L42-L339) | 在途 chunk 状态、NACK 计数、PR-SCTP abandon 判定 |
| `ReassemblyQueue` | [reassembly_queue.h:65](../../../webrtc/net/dcsctp/rx/reassembly_queue.h#L65-L163) | 接收侧重组 + 5MiB 上限 + 0.9 水位线 |
| `TraditionalReassemblyStreams` | [traditional_reassembly_streams.h:31](../../../webrtc/net/dcsctp/rx/traditional_reassembly_streams.h#L31-L91) | `OrderedStream`（按 SSN）与 `UnorderedStream`（按 TSN）两套重组 |
| `DataTracker` | [data_tracker.h:37](../../../webrtc/net/dcsctp/rx/data_tracker.h#L37-L106) | 收包 TSN 记帐、gap-ack-block、delayed-ack |
| `StreamResetHandler` | [stream_reset_handler.h:64](../../../webrtc/net/dcsctp/socket/stream_reset_handler.h#L64) | RFC6525 RE-CONFIG，DataChannel 关闭的实现基础 |
| `DatagramConnectionInternal` | [datagram_connection_internal.h:47](../../../webrtc/pc/datagram_connection_internal.h#L47-L130) | 2025 年的新东西，**与 DataChannel 无关**（见 §6） |

## 4. 逐步走查

### Step 1 · API 层：`DataChannelInit` 的字段到底映射成什么

`DataChannelInit` 有 7 个字段，但**真正进入 SCTP 的只有 3 个**：
`ordered`、`maxRetransmits`、`maxRetransmitTime`。见
[data_channel_interface.h:39-75](../../../webrtc/api/data_channel_interface.h#L39-L75)。

三条最容易讲错的语义：

1. **`reliable` 是死字段。** 它标着 `Deprecated`，全仓库**没有任何一处读取** `config.reliable`
   （`grep -rn "config.reliable\|->reliable" pc/ api/` 无命中，除 unittest）。
   `SctpDataChannel::reliable()` 是**算出来的**：
   [sctp_data_channel.cc:403-406](../../../webrtc/pc/sctp_data_channel.cc#L403-L406)
   就是 `return !max_retransmits_ && !max_retransmit_time_;`。
2. **`reliable` 与 `ordered` 是两个正交维度**，唯一把它们合起来的地方是 DCEP 的 1 字节
   `channel_type`（高 bit = unordered，低 bit 选 PR 参数种类）：
   [sctp_utils.cc:32-39](../../../webrtc/pc/sctp_utils.cc#L32-L39)
   ——`0x00/0x01/0x02` 是 ordered + 可靠/N 次重传/时限，
   `0x80/0x81/0x82` 是 unordered 的同样三档。
   编码在 [sctp_utils.cc:178-198](../../../webrtc/pc/sctp_utils.cc#L178-L198)，解码在
   [sctp_utils.cc:118-137](../../../webrtc/pc/sctp_utils.cc#L118-L137)。
3. **`maxRetransmits` / `maxRetransmitTime` 互斥，且被夹到 16 位**：
   构造函数里负值当"未设置"、超过 65535 截断
   [sctp_data_channel.cc:92-113](../../../webrtc/pc/sctp_data_channel.cc#L92-L113)，
   互斥校验在 [sctp_data_channel.cc:126-128](../../../webrtc/pc/sctp_data_channel.cc#L126-L128)。
   夹取不是可有可无的：`MaxRetransmits` 的类型就是 `uint16_t`
   [types.h:127-135](../../../webrtc/net/dcsctp/public/types.h#L127-L135)，且
   `NoLimit()` 就是 `uint16_t` 的 `65535` —— 所以 **`maxRetransmits=65535` 语义上等价于"无限重传"**。

**两套语义 → SCTP 的映射表**（这是最容易讲错的地方）：

| JS/C++ API | DCEP channel_type | `SendDataParams` | `dcsctp::SendOptions` | SCTP 线上行为 |
|---|---|---|---|---|
| `ordered=true`，都不设（默认） | `0x00` | 无 `max_rtx_*` | `unordered=false`, `max_retransmissions=nullopt` | 完全可靠、有序（按 SSN 重组） |
| `ordered=true, maxRetransmits=N` | `0x01` | `max_rtx_count=N` | `max_retransmissions=N` | PR-SCTP：N 次重传后 abandon，发 FORWARD-TSN |
| `ordered=true, maxRetransmitTime=M` | `0x02` | `max_rtx_ms=M` | `lifetime=DurationMs(M)` | PR-SCTP：超时后 abandon |
| `ordered=false`，都不设 | `0x80` | — | `unordered=true` | 有序变为无序，但仍**完全可靠** |
| `ordered=false, maxRetransmits=N` | `0x81` | `max_rtx_count=N` | `unordered=true, max_retransmissions=N` | 无序 + 部分可靠（**用户问题的配置**） |
| `ordered=false, maxRetransmitTime=M` | `0x82` | `max_rtx_ms=M` | `unordered=true, lifetime=M` | 无序 + 部分可靠 |

关键点：**`ordered=false` 不等于"不可靠"，`maxRetransmits` 才控制可靠性**。
`ordered=false` 只影响接收侧的重组策略：`UnorderedStream` 按 TSN 直接组装（不排队等 SSN），
`OrderedStream` 必须等 `next_ssn_` 连续
（[traditional_reassembly_streams.cc:91-107](../../../webrtc/net/dcsctp/rx/traditional_reassembly_streams.cc#L91-L107) 对比
[traditional_reassembly_streams.cc:184-205](../../../webrtc/net/dcsctp/rx/traditional_reassembly_streams.cc#L184-L205)）。

### Step 2 · 创建：从 `PeerConnection` 到 `DcSctpTransport`

线程：**入口在信令线程，落点在网络线程**。

1. `PeerConnection::CreateDataChannelOrError`（信令线程）
   [peer_connection.cc:1425-1470](../../../webrtc/pc/peer_connection.cc#L1425-L1470)：
   把 `DataChannelInit` 包成 `InternalDataChannelInit`，并塞入
   `fallback_ssl_role = sdp_handler_->GuessSslRole()`
   （[peer_connection.cc:1443](../../../webrtc/pc/peer_connection.cc#L1443)）——
   为"DTLS 角色未定就得先分 SID"兜底。
2. `InternalCreateDataChannelWithProxy`（信令线程）
   [data_channel_controller.cc:484-521](../../../webrtc/pc/data_channel_controller.cc#L484-L521)
   用 `network_thread()->BlockingCall` 切到网络线程，返回后包一层 `DataChannelProxy`
   （[sctp_data_channel.cc:259-266](../../../webrtc/pc/sctp_data_channel.cc#L259-L266)）。
3. 网络线程里 `CreateDataChannel`
   [data_channel_controller.cc:436-482](../../../webrtc/pc/data_channel_controller.cc#L436-L482)：
   `ReserveOrAllocateSid` → `AddSctpDataStream`（→ `OpenChannel` → `OpenStream`，
   只登记 `stream_states_`，不产生线上流量）→ `SctpDataChannel::Create`。
   SID 分配见 [data_channel_controller.cc:390-433](../../../webrtc/pc/data_channel_controller.cc#L390-L433)：
   `AllocateSid` 从 `(role==SSL_CLIENT) ? 0 : 1` 起**步长 2**
   （[sctp_data_channel.cc:135-141](../../../webrtc/pc/sctp_data_channel.cc#L135-L141)），两端不撞号。
4. 一个**反直觉的覆盖**：`InternalDataChannelInit` 构造时若 `negotiated==false`
   就强制 `id = -1`（[sctp_data_channel.cc:84-91](../../../webrtc/pc/sctp_data_channel.cc#L84-L91)），
   即**非协商模式的 `id` 一定被忽略**，由 in-band 分配决定。

### Step 3 · SDP 协商：`m=application` 出现后才有 transport

线程：`ApplyDescription_n` 上的注解是 `RTC_RUN_ON(network_thread_)`
（[jsep_transport_controller.h:387-391](../../../webrtc/pc/jsep_transport_controller.h#L387-L391)）。

1. 协议类型判定：`MediaProtocolType::kSctp` 表示"这一段用 SCTP"
   （[session_description.h:486-493](../../../webrtc/pc/session_description.h#L486-L493)）。
2. `MaybeCreateJsepTransport` 对**每个非 rejected 且是 bundle 首 mid 的 m-line** 建 transport
   （[jsep_transport_controller.cc:874-884](../../../webrtc/pc/jsep_transport_controller.cc#L874-L884)），
   并且**无条件**创建一个 SCTP 栈（只要 factory 存在，
   [jsep_transport_controller.cc:1350-1354](../../../webrtc/pc/jsep_transport_controller.cc#L1350-L1354)）。
   注意：**这里并不检查 `content_info.type == kSctp`**，`m=audio` 的 transport 上也挂着 SCTP 栈，
   只是后来没人 `Start` 它。这是一个容易看漏的点。
3. `SctpTransportFactory::CreateSctpTransport` 只认 `WEBRTC_HAVE_DCSCTP`
   （[sctp_transport_factory.cc:34-43](../../../webrtc/media/sctp/sctp_transport_factory.cc#L34-L43)），
   **没有 usrsctp 分支**，编译开关关掉就直接返回 `nullptr`。
4. `JsepTransport` 构造时把 `SctpTransportInternal` 包成 ref-counted 的 `pc::SctpTransport`
   （[jsep_transport.cc:96-100](../../../webrtc/pc/jsep_transport.cc#L96-L100)）。
5. 真正的 `Start` 要等**本地+远端描述都齐**
   （[sdp_offer_answer.cc:6094-6121](../../../webrtc/pc/sdp_offer_answer.cc#L6094-L6121)）：
   组装 `SctpOptions`，`max_message_size` 取两端 SDP 的 **min**（远端为 0 表示"随便"）。
6. `PeerConnection::StartSctpTransport`（信令线程）派到网络线程
   （[peer_connection.cc:3234-3253](../../../webrtc/pc/peer_connection.cc#L3234-L3253)）→
   `SctpTransport::Start`（[sctp_transport.cc:174-186](../../../webrtc/pc/sctp_transport.cc#L174-L186)）→
   `DcSctpTransport::Start`（[dcsctp_transport.cc:198-262](../../../webrtc/media/sctp/dcsctp_transport.cc#L198-L262)）。
7. `PeerConnection::SetupDataChannelTransport_n`
   （[peer_connection.cc:2792-2825](../../../webrtc/pc/peer_connection.cc#L2792-L2825)）经
   `JsepTransportController::GetDataChannelTransport`
   （[jsep_transport_controller.cc:269-277](../../../webrtc/pc/jsep_transport_controller.cc#L269-L277)）
   拿到 `DataChannelTransportInterface*`（即那个 `pc::SctpTransport`），
   再交给 `DataChannelController::SetupDataChannelTransport_n`。

> **SCTP 端口**：`kSctpDefaultPort = 5000`
> （[sctp_transport_interface.h:41](../../../webrtc/api/sctp_transport_interface.h#L41)），
> SDP 里写成 `a=sctp-port`（属性名常量见
> [webrtc_sdp.cc:130-131](../../../webrtc/api/webrtc_sdp.cc#L130-L131)）。
> 它**不是 IP 层端口**，只用于 SCTP 头里的源/目的端口字段。

### Step 4 · DCEP 握手：in-band vs negotiated out-of-band

两条路的唯一分叉在构造函数里，看 `open_handshake_role`
（[sctp_data_channel.cc:302-312](../../../webrtc/pc/sctp_data_channel.cc#L302-L312)）：

| 场景 | `open_handshake_role` | 初始 `handshake_state_` | 是否发 DCEP |
|---|---|---|---|
| `negotiated=false`（默认，in-band） | `kOpener` | `kHandshakeShouldSendOpen` | 发 `DATA_CHANNEL_OPEN (0x03)`，等 `0x02` |
| 收到远端 OPEN（in-band 应答侧） | `kAcker` | `kHandshakeShouldSendAck` | 发 `DATA_CHANNEL_OPEN_ACK (0x02)` |
| `negotiated=true`（out-of-band） | `kNone` | `kHandshakeReady` | **一个字节都不发**，直接用 `id` |

- DCEP 消息类型定义：[sctp_utils.cc:29-30](../../../webrtc/pc/sctp_utils.cc#L29-L30)。
- 发送时机：`UpdateState()` 在 `kConnecting` 分支里写 OPEN/OPEN_ACK
  [sctp_data_channel.cc:808-822](../../../webrtc/pc/sctp_data_channel.cc#L808-L822)。
- 接收侧：`DataChannelController::OnDataReceived` 先问 `HandleOpenMessage_n`
  （[data_channel_controller.cc:194](../../../webrtc/pc/data_channel_controller.cc#L194)），
  后者解析后**新建**一个 `SctpDataChannel` 并 post 到信令线程触发 `OnDataChannel`
  （[data_channel_controller.cc:327-364](../../../webrtc/pc/data_channel_controller.cc#L327-L364)、
  [data_channel_controller.cc:366-387](../../../webrtc/pc/data_channel_controller.cc#L366-L387)）。
- **OPEN 消息永远按 ordered 发**：`send_params.ordered = ordered_ || is_open_message`
  （[sctp_data_channel.cc:1002](../../../webrtc/pc/sctp_data_channel.cc#L1002)），
  且 `kControl` 类型不带任何 `max_rtx_*`，所以**控制消息总是完全可靠有序**，
  哪怕这条 channel 是 `ordered=false, maxRetransmits=0`。

### Step 5 · 发送路径：`SendAsync` → DTLS

线程：**一路在网络线程**。`SctpDataChannel` 的所有方法都带
`RTC_DCHECK_RUN_ON(network_thread_)`，例如
[sctp_data_channel.cc:947](../../../webrtc/pc/sctp_data_channel.cc#L947)；
`DataChannelController::SendData` 同样
[data_channel_controller.cc:92](../../../webrtc/pc/data_channel_controller.cc#L92)。

1. `SendAsync` **无条件 PostTask 到网络线程**，即使当前就是网络线程
   （[sctp_data_channel.cc:568-591](../../../webrtc/pc/sctp_data_channel.cc#L568-L591)）——
   注释说明理由是 Android 调用线程不确定、且可能从 `on_complete` 重入。
   `Send()`（同步版）是 `BYPASS_PROXY_METHOD1`，由 proxy marshal 到 secondary 线程
   （[sctp_data_channel.cc:71](../../../webrtc/pc/sctp_data_channel.cc#L71)）。
2. `SendImpl`：先 `expected_buffer_amount_ += buffer.size()`（**失败也加**，注释明说），
   再检查 `state_ == kOpen`，然后 `SendDataMessage(buffer, true)`
   （[sctp_data_channel.cc:547-566](../../../webrtc/pc/sctp_data_channel.cc#L547-L566)）。
3. `SendDataMessage` 组装 `SendDataParams`
   （[sctp_data_channel.cc:947-987](../../../webrtc/pc/sctp_data_channel.cc#L947-L987)）：
   `ordered = ordered_`，但**握手未完成时 unordered 通道被迫 ordered**（详见坑 2）；
   `max_rtx_count = max_retransmits_`、`max_rtx_ms = max_retransmit_time_`。
4. `DataChannelController::SendData` → `data_channel_transport_->SendData`
   （[data_channel_controller.cc:89-108](../../../webrtc/pc/data_channel_controller.cc#L89-L108)）。
   `SctpTransport::SendData` 是纯转发
   （[sctp_transport.cc:96-101](../../../webrtc/pc/sctp_transport.cc#L96-L101)）。
5. `DcSctpTransport::SendData`
   （[dcsctp_transport.cc:311-400](../../../webrtc/media/sctp/dcsctp_transport.cc#L311-L400)）做四件事：
   - 拒绝未 Open / 正在关闭的流（`stream_states_` 查表，返回 `INVALID_STATE`）；
   - 拒绝超过 `max_message_size` 的消息，返回 **`INVALID_RANGE`**
     （[dcsctp_transport.cc:347-355](../../../webrtc/media/sctp/dcsctp_transport.cc#L347-L355)）；
   - 空消息补一个 `'\0'` 并改用 `kStringEmpty(56)`/`kBinaryEmpty(57)` PPID
     （[dcsctp_transport.cc:359-366](../../../webrtc/media/sctp/dcsctp_transport.cc#L359-L366)）；
   - `SendOptions` 映射：`unordered = IsUnordered(!params.ordered)`、
     `lifetime = DurationMs(*max_rtx_ms)`、`max_retransmissions = *max_rtx_count`
     （[dcsctp_transport.cc:373-384](../../../webrtc/media/sctp/dcsctp_transport.cc#L373-L384)）；
     PPID 常量见 [dcsctp_transport.cc:71-81](../../../webrtc/media/sctp/dcsctp_transport.cc#L71-L81)。
6. `DcSctpSocket::Send`（[dcsctp_socket.cc:544-557](../../../webrtc/net/dcsctp/socket/dcsctp_socket.cc#L544-L557)）：
   `InternalSend` 校验 → `send_queue_.Add` → `tcb_->SendBufferedPackets(now)`。
   校验的拒绝条件在 [dcsctp_socket.cc:580-623](../../../webrtc/net/dcsctp/socket/dcsctp_socket.cc#L580-L623)：
   空、超 `max_message_size`、shutdown 中、**发送缓冲区满**。
7. `SendBufferedPackets`
   （[transmission_control_block.cc:245-313](../../../webrtc/net/dcsctp/socket/transmission_control_block.cc#L245-L313)）
   是 `for (packet_idx < options_.max_burst)` 循环：第一包搭 SACK / FORWARD-TSN / RE-CONFIG，
   然后 `retransmission_queue_.GetChunksToSend(now, builder.bytes_remaining())` 填 DATA/I-DATA。
8. `DcSctpTransport::SendPacketWithStatus`
   （[dcsctp_transport.cc:448-484](../../../webrtc/media/sctp/dcsctp_transport.cc#L448-L484)）：
   先比 MTU（`options().mtu`，默认 `kMaxSafeMTUSize=1191`，
   [dcsctp_options.h:36](../../../webrtc/net/dcsctp/public/dcsctp_options.h#L36-L36)），
   再 `transport_->SendPacket(...)` 交给 **DTLS**。返回值三分：
   `kSuccess` / `kTemporaryFailure`（`IsBlockingError`）/ `kError`。

### Step 6 · 五个状态机的分工（不要逐文件看）

| # | 状态机 | 归属 | 关键行 |
|---|---|---|---|
| 1 | **关联状态**（INIT/COOKIE/ESTABLISHED/SHUTDOWN） | `DcSctpSocket::state_` | [dcsctp_socket.h:117-127](../../../webrtc/net/dcsctp/socket/dcsctp_socket.h#L117-L127)、`Connect` [dcsctp_socket.cc:307-328](../../../webrtc/net/dcsctp/socket/dcsctp_socket.cc#L307-L328) |
| 2 | **发送排队/分片**（流轮转 + 分片 + PR 参数下传） | `RRSendQueue` + `StreamScheduler` | `Produce` [rr_send_queue.cc:216-290](../../../webrtc/net/dcsctp/tx/rr_send_queue.cc#L216-L290) |
| 3 | **重传 + 拥塞控制** | `RetransmissionQueue` + `OutstandingData` | `GetChunksToSend` [retransmission_queue.cc:456-553](../../../webrtc/net/dcsctp/tx/retransmission_queue.cc#L456-L553) |
| 4 | **接收 TSN 记帐 + 重组** | `DataTracker` + `ReassemblyQueue` | `HandleDataCommon` [dcsctp_socket.cc:1135-1201](../../../webrtc/net/dcsctp/socket/dcsctp_socket.cc#L1135-L1201) |
| 5 | **流复位 / 心跳** | `StreamResetHandler` + `HeartbeatHandler` | `ResetStreams` [dcsctp_socket.cc:625-645](../../../webrtc/net/dcsctp/socket/dcsctp_socket.cc#L625-L645) |

公开 API 与内部状态机的分界线很清楚：`net/dcsctp/public/` 下的
`DcSctpSocketInterface`（[dcsctp_socket.h:526](../../../webrtc/net/dcsctp/public/dcsctp_socket.h#L526-L680)）
只有 15 个虚函数左右，全部是"喂包/取消息/超时/发消息/复位/指标/迁移"；
`net/dcsctp/socket/dcsctp_socket.h` 里的 `Handle*` 系列（[dcsctp_socket.h:200-260](../../../webrtc/net/dcsctp/socket/dcsctp_socket.h#L200-L260)）
才是内部派发，外部完全看不到。

### Step 7 · 可靠性：PR-SCTP、T3-rtx、delayed-SACK、SCTP 自己的 CC

**PR-SCTP 的协商**：INIT 里带 `ForwardTsnSupportedParameter` + `SupportedExtensions` 里的
FORWARD-TSN chunk type（[dcsctp_socket.cc:134-154](../../../webrtc/net/dcsctp/socket/dcsctp_socket.cc#L134-L154)），
对端能力解析在 [dcsctp_socket.cc:99-132](../../../webrtc/net/dcsctp/socket/dcsctp_socket.cc#L99-L132)。
最终 `Capabilities::partial_reliability` 是**双方都支持**才为 true
（[capabilities.h:41-62](../../../webrtc/net/dcsctp/socket/capabilities.h#L41-L62)）。
`DcSctpOptions::enable_partial_reliability` 默认 `true`
（[dcsctp_options.h:211](../../../webrtc/net/dcsctp/public/dcsctp_options.h#L211)）。

**abandon 判据**在 `OutstandingData::Item::Nack`
（[outstanding_data.cc:55-71](../../../webrtc/net/dcsctp/tx/outstanding_data.cc#L55-L71)）：
仅当 `num_retransmissions_ < *max_retransmissions_ && !has_expired(now)` 才安排重传，
否则 `Abandon()`。
`max_retransmissions = 0` 时 `0 < 0` 恒假 → **第一次被判丢就立即 abandon**。
被 abandon 的 chunk 攒在队首，`ShouldSendForwardTsn` 为 true
（[outstanding_data.cc:594-599](../../../webrtc/net/dcsctp/tx/outstanding_data.cc#L594-L599)），
于是发 FORWARD-TSN（[outstanding_data.cc:601-625](../../../webrtc/net/dcsctp/tx/outstanding_data.cc#L601-L625)）。
注意 `CreateForwardTsn` 只对**有序流**记录 `skipped_streams` 的 SSN；无序流的丢弃靠接收端
`EraseTo(new_cumulative_tsn)` 手工扫
（[traditional_reassembly_streams.cc:289-306](../../../webrtc/net/dcsctp/rx/traditional_reassembly_streams.cc#L289-L306)）。

**定时器**（两个，都在 TCB 里创建，[transmission_control_block.cc:74-91](../../../webrtc/net/dcsctp/socket/transmission_control_block.cc#L74-L91)）：
- `t3-rtx`：`rto_initial=500ms`（[dcsctp_options.h:113](../../../webrtc/net/dcsctp/public/dcsctp_options.h#L113)），
  指数退避，**退避上限被 WebRTC 改成 3000ms**
  （`kMaxTimerBackoffDuration`，[dcsctp_transport.cc:68-69](../../../webrtc/media/sctp/dcsctp_transport.cc#L68-L69) → `CreateDcSctpOptions` [dcsctp_transport.cc:808](../../../webrtc/media/sctp/dcsctp_transport.cc#L808)）。
  到期 → `NackAll` + `cwnd = 1*MTU`
  （[retransmission_queue.cc:359-400](../../../webrtc/net/dcsctp/tx/retransmission_queue.cc#L359-L400)）。
  **`max_restarts=nullopt`，且 `max_retransmissions=nullopt`**（[dcsctp_transport.cc:810](../../../webrtc/media/sctp/dcsctp_transport.cc#L810)），
  所以 WebRTC **永远不会因重传超限而关掉关联**。
- `delayed-ack`：`delayed_ack_max_timeout=200ms`，但会被 RTT 修正为 `min(rto/2, 200ms)`
  （[transmission_control_block.cc:136-138](../../../webrtc/net/dcsctp/socket/transmission_control_block.cc#L136-L138)），
  到期 → `MaybeSendSack`
  （[transmission_control_block.cc:158-171](../../../webrtc/net/dcsctp/socket/transmission_control_block.cc#L158-L171)）。

**拥塞控制 —— 与 07 的媒体 CC 毫无关系**。SCTP 的 CC 就写在
`RetransmissionQueue` 里（类注释明说 [retransmission_queue.h:44-46](../../../webrtc/net/dcsctp/tx/retransmission_queue.h#L44-L46)）：
- 初值 `cwnd_ = cwnd_mtus_initial(=10) * mtu`，`rwnd_ = a_rwnd`，`ssthresh_ = rwnd_`
  （[retransmission_queue.cc:72-78](../../../webrtc/net/dcsctp/tx/retransmission_queue.cc#L72-L78)）；
- 慢启动 + 拥塞避免 + fast recovery，`phase()` 用 `cwnd_ <= ssthresh_` 判定
  （[retransmission_queue.h:210-214](../../../webrtc/net/dcsctp/tx/retransmission_queue.h#L210-L214)）；
- 丢包：`ssthresh_ = max(cwnd_/2, cwnd_mtus_min(=4)*mtu)`，`cwnd_ = ssthresh_`
  （[retransmission_queue.cc:165-181](../../../webrtc/net/dcsctp/tx/retransmission_queue.cc#L165-L181)）；
- **没有 BBR/GCC/Cubic**，只有 RFC4960 的经典 Reno 型算法。

### Step 8 · 接收路径：完整 user message 怎么交上去

1. `DcSctpTransport::OnTransportReadPacket`
   （[dcsctp_transport.cc:744-774](../../../webrtc/media/sctp/dcsctp_transport.cc#L744-L774)）：
   **只处理 `decryption_info() == kDtlsDecrypted` 的包**，其它直接丢（注释还挂着
   `bugs.webrtc.org/517079993 follow RFC 7983 design` 的 TODO）。
2. `DcSctpSocket::ReceivePacket`
   （[dcsctp_socket.cc:845-893](../../../webrtc/net/dcsctp/socket/dcsctp_socket.cc#L845-L893)）：
   `SctpPacket::Parse` → `ValidatePacket`（verification tag）→ 逐 chunk `Dispatch` →
   最后 `data_tracker().ObservePacketEnd()` + `MaybeSendSack()`。
3. `HandleDataCommon`
   （[dcsctp_socket.cc:1135-1201](../../../webrtc/net/dcsctp/socket/dcsctp_socket.cc#L1135-L1201)）：
   **先查重组队列是否满/超水位**，再 `DataTracker::Observe(tsn, immediate_ack)`，
   成功才 `reassembly_queue().Add(tsn, data)` 并 `MaybeDeliverMessages()`。
4. 重组：`ReassemblyQueue::Add` → `TraditionalReassemblyStreams::Add`
   （[reassembly_queue.cc:72-107](../../../webrtc/net/dcsctp/rx/reassembly_queue.cc#L72-L107)）：
   `data.is_unordered` 决定进 `UnorderedStream` 还是 `OrderedStream`。
   组装完成时回调 `AddReassembledMessage`
   （[reassembly_queue.cc:175-189](../../../webrtc/net/dcsctp/rx/reassembly_queue.cc#L175-L189)）。
5. 交付：`MaybeDeliverMessages`
   （[dcsctp_socket.cc:1561-1574](../../../webrtc/net/dcsctp/socket/dcsctp_socket.cc#L1561-L1574)）
   循环 `GetNextMessage()` → `callbacks_.OnMessageReceived`。
   若开了 `enable_receive_pull_mode` 则只调 `OnMessageReady()`，由上层 `GetNextMessage()` 拉取
   （默认关闭，[dcsctp_options.h:92](../../../webrtc/net/dcsctp/public/dcsctp_options.h#L92)）。
6. `DcSctpTransport::OnMessageReceived`
   （[dcsctp_transport.cc:516-539](../../../webrtc/media/sctp/dcsctp_transport.cc#L516-L539)）：
   `ToDataMessageType(ppid)` 反查类型，**未知 PPID 静默丢弃**；空消息按 `IsEmptyPPID` 清空 buffer。
7. `DataChannelController::OnDataReceived` → `SctpDataChannel::OnDataReceived`
   （[sctp_data_channel.cc:695-753](../../../webrtc/pc/sctp_data_channel.cc#L695-L753)）：
   `kControl` 走 OPEN_ACK 解析，数据走 `observer_->OnMessage`；
   若 channel 还没 `kOpen` 就进 `queued_received_data_`（上限 16MiB，
   [sctp_data_channel.cc:47](../../../webrtc/pc/sctp_data_channel.cc#L47-L47)）。

> **重要**：`CallbackDeferrer` 会让所有 `On*` 回调**延后到公开 API 返回前才触发**
> （[callback_deferrer.h:30-58](../../../webrtc/net/dcsctp/socket/callback_deferrer.h#L30-L58)），
> 目的是保证回调里可以安全重入库。所以 `OnMessageReceived` 的调用栈深度和
> `ReceivePacket` 的返回点不是直观对应关系。

### Step 9 · 流量控制：rwnd + send buffer，以及"发太快"的真实后果

这是 DataChannel 最常被问的问题，答案分三层：

**第一层：接收窗口 `rwnd`（接收端不读 → 发送端停）**
- 接收端在 SACK 里报 `a_rwnd = reassembly_queue().remaining_bytes()`
  （[transmission_control_block.cc:164-171](../../../webrtc/net/dcsctp/socket/transmission_control_block.cc#L164-L171)）。
- `ReassemblyQueue` 上限 `max_receiver_window_buffer_size = 5 MiB`，水位线 `0.9 * max`
  （[reassembly_queue.h:69](../../../webrtc/net/dcsctp/rx/reassembly_queue.h#L69-L69)，
  [reassembly_queue.cc:59-70](../../../webrtc/net/dcsctp/rx/reassembly_queue.cc#L59-L70)）。
- 发送端 `UpdateReceiverWindow`：`rwnd_ = a_rwnd - unacked_payload_bytes`，负则 0
  （[retransmission_queue.cc:202-206](../../../webrtc/net/dcsctp/tx/retransmission_queue.cc#L202-L206)）。
- `GetChunksToSend` 用 `min(cwnd 剩余, rwnd, 包剩余空间)` 作为预算
  （[retransmission_queue.cc:466-482](../../../webrtc/net/dcsctp/tx/retransmission_queue.cc#L466-L482)）。
  **但有一个 RFC4960 §6.1 的例外**：`unacked_items()==0` 时强制允许一个 MTU，
  即 rwnd=0 也还能塞一个 chunk。

**第二层：send buffer（应用不读 bufferedAmount → 发送端拒收）**
WebRTC 把 dcsctp 的两个默认值都改掉了（[dcsctp_transport.cc:812-816](../../../webrtc/media/sctp/dcsctp_transport.cc#L812-L816)）：
`per_stream_send_queue_limit = MaxSendQueueSize()`（= 16 MiB，
[data_channel_interface.cc:48-50](../../../webrtc/api/data_channel_interface.cc#L48-L50)），
`max_send_buffer_size = numeric_limits<size_t>::max()`。
即**全局缓冲不设限，每条流 16 MiB**。超了就
`kErrorResourceExhaustion`（[dcsctp_socket.cc:612-621](../../../webrtc/net/dcsctp/socket/dcsctp_socket.cc#L612-L621)）。

**第三层：`RESOURCE_EXHAUSTED` 之后会发生什么 —— 这是最反直觉的一条**

`DcSctpTransport::SendData` 把 `kErrorResourceExhaustion` 映射成 `RESOURCE_EXHAUSTED`
并清 `ready_to_send_data_`（[dcsctp_transport.cc:390-392](../../../webrtc/media/sctp/dcsctp_transport.cc#L390-L392)）。
回到 `SctpDataChannel::SendDataMessage`，**任何非 OK 的 error 都会走
`CloseAbruptlyWithError`**（[sctp_data_channel.cc:977-986](../../../webrtc/pc/sctp_data_channel.cc#L977-L986)），
即**整条 channel 被关掉**，而不是把消息排队。
注意第二个参数 `queue_if_blocked` **是死参数**，函数体里根本没用到
（[sctp_data_channel.cc:947-948](../../../webrtc/pc/sctp_data_channel.cc#L947-L948)）——
"遇到阻塞就排队"的机制在 dcsctp 迁移后已经不存在了。

## 5. 必答：`ordered=false, maxRetransmits=0` 发 1MB 会怎样？

### 5.1 先看会不会被直接拒掉（默认配置下 **是**）

默认 SDP 协商出来的 `max_message_size` 是 **256 KiB**：
- offer 端写死 `kSctpSendBufferSize = 256*1024`
  （[media_session.cc:1388](../../../webrtc/pc/media_session.cc#L1388-L1388)、
  [sctp_transport_interface.h:156](../../../webrtc/api/sctp_transport_interface.h#L156-L156)）；
- answer 端取 min（[media_session.cc:1614-1619](../../../webrtc/pc/media_session.cc#L1614-L1619)）；
- `StartSctpTransport` 再取两端 min（[sdp_offer_answer.cc:6100-6109](../../../webrtc/pc/sdp_offer_answer.cc#L6100-L6109)）。

1 MB > 256 KiB，于是：
`DcSctpTransport::SendData` 在
[dcsctp_transport.cc:347-355](../../../webrtc/media/sctp/dcsctp_transport.cc#L347-L355) 返回
`RTCError(RTCErrorType::INVALID_RANGE)` → `SendDataMessage` 判 `!error_.ok()` →
`CloseAbruptlyWithError` → **DataChannel 直接进入 kClosing→kClosed**。

而 `DataChannelInterface::Send` 的文档说的是"返回 false"
（[data_channel_interface.h:198-206](../../../webrtc/api/data_channel_interface.h#L198-L206)），
并没写"会关掉通道"——这是文档与实现不一致的地方。

> 想让 1MB 走通，必须显式协商更大的 `a=max-message-size`（对端写 0 表示"任意"，
> 但本地仍会用 256 KiB，见 [sdp_offer_answer.cc:6103-6104](../../../webrtc/pc/sdp_offer_answer.cc#L6103-L6104)）。

### 5.2 假设 `max_message_size >= 1MB`，正常路径经过哪些函数

`SendAsync`(:568) → `SendImpl`(:547) → `SendDataMessage`(:947) →
`DataChannelController::SendData`(data_channel_controller.cc:89) →
`SctpTransport::SendData`(sctp_transport.cc:96) →
`DcSctpTransport::SendData`(dcsctp_transport.cc:311) →
`DcSctpSocket::Send`(dcsctp_socket.cc:544) → `InternalSend`(:580) →
`RRSendQueue::Add`(rr_send_queue.cc:430) → `TCB::SendBufferedPackets`
(transmission_control_block.cc:245) → `RetransmissionQueue::GetChunksToSend`
(retransmission_queue.cc:456) → `OutgoingStream::Produce`(rr_send_queue.cc:216，**分片**) →
`OutstandingData::Insert`(outstanding_data.cc:500) → `PacketSender::Send`
(packet_sender.cc:28) → `DcSctpTransport::SendPacketWithStatus`(dcsctp_transport.cc:448) →
`DtlsTransportInternal::SendPacket`。

1MB 会被切成约 `1MB / (1191-12-16) ≈ 900` 个 fragment（MTU 1191 减去
`SctpPacket::kHeaderSize=12`、`DataChunk::kHeaderSize=16`）。
初版 `cwnd = 10 * 1191 ≈ 11.6 KB`，所以首轮只发约 10 个包，其余留在 `RRSendQueue`。

### 5.3 接收端不读、窗口满了，发送端会怎样

1. 接收端仍会把数据 SACK 掉（数据进了 `ReassemblyQueue` 就算收到），但
   `a_rwnd` 随 `queued_bytes_` 上升而下降 → 发送端 `rwnd_` 归零。
2. 发送端 `GetChunksToSend` 的 `max_bytes` 变成 0（只剩 RFC4960 §6.1 那一个 chunk 的例外），
   `Produce` 返回空 → 停止发送。**此时数据没丢，只是堆在 `RRSendQueue` 里**，
   `buffered_amount()` 持续上涨，应用应据此限流。
3. 涨到 16 MiB（`per_stream_send_queue_limit`）后，`InternalSend` 返回
   `kErrorResourceExhaustion`；如果这条消息正是在这个点上被拒，会触发 §4 Step 9 第三层的
   **整条 channel 被 `CloseAbruptlyWithError` 关闭**。
4. 如果接收端 `ReassemblyQueue` 到了 5 MiB 硬顶
   （[dcsctp_socket.cc:1157-1176](../../../webrtc/net/dcsctp/socket/dcsctp_socket.cc#L1157-L1176)）：
   - 若有已组装但应用没取的消息 → **静默丢弃新到的 DATA chunk**，直接 `return`；
   - 若没有待取消息 → 发 `ABORT(OutOfResource)` 并 `InternalClose`，整条关联死掉。
5. 被静默丢弃的 chunk，在发送端表现为 t3-rtx 到期 → `NackAll`
   （[retransmission_queue.cc:388](../../../webrtc/net/dcsctp/tx/retransmission_queue.cc#L388)）→
   该消息 `max_retransmissions=0` → 立即 `Abandon` → 发 FORWARD-TSN →
   **这条消息永久丢失，且只剩一条 `RTC_DLOG` 级别的日志**。

### 5.4 会不会静默丢数据？

**会，但不是"发太快"那一下丢的。** 三个精确结论：

- **`maxRetransmits=0` 意味着每次判丢都直接放弃**（`num_retransmissions_(0) < 0` 恒假），
  abandon 时**没有任何面向应用的错误回调**——`DcSctpTransport` 完全没用 `lifecycle_id`
  （`grep lifecycle media/sctp/dcsctp_transport.cc pc/sctp_data_channel.cc` 无命中），
  所以 `OnLifecycleMessageExpired` 这条本来能告警的路径在 WebRTC 里是**关掉的**。
- `ordered=false` 时这条消息连"SSN 跳过"的记录都没有，接收端靠
  `EraseTo(new_cumulative_tsn)` 扫 `unordered_streams_` 来清残留分片
  （[traditional_reassembly_streams.cc:293-297](../../../webrtc/net/dcsctp/rx/traditional_reassembly_streams.cc#L293-L297)）——
  **半条消息会被整体丢弃**，不会交付半截。
- 真正"发太快"触发的是 §5.3 第 3 步：**channel 被关掉**，而不是静默丢。所以
  正确的调用方行为是盯 `buffered_amount()` / `OnBufferedAmountLow` / `OnBufferedAmountChange`，
  而不是依赖 `Send` 的返回值。

## 6. handoff（给 00-overview 的接口）

- **与媒体链路正交**：DataChannel 走 `m=application`（`MediaProtocolType::kSctp`，
  [session_description.h:486-493](../../../webrtc/pc/session_description.h#L486-L493)），
  与 RTP/RTCP、jitter buffer、07 的媒体拥塞控制**没有任何共享代码**。
  SCTP 有自己的 CC（§4 Step 7），媒体有 GCC/BBR——两条链路唯一的交点是同一个
  `DtlsTransportInternal`（bundle 时）。
- **在 00-overview 里应表述为"第二条数据通路"**：ICE/DTLS 是共用的地基，
  其上分叉成 SRTP（媒体）与 SCTP（数据）。bundle 时二者复用同一个 transport，
  所以 `JsepTransportController::MaybeCreateJsepTransport` 才会**无条件**给每个
  m-line 建 SCTP 栈（[jsep_transport_controller.cc:1350-1354](../../../webrtc/pc/jsep_transport_controller.cc#L1350-L1354)）。
- **对外 API 面**：`PeerConnectionInterface::GetSctpTransport()`
  （[peer_connection_interface.h:1180](../../../webrtc/api/peer_connection_interface.h#L1180)、
  实现 [peer_connection.cc:1848-1854](../../../webrtc/pc/peer_connection.cc#L1848-L1854)）是唯一入口，
  暴露 `max_message_size` / `max_channels` / `dtls_transport`。
  `max_channels` 由 `min(outbound, inbound)` 在 `OnAssociationChangeCommunicationUp` 里算出
  （[sctp_transport.cc:206-220](../../../webrtc/pc/sctp_transport.cc#L206-L220)）。
- **`api/datagram_connection.h` 不是 DataChannel 的替代品**，两者目前没有代码交集。
  它是**包级** API（`SendPackets(span<PacketSendParameters>)`），直接跑在 ICE+DTLS 上，
  **没有 SCTP、没有流、没有 message 边界**
  （[datagram_connection.h:35-122](../../../webrtc/api/datagram_connection.h#L35-L122)）。
  三种 wire protocol：`kDtls`/`kDtlsSrtp`/`kDtlsWithFeedback`
  （[datagram_connection.h:37-45](../../../webrtc/api/datagram_connection.h#L37-L45)），
  后者自加 transport 头并跑 `DtlsPacketProcessor` 做拥塞反馈
  （[datagram_connection_internal.cc:210](../../../webrtc/pc/datagram_connection_internal.cc#L210)）。
  头注释自述 "Experimental class ... Subject to dramatic change without notice."
  （[datagram_connection.h:29-31](../../../webrtc/api/datagram_connection.h#L29-L31)），
  且 **`CreateDatagramConnection` 在仓库里没有任何非测试调用方**，也没挂进 `PeerConnection`。
  所以它既不是 SCTP 的替代，也不是补充通路，而是一条**尚未接入的独立实验路径**；
  "未来会不会接入"属于**未确认**，本仓库内只验证了"无调用方"。

## 7. 读源码时的坑（都是实际读出来的）

### 坑 1 · `DataChannelInit::reliable` 是个彻底无效的字段

`api/data_channel_interface.h:42` 的 `bool reliable = false;` 带 `@Deprecated`，
但它连"兼容"都没做：全仓库没有任何代码读它。可靠性完全由 `maxRetransmits` /
`maxRetransmitTime` 是否 `has_value()` 决定。更坑的是**反方向**：设 `ordered=false`
但不设 `maxRetransmits` 时 `reliable()` 返回 `true`——很多资料把 `ordered=false`
说成"不可靠通道"，这是错的。

### 坑 2 · `ordered=false` 的通道，在握手完成前是 ordered 的

`sctp_data_channel.cc:955-962` 里 `send_params.ordered = ordered_` 之后紧跟一个
`if (handshake_state_ != kHandshakeReady && !ordered_) send_params.ordered = true;`。
必须等到收到 OPEN_ACK（或**任意** DATA 消息，见 `sctp_data_channel.cc:729-731`）才切回无序。
理由：旧实现不发 OPEN_ACK，所以"收到第一条数据"也被当作握手完成的证据
（`sctp_data_channel.cc:726-728` 的注释）。**这意味着 `ordered()` 为 false 并不保证
发送侧此刻就是 unordered**，抓包时会看到前几条是 ordered。

### 坑 3 · `negotiated=true` 时 `id` 有效，`negotiated=false` 时 `id` 被强行清成 -1

`sctp_data_channel.cc:84-91` 的 else 分支注释写 "Datachannel is externally negotiated.
Ignore the id value."——**注释和条件正好相反**，它其实在说"非外部协商，忽略 id"。
真正生效的行为是：只有 `negotiated==true` 才保留 `id`。照注释理解会得出相反结论。

### 坑 4 · `PacketSender` 在临时失败时是**直接丢包**，没有重试队列

`socket/packet_sender.cc:41-44` 的 `kTemporaryFailure` 分支里只有一句
`// TODO(boivie): Queue this packet to be retried to be sent later.` 然后 `return false;`——
队列还没写。
`DcSctpTransport::SendPacketWithStatus` 在 `IsBlockingError(transport_->GetError())` 时
返回的正是 `kTemporaryFailure`（`dcsctp_transport.cc:478-480`）。
所以 DTLS/ICE 短暂不可写时，**已经序列化好的 SCTP 包会直接消失**，只能靠 SCTP 层的
重传/超时补救（好在 t3-rtx 会把它捞回来，但对 PR-SCTP `maxRetransmits=0` 的消息
就是直接丢失）。注释里的 TODO 说明这不是设计意图，是已知缺口。

### 坑 5 · `ReassemblyQueue::queued_bytes_` 在消息组装后会**再加一次**

`reassembly_queue.cc:106` 里 `Add` 加上分片的 `data.size()`；
组装完成后 `AddReassembledMessage` 又 `queued_bytes_ += message.payload().size()`
（`reassembly_queue.cc:187`），只有 `GetNextMessage` 取走时才减
（`reassembly_queue.cc:171`）。也就是说**同一份字节在"分片态"和"组装态"被各计一次**
（分片态那些在 `streams_->Add` 内部已随组装扣除，实际不会真翻倍，
但读代码时很容易误判水位线的含义）。副作用是：应用不取消息时队列会一直占着
5 MiB 的额度，最终走到 §5.3 第 4 步的 ABORT 分支而不是丢包分支。

### 坑 6 · WebRTC 关掉了 SCTP 的"重传超限自动断链"

`dcsctp` 默认 `max_retransmissions = 10`、`max_init_retransmits = 8`
（`dcsctp_options.h:204-208`），但 `DcSctpTransport::CreateDcSctpOptions` 把两者都改成
`std::nullopt`（`dcsctp_transport.cc:810-811`）。于是
`RetransmissionErrorCounter::IsExhausted()` 永远返回 false
（`retransmission_error_counter.h:33`），**半死连接不会自己断开**。
排查"DataChannel 卡住但 state 还是 open"这类问题时，这是第一嫌疑点：
连接可能已经在无限退避重传（退避上限 3 秒）。

### 坑 7 · Message Interleaving 的 field trial 只影响发送能力声明

`dcsctp_transport.cc:817-818` 把
`enable_message_interleaving` 直接绑到 `IsEnabled("WebRTC-DataChannelMessageInterleaving")`。
打开后 INIT 里会声明 I-DATA / I-FORWARD-TSN（`dcsctp_socket.cc:143-146`），
接收侧换成 `InterleavedReassemblyStreams`（`reassembly_queue.cc:38-48`）。
但**是否真的启用要看双方协商**（`capabilities.h:45-46`），单边开 trial 只会让
`Capabilities::message_interleaving` 保持 false，行为不变——容易误以为"开了 trial 就生效"。
这是 DataChannel 链路上**唯一**一个 field trial 开关（`grep -rn "field_trials().IsEnabled"
media/sctp/ pc/sctp_data_channel.cc pc/data_channel_controller.cc` 只有这一处）；
另有一个 `WebRTC-Sctp-Snap`，但它作用在 `PeerConnection` 构造层
（`peer_connection.cc:510-514`），走的是 SDP 里的 `a=sctp-init` 快连路径，
会牵出 `DcSctpTransport::early_received_packets_` 的缓冲逻辑
（`dcsctp_transport.h:164-171`、`dcsctp_transport.cc:756-799`）。

### 坑 8 · 接口注释还残留着 usrsctp 的说法，容易误判实现

`api/sctp_transport_interface.h:37-41` 说 `kSctpDefaultPort` "Corresponds to:
sockaddr_conn.sconn_port in usrsctp.h"，`media/sctp/sctp_transport_internal.h:78`
也说 "data can still be queued in usrsctp"
（[sctp_transport_internal.h:73-79](../../../webrtc/media/sctp/sctp_transport_internal.h#L73-L79)），
`kSctpSendBufferSize` 的注释还写着 "256kB, the usrsctp default"
（[sctp_transport_interface.h:155](../../../webrtc/api/sctp_transport_interface.h#L155-L156)）。
但 `media/sctp/` 下**没有任何 usrsctp 代码或调用**
（`grep -rni usrsctp media/sctp/` 只命中这一处注释）。
`SctpTransportFactory::CreateSctpTransport` 里只有 `WEBRTC_HAVE_DCSCTP` 一个分支
（[sctp_transport_factory.cc:34-43](../../../webrtc/media/sctp/sctp_transport_factory.cc#L34-L43)），
`SctpImplementation` 枚举虽然还保留着 `kUsrSctp`
（[dcsctp_socket.h:180-189](../../../webrtc/net/dcsctp/public/dcsctp_socket.h#L180-L189)），
那只是为了 `Metrics::peer_implementation` 探测**对端**用的启发式，不是本地实现选项。
结论：usrsctp 已完全移除，这些注释是迁移遗留。

### 坑 9 · `data_channel_controller.cc` 里 SID 与 `StreamId` 来回装箱

`SendData` 收 `StreamId`（强类型，`sctp_data_channel.h` 定义）但传给 transport 时是
`sid.stream_id_int()`（`data_channel_controller.cc:98`），再在
`DcSctpTransport::SendData` 里被重新包成 `dcsctp::StreamID`（`dcsctp_transport.cc:332`）。
中间那一层是裸 `int`，所以任何负数/越界在这里不会被类型系统拦住——
`ReserveOrAllocateSid` 的范围检查（`data_channel_controller.cc:441-443`）是唯一的守卫。
