---
doc_id: PROMPTS
title: OpenHarmony 源码探索 · 10 个子 Agent 提示词
owner: lead
status: frozen
confidence: high
source_root: /home/edwin/SourceCode/openharmony
source_rev: manifest f61cde98
frozen_at: 2026-12-17
---

# 10 个子 Agent 提示词（02-agent-prompts.md）

> 每条提示词都是**自包含**的：子 Agent 不共享本会话上下文，必须把路径、规则、验收标准全部写进提示词。
> 使用方式：总控按批次把 §0 通用前缀 + 对应 §N 的任务块**拼成一次 `subagent` 调用**。
> 提示词里出现的所有行号均为规划期实测值，子 Agent 必须二次实测确认。

---

## §0 通用前缀（每条提示词前面必须加这一段）

```text
你是 OpenHarmony 源码探索项目的子 Agent，代号 {AGENT_NAME}，负责 {FLOW_ID}。

## 必须遵守的规则（来自 source_learn/prompt.md）
1. 你只写一个文件：/home/edwin/SourceCode/source_learn/openharmony/docs/{DOC_FILE}
   禁止修改源码仓库、禁止修改 plan/、禁止修改别人的 docs。
2. 文档里所有源码位置统一写成 Markdown 链接，路径相对当前 markdown 文档（即 docs/ 下）：
   [文件名:行号](../../../openharmony/相对路径#L行号)
   例：[main_early.c:18](../../../openharmony/base/startup/init/services/init/standard/main_early.c#L18)
   （本仓库 docs 位于 source_learn/openharmony/docs/，源码根是 /home/edwin/SourceCode/openharmony，
    所以相对前缀是 ../../../openharmony/）
3. 锚点写法严禁写错行号；写完必须跑校验脚本且 0 失败。

## 环境事实（已由总控实测，可直接引用，不必重复验证）
- 源码根：/home/edwin/SourceCode/openharmony（只读）
- OpenHarmony 不是单仓库：由 repo 管理的 532 个 Git 项目组成（见 .repo/project.list），
  顶层按 63 个子系统划分（build/subsystem_config.json）。
- manifest：.repo/manifests/default.xml include ohos/ohos.xml（519 projects）+ chipsets/all.xml；
  remote = gitcode.com/openharmony，revision = master；manifest HEAD = f61cde98（2026-12-17）。
- 版本：build/version.gni → sdk_version="26.1.0.30"、api_version="26"、
  platform_version="26.1.0"、release_type="Canary1"。
- 每个子仓是独立 git（.git 是指向 .repo/projects/ 的符号链接），且是 shallow depth=1：
  `git log` 只有 1 个提交，不要依赖 vue 历史；用 `git rev-parse HEAD` 取 commit 即可。
- 无 out/、无 prebuilts/、无 SDK：不能编译、不能跑测试、不能验证运行时行为，
  这类结论一律写进 unverifiable / open_questions。
- 规划期已 checkout 的核心子仓（可直接读）：
  build、base/startup/{init,appspawn}、foundation/systemabilitymgr/{samgr,safwk}、
  foundation/ability/ability_runtime、foundation/bundlemanager/bundle_framework、
  foundation/communication/{ipc,dsoftbus}、foundation/arkui/{ace_engine,napi,ace_engine_lite}、
  foundation/window/window_manager、foundation/graphic/{graphic_2d,graphic_surface}、
  foundation/multimedia/{audio_framework,media_foundation}、foundation/resourceschedule/{ffrt,background_task_mgr}、
  base/hiviewdfx/{hilog,hiview}、base/security/{access_token,appverify,huks}、base/security/access_token、
  drivers/hdf_core、commonlibrary/c_utils、arkcompiler/{ets_frontend,jsvm}、developtools/hdc。
- 规划期可能未 checkout（后台 repo sync 进行中；先 `ls` 确认，不存在就标 unverifiable，别等「应该会有」）：
  arkcompiler/ets_runtime、arkcompiler/runtime_core、foundation/multimodalinput、
  productdefine/common、third_party/*（大多数）、test/*、foundation/distributeddatamgr/*、foundation/communication/wifi 等。
- 标准系统 vs Lite：本计划所有流程都只写 standard 形态；lite 版（*_lite、ace_engine_lite 等）只在地图类文档点一句存在，不要展开，也不要把 lite 代码当 standard 写。

## 你的产出（唯一允许写的文件）
/home/edwin/SourceCode/source_learn/openharmony/docs/{DOC_FILE}

## 文档格式（强制，违反即打回）

第一行开始必须是 YAML front-matter，字段一个都不能少：

---
doc_id: {FLOW_ID}
title: <中文标题>
owner: {AGENT_NAME}
status: done
confidence: high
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

正文必须依次包含这 8 节，一节不能少：

1. ## 1. 一句话总览
2. ## 2. 时序图（mermaid，节点必须是真实符号名，标语言/进程）
3. ## 3. 分阶段正文（每阶段 ###，含 做什么/关键锚点/为什么这么设计/常见误解）
4. ## 4. 锚点表（至少 12 条；位置列是 [文件名:行号](../../../openharmony/路径#L行号)）
5. ## 5. 多语言/多进程边界说明
6. ## 6. 跨子系统协作与设计取舍
7. ## 7. 与其他流程的衔接（只用契约 §二的 H-XXX）
8. ## 8. open_questions

## 锚点表铁律格式

| # | 符号 | 位置 | 语言 | 说明 |
| --- | --- | --- | --- | --- |
| 1 | `main` | [main_early.c:18](../../../openharmony/base/startup/init/services/init/standard/main_early.c#L18) | c | init 用户态入口 |

- 符号列必须真实出现在目标行（允许 ±1 行）。
- 语言列填 cpp / c / ets / ts / gn / gni / python / sh / json。
- 至少 12 条，不得凑数，每条都要在正文里被引用过。

## 工作方法
1. 先 ls / glob 摸清目录，再 grep -n 定位符号，最后读片段。不要整文件读大文件。
2. 每个锚点写进文档前，立刻 grep -n 复核一次行号。
3. 写完跑自检：python3 /home/edwin/SourceCode/source_learn/openharmony/plan/verify_anchors.py --doc {DOC_FILE}
4. 完成后回报总控，≤200 字，含：文档路径、锚点条数、unverifiable 条数、open_questions 条数、与契约不符之处（若有）。
```

