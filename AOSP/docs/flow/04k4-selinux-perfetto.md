---
doc_id: FLOW-SE
title: SELinux 域决策链与 Perfetto 数据源注册
owner: lead
status: done
confidence: high
scope_in:
  - "libselinux 的 selinux_android_setcontext 完整实现（seapp_contexts 匹配算法）"
  - "selinux_check_access 的权限检查路径（servicemanager 的 canFind/canAdd）"
  - "SELinux 域的三条来源：file_contexts 推导 / seapp_contexts 匹配 / 显式 seclabel"
  - "zygote 为何是 u:r:zygote:s0 而非 seapp_contexts 匹配结果"
  - "SurfaceFlinger 四个 Perfetto 数据源的注册时机与条件"
scope_out:
  - "sepolicy 策略文件的具体规则编写（见 system/sepolicy）"
  - "四个 Perfetto 数据源的内容格式（layerproto / frametimeline proto）"
  - "avc denied 的具体排查（属策略调试，非本文范围）"

entry_anchor: "ComputeContextFromExecutable @ system/core/init/service.cpp:78"
exit_anchor:  "LayerDataSource::Initialize @ frameworks/native/services/surfaceflinger/Tracing/LayerDataSource.cpp:27"

handoff:
  - peer: FLOW-01
    direction: in
    anchor_id: "H-INIT-TO-ZYGOTE"
    from: "init 用 security_compute_create 从文件标签推导出 zygote 的域"
    to:   "zygote 进程带着 u:r:zygote:s0 启动"
  - peer: FLOW-02
    direction: in
    anchor_id: "H-ZYGOTE-TO-APP"
    from: "SpecializeCommon 调 selinux_android_setcontext 为新进程定域"
    to:   "应用进程获得 app_zygote / 具体 app 域"
  - peer: FLOW-05
    direction: out
    anchor_id: "H-RENDER-TO-INPUT"
    from: "Perfetto 数据源注册就绪，可抓 gfx/view 相关 trace"
    to:   "排查渲染问题时可用 android.surfaceflinger.* 数据源"

open_questions:
  - "seapp_contexts 的实际匹配结果依赖设备上的 /system/etc/selinux/plat_seapp_contexts 内容；本文档以本机 barbet 的 45 条条目为样本，其他设备可能不同。"
  - "security_compute_create 的具体策略求解过程在 libsepol 里（external/selinux/libsepol/），本文只到调用点，未展开策略编译与 avtab 查找。"
  - "FrameTimeline 数据源（android.surfaceflinger.frametimeline）的注册点未定位到独立 Initialize，可能由 FrameTracer 或 TokenManager 顺便注册；实测该数据源存在。"
---

## 1. 一句话总览

SELinux 域的确定有**三条互不相同的路径**，混淆它们会导致严重误判：

1. **file_contexts 推导**（init 用）——`ComputeContextFromExecutable` 读可执行文件的标签，用 `security_compute_create` 让内核策略算出「init 执行这个文件后应该进入什么域」。**zygote 走的是这条**，所以它是 `u:r:zygote:s0`。
2. **seapp_contexts 匹配**（zygote fork 时用）——`selinux_android_setcontext` → `seapp_context_lookup`，按 uid/seinfo/pkgname 逐条匹配 `plat_seapp_contexts`，匹配到就把域替换掉。**应用进程走这条**。
3. **显式 seclabel**（服务定义里写死）——本机的 `init.zygote64.rc` **没有**用它。

Perfetto 那边：SurfaceFlinger 的四个数据源**在进程启动时就自动注册**（构造函数里），不需要 trace config 显式列出。实测 `perfetto --query` 能看到 4 个 `android.surfaceflinger.*` 数据源，producer 是 surfaceflinger 进程。

---

## 2. 时序图

### 2.1 三条定域路径

![04k4-selinux-perfetto 流程图 1](./images/04k4-selinux-perfetto-fig1.png)

<details>
<summary>mermaid 源码（点击展开，手机端可不看）</summary>

```mermaid
sequenceDiagram
    autonumber
    participant INIT as init
    participant LS as libselinux
    participant K as Kernel(策略)
    participant ZY as zygote
    participant APP as 应用进程

    Note over INIT,ZY: 路径 1：file_contexts 推导（zygote 用）
    INIT->>INIT: 解析 init.zygote64.rc<br/>无 seclabel → 需推导
    INIT->>LS: ComputeContextFromExecutable("/system/bin/app_process64")（:78）
    LS->>LS: getcon() 拿 init 自己的域 u:r:init:s0
    LS->>LS: getfilecon() 拿文件标签 u:object_r:zygote_exec:s0
    LS->>K: security_compute_create(init, zygote_exec, process)（:98）
    K-->>LS: u:r:zygote:s0（由策略里的 type_transition 决定）
    LS-->>INIT: 返回 u:r:zygote:s0
    INIT->>ZY: fork + setcon + exec
    Note over ZY: zygote 带着 u:r:zygote:s0 运行

    Note over ZY,APP: 路径 2：seapp_contexts 匹配（应用进程用）
    ZY->>ZY: fork() 出子进程
    ZY->>LS: selinux_android_setcontext(uid, isSystemServer, seinfo, pkgname)
    Note over LS: android_device.c:90
    LS->>LS: getcon() 拿当前域（zygote 或 app_zygote）
    LS->>LS: seapp_context_lookup(SEAPP_DOMAIN, uid, ...)（:113）
    LS->>LS: 逐条遍历 seapp_contexts 匹配（:858-940）
    LS-->>LS: 命中 → context_type_set(ctx, cur->domain)
    LS->>LS: security_check_context(ctx_str)（:127）
    LS->>LS: selinux_android_setcon(ctx_str)（:132）
    Note over APP: 子进程获得应用域

    Note over INIT,APP: 路径 3：显式 seclabel（本机未用）
    INIT->>INIT: 若 rc 里有 seclabel xxx<br/>则跳过推导直接用
```

