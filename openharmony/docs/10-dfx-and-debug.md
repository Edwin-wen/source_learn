---
doc_id: FLOW-10
title: DFX 与调试：Hilog、Hiview、hitrace 与 hdc
owner: flow-dfx
status: done
confidence: high
source_root: /home/edwin/SourceCode/openharmony
source_rev: "manifest f61cde98"
scope_in:
  - "base/hiviewdfx/hilog：hilogd 进程入口 HilogdEntry 的初始化（输入 socket / 控制通道 / 输出通道 / 落盘恢复），客户端写日志 API（interfaces/native 的 HILOG* 宏 + frameworks/libhilog 的 HiLogPrint → Unix dgram socket），日志环形缓冲与回读（HilogBuffer / CmdExecutor），落盘（hilog tool → ioctl → LogPersister / LogPersisterRotator → /data/log/hilog）"
  - "base/hiviewdfx/hiview：main.cpp → HiviewPlatform::GetInstance / InitEnvironment 的插件加载（PluginConfig、LoadBusinessPlugin、LoadPluginBundles、LoadDynamicPlugin），事件/故障采集入口（SysEventSource 插件、Faultlogger 插件 → faultloggerd）"
  - "base/hiviewdfx/faultloggerd：仅点到服务入口（main → InitHelperServer / InitMainServer）与客户端请求 API（RequestFileDescriptor），不展开 crash 解析"
  - "base/hiviewdfx/hisysevent：HiSysEventWrite 宏 → HiSysEvent::SendSysEvent → Transport::SendData 的 Unix dgram 上报入口"
  - "base/hiviewdfx/hitrace：客户端打点宏/API（HITRACE_METER* / StartTrace → trace_marker）与 hitrace 命令行 main 的采集入口"
  - "developtools/hdc：设备端 hdcd（daemon/main.cpp）与主机端 hdc（host/main.cpp）的进程模型、host server/client 分工、连接/传输/端口转发/文件传输主路径"
scope_out:
  - "每个 hiview 插件的业务逻辑（freeze_detector / reliability / usage_event_report 等只点名）"
  - "faultloggerd 的 crash 解析、minidump/coredump 细节与信号处理实现"
  - "日志格式规范全文、各域/标签的清单、hitrace 采集文件格式细节"
  - "lite 版（hilog_lite / hiview_lite / hdc 的 daemon_lite、hdc_lite、blackbox_lite 等）"
  - "hdc 的鉴权/加密细节（auth.cpp、extra_auth、hdc_ssl 只给位置）"
entry_anchor: "main @ base/hiviewdfx/hilog/services/hilogd/main.cpp:227"
exit_anchor: "main @ developtools/hdc/src/host/main.cpp:593"
handoff:
  - peer: FLOW-01
    direction: in
    anchor_id: "H-DFX-TO-ALL"
    from: "main @ base/hiviewdfx/hilog/services/hilogd/main.cpp:227"
    to: "HiLogPrint @ base/hiviewdfx/hilog/frameworks/libhilog/hilog_printf.cpp:521"
  - peer: FLOW-02
    direction: in
    anchor_id: "H-DFX-TO-ALL"
    from: "HilogdEntry @ base/hiviewdfx/hilog/services/hilogd/main.cpp:135"
    to: "HiLogPrint @ base/hiviewdfx/hilog/frameworks/libhilog/hilog_printf.cpp:521"
  - peer: FLOW-03
    direction: in
    anchor_id: "H-DFX-TO-ALL"
    from: "HiSysEventWrite @ base/hiviewdfx/hisysevent/interfaces/native/innerkits/hisysevent/include/hisysevent.h:794"
    to: "SendData @ base/hiviewdfx/hisysevent/interfaces/native/innerkits/hisysevent/transport.cpp:137"
  - peer: FLOW-04
    direction: in
    anchor_id: "H-DFX-TO-ALL"
    from: "main @ developtools/hdc/src/daemon/main.cpp:304"
    to: "HiLogPrint @ base/hiviewdfx/hilog/frameworks/libhilog/hilog_printf.cpp:521"
  - peer: FLOW-05
    direction: in
    anchor_id: "H-DFX-TO-ALL"
    from: "main @ developtools/hdc/src/host/main.cpp:593"
    to: "HiLogPrint @ base/hiviewdfx/hilog/frameworks/libhilog/hilog_printf.cpp:521"
  - peer: FLOW-06
    direction: in
    anchor_id: "H-DFX-TO-ALL"
    from: "main @ base/hiviewdfx/hitrace/cmd/hitrace_cmd.cpp:2165"
    to: "StartTrace @ base/hiviewdfx/hitrace/interfaces/native/innerkits/src/hitrace_meter.cpp:1074"
  - peer: FLOW-07
    direction: in
    anchor_id: "H-DFX-TO-ALL"
    from: "HILOG_INFO @ base/hiviewdfx/hilog/interfaces/native/innerkits/include/hilog/log_c.h:117"
    to: "HiLogPrint @ base/hiviewdfx/hilog/frameworks/libhilog/hilog_printf.cpp:521"
  - peer: FLOW-08
    direction: in
    anchor_id: "H-DFX-TO-ALL"
    from: "HiSysEventWrite @ base/hiviewdfx/hisysevent/interfaces/native/innerkits/hisysevent/include/hisysevent.h:794"
    to: "HiLogPrint @ base/hiviewdfx/hilog/frameworks/libhilog/hilog_printf.cpp:521"
  - peer: FLOW-09
    direction: in
    anchor_id: "H-DFX-TO-ALL"
    from: "main @ base/hiviewdfx/hiview/main.cpp:29"
    to: "HiLogPrint @ base/hiviewdfx/hilog/frameworks/libhilog/hilog_printf.cpp:521"
unverifiable:
  - "本机无 out/、无设备、无 SDK：hilogd / hiview / hdcd / hdc 的启动配置最终合并结果（productdefine/common 已 checkout，但无 out 镜像）、socket 的实际属主/权限、落盘文件的实际内容与轮转时机均未运行验证，全部结论来自源码与 .cfg 文本。"
  - "hiview 的 plugin_config 与 * _plugin_config 是构建期由各仓 bundle.json / plugin_build.json 汇总生成的（base/hiviewdfx/hiview/build/copy_plugin_config.py），本树 base/hiviewdfx/hiview/build/plugin_build.json 只是空模板（plugins/pipelines 为空对象），因此**无法核对标准产品最终加载的插件清单与 pipeline**；本文只能以 /system/etc/hiview/plugin_config（由 DEFAULT_PLUGIN_CONFIG_NAME 推出）与 LoadBusinessPlugin/LoadPluginBundles 的读取逻辑为准。"
  - "任务契约写的 base/hiviewdfx/hilog/frameworks/native 在本 checkout 中不存在；实际客户端实现位于 base/hiviewdfx/hilog/frameworks/libhilog（native 侧管入口在 interfaces/native/innerkits）。本文按实际路径锚定。"
  - "hdc 的主机端在 OHOS 上也会把 hdc 当作 device 侧工具（__OHOS__ 分支走 UDS 连接），但 UDS socket 的实际路径与 host server 的拉起方式（PullupServer / service_control）未在树内找到完整闭环；本文以 TCP/USB 与 client-host server 模型为主。"
  - "hitrace 的采集后端通过 hiview 的统一采集（UnifiedCollection / TraceClient，头文件 base/hiviewdfx/hiview/interfaces/inner_api/unified_collection/client/trace_collector_client.h）落到采集服务，采集服务实现与 filesystem 布局未逐行读；本文只锚到 hitrace 客户端与命令行入口。"
  - "hilogd 的 kmsg 采集（LogKmsg）与 hilog -p 隐私、流控（FlowCtrlDomain / IsNeedProcFlowCtr）只看入口与开关，未展开算法。"
open_questions:
  - "hilogd.cfg 里 hilogd 的 \"disabled\": 1 与同文件 init 段 \"start hilogd\" 并存（hilogd.cfg:17 与 hilogd.cfg:7）：到底是 init 显式 start 生效，还是 disabled 位在 init 标准流程中另有含义，需要对照 init 服务解析与产品实际启动日志确认（本树无 out/）。"
  - "标准系统启动时谁来下发默认落盘任务（hilog -w start）？本 checkout 中只有 updater 与部分 board 的 init.cfg 里能看到 \"exec /system/bin/hilog -w start ...\"，base/startup 与 base/hiviewdfx 下没有标准开机下达该命令的 cfg；而 hilog 知识文档描述了 jobId 1/2 的默认落盘任务（4MB×10、ZLIB）。默认任务由谁启动、是否由 hilogd 内部自动创建，未在源码中找到。"
  - "hdc 的 host server 侧同时支持 TCP 端口（默认 8710）与 UDS（OHOS 上默认 UDS_STR=\"uds\"）；client 二进制与 server 是否总在同一进程空间外、\"hdc list targets\" 的 daemon 发现是走 UDP 广播还是 connectKey 查询，本文只确认了 HdcHostTCP::ConnectDaemon / HdcHostUSB::ConnectDetectDaemon 两个入口，发现/重连状态机未读全。"
  - "hdc 的端口转发（fport/rport）主从两端分别是 HdcHostForward 与 HdcDaemonForward，均继承 HdcForwardBase；一次 fport 命令在 host server 与 daemon 之间如何分配 task id、多路复用的参数布局（forwardParameterBufSize 8 字节前缀）未逐字段核对。"
  - "hitrace 命令行的 boot-trace 分支额外校验 EUID root / 由 init 拉起 / const.debuggable（hitrace_cmd.cpp:2165 附近），而普通 record/snapshot 走统一采集；两套权限模型是否等价未在本机验证。"
  - "faultloggerd 进程同时起 helper（InitHelperServer）与 main（InitMainServer）两个 epoll 服务端，分别监听不同 socket；哪个 socket 负责普通应用请求、哪个负责 crash 上报，本文只确认了双服务启动，未逐 socket 名核对。"
---

# FLOW-10 DFX 与调试：Hilog、Hiview、hitrace 与 hdc

> 阅读对象：想弄明白「设备上的日志/Trace/系统事件从哪条代码路径产生、存在哪、怎么被拉走」以及「hdc 为什么既有设备端进程又有主机端进程」的人。
> 所有源码位置都是相对本文件的 VSCode 可跳转链接（`../../../openharmony/...`），锚点表的行号已由 `plan/verify_anchors.py` 机械校验。
> 本文只写 standard 形态；lite 版（hilog_lite / hiview_lite / hdc_lite / daemon_lite）只在第 5 节点名。

---

## 1. 一句话总览

**DFX 在 OpenHarmony 里是「一条日志写路径 + 两种事件收集方式 + 两个跨进程调试通道」：**

- **Hilog**：应用/服务在进程内调 `HILOG_*` 宏（C/C++）或 `HiLogPrint`（C），经 `libhilog` 打包成 `HilogMsg` + tag + 文本，通过 `/dev/unix/socket/hilogInput` 这个 AF_UNIX **SOCK_DGRAM** 发给常驻进程 **hilogd**；hilogd 在 `HilogdEntry` 里启三类线程：收日志线程（`HilogInputSocketServer`）、控制线程（`CmdExecutor` 监听 `hilogControl`）、输出线程（`CmdExecutor` 监听 `hilogOutput`），日志先进 `HilogBuffer` 环形缓冲，`hilog -w start` 经 ioctl 让 hilogd 起 `LogPersister` 线程按 `LogFilter` 把日志从 buffer 抽出来压缩轮转到 `/data/log/hilog/`。
- **Hiview**：常驻进程 hiview 的 `main` 调 `HiviewPlatform::GetInstance().InitEnvironment()`，解析 `/system/etc/hiview/plugin_config` 加载静态/动态插件并建 pipeline；系统事件（`HiSysEventWrite` → `Transport::SendData` → `/dev/unix/socket/hisysevent` 的 dgram）由 `SysEventSource` 插件收进 hiview；故障（crash）则由独立的 **faultloggerd** 进程接收信号/请求并生成故障文件，hiview 的 `Faultlogger` 插件再消费这些事件。
- **hitrace**：进程内调 `HITRACE_METER*` / `StartTrace` 写内核 `trace_marker`（ftrace），离线用 `hitrace` 命令经统一采集服务起停/dump。
- **hdc**：设备端 **hdcd**（`daemon/main.cpp`）与主机端 **hdc**（`host/main.cpp`）通过 libuv 异步 IO；主机端一个 `hdc` 既是 server（`-m`，监听本地 TCP 8710 / UDS）又是 client（命令行），设备端 `HdcDaemon` 同时监听 TCP/USB；连接建立在 `SessionHandShake` 握手 + 认证上，之后用一个统一的 `PayloadProtect + PayloadHead` 协议把命令/数据分包传输；文件传输走 `HdcFile`（`HdcTransferBase` 的状态机），端口转发走 `HdcForwardBase`。