---

## §1 FLOW-01 工程结构、repo 多仓组织与构建系统（`flow-overview` → `01-repo-and-build.md`）

```text
{§0 通用前缀，{AGENT_NAME}=flow-overview, {FLOW_ID}=FLOW-01, {DOC_FILE}=01-repo-and-build.md}

## 你的任务：画出一张「532 个仓怎么拼成一棵树 + 怎么构建」的地图

这是整条流水线的**地基文档**，后续 9 个 Agent 都靠它找代码。

### 必须回答的问题
1. OpenHarmony 顶层有哪些目录？分别归哪些子系统？（对照 build/subsystem_config.json 的 63 个子系统，
   给出「目录 → 子系统」映射表，挑 10~15 个最重要的子系统写清楚即可，不要全量堆砌）
2. repo 多仓怎么工作？`.repo/project.list`（532 行）、`.repo/manifests/default.xml`（include
   ohos/ohos.xml + chipsets/all.xml）、`.repo/manifests/ohos/ohos.xml`（519 个 project）各是什么。
   `git` 在子仓里的 `.git` 是符号链接指向 `.repo/projects/...`，这意味着什么（为什么根目录没有 .git）。
3. 构建入口链：`build.sh`（build/build_scripts/build.sh）→ `build.py`（build/build_scripts/build.py）
   → `build/hb/main.py`（hb 工具）→ `hb/modules/ohos_build_module.py`。每一层做什么、谁调谁，
   给出真实锚点。
4. GN 层：`build/config/BUILDCONFIG.gn`、`build/templates/common/ohos_templates.gni`（template("ohos_group") 等）、
   各子系统的 `bundle.json` 与 `.gni` 的作用。GN -> ninja -> 产物的流程用一张图说清。
5. `hb set` / `hb build` / `hb clean` 各做什么；产品配置（productdefine/common）在哪（若未 checkout 则说明）。
6. 为什么「单仓（v8/electron/Flyme）」的读法在这里行不通？给出多仓寻址的可复用方法
   （ls/find/grep、manifest 反查、子系统配置反查）。
7. 标准系统流程涉及哪些关键子仓（列一张表：子仓路径、职责、负责人/子系统）？

### 重点核查
- `wc -l .repo/project.list`（规划期实测 532）
- `build/subsystem_config.json` 的 63 个子系统（`python3 -c "import json;print(len(json.load(open('build/subsystem_config.json'))))"`）
- `build/build_scripts/build.py:88`（main）、`build/build_scripts/build.py:73`（build）
- `build/hb/main.py:93`（class Main）、`build/hb/main.py:100`（def main）
- `build/hb/resolver/build_args_resolver.py:54`（class BuildArgsResolver）

### 明确不要做
- 不要展开任何业务链路的内部机制（那是 FLOW-02~10 的活），只给 H-XXX 交接。
- 不要逐个列 532 个仓或 183 个 third_party。
```

