---
doc_id: CONN-BLE
title: BLE 连接层：扫描、GATT 与 CompanionDeviceManager 配对
owner: conn-ble
status: done
confidence: high
scope_in:
  - "Bluetooth Mainline 模块（packages/modules/Bluetooth）的 Java framework / 系统服务 / JNI / BTA / 协议栈 / Gd / HAL 分层"
  - "BLE 扫描：BluetoothLeScanner → GattService → ScanManager → JNI → Gd LeScanningManager → HCI，及结果回调全链路"
  - "GATT 连接、服务发现（discoverServices）、特征值读写（read/write characteristic）的调用路径"
  - "连接参数协商：连接间隔 / slave latency / supervision timeout（requestConnectionPriority）与 ATT MTU 交换"
  - "广播（Advertising）与扫描的代码路径对称性"
  - "CompanionDeviceManager.associate() 配对流程、与 BLE 扫描的配合、关联信息持久化位置"
  - "CDM 授予的特殊权限与关联后的 App 能力"
  - "多设备并发连接的限制（GATT_MAX_PHY_CHANNEL / GATT_MAX_APPS / kMaxAppNum）与资源管理"
  - "排查手段：dumpsys bluetooth_manager、btsnoop、logcat TAG"
scope_out:
  - "经典蓝牙（BR/EDR）音频链路：A2DP / HFP / AVRCP / LE Audio 编解码与音频通路"
  - "Thread 入网细节（见 12-thread-openthread.md）、UWB 测距（见 13-uwb-ranging.md）"
  - "Matter / GMS 应用层实现（不在本树）"
  - "vendor 侧蓝牙 controller 固件与 HAL 实现（不在本树，HAL 仅有接口与默认实现）"
  - "BLE Mesh、BLE 隐私（RPA 轮换）的完整策略、CSIP/BAP 等 LE Audio profile"

entry_anchor: "BluetoothLeScanner.startScan @ packages/modules/Bluetooth/framework/java/android/bluetooth/le/BluetoothLeScanner.java:243"
exit_anchor:  "CompanionDeviceService.onDeviceAppeared @ frameworks/base/core/java/android/companion/CompanionDeviceService.java:257"

handoff:
  - peer: FLOW-04
    direction: in
    anchor_id: "H-FLOW04-TO-CONN"
    from: "Binder 机制就绪，应用进程可经 IBluetoothGatt / ICompanionDeviceManager 跨进程调用系统服务"
    to:   "BluetoothLeScanner 经 BluetoothAdapter.getBluetoothGatt 取得 IBluetoothGatt，调用 registerScanner / startScan 进入 GattService"
  - peer: CONN-THREAD
    direction: out
    anchor_id: "H-CONN-PAIRING"
    from: "BLE 完成设备发现、GATT 连接与配对，CDM 建立 association 并持久化 MAC/设备标识"
    to:   "Thread 凭据（Network Key / Operational Dataset）经 BLE GATT 传输后开始入网（传输实现不在本树，见 open_questions）"

open_questions:
  - "本树 GATT client/server 走 legacy Fluoride 栈（system/stack/gatt + system/bta/gatt + system/btif），而 scan/advertise 走 Gabeldorsche（system/gd/hci）。两套栈并存的分界点在 btif_gatt.cc:74 的 btgattInterface 初始化（client/server 取 btif 实现，scanner/advertiser 取 Gd shim）。这是 Android 14 的过渡态；GATT 是否会在后续版本迁到 Gd 的 rust/src/gatt，本树无法判定（system/rust/src/gatt 已有 ffi shim，但 JNI 仍指向 btif 实现）。"
  - "H-CONN-PAIRING 的实际承载物不在本树：packages/modules/Connectivity/thread 全目录 grep 'Bluetooth' 零命中，packages/modules/ThreadNetwork 仅剩一个说明 README（'This project has been moved to packages/modules/Connectivity/thread'）。Thread 凭据经 BLE GATT 传输这一层由 Matter/GMS 或厂商配网 App 实现，本树不可见，故该 handoff 只是概念边界，无法给出 file:line。"
  - "Matter 配网中 BLE 的角色（BLE 广播做可发现性、PASE 会话走 BLE GATT、凭据下发后切 Thread）属于 Connectivity Standards Alliance 规范层面，本树无 Matter 代码，未做源码级验证，第 3.13 节已明确标注为概念说明。"
  - "vendor 蓝牙 HAL 实现（如 Broadcom/Qualcomm 的 IBluetoothHci 实现）不在本树，hardware/interfaces/bluetooth/aidl/default/ 只有参考实现；因此 HCI 命令下发到 controller 固件的行为、以及 controller 实际支持的 LE 连接数上限无法从本树确认（GATT_MAX_PHY_CHANNEL=7 是 host 侧上限，非 controller 能力）。"
  - "BLE 连接参数的实际生效值由 controller 决定，host 只是请求。CompanionManager 的默认表（android/app/res/values/config.xml:27-36）给出 9/12（high）、24/40（balanced）、80/100（low power），单位为 1.25ms；但 controller 可能拒绝或裁剪，本树无回读校验逻辑的完整证据（LeAclConnection::check_connection_parameters 只做范围合法性检查，不保证 controller 接受）。"
  - "扫描过滤的 APCF（Android Packet Filter）硬件卸载路径只在 le_scanning_manager.cc:701-803 见到 LeAdvFilterEnable / update_address_filter 等命令构造，其实际生效依赖 controller 支持 LE Set Extended Advertising Filter；ScanManager.isFilteringSupported 只查 Adapter 属性，未在本树验证端到端。"
  - "CDM 的 association 记录中 associatedDevice 字段不持久化（PersistentDataStore.java:308-312 明确注明），仅 macAddress/displayName/deviceProfile 落盘，故自管理（self-managed）关联重启后的设备身份恢复逻辑未追。"
---

## 1. 一句话总览

Android 的 BLE 连接能力被切成四段：**应用 API**（`packages/modules/Bluetooth/framework/java/android/bluetooth/`，随 `com.android.btservices` APEX 下发）→ **系统服务与 ProfileService**（`service/src/com/android/server/bluetooth/` 跑在 system_server 里，只负责开关与 binder 分发；真正的 GATT/扫描逻辑在 `android/app/src/com/android/bluetooth/` 的 `GattService`，跑在蓝牙 APEX 进程里）→ **JNI + 两套并存的 native 栈**（扫描/广播走 Gabeldorsche `system/gd/hci/`，GATT client/server 走 legacy Fluoride `system/stack/gatt` + `system/bta/gatt` + `system/btif`）→ **HAL**（`hardware/interfaces/bluetooth/aidl/.../IBluetoothHci.aidl`，只传 HCI 包，不含语义）。扫描是「一次注册、一次配参、一次使能」三步交给 controller，结果由 controller 异步上报后逐层回到 `ScanCallback`；GATT 是「connect → 服务发现 → 按 handle 读写」的 ATT 事务流；连接参数（interval / latency / timeout）与 ATT MTU 分别在链路层和 ATT 层协商，前者由 `requestConnectionPriority` 经 `CompanionManager` 查表下发，后者由 `GattService` 发 `GATT_REQ_MTU` 且**一条链路只能换一次**。配对不靠蓝牙自己的 SMP，而是走 `CompanionDeviceManager`：`associate()` 校验权限 → 决定是否弹 UI → 建 `AssociationInfo` → 落盘 XML → 顺带把 App 加进电池白名单/后台数据白名单，之后 CDM 用一条**按 MAC 过滤的低功耗 BLE 扫描**监听设备在不在附近，进而回调 `CompanionDeviceService.onDeviceAppeared`。

## 2. 时序图

扫描 → 连接 → GATT 发现，三条链路叠在一张图上（虚线是跨进程边界）：

![11-ble-connectivity 流程图 1](./images/11-ble-connectivity-fig1.png)

<details>
<summary>mermaid 源码（点击展开，手机端可不看）</summary>

```mermaid
sequenceDiagram
    autonumber
    participant APP as 应用进程<br/>BluetoothLeScanner / BluetoothGatt
    participant BMS as system_server<br/>BluetoothManagerService
    participant GS as 蓝牙 APEX 进程<br/>GattService (ProfileService)
    participant SM as ScanManager<br/>"BluetoothScanManager" 线程
    participant JNI as JNI<br/>com_android_bluetooth_gatt.cpp
    participant GD as Gd<br/>LeScanningManager
    participant FL as Fluoride<br/>btif → BTA → stack/gatt
    participant HAL as IBluetoothHci<br/>(HCI 包)

    Note over APP,HAL: ① 扫描注册（三步之一）
    APP->>APP: startScan(filters, settings, callback)<br/>new BleScanCallbackWrapper
    APP-->>BMS: getBluetoothGatt(recv) 取 IBluetoothGatt
    APP->>GS: registerScanner(callback, workSource, attributionSource)
    GS->>GS: AppScanStats.isScanningTooFrequently() 限流
    GS->>SM: registerScanner(uuid)
    SM->>JNI: registerScannerNative(lsb, msb)
    JNI->>GD: scanner->RegisterScanner(uuid, cb)
    GD-->>JNI: OnScannerRegistered(uuid, id≤32)
    JNI-->>GS: onScannerRegistered(status, scannerId)
    GS-->>APP: IScannerCallback.onScannerRegistered
    APP->>GS: startScan(scannerId, settings, filters)
    GS->>GS: getAssociatedDevices() 读 CDM 关联表
    GS->>SM: startScan(ScanClient)

    Note over SM,HAL: ② 参数下发（三步之二、之三）
    SM->>SM: ClientHandler.handleStartScan<br/>屏幕/位置/前台检查
    SM->>SM: configureRegularScanParams()<br/>取最激进 scanMode
    SM->>SM: millsToUnit(window/interval)
    SM->>JNI: gattSetScanParameters(id, interval, window)
    JNI->>GD: SetScanParameters(id, 0x01, interval, window)
    GD->>HAL: LE Set Extended Scan Parameters
    SM->>JNI: gattClientScan(true)
    JNI->>GD: Scan(true) → configure_scan + start_scan
    GD->>HAL: LE Set Extended Scan Enable(enabled)

    Note over HAL,APP: ③ 结果回调
    HAL-->>GD: LE Advertising Report (HCI event)
    GD->>GD: 解析 adv_data / RSSI / PHY
    GD-->>JNI: OnScanResult(...)
    JNI-->>GS: onScanResult(eventType, addr, ...)
    GS->>GS: 权限/denylist/associatedDevices 过滤 + matchesFilters
    GS-->>APP: IScannerCallback.onScanResult(ScanResult)
    APP->>APP: 主线程 Handler.post → ScanCallback.onScanResult

    Note over APP,FL: ④ GATT 连接
    APP->>APP: device.connectGatt(ctx, autoConnect, cb)
    APP->>GS: registerApp(uuid, callback) → clientIf
    APP->>GS: clientConnect(clientIf, addr, addrType, !auto, transport, phy)
    GS->>JNI: gattClientConnectNative(...)
    JNI->>FL: client->connect(...)
    FL->>FL: btif_gattc_open_impl → BTA_GATTC_Open<br/>→ gatt_act_connect
    FL->>HAL: LE Extended Create Connection
    HAL-->>FL: LE Connection Complete
    FL-->>GS: onClientConnectionState(status, clientIf, connected, addr)
    GS-->>APP: BluetoothGattCallback.onConnectionStateChange

    Note over APP,FL: ⑤ 服务发现
    APP->>GS: discoverServices(clientIf, addr)
    GS->>GS: connId = mClientMap.connIdByAddress()
    GS->>JNI: gattClientSearchService(connId, true, 0, 0)
    JNI->>FL: search_service(conn_id, nullptr)
    FL->>HAL: ATT Read By Group Type Request (0x0001-0xFFFF)
    HAL-->>FL: ATT Response (services / characteristics / descriptors)
    FL-->>GS: onSearchCompleted(connId, status)
    GS->>JNI: gattClientGetGattDb(connId)（新线程，防 jni_workqueue 死锁）
    JNI-->>GS: onGetGattDb(connId, ArrayList<GattDbElement>)
    GS-->>APP: onSearchComplete(addr, services, status)
    APP->>APP: 修正 included service 引用 → onServicesDiscovered

    Note over APP,FL: ⑥ 读写特征值
    APP->>GS: readCharacteristic(clientIf, addr, handle, authReq)
    GS->>GS: mClientMap 取 connId + permissionCheck(connId, handle)
    GS->>JNI: gattClientReadCharacteristicNative(connId, handle, authReq)
    JNI->>FL: read_characteristic(conn_id, handle, auth_req)
    FL->>HAL: ATT Read Request
    HAL-->>FL: ATT Read Response
    FL-->>APP: onCharacteristicRead(characteristic, status)
```

