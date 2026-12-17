# OpenHarmony 源码探索 · 执行计划（00-execution-plan.md）

> 源码根：`/home/edwin/SourceCode/openharmony`（只读，禁止修改）
> 版本：`build/version.gni` → `sdk_version = "26.1.0.30"`、`api_version = "26"`、`platform_version = "26.1.0"`、`release_type = "Canary1"`
> Manifest：`repo` 工程，`.repo/manifests/default.xml`（include `ohos/ohos.xml` + `chipsets/all.xml`），
> remote = `gitcode.com/openharmony`，revision = `master`，manifest HEAD = `f61cde98`（2026-12-17）
> 规划时间：2026-12-17　编排方式：**1 总控（lead）+ 10 流程 Agent**
> 产出目录：`source_learn/openharmony/plan`（计划 + 契约 + 提示词 + 运行日志）与
> `source_learn/openharmony/docs`（探索结果）
> 上游规则：`/home/edwin/SourceCode/source_learn/prompt.md`（文档必须落在
> `source_learn/<仓库名>/{plan,docs}`，源码位置统一写成 `[文件名:行号](相对路径#L行号)`）

---

## 一、这个仓库特殊在哪（规划期实测）

OpenHarmony 不是单个 Git 仓库，而是 **repo 管理的 532 个 Git 项目**拼成的单根代码树。
照搬普通单仓（v8 / Electron）的切分方式会把「子系统」当目录，导致：
1) 一个流程被切到 5 个子仓、Agent 跨仓找锚点找不到；
2) 每个子仓是独立 git 对象库，版本信息（commit/branch）需逐仓记录；
3) 很多子系统还有 **lite / standard 双形态**，切错会把 LiteOS-M 代码混进标准系统流程。

规划期实测到的硬事实：

| # | 事实 | 依据 |
| --- | --- | --- |
| 1 | **532 个 git 项目**，由 manifest 管理 | `.repo/project.list` 行数 = 532 |
| 2 | 顶层按 **63 个子系统**划分（配置在 `build/subsystem_config.json`） | `build/subsystem_config.json` |
| 3 | 仓库总大小约 **26 GB**（2026-12-18 已同步大部分）；当前 checkout 为 **shallow depth=1** | `du -sm`；`.repo/manifests.git/config` 的 `depth = 1` |
| 4 | 截至 2026-12-18 已 checkout **513/532** 个项目，剩余 19 个（含 docs、docs_cangjie、multimedia 4 个、kernel linux-6.6 等）仍可续传 | `find . -maxdepth 5 -name .git` 计数 |
| 5 | 无编译产物、无 SDK、无法运行构建：**任何「跑起来会怎样」都是 unverifiable** | 无 `out/`、无 `prebuilts/` |
| 6 | 每个子仓是独立 Git 仓库（`.git` 是指向 `.repo/projects/...` 的符号链接） | `ls -la foundation/ability/ability_runtime/.git` |
| 7 | 源码里大量存在 **lite 版**（`*_lite`、`ace_engine_lite`、`ability_lite` 等），与标准系统代码同名不同实现 | manifest 路径列举 |
| 8 | 主干编程语言：C/C++（系统服务、框架）、ArkTS/TS（应用与 SDK）、GN/GNI（构建）、Python（构建工具 hb） | 各仓扩展名统计（见下） |

### 1.1 已同步核心子仓体量（规划期实测）

| 子仓 | C/C++ 文件 | C/C++ 行数 | .ets/.ts 文件 | GN/GNI |
| --- | ---: | ---: | ---: | ---: |
| `foundation/arkui/ace_engine` | 15291 | 5,488,477 | 9217 | 664 |
| `foundation/ability/ability_runtime` | 6808 | 1,565,391 | 241 | 1687 |
| `foundation/graphic/graphic_2d` | 6360 | 1,896,336 | 19 | 773 |
| `foundation/communication/dsoftbus` | 3039 | 882,924 | 0 | 411 |
| `foundation/bundlemanager/bundle_framework` | 2358 | 836,125 | 1393 | 976 |
| `foundation/multimedia/audio_framework` | 2727 | 1,058,043 | 53 | 343 |
| `foundation/window/window_manager` | 1954 | 932,433 | 26 | 238 |
| `foundation/communication/ipc` | 661 | 146,865 | 8 | 279 |
| `base/startup/init` | 960 | 137,279 | 0 | 78 |
| `base/startup/appspawn` | 342 | 118,228 | 0 | 80 |
| `foundation/systemabilitymgr/samgr` | 262 | 77,596 | 0 | 23 |
| `foundation/systemabilitymgr/safwk` | 111 | 16,768 | 0 | 25 |
| `foundation/arkui/napi` | 427 | 213,396 | 0 | 144 |
| `base/hiviewdfx/hilog` | 200 | 24,480 | 1 | 53 |
| `base/hiviewdfx/hiview` | 1740 | 231,600 | 6 | 240 |
| `base/security/access_token` | 1325 | 282,685 | 5 | 289 |
| `base/security/huks` | 1297 | 343,454 | 0 | 161 |
| `drivers/hdf_core` | 1503 | 306,663 | 0 | 138 |
| `foundation/resourceschedule/ffrt` | 267 | 48,317 | 0 | 4 |
| `arkcompiler/ets_frontend` | 2576 | 640,133 | 6763 | 31 |
| `build`（构建系统） | 20 | 1,087 | 0 | 225 |

