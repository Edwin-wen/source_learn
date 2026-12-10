---
doc_id: FLOW-12
title: 工具链、扩展与平台集成
owner: flow-platform
status: done
confidence: high
source_root: /home/edwin/SourceCode/deepseek-harness
source_rev: da0d984253
scope_in: ["构建体系 tsdown/tsconfig 双面切分", "发布与 rescope/vendor 策略", "插件与 bundle 安装管理市场", "桌面 Electron 与 Node IPC", "SDK 与 Python runtime", "ACP", "MCP", "原生插件", "benchmarks 与 snapshots", "experimental 定位"]
scope_out: ["启动时 profile 装配(FLOW-01)", "运行时 RPC(FLOW-10)"]
entry_anchor: "`PluginManager` @ packages/boot/plugin-manager/src/index.ts:327"
exit_anchor: "`HarnessSdkJsonRpcServer` @ packages/sdk/server/src/server.ts:142"
handoff:
  - peer: FLOW-01
    direction: in
    anchor_id: "H-PROFILE-TO-BUNDLE"
    from: "profile 声明 bundle 列表，bundle 用 patch 文件插入行"
    to: "`bundlePatchPaths` @ packages/boot/app-boot/src/profile.ts:70"
  - peer: FLOW-04
    direction: in
    anchor_id: "H-LOG-TO-PERSIST"
    from: "会话日志落到 JSONL/SQLite 后端并做格式迁移"
    to: "`JsonlSessionPersistence` @ packages/session/session-persistence-jsonl/src/index.ts:347"
unverifiable: ["运行时行为（本树无依赖，不可执行）", "桌面打包与签名产物（本树无构建产物）", "npm 与桌面渠道的实际发布结果（无 registry/对象存储访问）"]
conflicts: []
open_questions:
  - "`releaseFamilies()` 只返回 dsh 与 vendor 两条 npm 族，`families.ts` 顶注说的第三条（native）完全落在 `node-addon-system-release.yml`，本树无脚本级声明，版本协调规则静态不可查。"
  - "`apps/desktop-publisher` 与 `apps/plugin-market-generator` 既不在 `PRODUCT_PACKAGE_POLICY`、也不进 `buildGates` 产物步骤，其发布集归属未在代码中判定。"
  - "`DesktopProjectManager` 的 `withLock` 与 `PluginManager` 的 `withFileLock(profile/package.json)` 是否锁同一目标、跨进程是否互斥，代码内看不到二者并发的实际约束。"
  - "「划进 experimental 组」与「划进产品组 optional」之间没有代码化判定，只有 `packages/experimental/README.md#status` 的散文条件。"
  - "打包版的 runtime profile resolution（不建 package link）依赖 `desktop-packages/` 与 `desktop-packages.json` 构建产物，本树无产物，运行时解析结果未验证。"
  - "各 `*.bench.ts` 的预算常量与 CI `time scale`、`benchmarks/support/machine-profiles.ts` 机器档位的一致性需逐文件核对，未在本文范围内完成。"
---

# 工具链、扩展与平台集成

## 1. 一句话总览

`dsh` 的"周边平台"不是外挂，而是同一条纪律的延伸：**构建按 Host/Client 双面切分**（`tsdown.config.ts` + `tsconfig.host.json`/`tsconfig.client.json`），**分发按三条独立发布序列**（dsh / vendor / native，`scripts/release/families.ts`），**扩展按"包→bundle→patch 行"三级落地**（`PluginManager` 只改 profile 目录里的 `package.json` 与 `pnpm-lock.yaml`），**对外只暴露四个进程间入口**（SDK stdio JSON-RPC、Python runtime wheel、ACP stdio JSON-RPC、MCP client/manager），**桌面版则是把同一份 dsh 运行时塞进签名资源、再套一层 Electron + Node IPC 的壳**，而 `experimental/` 只是一条**发布分类**、不是"未完成"标记。

## 2. 架构图

```mermaid
flowchart TB
  subgraph SRC["源码（Host 面）"]
    PKG["packages/*/*"]
    TS["tsc → lib/types"]
    TD["tsdown host 面<br/>isBuildFaceClient()"]
  end

  subgraph REL["发布（三条独立序列）"]
    FAM["releaseFamilies()"]
    PACK["packFamilyMembers()"]
    VER["verify-packed-install"]
    PUB["publishRelease()"]
  end

  subgraph EXT["扩展落地面"]
    PM["PluginManager"]
    MAN["saveManifest() / writePluginEnabled()"]
    PROF["profiles/&lt;name&gt;/package.json<br/>+ cordis.patch.yml"]
    BUN["bundle 的 cordis.patch.yml<br/>bundlePatchPaths()"]
  end

  subgraph PLAT["平台入口"]
    SDKS["HarnessSdkJsonRpcServer"]
    PY["deepseek_harness.HarnessClient"]
    ACP["apply() (acp)"]
    MCPM["McpServerManager"]
    MCPC["McpClientHost"]
    DT["DesktopProjectManager<br/>+ DesktopHostProcess"]
  end

  PKG --> TS --> TD
  TD --> FAM --> PACK --> VER --> PUB
  PM --> MAN --> PROF
  PROF --> BUN
  BUN --> PM
  SDKS -. stdio JSON-RPC .- PY
  ACP -. stdio NDJSON .- SDKS
  MCPM --> MCPC
  MCPC --> MCPM
  PM --> DT
  DT -. Node IPC .- PROF
```

> 图中每个节点都是真实符号：`isBuildFaceClient`、`releaseFamilies`、`packFamilyMembers`、`publishRelease`、`PluginManager`、`saveManifest`、`writePluginEnabled`、`bundlePatchPaths`、`HarnessSdkJsonRpcServer`、`apply`、`McpServerManager`、`McpClientHost`、`DesktopProjectManager`、`DesktopHostProcess`。

## 3. 分阶段正文

### 3.1 构建体系：为什么必须"两面切分"

**做什么。** 仓库有且只有两个 TypeScript 聚合程序：Host 面与 Client 面。根 `tsconfig.json` 是**纯 solution 文件**——`files: []` 加两条 reference，自己不形成 program：

