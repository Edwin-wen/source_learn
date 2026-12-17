---
doc_id: CONTRACT
title: OpenHarmony 源码探索流程契约
owner: lead
status: frozen                    # frozen | revised
confidence: high
source_root: /home/edwin/SourceCode/openharmony
source_rev: manifest f61cde98 (repo multi-git, 532 projects)
frozen_at: 2026-12-17
revision: 1
---

# 流程梳理契约（01-contract.md）

> 本文件在启动任何子 Agent **之前**冻结，子 Agent 不得修改。
> 修订只能由总控（lead）进行，每次修订必须在本文件末尾追加「修订记录」并在
> `03-run-log.md` 留痕。

---

## 一、10 条流程的边界（scope_in / scope_out）

> 约定：路径一律相对源码根 `/home/edwin/SourceCode/openharmony`。
> `*` 表示「该目录下相关文件」，不要求全读。

### FLOW-01 工程结构、repo 多仓组织与构建系统（`flow-overview` → `01-repo-and-build.md`）

- **scope_in**：
  - 顶层目录与 63 个子系统的对应关系（`build/subsystem_config.json`）与 repo manifest 结构
    （`.repo/manifests/default.xml` → `ohos/ohos.xml` + `chipsets/all.xml`）
  - 「一个子仓怎么找」的寻址方法：`git ls-files` 不可用时用 `find`/`ls`；`.git` 是符号链接
  - 构建入口链：`build.sh`（`build/build_scripts/build.sh`）→ `build.py` → `build/hb/main.py`
    → `hb/modules/ohos_build_module.py`；`hb set/env/build/clean` 各做什么
  - GN 层：`build/config/BUILDCONFIG.gn`、`build/templates/common/ohos_templates.gni` 的
    `ohos_group` 等模板、子系统 `.gni` 与 `bundle.json` 的作用
  - 产物概念：`out/`（本机不存在，只做静态说明）
- **scope_out**：单条业务链路的内部机制（由 FLOW-02~10 展开）；LiteOS/Lite 版本构建细节（只在对比处点名）
- **entry_anchor**：`main @ build/build_scripts/build.py:88`
- **exit_anchor**：`BuildArgsResolver @ build/hb/resolver/build_args_resolver.py:54`（产品/子系统配置解析点）

### FLOW-02 系统启动与 SA 加载（init → appspawn → samgr → safwk）（`flow-boot` → `02-boot-and-sa.md`）

- **scope_in**：
  - `base/startup/init`：`main_early.c` 的 `main` → `SystemPrepare`（`init_firststage.c`）→
    挂载/日志/服务拉起（`init_service.c`、`init_common_service.c` 的 `RunChildProcessInternal`）
  - `base/startup/appspawn`：`appspawn_main.c` 的 `main` 与子进程创建路径
    （`appspawn_service.c`/`appspawn_modulemgr` 中 fork/exec 相关）
  - `foundation/systemabilitymgr/samgr`：`main.cpp` → `SystemAbilityManager::Init`、
    `AddSystemAbility`、`LoadSystemAbility`（按需加载）
  - `foundation/systemabilitymgr/safwk`：`services/safwk/src/main.cpp` →
    `LocalAbilityManager::StartAbility`/`OnStartAbility`（SA 进程内运行框架）
- **scope_out**：内核引导（不在本树）；lite 版 init（`bootstrap_lite`）；各业务 SA 的内部业务逻辑
- **entry_anchor**：`main @ base/startup/init/services/init/standard/main_early.c:18`
- **exit_anchor**：`StartAbility @ foundation/systemabilitymgr/safwk/services/safwk/src/local_ability_manager.cpp:551`

### FLOW-03 跨进程通信 IPC/RPC 与分布式软总线（`flow-ipc` → `03-ipc-and-dsoftbus.md`）

