---
doc_id: FLOW-01
title: 工程结构、repo 多仓组织与构建系统
owner: flow-overview
status: done
confidence: high
source_root: /home/edwin/SourceCode/openharmony
source_rev: "manifest f61cde98"
scope_in:
  - "顶层目录与 63 个子系统的对应关系（build/subsystem_config.json）"
  - "repo 多仓结构：.repo/project.list、.repo/manifests/default.xml 及其 ohos/ohos.xml、chipsets/all.xml"
  - "构建入口链：build.sh / build.py → build/hb/main.py → OHOSBuildModule"
  - "GN 层：.gn、BUILDCONFIG.gn、ohos_templates.gni、bundle.json、config.gni"
  - "hb set/build/clean 的职责与产品配置位置（productdefine/common）"
  - "多仓寻址方法（ls/find/grep、manifest 反查、子系统配置反查）"
scope_out:
  - "单条业务链路的内部机制（FLOW-02~10 展开）"
  - "LiteOS/Lite 版本（mini/small）构建细节，仅点名"
  - "532 个子仓逐个列举、183 个 third_party 逐个列举"
entry_anchor: "main @ build/build_scripts/build.py:88"
exit_anchor: "BuildArgsResolver @ build/hb/resolver/build_args_resolver.py:54"
handoff:
  - peer: FLOW-02
    direction: out
    anchor_id: "H-BUILD-TO-BOOT"
    from: "main @ build/build_scripts/build.py:88"
    to: "main @ base/startup/init/services/init/standard/main_early.c:18"
unverifiable:
  - "本机无 out/、prebuilts/、SDK，无法实际执行 build.sh/hb/GN/ninja；构建链结论全部来自静态代码与脚本阅读"
  - "productdefine/common/products 目录只含 system_arm_default、system_arm64_default、ohos-sdk 三个产品定义（2026-12-18 实际 checkout 内容）；其余产品定义走未逐个核对的 vendor 产品仓/chipsets overlay"
  - "chipsets/ 下各板卡 overlay 的内容只确认了 include 路径与存在，未逐个核对"
  - "532 个子仓中已 checkout 513 个（19 个顶层目录）；剩余 19 个子仓（app_samples、docs、docs_cangjie、developtools 若干、device 板卡、multimedia 4 个、kernel/linux-6.6、kernel/linux/patches、test/xts/acts、third_party/{mindspore,typescript} 等）尚未同步"
  - "third_party/* 已 checkout 128 个子仓（含 skia、node、jinja2 等），manifest 共 183 个；未 checkout 的子仓（typescript、mindspore 等）无法实读"
open_questions:
  - "build.sh 与 build.py 谁才是 CI 的正式入口：build.sh 在 using_hb_new=true（默认）时直接调 hb，只有 --using_hb_new=false 时经 entry.py 走 build.py；两条路径当前都保留，哪条是主干需看 CI 配置（本机无 CI 脚本）"
  - "产品配置权威来源：productdefine/common 已 checkout（products/ 三个产品 + base/ 三个系统级配置 + inherit/*.json），hb 也会扫 vendor/<company>/products 与 out/products_ext/vendor；vendor 产品定义与 productdefine/common 的优先级仍需复核"
  - "63 个子系统与 productdefine/base 的合并：productdefine/common/base/{standard,small,mini}_system.json 已可读，但 preloader 如何与 build/subsystem_config.json 合并仍未实测"
  - "配置缓存（build/scripts/configuration_cache.py）与增量基线 let 构建跳过 GN 的完整条件未展开，属后续可深入项"
---

# FLOW-01 工程结构、repo 多仓组织与构建系统

> 阅读对象：第一次打开这棵树、想知道「目录怎么来的、一个文件该去哪找、一次 `./build.sh` 到底跑了什么」的人。
> 所有源码位置都是相对本文件的 VSCode 可跳转链接（`../../../openharmony/...`），行号已用 `plan/verify_anchors.py` 机械校验。

---

## 1. 一句话总览

**OpenHarmony 不是一棵 git 仓库，而是 `repo` 把 532 个独立 git 子仓按 manifest 拼到同一棵工作树里；`./build.sh` 是 bash 壳，真正的大脑是 Python 工具 `hb`，它把「产品 + 子系统 + 组件」编译成 GN 参数与 `out/<product>/build_configs/*.gni`，再交给 GN 生成 ninja、由 ninja 调 clang/工具链产出 `out/` 下的镜像与 SDK。**

三个数字先记住：**532** 个 Git 项目（manifest 里的 `<project>` 总数，其中 183 个在 `third_party/`）、**63** 个子系统（`build/subsystem_config.json`）、**1** 个总入口 `./build.sh`（顶层是 repo 生成的符号链接之一）。

---

## 2. 时序图

从「人敲 `./build.sh --product-name xxx`」到「产出 ninja 编译」的真实符号链（语言：bash → Python → GN → ninja）：

```mermaid
sequenceDiagram
    autonumber
    actor Dev as 开发者
    participant Sh as "build/build_scripts/build.sh (bash)"
    participant Py as "build/build_scripts/build.py (Python)"
    participant Entry as "build/scripts/entry.py (Python)"
    participant HbMain as "build/hb/main.py :: Main.main() (Python)"
    participant Resolver as "BuildArgsResolver (Python)"
    participant SetMod as "OHOSSetModule.set_product()"
    participant Pre as "OHOSPreloader.run()"
    participant Loader as "OHOSLoader.run()"
    participant Gen as "Gn._execute_gn_gen_cmd()"
    participant Nin as "Ninja._execute_ninja_cmd()"
    participant GN as "gn gen -> out/<product>/args.gn & build.ninja"
    participant Art as "out/<product>/ (镜像/组件)"

    Dev->>Sh: ./build.sh --product-name <p>
    Note over Sh: find_top 靠 .gn 向上找根<br/>:49； 检查 shell/预置 python/node/ohpm
    alt using_hb_new = true (默认)
        Sh->>HbMain: python3 build/hb/main.py build <args> (:313)
    else --using_hb_new=false
        Sh->>Entry: python3 build/scripts/entry.py (:289)
        Entry->>Py: do_build() 拼 cmd 调 build.py (:40-41)
        Py->>Py: find_top() (:32) / get_python() (:42)
        Py->>HbMain: Popen [python, build/hb/main.py, build, *args] (:73,:84)
    end
    HbMain->>HbMain: Main.main() 查 module_initializers[:112] → _init_build_module() (:165)
    alt 带 --product-name
        HbMain->>SetMod: 临时 OHOSSetModule.set_product() (:174-175)
        SetMod->>Resolver: resolve_product_name() (set_args_resolver.py:36)
        Resolver-->>SetMod: 写 Config（含 subsystem_config_json，默认 build/subsystem_config.json :91）
    end
    HbMain->>Resolver: BuildArgsResolver(args_dict) (:181)
    HbMain->>Pre: OHOSPreloader() (:177)
    HbMain->>Loader: OHOSLoader() (:178)
    HbMain->>Gen: Gn() (:179)
    HbMain->>Nin: Ninja() (:180)
    HbMain->>HbMain: module.run() (:140) → OHOSBuildModule.run() (:70)

    Note over HbMain,Loader: BuildModuleInterface.run() phases (:63)
    HbMain->>Pre: _prebuild_and_preload() → preloader.run()
    Pre-->>HbMain: out/preloader/<product>/{build_config.json,parts_config.json,subsystem_config.json}
    HbMain->>Loader: _load() → loader.run()
    Loader-->>HbMain: 扫描子系统 bundle.json，生成 build_configs/parts_list.gni 等
    HbMain->>Gen: _gn() → target_generator.run() (gn.py:54)
    Gen->>GN: gn gen --args=... out/<product> (gn.py:102-103)
    GN-->>HbMain: build.ninja / args.gn
    HbMain->>Nin: _ninja() → target_compiler.run() (ninja.py:38)
    Nin->>Art: ninja 编译/打包 (ninja.py:41-45)
    Art-->>Dev: out/<product>/... 产物
```

