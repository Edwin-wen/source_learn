---
doc_id: FLOW-07
title: 构建与镜像烧录链路（buildPixel5a.sh → 镜像产物 → fastboot flashall）
owner: flow-build
status: done
confidence: high
scope_in:
  - "buildPixel5a.sh 的 ccache 环境与 lunch/make 调用"
  - "lunch 参数 aosp_barbet-trunk_staging-eng 的解析与 TARGET_* 变量落定"
  - "soong_ui → Soong（Android.bp）+ Kati（Android.mk）双路生成 ninja 并合并"
  - "make 目标 droid 的依赖链与 ninja 执行"
  - "boot/system/vendor/product/system_ext/super_empty/vbmeta 各镜像的 make 规则与来源"
  - "dynamic partitions（super 分区）在本设备的配置体现"
  - "AVB（vbmeta）签名与 eng 版本 test-keys 的关系"
  - "installImage.sh 中 fastboot flashall -w 的行为与 android-info.txt 校验"
  - "增量编译/clean build 差异与 out/ 可复用产物"
  - "ninja / soong / kati 三类构建失败的日志定位"
scope_out:
  - "运行时行为：init 之后的一切（见 FLOW-01）"
  - "kernel 内部启动细节与 bootloader 实现"
  - "Soong/Blueprint 语法与模块定义规则本身"
  - "OTA 包、target-files zip、增量升级流程"

entry_anchor: "make, function @ build/make/envsetup.sh:1922"
exit_anchor: "fastboot flashall -w @ installImage.sh:4"

handoff:
  - peer: FLOW-01
    direction: out
    anchor_id: "H-BUILD-TO-BOOT"
    from: "fastboot flashall 依据 fastboot-info.txt 把 boot/dtbo/vbmeta/system/product/system_ext/vendor 写入对应分区，结束后 RebootTask 重启；bootloader 从 boot_a 加载 kernel+ramdisk"
    to: "kernel 启动后把 init 作为 PID 1 拉起，init 开始解析 init.rc"

open_questions:
  - "buildPixel5a.sh:5 的 ccache -M 100G 在本机是否真正把 max_size 改到 100G，未在本树内验证（ccache 状态属于机器侧，不在源码树内）；实际 CCACHE_DIR=/home/edwin/AOSP/ccache 当前占用约 21G。"
  - "PRODUCT_BUILD_SUPER_PARTITION := false 时，fastboot-info.txt 里的 update-super 依赖 super_empty.img 在设备侧重建 metadata，但本树未见该设备 super 分区物理偏移/slot 元数据位置的独立声明，仅有 super_metadata_device=super。"
  - "BOARD_SUPER_PARTITION_ERROR_LIMIT := 9231663104（约 8.6G）与 BOARD_SUPER_PARTITION_SIZE := 9755951104（约 9.1G）之间 500MB 余量的具体用途，本树注释只写 'Set error limit to BOARD_SUPER_PARTITON_SIZE - 500MB'，未说明运行时谁消费该阈值。"
  - "BoardConfigMainlineCommon.mk:43 的 BOARD_AVB_ENABLE := true 是本设备 AVB 打开的判定路径（经 redbull/BoardConfig-common.mk:17 传递），但该文件属 build/make/target/board 通用板级默认，非 barbet 专属；是否有其他分支覆盖未逐一穷举。"
  - "本树 out/ 存在 2026-02-12 与 2025-11-26 两批 mtime 的产物，无法从源码判断哪次是最后一次完整 droid 成功构建。"
---

## 1. 一句话总览

`buildPixel5a.sh` 先设好 ccache 并用 `lunch aosp_barbet-trunk_staging-eng` 把 `<product>-<release>-<variant>` 三段解析成 `TARGET_PRODUCT/TARGET_RELEASE/TARGET_BUILD_VARIANT`，随后 `make -j` 被 `envsetup.sh` 里的 `make()` 函数劫持成 `build/soong/soong_ui.bash --make-mode`；`soong_ui` 依次跑 product config、Soong（Android.bp → `out/soong/build.aosp_barbet.ninja`）、Kati（`build/make/core/main.mk` → `out/build-aosp_barbet.ninja`），再把三份 ninja 用 `subninja` 拼成 `out/combined-aosp_barbet.ninja` 交给 ninja，产出 `out/target/product/barbet/` 下的 boot/system/vendor/product/system_ext/super_empty/vbmeta 等镜像；`installImage.sh` 最后用 `fastboot flashall -w` 按 `fastboot-info.txt` 逐分区烧入并清空 userdata/metadata，重启后控制权交给 FLOW-01。

## 2. 时序图

![07-build-image 流程图 1](./images/07-build-image-fig1.png)

<details>
<summary>mermaid 源码（点击展开，手机端可不看）</summary>

```mermaid
flowchart TD
    A["buildPixel5a.sh"] --> B["ccache 环境<br/>USE_CCACHE / CCACHE_EXEC / CCACHE_DIR<br/>ccache -M 100G （:2-5）"]
    B --> C["source build/envsetup.sh<br/>软链 → build/make/envsetup.sh"]
    C --> D["lunch aosp_barbet-trunk_staging-eng<br/>envsetup.sh:764"]
    D --> D1["IFS='-' 切分为<br/>product / release / variant<br/>envsetup.sh:812"]
    D1 --> D2["build_build_var_cache<br/>--dumpvars-mode<br/>envsetup.sh:127"]
    D2 --> D3["TARGET_PRODUCT=aosp_barbet<br/>TARGET_RELEASE=trunk_staging<br/>TARGET_BUILD_VARIANT=eng<br/>envsetup.sh:822-836"]
    D3 --> E["make -j$(nproc)<br/>buildPixel5a.sh:10"]
    E --> F["make() 函数接管<br/>get_make_command 返回<br/>soong_ui.bash --make-mode<br/>envsetup.sh:1830"]
    F --> G["soong_ui.bash<br/>microfactory 自举 :35<br/>exec :40"]
    G --> H["runMake :529 → build.Build<br/>build.go:213"]

    H --> I["RunProductConfig<br/>dumpvars.go:184<br/>产出 soong.variables"]
    I --> J["RunSoong<br/>soong.go:560"]
    I --> K["RunKati<br/>kati.go:216"]

    J --> J1["ninja -f bootstrap.ninja<br/>soong.go:635"]
    J1 --> J2["soong_build<br/>cmd/soong_build/main.go:296"]
    J2 --> J3["out/soong/build.aosp_barbet.ninja<br/>soong.go:301"]
    J2 --> J4["out/soong/Android-aosp_barbet.mk<br/>Soong 的 Kati 视图"]

    K --> K1["ckati --ninja<br/>-f build/make/core/main.mk<br/>kati.go:228"]
    K1 --> K2["out/build-aosp_barbet.ninja<br/>droid 依赖链"]
    K1 --> K3["build-aosp_barbet-package.ninja"]

    J3 --> L["createCombinedBuildNinjaFile<br/>build.go:102 / 调用 :326"]
    K2 --> L
    K3 --> L
    L --> L1["out/combined-aosp_barbet.ninja<br/>subninja 三路合并 build.go:96-99"]

    L1 --> M["runNinjaForBuild :41<br/>-f combined ninja :73"]
    M --> N["编译 + 打包"]
    N --> N1["boot.img / vendor_boot.img / dtbo.img"]
    N --> N2["system.img / vendor.img<br/>product.img / system_ext.img"]
    N --> N3["super_empty.img（仅 metadata）"]
    N --> N4["vbmeta.img / vbmeta_system.img<br/>avbtool 签名"]
    N --> N5["android-info.txt / fastboot-info.txt"]

    N1 --> O["out/target/product/barbet/"]
    N2 --> O
    N3 --> O
    N4 --> O
    N5 --> O

    O --> P["installImage.sh:2<br/>export ANDROID_PRODUCT_OUT"]
    P --> Q["adb reboot bootloader<br/>:3"]
    Q --> R["fastboot flashall -w<br/>:4"]
    R --> S["do_flashall<br/>fastboot.cpp:1958"]
    S --> T["CheckRequirements<br/>读 android-info.txt<br/>:1825 / :922"]
    T --> U["CollectTasksFromFastbootInfo<br/>读 fastboot-info.txt :1899"]
    U --> V["flash boot/dtbo/vendor_boot<br/>flash vbmeta/vbmeta_system"]
    V --> W["reboot fastboot"]
    W --> X["update-super<br/>task.cpp:245 写 super_empty.img"]
    X --> Y["flash system/product/system_ext/vendor<br/>flash --slot-other system"]
    Y --> Z["if-wipe erase userdata/metadata<br/>:1749 / :2607"]
    Z --> AA["RebootTask 重启 :2514"]
    AA --> AB["bootloader 跳转 kernel<br/>→ init 作为 PID 1<br/>交棒 FLOW-01"]
```

</details>

## 3. 分阶段详解

### 3.1 ccache 环境准备