</details>

## 3. 分阶段详解

### 3.1 分层与各层的物理位置

任务要求先摸清分层，这里给出「代码在哪、跑在哪个进程」的对应关系：

| 层 | 位置 | 进程 / 形态 |
| --- | --- | --- |
| Java API（SDK 面） | `packages/modules/Bluetooth/framework/java/android/bluetooth/`（92 个类） | 应用进程，随 `com.android.btservices` APEX 提供 |
| 系统服务（binder 门面） | `packages/modules/Bluetooth/service/src/com/android/server/bluetooth/` | system_server，注册服务名 `bluetooth_manager` |
| ProfileService（真正的业务） | `packages/modules/Bluetooth/android/app/src/com/android/bluetooth/` | 蓝牙 APEX 进程 |
| AIDL 接口 | `android/app/aidl/android/bluetooth/IBluetoothGatt.aidl`、`IBluetooth.aidl` | 跨进程契约 |
| JNI | `packages/modules/Bluetooth/android/app/jni/com_android_bluetooth_gatt.cpp` | APEX 进程内 native |
| btif / BTA（legacy 适配层） | `system/btif/src/`、`system/bta/gatt/` | native，`bt_jni_thread` |
| legacy 协议栈（Fluoride） | `system/stack/gatt/`、`system/stack/btm/`、`system/stack/l2cap/` | native，bt_main 线程 |
| Gabeldorsche（GD） | `system/gd/hci/`、`system/gd/acl_manager/`、`system/gd/hal/` | native，module handler 线程 |
| HAL | `hardware/interfaces/bluetooth/aidl/android/hardware/bluetooth/IBluetoothHci.aidl` | 独立 HAL 进程，只传 HCI 包 |