---

## §2 FLOW-02 系统启动与 SA 加载（`flow-boot` → `02-boot-and-sa.md`）

```text
{§0 通用前缀，{AGENT_NAME}=flow-boot, {FLOW_ID}=FLOW-02, {DOC_FILE}=02-boot-and-sa.md}

## 你的任务：讲清「内核启动后 → init → 服务拉起 → samgr → SA 按需加载」这条系统启动主链

### 必须回答的问题
1. `base/startup/init`：`main_early.c` 的 `main` → `SystemPrepare`（init_firststage.c）做了什么？
   （挂载、日志、第一阶段与第二阶段的区分）
2. init 如何拉起一个服务？`init_service.c` 的 `InitServiceBySaspawn` 与 `init_common_service.c`
   的 `RunChildProcessInternal` 的关系；服务的配置（.cfg/rc 文件）在哪、谁解析。
3. `base/startup/appspawn`：`appspawn_main.c` 的 `main` 是什么进程、谁拉起它；
   子进程创建路径（appspawn 如何 fork/exec、与沙箱/权限的关系，点到为止）。
4. `foundation/systemabilitymgr/samgr`：`main.cpp` 的 `main` → `SystemAbilityManager::Init`；
   `AddSystemAbility`（SA 注册）与 `LoadSystemAbility`（按需加载）怎么衔接？
   SA 的配置文件（sa_profile）谁读。
5. `foundation/systemabilitymgr/safwk`：`services/safwk/src/main.cpp` 的 `main` →
   `LocalAbilityManager::StartAbility` / `OnStartAbility`；一个 SA 进程如何运行一个 SystemAbility。
6. samgr 与 safwk 的分工边界是什么？为什么要有两个进程（samgr 管理登记表，safwk 跑 SA 自身）。
7. init / appspawn / samgr / safwk 之间的进程关系图（时序或流程图）。

### 重点核查（锚点已由规划期实测，仍需复核）
- base/startup/init/services/init/standard/main_early.c:18（main）
- base/startup/init/services/init/standard/init_firststage.c:243（SystemPrepare）
- base/startup/init/services/init/standard/init_service.c:147（InitServiceBySaspawn）
- base/startup/init/services/init/init_common_service.c:768（RunChildProcessInternal）
- base/startup/appspawn/standard/appspawn_main.c:104（main）
- foundation/systemabilitymgr/samgr/services/samgr/native/source/main.cpp:26（main）
- foundation/systemabilitymgr/samgr/services/samgr/native/source/system_ability_manager.cpp:138（Init）、
  :413（AddSystemAbility）、:691（LoadSystemAbility）
- foundation/systemabilitymgr/safwk/services/safwk/src/main.cpp:216（main）
- foundation/systemabilitymgr/safwk/services/safwk/src/local_ability_manager.cpp:460（OnStartAbility）、
  :551（StartAbility）

### 明确不要做
- 不要展开每个业务 SA 的业务逻辑。
- 不要写 lite 版 init（bootstrap_lite）。
```

