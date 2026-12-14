---
doc_id: 12-e2ee-sframe
title: SFrame 端到端加密
owner: e2ee-sframe
status: done
confidence: high
generated_at: 2026-12-14
---

# SFrame 端到端加密

## 1. 一句话定位

SFrame（Secure Frame）是 WebRTC 中**位于 SRTP 之上一层**的端到端帧加密：它在发送端把整帧/整包的媒体载荷加密后再交给 SRTP 打包，在接收端于**解包（depacketize）之前**解密，因此中间的 SFU/MCU 只能转发密文、无法解密，而 SRTP 是逐跳的，SFU 必须解密再加密。

代码统计（实测）：`modules/sframe` 共 27 个文件、**2,308 行**；`api/sframe` 3 个头文件。核心实现依赖 `third_party/sframe`（本 checkout 中该目录**不存在**，见第 7 节坑 6）。

---

## 2. SFrame 与 SRTP 的本质区别（本篇最重要的一节）

### 2.1 两人 + 一个 SFU 的层次图

```
   发送端 Alice                                   接收端 Bob
 ┌────────────────────┐                      ┌────────────────────┐
 │ 编码器 (VP8/H264)   │                      │ 解码器             │
 ├────────────────────┤                      ├────────────────────┤
 │ ★SFrame★ 加密       │  ← 端到端，只有      │ ★SFrame★ 解密       │
 │  (modules/sframe)   │    两端有 key        │  (modules/sframe)  │
 ├────────────────────┤                      ├────────────────────┤
 │ SRTP 加密 (逐跳)    │                      │ SRTP 解密 (逐跳)    │
 └─────────┬──────────┘                      └──────────▲─────────┘
           │                                            │
           │  ① SRTP 密文，内层是 SFrame 密文            │
           ▼                                            │
      ┌─────────────────────────────────────────────────────┐
      │                    SFU（转发服务器）                 │
      │                                                     │
      │  可见：RTP 头、SSRC、序号、时间戳、扩展              │
      │        SFrame header 里的 key_id（明文！）           │
      │  不可见：媒体载荷（SFrame 密文）                     │
      │                                                     │
      │  SRTP: 先解密 → 看到 SFrame 密文 → 再加密           │
      │  （SRTP 层 SFU 有 key，所以这一步是必须的）           │
      │  SFrame: 全程无法解密 ✗                              │
      └─────────────────────────────────────────────────────┘
```

**关键点：SFU 同时在两个加密层上工作，但只能穿透其中一层。**

| 层 | 谁持有 key | SFU 能否看到媒体明文 |
| --- | --- | --- |
| SRTP（逐跳） | 每一跳各自协商（Alice↔SFU、SFU↔Bob） | **能**（SFU 是 SRTP 端点） |
| SFrame（端到端） | 只有 Alice 与 Bob（应用侧分发） | **不能** |

所以"SFrame 与 SRTP 重复"是误解：SRTP 保护的是**每一段链路**，SFrame 保护的是**两端之间**。SFU 天然是 SRTP 的端点，因此必须解开 SRTP；而 SFrame 的 key 从不经过 SFU。

### 2.2 为什么必须是"帧"而不是"包"

SRTP 加密后 SFU 仍能改包（重排、选择性转发、按需重传），因为 SRTP 是包级的。SFrame 若只加密包，SFU 仍可做包级操作；但要做**选择性转发（SVC 层丢弃）、转码、混流**就必须理解载荷，而这正需要整帧加密来禁止 —— 这是 SFrame 选择整帧/整包加密的根本动机。

---

## 3. 主时序图

```mermaid
sequenceDiagram
    autonumber
    participant App as 应用（signaling thread）
    participant Snd as RtpSenderBase
    participant Trx as RtpTransceiver
    participant RV as RTPSenderVideo（network thread）
    participant Rcv as RtpVideoStreamReceiver2
    participant SPB as SFramePacketBuffer
    participant Del as SframeVideoReceiveDelegate
    participant JB as PacketBuffer / JitterBuffer

    Note over App: ===== 发送侧：启用 =====
    App->>Snd: CreateSframeEncryptorOrError({mode, cipher_suite})
    Snd->>Trx: enable_sframe_at_owner_() → TryToEnableSframe()
    Trx-->>Snd: RTCError（置 sframe_enabled_=true，触发 renegotiation）
    Snd->>Snd: 构造 SynchronizedSframeEncryptor
    Snd->>RV: （post 到 network）SetSframeEncryptionConfig
    RV->>RV: UpdateSframeOptions(required=true, encryption_config)
    Snd-->>App: refptr<SframeEncryptorInterface>（Handle，用于 key 管理）
    App->>Snd: Handle->SetEncryptionKey(key_id, key, callback)
    Snd->>RV: PostTask → SynchronizedSframeEncryptor::SetEncryptionKey
    RV-->>App: SafeTask → callback(RTCError) 在 callback_queue 上报

    Note over App: ===== 发送侧：加密 =====
    RV->>RV: IsSframeModeActive(kPerPacket/kPerFrame)
    RV->>RV: encryptor->Encrypt(payload,{},out) → sframe::Context::protect
    RV->>RV: PacketizeSframeRtpPacketOrError() 前置 1 字节 descriptor
    Note over RV: 之后才走 SRTP 加密与发送

    Note over App: ===== 接收侧 =====
    Rcv->>Rcv: ReportPacketToNackModule()（先于解密！）
    Rcv->>Rcv: ParseSframeRtpPacketOrError() 剥掉 descriptor
    Rcv->>SPB: InsertPacket() 等 S..E 跑齐
    SPB-->>Rcv: AssembledFrame{encryption_level, packets}
    Rcv->>Del: DecryptPacket()（逐包）
    Del->>Del: SframeDecryptor::Decrypt → unprotect
    alt 解密失败
        Del-->>Rcv: nullptr（整帧丢弃）+ ReportError + RequestKeyFrame
    else 成功
        Del-->>Rcv: 明文 RtpPacketReceived
        Rcv->>Rcv: codec depacketize（必须明文才能解析载荷描述符）
        Rcv->>JB: InsertDepacketizedPacket → InsertFrame
        JB-->>Rcv: OnCompleteFrame（送给解码器）
    end
```

---

## 4. 关键数据结构