> 体量最大的是 `ace_engine`（约 550 万行 C++），**一个 Agent 不可能读全**；
> 所以每条流程只给「范围 + 入口锚点 + 必答问题」，不允许整仓通读。

### 1.2 树完整性（决定 unverifiable 边界）

| 项 | 状态 | 后果 |
| --- | --- | --- |
| 核心子系统（startup / systemabilitymgr / ability / arkui / graphic / window / communication / multimedia / bundlemanager / hdf / security / hiviewdfx） | ✅ 已 checkout | 常规源码探索可行 |
| `arkcompiler/ets_runtime`、`arkcompiler/runtime_core` | ✅ 2026-12-18 已 checkout | FLOW-07 可读运行时入口 |
| `third_party/*`（183 个子仓） | ⚠️ 已 checkout 128 个（含 node/skia/jinja2），仍缺 typescript、mindspore 等 | 第三方库内部行为部分不可读 |
| `productdefine/common` | ✅ 已 checkout（products 3 个 + base 3 个 + inherit 10 个） | 产品配置可读 |
| `prebuilts/`、`out/` | ❌ 不存在 | **不能编译、不能跑测试**；构建流程只能读脚本 |
| `.git` 历史 | ⚠️ shallow depth=1 | `git log`/`git blame` 只能看 1 个提交；版本溯源不可用 |
| lite 版子系统（`*_lite`、`ace_engine_lite` 等） | ✅/⚠️ 部分存在 | 标准系统流程**明确不写 lite**，除非说明对比 |
| 充分说明 | 每个文档必须把不可得项写进 front-matter 的 `unverifiable` 与正文 `## 8. open_questions` | |

---

## 二、为什么切 10 条流程

OpenHarmony 的「重要流程」不是按仓库切，而是按**一次用户操作穿过哪些子系统**切。
本计划冻结 10 条主流程，覆盖从「上电」到「一个 ArkUI 页面出图」，外加两条贯穿性基础设施
（IPC、DFX），以及安全与多媒体两条能力链：

| ID | 流程 | Agent | 文档 | 核心问题 |
| --- | --- | --- | --- | --- |
| FLOW-01 | 工程结构、repo 多仓组织与构建系统 | `flow-overview` | `01-repo-and-build.md` | 532 个仓怎么拼成一棵树？`build.sh`/`hb`/GN/ninja 各干什么？子系统配置在哪？ |
| FLOW-02 | 系统启动与 SA 加载（init → appspawn → samgr → safwk） | `flow-boot` | `02-boot-and-sa.md` | 内核启动后 `init` 怎么挂载、拉起服务？SA 怎么注册、按需加载、进程怎么起？ |
| FLOW-03 | 跨进程通信 IPC/RPC 与分布式软总线 | `flow-ipc` | `03-ipc-and-dsoftbus.md` | `SendRequest` 怎么走到对端？Parcel 怎么编解码？dbinder / softbus 怎么跨设备？ |
| FLOW-04 | 应用包管理与安装（BundleManagerService） | `flow-bundle` | `04-bundle-install.md` | HAP 安装从 `BundleInstaller::Install` 到落盘、校验、注册发生了什么？ |
| FLOW-05 | 应用启动与生命周期（AbilityManagerService → Ability → AceAbility） | `flow-ability` | `05-ability-launch.md` | 点图标到 `StartAbility`、调度、拉起进程、创建 Ability、`OnStart` 的完整链路？ |
| FLOW-06 | ArkUI 渲染与上屏（ace_engine → graphic_2d → window/surface） | `flow-render` | `06-arkui-render.md` | UI 描述如何变成 render node、如何提交到 RS、如何合成上屏？ |
| FLOW-07 | ArkTS/JS 运行时与 NAPI 桥（arkcompiler + napi） | `flow-runtime` | `07-arkts-napi.md` | `.ets` 怎么编译/执行？NAPI 模块怎么注册、加载、跨越 JS↔C++？ |
| FLOW-08 | 音频子系统（AudioPolicy/AudioServer → HDF） | `flow-audio` | `08-audio.md` | 播放/录音从应用 API 到 AudioPolicy、AudioServer、HDF 的链路？ |
| FLOW-09 | 安全：AccessToken、HUKS、应用签名与权限 | `flow-security` | `09-security.md` | 进程的 token 怎么来的？权限怎么校验？密钥怎么存？加签怎么验？ |
| FLOW-10 | DFX 与调试：Hilog、Hiview、hitrace 与 hdc | `flow-dfx` | `10-dfx-and-debug.md` | 日志怎么写、落盘、回读？故障事件怎么采集？hdc 怎么连设备、传文件、起 shell？ |