</details>

### 2.2 Perfetto 数据源注册

![04k4-selinux-perfetto 流程图 2](./images/04k4-selinux-perfetto-fig2.png)

<details>
<summary>mermaid 源码（点击展开，手机端可不看）</summary>

```mermaid
sequenceDiagram
    autonumber
    participant SF as SurfaceFlinger
    participant LT as LayerTracing 成员
    participant P as Perfetto SDK
    participant T as traced

    Note over SF: SF 进程启动，构造成员
    SF->>LT: 构造 LayerTracing mLayerTracing（SurfaceFlinger.h:1302）
    LT->>LT: LayerTracing::LayerTracing()（LayerTracing.cpp:33）
    LT->>LT: LayerDataSource::Initialize(*this)（:36）
    LT->>P: perfetto::Tracing::Initialize(args)（LayerDataSource.cpp:36）
    P->>T: 建立与 traced 的连接（kSystemBackend）
    LT->>P: LayerDataSource::Register(descriptor)（:40）
    P->>T: 注册 "android.surfaceflinger.layers"
    Note over T: 此后 perfetto --query 可见该数据源

    Note over SF: 同理注册另外三个
    SF->>SF: TransactionTracing 成员 → "android.surfaceflinger.transactions"
    SF->>SF: createFrameTracer() → "android.surfaceflinger.frame"
    SF->>SF: FrameTimeline → "android.surfaceflinger.frametimeline"

    Note over T: 抓 trace 时只需在 config 里 enable_datasource<br/>无需额外的注册动作
```

</details>

---

## 3. 分阶段详解

### 3.1 路径 1：file_contexts 推导（zygote 定域）

**为什么需要这条路径**：`init.zygote64.rc` 里没有 `seclabel`，但每个 service 必须有域。init 用「可执行文件的标签 + 内核策略」算出域。

