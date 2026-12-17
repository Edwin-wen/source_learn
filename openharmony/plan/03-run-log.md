---
doc_id: RUNLOG
title: OpenHarmony 源码探索 · 执行日志
owner: lead
status: done
confidence: high
source_root: /home/edwin/SourceCode/openharmony
source_rev: manifest f61cde98
started_at: 2026-12-17
---

# 执行日志（03-run-log.md）

> 总控（lead）维护。记录批次、每个 Agent 的偏差、契约修订。
> **每次修订契约都必须在本文件追加一行**，并同步 `01-contract.md` 的修订记录表。

---

## 一、阶段状态总览

| 步骤 | 动作 | 状态 | 产出 |
| --- | --- | --- | --- |
| S0 | 源码同步（repo sync，shallow depth=1） | 🔄 进行中（后台） | 2026-12-18 复查：513/532 已 checkout，剩余 19 个（见 §2.2） |
| S0b | 摸底：目录体量、多仓结构、子系统数 | ✅ 完成 | `00-execution-plan.md` §一 |
| S1 | 冻结契约与提示词 | ✅ 完成 | `01-contract.md`、`02-agent-prompts.md` |
| S2 | 写锚点校验器 + 自测 | ✅ 完成 | `plan/verify_anchors.py` |
| S2b | 写 `docs/INDEX.md` 骨架 | ✅ 完成 | `docs/INDEX.md` |
| S3 | 第 1 批：FLOW-01 / FLOW-02 / FLOW-03 | ✅ 完成 | `docs/01`(42)、`02`(71)、`03`(67) |
| S4 | 总控核对第 1 批 | ✅ 完成 | 见 §四 |
| S5 | 第 2 批：FLOW-04 / FLOW-05 / FLOW-06 | ✅ 完成 | `docs/04`(56)、`05`(74)、`06`(84) |
| S6 | 第 3 批：FLOW-07 / FLOW-08 / FLOW-09 / FLOW-10 | ✅ 完成 | `docs/07`(70)、`08`(60)、`09`(72)、`10`(73) |
| S7 | 全量校验 + 生成 `_audit.md` | ✅ 完成 | `plan/_audit.md`：初版 669/669 语义、2699/2699 结构；2026-12-18 复查后 682/682 语义、2711/2711 结构，0 失败 |
| S8 | 交付汇报 | ✅ 完成 | 本文件 + `docs/INDEX.md` |

---

## 二、S0 摸底阶段 · 实测事实留痕

| # | 事实 | 实测命令/结果 |
| --- | --- | --- |
| 1 | 仓库由 **532** 个 git 项目组成 | `wc -l .repo/project.list` = 532 |
| 2 | manifest 含 519 个 project + chipsets | `grep -c '<project' .repo/manifests/ohos/ohos.xml` = 519 |
| 3 | 63 个子系统 | `build/subsystem_config.json` |
| 4 | 版本 | `build/version.gni`：sdk_version 26.1.0.30、api_version 26、platform_version 26.1.0、release_type Canary1 |
| 5 | 仓库总大小（同步完成后）约 18 GB | `du -sm` = 18G（含大量 .repo 对象） |
| 6 | shallow depth=1 | `.repo/manifests.git/config` 的 `depth = 1`；子仓 `git rev-parse --is-shallow-repository` = true |
| 7 | 顶层目录 | applications / arkcompiler / base / build / commonlibrary / developtools / device / domains / drivers / foundation / ... |
| 8 | 无 out/、无 prebuilts/、无 SDK | 不能编译、不能跑测试 |

### 2.1 已 checkout 核心子仓（规划期）