一句话：**日志是「进程内打包 → Unix dgram socket → hilogd 环形缓冲 → 落盘/回读」；事件是「进程内打包 → Unix dgram socket → hiview 插件流水线」；调试是「主机 hdc server/client ↔ 设备 hdcd」的同一套通道。**

---

## 2. 时序图

### 2.1 应用打日志 → hilogd 落盘 → hdc 拉取

```mermaid
sequenceDiagram
    autonumber
    participant APP as 应用/服务进程 (cpp/ets, 任意 uid)
    participant LIB as libhilog (HiLogPrintArgs, cpp)
    participant SOCK as /dev/unix/socket/hilogInput (AF_UNIX SOCK_DGRAM)
    participant HD as hilogd 进程 (logd)
    participant BUF as HilogBuffer (环形缓冲)
    participant PST as hilogd.pst 落盘线程 (LogPersister)
    participant FS as /data/log/hilog/ (hilog.NNN.*.gz)
    participant CLI as 主机端 hdc (hdc shell/file recv, cpp)
    participant DA as 设备端 hdcd (HdcDaemon, cpp)

    APP->>LIB: HILOG_INFO(LOG_APP, "hello %{public}s", ...)
    LIB->>LIB: HiLogPrintArgs：组 HilogMsg 头 + vsnprintfp_s 格式化 + 流控
    LIB->>SOCK: HilogWriteLogMessage → WriteV(header, tag, content)
    HD->>HD: HilogInputSocketServer::ServingThread 收包
    HD->>HD: LogCollector::onDataRecv：校验 domain / 流控 / 补 pid
    HD->>BUF: HilogBuffer::Insert 入环形缓冲
    Note over CLI,DA: 另一条独立链路：主机 hdc 命令
    CLI->>DA: ExecuteCommand → ConnectServerForClient（TCP 8710 / USB）
    DA->>DA: Handshake + HandDaemonAuth
    CLI->>DA: CMD_SHELL_INIT/CMD_SHELL_DATA（运行 hilog -r / ls / cat）
    DA->>HD: （命令进程内）hilog -r 经 logIoctl 连 hilogInput 之外的 hilogOutput
    Note over PST,FS: 落盘是 hilogd 侧独立线程，由 hilog -w start 触发
    HD->>HD: ServiceController::HandlePersistStartRqst（来自 hilogtool 的 ioctl）
    HD->>PST: StartPersistStoreJob → LogPersister::Init/Start
    PST->>BUF: ReceiveLogLoop → HilogBuffer::Query(LogFilter, ReaderId)
    PST->>PST: WriteLogData → 格式化 → 压缩缓冲
    PST->>FS: WriteCompressedLogs → LogPersisterRotator::Input 写文件
    CLI->>DA: hdc file recv /data/log/hilog/hilog.xxx.gz
    DA->>DA: HdcFile::BeginTransfer → SlaveCheck → CMD_FILE_CHECK/DATA/FINISH
    DA-->>CLI: 文件字节回流到主机磁盘
```

### 2.2 系统事件与故障采集（两条独立入口）

```mermaid
sequenceDiagram
    autonumber
    participant P as 任意进程 (cpp)
    participant HS as hiview 进程 (HiviewPlatform, cpp)
    participant FP as 崩溃进程 (cpp, 被信号)
    participant FLD as faultloggerd 进程 (cpp)
    participant SYS as /dev/unix/socket/hisysevent (AF_UNIX SOCK_DGRAM)
    participant HP as hiview 插件 (Faultlogger / SysEventSource)

    P->>P: HiSysEventWrite(domain, eventName, type, ...)
    P->>SYS: HiSysEvent::SendSysEvent → Transport::SendData
    HS->>HP: LoadBusinessPlugin 加载插件 / StartLoop 后派发事件
    P->>HP: SysEventSource::OnLoad 订阅事件流
    FP->>FLD: crash 后经 socket 请求 / 信号触发
    FLD->>FLD: main → InitHelperServer / InitMainServer，epoll 收请求
    FLD->>HP: 生成 /data/log/faultlog/... 故障文件（由 Faultlogger 插件消费）
    HP->>HP: Faultlogger::OnEvent → 按 eventName 处理故障
```

### 2.3 hdc 端口转发（fport/rport）

```mermaid
sequenceDiagram
    autonumber
    participant C as 主机 hdc client (cpp)
    participant S as 主机 hdc server (HdcClient/Server, cpp)
    participant D as 设备 hdcd (HdcDaemon, cpp)
    participant F as HdcForwardBase 子类 (cpp)

    C->>S: hdc fport tcp:1234 tcp:5678
    S->>S: HdcClient::ExecuteCommand → ConnectToServer
    S->>D: 建立 session + handshake
    S->>F: HdcHostForward（TASK_FORWARD）
    F->>F: HdcForwardBase::BeginForward 解析节点 → SetupPoint
    F->>D: CMD_FORWARD_INIT / CMD_FORWARD_CHECK
    D->>F: HdcDaemonForward::CommandDispatch
    F->>F: DoForwardBegin → BeginForwardTcp(uv_read_start)
    F->>F: ListenCallback/OnAccept 转发数据（CMD_FORWARD_DATA）
```

---

## 3. 分阶段正文

### 3.1 Hilog 客户端：宏 → HiLogPrint → Unix dgram

**做什么**

