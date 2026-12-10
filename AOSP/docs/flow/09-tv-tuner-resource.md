---
doc_id: TIF-02
title: Tuner 硬件资源仲裁（TunerResourceManager）
owner: tv-tuner
status: done
confidence: high
scope_in:
  - TunerResourceManagerService 的资源模型与句柄编码
  - UseCasePriorityHints 优先级模型（前台/后台双值）
  - Frontend / Demux / LNB / CAS / CiCam 的请求、抢占、释放
  - ClientProfile 记账与 Frontend 共享、所有权转移
  - Client 死亡回收与 onReclaimResources 回调
  - TRM 与 TvInputManagerService、TunerService/HAL 的边界
scope_out:
  - TvInputInfo 管理、Session 生命周期（TIF-01 / 08-tv-input-framework.md）
  - Tuner HAL 内部实现与 vendor 驱动（TIF-03 / 10-tv-playback-hdmi.md）
  - TvView 渲染链路、HDMI/CEC（TIF-03）
entry_anchor: "TunerResourceManagerService @ frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java:70"
exit_anchor: "TunerService::openFrontend @ frameworks/av/services/tuner/TunerService.cpp:172"
handoff:
  - peer: TIF-01
    direction: in
    anchor_id: "H-TIF-TO-TUNER"
    from: "TvInputService Session 需要 Tuner 硬件资源（Tuner 实例化、applyFrontend/applyDemux）"
    to:   "TunerResourceManager.requestFrontend / requestDemux / requestLnb 被调用"
  - peer: TIF-03
    direction: out
    anchor_id: "H-TUNER-TO-HAL"
    from: "TRM 仲裁通过，返回 Frontend/Demux 句柄（handle 高 8 位为资源类型，16-23 位为 HAL id）"
    to:   "TunerService::openFrontend 经 ITuner HAL openFrontendById 物理打开"
open_questions:
  - "ro.tuner.lazyhal=true 时 TRM 不设置 tuner.server.enable，mediatuner 是否启动取决于厂商 rc/init 配置，本树内无法确定实际时序。"
  - "vendor/etc/tunerResourceManagerUseCaseConfig.xml 属于 vendor 分区，本树无样例，厂商可整体覆盖 103-107 的默认优先级。"
  - "CasResource 抢占路径中 releaseLowerPriorityClientCasResources（TunerResourceManagerService.java:2241）为空实现，CAS 超限时的回收策略未落地。"
  - "TRM 不校验 use case 合法性（TunerResourceManager.java:123 有 TODO），未定义 use case 会落到默认 150/50 而非报错。"
  - "TIF-01 侧 Tuner 实例与 TvInputService Session 的绑定关系由 TIMS.getClientPid 提供，Session 未注册时返回 UNKNOWN_CLIENT_PID，此时前台判定恒为 false。"
---

## 1. 一句话总览

TunerResourceManager（下称 TRM）是跑在 system_server 里的**纯逻辑资源仲裁器**：它维护 Frontend / Demux / LNB / CAS Session / CiCam 五类资源的「句柄 → 属主」账本，按 use case 优先级（前台/后台两套数值）决定「谁拿到句柄、谁被抢走」，但**从不打开任何硬件**——真正的 `openFrontendById` 发生在 `frameworks/av/services/tuner`，TRM 只把 HAL 上报的资源清单记成账，再把一个编码过的 handle 交给上层去开。