- **scope_in**：
  - `foundation/communication/ipc`：`ProcessSkeleton::GetInstance`（`process_skeleton.cpp`）、
    `IPCObjectProxy::SendRequest`（`ipc_object_proxy.cpp`）、`IPCObjectStub`、`MessageParcel` 编解码、
    `IPCThreadSkeleton::JoinWorkThread`；dbinder 跨设备代理（`dbinder_service`）
  - `foundation/communication/dsoftbus`：`softbus_server.cpp` 的 `InitSoftBusServer`、
    `core/frame` 的 SA 注册、`core/bus_center` / `core/discovery` / `core/transmission` 的职责分工
- **scope_out**：各业务 SA 的接口语义；WiFi/蓝牙协议栈；lite 版 softbus
- **entry_anchor**：`SendRequest @ foundation/communication/ipc/ipc/native/src/core/framework/source/ipc_object_proxy.cpp:188`
- **exit_anchor**：`InitSoftBusServer @ foundation/communication/dsoftbus/core/frame/standard/init/src/softbus_server.cpp:440`

### FLOW-04 应用包管理与安装（`flow-bundle` → `04-bundle-install.md`）

- **scope_in**：
  - `foundation/bundlemanager/bundle_framework`：`BundleMgrService::OnStart`（`bundle_mgr_service.cpp`）、
    `BundleInstaller::Install`（`bundle_installer.cpp`）→ 解包/校验/写 DB/创建沙箱的路径
  - 与 `base/security/appverify` 的验签衔接、与 `base/security/access_token` 的 token 衔接（只给 handoff）
  - 安装流程涉及的目录：`services/bundlemgr/src`、`services/bundlemgr/include`、`interfaces/`
- **scope_out**：单个 App 内的代码；hap 包格式细节（只说明工具在 `developtools/packing_tool`，不展开）；lite 版 bundle
- **entry_anchor**：`OnStart @ foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_mgr_service.cpp:92`
- **exit_anchor**：`Install @ foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_installer.cpp:102`

### FLOW-05 应用启动与生命周期（`flow-ability` → `05-ability-launch.md`）

- **scope_in**：
  - `foundation/ability/ability_runtime/services/abilitymgr`：
    `AbilityManagerService::StartAbilityInner`（`ability_manager_service.cpp`）→ 找 AbilityRecord → 调度
  - `frameworks/native/ability/native`：`Ability::Init`/`Ability::OnStart`（`ability.cpp`）、
    `AbilityImpl::Start`（`ability_impl.cpp`）
  - ArkTS 侧入口：`frameworks/native/ability/native/ability_runtime/js_ui_ability.cpp` 与
    `ability_impl` 的关系；与 FLOW-02 的 appspawn、FLOW-04 的 bundle 的衔接（handoff）
- **scope_out**：具体 UI 控件行为；Ability 框架的所有扩展类型（只写 UIAbility 主链路，Extension 可提一句）
- **entry_anchor**：`StartAbilityInner @ foundation/ability/ability_runtime/services/abilitymgr/src/ability_manager_service.cpp:1552`
- **exit_anchor**：`OnStart @ foundation/ability/ability_runtime/frameworks/native/ability/native/ability.cpp:163`

### FLOW-06 ArkUI 渲染与上屏（`flow-render` → `06-arkui-render.md`）

- **scope_in**：
  - `foundation/arkui/ace_engine/adapter/ohos/entrance`：`AceAbility::OnStart`（`ace_ability.cpp`）、
    `AceViewOhos::CreateView`（`ace_view_ohos.cpp`）、`AceContainer` 关键方法
  - `foundation/arkui/ace_engine/frameworks/core/pipeline`：`PipelineContext` 的构造、
    `SetupRootElement`、脏区刷新（`FlushPipeline*`）
  - `foundation/graphic/graphic_2d`：`render_service/main/render_server/main.cpp`、
    `render_service_client/core/pipeline/rs_render_thread.cpp` 的 `RSRenderThread::Start`、
    RenderService 的合成/上屏主线（挑关键锚点，不追每个 RS 模块）
  - `foundation/graphic/graphic_surface`：`Surface::CreateSurfaceAsConsumer/Producer`
  - `foundation/window/window_manager`：`WindowManagerService` 的初始化与
    `WindowScene::CreateWindow`/`GoForeground`（只写窗口创建主线）