- 对外宏在 `interfaces/native/innerkits/include/hilog/log_c.h`（C）与 `log_cpp.h`（C++）：`HILOG_DEBUG/INFO/WARN/ERROR/FATAL` 都展开为 `HILOG_IMPL(type, level, domain, tag, ...)` → `HiLogPrint(...)`；C++ 侧 `HiLogInfo(label, fmt, ...)` 等同理；`HILOG_COMM_*` 是固定 `LOG_CORE` 的变体（[log_c.h:117](../../../openharmony/base/hiviewdfx/hilog/interfaces/native/innerkits/include/hilog/log_c.h#L117)、[log_c.h:140](../../../openharmony/base/hiviewdfx/hilog/interfaces/native/innerkits/include/hilog/log_c.h#L140)、[log_cpp.h:90](../../../openharmony/base/hiviewdfx/hilog/interfaces/native/innerkits/include/hilog/log_cpp.h#L90)）。ArsTS 侧 `@ohos.hilog` 的 NAPI 最后也落到同一个 `HiLogPrint`（[hilog_napi_base.cpp:334](../../../openharmony/base/hiviewdfx/hilog/interfaces/js/kits/napi/src/hilog/src/hilog_napi_base.cpp#L334)）。
- 实现入口 `HiLogPrint` → `HiLogPrintArgs`（[hilog_printf.cpp:521](../../../openharmony/base/hiviewdfx/hilog/frameworks/libhilog/hilog_printf.cpp#L521)、[hilog_printf.cpp:411](../../../openharmony/base/hiviewdfx/hilog/frameworks/libhilog/hilog_printf.cpp#L411)）：取 `CLOCK_REALTIME`/`CLOCK_MONOTONIC` 填 `HilogMsg` 头，`vsnprintfp_s` 做格式化与隐私参数替换，`LOG_FATAL` 时缓存最后一条 fatal 消息；`type == LOG_KMSG` 走 `LogToKmsg`，其余走 `PrintLog` → `HilogWriteLogMessage`（[hilog_printf.cpp:514](../../../openharmony/base/hiviewdfx/hilog/frameworks/libhilog/hilog_printf.cpp#L514)）。客户端还有一层**进程内流控**（`IsNeedProcFlowCtr`，仅对 `LOG_APP` 且非 debuggable HAP 生效）。
- 发送端 `HilogWriteLogMessage` → `HilogInputSocketClient::WriteLogMessage`（[hilog_input_socket_client.cpp:25](../../../openharmony/base/hiviewdfx/hilog/frameworks/libhilog/socket/hilog_input_socket_client.cpp#L25)、[hilog_input_socket_client.cpp:41](../../../openharmony/base/hiviewdfx/hilog/frameworks/libhilog/socket/hilog_input_socket_client.cpp#L41)）：懒连接（`DgramSocketClient::CheckSocket`），用 3 段 `iovec` 一次 `writev` 发 header+tag+content；写失败会重连再写一次。socket 路径是 `SOCKET_FILE_DIR "/dev/unix/socket/"` + `INPUT_SOCKET_NAME "hilogInput"`（[hilog_base.h:22](../../../openharmony/base/hiviewdfx/hilog/frameworks/libhilog/include/hilog_base.h#L22)、[hilog_base.h:23](../../../openharmony/base/hiviewdfx/hilog/frameworks/libhilog/include/hilog_base.h#L23)）。

**关键锚点**

- `HiLogPrint`（[hilog_printf.cpp:521](../../../openharmony/base/hiviewdfx/hilog/frameworks/libhilog/hilog_printf.cpp#L521)）
- `HiLogPrintArgs`（[hilog_printf.cpp:411](../../../openharmony/base/hiviewdfx/hilog/frameworks/libhilog/hilog_printf.cpp#L411)）
- `HilogWriteLogMessage` / `HilogInputSocketClient::WriteLogMessage`（[hilog_input_socket_client.cpp:25](../../../openharmony/base/hiviewdfx/hilog/frameworks/libhilog/socket/hilog_input_socket_client.cpp#L25)、[:41](../../../openharmony/base/hiviewdfx/hilog/frameworks/libhilog/socket/hilog_input_socket_client.cpp#L41)）
- 宏定义（[log_c.h:117](../../../openharmony/base/hiviewdfx/hilog/interfaces/native/innerkits/include/hilog/log_c.h#L117)）

**为什么这么设计**

- 日志调用必须**低耦合、低阻塞**：调用方只做一次格式化 + 一次非阻塞 dgram 发送，不等待磁盘；`SOCK_DGRAM` 丢消息不阻塞调用者，也天然允许 hilogd 尚未启动（发送失败只是返回错误）。这也解释了 hilog 的**流控在进程内也做一层**（防止应用一个进程打爆 socket 与 hilogd）。
- 消息头固定 `HilogMsg` + 变长 tag/content，避免所有字段都进格式化字符串后还要二次解析。

**常见误解**

- 以为日志是先写文件再读。**不是**：进程内没有日志文件，全部走 socket 交给 hilogd；文件只由 hilogd 的落盘线程写。
- 以为 `HILOG_INFO` 是函数。它是宏，展开为 `HiLogPrint`；`LOG_DOMAIN`/`LOG_TAG` 在头文件里有默认值（[log_c.h:115](../../../openharmony/base/hiviewdfx/hilog/interfaces/native/innerkits/include/hilog/log_c.h#L115) 附近）。

### 3.2 hilogd 内部：输入 socket、缓冲、控制/输出双通道

**做什么**

- 入口 `main`（[main.cpp:227](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/main.cpp#L227)）只调 `HilogdEntry`（[main.cpp:135](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/main.cpp#L135)）。`HilogdEntry` 依次：
  1. 建 `HilogBuffer hilogBuffer(true)` 与 `LogCollector logCollector(hilogBuffer)`；
  2. 建 `HilogInputSocketServer` 并以 `RunServingThread()` 起线程（[main.cpp:158](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/main.cpp#L158)、[main.cpp:168](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/main.cpp#L168)），收包回调 = `LogCollector::onDataRecv`（ucred 版本见 [log_collector.cpp:69](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/log_collector.cpp#L69)）；
  3. ffrt 提交**落盘恢复**任务：等 `/data/log/hilog/` 出现后 `RestorePersistJobs`（[main.cpp:173](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/main.cpp#L173)、[service_controller.cpp:975](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/service_controller.cpp#L975)）；
  4. 按 `IsKmsgSwitchOn()` 决定是否起 `LogKmsg`；
  5. 起控制线程：`CmdExecutor controlExecutor(..., controlCmdList)` 监听 `hilogControl`，处理 PERSIST_*/BUFFERSIZE_*/STATS_*/FLOWCTRL/LOG_REMOVE/KMSG 等 ioctl（[main.cpp:214](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/main.cpp#L214)、[main.cpp:215](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/main.cpp#L215)）；
  6. 主线程做输出：`CmdExecutor outputExecutor` 只收 `OUTPUT_RQST`，监听 `hilogOutput`（[main.cpp:220](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/main.cpp#L220)）。`CmdExecutor::MainLoop` 在 [cmd_executor.cpp:48](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/cmd_executor.cpp#L48)。
- 收包后 `LogCollector` 校验长度/domain，做域流控，调 `InsertLogToBuffer`（[log_collector.cpp:128](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/log_collector.cpp#L128)）最终 `HilogBuffer::Insert`（[log_buffer.cpp:88](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/log_buffer.cpp#L88)）。读取端 `HilogBuffer::Query` 是给落盘线程用的带 `ReaderId` 的迭代器（[log_buffer.cpp:223](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/log_buffer.cpp#L223)）。
- **两套 socket 分工**：`GetSocketName` 规定 `OUTPUT_RQST` 走 `OUTPUT_SOCKET_NAME "hilogOutput"`，其他 ioctl 走 `CONTROL_SOCKET_NAME "hilogControl"`（[log_ioctl.cpp:22](../../../openharmony/base/hiviewdfx/hilog/frameworks/libhilog/ioctl/log_ioctl.cpp#L22)、[hilog_common.h:27](../../../openharmony/base/hiviewdfx/hilog/frameworks/libhilog/include/hilog_common.h#L27)、[hilog_common.h:28](../../../openharmony/base/hiviewdfx/hilog/frameworks/libhilog/include/hilog_common.h#L28)）。
- 服务端由 init 从 `hilogd.cfg` 拉起：`"start hilogd"`、服务 `hilogd`（`/system/bin/hilogd`、`uid logd`），并声明 3 个 AF_UNIX socket：`hilogInput`（SOCK_DGRAM，权限 0222，带 PASSCRED）、`hilogOutput`（SOCK_SEQPACKET，0666）、`hilogControl`（SOCK_SEQPACKET，0660）（[hilogd.cfg:7](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/etc/hilogd.cfg#L7)、[hilogd.cfg:17](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/etc/hilogd.cfg#L17)、[hilogd.cfg:25](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/etc/hilogd.cfg#L25)、[hilogd.cfg:36](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/etc/hilogd.cfg#L36)、[hilogd.cfg:47](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/etc/hilogd.cfg#L47)）。

**关键锚点**

- `main` / `HilogdEntry`（[main.cpp:227](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/main.cpp#L227)、[:135](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/main.cpp#L135)）
- `HilogInputSocketServer`（[main.cpp:158](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/main.cpp#L158)）
- `onDataRecv`（[log_collector.cpp:69](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/log_collector.cpp#L69)）、`InsertLogToBuffer`（[:128](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/log_collector.cpp#L128)）
- `HilogBuffer::Insert`（[log_buffer.cpp:88](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/log_buffer.cpp#L88)）、`HilogBuffer::Query`（[:223](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/log_buffer.cpp#L223)）
- `CmdExecutor::MainLoop`（[cmd_executor.cpp:48](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/cmd_executor.cpp#L48)）、`GetSocketName`（[log_ioctl.cpp:22](../../../openharmony/base/hiviewdfx/hilog/frameworks/libhilog/ioctl/log_ioctl.cpp#L22)）

**为什么这么设计**

- **控制与数据分离**：`hilogOutput` 单独放读日志流（`hilog -r`/`hilog` 实时看日志），慢消费者（比如一个人在前台 `hilog` 刷屏）不会阻塞控制面（`hilog -w start`、改 buffer size）；反过来控制面权限更紧（0660 只有 log 组）。
- 输入用 **dgram + PASSCRED**：内核附带调用者凭证，hilogd 可以拿到真实 `pid`（ucred 分支），同时不要求每个调用方都做 connect 握手。
- 缓冲是**进程内环形缓冲**，落盘是**旁路消费者**：落盘关闭时日志仍然可实时读，落盘失败不影响主路径。

**常见误解**

- 以为 `hilog -r` 读的是文件。它读的是 hilogOutput socket 上的内存缓冲；只有 `-w` 落盘后的文件才在 `/data/log/hilog/`。
- 以为 hilogd 有「会话」概念给每个客户端。输入是 datagram，无 session；输出 socket 是 SEQPACKET，一个客户端持久连接而已。

### 3.3 落盘：hilog tool → ioctl → LogPersister → Rotator

**做什么**

- 命令端：`hilog` 可执行文件入口 `main` → `HilogEntry`（[hilogtool/main.cpp:1110](../../../openharmony/base/hiviewdfx/hilog/services/hilogtool/main.cpp#L1110)、[:1180](../../../openharmony/base/hiviewdfx/hilog/services/hilogtool/main.cpp#L1180)）；`hilog -w start` 对应 `PersistTaskStart`（[hilogtool/main.cpp:904](../../../openharmony/base/hiviewdfx/hilog/services/hilogtool/main.cpp#L904)），构造 `LogIoctl ioctl(IoctlCmd::PERSIST_START_RQST, ...)` 经 `hilogControl` 发请求（[hilogtool/main.cpp:908](../../../openharmony/base/hiviewdfx/hilog/services/hilogtool/main.cpp#L908)）。
- 服务端：`ServiceController::HandlePersistStartRqst`（[service_controller.cpp:602](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/service_controller.cpp#L602)）等目录（`HILOG_FILE_DIR "/data/log/hilog/"`，[hilog_common.h:29](../../../openharmony/base/hiviewdfx/hilog/frameworks/libhilog/include/hilog_common.h#L29)）、校验请求、`LogPersister::Query` 查任务数上限，再 `StartPersistStoreJob`（[service_controller.cpp:588](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/service_controller.cpp#L588)）。
- 落盘线程：`LogPersister::Init`（[log_persister.cpp:127](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/log_persister.cpp#L127)）建 mmap 的临时未压缩文件（[log_persister.cpp:211](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/log_persister.cpp#L211)）；`Start`（[:315](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/log_persister.cpp#L315)）起 `ReceiveLogLoop`（[:334](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/log_persister.cpp#L334)）→ `HilogBuffer::Query` → `WriteLogData`（[:261](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/log_persister.cpp#L261)）→ 满缓冲 `WriteCompressedLogs`（[:301](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/log_persister.cpp#L301)）→ `LogPersisterRotator::Input` 写轮转文件（[log_persister_rotator.cpp:94](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/log_persister_rotator.cpp#L94)）。
- 崩溃恢复：hilogd 启动时 ffrt 任务等 `/data/log/hilog/` 就绪后 `RestorePersistJobs`（[service_controller.cpp:975](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/service_controller.cpp#L975)），扫描 `LOG_PERSISTER_DIR` 的 `*.info`（含 FNV-1a hash 校验）重建任务。轮转文件命名/压缩/默认参数见仓库知识文档 `base/hiviewdfx/hilog/docs/knowledge/log-persistence.md`（只作说明，不引用为锚点）。

**关键锚点**

- `PersistTaskStart`（[hilogtool/main.cpp:904](../../../openharmony/base/hiviewdfx/hilog/services/hilogtool/main.cpp#L904)）
- `HandlePersistStartRqst` / `StartPersistStoreJob`（[service_controller.cpp:602](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/service_controller.cpp#L602)、[:588](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/service_controller.cpp#L588)）
- `LogPersister::Start` / `ReceiveLogLoop` / `WriteLogData` / `WriteCompressedLogs`（[log_persister.cpp:315](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/log_persister.cpp#L315)、[:334](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/log_persister.cpp#L334)、[:261](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/log_persister.cpp#L261)、[:301](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/log_persister.cpp#L301)）
- `LogPersisterRotator::Input`（[log_persister_rotator.cpp:94](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/log_persister_rotator.cpp#L94)）
- `RestorePersistJobs`（[service_controller.cpp:975](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/service_controller.cpp#L975)）

**为什么这么设计**

- 落盘做成**可选 job**而不是默认行为：默认常开落盘会持续写闪存，所以由 `hilog -w start` 显式开启、按 `LogFilter`（level/tag/domain/type）过滤，参数（文件大小 4MB、文件数 10、压缩算法）由请求下发，服务端只做校验与上限（`MAX_JOBS` / `MAX_LOG_FILE_NUM`）。
- **两段式（先压缩缓冲、再轮转）**：`ReceiveLogLoop` 不直接写最终文件，而是先把格式化后的行写进 mmap 辅助文件，缓冲满才压缩一次，减少小 IO 与压缩开销；辅助文件 + `.info` 就是崩溃恢复的状态载体。
- 恢复用**校验和**判断 `.info` 是否被写坏，坏文件直接跳过——宁可丢一个 job 的恢复，也不把损坏状态重放。

**常见误解**

- 以为落盘是「写进 buffer 的同时写文件」。落盘线程是**独立消费者**，用 `ReaderId` 追 `HilogBuffer`；关掉落盘任务后 buffer 仍继续转。
- 以为 hilogd 崩溃后落盘任务自动接着写。重启后是 `RestorePersistJobs` 用 `.info` 重建，不是指针续写；辅助文件里未压缩的尾巴会被压缩落成新文件。

### 3.4 Hiview：入口与插件加载

**做什么**

- `main`（[main.cpp:29](../../../openharmony/base/hiviewdfx/hiview/main.cpp#L29)）：先尝试关线程缓存/延迟释放（`MemoryUtil`），取单例 `HiviewPlatform::GetInstance()`（[:35](../../../openharmony/base/hiviewdfx/hiview/main.cpp#L35)），调 `InitEnvironment()`（[:37](../../../openharmony/base/hiviewdfx/hiview/main.cpp#L37)）；失败 `_exit(-1)`。成功后再建两个内存对象并起服务：`DumpManagerCpuService::StartService`（[:43](../../../openharmony/base/hiviewdfx/hiview/main.cpp#L43)）、`HiviewService::StartService`（[:47](../../../openharmony/base/hiviewdfx/hiview/main.cpp#L47)），最后 `hiview.StartLoop()`（[:50](../../../openharmony/base/hiviewdfx/hiview/main.cpp#L50)）。
- `HiviewPlatform::InitEnvironment`（[hiview_platform.cpp:111](../../../openharmony/base/hiviewdfx/hiview/core/hiview_platform.cpp#L111)）的顺序：等 `bootevent.samgr.ready`（5s）→ 建工作目录（`CreateWorkingDirectories`，会读 `hiview_platform_config` 覆盖默认配置目录/默认配置名）→ 插件配置解析 `PluginConfig::StartParse`（[plugin_config.cpp:27](../../../openharmony/base/hiviewdfx/hiview/core/plugin_config.cpp#L27)）→ 起平台派发队列 `StartPlatformDispatchQueue` → `LoadBusinessPlugin(config)`（[hiview_platform.cpp:198](../../../openharmony/base/hiviewdfx/hiview/core/hiview_platform.cpp#L198)）→ `LoadPluginBundles()`（[:301](../../../openharmony/base/hiviewdfx/hiview/core/hiview_platform.cpp#L301)）→ 延迟启动 EventSource → 置 `hiviewdfx.hiview.ready=1` → `NotifyPluginReady()`。
- 配置路径：默认 `/system/etc/hiview/`（[hiview_platform.cpp:57](../../../openharmony/base/hiviewdfx/hiview/core/hiview_platform.cpp#L57)）+ 默认名 `plugin_config`（[hiview_platform.cpp:55](../../../openharmony/base/hiviewdfx/hiview/core/hiview_platform.cpp#L55)），`GetPluginConfigPath` 拼接（[:816](../../../openharmony/base/hiviewdfx/hiview/core/hiview_platform.cpp#L816)）。`LoadBusinessPlugin` 里按 `pluginInfo.loadDelay` 决定立即 `CreatePlugin` 还是挂定时器延迟；随后建 pipeline 并绑定、最后收集 eventSource。
- **静态 vs 动态**：`CreatePlugin`（[hiview_platform.cpp:354](../../../openharmony/base/hiviewdfx/hiview/core/hiview_platform.cpp#L354)）里，`isStatic` 插件直接由工厂实例化；动态插件先 `LoadDynamicPlugin`（[:314](../../../openharmony/base/hiviewdfx/hiview/core/hiview_platform.cpp#L314)），把插件名拼成 `lib<name>.z.so`/`lib<name>.so` 后 `dlopen`，动态库里的构造函数把插件注册进工厂。`LoadPluginBundles` 读 `bundle/plugin_bundle.json`（或带扩展的 `plugin_bundle_ext.json`），对每个 bundle 名加载 `<bundle>_plugin_config`。
- 主循环：`StartLoop`（[hiview_platform.cpp:561](../../../openharmony/base/hiviewdfx/hiview/core/hiview_platform.cpp#L561)）只启动 `mainWorkLoop_`；服务进程由 `hiview.cfg` 以 `/system/bin/hiview` 在 **boot** 阶段启动，并声明 `hisysevent` / `hisysevent_fast` 两个 AF_UNIX SOCK_DGRAM socket（[hiview.cfg:45](../../../openharmony/base/hiviewdfx/hiview/service/config/hiview.cfg#L45)、[:114](../../../openharmony/base/hiviewdfx/hiview/service/config/hiview.cfg#L114)、[:127](../../../openharmony/base/hiviewdfx/hiview/service/config/hiview.cfg#L127)、[:154](../../../openharmony/base/hiviewdfx/hiview/service/config/hiview.cfg#L154)）。

**关键锚点**

- `main` / `HiviewPlatform::GetInstance`（[main.cpp:29](../../../openharmony/base/hiviewdfx/hiview/main.cpp#L29)、[:35](../../../openharmony/base/hiviewdfx/hiview/main.cpp#L35)）
- `InitEnvironment`（[hiview_platform.cpp:111](../../../openharmony/base/hiviewdfx/hiview/core/hiview_platform.cpp#L111)）
- `PluginConfig::StartParse`（[plugin_config.cpp:27](../../../openharmony/base/hiviewdfx/hiview/core/plugin_config.cpp#L27)）
- `LoadBusinessPlugin` / `CreatePlugin` / `LoadDynamicPlugin` / `LoadPluginBundles`（[hiview_platform.cpp:198](../../../openharmony/base/hiviewdfx/hiview/core/hiview_platform.cpp#L198)、[:354](../../../openharmony/base/hiviewdfx/hiview/core/hiview_platform.cpp#L354)、[:314](../../../openharmony/base/hiviewdfx/hiview/core/hiview_platform.cpp#L314)、[:301](../../../openharmony/base/hiviewdfx/hiview/core/hiview_platform.cpp#L301)）
- `StartLoop`（[hiview_platform.cpp:561](../../../openharmony/base/hiviewdfx/hiview/core/hiview_platform.cpp#L561)）

**为什么这么设计**

- 插件化 + pipeline 让「收集（EventSource）— 加工（Pipeline/Plugin）— 上报」可以按设备配置裁剪：`plugin_config` 和 bundle 配置都是**文本清单**，标准产品与轻量产品共用同一份二进制，只换配置与动态库。
- 延迟加载（`loadDelay`）+ 先等 samgr ready：hiview 启动早于很多 SA，插件依赖的 SA 没起来时加载会失败；延迟加载与 `hiviewdfx.hiview.ready` 属性给了第三方明确的等待点。
- 动态插件用「打开 `.so` 自动注册工厂」而不用显式符号名：插件名→库名规则固定（小写 `lib<name>.z.so`），避免维护名字映射表。

**常见误解**

- 以为 hiview 就是 hilog。两者是**不同进程**：hilogd 管日志缓冲/落盘，hiview 管事件/插件/故障；hilogd 会写日志，但日志不经 hiview。
- 以为 `LoadBusinessPlugin` 只做一次。之后 `LoadPluginBundles` 还会再加载 bundle 插件，且 `InitEnvironment` 内还有 `LoadBusinessPlugin` 的其它调用点（如动态加载 bundle 时）——插件清单是「主配置 + 各 bundle 配置」拼出来的。

### 3.5 事件与故障采集：HiSysEvent、SysEventSource、faultloggerd

**做什么**

- **系统事件**：业务代码写 `HiSysEventWrite(domain, eventName, type, ...)`（宏在 [hisysevent.h:794](../../../openharmony/base/hiviewdfx/hisysevent/interfaces/native/innerkits/hisysevent/include/hisysevent.h#L794)），展开为 `HiSysEvent::Write<domain>(...)`（模板在 [hisysevent.h:267](../../../openharmony/base/hiviewdfx/hisysevent/interfaces/native/innerkits/hisysevent/include/hisysevent.h#L267)）→ 组 `EventBase` 原始数据 → `SendSysEvent`（[hisysevent.cpp:221](../../../openharmony/base/hiviewdfx/hisysevent/interfaces/native/innerkits/hisysevent/hisysevent.cpp#L221)）→ `Transport::GetInstance().SendData`（[transport.cpp:137](../../../openharmony/base/hiviewdfx/hisysevent/interfaces/native/innerkits/hisysevent/transport.cpp#L137)），底层是 AF_UNIX SOCK_DGRAM，目标路径硬编码在 `EventSocketFactory`：`/dev/unix/socket/hisysevent` 与 `.../hisysevent_fast`（[event_socket_factory.cpp:38](../../../openharmony/base/hiviewdfx/hisysevent/interfaces/native/innerkits/hisysevent/event_socket_factory.cpp#L38)）。
- **hiview 侧收集**：`SysEventSource::OnLoad`（[sysevent_source.cpp:76](../../../openharmony/base/hiviewdfx/hiview/plugins/sysevent_source/sysevent_source.cpp#L76)）作为事件源插件从 socket 读事件、按 pipeline 规则派发。
- **故障（crash）**：独立进程 **faultloggerd**。入口 `main`（[services/main.cpp:37](../../../openharmony/base/hiviewdfx/faultloggerd/services/main.cpp#L37)）起两个 epoll 循环：一个线程 `InitHelperServer` + `StartEpoll`，主线程 `InitMainServer` + `StartEpoll`（[fault_logger_daemon.cpp:45](../../../openharmony/base/hiviewdfx/faultloggerd/services/fault_logger_daemon.cpp#L45)、[:58](../../../openharmony/base/hiviewdfx/faultloggerd/services/fault_logger_daemon.cpp#L58)）。客户端/信号处理侧通过 `RequestFileDescriptor` / `RequestPipeFd`（[faultloggerd_client.cpp:91](../../../openharmony/base/hiviewdfx/faultloggerd/interfaces/innerkits/faultloggerd_client/faultloggerd_client.cpp#L91)）向它要文件/管道。（细节是：crash 进程的 handler 在信号里向 faultloggerd 请求一个已经建好的故障文件 fd，从而在崩溃现场就能写；本文不展开解析。）
- **hiview 侧消费**：插件 `Faultlogger`（[faultlogger.cpp:54](../../../openharmony/base/hiviewdfx/hiview/plugins/faultlogger/service/faultlogger.cpp#L54) 的 `OnEvent`）按 `event->eventName_` 处理故障事件；`OnLoad`（[:89](../../../openharmony/base/hiviewdfx/hiview/plugins/faultlogger/service/faultlogger.cpp#L89)）起 `FaultloggerServiceOhos` 并注册 `FaultLogBootScanListener`。注意插件是**事件消费者**，真正落文件的 daemon 是 faultloggerd（路径常量可从 `hiview.cfg` 的 init 段看到 `/data/log/faultlog/faultlogger/`）。

**关键锚点**

- `HiSysEventWrite`（[hisysevent.h:794](../../../openharmony/base/hiviewdfx/hisysevent/interfaces/native/innerkits/hisysevent/include/hisysevent.h#L794)）
- `HiSysEvent::SendSysEvent`（[hisysevent.cpp:221](../../../openharmony/base/hiviewdfx/hisysevent/interfaces/native/innerkits/hisysevent/hisysevent.cpp#L221)）
- `Transport::SendData`（[transport.cpp:137](../../../openharmony/base/hiviewdfx/hisysevent/interfaces/native/innerkits/hisysevent/transport.cpp#L137)）
- `SysEventSource::OnLoad`（[sysevent_source.cpp:76](../../../openharmony/base/hiviewdfx/hiview/plugins/sysevent_source/sysevent_source.cpp#L76)）
- `main`（[services/main.cpp:37](../../../openharmony/base/hiviewdfx/faultloggerd/services/main.cpp#L37)）、`InitMainServer`（[fault_logger_daemon.cpp:45](../../../openharmony/base/hiviewdfx/faultloggerd/services/fault_logger_daemon.cpp#L45)）
- `Faultlogger::OnEvent` / `OnLoad`（[faultlogger.cpp:54](../../../openharmony/base/hiviewdfx/hiview/plugins/faultlogger/service/faultlogger.cpp#L54)、[:89](../../../openharmony/base/hiviewdfx/hiview/plugins/faultlogger/service/faultlogger.cpp#L89)）

**为什么这么设计**

- **事件与日志分家**：sys event 是结构化的（domain/eventName/key-values），走自己的 dgram socket + 独立 socket（`hisysevent` 与 `hisysevent_fast`），不给日志通道添乱；hiview 侧按配置决定订阅哪些事件、派到哪个 pipeline。
- **crash 采集必须与 hiview 解耦**：崩溃进程随时会死，不能等 hiview 来处理；faultloggerd 常驻并**预建 fd/管道**，崩溃 handler 只需一次请求与写 fd，最小化崩溃现场依赖（避免在信号 handler 里做内存分配/复杂 IPC）。
- hiview 侧再「订阅」故障事件，是为了把故障纳入统一的上报/规则引擎（与 `SysEventSource` 同一套 pipeline 机制），而不是另起一套。

**常见误解**

- 以为 hiview 就是 faultloggerd。两者是不同仓、不同进程：faultloggerd 属 `base/hiviewdfx/faultloggerd`，hiview 属 `base/hiviewdfx/hiview`。
- 以为 `HiSysEventWrite` 直接写数据库。它是发 dgram，接收端是 hiview，数据库/上报是在插件流水线里做的。

### 3.6 hitrace：客户端打点与命令行入口

**做什么**

- **进程内打点**：宏 `HITRACE_METER` / `HITRACE_METER_NAME` / `HITRACE_METER_FMT`（[hitrace_meter.h:113](../../../openharmony/base/hiviewdfx/hitrace/interfaces/native/innerkits/include/hitrace_meter/hitrace_meter.h#L113)、[:114](../../../openharmony/base/hiviewdfx/hitrace/interfaces/native/innerkits/include/hitrace_meter/hitrace_meter.h#L114)）创建 RAII 的 `HitraceScoped`，底层调 `StartTrace`/`FinishTrace`（[hitrace_meter.h:138](../../../openharmony/base/hiviewdfx/hitrace/interfaces/native/innerkits/include/hitrace_meter/hitrace_meter.h#L138)）；`StartTrace` 实现只是构造 `TraceMarker` 后 `AddHitraceMeterMarker`（[hitrace_meter.cpp:1074](../../../openharmony/base/hiviewdfx/hitrace/interfaces/native/innerkits/src/hitrace_meter.cpp#L1074)、[:932](../../../openharmony/base/hiviewdfx/hitrace/interfaces/native/innerkits/src/hitrace_meter.cpp#L932)）。真正的落点是打开内核 **trace_marker**（debugfs 优先、tracefs 回退，[hitrace_meter.cpp:410](../../../openharmony/base/hiviewdfx/hitrace/interfaces/native/innerkits/src/hitrace_meter.cpp#L410)）并写入标记（`WriteToTraceMarker`，[:471](../../../openharmony/base/hiviewdfx/hitrace/interfaces/native/innerkits/src/hitrace_meter.cpp#L471)）。`DumpTrace`/`DumpTraceAsync` 是 dump 侧 API（[hitrace_dump.h:81](../../../openharmony/base/hiviewdfx/hitrace/interfaces/native/innerkits/include/hitrace_dump.h#L81)）。
- **命令行**：`hitrace` 入口 `main`（[hitrace_cmd.cpp:2165](../../../openharmony/base/hiviewdfx/hitrace/cmd/hitrace_cmd.cpp#L2165)）。特殊子命令 `boot-trace` 有额外门槛（EUID root / 由 init 拉起 / `const.debuggable`）；其余走 `InitAndCheckArgs` → 按 `g_runningState` 查 `TASK_TABLE`（表在 [hitrace_cmd.cpp:240](../../../openharmony/base/hiviewdfx/hitrace/cmd/hitrace_cmd.cpp#L240)）决定是短录制、长录制还是 snapshot。snapshot 分支 `HandleDumpSnapshot` 调 `g_traceCollector->DumpSnapshot(...)`（[hitrace_cmd.cpp:2039](../../../openharmony/base/hiviewdfx/hitrace/cmd/hitrace_cmd.cpp#L2039)、[:2048](../../../openharmony/base/hiviewdfx/hitrace/cmd/hitrace_cmd.cpp#L2048)），即**不是自己读 ftrace，而是通过 hiview 的统一采集客户端**（`trace_collector_client.h`）起停与取数据。

**关键锚点**

- `HITRACE_METER`（[hitrace_meter.h:114](../../../openharmony/base/hiviewdfx/hitrace/interfaces/native/innerkits/include/hitrace_meter/hitrace_meter.h#L114)）、`StartTrace`（[hitrace_meter.cpp:1074](../../../openharmony/base/hiviewdfx/hitrace/interfaces/native/innerkits/src/hitrace_meter.cpp#L1074)）
- `AddHitraceMeterMarker`（[hitrace_meter.cpp:932](../../../openharmony/base/hiviewdfx/hitrace/interfaces/native/innerkits/src/hitrace_meter.cpp#L932)）、`OpenTraceMarkerFile`（[:410](../../../openharmony/base/hiviewdfx/hitrace/interfaces/native/innerkits/src/hitrace_meter.cpp#L410)）
- `main`（[hitrace_cmd.cpp:2165](../../../openharmony/base/hiviewdfx/hitrace/cmd/hitrace_cmd.cpp#L2165)）、`HandleDumpSnapshot`（[:2039](../../../openharmony/base/hiviewdfx/hitrace/cmd/hitrace_cmd.cpp#L2039)）
- `TASK_TABLE`（[:240](../../../openharmony/base/hiviewdfx/hitrace/cmd/hitrace_cmd.cpp#L240)）

**为什么这么设计**

- 打点走**内核 ftrace 的 trace_marker**：不依赖任何用户态服务存活，进程内只多一次 `write()`；过滤/落盘/多路缓冲都由内核 tracing 子系统负责。代价是 tag 过滤、文件管理等都要依赖内核配置与采集服务。
- 命令行**不直接读写 tracefs**，而是经统一采集（hiview 的 UCollect）：采集服务负责多客户端互斥、缓冲大小/时钟/长期录制，命令行只做参数解析与展示。这样多个 `hitrace` 并发不会互相覆盖 tracing 缓冲。

**常见误解**

- 以为 `hitrace` 命令和 `hitrace_meter` 是两套 trace。两者最终汇总到同一份内核 trace 缓冲/统一采集。
- 以为 `StartTrace` 有 `limit` 参数就一定生效。该参数在函数签名里但实现标了 `UNUSED_PARAM`（[hitrace_meter.cpp:1074](../../../openharmony/base/hiviewdfx/hitrace/interfaces/native/innerkits/src/hitrace_meter.cpp#L1074)），真正的时长控制在内核/采集侧。

### 3.7 hdc：设备端守护与主机端进程模型

**做什么**

- **设备端 hdcd**：`main`（[daemon/main.cpp:304](../../../openharmony/developtools/hdc/src/daemon/main.cpp#L304)）。启动前检查：`const.security.developermode.state` 非 `true` 直接退出（非 updater 模式）；处理 `-h`/`-v`/参数选项与 `ForkChildCheck`/后台运行；`g_enableTcp`/`g_enableUsb` 都不开则报错退出；`const.debuggable==1` 时降权运行；`Base::InitProcess()`；构造 `HdcDaemon daemon(false, ...)`（[daemon/main.cpp:376](../../../openharmony/developtools/hdc/src/daemon/main.cpp#L376)）→ `InitMod(...)`（按开关创建 `HdcDaemonTCP` / `HdcDaemonUSB` / UART / Bridge 并启动）→ `ClearKnownHosts()` → `WorkerPendding()`（[daemon/main.cpp:392](../../../openharmony/developtools/hdc/src/daemon/main.cpp#L392)）。`InitMod` 在 [daemon.cpp:224](../../../openharmony/developtools/hdc/src/daemon/daemon.cpp#L224)，TCP 监听初始化在 `HdcDaemonTCP::Initial`（[daemon_tcp.cpp:210](../../../openharmony/developtools/hdc/src/daemon/daemon_tcp.cpp#L210)）。`HdcDaemon` 类定义（[daemon.h:32](../../../openharmony/developtools/hdc/src/daemon/daemon.h#L32)）继承 `HdcSessionBase`。服务由 `hdcd.cfg` 以 `uid shell` 声明，带一个 `hdcd` AF_UNIX SEQPACKET socket（[hdcd.cfg:75](../../../openharmony/developtools/hdc/src/daemon/etc/hdcd.cfg#L75)）。
- **主机端 hdc**：`main`（[host/main.cpp:593](../../../openharmony/developtools/hdc/src/host/main.cpp#L593)）。先 `RuntimeConfig::Instance()`、`Base::UpdateEnvCache()`、拆 options/commands；`isServerMode` → `RunServerMode()`（[host/main.cpp:142](../../../openharmony/developtools/hdc/src/host/main.cpp#L142)）：构造 `HdcServer server(true)`、`server.Initial(listenString)`（[server.cpp:108](../../../openharmony/developtools/hdc/src/host/server.cpp#L108)）、写 server 信息、`server.WorkerPendding()`；普通客户端命令走 `RunClientMode`（[host/main.cpp:204](../../../openharmony/developtools/hdc/src/host/main.cpp#L204)）：`HdcClient client(...)` → `client.Initial(connectKey)` → `client.ExecuteCommand(commands)`（[host/main.cpp:243](../../../openharmony/developtools/hdc/src/host/main.cpp#L243)、[:244](../../../openharmony/developtools/hdc/src/host/main.cpp#L244)）。
- 默认值：主机 server 地址 `::ffff:127.0.0.1:8710`，端口 `DEFAULT_PORT = 8710`，环境变量 `OHOS_HDC_SERVER_PORT` 可改（[define.h:29](../../../openharmony/developtools/hdc/src/common/define.h#L29)、[define.h:40](../../../openharmony/developtools/hdc/src/common/define.h#L40)）；证书 `UDS_STR = "uds"` 表示 OHOS 上用 UDS 连接（[base.cpp:52](../../../openharmony/developtools/hdc/src/common/base.cpp#L52)）。
- **会话骨架**：`HdcSessionBase` 是 host server 与 daemon 共用的基类。`WorkerPendding`（[session.cpp:404](../../../openharmony/developtools/hdc/src/common/session.cpp#L404)）跑 libuv 主循环；每个连接进 `WorkThreadStartSession`（[:1361](../../../openharmony/developtools/hdc/src/common/session.cpp#L1361)），复用子线程 loop、从 `fdChildWorkTCP` 起读，然后**首发握手** `Send(..., CMD_KERNEL_HANDSHAKE, ...)`（[:1406](../../../openharmony/developtools/hdc/src/common/session.cpp#L1406)）。`Send` 把 `channelId/commandFlag/checkSum/vCode` 打进 `PayloadProtect`，再拼 `PayloadHead` 发出去（[:1035](../../../openharmony/developtools/hdc/src/common/session.cpp#L1035)）。服务端收包后分发：daemon 在 `HdcDaemon::FetchCommand`（[daemon.cpp:1414](../../../openharmony/developtools/hdc/src/daemon/daemon.cpp#L1414)）→ `RedirectToTask`（[:298](../../../openharmony/developtools/hdc/src/daemon/daemon.cpp#L298)）按命令建任务类；host 在 `HdcServer::ServerCommand`（[server.cpp:1624](../../../openharmony/developtools/hdc/src/host/server.cpp#L1624)）。

**关键锚点**

- `main`（[daemon/main.cpp:304](../../../openharmony/developtools/hdc/src/daemon/main.cpp#L304)、[host/main.cpp:593](../../../openharmony/developtools/hdc/src/host/main.cpp#L593)）
- `RunServerMode` / `RunClientMode`（[host/main.cpp:142](../../../openharmony/developtools/hdc/src/host/main.cpp#L142)、[:204](../../../openharmony/developtools/hdc/src/host/main.cpp#L204)）
- `HdcServer::Initial`（[server.cpp:108](../../../openharmony/developtools/hdc/src/host/server.cpp#L108)）
- `HdcSessionBase::WorkerPendding`（[session.cpp:404](../../../openharmony/developtools/hdc/src/common/session.cpp#L404)）、`WorkThreadStartSession`（[:1361](../../../openharmony/developtools/hdc/src/common/session.cpp#L1361)）
- `HdcSessionBase::Send`（[session.cpp:1035](../../../openharmony/developtools/hdc/src/common/session.cpp#L1035)）
- `HdcDaemon::RedirectToTask`（[daemon.cpp:298](../../../openharmony/developtools/hdc/src/daemon/daemon.cpp#L298)）

**为什么这么设计**

- **两个二进制复用一套协议代码**：`src/common`（session/transfer/file/forward/channel）同时编进 hdc 与 hdcd，host server 与 daemon 只是同一基类的两个子类（`HdcServer` / `HdcDaemon`）——这是 hdc 能「最重要的调试能力都在设备侧实现、主机侧只做转发」的基础。
- **host 拆 server + client 两个进程角色**：client 每敲一次命令就起一个短命进程连 server，state（已连接的设备、daemon 表、session）都在常驻 server 进程里，这样 `hdc shell` 断开不会断设备连接、多次命令共享同一 session。
- 设备端 `developermode` 门禁 + `debuggable` 降权：生产设备不该默认开放调试通道，debbugable 设备也尽量不长期以 root 跑网络服务。

**常见误解**

- 以为 `hdc` 直接连设备。普通命令是 `hdc client → 本地 hdc server → 设备 hdcd`；只有 server 起来后才连设备（client 侧必要时 `PullupServer`）。
- 以为 hdcd 是 SA / 注册进 samgr。它是 init 拉起的普通服务（`hdcd.cfg`），不是 SystemAbility；通信不走 IPC 框架而是自己的 TCP/USB/UDS 协议。

### 3.8 hdc：连接、传输、端口转发、文件传输主路径

**做什么**

- **client → server**：`HdcClient::ExecuteCommand`（[client.cpp:581](../../../openharmony/developtools/hdc/src/host/client.cpp#L581)）。特殊命令：`hilog ... parse` 这类抓取命令走 `RunExecuteCommand` → `RunCommand`（`popen`，[client.cpp:510](../../../openharmony/developtools/hdc/src/host/client.cpp#L510)），**在本机起子进程跑 hilog**，不算远端；普通命令按 `connectKey` 解析 IP/port 后 `ConnectToServer`（[client.cpp:627](../../../openharmony/developtools/hdc/src/host/client.cpp#L627)）→ `ConnectServerForClient`（[:680](../../../openharmony/developtools/hdc/src/host/client.cpp#L680)，或 OHOS 下 `ConnectUdsServerForClient`）。
- **server → daemon**：`HdcServer::Initial` 建 `HdcServerForClient`（host 侧本地 client 入口）、`HdcHostTCP`、`HdcHostUSB` 等模块；真正连设备端由 `UsbPreConnect`（[server.cpp:1270](../../../openharmony/developtools/hdc/src/host/server.cpp#L1270)）→ `HdcHostUSB::ConnectDetectDaemon`（[host_usb.cpp:873](../../../openharmony/developtools/hdc/src/host/host_usb.cpp#L873)）或 TCP 的 `HdcHostTCP::ConnectDaemon`（[host_tcp.cpp:143](../../../openharmony/developtools/hdc/src/host/host_tcp.cpp#L143)）；server 侧建立完再走 handshake。daemon 侧握手/鉴权在 `HdcDaemon::HandDaemonAuth`（[daemon.cpp:971](../../../openharmony/developtools/hdc/src/daemon/daemon.cpp#L971)，调用点 [:1225](../../../openharmony/developtools/hdc/src/daemon/daemon.cpp#L1225)），有首次确认/永久允许（`ALLOWONCE`/`ALLOWFORVER`）。
- **传输层抽象**：`src/common/transfer.cpp` 的 `HdcTransferBase` 是文件/转发共用的「任务」基类；`HdcTransferBase::CommandDispatch`（[transfer.cpp:958](../../../openharmony/developtools/hdc/src/common/transfer.cpp#L958)）按 `commandBegin`/`commandData`/`commandFinish` 驱动读写。
- **文件传输**：`hdc file send/recv` 把 `CMDSTR_FILE_SEND`/`CMDSTR_FILE_RECV`（[base.cpp:74](../../../openharmony/developtools/hdc/src/common/base.cpp#L74)、[:75](../../../openharmony/developtools/hdc/src/common/base.cpp#L75)）经 server 下发到 daemon 的 `HdcFile` 任务。主从两端：主端准备本地文件并下发 `CMD_FILE_CHECK`（`HdcFile::CheckMaster`，[file.cpp:343](../../../openharmony/developtools/hdc/src/common/file.cpp#L343)）；从端 `HdcFile::SlaveCheck`（[:440](../../../openharmony/developtools/hdc/src/common/file.cpp#L440)）校验路径/存在性；进入 `BeginTransfer`（[:42](../../../openharmony/developtools/hdc/src/common/file.cpp#L42)）→ `BeginFileOperations`（[:564](../../../openharmony/developtools/hdc/src/common/file.cpp#L564)）→ `TransferNext`（[:589](../../../openharmony/developtools/hdc/src/common/file.cpp#L589)）；任务分发在 daemon 的 `TaskCommandDispatch<HdcFile>`（[daemon.cpp:328](../../../openharmony/developtools/hdc/src/daemon/daemon.cpp#L328)，host 侧在 [server.cpp:1655](../../../openharmony/developtools/hdc/src/host/server.cpp#L1655)）。
- **端口转发**：`hdc fport/rport` 对应 `CMDSTR_FORWARD_FPORT` / `CMDSTR_FORWARD_RPORT`（[base.cpp:76](../../../openharmony/developtools/hdc/src/common/base.cpp#L76)、[:77](../../../openharmony/developtools/hdc/src/common/base.cpp#L77)）。host 侧任务 `HdcHostForward`（[host_forward.cpp:18](../../../openharmony/developtools/hdc/src/host/host_forward.cpp#L18)），daemon 侧 `HdcDaemonForward`；都继承 `HdcForwardBase`。流程：`HdcForwardBase::CommandDispatch`（[forward.cpp:1060](../../../openharmony/developtools/hdc/src/common/forward.cpp#L1060)）在 `CMD_FORWARD_INIT` 时 `BeginForward`（[:702](../../../openharmony/developtools/hdc/src/common/forward.cpp#L702)）解析命令行并 `SetupPoint`，发 `CMD_FORWARD_CHECK`；对端 `DoForwardBegin`（[:876](../../../openharmony/developtools/hdc/src/common/forward.cpp#L876)）按类型起转发（`BeginForwardTcp` [:827](../../../openharmony/developtools/hdc/src/common/forward.cpp#L827)、Ark、Pipe、Device）；监听到连接后 `OnAccept`（[:62](../../../openharmony/developtools/hdc/src/common/forward.cpp#L62)）→ `ListenCallback`（[:99](../../../openharmony/developtools/hdc/src/common/forward.cpp#L99)）把数据包转给对端任务；daemon 侧任务分发在 [daemon.cpp:343](../../../openharmony/developtools/hdc/src/daemon/daemon.cpp#L343)，host 侧在 [server.cpp:1664](../../../openharmony/developtools/hdc/src/host/server.cpp#L1664)。
- **shell / 其它任务**：daemon 的 `TaskCommandDispatch<HdcShell>`（[daemon.cpp:319](../../../openharmony/developtools/hdc/src/daemon/daemon.cpp#L319)）、host 侧 `HdcHostUnity`（[server.cpp:1646](../../../openharmony/developtools/hdc/src/host/server.cpp#L1646)）。`HdcDaemon::InitMod` 还会起 `HdcJdwp`（[daemon.cpp:267](../../../openharmony/developtools/hdc/src/daemon/daemon.cpp#L267)）。

**关键锚点**

- `HdcClient::ExecuteCommand`（[client.cpp:581](../../../openharmony/developtools/hdc/src/host/client.cpp#L581)）、`RunCommand`（[:510](../../../openharmony/developtools/hdc/src/host/client.cpp#L510)）
- `HdcHostTCP::ConnectDaemon`（[host_tcp.cpp:143](../../../openharmony/developtools/hdc/src/host/host_tcp.cpp#L143)）、`HdcHostUSB::ConnectDetectDaemon`（[host_usb.cpp:873](../../../openharmony/developtools/hdc/src/host/host_usb.cpp#L873)）
- `HdcFile::BeginTransfer`（[file.cpp:42](../../../openharmony/developtools/hdc/src/common/file.cpp#L42)）、`SlaveCheck`（[:440](../../../openharmony/developtools/hdc/src/common/file.cpp#L440)）
- `HdcForwardBase::BeginForward`（[forward.cpp:702](../../../openharmony/developtools/hdc/src/common/forward.cpp#L702)）、`DoForwardBegin`（[:876](../../../openharmony/developtools/hdc/src/common/forward.cpp#L876)）
- `HdcTransferBase::CommandDispatch`（[transfer.cpp:958](../../../openharmony/developtools/hdc/src/common/transfer.cpp#L958)）

**为什么这么设计**

- **一切皆任务（task）**：shell、文件、转发、app 安装都是「在某个 channel 上建 task，按 command 分发」。`HdcTaskBase` 一族统一了状态机，新增功能只加一种任务与一组 command，而不用改会话/传输层。
- **主从（master/slave）对称**：文件传输里 master 决定读本地文件并下发，slave 校验并接收；两端用同一份 `HdcFile` 类，靠 `taskInfo->serverOrDaemon` 与 command 区分角色。
- **路径黑名单/沙箱**：`CheckBlacklistPath`、`CheckSandboxSubPath`、`IsPathInsideSandbox` 等把「能传哪些目录」做成显式校验，避免调试通道被用来读写系统敏感目录。

**常见误解**

- 以为 `hdc file recv` 是设备端把文件推给主机。实际是**主机端发起 + 两端对称读写**：主机 server 下发任务与路径，daemon 校验后打开设备文件并回传数据块。
- 以为 `fport` 占用一个独立 TCP 连接。它复用已有 hdc session，在 session 上开一个转发任务，数据随 `CMD_FORWARD_DATA` 走同一 channel。
- 以为 `hdc hilog` 是设备侧文件读取。抓取模式（带 `parse`）在**主机本地**起 `hilog` 进程；其它远端命令才走 daemon。

---

## 4. 锚点表

| # | 符号 | 位置 | 语言 | 说明 |
| --- | --- | --- | --- | --- |
| 1 | `main` | [main.cpp:227](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/main.cpp#L227) | cpp | hilogd 进程入口，只调 HilogdEntry |
| 2 | `HilogdEntry` | [main.cpp:135](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/main.cpp#L135) | cpp | hilogd 初始化：buffer/collector、输入 socket、落盘恢复、控制/输出线程 |
| 3 | `HilogInputSocketServer` | [main.cpp:158](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/main.cpp#L158) | cpp | 监听 hilogInput 的 AF_UNIX SOCK_DGRAM 服务端并起服务线程 |
| 4 | `HILOG_INFO` | [log_c.h:117](../../../openharmony/base/hiviewdfx/hilog/interfaces/native/innerkits/include/hilog/log_c.h#L117) | c | 客户端日志宏，展开到 HiLogPrint（HILOG_IMPL） |
| 5 | `HiLogInfo` | [log_cpp.h:90](../../../openharmony/base/hiviewdfx/hilog/interfaces/native/innerkits/include/hilog/log_cpp.h#L90) | cpp | C++ 侧 HiLogLabel 版本宏 |
| 6 | `HiLogPrint` | [hilog_printf.cpp:521](../../../openharmony/base/hiviewdfx/hilog/frameworks/libhilog/hilog_printf.cpp#L521) | cpp | 客户端写日志 C API 入口 |
| 7 | `HiLogPrintArgs` | [hilog_printf.cpp:411](../../../openharmony/base/hiviewdfx/hilog/frameworks/libhilog/hilog_printf.cpp#L411) | cpp | 组 HilogMsg 头、格式化、进程内流控、发 socket |
| 8 | `HilogWriteLogMessage` | [hilog_input_socket_client.cpp:25](../../../openharmony/base/hiviewdfx/hilog/frameworks/libhilog/socket/hilog_input_socket_client.cpp#L25) | cpp | 客户端 socket 发送的 C 桥接函数 |
| 9 | `WriteLogMessage` | [hilog_input_socket_client.cpp:41](../../../openharmony/base/hiviewdfx/hilog/frameworks/libhilog/socket/hilog_input_socket_client.cpp#L41) | cpp | 懒连接 + 3 段 iovec writev 发日志 |
| 10 | `SOCKET_FILE_DIR` | [hilog_base.h:22](../../../openharmony/base/hiviewdfx/hilog/frameworks/libhilog/include/hilog_base.h#L22) | c | /dev/unix/socket/，所有 hilog 本地 socket 的目录前缀 |
| 11 | `INPUT_SOCKET_NAME` | [hilog_base.h:23](../../../openharmony/base/hiviewdfx/hilog/frameworks/libhilog/include/hilog_base.h#L23) | c | "hilogInput" 输入 socket 名 |
| 12 | `onDataRecv` | [log_collector.cpp:69](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/log_collector.cpp#L69) | cpp | 收包回调（带 ucred）：校验/域流控/补 pid |
| 13 | `InsertLogToBuffer` | [log_collector.cpp:128](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/log_collector.cpp#L128) | cpp | 写入 HilogBuffer 的包装 |
| 14 | `Insert` | [log_buffer.cpp:88](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/log_buffer.cpp#L88) | cpp | HilogBuffer 环形缓冲插入 |
| 15 | `Query` | [log_buffer.cpp:223](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/log_buffer.cpp#L223) | cpp | 按 LogFilter/ReaderId 增量取日志（落盘与回读共用） |
| 16 | `CmdExecutor::MainLoop` | [cmd_executor.cpp:48](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/cmd_executor.cpp#L48) | cpp | 监听 hilogOutput/hilogControl 并分发 ioctl 请求 |
| 17 | `GetSocketName` | [log_ioctl.cpp:22](../../../openharmony/base/hiviewdfx/hilog/frameworks/libhilog/ioctl/log_ioctl.cpp#L22) | cpp | OUTPUT_RQST 选 hilogOutput，其余选 hilogControl |
| 18 | `OUTPUT_SOCKET_NAME` | [hilog_common.h:27](../../../openharmony/base/hiviewdfx/hilog/frameworks/libhilog/include/hilog_common.h#L27) | c | "hilogOutput" 输出 socket 名 |
| 19 | `HILOG_FILE_DIR` | [hilog_common.h:29](../../../openharmony/base/hiviewdfx/hilog/frameworks/libhilog/include/hilog_common.h#L29) | c | 落盘目录 "/data/log/hilog/" |
| 20 | `PersistTaskStart` | [main.cpp:904](../../../openharmony/base/hiviewdfx/hilog/services/hilogtool/main.cpp#L904) | cpp | hilog -w start 的命令处理，发 PERSIST_START_RQST |
| 21 | `HandlePersistStartRqst` | [service_controller.cpp:602](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/service_controller.cpp#L602) | cpp | hilogd 侧校验并启动落盘任务 |
| 22 | `StartPersistStoreJob` | [service_controller.cpp:588](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/service_controller.cpp#L588) | cpp | 创建 LogPersister、Init 后 Start |
| 23 | `RestorePersistJobs` | [service_controller.cpp:975](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/service_controller.cpp#L975) | cpp | 启动时扫 .info 恢复落盘任务（hash 校验） |
| 24 | `Start` | [log_persister.cpp:315](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/log_persister.cpp#L315) | cpp | LogPersister 起落盘线程 |
| 25 | `ReceiveLogLoop` | [log_persister.cpp:334](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/log_persister.cpp#L334) | cpp | 循环 Query buffer → WriteLogData |
| 26 | `WriteLogData` | [log_persister.cpp:261](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/log_persister.cpp#L261) | cpp | 格式化一行并写未压缩辅助文件 |
| 27 | `WriteCompressedLogs` | [log_persister.cpp:301](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/log_persister.cpp#L301) | cpp | 压缩缓冲并交轮转器写文件 |
| 28 | `Input` | [log_persister_rotator.cpp:94](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/log_persister_rotator.cpp#L94) | cpp | LogPersisterRotator 写当前轮转文件 |
| 29 | `main` | [main.cpp:29](../../../openharmony/base/hiviewdfx/hiview/main.cpp#L29) | cpp | hiview 进程入口 |
| 30 | `GetInstance` | [main.cpp:35](../../../openharmony/base/hiviewdfx/hiview/main.cpp#L35) | cpp | HiviewPlatform 单例获取（Singleton<HiviewPlatform>） |
| 31 | `InitEnvironment` | [hiview_platform.cpp:111](../../../openharmony/base/hiviewdfx/hiview/core/hiview_platform.cpp#L111) | cpp | 解析配置、加载插件、起派发队列、置 ready 属性 |
| 32 | `StartParse` | [plugin_config.cpp:27](../../../openharmony/base/hiviewdfx/hiview/core/plugin_config.cpp#L27) | cpp | PluginConfig 解析 plugin_config 文本 |
| 33 | `LoadBusinessPlugin` | [hiview_platform.cpp:198](../../../openharmony/base/hiviewdfx/hiview/core/hiview_platform.cpp#L198) | cpp | 创建插件/ pipeline、绑定、收集 EventSource |
| 34 | `LoadPluginBundles` | [hiview_platform.cpp:301](../../../openharmony/base/hiviewdfx/hiview/core/hiview_platform.cpp#L301) | cpp | 按 bundle/plugin_bundle.json 加载各 bundle 插件配置 |
| 35 | `LoadDynamicPlugin` | [hiview_platform.cpp:314](../../../openharmony/base/hiviewdfx/hiview/core/hiview_platform.cpp#L314) | cpp | 按插件名 dlopen lib<name>.z.so |
| 36 | `CreatePlugin` | [hiview_platform.cpp:354](../../../openharmony/base/hiviewdfx/hiview/core/hiview_platform.cpp#L354) | cpp | 从工厂创建或动态加载插件实例 |
| 37 | `StartLoop` | [hiview_platform.cpp:561](../../../openharmony/base/hiviewdfx/hiview/core/hiview_platform.cpp#L561) | cpp | 启动 hiview 主工作循环 |
| 38 | `HiSysEventWrite` | [hisysevent.h:794](../../../openharmony/base/hiviewdfx/hisysevent/interfaces/native/innerkits/hisysevent/include/hisysevent.h#L794) | cpp | 系统事件写入宏 |
| 39 | `SendSysEvent` | [hisysevent.cpp:221](../../../openharmony/base/hiviewdfx/hisysevent/interfaces/native/innerkits/hisysevent/hisysevent.cpp#L221) | cpp | 取 raw data 并交 Transport 发送 |
| 40 | `SendData` | [transport.cpp:137](../../../openharmony/base/hiviewdfx/hisysevent/interfaces/native/innerkits/hisysevent/transport.cpp#L137) | cpp | 经 AF_UNIX SOCK_DGRAM 发到 hisysevent socket |
| 41 | `OnLoad` | [sysevent_source.cpp:76](../../../openharmony/base/hiviewdfx/hiview/plugins/sysevent_source/sysevent_source.cpp#L76) | cpp | SysEventSource 插件开始订阅事件流 |
| 42 | `main` | [main.cpp:37](../../../openharmony/base/hiviewdfx/faultloggerd/services/main.cpp#L37) | cpp | faultloggerd 进程入口，双 epoll 服务端 |
| 43 | `InitMainServer` | [fault_logger_daemon.cpp:45](../../../openharmony/base/hiviewdfx/faultloggerd/services/fault_logger_daemon.cpp#L45) | cpp | faultloggerd 主服务端初始化 |
| 44 | `RequestFileDescriptor` | [faultloggerd_client.cpp:91](../../../openharmony/base/hiviewdfx/faultloggerd/interfaces/innerkits/faultloggerd_client/faultloggerd_client.cpp#L91) | cpp | 客户端向 faultloggerd 请求故障文件 fd |
| 45 | `OnEvent` | [faultlogger.cpp:54](../../../openharmony/base/hiviewdfx/hiview/plugins/faultlogger/service/faultlogger.cpp#L54) | cpp | Faultlogger 插件消费故障事件 |
| 46 | `HITRACE_METER` | [hitrace_meter.h:114](../../../openharmony/base/hiviewdfx/hitrace/interfaces/native/innerkits/include/hitrace_meter/hitrace_meter.h#L114) | cpp | RAII trace 打点宏 |
| 47 | `StartTrace` | [hitrace_meter.cpp:1074](../../../openharmony/base/hiviewdfx/hitrace/interfaces/native/innerkits/src/hitrace_meter.cpp#L1074) | cpp | 构造 TraceMarker 并写 trace_marker |
| 48 | `AddHitraceMeterMarker` | [hitrace_meter.cpp:932](../../../openharmony/base/hiviewdfx/hitrace/interfaces/native/innerkits/src/hitrace_meter.cpp#L932) | cpp | 统一打点落点（含 tag 过滤） |
| 49 | `OpenTraceMarkerFile` | [hitrace_meter.cpp:410](../../../openharmony/base/hiviewdfx/hitrace/interfaces/native/innerkits/src/hitrace_meter.cpp#L410) | cpp | 打开 debugfs/tracefs 的 trace_marker |
| 50 | `main` | [hitrace_cmd.cpp:2165](../../../openharmony/base/hiviewdfx/hitrace/cmd/hitrace_cmd.cpp#L2165) | cpp | hitrace 命令行入口 |
| 51 | `HandleDumpSnapshot` | [hitrace_cmd.cpp:2039](../../../openharmony/base/hiviewdfx/hitrace/cmd/hitrace_cmd.cpp#L2039) | cpp | snapshot 分支经 UCollect TraceClient 调 DumpSnapshot |
| 52 | `main` | [main.cpp:304](../../../openharmony/developtools/hdc/src/daemon/main.cpp#L304) | cpp | hdcd 设备端守护入口：门禁、降权、InitMod、WorkerPendding |
| 53 | `main` | [main.cpp:593](../../../openharmony/developtools/hdc/src/host/main.cpp#L593) | cpp | hdc 主机端入口：server / client / pc-debug 分支 |
| 54 | `RunServerMode` | [main.cpp:142](../../../openharmony/developtools/hdc/src/host/main.cpp#L142) | cpp | 常驻 host server 的启动 |
| 55 | `RunClientMode` | [main.cpp:204](../../../openharmony/developtools/hdc/src/host/main.cpp#L204) | cpp | 命令行 client 的启动与 ExecuteCommand |
| 56 | `Initial` | [server.cpp:108](../../../openharmony/developtools/hdc/src/host/server.cpp#L108) | cpp | HdcServer 初始化：本地 server、TCP/USB 客户端模块 |
| 57 | `ExecuteCommand` | [client.cpp:581](../../../openharmony/developtools/hdc/src/host/client.cpp#L581) | cpp | client 把命令变成连接/控制通道操作 |
| 58 | `ConnectServerForClient` | [client.cpp:680](../../../openharmony/developtools/hdc/src/host/client.cpp#L680) | cpp | client 连接 host server |
| 59 | `InitMod` | [daemon.cpp:224](../../../openharmony/developtools/hdc/src/daemon/daemon.cpp#L224) | cpp | daemon 按开关创建 TCP/USB/UART/Bridge/JDWP 监听 |
| 60 | `Initial` | [daemon_tcp.cpp:210](../../../openharmony/developtools/hdc/src/daemon/daemon_tcp.cpp#L210) | cpp | daemon TCP 侧起 UDP 发现与 TCP 监听 |
| 61 | `WorkerPendding` | [session.cpp:404](../../../openharmony/developtools/hdc/src/common/session.cpp#L404) | cpp | 节点主循环（libuv），host server 与 daemon 共用 |
| 62 | `WorkThreadStartSession` | [session.cpp:1361](../../../openharmony/developtools/hdc/src/common/session.cpp#L1361) | cpp | 每连接建子线程 loop、起读、发握手 |
| 63 | `Send` | [session.cpp:1035](../../../openharmony/developtools/hdc/src/common/session.cpp#L1035) | cpp | 组 PayloadProtect/Head 发送命令与数据 |
| 64 | `RedirectToTask` | [daemon.cpp:298](../../../openharmony/developtools/hdc/src/daemon/daemon.cpp#L298) | cpp | daemon 按命令分发到 task 类 |
| 65 | `FetchCommand` | [daemon.cpp:1414](../../../openharmony/developtools/hdc/src/daemon/daemon.cpp#L1414) | cpp | daemon 收包后解析并转发 |
| 66 | `BeginTransfer` | [file.cpp:42](../../../openharmony/developtools/hdc/src/common/file.cpp#L42) | cpp | HdcFile 主端开始文件传输（split 参数/黑名单/打开文件） |
| 67 | `SlaveCheck` | [file.cpp:440](../../../openharmony/developtools/hdc/src/common/file.cpp#L440) | cpp | 从端校验路径与存在性 |
| 68 | `CommandDispatch` | [transfer.cpp:958](../../../openharmony/developtools/hdc/src/common/transfer.cpp#L958) | cpp | 传输任务基类按 begin/data/finish 驱动 |
| 69 | `BeginForward` | [forward.cpp:702](../../../openharmony/developtools/hdc/src/common/forward.cpp#L702) | cpp | 解析 fport/rport 节点并 SetupPoint |
| 70 | `DoForwardBegin` | [forward.cpp:876](../../../openharmony/developtools/hdc/src/common/forward.cpp#L876) | cpp | 按转发类型起读（TCP/Ark/Pipe/Device） |
| 71 | `DEFAULT_SERVER_ADDR` | [define.h:40](../../../openharmony/developtools/hdc/src/common/define.h#L40) | cpp | host server 默认监听 ::ffff:127.0.0.1:8710 |
| 72 | `hilogd` | [hilogd.cfg:17](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/etc/hilogd.cfg#L17) | json | hilogd 服务定义（logd / 三个 socket） |
| 73 | `hisysevent` | [hiview.cfg:114](../../../openharmony/base/hiviewdfx/hiview/service/config/hiview.cfg#L114) | json | hiview 服务定义与 hisysevent/hisysevent_fast dgram socket |

---

## 5. 多语言/多进程边界说明

| 边界 | 涉及语言 | 形态与约束 |
| --- | --- | --- |
| 应用进程内 → hilogd | C/C++ 宏（`HILOG_*`/`HiLogInfo`）、ArkTS NAPI、CJ/ANI | 都在**同一进程内**格式化后，经 AF_UNIX SOCK_DGRAM 发到 `/dev/unix/socket/hilogInput`（hilogd 是 init 拉起的独立进程，uid `logd`）。日志调用不阻塞、无返回等待；socket 满/丢包只体现在 `HiLogPrint` 返回值与内建流控。 |
| 客户端 → 事件通道 | C/C++（`HiSysEventWrite` 宏，模板在头文件里）、ArkTS/JS NAPI | 同一套「进程内组包 → dgram」模型，socket 是 hiview 进程的 `hisysevent`/`hisysevent_fast`，与日志通道完全独立（不同的 socket、不同的接收进程）。 |
| 客户端 → kernel trace | C/C++（`hitrace_meter`） | 不是 socket，是 `write()` 到内核 ftrace 的 `trace_marker`（debugfs → tracefs 回退）。跨进程边界是内核 tracing 子系统；采集由用户态 `hitrace`/统一采集服务起停。 |
| 崩溃进程 → faultloggerd | C/C++（信号 handler、rust panic handler 等） | 通过 Unix socket/管道请求**预先创建好的故障文件 fd/pipe**，请求与写 fd 都刻意做少依赖（崩溃现场不能依赖 hiview 存活）。faultloggerd 与 hiview 是两个进程，故障文件的消费在 hiview 侧是事件方式。 |
| 主机 ↔ 设备（hdc） | C++（host 与 daemon 共用 src/common 协议代码） | 主机端 `hdc` 命令行进程 → 主机常驻 `hdc server` （本地 TCP 127.0.0.1:8710 / UDS）→ 设备端 `hdcd`（TCP 8710 或 USB）。边界上只传序列化后的 `PayloadProtect`/`PayloadHead` + 命令字节流；没有 Android ADB 式的通用 binder。 |
| hdc 内部任务 | C++（HdcServer/HdcDaemon 的 task 类） | 文件/转发/shell/app 都是会话上的 task，逻辑在同进程内（server 侧 `HdcHost*`，daemon 侧 `HdcDaemon*`）；**唯一跨机的是 host↔daemon**。 |
| 命令行工具自身 | C++（hilogtool、hitrace、hdc）、C（hilog 的 C API） | `hilog` 是 hilogd 的客户端：经 `hilogOutput` 回读、经 `hilogControl` 控制；`hitrace` 是统一采集的客户端；`hdc` 默认是 server 的客户端。工具进程本身不持有日志/Trace 数据源。 |
| lite 形态（只点名） | C | `hilog_lite`、`hiview_lite`、`hievent_lite`、`hdc_lite`/`daemon_lite` 是另一套实现，不在本文标准路径内。 |

另外两点边界事实：

- **hilogd 的 kmsg 采集**：hilogd 是 `hilogInput` 的接收端，但 kmsg 采集方向相反——`LogKmsg` 读 `/dev/kmsg`（`hilogd.cfg` 里也给了 `/dev/kmsg` 文件权限）并写进单独的 `HilogBuffer(false)`，再走同样的落盘/回读机制。这是「内核日志」进入 hilog 世界的入口，与用户态 socket 路径并列。
- **hilogd 自身在 system-background cgroup**：`HilogdEntry` 会写 `/dev/stune|/dev/cpuset|/dev/blkio` 的 `system-background/cgroup.procs`，保证日志后台处理不抢占前台资源（[main.cpp:191](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/main.cpp#L191) 起的 ffrt 任务）。

---

## 6. 跨子系统协作与设计取舍

1. **为什么日志不用 IPC/Binder，而用私有 dgram socket？**
   - 日志是**每个进程、每个线程都可能高频调**的路径。走 IPC 框架要序列化/权限校验/工作线程调度，太重；dgram socket + 固定路径让调用开销只有一次 `writev`，并且 hilogd 只需凭 PASSCRED 取 pid/uid。代价是没有「可靠送达」语义——丢包、丢日志用缓冲上限与流控来兜，而不是重试。
2. **为什么 hilogd 一个进程要 3 个 socket？**
   - 输入（发日志）、输出（读日志）、控制（改配置/落盘）三者权限与阻塞特性都不同：输入必须 0222 允许所有人大规模写；输出是慢速流式读；控制是特权操作（0660）。拆开后可分别设权限、分别起线程，慢消费者不拖累控制面。
3. **落盘为什么是可开关的 job 而不是内置？**
   - 持续写闪存有寿命与性能代价；DFX 要求「需要时能开、参数可控、崩了能恢复」。所以落盘逻辑放在 hilogd 旁路线程，由 `hilog -w` 显式开启、带 `LogFilter` 与文件轮转/压缩参数；`.info` + hash 用于崩溃恢复。
4. **为什么 hiview 要插件化 + pipeline 配置化？**
   - 收集（EventSource）→ 处理（Plugin）→ 上报（pipeline）的链路在不同设备形态/内存档位差异很大。插件在运行时从文本配置加载，动态插件以 `.so` 形式存在，可以用配置而不是改代码来决定「这个设备采集哪些事件、走哪些规则」。`loadDelay` 与 `samgr.ready` 等待是启动期依赖的显式化。
5. **为什么故障采集放独立进程 faultloggerd 而不是 hiview 插件？**
   - 崩溃发生在一瞬间，要求「当时」就能把栈/内存落进一个已打开的 fd；让 hiview（大进程、带各种插件与工作线程）参与会引入失败点。faultloggerd 只做收请求/管文件/调解析工具，hiview 在其**之后**用事件方式消费。这也解释了为什么 faultloggerd 的客户端 API 是「请求 fd / pipe」这种底层形态。
6. **为什么 hitrace 打点走内核 trace_marker，而命令走 hiview 统一采集？**
   - 打点必须对被测进程最轻且不需要服务存活；但「开多大缓冲、何时开始、多客户端如何互斥」这些策略必须集中，否则每次 `hitrace` 命令都可能把别人的 tracing 缓冲覆盖。所以客户端极薄、服务端集中管理。
7. **为什么 hdc 自己造协议而不复用 IPC/dsoftbus？**
   - 场景是 PC 主机与设备之间的**跨机**连接，介质是 USB/TCP，对端不一定跑 OHOS 内核里的 IPC 或软总线。协议必须是自包含、可序列化、跨平台（host 还有 Windows/macOS 构建），所以 hdc 有独立的 `PayloadHead`/`PayloadProtect`、序列化工具与 libuv 事件循环；同时 host 与 daemon 复用 `src/common`，保证两端协议一致。
8. **hdc 为什么 host 侧还有 server 进程？**
   - 命令行进程寿命短，连接与认证是有状态、需要用户交互（首次公钥确认）的。把 daemon 信任关系、设备表、session 放在常驻 server 里，使 `hdc shell` 这类短命令不重复做握手；也便于多个命令行并发复用同一传输通道。

---

## 7. 与其他流程的衔接

**唯一对外契约接口：`H-DFX-TO-ALL`**（本流程 → 全部流程：所有子系统写日志与事件）。

- **H-DFX-TO-ALL（与 FLOW-01）**：FLOW-01 产出的是镜像与构建配置；hilogd / hiview / hdcd 的二进制与 `.cfg` 由 FLOW-01 的构建系统装进镜像（`base/hiviewdfx/hilog`、`base/hiviewdfx/hiview`、`developtools/hdc` 各自的 `bundle.json`/`BUILD.gn` 决定产出的 so/bin 与 etc）。FLOW-01 的 `hilogd.cfg`/`hiview.cfg`/`hdcd.cfg` 就是本文第 3 节的启动前提。
- **H-DFX-TO-ALL（与 FLOW-02）**：init 在启动早期按 `hilogd.cfg` 的 `"start hilogd"` 拉起 hilogd（[hilogd.cfg:7](../../../openharmony/base/hiviewdfx/hilog/services/hilogd/etc/hilogd.cfg#L7)）、按 `hiview.cfg` 的 `start-mode: boot` 拉起 hiview（[hiview.cfg:154](../../../openharmony/base/hiviewdfx/hiview/service/config/hiview.cfg#L154)）、按 `hdcd.cfg` 拉起 hdcd（[hdcd.cfg:75](../../../openharmony/developtools/hdc/src/daemon/etc/hdcd.cfg#L75)）；反过来，hiview 的 `InitEnvironment` 要等 `bootevent.samgr.ready`（[hiview_platform.cpp:111](../../../openharmony/base/hiviewdfx/hiview/core/hiview_platform.cpp#L111)），说明 DFX 进程与 init/samgr 的启动顺序是互相耦合的。
- **H-DFX-TO-ALL（与 FLOW-03）**：IPC 框架自己就用 DFX：`ipc_object_proxy.cpp` 等实现经 `ipc_debug.h` 的 `ZLOGE` 宏打日志，而 `ZLOGE` 定义就是 `HiLogIsLoggable` + `HILOG_IMPL(LOG_CORE, LOG_ERROR, ...)`（[ipc_debug.h:32](../../../openharmony/foundation/communication/ipc/ipc/native/src/core/framework/include/ipc_debug.h#L32)），落到本文第 3.1/3.2 节的同一条通道。也就是说 FLOW-03 的每次跨进程调用在源码层面都伴随 DFX 宏调用，DFX 是被所有流程**横切**的基础设施。hdc 的传输是自有协议，不经 FLOW-03 的 IPC。
- **H-DFX-TO-ALL（与 FLOW-04）**：BMS 安装链路里的日志走的是自己的薄封装：`app_log_tag_wrapper.h` 的 `LOG_E`/`LOG_I` 最终展开为 `APPEXECFWK_PRINT_LOG` → `HILOG_IMPL(LOG_CORE, level, ...)`（[app_log_tag_wrapper.h:99](../../../openharmony/foundation/bundlemanager/bundle_framework/common/log/include/app_log_tag_wrapper.h#L99)），即回到本文第 3.1 节的同一个 `HiLogPrint` 通道；排查安装失败时用的就是 hilogd 落盘 + hdc 拉取。本文不重复 BMS 逻辑，只提供其依赖的日志/事件通道与 hdc 文件通道。
- **H-DFX-TO-ALL（与 FLOW-05）**：Ability 框架的日志经 `ability_base_log_wrapper.h` 的薄封装进入同一通道：例如 `ABILITYBASE_LOGE` 展开为 `HILOG_IMPL(LOG_CORE, LOG_ERROR, ...)`（[ability_base_log_wrapper.h:110](../../../openharmony/foundation/ability/ability_base/interfaces/inner_api/log/include/ability_base_log_wrapper.h#L110)）；应用进程崩溃后由本文第 3.5 节的 faultloggerd/hiview 处理；调试启动失败常用 `hdc shell` + `hilog`（第 3.8 节的 shell 任务 + 第 3.2 节的输出 socket）。
- **H-DFX-TO-ALL（与 FLOW-06）**：渲染管线内的每个关键阶段（合成、提交、vsync）都有 `HITRACE_METER`/`HILOG` 打点；性能问题用本文第 3.6 节的 hitrace 采集。hitrace 的 trace_marker 是渲染/窗口/图形流程共用的观测面。
- **H-DFX-TO-ALL（与 FLOW-07）**：ArkTS/JS 运行时的 `console`/hilog NAPI 落到 `HiLogPrint`（[hilog_napi_base.cpp:334](../../../openharmony/base/hiviewdfx/hilog/interfaces/js/kits/napi/src/hilog/src/hilog_napi_base.cpp#L334)），所以 FLOW-07 的 JS 层日志与 C++ 层日志在同一条 hilogd 通道里；JS API 的日志同样受本文的流控与 buffer 限制。
- **H-DFX-TO-ALL（与 FLOW-08）**：音频框架各服务（AudioPolicy/AudioServer/HDI 适配）大量使用 HILOG 与 HiSysEvent 记录策略/设备切换；其问题定位依赖本文的 hilogd 落盘与 hdc 抓取。音频 HDF 的设备日志也在同一日志体系内。
- **H-DFX-TO-ALL（与 FLOW-09）**：安全子系统（AccessToken/AppVerify/HUKS）的失败分支都打日志/事件；它们的日志同样经过本文的 socket → hilogd 路径，因此 DFX 本身就是安全审计/问题定位的数据来源。本文不展开安全逻辑，只说明 DFX 通道对所有子系统一视同仁。

> 本文按契约只引用 `H-DFX-TO-ALL` 一个 handoff id；其余流程的出口锚点只作为「日志/事件/调试工具的被调用点」引用其源码位置，不另立 id。

---

## 8. open_questions

1. **谁在标准系统开机时下达默认落盘任务？** 本树只在 updater 和部分板卡 init.cfg 里看到 `hilog -w start`，`base/startup` 与 `base/hiviewdfx` 下没有标准 .cfg 下达它；而 hilog 知识文档描述了 jobId 1/2 的默认落盘任务。默认任务是由 hilogd 内部自动创建、还是由某产品 cfg 执行，源码层面未闭环（第 3.3 节）。
2. **`hilogd.cfg` 的 `"disabled": 1` 与 `"start hilogd"` 并存**：需要对照 init 对 disabled 位的消费与产品实际启动日志确认（已列入 unverifiable）。
3. **hdc 的 daemon 发现/重连状态机**：主机侧 `UsbPreConnect`→`ConnectDetectDaemon` 与 `HdcHostTCP::ConnectDaemon` 两个入口已定位，但 `hdc list targets`/`tconn` 如何发现设备（UDP 广播与 connectKey 查询如何配合）未读全（第 3.8 节）。
4. **hdc fport 的多路复用参数布局**：`forwardParameterBufSize` 前缀（8 字节）与 task id 分配未逐字段核对；`HdcForwardBase::CheckNodeInfo` 的具体语法（tcp/抽象 socket/文件系统/Ark 节点）只看了 `DoForwardBegin` 的类型分派。
5. **faultloggerd 双服务端（helper vs main）的 socket 名与职责划分**：`InitHelperServer` 与 `InitMainServer` 各监听哪个 socket、哪个服务普通应用请求、哪个接收崩溃上报，本文未逐一核对（第 3.5 节）。
6. **hitrace boot-trace 分支的权限门槛**（EUID root / init 拉起 / const.debuggable）与普通 record/snapshot 权限模型是否等价，未验证（第 3.6 节）。
7. **hiview 的最终插件清单**：`plugin_config` 与各 `*_plugin_config` 是构建期生成，本树只有空模板 `plugin_build.json`，无法静态确认标准产品实际加载哪些插件（已列入 unverifiable）。
8. **hdc 的 UDS 模式闭环**：OHOS 上 `UDS_STR = "uds"` 与 `ConnectUdsServerForClient` 存在，但 UDS socket 的路径/服务定义与 host server 的拉起方式（`PullupServer`/service_control）未在树内闭环；本文以 TCP/USB 模型为主。