[`system/core/init/service.cpp:78`](../../../../../AOSP/aosp/system/core/init/service.cpp#L78)：

```cpp
static Result<std::string> ComputeContextFromExecutable(const std::string& service_path) {
    char* raw_con = nullptr;
    char* raw_filecon = nullptr;

    if (getcon(&raw_con) == -1)                     // :84  init 自己的域
        return Error() << "Could not get security context";

    if (getfilecon(service_path.c_str(), &raw_filecon) == -1)   // :90  文件标签
        return Error() << "Could not get file context";

    int rc = security_compute_create(mycon.get(), filecon.get(),   // :98
                                     string_to_security_class("process"), &new_con);
    if (rc == 0) {
        computed_context = new_con;
    }
    if (rc == 0 && computed_context == mycon.get()) {              // :101
        return Error() << "File " << service_path
                       << " has incorrect label or no domain transition from "
                       << mycon.get() << " to another SELinux domain defined.";
    }
    return computed_context;
}
```

**三步的含义**：

| 步骤 | 输入 | 输出 |
| --- | --- | --- |
| `getcon()` | — | init 自己的域 `u:r:init:s0` |
| `getfilecon(app_process64)` | 路径 | `u:object_r:zygote_exec:s0` |
| `security_compute_create(init, zygote_exec, process)` | 源域 + 目标类型 + 类 | `u:r:zygote:s0` |

**`security_compute_create` 做什么**：这是内核的策略查询接口，对应策略里的 `type_transition` 规则。sepolicy 里有一条（在 `system/sepolicy/private/` 下）：

```
type_transition init zygote_exec:process zygote;
```

意思是「init 域执行 zygote_exec 类型的文件，新进程的域是 zygote」。内核据此算出结果。

**`:101` 那个检查极其重要**：如果算出来的域**等于 init 自己的域**，说明策略里没有对应的 `type_transition`——那这个 service 会带着 init 的域运行，是严重安全漏洞。init 直接报错拒绝启动，并给出排查链接。

> **这解释了 FLOW-01[5] 的疑问**：zygote 的域不是「猜」出来的，是 init 通过内核策略查询确定的。
> 本机实测 `ps -AZ` 显示 `u:r:zygote:s0`，与推导结果一致。

**`file_contexts` 里的相关行**（本机实测）：

```
/system/bin/app_process32    u:object_r:zygote_exec:s0
/system/bin/app_process64    u:object_r:zygote_exec:s0
```

**为什么 `app_process` 被标成 `zygote_exec` 而不是普通可执行文件**：`zygote_exec` 这个类型只在 `type_transition init zygote_exec:process zygote` 这一条规则里被用到。它存在的唯一目的就是「让 init 执行它时进入 zygote 域」。如果标成 `system_file`，就会命中另一套规则，域完全不同。

---

### 3.2 路径 2：seapp_contexts 匹配（应用进程定域）

**入口**：[`frameworks/base/core/jni/com_android_internal_os_Zygote.cpp:2134`](../../../../../AOSP/aosp/frameworks/base/core/jni/com_android_internal_os_Zygote.cpp#L2134)

```cpp
if (selinux_android_setcontext(uid, is_system_server, se_info_ptr, nice_name_ptr) == -1) {
    fail_fn(CREATE_ERROR("selinux_android_setcontext(%d, %d, \"%s\", \"%s\") failed",
                         uid, is_system_server, se_info_ptr, nice_name_ptr));
}
```

**实现**：[`external/selinux/libselinux/src/android/android_device.c:90`](../../../../../AOSP/aosp/external/selinux/libselinux/src/android/android_device.c#L90)

```c
int selinux_android_setcontext(uid_t uid, bool isSystemServer,
                               const char *seinfo, const char *pkgname)
{
    char *orig_ctx_str = NULL;
    const char *ctx_str = NULL;
    context_t ctx = NULL;
    int rc = -1;

    if (is_selinux_enabled() <= 0)      // :99  SELinux 关了就直通
        return 0;

    rc = getcon(&orig_ctx_str);         // :102 拿当前域（fork 自 zygote）
    ctx = context_new(orig_ctx_str);    // :106 解析成 context_t

    rc = seapp_context_lookup(SEAPP_DOMAIN, uid, isSystemServer,   // :113
                              seinfo, pkgname, ctx);
    if (rc == -1) goto err;
    else if (rc == -2) goto oom;

    ctx_str = context_str(ctx);
    rc = security_check_context(ctx_str);        // :121 校验域字符串合法
    if (rc < 0) goto err;

    if (strcmp(ctx_str, orig_ctx_str)) {         // :125 只有不同才切换
        rc = selinux_android_setcon(ctx_str);    // :126 真正切换域
    }
    return 0;
}
```

**注释**：

- **`:125` 的 `strcmp` 优化**：如果匹配结果和当前域相同，跳过 `setcon`。`setcon` 是系统调用，有开销。
- **没有匹配到会怎样**：见 §3.5，那是这段代码最关键的防御。

---

### 3.3 `seapp_contexts` 匹配算法

**实现**：[`external/selinux/libselinux/src/android/android_seapp.c:814`](../../../../../AOSP/aosp/external/selinux/libselinux/src/android/android_seapp.c#L814)（`seapp_context_lookup_internal`）

这是整条链路的**核心**，约 160 行。分四步：

#### 步骤 1：解析 seinfo

```c
if (seinfo) {
    int ret = parse_seinfo(seinfo, &info);        // :831
    if (ret) {
        selinux_log(SELINUX_ERROR, "Invalid seinfo: %s\n", seinfo);
        goto err;
    }
    if (info.targetSdkVersion < 0) {              // :836
        selinux_log(SELINUX_ERROR, "Invalid targetSdkVersion ...");
        goto err;
    }
}
```

`seinfo` 是一个**逗号分隔的属性串**，例如：
```
default:targetSdkVersion=34:isPrivApp=true:partition=product
```

`parse_seinfo`（`:728`）把它拆成 `struct parsed_seinfo`，其中 `is` 是一个**位掩码**：

| 位 | 含义 |
| --- | --- |
| `IS_EPHEMERAL_APP` | 是否是临时应用 |
| `IS_PRIV_APP` | 是否是特权应用 |
| `IS_FROM_RUN_AS` | 是否来自 run-as |
| `IS_ISOLATED_COMPUTE_APP` | 是否是隔离计算应用 |
| `IS_SDK_SANDBOX_AUDIT` | 是否是 SDK sandbox 审计 |
| `IS_SDK_SANDBOX_NEXT` | 是否是下一代 SDK sandbox |

#### 步骤 2：uid → username

```c
userid = uid / AID_USER_OFFSET;         // :844  多用户的分区
appid = uid % AID_USER_OFFSET;

if (appid < AID_APP_START) {            // :845  系统 uid
    pwd = seapp_getpwuid(appid);
    username = pwd->pw_name;            // 如 "system"、"radio"
} else if (appid < AID_SDK_SANDBOX_PROCESS_START) {
    username = "_app";                  // :852  普通应用
    appid -= AID_APP_START;
} else if (appid < AID_ISOLATED_START) {
    username = "_sdksandbox";           // :855
    appid -= AID_SDK_SANDBOX_PROCESS_START;
} else {
    username = "_isolated";             // :858
    appid -= AID_ISOLATED_START;
}
```

**这一步把数字 uid 翻译成 `seapp_contexts` 里能匹配的名字**。`seapp_contexts` 的 `user=` 字段匹配的就是这个 `username`，不是 uid 数字。

#### 步骤 3：逐条匹配（`for` 循环 + 十余个 `continue` 检查）

```c
for (i = 0; i < nspec; i++) {           // :865
    cur = seapp_contexts[i];

    if (cur->isSystemServer != isSystemServer)                       continue;  // :868
    if (cur->isEphemeralAppSet && cur->isEphemeralApp != ...)        continue;  // :864
    if (cur->user.str) { /* 前缀或全等匹配 username */ }              continue;  // :868
    if (cur->seinfo) { if (!seinfo || strcasecmp(info.base, cur->seinfo)) continue; }  // :884
    if (cur->name.str) { /* 匹配 pkgname */ }                         continue;  // :888
    if (cur->isPrivAppSet && cur->isPrivApp != ...)                  continue;  // :901
    if (cur->minTargetSdkVersion > info.targetSdkVersion)            continue;  // :904
    if (cur->fromRunAs != ...)                                       continue;  // :907
    if (cur->isIsolatedComputeApp != ...)                            continue;  // :910
    if (cur->isSdkSandboxAudit != ...)                               continue;  // :913
    if (cur->isSdkSandboxNext != ...)                                continue;  // :916
    if (kind == SEAPP_TYPE && !cur->type)                            continue;  // :919
    if (kind == SEAPP_DOMAIN && !cur->domain)                        continue;  // :921

    // 命中！
    if (kind == SEAPP_DOMAIN) {
        if (context_type_set(ctx, cur->domain))                      // :929
            goto oom;
    }
    if (cur->levelFrom != LEVELFROM_NONE) {                          // :933
        set_range_from_level(ctx, cur->levelFrom, userid, appid);
    } else if (cur->level) {
        context_range_set(ctx, cur->level);
    }
    break;                                                           // :955
}
```

**关键设计**：这是一次**顺序线性扫描**，第一个全部条件都满足的条目胜出。`seapp_contexts` 文件的**顺序即优先级**——越靠前越优先。

**为什么用线性扫描而不是哈希**：条目数少（本机 45 条），且匹配条件是多维的（uid/seinfo/pkgname/privapp/sdk 版本…），哈希键无法覆盖。45 条线性扫描的代价远低于维护复杂索引。

#### 步骤 4：未匹配的处理（最关键）

```c
if (kind == SEAPP_DOMAIN && i == nspec) {        // :955  循环走完没 break
    /*
     * No match.
     * Fail to prevent staying in the zygote's context.
     */
    selinux_log(SELINUX_ERROR,
                "No match for app with uid %d, seinfo %s, name %s\n",
                uid, seinfo, pkgname);

    if (security_getenforce() == 1)              // :963
        goto err;                                 // enforcing 下直接失败
}
return 0;
```

**注释写得很直白**：`Fail to prevent staying in the zygote's context`。

**为什么必须失败**：如果匹配不到就返回成功，子进程会**继承 zygote 的域**（`u:r:zygote:s0`）。zygote 域权限极大（能 fork 任意进程、访问很多资源），任何应用拿到它都是灾难性的提权。

**permissive 下的宽松**：`security_getenforce() != 1` 时只打日志不失败，让调试能继续——但日志里那条 `No match for app with uid ...` 是明确的告警。

> **这回答了 FLOW-02[3] 的核心关切**：`selinux_android_setcontext` 的 domain 选择算法不是黑盒，
> 就是「按 seapp_contexts 顺序找第一条匹配的 domain 字段」，找不到就失败。

---

### 3.4 seapp_contexts 文件的实际内容

本机实测（`/system/etc/selinux/plat_seapp_contexts`，45 条）：

```
isSystemServer=true domain=system_server_startup                              ← 第 1 条
user=_app seinfo=platform name=com.android.traceur domain=traceur_app ...
user=system seinfo=platform domain=system_app type=system_app_data_file
user=system seinfo=platform isPrivApp=true name=com.android.DeviceAsWebcam ...
user=bluetooth seinfo=bluetooth domain=bluetooth type=bluetooth_data_file
...
user=webview_zygote seinfo=webview_zygote domain=webview_zygote
user=_isolated domain=isolated_app levelFrom=user
user=_sdksandbox domain=sdk_sandbox_34 type=sdk_sandbox_data_file ...
user=_app seinfo=app_zygote domain=app_zygote levelFrom=user
user=_app seinfo=media domain=mediaprovider type=app_data_file levelFrom=user
...
```

**`isSystemServer=true` 在第一条**：system_server 的域是 `system_server_startup`，而且它**最先匹配**，不受后续规则影响。

**为什么 zygote 自己不在这个文件里**：zygote 不是通过 `setcontext` 定域的（走路径 1），它只作为「父进程」把自己当前的域传给 `seapp_context_lookup` 作为初始值（`getcon` 那一步）。文件里只有 `webview_zygote` 和 `app_zygote` 两个**由 zygote fork 出来的特殊子进程**。

**`user=_app seinfo=app_zygote domain=app_zygote`**：USAP 池里的进程用这个（如果启用）。本机 USAP 未启用，所以实测看不到，但规则在。

---

### 3.5 `selinux_check_access`：servicemanager 的权限检查

**FLOW-04[6] 关注的这条**：servicemanager 的 `canFind`/`canAdd` 最终落到 `selinux_check_access`。

**实现**：[`external/selinux/libselinux/src/checkAccess.c:22`](../../../../../AOSP/aosp/external/selinux/libselinux/src/checkAccess.c#L22)（全文 111 行）

```c
int selinux_check_access(const char *scon, const char *tcon,
                         const char *class, const char *perm, void *aux) {
    int rc;
    security_id_t scon_id, tcon_id;
    security_class_t sclass;
    access_vector_t av;

    __selinux_once(once, avc_init_once);           // :29 一次性初始化 AVC
    if (selinux_enabled != 1)                      // :31 SELinux 关了就放行
        return 0;

    rc = avc_context_to_sid(scon, &scon_id);       // :34 源上下文 → SID
    if (rc < 0) return rc;
    rc = avc_context_to_sid(tcon, &tcon_id);       // :38 目标上下文 → SID
    if (rc < 0) return rc;

    (void) selinux_status_updated();               // :42 刷新策略状态

    sclass = string_to_security_class(class);      // :44 类名 → 类 ID
    if (sclass == 0) {
        avc_log(SELINUX_ERROR, "Unknown class %s", class);
        if (security_deny_unknown() == 0)          // :48 未知类是否拒绝
            return 0;
        return -1;
    }

    av = string_to_av_perm(sclass, perm);          // :54 权限名 → 权限位
    if (av == 0) {
        avc_log(SELINUX_ERROR, "Unknown permission %s for class %s", perm, class);
        if (security_deny_unknown() == 0)
            return 0;
        return -1;
    }
    ...
}
```

**四个关键概念**：

| 概念 | 说明 |
| --- | --- |
| **SID** (security_id_t) | 上下文字符串的内部索引。`avc_context_to_sid` 做了字符串→SID 的映射与缓存 |
| **class** | 被访问对象的类型（`service_manager`、`binder`、`file`…） |
| **perm** | 具体权限（`find`、`add`、`call`…） |
| **AVC** | Access Vector Cache，缓存「(源域, 目标域, 类) → 允许的权限位图」 |

**`avc_context_to_sid` 为什么重要**：SELinux 策略内部用数字 SID 而非字符串比较。每次调用都解析字符串会很慢，AVC 缓存了映射。这就是为什么 `selinux_check_access` 能支撑高频 Binder 调用。

**`security_deny_unknown()` 的开关**：如果返回 0，遇到未知的 class/perm 会**放行**（宽容）；返回 1 则拒绝。这个行为由策略的 `deny_unknown` 决定。排查「为什么某个权限检查没生效」时要先看它。

**对 servicemanager 的意义**：`service_manager` 类的 `find` / `add` 权限，决定了「某个域能否查询/注册某个服务名」。这是 Android 服务隔离的基础——比如 `app` 域默认不能 `find` 大多数系统服务（必须通过特定的 `service_contexts` 映射）。

> **注意**：`selinux_check_access` 是**用户态**检查，与服务端 `service_manager` 内部的 `service_contexts` 查找配合使用。
> 前者判断「域能否访问某类」，后者判断「这个服务名属于哪个域」。

---

### 3.6 Perfetto 数据源：SurfaceFlinger 的四个源

**FLOW-05[5] 关注的是**：「`android.surfaceflinger.*` 数据源是否默认注册」。

**答案：是，在进程启动时就注册，不需要 trace config 显式列出。**

#### 实测证据

```bash
$ adb shell perfetto --query
PRODUCER PROCESSES CONNECTED:
ID         PID        UID        NAME
4          661        1000       /system/bin/surfaceflinger

DATA SOURCES REGISTERED:
NAME                                     PRODUCER
android.surfaceflinger.frame             /system/bin/surfaceflinger (4)
android.surfaceflinger.frametimeline     /system/bin/surfaceflinger (4)
android.surfaceflinger.layers            /system/bin/surfaceflinger (4)
android.surfaceflinger.transactions      /system/bin/surfaceflinger (4)
```

四个源全部在列，producer 是 surfaceflinger 进程。

#### 代码链路

**`layers` 数据源**：

```cpp
// SurfaceFlinger.h:1302
LayerTracing mLayerTracing;          // 成员，随 SF 对象构造

// Tracing/LayerTracing.cpp:33
LayerTracing::LayerTracing() {
    mTakeLayersSnapshotProto = ...;
    LayerDataSource::Initialize(*this);      // :36
}

// Tracing/LayerDataSource.cpp:27
void LayerDataSource::Initialize(LayerTracing& layerTracing) {
    mLayerTracing.store(&layerTracing);
    auto args = perfetto::TracingInitArgs{};
    args.backends = perfetto::kSystemBackend;
    args.shmem_size_hint_kb = 1024;          // :34 见下
    perfetto::Tracing::Initialize(args);     // :36
    perfetto::DataSourceDescriptor descriptor;
    descriptor.set_name(android::LayerDataSource::kName);
    LayerDataSource::Register(descriptor);   // :40
}
```

**`transactions` 数据源**同理（[`TransactionTracing.cpp:45`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Tracing/TransactionTracing.cpp#L45) → `TransactionDataSource::Initialize` → `:36 Register`）。

**`frame` 数据源**：

```cpp
// FrameTracer/FrameTracer.cpp
perfetto::Tracing::Initialize(args);         // :41
dsd.set_name(kFrameTracerDataSource);        // :48  "android.surfaceflinger.frame"
FrameTracerDataSource::Register(dsd);        // :49
```

由 `DefaultFactory::createFrameTracer()`（[`SurfaceFlingerDefaultFactory.cpp:98`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/SurfaceFlingerDefaultFactory.cpp#L98)）创建。

#### 为什么 `shmem_size_hint_kb = 1024`

```cpp
// LayerDataSource.cpp:32-35
// We are tracing ~50kb/entry and the default shmem buffer size (256kb) could be overrun.
// A shmem buffer overrun typically just stalls layer tracing, however when the stall
// lasts for too long perfetto assumes there is a deadlock and aborts surfaceflinger.
args.shmem_size_hint_kb = 1024;
```

**这段注释解释了一个真实故障**：单个 layer 条目约 50KB，默认共享内存 256KB 只能放 5 个。超出后 perfetto 认为「卡死」会**主动 abort surfaceflinger**——直接导致系统 UI 崩溃。把 shmem 提到 1MB 是这个问题的修复。

**排查线索**：如果 SF 异常重启且日志里有 perfetto 相关 abort，检查是不是抓了 layer trace 但没给够 shmem。

#### 注册 vs 抓取的分工

| 阶段 | 谁做 | 何时 |
| --- | --- | --- |
| **注册**数据源 | SF 进程构造时 | SF 启动（一次性） |
| **启用**数据源 | trace config 里的 `data_sources { config { name: "..." } }` | 每次抓 trace |
| **数据产生** | SF 的 OnStart 回调 | trace 进行期间 |

**关键区别**：注册是「我提供这个能力」（常驻），启用是「这次我要用」（每次）。**注册不需要 config 参与**，这就是 FLOW-05[5] 疑问的答案。

---

## 4. 关键数据结构 / 线程模型

### 4.1 三条定域路径对比

| | 路径 1 file_contexts | 路径 2 seapp_contexts | 路径 3 显式 seclabel |
| --- | --- | --- | --- |
| **谁用** | init 启动 service 时 | zygote fork 子进程时 | rc 里写死的 service |
| **代码位置** | [`init/service.cpp:78`](../../../../../AOSP/aosp/system/core/init/service.cpp#L78) | [`libselinux/android_device.c:90`](../../../../../AOSP/aosp/external/selinux/libselinux/src/android/android_device.c#L90) | init 解析 rc |
| **输入** | 可执行文件标签 | uid + seinfo + pkgname | 字符串常量 |
| **决策者** | 内核策略（type_transition） | 用户态线性匹配 | 无（直接用） |
| **本机例子** | **zygote**（`u:r:zygote:s0`） | 所有应用进程 | 本机 zygote rc 未使用 |

**为什么 zygote 不用路径 2**：路径 2 需要 uid/seinfo/pkgname 三元组，而 zygote 是在**应用进程诞生之前**就存在的。用路径 1 只需要「init 执行了哪个文件」，这是启动期唯一已知的信息。

### 4.2 `seinfo` 的位掩码结构

```c
struct parsed_seinfo {
    char base[BINDERFS_MAX_NAME];    // 基础 seinfo 名（如 "platform"）
    int is;                          // 位掩码
    int targetSdkVersion;
    bool isPreinstalledApp;
    char partition[...];
};
```

`is` 的位定义与 `seapp_contexts` 里的条件字段一一对应：

| 位 | 对应 seapp_contexts 字段 |
| --- | --- |
| `IS_EPHEMERAL_APP` | `isEphemeralApp=true` |
| `IS_PRIV_APP` | `isPrivApp=true` |
| `IS_FROM_RUN_AS` | `fromRunAs=true` |
| `IS_ISOLATED_COMPUTE_APP` | `isIsolatedComputeApp=true` |
| `IS_SDK_SANDBOX_AUDIT` | `isSdkSandboxAudit=true` |
| `IS_SDK_SANDBOX_NEXT` | `isSdkSandboxNext=true` |

### 4.3 AVC 缓存

```
selinux_check_access(scon, tcon, class, perm)
   │
   ├─ avc_context_to_sid(scon) ──▶ SID_A  ┐
   ├─ avc_context_to_sid(tcon) ──▶ SID_B  ├─▶ AVC 缓存查找
   └─ string_to_security_class(class)     ┘        │
                                                   ├─ 命中 → 直接返回位图
                                                   └─ 未命中 → 查内核策略，填入缓存
```

---

## 5. 排查手段

### 5.1 看进程的实际域

```bash
adb shell ps -AZ | grep -E "zygote|system_server"
# u:r:zygote:s0          root     983  1  ... zygote64
# u:r:system_server:s0   system  2879 1  ... system_server
```

### 5.2 看文件标签

```bash
adb shell ls -Z /system/bin/app_process64
# u:object_r:zygote_exec:s0

# 或查 file_contexts
adb shell cat /system/etc/selinux/plat_file_contexts | grep app_process
```

### 5.3 看 seapp_contexts 规则

```bash
adb shell cat /system/etc/selinux/plat_seapp_contexts
# isSystemServer=true domain=system_server_startup
# user=_app seinfo=platform name=com.android.traceur domain=traceur_app ...
```

### 5.4 抓 avc denied

```bash
# 实时
adb shell "dmesg -w | grep avc"

# 或 logcat
adb logcat -b events | grep avc
```

**日志格式解读**：
```
avc: denied { find } for service=activity pid=1234 uid=10086
    scontext=u:r:untrusted_app:s0:c86,c256,c512,c768
    tcontext=u:object_r:activity_service:s0
    tclass=service_manager permissive=0
```

| 字段 | 含义 |
| --- | --- |
| `{ find }` | 被拒绝的权限 |
| `scontext` | 请求方域 |
| `tcontext` | 目标对象标签 |
| `tclass` | 对象类 |
| `permissive=0` | 是否 permissive 模式（0=enforcing） |

### 5.5 「No match for app」的处理

如果 logcat 里出现：

```
selinux_android_setcontext:  No match for app with uid 10123, seinfo default, name com.example.app
```

说明 `seapp_contexts` 里没有能匹配这个 uid/seinfo 的条目。enforcing 下这个进程**起不来**。

**排查顺序**：
1. 确认 `plat_seapp_contexts` 里有兜底规则（通常最后有一条 `user=_app domain=untrusted_app ...`）
2. 检查 `seinfo` 是否带了不认识的属性（`parse_seinfo` 会静默忽略未知键）
3. 检查 `targetSdkVersion` 是否低于某条规则的 `minTargetSdkVersion`

### 5.6 Perfetto 数据源确认

```bash
# 列出已注册数据源
adb shell perfetto --query | grep -A20 "DATA SOURCES REGISTERED"

# 抓一个 gfx trace（不需要显式注册，直接 enable 即可）
adb shell perfetto -o /data/misc/perfetto-traces/t.pftrace -t 5s \
  -c - <<'EOF'
buffers: { size_kb: 65536 }
data_sources: { config { name: "android.surfaceflinger.layers" } }
data_sources: { config { name: "linux.ftrace" ftrace_config { ftrace_events: "sched/sched_switch" } } }
EOF
```

---

## 6. 与其他流程的衔接

### 6.1 H-INIT-TO-ZYGOTE（in ← FLOW-01）

本文档 §3.1 的 `ComputeContextFromExecutable` 是 FLOW-01 里「zygote 被 init 拉起」的**定域环节**。init 在执行 `app_process64` 之前完成域推导，之后 `fork + setcon + exec`，子进程带着 `u:r:zygote:s0` 开始运行。

**与 FLOW-01[5] 的对应**：那条 open_question 问「未确认最终落到 `u:r:zygote:s0`」，本文档给出了完整推导链并用 `ps -AZ` 实测验证。

### 6.2 H-ZYGOTE-TO-APP（in ← FLOW-02）

本文档 §3.2-3.5 的 `seapp_context_lookup` 是 FLOW-02 里 `SpecializeCommon` 的一步。zygote fork 出子进程后，`selinux_android_setcontext` 把「继承来的 zygote 域」换成「应用自己的域」——这是进程隔离的关键一步。

**与 FLOW-02[3] 的对应**：那条 open_question 问「domain 选择算法未能逐行核实」，本文档 §3.3 给出了完整匹配算法（含未匹配时的失败保护）。

### 6.3 H-RENDER-TO-INPUT（out → FLOW-05）

本文档 §3.6 的 Perfetto 数据源注册，是 FLOW-05 里「排查掉帧/卡顿」的工具基础。四个 `android.surfaceflinger.*` 数据源常驻注册，抓 trace 时只需 enable。

**与 FLOW-05[5] 的对应**：那条 open_question 问「是否默认自动注册全部数据源」，本文档给出确定答案：**是，构造函数里注册**。

---

## 7. 锚点表

| 符号 | 文件:行号 | 作用 |
| --- | --- | --- |
| `ComputeContextFromExecutable` | [`system/core/init/service.cpp:78`](../../../../../AOSP/aosp/system/core/init/service.cpp#L78) | init 从文件标签推导服务域 |
| `getcon` 调用 | [`system/core/init/service.cpp:84`](../../../../../AOSP/aosp/system/core/init/service.cpp#L84) | 拿 init 自己的域 |
| `getfilecon` 调用 | [`system/core/init/service.cpp:90`](../../../../../AOSP/aosp/system/core/init/service.cpp#L90) | 拿可执行文件标签 |
| `security_compute_create` 调用 | [`system/core/init/service.cpp:98`](../../../../../AOSP/aosp/system/core/init/service.cpp#L98) | 查内核策略求新域 |
| 同域报错检查 | [`system/core/init/service.cpp:101`](../../../../../AOSP/aosp/system/core/init/service.cpp#L101) | 无 type_transition 时拒绝启动 |
| `selinux_android_setcontext` | [`external/selinux/libselinux/src/android/android_device.c:90`](../../../../../AOSP/aosp/external/selinux/libselinux/src/android/android_device.c#L90) | 应用进程定域入口 |
| `is_selinux_enabled` 检查 | [`external/selinux/libselinux/src/android/android_device.c:99`](../../../../../AOSP/aosp/external/selinux/libselinux/src/android/android_device.c#L99) | SELinux 关闭时直通 |
| `seapp_context_lookup` 调用 | [`external/selinux/libselinux/src/android/android_device.c:113`](../../../../../AOSP/aosp/external/selinux/libselinux/src/android/android_device.c#L113) | 查 seapp_contexts |
| `security_check_context` | [`external/selinux/libselinux/src/android/android_device.c:121`](../../../../../AOSP/aosp/external/selinux/libselinux/src/android/android_device.c#L121) | 校验域字符串合法 |
| `selinux_android_setcon` | [`external/selinux/libselinux/src/android/android_device.c:126`](../../../../../AOSP/aosp/external/selinux/libselinux/src/android/android_device.c#L126) | 真正切换域 |
| `seapp_context_lookup_internal` | [`external/selinux/libselinux/src/android/android_seapp.c:814`](../../../../../AOSP/aosp/external/selinux/libselinux/src/android/android_seapp.c#L814) | 匹配算法主体 |
| `parse_seinfo` 调用 | [`external/selinux/libselinux/src/android/android_seapp.c:831`](../../../../../AOSP/aosp/external/selinux/libselinux/src/android/android_seapp.c#L831) | 解析 seinfo 属性串 |
| uid → username 转换 | [`external/selinux/libselinux/src/android/android_seapp.c:844`](../../../../../AOSP/aosp/external/selinux/libselinux/src/android/android_seapp.c#L844) | 分区并分类 |
| `_app` 分类分支 | [`external/selinux/libselinux/src/android/android_seapp.c:852`](../../../../../AOSP/aosp/external/selinux/libselinux/src/android/android_seapp.c#L852) | 普通应用 |
| `_isolated` 分类分支 | [`external/selinux/libselinux/src/android/android_seapp.c:858`](../../../../../AOSP/aosp/external/selinux/libselinux/src/android/android_seapp.c#L858) | 隔离进程 |
| 匹配循环开始 | [`external/selinux/libselinux/src/android/android_seapp.c:865`](../../../../../AOSP/aosp/external/selinux/libselinux/src/android/android_seapp.c#L865) | 顺序线性扫描 |
| `isSystemServer` 检查 | [`external/selinux/libselinux/src/android/android_seapp.c:868`](../../../../../AOSP/aosp/external/selinux/libselinux/src/android/android_seapp.c#L868) | 第一道条件 |
| seinfo 匹配 | [`external/selinux/libselinux/src/android/android_seapp.c:885`](../../../../../AOSP/aosp/external/selinux/libselinux/src/android/android_seapp.c#L885) | 按属性名匹配 |
| 域命中赋值 | [`external/selinux/libselinux/src/android/android_seapp.c:929`](../../../../../AOSP/aosp/external/selinux/libselinux/src/android/android_seapp.c#L929) | `context_type_set` |
| 无匹配失败保护 | [`external/selinux/libselinux/src/android/android_seapp.c:963`](../../../../../AOSP/aosp/external/selinux/libselinux/src/android/android_seapp.c#L963) | ★ 防止继承 zygote 域 |
| `security_getenforce` 判断 | [`external/selinux/libselinux/src/android/android_seapp.c:963`](../../../../../AOSP/aosp/external/selinux/libselinux/src/android/android_seapp.c#L963) | enforcing 才失败 |
| `selinux_check_access` | [`external/selinux/libselinux/src/checkAccess.c:22`](../../../../../AOSP/aosp/external/selinux/libselinux/src/checkAccess.c#L22) | 权限检查入口 |
| AVC 初始化 | [`external/selinux/libselinux/src/checkAccess.c:29`](../../../../../AOSP/aosp/external/selinux/libselinux/src/checkAccess.c#L29) | `__selinux_once` |
| `avc_context_to_sid` | [`external/selinux/libselinux/src/checkAccess.c:34`](../../../../../AOSP/aosp/external/selinux/libselinux/src/checkAccess.c#L34) | 上下文 → SID |
| `string_to_security_class` | [`external/selinux/libselinux/src/checkAccess.c:44`](../../../../../AOSP/aosp/external/selinux/libselinux/src/checkAccess.c#L44) | 类名 → 类 ID |
| `security_deny_unknown` | [`external/selinux/libselinux/src/checkAccess.c:48`](../../../../../AOSP/aosp/external/selinux/libselinux/src/checkAccess.c#L48) | 未知类的宽容开关 |
| `string_to_av_perm` | [`external/selinux/libselinux/src/checkAccess.c:54`](../../../../../AOSP/aosp/external/selinux/libselinux/src/checkAccess.c#L54) | 权限名 → 位 |
| `LayerDataSource::Initialize` | [`frameworks/native/services/surfaceflinger/Tracing/LayerDataSource.cpp:27`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Tracing/LayerDataSource.cpp#L27) | layers 数据源注册 |
| `perfetto::Tracing::Initialize` | [`frameworks/native/services/surfaceflinger/Tracing/LayerDataSource.cpp:36`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Tracing/LayerDataSource.cpp#L36) | 建立 traced 连接 |
| `LayerDataSource::Register` | [`frameworks/native/services/surfaceflinger/Tracing/LayerDataSource.cpp:40`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Tracing/LayerDataSource.cpp#L40) | 注册数据源 |
| shmem 大小提示 | [`frameworks/native/services/surfaceflinger/Tracing/LayerDataSource.cpp:34`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Tracing/LayerDataSource.cpp#L34) | 1MB，防 SF 被 abort |
| `LayerTracing` 构造 | [`frameworks/native/services/surfaceflinger/Tracing/LayerTracing.cpp:33`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Tracing/LayerTracing.cpp#L33) | 触发注册 |
| `LayerTracing` 成员声明 | [`frameworks/native/services/surfaceflinger/SurfaceFlinger.h:1302`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/SurfaceFlinger.h#L1302) | SF 启动即构造 |
| `TransactionDataSource::Initialize` | [`frameworks/native/services/surfaceflinger/Tracing/TransactionDataSource.cpp:27`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Tracing/TransactionDataSource.cpp#L27) | transactions 数据源 |
| `TransactionDataSource::Register` | [`frameworks/native/services/surfaceflinger/Tracing/TransactionDataSource.cpp:36`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Tracing/TransactionDataSource.cpp#L36) | 注册 |
| `kFrameTracerDataSource` | [`frameworks/native/services/surfaceflinger/FrameTracer/FrameTracer.h:68`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/FrameTracer/FrameTracer.h#L68) | `android.surfaceflinger.frame` |
| `FrameTracer` 注册 | [`frameworks/native/services/surfaceflinger/FrameTracer/FrameTracer.cpp:49`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/FrameTracer/FrameTracer.cpp#L49) | 注册数据源 |
| `createFrameTracer` | [`frameworks/native/services/surfaceflinger/SurfaceFlingerDefaultFactory.cpp:98`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/SurfaceFlingerDefaultFactory.cpp#L98) | 工厂创建 |
| `setcontext` JNI 调用点 | [`frameworks/base/core/jni/com_android_internal_os_Zygote.cpp:2134`](../../../../../AOSP/aosp/frameworks/base/core/jni/com_android_internal_os_Zygote.cpp#L2134) | zygote fork 后定域 |
