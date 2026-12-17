---
doc_id: FLOW-09
title: 安全：AccessToken、HUKS、应用签名与权限
owner: flow-security
status: done
confidence: high
source_root: /home/edwin/SourceCode/openharmony
source_rev: manifest f61cde98
scope_in:
  - "base/security/access_token：AccessTokenManagerService::Initialize 与服务启动、InitHapToken 的创建/权限校验 API、应用 token 从安装到 appspawn 的传递、VerifyAccessToken 的内核缓存与 ATM 两条路径"
  - "base/security/appverify：HapVerify 入口与 HapVerifyV2 的验签链路（signing block、PKCS7、profile、整包完整性），以及 BMS 的两种调用方式（FileVerify 直调 / SPM 经 AccessToken 会话）"
  - "base/security/huks：huks_service（SA 3510）的服务入口与密钥生成/导入/导出/删除、三段式会话 Init/Update/Finish 的关键锚点"
  - "base/accesscontrol/sandbox_manager：sandbox_manager_service 的角色（沙箱文件共享规则的持久化与下发）"
  - "权限点定义的源文件 permission_definitions.json 与名称→opcode 的构建期生成方式"
scope_out:
  - "TEE / 安全芯片内部实现与 HUKS 的 HDI 后端（HuksHdi* 的厂商实现）"
  - "设备认证、分布式 token 同步（tokensyncmanager）内部细节"
  - "每个业务权限点的清单与授权弹窗（permission dialog）流程"
  - "lite 版（base/security 下的 lite 目录、huks_lite/crypto_lite）"
entry_anchor: "Initialize @ base/security/access_token/services/accesstokenmanager/main/cpp/src/service/accesstoken_manager_service.cpp:2319"
exit_anchor: "InitHapToken @ base/security/access_token/services/accesstokenmanager/main/cpp/src/service/accesstoken_manager_service.cpp:1263"
handoff:
  - peer: FLOW-04
    direction: in
    anchor_id: "H-TOKEN-TO-ALL"
    from: "Initialize @ base/security/access_token/services/accesstokenmanager/main/cpp/src/service/accesstoken_manager_service.cpp:2319"
    to: "Install @ foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_installer.cpp:102"
  - peer: FLOW-03
    direction: out
    anchor_id: "H-TOKEN-TO-ALL"
    from: "VerifyAccessToken @ base/security/access_token/services/accesstokenmanager/main/cpp/src/service/accesstoken_manager_service.cpp:535"
    to: "SendRequest @ foundation/communication/ipc/ipc/native/src/core/framework/source/ipc_object_proxy.cpp:188"
  - peer: FLOW-05
    direction: out
    anchor_id: "H-TOKEN-TO-ALL"
    from: "InitHapToken @ base/security/access_token/services/accesstokenmanager/main/cpp/src/service/accesstoken_manager_service.cpp:1263"
    to: "AppSpawnReqMsgSetAppAccessToken @ foundation/ability/ability_runtime/services/appmgr/src/app_spawn_client.cpp:618"
unverifiable:
  - "HUKS 的 HDI 后端实现（HuksHdiGenerateKey 等）不在本 checkout 的 base/security/huks 内：服务侧只看到经 libhuks_hal 调 HksCreateHuksHdiDevice 的 passthrough 适配层（huks_access.c），厂商/驱动侧实现未定位，无法确认根密钥落在 TEE、RKC 还是软件（软实现路径只能从其源码被裁剪推断）。"
  - "内核 /dev/access_token_id 驱动实现：checkout 内只找到用户态 ioctl 协议（token_setproc/perm_setproc_c）以及 kernel/linux/common_modules/dec 下的样例头；access_token_id 驱动本体未在已 checkout 的 kernel/linux 目录中找到，权限位图内核侧的结构与校验逻辑无法验证。"
  - "huks_service 与 accesstoken_service、sandbox_manager_service 的 .cfg/.rc 哪个真正生效：标准系统 init 解析 .cfg（FLOW-02 已确认），本仓同时存在 huks_service.rc（内容与 .cfg 不同：uid system vs huks_server）与 .cfg；productdefine/common 已 checkout（2026-12-18，其中含 access_token/huks 组件声明但无 .cfg/.rc 选择信息），仍缺 out/ 无法确认目标产品使用哪份。"
  - "SPM（persist.bms.spm.enable）实际默认值：bundle_spm_manager.cpp 的 IsEnabled() 默认 true，但运行期参数可被产品配置覆盖；productdefine/common 已 checkout 但未见 spm 相关设置，仍无 out/ 无法确认。"
  - "permission_definitions.json 实际安装路径：GN 用 relative_install_dir=\"access_token\"，按 ohos_prebuilt_etc 惯例落在 /system/etc/access_token/ 下；本机无 out/ 与镜像，无法在运行时核实。"
open_questions:
  - "AccessTokenManagerService::Initialize 里 BootVerifyScheduler::VerifyBundleSignInfoWhenStart 同步验证的是“高优先级 bundle”，全量普通 bundle 验证由 StartVerifyNormalBundleListAsync 异步执行；无 out/ 与真实数据库，无法验证启动期预热验证的耗时与失败回退表现。"
  - "HUKS 的三段式会话（Init/Update/Finish/Abort）在服务侧 HksIpcServiceInit 里通过 HksServiceInit 生成 session handle；session 的进程归属/超时淘汰逻辑（hks_session_manager.c）未逐行读完，只确认入口与 handler 表。"
  - "AccessTokenKit::VerifyAccessToken 在普通应用调用“非自身 token”时走 IPC 到 ATM（IsNeedCrossIpc），ATM 在 VerifyAccessToken 里会对 TOKEN_INVALID/异常行为做 monitor 记录；monitor 的处罚时长与上报事件细节未追完。"
  - "AppVerify 的 SPM 复用场景（VerifyType::Fast / VerifyOrParseHapPermission 仅解析变化部分）需要理解 BootstrapInfo 缓存格式；本次只锚到入口，未展开 Fast 路径的分支条件。"
  - "permission_definitions.json 中的 isKernelEffect 字段与内核权限位图如何对应（是否由启动参数 load_access_token_id 一次性下发）未逐行确认，标注为推测。"
  - "BaseBundleInstaller 安装时验证失败后 token 的清理/回滚路径（DeleteToken/DeleteIdentity）只确认存在 ATM 接口，未逐条追 BMS 失败分支。"
  - "HapVerify 的 HapVerifyInit 初始化了受信任根 CA、受信任来源、CRL、设备类型与 ticket 来源；这些数据由产品/CMS 预置到哪个目录、更新周期如何，未在本仓内追完。"
  - "huks_service 的 bootevents（bootevent.huksService.ready）与 init 的等待/依赖关系只读到配置字段，未核对 init 侧 bootevent 消费逻辑。"
---

# FLOW-09 安全：AccessToken、HUKS、应用签名与权限

## 1. 一句话总览