**读图要点**：

- `build.sh` 默认（`using_hb_new=true`）**直接**调用 `build/hb/main.py`，不经过 `build.py`；`build.py` 是 `entry.py`（以及 README/旧脚本）走的另一条等价入口。见 [build.sh:313](../../../openharmony/build/build_scripts/build.sh#L313) 与 [entry.py:40](../../../openharmony/build/scripts/entry.py#L40)。
- `OHOSPreloader`/`OHOSLoader`/`Gn`/`Ninja` 在 `main.py` 里一次性组装进 `OHOSBuildModule`，分别是「预生成配置 → 扫组件 → GN → ninja」四个阶段，见 [main.py:177](../../../openharmony/build/hb/main.py#L177)。
- GN 产出的 `build.ninja` 之后才是真正的 C/C++/ArkTS 编译，属于 ninja/clang 的事，不是 hb 的事。

---

## 3. 分阶段正文

### 3.1 顶层目录：工作树不是单仓，是 manifest 的投影

**做什么**：`/home/edwin/SourceCode/openharmony` 顶层当前有 19 个目录：`applications`、`arkcompiler`、`base`、`build`、`commonlibrary`、`community`、`developtools`、`device`、`domains`、`drivers`、`foundation`、`ide`、`interface`、`kernel`、`napi_generator`、`productdefine`、`test`、`third_party`、`vendor`，加上四个符号链接（三个指向 `build/` 的 `build.sh`/`build.py`/`.gn`，以及 `qemu-run -> vendor/ohemu/common/qemu-run`）。完整 manifest 里共有 21 个顶层目录，本机尚未 checkout 的有 `docs`、`docs_cangjie` 两个（见 `.repo/project.list` 对应项）。

按 manifest 的 532 个 `<project path=...>` 统计顶层归属：`third_party` 183、`foundation` 121、`base` 111、`applications` 39、`test` 12、`developtools` 11、`kernel` 9、`commonlibrary` 8、`device` 8、`arkcompiler` 7、`drivers` 5、`vendor` 5，其余各 1~3。可见 **`base/` 与 `foundation/` 是主体**（232 个仓）。

**关键锚点**：
- [ohos.xml:182](../../../openharmony/.repo/manifests/ohos/ohos.xml#L182)：`build` 这个 project 定义了三个顶层 `<linkfile>`（`build.sh`、`.gn`、`build.py`），所以顶层的这三个文件是 repo 生成的符号链接，不是手工文件。
- [ohos.xml:79](../../../openharmony/.repo/manifests/ohos/ohos.xml#L79)：`startup_init` → `base/startup/init`，这是 FLOW-02 的入口仓。
- [subsystem_config.json:54](../../../openharmony/build/subsystem_config.json#L54)：`"ability"` 条目，是「子系统名 → 目录」映射的样例。

**为什么这么设计**：OpenHarmony 把大系统拆成可独立发版、独立 CI 的 git 仓（每个目录一个仓，如 `foundation/ability/ability_runtime` 是一个仓），再由 manifest 决定「这个产品/板卡拉哪些仓」。这样不同产品可以只同步需要的子仓（repo `groups` 里的 `ohos:standard`、`ohos:chipset` 等），也便于按仓做代码归属与合入。

**常见误解**：
- 以为顶层目录是「一个仓库里的目录」——其实每个子目录可能自己就是独立 git 仓（见 3.2）。
- 以为 `build.sh`/`build.py`/`.gn` 在 `build/` 里也有同名文件，是重复维护——它们就是 repo `linkfile` 生成的软链，指向 `build/build_scripts/*` 与 `build/core/gn/dotfile.gn`。
- 当前工作树是 **513/532 个仓已 checkout**（`find . -name .git` 计），不是完整树，还剩 19 个仓未同步（`applications/standard/app_samples`、`developtools/{hapsigner,profiler,smartperf_host}`、`device/board/hihope`、`device/soc/{hisilicon,rockchip,unisoc}`、`docs`、`docs_cangjie`、`foundation/multimedia/{av_codec,image_framework,player_framework,video_processing_engine}`、`kernel/linux/{linux-6.6,patches}`、`test/xts/acts`、`third_party/{mindspore,typescript}`）；因此某个目录缺失要区分「manifest 没有」与「本机没同步」。

### 3.2 repo 多仓：.repo 是元数据，工作树是拼出来的

**做什么**：
- `.repo/project.list`：**532 行**，每行一个子仓在源码树中的路径（如 `foundation/ability/ability_runtime`），repo 据此知道「哪些路径是独立 git 仓」。
- `.repo/manifests/default.xml`：repo 入口 manifest，本身很短，只做两件事：定义两个 remote（`origin` 指向 gitee、`gitcode` 指向 gitcode.com）和一个 `<default remote="gitcode" revision="master">`，然后用 **两个 `<include>`** 把真正的项目清单引进来。见 [default.xml:21](../../../openharmony/.repo/manifests/default.xml#L21)（include `ohos/ohos.xml`）和 [default.xml:22](../../../openharmony/.repo/manifests/default.xml#L22)（include `chipsets/all.xml`）。remote 行见 [default.xml:18](../../../openharmony/.repo/manifests/default.xml#L18)。
- `.repo/manifests/ohos/ohos.xml`：**519 个 `<project>`**，所有 `ohos:standard/system` 等通用 project 的定义；行 182-184 的 `linkfile` 生成顶层 symlink；行 379 还给 `third_party/mindspore` 生成了一个 `foundation/ai/mindspore` 链接。
- `.repo/manifests/chipsets/all.xml`：板卡/芯片相关 project 的入口，它再 `<include>` 各板卡的 xml（见 [all.xml:5](../../../openharmony/.repo/manifests/chipsets/all.xml#L5)），当前共 13 个 project，补齐 532 = 519 + 13。
- 子仓的 `.git` **是符号链接**，例如 `build/.git -> ../.repo/projects/build.git`、`foundation/systemabilitymgr/samgr/.git -> ../../../.repo/projects/foundation/systemabilitymgr/samgr.git`；真实的 git 对象和 refs 都放在 `.repo/projects/` 下，repo 用符号链接把它们「挂」回各子目录。
- **根目录没有 `.git`**：`ls .git` 报不存在；因为没有「总仓」，只有 `.repo/projects/` 里每个子仓各自的 git 目录。
- `.repo/manifest.xml` 只有一行 `<include name="default.xml" />`，是 repo 生成的当前 manifest 指针；manifest 仓最近一次提交为 `f61cde98`（2026-12-17，本机 `.repo/manifests` 的 HEAD）。

**关键锚点**：
- [default.xml:18](../../../openharmony/.repo/manifests/default.xml#L18)：gitcode remote 定义。
- [default.xml:21](../../../openharmony/.repo/manifests/default.xml#L21)：`<include name="ohos/ohos.xml"/>`。
- [ohos.xml:22](../../../openharmony/.repo/manifests/ohos/ohos.xml#L22)：一个典型 `<project>` 行（`groups` + `path` + `revision`）。
- [ohos.xml:182](../../../openharmony/.repo/manifests/ohos/ohos.xml#L182)：`linkfile` 生成 `build.sh`。

**为什么这么设计**：git 本身不支持「一个工作树里混合很多仓库」，repo 用「manifest（XML 描述）+ 每仓独立 .git + 链接/浅克隆」解决。manifest 可以 include，意味着产品/板卡可以只增补自己的 project 而不改公共清单；`groups` 让 `repo init -g` 按形态（mini/small/standard/system/chipset）裁剪。

**常见误解**：
- 在根目录敲 `git log` 找不到仓库，以为源码树坏了——应当进到某个子仓（如 `cd build && git log`）或看 `.repo/manifests`。
- 以为 `.git` 是指向 `.repo` 的软链是 bug——这是 repo 的标准布局；也意味着**不要在根目录 `rm -rf .git`**，会误删真实 git 目录（根目录本来也没有）。
- 以为每个子仓都有完整历史——本机各仓是 **shallow（depth=1）**，`git log` 只剩 1 个提交（如 `build` 只有 `006fe05`），不要依赖 git 历史做溯源。
- 以为 `default.xml` 里能看到 532 个 project——它只有 2 个 include，真正清单在 `ohos/ohos.xml` 与 `chipsets/*`。
- `third_party/` 已 checkout 大部分子仓（128/183），但仍有未同步的（如 `third_party/typescript`、`third_party/mindspore`），`find` 搜不到时不代表 manifest 里没有。

### 3.3 构建入口链：bash → Python → hb

**做什么**：四层各司其职。

1. **`./build.sh`（bash 壳）**，实体在 `build/build_scripts/build.sh`，顶层是软链：
   - 检查 shell 必须是 bash（`check_shell_environment`，行 19）、`uname -s` 只支持 Linux（Darwin 直接失败）；
   - 从脚本位置向上找 `.gn` 定位 `SOURCE_ROOT_DIR`（[build.sh:49](../../../openharmony/build/build_scripts/build.sh#L49)）；
   - 设置 host 架构、预置 `prebuilts/python`（`PYTHON3`）、`prebuilts/build-tools`、node 14.21.1、hvigor/ohpm，并做 ohpm/pnpm 初始化（`init_ohpm` 等），还会跑 `tools_checker.py`；
   - 解析 `--using_hb_new=false` / `--sbom` 等参数后，在行 313 调 `python3 build/hb/main.py build <args_list>`（[build.sh:313](../../../openharmony/build/build_scripts/build.sh#L313)）。失败则以非 0 退出并打印 `build <product> error`。
2. **`build.py`（Python 启动器）**，实体在 `build/build_scripts/build.py`：`main()`（[build.py:88](../../../openharmony/build/build_scripts/build.py#L88)）→ `build()`（[build.py:73](../../../openharmony/build/build_scripts/build.py#L73)）→ `find_top()`（行 32，向上找 `build/config/BUILDCONFIG.gn`）→ `get_python()`（行 42，找 `prebuilts/python` 下的 python3）→ 用子进程执行 `[python, 'build/hb/main.py', 'build', *args]`（[build.py:84](../../../openharmony/build/build_scripts/build.py#L84)）。它**不自己构建**，只是选对解释器并把参数转给 hb。谁调它：`build/scripts/entry.py` 的 `do_build()`（[entry.py:40](../../../openharmony/build/scripts/entry.py#L40)，在 [entry.py:41](../../../openharmony/build/scripts/entry.py#L41) 拼接 `build.py` 路径），而 `entry.py` 正是 `build.sh --using_hb_new=false` 分支调用的旧入口。
3. **`build/hb/main.py`（hb CLI 分发）**：`Main.main()`（[main.py:100](../../../openharmony/build/hb/main.py#L100)，类在 [main.py:93](../../../openharmony/build/hb/main.py#L93)）根据 `sys.argv[1]` 在 `module_initializers`（[main.py:112](../../../openharmony/build/hb/main.py#L112)）里选模块：`build/init/set/env/clean/tool/install/package/publish/update/push` 等；`module.run()` 在 [main.py:140](../../../openharmony/build/hb/main.py#L140)。对 `build` 子命令，`_init_build_module()`（[main.py:165](../../../openharmony/build/hb/main.py#L165)）会先解析 `--product-name` 并临时走一次 `OHOSSetModule.set_product()`（行 174-175），再装配 `OHOSPreloader`/`OHOSLoader`/`Gn`/`Ninja`（[main.py:177](../../../openharmony/build/hb/main.py#L177)）并返回 `OHOSBuildModule`（[main.py:183](../../../openharmony/build/hb/main.py#L183)）。若参数表现为独立组件编译（`-i`/组件名），则走 `_init_indep_build_module()` 独立编译路径。
4. **`hb/modules/ohos_build_module.py`（构建编排）**：`OHOSBuildModule`（[ohos_build_module.py:39](../../../openharmony/build/hb/modules/ohos_build_module.py#L39)）的 `run()`（[ohos_build_module.py:70](../../../openharmony/build/hb/modules/ohos_build_module.py#L70)）调用父类 `BuildModuleInterface.run()`（[build_module_interface.py:63](../../../openharmony/build/hb/modules/interface/build_module_interface.py#L63)），父类按固定阶段执行：`_prebuild_and_preload()` → `_load()` → `_gn()` → `_ninja()`，最后 `_post_target_compilation()` / `_post_build()`；阶段内部按 `BuildPhase` 枚举把已注册参数交给 `BuildArgsResolver` 解析。`BuildArgsResolver` 类定义见 [build_args_resolver.py:54](../../../openharmony/build/hb/resolver/build_args_resolver.py#L54)（本流程 exit_anchor，它是 GN 参数/产品参数解析的汇聚点）。此外 `OHOSBuildModule` 还叠加了配置缓存（`_load` 里 `ConfigurationCache`）、增量基线（`_record_incremental_baseline`）和 `build_tracker` 埋点。

**关键锚点**（上面已逐个链接）：`build.sh:313`、`build.py:88`、`build.py:84`、`entry.py:40`、`main.py:93/100/112/165/177/183`、`ohos_build_module.py:39/70`、`build_module_interface.py:63`、`build_args_resolver.py:54`。

**为什么这么设计**：bash 负责环境（预置工具链、node、ohpm、python 路径），Python 负责策略（产品选择、子系统/组件扫描、生成 GN 参数与 gni），GN/ninja 负责具体编译。把入口拆成三层能让「同一个 hb 被 build.sh、CI、IDE、hb 命令本身」复用；顶层 symlink 让用户只需 `./build.sh`。

**常见误解**：
- **契约写法 `build.sh → build.py → hb/main.py` 与代码不完全一致**：默认 `using_hb_new=true` 时 `build.sh` **直接**调 `build/hb/main.py`，绕过 `build.py`；只有 `--using_hb_new=false` 才走 `entry.py → build.py → hb`。两条入口最终都进 hb 的 `build` 子命令。
- 以为 `build.py` 干了构建逻辑——它只有 `search/find_top/get_python/check_output/build/main`，是个启动器。
- 以为 `build.sh` 能找到就一定能编——本机缺 `prebuilts/`，`build.sh` 依赖 `prebuilts/python` 和 `prebuilts/build-tools`，缺了会直接报错退出（`build.sh` 里 `PYTHON3` 校验与 `ohpm` 初始化都会失败）。

### 3.4 GN 层：hb 生成的 gni + 模板 + 组件元数据

**做什么**：

- **根 `.gn`（软链 → `build/core/gn/dotfile.gn`）**：给 gn 定义根配置。第 17 行 `buildconfig = "//build/config/BUILDCONFIG.gn"`（[dotfile.gn:17](../../../openharmony/build/core/gn/dotfile.gn#L17)），第 28 行 `ohos_components_support = true`（[dotfile.gn:28](../../../openharmony/build/core/gn/dotfile.gn#L28)），并设置 `root`、`script_executable`、exec_script 白名单。
- **`build/config/BUILDCONFIG.gn`**：GN 的万能配置，先于所有 BUILD.gn 执行。它从 `preloader_output_dir`（[BUILDCONFIG.gn:89](../../../openharmony/build/config/BUILDCONFIG.gn#L89)，值为 `//out/preloader/${product_name}`）读取 `build_config.json`（[BUILDCONFIG.gn:128](../../../openharmony/build/config/BUILDCONFIG.gn#L128)）和 `parts_config.json`；定义 `is_mini_system/is_small_system/is_standard_system`（[BUILDCONFIG.gn:277](../../../openharmony/build/config/BUILDCONFIG.gn#L277)）、`target_os/target_cpu`、默认工具链（`//build/toolchain/ohos:ohos_clang_$target_cpu`，行 169）等全局变量，还会在末尾给 `action/action_foreach` 等模板包一层 sandbox 控制。
- **`build/ohos.gni`（组件 BUILD.gn 统一 import 的总入口）**：它把 `build/ohos/ndk/ndk.gni`、`sa_profile.gni`、`build/templates/cxx/cxx.gni`、`build/ohos/ace/ace.gni` 等一起 import，并在第 28 行 import `//build/templates/common/ohos_templates.gni`（[ohos.gni:28](../../../openharmony/build/ohos.gni#L28)）。所以子系统 BUILD.gn 里写 `import("//build/ohos.gni")`（samgr 的 innerkits 就是这样，行 14）。
- **`build/templates/common/ohos_templates.gni`**：当前版本很短（21 行），核心是 `template("ohos_group")`（[ohos_templates.gni:14](../../../openharmony/build/templates/common/ohos_templates.gni#L14)）——一个把 `deps` 转发给 GN 内置 `group` 的薄封装，用于把子系统/组件聚合为构建组。其余常用模板（`ohos_executable`、`ohos_shared_library` 等）在 `build/templates/cxx/cxx.gni` 等文件中，由 `ohos.gni` 引入。
- **子系统 `bundle.json`**：每个组件仓（如 `foundation/systemabilitymgr/samgr/bundle.json`）声明自己的 `component`：组件名、所属子系统（[bundle.json:16](../../../openharmony/foundation/systemabilitymgr/samgr/bundle.json#L16) 的 `"subsystem": "systemabilitymgr"`）、features、dep components、inner_kits（对外头文件）、build 下的 group（base_group/fwk_group/service_group 等）与可安装目标。hb 的 `OHOSLoader` 靠扫描 `bundle.json` 建立「子系统 → 组件 → GN target」映射（扫描点见 [subsystem_scan.py:70](../../../openharmony/build/hb/util/loader/subsystem_scan.py#L70) 里的 `bundle.json` 判断，以及 loader 对 bundle.json 的遍历）。`OHOSLoader.run()` 生成的 `parts_list.gni` 等由 [generate_targets_gn.py:89](../../../openharmony/build/hb/util/loader/generate_targets_gn.py#L89) 的 `gen_targets_gn` 写出，并被 [build/ohos/common/BUILD.gn:15](../../../openharmony/build/ohos/common/BUILD.gn#L15) `import("${root_build_dir}/build_configs/parts_list.gni")` 消费，用于把全部选中组件聚合为安装/打包目标。
- **子系统 `.gni`（`config.gni`）**：子系统目录下的 `config.gni` 用 `declare_args()` 暴露 feature 开关，例如 [samgr/config.gni:14](../../../openharmony/foundation/systemabilitymgr/samgr/config.gni#L14) 的 `samgr_support_multi_instance`、`samgr_enable_delay_dbinder` 等；这些开关由 BUILD.gn 引用，也可被 `--gn-args` 覆盖。
- **GN → ninja → 产物**：`gn gen` 读取 `--args` 与 `.gn`/`BUILDCONFIG.gn`，求值所有 BUILD.gn，写出 `<out>/build.ninja` 与 `args.gn`；ninja 按依赖图调用 clang、脚本 action、打包规则，最终生成 `out/<product>/` 下的组件包、镜像、SDK 等。

**关键锚点**（上面已逐个链接）：`dotfile.gn:17/28`、`BUILDCONFIG.gn:89/128/277`、`ohos.gni:28`、`ohos_templates.gni:14`、`bundle.json:16`、`config.gni:14`、`generate_targets_gn.py:89`、`build/ohos/common/BUILD.gn:15`。

**为什么这么设计**：把「哪些组件要编」的决定权放在 Python 侧（hb 按产品/子系统算出 `parts_list.gni`），把「每个组件怎么编」放在 GN 侧（BUILD.gn + 模板 + `bundle.json` 声明）。这样产品配置变化只需重跑 hb 生成 gni，GN 层面保持声明式；`bundle.json` 同时充当「组件元数据 + 业务依赖声明 + 构建目标清单」三合一，hb 不用解析 BUILD.gn 就能知道组件边界。

**常见误解**：
- 以为 `ohos_templates.gni` 里包含全部 `ohos_*` 模板——它当前只有 `ohos_group`；`ohos_executable` 等在 `build/templates/cxx/cxx.gni` 等文件，由 `ohos.gni` 汇总 import。
- 以为 `bundle.json` 只给包管理用——它同时是构建的组件清单（hb 靠它找 `component.subsystem` 与 `build.group_type`）。
- 以为直接改 `out/preloader/**/build_config.json` 就能换产品——该文件是 hb preloader 的产物，下次构建会被覆盖；产品定义在 `productdefine/common` 或 `vendor`。

### 3.5 hb set / build / clean 与产品配置

**做什么**：

- **`hb set`**：选源码根 + 选产品，把结果持久化到 `out/ohos_config.json`。`OHOSSetModule.run()`（继承 `SetModuleInterface.run()`，[set_module_interface.py:37](../../../openharmony/build/hb/modules/interface/set_module_interface.py#L37)）先 `set_product()`（[ohos_set_module.py:49](../../../openharmony/build/hb/modules/ohos_set_module.py#L49)）再 `set_parameter()`；`SetArgsResolver.resolve_product_name`（[set_args_resolver.py:36](../../../openharmony/build/hb/resolver/set_args_resolver.py#L36)）支持 `-p <name>@<company>` 或交给 `Menu` 交互选产品，并把 `product`、`product_path`、`os_level`、`product_config_path` 等写入 `Config`；`subsystem_config_json` 默认为 `build/subsystem_config.json`（[set_args_resolver.py:91](../../../openharmony/build/hb/resolver/set_args_resolver.py#L91)）。配置文件路径 `ROOT_CONFIG_FILE` = `out/ohos_config.json`（[global_var.py:85](../../../openharmony/build/hb/resources/global_var.py#L85)），模板是 hb 自带的 `resources/config/config.json`。
- **`hb build`**：见 3.3，等价于 `build.sh` 最终做的事；可带 `-p` 直接覆盖产品，`-T` 指定目标，`--build-only-gn` 只跑 GN，`--fast-rebuild` 等。
- **`hb clean`**：`OHOSCleanModule.clean_regular()`（[ohos_clean_module.py:40](../../../openharmony/build/hb/modules/ohos_clean_module.py#L40)）→ `clean_deep()`，阶段由 `CleanArgsResolver` 执行：删上一步的 `args` 文件、删 `out_path` 目录、删 ccache（[clean_args_resolver.py:43](../../../openharmony/build/hb/resolver/clean_args_resolver.py#L43) 的 `resolve_clean_out_product`，ccache 在行 53）。
- **产品配置位置**：`productdefine/common`（`products/` 与 `base/`）。hb 读它的位置：`Config.built_in_product_path`（[config.py:313](../../../openharmony/build/hb/resources/config.py#L313)，拼 `productdefine/common/products`）、preloader 的 `productdefine_dir`（[preloader_process_data.py:65](../../../openharmony/build/hb/util/preloader/preloader_process_data.py#L65)）；扫描产品的实现见 [product_config.py:44](../../../openharmony/build/scripts/product_config.py#L44) 的 `products()`（其 `built_in_product_path` 在 [product_config.py:33](../../../openharmony/build/scripts/product_config.py#L33)），同时也会扫 `out/products_ext/vendor` 与 `vendor/<company>/products`。截至 2026-12-18，`productdefine/common` 已 checkout：`products/` 下有 `system_arm_default.json`、`system_arm64_default.json`、`ohos-sdk.json` 三个标准产品定义（如 `system_arm64_default.json:2` 的 `product_name`、`:10` 继承 `inherit/rich.json`），`base/` 下有 `standard_system.json`/`small_system.json`/`mini_system.json` 三个系统级配置，`inherit/` 下有 `rich.json`/`tablet.json`/`phone.json` 等 10 个继承模板（`rich.json:683` 的 `audio_framework`、`:205` 的 `appspawn`、`:8` 的 `ace_engine`）。

**关键锚点**（上面已逐个链接）：`set_module_interface.py:37`、`ohos_set_module.py:49`、`set_args_resolver.py:36/91`、`global_var.py:85`、`ohos_clean_module.py:40`、`clean_args_resolver.py:43`、`config.py:313`、`preloader_process_data.py:65`、`product_config.py:33/44`。

**为什么这么设计**：`set` 与 `build` 分离，是为了让「选哪个产品」成为一次性的、可被 CI 和交互式开发共用的持久配置（`out/ohos_config.json`），后续 `hb build` 不必每次传 `-p`；`clean` 按阶段拆分（regular/deep）便于只清参数缓存或连 out/ccache 一起清。

**常见误解**：
- 本机没有 `out/ohos_config.json`（`hb set` 产物），但 `productdefine/common` 已 checkout，所以 `hb set` 现在理论上可选到内置产品；仍缺 `out/` 与 prebuilts，`hb build` 跑不起来。
- `hb set` 不删 `out/`，`hb clean` 才删；`hb set` 只是写配置。
- 产品路径不一定在 `productdefine/common`，vendor 产品走 `vendor/<company>/products` 或 `out/products_ext/vendor`。

### 3.6 多仓寻址：一个文件/仓该去哪找

**做什么**（按「从粗到细」）：

1. **ls / ls -la 看目录和 .git 符号链接**：`ls -la build` 能一眼看出 `.git` 是软链（`-> ../.repo/projects/build.git`）；`ls -la` 根目录能看出 `build.sh/.gn/build.py` 是软链。
2. **用 project.list 判断某路径是不是独立仓**：`grep -n '^foundation/systemabilitymgr/samgr$' .repo/project.list`。
3. **用 manifest 反查**：在 `.repo/manifests/ohos/ohos.xml` 里 `grep -n 'path="foundation/ability/ability_runtime"'` 得到 project 名与 `groups`（能否被某类产品拉取）；或在 `chipsets/*.xml` 找板卡专属仓。
4. **用子系统配置反查**：`build/subsystem_config.json` 里每个子系统有 `path` 字段（如 `systemabilitymgr` → `foundation/systemabilitymgr`），再下钻子目录找 `bundle.json`（该组件属于这个子系统）。
5. **在子仓内找文件**：由于每个子仓独立 git 且 shallow，`git -C <子仓> ls-files` 只能列出该仓跟踪的文件；跨仓搜索用 `grep`/`rg`（或 `find`），`git grep` 只在单个仓里有效。注意 `.repo/projects` 下的镜像仓与工作树不是同一棵，别直接搜 `.repo/`。
6. **看构建关系**：某组件的 `bundle.json` 的 `component.deps.components` 给出它依赖哪些组件；`build/subsystem_config.json` 只给子系统目录，不给仓粒度。

**关键锚点**：`.repo/project.list` 是纯文本（532 行路径）；`default.xml:21-22`、`ohos.xml:22`（project 属性）、`subsystem_config.json:54`。

**为什么这么设计**：repo 不提供「全树 grep 索引」，寻址必须结合三类元数据（project.list 判仓、manifest 判来源与 group、subsystem_config 判子系统归属），再落到具体文件的 `bundle.json`/`BUILD.gn`。

**常见误解**：
- `git grep` 在根目录直接报不是 git 仓库；要 `cd` 进子仓或 `git -C`。
- 在 `.repo/manifests` 里 grep 只能搜到 manifest 自身，不会搜到子仓源码。
- `third_party` 部分子仓未 checkout 时，`find` 搜不到依赖源码，不代表依赖不存在（129 个子目录已存在、183 个在 manifest）。

---

## 4. 锚点表

| # | 符号 | 位置 | 语言 | 说明 |
| --- | --- | --- | --- | --- |
| 1 | `main` | [build.py:88](../../../openharmony/build/build_scripts/build.py#L88) | Python | build.py 入口，转调 `build()`；entry_anchor |
| 2 | `build` | [build.py:73](../../../openharmony/build/build_scripts/build.py#L73) | Python | 选 python 并拼 `build/hb/main.py build` 命令 |
| 3 | `main.py` | [build.py:84](../../../openharmony/build/build_scripts/build.py#L84) | Python | 实际子进程 argv 里的 hb 入口 |
| 4 | `args_list` | [build.sh:313](../../../openharmony/build/build_scripts/build.sh#L313) | bash | build.sh 默认分支直接调 `build/hb/main.py build` |
| 5 | `SOURCE_ROOT_DIR` | [build.sh:49](../../../openharmony/build/build_scripts/build.sh#L49) | bash | 向上找 `.gn` 定位源码根 |
| 6 | `do_build` | [entry.py:40](../../../openharmony/build/scripts/entry.py#L40) | Python | 旧入口 entry.py 组装 build.py 命令 |
| 7 | `Main` | [main.py:93](../../../openharmony/build/hb/main.py#L93) | Python | hb CLI 类 |
| 8 | `main` | [main.py:100](../../../openharmony/build/hb/main.py#L100) | Python | hb 分发入口 |
| 9 | `module_initializers` | [main.py:112](../../../openharmony/build/hb/main.py#L112) | Python | 子命令到模块的映射表 |
| 10 | `_init_build_module` | [main.py:165](../../../openharmony/build/hb/main.py#L165) | Python | 装配 preloader/loader/Gn/Ninja 并返回构建模块 |
| 11 | `OHOSPreloader` | [main.py:177](../../../openharmony/build/hb/main.py#L177) | Python | 组装进 build 模块的预加载器 |
| 12 | `OHOSBuildModule` | [main.py:183](../../../openharmony/build/hb/main.py#L183) | Python | 构造并返回的构建模块实现 |
| 13 | `BuildArgsResolver` | [build_args_resolver.py:54](../../../openharmony/build/hb/resolver/build_args_resolver.py#L54) | Python | 参数解析器；exit_anchor |
| 14 | `OHOSBuildModule` | [ohos_build_module.py:39](../../../openharmony/build/hb/modules/ohos_build_module.py#L39) | Python | 构建编排实现类 |
| 15 | `run` | [ohos_build_module.py:70](../../../openharmony/build/hb/modules/ohos_build_module.py#L70) | Python | 构建模块执行入口 |
| 16 | `run` | [build_module_interface.py:63](../../../openharmony/build/hb/modules/interface/build_module_interface.py#L63) | Python | 固定阶段：prebuild/load/gn/ninja |
| 17 | `run` | [gn.py:54](../../../openharmony/build/hb/services/gn.py#L54) | Python | Gn 服务执行入口 |
| 18 | `_execute_gn_gen_cmd` | [gn.py:102](../../../openharmony/build/hb/services/gn.py#L102) | Python | 实际拼 `gn gen --args=... <out>` |
| 19 | `_execute_ninja_cmd` | [ninja.py:41](../../../openharmony/build/hb/services/ninja.py#L41) | Python | 实际拼 ninja 命令 |
| 20 | `_generate_subsystem_config_json` | [preloader.py:255](../../../openharmony/build/hb/services/preloader.py#L255) | Python | 生成 out/preloader 下的 subsystem_config.json |
| 21 | `get_subsystem_info` | [loader.py:114](../../../openharmony/build/hb/services/loader.py#L114) | Python | 扫描子系统与 bundle.json |
| 22 | `gen_targets_gn` | [generate_targets_gn.py:89](../../../openharmony/build/hb/util/loader/generate_targets_gn.py#L89) | Python | 生成 parts_list.gni 等 GN 输入 |
| 23 | `bundle.json` | [subsystem_scan.py:70](../../../openharmony/build/hb/util/loader/subsystem_scan.py#L70) | Python | 扫描组件元数据文件名判断 |
| 24 | `built_in_product_path` | [config.py:313](../../../openharmony/build/hb/resources/config.py#L313) | Python | 产品配置目录 `productdefine/common/products` |
| 25 | `productdefine` | [preloader_process_data.py:65](../../../openharmony/build/hb/util/preloader/preloader_process_data.py#L65) | Python | preloader 到 productdefine/common 的路径 |
| 26 | `set_product` | [ohos_set_module.py:49](../../../openharmony/build/hb/modules/ohos_set_module.py#L49) | Python | hb set 选产品 |
| 27 | `resolve_product_name` | [set_args_resolver.py:36](../../../openharmony/build/hb/resolver/set_args_resolver.py#L36) | Python | 解析 `-p name@company` 并写 Config |
| 28 | `clean_regular` | [ohos_clean_module.py:40](../../../openharmony/build/hb/modules/ohos_clean_module.py#L40) | Python | hb clean 常规清理 |
| 29 | `resolve_clean_out_product` | [clean_args_resolver.py:43](../../../openharmony/build/hb/resolver/clean_args_resolver.py#L43) | Python | 删除 out 目录 |
| 30 | `sdk_version` | [version.gni:16](../../../openharmony/build/version.gni#L16) | GN | 版本 26.1.0.30 / api 26 |
| 31 | `is_standard_system` | [BUILDCONFIG.gn:277](../../../openharmony/build/config/BUILDCONFIG.gn#L277) | GN | standard/small/mini 形态开关 |
| 32 | `preloader_output_dir` | [BUILDCONFIG.gn:89](../../../openharmony/build/config/BUILDCONFIG.gn#L89) | GN | hb 产物目录，供 GN 读取 build_config.json |
| 33 | `product_build_config` | [BUILDCONFIG.gn:128](../../../openharmony/build/config/BUILDCONFIG.gn#L128) | GN | 从 preloader 的 build_config.json 读产品配置 |
| 34 | `buildconfig` | [dotfile.gn:17](../../../openharmony/build/core/gn/dotfile.gn#L17) | GN | `.gn` 指向 BUILDCONFIG.gn |
| 35 | `ohos_components_support` | [dotfile.gn:28](../../../openharmony/build/core/gn/dotfile.gn#L28) | GN | 打开 OpenHarmony 组件支持 |
| 36 | `ohos_templates.gni` | [ohos.gni:28](../../../openharmony/build/ohos.gni#L28) | GN | 组件 BUILD.gn 统一 import 的模板入口 |
| 37 | `ohos_group` | [ohos_templates.gni:14](../../../openharmony/build/templates/common/ohos_templates.gni#L14) | GN | 聚合 deps 的薄封装模板 |
| 38 | `parts_list.gni` | [BUILD.gn:15](../../../openharmony/build/ohos/common/BUILD.gn#L15) | GN | 消费 hb 生成的 parts_list.gni |
| 39 | `subsystem` | [bundle.json:16](../../../openharmony/foundation/systemabilitymgr/samgr/bundle.json#L16) | JSON | 组件所属子系统声明（samgr → systemabilitymgr） |
| 40 | `declare_args` | [config.gni:14](../../../openharmony/foundation/systemabilitymgr/samgr/config.gni#L14) | GN | 子系统 feature 开关样例 |
| 41 | `gitcode` | [default.xml:18](../../../openharmony/.repo/manifests/default.xml#L18) | XML | 默认 remote 指向 gitcode.com/openharmony |
| 42 | `include` | [default.xml:21](../../../openharmony/.repo/manifests/default.xml#L21) | XML | include ohos/ohos.xml（519 project） |
| 43 | `include` | [default.xml:22](../../../openharmony/.repo/manifests/default.xml#L22) | XML | include chipsets/all.xml（13 project） |
| 44 | `project` | [ohos.xml:22](../../../openharmony/.repo/manifests/ohos/ohos.xml#L22) | XML | 典型 project 定义（groups/path/revision） |
| 45 | `linkfile` | [ohos.xml:182](../../../openharmony/.repo/manifests/ohos/ohos.xml#L182) | XML | 生成顶层 build.sh 软链 |
| 46 | `include` | [all.xml:5](../../../openharmony/.repo/manifests/chipsets/all.xml#L5) | XML | 板卡 chipsets 逐个 include |
| 47 | `ability` | [subsystem_config.json:54](../../../openharmony/build/subsystem_config.json#L54) | JSON | 子系统→目录映射样例 |
| 48 | `main` | [main_early.c:18](../../../openharmony/base/startup/init/services/init/standard/main_early.c#L18) | C | 构建产物之后的下一站：init 进程 main（FLOW-02） |
| 49 | `product_name` | [system_arm64_default.json:2](../../../openharmony/productdefine/common/products/system_arm64_default.json#L2) | json | 产品定义样例（productdefine/common 已 checkout） |
| 50 | `inherit` | [system_arm64_default.json:10](../../../openharmony/productdefine/common/products/system_arm64_default.json#L10) | json | 产品继承 rich.json 通用配置 |
| 51 | `ace_engine` | [rich.json:8](../../../openharmony/productdefine/common/inherit/rich.json#L8) | json | 通用产品模板包含 ace_engine |
| 52 | `audio_framework` | [rich.json:683](../../../openharmony/productdefine/common/inherit/rich.json#L683) | json | 通用产品模板包含 audio_framework |
| 53 | `napi_module` | [node_api.h:34](../../../openharmony/third_party/node/src/node_api.h#L34) | cpp | third_party/node 提供的 NAPI 权威头 |

> 上表共 **53 条**锚点，其中 **47 条**（源码文件扩展名在脚本白名单内）通过 `verify_anchors.py --doc 01` 的语义校验，0 失败；其余 6 条是 `.xml` manifest 行（脚本的 `SRC_EXT` 不含 `xml`，不计入语义统计，但也逐行用 `sed`/`grep` 核对过）。全文件结构校验 91/91 通过、0 失败。

---

## 5. 多语言 / 多进程边界说明

**本流程不涉及 ArkTS 业务代码，也不涉及 OpenHarmony 的跨进程 IPC。** 原因：

- FLOW-01 描述的是**宿主机构建期**（host-side build），不是设备运行期。执行者是 PC 上的 `bash` → `python3`（hb）→ `gn`/`ninja`（C++ 二进制）→ 交叉编译器/打包脚本；这些是**宿主机上的独立 OS 进程**，通过 `subprocess`/`exec` 串联、靠文件（`out/preloader`、`out/<product>/build_configs`、`build.ninja`）传递状态，**不是** OpenHarmony 的 `samgr`/`IPC` 或 `dsoftbus` 通信。
- 跨语言边界确实存在三处：
  1. **bash ↔ Python**：`build.sh` 以 `python3 build/hb/main.py build ...` 启动 hb，参数经 argv 传递，退出码经 `$?` 判断；失败时 bash 打印 `build ... error` 并 `exit 1`（`build.sh` 末尾）。
  2. **Python ↔ GN**：hb 不直接解析 BUILD.gn，而是生成 `parts_list.gni`、`build_config.json`、`parts_config.json` 等文件，再用子进程 `gn gen --args=...`（[gn.py:102](../../../openharmony/build/hb/services/gn.py#L102)）把参数交给 GN；GN 在执行 BUILD.gn 时通过 `read_file("${preloader_output_dir}/build_config.json")` 读回。
  3. **Python ↔ ninja/clang**：`Ninja._execute_ninja_cmd`（[ninja.py:41](../../../openharmony/build/hb/services/ninja.py#L41)）以子进程运行 ninja，ninja 再 fork 编译器。
- 另外有 **host → target 交叉编译**边界（`target_os=ohos`、`target_cpu=arm64` 等由 `--gn-args` 传入），这不是进程间通信，而是工具链选择。
- 因此本流程不需要讨论 ArkTS/JS 引擎（FLOW-07）、不出现 `napi`、不出现 `MessageParcel`/`IPCObjectProxy`。唯一与「运行时」相关的衔接是产物本身（`out/` 下的镜像/SDK）被烧录/部署后，由 FLOW-02 的 init 启动。

---

## 6. 跨子系统协作与设计取舍

**协作面（本流程内）**：

| 环节 | 参与方 | 交互物 |
| --- | --- | --- |
| 产品选择 | `build/`（hb） + `productdefine/common`（产品仓，已 checkout 3 个产品定义） | `out/ohos_config.json`、`build_config.json` |
| 子系统/组件发现 | `build/subsystem_config.json` + 各组件仓 `bundle.json` | `out/preloader/<product>/subsystem_config.json`、`parts_config.json` |
| 组件编译声明 | 每个组件仓的 `BUILD.gn` + `config.gni` | GN target 图 |
| 聚合/打包 | `build/ohos/common`、`build/ohos/packages`、`build/ohos/images` | `parts_list.gni` → `build.ninja` → `out/` |
| 版本号 | `build/version.gni`（sdk 26.1.0.30 / api 26 / platform 26.1.0 / release Canary1） | 全局 GN 变量 |

**设计取舍**：

1. **repo 多仓 vs 单仓**：代价是根目录没有 `.git`、跨仓搜索/重构不便、需要 manifest 维护；收益是产品可按 group 裁剪、仓级 CI 与权限更清晰。代价直接体现在本机：`git log` 只有 1 条、跨仓 `git grep` 不可用，必须靠 `grep`/`find` + manifest 反查。
2. **Python(hb) 决定组件集合，GN 决定组件实现**：即「生成式构建」。好处是产品差异集中在一处（Python 配置逻辑），坏处是多了一层生成物（`out/preloader`、`out/<product>/build_configs`），排查时要分清「源码里的 BUILD.gn」与「hb 生成的 gni」。
3. **`bundle.json` 三合一**：组件边界、依赖、构建目标放在一个文件，hb 扫描后能同时生成子系统配置和到 GN 的映射；代价是字段较多、且与 BUILD.gn 有隐含约定（group_type 里的 target 必须真实存在）。
4. **`prebuilt SDK` / 预置工具链**：`build.sh` 依赖 `prebuilts/`（python、build-tools、node），本地缺 `prebuilts/` 就无法启动；这是「开箱先下预置」的取舍——构建确定性换环境简单性。
5. **`ohos_group` 只有薄封装**：说明大部分模板能力在 `build/templates/cxx/*` 与各 `ohos/*.gni`，`ohos_templates.gni` 只承担「把子系统拼成 group」这一稳定职责，避免把所有模板堆在一个文件里。
6. **hb 新/旧入口并存**：`build.sh --using_hb_new` 默认 true，但保留 `entry.py → build.py` 旧路径，说明迁移尚未完全清理；读代码时要注意两条路径指向同一 hb build。

---

## 7. 与其他流程的衔接

**唯一对外契约接口：`H-BUILD-TO-BOOT`**。

| 项 | 内容 |
| --- | --- |
| 方向 | FLOW-01（构建入口） → FLOW-02（init 启动） |
| 上游锚点 | `main @ build/build_scripts/build.py:88`（[build.py:88](../../../openharmony/build/build_scripts/build.py#L88)），即 hb 构建入口；它之后的 `hb/main.py`、`OHOSBuildModule` 负责把源码变成 `out/` 产物 |
| 下游锚点 | `main @ base/startup/init/services/init/standard/main_early.c:18`（[main_early.c:18](../../../openharmony/base/startup/init/services/init/standard/main_early.c#L18)），即设备启动后 init 进程的 `main`，调用 `SystemPrepare(...)` |
| 衔接物 | 构建产物（`out/<product>/` 下的镜像/组件包/SDK）；日志中「`{product} build success`」之后构建进程退出，产物被烧录/加载，才由设备上的 init 接手 |
| 不在本流程 | `SystemPrepare` 之后的挂载、服务拉起、appspawn、samgr/safwk 加载等，全部属于 FLOW-02 |

说明：`main_early.c` 是**设备运行期**代码，与构建期的 `build.py` 不是同一进程、同一语言（C vs Python），本衔接是「产物边界」而不是调用关系：FLOW-01 以「构建成功产出 out/」为终点，FLOW-02 以「init main 启动」为起点。**不要**把 `main_early.c` 理解成被 `build.py` 调用。

---

## 8. open_questions

1. **CI 正式入口**：`build.sh` 默认直接调 hb，`build.py` 只在 `--using_hb_new=false` 路径经 `entry.py` 被调用；契约写作 `build.sh → build.py → hb`。哪条路径是 CI 主干取决于 CI 配置，本机无 CI 脚本，无法判定。
2. **产品配置权威来源**：`productdefine/common` 已 checkout（products/ 三个产品 + base/ 三个 + inherit/ 十个），hb 也会扫 `vendor/<company>/products` 与 `out/products_ext/vendor`；两侧优先级与并存关系仍需后续核实。
3. **63 子系统与 productdefine/base 的合并**：`preloader_process_data.py` 指向 `productdefine/common/base`（已可读 `standard_system.json` 等三份），但 hb preloader 如何把 base 与 `build/subsystem_config.json` 合并仍未实跑验证。
4. **配置缓存与增量基线**：`build/scripts/configuration_cache.py` 与 `_record_incremental_baseline` 会跳过/复用 GN，完整条件未展开；本流程只给「有这层机制」的定位，未逐行验证。
5. **未 checkout 子仓的行为**：`third_party/*` 中仍有 `typescript`、`mindspore` 等未同步（已同步含 `jinja2`、`node`、`skia` 在内的 128 个），缺依赖是否让 GN `exec_script` 失败无法在本机实测。

---

**（文档完）**
