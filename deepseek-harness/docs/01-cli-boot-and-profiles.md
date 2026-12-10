---
doc_id: FLOW-01
title: CLI 启动与 profile 装配
owner: flow-boot
status: done
confidence: high
source_root: /home/edwin/SourceCode/deepseek-harness
source_rev: da0d984253
scope_in: ["apps/cli 命令分发", "args 解析", "profile 装配与 patch 层叠", "boot() 挂载 Loader", "五套 profile 差异", "~/.dsh 结构"]
scope_out: ["插件内部行为(FLOW-02)", "各能力实现(FLOW-05~09)", "Electron 外壳(FLOW-12)"]
entry_anchor: "`runCli` @ apps/cli/src/bin.ts:26"
exit_anchor: "`boot` @ packages/boot/app-boot/src/index.ts:1353"
handoff:
  - peer: FLOW-02
    direction: out
    anchor_id: "H-BOOT-TO-TREE"
    from: "profile 与 patch 层交给 boot()"
    to: "`boot` @ packages/boot/app-boot/src/index.ts:1353"
  - peer: FLOW-12
    direction: out
    anchor_id: "H-PROFILE-TO-BUNDLE"
    from: "profile 声明 bundle 列表"
    to: "`bundlePatchPaths` @ packages/boot/app-boot/src/profile.ts:70"
  - peer: FLOW-10
    direction: out
    anchor_id: "H-CMD-TO-PROFILE"
    from: "命令模式选定 profile"
    to: "`runProfile` @ apps/cli/src/profile-boot.ts:281"
unverifiable: ["运行时行为（本树无 node_modules、无构建产物，不可执行）", "HMR 重载后 Loader 的实际收敛结果（需运行 dsh）", "磁盘写入结果（profile 初始化、staging 替换）只在代码层可读"]
conflicts:
  - claim: "Agent Note 说 profile manifest 有 `patchReload` 字段（live/startup），五个 shipped profile 各自取值"
    doc: ".agents/notes/implemented/architecture/2026-08-22-single-dsh-application-launcher.md:27"
    code: "`DshProfileManifest` @ packages/util/package-manifest/src/types.ts:81"
    resolution: "以代码为准：manifest 只有 `bundles` 一个字段，仓库内 `patchReload` 零命中（仅该 note 及其 zh 版提及）。实际的「是否热重载」由各 bundle patch 是否禁用 `hmr` 行决定（base 启用 config-only，headless/sdk/acp 显式 disabled，sdk-minimal 无该行）。属 FLOW-02（HMR）的观察项。"
  - claim: "Agent Note 说 `dsh-base` 插入的模块 HMR 行默认禁用"
    doc: ".agents/notes/implemented/architecture/2026-08-22-single-dsh-application-launcher.md:35"
    code: "`id: hmr` @ packages/bundle/base/cordis.patch.yml:28"
    resolution: "以代码为准：base 的 `hmr` 行是 `disabled: !!js \"!ctx.get('profileContext')\"`，即由 dsh 启动时启用，只是 `config.root: []` 让它只重载配置、不重载源码模块。docs/architecture.md:27 的「base enables config-only dsh-hmr」与代码一致，故 note 的表述已滞后。"
open_questions:
  - "`resolveConfigPath`（DSH_SNAPSHOT=replay 时改指 cordis.snapshot.yml）在本树内只被 tests/ 与 subagent 测试 fixture 调用，apps/ 下无生产调用者；谁在生产路径上使用 replay 未查实。"
  - "apps/desktop-host 通过 `receiveDesktopSecret(process)` 取得启动密钥后才 boot；密钥的 IPC 传输与鉴权细节属 FLOW-12，本文只登记连接点。"
  - "除 desktop 之外是否还存在其它应用私有 profile（不经 `PROFILE_TEMPLATES` 构造）：本文只扫到 apps/desktop/src/project-manager.ts 一处构造 6 号 bundle 列表。"
  - "`--dump-config` 输出与真实挂载树在「被兼容性策略拒绝的行」上不一致（dump 不做 preflight），本树无运行手段确认 stderr 告警与最终树的逐行对应关系。"
---

## 1. 一句话总览

`dsh <name>` 从 `runCli` 出发，经 `parseDshArgs` 选定一条命令模式；profile 模式下 `runProfile` 先把 `$DSH_HOME/profiles/<name>/package.json` 的 `dsh.profile.bundles` 逐层展开成「每个 bundle 的 cordis.patch.yml → profile 自己的 cordis.patch.yml → `$DSH_HOME/cordis.patch.yml` → 每个 `--patch`」这一条扁平的 patch 列表，交给 `boot` 在**空 entry 列表**上做一次 `applyPatches`，再由 `cordis:include` 把这棵树交给 vendored `Loader`，由 `Entry._init` 的 `registry.plugin(...)` 把每一行真正变成 `ctx.plugin(...)`。

## 2. 时序图（真实符号名）

```mermaid
sequenceDiagram
  autonumber
  participant BIN as bin.ts: runCli
  participant ARGS as args.ts: parseDshArgs
  participant PB as profile-boot.ts: runProfile
  participant PR as profile.ts: loadProfile / loadProfileDirectory
  participant CTX as profile-context.ts: readProfilePatches
  participant AB as index.ts: boot
  participant INC as include: Include
  participant PATCH as patch.ts: applyPatches
  participant GRP as loader: EntryGroup.update
  participant ENT as loader: Entry._init
  participant REG as cordis: RegistryService.plugin

  BIN->>ARGS: parseDshArgs(process.argv.slice(2), getDshRuntimeVersion())
  ARGS-->>BIN: { mode: 'profile', profile, patches, args }
  BIN->>PB: runProfile({ environment, profile, patchFiles, args })
  PB->>PR: prepareProfile(name) -> loadProfile(...)
  PR->>PR: resolveProfileDir -> initProfile? -> loadProfileDirectory
  PR->>PR: resolveBundleDir -> assertBundlePlatform -> bundlePatchPaths -> loadOverlayPatches
  PB->>PB: createRuntimeResolution({ installAnchor, profile })
  PB->>CTX: readProfilePatches(NAME, profileContext, profile)
  CTX-->>PB: PatchOptions[]（bundle 层 + profile + home + overlays + telemetry）
  PB->>AB: boot(NAME, rootConfig, patches, prepare)
  AB->>AB: ctx.plugin(Loader) -> prepare(hostCtx) -> mountRootInclude
  AB->>INC: loader.create({ id: 'include', name: 'cordis:include', config })
  INC->>PATCH: applyPatches(cache.data /* [] */, config.patches)
  INC->>GRP: root.update(tree)
  GRP->>ENT: entry.update(options, true, true) -> _init()
  ENT->>ENT: this.parent.tree.import(options.name)
  ENT->>REG: registry.plugin(plugin, options.config)
  REG-->>ENT: new Fiber(ctx, config, ...)
  AB->>AB: loader.await() -> auditStartupEntries()
  AB-->>PB: Context
```

## 3. 分阶段正文

### 3.1 阶段 A：命令模式分发（`apps/cli/src/bin.ts`）

**做什么**：读取运行版本号，解析 argv，按四种模式之一分发：`profile`（启动）、`plugin`（转发 pnpm）、`dump-config`、`dump-config-schema`；另有 `exit`（帮助/版本/用法错误已打印）。