AccessToken 服务（`accesstoken_service`，SA 3503）在 [accesstoken_manager_service.cpp:2319](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/service/accesstoken_manager_service.cpp#L2319) 的 `Initialize` 中加载原生 token 配置与权限定义、并从数据库恢复 HAP token 启动验证；应用安装时 BMS 通过 [bundle_permission_mgr.cpp:865](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_permission_mgr.cpp#L865) 调 `AccessTokenKit::InitHapToken`，最终进入 [accesstoken_manager_service.cpp:1263](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/service/accesstoken_manager_service.cpp#L1263) 的 `InitHapToken`，把 HAP 身份与权限状态写入 token 数据库和内存索引；进程启动时 AMS 用 [app_mgr_service_inner.cpp:6253](../../../openharmony/foundation/ability/ability_runtime/services/appmgr/src/app_mgr_service_inner.cpp#L6253) `GetHapTokenIDEx` 取回 token，经 appspawn 的 [appspawn_adapter.cpp:65](../../../openharmony/base/startup/appspawn/modules/common/appspawn_adapter.cpp#L65) `SetAppAccessToken` 用 ioctl 写入进程自身；运行期任何进程调 [accesstoken_kit.cpp:481](../../../openharmony/base/security/access_token/interfaces/innerkits/accesstoken/src/accesstoken_kit.cpp#L481) `VerifyAccessToken`，优先查内核缓存（[perm_setproc_c.cpp:123](../../../openharmony/base/security/access_token/interfaces/innerkits/token_setproc/src/perm_setproc_c.cpp#L123) `GetPermissionFromKernel`），取不到再 IPC 到 ATM 校验。HAP 的签名在安装时由 [hap_verify.h:55](../../../openharmony/base/security/appverify/interfaces/innerkits/appverify/include/interfaces/hap_verify.h#L55) `HapVerify` 校验，HUKS 则通过 [hks_sa.cpp:81](../../../openharmony/base/security/huks/services/huks_standard/huks_service/main/os_dependency/sa/hks_sa.cpp#L81) 注册的 SA 3510 托管应用密钥生命周期。整条链跨 **C（appspawn、HUKS 核心、ioctl 封装）**、**C++（BMS/ATM/AppVerify/HUKS SA/Sandbox）**、**ArkTS/ANI/NAPI（权限查询 API）** 与 **JSON/构建脚本（权限定义）**。

## 2. 时序图

```mermaid
sequenceDiagram
    autonumber
    participant BMS as BMS (cpp, foundation 进程 / SA 401)
    participant AT as AccessTokenManagerService (cpp, accesstoken_service 进程 / SA 3503)
    participant AV as HapVerifyV2 (cpp, BMS 进程内 libhapverify)
    participant K as /dev/access_token_id (c, 内核)
    participant AMS as AppMgrService (cpp, foundation 进程)
    participant SP as appspawn (c, appspawn 进程)
    participant APP as 应用进程 (cpp/ets, SetSelfTokenID 后)
    participant HUKS as HksService (c/cpp, huks_service 进程 / SA 3510)

    Note over AT: 启动：OnStart → Initialize()
    AT->>AT: AccessTokenInfoManager::Init() 加载 native token / 权限定义
    AT->>AT: BootVerifyScheduler::VerifyBundleSignInfoWhenStart() 启动期验签

    Note over BMS: 安装：BundleInstaller::Install()
    BMS->>AV: BundleVerifyMgr::HapVerify() → Security::Verify::HapVerify()
    AV->>AV: HapVerifyV2::Verify()：signing block / PKCS7 / profile / 整包完整性
    AV-->>BMS: HapVerifyResult（ProvisionInfo/appId/bundleName）
    BMS->>AT: AccessTokenKit::InitHapToken()（MANAGE_HAP_TOKENID 校验）
    AT->>AT: InitHapToken() → CreateHapTokenInfo() → InitPermissionList()
    AT-->>BMS: AccessTokenIDEx（tokenID + tokenAttr）
    BMS->>BMS: 保存 tokenID 到 bundle 信息（applicationInfo.accessTokenIdEx）

    Note over APP: 启动：AMS 取 token → appspawn 注入
    AMS->>AT: AccessTokenKit::GetHapTokenIDEx()
    AT-->>AMS: tokenIDEx
    AMS->>SP: AppSpawnReqMsgSetAppAccessToken(tokenIDEx)
    SP->>SP: SetAppAccessToken() 校验 token 类型 == TOKEN_HAP
    SP->>K: SetSelfTokenID() → ioctl(ACCESS_TOKENID_SET_TOKENID)
    SP-->>APP: fork/exec 携带 token 的应用进程

    Note over APP: 运行期：权限查询
    APP->>K: VerifyAccessToken() → GetPermissionFromKernel(tokenID, opCode)
    alt 内核缓存有结果
        K-->>APP: PERMISSION_GRANTED / DENIED
    else 需要 ATM（跨 IPC 或普通应用查他人 token）
        APP->>AT: AccessTokenManagerClient::VerifyAccessToken()
        AT->>AT: AccessTokenInfoManager::VerifyAccessToken() → PermissionDataBrief::VerifyPermissionStatus()
        AT-->>APP: 权限状态
    end

    Note over APP: 密钥操作
    APP->>HUKS: HksIpcServiceGenerateKey() / Init / Finish / DeleteKey()
    HUKS->>HUKS: HksGetProcessInfoForIPC() → HksServiceGenerateKey() → HuksAccess*（HDI）
```

## 3. 分阶段正文

### 3.1 AccessToken 服务启动：`Initialize` 初始化了什么

**做什么**：AccessToken 服务由 init 的 [access_token.cfg:22](../../../openharmony/base/security/access_token/services/accesstokenmanager/access_token.cfg#L22) 在 `early-boot` 阶段以 `start accesstoken_service` 拉起，进程 `accesstoken_service` 的 SA 号是 3503（[accesstoken_service.json:4](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/sa_profile/accesstoken_service.json#L4)）。SA 的 [OnStart](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/service/accesstoken_manager_service.cpp#L387) 先调 `Initialize()` 再 `Publish`。`Initialize` 做四件事：
1. `CheckAccessTokenDbDir("/data/service/el1/public/access_token/")` 检查 token 数据库目录，异常只上报不阻塞；
2. `AccessTokenInfoManager::Init` 加载原生 token 与全部权限定义，见 [accesstoken_info_manager.cpp:444](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/permission/accesstoken_info_manager.cpp#L444)——它 dlopen `libaccesstoken_json_parse.so` 经 `GetAllNativeTokenInfo` 读 `/data/service/el0/access_token/nativetoken.json`（[json_parse_loader.cpp:75](../../../openharmony/base/security/access_token/services/common/json_parse/src/json_parse_loader.cpp#L75)），把原生进程 token（nativeSize）、权限定义数量（pefDefSize）、DLP 权限（dlpSize）装入内存索引；
3. `BootVerifyScheduler::VerifyBundleSignInfoWhenStart`（[boot_verify_scheduler.cpp:740](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/boot/boot_verify_scheduler.cpp#L740)）从数据库恢复 token 记录并**同步验证高优先级 bundle 的签名/权限数据**；成功后再挂 `SetVerifyFinishedFunc` 回调并 `StartVerifyNormalBundleListAsync()` 异步验证普通 bundle，全部完成后 [HandleVerifyFinished](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/service/accesstoken_manager_service.cpp#L2356) 调用 `AccessTokenServiceAppVerifyParamSet()` 置位“验签已就绪”参数；
4. 置 `isInitialize_ = true`，然后 [DoAsyncInitializingTasks](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/service/accesstoken_manager_service.cpp#L2285) 另起线程做配置读取、用户策略恢复（`UserPolicyManager`）、RDB 文件信息上报与缓存清理。

**关键锚点**：
- [accesstoken_manager_service.cpp:2319](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/service/accesstoken_manager_service.cpp#L2319) `Initialize`：启动初始化总入口
- [accesstoken_manager_service.cpp:387](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/service/accesstoken_manager_service.cpp#L387) `OnStart`：失败时 `NotifyOnStartFailed`，Publish 失败重试
- [accesstoken_info_manager.cpp:444](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/permission/accesstoken_info_manager.cpp#L444) `AccessTokenInfoManager::Init`：native token / 权限定义 / DLP 权限装载
- [boot_verify_scheduler.cpp:740](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/boot/boot_verify_scheduler.cpp#L740) `VerifyBundleSignInfoWhenStart`：启动期验签调度
- [accesstoken_manager_service.cpp:2285](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/service/accesstoken_manager_service.cpp#L2285) `DoAsyncInitializingTasks`：异步初始化

**为什么这么设计**：token 是整机权限判定的根数据，启动期必须把数据库里的 HAP token 与签名信息“先恢复、再对外服务”，所以高优先级 bundle 同步验、普通 bundle 异步验，且验完才置参数通知下游；同时把与主链路无关的配置读取、策略恢复放线程，避免拖慢 SA 发布导致依赖它的 BMS/AMS 超时。

**常见误解**：`Initialize` 并不“创建”任何 HAP token——HAP token 是在安装时由 BMS 调 `InitHapToken` 创建的；启动时它做的是从数据库**恢复**和**重新验签/校验**已有 token 的一致性。另一个误解是 `Initialize` 返回 `true` 就代表所有 bundle 已验完：返回值只覆盖同步的高优先级部分，普通 bundle 由 `HandleVerifyFinished` 的姿态位异步收尾。

### 3.2 安装期：`InitHapToken` 如何创建 token、token 里有什么

**做什么**：BMS 在安装流程里通过 [bundle_permission_mgr.cpp:848](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_permission_mgr.cpp#L848) `BundlePermissionMgr::InitHapToken` 拼装 `HapInfoParams`（userID、bundleName、instIndex、dlpType、appIDDesc、apiVersion、isSystemApp、appProvisionType 等）与 `HapPolicyParams`（apl、domain、permStateList、aclRequestedList、preAuthorizationInfo、checkIgnore、isDebugGrant），调用 `AccessTokenKit::InitHapToken`（[accesstoken_kit.cpp:137](../../../openharmony/base/security/access_token/interfaces/innerkits/accesstoken/src/accesstoken_kit.cpp#L137) 做参数校验后 IPC 到 ATM）；BMS 侧在 [bundle_spm_manager.cpp:422](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_spm_manager.cpp#L422) 也走同一入口。

ATM 的 [InitHapToken](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/service/accesstoken_manager_service.cpp#L1263) 流程：
1. 用 `IPCSkeleton::GetCallingTokenID()` 取调用者 token，要求 `IsPrivilegedCalling()`（root）或拥有 `ohos.permission.MANAGE_HAP_TOKENID`（[常量定义](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/service/accesstoken_manager_service.cpp#L126)）；
2. `FilterPermFeature` 过滤 `isSystemApp` 不支持的权限，DLP 类型走 `InitDlpPermissionList`；
3. [PermissionManager::InitPermissionList](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/permission/permission_manager.cpp#L1063) 逐项查权限定义（`GetPermissionBriefDef`，不存在或未启用则跳过）、做 ACL/EDM 约束检查（`PermissionConstraintCheck::AclAndEdmCheck`），给每项初始 `grantStatus=DENIED`、`grantFlag=DEFAULT_FLAG`，系统授权/预授权/debug 授权再改写；
4. [CreateHapTokenInfo](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/permission/accesstoken_info_manager.cpp#L1223)：`RegisterTokenId` 从 [AccessTokenIDInner](../../../openharmony/base/security/access_token/interfaces/innerkits/accesstoken/include/access_token_basic_type.h#L50) 位域（tokenUniqueID/type/version/renderFlag/dlpFlag 等）申请 tokenID，构造 [HapTokenInfoInner](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/permission/hap_token_info_inner.cpp#L68)，它把身份字段写入 `tokenInfoBasic_` 并把权限列表登记进 `PermissionDataBrief`；随后写 RDB（`AddHapTokenInfoToDb`）和内存 map（`AddHapTokenInfo`），失败回滚释放 tokenID；最后由 [AllocAccessTokenIDEx](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/permission/accesstoken_info_manager.cpp#L1276) 按 `isSystemApp`/`isAtomicService`/`appProvisionType` 置 `SYSTEM_APP_FLAG`/`ATOMIC_SERVICE_FLAG`/`DEBUG_APP_FLAG`，拼成 64 位 [AccessTokenIDEx](../../../openharmony/base/security/access_token/interfaces/innerkits/accesstoken/include/access_token.h#L110) 返回给 BMS。

**token 里有什么**：身份侧是 `tokenID`（低 32 位 [AccessTokenIDInner](../../../openharmony/base/security/access_token/interfaces/innerkits/accesstoken/include/access_token_basic_type.h#L50) 位域，type 取值 `TOKEN_HAP=0/TOKEN_NATIVE/TOKEN_SHELL` 见 [access_token_basic_type.h:57](../../../openharmony/base/security/access_token/interfaces/innerkits/accesstoken/include/access_token_basic_type.h#L57)）、`tokenAttr`，以及 [HapTokenInfo](../../../openharmony/base/security/access_token/interfaces/innerkits/accesstoken/include/hap_token_info.h#L131) 中的 userID、bundleName、instIndex、dlpType、apiVersion、uid、ver；权限侧是持久化在数据库和一内存 `PermissionDataBrief` 中的 `PermissionStatus{tokenID, permissionName, grantStatus, grantFlag}` 列表（定义见 [permission_status.h:53](../../../openharmony/base/security/access_token/interfaces/innerkits/accesstoken/include/permission_status.h#L53)）。

**关键锚点**：
- [bundle_permission_mgr.cpp:848](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_permission_mgr.cpp#L848) `BundlePermissionMgr::InitHapToken`：BMS 侧封装与重试
- [accesstoken_kit.cpp:137](../../../openharmony/base/security/access_token/interfaces/innerkits/accesstoken/src/accesstoken_kit.cpp#L137) `AccessTokenKit::InitHapToken`：客户端参数校验
- [accesstoken_manager_service.cpp:1263](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/service/accesstoken_manager_service.cpp#L1263) `InitHapToken`：服务端创建入口
- [permission_manager.cpp:1063](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/permission/permission_manager.cpp#L1063) `InitPermissionList`：按权限定义初始化授权状态
- [accesstoken_info_manager.cpp:1223](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/permission/accesstoken_info_manager.cpp#L1223) `CreateHapTokenInfo`：分配 ID、写 DB/内存
- [hap_token_info_inner.cpp:68](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/permission/hap_token_info_inner.cpp#L68) `HapTokenInfoInner`：身份字段与权限登记

**为什么这么设计**：token 把“进程是谁”和“它被授了什么权”编码成 32 位整数 + 属性位，内核与 IPC 层只需传一个整数即可做权限判定，无需每次查字符串；安装时一次性解析、过滤、落库，运行期校验就变成一次位图查询。BMS 负责业务语义（bundle 名、权限声明），ATM 负责身份/权限数据，两者经 `MANAGE_HAP_TOKENID` 权限隔离。

**常见误解**：`InitHapToken` 不代表权限已被授予——初始状态是 `PERMISSION_DENIED`，只对 system_grant、预授权、debug 授权等做初始 GRANTED；用户授权（user_grant）由后续授权流程改状态。另一误解是 tokenID 就是 uid：`HapTokenInfo` 里 uid 与 tokenID 是两个字段，tokenID 决定权限集合，uid 决定进程/文件沙箱归属。

### 3.3 启动期：token 如何进到应用进程

**做什么**：安装时 BMS 已把 `tokenIdEx` 存进 `InnerBundleInfo`（`applicationInfo.accessTokenIdEx`）。应用启动时，AMS 在 [app_mgr_service_inner.cpp:6253](../../../openharmony/foundation/ability/ability_runtime/services/appmgr/src/app_mgr_service_inner.cpp#L6253) 调 `AccessTokenKit::GetHapTokenIDEx(GetUserIdByUid, bundleName, appIndex)` 向 ATM 查询最新 token（安装/更新时可能已变），填进 `AppSpawnStartMsg`；[app_spawn_client.cpp:618](../../../openharmony/foundation/ability/ability_runtime/services/appmgr/src/app_spawn_client.cpp#L618) 用 `AppSpawnReqMsgSetAppAccessToken` 把 token 放进 appspawn 请求消息；appspawn 在 [appspawn_adapter.cpp:65](../../../openharmony/base/startup/appspawn/modules/common/appspawn_adapter.cpp#L65) `SetAppAccessToken` 取出 `TLV_ACCESS_TOKEN_INFO`，nweb/isolated/subspawn 场景先换成 render token，校验 `GetTokenTypeFlag(...) == TOKEN_HAP`，最后调 [token_setproc.c:92](../../../openharmony/base/security/access_token/interfaces/innerkits/token_setproc/src/token_setproc.c#L92) `SetSelfTokenID` 用 ioctl `ACCESS_TOKENID_SET_TOKENID` 写入内核 `/dev/access_token_id`（设备节点见 [setproc_common.h:26](../../../openharmony/base/security/access_token/interfaces/innerkits/token_setproc/include/setproc_common.h#L26)）。子进程 exec 后，自身 token 即已绑定。

**关键锚点**：
- [app_mgr_service_inner.cpp:6253](../../../openharmony/foundation/ability/ability_runtime/services/appmgr/src/app_mgr_service_inner.cpp#L6253) `GetHapTokenIDEx`：AMS 查 token
- [app_spawn_client.cpp:618](../../../openharmony/foundation/ability/ability_runtime/services/appmgr/src/app_spawn_client.cpp#L618) `AppSpawnReqMsgSetAppAccessToken`：token 进 appspawn 消息
- [appspawn_adapter.cpp:65](../../../openharmony/base/startup/appspawn/modules/common/appspawn_adapter.cpp#L65) `SetAppAccessToken`：类型校验 + render token 替换
- [token_setproc.c:92](../../../openharmony/base/security/access_token/interfaces/innerkits/token_setproc/src/token_setproc.c#L92) `SetSelfTokenID`：ioctl 写内核
- [access_token_basic_type.h:57](../../../openharmony/base/security/access_token/interfaces/innerkits/accesstoken/include/access_token_basic_type.h#L57) `TOKEN_HAP`：允许注入的类型约束

**为什么这么设计**：token 必须是“进程属性”而非“调用参数”，否则进程内任意代码都能伪造身份；由 AMS（可信 SA）查、appspawn（可信孵化器）在 fork 之后 exec 之前注入，应用代码无权改动，只能被动接受。内核侧维护 token 表，保证后续 ioctl 与 IPC 传递的调用者身份都来自内核记录。

**常见误解**：应用并不会“自己持有 token 对象”——它只是继承进程内核态里的 token 记录；`GetHapTokenIDEx` 是 AMS 在启动前查的最新值，不是应用调的；native 服务（SA）由 init 按 cfg 的 `permission` 列表通过 `InitServiceProperties` 设置自己的 token，不经 appspawn。

### 3.4 权限校验：谁在什么时候查 token、与 IPC/BMS 的关系

**做什么**：校验分两层。

**第一层客户端（[accesstoken_kit.cpp:481](../../../openharmony/base/security/access_token/interfaces/innerkits/accesstoken/src/accesstoken_kit.cpp#L481) `AccessTokenKit::VerifyAccessToken`）**：拒绝 render token；把权限名用 `TransferPermissionToOpcode` 映射成 opcode（失败即 DENIED）；若传 `crossIpc=true`，或 [IsNeedCrossIpc](../../../openharmony/base/security/access_token/interfaces/innerkits/accesstoken/src/accesstoken_kit.cpp#L83) 判定“自身是普通应用且与被校验 token 不同”，就走 IPC 请 ATM 校验；否则直接调 [perm_setproc_c.cpp:123](../../../openharmony/base/security/access_token/interfaces/innerkits/token_setproc/src/perm_setproc_c.cpp#L123) `GetPermissionFromKernel(tokenID, opCode, isGranted)` 查内核缓存，返回需要二次确认或失败才回退到 ATM 客户端。

**第二层 ATM 服务端（[accesstoken_manager_service.cpp:535](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/service/accesstoken_manager_service.cpp#L535) `AccessTokenManagerService::VerifyAccessToken`）**：先 `PreVerifyHapTokenIfNeeded`（同步等待启动期/对账期验证），再看是工具 token 还是普通 token；后者进入 [AccessTokenInfoManager::VerifyAccessToken](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/permission/accesstoken_info_manager.cpp#L2311)：tokenID 非法/权限名非法直接拒绝；若调用者是普通应用且校验的不是自己的 token，触发 monitor 记录并按处罚时长方判定，`TOKEN_INVALID` 时也记录后拒绝；随后 `GetPermissionFromKernelCache`（[accesstoken_info_manager.cpp:2265](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/permission/accesstoken_info_manager.cpp#L2265)）先查 `IsDefinedPermissionInner` 与内核；native/shell token 走 `VerifyNativeAccessToken`（内存 `nativeTokenInfoMap_` 里按 opcode 列表匹配）；HAP token 走 [hap_token_info_inner.cpp:514](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/permission/hap_token_info_inner.cpp#L514) `HapTokenInfoInner::VerifyPermissionStatus` → [permission_data_brief.cpp:867](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/permission/permission_data_brief.cpp#L867) `PermissionDataBrief::VerifyPermissionStatus(tokenID, permCode)`，在内存权限表里按 tokenID 查 opcode 对应状态（并放行 secComp 授予的权限）。

**与 IPC（FLOW-03）的关系**：调用者身份不用业务传参，而是由 IPC 框架从内核调用者记录取——[ipc_skeleton.cpp:150](../../../openharmony/foundation/communication/ipc/ipc/native/src/core/framework/source/ipc_skeleton.cpp#L150) `IPCSkeleton::GetCallingTokenID` 内部取当前 active invoker 的 token，最终落到 [binder_invoker.cpp:1632](../../../openharmony/foundation/communication/ipc/ipc/native/src/core/invoker/source/binder_invoker.cpp#L1632) `BinderInvoker::GetCallerTokenID`（无 token 时回退 callerUid）。所以只要请求经过 [ipc_object_proxy.cpp:188](../../../openharmony/foundation/communication/ipc/ipc/native/src/core/framework/source/ipc_object_proxy.cpp#L188) `SendRequest` 跨进程，服务端的 `IPCSkeleton::GetCallingTokenID()` 就能得到真实调用者 token，`VerifyAccessToken` 才能判“调用者有没有权限”。

**与 BMS 安装（FLOW-04）的关系**：BMS 一方面在安装入口校验调用者权限（`BundlePermissionMgr::VerifyCallingPermissionForAll` 等，底层也是 `AccessTokenKit::VerifyAccessToken`），另一方面调用 `InitHapToken` 创建/更新 token；BMS 的普通应用、debug 安装、跨用户安装都以 token 为准。ATM 侧 `InitHapToken`/`DeleteToken`/`CheckHapSignInfo` 都要求调用者满足 `IsPrivilegedCalling()` 或持有 `MANAGE_HAP_TOKENID`，BMS 是持有该权限的 SA。

**关键锚点**：
- [accesstoken_kit.cpp:481](../../../openharmony/base/security/access_token/interfaces/innerkits/accesstoken/src/accesstoken_kit.cpp#L481) `VerifyAccessToken`（客户端）
- [accesstoken_kit.cpp:83](../../../openharmony/base/security/access_token/interfaces/innerkits/accesstoken/src/accesstoken_kit.cpp#L83) `IsNeedCrossIpc`
- [perm_setproc_c.cpp:123](../../../openharmony/base/security/access_token/interfaces/innerkits/token_setproc/src/perm_setproc_c.cpp#L123) `GetPermissionFromKernel`
- [accesstoken_manager_service.cpp:535](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/service/accesstoken_manager_service.cpp#L535) `VerifyAccessToken`（服务端）
- [accesstoken_info_manager.cpp:2311](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/permission/accesstoken_info_manager.cpp#L2311) `AccessTokenInfoManager::VerifyAccessToken`
- [permission_data_brief.cpp:867](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/permission/permission_data_brief.cpp#L867) `PermissionDataBrief::VerifyPermissionStatus`
- [ipc_skeleton.cpp:150](../../../openharmony/foundation/communication/ipc/ipc/native/src/core/framework/source/ipc_skeleton.cpp#L150) `GetCallingTokenID`、[binder_invoker.cpp:1632](../../../openharmony/foundation/communication/ipc/ipc/native/src/core/invoker/source/binder_invoker.cpp#L1632) `GetCallerTokenID`

**为什么这么设计**：高频权限查询走用户态共享内存/内核位图，避免每次 `VerifyAccessToken` 都 IPC 到 ATM（否则所有被权限保护的接口都会放大成两次 IPC）；只有“普通应用查别人 token”这种可疑或需要全量数据的场景才强制走 ATM，便于审计与限制。ATM 作为唯一事实来源，负责把更新同步到内核。

**常见误解**：`VerifyAccessToken` 并不是每次都跨进程——内核缓存命中时根本不经过 ATM；也不是所有调用都会做权限判定，系统服务/本进程自身 token 场景由业务自行放行。另一个误解是权限名直接就是字符串比较：运行期判定用的是 JSON 生成的 opcode（见 3.8），未定义或未启用的权限名一律 DENIED，而不是“没查到就放过”。

### 3.5 HAP 验签：`HapVerify` 与 `HapVerifyV2`，以及 BMS 的两种调用方式

**做什么**：AppVerify 对外只暴露 [hap_verify.h:55](../../../openharmony/base/security/appverify/interfaces/innerkits/appverify/include/interfaces/hap_verify.h#L55) `HapVerify(filePath, hapVerifyResult, readFile, localCertDir)`，实现位于 [hap_verify.cpp:288](../../../openharmony/base/security/appverify/interfaces/innerkits/appverify/src/interfaces/hap_verify.cpp#L288)：先 `HapVerifyInit()` 初始化受信任根 CA、受信任来源、CRL、设备类型；再把调用转给 [hap_verify_v2.cpp:759](../../../openharmony/base/security/appverify/interfaces/innerkits/appverify/src/verify/hap_verify_v2.cpp#L759) `HapVerifyV2::Verify`。V2 的骨架在 [hap_verify_v2.cpp:813](../../../openharmony/base/security/appverify/interfaces/innerkits/appverify/src/verify/hap_verify_v2.cpp#L813)：`FindHapSignature` 找 signing block → [VerifyAppPkcs7](../../../openharmony/base/security/appverify/interfaces/innerkits/appverify/src/verify/hap_verify_v2.cpp#L899) 解析 PKCS7、取证书链并验签 → 取 `PROFILE_BLOB` optional block → [VerifyAppSourceAndParseProfile](../../../openharmony/base/security/appverify/interfaces/innerkits/appverify/src/verify/hap_verify_v2.cpp#L919) 校验证书 subject 是否受信任来源、解析并验 profile、生成 appId/fingerprint 并回填 [HapVerifyResult](../../../openharmony/base/security/appverify/interfaces/innerkits/appverify/include/interfaces/hap_verify_result.h#L66) → 生成摘要并**逐块校验整包完整性**（先 HITLS、失败回退 OpenSSL）→ 开发者/企业重签（resign）检查。验签入口除 `HapVerify` 外还有 `VerifyOrParseHapPermission`（[hap_verify_v2.cpp:1218](../../../openharmony/base/security/appverify/interfaces/innerkits/appverify/src/verify/hap_verify_v2.cpp#L1218)），供 AccessToken 的 SPM 校验会话调用。

**BMS 如何接入**：`BundleInstaller::Install`（[bundle_installer.cpp:102](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_installer.cpp#L102)）进入安装后，验签走两条分支（由 `persist.bms.spm.enable` 决定，[bundle_spm_manager.cpp:146](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_spm_manager.cpp#L146) `IsEnabled()` 默认 true）：
- **SPM 开**（默认）：[bundle_spm_manager.cpp:211](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_spm_manager.cpp#L211) `CheckSignAndInitSession` → `AccessTokenKit::CheckHapSignInfo`（ATM 服务端 [accesstoken_manager_service.cpp:2773](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/service/accesstoken_manager_service.cpp#L2773)，内部 [install_session_manager.cpp:646](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/install_manager/install_session_manager.cpp#L646)）→ [hap_sign_verify_manager.cpp:375](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/sign/hap_sign_verify_manager.cpp#L375) `CheckHapsSignInfo` → [app_verify_adapter.cpp:27](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/sign/app_verify_adapter.cpp#L27) `VerifyHap` → `VerifyOrParseHapPermission`，验签结果在 ATM 侧建会话并回传给 BMS；
- **SPM 关**：[bundle_install_checker.cpp:260](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_install_checker.cpp#L260) `CheckMultipleHapsSignInfo` 逐个调 [bundle_verify_mgr.cpp:71](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_verify_mgr.cpp#L71) `BundleVerifyMgr::HapVerify`，它优先调 BMS 扩展点 `BmsExtensionDataMgr::HapVerify`，扩展不存在时回退到 `Security::Verify::HapVerify`，并把 AppVerify 错误码映射成 BMS 安装错误码。SPM 分支同样在最后调 `ConvertHapVerifyResultCode` 做映射。

**关键锚点**：
- [hap_verify.h:55](../../../openharmony/base/security/appverify/interfaces/innerkits/appverify/include/interfaces/hap_verify.h#L55) `HapVerify`：唯一对外验签入口
- [hap_verify_v2.cpp:790](../../../openharmony/base/security/appverify/interfaces/innerkits/appverify/src/verify/hap_verify_v2.cpp#L790) `CheckFilePath`：路径规范化与扩展名（hap/hsp/app）约束
- [hap_verify_v2.cpp:899](../../../openharmony/base/security/appverify/interfaces/innerkits/appverify/src/verify/hap_verify_v2.cpp#L899) `VerifyAppPkcs7`、[hap_verify_v2.cpp:919](../../../openharmony/base/security/appverify/interfaces/innerkits/appverify/src/verify/hap_verify_v2.cpp#L919) `VerifyAppSourceAndParseProfile`
- [bundle_verify_mgr.cpp:71](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_verify_mgr.cpp#L71) `BundleVerifyMgr::HapVerify`：BMS 直调包装
- [bundle_install_checker.cpp:260](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_install_checker.cpp#L260) `CheckMultipleHapsSignInfo`：多 HAP 逐一验签 + 一致性
- [bundle_spm_manager.cpp:211](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_spm_manager.cpp#L211) `CheckSignAndInitSession`：SPM 分支
- [accesstoken_manager_service.cpp:2773](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/service/accesstoken_manager_service.cpp#L2773) `CheckHapSignInfo`：ATM 侧验签会话入口

**为什么这么设计**：签名的“密码学校验”与“信任判断（哪个 CA/source 可信、是否 debug）”集中在 `libhapverify`，BMS 只做业务编排和错误码映射；新版本把验签与权限解析合并到 AccessToken 的 SPM 会话，是为了一次遍历同时产出签名校验结果与权限策略，减少安装时重复读包。保留 FileVerify 分支使非 SPM 产品可退回原路径。

**常见误解**：`HapVerify` 只验 HAP 内容/签名，**不决定能否安装**——安装策略（是否 debug、企业重签豁免、权限是否被允许）在 BMS 和 ATM；它也不解析 BMS 专属的 bundle 信息，`ProvisionInfo`（bundleName/appIdentifier/appId）由 profile 解析产出后由 BMS 消费。另一个误解是 v1/v2 是两套并存入口：对外 `HapVerify` 始终走 V2，V1 只是 `HapVerifyResult` 的兼容结构名。

### 3.6 HUKS：服务入口与密钥生命周期

**做什么**：huks_service（SA 3510，见 [hks_sa.h:41](../../../openharmony/base/security/huks/services/huks_standard/huks_service/main/os_dependency/sa/hks_sa.h#L41)）由 [huks_service.cfg:17](../../../openharmony/base/security/huks/services/huks_standard/huks_service.cfg#L17) 在 `post-fs-data` 拉起（`/system/bin/sa_main /system/profile/huks_service.json`，uid huks_server），库内以 [hks_sa.cpp:81](../../../openharmony/base/security/huks/services/huks_standard/huks_service/main/os_dependency/sa/hks_sa.cpp#L81) `REGISTER_SYSTEM_ABILITY_BY_ID(HksService, SA_ID_KEYSTORE_SERVICE, true)` 注册。`HksService::OnStart`（[hks_sa.cpp:531](../../../openharmony/base/security/huks/services/huks_standard/huks_service/main/os_dependency/sa/hks_sa.cpp#L531)）先把密钥目录从 el2 迁到 el1（`MoveDirectoryTree(OLD_PATH, NEW_PATH)`，[hks_sa.cpp:467](../../../openharmony/base/security/huks/services/huks_standard/huks_service/main/os_dependency/sa/hks_sa.cpp#L467) `NEW_PATH="/data/service/el1/public/huks_service/maindata"`），`HksProcessConditionCreate`，再调 [hks_sa.cpp:143](../../../openharmony/base/security/huks/services/huks_standard/huks_service/main/os_dependency/sa/hks_sa.cpp#L143) `HksService::Init()` → `HksServiceInitialize`（[hks_client_service.c:1251](../../../openharmony/base/security/huks/services/huks_standard/huks_service/main/core/src/hks_client_service.c#L1251)）：`HuksAccessModuleInit()`（[huks_access.c:40](../../../openharmony/base/security/huks/services/huks_standard/huks_service/main/os_dependency/idl/passthrough/huks_access.c#L40)，打开 HDI 设备并调 `HuksHdiModuleInit`）+ `HksInitPluginProxy()`；然后 `Publish`，再 `HksHaPluginInit`、升级旧密钥、置 `bootevent.huksService.ready`。

**IPC 分发**：[hks_sa.cpp:92](../../../openharmony/base/security/huks/services/huks_standard/huks_service/main/os_dependency/sa/hks_sa.cpp#L92) `ProcessMessage` 先查单段表 [HKS_IPC_MESSAGE_HANDLER](../../../openharmony/base/security/huks/services/huks_standard/huks_service/main/os_dependency/sa/hks_message_handler.h#L32)（`HKS_MSG_GEN_KEY → HksIpcServiceGenerateKey`、`IMPORT_KEY`、`EXPORT_PUBLIC_KEY`、`DELETE_KEY`、`SIGN/VERIFY/ENCRYPT/DECRYPT`…），再查三段表（`HKS_MSG_INIT → HksIpcServiceInit`、`UPDATE`、`FINISH`、`ABORT`，表定义 [hks_message_handler.h:90](../../../openharmony/base/security/huks/services/huks_standard/huks_service/main/os_dependency/sa/hks_message_handler.h#L90)）。

**密钥生命周期**：
- **生成**：[HksIpcServiceGenerateKey](../../../openharmony/base/security/huks/services/huks_standard/huks_service/main/os_dependency/idl/ipc/hks_ipc_service.c#L800) 解包 alias/paramSet → `HksIpcCheckParamSetBlocklist` 拦禁用 tag → `HksGetProcessInfoForIPC`（[hks_response_samgr.c:71](../../../openharmony/base/security/huks/services/huks_standard/huks_service/main/os_dependency/idl/ipc/hks_response_samgr.c#L71)，从 IPC 上下文取调用者身份）→ [HksCheckAcrossAccountsPermission](../../../openharmony/base/security/huks/services/huks_standard/huks_service/main/os_dependency/idl/ipc/hks_permission_check.cpp#L199) → [HksServiceGenerateKey](../../../openharmony/base/security/huks/services/huks_standard/huks_service/main/core/src/hks_client_service.c#L442) 走 HKS core 生成并落盘；
- **导入/导出**：`HksIpcServiceImportKey` → `HksServiceImportKey`；导出仅允许公钥，`HksIpcServiceExportPublicKey` → `HksServiceExportPublicKey`（[hks_client_service.c:1047](../../../openharmony/base/security/huks/services/huks_standard/huks_service/main/core/src/hks_client_service.c#L1047)）；
- **使用**：单段 `HKS_MSG_SIGN/VERIFY/ENCRYPT/DECRYPT` 处理后调用 core 的 `HksServiceSign` 等；三段式会话由 [HksIpcServiceInit](../../../openharmony/base/security/huks/services/huks_standard/huks_service/main/os_dependency/idl/ipc/hks_ipc_service.c#L1481) 调 `HksServiceInit` 生成 handle，经 `Update`、`Finish`（[hks_ipc_service.c:1588](../../../openharmony/base/security/huks/services/huks_standard/huks_service/main/os_dependency/idl/ipc/hks_ipc_service.c#L1588)）或 `Abort` 收尾；
- **删除**：`HksIpcServiceDeleteKey` → `HksServiceDeleteKey`；
- **权限**：敏感操作由 [SensitivePermissionCheck](../../../openharmony/base/security/huks/services/huks_standard/huks_service/main/os_dependency/idl/ipc/hks_permission_check.cpp#L79) 用 `AccessTokenKit::VerifyAccessToken` 查调用者权限（如 `ACCESS_IDS`/`ATTEST_KEY`），跨用户访问由 `HksCheckAcrossAccountsPermission` 校验 `INTERACT_ACROSS_LOCAL_ACCOUNTS`；
- **存储**：标准系统的密钥文件路径由 [hks_file_operator.h:30](../../../openharmony/base/security/huks/utils/file_operator/hks_file_operator.h#L30) `HKS_KEY_STORE_PATH`（= `HKS_CONFIG_KEY_STORE_PATH "/maindata"`）与备份路径 `bakdata` 决定，落到 `/data/service/el1/public/huks_service/maindata`（[hks_service.cfg](../../../openharmony/base/security/huks/services/huks_standard/huks_service.cfg) 的 post-fs-data 创建该目录）。

**关键锚点**：
- [hks_sa.cpp:81](../../../openharmony/base/security/huks/services/huks_standard/huks_service/main/os_dependency/sa/hks_sa.cpp#L81) `REGISTER_SYSTEM_ABILITY_BY_ID`、[hks_sa.h:41](../../../openharmony/base/security/huks/services/huks_standard/huks_service/main/os_dependency/sa/hks_sa.h#L41) `SA_ID_KEYSTORE_SERVICE`
- [hks_sa.cpp:531](../../../openharmony/base/security/huks/services/huks_standard/huks_service/main/os_dependency/sa/hks_sa.cpp#L531) `HksService::OnStart`、[hks_sa.cpp:143](../../../openharmony/base/security/huks/services/huks_standard/huks_service/main/os_dependency/sa/hks_sa.cpp#L143) `HksService::Init`
- [hks_client_service.c:1251](../../../openharmony/base/security/huks/services/huks_standard/huks_service/main/core/src/hks_client_service.c#L1251) `HksServiceInitialize`、[huks_access.c:40](../../../openharmony/base/security/huks/services/huks_standard/huks_service/main/os_dependency/idl/passthrough/huks_access.c#L40) `HuksAccessModuleInit`
- [hks_message_handler.h:32](../../../openharmony/base/security/huks/services/huks_standard/huks_service/main/os_dependency/sa/hks_message_handler.h#L32) `HKS_IPC_MESSAGE_HANDLER`、[hks_message_handler.h:90](../../../openharmony/base/security/huks/services/huks_standard/huks_service/main/os_dependency/sa/hks_message_handler.h#L90) `HKS_MSG_INIT`
- [hks_ipc_service.c:800](../../../openharmony/base/security/huks/services/huks_standard/huks_service/main/os_dependency/idl/ipc/hks_ipc_service.c#L800) `HksIpcServiceGenerateKey`、[hks_ipc_service.c:1481](../../../openharmony/base/security/huks/services/huks_standard/huks_service/main/os_dependency/idl/ipc/hks_ipc_service.c#L1481) `HksIpcServiceInit`
- [hks_permission_check.cpp:79](../../../openharmony/base/security/huks/services/huks_standard/huks_service/main/os_dependency/idl/ipc/hks_permission_check.cpp#L79) `SensitivePermissionCheck`

**为什么这么设计**：密钥运算全部在服务端（甚至 HDI/TEE）完成，应用进程拿不到明文密钥；客户端只传 keyAlias 与参数，服务端按调用者身份（`HksGetProcessInfoForIPC` → processName/userId）隔离密钥命名空间，因此“不同应用同名 alias”不会互相覆盖。三段式会话是为大块数据、跨多次 IPC 的加解密/签名设计的，避免单次超大消息。

**常见误解**：HUKS 并不把密钥明文返回给应用——导出只允许公钥；密钥文件存在 `/data/service/el1/...` 但访问受 SELinux + token 校验双重约束。另一误解是 `HksIpcServiceInit` 是“初始化服务”：它实际是**三段式加密会话的 Init**，服务初始化是 `HksService::Init`。

### 3.7 应用沙箱：`sandbox_manager_service` 的角色

**做什么**：`base/accesscontrol/sandbox_manager` 管理**应用间文件共享规则**而非进程绝对路径沙箱。SA 以 [sandbox_manager_service.cpp:67](../../../openharmony/base/accesscontrol/sandbox_manager/services/sandbox_manager/main/cpp/src/service/sandbox_manager_service.cpp#L67) `REGISTER_SYSTEM_ABILITY_BY_ID(SandboxManagerService, SANDBOX_MANAGER_SERVICE_ID, true)` 注册，由 [sandbox_manager_service.rc:17](../../../openharmony/base/accesscontrol/sandbox_manager/services/sandbox_manager/sandbox_manager_service.rc#L17) 在 `late-fs` 拉起；[OnStart](../../../openharmony/base/accesscontrol/sandbox_manager/services/sandbox_manager/main/cpp/src/service/sandbox_manager_service.cpp#L121) 调 [Initialize](../../../openharmony/base/accesscontrol/sandbox_manager/services/sandbox_manager/main/cpp/src/service/sandbox_manager_service.cpp#L770)（`PolicyInfoManagerInterface::Init` + 监听公共事件）后 `Publish`。规则以 tokenId 为键持久化在 RDB：`PersistPolicy`（[sandbox_manager_service.cpp:295](../../../openharmony/base/accesscontrol/sandbox_manager/services/sandbox_manager/main/cpp/src/service/sandbox_manager_service.cpp#L295)）写入/删除持久规则、`SetPolicy`（[sandbox_manager_service.cpp:489](../../../openharmony/base/accesscontrol/sandbox_manager/services/sandbox_manager/main/cpp/src/service/sandbox_manager_service.cpp#L489)）设置临时规则并下发内核；实际生效通过 [mac_adapter.cpp:342](../../../openharmony/base/accesscontrol/sandbox_manager/services/sandbox_manager/main/cpp/src/mac/mac_adapter.cpp#L342) `SetPolicyToMac` 用 ioctl 对 `/dev/dec`（[mac_adapter.cpp:40](../../../openharmony/base/accesscontrol/sandbox_manager/services/sandbox_manager/main/cpp/src/mac/mac_adapter.cpp#L40) `DEV_NODE`）下发策略，DEC 驱动按路径做读写放行/拒绝。每个对外接口先 [CheckPermission](../../../openharmony/base/accesscontrol/sandbox_manager/services/sandbox_manager/main/cpp/src/service/sandbox_manager_service.cpp#L1120) 调 `AccessTokenKit::VerifyAccessToken`（要 `FILE_ACCESS_PERSIST`/`SET_SANDBOX_POLICY` 等权限，README 有说明）。

**关键锚点**：
- [sandbox_manager_service.cpp:67](../../../openharmony/base/accesscontrol/sandbox_manager/services/sandbox_manager/main/cpp/src/service/sandbox_manager_service.cpp#L67) `REGISTER_SYSTEM_ABILITY_BY_ID`
- [sandbox_manager_service.cpp:121](../../../openharmony/base/accesscontrol/sandbox_manager/services/sandbox_manager/main/cpp/src/service/sandbox_manager_service.cpp#L121) `OnStart`、[sandbox_manager_service.cpp:770](../../../openharmony/base/accesscontrol/sandbox_manager/services/sandbox_manager/main/cpp/src/service/sandbox_manager_service.cpp#L770) `Initialize`
- [sandbox_manager_service.cpp:295](../../../openharmony/base/accesscontrol/sandbox_manager/services/sandbox_manager/main/cpp/src/service/sandbox_manager_service.cpp#L295) `PersistPolicy`、[sandbox_manager_service.cpp:1120](../../../openharmony/base/accesscontrol/sandbox_manager/services/sandbox_manager/main/cpp/src/service/sandbox_manager_service.cpp#L1120) `CheckPermission`
- [mac_adapter.cpp:342](../../../openharmony/base/accesscontrol/sandbox_manager/services/sandbox_manager/main/cpp/src/mac/mac_adapter.cpp#L342) `SetPolicyToMac`

**为什么这么设计**：OpenHarmony 的沙箱不是单独的“容器”，而是 SELinux 域 + 每应用独立 uid/目录，加上 DEC 内核模块的**路径级**动态授权。把共享规则持久化在用户态的 SA、按 tokenId 关联、再下发内核，既避免应用自行修改内核策略，又能在服务重启后从 RDB 恢复。

**常见误解**：sandbox_manager 不负责创建 app 沙箱目录，也不负责 appspawn 的 uid/gid 映射；它只是“文件共享规则的管理与下发”。另一误解是它用文件路径字符串做权限判定主体的身份——规则以调用者 tokenId 为键，路径只是规则内容。

### 3.8 权限点定义在哪里

**做什么**：所有 `ohos.permission.*` 的源定义都在 [permission_definitions.json:2](../../../openharmony/base/security/access_token/services/accesstokenmanager/permission_definitions.json#L2) 的 `definePermissions` 数组里，每项含 `name`、`grantMode`（system_grant/user_grant/manual_settings）、`availableLevel`、`availableType`、`since`、`provisionEnable` 等字段；由 [accesstokenmanager/BUILD.gn:25](../../../openharmony/base/security/access_token/services/accesstokenmanager/BUILD.gn#L25) 的 `permission_definition_config` 作为 etc 预置文件安装，同时 [frameworks/common/BUILD.gn:38](../../../openharmony/base/security/access_token/frameworks/common/BUILD.gn#L38) `permission_definition_parse` 用 `permission_definition_parser.py` 从同一 JSON 生成 `permission_map_constant.h`，使客户端与服务端能以常量表完成“权限名→opcode”映射；运行时 `IsDefinedPermissionInner`（[permission_map.cpp:127](../../../openharmony/base/security/access_token/frameworks/common/src/permission_map.cpp#L127)）判断名字是否存在且启用。另外 `/data/service/el0/access_token/nativetoken.json` 定义原生进程（SA）的 token 与初始权限（见 [json_parse_loader.cpp:75](../../../openharmony/base/security/access_token/services/common/json_parse/src/json_parse_loader.cpp#L75)）。

**关键锚点**：
- [permission_definitions.json:2](../../../openharmony/base/security/access_token/services/accesstokenmanager/permission_definitions.json#L2) `definePermissions`
- [permission_definitions.json:4916](../../../openharmony/base/security/access_token/services/accesstokenmanager/permission_definitions.json#L4916) `ohos.permission.MANAGE_HAP_TOKENID`（示例：BMS 创建 token 所需权限）
- [accesstokenmanager/BUILD.gn:25](../../../openharmony/base/security/access_token/services/accesstokenmanager/BUILD.gn#L25) `permission_definition_config`
- [frameworks/common/BUILD.gn:38](../../../openharmony/base/security/access_token/frameworks/common/BUILD.gn#L38) `permission_definition_parse`
- [permission_map.cpp:127](../../../openharmony/base/security/access_token/frameworks/common/src/permission_map.cpp#L127) `IsDefinedPermissionInner`

**为什么这么设计**：一份 JSON 作为唯一源头，构建期生成 header 供全系统编译期使用，避免运行期在多个进程重复解析 JSON 和字符串比对；同时安装一份配置供运行期扩展/查询与工具链核对。权限定义变化必须重新编译系统镜像，这正是“权限点不能由应用自行新增”的机制之一。

**常见误解**：应用 `requestPermissions` 声明的权限名并不会自动成为有效权限——只有 JSON 中定义且启用的名字才能授出；权限定义也不在各业务仓的 `module.json5` 里，业务仓只声明“我要用哪些”，定义统一在 access_token 仓。

## 4. 锚点表

| # | 符号 | 位置 | 语言 | 说明 |
| --- | --- | --- | --- | --- |
| 1 | `Initialize` | [accesstoken_manager_service.cpp:2319](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/service/accesstoken_manager_service.cpp#L2319) | cpp | ATM 启动初始化：DB 目录检查、native token/权限定义加载、启动期验签 |
| 2 | `OnStart` | [accesstoken_manager_service.cpp:387](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/service/accesstoken_manager_service.cpp#L387) | cpp | SA start：Initialize 后 Publish，失败重试 |
| 3 | `DoAsyncInitializingTasks` | [accesstoken_manager_service.cpp:2285](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/service/accesstoken_manager_service.cpp#L2285) | cpp | 异步读配置/恢复用户策略/清缓存 |
| 4 | `AccessTokenInfoManager::Init` | [accesstoken_info_manager.cpp:444](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/permission/accesstoken_info_manager.cpp#L444) | cpp | dlopen 解析库加载 native token、权限定义、DLP 权限 |
| 5 | `VerifyBundleSignInfoWhenStart` | [boot_verify_scheduler.cpp:740](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/boot/boot_verify_scheduler.cpp#L740) | cpp | 启动期从 DB 恢复 token 并验签高优先级/普通 bundle |
| 6 | `HandleVerifyFinished` | [accesstoken_manager_service.cpp:2356](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/service/accesstoken_manager_service.cpp#L2356) | cpp | 启动期/对账验签全部结束后置 appverify 参数 |
| 7 | `InitHapToken` | [accesstoken_manager_service.cpp:1263](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/service/accesstoken_manager_service.cpp#L1263) | cpp | 服务端创建 HAP token（权限校验、初始化权限列表） |
| 8 | `CreateHapTokenInfo` | [accesstoken_info_manager.cpp:1223](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/permission/accesstoken_info_manager.cpp#L1223) | cpp | 分配 tokenID、构建 HapTokenInfoInner、写 DB/内存 |
| 9 | `AllocAccessTokenIDEx` | [accesstoken_info_manager.cpp:1276](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/permission/accesstoken_info_manager.cpp#L1276) | cpp | 按 isSystemApp/atomic/debug 置 tokenAttr 位 |
| 10 | `InitPermissionList` | [permission_manager.cpp:1063](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/permission/permission_manager.cpp#L1063) | cpp | 按权限定义与 ACL/预授权规则初始化权限状态 |
| 11 | `HapTokenInfoInner` | [hap_token_info_inner.cpp:68](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/permission/hap_token_info_inner.cpp#L68) | cpp | token 身份字段 + 把权限登记进 PermissionDataBrief |
| 12 | `HapTokenInfo` | [hap_token_info.h:131](../../../openharmony/base/security/access_token/interfaces/innerkits/accesstoken/include/hap_token_info.h#L131) | cpp | HAP token 的对外字段：bundleName/userID/instIndex/tokenID/uid 等 |
| 13 | `AccessTokenIDInner` | [access_token_basic_type.h:50](../../../openharmony/base/security/access_token/interfaces/innerkits/accesstoken/include/access_token_basic_type.h#L50) | cpp | 32 位 tokenID 位域（type/version/renderFlag/dlpFlag 等） |
| 14 | `AccessTokenIDEx` | [access_token.h:110](../../../openharmony/base/security/access_token/interfaces/innerkits/accesstoken/include/access_token.h#L110) | cpp | tokenID + tokenAttr 的 64 位联合体 |
| 15 | `BundlePermissionMgr::InitHapToken` | [bundle_permission_mgr.cpp:848](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_permission_mgr.cpp#L848) | cpp | BMS 侧组装 HapInfo/HapPolicy 并调用 AT（失败重试） |
| 16 | `AccessTokenKit::InitHapToken` | [accesstoken_kit.cpp:137](../../../openharmony/base/security/access_token/interfaces/innerkits/accesstoken/src/accesstoken_kit.cpp#L137) | cpp | 客户端参数校验并 IPC 到 ATM |
| 17 | `VerifyAccessToken` | [accesstoken_kit.cpp:481](../../../openharmony/base/security/access_token/interfaces/innerkits/accesstoken/src/accesstoken_kit.cpp#L481) | cpp | 客户端校验入口：render token 拒绝、opcode 映射、kernel/IPC 分支 |
| 18 | `IsNeedCrossIpc` | [accesstoken_kit.cpp:83](../../../openharmony/base/security/access_token/interfaces/innerkits/accesstoken/src/accesstoken_kit.cpp#L83) | cpp | 普通应用查非自身 token 时强制走 ATM |
| 19 | `GetPermissionFromKernel` | [perm_setproc_c.cpp:123](../../../openharmony/base/security/access_token/interfaces/innerkits/token_setproc/src/perm_setproc_c.cpp#L123) | c | ioctl `/dev/access_token_id` 查权限位图 |
| 20 | `SetSelfTokenID` | [token_setproc.c:92](../../../openharmony/base/security/access_token/interfaces/innerkits/token_setproc/src/token_setproc.c#L92) | c | ioctl 设置调用进程自身 token |
| 21 | `VerifyAccessToken` | [accesstoken_manager_service.cpp:535](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/service/accesstoken_manager_service.cpp#L535) | cpp | ATM 服务端校验：工具 token/普通 token 分派 |
| 22 | `AccessTokenInfoManager::VerifyAccessToken` | [accesstoken_info_manager.cpp:2311](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/permission/accesstoken_info_manager.cpp#L2311) | cpp | 服务端核心校验：monitor/内核缓存/native/HAP 分支 |
| 23 | `GetPermissionFromKernelCache` | [accesstoken_info_manager.cpp:2265](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/permission/accesstoken_info_manager.cpp#L2265) | cpp | 服务端先查内核缓存，未命中再走内存权限表 |
| 24 | `VerifyPermissionStatus` | [permission_data_brief.cpp:867](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/permission/permission_data_brief.cpp#L867) | cpp | 按 tokenID + permCode 查内存授权状态，放行 secComp |
| 25 | `GetCallingTokenID` | [ipc_skeleton.cpp:150](../../../openharmony/foundation/communication/ipc/ipc/native/src/core/framework/source/ipc_skeleton.cpp#L150) | cpp | 服务端从 IPC invoker 取调用者 token |
| 26 | `GetCallerTokenID` | [binder_invoker.cpp:1632](../../../openharmony/foundation/communication/ipc/ipc/native/src/core/invoker/source/binder_invoker.cpp#L1632) | cpp | binder invoker 的调用者 token（无 token 回退 uid） |
| 27 | `SetAppAccessToken` | [appspawn_adapter.cpp:65](../../../openharmony/base/startup/appspawn/modules/common/appspawn_adapter.cpp#L65) | cpp | appspawn 校验 token 类型并按场景换 render token |
| 28 | `AppSpawnReqMsgSetAppAccessToken` | [app_spawn_client.cpp:618](../../../openharmony/foundation/ability/ability_runtime/services/appmgr/src/app_spawn_client.cpp#L618) | cpp | AMS/appmgr 把 token 放进 appspawn 请求 |
| 29 | `GetHapTokenIDEx` | [app_mgr_service_inner.cpp:6253](../../../openharmony/foundation/ability/ability_runtime/services/appmgr/src/app_mgr_service_inner.cpp#L6253) | cpp | 启动前向 ATM 查最新 tokenIDEx |
| 30 | `HapVerify` | [hap_verify.h:55](../../../openharmony/base/security/appverify/interfaces/innerkits/appverify/include/interfaces/hap_verify.h#L55) | cpp | AppVerify 对外验签入口 |
| 31 | `Verify` | [hap_verify_v2.cpp:759](../../../openharmony/base/security/appverify/interfaces/innerkits/appverify/src/verify/hap_verify_v2.cpp#L759) | cpp | HapVerifyV2 文件路径入口 → 调 RandomAccessFile 重载 |
| 32 | `CheckFilePath` | [hap_verify_v2.cpp:790](../../../openharmony/base/security/appverify/interfaces/innerkits/appverify/src/verify/hap_verify_v2.cpp#L790) | cpp | realpath 规范化与 hap/hsp/app 扩展名限制 |
| 33 | `VerifyAppPkcs7` | [hap_verify_v2.cpp:899](../../../openharmony/base/security/appverify/interfaces/innerkits/appverify/src/verify/hap_verify_v2.cpp#L899) | cpp | 解析 PKCS7、证书链与签名校验 |
| 34 | `VerifyAppSourceAndParseProfile` | [hap_verify_v2.cpp:919](../../../openharmony/base/security/appverify/interfaces/innerkits/appverify/src/verify/hap_verify_v2.cpp#L919) | cpp | 信任来源判定 + profile 解析/验签 + appId/fingerprint |
| 35 | `VerifyOrParseHapPermission` | [hap_verify_v2.cpp:1218](../../../openharmony/base/security/appverify/interfaces/innerkits/appverify/src/verify/hap_verify_v2.cpp#L1218) | cpp | SPM 会话复用的验签+权限解析入口 |
| 36 | `BundleVerifyMgr::HapVerify` | [bundle_verify_mgr.cpp:71](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_verify_mgr.cpp#L71) | cpp | BMS 直调验签（扩展优先，回退 libhapverify）并映射错误码 |
| 37 | `CheckMultipleHapsSignInfo` | [bundle_install_checker.cpp:260](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_install_checker.cpp#L260) | cpp | 多 HAP 逐个验签与签名一致性检查 |
| 38 | `CheckSignAndInitSession` | [bundle_spm_manager.cpp:211](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_spm_manager.cpp#L211) | cpp | SPM 开/关的分支：AT 会话验签或本地校验 |
| 39 | `IsEnabled` | [bundle_spm_manager.cpp:146](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_spm_manager.cpp#L146) | cpp | 由 `persist.bms.spm.enable` 决定是否走 AT 验签会话 |
| 40 | `CheckHapSignInfo` | [accesstoken_manager_service.cpp:2773](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/service/accesstoken_manager_service.cpp#L2773) | cpp | ATM 侧验签会话入口（MANAGE_HAP_TOKENID 校验） |
| 41 | `CheckHapSignInfo` | [install_session_manager.cpp:646](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/install_manager/install_session_manager.cpp#L646) | cpp | 安装会话内逐 HAP 验签并缓存 TrustedBundleInfo |
| 42 | `CheckHapsSignInfo` | [hap_sign_verify_manager.cpp:375](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/sign/hap_sign_verify_manager.cpp#L375) | cpp | 经适配器调用 AppVerify |
| 43 | `VerifyHap` | [app_verify_adapter.cpp:27](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/sign/app_verify_adapter.cpp#L27) | cpp | AT 到 AppVerify 的适配器 |
| 44 | `REGISTER_SYSTEM_ABILITY_BY_ID` | [hks_sa.cpp:81](../../../openharmony/base/security/huks/services/huks_standard/huks_service/main/os_dependency/sa/hks_sa.cpp#L81) | cpp | HKS 服务以 SA 3510 注册 |
| 45 | `OnStart` | [hks_sa.cpp:531](../../../openharmony/base/security/huks/services/huks_standard/huks_service/main/os_dependency/sa/hks_sa.cpp#L531) | cpp | HUKS SA 启动：迁目录、Init、发布、升级 |
| 46 | `Init` | [hks_sa.cpp:143](../../../openharmony/base/security/huks/services/huks_standard/huks_service/main/os_dependency/sa/hks_sa.cpp#L143) | cpp | HksService::Init：HksServiceInitialize + Publish |
| 47 | `HksServiceInitialize` | [hks_client_service.c:1251](../../../openharmony/base/security/huks/services/huks_standard/huks_service/main/core/src/hks_client_service.c#L1251) | c | HDI 初始化 + 插件代理初始化 |
| 48 | `HuksAccessModuleInit` | [huks_access.c:40](../../../openharmony/base/security/huks/services/huks_standard/huks_service/main/os_dependency/idl/passthrough/huks_access.c#L40) | c | 打开 HDI 设备并初始化 HUKS HDI 模块 |
| 49 | `ProcessMessage` | [hks_sa.cpp:92](../../../openharmony/base/security/huks/services/huks_standard/huks_service/main/os_dependency/sa/hks_sa.cpp#L92) | cpp | HUKS IPC 消息分发：单段表 + 三段表 |
| 50 | `HKS_IPC_MESSAGE_HANDLER` | [hks_message_handler.h:32](../../../openharmony/base/security/huks/services/huks_standard/huks_service/main/os_dependency/sa/hks_message_handler.h#L32) | c | 生成/导入/导出/删除/签名等单段 handler 表 |
| 51 | `HKS_MSG_INIT` | [hks_message_handler.h:90](../../../openharmony/base/security/huks/services/huks_standard/huks_service/main/os_dependency/sa/hks_message_handler.h#L90) | c | 三段式会话 handler 表（Init/Update/Finish/Abort） |
| 52 | `HksIpcServiceGenerateKey` | [hks_ipc_service.c:800](../../../openharmony/base/security/huks/services/huks_standard/huks_service/main/os_dependency/idl/ipc/hks_ipc_service.c#L800) | c | 生成密钥 IPC 入口（blocklist/身份/跨账号检查） |
| 53 | `HksIpcServiceInit` | [hks_ipc_service.c:1481](../../../openharmony/base/security/huks/services/huks_standard/huks_service/main/os_dependency/idl/ipc/hks_ipc_service.c#L1481) | c | 三段式会话 Init IPC 入口 |
| 54 | `HksIpcServiceFinish` | [hks_ipc_service.c:1588](../../../openharmony/base/security/huks/services/huks_standard/huks_service/main/os_dependency/idl/ipc/hks_ipc_service.c#L1588) | c | 三段式会话 Finish IPC 入口 |
| 55 | `HksServiceGenerateKey` | [hks_client_service.c:442](../../../openharmony/base/security/huks/services/huks_standard/huks_service/main/core/src/hks_client_service.c#L442) | c | core 生成密钥，经 HDI 落地 |
| 56 | `HksServiceExportPublicKey` | [hks_client_service.c:1047](../../../openharmony/base/security/huks/services/huks_standard/huks_service/main/core/src/hks_client_service.c#L1047) | c | 仅导出公钥 |
| 57 | `SensitivePermissionCheck` | [hks_permission_check.cpp:79](../../../openharmony/base/security/huks/services/huks_standard/huks_service/main/os_dependency/idl/ipc/hks_permission_check.cpp#L79) | cpp | HUKS 敏感操作调用 AccessToken 校验权限 |
| 58 | `HksGetProcessInfoForIPC` | [hks_response_samgr.c:71](../../../openharmony/base/security/huks/services/huks_standard/huks_service/main/os_dependency/idl/ipc/hks_response_samgr.c#L71) | c | 从 IPC 上下文取调用者 processName/userId |
| 59 | `HksCheckAcrossAccountsPermission` | [hks_permission_check.cpp:199](../../../openharmony/base/security/huks/services/huks_standard/huks_service/main/os_dependency/idl/ipc/hks_permission_check.cpp#L199) | cpp | 跨用户访问密钥的权限校验 |
| 60 | `HKS_KEY_STORE_PATH` | [hks_file_operator.h:30](../../../openharmony/base/security/huks/utils/file_operator/hks_file_operator.h#L30) | h | 密钥存储路径宏（maindata/bakdata） |
| 61 | `OnStart` | [sandbox_manager_service.cpp:121](../../../openharmony/base/accesscontrol/sandbox_manager/services/sandbox_manager/main/cpp/src/service/sandbox_manager_service.cpp#L121) | cpp | 沙箱服务启动：Initialize + Publish |
| 62 | `Initialize` | [sandbox_manager_service.cpp:770](../../../openharmony/base/accesscontrol/sandbox_manager/services/sandbox_manager/main/cpp/src/service/sandbox_manager_service.cpp#L770) | cpp | PolicyInfoManager 初始化 + 订阅公共事件 |
| 63 | `CheckPermission` | [sandbox_manager_service.cpp:1120](../../../openharmony/base/accesscontrol/sandbox_manager/services/sandbox_manager/main/cpp/src/service/sandbox_manager_service.cpp#L1120) | cpp | 沙箱服务接口的 token 权限校验 |
| 64 | `SetPolicyToMac` | [mac_adapter.cpp:342](../../../openharmony/base/accesscontrol/sandbox_manager/services/sandbox_manager/main/cpp/src/mac/mac_adapter.cpp#L342) | cpp | 把共享规则经 ioctl 下发 `/dev/dec` |
| 65 | `definePermissions` | [permission_definitions.json:2](../../../openharmony/base/security/access_token/services/accesstokenmanager/permission_definitions.json#L2) | json | 全部权限点定义的唯一源文件 |
| 66 | `IsDefinedPermissionInner` | [permission_map.cpp:127](../../../openharmony/base/security/access_token/frameworks/common/src/permission_map.cpp#L127) | cpp | 运行期判断权限名是否已定义且启用 |
| 67 | `permission_definition_config` | [BUILD.gn:25](../../../openharmony/base/security/access_token/services/accesstokenmanager/BUILD.gn#L25) | gn | 权限定义 JSON 的预置安装目标 |
| 68 | `permission_definition_parse` | [BUILD.gn:38](../../../openharmony/base/security/access_token/frameworks/common/BUILD.gn#L38) | gn | 由 JSON 生成 permission_map_constant.h |
| 69 | `checkAccessToken` | [@ohos.abilityAccessCtrl.ets:214](../../../openharmony/base/security/access_token/frameworks/ets/ani/accesstoken/ets/@ohos.abilityAccessCtrl.ets#L214) | ets | ArkTS 侧权限校验 API |
| 70 | `CheckAccessTokenExecute` | [ani_ability_access_ctrl.cpp:288](../../../openharmony/base/security/access_token/frameworks/ets/ani/accesstoken/src/ani_ability_access_ctrl.cpp#L288) | cpp | ANI 实现，转 AccessTokenKit::VerifyAccessToken |
| 71 | `CheckAccessToken` | [napi_atmanager.cpp:571](../../../openharmony/base/security/access_token/frameworks/js/napi/accesstoken/src/napi_atmanager.cpp#L571) | cpp | NAPI 实现，旧 JS 接口入口 |
| 72 | `NATIVE_TOKEN_CONFIG_FILE` | [json_parse_loader.cpp:75](../../../openharmony/base/security/access_token/services/common/json_parse/src/json_parse_loader.cpp#L75) | cpp | 原生进程 token 定义文件路径 |

## 5. 多语言/多进程边界说明

- **ArkTS/Ts 与 C++ 成对**：App 通过 `@ohos.abilityAccessCtrl` 的 [@ohos.abilityAccessCtrl.ets:214](../../../openharmony/base/security/access_token/frameworks/ets/ani/accesstoken/ets/@ohos.abilityAccessCtrl.ets#L214) `checkAccessToken` 发起查询，进入 ANI 层 [ani_ability_access_ctrl.cpp:288](../../../openharmony/base/security/access_token/frameworks/ets/ani/accesstoken/src/ani_ability_access_ctrl.cpp#L288) `CheckAccessTokenExecute`，最终落到 C++ 的 `AccessTokenKit::VerifyAccessToken`；旧 JS 体系走 [napi_atmanager.cpp:571](../../../openharmony/base/security/access_token/frameworks/js/napi/accesstoken/src/napi_atmanager.cpp#L571) `NapiAtManager::CheckAccessToken`。HUKS 的 `generateKey/importKey/generateKeyItem` 由 NAPI 注册（[huks_napi.cpp:777](../../../openharmony/base/security/huks/interfaces/kits/napi/src/huks_napi.cpp#L777)），进入 C/C++ 的 HksIpcService*。
- **进程边界（谁在哪个进程、IPC 在哪）**：
  - `accesstoken_service`（uid `access_token`，SA 3503，lib `libaccesstoken_manager_service.z.so`）：`AccessTokenManagerService` / `AccessTokenInfoManager` / `PermissionManager`，经 Binder IPC 接收 `AccessTokenManagerClient`/`AccessTokenKit` 调用；
  - `foundation`（SA 401 BMS + AMS）：BMS 调 `AccessTokenKit::InitHapToken`/`CheckHapSignInfo`/`VerifyAccessToken`，AMS 调 `GetHapTokenIDEx`；`libhapverify` 被直接链进 BMS（同进程）；
  - `huks_service`（uid `huks_server`，SA 3510，lib `libhuks_service.z.so`）：`HksService` / `HksIpcService*` / `HksService*`（core），客户端通过 Hks IPC code 调用；
  - `sandbox_manager_service`（uid `sandbox_manager`）：`SandboxManagerService`，并把规则经 ioctl 下发内核 DEC；
  - `appspawn`（uid root）：解析 TLV 消息后 `SetSelfTokenID` 写内核，再 fork/exec 应用；
  - 应用进程：exec 后持有内核 token，权限查询多数只做 ioctl，跨 IPC 时才到 ATM。
  - **内核边界**：`/dev/access_token_id` ioctl 协议在用户态 [setproc_common.h:26](../../../openharmony/base/security/access_token/interfaces/innerkits/token_setproc/include/setproc_common.h#L26)（`SET_TOKENID`/`GET_PERMISSION`）与 `/dev/dec` ioctl 协议在 [mac_adapter.cpp:40](../../../openharmony/base/accesscontrol/sandbox_manager/services/sandbox_manager/main/cpp/src/mac/mac_adapter.cpp#L40)（`SET_POLICY` 等）。
- **单一 C/C++ 侧但跨进程的边界**：BMS→ATM（InitHapToken/CheckHapSignInfo/VerifyAccessToken）、app→ATM（权限查询回退）、app→HUKS（密钥操作）均经 IPC；其中 IPC 框架如何携带调用者 token 由 FLOW-03 解释，本文只在 3.4 给出交接锚点。

## 6. 跨子系统协作与设计取舍

- **access_token 与 bundlemanager（FLOW-04）**：BMS 是 token 的“生产者调用者”和“权限校验消费者”。接口分层清晰：BMS 组装 `HapInfoParams/HapPolicyParams`（应用字段与权限声明），ATM 只接受已校验合法的结构化参数并做权限定义匹配/落库。取舍是把“权限名合法性/授权级别/ACL”全部收口在 access_token，BMS 不知道权限语义，只透传。SPM 分支进一步把验签与权限策略合并到 ATM 会话，换取安装期减少重复读包，但把“验签”耦合进 access_token 安装会话（在 access_token.gni 中 `IS_SUPPORT_HAP_RUNNING` + appverify 依赖决定是否启用）。
- **access_token 与 appverify**：AppVerify 是纯密码学/内容校验库，不感知安装状态；是否信任、能否安装由 ATM/BMS 判断。错误码映射集中在 `BundleVerifyMgr::ConvertHapVerifyResultCode` 与 `HAP_VERIFY_ERR_MAP`，避免错误码泄漏 AppVerify 内部枚举。
- **access_token 与 HUKS**：HUKS 反向依赖 AccessToken，用 `VerifyAccessToken` 做敏感操作/跨账号判定；自己不做权限名单，减轻密钥服务复杂度。代价是 HUKS 需要处理“异步工作线程无 IPC 上下文”的问题（代码中 `HksGetEffectiveCallingTokenId` 先用线程槽 override 再回退 IPCSkeleton）。
- **HUKS 与 HDF/HDI**：服务侧只到 `HuksHdi*` 抽象接口，算法与安全存储由厂商/驱动完成，使同一份 HUKS core 可适配 TEE/软实现/外部密钥；代价是服务层无法从本仓确认根密钥保护级别（详见 unverifiable）。
- **hardening/一致性的取舍**：`InitHapToken`/`DeleteToken`/`CheckHapSignInfo` 都要求 `MANAGE_HAP_TOKENID` 或 root，且 `VerifyAccessToken` 在内核缓存与 ATM 内存表之间保持一致（启动时从 DB 重建、异步核对）；代价是启动阶段服务需要等待验签完成才对外承诺 token 可信（`HandleVerifyFinished`）。
- **standard 与 lite 差异**：本文只写 standard（`base/security/access_token` 服务 + `huks_service` + `libhapverify`）；lite 版（huks_lite、lite 的 JSON/文件存储）在 `base/security/huks` 内另有目录，使用不同的 `HKS_KEY_STORE_PATH` 分支（`HKS_L1_SMALL`/`_STORAGE_LITE_`），不纳入本文结论。

## 7. 与其他流程的衔接

- **H-TOKEN-TO-ALL（与 FLOW-04）**：BMS 的安装入口 [Install](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_installer.cpp#L102) 依赖 ATM 已经启动并发布（`Initialize` 恢复 token 数据和验签状态）；安装过程中 BMS 调 `BundleVerifyMgr::HapVerify`/AT `CheckHapSignInfo` 验签、调 `BundlePermissionMgr::InitHapToken` 建 token，均以本文 3.1/3.2/3.5 为前提。
- **H-TOKEN-TO-ALL（与 FLOW-03）**：所有跨进程调用经 [ipc_object_proxy.cpp:188](../../../openharmony/foundation/communication/ipc/ipc/native/src/core/framework/source/ipc_object_proxy.cpp#L188) `SendRequest`；服务端通过 `IPCSkeleton::GetCallingTokenID()` 拿调用者 token，再在 [accesstoken_manager_service.cpp:535](../../../openharmony/base/security/access_token/services/accesstokenmanager/main/cpp/src/service/accesstoken_manager_service.cpp#L535) `VerifyAccessToken` 判权，因此本文的权限校验是 FLOW-03 每个 IPC 服务的安全前提。
- **H-TOKEN-TO-ALL（与 FLOW-05）**：应用启动时 AMS/appmgr 用 `GetHapTokenIDEx` 取 token，经 [app_spawn_client.cpp:618](../../../openharmony/foundation/ability/ability_runtime/services/appmgr/src/app_spawn_client.cpp#L618) `AppSpawnReqMsgSetAppAccessToken` 交给 appspawn，再由 `SetAppAccessToken` 写入进程；FLOW-05 的 Ability 启动链因此天然携带本文创建的 token。

## 8. open_questions

1. **HUKS HDI 后端**：只确认服务侧经 `HuksAccessModuleInit`/`HuksAccess*` 调 `libhuks_hal` 的 `HksCreateHuksHdiDevice`，但 `HuksHdi*` 的厂商实现不在已 checkout 的 `base/security/huks` 中（可能是 `drivers` 或产品私有仓），根密钥在 TEE/软实现/RKC 的落点无法从本仓确认；`HUKS_ENABLE_*`/`HUKS_USE_RKC_IN_STANDARD` 等条件编译的实际取值也取决于产品构建参数。
2. **内核 `/dev/access_token_id` 驱动**：checkout 内只找到用户态 ioctl 协议（`token_setproc.c`/`perm_setproc_c.cpp`）与 `kernel/linux/common_modules/dec` 下的样例头；`access_token_id` 驱动源码本体未在已 checkout 目录中找到，内核侧 token 表/权限位图结构、`load_access_token_id` 启动命令的实际行为无法验证（`access_token.cfg` 的 `pre-init` 有 `load_access_token_id` 命令）。
3. **huks_service 用 `.cfg` 还是 `.rc`**：两份文件同时存在且字段不同（`.cfg` 的 uid 为 `huks_server`，`.rc` 的 `user system`）；本机没有 init 实际加载记录，无法确认目标产品生效的是哪个。
4. **`persist.bms.spm.enable` 的实际值**：默认 true（`GetBoolParameter(..., true)`），但可由产品参数覆盖；没有 out/ 与产品配置，无法确认目标镜像实际走哪个验签分支。
5. **`permission_definitions.json` 的安装位置**：GN 中 `relative_install_dir = "access_token"`，按 `ohos_prebuilt_etc` 惯例对应 `/system/etc/access_token/`，但未实跑构建验证；运行期是否读取该 JSON 还是只用编译期生成的 opcode 表，核心判定代码中只看到编译期映射（`permission_map.cpp` 引用 `permission_map_constant.h`），安装副本的用途未完全确认。
6. **启动期验签与对账**：`BootVerifyScheduler` 与 `ReconcileVerifyWorker` 在 `IS_SUPPORT_HAP_RUNNING` 下的协同流程（`HandleVerifyFinished` 等待对账 worker，超时 300s 重试）只读到入口与回调，未读完全部对账逻辑；该宏由 `global_parts_info.security_appverify` 决定，实际产品是否启用未确认。
7. **HapVerify Fast 路径**：`VerifyOrParseHapPermission` 在 `VerifyType::Fast` 时基于 `BootstrapInfo` 缓存只重解析变化的块；本次只锚到入口，Fast 与 All 的分支条件、缓存失效边界未展开。
8. **Verification 的 `appProvisionType`/debug 规则**：`InitHapToken` 里 `isDebugGrant`、`preAuthorizationInfo` 对最终 GRANTED 的影响（`InitPermState` 中 needGrantForDebug）只读了一部分，完整授权优先级（系统固定/用户固定/预授权/ACL）未逐条核完。