- **scope_out**：每个 ArkUI 组件的布局/绘制细节；Skia/Vulkan 内部；Impeller；lite 版 `ace_engine_lite`
- **entry_anchor**：`OnStart @ foundation/arkui/ace_engine/adapter/ohos/entrance/ace_ability.cpp:212`
- **exit_anchor**：`Start @ foundation/graphic/graphic_2d/rosen/modules/render_service_client/core/pipeline/rs_render_thread.cpp:245`

### FLOW-07 ArkTS/JS 运行时与 NAPI 桥（`flow-runtime` → `07-arkts-napi.md`）

- **scope_in**：
  - `foundation/arkui/napi`：`napi_module_register`（`native_engine/native_node_api.cpp`）、
    `NativeModuleManager::GetInstance`/`LoadNativeModule`（`module_manager/native_module_manager.cpp`）、
    `napi_value` 与 C++ 值的转换、`napi_load_module`/`napi_call_function` 等关键 API
  - `arkcompiler/ets_frontend`（仅工具链层：es2abc/ts2abc 的入口与产物）、
    `arkcompiler/ets_runtime`（若已 checkout：VM 执行入口；未 checkout 则标 unverifiable）
  - `arkcompiler/jsvm`：JSVM API 的定位（与 ArkTS 的关系）
- **scope_out**：逐条字节码指令；GC/编译器优化细节（只到「有哪几层」）；Node.js 兼容层
- **entry_anchor**：`napi_module_register @ foundation/arkui/napi/native_engine/native_node_api.cpp:35`
- **exit_anchor**：`LoadNativeModule @ foundation/arkui/napi/module_manager/native_module_manager.cpp:1423`

### FLOW-08 音频子系统（`flow-audio` → `08-audio.md`）

- **scope_in**：
  - `foundation/multimedia/audio_framework`：`AudioPolicyServer` 的初始化与策略选择
    （`services/audio_policy/server/service/service_main`）、`AudioPolicyService::Init`、
    `AudioServer`（`services/audio_service/server`）、`AudioRenderer` 客户端 API
    （`interfaces/inner_api/native/audiorenderer` + `frameworks/native`）
  - 与 HDF 的衔接（`drivers/hdf_core/framework/core/manager` 的 devmgr/devhost 只点到为止）
- **scope_out**：音频编解码格式细节；蓝牙音频协议；audio_lite
- **entry_anchor**：`Init @ foundation/multimedia/audio_framework/services/audio_policy/server/service/service_main/src/audio_policy_service.cpp:100`
- **exit_anchor**：`AudioPolicyServer @ foundation/multimedia/audio_framework/services/audio_policy/server/service/service_main/include/audio_policy_server.h:84`

### FLOW-09 安全：AccessToken、HUKS、应用签名与权限（`flow-security` → `09-security.md`）

- **scope_in**：
  - `base/security/access_token`：`AccessTokenManagerService::Initialize`
    （`accesstoken_manager_service.cpp`）、token 的创建/查询/校验 API、`InitHapToken`
  - `base/security/huks`：HuksService 的服务入口与密钥生命周期（挑关键锚点）
  - `base/security/appverify`：HAP 验签入口（与 FLOW-04 衔接，只给入口）
  - `base/accesscontrol/sandbox_manager`：应用沙箱的创建/查询（可选，视体量）
- **scope_out**：TEE 内部；设备认证；每个业务权限点的清单
- **entry_anchor**：`Initialize @ base/security/access_token/services/accesstokenmanager/main/cpp/src/service/accesstoken_manager_service.cpp:2319`
- **exit_anchor**：`InitHapToken @ base/security/access_token/services/accesstokenmanager/main/cpp/src/service/accesstoken_manager_service.cpp:1263`

### FLOW-10 DFX 与调试：Hilog、Hiview、hitrace 与 hdc（`flow-dfx` → `10-dfx-and-debug.md`）