---

## §3 FLOW-03 跨进程通信 IPC/RPC 与分布式软总线（`flow-ipc` → `03-ipc-and-dsoftbus.md`）

```text
{§0 通用前缀，{AGENT_NAME}=flow-ipc, {FLOW_ID}=FLOW-03, {DOC_FILE}=03-ipc-and-dsoftbus.md}

## 你的任务：讲清「一次跨进程调用怎么走」以及「跨设备通信（softbus）的框架」

### 必须回答的问题
1. `foundation/communication/ipc`：`ProcessSkeleton::GetInstance`（process_skeleton.cpp:44）是什么，
   它在 IPC 中管理什么（进程级单例：对象、线程池、引用计数）？
2. 一次同步 IPC 调用的路径：`IPCObjectProxy::SendRequest`（ipc_object_proxy.cpp:188）→ 到底层
   transport → 对端 `IPCObjectStub::OnRemoteRequest`；`MessageParcel` 怎么编解码。
3. `IPCThreadSkeleton::JoinWorkThread`（ipc_thread_skeleton.cpp:289）是谁调、什么时候调（服务进程主循环）。
4. dbinder：跨设备 IPC 怎么把远端对象代理成本地对象？`dbinder_service` 的关键入口。
5. `foundation/communication/dsoftbus`：`softbus_server.cpp` 的 `InitSoftBusServer`（:440）做了什么；
   `core/frame`（服务注册/发现）、`core/bus_center`（组网）、`core/discovery`（发现）、
   `core/transmission`（传输）各自职责。
6. IPC 与 softbus 的关系：softbus 提供底层设备间链路，dbinder 建在 softbus 上？
   给出证据（代码里 softbus 调用点或依赖引用）。
7. 跨进程边界图：客户端进程 / 服务端进程 / 内核（binder 驱动）分别在哪，IPC 的线程模型。

### 重点核查
- foundation/communication/ipc/ipc/native/src/core/framework/include/process_skeleton.h:45（class ProcessSkeleton）
- foundation/communication/ipc/ipc/native/src/core/framework/source/process_skeleton.cpp:44（GetInstance）
- foundation/communication/ipc/ipc/native/src/core/framework/source/ipc_object_proxy.cpp:188（SendRequest）
- foundation/communication/ipc/ipc/native/src/core/framework/source/ipc_thread_skeleton.cpp:289（JoinWorkThread）
- foundation/communication/dsoftbus/core/frame/standard/init/src/softbus_server.cpp:440（InitSoftBusServer）
- 去 `foundation/communication/ipc/ipc/native/src/core/framework` 下自行补全 MessageParcel / IPCObjectStub /
  IPCThreadSkeleton 的锚点（至少 4 条）。

### 明确不要做
- 不要展开每个业务 SA 的接口语义。
- 不要写 WiFi/蓝牙协议栈、lite 版 softbus。
```

---

## §4 FLOW-04 应用包管理与安装（`flow-bundle` → `04-bundle-install.md`）

