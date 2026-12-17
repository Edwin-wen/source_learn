---
doc_id: INDEX
title: OpenHarmony 源码探索 · 总索引
owner: lead
status: done                    # planned | in-progress | done
confidence: high
source_root: /home/edwin/SourceCode/openharmony
source_rev: manifest f61cde98
---

# OpenHarmony 源码探索 · 总索引（INDEX.md）

> 本文件是 10 份流程文档的**唯一入口**。它回答三个问题：
> ① 这 10 份文档怎么串起来；② 我想搞懂某个具体问题该读哪几份；③ 哪些结论有前提条件。
>
> **当前状态：全部完成。** 10 份流程文档 + **682 条语义锚点 + 2711 条结构锚点**，
> `plan/verify_anchors.py` **682/682、2711/2711 全通过（0 失败）**。
> 2026-12-18 复查后已按新同步的 `productdefine/common`、`interface/sdk-js`、`third_party/node` 等刷新部分文档。

---

## 一、10 条流程清单

| ID | 流程 | 文档 | Agent | 状态（锚点数） |
| --- | --- | --- | --- | --- |
| FLOW-01 | 工程结构、repo 多仓组织与构建系统 | [01-repo-and-build.md](01-repo-and-build.md) | `flow-overview` | ✅ done（47） |
| FLOW-02 | 系统启动与 SA 加载 | [02-boot-and-sa.md](02-boot-and-sa.md) | `flow-boot` | ✅ done（71） |
| FLOW-03 | 跨进程通信 IPC/RPC 与分布式软总线 | [03-ipc-and-dsoftbus.md](03-ipc-and-dsoftbus.md) | `flow-ipc` | ✅ done（70） |
| FLOW-04 | 应用包管理与安装 | [04-bundle-install.md](04-bundle-install.md) | `flow-bundle` | ✅ done（56） |
| FLOW-05 | 应用启动与生命周期 | [05-ability-launch.md](05-ability-launch.md) | `flow-ability` | ✅ done（74） |
| FLOW-06 | ArkUI 渲染与上屏 | [06-arkui-render.md](06-arkui-render.md) | `flow-render` | ✅ done（84） |
| FLOW-07 | ArkTS/JS 运行时与 NAPI 桥 | [07-arkts-napi.md](07-arkts-napi.md) | `flow-runtime` | ✅ done（73） |
| FLOW-08 | 音频子系统 | [08-audio.md](08-audio.md) | `flow-audio` | ✅ done（62） |
| FLOW-09 | 安全：AccessToken、HUKS、签名与权限 | [09-security.md](09-security.md) | `flow-security` | ✅ done（72） |
| FLOW-10 | DFX 与调试：Hilog、Hiview、hitrace、hdc | [10-dfx-and-debug.md](10-dfx-and-debug.md) | `flow-dfx` | ✅ done（73） |

配套文件：

- [plan/00-execution-plan.md](../plan/00-execution-plan.md) —— 执行计划
- [plan/01-contract.md](../plan/01-contract.md) —— 流程契约
- [plan/02-agent-prompts.md](../plan/02-agent-prompts.md) —— 10 个子 Agent 完整提示词
- [plan/03-run-log.md](../plan/03-run-log.md) —— 执行日志
- [plan/verify_anchors.py](../plan/verify_anchors.py) —— 锚点校验器
- [plan/_audit.md](../plan/_audit.md) —— 锚点机械校验报告（本次生成）

---

## 二、全景衔接图

```mermaid
flowchart TD
    F01["FLOW-01<br/>多仓组织与构建"]
    F02["FLOW-02<br/>init → appspawn → samgr → safwk"]
    F03["FLOW-03<br/>IPC / dsoftbus"]
    F04["FLOW-04<br/>BundleManager 安装"]
    F05["FLOW-05<br/>Ability 启动与生命周期"]
    F06["FLOW-06<br/>ArkUI 渲染上屏"]
    F07["FLOW-07<br/>ArkTS 运行时与 NAPI"]
    F08["FLOW-08<br/>音频子系统"]
    F09["FLOW-09<br/>安全：token/HUKS/验签"]
    F10["FLOW-10<br/>DFX：hilog/hiview/hdc"]

    F01 -->|"H-BUILD-TO-BOOT"| F02
    F02 -->|"H-BOOT-TO-IPC"| F03
    F02 -->|"H-BOOT-TO-BUNDLE"| F04
    F02 -->|"H-BOOT-TO-ABILITY"| F05
    F03 -->|"H-IPC-TO-ALL"| F05
    F04 -->|"H-BUNDLE-TO-ABILITY"| F05
    F05 -->|"H-ABILITY-TO-RENDER"| F06
    F05 -->|"H-ABILITY-TO-RUNTIME"| F07
    F06 -->|"H-RENDER-TO-SURFACE"| F06
    F08 -->|"H-AUDIO-TO-HDF"| F08
    F09 -->|"H-TOKEN-TO-ALL"| F04
    F10 -->|"H-DFX-TO-ALL"| F05
```