**关键分界**：JNI 通过 `btIf->get_profile_interface(BT_PROFILE_GATT_ID)` 拿到一个 `btgatt_interface_t`（[`com_android_bluetooth_gatt.cpp:1257`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/jni/com_android_bluetooth_gatt.cpp#L1257)），这个结构在 [`system/btif/src/btif_gatt.cc:74`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/btif/src/btif_gatt.cc#L74) 初始化——`.client` 和 `.server` 指向 btif 实现（legacy 栈），而 `.scanner` / `.advertiser` 在 `btif_gatt_get_interface()`（[`btif_gatt.cc:95`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/btif/src/btif_gatt.cc#L95)）里被替换成 Gd shim 实例。所以**同一次 BLE 会话里，扫描/广播走 GD，GATT 读写走 legacy 栈**，这是 Android 14 的并存过渡态，不是笔误。

### 3.2 扫描第一步：注册 scanner

做什么：给调用方分配一个 1~32 的 `scannerId`，并做频率限流。

入口 `BluetoothLeScanner.startScan`（[`BluetoothLeScanner.java:243`](../../../../../AOSP/aosp/packages/modules/Bluetooth/framework/java/android/bluetooth/le/BluetoothLeScanner.java#L243)）先取 `IBluetoothGatt`（[`BluetoothAdapter.java:4339`](../../../../../AOSP/aosp/packages/modules/Bluetooth/framework/java/android/bluetooth/BluetoothAdapter.java#L4339) 经 `mService.getBluetoothGatt(recv)`，[`IBluetooth.aidl:309`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/aidl/android/bluetooth/IBluetooth.aidl#L309)），然后构造内部类 `BleScanCallbackWrapper`（[`BluetoothLeScanner.java:399`](../../../../../AOSP/aosp/packages/modules/Bluetooth/framework/java/android/bluetooth/le/BluetoothLeScanner.java#L399)）并调 `startRegistration()`（[`BluetoothLeScanner.java:429`](../../../../../AOSP/aosp/packages/modules/Bluetooth/framework/java/android/bluetooth/le/BluetoothLeScanner.java#L429)）。这里有一个同步等待：`registerScanner` 之后 `wait(REGISTRATION_CALLBACK_TIMEOUT_MILLIS=2000)`，靠 `onScannerRegistered`（[`BluetoothLeScanner.java:500`](../../../../../AOSP/aosp/packages/modules/Bluetooth/framework/java/android/bluetooth/le/BluetoothLeScanner.java#L500)）里的 `notifyAll()` 唤醒——注册结果是**异步回调 + 2 秒超时**的混合模型，`mScannerId` 用 0/-1/-2 三个哨兵值区分「未注册/已停止/扫描过频」。

服务侧 `GattService.registerScanner`（[`GattService.java:3207`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/gatt/GattService.java#L3207)）先查 `AppScanStats.isScanningTooFrequently()`（[`GattService.java:3223`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/gatt/GattService.java#L3223)，实现 [`AppScanStats.java:579`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/le_scan/AppScanStats.java#L579)）：默认配额是 30 秒内最多 5 次（[`AdapterService.java:7816-7817`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/btservice/AdapterService.java#L7816-L7817)），超了直接回 `SCAN_FAILED_SCANNING_TOO_FREQUENTLY`，且**拥有特权权限的调用方豁免**。通过后 `add(uuid, workSource, callback, null, this)` 落到 `ScanManager.registerScanner`（[`ScanManager.java:245`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/le_scan/ScanManager.java#L245)），再到 JNI `registerScannerNative`（[`com_android_bluetooth_gatt.cpp:1331`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/jni/com_android_bluetooth_gatt.cpp#L1331)），最后 `LeScanningManager::RegisterScanner`（[`le_scanning_manager.cc:1746`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/gd/hci/le_scanning_manager.cc#L1746)）。

为什么这样设计：`scannerId` 是分布式的「句柄」，Java 侧、JNI 侧、GD 侧各存一份映射；限流放在服务侧而非 framework，是因为 framework 可以被绕过（直接 binder），只有服务侧的 uid 判定可信。GD 侧 `kMaxAppNum = 32`（[`le_scanning_manager.h:40`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/gd/hci/le_scanning_manager.h#L40)）是硬上限，第 33 个注册直接 `NO_RESOURCES`。

### 3.3 扫描第二、三步：参数下发与使能

做什么：把 Java 的「扫描模式」翻译成 HCI 的 `scan_interval` / `scan_window`（单位 0.625ms），然后单独下一条 enable 命令。

`GattService.startScan`（[`GattService.java:3275`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/gatt/GattService.java#L3275)）里有两件与权限相关的事值得注意：一是 `getAssociatedDevices(callingPackage)`（[`GattService.java:3249`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/gatt/GattService.java#L3249)）会把该 App 在 CDM 里登记的非自管理设备 MAC 列表塞进 `ScanClient.associatedDevices`（[`GattService.java:3315`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/gatt/GattService.java#L3315)）；二是 `AppScanStats.recordScanStart` 记录本次扫描用于后续配额统计。之后 `mScanManager.startScan(scanClient)`（[`ScanManager.java:290`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/le_scan/ScanManager.java#L290)）只是往 `ClientHandler` 发一条 `MSG_START_BLE_SCAN`。

`ClientHandler.handleStartScan`（[`ScanManager.java:394`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/le_scan/ScanManager.java#L394)）做四道拦截：settings 是否被 controller 支持、是否重复启动、**屏幕熄灭时无过滤扫描被挂起**（进 `mSuspendedScanClients`）、**位置关闭时无过滤扫描被挂起**。全部通过才进 `startRegularScan`。

参数的真正计算在 `configureRegularScanParams()`（[`ScanManager.java:1072`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/le_scan/ScanManager.java#L1072)）：从所有 client 里挑 scanMode 最高的那个（`getAggressiveClient`），只有**模式变化时**才重新配参——这是省电关键，`mLastConfiguredScanSetting` 做去抖。模式到毫秒的映射是硬编码常量（[`ScanManager.java:80-89`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/le_scan/ScanManager.java#L80-L89)）：LOW_POWER 140/1400、BALANCED 183/730、LOW_LATENCY 100/100、SCREEN_OFF_LOW_POWER 512/10240。毫秒经 `Utils.millsToUnit`（[`Utils.java:992`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/Utils.java#L992)，除以 625µs）变成 HCI 单位，然后 `gattSetScanParameters`（[`ScanManager.java:1103`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/le_scan/ScanManager.java#L1103)）与 `gattClientScan(true)`（[`ScanManager.java:1105`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/le_scan/ScanManager.java#L1105)）**分两次**下发。

JNI 侧 `gattSetScanParametersNative`（[`com_android_bluetooth_gatt.cpp:1542`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/jni/com_android_bluetooth_gatt.cpp#L1542)）把 scan_type 硬编码成 `0x01`（active scan，会发 SCAN_REQ 收 scan response）；`gattClientScanNative`（[`com_android_bluetooth_gatt.cpp:1347`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/jni/com_android_bluetooth_gatt.cpp#L1347)）转给 `scanner->Scan(start)`。

GD 侧 `scan(bool start)`（[`le_scanning_manager.cc:576`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/gd/hci/le_scanning_manager.cc#L576)）是 `configure_scan` + `start_scan` 的组合；`configure_scan`（[`le_scanning_manager.cc:497`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/gd/hci/le_scanning_manager.cc#L497)）里有句注释很关键：*"The Host shall not issue set scan parameter command when scanning is enabled"*，所以它**先 stop_scan 再配参**。`start_scan`（[`le_scanning_manager.cc:592`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/gd/hci/le_scanning_manager.cc#L592)）按 `api_type_` 三分支发 `LE Set Extended Scan Enable`（EXTENDED，[`le_scanning_manager.cc:607`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/gd/hci/le_scanning_manager.cc#L607)）或 `LE Set Scan Enable`（LEGACY / ANDROID_HCI）。注意 `FilterDuplicates` 在非 Floss 目标是 **DISABLED**（`le_scanning_manager.cc:638-640`），也就是说去重责任落在上层 `ScanManager`/`GattService`，而不是 controller。

为什么这样设计：配参与使能分离，是因为 HCI 规范禁止在扫描使能状态下改参数；把「选最激进模式」放在 host 而不是让每个 App 各自配一套，是因为 controller 的扫描参数是**全局单份**的，多个 App 并发扫描只能有一个实际生效，其余靠 host 侧过滤分发。

### 3.4 扫描结果回调

做什么：一条 HCI Advertising Report 从 controller 回到应用，中间要过四层过滤。

`JniScanningCallbacks::OnScanResult`（[`com_android_bluetooth_gatt.cpp:1004`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/jni/com_android_bluetooth_gatt.cpp#L1004)）把 `RawAddress` 转成 Java String、`adv_data` 转成 `jbyteArray`，调 `onScanResult`。注意这里 `original_address` 被硬编码成 `"00:00:00:00:00:00"` 并带 `TODO(optedoblivion)` 注释（[`com_android_bluetooth_gatt.cpp:1021-1026`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/jni/com_android_bluetooth_gatt.cpp#L1021-L1026)）——即 RPA（可解析私有地址）场景下原始地址信息在 JNI 层就丢了。

`GattService.onScanResult`（[`GattService.java:1975`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/gatt/GattService.java#L1975)）→ `onScanResultInternal`（[`GattService.java:1986`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/gatt/GattService.java#L1986)）。过滤顺序：身份地址解析（`getIdentityAddress`，把 RPA 归一成 identity address）→ 位置 denylist（`mLocationDenylistPredicate`）→ **权限过滤**（`hasScanResultPermission`，[`GattService.java:2175`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/gatt/GattService.java#L2175)）→ 无权限时用 `associatedDevices` 兜底放行（[`GattService.java:2056`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/gatt/GattService.java#L2056)）→ `matchesFilters`。

`hasScanResultPermission` 的语义值得单独说：它要求 `hasLocationPermission && !blockedByLocationOff`，或调用方持有 NETWORK_SETTINGS / NETWORK_SETUP_WIZARD / SCAN_WITHOUT_LOCATION 之一，或主动声明 `hasDisavowedLocation`。这是 Android 10 之后「BLE 扫描必须给位置权限」的落地点——**不是蓝牙权限，是位置权限**。

`matchesFilters`（[`GattService.java:2193`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/gatt/GattService.java#L2193)）在 host 侧做软件过滤，逐字段 AND（`LIST_LOGIC_TYPE = 0x1111111`、`FILTER_LOGIC_TYPE = 1`，[`ScanManager.java:1007-1008`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/le_scan/ScanManager.java#L1007-L1008)）。最后按 callback 类型分发：`CALLBACK_TYPE_ALL_MATCHES` 直接 `app.callback.onScanResult(result)`（[`GattService.java:2091`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/gatt/GattService.java#L2091)），`FIRST_MATCH`/`MATCH_LOST` 走 `ScanManager` 的 onfound/onlost 计时器（`ONLOST_ONFOUND_BASE_TIMEOUT_MS = 500`，aggressive×1 / sticky×3，[`ScanManager.java:1002-1005`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/le_scan/ScanManager.java#L1002-L1005)）。

回到应用侧，`BleScanCallbackWrapper.onScanResult`（[`BluetoothLeScanner.java:543`](../../../../../AOSP/aosp/packages/modules/Bluetooth/framework/java/android/bluetooth/le/BluetoothLeScanner.java#L543)）**新起一个主线程 Handler 再 post**，不是直接在 binder 线程回调——这一点在写 App 时经常被误解为「回调本来就在主线程」。

### 3.5 GATT 连接

做什么：`connectGatt` → `registerApp` 拿 `clientIf` → `clientConnect` → controller 建链路。

`BluetoothDevice.connectGatt`（[`BluetoothDevice.java:3213`](../../../../../AOSP/aosp/packages/modules/Bluetooth/framework/java/android/bluetooth/BluetoothDevice.java#L3213)）只是构造 `BluetoothGatt`。`BluetoothGatt.connect()`（[`BluetoothGatt.java:1253`](../../../../../AOSP/aosp/packages/modules/Bluetooth/framework/java/android/bluetooth/BluetoothGatt.java#L1253)）把 `mAutoConnect` 取反成 `isDirect` 传给 `clientConnect`：**autoConnect=true 对应后台连接（allow-list），false 对应直连（30 秒超时）**。

`GattService.clientConnect`（[`GattService.java:3735`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/gatt/GattService.java#L3735)）做权限检查、打 stats log（`CONNECTION_STATE_CONNECTING`），然后 `gattClientConnectNative`（[`com_android_bluetooth_gatt.cpp:1353`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/jni/com_android_bluetooth_gatt.cpp#L1353)）→ `sGattIf->client->connect(...)`。

从这里进入 legacy 栈：`btif_gattc_open_impl`（[`btif_gatt_client.cc:277`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/btif/src/btif_gatt_client.cc#L277)）→ `BTA_GATTC_Open`（[`bta_gattc_api.cc:144`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/bta/gatt/bta_gattc_api.cc#L144)）构造 `BTA_GATTC_API_OPEN_EVT` 投到 bt_main 队列 → `bta_gattc_process_api_open`（[`bta_gattc_act.cc:265`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/bta/gatt/bta_gattc_act.cc#L265)）。它先看这个设备是不是已经连上了（`GATT_GetConnIdIfConnected`），已连就直接复用 conn_id 走 `BTA_GATTC_INT_CONN_EVT`；否则分直连/后台连接两路，后台连接走 `bta_gattc_init_bk_conn`（[`bta_gattc_act.cc:419`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/bta/gatt/bta_gattc_act.cc#L419)）。

`GATT_Connect`（[`gatt_api.cc:1404`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/stack/gatt/gatt_api.cc#L1404)）里两个细节是排障重点：**opportunistic 连接直接 return true 不做事**（[`gatt_api.cc:1425-1428`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/stack/gatt/gatt_api.cc#L1425-L1428)，等别的 App 连上再搭车）；后台连接要求 `BTM_Sec_AddressKnown(bd_addr)`，否则拒绝——因为 RPA 会轮换，背景连接列表里的旧地址会失效。

最终 `gatt_act_connect`（[`gatt_main.cc:422`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/stack/gatt/gatt_main.cc#L422)）分配 TCB（`gatt_allocate_tcb_by_bdaddr`，上限 `GATT_MAX_PHY_CHANNEL = 7`，[`bt_target.h:432`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/internal_include/bt_target.h#L432)）并发 HCI 建链命令。

为什么这样设计：TCB 是栈内 per-链路状态容器，7 条的上限不是 Android 拍的，是当时 controller 能力的保守值；同一个物理链路被多个 App 同时连接时，栈只建一份 TCB、用 `app_hold_link` 引用计数管理，最后一个 App 断开才真正断链——这是「多 App 共享一条 GATT 连接」的机制来源。

### 3.6 服务发现

做什么：`discoverServices()` 触发 ATT 的 Read By Group Type 遍历，拿回整棵 GATT 数据库。

`BluetoothGatt.discoverServices()`（[`BluetoothGatt.java:1355`](../../../../../AOSP/aosp/packages/modules/Bluetooth/framework/java/android/bluetooth/BluetoothGatt.java#L1355)）先清空 `mServices`，然后 `mService.discoverServices(...)`。`GattService.discoverServices`（[`GattService.java:3869`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/gatt/GattService.java#L3869)）用 `mClientMap.connIdByAddress(clientIf, address)` 把 (clientIf, address) 翻译成 connId，再 `gattClientSearchService(connId, true, 0, 0)`——`search_all=true` 对应传 `nullptr` UUID（[`com_android_bluetooth_gatt.cpp:1408`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/jni/com_android_bluetooth_gatt.cpp#L1408)）。

回调有两跳，这是最容易看漏的地方：`onSearchCompleted`（[`GattService.java:2478`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/gatt/GattService.java#L2478)）收到「数据库就绪」后**不直接读 DB，而是新起一个 Thread 去调 `gattClientGetGattDb`**，注释写明原因："This callback was called from the jni_workqueue thread. If we make request to the stack on the same thread, it might cause deadlock."。第二次回调 `onGetGattDb`（[`GattService.java:2499`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/gatt/GattService.java#L2499)）才把 `ArrayList<GattDbElement>` 转成 `BluetoothGattService` 树。

应用侧 `onSearchComplete`（[`BluetoothGatt.java:421`](../../../../../AOSP/aosp/packages/modules/Bluetooth/framework/java/android/bluetooth/BluetoothGatt.java#L421)）还要做一次「修引用」：JNI 传上来的 included service 是断链的扁平引用，得按 (uuid, instanceId) 重新 `getService` 挂回去，挂不上就打 `"Broken GATT database: can't find included service."`。修完才 `callback.onServicesDiscovered`。

为什么两跳：BTA/stack 的 GATT 数据库在 `bt_jni_thread` 上，JNI 回调也在该线程；如果在回调里同步再请求栈，就是自己等自己。拆成「回调里起线程」是最小改动解法。

### 3.7 特征值读写

`BluetoothGatt.readCharacteristic`（[`BluetoothGatt.java:1466`](../../../../../AOSP/aosp/packages/modules/Bluetooth/framework/java/android/bluetooth/BluetoothGatt.java#L1466)）→ `GattService.readCharacteristic`（[`GattService.java:3905`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/gatt/GattService.java#L3905)）→ `mClientMap` 取 connId → `permissionCheck(connId, handle)` → JNI → `GATTC_Read`（[`gatt_api.cc:941`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/stack/gatt/gatt_api.cc#L941)）→ `attp_send_cl_msg`（[`att_protocol.cc:571`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/stack/gatt/att_protocol.cc#L571)）发 ATT Read Request。写同理，`GATTC_Write`（[`gatt_api.cc:1049`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/stack/gatt/gatt_api.cc#L1049)）。

`permissionCheck(connId, handle)` 是 Android 引入的**逐 handle 权限模型**：不是「连上就能读写全部」，而是查这个 characteristic 的 `PERMISSION_READ/WRITE` 与调用方 uid 的匹配。对 targetSdk < T 的 App 只打 warning 不抛（[`GattService.java:3919-3926`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/gatt/GattService.java#L3919-L3926) 附近的兼容分支），T+ 直接抛 `SecurityException`。

### 3.8 连接参数：间隔 / slave latency / supervision timeout

这是必答问题 4 的前半。参数协商分两个层面，**Android 把「策略」放在 Java 层，「合法性」放在 native 层**。

Java 侧：`BluetoothGatt.requestConnectionPriority`（[`BluetoothGatt.java:2117`](../../../../../AOSP/aosp/packages/modules/Bluetooth/framework/java/android/bluetooth/BluetoothGatt.java#L2117)）只传一个枚举（HIGH / BALANCED / LOW_POWER / DCK）。`GattService.connectionParameterUpdate`（[`GattService.java:4168`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/gatt/GattService.java#L4168)）把枚举换成具体数值——查表逻辑在 `CompanionManager.getGattConnParameters`（[`CompanionManager.java:365`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/btservice/CompanionManager.java#L365)），而且**按设备是不是 CDM companion device 分三套表**：primary companion / secondary companion / default。默认表来自资源（[`android/app/res/values/config.xml:27-36`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/res/values/config.xml#L27-L36)）：

| 优先级 | min interval | max interval | 换算 |
| --- | --- | --- | --- |
| HIGH | 9 | 12 | 11.25–15 ms |
| BALANCED | 24 | 40 | 30–50 ms |
| LOW_POWER | 80 | 100 | 100–125 ms |

`supervision timeout` 在 Java 层是**硬编码 500**（即 5s，[`GattService.java:4182`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/gatt/GattService.java#L4182)），latency 来自表。这四元组经 `gattConnectionParameterUpdate(clientIf, addr, min, max, latency, timeout, 0, 0)`（[`GattService.java:4199`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/gatt/GattService.java#L4199)，JNI [`com_android_bluetooth_gatt.cpp:1834`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/jni/com_android_bluetooth_gatt.cpp#L1834)）→ `client->conn_parameter_update` 下发。

native 侧只做**合法性校验**：`LeAclConnection::LeConnectionUpdate`（[`le_acl_connection.cc:215`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/gd/hci/acl_manager/le_acl_connection.cc#L215)）先过 `check_connection_parameters`（[`le_acl_connection.cc:262`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/gd/hci/acl_manager/le_acl_connection.cc#L262)），检查 interval ∈ [0x06, 0xC80]（7.5ms–4s）、latency ≤ 0x1F3、timeout ∈ [0x0A, 0xC80]，并且强制规范约束 `supervision_timeout × 8 ≥ (1 + latency) × interval_max × 2 + 1`。不满足直接 `LOG_ERROR("Invalid parameter")` 返回 false，**不会**自动夹到合法值。

必答问题 4 的后半是 MTU：`GattService` 侧 `configureMTU` → `GATTC_ConfigureMTU`（[`gatt_api.cc:690`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/stack/gatt/gatt_api.cc#L690)），入参范围是 `[GATT_DEF_BLE_MTU_SIZE=23, GATT_MAX_MTU_SIZE=517]`（[`system/stack/include/gatt_api.h:305,310`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/stack/include/gatt_api.h#L305)）。这里有个**违反直觉的实现细节**：真正发出去的 MTU 请求用的是 `gatt_get_local_mtu()` 而不是用户传的值，代码注释解释得很直白（[`gatt_api.cc:724-727`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/stack/gatt/gatt_api.cc#L724-L727)）：*"Since GATT MTU Exchange can be done only once, and it is impossible to predict what MTU will be requested by other applications, let's use default MTU in the request."*，用户要的值存在 `pending_user_mtu_exchange_value` 里，等交换完成后由 `GATTC_GetMtu` 系列接口做二次协商。所以**同一链路上第二个 App 请求更大 MTU 不会立即生效**，这是多 App 场景下 MTU 上不去的根因。

### 3.9 广播与扫描的路径对称性

必答问题 5。对称性是**结构对称、实现不对称**：

| 环节 | 扫描 | 广播 |
| --- | --- | --- |
| 应用 API | `BluetoothLeScanner`（[`BluetoothLeScanner.java:61`](../../../../../AOSP/aosp/packages/modules/Bluetooth/framework/java/android/bluetooth/le/BluetoothLeScanner.java#L61)） | `BluetoothLeAdvertiser.startAdvertisingSet`（[`BluetoothLeAdvertiser.java:494`](../../../../../AOSP/aosp/packages/modules/Bluetooth/framework/java/android/bluetooth/le/BluetoothLeAdvertiser.java#L494)） |
| 参数对象 | `ScanSettings` / `ScanFilter` | `AdvertisingSetParameters` / `AdvertiseData` |
| 注册 | `registerScanner` 拿 scannerId | `startAdvertisingSet` 内部拿 advertiserId |
| 服务侧 | `ScanManager` | `AdvertiseManager.startAdvertisingSet`（[`AdvertiseManager.java:215`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/gatt/AdvertiseManager.java#L215)） |
| JNI | `ScanNativeInterface.gattClientScanNative`（[`ScanNativeInterface.java:55`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/le_scan/ScanNativeInterface.java#L55)） | `AdvertiseManagerNativeInterface.startAdvertisingSetNative`（[`AdvertiseManagerNativeInterface.java:167`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/gatt/AdvertiseManagerNativeInterface.java#L167)） |
| Gd | `LeScanningManager` | `LeAdvertisingManager` |
| HCI | `LE Set Extended Scan Parameters/Enable` | `LE Set Extended Advertising Parameters/Data/Enable` |

三处不对称值得记住：(1) 广播的**接口在 framework 层就做了参数预校验**——legacy 模式限 31 字节、extended 模式限 `getLeMaximumAdvertisingDataLength()`、PHY 必须被 controller 支持，不满足直接抛 `IllegalArgumentException`（[`BluetoothLeAdvertiser.java:513-553`](../../../../../AOSP/aosp/packages/modules/Bluetooth/framework/java/android/bluetooth/le/BluetoothLeAdvertiser.java#L513-L553)，legacy 字节数检查在 `:514`、extended 在 `:536`），而扫描的参数校验分散在 service 和 Gd 两处；(2) 广播是**多实例**模型（`advertising_sets_` 是 map，`LeAdvertisingManager` 数 in_use 实例，[`le_advertising_manager.cc:226`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/gd/hci/le_advertising_manager.cc#L226)），扫描是**单实例全局参数**模型（`configureRegularScanParams` 只配一套）；(3) 广播有 legacy / extended 两代 HCI 命令分支（[`le_advertising_manager.cc:806`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/gd/hci/le_advertising_manager.cc#L806) vs `:889`），扫描有三分支（EXTENDED / ANDROID_HCI / LEGACY，`le_scanning_manager.cc:515-537`）。

`LeAdvertisingManager::ExtendedCreateAdvertiser`（[`le_advertising_manager.cc:1858`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/gd/hci/le_advertising_manager.cc#L1858)）是服务侧入口，`start_advertising`（[`le_advertising_manager.cc:516`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/gd/hci/le_advertising_manager.cc#L516)）是真正发命令的地方。

### 3.10 CompanionDeviceManager 的配对流程

必答问题 6。`associate()` 在 framework 有三个重载（[`CompanionDeviceManager.java:431`](../../../../../AOSP/aosp/frameworks/base/core/java/android/companion/CompanionDeviceManager.java#L431) Handler 版、`:491` Executor 版、`:1293` 另一个变体），全部收敛到 `mService.associate(request, callbackProxy, opPackageName, userId)`，即 `ICompanionDeviceManager.associate`。

服务侧 `CompanionDeviceManagerService.associate`（[`CompanionDeviceManagerService.java:705`](../../../../../AOSP/aosp/frameworks/base/services/companion/java/com/android/server/companion/CompanionDeviceManagerService.java#L705)）转给 `AssociationRequestsProcessor.processNewAssociationRequest`（[`AssociationRequestsProcessor.java:152`](../../../../../AOSP/aosp/frameworks/base/services/companion/java/com/android/server/companion/AssociationRequestsProcessor.java#L152)），流程是：

1. **权限校验**：`enforcePermissionForCreatingAssociation` + `enforceUsesCompanionDeviceFeature`（要求 App 声明 `FEATURE_COMPANION_DEVICE_SETUP` uses-feature）。
2. **免 UI 分支**（[`AssociationRequestsProcessor.java:176`](../../../../../AOSP/aosp/frameworks/base/services/companion/java/com/android/server/companion/AssociationRequestsProcessor.java#L176)）：`request.isSelfManaged() && !request.isForceConfirmation() && !willAddRoleHolder(...)`——自管理且不强制确认且不抢角色，直接建关联，**没有设备发现**。这就是「App 自己扫描、自己连、只要 CDM 发个身份」的路径，智能家居 App 常用。
3. **有 UI 分支**：构造 `PendingIntent` 指向 `CompanionDeviceActivity`，通过 `callback.onAssociationPending(intentSender)`（[`CompanionDeviceManager.java:357`](../../../../../AOSP/aosp/frameworks/base/core/java/android/companion/CompanionDeviceManager.java#L357)）交回 App；用户在 UI 里选完设备，UI 回调 `mOnRequestConfirmationReceiver`（[`AssociationRequestsProcessor.java:432`](../../../../../AOSP/aosp/frameworks/base/services/companion/java/com/android/server/companion/AssociationRequestsProcessor.java#L432)）→ `processAssociationRequestApproval` → 建关联。**设备发现发生在 UI 进程里**，是 CDM 自己的扫描，不是 App 的。
4. **建关联**：`createAssociationAndNotifyApplication`（[`AssociationRequestsProcessor.java:276`](../../../../../AOSP/aosp/frameworks/base/services/companion/java/com/android/server/companion/AssociationRequestsProcessor.java#L276)）→ `createAssociation`（[`AssociationRequestsProcessor.java:291`](../../../../../AOSP/aosp/frameworks/base/services/companion/java/com/android/server/companion/AssociationRequestsProcessor.java#L291)）分配 associationId、构造 `AssociationInfo` → `maybeGrantRoleAndStoreAssociation`（[`AssociationRequestsProcessor.java:312`](../../../../../AOSP/aosp/frameworks/base/services/companion/java/com/android/server/companion/AssociationRequestsProcessor.java#L312)）先授角色（如 `ROLE_WATCH`）再落库 → `onAssociationCreated(AssociationInfo)`（[`CompanionDeviceManager.java:366`](../../../../../AOSP/aosp/frameworks/base/core/java/android/companion/CompanionDeviceManager.java#L366)）。

必答问题 6 的「如何与 BLE 扫描配合」有两处，方向相反：

- **App 侧扫描拿权限豁免**：`GattService.getAssociatedDevices`（[`GattService.java:3249`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/gatt/GattService.java#L3249)）反查 CDM，把该包名下非自管理的 MAC 填进 `ScanClient.associatedDevices`；扫描结果里即使 `hasScanResultPermission` 为 false，只要 MAC 命中关联表就放行（[`GattService.java:2056`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/gatt/GattService.java#L2056)）。这是「关联过的设备能被无位置权限的 App 扫到」的机制。
- **CDM 侧持续监听设备在不在**：`BleCompanionDeviceScanner` 用 `BluetoothLeScanner` 做一条**按 MAC 过滤的 LOW_POWER 扫描**，filter 来自所有 `isNotifyOnDeviceNearby()` 为真的关联（[`BleCompanionDeviceScanner.java:168-218`](../../../../../AOSP/aosp/frameworks/base/services/companion/java/com/android/server/companion/presence/BleCompanionDeviceScanner.java#L168-L218)）。它的 `ScanSettings` 是 `CALLBACK_TYPE_FIRST_MATCH | CALLBACK_TYPE_MATCH_LOST` + `SCAN_MODE_LOW_POWER`（[`BleCompanionDeviceScanner.java:399-402`](../../../../../AOSP/aosp/frameworks/base/services/companion/java/com/android/server/companion/presence/BleCompanionDeviceScanner.java#L399-L402)）——只关心「出现/消失」两个边沿，不关心 RSSI 序列。命中后 `notifyDeviceFound`（[`BleCompanionDeviceScanner.java:254`](../../../../../AOSP/aosp/frameworks/base/services/companion/java/com/android/server/companion/presence/BleCompanionDeviceScanner.java#L254)）→ `CompanionDevicePresenceMonitor` 的 `mCallback.onDeviceAppeared(associationId)`（[`CompanionDevicePresenceMonitor.java:413`](../../../../../AOSP/aosp/frameworks/base/services/companion/java/com/android/server/companion/presence/CompanionDevicePresenceMonitor.java#L413)）→ `CompanionDeviceServiceConnector`（[`CompanionDeviceServiceConnector.java:104`](../../../../../AOSP/aosp/frameworks/base/services/companion/java/com/android/server/companion/CompanionDeviceServiceConnector.java#L104)）绑定 App 的 `CompanionDeviceService` 并回调 `onDeviceAppeared(AssociationInfo)`（[`CompanionDeviceService.java:257`](../../../../../AOSP/aosp/frameworks/base/core/java/android/companion/CompanionDeviceService.java#L257)）。注意 `notifyOnDeviceNearby` 在 `createAssociation` 里被硬编码成 `false`（[`AssociationRequestsProcessor.java:301`](../../../../../AOSP/aosp/frameworks/base/services/companion/java/com/android/server/companion/AssociationRequestsProcessor.java#L301)），所以**默认不会**有 presence 监听，需要额外开启。

必答问题 6 的「关联信息存在哪」：`PersistentDataStore` 落 XML，文件名 `companion_device_manager.xml`（[`PersistentDataStore.java:171`](../../../../../AOSP/aosp/frameworks/base/services/companion/java/com/android/server/companion/PersistentDataStore.java#L171)，Android T 之前的旧名是 `companion_device_manager_associations.xml`，`:170`），按 user 分文件，路径由 `getStorageFileForUser`（[`PersistentDataStore.java:402`](../../../../../AOSP/aosp/frameworks/base/services/companion/java/com/android/server/companion/PersistentDataStore.java#L402)）决定，写入在 `persistStateForUser`（[`PersistentDataStore.java:317`](../../../../../AOSP/aosp/frameworks/base/services/companion/java/com/android/server/companion/PersistentDataStore.java#L317)）。已确认 `associatedDevice` 字段**不落盘**（[`PersistentDataStore.java:308-312`](../../../../../AOSP/aosp/frameworks/base/services/companion/java/com/android/server/companion/PersistentDataStore.java#L308-L312) 注释明说），只有 id / mac / displayName / deviceProfile / selfManaged / notifyOnDeviceNearby 等落盘。

### 3.11 CDM 授予了什么权限

必答问题 7。关联后 `updateSpecialAccessPermissionForAssociatedPackage`（[`CompanionDeviceManagerService.java:1383`](../../../../../AOSP/aosp/frameworks/base/services/companion/java/com/android/server/companion/CompanionDeviceManagerService.java#L1383)）→ `updateSpecialAccessPermissionAsSystem`（[`CompanionDeviceManagerService.java:1390`](../../../../../AOSP/aosp/frameworks/base/services/companion/java/com/android/server/companion/CompanionDeviceManagerService.java#L1390)）做三件事，**全部是「声明了才给」，不是无条件给**：

| 能力 | 触发条件 | 实现 |
| --- | --- | --- |
| 电池优化白名单（可在后台跑） | 声明 `RUN_IN_BACKGROUND` 或 `REQUEST_COMPANION_RUN_IN_BACKGROUND` | `mPowerWhitelistManager.addToWhitelist` |
| 后台计量数据可用 | 声明 `USE_DATA_IN_BACKGROUND` 或 `REQUEST_COMPANION_USE_DATA_IN_BACKGROUND` | `NetworkPolicyManager.addUidPolicy(POLICY_ALLOW_METERED_BACKGROUND)` |
| 豁免「长期未用自动回收权限」 | 无条件 | `AppOpsManager.OP_AUTO_REVOKE_PERMISSIONS_IF_UNUSED = MODE_IGNORED` |

这两个权限在 `AndroidManifest.xml` 里都是 `protectionLevel="normal"`（`REQUEST_COMPANION_RUN_IN_BACKGROUND` 见 [`core/res/AndroidManifest.xml:4110`](../../../../../AOSP/aosp/frameworks/base/core/res/AndroidManifest.xml#L4110)），即**安装即得、无需用户授权**，真正的门槛是「必须先有关系（association）」——权限的授予时机由 CDM 控制，而不是 PackageManager。

此外还有两个非权限类能力：`deviceProfile` 非空时会授予对应 Role（watch / computer / app streaming / automotive projection 等，见 [`AssociationRequest.java:405`](../../../../../AOSP/aosp/frameworks/base/core/java/android/companion/AssociationRequest.java#L405) 的 `setDeviceProfile`）；`getMyAssociations()` 可让 App 反查自己的关联列表。

注意：CDM **不授予** `BLUETOOTH_SCAN` / `BLUETOOTH_CONNECT`。它的作用是让已关联设备的扫描结果绕过**位置权限**要求，而不是绕过蓝牙权限——两者是独立的两道门。

### 3.12 多设备并发：限制与资源管理

必答问题 8。四层限制，从硬到软：

| 限制 | 值 | 位置 | 语义 |
| --- | --- | --- | --- |
| GATT 链路（TCB） | 7 | [`bt_target.h:432`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/internal_include/bt_target.h#L432) (`GATT_MAX_PHY_CHANNEL`) | host 侧同时维护的 GATT 链路状态上限 |
| GATT 应用注册 | 32 | [`bt_target.h:423`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/internal_include/bt_target.h#L423) (`GATT_MAX_APPS`) | 同时注册的 gatt_if 上限，内部 GATT/GAP 占 2 |
| 扫描器注册 | 32 | [`le_scanning_manager.h:40`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/gd/hci/le_scanning_manager.h#L40) (`kMaxAppNum`) | 同时存在的 scannerId 上限 |
| 扫描频率配额 | 5 次 / 30s | [`AdapterService.java:7816-7817`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/btservice/AdapterService.java#L7816-L7817) | 每 uid 的注册频率，超了拒绝 |

资源管理的关键设计是**共享而非独占**：`gatt_act_connect` 里已连设备直接复用 conn_id（[`gatt_main.cc:425-437`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/stack/gatt/gatt_main.cc#L425-L437)），多 App 连同一设备只占 1 个 TCB，靠 `app_hold_link` 引用计数；`configureRegularScanParams` 只保留一套全局扫描参数（[`ScanManager.java:1072`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/le_scan/ScanManager.java#L1072)），多 App 扫描靠 host 侧 `matchesFilters` 分发；`opportunistic` 连接（[`gatt_api.cc:1425`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/stack/gatt/gatt_api.cc#L1425)）更是显式的「搭便车」语义——自己不发起建链，等别人连上后再共享。

超过限制时的行为不统一，排障时要分清：TCB 满 → `gatt_allocate_tcb_by_bdaddr` 失败，日志 `"Max TCB for gatt_if [...] reached."`（[`gatt_main.cc:445`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/stack/gatt/gatt_main.cc#L445)）；scanner 满 → `OnScannerRegistered` 回 `NO_RESOURCES`（`le_scanning_manager.cc:558-560`）；配额超 → `SCAN_FAILED_SCANNING_TOO_FREQUENTLY`（[`GattService.java:3226`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/gatt/GattService.java#L3226)）。

### 3.13 BLE 在 Matter 配网中的角色（概念层面）

必答问题 9。**本树无 Matter 代码**（全仓 `find -iname "*matter*"` 只命中 formatter 文档），以下为协议规范层面的角色说明，属推断而非源码验证：

Matter 的入网（commissioning）分两段。第一段用 BLE：设备上电后发 BLE 广播（携带 discriminator 与 VID/PID，用于被 Commissioner 发现），Commissioner（手机 App，经 CDM 关联）连上后用 **PASE**（Passcode-Authenticated Session Establishment）在 BLE GATT 上建一条加密会话，通过这条会话下发 **Thread Operational Dataset**（Network Key、PAN ID、channel 等）。第二段切到 Thread：设备用收到的凭据入网，之后所有业务通信走 IPv6 over Thread，BLE 链路功成身退。

映射到本树的能力：BLE 广播对应 3.9 的 `BluetoothLeAdvertiser`；发现与连接对应 3.2–3.5；PASE 会话承载在 GATT 读写/通知上（3.7），MTU 直接决定单包能塞多少凭据数据，所以 3.8 的 MTU「只能换一次」在所有配网 App 并存时会成为瓶颈；「谁有权配网」由 CDM 的 association 决定（3.10）。Thread 侧从 `H-CONN-PAIRING` 接走，见第 6 节。

## 4. 关键数据结构与线程模型

### 4.1 协议栈分层图

```
┌──────────────────────────────────────────────────────────────────────┐
│ 应用进程                                                              │
│   android.bluetooth.le.BluetoothLeScanner / BluetoothGatt            │
│   android.bluetooth.BluetoothAdapter                                 │
│   (framework/java/android/bluetooth/, 92 个类, com.android.btservices)│
└───────────────────────────────┬──────────────────────────────────────┘
                                │ Binder: IBluetoothGatt / IBluetooth
┌───────────────────────────────▼──────────────────────────────────────┐
│ system_server                                                        │
│   BluetoothManagerService  ← dumpsys bluetooth_manager 落点           │
│   BluetoothServiceBinder (IBluetoothManager.Stub)                    │
│   service/src/com/android/server/bluetooth/                          │
└───────────────────────────────┬──────────────────────────────────────┘
                                │ Binder: IBluetooth → AdapterBinder
┌───────────────────────────────▼──────────────────────────────────────┐
│ 蓝牙 APEX 进程 (com.android.btservices)                               │
│   AdapterService (ProfileService 容器)                                │
│   GattService ──┬── ScanManager      (BluetoothScanManager 线程)      │
│                 ├── AdvertiseManager                                  │
│                 └── ClientMap (clientIf ↔ connId ↔ address)           │
│   android/app/src/com/android/bluetooth/                              │
└───────────────────────────────┬──────────────────────────────────────┘
                                │ JNI (btgatt_interface_t)
        ┌───────────────────────┴───────────────────────┐
        │ .scanner / .advertiser                        │ .client / .server
┌───────▼──────────────────────────┐   ┌────────────────▼───────────────┐
│ Gabeldorsche (GD)                │   │ legacy Fluoride                │
│  system/gd/hci/                  │   │  system/btif/  (bt_jni_thread) │
│   LeScanningManager              │   │   btif_gatt_client.cc          │
│   LeAdvertisingManager           │   │  system/bta/gatt/ (bt_main)    │
│  system/gd/acl_manager/          │   │   bta_gattc_act.cc             │
│   LeAclConnection                │   │  system/stack/gatt/            │
│   (LE Connection Update 校验)     │   │   gatt_api.cc / gatt_main.cc   │
│  system/main/shim/ (胶水)         │   │   att_protocol.cc              │
└───────┬──────────────────────────┘   └────────────────┬───────────────┘
        │                                                │
┌───────▼────────────────────────────────────────────────▼──────────────┐
│ HAL 边界：只传 HCI 包，无语义                                          │
│   hardware/interfaces/bluetooth/aidl/.../IBluetoothHci (AIDL)         │
│   也兼容 1.0 / 1.1 HIDL（hci_hal_android_hidl.cc 双栈）                │
│   system/gd/hal/hci_hal.h  HciHal / HciHalCallbacks                   │
└───────────────────────────────┬──────────────────────────────────────┘
                                │ HCI (UART / SDIO / virtio)
                       ┌────────▼────────┐
                       │ controller 固件  │  ← 不在本树
                       └─────────────────┘
```

### 4.2 关键数据结构

`ScanClient`（`android/app/src/com/android/bluetooth/le_scan/ScanClient.java`）是扫描请求的服务侧载体：`scannerId` + `settings` + `filters` + **`associatedDevices`（[`ScanClient.java:49`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/le_scan/ScanClient.java#L49)）** + 一串权限布尔（`hasLocationPermission` / `hasNetworkSettingsPermission` / `hasDisavowedLocation` 等）。把权限**在 startScan 时就快照进对象**，而不是每次回调再查，是为了避免回调时的 IPC 开销与 TOCTOU。

`ClientMap` 维护 (clientIf, connId, address) 三元组的双向映射，`GattService` 里所有「address → connId」的翻译都靠它（`connIdByAddress`、`addressByConnId`、`getByConnId`）。`clientIf` 是 App 注册时拿的，`connId` 是链路建立后才有的——这两个 ID 的生命周期不同，是 GATT 排障时最常见的混淆点。

`AssociationInfo`（`framework/java/android/companion/AssociationInfo.java`）是 CDM 的核心数据类：id / userId / packageName / macAddress / displayName / deviceProfile / selfManaged / notifyOnDeviceNearby / revoked / pending / 时间戳。`getDeviceMacAddressAsString()`（[`AssociationInfo.java:170`](../../../../../AOSP/aosp/frameworks/base/core/java/android/companion/AssociationInfo.java#L170)）和 `isNotifyOnDeviceNearby()`（[`AssociationInfo.java:223`](../../../../../AOSP/aosp/frameworks/base/core/java/android/companion/AssociationInfo.java#L223)）是下游最常调的两个。

### 4.3 线程模型

| 线程 | 归属 | 干什么 |
| --- | --- | --- |
| 应用主线程 | App | `ScanCallback` / `BluetoothGattCallback` 的最终回调点（[`BluetoothLeScanner.java:560`](../../../../../AOSP/aosp/packages/modules/Bluetooth/framework/java/android/bluetooth/le/BluetoothLeScanner.java#L560) 显式 post） |
| binder 线程池 | system_server | `BluetoothManagerService` 的开关类调用 |
| `BluetoothScanManager` | APEX 进程 | `ScanManager.ClientHandler` 串行处理 `MSG_START_BLE_SCAN` 等（[`GattService.java:363`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/gatt/GattService.java#L363) 创建，[`ScanManager.java:194`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/le_scan/ScanManager.java#L194) 绑 looper） |
| `bt_jni_thread` | native | btif 层，`do_in_jni_thread`（[`btif_jni_task.cc:103`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/btif/src/btif_jni_task.cc#L103)）；JNI 回调也从这里出 |
| `bt_main`（btu/btm 消息循环） | native | BTA 状态机、`gatt_act_connect` |
| GD module handler | native | `LeScanningManager` / `LeAdvertisingManager` 的所有 `CallOn` 都投到这里 |
| HAL 回调线程 | HAL 进程 | HCI event 入口，经 `HciHalCallbacks::hciEventReceived` |

两个死锁点本文已记录：`GattService.onSearchCompleted` 起新线程读 DB（[`GattService.java:2486`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/gatt/GattService.java#L2486) 起新 Thread，`:2484-2485` 注释明说防 jni_workqueue 死锁）；`GattService.dump` 系列在持锁时不做 IPC。

## 5. 排查手段

必答问题 10。

**`dumpsys bluetooth_manager`** —— 入口 `BluetoothManagerService.dump`（[`BluetoothManagerService.java:2447`](../../../../../AOSP/aosp/packages/modules/Bluetooth/service/src/com/android/server/bluetooth/BluetoothManagerService.java#L2447)），第一行固定打 `"Bluetooth Status"`（[`BluetoothManagerService.java:2454`](../../../../../AOSP/aosp/packages/modules/Bluetooth/service/src/com/android/server/bluetooth/BluetoothManagerService.java#L2454)），之后是 enable 状态、持久化状态、各 profile 连接、最近的 enable/disable 记录。加 `--proto` 走 protobuf（[`BluetoothManagerService.java:2448`](../../../../../AOSP/aosp/packages/modules/Bluetooth/service/src/com/android/server/bluetooth/BluetoothManagerService.java#L2448) 分支）。更细的栈内状态要 `dumpsys bluetooth_manager --print` 转到 `AdapterService.dump`（[`AdapterService.java:7519`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/btservice/AdapterService.java#L7519)），它会依次打 `mAdapterProperties` / `mAdapterStateMachine` / 每个 profile 的 `dump`，最后 `mNativeInterface.dump(fd, args)` 进 native；GATT 的细节在 `GattService.dump`（[`GattService.java:5118`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/gatt/GattService.java#L5118)，打 scanner/client 注册表）与 GD 的 `Gd Dumpsys`（[`system/gd/shim/dumpsys.cc:43`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/gd/shim/dumpsys.cc#L43) 的标题常量）。

**btsnoop** —— 抓的是 HAL 边界的 HCI 包，是唯一能看到「host 到底发了什么命令、controller 回了什么」的手段。默认路径 `/data/misc/bluetooth/logs/btsnoop_hci.log`（[`system/gd/os/android/parameter_provider.cc:61`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/gd/os/android/parameter_provider.cc#L61)），filtered 版本加 `.filtered` 后缀（[`snoop_logger.cc:323-328`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/gd/hal/snoop_logger.cc#L323-L328)），轮转出的上一个文件加 `.last`（[`snoop_logger.cc:330`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/gd/hal/snoop_logger.cc#L330)）。开关是系统属性 `persist.bluetooth.btsnooplogmode`（[`snoop_logger.cc:437`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/gd/hal/snoop_logger.cc#L437)），单文件包数上限 `persist.bluetooth.btsnoopsize`（[`snoop_logger.cc:435`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/gd/hal/snoop_logger.cc#L435)）。Wireshark 可直接解，过滤 `btle` 看广播、`btatt` 看 GATT 事务。

**logcat TAG** —— 全部以 `BtGatt.` 为前缀（[`GattServiceConfig.java:26`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/gatt/GattServiceConfig.java#L26) 的 `TAG_PREFIX`）：

| TAG | 覆盖 |
| --- | --- |
| `BtGatt.GattService` | 连接/发现/读写入口，含 connId 与权限判定 |
| `BtGatt.ScanManager` | 扫描参数换算、模式升级/降级、挂起与恢复 |
| `BtGatt.AdvertiseManager` | 广播实例生命周期 |
| `BluetoothAdapterService` | 适配器状态机（注意这个**不带** `BtGatt.` 前缀，[`AdapterService.java:184`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/btservice/AdapterService.java#L184)） |
| `CDM_AssociationRequestsProcessor` | CDM 建关联的每一步（[`AssociationRequestsProcessor.java:110`](../../../../../AOSP/aosp/frameworks/base/services/companion/java/com/android/server/companion/AssociationRequestsProcessor.java#L110)） |

常用组合：`adb shell setprop persist.bluetooth.btsnooplogmode full` + `adb logcat -s BtGatt.GattService BtGatt.ScanManager BluetoothAdapterService`。注意 `DBG` 常量是 `Build.TYPE.equals("userdebug") || equals("eng")`（[`GattServiceConfig.java:25`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/gatt/GattServiceConfig.java#L25)），**user 版上大量日志根本不会打**，这是「同一个问题在测试机上复现不了」的常见原因。

三个高频误判：扫描没结果先确认位置权限（`hasScanResultPermission`，不是蓝牙权限）；GATT 连不上看 `isDirect`（autoConnect 的 30s 超时 vs 后台连接要求已知地址）；MTU 上不去先看是不是第二个 App 在请求（3.8 的「只能换一次」）。

## 6. 与其他流程的衔接

### 6.1 H-FLOW04-TO-CONN（in，来自 FLOW-04 Binder）

FLOW-04 交付的是「跨进程调用能力」这个前提。在 BLE 链路上的具体落点有三个 binder 契约：`IBluetooth`（[`android/app/aidl/android/bluetooth/IBluetooth.aidl:309`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/aidl/android/bluetooth/IBluetooth.aidl#L309) 的 `getBluetoothGatt`）负责把 GATT 服务的 binder 交给应用；`IBluetoothGatt`（`android/app/aidl/android/bluetooth/IBluetoothGatt.aidl`）承载扫描/GATT 全部操作；`ICompanionDeviceManager` 承载配对。框架侧的获取点是 `BluetoothAdapter.getBluetoothGatt`（[`BluetoothAdapter.java:4339`](../../../../../AOSP/aosp/packages/modules/Bluetooth/framework/java/android/bluetooth/BluetoothAdapter.java#L4339)），它内部 `mService.getBluetoothGatt(recv)` 用一个 `SynchronousResultReceiver` 把 oneway 调用变成同步等待——这正是 FLOW-04 里讲的同步化模式在蓝牙模块的复用。服务名注册在 [`BluetoothService.kt:50`](../../../../../AOSP/aosp/packages/modules/Bluetooth/service/src/com/android/server/bluetooth/BluetoothService.kt#L50)（`publishBinderService(BluetoothAdapter.BLUETOOTH_MANAGER_SERVICE)`，常量值 `"bluetooth_manager"` 见 [`BluetoothAdapter.java:820`](../../../../../AOSP/aosp/packages/modules/Bluetooth/framework/java/android/bluetooth/BluetoothAdapter.java#L820)）。

衔接的**边界条件**：FLOW-04 只管「能调到」，本文从「调到了之后 GattService 怎么处理」开始。所以本文第 3 节所有 `file:line` 都在 `IBluetoothGatt.Stub` 的实现侧（[`GattService.java:3207`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/gatt/GattService.java#L3207) 起），不重复 binder 驱动层的路径。

### 6.2 H-CONN-PAIRING（out，交给 CONN-THREAD）

本文交出去的是「BLE 侧已完成发现 + 配对 + 身份登记」这个状态，具体是：CDM 里存在一条 `AssociationInfo`，`macAddress` 非空、`selfManaged` 为 false（或 true 但 App 自己维护标识）、已落盘到 `companion_device_manager.xml`；同时该 App 已拿到电池白名单/后台数据能力，且扫描结果对这台设备有位置权限豁免。

**必须诚实标注的断层**：Thread 凭据经 BLE 传输这一段，本树看不到。`packages/modules/Connectivity/thread` 全目录 grep `Bluetooth` 零命中；`packages/modules/ThreadNetwork` 只剩 `README.md`，内容是一句 `"This project has been moved to packages/modules/Connectivity/thread"`（外加 40KB 的 apex 签名/密钥文件）。也就是说 AOSP 里 Thread 模块**不包含任何 BLE 代码**，凭据下发要么在 Matter/GMS（闭源）里，要么在厂商配网 App 里。因此 `H-CONN-PAIRING` 是一个**架构边界**而非代码调用点，CONN-THREAD 那边应把它理解为「输入前提」而不是「可追的上游函数」。

这一点对整条智能家居链路的影响值得强调：BLE 到 Thread 的交接是 AOSP 开源部分的**终点**，再往上是 Matter 生态。所以如果目标是理解「手机怎么把一台智能灯加入网络」，AOSP 能解释到「连上设备并在 GATT 上收发字节」，剩下的入网协议语义必须去 Matter 规范或厂商代码里找。

### 6.3 与 12/13 的分工

Thread 入网（Commissioner/Joiner 状态机、Mesh 路由、Border Router）在 `12-thread-openthread.md`；UWB 测距（Ranging 会话、FiRa）在 `13-uwb-ranging.md`。本文只覆盖 BLE 这一段，以及它作为「连接基础」对下游的交付物。三者共享 `H-FLOW04-TO-CONN` 这个入口前提，但只有本文往 `H-CONN-PAIRING` 输出。

## 7. 锚点表

| 符号 | 文件:行号 | 作用 |
| --- | --- | --- |
| `BluetoothLeScanner` | [`packages/modules/Bluetooth/framework/java/android/bluetooth/le/BluetoothLeScanner.java:61`](../../../../../AOSP/aosp/packages/modules/Bluetooth/framework/java/android/bluetooth/le/BluetoothLeScanner.java#L61) | BLE 扫描的应用 API 类 |
| `BluetoothLeScanner.startScan` | [`packages/modules/Bluetooth/framework/java/android/bluetooth/le/BluetoothLeScanner.java:243`](../../../../../AOSP/aosp/packages/modules/Bluetooth/framework/java/android/bluetooth/le/BluetoothLeScanner.java#L243) | 扫描总入口（私有实现，4 个公开重载都收敛到此） |
| `BleScanCallbackWrapper` | [`packages/modules/Bluetooth/framework/java/android/bluetooth/le/BluetoothLeScanner.java:399`](../../../../../AOSP/aosp/packages/modules/Bluetooth/framework/java/android/bluetooth/le/BluetoothLeScanner.java#L399) | IScannerCallback.Stub 实现，承载 scannerId 状态机 |
| `startRegistration` | [`packages/modules/Bluetooth/framework/java/android/bluetooth/le/BluetoothLeScanner.java:429`](../../../../../AOSP/aosp/packages/modules/Bluetooth/framework/java/android/bluetooth/le/BluetoothLeScanner.java#L429) | 注册 + 2 秒超时等待 |
| `onScannerRegistered` | [`packages/modules/Bluetooth/framework/java/android/bluetooth/le/BluetoothLeScanner.java:500`](../../../../../AOSP/aosp/packages/modules/Bluetooth/framework/java/android/bluetooth/le/BluetoothLeScanner.java#L500) | 拿到 scannerId 后立刻 startScan |
| `onScanResult` | [`packages/modules/Bluetooth/framework/java/android/bluetooth/le/BluetoothLeScanner.java:543`](../../../../../AOSP/aosp/packages/modules/Bluetooth/framework/java/android/bluetooth/le/BluetoothLeScanner.java#L543) | 结果转主线程 Handler 再回调 App |
| `BluetoothGatt` | [`packages/modules/Bluetooth/framework/java/android/bluetooth/BluetoothGatt.java:60`](../../../../../AOSP/aosp/packages/modules/Bluetooth/framework/java/android/bluetooth/BluetoothGatt.java#L60) | GATT 客户端 API 类 |
| `BluetoothGatt.connect` | [`packages/modules/Bluetooth/framework/java/android/bluetooth/BluetoothGatt.java:1253`](../../../../../AOSP/aosp/packages/modules/Bluetooth/framework/java/android/bluetooth/BluetoothGatt.java#L1253) | autoConnect 取反成 isDirect 传给 service |
| `BluetoothGatt.discoverServices` | [`packages/modules/Bluetooth/framework/java/android/bluetooth/BluetoothGatt.java:1355`](../../../../../AOSP/aosp/packages/modules/Bluetooth/framework/java/android/bluetooth/BluetoothGatt.java#L1355) | 服务发现入口，先清空 mServices |
| `onSearchComplete` | [`packages/modules/Bluetooth/framework/java/android/bluetooth/BluetoothGatt.java:421`](../../../../../AOSP/aosp/packages/modules/Bluetooth/framework/java/android/bluetooth/BluetoothGatt.java#L421) | 重建 included service 引用后回调 onServicesDiscovered |
| `requestConnectionPriority` | [`packages/modules/Bluetooth/framework/java/android/bluetooth/BluetoothGatt.java:2117`](../../../../../AOSP/aosp/packages/modules/Bluetooth/framework/java/android/bluetooth/BluetoothGatt.java#L2117) | 连接参数策略入口（只传枚举） |
| `getBluetoothGatt` | [`packages/modules/Bluetooth/framework/java/android/bluetooth/BluetoothAdapter.java:4339`](../../../../../AOSP/aosp/packages/modules/Bluetooth/framework/java/android/bluetooth/BluetoothAdapter.java#L4339) | **H-FLOW04-TO-CONN 的落点**，取 IBluetoothGatt binder |
| `startAdvertisingSet` | [`packages/modules/Bluetooth/framework/java/android/bluetooth/le/BluetoothLeAdvertiser.java:494`](../../../../../AOSP/aosp/packages/modules/Bluetooth/framework/java/android/bluetooth/le/BluetoothLeAdvertiser.java#L494) | 广播入口，framework 层做字节数/PHY 预校验 |
| `GattService` | [`packages/modules/Bluetooth/android/app/src/com/android/bluetooth/gatt/GattService.java:126`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/gatt/GattService.java#L126) | 扫描与 GATT 的服务侧总实现 |
| `registerScanner` | [`packages/modules/Bluetooth/android/app/src/com/android/bluetooth/gatt/GattService.java:3207`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/gatt/GattService.java#L3207) | 扫描注册，含限流判定 |
| `isScanningTooFrequently` | [`packages/modules/Bluetooth/android/app/src/com/android/bluetooth/gatt/GattService.java:3223`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/gatt/GattService.java#L3223) | 5 次/30s 配额检查点 |
| `startScan` | [`packages/modules/Bluetooth/android/app/src/com/android/bluetooth/gatt/GattService.java:3275`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/gatt/GattService.java#L3275) | 扫描启动，快照权限与关联设备列表 |
| `getAssociatedDevices` | [`packages/modules/Bluetooth/android/app/src/com/android/bluetooth/gatt/GattService.java:3249`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/gatt/GattService.java#L3249) | 反查 CDM 关联表，取本包名下设备 MAC |
| `hasScanResultPermission` | [`packages/modules/Bluetooth/android/app/src/com/android/bluetooth/gatt/GattService.java:2175`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/gatt/GattService.java#L2175) | 扫描结果的位置权限判定 |
| `onScanResultInternal` | [`packages/modules/Bluetooth/android/app/src/com/android/bluetooth/gatt/GattService.java:1986`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/gatt/GattService.java#L1986) | 结果过滤总入口（身份地址/denylist/权限/filter） |
| `clientConnect` | [`packages/modules/Bluetooth/android/app/src/com/android/bluetooth/gatt/GattService.java:3735`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/gatt/GattService.java#L3735) | GATT 建链服务侧入口 |
| `discoverServices` | [`packages/modules/Bluetooth/android/app/src/com/android/bluetooth/gatt/GattService.java:3869`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/gatt/GattService.java#L3869) | address→connId 翻译后发 search_service |
| `onSearchCompleted` | [`packages/modules/Bluetooth/android/app/src/com/android/bluetooth/gatt/GattService.java:2478`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/gatt/GattService.java#L2478) | 起新线程读 DB，防 jni_workqueue 死锁 |
| `onGetGattDb` | [`packages/modules/Bluetooth/android/app/src/com/android/bluetooth/gatt/GattService.java:2499`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/gatt/GattService.java#L2499) | 把扁平 GattDbElement 转成服务树 |
| `connectionParameterUpdate` | [`packages/modules/Bluetooth/android/app/src/com/android/bluetooth/gatt/GattService.java:4168`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/gatt/GattService.java#L4168) | 枚举→数值，查 CompanionManager 表，timeout 硬编码 500 |
| `getGattConnParameters` | [`packages/modules/Bluetooth/android/app/src/com/android/bluetooth/btservice/CompanionManager.java:365`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/btservice/CompanionManager.java#L365) | 按 companion 类型选三套参数表之一 |
| `startScan` | [`packages/modules/Bluetooth/android/app/src/com/android/bluetooth/le_scan/ScanManager.java:290`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/le_scan/ScanManager.java#L290) | 投 MSG_START_BLE_SCAN 到 ClientHandler |
| `configureRegularScanParams` | [`packages/modules/Bluetooth/android/app/src/com/android/bluetooth/le_scan/ScanManager.java:1072`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/le_scan/ScanManager.java#L1072) | 选最激进模式 + 毫秒转 0.625ms 单位 |
| `millsToUnit` | [`packages/modules/Bluetooth/android/app/src/com/android/bluetooth/Utils.java:992`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/Utils.java#L992) | 毫秒 → HCI scan unit 换算 |
| `gattClientScanNative` | [`packages/modules/Bluetooth/android/app/jni/com_android_bluetooth_gatt.cpp:1347`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/jni/com_android_bluetooth_gatt.cpp#L1347) | JNI 扫描使能，转 scanner->Scan |
| `gattSetScanParametersNative` | [`packages/modules/Bluetooth/android/app/jni/com_android_bluetooth_gatt.cpp:1542`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/jni/com_android_bluetooth_gatt.cpp#L1542) | JNI 配参，scan_type 硬编码 0x01 active |
| `OnScanResult` | [`packages/modules/Bluetooth/android/app/jni/com_android_bluetooth_gatt.cpp:1004`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/jni/com_android_bluetooth_gatt.cpp#L1004) | Gd→Java 的扫描结果桥，original_address 被置零 |
| `gattClientSearchServiceNative` | [`packages/modules/Bluetooth/android/app/jni/com_android_bluetooth_gatt.cpp:1408`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/jni/com_android_bluetooth_gatt.cpp#L1408) | search_all 对应传 nullptr UUID |
| `register_scanner` | [`packages/modules/Bluetooth/system/gd/hci/le_scanning_manager.cc:1746`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/gd/hci/le_scanning_manager.cc#L1746) | Gd 侧分配 scannerId |
| `scan(bool start)` | [`packages/modules/Bluetooth/system/gd/hci/le_scanning_manager.cc:576`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/gd/hci/le_scanning_manager.cc#L576) | configure_scan + start_scan 组合 |
| `configure_scan` | [`packages/modules/Bluetooth/system/gd/hci/le_scanning_manager.cc:497`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/gd/hci/le_scanning_manager.cc#L497) | 先 stop 再配参（HCI 规范要求） |
| `start_scan` | [`packages/modules/Bluetooth/system/gd/hci/le_scanning_manager.cc:592`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/gd/hci/le_scanning_manager.cc#L592) | 按 api_type 三分支发 Scan Enable |
| `kMaxAppNum` | [`packages/modules/Bluetooth/system/gd/hci/le_scanning_manager.h:40`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/gd/hci/le_scanning_manager.h#L40) | 扫描器硬上限 32 |
| `get_ble_scanner_instance` | [`packages/modules/Bluetooth/system/main/shim/le_scanning_manager.cc:859`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/main/shim/le_scanning_manager.cc#L859) | legacy→Gd 的扫描胶水单例 |
| `btif_gatt_get_interface` | [`packages/modules/Bluetooth/system/btif/src/btif_gatt.cc:95`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/btif/src/btif_gatt.cc#L95) | **两栈分界点**：scanner/advertiser 换成 Gd |
| `btif_gattc_open_impl` | [`packages/modules/Bluetooth/system/btif/src/btif_gatt_client.cc:277`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/btif/src/btif_gatt_client.cc#L277) | GATT 建链进 legacy 栈的入口 |
| `BTA_GATTC_Open` | [`packages/modules/Bluetooth/system/bta/gatt/bta_gattc_api.cc:144`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/bta/gatt/bta_gattc_api.cc#L144) | 构造 API_OPEN_EVT 投 bt_main |
| `bta_gattc_process_api_open` | [`packages/modules/Bluetooth/system/bta/gatt/bta_gattc_act.cc:265`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/bta/gatt/bta_gattc_act.cc#L265) | 已连则复用 conn_id，否则分直连/后台 |
| `GATT_Connect` | [`packages/modules/Bluetooth/system/stack/gatt/gatt_api.cc:1404`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/stack/gatt/gatt_api.cc#L1404) | opportunistic 直接返回；后台连接要求已知地址 |
| `gatt_act_connect` | [`packages/modules/Bluetooth/system/stack/gatt/gatt_main.cc:422`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/stack/gatt/gatt_main.cc#L422) | 分配 TCB（上限 7）并发建链 |
| `GATTC_ConfigureMTU` | [`packages/modules/Bluetooth/system/stack/gatt/gatt_api.cc:690`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/stack/gatt/gatt_api.cc#L690) | MTU 交换，实际请求用 local mtu 而非用户值 |
| `GATTC_Read` | [`packages/modules/Bluetooth/system/stack/gatt/gatt_api.cc:941`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/stack/gatt/gatt_api.cc#L941) | 特征值读 |
| `GATTC_Write` | [`packages/modules/Bluetooth/system/stack/gatt/gatt_api.cc:1049`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/stack/gatt/gatt_api.cc#L1049) | 特征值写 |
| `attp_send_cl_msg` | [`packages/modules/Bluetooth/system/stack/gatt/att_protocol.cc:571`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/stack/gatt/att_protocol.cc#L571) | ATT PDU 发包点 |
| `GATT_MAX_MTU_SIZE` | [`packages/modules/Bluetooth/system/stack/include/gatt_api.h:305`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/stack/include/gatt_api.h#L305) | MTU 上限 517（下限 23 在 :310） |
| `GATT_MAX_APPS` | [`packages/modules/Bluetooth/system/internal_include/bt_target.h:423`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/internal_include/bt_target.h#L423) | gatt_if 上限 32 |
| `GATT_MAX_PHY_CHANNEL` | [`packages/modules/Bluetooth/system/internal_include/bt_target.h:432`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/internal_include/bt_target.h#L432) | TCB 上限 7 |
| `LeConnectionUpdate` | [`packages/modules/Bluetooth/system/gd/hci/acl_manager/le_acl_connection.cc:215`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/gd/hci/acl_manager/le_acl_connection.cc#L215) | 连接参数下发前先校验 |
| `check_connection_parameters` | [`packages/modules/Bluetooth/system/gd/hci/acl_manager/le_acl_connection.cc:262`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/gd/hci/acl_manager/le_acl_connection.cc#L262) | 范围 + 规范约束校验，不满足直接 false |
| `HciHal` | [`packages/modules/Bluetooth/system/gd/hal/hci_hal.h:64`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/gd/hal/hci_hal.h#L64) | HAL 抽象基类，镜像 HIDL/AIDL 接口 |
| `IBluetoothHci` | [`hardware/interfaces/bluetooth/aidl/android/hardware/bluetooth/IBluetoothHci.aidl:30`](../../../../../AOSP/aosp/hardware/interfaces/bluetooth/aidl/android/hardware/bluetooth/IBluetoothHci.aidl#L30) | HAL 契约：只传 HCI 包 + 收发回调 |
| `ExtendedCreateAdvertiser` | [`packages/modules/Bluetooth/system/gd/hci/le_advertising_manager.cc:1858`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/gd/hci/le_advertising_manager.cc#L1858) | 广播实例创建入口 |
| `start_advertising` | [`packages/modules/Bluetooth/system/gd/hci/le_advertising_manager.cc:516`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/gd/hci/le_advertising_manager.cc#L516) | 广播命令真正下发处 |
| `CompanionDeviceManager` | [`frameworks/base/core/java/android/companion/CompanionDeviceManager.java:98`](../../../../../AOSP/aosp/frameworks/base/core/java/android/companion/CompanionDeviceManager.java#L98) | 配对框架的应用 API 类 |
| `associate` | [`frameworks/base/core/java/android/companion/CompanionDeviceManager.java:431`](../../../../../AOSP/aosp/frameworks/base/core/java/android/companion/CompanionDeviceManager.java#L431) | 配对入口（Handler 重载），收 REQUEST_COMPANION_PROFILE_* 权限 |
| `Callback.onAssociationPending` | [`frameworks/base/core/java/android/companion/CompanionDeviceManager.java:357`](../../../../../AOSP/aosp/frameworks/base/core/java/android/companion/CompanionDeviceManager.java#L357) | 把确认 UI 的 IntentSender 交回 App |
| `Callback.onAssociationCreated` | [`frameworks/base/core/java/android/companion/CompanionDeviceManager.java:366`](../../../../../AOSP/aosp/frameworks/base/core/java/android/companion/CompanionDeviceManager.java#L366) | 关联建立的最终回调 |
| `processNewAssociationRequest` | [`frameworks/base/services/companion/java/com/android/server/companion/AssociationRequestsProcessor.java:152`](../../../../../AOSP/aosp/frameworks/base/services/companion/java/com/android/server/companion/AssociationRequestsProcessor.java#L152) | 校验权限 → 决定免 UI 还是弹 UI |
| `createAssociationAndNotifyApplication` | [`frameworks/base/services/companion/java/com/android/server/companion/AssociationRequestsProcessor.java:276`](../../../../../AOSP/aosp/frameworks/base/services/companion/java/com/android/server/companion/AssociationRequestsProcessor.java#L276) | 建关联并回调 |
| `maybeGrantRoleAndStoreAssociation` | [`frameworks/base/services/companion/java/com/android/server/companion/AssociationRequestsProcessor.java:312`](../../../../../AOSP/aosp/frameworks/base/services/companion/java/com/android/server/companion/AssociationRequestsProcessor.java#L312) | 先授 deviceProfile 对应 Role，再落库 |
| `updateSpecialAccessPermissionForAssociatedPackage` | [`frameworks/base/services/companion/java/com/android/server/companion/CompanionDeviceManagerService.java:1383`](../../../../../AOSP/aosp/frameworks/base/services/companion/java/com/android/server/companion/CompanionDeviceManagerService.java#L1383) | 关联后权限授予入口 |
| `updateSpecialAccessPermissionAsSystem` | [`frameworks/base/services/companion/java/com/android/server/companion/CompanionDeviceManagerService.java:1390`](../../../../../AOSP/aosp/frameworks/base/services/companion/java/com/android/server/companion/CompanionDeviceManagerService.java#L1390) | 电池白名单 / 后台计量 / 免自动回收三件事 |
| `isNotifyOnDeviceNearby` | [`frameworks/base/core/java/android/companion/AssociationInfo.java:223`](../../../../../AOSP/aosp/frameworks/base/core/java/android/companion/AssociationInfo.java#L223) | 决定该关联是否参与 presence 扫描（默认 false） |
| `BleCompanionDeviceScanner.startScan` | [`frameworks/base/services/companion/java/com/android/server/companion/presence/BleCompanionDeviceScanner.java:168`](../../../../../AOSP/aosp/frameworks/base/services/companion/java/com/android/server/companion/presence/BleCompanionDeviceScanner.java#L168) | **CDM↔BLE 的衔接点**：按关联 MAC 建 ScanFilter 列表 |
| `SCAN_SETTINGS` | [`frameworks/base/services/companion/java/com/android/server/companion/presence/BleCompanionDeviceScanner.java:399`](../../../../../AOSP/aosp/frameworks/base/services/companion/java/com/android/server/companion/presence/BleCompanionDeviceScanner.java#L399) | FIRST_MATCH + MATCH_LOST + LOW_POWER 的边沿型扫描 |
| `notifyDeviceFound` | [`frameworks/base/services/companion/java/com/android/server/companion/presence/BleCompanionDeviceScanner.java:254`](../../../../../AOSP/aosp/frameworks/base/services/companion/java/com/android/server/companion/presence/BleCompanionDeviceScanner.java#L254) | MAC 反查关联，逐条回调 onBleCompanionDeviceFound |
| `onDeviceAppeared` | [`frameworks/base/services/companion/java/com/android/server/companion/presence/CompanionDevicePresenceMonitor.java:413`](../../../../../AOSP/aosp/frameworks/base/services/companion/java/com/android/server/companion/presence/CompanionDevicePresenceMonitor.java#L413) | presence 事件转 associationId |
| `onDeviceAppeared` | [`frameworks/base/services/companion/java/com/android/server/companion/CompanionDeviceServiceConnector.java:104`](../../../../../AOSP/aosp/frameworks/base/services/companion/java/com/android/server/companion/CompanionDeviceServiceConnector.java#L104) | 绑定 App 的 CompanionDeviceService 并回调 |
| `onDeviceAppeared` | [`frameworks/base/core/java/android/companion/CompanionDeviceService.java:257`](../../../../../AOSP/aosp/frameworks/base/core/java/android/companion/CompanionDeviceService.java#L257) | **H-CONN-PAIRING 的下游入口**（本文 exit_anchor） |
| `persistStateForUser` | [`frameworks/base/services/companion/java/com/android/server/companion/PersistentDataStore.java:317`](../../../../../AOSP/aosp/frameworks/base/services/companion/java/com/android/server/companion/PersistentDataStore.java#L317) | 关联信息落盘 |
| `getStorageFileForUser` | [`frameworks/base/services/companion/java/com/android/server/companion/PersistentDataStore.java:402`](../../../../../AOSP/aosp/frameworks/base/services/companion/java/com/android/server/companion/PersistentDataStore.java#L402) | 定位 companion_device_manager.xml |
| `REQUEST_COMPANION_RUN_IN_BACKGROUND` | [`frameworks/base/core/res/AndroidManifest.xml:4110`](../../../../../AOSP/aosp/frameworks/base/core/res/AndroidManifest.xml#L4110) | protectionLevel=normal，安装即得，授予时机由 CDM 控 |
| `dump` | [`packages/modules/Bluetooth/service/src/com/android/server/bluetooth/BluetoothManagerService.java:2447`](../../../../../AOSP/aosp/packages/modules/Bluetooth/service/src/com/android/server/bluetooth/BluetoothManagerService.java#L2447) | dumpsys bluetooth_manager 入口 |
| `Bluetooth Status` | [`packages/modules/Bluetooth/service/src/com/android/server/bluetooth/BluetoothManagerService.java:2454`](../../../../../AOSP/aosp/packages/modules/Bluetooth/service/src/com/android/server/bluetooth/BluetoothManagerService.java#L2454) | dumpsys 首行标题，便于 grep |
| `dump` | [`packages/modules/Bluetooth/android/app/src/com/android/bluetooth/btservice/AdapterService.java:7519`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/btservice/AdapterService.java#L7519) | --print 分支落到这里，最后进 native dump |
| `dump` | [`packages/modules/Bluetooth/android/app/src/com/android/bluetooth/gatt/GattService.java:5118`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/gatt/GattService.java#L5118) | GATT 侧注册表 dump |
| `btsnoop_hci.log` | [`packages/modules/Bluetooth/system/gd/os/android/parameter_provider.cc:61`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/gd/os/android/parameter_provider.cc#L61) | btsnoop 默认路径 `/data/misc/bluetooth/logs/` |
| `kBtSnoopLogModeProperty` | [`packages/modules/Bluetooth/system/gd/hal/snoop_logger.cc:437`](../../../../../AOSP/aosp/packages/modules/Bluetooth/system/gd/hal/snoop_logger.cc#L437) | `persist.bluetooth.btsnooplogmode` 开关 |
| `TAG_PREFIX` | [`packages/modules/Bluetooth/android/app/src/com/android/bluetooth/gatt/GattServiceConfig.java:26`](../../../../../AOSP/aosp/packages/modules/Bluetooth/android/app/src/com/android/bluetooth/gatt/GattServiceConfig.java#L26) | `BtGatt.` 前缀，所有 GATT/扫描 TAG 的根 |