### 2.1 为什么这样切

1. **按调用链而非目录**：每条流程都是一条可走通的链路（入口符号 → 出口符号），
   跨的子系统数 ≤ 5，Agent 能在一次会话内读完。
2. **覆盖启动/运行/渲染/通信/安全/多媒体/调试七个面**，这是 OpenHarmony 标准系统最常被问的七类问题。
3. **刻意不切 lite 版**：`ability_lite`、`ace_engine_lite`、`hilog_lite` 等由 FLOW-01 的地图说明其存在与边界，
   其余流程只写 standard 形态（避免一个文档讲两套实现）。
4. **合并「安全」为一条**：AccessToken / HUKS / 签名校验三者共同回答「这个调用凭什么被允许」，
   拆开会产生大量互相引用的重复段落。
5. **DFX 单独一条**：日志/故障/调试是排障的公共基础设施，不适合塞进任一业务流程。

---

## 三、文档如何由总控关联起来

### 3.1 三份计划文件 + 一份总索引

| 文件 | 作用 | 谁维护 | 冻结后可否改 |
| --- | --- | --- | --- |
| `plan/00-execution-plan.md`（本文件） | 为什么是这 10 条、批次、验收标准 | 总控 | 只能追加修订记录 |
| `plan/01-contract.md` | 每条流程的 scope_in/scope_out、handoff 锚点、文档格式契约 | 总控 | 仅总控可改，改要留痕 |
| `plan/02-agent-prompts.md` | 10 个子 Agent 的完整提示词 | 总控 | 启动后冻结（可在 run-log 记录偏差） |
| `plan/03-run-log.md` | 执行日志：批次、偏差、契约修订 | 总控 | 持续追加 |
| `docs/INDEX.md` | 唯一入口：10 条流程清单 + 衔接图 + 阅读路径 + 术语表 | 总控 | 随完成状态更新 |

### 3.2 关联机制：handoff anchor（交接锚点）

每条流程文档在 front-matter 里声明 `entry_anchor` / `exit_anchor` / `handoff`；
总控在 `01-contract.md` 里**集中登记**所有 `H-XXX` 交接锚点，每个
`H-XXX` 规定「上游流程的出口符号 → 下游流程的入口符号」：

| anchor_id | from（上游出口） | to（下游入口） | 衔接含义 |
| --- | --- | --- | --- |
| `H-BUILD-TO-BOOT` | FLOW-01 `build/hb/main.py` 构建入口 | FLOW-02 `base/startup/init` `main` | 构建产物/镜像就是启动代码 |
| `H-BOOT-TO-SA` | FLOW-02 `samgr` `SystemAbilityManager::Init` | FLOW-03 `samgr`/`IPC` 注册代理 | SA 框架建在 IPC 之上 |
| `H-SA-TO-ABILITY` | FLOW-02 `samgr::LoadSystemAbility` | FLOW-05 `AbilityManagerService` | 应用框架 SA 由 samgr 拉起 |
| `H-IPC-TO-ALL` | FLOW-03 `IRemoteObject` | FLOW-05/06/08/09 的各个 `*Manager`/`*Service` | 所有跨进程调用走 IPC |
| `H-BUNDLE-TO-ABILITY` | FLOW-04 `BundleMgrService` | FLOW-05 `AbilityManagerService` | 启动前查 bundle 信息 |
| `H-ABILITY-TO-RENDER` | FLOW-05 `AbilityImpl::Start`/`AceAbility::OnStart` | FLOW-06 `AceContainer`/`PipelineContext` | 应用窗口创建触发 UI 渲染 |
| `H-RENDER-TO-SURFACE` | FLOW-06 `RSRenderThread` | FLOW-06 `Surface`/window_manager | 渲染结果提交上屏 |
| `H-RUNTIME-TO-ABILITY` | FLOW-07 `NativeModuleManager::LoadNativeModule` | FLOW-05 `js_ui_ability` | ArkTS 页面代码通过 NAPI 进入 Ability 框架 |
| `H-TOKEN-TO-ALL` | FLOW-09 `AccessTokenManagerService` | FLOW-05/03 | token 校验落在每次跨进程调用 |
| `H-DFX-TO-ALL` | FLOW-10 `HiLog`/`Hiview` | 全部流程的日志/事件 | 所有子系统写日志与事件 |