| 文件 | 角色 | 形成 program |
|---|---|---|
| [`tsconfig.json:11`](../../../deepseek-harness/tsconfig.json#L11) | solution root，`files: []` + references | 否 |
| [`tsconfig.host.json:344`](../../../deepseek-harness/tsconfig.host.json#L344) | Host 聚合（packages、examples、tests、scripts、website） | 是 |
| [`tsconfig.client.json:59`](../../../deepseek-harness/tsconfig.client.json#L59) | Client 聚合（`packages/client/*`、`apps/web`） | 是 |

`tsdown` 的两次 pass 由 `DSH_BUILD_FACE` 环境变量选择，`isBuildFaceClient` 是唯一的开关判定点：[`tsdown.config.ts:6`](../../../deepseek-harness/tsdown.config.ts#L6) 接受 `undefined`/`'host'` 为 Host、`'client'` 为 Client，其它值直接抛错。Host pass 的 workspace 列表额外包含 `apps/desktop-host`，Client pass 不包含（[`tsdown.config.ts:21`](../../../deepseek-harness/tsdown.config.ts#L21)）。

**代码锚点。** `buildGates`（[`scripts/build.ts:132`](../../../deepseek-harness/scripts/build.ts#L132)）把整个 `build` 建成一张 gate 依赖图；`libraryBuildSteps`（[`scripts/compile-referenced-projects.ts:177`](../../../deepseek-harness/scripts/compile-referenced-projects.ts#L177)）给出顺序上的硬约束：`host-typert → host-src → host-bundle → desktop-bundle → client-src → client-bundle`，最后才是 `web`（[`scripts/build.ts:146`](../../../deepseek-harness/scripts/build.ts#L146) 把 `web` 挂到 `client-bundle` 之后）。

**为什么这么设计。** 仓库文档给的理由是 **cordis `Context` 接口在同一批 key 上被两侧用不同 service 声明合并（declaration merging）**，一个 `ts.Program` 同时看到两次合并会报冲突（`docs/development.md:57` 起的 "TypeScript project layout" 一节）。这不是口味问题——`docs/development.md` 明确写了"collision exists only inside a `ts.Program`"，所以 module resolution 可以跨面共享（根 `tsconfig.base.json` 的 `paths` 是两侧共用的解析门面），但编译单元必须分开。

第二个理由在 [`tsdown.config.ts:11`](../../../deepseek-harness/tsdown.config.ts#L11) 的注释里：`apps/desktop` 的主 bundle 要 **inline** workspace devDependencies 的 `lib/` 产物，而 tsdown 并发构建 workspace 成员且**不排序**，所以 Desktop 必须在 Host pass 之后单独一步（`build:lib:host` 把 `pnpm --filter @deepseek-ai/dsh-desktop run bundle` 排在 workspace tsdown 之后）。

**常见误解。** ① "`build:artifacts` 会做类型检查"——不会，它只编译各面的 package reference；仓库级 test/script program 的类型检查属于 `build:check`，而 `build:check` **既不会发现也不会重建缺失的构建产物**，缺失产物表现为编译器报错（`docs/development.md:57` 一节）。② "根 `tsconfig.json` 可以加 `include`"——不行，`tsconfig.base.json` 的 `paths` 会被每个 package project 继承，加 `include` 会污染全局解析门面。③ "一个包既有 Node loader entry 又有 browser entry 就该 split"——不是，普通 Client 插件在 Client phase 一次产出两个产物；真正 split 的只有七个包。

### 3.2 发布：一次发布从源码到 npm／桌面产物

**这是本节要求的 flowchart。**

```mermaid
flowchart TD
  A["源码 @ da0d984253"] --> B["pnpm run release:verify<br/>--family dsh"]
  B --> C["pnpm run build:official<br/>(buildGates + stage-dsh-docs)"]
  C --> D["pnpm run release:pack<br/>--family dsh → dist/npm"]
  C --> E["pnpm run release:pack<br/>--family vendor → dist/npm-vendor"]
  E --> F["pack Landlock entry<br/>native/system/packages/entry"]
  D --> G["release:verify-packed-install<br/>--from dist/npm --from dist/npm-vendor"]
  F --> G
  G --> H{"验证通过?"}
  H -->|否| H2["CI 失败，不上传"]
  H -->|是| I["upload-artifact: dsh-npm-tarballs"]
  I --> J["release-publish.yml<br/>release:publish --family dsh --from dist/npm"]
  J --> K["npm registry<br/>@deepseek-ai/dsh-*"]
  C --> L["apps/desktop: prepare:primary-runtime<br/>prepare:packages / prepare:dsh"]
  L --> M["Electron bundle + electron-builder<br/>asar + extraResources"]
  M --> N["签名 (macOS notarize / Windows EV)"]
  N --> O["Desktop installer (mac-arm64/mac-x64/win-x64)"]
  O --> P["desktop-publish.yml<br/>COS 上传 + 更新 feed"]
```

**做什么。** 发布被拆成**三条互不重发的序列**：`dsh`（`packages/` + `apps/`）、`vendor/`、`native/`。`releaseFamilies`（[`scripts/release/families.ts:486`](../../../deepseek-harness/scripts/release/families.ts#L486)）只返回 `[DshFamily, VendorFamily]` 两个类（`:353` 与 `:441`），native 走自己的 `node-addon-system-release.yml`。每一族有自己的版本基线、tag 前缀和发布集，因此"发一个不会重发另一个"。

**为什么要分成"assemble"和"publish"两步。** `pack.ts` 顶部的模块注释写得很直白：release 命令是**发布边界**——它不带凭据跑完，从同一个 commit 产出全部 tarball，然后把**那批字节**原样交给发布步骤。`publishRelease`（[`scripts/release/publish.ts:178`](../../../deepseek-harness/scripts/release/publish.ts#L178)）的判据是**逐包对 registry 判定**，不是读一份"这次发什么"的清单：registry 没有该版本就发；已有且 tarball integrity 相同就跳过；已有但 integrity 不同就**失败**（说明内容变了却没升版本）。"integrity 相同即跳过"正是发布步骤可以安全重放的原因。

**rescope 与 vendor。** `vendor/` 是 pin 住的上游源码副本（manifest 在 `vendor/README.md`），发布时统一改到 `@deepseek-ai` scope，因为**每个 harness 包都把框架声明为 peerDependency**——按上游名发布等于在 registry 上抢注它们。改名由 `scripts/rescope-vendor.ts` 单一持有（`rescopeText` @ [`scripts/rescope-vendor.ts:667`](../../../deepseek-harness/scripts/rescope-vendor.ts#L667)），`docs/rescope.md` 只是映射表；代码里 `--apply` / `--reverse` 双向可逆，`rescope-vendor:check` 跑在 hygiene gate 里。注意 rescope **不动**目录名、上游版本、依赖范围、`cordis:` builtin 前缀、`cordis.yml` 配置族名和产品层标识符（如 preset ID、locale key）。

**常见误解。** ① "改 scope 只是改 import"——`docs/rescope.md` 明确记录了它同时改 `package.json` 依赖 key、`cordis.yml` 的 plugin `name:`、typed-event 的 `declare module`，但不改上游 runtime 标识（如 Schemastery 的 `Symbol.for('schemastery')`）。② "重新跑一次 publish 是危险的"——恰恰相反，integrity 相同即跳过是设计目标。③ "`release:pack` 可以跳过 build"——不行，`packFamilyMembers` 会 `requireBuildProducts`，`@deepseek-ai/dsh` 还要求 `docs/` 已被 `--stage-dsh-docs` 铺好。

### 3.3 插件与 bundle：`dsh plugin add` 到底改了什么

**做什么。** 这里要区分两条路径，它们改的文件不同：

| 路径 | 入口 | 磁盘写入 | 回滚 |
|---|---|---|---|
| CLI `dsh plugin add` | `runPlugin` @ [`apps/cli/src/plugin.ts:71`](../../../deepseek-harness/apps/cli/src/plugin.ts#L71) | `package.json` + `pnpm-lock.yaml`（+ 可选 `bin/pnpm.mjs` 自己的 store） | `runProfilePnpm` 用 `restore()` 写回两个文件并**重装** `node_modules` |
| 服务 `installBundle` | `PluginManager.installBundle` @ [`packages/boot/plugin-manager/src/index.ts:1046`](../../../deepseek-harness/packages/boot/plugin-manager/src/index.ts#L1046) | 同上 + `dsh.profile.bundles` 数组 | `restoreFiles()` 写回 `package.json`/`pnpm-lock.yaml`；激活失败可能保留依赖与选择 |

**关键事实一：改动的是"哪个 profile"。** 由 `--profile <name>` 决定；profile 目录是 `$DSH_HOME/profiles/<name>`（`resolveProfileDir` @ [`packages/boot/app-boot/src/profile.ts:194`](../../../deepseek-harness/packages/boot/app-boot/src/profile.ts#L194)）。`plugin` 子命令在 [`apps/cli/src/args.ts:197`](../../../deepseek-harness/apps/cli/src/args.ts#L197) 定义，它 `.passThroughOptions()` 且 `.allowUnknownOption()`，把剩余参数**原样转发给 pnpm**，所以 `dsh plugin add x` 实际是 `pnpm add x`，cwd 是 profile 目录（`anchorPathSpec` @ [`packages/boot/plugin-manager/src/operations.ts:69`](../../../deepseek-harness/packages/boot/plugin-manager/src/operations.ts#L69) 把相对的 `./`/`../` 规格按**调用者** cwd 绝对化，而非 profile 目录）。

**关键事实二：`add` 成功后 `dsh.profile.bundles` 会被自动追加。** `runProfilePnpm` 在 pnpm 成功后调用内部 `reconcile(before, dir, anchor, options)`（[`packages/boot/plugin-manager/src/operations.ts:96`](../../../deepseek-harness/packages/boot/plugin-manager/src/operations.ts#L96)）：遍历本次新增的 direct dependency，没有 `dsh.bundle` 的只打一行 warning（"installed as a plain dependency, not a profile layer"），有 bundle 的校验平台、**试加载它的 patch 文件**，然后 push 进 `bundles` 并用 `saveManifest`（`:91`，内部是 `writeFileAtomic`）落盘。若平台不支持，返回 `unsupported` 而非保存——"installed dependencies remain; bundle selection is unchanged"。

**关键事实三：回滚是**两段式**的，且 `node_modules` 也要修。** 第一段在 `installBundle` 的 catch 里：`await this.restoreFiles(files)`（[`packages/boot/plugin-manager/src/index.ts:1170`](../../../deepseek-harness/packages/boot/plugin-manager/src/index.ts#L1170)），`files` 来自 `readRestoredFiles()`（`:1329`），只含 `RESTORED_FILES`（`:102`，即 `package.json` 与 `pnpm-lock.yaml`）。第二段在 `runProfilePnpm` 里更彻底：当**安装后的兼容性检查**在 pnpm 已替换完 node_modules 之后才拒绝时，它 `await restore()` 两个文件，再跑一次 `pnpm install --frozen-lockfile`（原本没有 lockfile 则 `--config.lockfile=false`）来把 node_modules 也修回去（`packages/boot/plugin-manager/src/operations.ts` 中 `restore()` 与其后的 `repairing = execa(...)` 块）。

**关键事实四：不是所有东西都会回滚。** `RESTORED_FILES` 只有两个文件，`pnpm-workspace.yaml` **不在恢复集内**——注释直接说明这是有意的（"pnpm-workspace.yaml is not restored, so the names it left undecided... are offered for approval"）。所以一次失败安装可能留下 `allowBuilds` 的待决条目，它们作为 `result.pendingBuilds` 交回给调用者审批（`approveBuilds` @ [`packages/boot/plugin-manager/src/build-approval.ts:90`](../../../deepseek-harness/packages/boot/plugin-manager/src/build-approval.ts#L90)）。下载进 pnpm store 的包也不会被删。

**关键事实五：并发靠文件锁 + 运行记录。** `change()`（[`packages/boot/plugin-manager/src/index.ts:1437`](../../../deepseek-harness/packages/boot/plugin-manager/src/index.ts#L1437)）把所有管理操作包在 `withFileLock(join(profile.dir, 'package.json'))` 里；跨进程的更硬保证来自 `.plugin-manager/run.json`（`runRecordPath` @ [`operations.ts:214`](../../../deepseek-harness/packages/boot/plugin-manager/src/operations.ts#L214)）与 `activeRecordedRun`（`:232`）——若上一个操作的进程已死但 pnpm 子进程树还活着，后继者会被明确拒绝而不是硬闯。

**`list_plugins`/`install_bundle` 这些模型工具的权限。** `plugin-manager` 的 README 写明每个 tool 动作需要 `danger-full-access` 或该次调用的 approval；低 sandbox 模式下 `ask` 会走审批，`never`/拒绝/取消/通道不可用都阻止执行。

**常见误解。** ① "`plugin add` 只装包不改 profile"——它会在 `dsh.profile.bundles` 里追加（除非包没有 `dsh.bundle`）。② "失败会完全恢复"——node_modules 与 store 需要一次额外 `pnpm install` 才能修回，`pnpm-workspace.yaml` 不回滚。③ "可以用 `dsh plugin` 管理 desktop profile"——默认被 `rejectElectronProfile` 拒绝（[`apps/cli/src/args.ts:93`](../../../deepseek-harness/apps/cli/src/args.ts#L93)），只有 Desktop 自己安装的 CLI（`manageDesktopProfile === true`）才允许，且要求 profile 已由应用初始化。

### 3.4 desktop 与 desktop-host：为什么不复用 CLI 的 packages

**做什么。** 桌面版是 **Electron 外壳 + 一份完整的 dsh Web 应用**。`apps/desktop` 是 Electron 主进程/预加载/渲染层；`apps/desktop-host` 是**私有 Node-mode Host 进程**，它 `import { runProfile } from '@deepseek-ai/dsh/profile-boot'`（[`apps/desktop-host/src/index.ts:8`](../../../deepseek-harness/apps/desktop-host/src/index.ts#L8)）并 `runProfile({ profile: 'desktop', ... args: ['--no-open','--host','127.0.0.1','--port','0'] })`（同文件 `:57`）。

**两套 packages 如何隔离。** 隔离发生在**三层**，不是一层：

1. **磁盘层**：Desktop 独占 `$DSH_HOME/profiles/desktop`（`resolveDesktopPaths` @ [`apps/desktop/src/paths.ts:17`](../../../deepseek-harness/apps/desktop/src/paths.ts#L17)），与 npm CLI 的 `web`/`headless` 等 profile 目录**并列但不相交**。`DesktopProjectManager`（[`apps/desktop/src/project-manager.ts:61`](../../../deepseek-harness/apps/desktop/src/project-manager.ts#L61)）用 `DESKTOP_BUNDLES = [...WEB_PROFILE.bundles, DESKTOP_HOST_PACKAGE]`（`:32`）初始化它，即 **web 的 bundle 列表 + 一个私有 Host bundle**。
2. **包集层**：签名应用从 `resources/app.asar/dsh` 提供 dsh 与私有 Host 及其生产依赖；`desktop-packages.json`（`DESKTOP_PACKAGE_SET_FILE` @ [`apps/desktop/src/core-package-set.ts:8`](../../../deepseek-harness/apps/desktop/src/core-package-set.ts#L8)）是这批不可变 tarball 的描述符，根是 `@deepseek-ai/dsh` 与 `@deepseek-ai/dsh-desktop-host`（`:14`）。
3. **解析层**：打包版走 runtime profile resolution（不创建 package link），开发版走文件系统 link；两者都**不开** `--preserve-symlinks`，Host 与插件在同一个 Electron Node-mode 进程里跑。

**为什么要有私有的 desktop-host 而不是让 Electron 直接起 CLI。** 因为需要一条**双向私有 IPC 通道**且不能污染 CLI：`DesktopHostProcess`（[`apps/desktop/src/host-process.ts:216`](../../../deepseek-harness/apps/desktop/src/host-process.ts#L216)）用 `child_process.spawn` + `fork` 语义的 Node IPC 通道传 `starting` / `ready` / `fatal` / `shutdown-complete` / `update-tasks` / `platform-session` / `file-drag-resource` 等消息；Host 侧 `receiveDesktopSecret`（[`apps/desktop-host/src/authentication.ts:33`](../../../deepseek-harness/apps/desktop-host/src/authentication.ts#L33)）在 `starting` 之后接收一次性凭据。凭据只存在主进程内存里，**渲染进程拿不到**，而是拿到 boot data。另一个理由：`apps/desktop-host/cordis.patch.yml` 只干一件事——插入 `remote-config` 行，说明 desktop Host 需要一个默认 CLI/Web profile 里没有的配置获取能力。

**Node IPC 的边界要说清。** Node IPC（`process.send`/`process.on('message')`）只承载**引导与控制**：boot injections、就绪、致命错误、关闭、平台会话、文件拖拽资源、更新任务查询。**业务流量不走 IPC**——应用的 HTTP/WS 走被认证的 Web Host（Electron 把 HTTP 请求转发到 Host，并丢掉 `transfer-encoding`/`connection`/`keep-alive` 这类描述 Node fetch 而非资源的连接级头；WebSocket 只对自有应用窗口附带凭据）。渲染进程侧另有一套 `ipcMain.handle` 的通道，全在 `DESKTOP_IPC`（[`apps/desktop/src/ipc.ts:13`](../../../deepseek-harness/apps/desktop/src/ipc.ts#L13)）常量表里（`dsh-desktop:boot`、`dsh-desktop:file-save`、`dsh-desktop:shortcuts-*` 等）。

**常见误解。** ① "桌面版复用 CLI 的 node_modules"——不复用，它有自己的签名 package set 和自己的 pnpm（`resources/runtime/primary-runtime/dependencies/pnpm`，用 Electron Node mode 执行 `bin/pnpm.mjs`，所以包操作**不需要 PATH 上有 pnpm**）。② "desktop profile 能被普通 CLI 启动"——`rejectElectronProfile` 显式拒绝。③ "IPC 就是桌面版的 RPC"——不是，RPC 仍是 Web 层的 HTTP/WS（属于 FLOW-10），IPC 只是壳与 Host 之间的控制面。

### 3.5 SDK 与 Python runtime：给"另一个进程"用

**做什么。** SDK 家族三个包：`protocol`（线协议）、`client`（TS 客户端）、`server`（Host 侧插件）。传输是**换行分隔的 JSON-RPC 2.0 over 字节流**：有 `id`+`method` 是请求、只有 `id` 是响应、只有 `method` 是通知；畸形行被忽略，handler 失败变 error frame（`JsonRpcLineTransport` @ [`packages/sdk/protocol/src/transport.ts:65`](../../../deepseek-harness/packages/sdk/protocol/src/transport.ts#L65)）。

**入口符号链。** `dsh --profile sdk` 挂 `sdk-jsonrpc-server` 行（[`packages/bundle/sdk-app/cordis.patch.yml:21`](../../../deepseek-harness/packages/bundle/sdk-app/cordis.patch.yml#L21)），其 `apply`（[`packages/sdk/server/src/index.ts:52`](../../../deepseek-harness/packages/sdk/server/src/index.ts#L52)）取 `process.stdin`/`process.stdout`，构造 `HarnessSdkJsonRpcServer`（[`packages/sdk/server/src/server.ts:142`](../../../deepseek-harness/packages/sdk/server/src/server.ts#L142)）并在 `transport.onRequest` 里分发。`initialize` 是**就绪边界**：它先 `await ctx.get('loader')?.await()`，等整棵树 settle 才宣称 ready——注释解释了原因（MCP client 的首次工具发现可能晚于本插件激活）。

**Python 侧。** `HarnessClient`（[`python/sdk/src/deepseek_harness/client.py:45`](../../../deepseek-harness/python/sdk/src/deepseek_harness/client.py#L45)）用 `subprocess.Popen` 起子进程，`stdin/stdout` 接 JSON-RPC，`stderr` 单独线程收；`_default_launch_args`（`:610`）在没给 `dsh_bin` 时 import `deepseek_harness_runtime.resolve_bundled_launch_args`（[`python/sdk-runtime/src/deepseek_harness_runtime/__init__.py:98`](../../../deepseek-harness/python/sdk-runtime/src/deepseek_harness_runtime/__init__.py#L98)）拿随 wheel 发布的 `dsh` 可执行文件。**每次启动必须显式给 Harness home**——README 写明"Python never silently reads `~/.dsh`"。

**边界在哪。** SDK 与 ACP 都走 JSON-RPC，差别在**协议归属**与**用途**：

| 维度 | SDK | ACP |
|---|---|---|
| 协议来源 | 本仓库自定义（`@deepseek-ai/dsh-sdk-protocol`） | 外部标准 `@agentclientprotocol/sdk` 1.4.0 |
| 传输 | stdio 字节流，NDJSON | stdio NDJSON（`ndJsonStream`，[`packages/acp/acp/src/index.ts:374`](../../../deepseek-harness/packages/acp/acp/src/index.ts#L374)） |
| 面向谁 | **嵌入方**：把 dsh 当作可编程 runtime 的产品/脚本 | **自动化/multi-agent**：另一个 harness 或 agent 驱动本 harness |
| 会话模型 | 自己维护 `sessions` Map，事件按 SDK 自己的 notification 形状投影 | 标准 `session/new`、`session/list`、`session/resume`、`session/close`、`session/update` |
| 权限 | `approval/request` 走 transport 请求，客户端回 `allowed-once`/`rejected`/`cancelled` | 标准 `session/requestPermission`，**只给一次性选择**（`allow-once`/`reject-once`），永不由未知响应推断持久授权 |
| 进程退出 | `shutdown` 方法 → 写回响应 → dispose 根 fiber → exit 0 | 连接关闭/客户端断开驱动会话关闭 |

**常见误解。** ① "SDK 会帮你建工程"——不会，仓库有专门的 Agent Note 记录 SDK project toolchain 已被移除；SDK 只 drive 一个已存在的 profile。② "ACP 有 UI 概念"——没有，ACP 明确是 automation-only，presentation 与 human-interaction 留给 harness 自己的 UI 模块。③ "两者可以互换"——不能，ACP 的 `mcpServers` 参数能让客户端直接挂 MCP server，SDK 没有这个入口。

### 3.6 MCP：外部工具如何"长成"原生工具

**做什么。** 两个服务分工明确：`McpServerManager`（[`packages/mcp/mcp-manager/src/index.ts:84`](../../../deepseek-harness/packages/mcp/mcp-manager/src/index.ts#L84)）管**连接集合与生命周期**，`McpClientHost`（[`packages/mcp/mcp-client/src/host.ts:44`](../../../deepseek-harness/packages/mcp/mcp-client/src/host.ts#L44)）管**校验、挂载、探测、授权**。Manager 的 `mount` 调用 Host 的 `mount(config)`（[`host.ts:90`](../../../deepseek-harness/packages/mcp/mcp-client/src/host.ts#L90)），后者 `this.ownerContext.plugin(McpClient, config)` 把每个 server 变成一个**插件运行时**，因此 dispose 会连同其注册的工具一起回收。

**工具在哪个注册面"长成原生工具"。** 答案：**`ctx.tools`**，即 harness 的 ToolRuntime。具体路径是 `tools.ts` 的 `publicToolName(serverName, rawName)`（[`packages/mcp/mcp-client/src/tools.ts:155`](../../../deepseek-harness/packages/mcp/mcp-client/src/tools.ts#L155)）把身份 `(serverName, rawName)` 映射成模型可见名 `mcp__<serverName>__<rawName>`（并按 DeepSeek function-name 约束归一化），然后 `createMcpToolDefinition`（`:431`）造出**标准 `ToolDefinition`**（[`packages/core/tools/src/contracts.ts:57`](../../../deepseek-harness/packages/core/tools/src/contracts.ts#L57)），最后 `opts.registrar.register(ctx, definition)` → `McpStatusCell.register` 内部 `ctx.effect` 包住 `ctx.tools.register(definition)`（[`packages/mcp/mcp-client/src/status.ts:66`](../../../deepseek-harness/packages/mcp/mcp-client/src/status.ts#L66)）。所以 **MCP 工具不是特例**：它和内置工具走同一条 `ToolDefinition` 契约、同一个 `ctx.tools.register`、同一个执行管线（`tools/pre-execute`、approval、guards）。

**有一处必须点明的例外：MCP 工具默认没有 `isConcurrencySafe`。** `createMcpToolDefinition` 返回的对象里只有 `name`/`description`/`parameters`/`output`/`execute`/`projectContent`，没有 `isConcurrencySafe`。而执行管线对"没有该字段"的工具一律判为 `{ kind: 'exclusive' }`（[`packages/core/tools/src/pipeline.ts:170`](../../../deepseek-harness/packages/core/tools/src/pipeline.ts#L170) 起的 `executionMode`）。也就是说 **MCP 工具全部串行执行**，这是代码事实，不是配置问题。

**资源操作是另一条腿。** `mcp-resources` 提供三个**共享只读工具** `list_mcp_resources` / `list_mcp_resource_templates` / `read_mcp_resource`（`registerResourceTools` @ [`packages/mcp/mcp-resources/src/tools.ts:31`](../../../deepseek-harness/packages/mcp/mcp-resources/src/tools.ts#L31)），它们显式声明 `isConcurrencySafe: () => true`，且由 `McpResourceProvider` 按 server 注册/注销。

**常见误解。** ① "MCP 工具名可以反解出原始名"——不能，模块注释明确"the public name is never parsed to recover it"，raw name 只在上线时（`tools/call`）发送。② "挂载失败会留半套工具"——`tools.ts` 的 Phase 2 做了原子换generation：任一注册冲突就 `dispose` 全部已注册项并抛 `McpToolRegistrationError`，"model 要么看到完整 generation，要么一个都看不到"。③ "MCP 能在 sandbox 里跑"——MCP server 是**独立子进程或远程 HTTP**，不在 harness 的沙箱内；stdio 传输用的是 `scrubbedParentEnv()` 清洗过的环境。

### 3.7 原生插件（native/system）

**做什么。** `native/` 只有 `system/` 一个 workspace，产出 `@deepseek-ai/node-addon-system`：Linux 的 `landlock-run` 可执行文件与 POSIX `flock` 绑定。入口是 `launcherPath`（[`native/system/packages/entry/src/index.ts:69`](../../../deepseek-harness/native/system/packages/entry/src/index.ts#L69)）与 `tryLockExclusive`（[`native/system/packages/entry/src/flock.ts:46`](../../../deepseek-harness/native/system/packages/entry/src/flock.ts#L46)）。

**为什么单独成族。** 因为它是**预编译产物**：平台包内含编译好的二进制，"consumer installation never builds native code"。这也决定了它的发布必须独立于 dsh 与 vendor——`native/system` 有自己的 `Node Addon System` 与 `Node Addon System Release` workflow，按架构分别构建、打包、验证后再统一发布。入口包把平台包保留为 npm **optional dependencies**，所以 npm 只装匹配当前 OS/CPU 的那一个。

**边界。** README 说得很清楚："Landlock policy and Session lifecycle remain with callers"——这个包只提供原语，不决定策略。缺 Landlock 可执行文件时 probe 返回不可用；缺 flock 绑定时获取直接 reject，"neither path compiles or silently grants unsupported behavior"。

**常见误解。** "native 包会拖慢普通安装"——不会，它的平台包是 optional dependency，且 root `build:native-system` 只构建**当前主机**的 addon 供源码测试用。

### 3.8 benchmarks/ 与 snapshots/

**benchmarks/。** 组织原则是**按被测用户路径一个目录**，不镜像 package 树。文件名后缀区分面：Host 用 `*.bench.ts`，Client 用 `*.bench.client.ts`。`@deepseek-ai/dsh-benchmarks` 是私有 workspace，独占 benchmark-only 依赖。计时 CPU 工作在**纯 Node 的编译后 worker** 里跑（不经 TypeScript loader，runtime import 必须解析到 `lib/`）。每个有预算的 wall-clock 端点都必须先 `recordTimings`（[`benchmarks/support/scaling-report.ts:76`](../../../deepseek-harness/benchmarks/support/scaling-report.ts#L76)），整进程峰值 RSS 给 `recordPeakMemory`（`:99`）；预算由**reviewed source 常量**决定，环境变量不得覆盖。

**snapshots/。** 只放"committed session JSONL 既是 replay 输入又是 expected 输出"的测试；其它 expected output 留在各自 owner 目录。每个场景经 `dsh` CLI + shipped profile 启动，不得新增第二个应用入口。文件名有严格规则（`session[.vN].jsonl` / `session.<ordinal>[.vN].jsonl`，v0 省略 `.v0`），replay/record/refresh 选数值最大的那一代，且**record/refresh 从不重命名或删除已提交的代**。

**常见误解。** ① "benchmark 是单元测试"——不是，它测的是跨 package 所有的用户路径，且失败会**整体重跑一次**（一次慢测量有第二次机会，真实回归两次都失败）。② "snapshot 可以随手重录"——`snapshots/AGENTS.md` 要求每份 JSONL/prompt/schema/protocol/UI/workspace diff 都要 review 后才提交。

### 3.9 experimental/ 的定位与判定

**做什么。** `experimental` **不是成熟度标记**，而是一条关于**产品支持承诺**的声明：完整公共契约仍在评估中、不是产品支持承诺，行为或 API 可能变、能力可能被撤；但工程、安全、文档、测试、已发布数据的义务**一条都不减**。

**"什么时候算进主线"的判定在哪个文件。** 三处，分工明确：

| 判定 | 文件 | 作用 |
|---|---|---|
| 命名与发布策略 | [`scripts/experimental-package-policy.ts:8`](../../../deepseek-harness/scripts/experimental-package-policy.ts#L8) (`EXPERIMENTAL_PACKAGE_NAME_EXCEPTIONS`) | 允许不带 `experimental-` 前缀的目录白名单；新包必须登记 |
| 是否公开 | [`scripts/experimental-package-policy.ts:145`](../../../deepseek-harness/scripts/experimental-package-policy.ts#L145) (`isPublicExperimentalPackageDirectory`) | 默认进 dsh 发布族；`PRIVATE_EXPERIMENTAL_PACKAGE_DIRECTORIES` 里的保持 private |
| 产品用途或显式分类 | [`scripts/product-package-policy.ts:18`](../../../deepseek-harness/scripts/product-package-policy.ts#L18) (`PRODUCT_PACKAGE_POLICY`) | 非 experimental 包必须"有产品用途"或在此显式声明非默认角色 |

执行者是 `verifyProductUse`（[`scripts/verify-product-use.ts:59`](../../../deepseek-harness/scripts/verify-product-use.ts#L59)），它从 `PROFILES = ['acp','web','headless','sdk','sdk-minimal']`（`:18`）出发算**有效运行时可达性**，把包分为 `defaultPackages` 与 `optionalPackages`，并对未声明或过期的策略报错。

**晋升条件（README 原文语义）。** 需要：一个**具名产品角色**、有文档的公共行为与限制、**当前有真实消费者**、发布内容、测试证据；然后**把包移到产品组并同步更新受影响的消费者**。不带前缀的包晋升后保留 npm 名并离开 `EXPERIMENTAL_PACKAGE_NAME_EXCEPTIONS`。

**实验性状态与"可选交付"正交。** README 明确写 "Neither describes maturity; publication, default installation, and GUI visibility do not determine maturity either"。所以"默认关闭"（optional）和"实验性"是两个维度，不能互推。

**常见误解。** ① "进了 experimental 就可以不写测试/文档"——`packages/experimental/AGENTS.md` 明令"Experimental status does not relax engineering, security, documentation, lifecycle, testing, or snapshot requirements"。② "发布到 npm 就等于晋升"——恰恰相反，README 说"Publishing an experimental package does not promote it or add a stability promise"。③ "release 包可以依赖 experimental 包"——不行，`verifyInstalledProductIsolation`（[`scripts/release/installed-product-isolation.ts:23`](../../../deepseek-harness/scripts/release/installed-product-isolation.ts#L23)）会从安装态 entry 的可达图里拒绝 experimental 依赖，`OPTIONAL_BUNDLES`（[`packages/util/official-bundles/src/bundles.ts:58`](../../../deepseek-harness/packages/util/official-bundles/src/bundles.ts#L58)）里的随包可选 bundle 是唯一豁免（且必须真实存在）。

### 3.10 四个外部入口的横向对照

按要求，四个入口各自一张小表：**入口符号 | 传输 | 谁调用 | 权限模型**。

**SDK（TypeScript 与 Python 同一协议）**

| 入口符号 | 传输 | 谁调用 | 权限模型 |
|---|---|---|---|
| `HarnessSdkJsonRpcServer` @ [`packages/sdk/server/src/server.ts:142`](../../../deepseek-harness/packages/sdk/server/src/server.ts#L142) | stdio 字节流，换行分隔 JSON-RPC 2.0 | 任意宿主进程：`HarnessClient`（TS）或 Python `HarnessClient` | 默认**不拦截**审批；`initialize` 传 `approvalRequests: true` 后，`approval/request` 转为向客户端发协议请求，客户端必须回 `allowed-once`/`rejected`/`cancelled`，其它值按类型错误拒绝（[`server.ts:181`](../../../deepseek-harness/packages/sdk/server/src/server.ts#L181) 起的 handler）。未开启时既有审批回答者继续生效 |

**Python runtime**

| 入口符号 | 传输 | 谁调用 | 权限模型 |
|---|---|---|---|
| `HarnessClient` @ [`python/sdk/src/deepseek_harness/client.py:45`](../../../deepseek-harness/python/sdk/src/deepseek_harness/client.py#L45) | 子进程 stdio（`Popen` 的 stdin/stdout 管道，stderr 单独线程） | Python 宿主代码；`HarnessConfig` 暴露 `profile`/`patches`/`dsh_home` | 与 SDK 完全同一套：权限由**选择哪个 profile** 与 `resume_session(..., {"permission_mode": ...})` 决定（`resume_session` 的 docstring 写明"Omit options to retain saved permissions"）。SDK 自身不新增权限层，且**永不隐式读 `~/.dsh`** |

**ACP**

| 入口符号 | 传输 | 谁调用 | 权限模型 |
|---|---|---|---|
| `apply` @ [`packages/acp/acp/src/index.ts:96`](../../../deepseek-harness/packages/acp/acp/src/index.ts#L96) | stdio NDJSON（`ndJsonStream`，测试可注入 `config.stream`） | 外部 ACP 客户端，例如仓库内的 `subagent/subagent-acp` | `session/requestPermission` 只提供 `allow-once` / `reject-once` 两个选项；`cancelled` 结果原样传递；**不把未知响应推断为持久授权**（`:158` 起的 `approval/request` 处理器注释明说 "never infers a durable grant from an unknown client response"） |

**MCP**

| 入口符号 | 传输 | 谁调用 | 权限模型 |
|---|---|---|---|
| `McpClientHost` @ [`packages/mcp/mcp-client/src/host.ts:44`](../../../deepseek-harness/packages/mcp/mcp-client/src/host.ts#L44) | 子进程 stdio（`StdioClientTransport`）或 Streamable HTTP（`StreamableHTTPClientTransport`） | `McpServerManager`（配置/设置面）与任何调用 `ctx.mcpClientHost` 的管理插件 | MCP server 运行在 harness 沙箱**之外**，工具调用本身**不经过** `approval/request`；治理手段是 ① 配置面的显式启用（`servers` 字典）② 凭据模板与 OAuth（`hasOAuthWithAuthorizationHeader` 禁止 OAuth 与 Authorization 头并存）③ 工具注册在 `ctx.tools` 上，因此**受 ToolRuntime 的 policy/guards 管线约束**，但不受沙箱约束 |

> 四者的共同点：**没有一个是"绕过 harness"的后门**——SDK/ACP 走的是同一个 `dsh` 启动器与同一套 profile，MCP 的工具最终落在同一个 `ctx.tools` 注册面。

## 4. 锚点表

| # | 符号 | 位置 | 说明 |
|---|------|------|------|
| 1 | `PluginManager` | [`packages/boot/plugin-manager/src/index.ts:327`](../../../deepseek-harness/packages/boot/plugin-manager/src/index.ts#L327) | 插件管理服务（`ctx.pluginManager`），profile 包与 composition 的唯一写入者 |
| 2 | `installBundle` | [`packages/boot/plugin-manager/src/index.ts:1046`](../../../deepseek-harness/packages/boot/plugin-manager/src/index.ts#L1046) | 服务侧安装：preflight → pnpm add → 校验 → 选 bundle → reload |
| 3 | `removeBundle` | [`packages/boot/plugin-manager/src/index.ts:1225`](../../../deepseek-harness/packages/boot/plugin-manager/src/index.ts#L1225) | 移除：先取消选择、检查 bundle-in-use，再 `pnpm remove` |
| 4 | `change` | [`packages/boot/plugin-manager/src/index.ts:1437`](../../../deepseek-harness/packages/boot/plugin-manager/src/index.ts#L1437) | 所有管理操作的公共骨架：文件锁 + 结果归档 + `diskState()` 比对 |
| 5 | `RESTORED_FILES` | [`packages/boot/plugin-manager/src/index.ts:102`](../../../deepseek-harness/packages/boot/plugin-manager/src/index.ts#L102) | 失败时被恢复的**只有** `package.json` 与 `pnpm-lock.yaml` |
| 6 | `readRestoredFiles` | [`packages/boot/plugin-manager/src/index.ts:1329`](../../../deepseek-harness/packages/boot/plugin-manager/src/index.ts#L1329) | 安装前快照两个文件的原文（不存在记为 undefined） |
| 7 | `restoreFiles` | [`packages/boot/plugin-manager/src/index.ts:1339`](../../../deepseek-harness/packages/boot/plugin-manager/src/index.ts#L1339) | 写回快照；`undefined` 表示删除 |
| 8 | `diskState` | [`packages/boot/plugin-manager/src/index.ts:1526`](../../../deepseek-harness/packages/boot/plugin-manager/src/index.ts#L1526) | 判定 `result.changed` 的四个文件（含 `cordis.patch.yml`、`compatibility.json`） |
| 9 | `runProfilePnpm` | [`packages/boot/plugin-manager/src/operations.ts:305`](../../../deepseek-harness/packages/boot/plugin-manager/src/operations.ts#L305) | 真正执行 pnpm 的地方；preflight、日志、restore、reconcile 都在此 |
| 10 | `runPluginCommand` | [`packages/boot/plugin-manager/src/operations.ts:597`](../../../deepseek-harness/packages/boot/plugin-manager/src/operations.ts#L597) | CLI 入口：拿文件锁、必要时 `initProfile`、再交给 `runProfilePnpm` |
| 11 | `reconcile` | [`packages/boot/plugin-manager/src/operations.ts:96`](../../../deepseek-harness/packages/boot/plugin-manager/src/operations.ts#L96) | 把新增的 bundle 依赖追加进 `dsh.profile.bundles` |
| 12 | `saveManifest` | [`packages/boot/plugin-manager/src/operations.ts:91`](../../../deepseek-harness/packages/boot/plugin-manager/src/operations.ts#L91) | 原子写 profile `package.json` |
| 13 | `anchorPathSpec` | [`packages/boot/plugin-manager/src/operations.ts:69`](../../../deepseek-harness/packages/boot/plugin-manager/src/operations.ts#L69) | 把相对 spec 按**调用者** cwd 绝对化 |
| 14 | `runRecordPath` | [`packages/boot/plugin-manager/src/operations.ts:214`](../../../deepseek-harness/packages/boot/plugin-manager/src/operations.ts#L214) | `.plugin-manager/run.json`：跨进程的 pnpm 运行记录 |
| 15 | `activeRecordedRun` | [`packages/boot/plugin-manager/src/operations.ts:232`](../../../deepseek-harness/packages/boot/plugin-manager/src/operations.ts#L232) | 拒绝在"上一个仍在跑的 pnpm 树"上并发操作 |
| 16 | `writePluginEnabled` | [`packages/boot/plugin-manager/src/patch.ts:25`](../../../deepseek-harness/packages/boot/plugin-manager/src/patch.ts#L25) | 注释保留式改写 `cordis.patch.yml` 里的 `disabled` |
| 17 | `flatten` | [`packages/boot/plugin-manager/src/patch.ts:12`](../../../deepseek-harness/packages/boot/plugin-manager/src/patch.ts#L12) | 只展平 patch composer 可寻址的 group |
| 18 | `approveBuilds` | [`packages/boot/plugin-manager/src/build-approval.ts:90`](../../../deepseek-harness/packages/boot/plugin-manager/src/build-approval.ts#L90) | 把待决 `allowBuilds` 键置为 `true` |
| 19 | `installPluginReference` | [`packages/boot/plugin-manager/src/plugin-reference.ts:229`](../../../deepseek-harness/packages/boot/plugin-manager/src/plugin-reference.ts#L229) | 把插件引用（`@plugin` 语法）接进 manager |
| 20 | `runPlugin` | [`apps/cli/src/plugin.ts:71`](../../../deepseek-harness/apps/cli/src/plugin.ts#L71) | `dsh plugin` 的 CLI 实现；desktop profile 走独立锁路径 |
| 21 | `rejectElectronProfile` | [`apps/cli/src/args.ts:93`](../../../deepseek-harness/apps/cli/src/args.ts#L93) | 普通 CLI 拒绝 `desktop` profile |
| 22 | `PluginMarket` | [`packages/boot/plugin-market/src/index.ts:110`](../../../deepseek-harness/packages/boot/plugin-market/src/index.ts#L110) | 插件市场索引服务（Discover 页与 `plugin_market` 工具） |
| 23 | `defineTool` | [`packages/boot/plugin-market/src/tools.ts:97`](../../../deepseek-harness/packages/boot/plugin-market/src/tools.ts#L97) | `plugin_market` 模型工具注册 |
| 24 | `bundlePatchPaths` | [`packages/boot/app-boot/src/profile.ts:70`](../../../deepseek-harness/packages/boot/app-boot/src/profile.ts#L70) | bundle 声明 → 有序绝对 patch 路径（H-PROFILE-TO-BUNDLE 落点） |
| 25 | `bundlePatchFiles` | [`packages/boot/app-boot/src/profile.ts:55`](../../../deepseek-harness/packages/boot/app-boot/src/profile.ts#L55) | `dsh.bundle.patch` 允许单文件或有序数组 |
| 26 | `PROFILE_PATCH_FILENAME` | [`packages/boot/app-boot/src/profile.ts:43`](../../../deepseek-harness/packages/boot/app-boot/src/profile.ts#L43) | 用户 patch 层固定叫 `cordis.patch.yml` |
| 27 | `resolveProfileDir` | [`packages/boot/app-boot/src/profile.ts:194`](../../../deepseek-harness/packages/boot/app-boot/src/profile.ts#L194) | `$DSH_HOME/profiles/<name>` |
| 28 | `initProfile` | [`packages/boot/app-boot/src/profile.ts:227`](../../../deepseek-harness/packages/boot/app-boot/src/profile.ts#L227) | 首次使用时按模板建 profile |
| 29 | `readProfileManifest` | [`packages/boot/app-boot/src/profile.ts:650`](../../../deepseek-harness/packages/boot/app-boot/src/profile.ts#L650) | 读并校验 profile `package.json` |
| 30 | `resolveBundleDir` | [`packages/boot/app-boot/src/profile.ts:753`](../../../deepseek-harness/packages/boot/app-boot/src/profile.ts#L753) | 双锚点解析（安装 → profile） |
| 31 | `sanitizeProfile` | [`packages/boot/app-boot/src/profile-sanitize.ts:18`](../../../deepseek-harness/packages/boot/app-boot/src/profile-sanitize.ts#L18) | 恢复/禁用第三方 bundle 时重写 profile |
| 32 | `writeProfileBundles` | [`packages/boot/app-boot/src/profile-plugins.ts:87`](../../../deepseek-harness/packages/boot/app-boot/src/profile-plugins.ts#L87) | 写入 `dsh.profile.bundles` |
| 33 | `PROFILE_COMPATIBILITY_FILENAME` | [`packages/boot/app-boot/src/profile-compatibility.ts:10`](../../../deepseek-harness/packages/boot/app-boot/src/profile-compatibility.ts#L10) | `compatibility.json`：精确版本的兼容性豁免 |
| 34 | `PROFILE_TEMPLATES` | [`packages/util/official-bundles/src/bundles.ts:10`](../../../deepseek-harness/packages/util/official-bundles/src/bundles.ts#L10) | 五个 shipped profile 的 bundle 列表 |
| 35 | `OPTIONAL_BUNDLES` | [`packages/util/official-bundles/src/bundles.ts:58`](../../../deepseek-harness/packages/util/official-bundles/src/bundles.ts#L58) | 随安装提供、默认关闭的可选 bundle |
| 36 | `RETIRED_BUNDLES` | [`packages/util/official-bundles/src/bundles.ts:37`](../../../deepseek-harness/packages/util/official-bundles/src/bundles.ts#L37) | 已退役、要从 profile 移除的 bundle |
| 37 | `DynamicCordisRunnerService` | [`packages/extensions/cordis-host-runner/src/index.ts:147`](../../../deepseek-harness/packages/extensions/cordis-host-runner/src/index.ts#L147) | 进程内动态 Cordis 包注册表与 Host 半边生命周期 |
| 38 | `define` | [`packages/extensions/cordis-host-runner/src/index.ts:178`](../../../deepseek-harness/packages/extensions/cordis-host-runner/src/index.ts#L178) | 定义动态 Plugin 的第一个/追加 Package |
| 39 | `hostInspectProviders` | [`packages/extensions/cordis-host-runner/src/inspect-providers.ts:44`](../../../deepseek-harness/packages/extensions/cordis-host-runner/src/inspect-providers.ts#L44) | 一等方 Host inspect provider 注册 |
| 40 | `defineConfig` | [`tsdown.config.ts:21`](../../../deepseek-harness/tsdown.config.ts#L21) | 构建入口；按 `DSH_BUILD_FACE` 选 pass 与 workspace 列表 |
| 41 | `isBuildFaceClient` | [`tsdown.config.ts:6`](../../../deepseek-harness/tsdown.config.ts#L6) | 面判定的唯一开关，非法值直接抛错 |
| 42 | `workspacePackageGlobs` | [`scripts/workspace-package-globs.ts:9`](../../../deepseek-harness/scripts/workspace-package-globs.ts#L9) | 两 pass 相同的 workspace 匹配集（`vendor/*`、`vendor/im/*`、`packages/*/*`） |
| 43 | `buildGates` | [`scripts/build.ts:132`](../../../deepseek-harness/scripts/build.ts#L132) | 把 build 建成 gate 依赖图 |
| 44 | `parseBuildArguments` | [`scripts/build.ts:79`](../../../deepseek-harness/scripts/build.ts#L79) | `--scope`/`--profile`/`--serial`/`--cross-check` 解析 |
| 45 | `libraryBuildSteps` | [`scripts/compile-referenced-projects.ts:177`](../../../deepseek-harness/scripts/compile-referenced-projects.ts#L177) | 产物顺序：typert → host-src → host-bundle → desktop-bundle → client-src → client-bundle |
| 46 | `contractSteps` | [`scripts/compile-referenced-projects.ts:207`](../../../deepseek-harness/scripts/compile-referenced-projects.ts#L207) | typecheck 用的"只生成元数据 + 编译、不产 bundle"步骤 |
| 47 | `clientBundle` | [`packages/client/tsdown.client.ts:168`](../../../deepseek-harness/packages/client/tsdown.client.ts#L168) | Client 面 bundle 预设：closure-factory、CSS、chunk 拆分、实验包隔离 |
| 48 | `releaseFamilies` | [`scripts/release/families.ts:486`](../../../deepseek-harness/scripts/release/families.ts#L486) | 本模块拥有的两条序列：dsh 与 vendor |
| 49 | `DshFamily` | [`scripts/release/families.ts:353`](../../../deepseek-harness/scripts/release/families.ts#L353) | dsh 族：单版本、装好的 entry 是 `@deepseek-ai/dsh` |
| 50 | `VendorFamily` | [`scripts/release/families.ts:441`](../../../deepseek-harness/scripts/release/families.ts#L441) | vendor 族：独立版本、每包自己的 tag 前缀 |
| 51 | `packFamilyMembers` | [`scripts/release/pack.ts:147`](../../../deepseek-harness/scripts/release/pack.ts#L147) | 打包一族并逐包校验 payload 与 packed manifest |
| 52 | `publishRelease` | [`scripts/release/publish.ts:178`](../../../deepseek-harness/scripts/release/publish.ts#L178) | 逐包对 registry 判定：缺则发、同 integrity 跳过、异则失败 |
| 53 | `verifyInstalledProductIsolation` | [`scripts/release/installed-product-isolation.ts:23`](../../../deepseek-harness/scripts/release/installed-product-isolation.ts#L23) | 安装态 entry 的可达图里拒绝 experimental 依赖 |
| 54 | `rescopeText` | [`scripts/rescope-vendor.ts:667`](../../../deepseek-harness/scripts/rescope-vendor.ts#L667) | vendor 改名的唯一实现，双向可逆 |
| 55 | `applicationEntrypointViolations` | [`scripts/verify-application-entrypoints.ts:183`](../../../deepseek-harness/scripts/verify-application-entrypoints.ts#L183) | 拒绝绕过 `dsh` 的 Node 应用入口 |
| 56 | `verifyProductUse` | [`scripts/verify-product-use.ts:59`](../../../deepseek-harness/scripts/verify-product-use.ts#L59) | 从五个 shipped profile 算有效可达性，核对产品策略 |
| 57 | `PRODUCT_PACKAGE_POLICY` | [`scripts/product-package-policy.ts:18`](../../../deepseek-harness/scripts/product-package-policy.ts#L18) | 非默认角色的显式分类表 |
| 58 | `EXPERIMENTAL_PACKAGE_NAME_EXCEPTIONS` | [`scripts/experimental-package-policy.ts:8`](../../../deepseek-harness/scripts/experimental-package-policy.ts#L8) | 不带 `experimental-` 前缀的实验包白名单 |
| 59 | `isPublicExperimentalPackageDirectory` | [`scripts/experimental-package-policy.ts:145`](../../../deepseek-harness/scripts/experimental-package-policy.ts#L145) | 实验包是否进 dsh 发布族 |
| 60 | `DesktopProjectManager` | [`apps/desktop/src/project-manager.ts:61`](../../../deepseek-harness/apps/desktop/src/project-manager.ts#L61) | Electron 独占 profile 的初始化/恢复/禁用第三方 bundle |
| 61 | `createPluginProfile` | [`apps/desktop/src/project-manager.ts:174`](../../../deepseek-harness/apps/desktop/src/project-manager.ts#L174) | 初始化 desktop profile 并保留私有 Host bundle |
| 62 | `resolveDesktopPaths` | [`apps/desktop/src/paths.ts:17`](../../../deepseek-harness/apps/desktop/src/paths.ts#L17) | `$DSH_HOME/profiles/desktop` 与它的 lock |
| 63 | `DESKTOP_IPC` | [`apps/desktop/src/ipc.ts:13`](../../../deepseek-harness/apps/desktop/src/ipc.ts#L13) | 渲染进程可见的 IPC 通道常量表 |
| 64 | `DesktopHostProcess` | [`apps/desktop/src/host-process.ts:216`](../../../deepseek-harness/apps/desktop/src/host-process.ts#L216) | Electron 侧的 Node-mode Host 子进程生命周期 |
| 65 | `receiveDesktopSecret` | [`apps/desktop-host/src/authentication.ts:33`](../../../deepseek-harness/apps/desktop-host/src/authentication.ts#L33) | Host 侧接收一次性桌面凭据 |
| 66 | `main` | [`apps/desktop-host/src/index.ts:23`](../../../deepseek-harness/apps/desktop-host/src/index.ts#L23) | 私有 Host 入口：装载 desktop profile 并 `runProfile` |
| 67 | `loadProfileDirectory` | [`packages/boot/app-boot/src/profile.ts:780`](../../../deepseek-harness/packages/boot/app-boot/src/profile.ts#L780) | 打包版用 runtime resolution 装载 profile |
| 68 | `runProfile` | [`apps/cli/src/profile-boot.ts:281`](../../../deepseek-harness/apps/cli/src/profile-boot.ts#L281) | desktop-host 与 CLI 共用的 profile 运行器 |
| 69 | `desktopNodeEnvironment` | [`apps/desktop/src/node-environment.ts:12`](../../../deepseek-harness/apps/desktop/src/node-environment.ts#L12) | 只对包操作生效的私有 Node 启动环境 |
| 70 | `DESKTOP_PACKAGE_SET_FILE` | [`apps/desktop/src/core-package-set.ts:8`](../../../deepseek-harness/apps/desktop/src/core-package-set.ts#L8) | `desktop-packages.json`：签名包集描述符 |
| 71 | `DESKTOP_HOST_PACKAGE` | [`apps/desktop/src/core-package-set.ts:14`](../../../deepseek-harness/apps/desktop/src/core-package-set.ts#L14) | `@deepseek-ai/dsh-desktop-host` |
| 72 | `JsonRpcLineTransport` | [`packages/sdk/protocol/src/transport.ts:65`](../../../deepseek-harness/packages/sdk/protocol/src/transport.ts#L65) | NDJSON JSON-RPC 2.0 端点（请求/响应/通知三态） |
| 73 | `JsonRpcTransportPeer` | [`packages/sdk/protocol/src/transport.ts:34`](../../../deepseek-harness/packages/sdk/protocol/src/transport.ts#L34) | 服务端与客户端共用的出站请求面 |
| 74 | `apply` | [`packages/sdk/server/src/index.ts:52`](../../../deepseek-harness/packages/sdk/server/src/index.ts#L52) | `jsonrpc` 插件入口：接 stdio、装 transport、分发请求 |
| 75 | `HarnessSdkJsonRpcServer` | [`packages/sdk/server/src/server.ts:142`](../../../deepseek-harness/packages/sdk/server/src/server.ts#L142) | SDK 服务端：会话/agent/subagent 生命周期投影到协议 |
| 76 | `handleRequest` | [`packages/sdk/server/src/server.ts:629`](../../../deepseek-harness/packages/sdk/server/src/server.ts#L629) | 方法分发表 |
| 77 | `HarnessSdkJsonRpcServerOptions` | [`packages/sdk/server/src/server.ts:123`](../../../deepseek-harness/packages/sdk/server/src/server.ts#L123) | `maxTokensAsSuccess`/`runtime`/`startupWaitMs` |
| 78 | `SdkUserQuestionBridge` | [`packages/sdk/server/src/user-questions.ts:9`](../../../deepseek-harness/packages/sdk/server/src/user-questions.ts#L9) | 把 harness 的用户提问桥成协议请求 |
| 79 | `HarnessClient` | [`packages/sdk/client/src/client.ts:193`](../../../deepseek-harness/packages/sdk/client/src/client.ts#L193) | TS 客户端：`spawn` 子进程、拥有其生命周期 |
| 80 | `resolveDshLaunch` | [`packages/sdk/client/src/launch.ts:128`](../../../deepseek-harness/packages/sdk/client/src/launch.ts#L128) | 解析要启动的 dsh 可执行与参数 |
| 81 | `DeepSeekHarness` | [`packages/sdk/client/src/api.ts:22`](../../../deepseek-harness/packages/sdk/client/src/api.ts#L22) | 高层 turns API（`AsyncDisposable`） |
| 82 | `HarnessClient` | [`python/sdk/src/deepseek_harness/client.py:45`](../../../deepseek-harness/python/sdk/src/deepseek_harness/client.py#L45) | Python 侧同名客户端：`Popen` + stdio |
| 83 | `_default_launch_args` | [`python/sdk/src/deepseek_harness/client.py:610`](../../../deepseek-harness/python/sdk/src/deepseek_harness/client.py#L610) | 未给 `dsh_bin` 时用随 wheel 的 runtime |
| 84 | `resolve_bundled_launch_args` | [`python/sdk-runtime/src/deepseek_harness_runtime/__init__.py:98`](../../../deepseek-harness/python/sdk-runtime/src/deepseek_harness_runtime/__init__.py#L98) | runtime wheel 里解析捆绑可执行文件 |
| 85 | `load_platforms` | [`scripts/build-python-release.py:31`](../../../deepseek-harness/scripts/build-python-release.py#L31) | 从 `platforms.json` 读平台 tag 与可执行文件名 |
| 86 | `apply` | [`packages/acp/acp/src/index.ts:96`](../../../deepseek-harness/packages/acp/acp/src/index.ts#L96) | ACP 插件入口（automation-only） |
| 87 | `AcpSession` | [`packages/acp/acp/src/session.ts:93`](../../../deepseek-harness/packages/acp/acp/src/session.ts#L93) | 单个 ACP 会话的桥接与更新排空 |
| 88 | `requestPermission` | [`packages/acp/acp/src/index.ts:171`](../../../deepseek-harness/packages/acp/acp/src/index.ts#L171) | 标准 ACP 权限请求，只给一次性选项 |
| 89 | `McpServerManager` | [`packages/mcp/mcp-manager/src/index.ts:84`](../../../deepseek-harness/packages/mcp/mcp-manager/src/index.ts#L84) | 连接集合/生命周期/状态聚合，Remote 暴露 restart/probe/watch |
| 90 | `McpClientHost` | [`packages/mcp/mcp-client/src/host.ts:44`](../../../deepseek-harness/packages/mcp/mcp-client/src/host.ts#L44) | 校验、挂载、探测、授权 MCP server |
| 91 | `mount` | [`packages/mcp/mcp-client/src/host.ts:90`](../../../deepseek-harness/packages/mcp/mcp-client/src/host.ts#L90) | 把一个 MCP server 变成插件运行时（dispose 即回收工具） |
| 92 | `publicToolName` | [`packages/mcp/mcp-client/src/tools.ts:155`](../../../deepseek-harness/packages/mcp/mcp-client/src/tools.ts#L155) | `mcp__<server>__<raw>` 命名与归一化 |
| 93 | `createMcpToolDefinition` | [`packages/mcp/mcp-client/src/tools.ts:431`](../../../deepseek-harness/packages/mcp/mcp-client/src/tools.ts#L431) | 把 MCP tool 变成标准 `ToolDefinition`（无 `isConcurrencySafe`） |
| 94 | `McpToolRegistrar` | [`packages/mcp/mcp-client/src/status.ts:45`](../../../deepseek-harness/packages/mcp/mcp-client/src/status.ts#L45) | 注册面接口：转交 `ctx.tools.register` |
| 95 | `register` | [`packages/mcp/mcp-client/src/status.ts:66`](../../../deepseek-harness/packages/mcp/mcp-client/src/status.ts#L66) | `ctx.effect` 包住 `ctx.tools.register(definition)` |
| 96 | `registerResourceTools` | [`packages/mcp/mcp-resources/src/tools.ts:31`](../../../deepseek-harness/packages/mcp/mcp-resources/src/tools.ts#L31) | 三个共享只读 MCP 资源工具（显式并发安全） |
| 97 | `probeServer` | [`packages/mcp/mcp-client/src/probe.ts:64`](../../../deepseek-harness/packages/mcp/mcp-client/src/probe.ts#L64) | 不挂载即探测：解析模板、连接、列工具、关闭 |
| 98 | `ToolDefinition` | [`packages/core/tools/src/contracts.ts:57`](../../../deepseek-harness/packages/core/tools/src/contracts.ts#L57) | 原生工具与 MCP 工具共用的契约 |
| 99 | `executionMode` | [`packages/core/tools/src/pipeline.ts:170`](../../../deepseek-harness/packages/core/tools/src/pipeline.ts#L170) | 无 `isConcurrencySafe` 即 `exclusive`（MCP 工具因此串行） |
| 100 | `launcherPath` | [`native/system/packages/entry/src/index.ts:69`](../../../deepseek-harness/native/system/packages/entry/src/index.ts#L69) | Landlock 启动器路径入口 |
| 101 | `tryLockExclusive` | [`native/system/packages/entry/src/flock.ts:46`](../../../deepseek-harness/native/system/packages/entry/src/flock.ts#L46) | POSIX 排他 flock（非阻塞，争用即 reject） |
| 102 | `recordTimings` | [`benchmarks/support/scaling-report.ts:76`](../../../deepseek-harness/benchmarks/support/scaling-report.ts#L76) | 每个有预算的 wall-clock 端点必须先登记 |
| 103 | `recordPeakMemory` | [`benchmarks/support/scaling-report.ts:99`](../../../deepseek-harness/benchmarks/support/scaling-report.ts#L99) | 整进程峰值 RSS 端点 |

## 5. 边界说明

| 边界 | 传输 | 谁在两侧 | 说明 |
|---|---|---|---|
| **SDK** | stdio 字节流，换行分隔 JSON-RPC 2.0 | 宿主进程（`HarnessClient`/Python `HarnessClient`）↔ `dsh --profile sdk` 子进程 | 启动即子进程；`stdout` 专属协议帧，任何 stdout logger 都会破坏它；`shutdown` 方法负责 dispose 根 fiber 后 exit 0 |
| **ACP** | stdio NDJSON（`ndJsonStream`） | 外部 ACP 客户端（如 `subagent-acp`）↔ `dsh --profile acp` | 外部标准协议；无 UI 概念；权限只给一次性选项；客户端可在 `session/new` 里带 `mcpServers` |
| **MCP** | 子进程 stdio **或** Streamable HTTP | harness ↔ 外部 MCP server | 走 `@modelcontextprotocol/client` 的 `StdioClientTransport` / `StreamableHTTPClientTransport`；stdio 用清洗过的父环境；server 在沙箱**之外** |
| **Node IPC** | `child_process` 的 `process.send`/`message` | Electron 主进程 ↔ desktop-host 子进程 | **只承载控制面**：boot injections、ready、fatal、shutdown、update-tasks、platform-session、file-drag 资源。业务流量走被认证的 HTTP/WS |
| **Electron IPC** | `ipcMain.handle` / preload `invoke` | 主进程 ↔ 渲染进程（仅 `dsh-app://app` 文档） | 通道名全在 `DESKTOP_IPC`；不暴露文件系统、裸 IPC、shell 或任意 pnpm 参数 |
| **pnpm 子进程** | `execa` 子进程（cwd = profile 目录） | `PluginManager`/CLI ↔ pnpm | 服务模式下 `killDescendants: true` + 自建进程组；CLI 模式继承调用者进程组，让中断照常到达 |

## 6. 与其他流程的衔接

| anchor_id | 方向 | 来源流程 | 内容 | 落点 |
|---|---|---|---|---|
| `H-PROFILE-TO-BUNDLE` | in | FLOW-01 | profile 声明 bundle 列表，bundle 用 patch 文件插入行 | `bundlePatchPaths` @ [`packages/boot/app-boot/src/profile.ts:70`](../../../deepseek-harness/packages/boot/app-boot/src/profile.ts#L70) |
| `H-LOG-TO-PERSIST` | in | FLOW-04 | 会话日志落到 JSONL/SQLite 后端并做格式迁移 | `JsonlSessionPersistence` @ [`packages/session/session-persistence-jsonl/src/index.ts:347`](../../../deepseek-harness/packages/session/session-persistence-jsonl/src/index.ts#L347) |

## 7. open_questions

1. **`native/system` 的发布族归属。** `releaseFamilies`（[`scripts/release/families.ts:486`](../../../deepseek-harness/scripts/release/families.ts#L486)）只返回 dsh 与 vendor；native 由独立的 `node-addon-system-release.yml` 发布，但本树内没有脚本级的"第三族"声明。`families.ts` 顶部注释说"three independent publish sequences"，`releaseFamilies()` 只实现两条——第三条完全在 workflow 层，本树无法静态确认它与两条 npm 族的版本协调规则。
2. **`apps/desktop-publisher` 与 `apps/plugin-market-generator` 的正式角色。** 两者都在 `apps/` 下且有 README，但都不在 `PRODUCT_PACKAGE_POLICY` 里，也不出现在 `buildGates` 的产物步骤中；它们是否进 npm 发布集、是否属于 `verifyProductUse` 的可达性计算范围，未在代码中查到明确判定。
3. **`DesktopProjectManager` 与 `PluginManager` 的写入仲裁。** 前者用 `withLock` + `sanitizeProfile`，后者用 `withFileLock(join(profile.dir,'package.json'))`；两者是否锁同一个文件、跨进程是否互斥，本树只能看到各自实现，看不到 Desktop 运行期两者并发的实际约束。
4. **experimental 与产品组 optional 的划分判定。** `verifyProductUse` 既检查 experimental 隔离又检查产品策略，但"一个能力应该划进 experimental 组还是划进产品组的 optional"这个决策没有代码化判定，只有 `packages/experimental/README.md` 的散文条件。
5. **`loadProfileDirectory` 的 runtime resolution 分支在打包产物里的实际形态。** 代码注释说打包版选 runtime profile resolution 而不建 package link，但 `desktop-packages/` 与 `desktop-packages.json` 都是构建产物，本树无产物，无法验证其运行时解析结果。
6. **benchmark 预算的具体数值来源。** `benchmarks/AGENTS.md` 说预算由 reviewed source 常量决定、`benchmarks/support/machine-profiles.ts` 持有机器档位，但各 `*.bench.ts` 里的预算常量是否与 CI 的 time scale 一致，需要逐文件核对（超出本节范围）。
