---
doc_id: FLOW-04
title: 应用包管理与安装
owner: flow-bundle
status: done
confidence: high
source_root: /home/edwin/SourceCode/openharmony
source_rev: manifest f61cde98
scope_in:
  - "foundation/bundlemanager/bundle_framework：BundleMgrService 的 SA 生命周期（静态注册、OnStart、Init、BmsStartEvent、RegisterService → AddSystemAbility）"
  - "foundation/bundlemanager/bundle_framework：安装 IPC 入口（BundleMgrHost/IBundleInstaller 代理、BundleInstallerHost 权限校验、StreamInstaller、BundleInstaller::Install）"
  - "foundation/bundlemanager/bundle_framework：BaseBundleInstaller 的安装主链（PrepareInstallPackages、CheckMultipleHapsSignInfo、ParseHapFiles、InnerProcessBundleInstall、ProcessBundleInstallStatus、CreateBundleAndDataDir、ExtractModule、MarkInstallFinish、RollBack、NotifyBundleStatus）"
  - "foundation/bundlemanager/bundle_framework：BundleDataMgr / BundleDataStorageRdb / RdbDataManager 的落盘与 % /data 目录布局，installd 的文件操作边界（ExtractHapModuleFiles、CreateBundleDataDir）"
  - "衔接：base/security/appverify 的 HapVerify（仅入口）与 base/security/access_token 的 CheckHapSignInfo / InitHapToken / Initialize（只给 handoff）"
  - "衔接：foundation/ability/ability_runtime 在 StartAbilityInner 前经 BMS 查 AbilityInfo 的路径（只给 handoff）"
scope_out:
  - "单个 App 的业务代码与其 Ability/Extension 实现"
  - "hap 打包格式的完整规范（工具在 developtools/packing_tool，属 FLOW-01 地图范围）"
  - "lite 版 bundle（lite 形态不在本树范围内）"
  - "appverify 内部签名校验算法、HUKS、TEE 细节（归 FLOW-09）"
  - "安装后 Ability 启动与生命周期（归 FLOW-05）"
entry_anchor: "OnStart @ foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_mgr_service.cpp:92"
exit_anchor: "Install @ foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_installer.cpp:102"
handoff:
  - peer: FLOW-05
    direction: out
    anchor_id: "H-BUNDLE-TO-ABILITY"
    from: "OnStart @ foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_mgr_service.cpp:92"
    to: "StartAbilityInner @ foundation/ability/ability_runtime/services/abilitymgr/src/ability_manager_service.cpp:1552"
  - peer: FLOW-09
    direction: out
    anchor_id: "H-TOKEN-TO-ALL"
    from: "BundlePermissionMgr::InitHapToken @ foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_permission_mgr.cpp:848"
    to: "Initialize @ base/security/access_token/services/accesstokenmanager/main/cpp/src/service/accesstoken_manager_service.cpp:2319"
unverifiable:
  - "运行期实际走 SPM ON 还是 SPM OFF：BundleSpmManager::IsEnabled() 读参数 persist.bms.spm.enable，源码默认 true（bundle_spm_manager.cpp:148）；本机无 out/ 与设备，参数真值未验证，因此验签路径两分支都给出。"
  - "合并后的 /system/profile/foundation.json 与 /system/profile/installs.json 由构建期 sa_profile_merge 生成（build/ohos/sa_profile/sa_profile_merge.py）；本机无 out/，无法验证产品镜像中 401/511 与依赖 3503 的最终合并形态，只能以源 profile（sa_profile/401.json、sa_profile/511.json）为准。"
  - "预置应用清单来源 /system/etc/app/install_list.json 等依赖产品配置；productdefine/common 已 checkout（2026-12-18），但其中未见 install_list.json 直接定义，且本机无 out/ 构建产物，install_list.json 的实例内容仍未验证，只确认读取逻辑与默认根 /system（bundle_mgr_service_event_handler.cpp:1208）。"
  - "安装后实际数据库行内容、文件属主/权限/标签需在设备上读取 bmsdb.db 与 /data/app 才能验证；本文的路径与表结构来自源码常量与建表语句。"
  - "samgr 对 401 的按需加载在目标产品上是否由产品配置触发属于 FLOW-02 范围，本文只确认 BMS 侧注册/发布代码与进程配置。"
open_questions:
  - "BMS 在 OnStart 里写的是 AddSystemAbilityListener(ABILITY_MANAGER_SERVICE_ID)，而 bundle_mgr_service.cpp:50 把该常量本地定义为 501；samgr 的 system_ability_definition.h 里 501 是 APP_MGR_SERVICE_ID、ABILITY_MGR_SERVICE_ID 是 180（:40、:59）。因此这里监听 501 是笔误还是有意监听 AppMgr，源码意图无法判定。"
  - "OnStart 只做 Init 并启动脱离线程跑 BmsStartEvent，AddSystemAbility(401) 要到 AfterBmsStart 才执行（bundle_mgr_service_event_handler.cpp:434）；OnStart 返回时 BMS 尚未对 samgr 可见。bms.register.ready / bms.main.bundles.ready 这些 bootevent 的外部等待方不在 BMS 源码内，无法确认启动时序的上界。"
  - "安装成功后数据库提交点（MarkInstallFinish）先 Commit AT 会话再写 BMS DB，若写 DB 失败会 UndoCommittedSpmIdentity；这两步不是跨进程事务，只在单侧失败时各自回滚。源码注释已说明这是有意的 agreed ordering，但极端崩溃窗口（Commit 成功、DB 写入前掉电）的恢复依赖 AT 侧 SESSION/DB 状态，未在本机验证。"
  - "安装中多进程并发（多个 InstallTask）通过 BundleDataMgr::GetBundleMutex 串行同一 bundleName（bundle_installer.cpp 的调用处与 bundle_data_mgr.cpp:10335），线程池大小默认 std::thread::hardware_concurrency()（bundle_installer_manager.h:162）；真实调度顺序只能运行时观察。"
  - "字段与表：bmsdb.db 中除 installed_bundle 外还可见 bms_param、preinstalled_bundle、app_provision_info、install_patch_bundle、shortcut_info、install_exception_mgr 等表（bundle_service_constants.h:262-269 及各 *_rdb.cpp），本文未逐一展开每张表的读写者；与安装直接相关的是 installed_bundle 与 app_provision_info。"
---

# FLOW-04 应用包管理与安装

## 1. 一句话总览