> 子 Agent 只能使用 `01-contract.md` 里登记过的 `H-XXX`；自创 anchor_id 视为违约（打回）。

### 3.3 数据流

```
prompt.md（上游规则）
    │
    ▼
plan/00-execution-plan.md ──► plan/01-contract.md ──► plan/02-agent-prompts.md
                                      │                       │
                                      ▼                       ▼
                               （冻结的契约）         subagent ×10（只读源码，只写自己的 docs 文件）
                                      │                       │
                                      ▼                       ▼
                              plan/03-run-log.md      docs/01..10-*.md（各自 front-matter + 8 节）
                                      │                       │
                                      └───────────► docs/INDEX.md（总控汇总：衔接图 + 阅读路径）
                                      │
                                      ▼
                              docs/_audit.md（verify_anchors.py 机械校验报告）
```

总控（lead）的职责：
1. 规划期摸底（目录/体量/版本/完整性），冻结契约与提示词；
2. 编写 `plan/verify_anchors.py`（机械锚点校验器），并自测；
3. 按批次把「§0 通用前缀 + §N 任务块」拼成 `subagent` 调用；
4. 每批完成后复核：锚点校验 0 失败、front-matter 字段齐全、8 节齐全、handoff 只引用已登记 id；
5. 汇总 `docs/INDEX.md`，生成 `docs/_audit.md`，在 `03-run-log.md` 记录偏差。

---

## 四、批次与验收标准

### 4.1 批次

| 批次 | 流程 | 目的 |
| --- | --- | --- |
| 第 1 批 | FLOW-01、FLOW-02、FLOW-03 | 地基：地图 + 启动 + IPC（后续文档都会引用它们） |
| 第 2 批 | FLOW-04、FLOW-05、FLOW-06 | 应用主链路：装包 → 启动 → 渲染 |
| 第 3 批 | FLOW-07、FLOW-08、FLOW-09、FLOW-10 | 运行时、多媒体、安全、DFX |
| 收尾 | 总控 | INDEX + _audit + run-log |

### 4.2 每个子 Agent 的交付验收（违反即打回）

1. **唯一可写文件**：`docs/<NN>-<slug>.md`；禁止改源码、改 `plan/`、改别人的 docs。
2. **front-matter** 字段齐全（见 `01-contract.md` §三）。
3. **8 节正文**齐全（见 `02-agent-prompts.md` §0）。
4. **锚点表 ≥ 12 条**，每条符号真实出现在该行（±1 行容错），且正文引用过。
5. **所有源码位置**统一为 `[文件名:行号](../../../openharmony/相对路径#L行号)`，
   路径必须相对当前 markdown 文档，VSCode 可点击跳转。
6. 自己跑 `python3 plan/verify_anchors.py --doc <NN>`，**0 失败**才交回。
7. 完成后用 ≤200 字回报总控：文档路径、锚点条数、unverifiable 条数、open_questions 条数、与契约不符之处。

### 4.3 红线

- ❌ 编造行号或符号（一票否决）
- ❌ 用「应该是/通常」补齐查不到的内容（必须写进 `open_questions`）
- ❌ 把 lite 版代码当成 standard 版写
- ❌ 自创 handoff anchor
- ❌ 把「其他仓库的通用原理」照抄成「OpenHarmony 的实现」

---

## 五、环境事实（已由总控实测，子 Agent 可直接引用）