```text
{§0 通用前缀，{AGENT_NAME}=flow-bundle, {FLOW_ID}=FLOW-04, {DOC_FILE}=04-bundle-install.md}

## 你的任务：讲清「一个 HAP 从安装调用到落盘注册」的完整链路

### 必须回答的问题
1. `BundleMgrService::OnStart`（bundle_mgr_service.cpp:92）是 BMS 这个 SA 的入口吗？
   它如何初始化、如何注册到 samgr。
2. `BundleInstaller::Install`（bundle_installer.cpp:102）的调用链：解包 → 验签（appverify）→
   校验 → 写数据库 → 创建沙箱/目录 → 通知。给出每一阶段的关键函数与文件。
3. 安装后的数据存在哪（数据库/配置文件的路径与格式）？
4. 权限校验：安装时怎么检查调用方权限（与 AccessToken 的关系）？给出 handoff。
5. BMS 与 AbilityManagerService（FLOW-05）的关系：启动 Ability 前如何通过 BMS 查 AbilityInfo？
6. 为什么 bundle_framework 这么大（C++ 836k 行 + ets/ts 1000+ 文件）？哪些目录是主体、哪些是测试？
   给出目录职责表。

### 重点核查
- foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_mgr_service.cpp:92（OnStart）
- foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_installer.cpp:102（Install）
- 自行补全：InnerInstall/解包/解析模块（至少 6 条锚点，从 services/bundlemgr 下 grep 定位）。
- 衔接：base/security/appverify/interfaces/innerkits/appverify/include/interfaces/hap_verify.h:55（HapVerify）

### 明确不要做
- 不要展开单个 App 的业务代码。
- 不要写 hap 打包格式的完整规范（packing_tool 在 developtools 下，属 FLOW-01 地图范围）。
```

---

## §5 FLOW-05 应用启动与生命周期（`flow-ability` → `05-ability-launch.md`）

```text
{§0 通用前缀，{AGENT_NAME}=flow-ability, {FLOW_ID}=FLOW-05, {DOC_FILE}=05-ability-launch.md}

## 你的任务：讲清「一个 UIAbility 从请求启动到 OnStart 执行」的完整链路

### 必须回答的问题
1. `AbilityManagerService::StartAbilityInner`（ability_manager_service.cpp:1552）的完整处理流程：
   参数校验 → 查 AbilityInfo（BMS）→ 创建/查找 AbilityRecord → 调度 → 决定目标进程。
2. 目标进程怎么起来：AMS 如何让 appspawn 创建进程（与 FLOW-02 的 handoff），
   然后 `Ability::Init`（ability.cpp:97）→ `AbilityImpl::Start`（ability_impl.cpp:68）→
   `Ability::OnStart`（ability.cpp:163）。
3. ArkTS 侧入口：`js_ui_ability.cpp` 与 `js_ui_ability_instance.cpp` 如何承接 C++ 侧的调用；
   `UIAbility` 在 ArkTS 侧的生命周期回调（onCreate/onForeground/...）从哪来（给出 ets 或 ts 锚点）。
4. 前台/后台、生命周期状态机：`AbilityLifecycleExecutor` / `AbilityLifecycle` 的关键符号。
5. 与 ArkUI 的衔接：Ability 如何创建窗口、进到 `AceAbility::OnStart`（与 FLOW-06 的 handoff）。
6. 跨进程边界：AMS 在 system 进程、Ability 在应用进程，两者之间的 IPC 调用（与 FLOW-03 的 handoff）。

### 重点核查
- foundation/ability/ability_runtime/services/abilitymgr/src/ability_manager_service.cpp:1552（StartAbilityInner）
- foundation/ability/ability_runtime/frameworks/native/ability/native/ability.cpp:97（Init）、:163（OnStart）
- foundation/ability/ability_runtime/frameworks/native/ability/native/ability_impl.cpp:68（Start）
- foundation/ability/ability_runtime/frameworks/native/ability/native/ability_runtime/js_ui_ability.cpp
- 自行补全：AbilityRecord、AbilityLifecycleExecutor、appspawn 调度（至少 8 条锚点）。

### 明确不要做
- 不要展开 UI 控件行为（那是 FLOW-06）。
- 不要写所有 Extension 类型，只写 UIAbility 主链，Extension 可提一句。
```

---

## §6 FLOW-06 ArkUI 渲染与上屏（`flow-render` → `06-arkui-render.md`）