`build`、`base/startup/{init,appspawn}`、`foundation/systemabilitymgr/{samgr,safwk}`、
`foundation/ability/ability_runtime`、`foundation/bundlemanager/bundle_framework`、
`foundation/communication/{ipc,dsoftbus}`、`foundation/arkui/{ace_engine,napi,ace_engine_lite}`、
`foundation/window/window_manager`、`foundation/graphic/{graphic_2d,graphic_surface}`、
`foundation/multimedia/{audio_framework,media_foundation}`、`foundation/resourceschedule/{ffrt,background_task_mgr}`、
`base/hiviewdfx/{hilog,hiview,hitrace}`、`base/security/{access_token,appverify,huks}`、`drivers/hdf_core`、
`commonlibrary/c_utils`、`arkcompiler/{ets_frontend,ets_runtime,runtime_core,jsvm}`、`developtools/hdc`。

### 2.2 截至 2026-12-18 复查仍缺（共 19 个）

`applications/standard/app_samples`、`developtools/{hapsigner,profiler,smartperf_host}`、
`device/board/hihope`、`device/soc/{hisilicon,rockchip,unisoc}`、`docs`、`docs_cangjie`、
`foundation/multimedia/{av_codec,image_framework,player_framework,video_processing_engine}`、
`kernel/linux/{linux-6.6,patches}`、`test/xts/acts`、`third_party/{mindspore,typescript}`。
均与本文档集 10 条流程无直接依赖，已在相关文档 `unverifiable` 说明。

### 2.3 2026-12-18 复查新增检出（相对初版收尾）

`applications/sample/camera/{communication,screensaver}`、`kernel/linux/linux-5.10`、
`third_party/{libabigail,notofonts,skia,node,jinja2}`、`interface/sdk-js`、`productdefine/common`、
`foundation/multimodalinput/input`、`foundation/distributedhardware/device_manager` 等已补齐；
FLOW-01/02/03/04/05/07/08 中「未 checkout」的陈旧表述已同步修订（见 §七）。

---

## 三、S0 同步过程记录（踩坑）

- `repo sync` 初始无 `--depth`，全量下载速度约 2-3 MB/s，530 仓不可接受 → 改为
  `repo init --depth=1` 后 `repo sync -c --no-tags --no-clone-bundle`，先同步核心子仓，再后台全量。
- 环境缺 `git-lfs`：repo 配置了 `filter.lfs.smudge = git-lfs smudge --skip -- %f`，
  但机器没有 git-lfs，导致 checkout 报 `git-lfs: not found`、工作树残留大量「删除」状态。
  处理：从 GitHub 下载 git-lfs 3.6.1 安装到 `~/.local/bin`，再对受影响子仓做 `git reset --hard`。
- 中途多次强杀 `repo sync` 造成部分子仓 checkout 中断（工作树缺失），已用
  `git reset --hard HEAD` 修复（`ace_engine`、`graphic_2d`、`audio_framework`、`media_foundation`）。
- 后台全量 sync 中出现过 `fetch-pack: unexpected disconnect` / `index-pack` 输出失败的瞬时网络错误，
  重跑 `repo sync` 会断点续传；截至 2026-12-18 仍有 19 个子仓待补，不影响本文档集结论。

---

## 四、子 Agent 执行记录