- **scope_in**：
  - `base/hiviewdfx/hilog`：`hilogd/main.cpp` 的服务主循环、日志写入/缓冲/落盘路径、
    `frameworks/native` 的客户端写日志 API
  - `base/hiviewdfx/hiview`：`main.cpp` → `HiviewPlatform::GetInstance()` / `InitEnvironment`
    的插件加载；事件/故障采集（faultloggerd 仅点到）
  - `developtools/hdc`：hdc 的客户端-服务端模型、连接/传输/端口转发主路径（挑关键锚点）
  - `base/hiviewdfx/hitrace`（如已 checkout；未 checkout 则标 unverifiable）
- **scope_out**：每个插件的业务逻辑；日志格式规范全文；lite 版
- **entry_anchor**：`main @ base/hiviewdfx/hilog/services/hilogd/main.cpp:227`
- **exit_anchor**：`main @ developtools/hdc` 下客户端/服务端入口（子 Agent 自己定位，写进锚点表）

---

## 二、Handoff 锚点表（只允许用这些 id）

| anchor_id | from 流程 | from 符号 | to 流程 | to 符号 | 含义 |
| --- | --- | --- | --- | --- | --- |
| `H-BUILD-TO-BOOT` | FLOW-01 | `build/build_scripts/build.py:88` `main` | FLOW-02 | `base/startup/init/.../main_early.c:18` `main` | 构建产出的镜像就是启动代码 |
| `H-BOOT-TO-IPC` | FLOW-02 | `samgr` `system_ability_manager.cpp:138` `Init` | FLOW-03 | `ipc` `process_skeleton.cpp:44` `GetInstance` | SA 框架建立在 IPC 对象之上 |
| `H-BOOT-TO-BUNDLE` | FLOW-02 | `samgr` `LoadSystemAbility` | FLOW-04 | `BundleMgrService::OnStart` | BMS 作为 SA 由 samgr 按需加载 |
| `H-BOOT-TO-ABILITY` | FLOW-02 | `LoadSystemAbility` | FLOW-05 | `AbilityManagerService::StartAbilityInner` | AMS 作为 SA 被拉起 |
| `H-IPC-TO-ALL` | FLOW-03 | `IPCObjectProxy::SendRequest` | FLOW-05/06/08/09 | 各 `*Manager`/`*Service` 的代理调用 | 所有跨进程调用经 IPC |
| `H-BUNDLE-TO-ABILITY` | FLOW-04 | `BundleMgrService::OnStart` | FLOW-05 | `StartAbilityInner` | 启动前查 bundle/AbilityInfo |
| `H-ABILITY-TO-RENDER` | FLOW-05 | `Ability::OnStart` / `AceAbility::OnStart` | FLOW-06 | `PipelineContext` 构造 / `AceViewOhos::CreateView` | 窗口创建触发 UI 管线 |
| `H-ABILITY-TO-RUNTIME` | FLOW-05 | `js_ui_ability.cpp` | FLOW-07 | `napi_load_module`/`NativeModuleManager` | ArkTS 侧 Ability 代码经 NAPI 进入框架 |
| `H-RENDER-TO-SURFACE` | FLOW-06 | `RSRenderThread::Start` | FLOW-06 | `Surface::CreateSurfaceAsProducer` / WMS | RS 渲染结果经 Surface 提交上屏 |
| `H-AUDIO-TO-HDF` | FLOW-08 | `AudioPolicyServer` | FLOW-08/03 | HDF（`drivers/hdf_core` devmgr） | 音频策略下到 HDF 驱动 |
| `H-TOKEN-TO-ALL` | FLOW-09 | `AccessTokenManagerService::Initialize` / `InitHapToken` | FLOW-04/05/03 | 安装/启动/跨进程调用 | token 在安装、启动与 IPC 中校验 |
| `H-DFX-TO-ALL` | FLOW-10 | `hilog` `main` / `HiviewPlatform` | 全部 | 所有子系统 `HILOG*` / `HiSysEvent` | 所有子系统写日志与事件 |

> 子 Agent 只能引用以上 id；在正文第 7 节「与其他流程的衔接」用
> `H-XXX（与 FLOW-0Y）：<一句话>` 的形式书写。

---

## 三、文档格式契约（强制，违反即打回）

### 3.1 front-matter（第一行开始，字段一个都不能少）