```text
{§0 通用前缀，{AGENT_NAME}=flow-render, {FLOW_ID}=FLOW-06, {DOC_FILE}=06-arkui-render.md}

## 你的任务：讲清「ArkUI 声明式 UI → RenderNode → RS 渲染 → 上屏」的主线

注意：ace_engine 有约 550 万行 C++（15291 文件），不可能全读。只沿「UI 描述 → 管线 → 渲染」主线。

### 必须回答的问题
1. `AceAbility::OnStart`（ace_ability.cpp:212）做了什么？它如何创建 `AceContainer` 与 `AceViewOhos`
   （`AceViewOhos::CreateView` @ ace_view_ohos.cpp:46）。
2. `PipelineContext`（pipeline_context.cpp:124 构造）：它承载什么？`SetupRootElement`（:859）
   如何构建节点树（FrameNode/RenderNode）。
3. 声明式 UI（ArkTS）怎么进到 C++：`frameworks/bridge` 下的 bridge（arkts/js）与 NAPI 的关系
   （与 FLOW-07 的 handoff）；`declarative_frontend` 在哪里（若目录存在）。
4. 脏区刷新：`FlushPipelineWithoutAnimation` / `FlushPipelineImmediately` 等，
   以及 vsync 从哪里来（若无 vsync 相关代码则写清本树不可见）。
5. RS（RenderService）：`render_service/main/render_server/main.cpp:30` 的 `main`；
   `RSRenderThread::Start`（rs_render_thread.cpp:245）；渲染线程模型（UI 线程 / RS 线程 / GPU 线程）。
6. Surface 与上屏：`Surface::CreateSurfaceAsProducer/Consumer`
   （producer_surface.cpp:67 / consumer_surface.cpp:25）与 WindowManager 的衔接
   （`WindowScene::CreateWindow` @ window_scene.cpp:135、`GoForeground` @ :182）。
7. 一条「从 UI 描述到像素」的时序图（节点用真实符号）。

### 重点核查
- foundation/arkui/ace_engine/adapter/ohos/entrance/ace_ability.cpp:212（OnStart）
- foundation/arkui/ace_engine/adapter/ohos/entrance/ace_view_ohos.cpp:46（CreateView）
- foundation/arkui/ace_engine/frameworks/core/pipeline/pipeline_context.cpp:124（构造）、:859（SetupRootElement）
- foundation/graphic/graphic_2d/rosen/modules/render_service/main/render_server/main.cpp:30（main）
- foundation/graphic/graphic_2d/rosen/modules/render_service_client/core/pipeline/rs_render_thread.cpp:245（Start）
- foundation/graphic/graphic_surface/surface/src/producer_surface.cpp:67（CreateSurfaceAsProducer）
- foundation/graphic/graphic_surface/surface/src/consumer_surface.cpp:25（CreateSurfaceAsConsumer）
- foundation/window/window_manager/wm/src/window_scene.cpp:135（CreateWindow）、:182（GoForeground）

### 明确不要做
- 不要逐个 ArkUI 组件讲布局/绘制。
- 不要写 Skia/Vulkan/Impeller 内部；不要写 ace_engine_lite。
```

---

## §7 FLOW-07 ArkTS/JS 运行时与 NAPI 桥（`flow-runtime` → `07-arkts-napi.md`）