**做什么**：[`buildPixel5a.sh:2-5`](../../../../../AOSP/aosp/buildPixel5a.sh#L2-L5) 只打通 ccache，不碰产品配置。

```bash
export USE_CCACHE=1                  # :2
export CCACHE_EXEC=/usr/bin/ccache   # :3
export CCACHE_DIR=$PWD/../ccache     # :4
ccache -M 100G                       # :5
```

**生效链路**：[`build/make/core/config.mk:520`](../../../../../AOSP/aosp/build/make/core/config.mk#L520) 无条件 include `ccache.mk`；[`ccache.mk:31`](../../../../../AOSP/aosp/build/make/core/ccache.mk#L31) 先要求 `CCACHE_EXEC` 非空——**只设 `USE_CCACHE=1` 而漏掉 `CCACHE_EXEC` 是无效的**，这正是脚本第 3 行必须存在的原因；[`ccache.mk:32`](../../../../../AOSP/aosp/build/make/core/ccache.mk#L32) 再要求 `USE_CCACHE` 不是 `false`。两个条件成立后，[`ccache.mk:35/41/48/52`](../../../../../AOSP/aosp/build/make/core/ccache.mk#L35) 写入四个提命中率的变量（`CCACHE_COMPILERCHECK=content` 避免 checkout 时间导致假 miss 等），[`ccache.mk:55/58`](../../../../../AOSP/aosp/build/make/core/ccache.mk#L55) 把 `CC_WRAPPER`/`CXX_WRAPPER` 指向 ccache，编译命令变成 `ccache clang ...`。

`CCACHE_DIR` 不走 Make 变量，而走 ninja 的**环境变量白名单**：[`build/soong/ui/build/ninja.go:193`](../../../../../AOSP/aosp/build/soong/ui/build/ninja.go#L193) 把 `CCACHE_DIR` 列入允许透传给 action 的变量，否则 ninja 会清掉它，所有编译落到默认 `~/.ccache`。

**为什么这样设计**：ccache 只在编译器进程层面生效，与板级配置无关，所以放在 `lunch` 之前并单独拆出 `initBuildEnv.sh`（其 `:2-5` 与本节逐字相同）；[`buildSim.sh:2-5`](../../../../../AOSP/aosp/buildSim.sh#L2-L5)、[`initEnv.sh:2-5`](../../../../../AOSP/aosp/initEnv.sh#L2-L5) 也是同一段，说明这是本工程所有入口的公共前缀。`CCACHE_DIR` 指到源码根之外一级，是为了让 `repo sync`/`git clean`/`rm -rf out` 不波及缓存——本机该目录实测约 21G，印证缓存在持续复用。

### 3.2 lunch 解析

**关键代码**：[`build/make/envsetup.sh:764`](../../../../../AOSP/aosp/build/make/envsetup.sh#L764) `function lunch()`；`:775-783` 带参时 `answer=$1` 不弹菜单；`:812` `IFS="-" read -r product release variant <<< "$selection"`；`:814-820` 三段任一为空即报 `Invalid lunch combo`；`:822-825` 用前缀赋值调 `build_build_var_cache`；`:834-838` 回读 export。

| 段位 | 字符串 | 落定变量 | 值 |
| --- | --- | --- | --- |
| product | `aosp_barbet` | `TARGET_PRODUCT` | `aosp_barbet` |
| release | `trunk_staging` | `TARGET_RELEASE` | `trunk_staging` |
| variant | `eng` | `TARGET_BUILD_VARIANT` | `eng` |

**五步验证动作**：
1. `:790` 先判 `answer` 是否纯数字（菜单序号），本串不是，走 `:804` 直接 `selection=$answer`。
2. `:812` 按 `-` 切分——**release 名里不能再含 `-`**，否则第四段被丢弃。
3. `:822-825` 的"前缀赋值"只对这一条命令生效，但 `build_build_var_cache` 内部把三个变量传给 `soong_ui.bash --dumpvars-mode`（`:127`），于是 Make 世界看到完整产品配置。
4. `:834-836` 回读 Make 侧的值再 export；`TARGET_PRODUCT` 用 `$(get_build_var TARGET_PRODUCT)` 而非 `$product`，是为了拿规范化后的值。
5. `TARGET_RELEASE` 特殊：`:836` 直接用 shell 变量，因为 Make 侧 [`release_config.mk:180-184`](../../../../../AOSP/aosp/build/make/core/release_config.mk#L180-L184) 已把它设成"访问即报错"的 define，`:186` 置空并 `.KATI_READONLY`。

**release 合法性在别处校验**：[`build/make/core/release_config.mk:144`](../../../../../AOSP/aosp/build/make/core/release_config.mk#L144) 检查 `TARGET_RELEASE` 是否在 `_all_release_configs` 内，不在就 `$(error)`；[`build/release/release_config_map.mk:26`](../../../../../AOSP/aosp/build/release/release_config_map.mk#L26) 声明 `trunk_staging` → `build_config/trunk_staging.scl`；为空则 [`release_config.mk:141`](../../../../../AOSP/aosp/build/make/core/release_config.mk#L141) 兜底为 `trunk_staging`。

**`chooseproduct` 未被使用**：[`envsetup.sh:611`](../../../../../AOSP/aosp/build/make/envsetup.sh#L611) 的 `chooseproduct()` 是交互菜单路径（`:625` 打印 `Which product would you like?`），只被 `choosecombo`（`:700`）使用；本工程带参调用从 `:804` 直接赋值，绕过了它。

**产品定义来源**：[`device/google/barbet/AndroidProducts.mk:18-19`](../../../../../AOSP/aosp/device/google/barbet/AndroidProducts.mk#L18-L19) 把 `aosp_barbet.mk` 列入 `PRODUCT_MAKEFILES`，`:21-22` 的 `COMMON_LUNCH_CHOICES` 只登记 `aosp_barbet-trunk_staging-userdebug`——但 `lunch` 并不校验 variant 是否在菜单内（`:822` 那次只校验产品存在），所以 `-eng` 照样能用。[`aosp_barbet.mk:59-61`](../../../../../AOSP/aosp/device/google/barbet/aosp_barbet.mk#L59-L61) 定义 `PRODUCT_NAME := aosp_barbet`、`PRODUCT_DEVICE := barbet`、`PRODUCT_MODEL := AOSP on barbet`，其中 `PRODUCT_DEVICE` 决定 `out/target/product/barbet/` 这个目录名。

### 3.3 make 被劫持成 soong_ui

**关键代码**：[`build/make/envsetup.sh:1922-1925`](../../../../../AOSP/aosp/build/make/envsetup.sh#L1922-L1925) `function make() { _wrap_build $(get_make_command "$@") "$@"; }`；`:1819-1834` `get_make_command()`；`:1822` 判断 `soong_ui.bash` 存在；`:1830` `echo build/soong/soong_ui.bash --make-mode`；`:1836-1878` `_wrap_build()` 只做计时与彩色汇总；`build/soong/soong_ui.bash:35` microfactory 自举、`:40` `exec` 交棒。

**为什么这样设计**：
1. `:1824-1829` 专门留了 `-C` 的逃生舱（`make -C dir` 仍用真 make），保证 `mm`/`mmm` 老用法不崩。
2. `_wrap_build` 不改变语义，只在前后打时间戳，成功/失败横幅出自 `:1864`/`:1866`。
3. `soong_ui.bash:35` 的三次 `soong_build_go` 是自举，首次构建多花几十秒，之后命中 microfactory 缓存。
4. `-j` 原样透传，由 [`build/soong/ui/build/config.go:849`](../../../../../AOSP/aosp/build/soong/ui/build/config.go#L849) 的 `if len(arg) > 1 && arg[1] == 'j'` 解析成 `c.parallel`；[`config.go:218`](../../../../../AOSP/aosp/build/soong/ui/build/config.go#L218) 的默认值本是 `runtime.NumCPU()+2`，所以脚本的 `-j$(nproc --all)` 实质是把默认值显式写一遍。

### 3.4 Build 的阶段编排

**关键代码**：[`build.go:213`](../../../../../AOSP/aosp/build/soong/ui/build/build.go#L213) `func Build`；`:241` `clean/clobber` 短路；`:261` `evaluateWhatToRun`；`:284` `RunProductConfig`；`:290` `installclean` 短路；`:306` `RunSoong`；`:310-316` `RunKati` 四连；`:326` 写合并 ninja；`:340` `RunNinja`。

**顺序不可交换的原因**：
1. `RunProductConfig`（`:284` → [`dumpvars.go:184`](../../../../../AOSP/aosp/build/soong/ui/build/dumpvars.go#L184)）最先，产出 `out/soong/soong.variables`，Soong 与 Kati 都读它拿 `TARGET_PRODUCT`/分区大小。
2. `RunSoong`（`:306`）产出 `out/soong/build.aosp_barbet.ninja` 与 `out/soong/Android-aosp_barbet.mk`。
3. `RunKati`（`:310`）依赖 Soong 的 `Android-aosp_barbet.mk`——[`kati.go:244`](../../../../../AOSP/aosp/build/soong/ui/build/kati.go#L244) 传 `SOONG_ANDROID_MK=` 的用途正是**让 Kati 看见 Soong 模块**，从而 `system.img` 这类目标是"Kati 规则依赖 Soong 产物"。
4. `:326` 合并必须在 Kati 之后，因为要拿 `KatiSuffix` 决定文件名。
5. `:340` ninja 最后跑。

`buildPixel5a.sh` 不带 `clean`/`installclean`，所以 `:241`/`:290` 两个短路分支不触发。

### 3.5 Soong 与 Kati 的分工与合并

| 维度 | Soong | Kati（ckati） |
| --- | --- | --- |
| 输入 | `Android.bp`（Blueprint） | `Android.mk` + `build/make/core/main.mk` |
| 驱动 | [`cmd/soong_build/main.go:296`](../../../../../AOSP/aosp/build/soong/cmd/soong_build/main.go#L296) | [`kati.go:216`](../../../../../AOSP/aosp/build/soong/ui/build/kati.go#L216) |
| 产出 | `out/soong/build.aosp_barbet.ninja`（实测约 3.4G） | `out/build-aosp_barbet.ninja`（实测约 1.5G） |
| 桥接 | `out/soong/Android-aosp_barbet.mk`（实测约 451M） | `out/soong/soong.variables` |
| 负责 | 编译规则：cc/Java/apex/protobuf 的实际命令 | 打包规则：`system.img`/`vendor.img`/`super_empty.img` |

**Soong 的启动方式**：`runSoong`（[`soong.go:560`](../../../../../AOSP/aosp/build/soong/ui/build/soong.go#L560)）不直接调 `soong_build`，而是让 ninja 跑 `bootstrap.ninja`（[`soong.go:635`](../../../../../AOSP/aosp/build/soong/ui/build/soong.go#L635) 的 `"-f", filepath.Join(config.SoongOutDir(), "bootstrap.ninja")`），由 bootstrap.ninja 里的规则执行 `soong_build`，这样 Soong 自身的增量判定也交给 ninja。[`soong.go:301`](../../../../../AOSP/aosp/build/soong/ui/build/soong.go#L301) 的 `append(baseArgs, "-o", config.SoongNinjaFile())` 指定输出路径。

**Kati 的关键参数**（[`kati.go:88-140`](../../../../../AOSP/aosp/build/soong/ui/build/kati.go#L88-L140)）：`--ninja`（不执行只生成）、`--ninja_dir`/`--ninja_suffix`、`--no_ninja_prelude`（[`kati.go:100`](../../../../../AOSP/aosp/build/soong/ui/build/kati.go#L100)，**去掉 `builddir`/`local_pool`/`_kati_always_build_` 公共前缀**，这样多份 ninja 才能拼接而不冲突）、`--regen`（[`kati.go:106`](../../../../../AOSP/aosp/build/soong/ui/build/kati.go#L106)，`.mk` 时间戳与环境变量变化时自动重生成）、`--werror_overriding_commands`（[`kati.go:232`](../../../../../AOSP/aosp/build/soong/ui/build/kati.go#L232) 附近，重复定义目标直接报错）。

**跨系统注入点**：[`kati.go:240`](../../../../../AOSP/aosp/build/soong/ui/build/kati.go#L240) `"SOONG_MAKEVARS_MK="+config.SoongMakeVarsMk()`、[`kati.go:244`](../../../../../AOSP/aosp/build/soong/ui/build/kati.go#L244) `"SOONG_ANDROID_MK="+config.SoongAndroidMk()`。

**合并机制**：[`build.go:96-99`](../../../../../AOSP/aosp/build/soong/ui/build/build.go#L96-L99) 的模板是合并的全部秘密——`subninja {{.KatiBuildNinjaFile}}` / `subninja {{.KatiPackageNinjaFile}}` / `subninja {{.SoongNinjaFile}}`，由 `createCombinedBuildNinjaFile`（[`build.go:102`](../../../../../AOSP/aosp/build/soong/ui/build/build.go#L102)）在 [`build.go:326`](../../../../../AOSP/aosp/build/soong/ui/build/build.go#L326) 实例化。本机实际产物 `out/combined-aosp_barbet.ninja` 仅 170 字节：

```
builddir = out
pool highmem_pool
 depth = 2
subninja out/build-aosp_barbet.ninja
subninja out/build-aosp_barbet-package.ninja
subninja out/soong/build.aosp_barbet.ninja
```

**为什么用 `subninja` 而非 `include`**：`include` 共享 scope，变量会串；`subninja` 开子 scope，三份 ninja 各自的 `builddir`/pool 定义互不污染。这也解释了 Kati 为何要加 `--no_ninja_prelude`——公共部分统一由合并文件提供。

### 3.6 make 目标到 ninja 的映射

**依赖链（自顶向下）**：

```
droid                          main.mk:15（DEFAULT_GOAL :16）
  └─ droid_targets             main.mk:17
       ├─ droidcore-unbundled  main.mk:1957
       └─ droidcore dist_files main.mk:1966
            └─ droidcore       main.mk:1720
                 └─ droidcore-unbundled  main.mk:1723
```

`droidcore-unbundled`（[`main.mk:1649`](../../../../../AOSP/aosp/build/make/core/main.mk#L1649)）是真正拉镜像的汇聚点，依赖含 `$(INSTALLED_SYSTEMIMAGE_TARGET)`（[`main.mk:1651`](../../../../../AOSP/aosp/build/make/core/main.mk#L1651)）、`$(INSTALLED_BOOTIMAGE_TARGET)`（[`main.mk:1653`](../../../../../AOSP/aosp/build/make/core/main.mk#L1653)）、`$(INSTALLED_VENDORIMAGE_TARGET)`、`$(INSTALLED_PRODUCTIMAGE_TARGET)`、`$(INSTALLED_SYSTEM_EXTIMAGE_TARGET)`、`$(INSTALLED_SUPERIMAGE_EMPTY_TARGET)`、`$(INSTALLED_VBMETAIMAGE_TARGET)`、`$(INSTALLED_ANDROID_INFO_TXT_TARGET)`。

注意 [`main.mk:1542`](../../../../../AOSP/aosp/build/make/core/main.mk#L1542) 的 `droid: checkbuild` 位于 `ifeq (true,$(ANDROID_BUILD_EVERYTHING_BY_DEFAULT))` 内，本工程未设该变量，所以 `droid` 的直接依赖是 `:17` 的 `droid_targets`，`checkbuild`（[`main.mk:1539`](../../../../../AOSP/aosp/build/make/core/main.mk#L1539)）不走。[`main.mk:1957`](../../../../../AOSP/aosp/build/make/core/main.mk#L1957) 无条件依赖 unbundled 子集，[`main.mk:1966`](../../../../../AOSP/aosp/build/make/core/main.mk#L1966) 在 `TARGET_BUILD_UNBUNDLED_IMAGE` 为空时再叠加 `droidcore dist_files`；本工程是完整源码构建，两条都生效。

**ninja 的调用**：[`ninja.go:41`](../../../../../AOSP/aosp/build/soong/ui/build/ninja.go#L41) `runNinjaForBuild`——`:48` 建 `out/.ninja_fifo` 供状态渲染、`:57` `--frontend_file fifo`、`:68` `-j <parallel>`、`:73` `-f config.CombinedNinjaFile()`、`:77` `-w dupbuild=err`、`:78` `-w missingdepfile=err`。

**`make` 语法在 ninja 层已不存在**：所有 `$(BUILT_SYSTEMIMAGE): $(FULL_SYSTEMIMAGE_DEPS)` 类规则经 ckati 翻译成 `build out/target/product/barbet/system.img: ruleXXX ...`。本机 `out/build-aosp_barbet.ninja` 中 `build out/target/product/barbet/boot.img:` 落在第 2068020 行附近，依赖正是 `mkbootimg`/`avbtool`/`ramdisk.img`/`testkey_rsa2048.pem`，与 `Makefile:1359` 完全对应。

### 3.7 各镜像的生成规则

**system.img**：变量 `Makefile:3485`；构建函数 `build-systemimage-target`（`Makefile:3460`）；规则 `$(BUILT_SYSTEMIMAGE): $(FULL_SYSTEMIMAGE_DEPS) $(INSTALLED_FILES_FILE) $(systemimage_intermediates)/file_list.txt`（`Makefile:3479`）；安装规则 `$(INSTALLED_SYSTEMIMAGE_TARGET): $(BUILT_SYSTEMIMAGE)`（`Makefile:3521`）。实际动作是调 `$(BUILD_IMAGE)`（[`config.mk:708`](../../../../../AOSP/aosp/build/make/core/config.mk#L708) → `out/host/linux-x86/bin/build_image`）把 `$(TARGET_OUT)` 打成 ext4，来源为 `$(FULL_SYSTEMIMAGE_DEPS)`。

**vendor.img**：变量 `Makefile:3853`；构建函数 `build-vendorimage-target`（`Makefile:3815`）；规则 `$(INSTALLED_VENDORIMAGE_TARGET): \`（`Makefile:3832`），依赖 `$(INTERNAL_VENDORIMAGE_FILES)` 等。特殊点是 `assert-max-image-size` 同时算上 `$(RECOVERY_FROM_BOOT_PATCH)`，因为 recovery 补丁也占 vendor 空间。

**product.img / system_ext.img**：变量 `Makefile:3922` / `Makefile:3989`；构建函数 `build-productimage-target`（`Makefile:3885`）/ `build-system_extimage-target`（`Makefile:3950`）；规则 `Makefile:3902` / `Makefile:3969`。两者都"直接构建到安装位置"（`Makefile:3830` 的注释 `# We just build this directly to the install location.`），不经 `BUILT_*` 中转。来源：[`aosp_barbet.mk:27-31`](../../../../../AOSP/aosp/device/google/barbet/aosp_barbet.mk#L27-L31) 的 `handheld_system_ext.mk`/`telephony_system_ext.mk` 进 system_ext，`aosp_product.mk` 进 product。

**boot.img**：变量 `Makefile:1427`；规则 `$(INSTALLED_BOOTIMAGE_TARGET): $(MKBOOTIMG) $(AVBTOOL) $(INTERNAL_BOOTIMAGE_FILES) $(BOARD_AVB_BOOT_KEY_PATH)`（`Makefile:1359`）；构建函数 `build_boot_from_kernel_avb_enabled`（`Makefile:1284`）。来源为 kernel + `ramdisk.img` + DTB；`BOARD_INCLUDE_DTB_IN_BOOTIMG := true`（[`redbull/BoardConfig-common.mk:63`](../../../../../AOSP/aosp/device/google/redbull/BoardConfig-common.mk#L63)）、`BOARD_BOOT_HEADER_VERSION := 3`（`:64`）、`BOARD_USES_GENERIC_KERNEL_IMAGE := true`（`:70`）。

**vendor_boot.img**：变量 `Makefile:1666`；来源为 vendor ramdisk + DTB，`BOARD_VENDOR_BOOTIMAGE_PARTITION_SIZE := 0x06000000`（[`redbull/BoardConfig-common.mk:138`](../../../../../AOSP/aosp/device/google/redbull/BoardConfig-common.mk#L138)）。

**dtbo.img**：变量 `Makefile:4282`；规则（`Makefile:4285` 起）。本质是"拷贝预编译 dtbo + avbtool 加 hash footer"，不是现场编译。

**super_empty.img**：变量 `Makefile:7335`；依赖 `$(LPMAKE) $(BUILD_SUPER_IMAGE)`，用 `dump-super-image-info` 生成 `misc_info.txt` 再调 `$(BUILD_SUPER_IMAGE) -v`。**本设备只产 `super_empty.img`，不产 `super.img`**，原因见 3.8。

**vbmeta.img**：变量 `Makefile:4951`；构建函数 `build-vbmetaimage-target`（`Makefile:4938`）；规则依赖极长，含 boot/vendor_boot/system/vendor/product/system_ext/dtbo/recovery/vbmeta_system 全部镜像（`Makefile:4956` 起）。动作是 `avbtool make_vbmeta_image` + `extract-avb-chain-public-keys`。

**vbmeta_system.img**：变量 `Makefile:4893`；构建函数 `build-chained-vbmeta-image`（`Makefile:4881`）；依赖 `$(call images-for-partitions,$(BOARD_AVB_VBMETA_SYSTEM))`，即 `system system_ext product`（[`redbull/BoardConfig-common.mk:110`](../../../../../AOSP/aosp/device/google/redbull/BoardConfig-common.mk#L110)）。这是**链式** vbmeta：顶层只放 vbmeta_system 的公钥，三个分区的 hash 在 vbmeta_system 里。

**android-info.txt / fastboot-info.txt**：[`build/make/target/board/Android.mk:21`](../../../../../AOSP/aosp/build/make/target/board/Android.mk#L21) 定义目标，`:36-51` 决定内容；本设备走 `board-info.txt` 分支，`device/google/barbet/board-info.txt` 内容即 `require board=barbet`，与 `out/target/product/barbet/android-info.txt` 实测一致。`fastboot-info.txt` 由 `Makefile:5669` 定义、`:5676` 的 else 分支（本设备未设 `TARGET_BOARD_FASTBOOT_INFO_FILE`）逐条 echo 生成，`:5680` 写 version。

### 3.8 dynamic partitions 与 super 分区

本设备的 system/vendor/product/system_ext 是**逻辑分区**，物理上都在 `super` 内，由 lpmetadata 描述。配置全部在 `device/google/redbull/BoardConfig-common.mk`（[`device/google/barbet/barbet/BoardConfig.mk:22`](../../../../../AOSP/aosp/device/google/barbet/barbet/BoardConfig.mk#L22) 将其 include）：

| 配置 | 值 | 行号 |
| --- | --- | --- |
| `BOARD_SUPER_PARTITION_SIZE` | `9755951104`（约 9.1G） | `:489` |
| `BOARD_SUPER_PARTITION_GROUPS` | `google_dynamic_partitions` | `:490` |
| 组内分区列表（条件追加） | `system`/`product`/`system_ext`/`vendor` | `:492` `:495` `:498` `:501` |
| `BOARD_GOOGLE_DYNAMIC_PARTITIONS_SIZE` | `5364514816`（5G-4M） | `:505` |
| `BOARD_SUPER_PARTITION_ERROR_LIMIT` | `9231663104` | `:508` |

产品侧开关：[`device/google/redbull/device-common.mk:821`](../../../../../AOSP/aosp/device/google/redbull/device-common.mk#L821) `PRODUCT_USE_DYNAMIC_PARTITIONS := true`。

**`BOARD_SUPER_PARTITION_PARTITION_LIST` 是算出来的**：[`build/make/core/config.mk:999-1001`](../../../../../AOSP/aosp/build/make/core/config.mk#L999-L1001) 先用 `ifdef` 挡住手写并报错，`:1003` 再 `$(foreach group,$(call to-upper,$(BOARD_SUPER_PARTITION_GROUPS)),$(BOARD_$(group)_PARTITION_LIST))` 展开成组内四个分区；`:1005` 标 `.KATI_READONLY`。

**`BUILDING_SUPER_EMPTY_IMAGE` 判定**：[`build/make/core/board_config.mk:643-657`](../../../../../AOSP/aosp/build/make/core/board_config.mk#L643-L657)。本设备 `PRODUCT_USE_DYNAMIC_PARTITIONS=true` + `BOARD_SUPER_PARTITION_SIZE` 非空 → `:647` 置 true，于是 `Makefile:7333` 的 `ifdef` 成立。

**本设备不产 `super.img`**：[`device/google/barbet/aosp_barbet.mk:49`](../../../../../AOSP/aosp/device/google/barbet/aosp_barbet.mk#L49) 显式写了 `PRODUCT_BUILD_SUPER_PARTITION := false`（注释即 `# Don't build super.img.`）。于是 `Makefile:7240` 的 `ifeq (true,...)` 不成立 → 无 `INTERNAL_SUPERIMAGE_DIST_TARGET`；`Makefile:7268` 起的 "super partition image for development" 段也不成立 → 无 `INSTALLED_SUPERIMAGE_TARGET`（`Makefile:7290`）；只有 `Makefile:7333` 的 empty 分支成立。

含义是：**super 的实际内容在设备端由 fastboot 的 `update-super` 重建**，主机侧只提供"空壳"metadata。`out/target/product/barbet/super_empty.img` 实测仅 4976 字节，正好是 lpmetadata 大小。`misc_info.txt` 实证：`use_dynamic_partitions=true`、`build_super_empty_partition=true`、`super_metadata_device=super`、`dynamic_partition_list= system product system_ext vendor`、`super_partition_groups=google_dynamic_partitions`、`super_google_dynamic_partitions_group_size=5364514816`。

### 3.9 AVB 签名与 eng 版本

**两级结构**：`vbmeta.img`（`BOARD_AVB_KEY_PATH`，RSA4096）是信任根，直接 hash boot/vendor_boot/dtbo/recovery，并以**链式**方式引用 `vbmeta_system.img`（`BOARD_AVB_VBMETA_SYSTEM_KEY_PATH`，RSA2048），后者覆盖 system/system_ext/product。

**签名配置**：`BOARD_AVB_ENABLE := true` 来自 [`build/make/target/board/BoardConfigMainlineCommon.mk:43`](../../../../../AOSP/aosp/build/make/target/board/BoardConfigMainlineCommon.mk#L43)，经 [`redbull/BoardConfig-common.mk:17`](../../../../../AOSP/aosp/device/google/redbull/BoardConfig-common.mk#L17) 的 include 传递到本设备。`BOARD_AVB_VBMETA_SYSTEM := system system_ext product`（`:110`）、`BOARD_AVB_VBMETA_SYSTEM_KEY_PATH := external/avb/test/data/testkey_rsa2048.pem`（`:111`，**公开 testkey**）、`BOARD_AVB_VBMETA_SYSTEM_ALGORITHM := SHA256_RSA2048`（`:112`）、`BOARD_AVB_BOOT_KEY_PATH := .../testkey_rsa2048.pem`（`:117`）、两个 rollback index location 分别在 `:114`/`:120`。

`avb_enable=true` 的写入点是 `Makefile:5828` 的 `ifeq ($(BOARD_AVB_ENABLE),true)` 分支内、`Makefile:5843` 的 `echo "avb_enable=true" >> $@`。`misc_info.txt` 实证：`avb_vbmeta_key_path=external/avb/test/data/testkey_rsa4096.pem`、`avb_vbmeta_algorithm=SHA256_RSA4096`、`avb_vbmeta_args=--padding_size 4096 --set_hashtree_disabled_flag --rollback_index 1720137600`、`avb_system_hashtree_enable=true`。

**eng 版本为何可以不严格校验**：
1. **密钥本身公开**。`external/avb/test/data/testkey_rsa2048.pem` / `testkey_rsa4096.pem` 是树内公开私钥，任何人对任何设备都能签出"合法"签名——签名机制在，但信任意义为零。
2. **构建标签是 test-keys**。[`build/make/core/sysprop.mk:181`](../../../../../AOSP/aosp/build/make/core/sysprop.mk#L181)：当 `DEFAULT_SYSTEM_DEV_CERTIFICATE` 等于 `build/make/target/product/security/testkey` 时 `BUILD_KEYS := test-keys`。本机 fingerprint 实测为 `...:eng/test-keys`，确认走该路径。
3. **`--set_hashtree_disabled_flag`** 出现在顶层 `avb_vbmeta_args`，说明顶层 vbmeta 的 hashtree 被显式标记 disabled。
4. eng 下 `ro.debuggable=1`、adbd 可 root，bootloader 侧对 `veritymode` 的处理偏宽松——**但这属 bootloader 运行时行为，本树无对应源码可引**，故不展开。

**为什么仍然要签**：即使密钥公开，AVB 仍保证"镜像内部自洽"——分区内容与 footer 里的 hash 对不上时设备拒绝启动，开发阶段能挡住刷错/损坏的镜像，这与"防篡改"是两件事。

### 3.10 fastboot flashall 烧录

**关键代码**：[`installImage.sh:2`](../../../../../AOSP/aosp/installImage.sh#L2) 设 `ANDROID_PRODUCT_OUT`、`:3` `adb reboot bootloader`、`:4` `fastboot flashall -w`；[`system/core/fastboot/fastboot.cpp:177`](../../../../../AOSP/aosp/system/core/fastboot/fastboot.cpp#L177) `get_android_product_out()` 读该变量（`:187` 未设即 die）；`:1958` `do_flashall` → `fp->source.reset(new LocalImageSource())`；`:2511` `flashall` 命令分发；`:1799` `FlashAllTool::CollectTasks`；`:1801` `if (fp_->should_use_fastboot_info)` 决定走 fastboot-info 还是硬编码镜像表；`:1899` 读 `fastboot-info.txt`；`:1825` 读 `android-info.txt`；`:922` `CheckRequirements`；`:808` `CheckRequirement`；`:2332` `case 'w': fp->wants_wipe = true`；`:1749` `if-wipe` 前缀处理；`:2607` 硬编码 wipe 分区列表；[`task.cpp:245`](../../../../../AOSP/aosp/system/core/fastboot/task.cpp#L245) `UpdateSuperTask::Run`、`:246` 打开 `super_empty.img`、`:261` 追加 `:wipe`。

**`-w` 做了两件独立的事**：

1. **无条件擦三个分区**：[`fastboot.cpp:2607`](../../../../../AOSP/aosp/system/core/fastboot/fastboot.cpp#L2607) 硬编码 `std::vector<std::string> partitions = {"userdata", "cache", "metadata"}`，`:2608-2611` 把三个 `WipeTask` **插到任务队列最前面**。这与 `fastboot-info.txt` 有没有 `if-wipe` 无关。
2. **让 `if-wipe` 行生效**：[`fastboot.cpp:1749-1753`](../../../../../AOSP/aosp/system/core/fastboot/fastboot.cpp#L1749-L1753)，`command[0] == "if-wipe"` 时若 `!fp->wants_wipe` 就 `continue`。本设备 `fastboot-info.txt` 末尾两行正是 `if-wipe erase userdata` / `if-wipe erase metadata`，所以不带 `-w` 时被跳过；带 `-w` 时再擦一次（与第 1 条重复，冗余但无害）。
3. **让 `update-super` 带 wipe 语义**：[`task.cpp:261-263`](../../../../../AOSP/aosp/system/core/fastboot/task.cpp#L261-L263)，`wants_wipe` 为真时命令变成 `update-super:super:wipe`，设备侧重建 metadata 时清掉原有逻辑分区内容。

**`-w` 不擦什么**：boot、dtbo、vendor_boot、vbmeta、system、vendor、product、system_ext 都是 `flash`（覆盖写），不是 erase。

**`board=barbet` 的作用**：[`fastboot.cpp:922`](../../../../../AOSP/aosp/system/core/fastboot/fastboot.cpp#L922) 的 `CheckRequirements` 逐行解析 `require board=barbet`，`:808` 的 `CheckRequirement` 先 `fb->GetVar("board", &var_value)` 问设备要 `board` 变量，再与 `barbet` 比对（`:832-839`，支持 `*` 后缀通配）。不匹配时 `:948-953`：**没有 `--force` 就 `die("requirements not met!")`**。作用是**防止把 barbet 的镜像刷到别的设备**；设备端 `board` 变量由 bootloader 提供，本树无对应源码。

**`fastboot-info.txt` 的完整执行序列**（本机实测）：

| # | 指令 | 含义 |
| --- | --- | --- |
| 1-3 | `flash boot` / `flash dtbo` / `flash vendor_boot` | 写物理分区 |
| 4-5 | `flash --apply-vbmeta vbmeta` / `flash vbmeta_system` | 写 vbmeta，并按其中的 hashtree 描述符处理 |
| 6 | `reboot fastboot` | 重启进 fastbootd（用户态） |
| 7 | `update-super` | 用 `super_empty.img` 重建逻辑分区表 |
| 8-11 | `flash system` / `product` / `system_ext` / `vendor` | 写 super 内逻辑分区 |
| 12 | `flash --slot-other system system_other.img` | 写到另一个 slot |
| 13-14 | `if-wipe erase userdata` / `if-wipe erase metadata` | 仅 `-w` 时生效 |

**为什么第 6 步要 `reboot fastboot`**：第 1-5 步写物理分区（bootloader 模式可写），第 7-11 步写 `super` 内**逻辑分区**，必须由 fastbootd 通过 lpmetadata 操作。[`task.cpp:250-252`](../../../../../AOSP/aosp/system/core/fastboot/task.cpp#L250-L252) 的 `if (!is_userspace_fastboot()) { reboot_to_userspace_fastboot(); }` 是代码层兜底，fastboot-info 里的显式 `reboot fastboot` 是更明确的表达。`--apply-vbmeta` 的解析在 [`fastboot.cpp:1595-1596`](../../../../../AOSP/aosp/system/core/fastboot/fastboot.cpp#L1595-L1596)、`--slot-other` 在 `:1595` 附近。

### 3.11 增量编译与 clean build

| 产物 | 位置 | 作用 | `m clean` 时 |
| --- | --- | --- | --- |
| ccache | `/home/edwin/AOSP/ccache`（实测 21G） | 编译器级缓存，命中即跳过编译 | 不删（在 `out/` 外） |
| Kati stamp | `out/.kati_stamp-aosp_barbet`（实测约 219M） | `.mk` 依赖与变量快照，判断是否重跑 ckati | 删除 |
| Soong ninja | `out/soong/build.aosp_barbet.ninja`（约 3.4G） | Blueprint 解析结果 | 删除 |
| Kati ninja | `out/build-aosp_barbet.ninja`（约 1.5G） | Makefile 翻译结果 | 删除 |
| Soong→Kati 桥 | `out/soong/Android-aosp_barbet.mk`（约 451M） | Soong 模块的 Kati 视图 | 删除 |
| 模块中间产物 | `out/soong/.intermediates/`、`.../obj/` | 目标文件 | 删除 |
| 已安装镜像 | `out/target/product/barbet/*.img` | 最终产物 | 删除 |

**增量的三条判定路径**：
1. **ckati 层**：`--regen`（[`kati.go:106`](../../../../../AOSP/aosp/build/soong/ui/build/kati.go#L106)）+ `.kati_stamp`。任何 `.mk` 的 mtime、`$(shell ...)` 结果、相关环境变量变化都会触发重跑 ckati——这就是"只改一个 `.mk` 也要等几十秒"的原因。
2. **Soong 层**：[`soong.go:595`](../../../../../AOSP/aosp/build/soong/ui/build/soong.go#L595) 的 `checkEnvironmentFile` 比对 used-env 文件；环境未变则跳过 `soong_build`。
3. **ninja 层**：ninja 自身按 mtime + depfile 判定，[`ninja.go:54`](../../../../../AOSP/aosp/build/soong/ui/build/ninja.go#L54) 的 `-d keepdepfile` 保证 depfile 留存供下次使用。

**四种粒度**：`m clean` → [`build.go:241`](../../../../../AOSP/aosp/build/soong/ui/build/build.go#L241) 短路返回，不继续构建；`m installclean` → [`build.go:290`](../../../../../AOSP/aosp/build/soong/ui/build/build.go#L290)，只删镜像和 staging；`m dataclean` → [`build.go:298`](../../../../../AOSP/aosp/build/soong/ui/build/build.go#L298)，只删 data；直接 `make` → 全量增量。[`buildPixel5a.sh:10`](../../../../../AOSP/aosp/buildPixel5a.sh#L10) 只写 `make`，所以每次都是增量；`out/target/product/barbet/` 实测 10G 印证大量中间产物在复用。

**为什么 ccache 独立于 out/**：[`buildPixel5a.sh:4`](../../../../../AOSP/aosp/buildPixel5a.sh#L4) 把 `CCACHE_DIR` 指到源码树之外，`m clean` 甚至 `rm -rf out/` 都不丢缓存。AOSP 全量编译数小时，ccache 高命中可压到几十分钟。

`out/target/product/barbet/previous_build_config.mk` 记录上次产品配置，产品配置变化时 build 系统据此判断是否需要 `installclean`。

### 3.12 常见构建失败的定位

| 类别 | 日志 | 产生位置 | 特征 |
| --- | --- | --- | --- |
| ninja 编译错误 | `out/error.log` | [`main.go:262`](../../../../../AOSP/aosp/build/soong/cmd/soong_ui/main.go#L262) `NewErrorLog` | 只记失败 action |
| 全量 verbose | `out/verbose.log.gz`（轮转 `.1`~`.5`） | [`main.go:261`](../../../../../AOSP/aosp/build/soong/cmd/soong_ui/main.go#L261) `NewVerboseLog` | 每 action 一行 `[N/M] cmd`，失败带 `FAILED:` |
| Soong 内部错误 | `out/soong.log` | [`main.go:207`](../../../../../AOSP/aosp/build/soong/cmd/soong_ui/main.go#L207) `log.SetOutput` | soong_ui 自身 Print/Fatal |
| 耗时追踪 | `out/build.trace.gz` | [`main.go:209`](../../../../../AOSP/aosp/build/soong/cmd/soong_ui/main.go#L209) `trace.SetOutput` | Chrome trace，看阶段耗时 |
| 产品配置 dump | `out/dumpvars-*.log` | [`main.go:75`](../../../../../AOSP/aosp/build/soong/cmd/soong_ui/main.go#L75) `logsPrefix: "dumpvars-"` | `lunch` 阶段的 dumpvar 输出 |

**看日志的正确姿势**（[`main.go:536`](../../../../../AOSP/aosp/build/soong/cmd/soong_ui/main.go#L536) 直接把命令写进报错）：`gzip -cd out/verbose.log.gz | less -R`。

**按错误类型分流**：
1. **ninja error**（`ninja: error:` / `FAILED: out/target/...`）→ 看 `out/error.log`，里面只有失败 action，最省时间；根因多为 C++ 编译/链接错，或 depfile 缺失（[`ninja.go:78`](../../../../../AOSP/aosp/build/soong/ui/build/ninja.go#L78) 的 `-w missingdepfile=err` 会直接报）。
2. **soong error**（`...Android.bp...`）→ 看 `out/soong.log`；典型为 Blueprint 语法错、模块依赖成环、`visibility` 违规。
3. **kati error**（`build/make/core/...mk:NNN: *** ...`）→ ckati 的 stderr 被 [`kati.go:170`](../../../../../AOSP/aosp/build/soong/ui/build/kati.go#L170) 的 `cmd.Stderr = cmd.Stdout` 合并进状态流，看 verbose log 或终端；典型为 `No rule to make target`、`missing separator`、或 `duplicate target`（`kati.go` 的 `--werror_overriding_commands` 触发）。本树 `main.mk`(2275 行)、`Makefile`(7728 行) 出错时行号很准，直接 `sed -n 'Np'` 定位。
4. **product config error**（`lunch` 阶段即失败）→ [`envsetup.sh:826-833`](../../../../../AOSP/aosp/build/make/envsetup.sh#L826-L833) 打印 `Invalid lunch combo` 或提示 `dash instead of underscore`（`:830`）；[`release_config.mk:144`](../../../../../AOSP/aosp/build/make/core/release_config.mk#L144) 报 `No release config found`。这类错误发生在 `build.Build` 之前，`out/error.log` 里没有。
5. **fastboot 阶段错误**（不属构建但常混淆）→ `requirements not met!` 是 `board` 不匹配（[`fastboot.cpp:948`](../../../../../AOSP/aosp/system/core/fastboot/fastboot.cpp#L948)）；`ANDROID_PRODUCT_OUT not set` 是 [`installImage.sh:2`](../../../../../AOSP/aosp/installImage.sh#L2) 没生效（[`fastboot.cpp:187`](../../../../../AOSP/aosp/system/core/fastboot/fastboot.cpp#L187)）；`unknown command parsing fastboot-info.txt` 是格式坏了（[`fastboot.cpp:1658`](../../../../../AOSP/aosp/system/core/fastboot/fastboot.cpp#L1658)）。

**跨阶段耗时归因**：`out/build.trace.gz` 用 `chrome://tracing` 打开，可看到 `RunProductConfig`/`RunSoong`/`RunKati`/`PrimaryNinja` 各占多久（对应 `metrics` 里的同名常量）。判断"是不是又重跑 ckati 了"最快就是看这个 trace。

## 4. 关键数据结构 / 线程模型

### 4.1 lunch 落定的核心变量

| 变量 | 值 | 来源 |
| --- | --- | --- |
| `TARGET_PRODUCT` | `aosp_barbet` | [`aosp_barbet.mk:59`](../../../../../AOSP/aosp/device/google/barbet/aosp_barbet.mk#L59) |
| `TARGET_DEVICE` | `barbet` | [`aosp_barbet.mk:60`](../../../../../AOSP/aosp/device/google/barbet/aosp_barbet.mk#L60)（`PRODUCT_DEVICE`） |
| `TARGET_RELEASE` | `trunk_staging` | [`buildPixel5a.sh:9`](../../../../../AOSP/aosp/buildPixel5a.sh#L9) + [`release_config.mk:144`](../../../../../AOSP/aosp/build/make/core/release_config.mk#L144) |
| `TARGET_BUILD_VARIANT` | `eng` | [`buildPixel5a.sh:9`](../../../../../AOSP/aosp/buildPixel5a.sh#L9) |
| `TARGET_BUILD_TYPE` | `release` | [`envsetup.sh:838`](../../../../../AOSP/aosp/build/make/envsetup.sh#L838) |
| `PRODUCT_OUT` | `out/target/product/barbet` | 由 `TARGET_DEVICE` 推导 |
| `ANDROID_PRODUCT_OUT` | 绝对路径同上 | [`envsetup.sh:323`](../../../../../AOSP/aosp/build/make/envsetup.sh#L323)；[`installImage.sh:2`](../../../../../AOSP/aosp/installImage.sh#L2) 手工重设 |

### 4.2 产物清单（`out/target/product/barbet/` 实测）

| 镜像名 | 大小（字节） | 人类可读 | 生成规则 | 对应分区 |
| --- | --- | --- | --- | --- |
| `boot.img` | 100663296 | 96M | `Makefile:1359` → `build_boot_from_kernel_avb_enabled`（`:1284`） | `boot_a` |
| `vendor_boot.img` | 100663296 | 96M | `Makefile:1666` | `vendor_boot` |
| `dtbo.img` | 16777216 | 16M | `Makefile:4285` | `dtbo` |
| `system.img` | 892801024 | 852M | `Makefile:3479` → `build-systemimage-target`（`:3460`） | `system`（super 逻辑分区） |
| `vendor.img` | 813101056 | 776M | `Makefile:3832` → `build-vendorimage-target`（`:3815`） | `vendor`（super 逻辑分区） |
| `product.img` | 303292416 | 290M | `Makefile:3902` → `build-productimage-target`（`:3885`） | `product`（super 逻辑分区） |
| `system_ext.img` | 232611840 | 222M | `Makefile:3969` → `build-system_extimage-target`（`:3950`） | `system_ext`（super 逻辑分区） |
| `super_empty.img` | 4976 | 4.9K | `Makefile:7335` | `super` 的 metadata |
| `vbmeta.img` | 8192 | 8.0K | `Makefile:4938` | `vbmeta` |
| `vbmeta_system.img` | 4096 | 4.0K | `Makefile:4881` | `vbmeta_system` |
| `system_other.img` | 348160 | 340K | `INSTALLED_SYSTEMOTHERIMAGE_TARGET` | 另一 slot 的 `system` |
| `ramdisk.img` | 2626439 | 2.5M | `INSTALLED_RAMDISK_TARGET` | 打进 `boot.img` |
| `vendor_ramdisk.img` | 30748287 | 29M | `INSTALLED_VENDOR_RAMDISK_TARGET` | 打进 `vendor_boot.img` |
| `userdata.img` | 2646316 | 2.5M | `INSTALLED_USERDATAIMAGE_TARGET` | `userdata`（`-w` 会擦） |

> 校验点：`boot.img` 100663296 字节与 `BOARD_BOOTIMAGE_PARTITION_SIZE := 0x06000000`（[`redbull/BoardConfig-common.mk:135`](../../../../../AOSP/aosp/device/google/redbull/BoardConfig-common.mk#L135)）精确相等；`dtbo.img` 16777216 与 `BOARD_DTBOIMG_PARTITION_SIZE := 16777216`（`:67`）精确相等——说明除 `assert-max-image-size` 外还按分区大小做了 padding。

### 4.3 分区大小配置汇总

| 分区 | 配置 | 值 | 位置 |
| --- | --- | --- | --- |
| boot | `BOARD_BOOTIMAGE_PARTITION_SIZE` | `0x06000000`（96M） | [`redbull/BoardConfig-common.mk:135`](../../../../../AOSP/aosp/device/google/redbull/BoardConfig-common.mk#L135) |
| vendor_boot | `BOARD_VENDOR_BOOTIMAGE_PARTITION_SIZE` | `0x06000000`（96M） | `:138` |
| dtbo | `BOARD_DTBOIMG_PARTITION_SIZE` | `16777216`（16M） | `:67` |
| super（总） | `BOARD_SUPER_PARTITION_SIZE` | `9755951104`（约 9.1G） | `:489` |
| super（组） | `BOARD_GOOGLE_DYNAMIC_PARTITIONS_SIZE` | `5364514816`（5G-4M） | `:505` |
| super（阈值） | `BOARD_SUPER_PARTITION_ERROR_LIMIT` | `9231663104` | `:508` |
| userdata | `BOARD_USERDATAIMAGE_PARTITION_SIZE` | `10737418240`（10G） | `:127` |
| persist | `BOARD_PERSISTIMAGE_PARTITION_SIZE` | `33554432`（32M） | `:131` |

> `system`/`vendor`/`product`/`system_ext` **没有独立的 `BOARD_*IMAGE_PARTITION_SIZE`**，大小由 super 组的可用空间动态决定——这正是 dynamic partitions 的核心特征。

### 4.4 并发层次

1. **shell 层串行**：`buildPixel5a.sh` 的 10 行严格顺序，`lunch` 必须在 `make` 之前。
2. **soong_ui 内部串行**：`build.Build` 各阶段顺序调用（[`build.go:284`](../../../../../AOSP/aosp/build/soong/ui/build/build.go#L284)→`:306`→`:310`→`:326`→`:340`），只有 RBE 是 goroutine。
3. **ninja 内部并行**：`-j` 决定 action 并发度（[`ninja.go:68`](../../../../../AOSP/aosp/build/soong/ui/build/ninja.go#L68)）；`highmem_pool` depth 由 [`config.go:1184`](../../../../../AOSP/aosp/build/soong/ui/build/config.go#L1184) 的 `HighmemParallel()` 控制（本机 combined ninja 里是 `depth = 2`），用于限制吃内存的 action（dex2oat、链接）。

`out/.ninja_fifo`（[`ninja.go:48`](../../../../../AOSP/aosp/build/soong/ui/build/ninja.go#L48)、[`soong.go:625`](../../../../../AOSP/aosp/build/soong/ui/build/soong.go#L625) 处 `ninjaArgs`）是 ninja 与状态渲染之间的管道，让进度能实时更新。

## 5. 排查手段

**确认 lunch 解析结果**：`build/soong/soong_ui.bash --dumpvar-mode TARGET_PRODUCT`（`TARGET_DEVICE`/`PRODUCT_OUT` 同理）。`--dumpvar-mode` 入口在 [`build/soong/cmd/soong_ui/main.go:72-77`](../../../../../AOSP/aosp/build/soong/cmd/soong_ui/main.go#L72-L77)（`logsPrefix: "dumpvars-"`），`get_build_var`（[`envsetup.sh:183`](../../../../../AOSP/aosp/build/make/envsetup.sh#L183)）内部就是调它。

**确认 make 规则被翻译成什么 ninja**：
```bash
grep -n "^build out/target/product/barbet/boot.img:" out/build-aosp_barbet.ninja
```
本机实测落在第 2068020 行附近，形如 `build out/target/product/barbet/boot.img: rule376894 .../mkbootimg .../avbtool .../ramdisk.img external/avb/test/data/testkey_rsa204...`，直接印证 `Makefile:1359` 的依赖列表。

**确认合并 ninja 结构**：`cat out/combined-aosp_barbet.ninja`，本机 170 字节、三个 `subninja`。若少某一路，说明对应阶段没跑（看 [`build.go:352`](../../../../../AOSP/aosp/build/soong/ui/build/build.go#L352) 的 `evaluateWhatToRun` 与 `Skip*`）。

**确认产品配置与 AVB/dynamic partitions 参数**：
```bash
cat out/soong/soong.variables | head -50
grep -E "avb_|super_|dynamic_partition|use_dynamic" out/target/product/barbet/misc_info.txt
```

**定位编译错误**：
```bash
cat out/error.log                                   # 只看失败 action
gzip -cd out/verbose.log.gz | less -R               # 全量，带命令与输出
cat out/soong.log                                   # Soong 自身问题
gzip -cd out/verbose.log.gz | grep -E "ckati|\*\*\*" # ckati 重复定义/缺规则
```

**确认 fastboot 侧产物完整性**：`cat android-info.txt` / `cat fastboot-info.txt` / `fastboot getvar board`。[`fastboot.cpp:187`](../../../../../AOSP/aosp/system/core/fastboot/fastboot.cpp#L187) 在 `ANDROID_PRODUCT_OUT` 未设时直接 die，所以 [`installImage.sh:2`](../../../../../AOSP/aosp/installImage.sh#L2) 不能删。

**确认 AVB 是否生效**（只读检查，本次未执行）：`out/host/linux-x86/bin/avbtool info_image --image out/target/product/barbet/vbmeta.img`（`system.img` 同理）。

## 6. 与其他流程的衔接

本文档只声明一条 handoff：对 FLOW-01 的 **`H-BUILD-TO-BOOT`（direction: out）**。

**我交出什么**：`fastboot flashall -w` 按 `out/target/product/barbet/fastboot-info.txt` 的 14 条指令，把 `boot.img`、`dtbo.img`、`vendor_boot.img`、`vbmeta.img`、`vbmeta_system.img` 写入物理分区，把 `system.img`、`product.img`、`system_ext.img`、`vendor.img` 写入 `super` 的逻辑分区（经 `update-super` 重建 metadata，[`task.cpp:245`](../../../../../AOSP/aosp/system/core/fastboot/task.cpp#L245)），把 `system_other.img` 写到另一 slot；写完后 `RebootTask` 重启（[`fastboot.cpp:2514`](../../../../../AOSP/aosp/system/core/fastboot/fastboot.cpp#L2514)）。

**下游从哪里接**：bootloader 读 `boot_a` 的 boot header（`BOARD_BOOT_HEADER_VERSION := 3`，[`redbull/BoardConfig-common.mk:64`](../../../../../AOSP/aosp/device/google/redbull/BoardConfig-common.mk#L64)），按 header 里的 kernel/ramdisk/dtb 加载 kernel；kernel 完成早期初始化后把 `init` 作为 PID 1 拉起。**FLOW-01 的 `entry_anchor` 应落在 `init` 的 `main()`**，即本文档交出控制权的精确位置。

**这个衔接点的三个约束条件**（任一不满足 FLOW-01 就跑不起来）：
1. **boot 分区内容必须自洽**：`boot.img` 的 AVB hash footer 与内容一致，否则 bootloader 拒绝加载。eng 版本虽用公开 testkey，但自洽性检查仍生效（见 3.9）。
2. **super 的逻辑分区必须存在**：`update-super`（[`task.cpp:245`](../../../../../AOSP/aosp/system/core/fastboot/task.cpp#L245)）没成功的话 `flash system` 会失败，最终进不了系统。
3. **`androidboot.selinux` 与 `androidboot.veritymode` 由 bootloader 注入**，`init` 据此决定 SELinux 强制模式与 dm-verity 行为；这两个参数的注入逻辑在 bootloader 里，**不在本树**。

**双向校验**：按契约第三节规则（`_contract.md:77` 的表格），FLOW-01 的 front-matter 必须声明 `peer: FLOW-07, direction: in, anchor_id: "H-BUILD-TO-BOOT"`。

**与 scope_out 的边界**：kernel 内部初始化、driver probe、init 的 first/second stage、init.rc 解析、`service zygote` 定义、SELinux policy 加载、`app_process` 之后的一切，均属 FLOW-01 及之后。本文档的职责可概括为：**保证 `out/target/product/barbet/` 里的镜像正确，并保证它们被正确写入设备分区**；`exit_anchor`（[`installImage.sh:4`](../../../../../AOSP/aosp/installImage.sh#L4)）之后的事全部归 FLOW-01。

**一个容易混淆的点**：`-w` **不是**"清空所有分区"，它只擦 `userdata`/`cache`/`metadata`（[`fastboot.cpp:2607`](../../../../../AOSP/aosp/system/core/fastboot/fastboot.cpp#L2607)）。所以"刷完 `/data` 是干净的、`/system` 是新的"正是 `-w` + `flash` 的正常结果。若刷完还有旧数据，要看是不是漏了 `-w`，或 `if-wipe` 行被跳过。

## 7. 锚点表

> 共 75 条，全部逐条对比过本树源码，并经 `docs/flow/verify_anchors.py` 机械校验通过。

| 符号 | 文件:行号 | 作用 |
| --- | --- | --- |
| `export CCACHE_DIR=$PWD/../ccache` | [`buildPixel5a.sh:4`](../../../../../AOSP/aosp/buildPixel5a.sh#L4) | 缓存放源码树外，`m clean`/`rm -rf out` 不波及 |
| `ccache -M 100G` | [`buildPixel5a.sh:5`](../../../../../AOSP/aosp/buildPixel5a.sh#L5) | 设 ccache 容量上限；`:2-3` 先 export `USE_CCACHE`/`CCACHE_EXEC` |
| `lunch aosp_barbet-trunk_staging-eng` | [`buildPixel5a.sh:9`](../../../../../AOSP/aosp/buildPixel5a.sh#L9) | 一段字符串承载 product/release/variant 三段信息 |
| `make -j$(nproc --all)` | [`buildPixel5a.sh:10`](../../../../../AOSP/aosp/buildPixel5a.sh#L10) | 被 envsetup 的 `make()` 劫持成 soong_ui 调用 |
| `function lunch()` | [`build/make/envsetup.sh:764`](../../../../../AOSP/aosp/build/make/envsetup.sh#L764) | 解析入口；带参时跳过交互菜单（`:775-783`） |
| `IFS="-" read -r product release variant` | [`build/make/envsetup.sh:812`](../../../../../AOSP/aosp/build/make/envsetup.sh#L812) | 按 `-` 切三段，是 lunch 串分解的唯一位置 |
| `TARGET_PRODUCT=$product \` | [`build/make/envsetup.sh:822`](../../../../../AOSP/aosp/build/make/envsetup.sh#L822) | 前缀赋值触发 `build_build_var_cache`，让 Make 看到产品配置 |
| `echo build/soong/soong_ui.bash --make-mode` | [`build/make/envsetup.sh:1830`](../../../../../AOSP/aosp/build/make/envsetup.sh#L1830) | make→soong_ui 的实际替换点 |
| `function make()` | [`build/make/envsetup.sh:1922`](../../../../../AOSP/aosp/build/make/envsetup.sh#L1922) | shell 函数覆盖同名命令，[`buildPixel5a.sh:10`](../../../../../AOSP/aosp/buildPixel5a.sh#L10) 调的就是它 |
| `soong_build_go soong_ui android/soong/cmd/soong_ui` | `build/soong/soong_ui.bash:35` | microfactory 自举 soong_ui |
| `exec "$(getoutdir)/soong_ui" "$@"` | `build/soong/soong_ui.bash:40` | 自举完成后 exec 交棒 |
| `fmt.Fprintf(writer, "!   gzip -cd %s/verbose.log.gz ...` | [`build/soong/cmd/soong_ui/main.go:536`](../../../../../AOSP/aosp/build/soong/cmd/soong_ui/main.go#L536) | 官方推荐的 verbose 日志查看方式 |
| `log.SetOutput(filepath.Join(logsDir, c.logsPrefix+"soong.log"))` | [`build/soong/cmd/soong_ui/main.go:207`](../../../../../AOSP/aosp/build/soong/cmd/soong_ui/main.go#L207) | 生成 `out/soong.log` |
| `func Build(ctx Context, config Config)` | [`build/soong/ui/build/build.go:213`](../../../../../AOSP/aosp/build/soong/ui/build/build.go#L213) | 整个构建的总调度器 |
| `what := evaluateWhatToRun(config, ctx.Verboseln)` | [`build/soong/ui/build/build.go:261`](../../../../../AOSP/aosp/build/soong/ui/build/build.go#L261) | 用位掩码决定跑哪些阶段 |
| `if what&RunProductConfig != 0` | [`build/soong/ui/build/build.go:284`](../../../../../AOSP/aosp/build/soong/ui/build/build.go#L284) | product config 阶段，产出 soong.variables |
| `if what&RunSoong != 0` | [`build/soong/ui/build/build.go:306`](../../../../../AOSP/aosp/build/soong/ui/build/build.go#L306) | Soong 阶段入口 |
| `if what&RunKati != 0` | [`build/soong/ui/build/build.go:310`](../../../../../AOSP/aosp/build/soong/ui/build/build.go#L310) | Kati 四连（suffix/cleanspec/build/package） |
| `createCombinedBuildNinjaFile(ctx, config)` | [`build/soong/ui/build/build.go:326`](../../../../../AOSP/aosp/build/soong/ui/build/build.go#L326) | 写合并 ninja 的调用点 |
| `func createCombinedBuildNinjaFile(...)` | [`build/soong/ui/build/build.go:102`](../../../../../AOSP/aosp/build/soong/ui/build/build.go#L102) | 合并 ninja 的实现 |
| `subninja {{.KatiBuildNinjaFile}}` | [`build/soong/ui/build/build.go:96`](../../../../../AOSP/aosp/build/soong/ui/build/build.go#L96) | 三路合并模板：Kati build（`:96`）/ package（`:97`）/ Soong（`:99`） |
| `if what&RunNinja != 0` | [`build/soong/ui/build/build.go:340`](../../../../../AOSP/aosp/build/soong/ui/build/build.go#L340) | ninja 执行阶段入口 |
| `func runMakeProductConfig(...)` | [`build/soong/ui/build/dumpvars.go:184`](../../../../../AOSP/aosp/build/soong/ui/build/dumpvars.go#L184) | 第一阶段，产出 `out/soong/soong.variables` |
| `func runSoong(ctx Context, config Config)` | [`build/soong/ui/build/soong.go:560`](../../../../../AOSP/aosp/build/soong/ui/build/soong.go#L560) | Soong 阶段；不直接调 soong_build 而是跑 bootstrap.ninja |
| `"-f", filepath.Join(config.SoongOutDir(), "bootstrap.ninja")` | [`build/soong/ui/build/soong.go:635`](../../../../../AOSP/aosp/build/soong/ui/build/soong.go#L635) | Soong 自举 ninja 的入口文件 |
| `func main()` | [`build/soong/cmd/soong_build/main.go:296`](../../../../../AOSP/aosp/build/soong/cmd/soong_build/main.go#L296) | Blueprint 解析器入口 |
| `func runKatiBuild(ctx Context, config Config)` | [`build/soong/ui/build/kati.go:216`](../../../../../AOSP/aosp/build/soong/ui/build/kati.go#L216) | Kati 主构建入口 |
| `"-f", "build/make/core/main.mk"` | [`build/soong/ui/build/kati.go:228`](../../../../../AOSP/aosp/build/soong/ui/build/kati.go#L228) | Kati 的 Makefile 入口点 |
| `"SOONG_ANDROID_MK="+config.SoongAndroidMk()` | [`build/soong/ui/build/kati.go:244`](../../../../../AOSP/aosp/build/soong/ui/build/kati.go#L244) | 注入 Soong 模块的 Kati 视图，实现跨系统依赖 |
| `"--no_ninja_prelude"` | [`build/soong/ui/build/kati.go:100`](../../../../../AOSP/aosp/build/soong/ui/build/kati.go#L100) | 去掉公共前缀，使多份 ninja 可拼合 |
| `"--regen"` | [`build/soong/ui/build/kati.go:106`](../../../../../AOSP/aosp/build/soong/ui/build/kati.go#L106) | `.mk`/环境变化时自动重跑 ckati |
| `func runNinjaForBuild(...)` | [`build/soong/ui/build/ninja.go:41`](../../../../../AOSP/aosp/build/soong/ui/build/ninja.go#L41) | ninja 执行入口 |
| `args = append(args, "-j", strconv.Itoa(parallel))` | [`build/soong/ui/build/ninja.go:68`](../../../../../AOSP/aosp/build/soong/ui/build/ninja.go#L68) | 并发度由 `-j` 决定 |
| `args = append(args, "-f", config.CombinedNinjaFile())` | [`build/soong/ui/build/ninja.go:73`](../../../../../AOSP/aosp/build/soong/ui/build/ninja.go#L73) | ninja 读合并后的单份文件 |
| `DEFAULT_GOAL := droid` | [`build/make/core/main.mk:16`](../../../../../AOSP/aosp/build/make/core/main.mk#L16) | make 不带目标时 ninja 的默认目标 |
| `droid: checkbuild` | [`build/make/core/main.mk:1542`](../../../../../AOSP/aosp/build/make/core/main.mk#L1542) | 仅在 `ANDROID_BUILD_EVERYTHING_BY_DEFAULT` 为真时生效，本工程不生效 |
| `droidcore-unbundled: $(filter $(HOST_OUT_ROOT)/%...` | [`build/make/core/main.mk:1649`](../../../../../AOSP/aosp/build/make/core/main.mk#L1649) | 镜像依赖的真正汇聚点 |
| `$(INSTALLED_SYSTEMIMAGE_TARGET) \` | [`build/make/core/main.mk:1651`](../../../../../AOSP/aosp/build/make/core/main.mk#L1651) | droidcore-unbundled 依赖 system.img |
| `$(INSTALLED_BOOTIMAGE_TARGET) \` | [`build/make/core/main.mk:1653`](../../../../../AOSP/aosp/build/make/core/main.mk#L1653) | droidcore-unbundled 依赖 boot.img |
| `droidcore: droidcore-unbundled` | [`build/make/core/main.mk:1721`](../../../../../AOSP/aosp/build/make/core/main.mk#L1721) | droidcore 是 unbundled 的超集 |
| `droid_targets: droidcore-unbundled` | [`build/make/core/main.mk:1957`](../../../../../AOSP/aosp/build/make/core/main.mk#L1957) | 完整源码构建必走 |
| `define build-systemimage-target` | `build/make/core/Makefile:3460` | system.img 构建函数，调 `$(BUILD_IMAGE)` |
| `$(BUILT_SYSTEMIMAGE): $(FULL_SYSTEMIMAGE_DEPS) ...` | `build/make/core/Makefile:3479` | system.img 的依赖与规则 |
| `INSTALLED_SYSTEMIMAGE_TARGET := $(PRODUCT_OUT)/system.img` | `build/make/core/Makefile:3485` | system.img 目标名 |
| `INSTALLED_VENDORIMAGE_TARGET := $(PRODUCT_OUT)/vendor.img` | `build/make/core/Makefile:3853` | vendor.img 目标名 |
| `INSTALLED_PRODUCTIMAGE_TARGET := $(PRODUCT_OUT)/product.img` | `build/make/core/Makefile:3922` | product.img 目标名 |
| `INSTALLED_SYSTEM_EXTIMAGE_TARGET := $(PRODUCT_OUT)/system_ext.img` | `build/make/core/Makefile:3989` | system_ext.img 目标名 |
| `INSTALLED_BOOTIMAGE_TARGET := $(PRODUCT_OUT)/boot.img` | `build/make/core/Makefile:1427` | boot.img 目标名 |
| `$(INSTALLED_BOOTIMAGE_TARGET): $(MKBOOTIMG) $(AVBTOOL) ...` | `build/make/core/Makefile:1359` | boot.img 规则（AVB 分支），mkbootimg + avbtool |
| `INSTALLED_DTBOIMAGE_TARGET := $(PRODUCT_OUT)/dtbo.img` | `build/make/core/Makefile:4282` | dtbo.img 目标名；`:4285` 起为规则 |
| `define build-vbmetaimage-target` | `build/make/core/Makefile:4938` | 顶层 vbmeta 构建函数，`avbtool make_vbmeta_image` |
| `INSTALLED_VBMETAIMAGE_TARGET := $(BUILT_VBMETAIMAGE_TARGET)` | `build/make/core/Makefile:4951` | vbmeta.img 目标名（经 `BUILT_` 中转） |
| `INSTALLED_FASTBOOT_INFO_TARGET := $(PRODUCT_OUT)/fastboot-info.txt` | `build/make/core/Makefile:5669` | fastboot-info.txt 目标名 |
| `INSTALLED_SUPERIMAGE_EMPTY_TARGET := $(PRODUCT_OUT)/super_empty.img` | `build/make/core/Makefile:7335` | super_empty.img 目标名 |
| `BUILD_IMAGE := $(HOST_OUT_EXECUTABLES)/build_image` | [`build/make/core/config.mk:708`](../../../../../AOSP/aosp/build/make/core/config.mk#L708) | 各 fs 镜像的实际打包工具 |
| `BOARD_AVB_ENABLE := true` | [`build/make/target/board/BoardConfigMainlineCommon.mk:43`](../../../../../AOSP/aosp/build/make/target/board/BoardConfigMainlineCommon.mk#L43) | 本设备 AVB 打开的实际来源 |
| `BOARD_AVB_VBMETA_SYSTEM := system system_ext product` | [`device/google/redbull/BoardConfig-common.mk:110`](../../../../../AOSP/aosp/device/google/redbull/BoardConfig-common.mk#L110) | 链式 vbmeta 覆盖的分区清单 |
| `BOARD_BOOTIMAGE_PARTITION_SIZE := 0x06000000` | [`device/google/redbull/BoardConfig-common.mk:135`](../../../../../AOSP/aosp/device/google/redbull/BoardConfig-common.mk#L135) | boot 分区 96M，与实测 boot.img 精确相等 |
| `BOARD_SUPER_PARTITION_SIZE := 9755951104` | [`device/google/redbull/BoardConfig-common.mk:489`](../../../../../AOSP/aosp/device/google/redbull/BoardConfig-common.mk#L489) | super 总大小（约 9.1G） |
| `BOARD_SUPER_PARTITION_GROUPS := google_dynamic_partitions` | [`device/google/redbull/BoardConfig-common.mk:490`](../../../../../AOSP/aosp/device/google/redbull/BoardConfig-common.mk#L490) | 分区组名 |
| `include device/google/redbull/BoardConfig-common.mk` | [`device/google/barbet/barbet/BoardConfig.mk:22`](../../../../../AOSP/aosp/device/google/barbet/barbet/BoardConfig.mk#L22) | barbet 复用 redbull 平台配置（注意路径是 `barbet/barbet/`） |
| `PRODUCT_USE_DYNAMIC_PARTITIONS := true` | [`device/google/redbull/device-common.mk:821`](../../../../../AOSP/aosp/device/google/redbull/device-common.mk#L821) | 产品侧开启动态分区 |
| `PRODUCT_BUILD_SUPER_PARTITION := false` | [`device/google/barbet/aosp_barbet.mk:49`](../../../../../AOSP/aosp/device/google/barbet/aosp_barbet.mk#L49) | 本设备不产 super.img 的唯一原因 |
| `PRODUCT_NAME := aosp_barbet` | [`device/google/barbet/aosp_barbet.mk:59`](../../../../../AOSP/aosp/device/google/barbet/aosp_barbet.mk#L59) | lunch 的 product 段 |
| `PRODUCT_DEVICE := barbet` | [`device/google/barbet/aosp_barbet.mk:60`](../../../../../AOSP/aosp/device/google/barbet/aosp_barbet.mk#L60) | 决定 `out/target/product/barbet/` 目录名 |
| `require board=barbet` | [`device/google/barbet/board-info.txt:1`](../../../../../AOSP/aosp/device/google/barbet/board-info.txt#L1) | fastboot 校验设备型号的唯一依据 |
| `export ANDROID_PRODUCT_OUT=$PWD/out/target/product/barbet` | [`installImage.sh:2`](../../../../../AOSP/aosp/installImage.sh#L2) | fastboot 找镜像的根目录 |
| `fastboot flashall -w` | [`installImage.sh:4`](../../../../../AOSP/aosp/installImage.sh#L4) | 烧录 + wipe 的入口 |
| `char* dir = getenv("ANDROID_PRODUCT_OUT")` | [`system/core/fastboot/fastboot.cpp:177`](../../../../../AOSP/aosp/system/core/fastboot/fastboot.cpp#L177) | fastboot 读产物目录；`:187` 未设即 die |
| `static void do_flashall(FlashingPlan* fp)` | [`system/core/fastboot/fastboot.cpp:1958`](../../../../../AOSP/aosp/system/core/fastboot/fastboot.cpp#L1958) | flashall 实现入口，`:1959` 建 LocalImageSource |
| `if (!fp_->source->ReadFile("fastboot-info.txt", &contents))` | [`system/core/fastboot/fastboot.cpp:1899`](../../../../../AOSP/aosp/system/core/fastboot/fastboot.cpp#L1899) | 读 fastboot-info.txt 的位置 |
| `if (!fp_->source->ReadFile("android-info.txt", &contents))` | [`system/core/fastboot/fastboot.cpp:1825`](../../../../../AOSP/aosp/system/core/fastboot/fastboot.cpp#L1825) | flashall 前读 android-info.txt |
| `fp->wants_wipe = true;` | [`system/core/fastboot/fastboot.cpp:2332`](../../../../../AOSP/aosp/system/core/fastboot/fastboot.cpp#L2332) | `-w` 选项的解析点 |
| `std::vector<std::string> partitions = {"userdata", "cache", "metadata"}` | [`system/core/fastboot/fastboot.cpp:2607`](../../../../../AOSP/aosp/system/core/fastboot/fastboot.cpp#L2607) | `-w` 无条件擦除的三个分区 |
| `void UpdateSuperTask::Run()` | [`system/core/fastboot/task.cpp:245`](../../../../../AOSP/aosp/system/core/fastboot/task.cpp#L245) | 用 super_empty.img 重建 super metadata |