BMS 进程（`foundation`）里的 [BundleMgrService::OnStart](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_mgr_service.cpp#L92) 只是 SA 启动回调：它把宿主、安装器、数据管理器和事件处理器建好，真正的 `AddSystemAbility(401)` 在异步线程跑完 [BmsStartEvent](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_mgr_service_event_handler.cpp#L311) 后的 [AfterBmsStart](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_mgr_service_event_handler.cpp#L412) 中由 [RegisterService](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_mgr_service.cpp#L598) 完成；调用方安装 HAP 时，从 ArkTS/JS/ANI 的 `install()` 进到 [BundleInstallerProxy::StreamInstall](../../../openharmony/foundation/bundlemanager/bundle_framework/interfaces/inner_api/appexecfwk_core/src/bundlemgr/bundle_installer_proxy.cpp#L452) 把文件流拷到 BMS 安全目录，再由 [BundleStreamInstallerHostImpl::Install](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_stream_installer_host_impl.cpp#L618) 落到 [BundleInstaller::Install](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_installer.cpp#L102) → [InstallBundle](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp#L433) → [ProcessBundleInstall](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp#L2118) 的主链；主链依次做包准备、验签（AccessToken SPM 会话 → appverify，或回退到 appverify 直接验）、HAP 解析、条件检查、token/uid 与目录分配、解包到 installd、最终在 [MarkInstallFinish](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp#L11294) 提交 AT 会话并写入 RDB，最后发公共事件和 `OnFinished`。整条链跨 **ets/ts（应用进程）→ cpp（应用进程 NAPI/ANI）→ cpp（BMS foundation 进程）→ cpp（installd SA 511 / accesstoken_service SA 3503）**，appverify 是 BMS 与 AT 进程内的库而不是独立进程。

## 2. 时序图

```mermaid
sequenceDiagram
    autonumber
    participant Samgr as samgr (cpp)
    participant BMS as BundleMgrService (cpp, SA 401, foundation 进程)
    participant Evt as BMSEventHandler (cpp, BMS 内)
    participant App as 调用方 (ets/ts, 应用进程)
    participant Ani as AniInstall/ExecuteInstall (cpp, 应用进程)
    participant Proxy as BundleInstallerProxy (cpp, 应用进程)
    participant Stream as BundleStreamInstallerHostImpl (cpp, BMS 内)
    participant Inst as BundleInstaller/BaseBundleInstaller (cpp, BMS 内)
    participant ATM as AccessTokenManagerService (cpp, SA 3503)
    participant AV as appverify HapVerify (cpp 库)
    participant Installd as InstalldService/InstalldHostImpl (cpp, SA 511)
    participant Data as BundleDataMgr/BundleDataStorageRdb (cpp, BMS 内)

    Samgr->>BMS: SystemAbility::Start -> OnStart()
    BMS->>BMS: Init() -> CreateBmsServiceDir/InitBundleMgrHost/InitBundleInstaller/InitBundleDataMgr
    BMS->>Evt: InitBundleEventHandler() 启动 detached 线程 -> BmsStartEvent()
    BMS-->>Samgr: OnStart 返回（此刻 401 尚未 AddSystemAbility）
    Evt->>Data: LoadInstallInfosFromDb()（bmsdb.db）或重装预置包
    Evt->>BMS: AfterBmsStart() -> RegisterService()
    BMS->>Samgr: SystemAbilityHelper::AddSystemAbility(401, host_)
    App->>Ani: @ohos.bundle.installer install(hapFilePaths, installParam)
    Ani->>Proxy: ExecuteInstall -> IBundleInstaller::StreamInstall()
    Proxy->>BMS: IPC 401 CreateStreamInstaller / WriteHapFileToStream
    BMS->>Stream: BundleInstallerHost::CreateStreamInstaller -> BundleStreamInstallerHostImpl::Init
    BMS-->>Proxy: 返回 IBundleStreamInstaller
    Proxy->>Stream: IBundleStreamInstaller::Install()（IPC）
    Stream->>Stream: InstallApp()（CheckMultipleHapsSignInfo / DecompressToFile）
    Stream->>Inst: installer->Install(pathVec, installParam, receiver)（IPC 401 INSTALL_MULTIPLE_HAPS）
    Inst->>BMS: BundleInstallerHost::Install(filePaths) 权限校验 -> BundleInstallerManager::CreateInstallTask
    Inst->>Inst: BundleInstaller::Install -> BaseBundleInstaller::InstallBundle -> ProcessBundleInstall
    Inst->>Inst: PrepareInstallPackages -> CopyHapsToSecurityDir
    Inst->>BMS: CheckMultipleHapsSignInfo -> BundleSpmManager::CheckSignAndInitSession
    BMS->>ATM: AccessTokenKit::CheckHapSignInfo()（IPC 3503）
    ATM->>ATM: InstallSessionManager::CheckHapSignInfo -> HapSignVerifyManager::CheckHapsSignInfo
    ATM->>AV: AppVerifyAdapter::VerifyHap -> VerifyOrParseHapPermission
    ATM-->>BMS: HapVerifyResult + sessionId
    Inst->>Inst: ParseHapFiles -> BundleInstallChecker::ParseHapFiles -> BundleParser::Parse
    Inst->>Inst: CheckInstallPermission / CheckDependency / CheckHapHashParams
    Inst->>Inst: InnerProcessBundleInstall -> ProcessBundleInstallStatus
    Inst->>BMS: BundleSpmManager::InitToken
    BMS->>ATM: AccessTokenKit::InitHapToken（IPC 3503）
    Inst->>Installd: InstalldClient::CreateBundleDataDir / ExtractHapModuleFiles（IPC 511）
    Inst->>Data: MarkInstallFinish -> SaveInnerBundleInfo -> SaveStorageBundleInfo
    Inst->>ATM: BundleSpmManager::Commit -> FinishHapInstall
    Inst-->>App: statusReceiver->OnFinished 与 CommonEvent PACKAGE_ADDED
```

## 3. 分阶段正文

### 3.1 BMS 的 SA 生命周期与回调入口

**做什么**

`BundleMgrService` 继承 `SystemAbility`，其静态注册变量在加载 `libbms.z.so` 时调用 [SystemAbility::MakeAndRegisterAbility](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_mgr_service.cpp#L59)，把单例对象交给 safwk 的 `LocalAbilityManager`；构造时以 [SystemAbility(BUNDLE_MGR_SERVICE_SYS_ABILITY_ID, true)](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_mgr_service.cpp#L61) 指定 SA 401 且 run-on-create。SA 真正被 samgr 启动时，safwk 的 `SystemAbility::Start()` 调 [OnStart](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_mgr_service.cpp#L92)；OnStart 只做两件事：调用 [Init()](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_mgr_service.cpp#L128)（建 BMS 服务目录、初始化 BmsParam、BundleMgrHostImpl、BundleInstallerHost、BundleDataMgr、用户/校验/扩展资源管理器，并启动 `BMSEventHandler` 的异步启动流程），然后注册 3 个 `AddSystemAbilityListener`（COMMON_EVENT 3299、EL5 filekey、一个本地命名为 ABILITY_MANAGER_SERVICE_ID 的 501）。随后异步线程执行 [BmsStartEvent](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_mgr_service_event_handler.cpp#L311)：加载 DB 或重装预置包、恢复 token、创建应用安装目录，最后在 [AfterBmsStart](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_mgr_service_event_handler.cpp#L412) 末尾调 [RegisterService](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_mgr_service.cpp#L598) 才做 `AddSystemAbility(401, host_)`。所以 `OnStart` 本身不是向 samgr 暴露 BMS 的时刻。

**关键锚点**

- 静态注册：[bundle_mgr_service.cpp:59](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_mgr_service.cpp#L59)
- OnStart：[bundle_mgr_service.cpp:92](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_mgr_service.cpp#L92)
- Init：[bundle_mgr_service.cpp:128](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_mgr_service.cpp#L128)
- 服务目录：[CreateBmsServiceDir](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_mgr_service.cpp#L365)
- 异步启动事件：[BmsStartEvent](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_mgr_service_event_handler.cpp#L311)
- 最终注册：[RegisterService](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_mgr_service.cpp#L598)；`AddSystemAbility` 的包装见 [system_ability_helper.cpp:44](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/system_ability_helper.cpp#L44)
- SA 401/511 源 profile：[401.json:2](../../../openharmony/foundation/bundlemanager/bundle_framework/sa_profile/401.json#L2)（`process` = `foundation`，`run-on-create` = true）、[401.json:5](../../../openharmony/foundation/bundlemanager/bundle_framework/sa_profile/401.json#L5)（name 401）、[511.json:2](../../../openharmony/foundation/bundlemanager/bundle_framework/sa_profile/511.json#L2)（`process` = `installs`）；进程配置在 `safwk/etc/profile/foundation.cfg`（`start foundation` / `sa_main /system/profile/foundation.json`）与 `services/bundlemgr/installs.cfg`（`ondemand` = true）。

**为什么这么设计**

`OnStart` 必须快速返回，否则 samgr 的启动链会被 BMS 的 DB 加载和预置包扫描（可能几十秒）阻塞；把重活放进 detached 线程并保留 XCollie 超时监控（`InitBundleEventHandler` 里 270 秒）符合 SA 框架「声明式注册、异步就绪」的模式。把 `AddSystemAbility` 放在扫描完成之后，可避免在 `bundleInfos_` 未就绪时被 launcher/appspawn 查询到半成品。源 profile 的 `depend: [3503]` 表达 BMS 依赖 AccessToken（安装/启动都需要 token）。

**常见误解**

- 「OnStart 里调了 Init，所以 OnStart 返回时 BMS 已经可以被客户端通过 samgr 拿到」——不成立；`AddSystemAbility(401)` 在 `AfterBmsStart` 的 `RegisterService` 里，且运行在不同线程。客户端要等 `bootevent.bms.*.ready` 或做重试。
- 「OnStart 里 `AddSystemAbilityListener` 就是 BMS 的注册」——那是监听别人（common event/filekey/AppMgr 501），不是把 401 注册给 samgr。
- 「BMS 在 `installs` 进程」——401 的 `process` 是 `foundation`；`installs` 是另一个 SA 511（installd）的进程名。进程名来自源 profile，实际 `/system/profile/*.json` 合并产物本机未生成。

### 3.2 安装 IPC 入口与调用方权限

**做什么**

应用侧的 ArkTS 入口是 [@ohos.bundle.installer.ets:58](../../../openharmony/foundation/bundlemanager/bundle_framework/interfaces/kits/ani/bundle_installer/ets/@ohos.bundle.installer.ets#L58) 的 `install`，经 ANI 桥（`installNative` → [AniInstall](../../../openharmony/foundation/bundlemanager/bundle_framework/interfaces/kits/ani/bundle_installer/ani_bundle_installer.cpp#L218)）转到 [ExecuteInstall](../../../openharmony/foundation/bundlemanager/bundle_framework/interfaces/kits/ani/bundle_installer/ani_bundle_installer.cpp#L99)；它通过 `CommonFunc::GetBundleInstaller()` 取得 `IBundleInstaller` 代理，调用 [BundleInstallerProxy::StreamInstall](../../../openharmony/foundation/bundlemanager/bundle_framework/interfaces/inner_api/appexecfwk_core/src/bundlemgr/bundle_installer_proxy.cpp#L452)（JS 侧的 `interfaces/kits/js/installer/installer.cpp:757` 同样走 StreamInstall）。代理先在客户端做路径合法性检查，再 `CreateStreamInstaller` 在 BMS 建临时目录和流安装对象，逐个 `WriteHapFileToStream` 把 HAP 写入 BMS 安全目录，最后调用 [`IBundleStreamInstaller::Install`](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_stream_installer_host_impl.cpp#L618)。BMS 端对应的 IPC 分发是 [BundleInstallerHost::OnRemoteRequest](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_installer_host.cpp#L80)；流安装完成后在 `BundleStreamInstallerHostImpl::Install` 里 `GetBundleInstaller()->Install(pathVec, installParam, receiver)` 走 path-vector 的安装 IPC。BMS 做第一层权限校验：流式安装在 [BundleInstallerHost::CreateStreamInstaller](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_installer_host.cpp#L1018)（`VerifyCreateStreamInstallerPermission`）里调 [IsPermissionValid](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_installer_host.cpp#L1068) 把各权限的 `VerifyCallingPermissionForAll` 结果写入 `InstallParam` 的若干 `PermissionStatus` 字段；随后真正发起安装的 [BundleInstallerHost::Install](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_installer_host.cpp#L494) 再做 [VerifyInstallPermission](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_installer_host.cpp#L537)（`IsSystemApp` 或 CLI/sdk 版本，且持有 `INSTALL_BUNDLE`/企业/内部测试/开发者/DEBUG 等权限之一）； [BundleInstallerManager::CreateInstallTask](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_installer_manager.cpp#L67) 创建任务，在线程池里最终调用 [BundleInstaller::Install](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_installer.cpp#L102)。

**关键锚点**

- ets 入口：[install（@ohos.bundle.installer.ets:58）](../../../openharmony/foundation/bundlemanager/bundle_framework/interfaces/kits/ani/bundle_installer/ets/@ohos.bundle.installer.ets#L58)
- ANI 入口：[AniInstall](../../../openharmony/foundation/bundlemanager/bundle_framework/interfaces/kits/ani/bundle_installer/ani_bundle_installer.cpp#L218)、[ExecuteInstall](../../../openharmony/foundation/bundlemanager/bundle_framework/interfaces/kits/ani/bundle_installer/ani_bundle_installer.cpp#L99)
- 客户端代理：[StreamInstall](../../../openharmony/foundation/bundlemanager/bundle_framework/interfaces/inner_api/appexecfwk_core/src/bundlemgr/bundle_installer_proxy.cpp#L452)
- BMS 分发与鉴权：[OnRemoteRequest](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_installer_host.cpp#L80)、[CreateStreamInstaller](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_installer_host.cpp#L1018)（内调 [IsPermissionValid](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_installer_host.cpp#L1068)）、[VerifyInstallPermission](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_installer_host.cpp#L537)
- 权限查询实现：[BundlePermissionMgr::VerifyCallingPermissionForAll](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_permission_mgr.cpp#L320)（内部调用 `AccessTokenKit::VerifyAccessToken(IPCSkeleton::GetCallingTokenID(), perm)`）
- 流安装 host：[BundleStreamInstallerHostImpl::Install](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_stream_installer_host_impl.cpp#L618)，以及它调用的 [BundleInstaller::Install](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_installer.cpp#L102)
- 任务调度：[CreateInstallTask](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_installer_manager.cpp#L67)；`CreateInstaller` 把调用方的 UID/TokenID 写入 installer（manager.cpp:319-326）
- 鉴权上下文：客户端先经 `BundleMgrHostImpl::GetBundleInstaller`（[bundle_mgr_host_impl.cpp:4099](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_mgr_host_impl.cpp#L4099)）获取代理；`GetBundleInstaller` 本身也要求 system API 或 `ALLOW_USE_BM` 权限（同文件 4103-4113）。

**为什么这么设计**

- 文件流式写入（`CreateStreamInstaller` → `CreateStream` → `WriteHapFileToStream`）避免调用方把任意路径直接交给 BMS 读，安装包在 BMS 自己控制的 `/data/service/el1/public/bms/bundle_manager_service/stream_install/...` 临时目录生成，后续 `CopyHapsToSecurityDir` 会再拷到 `security_stream_install`（见 [bundle_util.cpp:1301](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_util.cpp#L1301)）。这保证安装检查/验签/解析读的是 BMS 拥有权限的文件，不会被调用方临时替换路径。
- 权限在 IPC 入口检查一次并编码成 `InstallParam` 的位（而不是在深层到处重新取调用者），这样异步线程池执行时调用身份已经丢失、无法再 `IPCSkeleton::GetCallingTokenID()`，权限结论可以随任务传递；安装器内部因此是「看位 + 看 HAP provision 类型」的自由函数。
- `IsSystemApp()` 和 `VerifyCallingPermissionForAll` 都基于 AccessToken/AccessTokenKit；BMS 自身不实现权限定义，只做校验（[BundlePermissionMgr::IsSystemApp](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_permission_mgr.cpp#L529) 先看 full token 是否系统应用，再看 token 类型）。

**常见误解**

- 「安装权限只在 BundleInstallerHost 检查一次就够了」——不，后续 [CheckInstallPermission](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp#L8099) 还会按 HAP 的 distributionType（ENTERPRISE/INTERNALTESTING/DEBUG/APP_GALLERY 等）与权限位交叉检查；权限位为 `HAVE_PERMISSION_STATUS` 不代表任何 HAP 都能装。
- 「`BundleInstallerManager` 的 Install 是直接调用 IPC」——不，它只负责把 `BundleInstaller` 任务放进线程池；`BundleInstaller::Install` 是 BMS 进程内的对象方法，不是 IPC 代理。
- 「ets 的 `install` 会直接调 `BundleInstaller::Install(bundlePath)`（path 版本）」——在标准 ANI/JS 路径里它先走 `StreamInstall`，最终触发的是 `BundleInstallerHost::Install(std::vector<...>)`；path 版 `Install(string)` 由 `BundleInstallerManager::CreateInstallTask(string)` 触发（IPC INSTALL 消息/测试等）。

### 3.3 安装包准备与安全目录拷贝

**做什么**

进入 [InstallBundle（vector 版）](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp#L433) 后，`InstallBundle` 先调 `ProcessBundleInstall`；其中最先做的是 [PrepareInstallPackages](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp#L9873)：解析/规范化路径（`ParseHapPaths`、`BundleUtil::CheckFilePath`）、统计安装包体积、准备共享库 HSP 和压缩预置包；随后 [CopyHapsToSecurityDir](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp#L9908) 在 `withCopyHaps` 为 true 时把每个 HAP 拷进 BMS 安全目录（目的地由 `BundleUtil::CopyFileToSecurityDir` 生成，落在 `.../security_stream_install/<临时子目录>/...`）。流安装处已经在 `BundleStreamInstallerHostImpl::InstallApp`（[bundle_stream_installer_host_impl.cpp:545](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_stream_installer_host_impl.cpp#L545)）中对流内容做过一次 `CheckMultipleHapsSignInfo` 和（对 `.app` 归档的）`DecompressToFile`；主安装链仍会对安全目录里的包完整再走一遍安装前检查。**注意 `.hap` 的 zip 内容此时还没有展开**，展开发生在后面的 `ExtractModule`/installd。

**关键锚点**

- 包准备：[PrepareInstallPackages](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp#L9873)
- 安全目录拷贝：[CopyHapsToSecurityDir](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp#L9908)、[BundleUtil::CopyFileToSecurityDir](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_util.cpp#L1301)
- 调用的入口：[ProcessBundleInstall](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp#L2118)（其中 2130 调 PrepareInstallPackages、2144 调 CopyHapsToSecurityDir）

**为什么这么设计**

- 流安装和路径安装复用同一段包准备逻辑：调用方只需决定「文件从哪来」，BMS 后续对安全目录做统一校验，避免两套实现导致检查遗漏。
- `CopyHapsToSecurityDir` 的触发条件 `installParam.withCopyHaps` 在 IPC/IPC handler 里被硬置为 true（[bundle_installer_host.cpp:190](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_installer_host.cpp#L190)），说明这是安全边界而不是可选优化：不能让调用方指定 `/data/local/tmp` 之类可写路径作为验签/解析的源（预置/OTA 路径由系统内部另行构造，走 `isPreInstallApp` 分支）。

**常见误解**

- 「BMS 安装时直接读调用方给的 HAP 路径」——标准 IPC 路径不会；`StreamInstall` 先把内容写入 BMS 安全目录再安装。直接 path 的 `IBundleInstaller::Install(string)` 只服务于受信任的已有路径（如预置/OTA 内部调用），外部调用方应当走 StreamInstall。
- 「`PrepareInstallPackages` 就是解包」——它只做路径/空间/预置包准备，HAP 内容解压是后面 installd 的 `ExtractFiles`。

### 3.4 验签（AppVerify / AccessToken 双路径）

**做什么**

`ProcessBundleInstall` 调 [BaseBundleInstaller::CheckMultipleHapsSignInfo](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp#L6876)，它委托 `BundleSpmManager::InstallSession::CheckSignAndInitSession`（[bundle_spm_manager.cpp:211](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_spm_manager.cpp#L211)）。这里按参数 `persist.bms.spm.enable`（默认 true）分两条：

- **SPM ON（默认）**：`CheckSignAndInitSession` 构造 `BundleHapList`，调用 `AccessTokenKit::CheckHapSignInfo`（[accesstoken_kit.cpp:1334](../../../openharmony/base/security/access_token/interfaces/innerkits/accesstoken/src/accesstoken_kit.cpp#L1334)），经 IPC 到 3503 的 [AccessTokenManagerService::CheckHapSignInfo](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/service/accesstoken_manager_service.cpp#L2773) → [InstallSessionManager::CheckHapSignInfo](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/install_manager/install_session_manager.cpp#L646) → `VerifyHapList` → `HapSignVerifyManager::CheckHapsSignInfo`（[hap_sign_verify_manager.cpp:375](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/sign/hap_sign_verify_manager.cpp#L375)）→ [AppVerifyAdapter::VerifyHap](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/sign/app_verify_adapter.cpp#L27) → `Security::Verify::VerifyOrParseHapPermission`（[hap_verify.h:57](../../../openharmony/base/security/appverify/interfaces/innerkits/appverify/include/interfaces/hap_verify.h#L57)）。AT 侧建一个安装 session 并返回 `TrustedBundleInfo`，BMS 把它转成 `HapVerifyResult` 供后续使用。
- **SPM OFF 回退 / 流安装的独立检查**：走 `BundleInstallChecker::CheckMultipleHapsSignInfo`（[bundle_install_checker.cpp:260](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_install_checker.cpp#L260)），逐 HAP 调 [BundleVerifyMgr::HapVerify](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_verify_mgr.cpp#L71)；它先尝试 BMS 扩展 `BmsExtensionDataMgr::HapVerify`（[bms_extension_data_mgr.cpp:113](../../../openharmony/foundation/bundlemanager/bundle_framework/interfaces/inner_api/bundlemgr_extension/src/bms_extension_data_mgr.cpp#L113)），扩展不存在时回退到 appverify 的 [Security::Verify::HapVerify（hap_verify.h:55 声明）](../../../openharmony/base/security/appverify/interfaces/innerkits/appverify/include/interfaces/hap_verify.h#L55)，实现入口在 [hap_verify.cpp:288](../../../openharmony/base/security/appverify/interfaces/innerkits/appverify/src/interfaces/hap_verify.cpp#L288)。流安装的 `BundleStreamInstallerHostImpl::InstallApp`（[545](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_stream_installer_host_impl.cpp#L545)）就调用了这套 checker。

验签结果（`ProvisionInfo`：bundleName、appIdentifier、distributionType、validity、appServiceCapabilities 等）是后续 `ParseHapFiles`、`CheckInstallPermission`、`InnerProcessBundleInstall` 的输入。

**关键锚点**

- BMS 入口：[CheckMultipleHapsSignInfo](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp#L6876)
- SPM 会话/验签：[CheckSignAndInitSession](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_spm_manager.cpp#L211)
- AT 侧：[AccessTokenKit::CheckHapSignInfo](../../../openharmony/base/security/access_token/interfaces/innerkits/accesstoken/src/accesstoken_kit.cpp#L1334)、[AccessTokenManagerService::CheckHapSignInfo](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/service/accesstoken_manager_service.cpp#L2773)、[InstallSessionManager::CheckHapSignInfo](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/install_manager/install_session_manager.cpp#L646)、[HapSignVerifyManager::CheckHapsSignInfo](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/sign/hap_sign_verify_manager.cpp#L375)、[AppVerifyAdapter::VerifyHap](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/sign/app_verify_adapter.cpp#L27)
- appverify 入口：[Security::Verify::HapVerify（声明）](../../../openharmony/base/security/appverify/interfaces/innerkits/appverify/include/interfaces/hap_verify.h#L55)、[HapVerify（实现）](../../../openharmony/base/security/appverify/interfaces/innerkits/appverify/src/interfaces/hap_verify.cpp#L288)
- BMS 回退 checker：[BundleInstallChecker::CheckMultipleHapsSignInfo](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_install_checker.cpp#L260)、[BundleVerifyMgr::HapVerify](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_verify_mgr.cpp#L71)

**为什么这么设计**

- 验签与「安装会话」绑定：AT 侧不仅做密码学校验，还缓存可信 bundle 信息/权限策略，供后面的 `CheckPermissionInfo`、`PrepareHapIdentity`、`FinishInstall` 在同一 sessionId 下完成整套安装。这是 SPM（Security Permission Manager）把「验签 + 权限授予 + token 分配」收敛到 AccessToken 的一次架构演进；BMS 侧用 `BundleSpmManager` 门面在 SPM ON/OFF 间切换，避免 installer 调用点感知两套协议。
- 企业重签检查（enterprise resign）在 BMS 侧仍由 `CheckEnterpriseResign` 做策略门（AT 侧用真实 userId 校验本地证书目录；`skipEnterpriseResign` 仅影响 BMS 门，不改变 AT 的参数，见 bundle_install_checker.cpp:277-304 与 bundle_spm_manager.cpp 注释）。
- 旧路径直接调 appverify 的 `HapVerify` 仍保留，供 SPM OFF 和 BMS 扩展（插件化验签）使用；两者共用同一份 `HAP_VERIFY_ERR_MAP` 错误码映射（bundle_verify_mgr.cpp:45-53, 82-93）。

**常见误解**

- 「BMS 直接调 `Security::Verify::HapVerify`」——在默认 SPM ON 下不是。BMS 调 AT 的 `CheckHapSignInfo`，AT 侧才间接调 appverify；BMS 直调 `HapVerify` 只在 SPM OFF 或 BMS 扩展不存在的回退分支。
- 「验签就是只验签名」——这里还解析 provision（bundleName/appIdentifier/有效期/设备类型/权限能力），并做多 HAP 一致性（`CheckProvisionInfoIsValid`）、企业重签、调试/安装类型检查。
- 「appverify 有独立进程/ SA」——没有；它是静态库，被 BMS（回退路径）和 AccessToken 服务（SPM 路径）分别链接，在各自进程内执行。

### 3.5 解析与安装检查（provision、syscap、依赖、权限位）

**做什么**

验签通过后，`ProcessBundleInstall` 调 [BaseBundleInstaller::ParseHapFiles](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp#L6972)，进入 [BundleInstallChecker::ParseHapFiles](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_install_checker.cpp#L558)：对每个 HAP 调 [ParseBundleInfo](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_install_checker.cpp#L1103)，后者构造 `BundleParser` 并调 [BundleParser::Parse](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_parser.cpp#L206)：用 `BundleExtractor` 打开 zip，提取 `module.json`/`config.json` 并交给 `ModuleProfile`/`BundleProfile` 转成 `InnerBundleInfo`（包括模块、ability、extension、权限、distro、hapPath 等）。parser 之后还要根据 provision 做 bundleName 一致性、entry 唯一性、main element 检查、权限能力合并、crowdtest/分发类型标记等。接下来 `ProcessBundleInstall` 依次执行大量校验：`CheckSysCap`、`CheckShellInstall`、`CheckPreAppAllowHdcInstall`、`CheckInstallGrantPermission`、`CheckInstallPermission`、`CheckInstallCondition`、`CheckHapBinInstallCondition`、`CheckDependency`、`CheckHapHashParams`、`CheckOverlayInstallation`、`CheckAppLabelInfo`、`CheckMultiNativeFile`、`InstallNormalAppControl` 等（见 base_bundle_installer.cpp 2144-2436 区间）。其中 [BaseBundleInstaller::CheckInstallPermission](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp#L8099) 依据 `installParam` 的权限位与 HAP 的 `distributionType`/`ProvisionType` 判定，`isSideloadApp_` 为真时改走 `CheckDeveloperIdBundle` 分支。

**关键锚点**

- BMS 解析入口：[ParseHapFiles](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp#L6972)、[BundleInstallChecker::ParseHapFiles](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_install_checker.cpp#L558)、[ParseBundleInfo](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_install_checker.cpp#L1103)、[BundleParser::Parse](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_parser.cpp#L206)
- 权限/条件：[CheckInstallPermission](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp#L8099)、`ProcessBundleInstall` 中条件段（base_bundle_installer.cpp:2248 附近）
- 解析输入来自验签结果：`CheckMultipleHapsSignInfo` 返回的 `hapVerifyResults`（base_bundle_installer.cpp:2156/2186）
- 包内 profile 的格式解析在 `BundleProfile` / `ModuleProfile`（解析能力与 JSON key 细节不在本文展开；`bundle_extractor.cpp:65` 的 `ExtractModuleProfile` 负责取出 profile 流）

**为什么这么设计**

- 解析放在验签之后：只有 `ProvisionInfo` 可信时才能信任 HAP 自带的 `bundleName`、`appIdentifier`、`apl`、`module.json` 字段；parse 时把 provision 与包内信息比对（`CheckBundleName`）能发现包被替换/伪造的情况。
- 所有检查集中在 `ProcessBundleInstall` 的线性 `CHECK_RESULT` 序列里，错误码语义清晰、易于做安装失败定位和兼容性策略（如 DEBUG/ENTERPRISE/INTERNALTESTING 的权限差异、syscap 不匹配只记录但继续等）。这里的检查大量依赖编译宏（`BUNDLE_FRAMEWORK_FREE_INSTALL`、`WEBVIEW_ENABLE`、`X86_EMULATOR_MODE` 等），实际行为受产品配置影响。
- `InstallParam` 的权限位与 `isCallByShell` 是 IPC 层一次性算好传进来的（见 `BundleInstallerHost::IsPermissionValid` 1070-1096），解析/检查层不碰调用者身份，方便离线复用（预置/OTA 路径也能构造 `InstallParam`）。

**常见误解**

- 「`BundleParser` 会把 HAP 解压到磁盘并写 DB」——`BundleParser::Parse` 只从 zip 读 profile 流并构造内存 `InnerBundleInfo`；写文件和 DB 在 `InnerProcessBundleInstall` 之后。
- 「解析失败都以同一个错误码返回」——不同的 parse/check 有各自的 `ERR_APPEXECFWK_*`，`ParseBundleInfo` 里还会对 native so ABI 不匹配写入可读的 `resultMsg`（bundle_install_checker.cpp:1109-1117）。
- 「入口权限和 provision 权限是同一回事」——入口权限是调用方（token）是否有安装 API 权限；provision 权限是包的签名/分发类型/应用身份，会决定能否使用 GREEN/企业/DEBUG 等安装路径，二者在 `VaildInstallPermission` 与 `CheckInstallPermission` 中交叉。

### 3.6 分配 token/uid、创建目录与解包落盘

**做什么**

校验全部通过后，`ProcessBundleInstall` 调 [InnerProcessBundleInstall](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp#L1416)（新安装与更新的分支不同）：

- **新用户/新安装**：`InnerProcessBundleInstall` 对每个尚未有该用户记录的 bundle，先 `spmSession_.InitToken(oldInfo, userId_, ...)`（[bundle_spm_manager.cpp:411](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_spm_manager.cpp#L411)）或对全新 bundle 在 `ProcessBundleInstallStatus`（[base_bundle_installer.cpp:4089](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp#L4089)）里 `InitToken`。`InitToken` SPM ON 时通过 `AccessTokenKit` 的 `PrepareHapIdentity`/`UpdateToken` 申请 token 与 uid（返回 `AccessTokenIDEx`）；SPM OFF 时调用 [BundlePermissionMgr::InitHapToken](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_permission_mgr.cpp#L848) → `AccessTokenKit::InitHapToken`，IPC 到 [AccessTokenManagerService::InitHapToken](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/service/accesstoken_manager_service.cpp#L1263)（AT 侧再 `PermissionManager::InitPermissionList`、`AccessTokenInfoManager::CreateHapTokenInfo`；见 1263-1330）。
- **建目录**：`ProcessBundleInstallStatus` 先 `UpdateBundleInstallState(INSTALL_START)`，然后调 [CreateBundleAndDataDir](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp#L4936) → [CreateBundleCodeDir](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp#L4956)（代码目录 `/data/app/el1/bundle/public/<bundleName>`，由 [BUNDLE_CODE_DIR 定义](../../../openharmony/foundation/bundlemanager/bundle_framework/interfaces/inner_api/appexecfwk_base/include/bundle_constants.h#L34)）和 [CreateBundleDataDir](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp#L5067)（生成 uid/gid、写 fs config `BundleUtil::MakeFsConfig` → `/config/hmdfs/<bundleName>/debug_type`、经 [InstalldClient::CreateBundleDataDir](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/installd_client.cpp#L261) 发 IPC 到 511；installd 的 [InstalldHostImpl::CreateBundleDataDir](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/installd/installd_host_impl.cpp#L1448) 为 el1~el4 创建 `/data/app/<el>/<userId>/base/<bundleName>`，并在 el2 创建 database/log 等子目录、设置属主/ACL/SELinux）。BMS 不做文件 mkdir，权限与属主全部委托 installd（`InstalldPermissionMgr::VerifyCallingPermission` 也只允许 foundation UID 调用）。
- **解包**：`ProcessBundleInstallStatus` 接着调 [ExtractModule](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp#L5707)（处理 native libs、ArkTS/资源文件、hnp；最终调用 [ExtractModuleFiles](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp#L6796)）→ [InstalldClient::ExtractHapModuleFiles](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/installd_client.cpp#L47)（IPC 511，必要时先 `LoadSystemAbility(511)`）→ installd 的 `ExtractModuleFiles` → [InstalldOperator::ExtractFiles](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/installd/installd_operator.cpp#L917)：打开 HAP zip，提取 so/resource/ap/插件到代码目录。这里才是真正的「解包」。
- **更新**：`ProcessBundleUpdateStatus`（base_bundle_installer.cpp:4226）在已有 bundle 上做替换/合并（先写临时目录再 rename），并在 `MarkInstallFinish` 之前把 uid/token 更新到所有用户/克隆。

最终，`ProcessBundleInstall` 在 2436 行拿到 `InnerProcessBundleInstall` 的结果后，还会做 `ProcessBundleCodePath`（最终把模块 so/hap 移到真实安装路径，[base_bundle_installer.cpp:12200](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp#L12200)；内部含 `MoveSoFileToRealInstallationDir`、`FinalProcessHapAndSoForBundleUpdate`、`RenameAllTempDir`）和 `SaveHapToInstallPath`（[9132](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp#L9132) 负责把 HAP 从临时目录移入代码目录并做代码签名/加密检查）。

**关键锚点**

- 安装准备与解包：[InnerProcessBundleInstall](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp#L1416)、[ProcessBundleInstallStatus](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp#L4089)、[CreateBundleAndDataDir](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp#L4936)、[CreateBundleDataDir](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp#L5067)、[ExtractModule](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp#L5707)、[ExtractModuleFiles](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp#L6796)、[SaveHapToInstallPath](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp#L9132)、[ProcessBundleCodePath](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp#L12200)
- token/uid：[BundleSpmManager::InstallSession::InitToken](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_spm_manager.cpp#L411)、[BundlePermissionMgr::InitHapToken](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_permission_mgr.cpp#L848)、[AccessTokenManagerService::InitHapToken](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/service/accesstoken_manager_service.cpp#L1263)
- installd 边界：[InstalldClient::ExtractHapModuleFiles](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/installd_client.cpp#L47)、[InstalldClient::CreateBundleDataDir](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/installd_client.cpp#L261)、[InstalldHostImpl::CreateBundleDataDir](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/installd/installd_host_impl.cpp#L1448)、[InstalldOperator::ExtractFiles](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/installd/installd_operator.cpp#L917) 与 [InstalldService::OnStart](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/installd/installd_service.cpp#L65)（SA 511 的发布者）
- 目录常量：[BUNDLE_CODE_DIR](../../../openharmony/foundation/bundlemanager/bundle_framework/interfaces/inner_api/appexecfwk_base/include/bundle_constants.h#L34)、[BUNDLE_APP_DATA_BASE_DIR](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/include/bundle_service_constants.h#L118)（`/data/app/`）、[HAP_COPY_PATH / stream_install 常量](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/include/bundle_service_constants.h#L79)

**为什么这么设计**

- 文件系统操作全部收敛到 installd SA：BMS（foundation 进程）没有任意 chown/chmod 的需求，installd 以 `installs` 用户运行并拥有 DAC/CHOWN/FOWNER 能力（见 `installs.cfg`），BMS 只通过 `IInstalld` 接口传 `CreateDirParam`/`ExtractModuleFilesParam` 等带校验的参数。这样可以在一个受 SELinux 限制的进程内集中做路径合法性（`IsValidBundleName`、`IsValidUserId`）与 app 沙箱目录的属主设置。
- token 与 uid 在目录创建之前分配：目录属主必须等于应用 uid（`CreateBundleDataDir` 中 `newInnerBundleUserInfo.uid` 传入 `CreateDirParam`），且 fs config 的 key 以 uid 为值。SPM ON 时 uid 由 AT 权威分配，BMS 以 `PrepareHapIdentity` 返回值为准（AT uid authoritative），并在 `InitToken` 中做用户段一致性检查；SPM OFF 时由 BMS 的 `GenerateUidAndGid` 分配。
- 临时目录 + 最终 rename 的方式保证失败可回滚：`ProcessBundleCodePath` 里 `RenameAllTempDir` 特意放在最后（源码注释：rename 要放到接近最后以保证回滚），`ExtractModuleFiles` 写的是临时模块目录，避免半包进入最终路径。
- 代码目录（el1）与数据目录（el1~el4）分级：el1 是系统可读的代码/资源，el2 是用户数据，el3/el4 对应更高级别；`BUNDLE_EL` 决定循环创建哪些分区目录。

**常见误解**

- 「BMS 自己创建 /data/app/... 目录」——不，均通过 `InstalldClient` 的同步 IPC 到 SA 511；BMS 进程没有也不应拥有普通应用 uid 目录的创建权限。BMS 只做 `CreateBmsServiceDir` 建自己的 `/data/service/el1/public/bms/bundle_manager_service`（bundle_mgr_service.cpp:365），且这一步也经 InstalldClient::Mkdir。
- 「`CreateBundleCodeDir` 把 HAP 放进代码目录」——它只建目录并设置 `info.SetAppCodePath`；HAP 文件在更后面的 `SaveHapToInstallPath`/`ProcessBundleCodePath` 才移入。
- 「InitHapToken 是 BMS 本地造 token」——BMS 仅拼 `HapInfoParams`/`HapPolicyParams` 后 `AccessTokenKit::InitHapToken` 跨进程请求 SA 3503；SPM ON 下甚至不叫 `InitHapToken` 这个 API，而是 `PrepareHapIdentity`，由 AT 分配 token/uid 并加入 session 的待提交集。

### 3.7 提交数据库与注册完成

**做什么**

`ProcessBundleInstall` 的最后一步是 [MarkInstallFinish](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp#L11294)：从 tempInfo 取最终 `InnerBundleInfo`，置 `BundleStatus::ENABLED`/安装标记、清 AOT 标记，写 reconcile cache；然后 **先** [BundleSpmManager::InstallSession::Commit](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_spm_manager.cpp#L890)（SPM ON 时 `FinishHapInstall(sessionId_, true, modulePathMap)` 让 AT 持久化安装结果与 token），**后**把 BMS 记录写入存储：新安装走 `BundleDataMgr::AddInnerBundleInfo`（[bundle_data_mgr.cpp:1365](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_data_mgr.cpp#L1365)）再 [SaveInnerBundleInfo](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_data_mgr.cpp#L11091)，更新走 `UpdateInnerBundleInfo`。`SaveInnerBundleInfo` 调 `BundleDataStorageRdb::SaveStorageBundleInfo`（[bundle_data_storage_rdb.cpp:332](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_data_storage_rdb.cpp#L332)）——`InnerBundleInfo::ToString()`（[inner_bundle_info.cpp:3208](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/inner_bundle_info.cpp#L3208)）序列化成 JSON，作为 RDB 一行 `KEY=bundleName (或 dual-mode/user-isolate 前缀 key)`、`VALUE=JSON` 写入。

RDB 由 [RdbDataManager::GetRdbStoreFromNative](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/rdb/rdb_data_manager.cpp#L127) 打开：`dbPath` 默认 [BUNDLE_MANAGER_SERVICE_PATH](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/include/bundle_service_constants.h#L131)（`/data/service/el1/public/bms/bundle_manager_service`），`dbName` 为 [BUNDLE_RDB_NAME](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/include/bundle_service_constants.h#L247)（`/bmsdb.db`）；`BmsRdbConfig` 的 `dbPath` 默认在 `bms_rdb_config.h:32`，`RdbDataManager::CreateTable`（[rdb_data_manager.cpp:701](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/rdb/rdb_data_manager.cpp#L701)）执行通用的 `CREATE TABLE IF NOT EXISTS <table>(KEY TEXT NOT NULL PRIMARY KEY, VALUE TEXT NOT NULL)`；`BundleDataStorageRdb` 的构造函数（[bundle_data_storage_rdb.cpp:199](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_data_storage_rdb.cpp#L199)）把表名设为 `installed_bundle`。`MarkInstallFinish` 之后，`ProcessBundleInstall` 还会做 `ProcessOldCodePath`、`CreateDataGroupDirs`、`ProcessExtProfile`、`BundleResourceHelper::AddResourceInfoByBundleName`、UDMF 安装通知、`ProcessAOT` 等收尾。

**安装结果的数据位置（回答「数据存在哪」）**

- **安装数据库**：`/data/service/el1/public/bms/bundle_manager_service/bmsdb.db`（[`BUNDLE_MANAGER_SERVICE_PATH` + `BUNDLE_RDB_NAME`]）。核心表 `installed_bundle`（[INSTALLED_BUNDLE_TABLE](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/include/bundle_service_constants.h#L267)），两列 `KEY`、`VALUE`（`VALUE` 是 `InnerBundleInfo` 的 JSON 字符串）；同库还有 `bms_param`（[bms_param.cpp:26](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bms_param.cpp#L26) 起的 `BmsParam` 使用的表）、`preinstalled_bundle`、`app_provision_info`、`install_patch_bundle`、`shortcut_info` 等（各自 `*_rdb.cpp` 以 `BUNDLE_RDB_NAME` 打开同一文件不同表）。数据库 security level S1、`HAMode::MAIN_REPLICA`、允许自动重建（rdb_data_manager.cpp:131-140）；binlog 路径常量 `/data/service/el1/public/bms/bundle_manager_service/bmsdb.db_binlog`。
- **HAP/代码目录**：`/data/app/el1/bundle/public/<bundleName>/`（`BUNDLE_CODE_DIR`），模块文件、so、资源、hap 最终在此；安装中的模块临时目录以 `_tmp` 等后缀存在同 parent，最终重命名。
- **应用数据目录**：installd 为每个用户/el 创建 `/data/app/el1|el2|el3|el4/<userId>/base/<bundleName>`，并在 el2 下创建 `database/`、`log/` 等（installd_host_impl.cpp 1448 起的 `BUNDLE_DATA_DIR` 循环），`info` 里记录的 appDataBaseDir 形如 `/data/app/el2/<userId>/database/<bundleName>`（base_bundle_installer.cpp:5144-5146）。
- **文件系统 uid 映射/调试标记**：`BundleUtil::MakeFsConfig`（[bundle_util.cpp:748](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_util.cpp#L748)）写 `/config/hmdfs/<bundleName>/debug_type`（release/debug 标记）等配置；`HMDFS_CONFIG_PATH` 常量在 `bundle_service_constants.h:347`。
- **预置应用清单（只读来源）**：BMS 启动扫描时读 `/system/etc/app/install_list.json`、`uninstall_list.json`、`install_list_capability.json`、`app_service_fwk_install_list.json` 等（bundle_mgr_service_event_handler.cpp:140-146, 1290-1310；默认根 `/system`，见 :138），并据此重新安装或识别预置包；这些是产品配置而非安装产物。
- **reconcile cache**：`/data/service/el1/public/bms/bundle_cache/public/<bundleName>.cache`（`BUNDLE_RECONCILE_CACHE_ROOT_DIR`，bundle_service_constants.h:133 附近），供启动时校验 DB/安装目录。`foundation.cfg` 还创建 `/data/service/el1/public/database/bundle_manager_service` 并调整 bmsdb.db 权限（safwk foundation.cfg:17、:29）。

**关键锚点**

- 提交：[MarkInstallFinish](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp#L11294)、[BundleSpmManager::InstallSession::Commit](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_spm_manager.cpp#L890)
- 写 DB：[SaveInnerBundleInfo](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_data_mgr.cpp#L11091)、[AddInnerBundleInfo](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_data_mgr.cpp#L1365)、[SaveStorageBundleInfo](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_data_storage_rdb.cpp#L332)、[BundleDataStorageRdb 构造](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_data_storage_rdb.cpp#L199)、[GetRdbStoreFromNative](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/rdb/rdb_data_manager.cpp#L127)、[CreateTable](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/rdb/rdb_data_manager.cpp#L701)
- 路径/表常量：[BUNDLE_MANAGER_SERVICE_PATH](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/include/bundle_service_constants.h#L131)、[BUNDLE_RDB_NAME](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/include/bundle_service_constants.h#L247)、[BUNDLE_APP_DATA_BASE_DIR](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/include/bundle_service_constants.h#L118)、[BUNDLE_CODE_DIR](../../../openharmony/foundation/bundlemanager/bundle_framework/interfaces/inner_api/appexecfwk_base/include/bundle_constants.h#L34)
- 提交失败/回滚：`MarkInstallFinish` 内 `spmSession_.Commit` 失败返回 `ERR_APPEXECFWK_INSTALL_GRANT_REQUEST_PERMISSIONS_FAILED`；`ProcessBundleInstall` 的 `CHECK_RESULT_WITH_ROLLBACK` 调 `RollBack`（base_bundle_installer.cpp:2657）；`Commit` 之后 DB 写失败调 `UndoCommittedSpmIdentity`（base_bundle_installer.cpp:11361 起）。
- 预置清单读取：[bundle_mgr_service_event_handler.cpp:1208](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_mgr_service_event_handler.cpp#L1208)、[:1290](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_mgr_service_event_handler.cpp#L1290)

**为什么这么设计**

- 存储是 `KEY/VALUE` 的 JSON 快照而非关系型 columns：`InnerBundleInfo` 字段极多且跨版本演进，整条 JSON 存入一列让 `BundleDataMgr` 以内存 map 为主读写、升级时不必做大量 schema migration；`installed_bundle` 的 `KEY` 还承担 dual-mode（`+clone-...`）和 user-isolate（`u<userId>+name`）的记录隔离（`GetStorageKey`，bundle_data_storage_rdb.cpp:179）。
- 「先 commit AT，再写 BMS DB」是安全侧强约束（`bundle_spm_manager.cpp` 注释与 `UndoCommittedSpmIdentity`）：权限/token 是可信身份，不能让 BMS 先有记录但 AT 没有 token；失败时 BMS 侧回滚目录、AT 侧 session 析构会 `FinishHapInstall(false)`，再由 `UndoCommittedSpmIdentity` 撤销刚提交的身份。
- `bmsdb.db` 的可重建/完整性检查（integrity_check、备份恢复、`RdbRecoverManager`）保证数据库损坏时能从安装目录/预置清单恢复（bundle_mgr_service_event_handler.cpp:497 起 `LoadInstallInfosFromDb`、`IsRebuildInterrupted`），代价是启动时要做 DB 校验和可能的目录重扫。

**常见误解**

- 「安装数据主要放在 `/data/app/...` 的某配置文件」——权威安装记录在 `/data/service/el1/public/bms/bundle_manager_service/bmsdb.db` 的 `installed_bundle` 表（KV+JSON）；`/data/app` 是代码与数据目录，不含 BMS 元数据。
- 「`installed_bundle` 有 bundleName、versionCode、ability 等列」——源码里该表只有 `KEY`/`VALUE` 两列（`RdbDataManager::CreateTable` 的默认 SQL），所有字段在 `VALUE` 的 JSON 中。`app_provision_info` 是少数使用自定义建表 SQL 的表（app_provision_info_rdb.cpp:64 起）。
- 「写入 DB 的进程是 installd」——DB 由 foundation 进程内的 BMS 写；installd 只写/删 `/data/app` 下的文件系统与目录，并维护 SELinux/ACL。

### 3.8 通知、回调与失败回滚

**做什么**

`ProcessBundleInstall` 结束后，`InstallBundle`（base_bundle_installer.cpp:433）做收尾通知：`SendStartInstallNotify`（安装开始阶段，[base_bundle_installer.cpp:400](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp#L400)）在检查早期发 START_INSTALL；成功后 `NotifyBundleStatus`（[base_bundle_installer.cpp:9436](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp#L9436)）委托 [BundleCommonEventMgr::NotifyBundleStatus](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_common_event_mgr.cpp#L128)——它按 `NotifyType` 选 Action（INSTALL → `COMMON_EVENT_PACKAGE_ADDED`，UPDATE → `COMMON_EVENT_PACKAGE_CHANGED`，见同文件 105-111），回调 `NotifyBundleEventCallback`、通知状态监听者并发布 CommonEvent；同时 `SendBundleSystemEvent` 写 HiSysEvent，`BundleInstaller::Install` 在 [bundle_installer.cpp:125](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_installer.cpp#L125) 调 `statusReceiver_->OnFinished(resultCode, resultMsg)` 把结果回给调用方。若 `installParam.userId == ALL_USERID`，`BundleInstaller::Install` 对每个存在的 userId 循环安装并 `NotifyAllBundleStatus`；`InstallForAllUsers`（bundle_installer.cpp:321）对 driver/enterprise 类型应用补装到其它用户。失败时：`ProcessBundleInstall` 的 `CHECK_RESULT_WITH_ROLLBACK` 触发 `RollBack(newInfos, oldInfo)`（base_bundle_installer.cpp:2657）移除新写目录/恢复旧信息，随后 `InstallBundle` 在失败时调 `RestoreHaps` 并把 `ERR_*` 通过 `OnFinished` 返回；`BundleSpmManager::InstallSession` 析构时若尚未 Commit，会 `FinishHapInstall(sessionId_, false, {})` 回滚 AT 侧会话（bundle_spm_manager.cpp:365-377）。

**关键锚点**

- 状态通知：[NotifyBundleStatus（BaseBundleInstaller）](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp#L9436)、[NotifyBundleStatus（BundleCommonEventMgr）](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_common_event_mgr.cpp#L128)
- 开始通知：[SendStartInstallNotify](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp#L400)
- 调用方回调：[statusReceiver_->OnFinished](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_installer.cpp#L125)
- 多用户补装：[InstallForAllUsers](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_installer.cpp#L321)
- 回滚：[RollBack](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp#L2657)（另外 `RollBack(newInfos, oldInfo)` 在 `ProcessBundleInstall` 的 `CHECK_RESULT_WITH_ROLLBACK` 中调用）、AT 会话回滚在 `InstallSession` 的析构/移动赋值（bundle_spm_manager.cpp:365-377）

**为什么这么设计**

- 公共事件是安装完成对系统其他模块的广播（launcher、appspawn、资源服务等），`IStatusReceiver` 则是对一次安装调用的同步/异步结果回执；两条通道面向不同消费者。`BundleInstaller` 不直接调 launcher，而是通过 CommonEvent 解耦。
- 回滚必须在 `MarkInstallFinish` 前保持可逆：目录先写临时位置、DB 在最后写入；`MarkInstallFinish` 之后（DB 已写/AT 已提交）的失败路径不再回滚目录（源码注释「Rollback is unavailable below this line」），只做个别补偿（`UndoCommittedSpmIdentity`、删除 app_tmp 等）。

**常见误解**

- 「安装完成事件 `PACKAGE_ADDED` 一定代表 DB 已提交」——`NotifyBundleStatus` 在 `InstallBundle` 返回结果后调用，正常成功路径在 `MarkInstallFinish` 之后；但 `START_INSTALL` 通知在检查早期就发。若在事件发出前崩溃，会留下会话/临时目录，由 AT session 或启动 reconcile 处理。
- 「`OnFinished` 是 IPC 回调到应用进程的同步返回」——`OnFinished` 本身是通过 `IStatusReceiver` 反向 IPC 到调用方服务对象（`InstallerCallback`）的，`BundleInstallerProxy` 发起 `StreamInstall` 的 IPC 后等待的是 BMS 侧处理的完成（流式安装时安装任务在线程池异步执行，结果通过回调解出），不要理解为调用返回时一定已完成。

## 4. 锚点表

| # | 符号 | 位置 | 语言 | 说明 |
| --- | --- | --- | --- | --- |
| 1 | `OnStart` | [bundle_mgr_service.cpp:92](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_mgr_service.cpp#L92) | cpp | BMS 的 SA 启动回调：Init + 注册 SA 监听 |
| 2 | `Init` | [bundle_mgr_service.cpp:128](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_mgr_service.cpp#L128) | cpp | 创建目录、host、installer、dataMgr，启动 BmsStartEvent 线程 |
| 3 | `MakeAndRegisterAbility` | [bundle_mgr_service.cpp:59](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_mgr_service.cpp#L59) | cpp | 静态把 BMS 注册到 safwk 的 LocalAbilityManager |
| 4 | `RegisterService` | [bundle_mgr_service.cpp:598](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_mgr_service.cpp#L598) | cpp | 启动扫描完成后 AddSystemAbility(401) |
| 5 | `BmsStartEvent` | [bundle_mgr_service_event_handler.cpp:311](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_mgr_service_event_handler.cpp#L311) | cpp | 异步启动流程：Before/On/AfterBmsStart |
| 6 | `OnRemoteRequest` | [bundle_installer_host.cpp:80](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_installer_host.cpp#L80) | cpp | IBundleInstaller 的 IPC 消息分发 |
| 7 | `VerifyInstallPermission` | [bundle_installer_host.cpp:537](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_installer_host.cpp#L537) | cpp | Install 入口权限检查（system app/CLI + INSTALL_BUNDLE 等） |
| 8 | `CreateStreamInstaller` | [bundle_installer_host.cpp:1018](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_installer_host.cpp#L1018) | cpp | 建流安装器时鉴权并调 IsPermissionValid 填权限位 |
| 9 | `CreateInstallTask` | [bundle_installer_manager.cpp:67](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_installer_manager.cpp#L67) | cpp | 创建安装任务并投递到 InstallerThreadPool |
| 10 | `Install` | [bundle_installer.cpp:102](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_installer.cpp#L102) | cpp | BundleInstaller::Install（单 path 重载）：按用户循环 InstallBundle |
| 11 | `InstallBundle` | [base_bundle_installer.cpp:433](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp#L433) | cpp | InstallBundle（vector 重载）：调 ProcessBundleInstall 并收尾通知 |
| 12 | `ProcessBundleInstall` | [base_bundle_installer.cpp:2118](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp#L2118) | cpp | 安装主链总编排（检查→内部安装→提交→收尾） |
| 13 | `PrepareInstallPackages` | [base_bundle_installer.cpp:9873](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp#L9873) | cpp | HAP 路径校验/体积统计/HSP 准备 |
| 14 | `CopyHapsToSecurityDir` | [base_bundle_installer.cpp:9908](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp#L9908) | cpp | 把 HAP 拷入 BMS 安全目录 |
| 15 | `CheckMultipleHapsSignInfo` | [base_bundle_installer.cpp:6876](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp#L6876) | cpp | BMS 验签入口，委托 SPM 会话或 checker |
| 16 | `CheckSignAndInitSession` | [bundle_spm_manager.cpp:211](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_spm_manager.cpp#L211) | cpp | SPM 验签并建立 AT 安装会话（返回 sessionId） |
| 17 | `CheckHapSignInfo` | [accesstoken_kit.cpp:1334](../../../openharmony/base/security/access_token/interfaces/innerkits/accesstoken/src/accesstoken_kit.cpp#L1334) | cpp | AT 客户端 API：请求 3503 验签并建会话 |
| 18 | `InitToken` | [bundle_spm_manager.cpp:411](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_spm_manager.cpp#L411) | cpp | SPM 会话内申请/更新 HAP token 与 uid |
| 19 | `ParseHapFiles` | [base_bundle_installer.cpp:6972](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp#L6972) | cpp | 安装阶段解析 HAP（转成 InnerBundleInfo） |
| 20 | `ParseBundleInfo` | [bundle_install_checker.cpp:1103](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_install_checker.cpp#L1103) | cpp | 构造 BundleParser 并解析单个 HAP |
| 21 | `Parse` | [bundle_parser.cpp:206](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_parser.cpp#L206) | cpp | BundleParser::Parse：从 zip 提 profile 并转 InnerBundleInfo |
| 22 | `HapVerify` | [bundle_verify_mgr.cpp:71](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_verify_mgr.cpp#L71) | cpp | BMS 验签封装：先扩展，再回退 appverify |
| 23 | `HapVerify` | [hap_verify.h:55](../../../openharmony/base/security/appverify/interfaces/innerkits/appverify/include/interfaces/hap_verify.h#L55) | cpp | appverify 对外声明：HAP 签名/完整性校验入口 |
| 24 | `InnerProcessBundleInstall` | [base_bundle_installer.cpp:1416](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp#L1416) | cpp | 新装/更新分支的内部安装：token、目录、模块安装 |
| 25 | `ProcessBundleInstallStatus` | [base_bundle_installer.cpp:4089](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp#L4089) | cpp | 全新安装：状态、InitToken、建目录、解包 |
| 26 | `InitHapToken` | [bundle_permission_mgr.cpp:848](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_permission_mgr.cpp#L848) | cpp | BMS 侧拼 HapInfo/HapPolicy 后请求 AT 分配 token |
| 27 | `InitHapToken` | [accesstoken_manager_service.cpp:1263](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/service/accesstoken_manager_service.cpp#L1263) | cpp | AT 服务端：校验调用者权限并创建 HAP token |
| 28 | `CreateBundleAndDataDir` | [base_bundle_installer.cpp:4936](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp#L4936) | cpp | 先建代码目录再建数据目录 |
| 29 | `CreateBundleDataDir` | [base_bundle_installer.cpp:5067](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp#L5067) | cpp | 生成 uid/gid、写 fs config、经 installd 建 el1~el4 数据目录 |
| 30 | `ExtractModule` | [base_bundle_installer.cpp:5707](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp#L5707) | cpp | 安装一个模块：native/资源/ark 文件展开的总入口 |
| 31 | `ExtractModuleFiles` | [base_bundle_installer.cpp:6796](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp#L6796) | cpp | 组装 HapModuleExtractParam 并调 installd 解包 |
| 32 | `SaveHapToInstallPath` | [base_bundle_installer.cpp:9132](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp#L9132) | cpp | 把 HAP 移入正式安装目录并做代码签名/加密检查 |
| 33 | `MarkInstallFinish` | [base_bundle_installer.cpp:11294](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp#L11294) | cpp | 安装提交点：AT Commit + DB 写入 + 状态置 ENABLED |
| 34 | `Commit` | [bundle_spm_manager.cpp:890](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_spm_manager.cpp#L890) | cpp | 结束 AT 安装会话（持久化 policy/token） |
| 35 | `SaveInnerBundleInfo` | [bundle_data_mgr.cpp:11091](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_data_mgr.cpp#L11091) | cpp | 把 InnerBundleInfo 写持久化存储 |
| 36 | `SaveStorageBundleInfo` | [bundle_data_storage_rdb.cpp:332](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_data_storage_rdb.cpp#L332) | cpp | JSON 序列化后插入 RDB |
| 37 | `GetRdbStoreFromNative` | [rdb_data_manager.cpp:127](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/rdb/rdb_data_manager.cpp#L127) | cpp | 按 dbPath+dbName 打开 bmsdb.db |
| 38 | `CreateTable` | [rdb_data_manager.cpp:701](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/rdb/rdb_data_manager.cpp#L701) | cpp | 通用 KEY/VALUE 建表语句 |
| 39 | `BUNDLE_MANAGER_SERVICE_PATH` | [bundle_service_constants.h:131](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/include/bundle_service_constants.h#L131) | cpp | BMS 服务数据根目录常量 |
| 40 | `BUNDLE_RDB_NAME` | [bundle_service_constants.h:247](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/include/bundle_service_constants.h#L247) | cpp | 安装数据库文件名 `/bmsdb.db` |
| 41 | `BUNDLE_CODE_DIR` | [bundle_constants.h:34](../../../openharmony/foundation/bundlemanager/bundle_framework/interfaces/inner_api/appexecfwk_base/include/bundle_constants.h#L34) | cpp | 应用代码目录 `/data/app/el1/bundle/public` |
| 42 | `ExtractHapModuleFiles` | [installd_client.cpp:47](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/installd_client.cpp#L47) | cpp | BMS 发往 SA 511 的解包 RPC |
| 43 | `CreateBundleDataDir` | [installd_host_impl.cpp:1448](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/installd/installd_host_impl.cpp#L1448) | cpp | installd 实现：为 el1~el4 创建/设置应用数据目录 |
| 44 | `ExtractFiles` | [installd_operator.cpp:917](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/installd/installd_operator.cpp#L917) | cpp | 真正从 HAP zip 解出 so/资源/ap 文件 |
| 45 | `QueryAbilityInfo` | [bundle_mgr_host_impl.cpp:1308](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_mgr_host_impl.cpp#L1308) | cpp | BMS 401 服务端的 AbilityInfo 查询（校验调用权限） |
| 46 | `QueryAbilityInfo` | [bundle_mgr_helper.cpp:550](../../../openharmony/foundation/ability/ability_runtime/frameworks/native/appkit/ability_bundle_manager_helper/bundle_mgr_helper.cpp#L550) | cpp | AMS 的 BMS 客户端封装（通过 401 代理查询） |
| 47 | `ResolveAndCacheStartAbilityInfo` | [start_ability_utils.cpp:156](../../../openharmony/foundation/ability/ability_runtime/services/abilitymgr/src/utils/start_ability_utils.cpp#L156) | cpp | StartAbilityInner 中查询并缓存目标 AbilityInfo |
| 48 | `GetBundleManagerHelper` | [ability_util.h:187](../../../openharmony/foundation/ability/ability_runtime/services/abilitymgr/include/utils/ability_util.h#L187) | cpp | AMS 获取 BundleMgrHelper 单例 |
| 49 | `install` | [@ohos.bundle.installer.ets:58](../../../openharmony/foundation/bundlemanager/bundle_framework/interfaces/kits/ani/bundle_installer/ets/@ohos.bundle.installer.ets#L58) | ets | ArkTS 安装 API 声明 |
| 50 | `AniInstall` | [ani_bundle_installer.cpp:218](../../../openharmony/foundation/bundlemanager/bundle_framework/interfaces/kits/ani/bundle_installer/ani_bundle_installer.cpp#L218) | cpp | ANI native 安装入口，解析参数后 ExecuteInstall |
| 51 | `StreamInstall` | [bundle_installer_proxy.cpp:452](../../../openharmony/foundation/bundlemanager/bundle_framework/interfaces/inner_api/appexecfwk_core/src/bundlemgr/bundle_installer_proxy.cpp#L452) | cpp | 客户端 IBundleInstaller 代理：建流安装器、写文件、发起 Install |
| 52 | `Install` | [bundle_stream_installer_host_impl.cpp:618](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_stream_installer_host_impl.cpp#L618) | cpp | 流安装服务端：准备文件后调 installer->Install(pathVec) |
| 53 | `NotifyBundleStatus` | [base_bundle_installer.cpp:9436](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp#L9436) | cpp | BMS 封装的安装状态通知 |
| 54 | `NotifyBundleStatus` | [bundle_common_event_mgr.cpp:128](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_common_event_mgr.cpp#L128) | cpp | 发公共事件 + 回调 BundleEventCallback + 状态监听 |
| 55 | `process` | [401.json:2](../../../openharmony/foundation/bundlemanager/bundle_framework/sa_profile/401.json#L2) | json | BMS SA 401 属于 foundation 进程 |
| 56 | `process` | [511.json:2](../../../openharmony/foundation/bundlemanager/bundle_framework/sa_profile/511.json#L2) | json | installd SA 511 属于 installs 进程 |

## 5. 多语言/多进程边界说明

**语言对**

- 安装的 ArkTS 侧：[`install(hapFilePaths, installParam)`（ets）](../../../openharmony/foundation/bundlemanager/bundle_framework/interfaces/kits/ani/bundle_installer/ets/@ohos.bundle.installer.ets#L58) → `installNative` → [AniInstall（cpp）](../../../openharmony/foundation/bundlemanager/bundle_framework/interfaces/kits/ani/bundle_installer/ani_bundle_installer.cpp#L218) / [ExecuteInstall（cpp）](../../../openharmony/foundation/bundlemanager/bundle_framework/interfaces/kits/ani/bundle_installer/ani_bundle_installer.cpp#L99) → `BundleInstallerProxy::StreamInstall`（cpp）。旧的 JS NAPI 路径在 `interfaces/kits/js/installer/installer.cpp:757` 也有对应的 `StreamInstall` 调用；两条前端共享同一个 `IBundleInstaller` 后端。套件里还有 `@ohos.bundle.installerInner.ets:141` 的内部 install 封装（同走 instalNative）。
- 查询侧：`@ohos.bundle.bundleManager` 的 `bundleManager.getBundleInfoForSelf` 等由 `interfaces/kits/ani/bundle_manager/ani_bundle_manager.cpp:211` 的 native 实现，JS 侧对应 `interfaces/kits/js/bundle_manager/bundle_manager.cpp:3267` 的 `GetBundleInfoForSelf`；这些最终都走 `IBundleMgr` 代理到 SA 401。
- 本流程在 BMS 内部全部是 cpp（C++14/17 风格的 OHOS 代码）；JSON 是 HAP profile 与 RDB 值的序列化格式；配置/SA profile 是 JSON，进程配置是 `.cfg`。

**进程与 IPC 边界（标准系统镜像）**

| 角色 | 进程（来自源 profile / cfg） | 入口 | IPC 边界 |
| --- | --- | --- | --- |
| 安装调用方 | 应用进程（ets/ts 或 cpp/JS） | `@ohos.bundle.installer` / NAPI | 通过 `IBundleInstaller` 代理（safwk IPC，描述符 `IBundleInstaller`）与 BMS 通信 |
| BMS | `foundation`（`sa_main /system/profile/foundation.json`，401） | `BundleMgrService::OnStart`（在被 safwk 拉起时） | 提供 `IBundleMgr`（401）与 `IBundleInstaller`；调用 `IInstalld`（511）、`IAccessTokenManager`（3503） |
| installd | `installs`（`services/bundlemgr/installs.cfg`，511，ondemand） | `InstalldService::OnStart` | 由 BMS 的 `InstalldClient` 通过 `LoadSystemAbility(511)` 拉起后 IPC；只接受 foundation 调用 |
| AccessTokenManager | `accesstoken_service`（`accesstoken_service.json`，3503） | `AccessTokenManagerService::Initialize`（见 handoff） | BMS 通过 `AccessTokenKit` 的 `CheckHapSignInfo` / `InitHapToken` / `PrepareHapIdentity` / `FinishHapInstall` 等代理调用 |
| appverify | 无独立进程（静态库） | `HapVerify` / `VerifyOrParseHapPermission` | 在 BMS 进程（SPM OFF 回退）或 AT 进程（SPM ON）内被调用，不跨 IPC |
| samgr | `samgr` | `SystemAbilityManager` | BMS 通过 `SystemAbilityHelper::AddSystemAbility(401)` / `LoadSystemAbility(511)` 与之交互 |
| 调用方回调 | 调用方进程 | `IStatusReceiver` 的 `OnFinished` | BMS 通过反向 IPC 把安装结果回调给 `InstallerCallback` |

**边界要点**

1. **能力边界在 IPC 接口而非文件**：BMS 不直接读写 `/data/app`（除自己的 `/data/service/el1/public/bms/...` 目录），应用代码/数据目录的创建、解包、删除都发给 installd；BMS 对 token/uid 的分配与权限判断依赖 AT 的 `AccessTokenKit`（`VerifyAccessToken`）。BMS 进程中的 `BundlePermissionMgr` 只是这些 IPC 的薄封装。
2. **同步 vs 异步**：`StreamInstall` 的 IPC 先同步建流安装器并逐块写文件，`IBundleStreamInstaller::Install()` 让 BMS 触发真正的安装（BMS 侧内部线程池异步执行），结果用 `OnFinished` 回调和公共事件送出。因此「`StreamInstall` 返回 ERR_OK」只表示已完成入口和流写入、开始安装，并不等于安装成功；调用方要看 `OnFinished` / 公共事件。异常码在 `IStatusReceiver` 里返回（如 `ERR_APPEXECFWK_INSTALL_...`），注意 `StreamInstall` 自身返回 `ERR_APPEXECFWK_INSTALL_FAILED_STREAM_INSTALL` 的情形。
3. **进程内/跨进程的标志函数**：`IPCSkeleton::ResetCallingIdentity()` 的 `IN_PROCESS_CALL`（`foundation/ability/ability_runtime/services/common/include/in_process_call_wrapper.h:21`）只用于 AMS 与 BMS 同属 `foundation` 进程时的直连优化；它不改变 IPC 语义，只是让权限判断看到当前调用者身份。不要把「是否同进程」写成协议事实，需看产品的进程部署。

## 6. 跨子系统协作与设计取舍

**为什么跨这几个子仓**

- `foundation/bundlemanager/bundle_framework` 是包管理的主体：它拥有 `InnerBundleInfo`（内存模型）、`BundleDataMgr`（内存 + RDB）、`BundleInstaller/BaseBundleInstaller`（安装编排）、`BundleInstallChecker`（检查）、`BundleParser`（包解析）和 `BundlePermissionMgr`（权限查询）。
- `base/security/appverify` 负责加密学验签/完整性；`base/security/access_token` 负责 token/uid/permission 的权威与安装会话；`foundation/bundlemanager` 通过稳定头文件（`hap_verify.h`、`accesstoken_kit.h`）与它们解耦。`foundation/systemabilitymgr` 提供 SA/IPC 框架；`foundation/ability/ability_runtime` 是 BMS 的主要消费者（启动前查 AbilityInfo）。
- 安装流程跨「状态机（BundleDataMgr/DB）+ 文件系统（installd）+ 安全身份（AT）」三者：BMS 不能直接改 uid/目录属主，AT 不能直接写 BMS 文件，因此必须用 BMS 作为安装事务协调者（session/commit 顺序），这也是 `bundle_spm_manager.cpp` 里大量注释说明「agreed ordering」的原因。

**bundle_framework 为什么这么大（目录职责表）**

本机 `find | cat` 统计（2026-12-17，按 `wc` 近似行数；**测试目录占了一半以上**）：

- `.c/.cc/.cpp/.h/.hpp` 合计 **2,358 个文件 / 约 837,458 行**；其中非测试 **1,052 个 / 约 350,411 行**，测试 **1,306 个 / 约 487,047 行**（测试占约 58%）。
- `.ets/.ts` 合计 **1,393 个文件 / 约 54,143 行**；其中 `test/sceneProject` 下 **1,338 个 / 约 44,838 行**（测试 HAP 工程里的 `entry/src/main/ets` 等），`interfaces/kits` 下 **55 个 / 约 9,305 行**（公开/内部 API 的 ArkTS 声明）。
- 全仓文件总数 11,013（含图片、json、gn 等）。

| 目录 | 角色（主体/测试） | 文件（C/C++） | 行数（约） | 说明 |
| --- | --- | ---: | ---: | --- |
| `services/bundlemgr/src` + `include` | 主体 | 244 + 288 | 167,844 + 36,474 | BMS 主实现；最大的 7 个文件：bundle_data_mgr.cpp（20,759）、base_bundle_installer.cpp（12,760）、bundle_mgr_host_impl.cpp（10,196）、bundle_mgr_service_event_handler.cpp（9,769）、installd_operator.cpp（7,883）、inner_bundle_info.cpp（7,148）、installd_host_impl.cpp（6,019） |
| `services/bundlemgr/test` | 测试 | 316 | 386,477 | 最大块：`unittest`（264 文件/374,604 行，如 bms_bundle_installer_test.cpp 23,528 行）与 `mock`（52/11,873） |
| `interfaces/inner_api/appexecfwk_base` | 主体（接口/模型） | 144 | 25,475 | 常量、错误码、`InstallParam`、`InnerBundleInfo` 等公共 model |
| `interfaces/inner_api/appexecfwk_core` | 主体（IPC 接口） | 115 | 38,755 | `IBundleMgr`、`IBundleInstaller` 及其 proxy/stub（bundle_mgr_proxy.cpp 8,798、bundle_mgr_host.cpp 6,674） |
| `interfaces/kits/js` | 主体（JS/NAPI 前端） | 157 | 53,476 | NAPI 模块（bundle_manager.cpp 7,752、bundlemgr/bundle_mgr.cpp 5,797） |
| `interfaces/kits/ani` | 主体（ANI 前端 + ets 声明） | 45（+55 ets） | 18,889（+9,305） | @ohos.bundle.installer / bundleManager 的 ANI 桥与 .ets 类型声明 |
| `interfaces/kits/cj` | 主体（CJ 前端） | 17 | 4,301 | Cangjie FFI 封装 |
| `interfaces/kits/native` | 主体（NDK） | 16 | 2,473 | NDK 侧 bundle API（如 ability_resource_info） |
| `interfaces/inner_api/bundlemgr_extension` 等 | 主体（扩展） | 8+ | 约 2k | BMS extension 插件接口、graphics 等小模块 |
| `common` | 主体（公共） | 9 | 1,571 | 日志与公共工具 |
| `test` | 测试 | 967 | 90,546 | `fuzztest`（745/40,001）、`systemtest`（31/41,820）、`sceneProject`（157 C/C++/3,422 + 1338 ets/ts/44,838）、`benchmarktest`（20/4,079）、`resource`（14/1,224）；`systemtest` 里含大段系统测试代码 |
| `services/bundlemgr/spm_module_parser` | 主体（工具） | — | 小 | SPM 模块解析子库 |
| `services/test` | 测试 | 8 | 947 | 服务层单测/mock |
| `skills` / `etc` / `sa_profile` / `figures` | 非代码 | — | — | `skills` 是给 AI/开发用的开发流程文档，`etc/bms.para(.dac)` 是参数字典，`sa_profile/{401,511}.json` 是 SA 声明，`figures` 是图；不参与编译 |

结论：体量主要来自 (1) 应用包模型与完整性校验业务本身：`bundle_data_mgr` 的 20k 行 + `base_bundle_installer` 的 12k 行 + 几个 IPC 前端（bundle_mgr_host/impl、proxy 各 8-10k 行）；(2) **测试**占 58%（`services/bundlemgr/test` 的 386k 行 + 顶层 `test` 的 90k 行），不是功能代码；(3) 多语言前端（JS/CJ/ANI/ets）合计约 80k 行，是同一套 BMS 能力的不同语言绑定和 API 声明；(4) 公共接口/模型约 100k 行。`skills`、`etc`、`sa_profile` 等只有少量配置/文档，不是「代码大」的原因。

**设计取舍**

- **功能大而全 vs 单仓可维护**：BMS 把安装、卸载、更新、恢复、共享库、快修复（quick fix）、overlay、资源、权限、用户管理、克隆、驱动、AOT、包解析都放在一个 part（`bundle_framework`）里，便于安装事务内共享 `InnerBundleInfo` 和锁；代价是单文件数千到 2 万行、测试量巨大、每次编译/检查代价高。源码里的 SPM、dual-mode、user-isolate、reconcile cache 等特性还引入了大量条件分支和注释。
- **标准 vs lite**：本文只写 `foundation/bundlemanager/bundle_framework`（standard 形态）的路径；lite 版的 BMS（如 bootstrap_lite/轻量安装器）不复用这套安装会话 + installd + RDB 机制，未在本文展开。`sa_profile` 与 `installs.cfg` 的进程/权限模型、`AccessTokenManager` 的完整权限体系都是标准系统特有。
- **安装会话在 AT，目录操作在 installd**：BMS 承担协调、检查、DB，AT 与 installd 承担不可伪造的身份和文件系统；优点是职责清晰、安全边界在 IPC 接口；代价是安装链路跨 3 个进程、很多失败点，且需要 `bundle_spm_manager` 这样的兼容层兼容 SPM ON/OFF 与恢复逻辑。

## 7. 与其他流程的衔接

- **H-BUNDLE-TO-ABILITY（与 FLOW-05）**：安装提交后 `InnerBundleInfo` 保存在 BMS 内存/DB；AMS 在 `AbilityManagerService::StartAbilityInner`（[ability_manager_service.cpp:1552](../../../openharmony/foundation/ability/ability_runtime/services/abilitymgr/src/ability_manager_service.cpp#L1552)）里通过 `StartAbilityUtils::ResolveAndCacheStartAbilityInfo`（[start_ability_utils.cpp:156](../../../openharmony/foundation/ability/ability_runtime/services/abilitymgr/src/utils/start_ability_utils.cpp#L156)）→ `StartAbilityInfo::CreateStartAbilityInfo`（[start_ability_utils.cpp:258](../../../openharmony/foundation/ability/ability_runtime/services/abilitymgr/src/utils/start_ability_utils.cpp#L258)）（经 [AbilityUtil::GetBundleManagerHelper](../../../openharmony/foundation/ability/ability_runtime/services/abilitymgr/include/utils/ability_util.h#L187) 取得 helper）→ `BundleMgrHelper::QueryAbilityInfo`（[bundle_mgr_helper.cpp:550](../../../openharmony/foundation/ability/ability_runtime/frameworks/native/appkit/ability_bundle_manager_helper/bundle_mgr_helper.cpp#L550)）跨进程调 BMS 的 [BundleMgrHostImpl::QueryAbilityInfo](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_mgr_host_impl.cpp#L1308)（经 IPC 401）查 `AbilityInfo`。AMS 侧入口见 [BUNDLE_MGR_SERVICE_SYS_ABILITY_ID 定义](../../../openharmony/foundation/systemabilitymgr/samgr/interfaces/innerkits/samgr_proxy/include/system_ability_definition.h#L54)；`BundleMgrHelper::Connect` 用 `GetSystemAbility(401)` 拿代理（bundle_mgr_helper.cpp:302）。这条 handoff 表达的是「Ability 启动的解析阶段以 BMS 的安装结果（InnerBundleInfo/AbilityInfo）为真值」；BMS 的 OnStart/注册及启动扫描是这条 handoff 的前提（由 FLOW-02 的 samgr 按需加载流程先把 BMS 拉起来）。
- **H-TOKEN-TO-ALL（与 FLOW-09）**：安装时新用户/新 bundle 通过 `BundleSpmManager::InstallSession::InitToken`（SPM ON 走 `PrepareHapIdentity`）或 `BundlePermissionMgr::InitHapToken` → `AccessTokenKit::InitHapToken` → [AccessTokenManagerService::InitHapToken](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/service/accesstoken_manager_service.cpp#L1263) 获得 HAP token/uid，并写入 `InnerBundleInfo` 的 `AccessTokenIDEx`；随后 `MarkInstallFinish` 的 `Commit` 持久化到 AT。AT 服务的启动/全量初始化在 [AccessTokenManagerService::Initialize](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/service/accesstoken_manager_service.cpp#L2319)（FLOW-09 的入口），它加载已有 token/权限 DB 并做启动验签。之后应用进程被拉起时，token 成为权限校验的依据，并在 FLOW-05/03 等的 IPC 中经 `VerifyAccessToken` 被检查；BMS 安装流程只是这个 token 生命周期中的「创建/更新」一环。

> 本文按契约只引用上述两个 handoff id；BMS 与 FLOW-02（samgr 按需加载）的接口在 FLOW-02 中定义，不在本文重复。

## 8. open_questions

1. **BMS 监听 501 的常量含义**：`bundle_mgr_service.cpp:50` 把本地 `ABILITY_MANAGER_SERVICE_ID` 定义为 501，而 `system_ability_definition.h:59` 中 501 是 `APP_MGR_SERVICE_ID`、`:40` 的 `ABILITY_MGR_SERVICE_ID` 是 180；`BundleMgrService::OnAddSystemAbility` 在收到 501 时调用 `BundleResourceHelper::RegisterConfigurationObserver()`（bundle_mgr_service.cpp:651 起）。我查了 samgr 的 SA id 枚举、BMS 的引用和 ability_runtime 的 `SystemAbility(ABILITY_MGR_SERVICE_ID, true)`（ability_manager_service.cpp:484），仍未确定该常量是历史命名/笔误（本意监听 AMS 180）还是有意监听 AppMgr 501，故按源码字面描述，不下结论。
2. **OnStart 与 401 可见性的时序**：`OnStart` 返回时 401 尚未注册，`AddSystemAbility(401)` 在 `AfterBmsStart`（异步）中；我只确认了 `bms.register.ready`/`bms.main.bundles.ready` 参数写入与 `RegisterService` 的相对顺序，没找到保证「onStart 返回后、RegisterService 前」不会有人尝试 `GetSystemAbility(401)` 的全局锁；`BmsKeyEventMgr` 与 bootevent 的等待方在别的模块，无法本机验证实际启动时序。
3. **运行时 SPM 开关与验签路径**：`persist.bms.spm.enable` 的默认值为 true（bundle_spm_manager.cpp:148），但产品可能通过参数覆盖；本机无 out/ 和运行环境，不能确定目标产品实际落哪条分支（AT `CheckHapSignInfo` 还是 BMS `HapVerify`），所以两条路径都写进了 3.4。如果只关心一条，需以设备上的参数为准。
4. **`/data/app` 目录与 DB 表的运行时细节**：源码中可见 `BUNDLE_EL`（el1~el4）的循环创建、`BUNDLE_DATA_DIR` 和 `HMDFS_CONFIG_PATH`，但没有设备无法验证目标产品实际创建哪些目录、哪些目录被裁剪，以及 `installed_bundle` 之外各表（bms_param/preinstalled_bundle/app_provision_info/install_patch_bundle/shortcut_info/install_exception_mgr）的初始化/迁移细节；本文只列出源码可确认的主要表。
5. **`OnStart` 之外谁保证 BMS 先于依赖者**：`401.json` 的 `depend: [3503]` 与 `run-on-create: true` 只是源 profile；实际 `sa_main` 与 samgr 的加载顺序、`foundation.cfg` 中 `bootevent.bms.main.bundles.ready` 的等待逻辑在 FLOW-02/产品启动脚本里，本文未展开。`samgr` 的 `LoadSystemAbility` 对 401 的路径属于 FLOW-02，这里不重复推测。
6. **`BundleInstaller::Install`（path 版本）在标准 API 的覆盖面**：代码查到的生产路径大多经 `StreamInstall`（ANI/JS 前端）或预置/安装恢复直接调用 `BundleInstallerHost::Install`；`IBundleInstaller::Install(string)` 的 IPC 路径是否仍被哪些系统服务直接使用（bundle_tool 使用 StreamInstall）没有做全仓调用图；本文把它作为契约指定的入口符号描述其内部行为，不宣称它是普通应用 API 的默认路径。