```text
{§0 通用前缀，{AGENT_NAME}=flow-runtime, {FLOW_ID}=FLOW-07, {DOC_FILE}=07-arkts-napi.md}

## 你的任务：讲清「.ets/.ts 代码怎么执行」以及「JS ↔ C++ 的 NAPI 桥怎么工作」

### 必须回答的问题
1. 编译链：`arkcompiler/ets_frontend` 负责把 .ets/.ts 变成 .abc（es2abc/ts2abc），
   入口在哪、产物是什么（给出锚点；若无法确认产物格式则写 open_questions）。
2. 执行链：ArkTS 运行时（`arkcompiler/ets_runtime`，若已 checkout）的入口与执行模型。
   **若未 checkout，就把运行时内部标 unverifiable，只写 ets_frontend 与 napi 部分。**
3. NAPI 桥（`foundation/arkui/napi`）：
   - `napi_module_register`（native_node_api.cpp:35）注册了一个什么结构（napi_module）？
   - `NativeModuleManager::GetInstance`（native_module_manager.cpp:161）、
     `LoadNativeModule`（:1423）如何按 moduleName 加载 .so 并调用注册？
   - `napi_value` 与 C++ 类型转换、`napi_env` 的生命周期、ScopeManager/ReferenceManager 的作用
     （给 2~3 个关键锚点）。
4. `arkcompiler/jsvm` 的定位：JSVM API 与 ArkTS 的关系（是另一套引擎 API 还是包装？给出证据）。
5. ArkTS 应用侧如何经过 NAPI 进入 Ability 框架：与 FLOW-05 的 `js_ui_ability.cpp` 的衔接（handoff）。
6. 一条「加载一个 NAPI 模块并调用其方法」的时序图。

### 重点核查
- foundation/arkui/napi/native_engine/native_node_api.cpp:35（napi_module_register）
- foundation/arkui/napi/module_manager/native_module_manager.cpp:161（GetInstance）、
  :847（LoadNativeModuleWithErrorInfo）、:1260（LoadModuleLibrary）、:1423（LoadNativeModule）
- arkcompiler/ets_frontend（自行定位 es2abc 入口，至少 2 条）
- arkcompiler/jsvm（自行定位 API 入口，至少 2 条）

### 明确不要做
- 不要逐条字节码指令；不要写 GC/编译器优化细节。
- 不要写 Node.js 兼容层。
```

---

## §8 FLOW-08 音频子系统（`flow-audio` → `08-audio.md`）

```text
{§0 通用前缀，{AGENT_NAME}=flow-audio, {FLOW_ID}=FLOW-08, {DOC_FILE}=08-audio.md}

## 你的任务：讲清「一次音频播放/录音从应用 API 到 AudioPolicy/AudioServer 到 HDF」的主链

### 必须回答的问题
1. 客户端 API：`AudioRenderer::Create`（audiorenderer/src/audio_renderer.cpp:335/356）与
   `AudioRenderer` 到 `AudioPolicyClient` / `AudioPolicyManager` 的调用路径。
2. `AudioPolicyService::Init`（audio_policy_service.cpp:100）：AudioPolicy 服务的初始化；
   `AudioPolicyServer`（audio_policy_server.h:84）这个 SA 如何注册与启动。
3. 策略路由：音频流类型 → 设备选择（router/device 相关目录）的关键函数。
4. AudioServer（audio_service/server）与 AudioPolicy 的分工：谁管策略、谁管流量/引擎。
5. HDF 衔接：音频驱动通过 `drivers/hdf_core` 的 devmgr/devhost 加载，哪些接口/文件（若本树看不到 HDI 实现，标 unverifiable）。
6. 一条「应用创建 AudioRenderer → 启动播放」的时序图。

### 重点核查
- foundation/multimedia/audio_framework/services/audio_policy/server/service/service_main/src/audio_policy_service.cpp:100（Init）
- foundation/multimedia/audio_framework/services/audio_policy/server/service/service_main/include/audio_policy_server.h:84（AudioPolicyServer）
- foundation/multimedia/audio_framework/frameworks/native/audiorenderer/src/audio_renderer.cpp:335（AudioRenderer::Create）
- foundation/multimedia/audio_framework/interfaces/inner_api/native/audiorenderer/include/audio_renderer.h
- drivers/hdf_core/framework/core/manager（自行定位 devmgr 入口，至少 1 条）

### 明确不要做
- 不要展开音频编码格式细节、蓝牙音频协议。
- 不要写 audio_lite。
```

---

## §9 FLOW-09 安全：AccessToken、HUKS、应用签名与权限（`flow-security` → `09-security.md`）

