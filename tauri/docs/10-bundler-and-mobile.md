---
doc_id: 10-bundler-mobile
title: 打包器与移动端工程（tauri-bundler / tauri-macos-sign / tauri-cli mobile）
owner: bundler-mobile
status: done
confidence: high
generated_at: 2026-12-14
---

# 打包器与移动端工程（10 · bundler-mobile）

## 一、一句话定位

本文讲清**已编译的二进制如何变成可分发产物**：`tauri_bundler::bundle_project` 按 `PackageType` 分派到各平台
打包模块（Windows 的 msi/NSIS 双路、macOS 的 .app/.dmg + codesign/notarytool、Linux 的 deb/rpm/pacman/AppImage），
以及**移动端工程如何被生成并驱动构建**（`tauri-cli/src/mobile` 把 Rust 库塞进 Gradle / Xcode 工程）。

与 09 的分界：**09 负责让它跑起来，10 负责把它发出去**。移动端这里只讲工程生成与构建编排的骨架，
不逐行铺开 Gradle/Xcode 配置。

> **confidence = high**：本文所有结构体、函数、match 分支与行号均由逐行 `read` 或 `grep -n` 核对。
> 但本机无 `cargo`/`rustc`/`pnpm`，**未编译、未运行**，凡是"运行时行为"的描述都来自源码控制流，
> 不是实测；涉及外部工具（WiX、NSIS、linuxdeploy、codesign、notarytool）的行为只描述**调用方式**，
> 不声称其在目标机上的效果。

---

## 二、主时序图

```mermaid
sequenceDiagram
    autonumber
    participant CLI as tauri build / bundle
    participant IF as AppInterface (rust.rs)
    participant SB as SettingsBuilder
    participant BP as bundle_project (bundle.rs)
    participant PB as patch_binary
    participant PL as 平台模块
    participant UP as updater_bundle
    participant SG as sign_updaters (CLI)

    CLI->>IF: get_bundler_settings()
    IF->>SB: .package_settings/.bundle_settings/.binaries/.target/.package_types
    SB-->>IF: Settings（bundle 段已展开成 BundleSettings）
    CLI->>BP: bundle_project(&settings)
    BP->>BP: settings.package_types() → 按 priority() 排序
    BP->>BP: main_binary 备份到 tempfile
    loop 每个 package_type
        BP->>PB: patch_binary(main_binary, type)
        BP->>PL: match type { 各平台 bundle_project }
        PL-->>BP: bundle_paths
        BP->>BP: 从 tempfile 还原未签名/未 patch 的主二进制
    end
    BP->>UP: updater 启用时打包 .tar.gz / .zip
    UP-->>BP: updater 产物
    BP-->>CLI: Vec<Bundle>
    CLI->>SG: sign_updaters()（minisign 签名 .sig）
```

移动端是**另一条链**：`tauri android/ios init` 用 `include_dir!` 模板生成 `gen/android` / `gen/apple`，
`dev`/`build` 只负责编排（装 rust target、生成 `tauri.properties`/`Info.plist`、调用 cargo-mobile2 的
`apk::build`/`aab::build`/`target.archive`），产物交给 IDE 工具链。

---

## 三、关键数据结构表