| 类 / 结构体 | 所在文件:行 | 作用 |
| --- | --- | --- |
| `SframeMode` | [sframe_types.h:19-22](../../../webrtc/api/sframe/sframe_types.h#L19-L22) | `kPerFrame` / `kPerPacket`，决定加密粒度 |
| `SframeCipherSuite` | [sframe_types.h:24-33](../../../webrtc/api/sframe/sframe_types.h#L24-L33) | 8 种套件（AES-CTR-HMAC 与 AES-GCM，128/256） |
| `SframeKeyUpdateCallback` | [sframe_types.h:36](../../../webrtc/api/sframe/sframe_types.h#L36) | `AnyInvocable<void(RTCError)&&>`，key 更新结果回调 |
| `SframeEncryptorInit` | [sframe_encryptor_interface.h:25-28](../../../webrtc/api/sframe/sframe_encryptor_interface.h#L25-L28) | 创建 encryptor 时的 `{mode, cipher_suite}` |
| `SframeEncryptorInterface` | [sframe_encryptor_interface.h:34-57](../../../webrtc/api/sframe/sframe_encryptor_interface.h#L34-L57) | **API 层**面向应用的 key 管理句柄（不是 `FrameEncryptorInterface`） |
| `SframeDecryptErrorType` | [sframe_decryptor_interface.h:27-31](../../../webrtc/api/sframe/sframe_decryptor_interface.h#L27-L31) | `kAuthentication` / `kKeyId` / `kSyntax` |
| `SframeDecryptError` | [sframe_decryptor_interface.h:36-47](../../../webrtc/api/sframe/sframe_decryptor_interface.h#L36-L47) | 解密失败事件，携带**未修改的密文**帧 |
| `SframeDecryptorInterface` | [sframe_decryptor_interface.h:62-75](../../../webrtc/api/sframe/sframe_decryptor_interface.h#L62-L75) | 接收侧 key 管理句柄（Add/Remove key） |
| `SframeMediaEncryptorInterface` | [sframe_media_encryptor_interface.h:23-36](../../../webrtc/modules/sframe/sframe_media_encryptor_interface.h#L23-L36) | **实现层**纯密码学接口：`SetEncryptionKey` / `Encrypt` / `GetMaxCiphertextByteSize` |
| `SframeDecryptResult` | [sframe_media_decryptor_interface.h:52-53](../../../webrtc/modules/sframe/sframe_media_decryptor_interface.h#L52-L53) | `variant<SframeDecryptSuccess, SframeDecryptFailure>` |
| `SframeEncryptionConfig` | [sframe_encryption_config.h:22-28](../../../webrtc/modules/sframe/sframe_encryption_config.h#L22-L28) | `{mode, encryptor}`，随发送链路传递 |
| `SframeDecryptionConfig` | [sframe_decryption_config.h:22-26](../../../webrtc/modules/sframe/sframe_decryption_config.h#L22-L26) | `{decryptor, error_reporter}`，随接收链路传递 |
| `SframeSendOptions` / `SframeReceiveOptions` | [sframe_options.h:23-40](../../../webrtc/call/sframe_options.h#L23-L40) | `required` 开关 + 配置；一旦 required **不可关闭** |
| `SframeEncryptor` | [sframe_encryptor.h:34-59](../../../webrtc/modules/sframe/sframe_encryptor.h#L34-L59) | 无状态单帧加解密（仅持有 `active_key_id_`） |
| `SynchronizedSframeEncryptor` | [synchronized_sframe_encryptor.h:27-48](../../../webrtc/modules/sframe/synchronized_sframe_encryptor.h#L27-L48) | `SframeEncryptor` 的加锁包装 |
| `SframeEncryptorHandle` | [sframe_encryptor_handle.h:33-67](../../../webrtc/modules/sframe/sframe_encryptor_handle.h#L33-L67) | 带状态：跨线程、保序的 key 更新 |
| `SframeDecryptorHandle` | [sframe_decryptor_handle.h:33-73](../../../webrtc/modules/sframe/sframe_decryptor_handle.h#L33-L73) | 同上，接收侧 |
| `SframeDecryptErrorReporter` | [sframe_decrypt_error_reporter.h:30-64](../../../webrtc/modules/sframe/sframe_decrypt_error_reporter.h#L30-L64) | 连续同类错误去重 |
| `SFramePacketBuffer` | [sframe_packet_buffer.h:45-104](../../../webrtc/modules/video_coding/sframe_packet_buffer.h#L45-L104) | 按 S/E 位攒包成帧，**位于解密之前** |
| `SframeVideoReceiveDelegate` | [sframe_video_receive_delegate.h:40-70](../../../webrtc/video/sframe_video_receive_delegate.h#L40-L70) | 视频接收侧解密入口 |
| `SframeDescriptor` | [sframe_descriptor.h:43-56](../../../webrtc/modules/rtp_rtcp/source/sframe_descriptor.h#L43-L56) | 1 字节 `S|E|T` 描述符（T 位选 per-frame/per-packet） |

> 注：`api/sframe` 中**不存在** `KeyProvider` 符号（已 grep 确认）。任务简述里提到的 "KeyProvider" 概念对应的实际符号就是 `SframeEncryptorInterface` / `SframeDecryptorInterface`（见第 7 节坑 5）。

---

## 5. 逐步走查

### 5.1 启用（应用唯一入口）

**第 1 步：应用调用 `CreateSframeEncryptorOrError`。**
入口在 [rtp_sender_interface.h:166-170](../../../webrtc/api/rtp_sender_interface.h#L166-L170)，默认实现是 `RTC_DCHECK_NOTREACHED()` + 返回 `RTCError()`，必须被实现类覆盖。**这是 SFrame 的启用入口，不是 `SetFrameEncryptor`**（见坑 1）。接收侧对称地是 [rtp_receiver_interface.h:151-157](../../../webrtc/api/rtp_receiver_interface.h#L151-L157) 的 `CreateSframeDecryptorOrError(cipher_suite, error_callback)`。

**第 2 步：`RtpSenderBase` 实现，跑在 signaling thread。**
[rtp_sender.cc:1398-1435](../../../webrtc/pc/rtp_sender.cc#L1398-L1435)，`RTC_DCHECK_RUN_ON(signaling_thread_)`：查 `stopped_` 与 `enable_sframe_at_owner_`（未关联 transceiver 报 INTERNAL_ERROR）→ 调 `enable_sframe_at_owner_()`（即 `RtpTransceiver::TryToEnableSframe`，[rtp_transceiver.cc:435](../../../webrtc/pc/rtp_transceiver.cc#L435)）→ 构造 `SynchronizedSframeEncryptor::Create(options.cipher_suite)` → **post 到 network thread** 调 `media_channel_->SetSframeEncryptionConfig(...)` → 返回 `SframeEncryptorHandle::Create(signaling_thread_, network_thread_, encryptor)`。

**第 3 步：`TryToEnableSframe` 标记协商意图。**
[rtp_transceiver.cc:957-984](../../../webrtc/pc/rtp_transceiver.cc#L957-L984)，`RTC_DCHECK_RUN_ON(thread_)`：置 `sframe_enabled_ = true` 后 `on_negotiation_needed_()`。**不可逆**：一旦协商成 disabled 永不能开启（[rtp_transceiver.cc:960-964](../../../webrtc/pc/rtp_transceiver.cc#L960-L964) 返回 `InvalidModification`）。

**第 4 步：SDP 协商 `a=sframe`。**
写出见 [webrtc_sdp.cc:1353-1358](../../../webrtc/api/webrtc_sdp.cc#L1353-L1358)，解析见 [webrtc_sdp.cc:2730-2732](../../../webrtc/api/webrtc_sdp.cc#L2730-L2732)；协商完成调 `ApplySframeEnabled` → `channel_->EnableSframe()`（[rtp_transceiver.cc:986-996](../../../webrtc/pc/rtp_transceiver.cc#L986-L996)）。

**第 5 步：engine 置 `required = true` 并向下传播。**
`WebRtcVideoSendChannel::EnableSframe()` [webrtc_video_engine.cc:1806-1818](../../../webrtc/media/engine/webrtc_video_engine.cc#L1806-L1818) 遍历 send stream 调 `UpdateSframeOptions`；接收侧 [webrtc_video_engine.cc:3564](../../../webrtc/media/engine/webrtc_video_engine.cc#L3564)，语音侧 [webrtc_voice_engine.cc:1801](../../../webrtc/media/engine/webrtc_voice_engine.cc#L1801) / [2742](../../../webrtc/media/engine/webrtc_voice_engine.cc#L2742)。

**第 6 步：落到 `RTPSenderVideo` / `RtpVideoStreamReceiver2`。**
[rtp_video_sender.cc:363-366](../../../webrtc/call/rtp_video_sender.cc#L363-L366) 填充 `VideoConfig`；接收侧构造函数 [rtp_video_stream_receiver2.cc:362-370](../../../webrtc/video/rtp_video_stream_receiver2.cc#L362-L370) 据此建立 `SFramePacketBuffer` 与 `SframeVideoReceiveDelegate`。

### 5.2 发送侧加密

**第 7 步：判断是否加密。**
`IsSframeModeActive` 要求**三个条件同时成立**（[rtp_sender_video.cc:1036-1040](../../../webrtc/modules/rtp_rtcp/source/rtp_sender_video.cc#L1036-L1040)）：`required` + `encryption_config` 有值 + `mode` 匹配。

**第 8 步：per-frame 加密（整帧一次）。**
[rtp_sender_video.cc:816-833](../../../webrtc/modules/rtp_rtcp/source/rtp_sender_video.cc#L816-L833) 先按 `GetMaxCiphertextByteSize(payload.size())` 分配，再 `encryptor.Encrypt(payload, /*additional_data=*/{}, sframe_payload)`。`additional_data` 传空 —— **SFrame 只认证载荷，不认证 RTP 头**。整帧加密后走 `RtpPacketizerSframe`（[rtp_packetizer_sframe.h:28-30](../../../webrtc/modules/rtp_rtcp/source/rtp_packetizer_sframe.h#L28-L30)），"Sframe encrypts the whole frame, so codec packetization doesn't apply"（[rtp_sender_video.cc:1011](../../../webrtc/modules/rtp_rtcp/source/rtp_sender_video.cc#L1011)）。

**第 9 步：per-packet 加密（每包各自一次）。**
[rtp_sender_video.cc:882-903](../../../webrtc/modules/rtp_rtcp/source/rtp_sender_video.cc#L882-L903)：对每个 packet 的 `payload()` 单独 `Encrypt`，再 `PacketizeSframeRtpPacketOrError(..., kPacket)` 前置描述符。

**第 10 步：预算开销。**
per-packet 模式下 `limits.max_payload_len` 先减去 `SframeDescriptor::kSize + GetMaxCiphertextByteSize(0)`（[rtp_sender_video.cc:768-774](../../../webrtc/modules/rtp_rtcp/source/rtp_sender_video.cc#L768-L774)），避免加密后超 MTU。这也说明 framing overhead 与帧长无关（[sframe_encryptor.cc:86-88](../../../webrtc/modules/sframe/sframe_encryptor.cc#L86-L88) 返回 `frame_size + sframe::Context::max_overhead`）。

**第 11 步：真正加密，跑在 network thread。**
[sframe_encryptor.cc:62-84](../../../webrtc/modules/sframe/sframe_encryptor.cc#L62-L84)：`RTC_DCHECK_RUNS_SERIALIZED(&access_checker_)` → 无 `active_key_id_` 则返回 `InvalidState("Sframe encryption key not set")` → `context_->protect(*active_key_id_, output, frame, additional_data)`。

**第 12 步：key 轮换（发送侧）。**
`SetEncryptionKey` [sframe_encryptor.cc:38-60](../../../webrtc/modules/sframe/sframe_encryptor.cc#L38-L60)：先 `add_key(key_id, KeyUsage::protect, ...)`，成功后再 `remove_key(*active_key_id_)` —— **发送端同时只保留一把 protect key，旧 key 立即销毁**。

### 5.3 Handle 层：为什么需要它

任务里说 Handle 是为 "key rotation 与 replay protection"。**实测结论：Handle 负责的是「跨线程 + 保序 + 生命周期安全」，重放保护并不存在于本模块**（grep `replay` 在 `modules/sframe`、`api/sframe` 中零命中）。

`SframeEncryptorHandle::SetEncryptionKey`（带 callback 的重载）[sframe_encryptor_handle.cc:57-83](../../../webrtc/modules/sframe/sframe_encryptor_handle.cc#L57-L83) 做了四件事，其 `ZeroOnFreeBuffer<uint8_t> key(...)`（[:67](../../../webrtc/modules/sframe/sframe_encryptor_handle.cc#L67)）与 "Always post, even when already on `encryptor_queue_`, so that updates are applied in the order they were requested"（[:62-66](../../../webrtc/modules/sframe/sframe_encryptor_handle.cc#L62-L66)）是关键：

1. **拷贝 key material**：入参 `std::span` 生命周期不保证，必须自己持有；`ZeroOnFreeBuffer` 保证释放时擦除。
2. **无条件 PostTask**（即使已在目标队列上）：否则"已经在 encryptor queue 上"的更新会插队，破坏顺序语义。测试 `AppliesKeyUpdatesInOrder`（[sframe_encryptor_handle_unittest.cc:112](../../../webrtc/modules/sframe/sframe_encryptor_handle_unittest.cc#L112)）专门验证这点。
3. **回调投递回 `callback_queue_`**，用 `PendingTaskSafetyFlag` 包成 `SafeTask`：handle 析构后回调不再触发（[sframe_encryptor_handle.cc:52-55](../../../webrtc/modules/sframe/sframe_encryptor_handle.cc#L52-L55)）。
4. task 自持 encryptor 的 `scoped_refptr`，handle 先死也不影响已排队更新。

所以 Handle 存在的理由是：**"在 signaling thread 提交 key、在 network thread 应用"这条跨线程路径需要（a）内存安全（b）顺序保证（c）结果回到正确线程**。它是 key 生命周期的协调者，而不是加密状态的守护者。

### 5.4 key 识别与轮换：一帧到底用哪把 key？

**答案是：key_id 明文写在 SFrame header 里，接收端解析后查表。** 见 [sframe_decryptor.cc:84-102](../../../webrtc/modules/sframe/sframe_decryptor.cc#L84-L102)，其中注释直接说明："The key id is encoded in the Sframe header; `unprotect` selects the matching key that was registered via AddDecryptionKey."

`unprotect` **不需要调用方传 key_id** —— 它自己从头部读。这也意味着 SFU 可以观察到 key_id（第 8 节问题 1）。

**轮换时不丢帧的机制是不对称的**：

| 侧 | 行为 | 后果 |
| --- | --- | --- |
| 发送 | 新 key 生效后**立即删除**旧 protect key（[sframe_encryptor.cc:53-55](../../../webrtc/modules/sframe/sframe_encryptor.cc#L53-L55)） | 不会再用旧 key 加密新帧 |
| 接收 | 添加的 key **永不自动回收**，只有显式 `RemoveDecryptionKey` 才删（[sframe_decryptor.cc:78-82](../../../webrtc/modules/sframe/sframe_decryptor.cc#L78-L82)） | 旧 key 必须保留足够久，否则在途/重传帧解不开 |

所以**避免丢帧的责任落在应用侧**：必须在 `SetEncryptionKey` 新 key 之前（或同时）在接收端 `AddDecryptionKey`，并延后 `RemoveDecryptionKey`。若接收端过早删除，解密返回 `kKeyId` 错误（`SframeDecryptFailure::KeyId`），触发 `RequestKeyFrameForDroppedSframeFrame`（[rtp_video_stream_receiver2.cc:1543-1557](../../../webrtc/video/rtp_video_stream_receiver2.cc#L1543-L1557)）—— 该函数对请求做了**限速**，因为 key 缺失期间每帧都会失败。

`sframe_decrypt_error_reporter.cc` 解决的是**另一个问题：事件风暴**。
[sframe_decrypt_error_reporter.cc:38-50](../../../webrtc/modules/sframe/sframe_decrypt_error_reporter.cc#L38-L50) 只比较 `{error_type, key_id}`，连续相同就丢弃；`ReportSuccess()`（[52-55](../../../webrtc/modules/sframe/sframe_decrypt_error_reporter.cc#L52-L55)）清空闩锁。头文件注释直说了动机（[sframe_decrypt_error_reporter.h:27-29](../../../webrtc/modules/sframe/sframe_decrypt_error_reporter.h#L27-L29)）："a sustained failure (e.g. missing key) fires the callback once rather than once per frame"。

### 5.5 `SynchronizedSframeEncryptor` 解决的并发问题

Mutex 包装（[synchronized_sframe_encryptor.cc:37-50](../../../webrtc/modules/sframe/synchronized_sframe_encryptor.cc#L37-L50)）存在的原因不是"多线程同时加密"，而是**加密与 key 更新来自不同线程**：

- `Encrypt` 在 **network thread**（`RTPVideoSender` 的发送路径）；
- `SframeEncryptorHandle` 的**已废弃同步重载** `SetEncryptionKey(key_id, key)`（[sframe_encryptor_handle.cc:85-89](../../../webrtc/modules/sframe/sframe_encryptor_handle.cc#L85-L89)）**直接在调用线程**执行 —— 头文件注释明确写着 "Calls `encryptor` on the calling thread, so `encryptor` must be thread-safe"（[sframe_encryptor_handle.h:48-49](../../../webrtc/modules/sframe/sframe_encryptor_handle.h#L48-L49)），而调用线程通常是 signaling thread。

两者会同时碰到同一个 `sframe::Context`，而它不是线程安全的 → 必须加 `Mutex`。并发测试 `ConcurrentEncryptionAndKeyRotation`（[synchronized_sframe_encryptor_unittest.cc:58](../../../webrtc/modules/sframe/synchronized_sframe_encryptor_unittest.cc#L58)）用 2 条加密队列 + 1 条 key 更新队列、8 次轮换 × 512 帧验证：所有密文唯一、且都能解出原文。`GetMaxCiphertextByteSize` 不加锁，因为"Doesn't touch any mutable state"（[synchronized_sframe_encryptor.cc:52-56](../../../webrtc/modules/sframe/synchronized_sframe_encryptor.cc#L52-L56)）。

### 5.6 接收侧：解密发生在 JitterBuffer 之前还是之后？

**结论：在 JitterBuffer 之前，也在 codec depacketizer 之前。** 全部在 **network thread**。完整路径：

- **第 13 步：先喂 NACK，再解密。** [rtp_video_stream_receiver2.cc:1408-1417](../../../webrtc/video/rtp_video_stream_receiver2.cc#L1408-L1417) 第一行就是 `ReportPacketToNackModule(rtp_packet)`，注释写明 "*also when the packet is dropped or waits in the Sframe packet buffer*"。它只吃 `SequenceNumber()` 与 `recovered()`（[1559-1566](../../../webrtc/video/rtp_video_stream_receiver2.cc#L1559-L1566)），**不需要明文**。
- **第 14 步：解析并剥掉 1 字节描述符。** `ParseSframeRtpPacketOrError`（[rtp_depacketizer_sframe.cc:25-48](../../../webrtc/modules/rtp_rtcp/source/rtp_depacketizer_sframe.cc#L25-L48)）读 `S`/`E`/`T` 位，`SetPayload(payload.subspan(kSize))` 并保留 padding size。
- **第 15 步：攒包成帧。** `SFramePacketBuffer::InsertPacket`（[sframe_packet_buffer.h:82](../../../webrtc/modules/video_coding/sframe_packet_buffer.h#L82)）返回 `variant<AssembledFrame, InsertResult>`；头文件注释点明位置："This buffer sits before SFrame decryption and before the codec depacketizer."（[sframe_packet_buffer.h:44](../../../webrtc/modules/video_coding/sframe_packet_buffer.h#L44)）
- **第 16 步：解密。** [rtp_video_stream_receiver2.cc:1469-1494](../../../webrtc/video/rtp_video_stream_receiver2.cc#L1469-L1494) 的 `InsertPerPacketSframeFrame` 逐包 `DecryptPacket`；**只要有一个包解不开就整帧丢弃**（`:1490-1493`）。
- **第 17 步：depacketize 必须用明文。** [rtp_video_stream_receiver2.cc:1501-1512](../../../webrtc/video/rtp_video_stream_receiver2.cc#L1501-L1512)。这是"必须在 depacketizer 之前解密"的**硬性原因**：VP8/VP9/H264 的载荷描述符（分区、SPS/PPS 标志、temporal layer）都在载荷里。
- **第 18 步：才进 JitterBuffer。** `InsertDepacketizedPacket` → `OnReceivedPayloadData` → `PacketBuffer::InsertPacket`（[1589](../../../webrtc/video/rtp_video_stream_receiver2.cc#L1589)、[917](../../../webrtc/video/rtp_video_stream_receiver2.cc#L917)）；帧齐后 `OnCompleteFrame`（[video_receive_stream2.cc:912](../../../webrtc/video/video_receive_stream2.cc#L912)）才 `buffer_->InsertFrame`（[924](../../../webrtc/video/video_receive_stream2.cc#L924)）。

位置的重要性与代价见第 8 节问题 (3)。

### 5.7 解密实现细节

[sframe_decryptor.cc:84-108](../../../webrtc/modules/sframe/sframe_decryptor.cc#L84-L108)：`RTC_DCHECK_RUN_ON(&sequence_checker_)`，然后 `context_->unprotect(output_bytes(frame), input_bytes(encrypted_frame), input_bytes(additional_data))`，成功则返回 `SframeDecryptSuccess{.bytes_written = result.value().size()}`。

错误映射见 [sframe_decryptor.cc:36-46](../../../webrtc/modules/sframe/sframe_decryptor.cc#L36-L46)：`authentication_error`/`crypto_error` → `Authentication()`，`unknown_key_id_error` → `KeyId(error.key_id())`，其余 → `Syntax()`；三类对应 W3C Encoded Transform 的 `SFrameTransformErrorEventType`。`GetMaxPlaintextByteSize` 直接返回输入长度，因为"plaintext is never larger than the ciphertext"（[sframe_decryptor.cc:104-108](../../../webrtc/modules/sframe/sframe_decryptor.cc#L104-L108)）。

### 5.8 音频侧

- **发送**：`ChannelSend` 在 SRTP 之前调 `EncryptSframeAudioPayload`（[channel_send.cc:134-156](../../../webrtc/audio/channel_send.cc#L134-L156)，调用点在 [478-486](../../../webrtc/audio/channel_send.cc#L478-L486)）。音频每帧一个 RTP 包，所以 `GetSframeStartAndEndBits` 恒返回 `{true, true}`（[rtp_packetizer_sframe.cc:27-37](../../../webrtc/modules/rtp_rtcp/source/rtp_packetizer_sframe.cc#L27-L37)）。
- 空载荷（DTMF / DTX）**不加密**（[channel_send.cc:476-477](../../../webrtc/audio/channel_send.cc#L476-L477) 的注释与 `if (!payload.empty())`）。
- **SFrame 与 RED 互斥**：语音引擎在 `sframe_options_.required` 时跳过 RED 匹配（[webrtc_voice_engine.cc:1614-1625](../../../webrtc/media/engine/webrtc_voice_engine.cc#L1614-L1625)），codec 协商侧也会 `StripRedCodecs`（[codec_vendor.cc:1417-1420](../../../webrtc/pc/codec_vendor.cc#L1417-L1420)）。因为 RED 需要知道内层载荷结构。
- **音频接收侧没有 SFrame 实现**：`audio/channel_receive.cc` 中 `sframe` 只出现在 `crypto_options_.sframe.require_frame_encryption` 的判断里（[channel_receive.cc:791](../../../webrtc/audio/channel_receive.cc#L791)），走的是老的 `FrameDecryptorInterface` 路径。**即：SFrame 音频目前是发送单向能力，接收解密未接入**（与视频的 per-frame 缺口合起来看，见坑 2）。

### 5.9 关于 `SetDepacketizerToDecoderFrameTransformer` / `SetEncoderToPacketizerFrameTransformer`

任务要求讲清"SFrame 靠 FrameTransformer 挂进链路"。**实测结论：SFrame 不走 FrameTransformer，走的是独立钩子。** 理由是性能与顺序：FrameTransformer 是异步的（`Transform()` 投递后由 `TransformedFrameCallback` 回调），而 SFrame 解密必须同步完成，否则无法在 depacketizer 之前替换载荷。

当前 API 状态（已 grep 确认）：

| 符号 | 状态 | 位置 |
| --- | --- | --- |
| `FrameTransformerHost::SetFrameTransformer` | **当前方法** | [frame_transformer_interface.h:218-226](../../../webrtc/api/frame_transformer_interface.h#L218-L226) |
| `RtpSenderInterface::SetEncoderToPacketizerFrameTransformer` | `[[deprecated]]`，转调 `SetFrameTransformer` | [rtp_sender_interface.h:132-136](../../../webrtc/api/rtp_sender_interface.h#L132-L136) |
| `RtpReceiverInterface::SetDepacketizerToDecoderFrameTransformer` | `[[deprecated]]`，转调 `SetFrameTransformer` | [rtp_receiver_interface.h:135-139](../../../webrtc/api/rtp_receiver_interface.h#L135-L139) |

老名字仍存在于内部类上（如 [rtp_video_stream_receiver2.h:214](../../../webrtc/video/rtp_video_stream_receiver2.h#L214)、[video_receive_stream2.cc:898](../../../webrtc/video/video_receive_stream2.cc#L898)、[channel_send.h:123](../../../webrtc/audio/channel_send.h#L123)），但 api/ 层对外一律是 `SetFrameTransformer`。

SFrame 与 FrameTransformer 在链路中是**两个并列的插槽**，SFrame 的执行顺序更靠前：

```
接收: SRTP 解密 → [SFrame 解密] → codec depacketize → [FrameTransformer] → JitterBuffer → 解码
发送: 编码 → [SFrame 加密] → 分包 → [FrameTransformer] → SRTP 加密
```

---

## 6. Handoff

**H8（与 08/09 帧变换器插入点对接）**
SFrame 与 FrameTransformer 不共用插槽、不共用线程模型。跨篇引用时需要明确：FrameTransformer 在 SFrame 解密**之后**（接收）与 SFrame 加密**之后**（发送），因此 FrameTransformer 看到的是**明文**帧，而 SFrame 看到的是 codec 层原始载荷。若某篇文档把 SFrame 描述为"一种 FrameTransformer 实现"，那是错的。

**影响 07（带宽自适应）**
1. 密文更大：`GetMaxCiphertextByteSize(size) = size + sframe::Context::max_overhead`（[sframe_encryptor.cc:86-88](../../../webrtc/modules/sframe/sframe_encryptor.cc#L86-L88)），开销与帧长无关，是常量；每包还多 1 字节描述符（`SframeDescriptor::kSize`），per-packet 实际开销 = `1 + max_overhead`（[rtp_sender_video.cc:768-774](../../../webrtc/modules/rtp_rtcp/source/rtp_sender_video.cc#L768-L774)）。
2. 音频侧带宽预算通过 `SframeOverheadPerPacket` 计入（[audio_send_stream.cc:72-80](../../../webrtc/audio/audio_send_stream.cc#L72-L80)），同样按包计常量。
3. 这些开销**已经进过 BWE 的预算**，所以接收侧解密后要把 padding 清掉：`packet->SetPadding(0)` 上方注释 "Bandwidth estimation has already accounted for the padding"（[sframe_video_receive_delegate.cc:200-201](../../../webrtc/video/sframe_video_receive_delegate.cc#L200-L201)）。这一行是 07 与 12 的强耦合点 —— 若把 SFrame 开销重复计入 padding，会导致 BWE 低估。

---

## 7. 读源码时的坑（实际读出来的反直觉之处）

### 坑 1：`SetFrameEncryptor` / `SetFrameDecryptor` **不是** SFrame 的入口

任务简述说这是"应用启用 E2EE 的唯一入口"，实际不是。它们是更早的 `FrameEncryptorInterface` / `FrameDecryptorInterface` 通道，注释带 `// TODO(bugs.webrtc.org/12772): Remove.`（[rtp_receiver_interface.h:121-124](../../../webrtc/api/rtp_receiver_interface.h#L121-L124)）。SFrame 的入口是 `CreateSframeEncryptorOrError` / `CreateSframeDecryptorOrError`，返回 `SframeEncryptorInterface`（`RefCountInterface` 派生），**与 `FrameEncryptorInterface` 毫无类型关系**。两条路径在发送代码里是 `if/else` 并列的：`if (sframe_required_by_negotiation_) {...} else if (frame_encryptor_ != nullptr) {...}`（[channel_send.cc:478-491](../../../webrtc/audio/channel_send.cc#L478-L491)）。

### 坑 2：加密器与解密器的线程模型**不对称**

| | 保护机制 | 允许的调用模式 |
| --- | --- | --- |
| `SframeEncryptor` | `RaceChecker access_checker_` + `RTC_DCHECK_RUNS_SERIALIZED`（[sframe_encryptor.h:55](../../../webrtc/modules/sframe/sframe_encryptor.h#L55)、[sframe_encryptor.cc:41](../../../webrtc/modules/sframe/sframe_encryptor.cc#L41)、[66](../../../webrtc/modules/sframe/sframe_encryptor.cc#L66)） | **多线程但不并发** |
| `SframeDecryptor` | `SequenceChecker`（kDetached）+ `RTC_DCHECK_RUN_ON`（[sframe_decryptor.h:58](../../../webrtc/modules/sframe/sframe_decryptor.h#L58)、[sframe_decryptor.cc:64](../../../webrtc/modules/sframe/sframe_decryptor.cc#L64)） | **单序列** |

原因见 5.5 节：发送侧有"signaling 线程同步改 key + network 线程加密"的现实路径，所以用 RaceChecker 并靠外层 `Mutex` 串行化；接收侧所有操作都被 Handle post 到同一个 `network_thread_`（[rtp_receiver.cc:287-288](../../../webrtc/pc/rtp_receiver.cc#L287-L288)），单序列就够。**看到 `RaceChecker` 就以为加密器可以随便并发调用会踩坑** —— 它是"串行化检查"而不是"互斥检查"。

### 坑 3：接收侧 per-frame 模式（T=0）**尚未实现**，帧被静默丢弃

发送端两种模式都支持（[rtp_sender_video.cc:816](../../../webrtc/modules/rtp_rtcp/source/rtp_sender_video.cc#L816) per-frame、[882](../../../webrtc/modules/rtp_rtcp/source/rtp_sender_video.cc#L882) per-packet），但接收端 `SFramePacketBuffer` 攒好帧后：

```cpp
case SframeEncryptionLevel::kFrame:
  // TODO(bugs.webrtc.org/479862368): Insert per-frame
  // media and decrypt it once the packet buffer has
  // assembled the frame.
  break;
```

[rtp_video_stream_receiver2.cc:1458-1462](../../../webrtc/video/rtp_video_stream_receiver2.cc#L1458-L1462) —— **`break` 什么都不做，不报错、不请求关键帧**。也就是说：用 `SframeMode::kPerFrame` 建立的视频通话在当前 commit 上**能发不能收**，且接收侧没有日志。`SframeVideoReceiveDelegate::DecryptFrame`（[sframe_video_receive_delegate.cc:207-230](../../../webrtc/video/sframe_video_receive_delegate.cc#L207-L230)）已写好并有单测，但生产路径上没有调用者。

**实践结论：目前可用的是 `SframeMode::kPerPacket`。**

### 坑 4：发送端只保留一把 protect key，接收端却永不回收 key

两者策略相反，且都不会告警：

```cpp
if (active_key_id_ && *active_key_id_ != key_id) {
  context_->remove_key(*active_key_id_);   // 旧 key 立即销毁
}
```

[sframe_encryptor.cc:53-56](../../../webrtc/modules/sframe/sframe_encryptor.cc#L53-L56)；而 [sframe_decryptor.cc:78-82](../../../webrtc/modules/sframe/sframe_decryptor.cc#L78-L82) 的 `RemoveDecryptionKey` 是**唯一**的删除途径，没有任何 LRU/上限。所以轮换次数越多，接收端积累的 unprotect key 越多 —— 旧 key 停留越久越不安全，清理策略完全由应用负责。另外 `SetEncryptionKey` 的顺序是"先 add 新的、再 remove 旧的"，所以在 `remove_key` 之前插入的帧用的仍是旧 key（单线程内不会发生，但这个顺序值得注意）。

### 坑 5：`api/sframe` 里没有 `KeyProvider`，也没有重放保护

- `grep -rn "KeyProvider"` 在 `api/`、`modules/sframe/`、`video/` 中**零命中**。任务简述中的 "底层 KeyProvider 概念" 在本仓库对应的实际符号就是 Handle 接口本身。
- `grep -rni "replay"` 在 `modules/sframe/`、`api/sframe/` 中**零命中**。重放保护在这个模块里**不存在** —— 既不在 Handle 里，也不在 `SframeEncryptor`/`SframeDecryptor` 里。`sframe::Context` 是否在库内部提供序列号/replay 检查属**未确认**（见坑 6）。不要凭直觉写"Handle 提供重放保护"。

### 坑 6：`third_party/sframe` 不在本 checkout 中，真正的密码学边界看不到

`modules/sframe/DEPS` 只有一行 import 规则（`"+third_party/sframe"`），而 `third_party/sframe/` 目录**不存在**。因此以下属**未确认**，不要当作已核实事实写进其他文档：`sframe::Context::max_overhead` 的具体字节数（只知道是常量、与帧长无关）；`protect/unprotect` 内部是否做 nonce/计数器管理或重放检查；SFrame header 的具体编码（key_id 位宽、是否有 counter 字段）。

能从 WebRTC 侧确认的只有：**key_id 从 header 解析**（[sframe_decryptor.cc:90-92](../../../webrtc/modules/sframe/sframe_decryptor.cc#L90-L92)）、**认证先于解密**（"Sframe verifies authentication before decrypting (RFC 9605, Section 4.5.1), so no plaintext is ever exposed here"，[sframe_decryptor_interface.h:41-43](../../../webrtc/api/sframe/sframe_decryptor_interface.h#L41-L43)）。

### 坑 7：SFrame **默认不加密**，且没有 field trial

`modules/sframe/` 与 `video/sframe_video_receive_delegate.cc`、`rtp_packetizer_sframe.cc` 中 **`FieldTrial`/`IsEnabled` 零命中**。启用链条是纯显式的、需要三层同时成立：

1. 应用调用 `CreateSframeEncryptorOrError` / `CreateSframeDecryptorOrError`（触发 `TryToEnableSframe`）；
2. SDP 协商出 `a=sframe`（双方都要支持，且 offer 里没有时 answer 不允许引入 —— `VerifySframeInAnswer`，[sdp_offer_answer.cc:472-494](../../../webrtc/pc/sdp_offer_answer.cc#L472-L494)）；
3. `sframe_options.required` 被 engine 置 true。

`crypto_options.sframe.require_frame_encryption` 默认 `false`（[crypto_options.h:86](../../../webrtc/api/crypto/crypto_options.h#L86)），且它只影响**老 FrameEncryptor 路径**（[rtp_video_stream_receiver2.cc:346](../../../webrtc/video/rtp_video_stream_receiver2.cc#L346)、[channel_send.cc:514](../../../webrtc/audio/channel_send.cc#L514)、[channel_receive.cc:791](../../../webrtc/audio/channel_receive.cc#L791)），**不控制 SFrame**，两者容易混淆。此外不可逆：`a=sframe` 协商为 disabled 后永远不能重新启用（[rtp_transceiver.cc:960-964](../../../webrtc/pc/rtp_transceiver.cc#L960-L964)），且远端 answer 去掉 `a=sframe` 时本地会**直接停掉 transceiver**（"Sframe cannot be downgraded"，[sdp_offer_answer.cc:3004-3013](../../../webrtc/pc/sdp_offer_answer.cc#L3004-L3013)）。

### 坑 8：`additional_data` 恒为空 —— SFrame 不认证 RTP 头

所有生产调用点传的 `additional_data` 都是 `{}`：[rtp_sender_video.cc:824](../../../webrtc/modules/rtp_rtcp/source/rtp_sender_video.cc#L824)（video per-frame）、[891](../../../webrtc/modules/rtp_rtcp/source/rtp_sender_video.cc#L891)（video per-packet）、[channel_send.cc:148](../../../webrtc/audio/channel_send.cc#L148)（audio）、[sframe_video_receive_delegate.cc:186](../../../webrtc/video/sframe_video_receive_delegate.cc#L186) / [229](../../../webrtc/video/sframe_video_receive_delegate.cc#L229)（接收）。

接口本身支持且单测覆盖了（[sframe_encryptor_decryptor_unittest.cc:134](../../../webrtc/modules/sframe/sframe_encryptor_decryptor_unittest.cc#L134)、[199](../../../webrtc/modules/sframe/sframe_encryptor_decryptor_unittest.cc#L199)），但**生产路径没用**。所以 SFrame 的完整性保护只覆盖媒体载荷，不覆盖 RTP 头/扩展 —— SFU 仍可篡改时间戳、序号、扩展而不被 SFrame 发现（这些由 SRTP 逐跳保护，但 SFU 是 SRTP 端点）。

### 坑 9：测试文件的组织与模块边界不一致

`modules/sframe` 的测试只覆盖密码学与 Handle 语义，**没有任何"插入点"测试**：
[sframe_encryptor_decryptor_unittest.cc:49-356](../../../webrtc/modules/sframe/sframe_encryptor_decryptor_unittest.cc#L49-L356)（往返、8 种 cipher suite 参数化于 [293](../../../webrtc/modules/sframe/sframe_encryptor_decryptor_unittest.cc#L293)、错误分类）、[sframe_encryptor_handle_unittest.cc:48-221](../../../webrtc/modules/sframe/sframe_encryptor_handle_unittest.cc#L48-L221) 与 [sframe_decryptor_handle_unittest.cc:50-220](../../../webrtc/modules/sframe/sframe_decryptor_handle_unittest.cc#L50-L220)（保序、拷贝 key、`ReleasingOffCallbackQueueDies` 死亡测试）、[synchronized_sframe_encryptor_unittest.cc:58-138](../../../webrtc/modules/sframe/synchronized_sframe_encryptor_unittest.cc#L58-L138)（并发轮换）。

插入点的测试在**别的目录**：[video/sframe_video_receive_delegate_unittest.cc:159-400](../../../webrtc/video/sframe_video_receive_delegate_unittest.cc#L159-L400)、[rtp_video_stream_receiver2_unittest.cc:806](../../../webrtc/video/rtp_video_stream_receiver2_unittest.cc#L806)、`rtp_packetizer_sframe_unittest.cc`、`rtp_depacketizer_sframe_unittest.cc`、`video/end_to_end_tests/frame_encryption_tests.cc`。找"谁把 SFrame 接进链路"要去看 `video/`，不要在 `modules/sframe` 里找。

---

## 8. 必须回答的三个问题

### (1) SFU 开启 SFrame 后还能不能做带宽自适应？它对密文能观察到什么？

**能，而且能力几乎不受影响** —— 因为带宽自适应依赖的全是**传输层元数据**，没有一项在 SFrame 保护范围内：

| SFU 需要的输入 | SFrame 是否遮蔽 | 依据 |
| --- | --- | --- |
| RTP 序号 / 时间戳 / SSRC | 否（SRTP 层可见） | SFrame 只加密 payload |
| 包到达时间、丢包、抖动 | 否 | 网络层测量 |
| 包大小 | 否 | 加密后大小可测（开销是常量） |
| RTCP 接收报告 / 传输反馈 | 否 | 走 SRTP，不经 SFrame |
| REMB / TWCC | 否 | 同上 |
| **帧边界、帧大小、关键帧位置** | **部分** | 只有 `S/P` 描述符位与 RTP 头可用；per-frame 模式下靠 `S`/`E` 位判断帧边界 |
| **码率分配、temporal/SVC 层选择** | **是（关键损失）** | 需要解析载荷描述符 → 密文不可见 |

所以：**拥塞控制（07 篇）完全正常工作**；SFU 仍能做转发、NACK、FEC、按包丢弃、按 SSRC 转发。

**它观察不到的**：编码器类型细节之外的任何媒体语义 —— 具体的分区布局、SPS/PPS、参考结构、temporal layer id（除非这些信息放在 RTP 头扩展里且未被加密）。

**一个容易被忽视的泄露**：SFrame header 里的 **key_id 是明文**（[sframe_decryptor.cc:90-92](../../../webrtc/modules/sframe/sframe_decryptor.cc#L90-L92) 注释明确 "The key id is encoded in the Sframe header"）。SFU 因此可以观察 **key 轮换的时机与频率**，这是元数据泄露。另外 per-frame vs per-packet 也由明文 `T` 位暴露（[sframe_descriptor.h:43-56](../../../webrtc/modules/rtp_rtcp/source/sframe_descriptor.h#L43-L56)）。

**SFU 做不到的（这是 SFrame 的核心代价）**：转码、混流（mixing）、服务端录制、SVC 选择性转发中的层识别、基于图像内容的任何处理。

### (2) 接收端丢一个包，SFrame 解密会失败还是成功？

**要分两层回答，这正是 per-packet 模式的设计价值所在：**

**密码学层面：其余包解密仍然成功。** per-packet 模式（T=1）下每个包携带**独立的** SFrame header 与认证标签（[rtp_sender_video.cc:769-770](../../../webrtc/modules/rtp_rtcp/source/rtp_sender_video.cc#L769-L770) 注释："Every packet carries the Sframe descriptor and its own Sframe header and authentication tag"）。丢失的包不会让其他包的 MAC 校验失败 —— 这与"整帧一个 tag"的 per-frame 模式形成对比。

**帧层面：整帧仍然被丢弃。** 无论密码学是否成功，缺包的帧无法交付解码器：

- 缺包时 `SFramePacketBuffer` 攒不出完整的 `S..E` 跑，返回 `InsertResult::kNoFrame`，帧留在缓冲里等重传（[rtp_video_stream_receiver2.cc:1443-1444](../../../webrtc/video/rtp_video_stream_receiver2.cc#L1443-L1444)）；
- 缓冲区满被迫清理时返回 `kBufferCleared`，并 `rtcp_feedback_buffer_.RequestKeyFrame()`（[1445-1448](../../../webrtc/video/rtp_video_stream_receiver2.cc#L1445-L1448)）；
- 即便凑齐了，只要有一个包**解密或解析失败**，整帧丢弃（[1487-1494](../../../webrtc/video/rtp_video_stream_receiver2.cc#L1487-L1494)）。

**关键结论：丢包不会触发 SFrame 的认证失败（不会报 `kAuthentication`）**，它表现为"帧不完整"，走的是 NACK + 关键帧请求路径。只有**密文被篡改**或**key 不对**才会产生 `kAuthentication` / `kKeyId` 错误。

若是 per-frame 模式（T=0），逻辑上**只要丢一个包，整帧密文就残缺**，无法解密任何部分 —— 这是 per-frame 模式吞吐效率高但抗丢包差的根本原因（且当前接收端根本没实现，见坑 3）。

### (3) 解密在 JitterBuffer 前还是后？为什么这个位置很重要？

**在前**（详序见 5.6 节，全部 **network thread**，`RTC_DCHECK_RUN_ON(network_queue_)` 见 [rtp_video_stream_receiver2.cc:1440](../../../webrtc/video/rtp_video_stream_receiver2.cc#L1440)）。`buffer_->InsertFrame` 在 [video_receive_stream2.cc:924](../../../webrtc/video/video_receive_stream2.cc#L924)，SFrame 解密远在其之前。

```
SRTP 解密 → 剥 descriptor → SFramePacketBuffer 组帧 → SFrame 解密
          → codec depacketize → PacketBuffer → JitterBuffer → 解码
```

**为什么这个位置很重要（三个理由，都与重传/NACK 相关）**：

1. **codec depacketize 必须看到明文。** 载荷描述符在载荷内部（[1501-1512](../../../webrtc/video/rtp_video_stream_receiver2.cc#L1501-L1512) 的 "Failed to parse decrypted Sframe payload"）。若解密放在 JitterBuffer 之后，整条 depacketize 链路都得后移，等于重写接收栈。

2. **NACK 必须在解密之前就能工作，而它做到了。** `ReportPacketToNackModule` 只看 `SequenceNumber()` 和 `recovered()`（[1559-1566](../../../webrtc/video/rtp_video_stream_receiver2.cc#L1559-L1566)），在 `ReceiveSframePacket` 的**第一行**就被调用（[1412](../../../webrtc/video/rtp_video_stream_receiver2.cc#L1412)），注释特意强调 "*also when the packet is dropped or waits in the Sframe packet buffer*"。所以包即使在 SFrame 层被丢弃或滞留，NACK 统计依然正确 —— 重传回来的是密文，重新解密一次即可，**重传路径完全不需要特殊处理**。

3. **`times_nacked` 被携带穿过整个 SFrame 缓冲。** 从解密前的 `ReportPacketToNackModule` 一直传到解密后的 `InsertDepacketizedPacket(..., frame.packets[i].times_nacked)`（[1525-1527](../../../webrtc/video/rtp_video_stream_receiver2.cc#L1525-L1527)），最后写进 `PacketBuffer::Packet::times_nacked`（[1576](../../../webrtc/video/rtp_video_stream_receiver2.cc#L1576)），供 pacer/BWE 判断重传代价。若解密发生在 JitterBuffer 之后，这条信息就会丢失或错位。

**代价**：SFrame 层必须在 codec 层之前自己攒一帧（`SFramePacketBuffer`，默认 2048 包），比非加密路径多一层组帧延迟；且 key 缺失时会整帧反复丢弃并限速请求关键帧（[1543-1557](../../../webrtc/video/rtp_video_stream_receiver2.cc#L1543-L1557)）。

---

## 9. 限制与代价（汇总）

| 限制 | 具体表现 | 依据 |
| --- | --- | --- |
| 加密后帧变大 | 每帧 `+max_overhead`（常量）；per-packet 再 +1 字节描述符，分包预算需预先扣减 `max_payload_len` | [sframe_encryptor.cc:86-88](../../../webrtc/modules/sframe/sframe_encryptor.cc#L86-L88)、[rtp_sender_video.cc:768-774](../../../webrtc/modules/rtp_rtcp/source/rtp_sender_video.cc#L768-L774) |
| padding 语义被改写 | 解密后清 padding，因 BWE 已计过账 | [sframe_video_receive_delegate.cc:200-201](../../../webrtc/video/sframe_video_receive_delegate.cc#L200-L201) |
| SFU 无法做媒体处理 | 不能转码/混流/服务端录制/按层选择性转发 | 见第 2 节 |
| key 分发与生命周期在应用侧 | WebRTC 只提供 `SetEncryptionKey` 机制，无 key server、无轮换协议；接收端 key 永不自动回收（坑 4） | [rtp_sender_interface.h:166-170](../../../webrtc/api/rtp_sender_interface.h#L166-L170)、[sframe_decryptor.cc:78-82](../../../webrtc/modules/sframe/sframe_decryptor.cc#L78-L82) |
| 无重放保护 / 不认证 RTP 头 | `replay` 零命中；`additional_data` 恒空（坑 5、坑 8） | grep 结果、见坑 8 各调用点 |
| 与 RED 互斥（音频） | SFrame 启用时剥离/禁用 RED | [webrtc_voice_engine.cc:1614-1625](../../../webrtc/media/engine/webrtc_voice_engine.cc#L1614-L1625)、[codec_vendor.cc:1417-1420](../../../webrtc/pc/codec_vendor.cc#L1417-L1420) |
| 不可逆 | 协商成 disabled 后无法再启用；answer 去掉 `a=sframe` 会停 transceiver | [rtp_transceiver.cc:960-964](../../../webrtc/pc/rtp_transceiver.cc#L960-L964)、[sdp_offer_answer.cc:3004-3013](../../../webrtc/pc/sdp_offer_answer.cc#L3004-L3013) |
| 功能缺口 | 视频接收 per-frame 未实现；音频接收 SFrame 未接入 | [rtp_video_stream_receiver2.cc:1458-1462](../../../webrtc/video/rtp_video_stream_receiver2.cc#L1458-L1462)、[channel_receive.cc:791](../../../webrtc/audio/channel_receive.cc#L791) |

---

## 10. 未确认项

1. `sframe::Context` 内部是否做 nonce/计数器管理与重放检查 —— 库未同步（`third_party/sframe/` 不存在）。
2. `sframe::Context::max_overhead` 的确切字节数（每种 cipher suite 可能不同；WebRTC 侧只用 `GetMaxCiphertextByteSize(0)` 表示"最大值"）。
3. SFrame header 的精确位布局（key_id 位宽、是否有 counter 字段）。
4. 音频接收侧是否有计划接入 SFrame 解密 —— 只看到 `audio/channel_receive.cc` 完全没有 SFrame 代码路径。
5. `require_frame_encryption` 与 SFrame `required` 在同时置位时的交互语义 —— 两者控制不同路径（坑 7），未见显式的互斥或联合校验。