```yaml
---
doc_id: FLOW-NN
title: <中文标题>
owner: <AGENT_NAME>
status: done
confidence: high            # 若关键结论依赖推断，改成 medium 并在 open_questions 说明
source_root: /home/edwin/SourceCode/openharmony
source_rev: manifest f61cde98
scope_in:
  - "..."
scope_out:
  - "..."
entry_anchor: "符号名 @ 相对路径:行号"
exit_anchor:  "符号名 @ 相对路径:行号"
handoff:
  - peer: FLOW-0Y
    direction: out
    anchor_id: "H-XXX"
    from: "..."
    to:   "符号 @ 相对路径:行号"
unverifiable: ["..."]
open_questions: ["..."]
---
```

### 3.2 正文 8 节（一节不能少，顺序固定）

1. `## 1. 一句话总览`：一段话说清从哪个符号进、到哪个符号出，中间跨了哪些子系统/语言。
2. `## 2. 时序图`：一个 mermaid 图（sequenceDiagram 或 flowchart），节点必须是**真实符号名**，
   跨语言节点标语言后缀（如 `Ability (cpp)`、`UIAbility (ets)`）。
3. `## 3. 分阶段正文`：按阶段分 `###` 小节，每阶段固定：
   - **做什么**：一段话
   - **关键锚点**：bullet 列表
   - **为什么这么设计**：讲取舍
   - **常见误解**：至少一条
4. `## 4. 锚点表`：铁律格式（见下），**至少 12 条**，每条都要在正文里被引用过。
5. `## 5. 多语言/多进程边界说明`：
   - 若流程涉及 ArkTS/TS 与 C++ 两侧，必须成对给出两侧符号；
   - 若流程跨进程（IPC/SA），必须说明「谁在哪个进程、IPC 边界在哪」；
   - 若既无 ArkTS 也无跨进程，写明原因。
6. `## 6. 跨子系统协作与设计取舍`：说明这条流程为什么跨这几个子仓、接口怎么定、
   和「另一个子系统做同样的事」的差异（如 standard vs lite）。
7. `## 7. 与其他流程的衔接`：只用 §二 的 anchor_id，格式
   `H-XXX（与 FLOW-0Y）：<一句话说明交接了什么>`。
8. `## 8. open_questions`：查不到就写这里，禁止用推测补齐；每条写清「我查了什么、为什么查不到」。

### 3.3 锚点表铁律

```markdown
## 4. 锚点表

| # | 符号 | 位置 | 语言 | 说明 |
| --- | --- | --- | --- | --- |
| 1 | `main` | [build.py:88](../../../openharmony/build/build_scripts/build.py#L88) | python | 构建脚本入口 |
```

- 「位置」列必须是 `[文件名:行号](相对路径#L行号)`，**相对当前 markdown 文档**。
  本仓库文档在 `source_learn/openharmony/docs/`，所以相对路径前缀是 `../../../openharmony/`。
- 行号必须真实：校验脚本会读该行确认符号名出现（允许 ±1 行）。
- 「语言」列填 `cpp` / `c` / `ets` / `ts` / `gn` / `gni` / `python` / `sh` / `json`。
- 至少 12 条，不得凑数。

### 3.4 源码位置写法

正文里所有源码位置统一写成：

```markdown
[文件名:行号](../../../openharmony/相对路径#L行号)
```

例：`[Ability::OnStart](../../../openharmony/foundation/ability/ability_runtime/frameworks/native/ability/native/ability.cpp#L163)`

---

## 四、质量红线

- 编造行号或符号 → 一票否决
- 用推测代替「查不到」→ 必须移入 `open_questions`
- 引用未 checkout 的子仓内容时不做确认 → 标 unverifiable
- 自创 handoff anchor → 一票否决
- 涉及 ArkTS/TS 却只写 C++ 侧（或反之）→ 视为未完成
- 把 lite 版代码当 standard 版写 → 视为未完成
- 把「通用操作系统原理」当「OpenHarmony 的实现」写 → 视为未完成

---

## 五、修订记录

| 版本 | 日期 | 修改者 | 说明 |
| --- | --- | --- | --- |
| 1 | 2026-12-17 | lead | 初版冻结 |