服务本身极小：`onStart` 只做三件事——解析优先级配置、置 `tuner.server.enable`、挂接 media resource manager 的死亡通知（[`TunerResourceManagerService.java:140-173`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java#L140-L173)）。它没有 boot phase、没有持久化、没有定时器，全部状态在内存里，重启即归零。

## 2. 时序图

一次完整的**抢占**过程（前台 LIVE 抢走后台 BACKGROUND 的 Frontend）。注意抢占用的是**同步反向调用**：TRM 在 Binder 线程里阻塞等待被抢方执行完 `onReclaimResources`。

![09-tv-tuner-resource 流程图 1](./images/09-tv-tuner-resource-fig1.png)

<details>
<summary>mermaid 源码（点击展开，手机端可不看）</summary>

```mermaid
sequenceDiagram
    autonumber
    participant App as "App / Tuner(LIVE)"
    participant TRM as "TRM BinderService"
    participant Inner as "requestFrontendInternal"
    participant Prof as "ClientProfile / mFrontendResources"
    participant Vic as "被抢方 Tuner(BACKGROUND)"
    participant HAL as "TunerService (av)"

    Note over App,TRM: 前置：Tuner 构造时已 registerClientProfile，clientId 已分配
    App->>TRM: requestFrontend(request{clientId, frontendType})
    TRM->>TRM: enforceTunerAccessPermission("requestFrontend") :288
    TRM->>TRM: enforceTrmAccessPermission("requestFrontend") :289
    TRM->>TRM: synchronized(mLock) :294
    TRM->>Prof: checkClientExists(clientId) :295
    TRM->>Prof: getInUseFrontendHandles().isEmpty() :301
    Note right of Prof: 非空则直接 return false，要求先 release
    TRM->>Inner: requestFrontendInternal(request, handle) :306

    Inner->>Prof: clientPriorityUpdateOnRequest(requestClient) :1017
    Note right of Prof: 按当前前台/后台状态刷新 priority = fg|bg
    Inner->>Inner: currentLowestPriority = MAX_CLIENT_PRIORITY+1 :1021

    loop 遍历 mFrontendResources 全部条目 :1025
        Inner->>Prof: fr.isInUse()?
        alt 空闲
            Inner->>Prof: isFrontendMaxNumUseReached(type)? :1032
            Note right of Prof: 达到上限则跳过，但仍继续找抢占候选
            Inner->>Inner: 独占组为空优先授予 :1036
        else 已被占用
            Inner->>Prof: getFrontendHighestClientPriority(owner) :1048
            Note right of Prof: owner 与其所有 sharee 取最高优先级
            Inner->>Inner: 记录 currentLowestPriority 与候选 handle :1060
        end
    end

    alt 找到空闲 frontend
        Inner->>Prof: updateFrontendClientMappingOnNewGrant() :1072
        Note right of Prof: setOwner + usedNums+1 + useFrontend + 独占组连带 + setPrimaryFrontend
        Inner-->>TRM: true, handle[0] = 空闲句柄
    else 全部占用，比较优先级
        Inner->>Inner: requester.priority > lowest || (== && 同进程) :1078
        Inner->>Vic: reclaimResource(ownerClientId, FRONTEND) :1081
        activate Vic
        Vic->>Vic: onReclaimResources() :333
        Vic->>Vic: releaseAll() :339
        Note right of Vic: 先 CiCam 再 Frontend/LNB/Descrambler/Filter/Demux :978
        Vic->>TRM: releaseFrontend / releaseDemux / releaseLnb ...
        deactivate Vic
        TRM->>Prof: clearAllResourcesAndClientMapping(victim) :1837
        alt 回收成功
            Inner->>Prof: updateFrontendClientMappingOnNewGrant() :1087
            Inner-->>TRM: true, handle[0] = 被腾出的句柄
        else 回收失败（回调 RemoteException）
            Inner-->>TRM: false :1084
        end
    else 无人可抢
        Inner-->>TRM: false :1092
    end

    TRM-->>App: boolean granted
    opt granted
        App->>HAL: nativeOpenFrontendByHandle(handle) :1387
        HAL->>HAL: getResourceIdFromHandle(handle) 取 HAL id :104
        HAL->>HAL: ITuner::openFrontendById(id) :176
    end
```

</details>

## 3. 分阶段详解

### 3.1 阶段零：服务起来之前，资源清单从哪来

TRM 自己不探测硬件。它启动时只 `publishBinderService("tv_tuner_resource_mgr")`（`:142`，服务名见 [`Context.java:5870`](../../../../../AOSP/aosp/frameworks/base/core/java/android/content/Context.java#L5870)），然后解析优先级配置（`:147`）。

资源清单由 **native 侧反向推给 TRM**：

- `TunerService` 构造函数末尾直接调 `updateTunerResources()`（[`TunerService.cpp:68`](../../../../../AOSP/aosp/frameworks/av/services/tuner/TunerService.cpp#L68)）；
- `updateTunerResources()` 把 `getTRMFrontendInfos()` / `getTRMDemuxInfos()` / `getTRMLnbHandles()` 汇总后交给 `TunerHelper`（[`TunerService.cpp:292-295`](../../../../../AOSP/aosp/frameworks/av/services/tuner/TunerService.cpp#L292-L295)）；
- `TunerHelper::updateTunerResources` 通过 `AServiceManager_waitForService("tv_tuner_resource_mgr")` 拿到 TRM 的 binder，同步调 `setFrontendInfoList` / `setLnbInfoList` / `setDemuxInfoList`（[`TunerHelper.cpp:75-101`](../../../../../AOSP/aosp/frameworks/av/services/tuner/TunerHelper.cpp#L75-L101)）；
- TRM 侧落到 `setFrontendInfoListInternal`（`:863`）、`setDemuxInfoListInternal`（`:900`）、`setLnbInfoListInternal`（`:935`）。

`setFrontendInfoListInternal` 用的是**增量对账**算法：先把现有 handle 全塞进 `updatingFrontendHandles`，HAL 上报的逐个 `remove`，剩下没被 remove 的就是 HAL 已经消失的资源，一律 `removeFrontendResource`（`:893-896`）。这就是热插拔/前端掉线时 TRM 账本能自愈的原因。

**为什么这样设计**：TRM 在 Java 层、HAL 在 native 层，让 native 主动 push（而不是 Java 去 pull）可以避免 TRM 启动早于 tuner service 的时序问题——TRM 先起并发布服务，tuner service 后起时 `waitForService` 一定能拿到。

### 3.2 阶段一：Client 注册与 clientId 分配

任何要拿资源的进程必须先注册，返回一个 **clientId**（与资源 handle 无关的独立序列）：

- 入口 `registerClientProfile`（`:177`），实现在 `registerClientProfileInternal`（`:708`）；
- clientId 来源是单调自增的 `mNextUnusedClientId++`（`:720`），**永不复用**，`INVALID_CLIENT_ID = -1`（`:74`）；
- pid 解析有两条路（`:722-724`）：`profile.tvInputSessionId == null` 时用 `Binder.getCallingPid()`；否则调 `mTvInputManager.getClientPid(sessionId)`——即 **TvInputService Session → 真实 TV App pid** 的映射由 TIF-01 侧提供（[`TvInputManagerService.java:2817`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L2817)）；
- 初始优先级立刻算一次：`getClientPriority(profile.useCase, checkIsForeground(pid))`（`:741`）；
- 同时 `linkToDeath` 挂上回收监听（`:1777-1795`）。

真实注册者只有两个（其余都是测试）：

| 注册者 | 位置 | use case 来源 |
| --- | --- | --- |
| `Tuner` | [`Tuner.java:381`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/tuner/Tuner.java#L381) | 构造函数入参 `useCase` |
| `MediaCas` | [`MediaCas.java:873`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/MediaCas.java#L873) | 构造函数入参 `priorityHint` |

`TvInputManagerService` **不注册** client（grep 无 `registerClientProfile`），它只提供 pid 查询与优先级查询两个只读能力，见 3.8。

### 3.3 阶段二：权限检查（两道门）

每个 request/release 入口都是固定两道（以 `requestFrontend` 为例，`:288-289`）：

```
enforceTunerAccessPermission("requestFrontend")  → android.permission.ACCESS_TV_TUNER
enforceTrmAccessPermission("requestFrontend")    → android.permission.TUNER_RESOURCE_ACCESS
```

实现分别在 `:2364` 与 `:2359`。注意前者用 `enforceCallingPermission`（强制要求调用方自己持有），后者用 `enforceCallingOrSelfPermission`（system_server 自身持有也算）——因为 TRM 的调用方全是 system 侧（Tuner framework、MediaCas），`TUNER_RESOURCE_ACCESS` 的保护级别是 `signature|privileged|vendorPrivileged`（[`AndroidManifest.xml:5447`](../../../../../AOSP/aosp/frameworks/base/core/res/AndroidManifest.xml#L5447)），第三方 App 拿不到。

随后 `synchronized (mLock)`（`:294`）——**整段仲裁在全局单锁内完成**，这是后文所有并发结论的基础。

`requestDescrambler` 额外要求 `ACCESS_TV_DESCRAMBLER`（`:391`），因为 descrambler 实际不做仲裁（见 3.5）。

### 3.4 阶段三：空闲资源查找 + 优先级比较（核心循环）

`requestFrontendInternal`（`:1006`）的结构是「一次遍历，两件事同时做」：

**A. 找空闲资源**（`:1029-1044`）

- 类型必须匹配 `request.frontendType`；若请求指定了 `desiredId`（非 `DEFAULT_DESIRED_ID`），还要求 id 精确匹配（`:1024-1028`）；
- 空闲资源还要过一道「最大可用数」闸门：`isFrontendMaxNumUseReached(type)`（`:1032`）为真时**跳过该资源**，但**不 break**——因为还要继续找抢占候选。这个细节很关键：`setMaxNumberOfFrontends` 是用来做「线缆未接时禁用某类 frontend」的软开关（[`TunerResourceManager.java:421-422`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/tunerresourcemanager/TunerResourceManager.java#L421-L422) 注释），被禁用的空闲资源不能给，但可以被别人占着然后被抢；
- 独占组优先：独占组成员为空的空闲 FE 优先授予（`:1036`），全都带独占组时退化为「handle 小的优先」（`:1039-1044`）。独占组语义见 [`FrontendResource.java:38`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/FrontendResource.java#L38)——同组 FE 共享同一硬件模块，不能同时使用。

**B. 找「最低优先级占用者」**（`:1045-1065`）

- 只在「还没找到空闲资源」时才记录候选（`grantingFrontendHandle == INVALID` 的前置条件）；
- 优先级不是 owner 一个人的，而是 `getFrontendHighestClientPriority(ownerClientId)`（`:1048`）——取 owner **及其所有 sharee 中的最高值**（`:1960-1978`）。否则会出现「A 把 FE 共享给高优先级 B，C 以中等优先级把 A 抢掉，连带把 B 也打断」的错误；
- 一个易漏的二次校验（`:1050-1058`）：如果候选 FE 的类型 ≠ 其 owner 的 **primary frontend** 类型，且该类型已达最大可用数，则跳过。含义是「这块 FE 只是被连带授予的独占组成员，不是主用资源」，不能把它当作可抢对象。

**C. 判定与抢占**（`:1076-1090`）

```java
if (candidate != INVALID
    && (requester.getPriority() > lowest
        || (requester.getPriority() == lowest && isRequestFromSameProcess))) {
    if (!reclaimResource(ownerId, TUNER_RESOURCE_TYPE_FRONTEND)) return false;
    handle[0] = candidate;  updateFrontendClientMappingOnNewGrant(...);  return true;
}
return false;
```

三个判定要点：

1. **严格大于**才算赢。相等时必须靠 `isRequestFromSameProcess`（同一 pid）才允许——这是为了允许同一进程内的新 Tuner 实例替换旧实例（旧实例可能已经泄漏未释放），同时禁止跨进程互相踩。
2. `isRequestFromSameProcess` 是在**记录候选时一起算的**（`:1062-1063`），用的是候选 owner 的 pid，不是最终句柄的 pid。
3. `currentLowestPriority` 初值取 `MAX_CLIENT_PRIORITY + 1 = 1001`（`:1021`，常量在 `:75`）。所以优先级上限被隐含限定在 1000。

### 3.5 阶段四：五类资源各自的仲裁差异

| 资源 | 请求入口 | 内部实现 | 仲裁粒度 | 备注 |
| --- | --- | --- | --- | --- |
| Frontend | `:286` | `:1006` | 单个句柄 | 有独占组、有 max-usable 上限、优先级取 sharee 最高 |
| Demux | `:372` | `:1435` | 单个句柄 | 按 capacity 最少优先；无资源时退化为假句柄 |
| LNB | `:438` | `:1195` | 单个句柄 | 最简单：无独占组、无上限、first-fit |
| CAS Session | `:406` | `:1251` | 按 systemId 计数 | 每 client 可持多 session |
| CiCam | `:422` | `:1304` | 按 ciCamId 计数 | 继承 CasResource |
| Descrambler | `:389` | `:1552` | 不仲裁 | 直接发假句柄，恒 true |

**Demux 的特殊退化**（`:1443-1448`）：若 `mDemuxResources` 为空（Tuner 2.0 及以下，或硬件不支持 `openDemuxById`），TRM **不做任何记账**，直接 `generateResourceHandle(DEMUX, 0)` 返回 true。`releaseDemux` 也对称地在 `mDemuxResources.size() == 0` 时直接 return（`:495`）。所以在老 Tuner 版本上 demux 完全没有互斥保护——这是版本差异，不是 bug。

**Demux 的选优策略**与 Frontend 不同（`:1468-1509`）：空闲时选 **`getNumOfCaps()` 最小**的那块（够用就好，把能力强的留给别人）；抢占时同优先级下也优先抢 capacity 最小的。`hasSufficientCaps` 用位掩码判断（[`DemuxResource.java:47`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/DemuxResource.java#L47)），`getNumOfCaps` 数 1 的个数（`:54`）。

**CAS / CiCam** 用的是计数模型（[`CasResource.java:39`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/CasResource.java#L39) 的 `mOwnerClientIdsToSessionNum`）：同一个 client 开多个 session 会累加计数，`isFullyUsed()`（`:59`）看的是剩余配额是否为 0。抢占时遍历 owner 集合找最低优先级者（`:1276-1285`），但 `releaseLowerPriorityClientCasResources`（`:2241`）是空实现 —— CAS 的「抢哪个 session」策略没落地，只能整客户端回收。

### 3.6 阶段五：分配句柄（handle 编码）

这里有**两套 handle 生成器**，用途完全不同，必须分清：

**（1）HAL 侧生成的资源 handle**（Frontend / Demux / LNB 的主路径）

`TunerHelper::getResourceHandleFromId`（[`TunerHelper.cpp:108`](../../../../../AOSP/aosp/frameworks/av/services/tuner/TunerHelper.cpp#L108)）：

```c
(resourceType & 0xff) << 24 | (id << 16) | (sResourceRequestCount++ & 0xffff)
```

- bit 24-31：资源类型（0=FE, 1=Demux, 2=Descrambler, 3=LNB, 4=CAS, 5=CiCam，见 [`TunerResourceManager.java:86-92`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/tunerresourcemanager/TunerResourceManager.java#L86-L92)）；
- bit 16-23：**HAL 侧资源 id**（`getFrontendIds` 拿到的那个 id）；
- bit 0-15：自增序号，仅用于让每次请求的 handle 不同。

TRM 收到后原样存进 `mFrontendResources`（`setFrontendInfoListInternal`），授予时**原样返回**（`:1071`）。

**（2）TRM 自己生成的 handle**（CAS / CiCam / Descrambler / Demux 退化路径）

`generateResourceHandle`（`:2336`）用的是**同一套位布局**，但序号来自 TRM 自己的 `mResourceRequestCount`（`:119`）。

两侧布局一致不是巧合——`TunerService::openFrontend` 就是靠 `TunerHelper::getResourceIdFromHandle`（[`TunerHelper.cpp:104`](../../../../../AOSP/aosp/frameworks/av/services/tuner/TunerHelper.cpp#L104)，掩码 `0x00ff0000 >> 16`）把 id 抠出来喂给 HAL 的。TRM 只当「handle 的搬运工」，它甚至不需要理解 id 的语义。

反解与校验：`getResourceIdFromHandle`（`:2344`）、`validateResourceHandle`（`:2351`，只校验高 8 位类型是否匹配）。

**为什么这么设计**：TRM 在 Java、HAL 在 native，双方对「资源」的表示必须能跨 Binder 传且能反解。用一个 int 编码三元组，避免额外的 parcelable 映射表，代价是每类资源只剩 8 bit id（≤255 个）与 16 bit 序号。

### 3.7 阶段六：抢占的通知链路与失败语义

`reclaimResource`（`:1799`）是全篇唯一会**从 system_server 反向调用 App** 的地方，也是唯一允许阻塞 Binder 线程的地方：

1. `Binder.allowBlockingForCurrentThread()`（`:1807`）——注释明确说「资源回收必须串行」，并声明该出站事务由持有 `TUNER_RESOURCE_ACCESS` 的 system app 承担，走完整 GMS 认证；
2. **先回收共享者**：遍历受害者的 `getShareFeClientIds()`，逐个 `onReclaimResources()` 并 `clearAllResourcesAndClientMapping`（`:1816-1825`）。顺序很重要——共享者先放手，owner 才能干净地释放；
3. 再回收受害者本体：`mListeners.get(reclaimingClientId).getListener().onReclaimResources()`（`:1832`）；
4. 任一步抛 `RemoteException` → 记日志并 `return false`（`:1820-1823`、`:1833-1836`）；
5. 成功则 `clearAllResourcesAndClientMapping(profile)`（`:1837`）清账。

被抢方的响应链路（以 Tuner 为例）：

```
onReclaimResources() :333
  → releaseAll() :339            // 顺序：CiCam → Frontend → LNB → Descrambler → Filter → Demux (:978)
  → mHandler.sendMessage(MSG_RESOURCE_LOST) :340
  → OnResourceLostListener.onResourceLost(Tuner) :1099
```

**注意这是异步的**：`onReclaimResources` 里只做「释放」这个同步动作，把「通知 App」这件事 post 到 handler（`:340`）。所以 TRM 拿到 true 时，App 的业务层可能还没感知到丢资源。

抢占失败的三种表现：

- 优先级不够 → `requestFrontendInternal` 走到 `:1092` return false，上层 `Tuner.applyFrontend` 返回 `RESULT_UNAVAILABLE`（[`Tuner.java:2711`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/tuner/Tuner.java#L2711) 的 `checkResource` 链）；
- 优先级够但受害者回调失败 → `:1084` return false，句柄保持 `INVALID_RESOURCE_HANDLE`（初值在 `:1011`）；
- 前置条件不满足（client 未注册 `:295`、已有 FE 未释放 `:301`）→ 也是 false，且只打日志不抛异常。

与 Demux/LNB/CAS 的差异：这三者前置校验失败会 **throw RemoteException**（`:381`、`:447`、`:500`），Frontend 则是 return false。同类 API 的失败语义不统一，调用方必须区别对待。

### 3.8 阶段七：释放、共享、所有权转移

**释放**：`releaseFrontend`（`:455`）先校验 handle 类型（`:458`），再校验调用者确实是 owner **或** owner 的 sharee（`:471-478`），然后 `releaseFrontendInternal`（`:1386`）——若释放者是 owner，先把所有 sharee 全部 `reclaimResource` 掉（`:1393-1397`），再 `clearFrontendAndClientMapping`（`:1399`）。

**共享**：`shareFrontend`（`:334`）→ `shareFrontendInternal`（`:1096`）。语义是「self 放弃自己的 FE，改为共享 target 的 FE」：先解绑旧的 sharee 关系，再把 target 的所有 in-use handle 复制给 self，最后双向登记（`setShareeFeClientId` / `shareFrontend`）。所以一个 Tuner 实例同时只能有一个 sharee 关系（`mShareeFeClientId` 是单值，[`ClientProfile.java:87`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/ClientProfile.java#L87)），但一个 owner 可以有多个 sharee（`mShareFeClientIds` 是 Set，`:80`）。

**转移**：`transferOwner`（`:355`）→ `transferOwnerInternal`（`:1180`），支持 FRONTEND / FRONTEND_CICAM / LNB 三类，分别对应 `transferFeOwner`（`:1112`）、`transferFeCiCamOwner`（`:1138`）、`transferLnbOwner`（`:1155`）。只允许「现有 sharee 变成新 owner」（[`TunerResourceManager.java:477`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/tunerresourcemanager/TunerResourceManager.java#L477) 注释）。FE 转移会连带搬 primary frontend 与独占组（`:1120-1125`）。

### 3.9 阶段八：Client 死亡后的回收

TRM 里有**两个** `DeathRecipient`，别搞混：

| 实现 | 位置 | 监听对象 | 死了做什么 |
| --- | --- | --- | --- |
| TRM 自身 `implements IBinder.DeathRecipient` | `:698` | **media.resource_manager**（native） | 只把 `mMediaResourceManager` 置 null，不回收任何 tuner 资源 |
| `ResourcesReclaimListenerRecord` | `:1755` | 每个注册的 client 的 listener binder | `removeClientProfile` + 复位 TRMS lock |

真正的资源回收在 `ResourcesReclaimListenerRecord.binderDied`（`:1755-1766`）：

```java
synchronized (mLock) { if (checkClientExists(mClientId)) removeClientProfile(mClientId); }
finally { releaseLockInternal(mClientId, TRMS_LOCK_TIMEOUT, true, true); }
```

`removeClientProfile`（`:2259`）做三件事：清 share owner 的映射（`:2260-2262`）、`clearAllResourcesAndClientMapping`（`:2263`）、从 `mClientProfiles` 移除，并 `unlinkToDeath`（`:2268-2271`）。

`clearAllResourcesAndClientMapping`（`:2305`）按 LNB → CAS → CiCam → Demux → Frontend 顺序清（Frontend 最后，因为它的 `clearFrontendAndClientMapping` 要连带处理 share 关系与 `mFrontendUsedNums` 计数，`:2275-2303`）。

**关键点**：死亡回收是**被动等待**的——依赖 `linkToDeath` 在注册时挂上（`:1789`）。如果客户端进程活着但逻辑上「忘记」释放（比如异常路径），TRM 不会主动清理，只会一直占着。这也是 `isRequestFromSameProcess` 允许同 pid 抢占的现实动机。

### 3.10 阶段九：状态持久化 —— 没有

明确结论：**TRM 不做持久化，重启后全部状态丢失，靠 native 重新上报恢复**。

证据：

- TRM 只覆写 `onStart`（`:135`）/`onStart(boolean)`（`:140`），没有 `onBootPhase`（grep 无）；
- 全目录无 `AtomicFile` / `SharedPreferences` / `Settings` / 文件写入（grep 仅命中 `FrontendSettings.Type` 注释）；
- `mClientProfiles`、`mFrontendResources` 等都是普通 `HashMap` 字段（`:82`、`:86`、`:102-108`），进程内内存；
- 恢复机制是「重启后 TunerService 构造时重跑 `updateTunerResources()`」（[`TunerService.cpp:68`](../../../../../AOSP/aosp/frameworks/av/services/tuner/TunerService.cpp#L68)），把 HAL 当前的真实资源清单重新 push 一遍，TRM 用增量对账（`:874`、`:893`）重建账本。

那 `storeResourceMap` / `clearResourceMap` / `restoreResourceMap`（`:820`、`:834`、`:848`）是什么？**纯测试钩子**。AIDL 注释写得很直白：「This is API is only for testing purpose」（[`ITunerResourceManager.aidl:447`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/tunerresourcemanager/aidl/android/media/tv/tunerresourcemanager/ITunerResourceManager.aidl#L447) 前后），配合 `TunerTest.testHasUnusedFrontend1()` 之类用例构造自定义资源表（TRM 注释 `:94-95`）。而且只实现了 `TUNER_RESOURCE_TYPE_FRONTEND` 一个分支，其他类型是 `default: break` + `TODO`（`:828-830`、`:842-844`、`:856-858`）。备份字段就是 `mFrontendResourcesBackup` 等（`:96-99`）。

**为什么不做持久化**：Tuner 资源是「物理现在有没有」，不是「上次是什么」。进程重启后 HAL 的实际状态才是唯一真相，持久化一个可能已经过期的账本反而有害。

## 4. 关键数据结构 / 线程模型

### 4.1 资源对象继承体系

```
TunerResourceBasic            mHandle / mIsInUse / mOwnerClientId
├── FrontendResource          + mType / mExclusiveGroupId / mExclusiveGroupMemberHandles
├── DemuxResource             + mFilterTypes（位掩码）
├── LnbResource               （无附加字段）
└──（独立）CasResource         mSystemId / mMaxSessionNum / mAvailableSessionNum / mOwnerClientIdsToSessionNum
    └── CiCamResource         （复用 CasResource 的计数模型）
```

基类只有三个字段（[`TunerResourceBasic.java:31`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceBasic.java#L31)、`:36`、`:41`），状态迁移只有两个方法：`setOwner`（`:64`，`mIsInUse = true`）、`removeOwner`（`:72`，`mIsInUse = false` 且 owner 复位为 `INVALID_OWNER_ID`）。**没有中间态**——TRM 里没有「正在回收」这个标记位，回收的原子性由 `mLock` 全局串行保证。

`FrontendResource` 的独占组是多对多双向登记：`addFrontendResource`（`:2105`）在新增 FE 时，把所有同 `exclusiveGroupId` 的 FE 互相加进彼此的成员集合（`:2108-2116`）。授予时连带授予整组（`updateFrontendClientMappingOnNewGrant`，`:1878-1881`）。

### 4.2 ClientProfile 的记账字段

`ClientProfile` 是「一个客户端持有什么」的唯一真相，字段（`ClientProfile.java`）：

| 字段 | 行号 | 语义 |
| --- | --- | --- |
| `mId` | `:38` | clientId，注册时分配 |
| `mTvInputSessionId` | `:43` | 可空；非空时用于反查 pid |
| `mUseCase` | `:48` | 优先级档位 |
| `mProcessId` | `:53` | 真实 TV App pid |
| `mPrimaryUsingFrontendHandle` | `:70` | 主用 FE，抢占二次校验要用 |
| `mUsingFrontendHandles` | `:75` | Set，含独占组连带授予的 |
| `mShareFeClientIds` | `:80` | Set，共享给我的 owner 列表 |
| `mShareeFeClientId` | `:87` | 单值，我共享给了谁 |
| `mUsingDemuxHandles` | `:82` | Set |
| `mUsingLnbHandles` | `:92` | Set |
| `mUsingCasSystemId` / `mUsingCiCamId` | `:97`、`:102` | 单值 |
| `mIsPriorityOverwritten` | `:108` | 是否被 `updateClientPriority` 覆写 |

两个方法必须注意：

- `getPriority()` 返回的是 **`mPriority - mNiceValue`**（`:153`）！nice 值直接减在优先级上，所以 `updateClientPriority(clientId, priority, niceValue)` 传的 niceValue 会削弱优先级。这是一个容易踩的坑。
- `reclaimAllResources()`（`:341`）清 FE/LNB/CAS/CiCam，但**不清 `mUsingDemuxHandles`**——Demux 由 `clearAllResourcesAndClientMapping` 单独逐个 `removeOwner`（`:2323-2325`）。这算是一个不对称，改动时要注意。

### 4.3 资源状态机

单个资源句柄的生命周期：

![09-tv-tuner-resource 流程图 2](./images/09-tv-tuner-resource-fig2.png)

<details>
<summary>mermaid 源码（点击展开，手机端可不看）</summary>

```mermaid
stateDiagram-v2
    [*] --> FREE: setFrontendInfoList 上报<br/>addFrontendResource ：2105
    FREE --> IN_USE: requestFrontend 授予<br/>setOwner ：64 / ：1872
    IN_USE --> SHARED: shareFrontend<br/>shareFrontendInternal ：1096
    SHARED --> IN_USE: sharee 释放<br/>stopSharingFrontend
    IN_USE --> RECLAIMING: 更高优先级请求<br/>reclaimResource ：1799
    SHARED --> RECLAIMING: 连带回收<br/>：1816-1825
    RECLAIMING --> FREE: onReclaimResources 回调成功<br/>removeOwner ：72
    RECLAIMING --> IN_USE: 回调失败 RemoteException<br/>：1820 / ：1834 保持原状
    IN_USE --> FREE: releaseFrontend<br/>：1386 / clearFrontendAndClientMapping
    FREE --> [*]: HAL 不再上报<br/>removeFrontendResource ：2129

    note right of RECLAIMING
        无独立标记位
        由 mLock 串行 + 同步回调实现
        失败时资源仍归原主
    end note
```

</details>

补充两点状态机之外的门控：

- **max-usable 上限**是**旁路**于句柄状态的正交约束，存在 `mFrontendMaxUsableNums` / `mFrontendUsedNums` / `mFrontendExistingNums` 三个 `SparseIntArray` 里（`:88-92`），按 frontendType 索引。`getMaxNumberOfFrontendsInternal`（`:2015`）的语义是「没设过上限就返回现有数量」（`:2021-2024`）；
- 上限只能调高到不低于当前用量：`setMaxNumberOfFrontendsInternal`（`:2002`）在 `usedNum > maxUsableNum` 时拒绝。

### 4.4 线程模型：两把锁，两种用途

| 锁 | 声明 | 保护对象 | 持有时长 |
| --- | --- | --- | --- |
| `mLock`（Object） | `:122` | 全部账本（clients / resources / listeners） | 整个 API 调用，**含跨进程回调** |
| `mLockForTRMSLock`（ReentrantLock） | `:124` | Tuner API 的「全局串行令牌」 | 由客户端显式 acquire/release |

**`mLock` 是粗粒度的**：所有 `BinderService` 方法都是 `synchronized (mLock)` 包住整段逻辑（如 `:294`），包括 `reclaimResource` 里那次阻塞的 `onReclaimResources()`（`:1819`、`:1832`）。这意味着一次抢占期间，**整个 TRM 对所有人不可用**。这是刻意的取舍：资源账本的一致性比吞吐重要，且抢占本身应该罕见。

**第二把锁 `mLockForTRMSLock` 解决的是死锁**，不是并发。场景：`Tuner` 的某个 API 先拿了本地 `mFrontendLock`，再调 TRM 请求资源；而 TRM 在另一个线程里正回调该客户端的 `onReclaimResources`，后者也要拿 `mFrontendLock` → 死锁。解法是让客户端在「持本地锁 + 调 TRM」时先拿一个全局令牌：

- `acquireLock`（`:636`）→ `acquireLockInternal`（`:1597`）；
- 支持同线程重入（`nestedSelf`，`:1607`，靠 `mTunerApiLockHolderThreadId` 比对）；
- 超时 `TRMS_LOCK_TIMEOUT = 500ms`（`:77`）；超时后**不失败而是强抢**（`:1612-1627`），注释解释「in-flight 执行可能在 binderDied 后仍被调度，导致锁永远不释放」，强抢是为了避免不可恢复；
- 客户端侧封装在 `Tuner.acquireTRMSLock`（[`Tuner.java:2825`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/tuner/Tuner.java#L2825)），并在 `requestResource`（[`Tuner.java:2749`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/tuner/Tuner.java#L2749)）里刻意**先释放本地锁再拿令牌**，注释写明 `release the local lock first to avoid deadlock`。

## 5. 排查手段

### 5.1 dumpsys（第一手）

服务名就是 Binder 名 `tv_tuner_resource_mgr`（[`Context.java:5870`](../../../../../AOSP/aosp/frameworks/base/core/java/android/content/Context.java#L5870)），dump 实现在 `:650`：

```bash
adb shell dumpsys tv_tuner_resource_mgr
```

输出段落与对应字段（`:659-674`）：

| 段落 | 来源 | 看什么 |
| --- | --- | --- |
| `ClientProfiles:` | `mClientProfiles` | 谁注册了、useCase、priority、持有哪些句柄 |
| `FrontendResources:` | `mFrontendResources` | 每个 FE 的 handle/type/exclusiveGId/isInUse/owner |
| `FrontendExistingNums:` | `mFrontendExistingNums` | 每类型 HAL 实际存在几块 |
| `FrontendUsedNums:` | `mFrontendUsedNums` | 每类型当前用了几块 |
| `FrontendMaxUsableNums:` | `mFrontendMaxUsableNums` | 每类型软上限 |
| `DemuxResource:` / `LnbResource:` | 同名 map | 注意这两个是**单数**拼写 |
| `CasResource:` / `CiCamResource:` | 同名 map | |
| `Listners:` | `mListeners` | **AOSP 拼写错误**（应为 Listeners），grep 时按 `Listners` 找 |

`FrontendResourcesBackUp:` 及三个 `*Backup:` 段落只在跑过 `storeResourceMap` 的测试环境才有内容（`:665-668`）。注意 `:668` 把 `mFrontendMaxUsableNumsBackup` 的标题也印成了 `FrontendUsedNumsBackup:`——两个段落同名，这是第二个坑。

dump 需要 `android.permission.DUMP`，否则只输出 `Permission Denial: can't dump!`（`:653-657`）。

### 5.2 日志

| TAG | 位置 | 关键日志 |
| --- | --- | --- |
| `TunerResourceManagerService` | `:71` | `Release frontend before requesting another one`（`:302`）、`Request frontend from unregistered client`（`:296`）、`Reclaiming resources because higher priority client request`（`:1828`）、`Failed to reclaim resources on client`（`:1821`/`:1834`） |
| `UseCasePriorityHints` | [`UseCasePriorityHints.java:45`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/UseCasePriorityHints.java#L45) | `no vendor priority configuration available. Using default priority`（`:101`） |

DEBUG 开关是 `Log.isLoggable(TAG, Log.DEBUG)`（`:72`，[`UseCasePriorityHints.java:46`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/UseCasePriorityHints.java#L46)），不是 `ro.debuggable`：

```bash
adb shell setprop log.tag.TunerResourceManagerService DEBUG
adb shell setprop log.tag.UseCasePriorityHints DEBUG
```

### 5.3 优先级配置：vendor 覆盖点

默认值只在 **vendor 配置文件不存在时**才写入（[`UseCasePriorityHints.java:88-108`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/UseCasePriorityHints.java#L88-L108)）。配置路径写死在 `:48`：

```
/vendor/etc/tunerResourceManagerUseCaseConfig.xml
```

XML 结构（`readUseCase`，`:139-176`）：`<config>` 下三种节点——`<useCaseDefault fgPriority bgPriority>`（覆盖默认 150/50）、`<useCasePreDefined type="USE_CASE_LIVE" fgPriority bgPriority>`、`<useCaseVendor id=N fgPriority bgPriority>`（自定义 use case）。已定义 use case 的判定在 `:79` / `:224`。

**排查优先级异常时，第一件事是确认这个文件是否存在**：存在则 103-107 的默认值全部失效。

```bash
adb shell ls -l /vendor/etc/tunerResourceManagerUseCaseConfig.xml
adb shell dumpsys tv_tuner_resource_mgr | grep -A2 ClientProfiles
```

### 5.4 主动探测 API

`Tuner` 暴露了两个只读探测（[`Tuner.java:757`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/tuner/Tuner.java#L757) / `:784`），底层是 `hasUnusedFrontendInternal`（`:787`）与 `isLowestPriorityInternal`（`:796`）：

- `hasUnusedFrontend(type)`：不看 max-usable 上限，只判断 `!isInUse()`，可能返回 true 但申请失败（`:788-792`）；
- `isLowestPriority(type)`：false 表示「存在比我低、可被我抢的持有者」（`:812-814`），是 App 发起抢占前的预判接口。

### 5.5 native 侧

**没有 dumpsys**：`frameworks/av/services/tuner/` 全目录无 `dump` 实现（grep 为空），mediatuner 不是 SystemService，`dumpsys media.tuner` 不给资源信息。只能查属性：

```bash
adb shell service list | grep -i tuner   # 确认 media.tuner 已启动
adb shell getprop tuner.server.enable    # TRM 置的启动开关
adb shell getprop ro.tuner.lazyhal       # 决定 TRM 是否置上面那个
```

[`mediatuner.rc:14`](../../../../../AOSP/aosp/frameworks/av/services/tuner/mediatuner.rc#L14) 是 `on property:tuner.server.enable=true` → `enable media.tuner`，而 [`main_tunerservice.cpp:35`](../../../../../AOSP/aosp/frameworks/av/services/tuner/main_tunerservice.cpp#L35) 在两个属性都为假时直接退出。所以「TRM 起来了但 tuner service 没起」几乎一定是这两个属性之一。

### 5.6 常见现象 → 定位表

| 现象 | 最可能原因 | 看哪里 |
| --- | --- | --- |
| `requestFrontend` 恒 false，日志有 `Release frontend before requesting another one` | 同一 client 已有 FE 未释放 | `:301` |
| 有 FE 空闲却申请失败 | `setMaxNumberOfFrontends` 把上限压到 0，或类型不匹配 | `:1032`、`:2029` |
| 抢占没发生，明明优先级更高 | 候选 FE 类型 ≠ owner 的 primary FE 类型，被跳过 | `:1055-1057` |
| 抢占发生了但 App 没收到丢资源通知 | `onReclaimResources` 只做释放，通知走 handler 异步 | [`Tuner.java:340`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/tuner/Tuner.java#L340) |
| 优先级和预期差很多 | `getPriority()` 减了 niceValue；或 vendor XML 覆盖了默认值 | [`ClientProfile.java:153`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/ClientProfile.java#L153)、[`UseCasePriorityHints.java:48`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/UseCasePriorityHints.java#L48) |
| 老设备上多个 App 同时开 demux 不互斥 | Tuner 2.0 及以下 demux 不纳管 | `:1443` |
| TRM 卡住所有请求 | `reclaimResource` 的同步回调没返回，`mLock` 被长期持有 | `:1819`、`:1832` |

## 6. 与其他流程的衔接

### 6.1 上游：TIF-01 → TIF-02（`H-TIF-TO-TUNER`，direction: in）

契约定义：TvInputService 的 Session 需要 Tuner 硬件资源 → TRM 的 `requestFrontend` 被调用。实际的衔接有三层，比契约描述的更分散：

1. **身份层**：TRM 不知道「Session」是什么，它只在注册时用 `tvInputSessionId` 反查 pid（`:722-724`），查询能力由 `TvInputManagerService.getClientPid`（[`TvInputManagerService.java:2817`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L2817)）提供。Session 不存在时返回 `UNKNOWN_CLIENT_PID`，导致 `checkIsForeground`（`:1855`）恒为 false，客户端会一直按**后台优先级**参与仲裁——这是一个隐蔽的降级。
2. **调用层**：真正发起 `requestFrontend` 的不是 TIMS，而是 **Tuner framework**（[`Tuner.java:1381`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/tuner/Tuner.java#L1381)）。TIMS 只负责把 Session 建起来、把 Surface 交出去（TIF-01 的 scope）。所以 `H-TIF-TO-TUNER` 的箭头在代码里是「TIF-01 建立 Session → TV App 侧 Tuner 实例发起请求」，中间隔着应用进程。
3. **硬件设备层**：`TvInputHardwareManager.acquireHardware`（`:470`）用 `trm.isHigherPriority(profile, holderProfile)`（`:489-490`）决定能否顶掉现有 HDMI/硬件输入持有者——这是 TRM 的优先级模型被**复用**到 Tuner 资源之外的唯一一处，也是 TIF-01/TIF-03 交界处的隐藏耦合。

另外 `TvInputManagerService.getClientPriority`（`:2837`）把 TRM 的 `getClientPriority`（`:2856` 转发到 TRM `:678`）暴露成 SystemApi，给 OEM TvInputService 自行预判优先级用。

### 6.2 下游：TIF-02 → TIF-03（`H-TUNER-TO-HAL`，direction: out）

契约定义：仲裁通过、分配句柄 → TunerService 经 HAL 打开硬件。边界非常干净：

| 关注点 | TRM（Java, system_server） | TunerService（native, mediatuner） |
| --- | --- | --- |
| 资源清单 | 被动接收（`:863`） | 主动上报（[`TunerService.cpp:68`](../../../../../AOSP/aosp/frameworks/av/services/tuner/TunerService.cpp#L68)、`:292`） |
| 分配决策 | **全部在这里** | 无 |
| handle 语义 | 只搬运，不解释（`:2336` vs [`TunerHelper.cpp:108`](../../../../../AOSP/aosp/frameworks/av/services/tuner/TunerHelper.cpp#L108) 同构） | `getResourceIdFromHandle` 解出 id（[`TunerHelper.cpp:104`](../../../../../AOSP/aosp/frameworks/av/services/tuner/TunerHelper.cpp#L104)） |
| 物理打开 | **不参与** | `openFrontendById`（[`TunerService.cpp:176`](../../../../../AOSP/aosp/frameworks/av/services/tuner/TunerService.cpp#L176)）、`openLnbById`（`:187`）、`openDemuxById`（`:110`） |
| 权限 | ACCESS_TV_TUNER + TUNER_RESOURCE_ACCESS（`:2359`/`:2364`） | 由 mediatuner 进程 SELinux + `interface aidl media.tuner` 约束（[`mediatuner.rc:10`](../../../../../AOSP/aosp/frameworks/av/services/tuner/mediatuner.rc#L10)） |

所以回答「TRM 只管逻辑分配还是也参与物理打开」：**纯逻辑**。TRM 里没有任何一处调用 ITuner/IFrontend/IDemux。它甚至连「句柄对应的硬件现在能不能用」都不知道——`setFrontendInfoList` 送来的清单可能是几秒前的快照，真打开失败由 `openFrontendById` 返回错误，`JTuner::openFrontendByHandle` 拿到 nullptr 后返回 null（[`android_media_tv_Tuner.cpp:1451`](../../../../../AOSP/aosp/frameworks/base/media/jni/android_media_tv_Tuner.cpp#L1451)、`:1468`），TRM 账本**不会回滚**。这是设计上的已知缝隙。

一个有意思的对称性：TRM 的 `:154` 会 `SystemProperties.set("tuner.server.enable", "true")` 主动把 native 服务拉起来（除非 `ro.tuner.lazyhal`），所以「元数据依赖倒置」——Java 的 TRM 负责启动 native 的 TunerService，而 TunerService 又反过来给 TRM 上报资源清单。

**给 TIF-03 的提醒**（`H-TIF-TO-PLAYBACK` 不在本文 scope，但存在耦合）：被抢占后 `Tuner.releaseAll()`（[`Tuner.java:978`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/tuner/Tuner.java#L978)）会关掉 Filter 与 Demux，Surface 侧收到流中断。播放层若没处理 `OnResourceLostListener`（[`Tuner.java:432`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/tuner/Tuner.java#L432) 的注册点），表现为「画面冻结但无错误」。

### 6.4 handoff 逐条呼应

| anchor_id | direction | 本文对应位置 | 交接内容 |
| --- | --- | --- | --- |
| `H-TIF-TO-TUNER` | in | §3.2、§3.4、§6.1 | Session→pid 映射（[`TvInputManagerService.java:2817`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L2817)）、`requestFrontend` 入口（`:286`）、前置「已有 FE 未释放则拒绝」（`:301`） |
| `H-TUNER-TO-HAL` | out | §3.6、§3.7、§6.2 | handle 位布局（[`TunerHelper.cpp:108`](../../../../../AOSP/aosp/frameworks/av/services/tuner/TunerHelper.cpp#L108)）、授予后由 [`Tuner.java:1387`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/tuner/Tuner.java#L1387) 触发 [`TunerService.cpp:176`](../../../../../AOSP/aosp/frameworks/av/services/tuner/TunerService.cpp#L176) 物理打开 |

## 7. 锚点表

| 符号 | 文件:行号 | 作用 |
| --- | --- | --- |
| `TunerResourceManagerService` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java:70`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java#L70) | 服务类声明，`implements IBinder.DeathRecipient` |
| `BinderService` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java:175`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java#L175) | AIDL Stub 实现，所有 API 入口 |
| `publishBinderService` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java:142`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java#L142) | 发布为 `tv_tuner_resource_mgr` |
| `mPriorityCongfig.parse` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java:147`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java#L147) | 启动时解析优先级配置 |
| `tuner.server.enable` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java:154`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java#L154) | TRM 主动拉起 native tuner service |
| `requestFrontend` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java:286`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java#L286) | Frontend 请求入口 |
| `enforceTunerAccessPermission` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java:288`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java#L288) | 第一道权限：ACCESS_TV_TUNER |
| `enforceTrmAccessPermission` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java:289`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java#L289) | 第二道权限：TUNER_RESOURCE_ACCESS |
| `getInUseFrontendHandles().isEmpty` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java:301`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java#L301) | 已有 FE 未释放则拒绝（无复用） |
| `requestFrontendInternal` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java:1006`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java#L1006) | Frontend 仲裁主逻辑 |
| `clientPriorityUpdateOnRequest` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java:1017`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java#L1017) | 请求时刷新请求方优先级 |
| `currentLowestPriority` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java:1021`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java#L1021) | 抢占候选哨兵初值 1001 |
| `isFrontendMaxNumUseReached` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java:1032`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java#L1032) | 空闲资源也要过 max-usable 闸门 |
| `getExclusiveGroupMemberFeHandles` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java:1036`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java#L1036) | 独占组为空的 FE 优先授予 |
| `getFrontendHighestClientPriority` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java:1048`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java#L1048) | 取 owner+sharee 最高优先级作为被抢门槛 |
| `primaryFe.getType` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java:1055`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java#L1055) | 候选非 primary 且超上限则跳过 |
| `updateFrontendClientMappingOnNewGrant` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java:1072`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java#L1072) | 授予后的记账（含独占组连带） |
| `reclaimResource` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java:1081`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java#L1081) | 抢占调用点（Frontend） |
| `requestDemux` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java:372`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java#L372) | Demux 请求入口 |
| `requestDemuxInternal` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java:1435`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java#L1435) | Demux 仲裁（capacity 最少优先） |
| `mDemuxResources.size` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java:1443`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java#L1443) | Tuner 2.0 及以下 Demux 不纳管 |
| `requestLnb` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java:438`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java#L438) | LNB 请求入口 |
| `requestLnbInternal` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java:1195`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java#L1195) | LNB 仲裁（最简单 first-fit） |
| `requestCasSessionInternal` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java:1251`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java#L1251) | CAS 按 session 计数仲裁 |
| `requestCiCamInternal` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java:1304`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java#L1304) | CiCam 仲裁，继承 CAS 计数模型 |
| `requestDescramblerInternal` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java:1552`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java#L1552) | Descrambler 不仲裁，直接发假句柄 |
| `reclaimResource` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java:1799`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java#L1799) | 抢占核心：同步反向回调被抢方 |
| `onReclaimResources` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java:1832`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java#L1832) | TRM 侧发起回收回调的调用点 |
| `clearAllResourcesAndClientMapping` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java:2305`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java#L2305) | 回收/死亡后清账 |
| `ResourcesReclaimListenerRecord` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java:1745`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java#L1745) | 每 client 的死亡监听记录 |
| `binderDied` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java:1755`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java#L1755) | Client 死亡 → removeClientProfile + 复位锁 |
| `removeClientProfile` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java:2259`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java#L2259) | 移除 profile 并 unlinkToDeath |
| `binderDied` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java:698`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java#L698) | TRM 自身监听 media.resource_manager 死亡 |
| `generateResourceHandle` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java:2336`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java#L2336) | TRM 侧 handle 编码 type<<24\|id<<16\|seq |
| `getResourceIdFromHandle` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java:2344`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java#L2344) | 从 handle 反解资源 id |
| `validateResourceHandle` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java:2351`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java#L2351) | 只校验高 8 位类型 |
| `registerClientProfileInternal` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java:708`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java#L708) | 注册实现，分配 clientId |
| `mNextUnusedClientId` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java:720`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java#L720) | clientId 单调自增，永不复用 |
| `setFrontendInfoListInternal` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java:863`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java#L863) | HAL 清单增量对账重建账本 |
| `addFrontendResource` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java:2105`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java#L2105) | 新增 FE 并双向登记独占组 |
| `removeFrontendResource` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java:2129`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java#L2129) | HAL 资源消失时移除 |
| `isLowestPriorityInternal` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java:796`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java#L796) | 探测「是否存在比我低的可抢者」 |
| `updateAndGetOwnerClientPriority` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java:1947`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java#L1947) | 取占用者最新优先级 |
| `acquireLockInternal` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java:1597`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java#L1597) | Tuner API 全局令牌，超时强抢 |
| `getClientPriority` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java:1842`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java#L1842) | useCase + 前后台 → 优先级 |
| `checkIsForeground` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java:1855`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java#L1855) | 靠 ActivityManager 进程 importance 判定 |
| `dump` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java:650`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java#L650) | dumpsys 输出全部账本 |
| `storeResourceMapInternal` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java:820`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java#L820) | 测试钩子，非持久化 |
| `mLock` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java:122`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java#L122) | 保护全部账本的全局单锁 |
| `getForegroundPriority` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/UseCasePriorityHints.java:65`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/UseCasePriorityHints.java#L65) | 取每个 use case 的前台值 |
| `getBackgroundPriority` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/UseCasePriorityHints.java:72`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/UseCasePriorityHints.java#L72) | 取每个 use case 的后台值 |
| `mDefaultForeground` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/UseCasePriorityHints.java:62`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/UseCasePriorityHints.java#L62) | 未定义 use case 的兜底优先级 |
| `PATH_TO_VENDOR_CONFIG_XML` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/UseCasePriorityHints.java:48`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/UseCasePriorityHints.java#L48) | vendor 覆盖点 `/vendor/etc/tunerResourceManagerUseCaseConfig.xml` |
| `PRIORITY_HINT_USE_CASE_TYPE_BACKGROUND` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/UseCasePriorityHints.java:103`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/UseCasePriorityHints.java#L103) | 默认 180/100 |
| `PRIORITY_HINT_USE_CASE_TYPE_SCAN` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/UseCasePriorityHints.java:104`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/UseCasePriorityHints.java#L104) | 默认 450/200 |
| `PRIORITY_HINT_USE_CASE_TYPE_PLAYBACK` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/UseCasePriorityHints.java:105`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/UseCasePriorityHints.java#L105) | 默认 480/300 |
| `PRIORITY_HINT_USE_CASE_TYPE_LIVE` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/UseCasePriorityHints.java:106`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/UseCasePriorityHints.java#L106) | 默认 490/400 |
| `PRIORITY_HINT_USE_CASE_TYPE_RECORD` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/UseCasePriorityHints.java:107`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/UseCasePriorityHints.java#L107) | 默认 600/500 |
| `mPriorityHints` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/UseCasePriorityHints.java:58`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/UseCasePriorityHints.java#L58) | useCaseId → int[2]{fg,bg} |
| `getPriority` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/ClientProfile.java:153`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/ClientProfile.java#L153) | 返回 `mPriority - mNiceValue` |
| `overwritePriority` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/ClientProfile.java:170`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/ClientProfile.java#L170) | 置 `mIsPriorityOverwritten` 防被刷新覆盖 |
| `mUsingFrontendHandles` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/ClientProfile.java:75`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/ClientProfile.java#L75) | 客户端持有的 FE 句柄集合 |
| `mShareFeClientIds` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/ClientProfile.java:80`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/ClientProfile.java#L80) | 共享给我的 owner 集合（多值） |
| `mShareeFeClientId` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/ClientProfile.java:87`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/ClientProfile.java#L87) | 我共享给了谁（单值） |
| `reclaimAllResources` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/ClientProfile.java:341`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/ClientProfile.java#L341) | 回收清账（不含 Demux） |
| `setOwner` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceBasic.java:64`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceBasic.java#L64) | FREE → IN_USE |
| `removeOwner` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceBasic.java:72`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceBasic.java#L72) | IN_USE → FREE |
| `getExclusiveGroupMemberFeHandles` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/FrontendResource.java:61`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/FrontendResource.java#L61) | 独占组成员集合 |
| `hasSufficientCaps` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/DemuxResource.java:47`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/DemuxResource.java#L47) | 位掩码判断能力是否够 |
| `getNumOfCaps` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/DemuxResource.java:54`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/DemuxResource.java#L54) | 数能力位，用于最少优先 |
| `isFullyUsed` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/CasResource.java:59`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/CasResource.java#L59) | 配额耗尽判定 |
| `onReclaimResources` | [`frameworks/base/media/java/android/media/tv/tuner/Tuner.java:333`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/tuner/Tuner.java#L333) | 被抢方回调：releaseAll + post MSG |
| `releaseAll` | [`frameworks/base/media/java/android/media/tv/tuner/Tuner.java:978`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/tuner/Tuner.java#L978) | 释放顺序 CiCam→FE→LNB→Descrambler→Filter→Demux |
| `MSG_RESOURCE_LOST` | [`frameworks/base/media/java/android/media/tv/tuner/Tuner.java:1099`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/tuner/Tuner.java#L1099) | 异步通知 App 丢资源 |
| `registerClientProfile` | [`frameworks/base/media/java/android/media/tv/tuner/Tuner.java:381`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/tuner/Tuner.java#L381) | Tuner 向 TRM 注册 |
| `requestFrontend` | [`frameworks/base/media/java/android/media/tv/tuner/Tuner.java:1381`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/tuner/Tuner.java#L1381) | Tuner 侧发起 FE 请求 |
| `nativeOpenFrontendByHandle` | [`frameworks/base/media/java/android/media/tv/tuner/Tuner.java:1387`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/tuner/Tuner.java#L1387) | 仲裁通过后触发物理打开 |
| `checkResource` | [`frameworks/base/media/java/android/media/tv/tuner/Tuner.java:2711`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/tuner/Tuner.java#L2711) | 客户端侧「已有则不请求」的复用逻辑 |
| `acquireTRMSLock` | [`frameworks/base/media/java/android/media/tv/tuner/Tuner.java:2825`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/tuner/Tuner.java#L2825) | 客户端获取全局串行令牌 |
| `registerClientProfile` | [`frameworks/base/media/java/android/media/MediaCas.java:873`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/MediaCas.java#L873) | MediaCas 也注册为 TRM client |
| `requestCasSession` | [`frameworks/base/media/java/android/media/MediaCas.java:1101`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/MediaCas.java#L1101) | CAS session 资源请求 |
| `getClientPid` | [`frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:2817`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L2817) | Session → pid，供 TRM 反查 |
| `trm.getClientPriority` | [`frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:2856`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L2856) | TIMS 把优先级查询转发给 TRM |
| `isHigherPriority` | [`frameworks/base/services/core/java/com/android/server/tv/TvInputHardwareManager.java:490`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputHardwareManager.java#L490) | 硬件设备层复用 TRM 优先级做抢占门控 |
| `startService` | [`frameworks/base/services/java/com/android/server/SystemServer.java:2551`](../../../../../AOSP/aosp/frameworks/base/services/java/com/android/server/SystemServer.java#L2551) | FEATURE_TUNER 门控启动 TRM |
| `TV_TUNER_RESOURCE_MGR_SERVICE` | [`frameworks/base/core/java/android/content/Context.java:5870`](../../../../../AOSP/aosp/frameworks/base/core/java/android/content/Context.java#L5870) | 服务名 `tv_tuner_resource_mgr`（即 dumpsys 名） |
| `TUNER_RESOURCE_ACCESS` | [`frameworks/base/core/res/AndroidManifest.xml:5447`](../../../../../AOSP/aosp/frameworks/base/core/res/AndroidManifest.xml#L5447) | signature\|privileged\|vendorPrivileged |
| `updateTunerResources` | [`frameworks/av/services/tuner/TunerService.cpp:292`](../../../../../AOSP/aosp/frameworks/av/services/tuner/TunerService.cpp#L292) | native 侧汇总并上报资源清单 |
| `TunerService::TunerService` | [`frameworks/av/services/tuner/TunerService.cpp:55`](../../../../../AOSP/aosp/frameworks/av/services/tuner/TunerService.cpp#L55) | 构造末尾即上报，TRM 账本由此重建 |
| `openFrontend` | [`frameworks/av/services/tuner/TunerService.cpp:172`](../../../../../AOSP/aosp/frameworks/av/services/tuner/TunerService.cpp#L172) | 物理打开 FE 的落点（H-TUNER-TO-HAL） |
| `getTRMFrontendInfos` | [`frameworks/av/services/tuner/TunerService.cpp:298`](../../../../../AOSP/aosp/frameworks/av/services/tuner/TunerService.cpp#L298) | 读 HAL FE 列表并转 handle |
| `updateTunerResources` | [`frameworks/av/services/tuner/TunerHelper.cpp:75`](../../../../../AOSP/aosp/frameworks/av/services/tuner/TunerHelper.cpp#L75) | 通过 `waitForService` 反推 TRM |
| `getResourceHandleFromId` | [`frameworks/av/services/tuner/TunerHelper.cpp:108`](../../../../../AOSP/aosp/frameworks/av/services/tuner/TunerHelper.cpp#L108) | handle 编码，与 TRM `generateResourceHandle` 同构 |
| `getResourceIdFromHandle` | [`frameworks/av/services/tuner/TunerHelper.cpp:104`](../../../../../AOSP/aosp/frameworks/av/services/tuner/TunerHelper.cpp#L104) | 掩码 0x00ff0000>>16 解出 HAL id |
| `openFrontendByHandle` | [`frameworks/base/media/jni/android_media_tv_Tuner.cpp:1451`](../../../../../AOSP/aosp/frameworks/base/media/jni/android_media_tv_Tuner.cpp#L1451) | JNI 层转调 TunerService |
| `on property:tuner.server.enable=true` | [`frameworks/av/services/tuner/mediatuner.rc:14`](../../../../../AOSP/aosp/frameworks/av/services/tuner/mediatuner.rc#L14) | 属性驱动启动 media.tuner |
| `property_get_bool` | [`frameworks/av/services/tuner/main_tunerservice.cpp:35`](../../../../../AOSP/aosp/frameworks/av/services/tuner/main_tunerservice.cpp#L35) | 两个属性都假则直接退出 |
| `storeResourceMap` | [`frameworks/base/media/java/android/media/tv/tunerresourcemanager/aidl/android/media/tv/tunerresourcemanager/ITunerResourceManager.aidl:447`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/tunerresourcemanager/aidl/android/media/tv/tunerresourcemanager/ITunerResourceManager.aidl#L447) | 注释明确「only for testing purpose」 |
| `PRIORITY_HINT_USE_CASE_TYPE_BACKGROUND` | [`frameworks/base/media/java/android/media/tv/TvInputService.java:127`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvInputService.java#L127) | use case 数值 100，与优先级 180 是两套数 |