```text
{§0 通用前缀，{AGENT_NAME}=flow-security, {FLOW_ID}=FLOW-09, {DOC_FILE}=09-security.md}

## 你的任务：讲清「进程的 token 怎么来、权限怎么校验、密钥怎么存、HAP 怎么验签」

### 必须回答的问题
1. AccessToken：`AccessTokenManagerService::Initialize`（accesstoken_manager_service.cpp:2319）
   初始化了什么；`InitHapToken`（:1263）在应用安装/启动时如何创建 token；
   token 里有什么（身份/权限）。
2. 权限校验：谁在什么时候查 token？与 IPC（FLOW-03）的关系（给出 handoff）；
   与 BMS 安装（FLOW-04）的关系。
3. HUKS：`base/security/huks` 的服务入口（`services/huks_standard/huks_service`）与密钥生命周期
   （生成/导入/使用）；给出 3~5 条关键锚点。
4. AppVerify：`HapVerify`（hap_verify.h:55）在安装时如何被 BMS 调用（与 FLOW-04 handoff）；
   `hap_verify_v2.cpp` 做什么。
5. 应用沙箱：`base/accesscontrol/sandbox_manager` 的角色（若体量合适写 1~2 段，否则只给入口）。
6. 权限点定义在哪（`base/security/access_token` 的接口/配置，或权限定义文件），不要全量列举。

### 重点核查
- base/security/access_token/services/accesstokenmanager/main/cpp/src/service/accesstoken_manager_service.cpp:2319（Initialize）、
  :1263（InitHapToken）
- base/security/appverify/interfaces/innerkits/appverify/include/interfaces/hap_verify.h:55（HapVerify）
- base/security/huks/services/huks_standard/huks_service（自行定位服务入口）
- base/accesscontrol/sandbox_manager（自行定位入口）

### 明确不要做
- 不要写 TEE 内部；不要写设备认证。
- 不要列举所有权限点清单。
```

---

## §10 FLOW-10 DFX 与调试：Hilog、Hiview、hitrace 与 hdc（`flow-dfx` → `10-dfx-and-debug.md`）

```text
{§0 通用前缀，{AGENT_NAME}=flow-dfx, {FLOW_ID}=FLOW-10, {DOC_FILE}=10-dfx-and-debug.md}

## 你的任务：讲清「日志怎么写与落盘、故障事件怎么采集、调试工具 hdc 怎么工作」

### 必须回答的问题
1. Hilog：`hilogd/main.cpp:227` 的 `main` 做了什么；客户端写日志 API（`frameworks/native`）
   路径；日志缓冲/落盘/回读（hilogtool？）的链路。
2. Hiview：`base/hiviewdfx/hiview/main.cpp:29` 的 `main` → `HiviewPlatform::GetInstance()` /
   `InitEnvironment()`；插件怎么加载（plugin config）；事件/故障采集（faultloggerd 仅点到）。
3. hdc：`developtools/hdc/src/daemon/main.cpp:304`（设备端守护进程）与
   `developtools/hdc/src/host/main.cpp:593`（主机端）的通信模型；连接/传输/端口转发/文件传输主路径
   （挑关键锚点，不追每个子命令）。
4. trace：`base/hiviewdfx/hitrace`（若已 checkout 则写入口；未 checkout 则标 unverifiable）。
5. 日志/事件如何被其他子系统使用：所有子系统 `HILOG*`/`HiSysEvent` 的宏定义在哪。
6. 一条「应用打日志 → hilogd 落盘 → hdc 拉取」的时序图。

### 重点核查
- base/hiviewdfx/hilog/services/hilogd/main.cpp:227（main）
- base/hiviewdfx/hiview/main.cpp:29（main）、:35（HiviewPlatform::GetInstance）
- developtools/hdc/src/daemon/main.cpp:304（main）
- developtools/hdc/src/host/main.cpp:593（main）
- base/hiviewdfx/hilog/frameworks 下客户端 API（自行定位，至少 2 条）

### 明确不要做
- 不要写每个 hiview 插件的业务逻辑。
- 不要写 lite 版 hilog。
```