| 结构 | 定义位置 | 作用 / 关键字段 |
| --- | --- | --- |
| `Bundle` | [bundle.rs:106](../../../tauri/crates/tauri-bundler/src/bundle.rs#L106) | 一次打包的结果：`package_type` + `bundle_paths` |
| `Settings` | [settings.rs:934](../../../tauri/crates/tauri-bundler/src/bundle/settings.rs#L934) | 打包器唯一入参（1,515 行文件里的主结构），见下表展开 |
| `SettingsBuilder` | [settings.rs:968](../../../tauri/crates/tauri-bundler/src/bundle/settings.rs#L968) | 由 CLI 逐项 set，`build()` 时校验并派生 |
| `PackageType` | [settings.rs:26](../../../tauri/crates/tauri-bundler/src/bundle/settings.rs#L26) | 10 个变体，`#[non_exhaustive]`，是"产物格式"的唯一真源 |
| `BundleSettings` | [settings.rs:772](../../../tauri/crates/tauri-bundler/src/bundle/settings.rs#L772) | `tauri.conf.json > bundle` 段的直接镜像 |
| `UpdaterSettings` | [settings.rs:169](../../../tauri/crates/tauri-bundler/src/bundle/settings.rs#L169) | `v1_compatible` / `pubkey` / `msiexec_args` |
| `BundleType` | [config.rs:134](../../../tauri/crates/tauri-utils/src/config.rs#L134) | 配置侧 8 个格式名，`PackageType` 由它转换而来 |
| `SignTarget` | [sign.rs:14](../../../tauri/crates/tauri-bundler/src/bundle/macos/sign.rs#L14) | `path` + `is_an_executable`，决定是否加 hardened runtime |
| `Bundled` | [mod.rs:21](../../../tauri/crates/tauri-bundler/src/bundle/macos/dmg/mod.rs#L21) | `.dmg` 与顺带产出的 `.app`（`dmg` / `app` 两个 Vec） |
| `Keychain` | [keychain.rs:23](../../../tauri/crates/tauri-macos-sign/src/keychain.rs#L23) | `tauri-macos-sign` 的签名上下文，`Drop` 时删临时钥匙串 |
| `BuiltApplication` | [build.rs:114](../../../tauri/crates/tauri-cli/src/mobile/android/build.rs#L114) | 移动端 build 的返回值：config + interface + OptionsHandle |
| `OptionsHandle` | [mod.rs:480](../../../tauri/crates/tauri-cli/src/mobile/mod.rs#L480) | 持有 options WS 服务器与 JSON 文件，drop 时清理 |
| `ProjectConfig` | [mod.rs:554-558](../../../tauri/crates/tauri-cli/src/mobile/ios/mod.rs#L554-L558) | 从环境变量解出的签名身份 / team / profile uuid |

`Settings` 的字段里，**来自 `tauri.conf.json > bundle` 段**的是（逐字段核对 `tauri_config_to_bundle_settings`）：

| `Settings` 字段 | 来源 | 锚点 |
| --- | --- | --- |
| `bundle_settings.identifier` | `tauri.conf.json > identifier`（不是 bundle 段） | [rust.rs:1545-1546](../../../tauri/crates/tauri-cli/src/interface/rust.rs#L1545-L1546) |
| `bundle_settings.publisher/homepage/icon/resources/copyright/license/license_file` | `bundle > *` | [rust.rs:1547-1559](../../../tauri/crates/tauri-cli/src/interface/rust.rs#L1547-L1559) |
| `bundle_settings.deb/appimage/rpm/pacman` | `bundle > linux > {deb,appimage,rpm,pacman}` | [rust.rs:1564-1629](../../../tauri/crates/tauri-cli/src/interface/rust.rs#L1564-L1629) |
| `bundle_settings.dmg` | `bundle > macOS > dmg` | [rust.rs:1630-1652](../../../tauri/crates/tauri-cli/src/interface/rust.rs#L1630-L1652) |
| `bundle_settings.macos`（含 `signing_identity`/`entitlements`/`hardened_runtime`） | `bundle > macOS` + `APPLE_*` 环境变量 | [rust.rs:1656-1686](../../../tauri/crates/tauri-cli/src/interface/rust.rs#L1656-L1686) |
| `bundle_settings.windows`（含 `wix`/`nsis`/`webview_install_mode`） | `bundle > windows` | [rust.rs:1687-1700](../../../tauri/crates/tauri-cli/src/interface/rust.rs#L1687-L1700) |
| `package_types` | CLI `--bundles` 或 `bundle > targets` | [bundle.rs:185-196](../../../tauri/crates/tauri-cli/src/bundle.rs#L185-L196) |
| `target` / `target_platform` | 三元组，`TargetPlatform::from_triple` | [settings.rs:1097-1103](../../../tauri/crates/tauri-bundler/src/bundle/settings.rs#L1097-L1103) |
| `no_sign` / `binary_patching` | CLI `--no-sign` / `--no-binary-patching` | [settings.rs:991-998](../../../tauri/crates/tauri-bundler/src/bundle/settings.rs#L991-L998) |

反过来，`icon_files`（`Settings::icon_files`，[settings.rs:1309](../../../tauri/crates/tauri-bundler/src/bundle/settings.rs#L1309)）
是 `bundle.icon` 过滤掉 `.icon` 后缀后的派生副本，`build()` 里生成。

---

## 四、逐步走查

### 1. CLI 把 Config 折叠成 Settings

`tauri build` 在 `bundle.active` 或显式 `--bundles` 时才进入打包（[build.rs:132-141](../../../tauri/crates/tauri-cli/src/build.rs#L132-L141)），
然后 `bundle::bundle` 先算 `package_types`（[bundle.rs:173-196](../../../tauri/crates/tauri-cli/src/bundle.rs#L173-L196)），
再调 `get_bundler_settings`。`SettingsBuilder` 在此被逐项填满
（[mod.rs:71-88](../../../tauri/crates/tauri-cli/src/interface/mod.rs#L71-L88)），
`build()` 里做三件事：三元组 → `TargetPlatform`、`icon` 过滤出 `icon_files`、`external_bin` 展开成真实路径
（[settings.rs:1097-1139](../../../tauri/crates/tauri-bundler/src/bundle/settings.rs#L1097-L1139)）。

Linux 的依赖列表在这一步被**注入**：`libwebkit2gtk-4.1-0`、`libgtk-3-0`、以及 tray-icon 启用时的
appindicator 包，同时把 AppImage 的 `files` 里补上 appindicator `.so`
（[rust.rs:1389-1456](../../../tauri/crates/tauri-cli/src/interface/rust.rs#L1389-L1456)）。也就是说
**deb 的 Depends 不是用户写的，是 CLI 按启用的 feature 算出来的**。

### 2. `bundle_project` 的入口顺序

`bundle_project` 的第一步不是分派，而是四件准备工作
（[bundle.rs:115-135](../../../tauri/crates/tauri-bundler/src/bundle.rs#L115-L135)）：

1. `settings.package_types()?`，为空直接 `Ok(Vec::new())` **静默返回**；
2. `sort_by_key(|a| a.priority())` —— 用优先级保证"依赖者在被依赖者之后"；
3. `target_os != TargetPlatform::current()` 时打一条 cross-compile 警告；
4. `sign_binaries_if_needed` 先签 Windows 的 sidecar 与附加二进制（主二进制留到 patch 之后再签）。

紧接主二进制被完整备份到 `tempfile`（[bundle.rs:144-149](../../../tauri/crates/tauri-bundler/src/bundle.rs#L144-L149)），
这是整个循环的"还原点"。

### 3. 分派：那一个决定产物格式的 match

对每个 `package_type`，循环做「patch → 签名 → 分派 → 还原」
（[bundle.rs:152-225](../../../tauri/crates/tauri-bundler/src/bundle.rs#L152-L225)）。
**决定安装包格式的就是下面这个 match**（[bundle.rs:176-211](../../../tauri/crates/tauri-bundler/src/bundle.rs#L176-L211)）：

| `PackageType` | 调用 | cfg 门 |
| --- | --- | --- |
| `MacOsBundle` | `macos::app::bundle_project` | `#[cfg(target_os = "macos")]` |
| `IosBundle` | `macos::ios::bundle_project` | `#[cfg(target_os = "macos")]` |
| `Dmg` | `macos::dmg::bundle_project(settings, &bundles)` | `#[cfg(target_os = "macos")]` |
| `WindowsMsi` | `windows::msi::bundle_project(settings, false)` | `#[cfg(target_os = "windows")]` |
| `Nsis` | `windows::nsis::bundle_project(settings, false)` | **无门**（全平台可编译） |
| `Deb` / `Rpm` / `AppImage` / `Pacman` | `linux::{debian,rpm,appimage,pacman}::bundle_project` | `#[cfg(target_os = "linux")]` |
| 其它 | `log::warn!("ignoring {}")` + `continue` | 兜底 |

所以对"同一个 `tauri.conf.json`，三个桌面平台各产出什么"的回答是：

- **Windows**：`.msi`（WiX 3.14，`bundle/msi`）+ `.exe`（NSIS，`bundle/nsis`），两者由
  [settings.rs:1267](../../../tauri/crates/tauri-bundler/src/bundle/settings.rs#L1267) 的 `vec![WindowsMsi, Nsis]` 一起给出。
- **macOS**：`.app` + `.dmg`，见 [settings.rs:1259](../../../tauri/crates/tauri-bundler/src/bundle/settings.rs#L1259)。
- **Linux**：`.deb` + `.rpm` + `.AppImage` + pacman 的 `PKGBUILD`/`.tar.gz`，见
  [settings.rs:1261-1266](../../../tauri/crates/tauri-bundler/src/bundle/settings.rs#L1261-L1266)。

**加一个新格式要动几个文件**（以 `Dmg` 的完整足迹反推，实测 grep 得到）：
`tauri-utils/src/config.rs`（`BundleType` 枚举 + `all()` + `Display` + `Deserialize` 四处）、
`tauri-bundler/src/bundle/settings.rs`（`PackageType`、`From<BundleType>`、`from_short_name`、
`short_name`、`priority`、`ALL_PACKAGE_TYPES`、`package_types()` 的平台列表，共 7 处）、
`tauri-bundler/src/bundle.rs`（分派 match + `patch_binary` 的 match）、
`tauri-bundler/src/bundle/<平台>/` 新模块、以及 `tauri-utils/src/platform.rs` 的 `bundle_type()` 反查。
**最少 5 个文件、10+ 处 match**。危险之处见第六节「坑 2」。

### 4. 二进制 patch：把"我是什么包"写进二进制

每个 package type 打包前，`patch_binary` 在二进制里找占位串 `__TAURI_BUNDLE_TYPE_VAR_UNK`
（[bundle.rs:42-102](../../../tauri/crates/tauri-bundler/src/bundle.rs#L42-L102)），原地覆盖成
`__TAURI_BUNDLE_TYPE_VAR_DEB`/`_RPM`/`_APP`/`_PAC`/`_NSS`/`_MSI` 之一。运行期由
`tauri_utils::platform::bundle_type()` 读回（[platform.rs:411-429](../../../tauri/crates/tauri-utils/src/platform.rs#L411-L429)），
updater 插件据此判断该用哪种安装方式。

三个平台各有一份 `let bundle_type = match package_type`（[bundle.rs:46](../../../tauri/crates/tauri-bundler/src/bundle.rs#L46)、
[bundle.rs:61](../../../tauri/crates/tauri-bundler/src/bundle.rs#L61)、[bundle.rs:72](../../../tauri/crates/tauri-bundler/src/bundle.rs#L72)）：
Linux 侧额外接受 `Nsis`，Windows 侧只接受 `Nsis`/`WindowsMsi`，macOS 侧对 `MacOsBundle`/`Dmg`
**直接 `return Ok(())` 跳过 patch**（[bundle.rs:72-78](../../../tauri/crates/tauri-bundler/src/bundle.rs#L72-L78)）。

### 5. Windows：为什么必须有两套安装器

- **MSI / WiX**：`windows/msi/mod.rs` 自带 WiX 3.14 二进制下载与哈希校验
  （[mod.rs:38-54](../../../tauri/crates/tauri-bundler/src/bundle/windows/msi/mod.rs#L38-L54)），
  生成 `.wxs` 后跑 `candle.exe`（[mod.rs:375-427](../../../tauri/crates/tauri-bundler/src/bundle/windows/msi/mod.rs#L375-L427)）
  再跑 `light.exe`（[mod.rs:430-452](../../../tauri/crates/tauri-bundler/src/bundle/windows/msi/mod.rs#L430-L452)）。
  它会 `env_clear()` 再只放行 `SYSTEMROOT`/`TMP`/`TEMP`/`TAURI*`，模仿 Windows Installer 的自定义动作环境。
  `UpgradeCode` 默认由 `<productName>.exe.app.x64` 走 UUID v5 生成（[mod.rs:620-631](../../../tauri/crates/tauri-bundler/src/bundle/windows/msi/mod.rs#L620-L631)），
  配置里能覆盖，[settings.rs:520-534](../../../tauri/crates/tauri-bundler/src/bundle/settings.rs#L520-L534) 明确写了"必须跨版本保持不变"。
- **NSIS**：`windows/nsis/mod.rs` 用 `makensis` 编译 handlebars 渲染的 `installer.nsi`
  （[mod.rs:743-758](../../../tauri/crates/tauri-bundler/src/bundle/windows/nsis/mod.rs#L743-L758)），
  另有若干非模板的 `.nsh` include（`includes/` 目录，`Console`/`FileAssociation`/`webview2` 等）。
  工具链 `NsisToolchain`（[mod.rs:38](../../../tauri/crates/tauri-bundler/src/bundle/windows/nsis/mod.rs#L38)）
  先 `detect()` 找 `makensis`，Windows 上找不到才下载；非 Windows 上 `makeNSIS` 靠系统/Homebrew 提供。

两套并存的原因在代码里能直接读出来：**它们服务两种不同的分发渠道**。MSI 走 Windows Installer
（企业 GPO / Intune / `.msi` 属性表 / 升级码语义），NSIS 走"从官网下载一个 exe 双击"
（安装模式可切 `CurrentUser`/`PerMachine`、可嵌 WebView2 bootstrapper/offline installer、
`allow_downgrades` 在两种模式下的行为还不一样）。谁也不能替代谁，所以默认两个都产。

### 6. macOS：`.app` → 签名 → 公证 → `.dmg`

`macos/app.rs` 组装 `Contents/{MacOS,Resources,Frameworks,...}`
（嵌套代码目录白名单见 [app.rs:44-51](../../../tauri/crates/tauri-bundler/src/bundle/macos/app.rs#L44-L51)），
生成 `Info.plist`（[app.rs:85-91](../../../tauri/crates/tauri-bundler/src/bundle/macos/app.rs#L85-L91)）、
icns 与 `Assets.car`（`icon.rs` 的 `create_icns_file` / `create_assets_car_file`，
[icon.rs:22](../../../tauri/crates/tauri-bundler/src/bundle/macos/icon.rs#L22) 与
[icon.rs:126](../../../tauri/crates/tauri-bundler/src/bundle/macos/icon.rs#L126)），
拷 frameworks、资源、sidecar。

签名顺序是 **inside-out**：先 frameworks 与 sidecar，最后 `.app` 本体
（[app.rs:115-151](../../../tauri/crates/tauri-bundler/src/bundle/macos/app.rs#L115-L151)）；
签之前先 `xattr -crs` 清扩展属性。签完立刻尝试公证，`MissingTeamId` 会被当作硬错误抛出，
其余缺凭据的情况只 warn 跳过。

`.dmg` 自身不重新造 `.app`：若 `bundles` 里已有 `MacOsBundle` 就复用，否则自己调
`app::bundle_project`（[mod.rs:41-46](../../../tauri/crates/tauri-bundler/src/bundle/macos/dmg/mod.rs#L41-L46)），
然后落一个内嵌的 `bundle_dmg.sh` 并执行（[mod.rs:87](../../../tauri/crates/tauri-bundler/src/bundle/macos/dmg/mod.rs#L87)、
[mod.rs:193](../../../tauri/crates/tauri-bundler/src/bundle/macos/dmg/mod.rs#L193)）。
这个脚本会通过 `osascript` 驱动 Finder 摆图标位置，所以 CI 里要 `--skip-jenkins`，
被拒绝时报 `-1743`（errAEEventNotPermitted），代码专门给了提示文案。

### 7. `tauri-macos-sign` 的职责边界

这个 crate **只做"调苹果的命令行工具"这一件事**，不含任何 Tauri 概念：

- `Keychain::sign` 拼 `codesign --force -s <identity> [--options runtime] [--keychain p] [--entitlements p] <path>`
  （[keychain.rs:191-233](../../../tauri/crates/tauri-macos-sign/src/keychain.rs#L191-L233)）；
- `notarize` / `notarize_without_stapling` → `notarize_inner`：先用 `ditto -c -k --keepParent --sequesterRsrc`
  打 zip、对 zip 签名、再 `xcrun notarytool submit --output-format json [--wait]`，
  成功且 `wait` 时 `xcrun stapler staple`
  （[lib.rs:122-251](../../../tauri/crates/tauri-macos-sign/src/lib.rs#L122-L251)、
  [lib.rs:253-273](../../../tauri/crates/tauri-macos-sign/src/lib.rs#L253-L273)）；
- 凭据结构 `AppleNotarizationCredentials` 分 `AppleId` 与 `ApiKey` 两支，由 `NotarytoolCmdExt::notarytool_args`
  翻译成命令行参数（[lib.rs:275-333](../../../tauri/crates/tauri-macos-sign/src/lib.rs#L275-L333)）。

**边界**：`tauri-macos-sign` 不知道 `.app` 目录结构、不知道 entitlements 从哪来、不知道 hardened runtime
该开给谁。这些都在 `tauri-bundler` 侧：`macos/sign.rs::keychain()` 从 `APPLE_CERTIFICATE` +
`APPLE_CERTIFICATE_PASSWORD` 建临时钥匙串（否则退化到默认钥匙串里的 identity），
`notarize_auth()` 把 `APPLE_ID`/`APPLE_PASSWORD`/`APPLE_TEAM_ID` 或
`APPLE_API_KEY`/`APPLE_API_ISSUER`/`APPLE_API_KEY_PATH` 映射成凭据
（[sign.rs:19-44](../../../tauri/crates/tauri-bundler/src/bundle/macos/sign.rs#L19-L44)、
[sign.rs:96-160](../../../tauri/crates/tauri-bundler/src/bundle/macos/sign.rs#L96-L160)）。

### 8. Linux：四种格式与 linuxdeploy

- **deb**：`debian.rs` 自己拼 Debian 三段式（`debian-binary` + control.tar + data.tar），
  `tar_and_compress_dir` 按配置选 xz/zstd/bzip2/gzip（[debian.rs:403-452](../../../tauri/crates/tauri-bundler/src/bundle/linux/debian.rs#L403-L452)），
  再用 `ar` 归档（[debian.rs:456-463](../../../tauri/crates/tauri-bundler/src/bundle/linux/debian.rs#L456-L463)）。
  **不需要 `dpkg-deb`**，是纯 Rust 拼的。
- **rpm**：用 `rpm` crate 直接写包，`PackageBuilder` + 压缩算法映射
  （[rpm.rs:107-123](../../../tauri/crates/tauri-bundler/src/bundle/linux/rpm.rs#L107-L123)），**不需要 `rpmbuild`**。
- **pacman**：产出的是 **`.tar.gz` + `PKGBUILD` + `.SRCINFO`**，不是安装包——真正常装在用户机上由
  `makepkg` 完成（[pacman.rs:23-26](../../../tauri/crates/tauri-bundler/src/bundle/linux/pacman.rs#L23-L26)、
  [pacman.rs:105-110](../../../tauri/crates/tauri-bundler/src/bundle/linux/pacman.rs#L105-L110)）。
- **AppImage**：复用 `debian::generate_data` 造 `AppDir` 骨架
  （[linuxdeploy.rs:82-89](../../../tauri/crates/tauri-bundler/src/bundle/linux/appimage/linuxdeploy.rs#L82-L89)），
  再调 **linuxdeploy**。

AppImage 对 linuxdeploy 的依赖方式很特别（第八节会再提）：

1. linuxdeploy 本体就是一个 **AppImage**，下载到 tools 缓存后以 `--appimage-extract-and-run` 运行
   （[linuxdeploy.rs:192-209](../../../tauri/crates/tauri-bundler/src/bundle/linux/appimage/linuxdeploy.rs#L192-L209)）；
2. 两个插件（gtk、gstreamer）是 `include_bytes!` 内嵌的 shell 脚本，运行时写到 linuxdeploy 旁边
   （[linuxdeploy.rs:264-276](../../../tauri/crates/tauri-bundler/src/bundle/linux/appimage/linuxdeploy.rs#L264-L276)）；
3. 为了不被 AppImage 集成工具误识别，还会用 `dd` 把中间态 linuxdeploy 的 magic 字节抹掉
   （[linuxdeploy.rs:308-317](../../../tauri/crates/tauri-bundler/src/bundle/linux/appimage/linuxdeploy.rs#L308-L317)）；
4. 调用的命令是 `--appdir ... --plugin gtk [--plugin gstreamer] --output appimage`
   （[linuxdeploy.rs:197-209](../../../tauri/crates/tauri-bundler/src/bundle/linux/appimage/linuxdeploy.rs#L197-L209)）。

### 9. 共用部分：category / updater / 图标

- **`bundle/category.rs`**：`AppCategory` 是**一套枚举、两张映射表**。
  `freedesktop_categories()` 给 Linux 的 `.desktop` 用（[category.rs:149-192](../../../tauri/crates/tauri-bundler/src/bundle/category.rs#L149-L192)），
  `macos_application_category_type()` 给 `Info.plist` 的 `LSApplicationCategoryType` 用
  （[category.rs:194-239](../../../tauri/crates/tauri-bundler/src/bundle/category.rs#L194-L239)）。
  配置里写错时会用 `strsim::jaro_winkler` 做**模糊匹配**，阈值 0.8，并回传"你是不是想写 X"
  （`FromStr` 见 [category.rs:63-95](../../../tauri/crates/tauri-bundler/src/bundle/category.rs#L63-L95)）。
- **`bundle/updater_bundle.rs`**：只负责**打包**成 `.tar.gz`（macOS/Linux）或 `.zip`（Windows），
  **完全不管签名**（[updater_bundle.rs:29-46](../../../tauri/crates/tauri-bundler/src/bundle/updater_bundle.rs#L29-L46)）。
  签名在 CLI 侧：`sign_updaters` 用 minisign（`updater_signature::sign_file`）对产物写 `.sig`
  （[bundle.rs:237-325](../../../tauri/crates/tauri-cli/src/bundle.rs#L237-L325)），
  并把 `version` 塞进 trusted comment 以绑定版本（[updater_signature.rs:127-182](../../../tauri/crates/tauri-cli/src/helpers/updater_signature.rs#L127-L182)）。
- **图标**：macOS 造 `.icns` + `Assets.car`（必要时调 `actool`，[icon.rs:268](../../../tauri/crates/tauri-bundler/src/bundle/macos/icon.rs#L268)）；
  Linux 由 `freedesktop::copy_icon_files` 按尺寸铺开（[mod.rs:86-95](../../../tauri/crates/tauri-bundler/src/bundle/linux/freedesktop/mod.rs#L86-L95)）；
  Windows 从 `icon_files` 里挑 `.ico`，找不到报错
  （[mod.rs:665-678](../../../tauri/crates/tauri-bundler/src/bundle/windows/msi/mod.rs#L665-L678)）。
  `.desktop` 的 `Exec` 字段还会按是否有 deep link / 文件关联自动选 `%U` / `%F`
  （[mod.rs:158-169](../../../tauri/crates/tauri-bundler/src/bundle/linux/freedesktop/mod.rs#L158-L169)）。

### 10. 移动端：一条完全独立的链

`crates/tauri-cli/src/mobile/` 共 7,730 行。顶层 `mod.rs`（1,009 行）只放三样公共物：
`Target` 枚举、`CliOptions`、以及 **options 服务器**。

**对称**：两端都有 `Init / Dev / Build / Run` 四个子命令 + 一个 `hide(true)` 的 IDE 脚本子命令
（Android 见 [mod.rs:100-107](../../../tauri/crates/tauri-cli/src/mobile/android/mod.rs#L100-L107)，
iOS 见 [mod.rs:94-101](../../../tauri/crates/tauri-cli/src/mobile/ios/mod.rs#L94-L101)）；
两端都有 `project.rs` 用 `include_dir!` 把模板编进二进制
（[project.rs:33](../../../tauri/crates/tauri-cli/src/mobile/android/project.rs#L33)、
[project.rs:29](../../../tauri/crates/tauri-cli/src/mobile/ios/project.rs#L29)）；
两端都有 `build.rs`/`dev.rs` 双轨，且都调 `ensure_init` 检查工程是否过期。

**关键公共机制**：IDE 里点"Run"时，CLI 进程和 Gradle/Xcode 是**两个进程**，但必须拿到同一份
`CliOptions`（features、args、config、target device）。做法是 `write_options`
（[mod.rs:498-551](../../../tauri/crates/tauri-cli/src/mobile/mod.rs#L498-L551)）起一个
`127.0.0.1:0` 的 WebSocket 服务器、随机 token，把 `{addr, token}` 写到工程里的 JSON 文件；
IDE 脚本再 `fetch_options`（[mod.rs:554-589](../../../tauri/crates/tauri-cli/src/mobile/mod.rs#L554-L589)）读文件、连回去取。
这就是"the `tauri android dev` or `tauri android build` command must be running while ... builds the app"
这条报错的来源。

**不对称（都能在源码里指出来）**：

| 维度 | Android | iOS |
| --- | --- | --- |
| 编译门 | 无（`pub mod android;`） | `#[cfg(target_os = "macos")]`，非 macOS 主机上整个模块不存在（[mod.rs:52-54](../../../tauri/crates/tauri-cli/src/mobile/mod.rs#L52-L54)） |
| 产物 | `apk::build` + `aab::build`，默认两个都做（[build.rs:254-258](../../../tauri/crates/tauri-cli/src/mobile/android/build.rs#L254-L258)） | `target.archive` → `.xcarchive` → 导出或不签名时自造 `.ipa`（[build.rs:489-546](../../../tauri/crates/tauri-cli/src/mobile/ios/build.rs#L489-L546)） |
| 工程改写 | 改 `build.gradle` **文本**：括号配对找 `debug {}` 块插 `applicationIdSuffix`（[mod.rs:239-270](../../../tauri/crates/tauri-cli/src/mobile/android/mod.rs#L239-L270)） | 改 `project.pbxproj` **结构**：`set_build_settings` 设 `CODE_SIGN_STYLE`/`DEVELOPMENT_TEAM`/`PRODUCT_BUNDLE_IDENTIFIER` 等（[mod.rs:580-695](../../../tauri/crates/tauri-cli/src/mobile/ios/mod.rs#L580-L695)） |
| 注入配置 | 写 `app/tauri.properties`（版本号、自增 versionCode）+ 把 `tauri.conf.json` 与资源拷进 assets（[mod.rs:1134-1145](../../../tauri/crates/tauri-cli/src/mobile/android/mod.rs#L1134-L1145)、[mod.rs:1187-1200](../../../tauri/crates/tauri-cli/src/mobile/android/mod.rs#L1187-L1200)） | 合并 `Info.plist`（工程内 + `src-tauri/Info.plist` + `Info.ios.plist` + 配置里的 `infoPlist` + 文件关联）+ 同步 `ExportOptions.plist`（[build.rs:238-270](../../../tauri/crates/tauri-cli/src/mobile/ios/build.rs#L238-L270)） |
| 环境准备 | 自带 SDK/NDK/JDK 引导：`ensure_java`/`ensure_sdk`/`ensure_ndk`（[mod.rs:621-849](../../../tauri/crates/tauri-cli/src/mobile/android/mod.rs#L621-L849)） | 只检查 Xcode SDK 与 runtime（[mod.rs:418-424](../../../tauri/crates/tauri-cli/src/mobile/ios/mod.rs#L418-L424)） |
| IDE 脚本入参 | `--targets` + `--release`（[android_studio_script.rs:23-38](../../../tauri/crates/tauri-cli/src/mobile/android/android_studio_script.rs#L23-L38)），另做 adb 端口反/正向 | 把 Xcode 的 `PLATFORM_DISPLAY_NAME`/`SDKROOT`/`ARCHS`/`CONFIGURATION` 全当 CLI 参数传进来（[xcode_script.rs:27-54](../../../tauri/crates/tauri-cli/src/mobile/ios/xcode_script.rs#L27-L54)） |

两端 `dev` 还共享一段逻辑：物理设备（或 `--host`，或 `devUrl` 绑 `0.0.0.0`）时切到局域网 IP
（[dev.rs:244-263](../../../tauri/crates/tauri-cli/src/mobile/android/dev.rs#L244-L263)、
[dev.rs:297-316](../../../tauri/crates/tauri-cli/src/mobile/ios/dev.rs#L297-L316)）。
Android 比 iOS 多一步"先 build 一次以初始化插件"（[build.rs:213-216](../../../tauri/crates/tauri-cli/src/mobile/android/build.rs#L213-L216)）。

### 11. 三套模板的用途区别

| 模板目录 | 谁用 | 内容 |
| --- | --- | --- |
| `templates/app` | `tauri init` 新建应用 | `src-tauri/{Cargo.crate-manifest, tauri.conf.json, build.rs, capabilities, icons, src}`（[init.rs:29](../../../tauri/crates/tauri-cli/src/init.rs#L29)） |
| `templates/plugin` | `tauri plugin init` 新建插件 | 插件 crate 骨架，含 `src/{lib,desktop,mobile,commands,error,models}.rs` 与 `android/`、`ios-spm/`、`ios-xcode/` 多平台子目录（[init.rs:24](../../../tauri/crates/tauri-cli/src/plugin/init.rs#L24)） |
| `templates/mobile/{android,ios}` | `tauri android/ios init` 生成 IDE 工程 | `gen/android`（Gradle + `buildSrc` Kotlin 插件 + `MainActivity.kt`）、`gen/apple`（`project.yml`、`Podfile`、`{{app.name}}.xcodeproj`、`Sources/{{app.name}}`、`ExportOptions.plist`） |

区别在**生命周期**：`app`/`plugin` 模板只渲染一次、之后归用户所有；
`mobile` 模板生成的是"可重新生成"的目录，`identifier`/产品名一变，`ensure_init` 就直接报
"project directory is outdated ... delete and `tauri android init` again"
（[mod.rs:659-773](../../../tauri/crates/tauri-cli/src/mobile/mod.rs#L659-L773)）。
iOS 目标目录是 `gen/apple`（[init.rs:117](../../../tauri/crates/tauri-cli/src/mobile/init.rs#L117)），
Android 是 `gen/android`（报错文案里明确写了）。

---

## 五、handoff

- **与 02 共享同一份 `Config`**：`bundle > *` 段的真源是 `tauri_utils::config::BundleConfig`
  （[config.rs:1877](../../../tauri/crates/tauri-utils/src/config.rs#L1877)），02 讲的是它如何在编译期被
  `tauri-codegen` 烧进二进制；10 讲的是同一个结构如何被 `tauri_config_to_bundle_settings`
  （[rust.rs:1357-1722](../../../tauri/crates/tauri-cli/src/interface/rust.rs#L1357-L1722)）展开成
  `tauri_bundler::Settings`。字段名两处必须一致，改字段要同时改两边。
- **与 09 的分界**：09 结束于"二进制可执行"。10 从 `settings.main_binary()` 开始，前提是二进制已构建完成。
- **给 updater 相关章节**：`UpdaterSettings.pubkey` 在这里被读（[settings.rs:1492-1494](../../../tauri/crates/tauri-bundler/src/bundle/settings.rs#L1492-L1494)），
  `v1_compatible` 的判定逻辑在 [bundle.rs:227-273](../../../tauri/crates/tauri-bundler/src/bundle.rs#L227-L273)，
  与 updater 插件的运行时校验是跨 crate 的契约。
- **给插件章节（07）**：移动端插件通过 `Cargo.toml` 的 metadata 把 Android/iOS 依赖、framework、
  pods、build script 传给 `project.rs::generate`（[project.rs:91-115](../../../tauri/crates/tauri-cli/src/mobile/android/project.rs#L91-L115)），
  这条 metadata 链由 07 的插件 manifest 定义。
- **未确认**：`IosBundle` 在 CLI 中未见任何调用点（`grep IosBundle` 在 `tauri-cli` 下无命中），
  `macos/ios.rs` 自己也 warn "iOS bundle support is still experimental"
  （[ios.rs:34-35](../../../tauri/crates/tauri-bundler/src/bundle/macos/ios.rs#L34-L35)）。真实 iOS 产物走的是
  `tauri ios build` 的 xcarchive/IPA 路径，而不是这个 match 分支。两条路径的关系**未确认**。

---

## 六、读源码时的坑

### 坑 1：交叉编译不是"支持得不好"，是**结构上不可能**

`bundle_project` 只会在 `target_os != current()` 时打一条 warn
（[bundle.rs:125-129](../../../tauri/crates/tauri-bundler/src/bundle.rs#L125-L129)），看起来像"能跑但别指望"。
但真正的门槛在模块上：`mod linux` 与 `mod macos` 本身就是 `#[cfg(target_os = ...)]`
（[bundle.rs:8-11](../../../tauri/crates/tauri-bundler/src/bundle.rs#L8-L11)），
`windows::msi` 也是 `#[cfg(target_os = "windows")]`（[mod.rs:6-7](../../../tauri/crates/tauri-bundler/src/bundle/windows/mod.rs#L6-L7)）。
所以 Linux 主机交叉编 Windows 时，请求的 `[msi, nsis]` 里 msi 的分支**不存在**，会掉进
`_ => warn "ignoring msi"`；唯一能跨的是 NSIS（它没有 cfg 门，注释直言 "can be built in linux+macOS
using cargo-xwin"，[bundle.rs:196-197](../../../tauri/crates/tauri-bundler/src/bundle.rs#L196-L197)）。
反过来 Windows 主机交叉编 Linux，deb/rpm/appimage/pacman **四条分支全部不存在**，
最终 `bundles` 为空——而 `bundle_project` 对空结果是 `Ok`，**不报错**。

### 坑 2：给 `PackageType` 加一个变体，编译器只会帮你抓 2 处

`PackageType` 是 `#[non_exhaustive]`（[settings.rs:24-26](../../../tauri/crates/tauri-bundler/src/bundle/settings.rs#L24-L26)），
但 crate 内部对它的 match 仍需穷尽。逐个数一遍：`short_name`（[settings.rs:86-99](../../../tauri/crates/tauri-bundler/src/bundle/settings.rs#L86-L99)）
和 `priority`（[settings.rs:112-125](../../../tauri/crates/tauri-bundler/src/bundle/settings.rs#L112-L125)）
没有通配分支，**加变体会编译失败**——这是唯一的保护。

其余全是静默路径：分派 match 有 `_ => warn + continue`（[bundle.rs:207-210](../../../tauri/crates/tauri-bundler/src/bundle.rs#L207-L210)）；
`patch_binary` 三份 match 都有 `_ => return Err(InvalidPackageType)`，但错误只被 `log::warn!` 吞掉
（[bundle.rs:158-163](../../../tauri/crates/tauri-bundler/src/bundle.rs#L158-L163)）；
`package_types()` 的平台列表（[settings.rs:1258-1273](../../../tauri/crates/tauri-bundler/src/bundle/settings.rs#L1258-L1273)）
不含新类型 → 用户显式 `--bundles newfmt` 会被**过滤成空 Vec**，`bundle_project` 在第 117 行直接
`Ok(Vec::new())` 返回，一条日志都没有。真正的报错只有 JSON 反序列化那一层
（`unknown bundle target`，[config.rs:212](../../../tauri/crates/tauri-utils/src/config.rs#L212)）。

### 坑 3：`--bundles` 在非 Windows 上"接受"nsis，但帮助里看不见它

`BundleFormat::to_possible_value` 里 `let hide = (!cfg!(windows) && self.0 == PackageType::Nsis) || ...`
（[bundle.rs:46](../../../tauri/crates/tauri-cli/src/bundle.rs#L46)）——是 `.hide(hide)` 而不是"不支持"。
所以 Linux 上 `--bundles nsis` 能跑通，`--help` 里却看不到这个值。
更细的一层：`patch_binary` 在 **Linux** 的 match 里也接受 `Nsis`（换成 `_NSS`），
在 **macOS** 的 match 里也接受 `Nsis`，但 `MacOsBundle`/`Dmg` 直接 `return Ok(())` 跳过
（[bundle.rs:71-85](../../../tauri/crates/tauri-bundler/src/bundle.rs#L71-L85)）。
macOS 的 `.app` 因此**永远带着 `UNK` 占位串**，靠 `bundle_type()` 里
`if cfg!(target_os = "macos") { Some(BundleType::App) }` 兜底
（[platform.rs:420-428](../../../tauri/crates/tauri-utils/src/platform.rs#L420-L428)）——
即"macOS 的包类型是猜出来的，不是写进去的"。

### 坑 4：主二进制在打包结束后被还原成未 patch 状态

循环末尾无条件把备份拷回主二进制（[bundle.rs:218-224](../../../tauri/crates/tauri-bundler/src/bundle.rs#L218-L224)），
注释还留了 `TODO: change this to work on a copy while preserving the main binary unchanged`。
所以 `tauri build` 结束后，`target/<profile>/<app>` 里的那个文件**不是**最终被装进安装包的字节序列
（它既没 patch、Windows 上也没签名）。想验证"用户实际拿到的二进制里 bundle type 是什么"，
必须从安装包里取，不能看 target 目录。代价是每个 package type 都要重新 patch 一次 + 重新签名一次。

### 坑 5：Linux 打包必须在目标发行版上做，原因写在脚本里

deb 和 rpm 都是纯 Rust 拼出来的（不需要 `dpkg-deb`/`rpmbuild`），所以"格式"本身可移植。
但**内容**不可移植：AppImage 的 `AppDir` 是从 debian 的 data 目录长出来的，而 linuxdeploy 采集的是
**构建机上的**动态库；`search_dirs` 还是硬编码的 multiarch 路径
（[linuxdeploy.rs:141-152](../../../tauri/crates/tauri-bundler/src/bundle/linux/appimage/linuxdeploy.rs#L141-L152)），
webkit2gtk 的进程文件也按 `/usr/lib/<multiarch>/webkit2gtk-4.1/` 找。
更直接的是 linuxdeploy 的 gtk 插件脚本里调 `dpkg-architecture -qDEB_HOST_MULTIARCH`，
找不到 `dpkg-dev` 就直接报错退出（`linuxdeploy-plugin-gtk.sh` 内嵌脚本，见
[linuxdeploy.rs:264-276](../../../tauri/crates/tauri-bundler/src/bundle/linux/appimage/linuxdeploy.rs#L264-L276) 的注册处）。
所以官方口径"在最低支持的发行版上构建"不是保守建议，是这些路径假设的必然结果。
（本仓库未编译，具体 glibc 下限**未确认**。）

### 坑 6：`.dmg` 会偷偷把 `.app` 加进结果列表，再被删掉

`Dmg` 分支打包完会 `bundles.push(Bundle { package_type: MacOsBundle, .. })`
（[bundle.rs:183-192](../../../tauri/crates/tauri-bundler/src/bundle.rs#L183-L192)），
目的是让后面的 `updater_bundle` 能拿到 `.app` 去打 `.tar.gz`。但如果用户只要 dmg，
循环之后有一段 `#[cfg(target_os = "macos")]` 的清理逻辑把那个 `.app` **从磁盘删掉**
（[bundle.rs:275-300](../../../tauri/crates/tauri-bundler/src/bundle.rs#L275-L300)）。
也就是说"结果列表里出现过一个东西"和"它最后还在"是两件事，调试时容易看错。