---

## 三、阅读路径

- **想搞懂一次「应用启动」**：FLOW-02 → FLOW-04 → FLOW-05 → FLOW-06
- **想搞懂跨进程通信**：FLOW-03，再看 FLOW-02 的 samgr 部分
- **想搞懂构建与目录**：FLOW-01
- **想搞懂 ArkTS 怎么跑**：FLOW-07 + FLOW-06
- **想搞懂安全**：FLOW-09 + FLOW-04
- **想搞懂排障工具**：FLOW-10

---

## 四、跨文档收敛结论（总控复核）

1. **多仓是 OpenHarmony 的第一特殊性**：532 个 repo 子仓、63 个子系统；单仓惯例（根 `.git`、`git log`）不适用，
   子仓 `.git` 是指向 `.repo/projects/` 的符号链接，shallow depth=1。
2. **启动链路**：`init(main_early)` → `SystemPrepare` → 按 `.cfg` 拉服务 → `appspawn` 管应用进程、
   `samgr` 管 SA 注册/按需加载、`safwk(sa_main)` 在 SA 进程内跑 `SystemAbility`。
3. **一切跨进程调用落在 IPC**：`IPCObjectProxy::SendRequest` → `IPCObjectStub::OnRemoteRequest`；
   `ProcessSkeleton` 是进程级单例；跨设备经 dbinder 建在 dsoftbus 上。
4. **应用主链**：BMS 安装（StreamInstall/`BundleInstaller::Install`，验签走 `HapVerify`、token 走
   `AccessTokenManagerService::InitHapToken`）→ AMS `StartAbilityInner` → `Ability::Init/OnStart`
   （FA 链）/ `ui_ability.cpp`（Stage 链）→ AceAbility/WindowScene → ArkUI Pipeline → RS 渲染 → Surface 上屏。
5. **ArkTS 侧**：`.ets/.ts` 经 `arkcompiler/ets_frontend`（es2abc）编译为 PANDA `.abc`，
   `arkcompiler/ets_runtime` 执行；C++ 能力经 NAPI（`napi_module_register`/`NativeModuleManager`）暴露；
   `arkcompiler/jsvm` 是依赖 libv8 的 C99 壳，与 NAPI 不相交。
6. **安全贯穿**：token 在安装（BMS→AT `InitHapToken`）与启动（appspawn 注入）时生成，
   在每次 IPC 调用时由 `VerifyAccessToken` 校验（客户端内核缓存 + ATM 服务端双路径）；HAP 验签在安装期。
7. **DFX**：hilogd 收日志、hiview 平台加载插件、hdc 主机/设备端通信；标准系统 hilog 客户端在
   `frameworks/libhilog`（不在 `frameworks/native`）。

---

## 五、前提条件与限制（unverifiable 汇总）

- 本机无 `out/`、`prebuilts/`、SDK：**无法编译、无法运行、无法跑测试**；所有运行时行为结论均为静态阅读推断。
- 子仓为 shallow depth=1：**git 历史不可用**；版本以 manifest HEAD `f61cde98` 与各子仓 `HEAD` 为准。
- 截至 2026-12-18 复查：513/532 个子仓已 checkout（`productdefine/common`、`interface/sdk-js`、`third_party/node`、`third_party/skia` 等已补齐，`arkcompiler/ets_runtime`、`runtime_core` 也已检出）；仍有 19 个子仓未同步（`docs`、`docs_cangjie`、`foundation/multimedia/{av_codec,image_framework,player_framework,video_processing_engine}`、`kernel/linux/{linux-6.6,patches}`、`test/xts/acts`、`third_party/{mindspore,typescript}` 等），相关内容已在各文档 `unverifiable` / `open_questions` 标注。
- 标准系统与 lite 版并存：本文档集只写标准系统（`standard`），lite 版仅在地图类文档点名。

---

## 六、校验结果

- 语义校验收：682/682（100.0%，0 失败）
- 结构校验收：2711/2711（100.0%，0 失败，跳过 36 条非源码链接）
- 校验报告：[plan/_audit.md](../plan/_audit.md)