1. **源码根**：`/home/edwin/SourceCode/openharmony`（只读）
2. **组织方式**：repo 多仓。`.repo/project.list` 有 532 行；`.repo/manifests/default.xml` include
   `ohos/ohos.xml`（519 个 project）+ `chipsets/all.xml`；remote 为 `gitcode.com/openharmony`，revision 为 `master`。
   manifest HEAD = `f61cde98`（2026-12-17）。
3. **版本**：`build/version.gni` 中 `sdk_version = "26.1.0.30"`、`api_version = "26"`、`api_platform_version` 等；
   `platform_version = "26.1.0"`、`release_type = "Canary1"`。
4. **子系统**：`build/subsystem_config.json` 共 63 个子系统，每个子系统有 `path` + `name`。
5. **构建**：仓库根 `build.sh`/`build.py` 是 `build/build_scripts/` 下的脚本软链；
   `build.sh` 最终调 `python3 build/hb/main.py build ...`；`hb` 在 `build/hb/main.py`；
   GN 模板在 `build/templates/common/ohos_templates.gni`（`template("ohos_group")` 等）；
   GN 基础配置在 `build/config/BUILDCONFIG.gn`。**本机无 `out/`、无 `prebuilts/`、无 SDK，不能真的编译。**
6. **shallow**：每个子仓 `git rev-parse --is-shallow-repository` = true（depth=1），
   `git log` 仅 1 个提交；历史/作者信息不可用。
7. **当前已 checkout 的核心子仓**（规划期确认）：
   `build`、`base/startup/{init,appspawn}`、`foundation/systemabilitymgr/{samgr,safwk}`、
   `foundation/ability/ability_runtime`、`foundation/bundlemanager/bundle_framework`、
   `foundation/communication/{ipc,dsoftbus}`、`foundation/arkui/{ace_engine,napi,ace_engine_lite}`、
   `foundation/window/window_manager`、`foundation/graphic/{graphic_2d,graphic_surface}`、
   `foundation/multimedia/{audio_framework,media_foundation}`、`foundation/resourceschedule/{ffrt,background_task_mgr}`、
   `base/hiviewdfx/{hilog,hiview}`、`base/security/{access_token,appverify,huks}`、`drivers/hdf_core`、
   `commonlibrary/c_utils`、`arkcompiler/{ets_frontend,jsvm}`、`developtools/hdc`。
8. **截至 2026-12-18 复查的同步状态**：已 checkout 513/532 个子仓；`arkcompiler/{ets_runtime,runtime_core}`、`foundation/multimodalinput`、`productdefine/common`、`interface/sdk-js`、`third_party/{node,skia,jinja2}` 等已补齐；仍未 checkout 的 19 个见 `plan/03-run-log.md` §2.2。
   **规则：若你的流程文档引用的子仓仍未 checkout，先检查它当前是否存在；不存在就把相关结论标 unverifiable，不要等到“应该会有”。**
9. **规划期 document 根目录**：`/home/edwin/SourceCode/source_learn/openharmony/`
   下已建 `plan/` 与 `docs/`。

---

## 六、已知风险与应对

| 风险 | 应对 |
| --- | --- |
| 子仓未同步完成，Agent 找不到入口文件 | 提示词已写「先检查文件是否存在，不存在就标 unverifiable」；总控在批次启动前再 `ls` 一次 |
| ArkUI 550 万行太大跑偏 | FLOW-06 只要求 Pipeline / Render 两大主线，明确列出必读文件 |
| shallow 导致无法 `git log` 判断历史 | 提示词禁止依赖 `git log` 下结论；版本用 `git rev-parse HEAD` |
| 多仓路径容易写错相对路径 | `docs/*.md` 用 `../../../openharmony/<repo>/<path>`；校验脚本逐条验证目标存在 |
| 子 Agent 自创 handoff | 契约 §二 预先登记 `H-XXX`；`verify_anchors.py` 不检查 handoff，由总控人工核对 |
| 后台 `repo sync` 还在跑，可能改变文件 mtime | 只读分析不受影响；不影响锚点行号（shallow 检出后不会变） |

---

## 七、交付清单

- `plan/00-execution-plan.md`（本文件）
- `plan/01-contract.md`
- `plan/02-agent-prompts.md`
- `plan/03-run-log.md`
- `plan/verify_anchors.py`
- `docs/INDEX.md`
- `docs/01-repo-and-build.md` … `docs/10-dfx-and-debug.md`（10 份）
- `docs/_audit.md`（机械校验报告）

---

## 八、修订记录

| 版本 | 日期 | 修改者 | 说明 |
| --- | --- | --- | --- |
| v1 | 2026-12-17 | lead | 初版冻结 |