| 流程 | Agent | 状态 | 锚点（语义/结构） | 偏差/发现 |
| --- | --- | --- | --- | --- |
| FLOW-01 | flow-overview | ✅ done | 初版 42/42、91/91；2026-12-18 复查后 47/47、96/96 | `build.sh` 默认 `using_hb_new=true` 直调 `hb`，仅 `--using_hb_new=false` 才走 `entry.py`→`build.py`；6 条 .xml 锚点不在校验器白名单，人工核对 |
| FLOW-02 | flow-boot | ✅ done | 71/71、241/241 | 标准 init 只见 .cfg 解析器；appspawn.rc 的 GN source 实际是 appspawn.cfg；samgr 直接 /system/bin/samgr；saspawn 开关默认 false |
| FLOW-03 | flow-ipc | ✅ done | 初版 67/67、328/328；复查后 70/70、331/331 | `InitSoftBusServer` 在 softbus_server.cpp:440 只是调用点，实现在 frame/common/softbus_server_frame.c:249；1 条 standard_defconfig 非白名单 |
| FLOW-04 | flow-bundle | ✅ done | 56/56、241/241 | 标准安装走 StreamInstall→BundleInstaller::Install(vector):150，path 版 :102 用于内部/测试；OnStart 注册 401 异步、501 本地定义与 samgr 定义不一致（入 open_questions）；测试占 bundle_framework C/C++ 约 58% |
| FLOW-05 | flow-ability | ✅ done | 74/74、404/404 | `js_ui_ability_instance.cpp` 不存在（是 js_ui_ability.cpp + ets_ui_ability_instance.cpp）；`ability.cpp:163` 属 FA 链，Stage 落点 `ui_ability.cpp:278`；AceAbility 仅 FA 触发，Stage 走 WindowScene::Init + onWindowStageCreate |
| FLOW-06 | flow-render | ✅ done | 84/84、310/310 | 存在旧管线 core/pipeline 与 NG 管线 core/pipeline_ng 两套，useNewPipe 运行期选择；H-ABILITY-TO-RUNTIME 的 from 填 CreateJSContext @ js_ui_ability.cpp:509 |
| FLOW-07 | flow-runtime | ✅ done | 初版 70/70、267/267；复查后 73/73、269/269 | es2abc 入口 es2panda/aot/main.cpp:430，产物 PANDA .abc；执行链 jsnapi_expo→js_pandafile_executor→ecma_vm→interpreter；NAPI 按 moduleName 拼 lib%s.z.so dlopen；jsvm 是依赖 libv8 的 C99 壳，与 NAPI 不相交 |
| FLOW-08 | flow-audio | ✅ done | 初版 60/60、285/285；复查后 62/62、287/287 | SA 3009/3001 同进程 audio_server；HDF 入口 drivers/hdf_core/adapter/uhdf2/manager/device_manager.c:28；audio_host init 服务定义未找到（unverifiable） |
| FLOW-09 | flow-security | ✅ done | 72/72、235/235 | handoff 额外一条 FLOW-05 out（同 H-TOKEN-TO-ALL，契约允许）；exit_anchor 用 InitHapToken |
| FLOW-10 | flow-dfx | ✅ done | 73/73、297/297 | 首次 agent 中途失败、由新 agent 重做；hilog 客户端在 frameworks/libhilog（不在 frameworks/native）；hdc UDS 闭环与默认落盘发起方入 open_questions |

---

## 五、契约修订记录

| 版本 | 日期 | 修改者 | 说明 |
| --- | --- | --- | --- |
| 1 | 2026-12-17 | lead | 初版冻结 |

> 执行中发现的实际偏差（如 `js_ui_ability_instance.cpp` 不存在、Stage/FA 分流、hilog 客户端路径等）
> **未改写契约**，而是由各文档在第 3/6/8 节如实记录，保持「契约冻结、事实入文档」的原则。
> 这些修正可在下一次迭代并入契约 v2。

---

## 六、2026-12-18 复查修订

- `repo sync` 续跑后新增检出 `productdefine/common`、`interface/sdk-js`、`third_party/{node,skia,jinja2}`、
  `kernel/linux/linux-5.10`、`applications/sample/camera/{communication,screensaver}` 等；
- 同步修订了 docs/01~10 与 INDEX 中「未 checkout / 未同步」的陈旧表述（FLOW-01 顶层目录改为 19 个、
  FLOW-03/08 补充 `@ohos.rpc.d.ts` / `@ohos.multimedia.audio.d.ts` 锚点、FLOW-07 补 `third_party/node/src/node_api.h` 锚点）；
- 新增的锚点见各文档锚点表；全量校验结果见 §七。

## 七、最终校验

| 项 | 结果 |
| --- | --- |
| 流程文档 | 10/10 完成 |
| 语义锚点 | 682/682（100.0%，0 失败） |
| 结构锚点 | 2711/2711（100.0%，0 失败，跳过 36 条非源码链接） |
| 校验报告 | `plan/_audit.md` |
| 总索引 | `docs/INDEX.md`（已更新为 done） |