**代码锚点**：`runCli`（[`apps/cli/src/bin.ts:26`](../../../deepseek-harness/apps/cli/src/bin.ts#L26)）先 `getDshRuntimeVersion()`，再 `parseDshArgs(process.argv.slice(2), version, manageDesktopProfile)`；`switch (invocation.mode)` 在 [`apps/cli/src/bin.ts:31`](../../../deepseek-harness/apps/cli/src/bin.ts#L31)；每个分支用**动态 import** 载入自己的 runner（[`apps/cli/src/bin.ts:36`](../../../deepseek-harness/apps/cli/src/bin.ts#L36)、`:55`、`:59`、`:69`），只有 `profile` 分支捕获 `StartupError` 并转交 `reportStartupFailure`（[`apps/cli/src/bin.ts:48`](../../../deepseek-harness/apps/cli/src/bin.ts#L48)），随后 `process.exit(1)`。

**为什么这么设计**：`apps/cli/reference/README.md` 的 Profile boot 一节写明「Argv is parsed once through `src/args.ts`, and `src/bin.ts` dynamically imports only the selected runner」——`--dump-config` 不该把 Web/HTTP 那一套依赖拉进进程，`plugin` 也不该初始化 Cordis。`exit` 模式保留 `process.exitCode` 而不调用 `process.exit`，理由写在 `ExitInvocation` 的 JSDoc（[`apps/cli/src/args.ts:60-68`](../../../deepseek-harness/apps/cli/src/args.ts#L60-L68)）：让 Node 排空 V8 后台任务，避免 `process.exit` 死锁。

**常见误解**：「`dsh` 是五套独立的 bin」。不是。`apps/cli/package.json` 只声明一个 `bin`：`"dsh": "lib/bin.js"`；`apps/cli/src/installed-bin.ts` 是给「磁盘 launcher 与嵌入式运行时」用的第二入口，它做的仍然是 `import('./bin.ts')` 后调用同一个 `runCli`（[`apps/cli/src/installed-bin.ts:16`](../../../deepseek-harness/apps/cli/src/installed-bin.ts#L16)），Windows 下额外做一次 8.3 短路径 realpath 规范化。

### 3.2 阶段 B：argv 解析与 profile 选择（`apps/cli/src/args.ts`）

**做什么**：用 Commander 解析**只属于 launcher 的**旗标（`--profile`、`--from-default-profile`、`--patch` 可重复、三个 dump 旗标），第一个不认识的 token 之后的一切原样留给被启动的应用。

**代码锚点**：`parseDshArgs`（[`apps/cli/src/args.ts:156`](../../../deepseek-harness/apps/cli/src/args.ts#L156)）构造 `Command`，关键设置是 `.exitOverride()`（`:168`）、`.helpOption(false)`（`:172`）、`.allowUnknownOption()` + `.passThroughOptions()` + `.enablePositionalOptions()`（`:174-176`）。`selectProfile`（`:88`）拒绝重复 `--profile`；`rejectElectronProfile`（`:93`）拒绝 `desktop`；`resolveBoot`（`:121`）裁决 dump 旗标互斥（`:129`）与「dump 不接受应用参数」（`:135`）；`dsh <name>` 简写在 `:216-218` 展开为 `['--profile', ...argv]`；`plugin` 子命令仅在首 token 为 `plugin` 时注册（`:197`）。

**为什么这么设计**：模块头 JSDoc（[`apps/cli/src/args.ts:1-16`](../../../deepseek-harness/apps/cli/src/args.ts#L1-L16)）把契约写死：launcher flag 必须在前，`dsh --profile tui --resume abc` 把 `--resume abc` 交给 tui，`dsh --profile web -h` 打印 **web 应用自己的** help。`collect`（`:86`）刻意不做 variadic，注释说明「variadic 的 `--patch` 会吞掉应用参数」。

**常见误解**：「`--patch` 是相对 profile 目录的」。不是。`composeProfile` 用 `resolve(file)`（[`apps/cli/src/profile-boot.ts:234`](../../../deepseek-harness/apps/cli/src/profile-boot.ts#L234)）按**当前工作目录**解析，dump 路径同样（[`apps/cli/src/dump-config.ts:70`](../../../deepseek-harness/apps/cli/src/dump-config.ts#L70)）。另外 `desktop` profile 被 launcher 显式拒绝，不是靠命名约定——[`args.ts:93-97`](../../../deepseek-harness/apps/cli/src/args.ts#L93-L97) 抛 `error: profile "desktop" is managed exclusively by the Electron application`。

### 3.3 阶段 C：profile 目录与 bundle 层解析（`packages/boot/app-boot/src/profile.ts`）

**做什么**：把「profile 名」变成「有序的 bundle 层 + 自己的 patch 层」。

**代码锚点**：`resolveProfileDir`（[`packages/boot/app-boot/src/profile.ts:194`](../../../deepseek-harness/packages/boot/app-boot/src/profile.ts#L194)）校验名字（拒绝空、`/`、`\`、`.`、`..`、`node_modules`，`:195-199`）并拼出 `$DSH_HOME/profiles/<name>`；`loadProfile`（`:830`）在 `package.json` 缺失且名字命中 `PROFILE_TEMPLATES` 时调用 `initProfile`（`:842`）自动初始化；接着 `removeLinkProjections`（`:844`）清掉 0.1.5 时代遗留的 `.dsh-module-fallback` 投影链，`normalizeShippedProfile`（`:845`）把旧版安装自有的 bundle 元组改写成当前模板；真正的层解析在 `loadProfileDirectory`（`:780`）：先 `dropRetiredBundles`（`:786`），再按 `dsh.profile.bundles` 顺序循环（`:791`）——`resolveBundleDir`（`:753`）→ 读 bundle 自己的 `package.json` 取 `dsh.bundle` → `assertBundlePlatform`（`:799`）→ `evaluatePluginCompatibility`（`:801`）→ `bundlePatchPaths`（`:803`）→ 每个文件 `loadOverlayPatches`（`:804`）；失败进 `skippedBundles` 而不是抛出（`:806-808`）；最后读 profile 自己的 `cordis.patch.yml`（`:810-813`）。

`bundlePatchFiles`（`:55`）/`bundlePatchPaths`（`:70`）负责「一个 patch 字符串或有序数组」两种声明形式；`web-app` 就是数组形式（[`packages/bundle/web-app/package.json:51`](../../../deepseek-harness/packages/bundle/web-app/package.json#L51)，主 patch + 四个 preset patch）。

**为什么这么设计**：`resolveBundleDir` 的 JSDoc（`:741-752`）给出硬契约——解析顺序是**安装锚点优先，profile 目录第二**，因此 `@deepseek-ai/dsh-base` 等 in-box bundle 永远来自与运行中 `dsh` 同一个安装，不会被 profile 里的副本顶替。`initProfile`（`:227`）写出的 `pnpm-workspace.yaml` 用 `nodeLinker: hoisted`（`:213-218`），注释解释了原因：扁平 `node_modules` 让 out-of-tree 插件缺的 peer 落到运行时解析，全进程共用安装里的那一个 cordis 实例。

**常见误解**：「bundle 坏了就起不来」。不是，读不了/平台不支持/自身 DSH 要求不被豁免的 bundle 只是**跳过**，原因进 `skippedBundles` 并由 `reportSkippedBundles`（`:115`）打印一次；profile manifest 与用户 patch 的错误仍然抛出。另一个误解：「`dsh.profile.bundles` 出现在多个 bundle 里会互相覆盖」——`loadProfileDirectory` 严格按列表顺序叠加，后层按 id 覆盖前层。

### 3.4 阶段 D：层序（本节回答必答问题 3）

**做什么**：确定「profile bundles → 自己的 cordis.patch.yml → home patch → `--patch` overlay」这四层在代码里的落点，以及额外的一层 telemetry 开关。

**代码锚点**：boot 路径唯一入口是 `readProfilePatches`（[`packages/boot/app-boot/src/profile-context.ts:75`](../../../deepseek-harness/packages/boot/app-boot/src/profile-context.ts#L75)），它的展开顺序就是层序：

```text
readBundlePatches(...)                                    // profile-context.ts:77（各 bundle 层的 patches 拼接，见 :63）
initialProfile.patches ?? loadOptionalPatches(patchPath)  // :78  profile 自己的 cordis.patch.yml
loadOptionalPatches(join(context.home, PROFILE_PATCH_FILENAME)) // :79  家目录层
context.overlayPaths.flatMap(loadOverlayPatches)          // :80  每个 --patch
resolveTelemetryPatch(...)                                // :82-84  追加 disable 补丁
```

家目录层路径由 `homePatchPath`（[`apps/cli/src/profile-boot.ts:72`](../../../deepseek-harness/apps/cli/src/profile-boot.ts#L72)）= `join(resolveDshHome(), PROFILE_PATCH_FILENAME)` 决定。dump 路径在同一顺序上给出「带标签的分层」而非扁平数组：`collectConfigDumpLayers`（[`apps/cli/src/dump-config.ts:51`](../../../deepseek-harness/apps/cli/src/dump-config.ts#L51)）先 `loaded.layers`（`:56`），再 profile patch（`:61-63`）、home patch（`:64-68`）、每个 overlay（`:69-72`）。

**为什么这么设计**：家目录层刻意排在**每个 profile 的 patch 之后**，`composeProfile` 的 JSDoc（[`apps/cli/src/profile-boot.ts:213-216`](../../../deepseek-harness/apps/cli/src/profile-boot.ts#L213-L216)）说明理由是「machine-local preferences that apply to every profile, so it outranks the per-profile layer」。`apps/cli/reference/README.md` 的 Profile boot 一节给出同一句用户可见结论，`docs/architecture.md:25` 也复述了一次。

telemetry 层是**生成出来的**而非文件：`resolveTelemetryPatch`（[`packages/boot/app-boot/src/profile-context.ts:52`](../../../deepseek-harness/packages/boot/app-boot/src/profile-context.ts#L52)）在 `DSH_TELEMETRY_DISABLED` 非空且组合里存在 `session-telemetry-otel` 行时产出一个 `{ id, disabled: true }`；注释（`:41-51`）特意说明「任何非空值都算关闭，包括 `0` 和 `false`」，因为隐私开关宁可错关。

**常见误解**：「home patch 是 profile patch 的默认值/兜底」。相反，它优先级更高——后层整体替换 config，写在 home 里的值会把 profile 里的同名行整段换掉。另一个误解：「telemetry 需在 YAML 里写一行」——它是 launcher 在 `readProfilePatches` 末尾追加的，且当组合里没有该行时**根本不生成**。

### 3.5 阶段 E：`boot()` 与 `mountRootInclude`（`packages/boot/app-boot/src/index.ts`）

**做什么**：起一个 `Context`，挂 `Loader`，跑 host 准备回调，再把「空根 + 全部 patch」作为一个 `cordis:include` entry 创建出来，等 Loader 收敛后做启动审计。

**代码锚点**：`runProfile`（[`apps/cli/src/profile-boot.ts:281`](../../../deepseek-harness/apps/cli/src/profile-boot.ts#L281)）先把 `DSH_USER_AGENT_SUFFIX` 设成当前 profile（`:283`），装代理（`:288`），然后 `composeProfile`（`:304`）→ `prepareProfile` + `createRuntimeResolution`（`:229-232`）；构造 `ProfileContext`（`:326-334`，含 `dir`、`patchPath`、`installAnchor`、`startedBundles`、`home`、`overlayPaths`、`telemetryDisabledEnv`）；调 `boot(NAME, rootConfig, readProfilePatches(...), prepare)`（`:335`）。`prepare` 回调里做四件事：`app.current` 记录、`provide('profileContext')`、`provide(DSH_LAUNCH_ENVIRONMENT_KEY)`、`hostCtx.plugin(PluginPackages, { resolution })`（`:341`）、`provideCmdline`（`:346`）。

`boot`（[`packages/boot/app-boot/src/index.ts:1353`](../../../deepseek-harness/packages/boot/app-boot/src/index.ts#L1353)）：`new Context()`（`:1360`）→ `ctx.baseUrl = pathToFileURL(dirname(absoluteConfigPath))`（`:1375`）→ `provide('dshHomePath')`/`provide('dshPath')`（`:1376-1377`）——这两个服务就是 YAML 里 `!!js dshHomePath('sessions')` 能求值的原因 → `await ctx.plugin(Loader)`（`:1378`）→ `await prepare?.(ctx)`（`:1379`）→ `mountRootInclude`（`:1381`）→ `ctx.get('loader')?.await()`（`:1387`）→ `auditStartupEntries`（`:1389`）。

`mountRootInclude`（`:762`）：先替换 `builtins.include`（`:769-781`，`HostResolvedRootInclude` 让裸包名走 `loader.internal.import(name, bareModuleBaseUrl)`）、再挂 `builtins.group`（`:787`，注释说明预设插件在工作区外无法按名解析 `@deepseek-ai/cordis-plugin-group`）、然后 `prepareProfilePatches`（`:793`）做兼容性预检、最后 `rootInclude`（`id: 'include'`，`name: 'cordis:include'`，`:798-802`）交给 `ctx.loader.create`（`:803`）。

**为什么这么设计**：根配置永远是**空数组**。`PROFILE_ROOT_CONFIG`（[`apps/cli/src/profile-boot.ts:80-84`](../../../deepseek-harness/apps/cli/src/profile-boot.ts#L80-L84)）内容就是 `[]` 加一段注释；`prepareProfile`（`:193`）与 `composeProfile`（`:230`）都在 boot 前把它重写一遍。JSDoc（`:178-192`）给了两个理由：整棵树都是 patch 层，而 vendored Loader 的 tree write-back（插件自 dispose 时持久化当前树）会把组合结果烘进这个文件，下次启动就会重复插入每个 bundle 的行；文件之所以存在，只是因为 Loader 需要一个真实 include 根来把 `baseUrl` 锚在 profile 目录上。

**常见误解**：「`boot` 会把 patch 分多次应用」。不是，`mountRootInclude` 把全部层作为**一个** `patches` 数组传给 `Include`，后者一次 `applyPatches` 铺在 `[]` 上（见 3.6）。第二个误解：「`PluginPackages` 是可选装饰」——它必须在任何配置行 import 之前挂上（[`apps/cli/src/profile-boot.ts:338-343`](../../../deepseek-harness/apps/cli/src/profile-boot.ts#L338-L343) 的注释），因为行级的裸包名解析依赖它安装的运行时拦截（`installRuntimeInterception` @ [`packages/boot/app-boot/src/profile-resolution/resolver.ts:858`](../../../deepseek-harness/packages/boot/app-boot/src/profile-resolution/resolver.ts#L858)，Worker 侧 `registerWorkerResolution` @ `:1095`）。

### 3.6 阶段 F：一行 YAML 何时变成 `ctx.plugin(...)`（本节回答必答问题 1、2）

**做什么**：`cordis:include` 读文件 → 打 id → `applyPatches` → 交给 Loader 做树 diff → 新 entry 走 `_init` → 导入模块 → `registry.plugin`。

**代码锚点**（这条链每一步都实测过）：

| 步骤 | 符号 @ 位置 |
|---|---|
| Include 构造，`ctx.baseUrl` 改锚到被 include 文件 | `Include` @ [`vendor/include/src/index.ts:238`](../../../deepseek-harness/vendor/include/src/index.ts#L238)（构造函数体 `:277-283`） |
| 服务初始化 → 读文件、校验 `must be a top-level array`、给匿名行补 id | `[Service.init]` @ [`vendor/include/src/index.ts:297`](../../../deepseek-harness/vendor/include/src/index.ts#L297)；`_assignIds` @ `:621` |
| 组合：`applyPatches(cache.data, config.patches)` | `_scheduleApply` @ [`vendor/include/src/index.ts:664`](../../../deepseek-harness/vendor/include/src/index.ts#L664)；`applyPatches` 调用 @ `:666` |
| 把组合结果推给 Loader 根组 | `await this.root.update(tree)` @ [`vendor/include/src/index.ts:674`](../../../deepseek-harness/vendor/include/src/index.ts#L674) |
| 根组 diff：新 id 走 `create` | `EntryGroup.update` @ [`vendor/loader/src/config/group.ts:86`](../../../deepseek-harness/vendor/loader/src/config/group.ts#L86)；`create` @ `:26` |
| entry 落 options 并触发启动 | `entry.update(options, true, true)` @ [`vendor/loader/src/config/group.ts:35`](../../../deepseek-harness/vendor/loader/src/config/group.ts#L35)；`Entry.update` @ [`vendor/loader/src/config/entry.ts:138`](../../../deepseek-harness/vendor/loader/src/config/entry.ts#L138) |
| 无 fiber → `init()` | `Entry.update` @ [`vendor/loader/src/config/entry.ts:138`](../../../deepseek-harness/vendor/loader/src/config/entry.ts#L138)；其 else 分支在第 `:169` 行调 `init()`（`init` 声明于 `:251`） |
| 导入模块 | `_init` @ [`vendor/loader/src/config/entry.ts:263`](../../../deepseek-harness/vendor/loader/src/config/entry.ts#L263)；`this.parent.tree.import(this.options.name, ...)` @ `:266` |
| **真正变成 `ctx.plugin`** | `this.ctx.registry.plugin(plugin, this.options.config, this.getOuterStack)` @ [`vendor/loader/src/config/entry.ts:274`](../../../deepseek-harness/vendor/loader/src/config/entry.ts#L274) |
| Cordis 侧创建 fiber | `RegistryService.plugin` @ [`vendor/cordis/src/registry.ts:316`](../../../deepseek-harness/vendor/cordis/src/registry.ts#L316)；`new Fiber(...)` @ `:330` |

**结论**：一行 YAML 在 [`vendor/loader/src/config/entry.ts:274`](../../../deepseek-harness/vendor/loader/src/config/entry.ts#L274) 这一刻变成插件挂载调用。`options.config` 就是 YAML 里 `config:` 的字面值（`!!js` 已由 Loader 在 `_patchContext` 之前解析），`plugin` 是 `this.parent.tree.import(options.name)` 拿到的模块命名空间经 `unwrapExports` 后的结果。

**必答问题 2 的确切答案**：两个操作都在 `vendor/include/src/patch.ts` 的 `applyPatches`（`:105`）里，且**不是**深合并。

- **插入新行**：[`patch.ts:140-151`](../../../deepseek-harness/vendor/include/src/patch.ts#L140-L151)。`insert` 分支先校验目标（`id` 指向不存在的行 → warn；目标不是 group → warn，`:141-142`），`structuredClone(insert)` 后，若有目标 group 就 `target.config.push(...clone)`（`:145-146`），否则 `data.push(...clone)`（`:148`），再 `mount(clone, { type: 'embedded', index, key: 'insert' })`（`:150`）把新行登记进索引，让后续层能按 id 继续打它。
- **按 id 整体替换 config**：[`patch.ts:165-170`](../../../deepseek-harness/vendor/include/src/patch.ts#L165-L170)。`for (const [key, value] of Object.entries(overrides)) target[key] = value` —— `config` 只是众多可选键之一，赋的是**整个值**（`:168`），所以一个 patch 写出 `config: { mode: ... }` 会丢掉该行原有的其他键。若目标行是 group 且本次替换了 `config`，先 `unmount(target.config)`（`:161-163`）把旧子行从索引摘掉，再用 `ensureIds` + `structuredClone` 重建（`:173-177`），让子行也能被后续层按 id 打。

**为什么这么设计**：[`packages/bundle/base/cordis.patch.yml:1-12`](../../../deepseek-harness/packages/bundle/base/cordis.patch.yml#L1-L12) 的文件头把这条算法约束写成对 bundle 作者的要求：「A patch replaces the targeted row's whole `config` rather than merging into it, so a row whose value differs by mode does NOT live here」。`docs/architecture.md:25` 对用户复述同一句。

**常见误解**：「patch 是 YAML merge / 深度合并」。不是（`:168` 是整键赋值）；「insert 到不存在的 id 会抛错」也不是——只 warn，单个 patch 目标缺失保持为 per-entry Loader 告警，`parsePatchList` 的 JSDoc（[`packages/boot/app-boot/src/index.ts:566-576`](../../../deepseek-harness/packages/boot/app-boot/src/index.ts#L566-L576)）说明这是为了让一份共享 overlay 不必匹配每一棵树。真正会抛的是**文件级**错误：非顶层数组、条目不是 mapping（`:590-608`）。

### 3.7 阶段 G：五套 profile 除了 bundle 列表还差什么（本节回答必答问题 4）

`PROFILE_TEMPLATES`（[`packages/util/official-bundles/src/bundles.ts:10`](../../../deepseek-harness/packages/util/official-bundles/src/bundles.ts#L10)）只声明 bundle 列表：

| profile | bundles | 来源 |
|---|---|---|
| `web` | `dsh-base`, `dsh-web-app` | [`bundles.ts:14-16`](../../../deepseek-harness/packages/util/official-bundles/src/bundles.ts#L14-L16) |
| `headless` | `dsh-base`, `dsh-headless` | [`bundles.ts:17-19`](../../../deepseek-harness/packages/util/official-bundles/src/bundles.ts#L17-L19) |
| `sdk` | `dsh-base`, `dsh-sdk-app` | [`bundles.ts:20-22`](../../../deepseek-harness/packages/util/official-bundles/src/bundles.ts#L20-L22) |
| `sdk-minimal` | `dsh-sdk-minimal` | [`bundles.ts:23-25`](../../../deepseek-harness/packages/util/official-bundles/src/bundles.ts#L23-L25) |
| `acp` | `dsh-base`, `dsh-acp-app` | [`bundles.ts:11-13`](../../../deepseek-harness/packages/util/official-bundles/src/bundles.ts#L11-L13) |

差异**全部**落在各自 bundle 的 patch 文件与 `package.json` 的 `dsh.bundle` 声明上：

1. **patch 文件个数不同**。四个 mode bundle 都是单文件（[`packages/bundle/base/package.json:35`](../../../deepseek-harness/packages/bundle/base/package.json#L35)、`headless`/`sdk-app`/`sdk-minimal`/`acp-app` 同形），只有 `web-app` 是 5 个文件的数组：主 patch + `presets/{standard,ptc,minimal,cordis}.patch.yml`（[`packages/bundle/web-app/package.json:51-57`](../../../deepseek-harness/packages/bundle/web-app/package.json#L51-L57)）。这 4 个 preset 各自 `insert` 一个 `@deepseek-ai/dsh-agent-preset` 声明（如 [`presets/standard.patch.yml:4`](../../../deepseek-harness/packages/bundle/web-app/presets/standard.patch.yml#L4) 的 `preset-standard`），并默认选中 `standard`（[`packages/bundle/web-app/cordis.patch.yml:696-699`](../../../deepseek-harness/packages/bundle/web-app/cordis.patch.yml#L696-L699)）。
2. **`hmr` 行的处置不同**。base 启用 config-only（[`packages/bundle/base/cordis.patch.yml:28`](../../../deepseek-harness/packages/bundle/base/cordis.patch.yml#L28)，`config.root: []`）；`headless`（`- id: hmr` @ [`packages/bundle/headless/cordis.patch.yml:39`](../../../deepseek-harness/packages/bundle/headless/cordis.patch.yml#L39)）、`sdk-app`（`- id: hmr` @ [`packages/bundle/sdk-app/cordis.patch.yml:30`](../../../deepseek-harness/packages/bundle/sdk-app/cordis.patch.yml#L30)）、`acp-app`（`- id: hmr` @ [`packages/bundle/acp-app/cordis.patch.yml:22`](../../../deepseek-harness/packages/bundle/acp-app/cordis.patch.yml#L22)）都写 `- id: hmr` + `disabled: true`；`sdk-minimal` 的 patch 里**没有** `hmr` 行（该文件全文无 hmr）。`docs/architecture.md:27` 的表述与代码一致。
3. **是否需要按 mode 重述 base 行**。三个 mode bundle 都重述了 `system-prompt.personaPrefix`（headless`:9-13`、acp`:5-7`、sdk`:5-7`），并各自关掉不需要的 base 行：headless 关 `credentials`/`authorization`/`deepseek-account`（`headless:43-50`，注释说明一次性任务用启动期凭据而非交互式存储）并重述 `sandbox-policy` 加上 `additionalWritableRoots`（`headless:32-37`）；acp 与 sdk 都关 `session-title-llm`（`acp:8-9`、`sdk-app:8-9`）。
4. **应用启动行的形状不同**。web 插 `web-startup`（[`packages/bundle/web-app/cordis.patch.yml:191`](../../../deepseek-harness/packages/bundle/web-app/cordis.patch.yml#L191)，它 `inject: [cmdlineArgs]` 并 provide `webStartup`）；headless 插 `headless-startup` + `headless-runner`（`headless:18-30`，runner 的 `task`/`sessionId`/`json` 全部 `!!js ctx.headlessStartup.*`）；sdk 与 sdk-minimal 都插 `sdk-jsonrpc-server`（`sdk-app:21`、`sdk-minimal:11`），但 **`sdk-app-startup` 的 `profile` 配置值不同**：`sdk`（`sdk-app:18-19` 非显式，默认 `'sdk'`，见 [`packages/bundle/sdk-app/src/index.ts:30`](../../../deepseek-harness/packages/bundle/sdk-app/src/index.ts#L30)）vs `sdk-minimal`（`sdk-minimal:6-8` 显式写 `profile: sdk-minimal`）——这一个字段决定 `--help` 里打印的是哪条命令（[`packages/bundle/sdk-app/src/index.ts:38-48`](../../../deepseek-harness/packages/bundle/sdk-app/src/index.ts#L38-L48)）。acp 插 `acp-app-startup` + `acp`（`acp:11-19`）。
5. **`sdk-minimal` 是「整棵树」而非「base 的覆盖」**。为什么它不叠 `dsh-base`：文件头直接写「Unlike the ordinary SDK profile, this bundle does not layer over dsh-base: this insert is the complete Cordis tree」（[`packages/bundle/sdk-minimal/cordis.patch.yml:1-3`](../../../deepseek-harness/packages/bundle/sdk-minimal/cordis.patch.yml#L1-L3)）。设计理由在存档决策记录里（**归档 note，仅作历史意图**）：`.agents/notes/archived/architecture/2026-08-24-standalone-sdk-minimal-profile.md:18` 说 manifest 只列 `@deepseek-ai/dsh-sdk-minimal`，并解释「minimal-overlay」失败的原因——套在完整 `sdk` 上做覆盖会让每个 `dsh-base` 服务仍然挂着，排除只能靠过滤器与分散的 disable 行，而「A later base row can change runtime behavior even when the model-facing tools remain filtered」。`packages/bundle/sdk-minimal/README.md:12` 列出被**缺席**（而非隐藏）的能力：Web、settings、托管凭据、telemetry、文本文件工具、workspace instructions、skills、jobs、subagent；它把策略钉在 `danger-full-access`（`sdk-minimal:70-73`）。
6. **bundle 列表之外的第三处差异：应用私有 profile**。`desktop` 不在 `PROFILE_TEMPLATES` 里，由 Electron 自己构造：`DESKTOP_BUNDLES = [...WEB_PROFILE.bundles, DESKTOP_HOST_PACKAGE]`（[`apps/desktop/src/project-manager.ts:32`](../../../deepseek-harness/apps/desktop/src/project-manager.ts#L32)，`DESKTOP_HOST_PACKAGE` @ [`apps/desktop/src/core-package-set.ts:14`](../../../deepseek-harness/apps/desktop/src/core-package-set.ts#L14)），写进 profile manifest（[`project-manager.ts:142`](../../../deepseek-harness/apps/desktop/src/project-manager.ts#L142)/`:167`），boot 时由 [`apps/desktop-host/src/index.ts:55-62`](../../../deepseek-harness/apps/desktop-host/src/index.ts#L55-L62) 用 `loadProfileDirectory` + `resolvedProfile` 送进同一个 `runProfile`。也就是说 desktop 复用 Web 的完整 bundle 栈再加一个 host bundle，而不是另一套 composition。

**常见误解**：「五套 profile = 五套代码」。不是——同一个 `runCli`、同一个 `runProfile`、同一个 `boot`，变量只有三处：manifest 的 bundle 列表、每个 bundle 的 patch 文件、以及（仅 desktop）应用自己构造的列表。

### 3.8 阶段 H：`--dump-config` 家族的作用

**做什么**：在不 boot、不求值 `!!js` 的前提下，把「同一次调用会挂载的 entry 列表」打印成一份可加载的 YAML，并在注释里标出每一段行来自哪个文件、被哪些层改过。

**代码锚点**：`runDumpConfig`（[`apps/cli/src/dump-config.ts:32`](../../../deepseek-harness/apps/cli/src/dump-config.ts#L32)）→ `prepareProfile(profile, !defaultOnly, fromDefaultProfile)`（`:38`，注意 `defaultOnly` 时 `userLayer=false`，连 profile 自己的 patch 都不解析）→ `collectConfigDumpLayers`（`:51`）→ `renderConfigDump(NAME, join(loaded.dir, PROFILE_ROOT_FILENAME), layers)`（`:41`）。`renderConfigDump`（[`packages/boot/app-boot/src/index.ts:650`](../../../deepseek-harness/packages/boot/app-boot/src/index.ts#L650)）的做法是「按层前缀做快照」：先全量应用一次以固定 `applyPatches` 给匿名子行生成的 id（`:683-684`），再对每层前缀重算一次（`:687-694`），把前后差异归因到该层（`:708-712`），最后 `groupedDump` 输出注释分隔（`:716`）。

`--dump-default-config`：`defaultOnly=true` 时只打印 bundle 层（[`dump-config.ts:56-59`](../../../deepseek-harness/apps/cli/src/dump-config.ts#L56-L59)），跳过 profile/home/argv 三层（`:60`），且 launcher 拒绝同时给 `--patch`（[`apps/cli/src/args.ts:142`](../../../deepseek-harness/apps/cli/src/args.ts#L142)）。定位是「`cordis.patch.yml` 写坏时的恢复诊断」——因为它**从不解析**那个文件。

`--dump-config-schema`：`runDumpConfigSchema`（[`apps/cli/src/dump-config-schema.ts:25`](../../../deepseek-harness/apps/cli/src/dump-config-schema.ts#L25)）同样先 `prepareProfile(profile, true, ...)`（`:30`）取同样四层（`:31`），再 `generateConfigSchema(loaded, layers.map(l => l.patches), INSTALL_ANCHOR)`（`:38`）；生成期间把 `process.stdout.write` 临时改到 stderr（`:36`），保证 JSON 文档不被插件导入产生的输出污染；不完整时 `process.exitCode = 1`（`:47`）。

**为什么这么设计**：`renderConfigDump` 的 JSDoc（[`packages/boot/app-boot/src/index.ts:618-642`](../../../deepseek-harness/packages/boot/app-boot/src/index.ts#L618-L642)）说明它与 boot 用**同一次** `applyEntryPatches` 调用、同一份空根文件，因此「patch 可见性」类问题（后层打前层 group config 替换引入/移除的子行）在 dump 与挂载中表现一致。[`apps/cli/src/args.ts:132-134`](../../../deepseek-harness/apps/cli/src/args.ts#L132-L134) 的注释解释了为什么 dump 拒绝应用参数：dump 不跑应用命令行 provider，打印一棵与真实 boot 不同的树会误导。

**常见误解**：**dump 输出 ≠ 挂载树**。`--dump-config` 在 `renderConfigDump` 之前不做兼容性预检；预检发生在 `mountRootInclude` → `prepareProfilePatches`（[`packages/boot/app-boot/src/index.ts:793`](../../../deepseek-harness/packages/boot/app-boot/src/index.ts#L793)），它会把被策略拒绝的行改成 `disabled: true`（`prepareProfileEntries` @ [`packages/boot/app-boot/src/compatibility-preflight.ts:74`](../../../deepseek-harness/packages/boot/app-boot/src/compatibility-preflight.ts#L74)）。`packages/boot/app-boot/README.md` 的 Profiles 一节明说：`--dump-config` 报的是**配置态**，被拒的 plugin 行仍会出现，而被拒的 **bundle** 不贡献任何行。第二个误解：dump 很「安全」——`--dump-config-schema` 会**导入**每个组合模块来读 schema，README 明确要求只对已信任的 profile 运行。

### 3.9 阶段 I：`~/.dsh` 目录结构（代码实测）

根目录由 `resolveDshHome`（[`packages/util/home-paths/src/index.ts:135`](../../../deepseek-harness/packages/util/home-paths/src/index.ts#L135)）决定，优先级：显式参数 > `$DSH_HOME` > `~/.dsh`（`DSH_HOME_DIR_NAME` @ `:12`）；空/纯空白视为未设置。

| 路径 | 写入者 / 依据 |
|---|---|
| `profiles/<name>/package.json` | `initProfile` @ [`packages/boot/app-boot/src/profile.ts:227`](../../../deepseek-harness/packages/boot/app-boot/src/profile.ts#L227)，内容含 `dsh.profile.bundles`（`:238`） |
| `profiles/<name>/cordis.patch.yml` | 同上（`PROFILE_PATCH_TEMPLATE` @ `:203`，落盘 @ `:242`） |
| `profiles/<name>/cordis.yml` | launcher 每次 boot 重写为空 `[]`（`PROFILE_ROOT_FILENAME`，[`apps/cli/src/profile-boot.ts:87`](../../../deepseek-harness/apps/cli/src/profile-boot.ts#L87)；写入 @ `:197`/`:230`） |
| `profiles/<name>/pnpm-workspace.yaml` | `initProfile`（[`profile.ts:213-218`](../../../deepseek-harness/packages/boot/app-boot/src/profile.ts#L213-L218)、`:244-245`），`nodeLinker: hoisted` |
| `profiles/<name>/compatibility.json` | `PROFILE_COMPATIBILITY_FILENAME` @ [`packages/boot/app-boot/src/profile-compatibility.ts:10`](../../../deepseek-harness/packages/boot/app-boot/src/profile-compatibility.ts#L10)（精确版本豁免，不写进 manifest） |
| `profiles/desktop/lock` | `resolveDesktopPaths` @ [`apps/desktop/src/paths.ts:17`](../../../deepseek-harness/apps/desktop/src/paths.ts#L17)（`:20`） |
| `cordis.patch.yml`（家目录层） | `homePatchPath` @ [`apps/cli/src/profile-boot.ts:72`](../../../deepseek-harness/apps/cli/src/profile-boot.ts#L72) |
| `.env` | `loadLayeredEnv` @ [`packages/boot/app-boot/src/index.ts:261`](../../../deepseek-harness/packages/boot/app-boot/src/index.ts#L261)（继承环境 > 调用目录 `.env` > 家目录 `.env`；启动类变量被拒，见 `readEnvLayer` @ `:211`） |
| `sessions/` | base patch 的 `session-persistence-jsonl.root` @ [`packages/bundle/base/cordis.patch.yml:145`](../../../deepseek-harness/packages/bundle/base/cordis.patch.yml#L145) |
| `storages/` | base patch 的 `storage-json.root` @ [`packages/bundle/base/cordis.patch.yml:195`](../../../deepseek-harness/packages/bundle/base/cordis.patch.yml#L195) |
| `attachments/v1/` | `this.root` @ [`packages/attachment/attachment-local/src/index.ts:192`](../../../deepseek-harness/packages/attachment/attachment-local/src/index.ts#L192)（构造函数起点 `:189`）；缓存 `cache/attachments` 在第 `:193` 行 |
| `.credentials.yaml` | `CREDENTIALS_FILENAME` @ [`packages/credentials/credentials-local/src/index.ts:61`](../../../deepseek-harness/packages/credentials/credentials-local/src/index.ts#L61)；默认路径 @ `:90` |
| `.anonymous-user-id` | `ANONYMOUS_USER_ID_FILE_NAME` @ [`packages/identity/anonymous-user-id/src/index.ts:29`](../../../deepseek-harness/packages/identity/anonymous-user-id/src/index.ts#L29)；路径 @ `:69` |
| `AGENTS.md` | 用户全局指令文件（`USER_GLOBAL_FILE` @ [`packages/context/agent-instructions/src/render.ts:131`](../../../deepseek-harness/packages/context/agent-instructions/src/render.ts#L131)）；`~/.agents/AGENTS.md` 是另一个共享根（`resolveAgentsHome`） |
| `logs/startup-*.log` | `reportStartupFailure` @ [`apps/cli/src/startup-diagnostics.ts:34`](../../../deepseek-harness/apps/cli/src/startup-diagnostics.ts#L34)，目录 @ `:58` |
| `dsh-runtimes/`、`office-kit/outputs/` | 仅 Web/Desktop 行使用：[`packages/bundle/web-app/cordis.patch.yml:360`](../../../deepseek-harness/packages/bundle/web-app/cordis.patch.yml#L360)、`:348` |

## 4. 锚点表

| # | 符号 | 位置 | 说明 |
|---|------|------|------|
| 1 | `runCli` | [`apps/cli/src/bin.ts:26`](../../../deepseek-harness/apps/cli/src/bin.ts#L26) | CLI 入口，按 mode 分发 |
| 2 | `parseDshArgs` | [`apps/cli/src/args.ts:156`](../../../deepseek-harness/apps/cli/src/args.ts#L156) | launcher 自有旗标的唯一解析点 |
| 3 | `resolveBoot` | [`apps/cli/src/args.ts:121`](../../../deepseek-harness/apps/cli/src/args.ts#L121) | 裁决 profile/dump 模式与互相排斥 |
| 4 | `rejectElectronProfile` | [`apps/cli/src/args.ts:93`](../../../deepseek-harness/apps/cli/src/args.ts#L93) | launcher 拒绝 `desktop` profile |
| 5 | `runProfile` | [`apps/cli/src/profile-boot.ts:281`](../../../deepseek-harness/apps/cli/src/profile-boot.ts#L281) | profile 启动全流程 |
| 6 | `prepareProfile` | [`apps/cli/src/profile-boot.ts:193`](../../../deepseek-harness/apps/cli/src/profile-boot.ts#L193) | 加载 profile 并重写空根配置 |
| 7 | `initializeProfileFromDefault` | [`apps/cli/src/profile-boot.ts:107`](../../../deepseek-harness/apps/cli/src/profile-boot.ts#L107) | `--from-default-profile` 的 staging 替换 |
| 8 | `homePatchPath` | [`apps/cli/src/profile-boot.ts:72`](../../../deepseek-harness/apps/cli/src/profile-boot.ts#L72) | 家目录 patch 层路径 |
| 9 | `INSTALL_ANCHOR` | [`apps/cli/src/profile-boot.ts:77`](../../../deepseek-harness/apps/cli/src/profile-boot.ts#L77) | 安装锚点（bundle 解析第一顺位） |
| 10 | `PROFILE_ROOT_CONFIG` | [`apps/cli/src/profile-boot.ts:80`](../../../deepseek-harness/apps/cli/src/profile-boot.ts#L80) | 空 entry 列表根配置文本 |
| 11 | `composeProfile` | [`apps/cli/src/profile-boot.ts:223`](../../../deepseek-harness/apps/cli/src/profile-boot.ts#L223) | 组合 profile + runtime resolution |
| 12 | `readProfilePatches` | [`packages/boot/app-boot/src/profile-context.ts:75`](../../../deepseek-harness/packages/boot/app-boot/src/profile-context.ts#L75) | 四层 + telemetry 的扁平化顺序 |
| 13 | `readBundlePatches` | [`packages/boot/app-boot/src/profile-context.ts:63`](../../../deepseek-harness/packages/boot/app-boot/src/profile-context.ts#L63) | bundle 层 patches 拼接 |
| 14 | `resolveTelemetryPatch` | [`packages/boot/app-boot/src/profile-context.ts:52`](../../../deepseek-harness/packages/boot/app-boot/src/profile-context.ts#L52) | `DSH_TELEMETRY_DISABLED` 生成的补丁 |
| 15 | `ProfileContext` | [`packages/boot/app-boot/src/profile-context.ts:15`](../../../deepseek-harness/packages/boot/app-boot/src/profile-context.ts#L15) | launcher 交给插件树的 profile 事实 |
| 16 | `loadProfile` | [`packages/boot/app-boot/src/profile.ts:830`](../../../deepseek-harness/packages/boot/app-boot/src/profile.ts#L830) | 首次使用自动初始化 + 规范化 |
| 17 | `loadProfileDirectory` | [`packages/boot/app-boot/src/profile.ts:780`](../../../deepseek-harness/packages/boot/app-boot/src/profile.ts#L780) | 按 `dsh.profile.bundles` 顺序展开层 |
| 18 | `resolveProfileDir` | [`packages/boot/app-boot/src/profile.ts:194`](../../../deepseek-harness/packages/boot/app-boot/src/profile.ts#L194) | profile 名合法性与目录拼接 |
| 19 | `resolveBundleDir` | [`packages/boot/app-boot/src/profile.ts:753`](../../../deepseek-harness/packages/boot/app-boot/src/profile.ts#L753) | 安装锚点优先、profile 次之 |
| 20 | `bundlePatchFiles` | [`packages/boot/app-boot/src/profile.ts:55`](../../../deepseek-harness/packages/boot/app-boot/src/profile.ts#L55) | 校验 string 或 string[] 声明 |
| 21 | `bundlePatchPaths` | [`packages/boot/app-boot/src/profile.ts:70`](../../../deepseek-harness/packages/boot/app-boot/src/profile.ts#L70) | 声明解析成绝对 patch 路径 |
| 22 | `initProfile` | [`packages/boot/app-boot/src/profile.ts:227`](../../../deepseek-harness/packages/boot/app-boot/src/profile.ts#L227) | 写 manifest / patch 模板 / pnpm 配置 |
| 23 | `removeLinkProjections` | [`packages/boot/app-boot/src/profile.ts:258`](../../../deepseek-harness/packages/boot/app-boot/src/profile.ts#L258) | 清理 0.1.5 遗留投影链 |
| 24 | `composeEntries` | [`packages/boot/app-boot/src/profile.ts:857`](../../../deepseek-harness/packages/boot/app-boot/src/profile.ts#L857) | 与 boot 同一次 `applyEntryPatches` |
| 25 | `bundlePatchPaths` | [`packages/boot/app-boot/src/profile.ts:70`](../../../deepseek-harness/packages/boot/app-boot/src/profile.ts#L70) | H-PROFILE-TO-BUNDLE 落点 |
| 26 | `assertBundlePlatform` | [`packages/boot/app-boot/src/bundle-platform.ts:27`](../../../deepseek-harness/packages/boot/app-boot/src/bundle-platform.ts#L27) | `dsh.bundle.platforms` 主机准入 |
| 27 | `createRuntimeResolution` | [`packages/boot/app-boot/src/profile.ts:415`](../../../deepseek-harness/packages/boot/app-boot/src/profile.ts#L415) | 启动前计算不可变包解析表 |
| 28 | `PluginPackages` | [`packages/boot/app-boot/src/profile-resolution/service.ts:60`](../../../deepseek-harness/packages/boot/app-boot/src/profile-resolution/service.ts#L60) | 安装 Node ESM/CJS 解析拦截 |
| 29 | `installRuntimeInterception` | [`packages/boot/app-boot/src/profile-resolution/resolver.ts:858`](../../../deepseek-harness/packages/boot/app-boot/src/profile-resolution/resolver.ts#L858) | 拦截实现 |
| 30 | `prepareProfilePatches` | [`packages/boot/app-boot/src/compatibility-preflight.ts:180`](../../../deepseek-harness/packages/boot/app-boot/src/compatibility-preflight.ts#L180) | 挂载前把被拒行改成 disabled |
| 31 | `prepareProfileEntries` | [`packages/boot/app-boot/src/compatibility-preflight.ts:74`](../../../deepseek-harness/packages/boot/app-boot/src/compatibility-preflight.ts#L74) | 行级准入（含 preset 行） |
| 32 | `boot` | [`packages/boot/app-boot/src/index.ts:1353`](../../../deepseek-harness/packages/boot/app-boot/src/index.ts#L1353) | exit_anchor；挂 Loader 并等收敛 |
| 33 | `mountRootInclude` | [`packages/boot/app-boot/src/index.ts:762`](../../../deepseek-harness/packages/boot/app-boot/src/index.ts#L762) | 建立 `cordis:include` 根 entry |
| 34 | `auditStartupEntries` | [`packages/boot/app-boot/src/index.ts:1305`](../../../deepseek-harness/packages/boot/app-boot/src/index.ts#L1305) | 必需行未激活则抛 StartupError |
| 35 | `requiredStartupEntryIds` | [`packages/boot/app-boot/src/index.ts:1053`](../../../deepseek-harness/packages/boot/app-boot/src/index.ts#L1053) | 十个股必需行 id |
| 36 | `loadLayeredEnv` | [`packages/boot/app-boot/src/index.ts:261`](../../../deepseek-harness/packages/boot/app-boot/src/index.ts#L261) | 三层环境快照 |
| 37 | `loadOptionalPatches` | [`packages/boot/app-boot/src/index.ts:535`](../../../deepseek-harness/packages/boot/app-boot/src/index.ts#L535) | 缺失即「无此层」 |
| 38 | `loadOverlayPatches` | [`packages/boot/app-boot/src/index.ts:555`](../../../deepseek-harness/packages/boot/app-boot/src/index.ts#L555) | 缺失即配置错误 |
| 39 | `parsePatchList` | [`packages/boot/app-boot/src/index.ts:590`](../../../deepseek-harness/packages/boot/app-boot/src/index.ts#L590) | 顶层数组校验 + 插入路径转 file URL |
| 40 | `renderConfigDump` | [`packages/boot/app-boot/src/index.ts:650`](../../../deepseek-harness/packages/boot/app-boot/src/index.ts#L650) | 按层前缀快照做来源归因 |
| 41 | `runDumpConfig` | [`apps/cli/src/dump-config.ts:32`](../../../deepseek-harness/apps/cli/src/dump-config.ts#L32) | `--dump-config` 入口 |
| 42 | `collectConfigDumpLayers` | [`apps/cli/src/dump-config.ts:51`](../../../deepseek-harness/apps/cli/src/dump-config.ts#L51) | dump 的四层标签化 |
| 43 | `runDumpConfigSchema` | [`apps/cli/src/dump-config-schema.ts:25`](../../../deepseek-harness/apps/cli/src/dump-config-schema.ts#L25) | `--dump-config-schema` 入口 |
| 44 | `runPlugin` | [`apps/cli/src/plugin.ts:71`](../../../deepseek-harness/apps/cli/src/plugin.ts#L71) | `dsh plugin` 转发 pnpm |
| 45 | `createProcessShutdown` | [`apps/cli/src/process-shutdown.ts:22`](../../../deepseek-harness/apps/cli/src/process-shutdown.ts#L22) | 有界退出控制器 |
| 46 | `reportStartupFailure` | [`apps/cli/src/startup-diagnostics.ts:34`](../../../deepseek-harness/apps/cli/src/startup-diagnostics.ts#L34) | 摘要 + `logs/` 全量报告 |
| 47 | `PROFILE_TEMPLATES` | [`packages/util/official-bundles/src/bundles.ts:10`](../../../deepseek-harness/packages/util/official-bundles/src/bundles.ts#L10) | 五套 shipped profile 的 bundle 列表 |
| 48 | `DEFAULT_PROFILE_BUNDLES` | [`packages/util/official-bundles/src/bundles.ts:48`](../../../deepseek-harness/packages/util/official-bundles/src/bundles.ts#L48) | 无模板时的默认（仅 base） |
| 49 | `DshBundleManifest` | [`packages/util/package-manifest/src/types.ts:71`](../../../deepseek-harness/packages/util/package-manifest/src/types.ts#L71) | `dsh.bundle` 声明形状 |
| 50 | `DshProfileManifest` | [`packages/util/package-manifest/src/types.ts:81`](../../../deepseek-harness/packages/util/package-manifest/src/types.ts#L81) | `dsh.profile` 只有 `bundles` |
| 51 | `resolveDshHome` | [`packages/util/home-paths/src/index.ts:135`](../../../deepseek-harness/packages/util/home-paths/src/index.ts#L135) | 家目录解析优先级 |
| 52 | `Include` | [`vendor/include/src/index.ts:238`](../../../deepseek-harness/vendor/include/src/index.ts#L238) | vendored `cordis:include` 插件 |
| 53 | `_assignIds` | [`vendor/include/src/index.ts:621`](../../../deepseek-harness/vendor/include/src/index.ts#L621) | 给匿名行补稳定 id |
| 54 | `_scheduleApply` | [`vendor/include/src/index.ts:664`](../../../deepseek-harness/vendor/include/src/index.ts#L664) | 组合并推给 Loader 根组 |
| 55 | `applyPatches` | [`vendor/include/src/patch.ts:105`](../../../deepseek-harness/vendor/include/src/patch.ts#L105) | 唯一 patch 算法（`applyEntryPatches` 别名 @ [`vendor/include/src/index.ts:16`](../../../deepseek-harness/vendor/include/src/index.ts#L16)） |
| 56 | `insert` | [`vendor/include/src/patch.ts:140`](../../../deepseek-harness/vendor/include/src/patch.ts#L140) | 插入新行的分支起点（`clone` 后 push 进 `data` 或目标 group 的 `config`） |
| 57 | `target[key]` | [`vendor/include/src/patch.ts:168`](../../../deepseek-harness/vendor/include/src/patch.ts#L168) | 整键赋值——`config` 被整体替换，不深合并 |
| 58 | `EntryGroup.update` | [`vendor/loader/src/config/group.ts:86`](../../../deepseek-harness/vendor/loader/src/config/group.ts#L86) | 树 diff：增/删 entry |
| 59 | `EntryGroup.create` | [`vendor/loader/src/config/group.ts:26`](../../../deepseek-harness/vendor/loader/src/config/group.ts#L26) | 新 entry 落 options |
| 60 | `Entry.update` | [`vendor/loader/src/config/entry.ts:138`](../../../deepseek-harness/vendor/loader/src/config/entry.ts#L138) | 无 fiber 时转 `init()` |
| 61 | `Entry._init` | [`vendor/loader/src/config/entry.ts:263`](../../../deepseek-harness/vendor/loader/src/config/entry.ts#L263) | 导入模块并挂插件 |
| 62 | `RegistryService.plugin` | [`vendor/cordis/src/registry.ts:316`](../../../deepseek-harness/vendor/cordis/src/registry.ts#L316) | 创建 fiber（Cordis 内核侧） |
| 63 | `provideCmdline` | [`packages/boot/cmdline/src/index.ts:84`](../../../deepseek-harness/packages/boot/cmdline/src/index.ts#L84) | 应用参数快照注入点 |
| 64 | `resolveDesktopPaths` | [`apps/desktop/src/paths.ts:17`](../../../deepseek-harness/apps/desktop/src/paths.ts#L17) | desktop profile 的锁定目录 |
| 65 | `DESKTOP_BUNDLES` | [`apps/desktop/src/project-manager.ts:32`](../../../deepseek-harness/apps/desktop/src/project-manager.ts#L32) | desktop = web 栈 + host bundle |
| 66 | `runProfile` | [`apps/desktop-host/src/index.ts:57`](../../../deepseek-harness/apps/desktop-host/src/index.ts#L57) | 应用私有 profile 走同一个 runProfile |

## 5. 边界说明

这条流程**整条都在一个进程内**：`runCli` → `runProfile` → `boot` → `Include` → `Loader` → `Fiber` 全是同一 Node 进程的普通函数调用与 Cordis 事件，边界只有两处值得点名：

| 边界 | 两侧符号 | 类型 | 说明 |
|---|---|---|---|
| launcher ↔ 包管理器 | `runPlugin` @ [`apps/cli/src/plugin.ts:71`](../../../deepseek-harness/apps/cli/src/plugin.ts#L71) → `runProfilePnpm` @ [`packages/boot/plugin-manager/src/operations.ts:305`](../../../deepseek-harness/packages/boot/plugin-manager/src/operations.ts#L305) | **subprocess**（`execa`，[`operations.ts:386`](../../../deepseek-harness/packages/boot/plugin-manager/src/operations.ts#L386)） | `dsh plugin` 把参数转发给 pnpm；`desktop` 分支额外持文件锁（[`plugin.ts:94-97`](../../../deepseek-harness/apps/cli/src/plugin.ts#L94-L97)） |
| launcher ↔ 应用插件 | `boot` 的 `prepare` 回调 @ [`apps/cli/src/profile-boot.ts:335`](../../../deepseek-harness/apps/cli/src/profile-boot.ts#L335) → `provideCmdline` @ [`packages/boot/cmdline/src/index.ts:84`](../../../deepseek-harness/packages/boot/cmdline/src/index.ts#L84) | 同进程服务注入 | 应用参数以不可变快照进入 `ctx.cmdlineArgs`，不经过 argv 二次解析 |
| Electron ↔ Desktop Host | `process.send({ type: 'ready', url, injections })` @ [`apps/desktop-host/src/index.ts:179`](../../../deepseek-harness/apps/desktop-host/src/index.ts#L179)；`process.on('message', ...)` @ `:94` | **Node IPC** | desktop-host 是子进程；`args: ['--no-open','--host','127.0.0.1','--port','0']` 由它写死（`:62`） |
| Host ↔ 浏览器 | 本流程只负责启动到 Web profile；RPC/流式属 FLOW-10 | **HTTP / WebSocket** | 此处不展开 |
| SDK / ACP 应用 ↔ 客户端 | `sdk-jsonrpc-server` 行（[`packages/bundle/sdk-app/cordis.patch.yml:21`](../../../deepseek-harness/packages/bundle/sdk-app/cordis.patch.yml#L21)）、`acp` 行（[`packages/bundle/acp-app/cordis.patch.yml:15`](../../../deepseek-harness/packages/bundle/acp-app/cordis.patch.yml#L15)） | **stdio（JSON-RPC / ACP）** | stdout 归协议所有，launcher 不写 stdout |
| headless ↔ 调用者 | `headless-runner` 行 @ [`packages/bundle/headless/cordis.patch.yml:23`](../../../deepseek-harness/packages/bundle/headless/cordis.patch.yml#L23) | **stdin/stdout** | 一次性任务，结果走 stdout，推理增量走 stderr |

值得强调：`boot` 也被非 CLI 嵌入方直接调用，例如 [`packages/experimental/webworker-runtime/src/worker-host.ts:241`](../../../deepseek-harness/packages/experimental/webworker-runtime/src/worker-host.ts#L241)（**experimental，状态独立于交付**）就自己拼 `patches` 后调 `appBoot.boot(...)`；这正说明本流程的「YAML → 插件树」机制与 `dsh` CLI 是解耦的。

## 6. 与其他流程的衔接

- `H-BOOT-TO-TREE` → FLOW-02：本流程把「profile + 四层 patch」交到 `boot`（[`packages/boot/app-boot/src/index.ts:1353`](../../../deepseek-harness/packages/boot/app-boot/src/index.ts#L1353)），从此处起 Context/Fiber/Service/effect 的语义归 FLOW-02。本文只在 3.6 追到 `RegistryService.plugin` 创建 fiber 为止，`Fiber` 内部如何 `apply`、如何回滚不在此展开。
- `H-PROFILE-TO-BUNDLE` → FLOW-12：profile 只声明 bundle 列表，bundle 用 `dsh.bundle.patch` 提供行。本流程保证「数组形式的有序 patch」被逐文件读取（`bundlePatchPaths` @ [`packages/boot/app-boot/src/profile.ts:70`](../../../deepseek-harness/packages/boot/app-boot/src/profile.ts#L70)），bundle 内部行语义、打包与发布归 FLOW-12。
- `H-CMD-TO-PROFILE` → FLOW-10：命令模式选定 profile 后进入 `runProfile`（[`apps/cli/src/profile-boot.ts:281`](../../../deepseek-harness/apps/cli/src/profile-boot.ts#L281)）；Web profile 之后如何起 HTTP/WebSocket 服务归 FLOW-10。

## 7. open_questions

1. `resolveConfigPath`（[`packages/boot/app-boot/src/index.ts:107`](../../../deepseek-harness/packages/boot/app-boot/src/index.ts#L107)，`DSH_SNAPSHOT=replay` 时把 `cordis.yml` 换成 `cordis.snapshot.yml`）在 `apps/` 下**没有生产调用者**，只有 `packages/boot/app-boot/tests/` 与若干 subagent 测试 fixture 调用。谁在生产路径上使用 replay、`DSH_SNAPSHOT` 由谁设置，本树内查不到。
2. [`apps/desktop-host/src/index.ts:25`](../../../deepseek-harness/apps/desktop-host/src/index.ts#L25) 先 `receiveDesktopSecret(process)` 再 boot；密钥的 IPC 传输与鉴权细节属于 FLOW-12 范围，本文只登记「boot 前必须先拿到密钥」这一顺序事实，未验证无密钥时 `boot` 是否可达。
3. 除 `desktop` 之外是否还有其它「应用私有 profile」（不经 `PROFILE_TEMPLATES`）：本文只在 `apps/desktop/src/project-manager.ts` 扫到一处构造 6 号 bundle 列表；`apps/` 下其它 app 是否也构造 profile 未逐个确认。
4. `--dump-config` 的输出与真实挂载树在「被兼容性策略拒绝的行」上不一致（dump 不做 preflight，见 3.8）。本树不可执行，无法用运行方式确认「stderr 的被拒告警」与「最终树中被 disabled 的行」逐条对应。
5. `PROFILE_TEMPLATES` 之外还有 `INSTALLATION_OWNED_PROFILE_TUPLES`（[`packages/util/official-bundles/src/bundles.ts:32`](../../../deepseek-harness/packages/util/official-bundles/src/bundles.ts#L32)，只登记 `headless` 一个旧元组）与 `RETIRED_BUNDLES`；本树是 0.2.3-alpha.4，未来新增退役 bundle 时自定义 profile 的迁移行为只能从 `dropRetiredBundles`（[`packages/boot/app-boot/src/profile.ts:714`](../../../deepseek-harness/packages/boot/app-boot/src/profile.ts#L714)）读到「按集合过滤并回写」，实际历史清单的完整性未验证。
