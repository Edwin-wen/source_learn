---
doc_id: FLOW-02
title: 配置、认证与模型选择
owner: flow-config
status: done
confidence: high
source_root: /home/edwin/SourceCode/claude-code-main
source_rev: no-git
scope_in:
  - "src/utils/settings/ 五来源配置：SETTING_SOURCES 顺序、getSettingsForSource 分来源读取、loadSettingsFromDisk 合并、updateSettingsForSource 写回、settingsCache 缓存、changeDetector 变更传播、internalWrites 自写屏蔽、managedPath 托管路径、mdm/ 注册表与 plist"
  - "src/utils/config.ts 的 GlobalConfig（~/.claude.json）：getGlobalConfig 缓存与写穿、saveGlobalConfig 与 auth-loss 守卫、migrateConfigFields、freshness watcher、GLOBAL_CONFIG_KEYS"
  - "src/utils/managedEnv.ts / managedEnvConstants.ts / envUtils.ts / envValidation.ts：settings.env 与 GlobalConfig.env 注入 process.env 的时机、信任分界与 SAFE_ENV_VARS 白名单"
  - "src/utils/auth.ts：getAuthTokenSource、isAnthropicAuthEnabled、getAnthropicApiKey(WithSource) 判定链、apiKeyHelper（含 TTL/信任检查）、OAuth token 读写、AWS/GCP 刷新脚本"
  - "src/utils/secureStorage/：getSecureStorage 平台分派、keychain 预取、keychain/plaintext/fallback 三种实现"
  - "src/services/oauth/、src/services/policyLimits/、src/services/remoteManagedSettings/：OAuth scope 判定、策略上限、远程托管设置缓存"
  - "src/utils/model/ 与 src/utils/context.ts / thinking.ts / advisor.ts：模型字符串规范化、allowlist、validateModel、能力判定（1M / thinking / advisor）、默认模型与 fallback"
  - "src/migrations/ 与 src/main.tsx 的 runMigrations：GlobalConfig → settings 的一次性迁移"
  - "受 feature() 编译期常量与运行时 env 门控的配置读取清单（见 §5.6）"
scope_out:
  - "HTTP 请求本身与重试（FLOW-12）"
  - "权限规则解析与判定算法（FLOW-04，本文只描述 permissions.defaultMode 作为配置项的落点）"
  - "设置界面 UI（FLOW-09）"
  - "凭据文件的服务端签发与 OAuth 授权码流程细节（src/services/oauth/auth-code-listener.ts 等未展开）"
entry_anchor: "getSettingsForSource @ src/utils/settings/settings.ts:309"
exit_anchor: "getAnthropicApiKey @ src/utils/auth.ts:214"
handoff:
  - peer: FLOW-01
    direction: in
    anchor_id: "H-BOOT-TO-CONFIG"
    from: "preAction 里第二次配置读取前先汇合 MDM/keychain 子进程：`await Promise.all([ensureMdmSettingsLoaded(), ensureKeychainPrefetchCompleted()])` @ src/main.tsx:914"
    to:   "getGlobalConfig @ src/utils/config.ts:1044"
unverifiable:
  - "依赖版本（无 package.json）：无法确认 zod / lodash-es / chokidar / execa 的具体版本，只能按 import 形态描述行为"
  - "演化史（无 git）：无法确认任何「为什么改成这样」的提交意图，只能引用代码内注释的自述"
  - "缺失模块（见 _missing-modules.md）：`src/services/remoteManagedSettings/securityCheck.jsx.ts` 被 index.ts 以值引用，实现不在本树"
  - "src/utils/config.ts 的写锁实现（saveConfigWithLock 依赖的 lockfile 库行为）无法在本树内验证"
open_questions:
  - "SETTING_SOURCES 的合并顺序在 --setting-sources 传参时会被改变：getEnabledSettingSources 先放入 allowed 顺序，再 add policySettings、add flagSettings；默认 allowed 为 [userSettings, projectSettings, localSettings, flagSettings, policySettings] 时顺序与 SETTING_SOURCES 一致，但传 `--setting-sources user` 时 Set 插入序变为 [userSettings, policySettings, flagSettings]，flagSettings 反而覆盖 policySettings。是刻意设计还是 Set 插入序的副作用，代码无说明，本树无 git 无法追溯。"
  - "getSettingsFilePathForSource('policySettings') 恒返回 managed-settings.json 路径，但该来源的真实数据可能来自远程缓存 / MDM / drop-in 目录（getSettingsForSourceUncached 的四选一）。是否有调用方把「基文件路径」当作「数据来源」使用（如 src/utils/permissions/filesystem.ts:196 做路径级规则匹配、src/utils/sandbox/sandbox-adapter.ts:232 列路径）需 FLOW-04 与沙箱侧确认。"
  - "GlobalConfig.apiKeyHelper 标 @deprecated「Use settings.apiKeyHelper instead」，但 src/migrations/ 的 11 个迁移里没有对应迁移，且 getConfiguredApiKeyHelper 只读 settings。只有旧 GlobalConfig.apiKeyHelper 的用户其 helper 是否被静默忽略，本树内无法运行验证。"
  - "validateModel 会真发一次 sideQuery 探测模型是否存在：/model 与 /advisor 会调它，配置写入路径（src/tools/ConfigTool/supportedSettings.ts:104 的 validateOnWrite）也会调。离线/受限网络下这条路径是否阻塞写配置，本树不可运行验证。"
  - "isRemoteManagedSettingsEligible 与 isPolicyLimitsEligible 内部都会调 getClaudeAIOAuthTokens()，后者在 macOS 上同步读 keychain。预取只覆盖两个 service name，第三方 token / FD token 路径不经 keychain，故其启动开销未被预取覆盖，实际耗时无法在本树内测量。"
  - "getModelCapability 只在 ant 构建 + firstParty + 官方 baseURL 时生效（src/utils/model/modelCapabilities.ts:46），外部构建的 1M 判定退化为 [1m] 后缀 + modelSupports1M 字符串匹配。是否导致外部构建拿不到服务端 max_input_tokens，本树内无法验证。"
  - "src/services/remoteManagedSettings/securityCheck.jsx.ts 缺失：src/services/remoteManagedSettings/index.ts:39 以值引用 import 它。loadRemoteManagedSettings 的安全校验步骤不可读，只能描述「拉到设置后经 notifyChange('policySettings') 热更新」。"
  - "saveConfigWithLock（src/utils/config.ts:1153）依赖外部 lockfile 库，锁语义不可验证；saveGlobalConfig 的 fallback 分支（GH #3117 竞态）在真实并发下的行为只能靠代码注释，无测试可跑。"
  - "changeDetector 对 policySettings 有三条更新路径（远程 notifyChange / startMdmPoll 轮询 / drop-in 文件监听），触发条件与去抖窗口各不相同（FILE_STABILITY_THRESHOLD_MS=1000、INTERNAL_WRITE_WINDOW_MS=5000），最终生效时序只能按代码阅读描述。"
  - "forceLoginMethod / forceLoginOrgUUID 的消费点在 src/cli/handlers/auth.ts 与 validateForceLoginOrg（src/utils/auth.ts:1923），其与 settings 合并结果的交互（是否也读 policy）本文未展开，属 OAuth 授权流程细节，建议后续单开文档。"

---

# 配置、认证与模型选择（FLOW-02）

## 1. 一句话总览

一个配置项要落到业务代码里，走的是**两套互不相通的存储 + 三层覆盖**：`~/.claude.json`（`GlobalConfig`，单文件、带写穿缓存）与**五个来源的 settings JSON**（`SettingSource`，按 `SETTING_SOURCES` 顺序深合并成一份快照 `getInitialSettings()`）；两者各自可被 `settings.env` / `GlobalConfig.env` 注入 `process.env`（注入时机按「信任是否已建立」分成 `applySafeConfigEnvironmentVariables` 与 `applyConfigEnvironmentVariables` 两次）；最后由 `getSettingsForSource` / `getGlobalConfig` 这两个**带缓存的同步读取入口**被业务代码取走，认证侧再在 `getAnthropicApiKeyWithSource` 里按 8 个判定节点择一返回 key，模型侧在 `getUserSpecifiedModelSetting → parseUserSpecifiedModel → getMainLoopModel` 链上完成规范化与降级。

覆盖关系的准确表述是：**同一套 settings 内部，语句上的「后合并者覆盖先合并者」**（`loadSettingsFromDisk` 的 `for (const source of getEnabledSettingSources())` + `mergeWith`）；**跨两套存储时不存在覆盖，只有读取点的先后**（`getAnthropicApiKeyWithSource` 里 `ANTHROPIC_API_KEY` 与 `apiKeyHelper` 在 `getGlobalConfig().primaryApiKey` 之前被检查）。

## 2. 时序图

```mermaid
sequenceDiagram
    autonumber
    participant M as main.tsx(模块求值)
    participant P as program.hook('preAction')
    participant I as init()
    participant ME as managedEnv
    participant S as settings
    participant G as config(GlobalConfig)
    participant A as auth
    participant MD as model

    M->>M: startMdmRawRead()
    M->>M: startKeychainPrefetch()
    Note over M: 两个子进程与后续 ~135ms 的 import 并行

    M->>M: eagerLoadSettings()
    M->>S: loadSettingsFromFlag(--settings)
    M->>S: loadSettingSourcesFromFlag(--setting-sources)
    S->>S: setAllowedSettingSources() + resetSettingsCache()

    P->>P: ensureMdmSettingsLoaded() + ensureKeychainPrefetchCompleted()
    P->>I: init()
    I->>G: enableConfigs() → getConfig(getGlobalClaudeFile())
    I->>ME: applySafeConfigEnvironmentVariables()
    ME->>G: getGlobalConfig().env
    ME->>S: getSettingsForSource(userSettings|flagSettings)
    ME->>ME: isRemoteManagedSettingsEligible()
    ME->>S: getSettingsForSource('policySettings')
    ME->>S: getSettings_DEPRECATED().env（仅 SAFE_ENV_VARS）

    P->>G: runMigrations() 读 migrationVersion
    P->>S: migrateSonnet1mToSonnet45() 等
    P->>S: loadRemoteManagedSettings()（非阻塞）
    P->>S: loadPolicyLimits()（非阻塞）

    M->>S: settingsChangeDetector.initialize()
    M->>ME: applyConfigEnvironmentVariables()
    ME->>S: getSettings_DEPRECATED().env（全量）

    M->>A: getAnthropicApiKeyWithSource()
    A->>A: isBareMode / ANTHROPIC_API_KEY / FD / apiKeyHelper / keychain
    A->>G: getGlobalConfig().customApiKeyResponses / primaryApiKey
    A->>A: getSecureStorage().read() → claudeAiOauth

    M->>MD: getUserSpecifiedModelSetting()
    MD->>G: getMainLoopModelOverride()（bootstrap state）
    MD->>S: getSettings_DEPRECATED().model
    MD->>MD: isModelAllowed() → parseUserSpecifiedModel()
    MD->>MD: getMainLoopModel() → getDefaultMainLoopModelSetting()
```

## 3. 分阶段正文

### 阶段 0：启动最早期并行发起 MDM 与 keychain 子进程

**做什么**
`src/main.tsx` 在**任何其它 import 之前**先执行两个副作用：`startMdmRawRead()`（[`src/utils/settings/mdm/rawRead.ts:120`](../../../claude-code-main/src/utils/settings/mdm/rawRead.ts#L120)）与 `startKeychainPrefetch()`（[`src/utils/secureStorage/keychainPrefetch.ts:69`](../../../claude-code-main/src/utils/secureStorage/keychainPrefetch.ts#L69)）。两者都只是把 `execFile` / `execSync` 的子进程**拉起来**，不 await；真正的汇合点在 `preAction` 里的 `await Promise.all([ensureMdmSettingsLoaded(), ensureKeychainPrefetchCompleted()])`（[`src/main.tsx:914`](../../../claude-code-main/src/main.tsx#L914)）。

**关键锚点**
`startMdmRawRead` @ [`src/utils/settings/mdm/rawRead.ts:120`](../../../claude-code-main/src/utils/settings/mdm/rawRead.ts#L120)；`startKeychainPrefetch` @ [`src/utils/secureStorage/keychainPrefetch.ts:69`](../../../claude-code-main/src/utils/secureStorage/keychainPrefetch.ts#L69)；`ensureKeychainPrefetchCompleted` @ [`src/main.tsx:914`](../../../claude-code-main/src/main.tsx#L914)；`getLegacyApiKeyPrefetchResult` @ [`src/utils/secureStorage/keychainPrefetch.ts:104`](../../../claude-code-main/src/utils/secureStorage/keychainPrefetch.ts#L104)。

**为什么这么设计**
[`src/utils/secureStorage/keychainPrefetch.ts:1-22`](../../../claude-code-main/src/utils/secureStorage/keychainPrefetch.ts#L1-L22) 的文件头注释给了可核对的量化理由：`isRemoteManagedSettingsEligible()` 在 `applySafeConfigEnvironmentVariables()` 期间要读**两个** keychain 条目，且是**串行** `execSync`——`Claude Code-credentials`（OAuth，约 32ms）+ `Claude Code`（legacy API key，约 33ms），串行合计约 65ms/次启动；把两个 `security find-generic-password` 提前并发拉起来，就能用「与 ~65ms 的 import 求值重叠」的方式把这 65ms 藏掉。`src/utils/settings/mdm/rawRead.ts` 用同样手法处理 `plutil` / `reg query`。

另外该文件刻意**不 import `src/utils/secureStorage/macOsKeychainStorage.ts`**，注释给的原因是它会拉起 `execa → human-signals → cross-spawn`（约 58ms 同步模块初始化），只 import 更瘦的 `src/utils/secureStorage/macOsKeychainHelpers.ts`。

**常见误解**
- 误解一：「预取等于拿到了 key」。预取只把结果缓存进 `legacyApiKeyPrefetch` / keychain cache；`spawnSecurity` 在**超时**（`err.killed`）时**故意不 prime**，让同步路径用自己的更长超时重试——因为超时只说明「没读到」，不说明「没有 key」。
- 误解二：「预取是全局同步的」。`startKeychainPrefetch` 在非 darwin 或 `isBareMode()` 时直接 return，是 no-op。
- 误解三：「省掉的是网络开销」。省掉的是**同步 spawn 子进程阻塞主线程**，不是网络。

### 阶段 1：`--settings` / `--setting-sources` 的早期装载

**做什么**
`eagerLoadSettings()`（[`src/main.tsx:502`](../../../claude-code-main/src/main.tsx#L502)）在 `init()` 之前主动解析两个 CLI flag：`loadSettingsFromFlag`（[`src/main.tsx:432`](../../../claude-code-main/src/main.tsx#L432)）与 `loadSettingSourcesFromFlag`（[`src/main.tsx:484`](../../../claude-code-main/src/main.tsx#L484)）。前者把 `--settings` 的值分成两种形态：以 `{` 开头且 `}` 结尾则当成**内联 JSON**，按内容哈希写成一个临时文件并把该路径设为 flagSettings 的路径；否则当成**文件路径**，`safeResolvePath` 后校验可读。后者调 `parseSettingSourcesFlag`（[`src/utils/settings/constants.ts:128`](../../../claude-code-main/src/utils/settings/constants.ts#L128)）把 `user,project,local` 解析成 `SettingSource[]` 并 `setAllowedSettingSources`（[`src/bootstrap/state.ts:1230`](../../../claude-code-main/src/bootstrap/state.ts#L1230)）。两者末尾都 `resetSettingsCache()`。

**关键锚点**
`eagerLoadSettings` @ [`src/main.tsx:502`](../../../claude-code-main/src/main.tsx#L502)；`loadSettingsFromFlag` @ [`src/main.tsx:432`](../../../claude-code-main/src/main.tsx#L432)；`loadSettingSourcesFromFlag` @ [`src/main.tsx:484`](../../../claude-code-main/src/main.tsx#L484)；`parseSettingSourcesFlag` @ [`src/utils/settings/constants.ts:128`](../../../claude-code-main/src/utils/settings/constants.ts#L128)；`setAllowedSettingSources` @ [`src/bootstrap/state.ts:1230`](../../../claude-code-main/src/bootstrap/state.ts#L1230)。

**为什么这么设计**
因为 `--setting-sources` 要在**第一次 settings 读取之前**就生效，否则 `init()` 里的 `applySafeConfigEnvironmentVariables` 会先把不该启用的来源合并进来。注释明确写了这一点（[`src/main.tsx:499-501`](../../../claude-code-main/src/main.tsx#L499-L501)：「ensures settings are filtered from the start of initialization」）。

内联 JSON 走临时文件而非直接放在内存里，注释给的理由是 prompt cache：`--settings` 的路径会进入 Bash 工具 sandbox 的 `denyWithinAllow` 列表、进而进入 tool description，随机 UUID 会让每次 `query()` 的 tool description 变化、击穿缓存前缀；用**内容哈希**做文件名可让相同设置跨进程稳定。

`parseSettingSourcesFlag` 只接受 `user` / `project` / `local` 三个值（传别的直接 `throw`），**不接受** `flag` 与 `policy`——后两者由 `getEnabledSettingSources`（[`src/utils/settings/constants.ts:159`](../../../claude-code-main/src/utils/settings/constants.ts#L159)）无条件 `add`。

**常见误解**
- 误解一：「`--setting-sources` 能关掉托管策略」。不能：`getEnabledSettingSources` 无论 allowed 是什么都会 `result.add('policySettings')` 与 `result.add('flagSettings')`。
- 误解二：「`--setting-sources ''` 等于什么都不加载」。`parseSettingSourcesFlag('')` 返回 `[]`，但 policy 与 flag 仍被加入。所以空串只能隔离 user/project/local。
- 误解三：「`--settings` 给的是 JSON 就会一直留在磁盘」。是写进 `generateTempFilePath('claude-settings', ...)` 生成的临时文件。

### 阶段 2：`init()` 里的一次 `enableConfigs` + 一次「安全 env」注入

**做什么**
`preAction` 汇合字节后调 `init()`（[`src/entrypoints/init.ts:57`](../../../claude-code-main/src/entrypoints/init.ts#L57)）。`init` 的第一件事是 `enableConfigs()`（[`src/utils/config.ts:1334`](../../../claude-code-main/src/utils/config.ts#L1334)）：把模块级开关 `configReadingAllowed` 置真，并**强制抛错式**读一次 `getConfig(getGlobalClaudeFile(), createDefaultGlobalConfig, true)`。紧接着 `applySafeConfigEnvironmentVariables()`（[`src/utils/managedEnv.ts:124`](../../../claude-code-main/src/utils/managedEnv.ts#L124)）。

**关键锚点**
`init` @ [`src/entrypoints/init.ts:57`](../../../claude-code-main/src/entrypoints/init.ts#L57)；`enableConfigs` @ [`src/utils/config.ts:1334`](../../../claude-code-main/src/utils/config.ts#L1334)；`applySafeConfigEnvironmentVariables` @ [`src/utils/managedEnv.ts:124`](../../../claude-code-main/src/utils/managedEnv.ts#L124)；`getGlobalClaudeFile` @ [`src/utils/env.ts:14`](../../../claude-code-main/src/utils/env.ts#L14)。

**为什么这么设计**
`enableConfigs` 的存在是为了**拦住「模块初始化期读配置」**：`getConfig`（[`src/utils/config.ts:1421`](../../../claude-code-main/src/utils/config.ts#L1421)）开头就有

```
if (!configReadingAllowed && process.env.NODE_ENV !== 'test') {
  throw new Error('Config accessed before allowed.')
}
```

即：读配置不是「随时能读」，而是「必须等 init 放行」。这是全仓唯一一个显式的配置读时序门。

`applySafeConfigEnvironmentVariables` 的「safe」指的是**信任边界**而非「值安全」：此时 trust dialog 还没弹，所以只允许 `TRUSTED_SETTING_SOURCES`（[`src/utils/managedEnv.ts:105`](../../../claude-code-main/src/utils/managedEnv.ts#L105)）= `userSettings` / `flagSettings` / `policySettings` 的 `env` **全量**注入；project 作用域的 `projectSettings` / `localSettings` 只注入 `SAFE_ENV_VARS` 白名单（[`src/utils/managedEnvConstants.ts:108`](../../../claude-code-main/src/utils/managedEnvConstants.ts#L108)）内的键。注释给的理由是项目内文件可能被提交者写入 `ANTHROPIC_BASE_URL` 之类把流量导向别处。

**常见误解**
- 误解一：「配置读失败会静默用默认值」。`init` 走的是 `throwOnInvalid=true`；`getConfig` 对 **ENOENT** 才返回默认（并打印备份提示），对 **JSON 解析错**抛 `ConfigParseError`。
- 误解二：「env 只注入一次」。注入有两次：`applySafeConfigEnvironmentVariables`（init，受限）与 `applyConfigEnvironmentVariables`（[`src/utils/managedEnv.ts:187`](../../../claude-code-main/src/utils/managedEnv.ts#L187)，信任后，全量）。

### 阶段 3：五个来源的读取与深合并（`loadSettingsFromDisk`）

**做什么**
`getSettings_DEPRECATED` / `getInitialSettings`（[`src/utils/settings/settings.ts:812`](../../../claude-code-main/src/utils/settings/settings.ts#L812)，别名在 [`src/utils/settings/settings.ts:820`](../../../claude-code-main/src/utils/settings/settings.ts#L820)）→ `getSettingsWithErrors`（[`src/utils/settings/settings.ts:856`](../../../claude-code-main/src/utils/settings/settings.ts#L856)，带 session 级缓存）→ `loadSettingsFromDisk`（[`src/utils/settings/settings.ts:645`](../../../claude-code-main/src/utils/settings/settings.ts#L645)）。合并流程：

1. 先以 `getPluginSettingsBase()`（[`src/utils/settings/settingsCache.ts:68`](../../../claude-code-main/src/utils/settings/settingsCache.ts#L68)）为**最低**基底；
2. 再 `for (const source of getEnabledSettingSources())` 逐个 `parseSettingsFile` 后 `mergeWith`；
3. 数组键走 `settingsMergeCustomizer`（[`src/utils/settings/settings.ts:538`](../../../claude-code-main/src/utils/settings/settings.ts#L538)）：数组是**拼接去重**（`mergeArrays` + `uniq`），不是覆盖；
4. 用 `seenFiles` 去重同一物理文件（例如 `--settings` 指向的恰好就是 `.claude/settings.json`）。

**关键锚点**
`loadSettingsFromDisk` @ [`src/utils/settings/settings.ts:645`](../../../claude-code-main/src/utils/settings/settings.ts#L645)；`getInitialSettings` @ [`src/utils/settings/settings.ts:812`](../../../claude-code-main/src/utils/settings/settings.ts#L812)；`getSettings_DEPRECATED` @ [`src/utils/settings/settings.ts:820`](../../../claude-code-main/src/utils/settings/settings.ts#L820)；`getSettingsWithErrors` @ [`src/utils/settings/settings.ts:856`](../../../claude-code-main/src/utils/settings/settings.ts#L856)；`settingsMergeCustomizer` @ [`src/utils/settings/settings.ts:538`](../../../claude-code-main/src/utils/settings/settings.ts#L538)；`getPluginSettingsBase` @ [`src/utils/settings/settingsCache.ts:68`](../../../claude-code-main/src/utils/settings/settingsCache.ts#L68)；`getSettingsWithSources` @ [`src/utils/settings/settings.ts:836`](../../../claude-code-main/src/utils/settings/settings.ts#L836)。

**为什么这么设计**
- 分来源缓存 + 会话缓存两级：`getSettingsForSource` 每来源一份（`getCachedSettingsForSource` @ [`src/utils/settings/settingsCache.ts:22`](../../../claude-code-main/src/utils/settings/settingsCache.ts#L22)），`getSettingsWithErrors` 整份快照一份（`getSessionSettingsCache` @ [`src/utils/settings/settingsCache.ts:7`](../../../claude-code-main/src/utils/settings/settingsCache.ts#L7)）。`getSettingsWithSources`（[`src/utils/settings/settings.ts:836`](../../../claude-code-main/src/utils/settings/settings.ts#L836)）则**先 `resetSettingsCache()` 再读**，注释说这是为了让 `effective` 与 `sources` 在 change detector 还没触发时也保持一致。
- 数组拼接而非覆盖：权限 `allow` / `deny`、`additionalDirectories` 这类语义上「多来源累加」。
- `parseSettingsFile`（[`src/utils/settings/settings.ts:178`](../../../claude-code-main/src/utils/settings/settings.ts#L178)）返回前会 `clone`（`src/utils/slowOperations.ts`），注释说明是为了防止调用方（`mergeWith` 会 mutate target）污染缓存对象。

**常见误解**
- 误解一：「`SETTING_SOURCES` 的顺序就是优先级，永远如此」。**不完全**。合并顺序取自 `getEnabledSettingSources()` 的返回值，而它是 `Array.from(new Set(allowed))` 后再 `add('policySettings')`、`add('flagSettings')`。`Set` 保插入序：默认 `allowed`（[`src/bootstrap/state.ts:313`](../../../claude-code-main/src/bootstrap/state.ts#L313)）已是 `[user, project, local, flag, policy]`，故顺序与常量一致；但若 `--setting-sources user`，`allowed=['userSettings']`，`add('policySettings')` 后是 `[user, policy]`，再 `add('flagSettings')` 得 `[user, policy, flag]` → **flagSettings 变成最后合并、覆盖 policySettings**。此差异见 open_questions。
- 误解二：「合并是浅合并」。是 `lodash/mergeWith` 深合并，只有数组被 customizer 接管。
- 误解三：「settings 里有错就整份丢弃」。`filterInvalidPermissionRules`（[`src/utils/settings/validation.ts:224`](../../../claude-code-main/src/utils/settings/validation.ts#L224)）在 schema 校验**之前**先把坏的单条权限规则剔除，避免一条坏规则导致整文件被拒。

### 阶段 4：`getSettingsForSource` 与 `policySettings` 的「first source wins」

**做什么**
`getSettingsForSource`（[`src/utils/settings/settings.ts:309`](../../../claude-code-main/src/utils/settings/settings.ts#L309)）先查每来源缓存，miss 才进 `getSettingsForSourceUncached`（[`src/utils/settings/settings.ts:319`](../../../claude-code-main/src/utils/settings/settings.ts#L319)）。对**非 policy** 来源：`getSettingsFilePathForSource` → `parseSettingsFile`；`flagSettings` 额外把 SDK 内联设置 `getFlagSettingsInline()` 用 `SettingsSchema().safeParse` 后 merge 进来。对 **policySettings**：不读单文件，而是**四选一，第一个有内容的赢**：

1. `getRemoteManagedSettingsSyncFromCache()`（远程 API 结果缓存）
2. `getMdmSettings()`（macOS plist / Windows HKLM，管理员可写）
3. `loadManagedFileSettings()`（`managed-settings.json` + `managed-settings.d/*.json`，按文件名排序后者覆盖前者）
4. `getHkcuSettings()`（Windows HKCU，用户可写）

**关键锚点**
`getSettingsForSource` @ [`src/utils/settings/settings.ts:309`](../../../claude-code-main/src/utils/settings/settings.ts#L309)；`getSettingsForSourceUncached` @ [`src/utils/settings/settings.ts:319`](../../../claude-code-main/src/utils/settings/settings.ts#L319)；`loadManagedFileSettings` @ [`src/utils/settings/settings.ts:74`](../../../claude-code-main/src/utils/settings/settings.ts#L74)；`getPolicySettingsOrigin` @ [`src/utils/settings/settings.ts:375`](../../../claude-code-main/src/utils/settings/settings.ts#L375)；`getMdmSettings` @ [`src/utils/settings/mdm/settings.ts:124`](../../../claude-code-main/src/utils/settings/mdm/settings.ts#L124)；`getHkcuSettings` @ [`src/utils/settings/mdm/settings.ts:132`](../../../claude-code-main/src/utils/settings/mdm/settings.ts#L132)；`getRemoteManagedSettingsSyncFromCache` @ [`src/services/remoteManagedSettings/syncCacheState.ts:70`](../../../claude-code-main/src/services/remoteManagedSettings/syncCacheState.ts#L70)。

**为什么这么设计**
policy 的四个子来源是**同一条策略的四种投放方式**，语义上不是「叠加」而是「谁先有内容算谁的」——注释在 [`src/utils/settings/settings.ts:323`](../../../claude-code-main/src/utils/settings/settings.ts#L323)（`// For policySettings: first source wins (remote > HKLM/plist > file > HKCU)`）与 `getPolicySettingsOrigin` 的 doc 里都写了同一句。`loadManagedFileSettings` 的 drop-in 目录则是**叠加**语义（注释对比 systemd/sudoers：基文件给默认值，drop-in 定制，后文件覆盖前文件），理由是不同的团队可以各自投放 `10-otel.json`、`20-security.json` 而不必协调改同一个管理员文件。

**常见误解**
- 误解一：「policy 也会和其它来源一样深合并」。policy 在**子来源之间**是 first-wins，但在 `loadSettingsFromDisk` 里它作为**一个整体**再与 user/project/local 深合并（且通常最后合并）。
- 误解二：「`getSettingsFilePathForSource('policySettings')` 就是策略的真实来源」。它只返回 `managed-settings.json` 的基路径；真实来源可能是远程缓存或注册表。要判断来源必须用 `getPolicySettingsOrigin()`。
- 误解三：「drop-in 是并集」。是按文件名 `.sort()` 后**顺序覆盖**。

### 阶段 5：`GlobalConfig`（`~/.claude.json`）与 settings 是两套东西

**做什么**
`getGlobalConfig()`（[`src/utils/config.ts:1044`](../../../claude-code-main/src/utils/config.ts#L1044)）读的是 `getGlobalClaudeFile()`（[`src/utils/env.ts:14`](../../../claude-code-main/src/utils/env.ts#L14)）返回的**单个文件**：

- 若 `~/.claude/.config.json`（legacy）存在 → 用它；
- 否则 `join(process.env.CLAUDE_CONFIG_DIR || homedir(), '.claude' + fileSuffixForOauthConfig() + '.json')`。

读取路径是「纯内存快路径 + 一次同步慢路径」：命中 `globalConfigCache.config` 直接返回；miss 时 `statSync` → `getConfig(...)` → `migrateConfigFields`（[`src/utils/config.ts:912`](../../../claude-code-main/src/utils/config.ts#L912)）→ 写入缓存并 `startGlobalConfigFreshnessWatcher`（[`src/utils/config.ts:997`](../../../claude-code-main/src/utils/config.ts#L997)，`fs.watchFile` 1s 轮询其它进程的写入）。写回走 `saveGlobalConfig`（[`src/utils/config.ts:797`](../../../claude-code-main/src/utils/config.ts#L797)）→ `saveConfigWithLock`，成功后 `writeThroughGlobalConfigCache`（[`src/utils/config.ts:1039`](../../../claude-code-main/src/utils/config.ts#L1039)）让缓存 `mtime` 故意**超过**文件真实 mtime，从 watcher 的 `if (curr.mtimeMs <= globalConfigCache.mtime) return` 里把自己这次写跳过。

**关键锚点**
`getGlobalConfig` @ [`src/utils/config.ts:1044`](../../../claude-code-main/src/utils/config.ts#L1044)；`saveGlobalConfig` @ [`src/utils/config.ts:797`](../../../claude-code-main/src/utils/config.ts#L797)；`migrateConfigFields` @ [`src/utils/config.ts:912`](../../../claude-code-main/src/utils/config.ts#L912)；`startGlobalConfigFreshnessWatcher` @ [`src/utils/config.ts:997`](../../../claude-code-main/src/utils/config.ts#L997)；`writeThroughGlobalConfigCache` @ [`src/utils/config.ts:1039`](../../../claude-code-main/src/utils/config.ts#L1039)；`getGlobalClaudeFile` @ [`src/utils/env.ts:14`](../../../claude-code-main/src/utils/env.ts#L14)；`GlobalConfig` @ [`src/utils/config.ts:183`](../../../claude-code-main/src/utils/config.ts#L183)。

**为什么这么设计**

| 维度 | `GlobalConfig`（`~/.claude.json`） | settings（五个来源） |
| --- | --- | --- |
| 物理形态 | **一个** JSON 文件 | 最多 **5** 个 JSON 文件 + 远程/MDM |
| 读取入口 | `getGlobalConfig` @ [`src/utils/config.ts:1044`](../../../claude-code-main/src/utils/config.ts#L1044) | `getSettingsForSource` @ [`src/utils/settings/settings.ts:309`](../../../claude-code-main/src/utils/settings/settings.ts#L309) / `getInitialSettings` @ [`src/utils/settings/settings.ts:812`](../../../claude-code-main/src/utils/settings/settings.ts#L812) |
| 是否有 schema 校验 | **否**（`getConfig` 只 `jsonParse` + 展开默认值） | **是**（`SettingsSchema()`，zod，[`src/utils/settings/types.ts:255`](../../../claude-code-main/src/utils/settings/types.ts#L255)） |
| 内容性质 | 用户**状态/统计/UI 偏好** + 少量历史遗留 auth 字段 | 用户**显式声明的策略性配置** |
| 写回 | `saveGlobalConfig`（带 file lock） | `updateSettingsForSource`（只允许 `EditableSettingSource`） |
| 变更感知 | `fs.watchFile` 轮询 mtime | `chokidar` + 手动 `notifyChange` |
| 对外规模 | 248 处 `getGlobalConfig()` 调用 | 80 处 `getSettings_DEPRECATED()` 调用 |

具体边界（**同一件事只在一个地方**）：
- `apiKeyHelper`：`GlobalConfig.apiKeyHelper` 有 `@deprecated Use settings.apiKeyHelper instead.`（[`src/utils/config.ts:185`](../../../claude-code-main/src/utils/config.ts#L185)），实际取值只读 settings（`getConfiguredApiKeyHelper` @ [`src/utils/auth.ts:355`](../../../claude-code-main/src/utils/auth.ts#L355)）。
- `env`：**两边都有**。`applySafeConfigEnvironmentVariables` 先 `Object.assign(process.env, filterSettingsEnv(getGlobalConfig().env))`（[`src/utils/managedEnv.ts:136`](../../../claude-code-main/src/utils/managedEnv.ts#L136)），再按来源注入 settings.env；`applyConfigEnvironmentVariables`（[`src/utils/managedEnv.ts:187`](../../../claude-code-main/src/utils/managedEnv.ts#L187)）同样先 GlobalConfig 再 settings。所以 **settings.env 覆盖 GlobalConfig.env**（后赋值）。
- `migrationVersion`：只在 GlobalConfig（[`src/utils/config.ts:577`](../../../claude-code-main/src/utils/config.ts#L577)）。
- `/login` 写入的 key：`primaryApiKey` 在 GlobalConfig（[`src/utils/config.ts:224`](../../../claude-code-main/src/utils/config.ts#L224)）；OAuth token 在 keychain / `.credentials.json`，**不在** GlobalConfig。
- 模型：`settings.model` 在 settings；`/model` 的会话内覆盖在**内存**（[`src/bootstrap/state.ts:838`](../../../claude-code-main/src/bootstrap/state.ts#L838) 的 `getMainLoopModelOverride`），两边都不写。

**常见误解**
- 误解一：「`~/.claude.json` 就是 `~/.claude/settings.json`」。两个不同文件：前者在 `$CLAUDE_CONFIG_DIR` 或 `$HOME` 下（`getGlobalClaudeFile`），后者在 `getClaudeConfigHomeDir()` 即 `$CLAUDE_CONFIG_DIR || ~/.claude` 下（[`src/utils/envUtils.ts:7`](../../../claude-code-main/src/utils/envUtils.ts#L7)）。
- 误解二：「改 `~/.claude.json` 会被立即感知」。watcher 只在 `mtimeMs > cache.mtime` 时重读，且自己写入靠 `Date.now()` 超前**主动跳过**；高频改这个文件时实际生效时机与写入顺序相关。
- 误解三：「GlobalConfig 也有 schema」。没有；这就是为什么它里面留着大量 `@deprecated` 字段（`env`、`apiKeyHelper`、`cachedChangelog`、`customNotifyCommand`）。
- 误解四：「`saveGlobalConfig` 一定会写」。`wouldLoseAuthState`（[`src/utils/config.ts:783`](../../../claude-code-main/src/utils/config.ts#L783)）会在「缓存里有 `oauthAccount` 而新读为空」或「`hasCompletedOnboarding` 从 true 变非 true」时**拒绝写**，并记 `tengu_config_auth_loss_prevented`。

### 阶段 6：env 注入的信任分界与白名单

**做什么**
`applySafeConfigEnvironmentVariables`（[`src/utils/managedEnv.ts:124`](../../../claude-code-main/src/utils/managedEnv.ts#L124)）的执行顺序是刻意串起来的：

1. 快照 CCD spawn env（仅 `CLAUDE_CODE_ENTRYPOINT === 'claude-desktop'`）；
2. `Object.assign(process.env, filterSettingsEnv(getGlobalConfig().env))`；
3. 遍历 `TRUSTED_SETTING_SOURCES`（跳过 policy），`isSettingSourceEnabled(source)` 为真才全量注入 `getSettingsForSource(source)?.env`；
4. **`isRemoteManagedSettingsEligible()`**——因为它的判定要读 `CLAUDE_CODE_USE_BEDROCK` / `ANTHROPIC_BASE_URL`，而这两个可能正是上一步刚注入的；
5. 注入 `getSettingsForSource('policySettings')?.env`；
6. 最后把 `getSettings_DEPRECATED()?.env`（已含 project/local）里落在 `SAFE_ENV_VARS` 的键逐个覆盖进 `process.env`。

`filterSettingsEnv` 是三层剥离的合成：`withoutSSHTunnelVars` → `withoutHostManagedProviderVars` → `withoutCcdSpawnEnvKeys`。

**关键锚点**
`applySafeConfigEnvironmentVariables` @ [`src/utils/managedEnv.ts:124`](../../../claude-code-main/src/utils/managedEnv.ts#L124)；`applyConfigEnvironmentVariables` @ [`src/utils/managedEnv.ts:187`](../../../claude-code-main/src/utils/managedEnv.ts#L187)；`TRUSTED_SETTING_SOURCES` @ [`src/utils/managedEnv.ts:105`](../../../claude-code-main/src/utils/managedEnv.ts#L105)；`isSettingSourceEnabled` @ [`src/utils/settings/constants.ts:174`](../../../claude-code-main/src/utils/settings/constants.ts#L174)；`SAFE_ENV_VARS` @ [`src/utils/managedEnvConstants.ts:108`](../../../claude-code-main/src/utils/managedEnvConstants.ts#L108)。

**为什么这么设计**
第 3↔4 步的顺序依赖在注释里被显式标出（[`src/utils/managedEnv.ts:150-156`](../../../claude-code-main/src/utils/managedEnv.ts#L150-L156)：「The two-phase structure makes the ordering dependency visible: non-policy env → eligibility → policy env.」）。`filterSettingsEnv` 的三层剥离各有明确对象：`claude ssh` 的隧道占位变量不能被远端 `settings.env` 覆盖（否则 header 与代理不一致）；`CLAUDE_CODE_PROVIDER_MANAGED_BY_HOST` 时宿主接管的 provider 变量不许被任何来源改；CCD 模式下桌面宿主自己的 OTEL 等运行变量不许被 `~/.claude.json` 覆盖。

**常见误解**
- 误解一：「`SAFE_ENV_VARS` 是给 policy 用的」。不是；policy/flag/user 走**全量**注入，白名单只用于合并后的 project/local 部分（第 6 步）。
- 误解二：「两次注入内容一样」。`applyConfigEnvironmentVariables` 是**全量**（含 `LD_PRELOAD`、`PATH` 之类），且会清 `clearCACertsCache` / `clearMTLSCache` / `clearProxyCache` 并 `configureGlobalAgents()` 重建代理。
- 误解三：「env 注入会覆盖命令行同名的 export」。`Object.assign(process.env, ...)` 是**覆盖**，所以 settings.env 会压掉 shell 里 export 的同名变量。

### 阶段 7：认证的入口与 `getAuthTokenSource` / `isAnthropicAuthEnabled`

**做什么**
认证有两个互不替代的入口：

- `getAuthTokenSource`（[`src/utils/auth.ts:153`](../../../claude-code-main/src/utils/auth.ts#L153)）回答「**当前用的是哪种 token**」，返回 `{source, hasToken}`，用于 UI 与错误提示；
- `isAnthropicAuthEnabled`（[`src/utils/auth.ts:100`](../../../claude-code-main/src/utils/auth.ts#L100)）回答「**是否走 Anthropic 自己的 1P 认证**」，是 OAuth 相关逻辑的总开关。

`getAuthTokenSource` 的判定顺序：`isBareMode` → `ANTHROPIC_AUTH_TOKEN`（且非 managed OAuth 上下文）→ `CLAUDE_CODE_OAUTH_TOKEN` → OAuth token FD（区分 `..._FILE_DESCRIPTOR` 与 CCR 磁盘回退 `CCR_OAUTH_TOKEN_FILE`）→ `getConfiguredApiKeyHelper()`（**只检查配置、不执行脚本**）→ `getClaudeAIOAuthTokens()` 且 `shouldUseClaudeAIAuth(scopes)` → `none`。

`isAnthropicAuthEnabled` 的判定：`isBareMode` → false；`ANTHROPIC_UNIX_SOCKET` 存在时退化为「是否有 `CLAUDE_CODE_OAUTH_TOKEN`」；否则 `shouldDisableAuth = is3P || (hasExternalAuthToken && !isManagedOAuthContext) || (hasExternalApiKey && !isManagedOAuthContext)`。

**关键锚点**
`isAnthropicAuthEnabled` @ [`src/utils/auth.ts:100`](../../../claude-code-main/src/utils/auth.ts#L100)；`getAuthTokenSource` @ [`src/utils/auth.ts:153`](../../../claude-code-main/src/utils/auth.ts#L153)；`getConfiguredApiKeyHelper` @ [`src/utils/auth.ts:355`](../../../claude-code-main/src/utils/auth.ts#L355)；`shouldUseClaudeAIAuth` @ [`src/services/oauth/client.ts:38`](../../../claude-code-main/src/services/oauth/client.ts#L38)。

**为什么这么设计**
两个函数注释互相指认「this code is closely related to …」，说明它们必须保持判定一致：`getAuthTokenSource` 说「有 token」，`isAnthropicAuthEnabled` 说「用 1P 认证」，两者矛盾时会出现「header 形态与代理注入不一致」的 401。`ANTHROPIC_UNIX_SOCKET` 那一段的注释把这个失效模式写得很具体：`claude ssh` 远端必须**忽略**自己 `~/.claude` 里的 `apiKeyHelper` / `settings.env.ANTHROPIC_API_KEY`，否则 header 与本地注入代理不匹配，API 会返回 `invalid x-api-key`。

`getAuthTokenSource` 对 apiKeyHelper **只看配置不执行**，注释理由是避免「信任建立之前执行任意代码」。

**常见误解**
- 误解一：「`getAuthTokenSource` 会告诉你 API key 的值」。不会，它只给来源枚举。
- 误解二：「Bedrock/Vertex 也走这条链」。3P 用户的凭据由 AWS/GCP 侧解决，`getAuthTokenSource` 对它们通常落到 `none`，关键是 `isAnthropicAuthEnabled` 因 `is3P` 返回 false。
- 误解三：「`preferThirdPartyAuthentication` 是给 3P 用的」。它在 [`src/bootstrap/state.ts:1234`](../../../claude-code-main/src/bootstrap/state.ts#L1234)，语义是「非交互会话且客户端不是 claude-vscode」，与 Bedrock/Vertex 无关。

### 阶段 8：`getAnthropicApiKey` 的完整决策链

**做什么**
`getAnthropicApiKey`（[`src/utils/auth.ts:214`](../../../claude-code-main/src/utils/auth.ts#L214)）只是 `getAnthropicApiKeyWithSource`（[`src/utils/auth.ts:226`](../../../claude-code-main/src/utils/auth.ts#L226)）的取值壳。后者按固定顺序返回 `{key, source}`，`source` 取值域为 `ApiKeySource`：`'ANTHROPIC_API_KEY' | 'apiKeyHelper' | '/login managed key' | 'none'`。

`hasAnthropicApiKeyAuth`（[`src/utils/auth.ts:219`](../../../claude-code-main/src/utils/auth.ts#L219)）与 `isAnthropicAuthEnabled` 都会用 `skipRetrievingKeyFromApiKeyHelper: true` 调它——即**只要来源是 apiKeyHelper 就算有 key**，即使值为 null。

**API key 获取决策链**（括号内为实测行号）

```mermaid
flowchart TD
    A["getAnthropicApiKeyWithSource()<br/>src/utils/auth.ts:226"] --> B{"isBareMode()<br/>auth.ts:235"}
    B -->|是| B1{"process.env.ANTHROPIC_API_KEY<br/>auth.ts:236"}
    B1 -->|有| R1["key=env, source=ANTHROPIC_API_KEY"]
    B1 -->|无| B2{"getConfiguredApiKeyHelper()<br/>auth.ts:239"}
    B2 -->|有| R2["key=null 或 cached, source=apiKeyHelper"]
    B2 -->|无| R3["key=null, source=none<br/>auth.ts:247"]

    B -->|否| C["apiKeyEnv = isRunningOnHomespace() ? undefined : process.env.ANTHROPIC_API_KEY<br/>auth.ts:252"]
    C --> D{"preferThirdPartyAuthentication() && apiKeyEnv<br/>auth.ts:258"}
    D -->|是| R1
    D -->|否| E{"isEnvTruthy(CI) || NODE_ENV==='test'<br/>auth.ts:265"}
    E -->|是| E1{"getApiKeyFromFileDescriptor()<br/>auth.ts:267"}
    E1 -->|有| R1
    E1 -->|无| E2{"apiKeyEnv 与 OAuth env 全无<br/>auth.ts:275"}
    E2 -->|是| THROW["throw: ANTHROPIC_API_KEY or CLAUDE_CODE_OAUTH_TOKEN required<br/>auth.ts:280"]
    E2 -->|否| E3{"apiKeyEnv<br/>auth.ts:285"}
    E3 -->|有| R1
    E3 -->|无| R3

    E -->|否| F{"apiKeyEnv 且已批准<br/>customApiKeyResponses.approved<br/>auth.ts:301"}
    F -->|是| R1
    F -->|否| G{"getApiKeyFromFileDescriptor()<br/>auth.ts:312"}
    G -->|有| R1
    G -->|无| H{"getConfiguredApiKeyHelper()<br/>auth.ts:321"}
    H -->|有| H1{"skipRetrievingKeyFromApiKeyHelper<br/>auth.ts:323"}
    H1 -->|是| R2
    H1 -->|否| H2["key=getApiKeyFromApiKeyHelperCached()<br/>source=apiKeyHelper<br/>auth.ts:334"]
    H -->|无| I["getApiKeyFromConfigOrMacOSKeychain()<br/>auth.ts:339"]
    I -->|命中| I1["source=/login managed key<br/>keychain 或 getGlobalConfig().primaryApiKey"]
    I -->|未命中| R3
```

`getApiKeyFromConfigOrMacOSKeychain`（[`src/utils/auth.ts:1051`](../../../claude-code-main/src/utils/auth.ts#L1051)，`memoize`）内部：`isBareMode` → null；**darwin** 时先看 `getLegacyApiKeyPrefetchResult()`（预取结果），有 `stdout` 就返回 `/login managed key`，预取「已完成但没有 key」则**不重试**而直接落到 config；没有预取才同步 `execSyncWithDefaults_DEPRECATED('security find-generic-password …')`；最后读 `getGlobalConfig().primaryApiKey`。

**关键锚点**
`getAnthropicApiKey` @ [`src/utils/auth.ts:214`](../../../claude-code-main/src/utils/auth.ts#L214)；`getAnthropicApiKeyWithSource` @ [`src/utils/auth.ts:226`](../../../claude-code-main/src/utils/auth.ts#L226)；`getApiKeyFromConfigOrMacOSKeychain` @ [`src/utils/auth.ts:1051`](../../../claude-code-main/src/utils/auth.ts#L1051)；`getApiKeyFromApiKeyHelper` @ [`src/utils/auth.ts:469`](../../../claude-code-main/src/utils/auth.ts#L469)；`getAuthTokenSource` @ [`src/utils/auth.ts:153`](../../../claude-code-main/src/utils/auth.ts#L153)。

**为什么这么设计**
- `apiKeyHelper` 优先级**高于** keychain 且**不得回退**：[`src/utils/auth.ts:329-332`](../../../claude-code-main/src/utils/auth.ts#L329-L332) 注释明确「Cache may be cold… Return null with source='apiKeyHelper' rather than falling through to keychain — apiKeyHelper must win」。
- `apiKeyHelper` 有 TTL 与 stale-while-revalidate：`getApiKeyFromApiKeyHelper`（[`src/utils/auth.ts:469`](../../../claude-code-main/src/utils/auth.ts#L469)）在缓存过期时**先返回旧值**、后台 `_runAndCache` 刷新；失败时若已有可用旧值就保留旧值，冷缓存才写入 `' '` 这个哨兵值以防止回退到 OAuth。
- `apiKeyHelper` 来自 project/local settings 时，执行前必须 `checkHasTrustDialogAccepted()`，否则返回 null 并记 `tengu_apiKeyHelper_missing_trust11`（`_executeApiKeyHelper`，[`src/utils/auth.ts:538`](../../../claude-code-main/src/utils/auth.ts#L538)）。

**常见误解**
- 误解一：「`getAnthropicApiKey` 会跑 apiKeyHelper」。不会——它只用**同步缓存**；真正跑脚本的是 `getApiKeyFromApiKeyHelper()`（异步，调用方须自行 await）。
- 误解二：「keychain 读不到就报错」。逐级 fallback，最终返回 `{key:null, source:'none'}`，不抛错（唯一抛错点是 CI/test 且两个 env 都没有）。
- 误解三：「`/login managed key` 一定是 keychain」。非 darwin 完全是 `getGlobalConfig().primaryApiKey`。
- 误解四：「`ANTHROPIC_API_KEY` 一定优先」。要先过 `customApiKeyResponses.approved` 白名单（[`src/utils/auth.ts:301`](../../../claude-code-main/src/utils/auth.ts#L301)）；未批准的 env key 不会在这一支被返回。

### 阶段 9：OAuth token 与 secureStorage 的三种实现

**做什么**
`getSecureStorage()`（[`src/utils/secureStorage/index.ts:9`](../../../claude-code-main/src/utils/secureStorage/index.ts#L9)）：darwin → `createFallbackStorage(macOsKeychainStorage, plainTextStorage)`；其它平台（含 Linux，注释写 `TODO: add libsecret support`）→ 直接 `plainTextStorage`。

- `macOsKeychainStorage`（[`src/utils/secureStorage/macOsKeychainStorage.ts:26`](../../../claude-code-main/src/utils/secureStorage/macOsKeychainStorage.ts#L26)）：`security find-generic-password -a <user> -w -s <service>`，带 TTL 缓存与 stale-while-error（读失败时保留旧值，避免瞬间变成「未登录」）。
- `plainTextStorage`（[`src/utils/secureStorage/plainTextStorage.ts:19`](../../../claude-code-main/src/utils/secureStorage/plainTextStorage.ts#L19)）：读写 `getClaudeConfigHomeDir()/.credentials.json`。
- `createFallbackStorage`（[`src/utils/secureStorage/fallbackStorage.ts:7`](../../../claude-code-main/src/utils/secureStorage/fallbackStorage.ts#L7)）：读时 primary 非空则用 primary，否则 secondary；`update` 时 primary 成功且 primary 原本为空 → **删除 secondary**（注释：host 与容器共享 `.claude` 时避免凭据错位）；primary 失败而 secondary 成功 → 尽力删除 primary 的旧条目，避免旧 refresh token 遮住新写入的（注释指向 #30337 的 /login 循环）。

`getClaudeAIOAuthTokens`（[`src/utils/auth.ts:1255`](../../../claude-code-main/src/utils/auth.ts#L1255)，`memoize`）的顺序：`isBareMode` → null；`CLAUDE_CODE_OAUTH_TOKEN` → 构造 inference-only token（`subscriptionType: null`）；OAuth FD → 同样构造；否则 `getSecureStorage().read()?.claudeAiOauth`。写入走 `saveOAuthTokensIfNeeded`（[`src/utils/auth.ts:1194`](../../../claude-code-main/src/utils/auth.ts#L1194)）：scope 不含 Claude.ai inference 直接跳过；无 `refreshToken` / `expiresAt` 视为 inference-only 也跳过；否则读旧值、**保留旧的 `subscriptionType` / `rateLimitTier`**（注释：profile 拉取失败时不拿 null 覆盖有效订阅）、再 `secureStorage.update()`，成功后清 `getClaudeAIOAuthTokens` / betas / tool schema 缓存。

**关键锚点**
`getSecureStorage` @ [`src/utils/secureStorage/index.ts:9`](../../../claude-code-main/src/utils/secureStorage/index.ts#L9)；`createFallbackStorage` @ [`src/utils/secureStorage/fallbackStorage.ts:7`](../../../claude-code-main/src/utils/secureStorage/fallbackStorage.ts#L7)；`plainTextStorage` @ [`src/utils/secureStorage/plainTextStorage.ts:19`](../../../claude-code-main/src/utils/secureStorage/plainTextStorage.ts#L19)；`macOsKeychainStorage` @ [`src/utils/secureStorage/macOsKeychainStorage.ts:26`](../../../claude-code-main/src/utils/secureStorage/macOsKeychainStorage.ts#L26)；`getClaudeAIOAuthTokens` @ [`src/utils/auth.ts:1255`](../../../claude-code-main/src/utils/auth.ts#L1255)；`saveOAuthTokensIfNeeded` @ [`src/utils/auth.ts:1194`](../../../claude-code-main/src/utils/auth.ts#L1194)。

**为什么这么设计**
`fallbackStorage` 的「主成功则删副」逻辑注释给了具体场景：host 与容器共用同一个 `.claude` 目录时，两侧写入位置不同会造成读到旧凭据。

**常见误解**
- 误解一：「非 macOS 也会有系统级密钥库」。当前实现没有，Linux 走明文文件。
- 误解二：「OAuth token 存在 `~/.claude.json`」。不在；在 keychain 或 `.credentials.json` 的 `claudeAiOauth` 字段。
- 误解三：「env 注入的 OAuth token 也会被持久化」。`saveOAuthTokensIfNeeded` 对无 refresh/expiry 的 token 直接返回 success 但不写盘。

### 阶段 10：模型解析——规范化、allowlist、降级

**做什么**
四层：

1. **取用户设定**：`getUserSpecifiedModelSetting`（[`src/utils/model/model.ts:61`](../../../claude-code-main/src/utils/model/model.ts#L61)）——`getMainLoopModelOverride()`（[`src/bootstrap/state.ts:838`](../../../claude-code-main/src/bootstrap/state.ts#L838)，`/model` 或 `--model` 写入的内存值）优先；没有则 `process.env.ANTHROPIC_MODEL || getSettings_DEPRECATED().model`。最后过 `isModelAllowed`（[`src/utils/model/modelAllowlist.ts:100`](../../../claude-code-main/src/utils/model/modelAllowlist.ts#L100)）：不在 `availableModels` allowlist 内就**当作没设**返回 `undefined`。
2. **规范化**：`parseUserSpecifiedModel`（[`src/utils/model/model.ts:445`](../../../claude-code-main/src/utils/model/model.ts#L445)）——`trim` + `toLowerCase`；识别 `[1m]` 后缀并剥离；`isModelAlias`（[`src/utils/model/aliases.ts:12`](../../../claude-code-main/src/utils/model/aliases.ts#L12)，取值在 [`src/utils/model/aliases.ts:1`](../../../claude-code-main/src/utils/model/aliases.ts#L1) 的 `MODEL_ALIASES`）命中则按别名解析（`sonnet`→`getDefaultSonnetModel()`、`opus`→`getDefaultOpusModel()`、`haiku`→`getDefaultHaikuModel()`、`best`→`getBestModel()`（[`src/utils/model/model.ts:100`](../../../claude-code-main/src/utils/model/model.ts#L100)）→`getDefaultOpusModel()`、`opusplan`→Sonnet + plan 模式切 Opus）；firstParty 且是 legacy Opus 4/4.1 且 `isLegacyModelRemapEnabled()` 则静默重映射到当前 Opus 默认；非别名则**保留原始大小写**（为了 Azure Foundry 的 deployment id），只重挂 `[1m]`。
3. **默认与降级**：`getMainLoopModel`（[`src/utils/model/model.ts:92`](../../../claude-code-main/src/utils/model/model.ts#L92)）= 有用户值就 `parseUserSpecifiedModel(用户值)`，否则 `getDefaultMainLoopModel()`（[`src/utils/model/model.ts:206`](../../../claude-code-main/src/utils/model/model.ts#L206)）= `parseUserSpecifiedModel(getDefaultMainLoopModelSetting())`（[`src/utils/model/model.ts:178`](../../../claude-code-main/src/utils/model/model.ts#L178)，Max / Team Premium → Opus，其余 → Sonnet，ant → flag config 的 `defaultModel` 或 Opus+`[1m]`）。运行时再经 `getRuntimeMainLoopModel`（[`src/utils/model/model.ts:145`](../../../claude-code-main/src/utils/model/model.ts#L145)）按 permissionMode 改：`opusplan` + plan 模式 → Opus（不带 `[1m]`）；`haiku` + plan 模式 → Sonnet。
4. **发给 API 前**：`normalizeModelStringForAPI`（[`src/utils/model/model.ts:616`](../../../claude-code-main/src/utils/model/model.ts#L616)）把 `[1m]` / `[2m]` 后缀**去掉**。

**校验**：`validateModel`（[`src/utils/model/validateModel.ts:20`](../../../claude-code-main/src/utils/model/validateModel.ts#L20)）顺序是「空 → allowlist → 已知别名（直接 valid）→ `ANTHROPIC_CUSTOM_MODEL_OPTION`（直接 valid）→ 缓存 → 真发一次 `sideQuery({max_tokens:1, maxRetries:0})` 探测」。`NotFoundError` 时用 `get3PFallbackSuggestion` 给出 3P 的替代模型名。`getModelDeprecationWarning`（[`src/utils/model/deprecation.ts:88`](../../../claude-code-main/src/utils/model/deprecation.ts#L88)）按 `DEPRECATED_MODELS` 的 `retirementDates[provider]` 逐 provider 判定。

**关键锚点**
`getUserSpecifiedModelSetting` @ [`src/utils/model/model.ts:61`](../../../claude-code-main/src/utils/model/model.ts#L61)；`getMainLoopModel` @ [`src/utils/model/model.ts:92`](../../../claude-code-main/src/utils/model/model.ts#L92)；`getBestModel` @ [`src/utils/model/model.ts:100`](../../../claude-code-main/src/utils/model/model.ts#L100)；`getDefaultMainLoopModelSetting` @ [`src/utils/model/model.ts:178`](../../../claude-code-main/src/utils/model/model.ts#L178)；`getRuntimeMainLoopModel` @ [`src/utils/model/model.ts:145`](../../../claude-code-main/src/utils/model/model.ts#L145)；`parseUserSpecifiedModel` @ [`src/utils/model/model.ts:445`](../../../claude-code-main/src/utils/model/model.ts#L445)；`isModelAllowed` @ [`src/utils/model/modelAllowlist.ts:100`](../../../claude-code-main/src/utils/model/modelAllowlist.ts#L100)；`validateModel` @ [`src/utils/model/validateModel.ts:20`](../../../claude-code-main/src/utils/model/validateModel.ts#L20)；`resolveOverriddenModel` @ [`src/utils/model/modelStrings.ts:84`](../../../claude-code-main/src/utils/model/modelStrings.ts#L84)；`getAPIProvider` @ [`src/utils/model/providers.ts:6`](../../../claude-code-main/src/utils/model/providers.ts#L6)。

**能力判定在哪**
| 能力 | 判定函数 | 位置 | 依据 |
| --- | --- | --- | --- |
| 1M 上下文（是否带 1m 后缀标记） | `has1mContext` | [`src/utils/context.ts:35`](../../../claude-code-main/src/utils/context.ts#L35) | 正则 `/\[1m\]/i`，且 `is1mContextDisabled()`（[`src/utils/context.ts:31`](../../../claude-code-main/src/utils/context.ts#L31)，读 `CLAUDE_CODE_DISABLE_1M_CONTEXT`）为真时恒 false |
| 模型本身是否支持 1M | `modelSupports1M` | [`src/utils/context.ts:43`](../../../claude-code-main/src/utils/context.ts#L43) | `getCanonicalName` 后匹配 `claude-sonnet-4` / `opus-4-6`（注释标 `@[MODEL LAUNCH]`） |
| 实际上下文窗口 | `getContextWindowForModel` | [`src/utils/context.ts:51`](../../../claude-code-main/src/utils/context.ts#L51) | ant 的 `CLAUDE_CODE_MAX_CONTEXT_TOKENS` 最高优先 → `[1m]` 标记 → `getModelCapability().max_input_tokens` → 1M beta header + `modelSupports1M` → sonnet-4-6 实验开关 → ant 模型配置 → `MODEL_CONTEXT_WINDOW_DEFAULT` |
| 服务端能力缓存 | `getModelCapability` | [`src/utils/model/modelCapabilities.ts:75`](../../../claude-code-main/src/utils/model/modelCapabilities.ts#L75) | `~/.claude/cache/model-capabilities.json`；**仅** `USER_TYPE==='ant'` + firstParty + 官方 baseURL 时生效 |
| 1M 订阅资格 | `checkOpus1mAccess` | [`src/utils/model/check1mAccess.ts:46`](../../../claude-code-main/src/utils/model/check1mAccess.ts#L46) | 订阅者看 extra usage，非订阅者（API/PAYG）直接 true |
| thinking | `modelSupportsThinking` | [`src/utils/thinking.ts:90`](../../../claude-code-main/src/utils/thinking.ts#L90) | 3P override（`get3PModelCapabilityOverride`）→ ant 模型配置 → firstParty/Foundry 除 `claude-3-` 外全支持 → 3P 需 `sonnet-4`/`opus-4` |
| thinking 默认开关 | `shouldEnableThinkingByDefault` | [`src/utils/thinking.ts:146`](../../../claude-code-main/src/utils/thinking.ts#L146) | `MAX_THINKING_TOKENS` → `settings.alwaysThinkingEnabled === false` → 默认 true |
| advisor | `modelSupportsAdvisor` | [`src/utils/advisor.ts:89`](../../../claude-code-main/src/utils/advisor.ts#L89) | 字符串含 `opus-4-6` / `sonnet-4-6`，或 ant |
| advisor 总开关 | `isAdvisorEnabled` | [`src/utils/advisor.ts:60`](../../../claude-code-main/src/utils/advisor.ts#L60) | `CLAUDE_CODE_DISABLE_ADVISOR_TOOL` → `shouldIncludeFirstPartyOnlyBetas()` → `getAdvisorConfig().enabled` |

**为什么这么设计**
- 保留原始大小写：注释明写「Preserve original case for custom model names (e.g., Azure Foundry deployment IDs)」。
- `[1m]` 用后缀而非独立模型名：这样一个后缀可以挂在任意别名上（`haiku[1m]`、`sonnet[1m]`），`MODEL_ALIASES` 里只有 `sonnet[1m]`/`opus[1m]` 两个显式项，其余由 `parseUserSpecifiedModel` 兜住。
- `getRuntimeMainLoopModel` 而不是在 `getMainLoopModel` 里判 plan：plan 模式是**运行时**状态，会随用户切换模式变化。

**常见误解**
- 误解一：「`settings.model` 直接就是模型 ID」。可能是别名（`opusplan`/`best`），必须过 `parseUserSpecifiedModel`。
- 误解二：「不受 allowlist 限制的模型会被拒绝并报错」。`isModelAllowed` 为假时 `getUserSpecifiedModelSetting` **静默返回 undefined**，于是走默认模型，调用方拿不到「被拒」信息。
- 误解三：「`validateModel` 只是本地校验」。它会真发一次 API 请求（`sideQuery`）。
- 误解四：「`--fallback-model` 是通用机制」。它在 [`src/main.tsx:1000`](../../../claude-code-main/src/main.tsx#L1000) 的 help 里明确写「only works with --print」。
- 误解五：「1M 上下文就是 100 万 token」。`getContextWindowForModel` 有多级降级，ant override 与 `is1mContextDisabled()` 都能把它压回 `MODEL_CONTEXT_WINDOW_DEFAULT`。

### 阶段 11：配置迁移

**做什么**
两处：

1. **字段级即时迁移**：`getGlobalConfig` 每次读到配置都过 `migrateConfigFields`（[`src/utils/config.ts:912`](../../../claude-code-main/src/utils/config.ts#L912)）——只在 `installMethod === undefined` 时执行，把旧的 `autoUpdaterStatus` 映射到新的 `installMethod` / `autoUpdates`。
2. **启动期一次性迁移**：`runMigrations`（[`src/main.tsx:326`](../../../claude-code-main/src/main.tsx#L326)），在 `preAction` 的 `init()` **之后**调用。门控是 `getGlobalConfig().migrationVersion !== CURRENT_MIGRATION_VERSION`（[`src/main.tsx:325`](../../../claude-code-main/src/main.tsx#L325)，当前值 11）。顺序执行的 11 个同步迁移：`migrateAutoUpdatesToSettings`、`migrateBypassPermissionsAcceptedToSettings`、`migrateEnableAllProjectMcpServersToSettings`、`resetProToOpusDefault`、`migrateSonnet1mToSonnet45`、`migrateLegacyOpusToCurrent`、`migrateSonnet45ToSonnet46`、`migrateOpusToOpus1m`、`migrateReplBridgeEnabledToRemoteControlAtStartup`，然后 `feature('TRANSCRIPT_CLASSIFIER')` 内的 `resetAutoModeOptInForDefaultOffer`、`"external" === 'ant'` 内的 `migrateFennecToOpus`。最后 `saveGlobalConfig` 把 `migrationVersion` 写成 11。之后还有一个**异步、fire-and-forget** 的 `migrateChangelogFromConfig()`（[`src/utils/releaseNotes.ts:55`](../../../claude-code-main/src/utils/releaseNotes.ts#L55)），失败静默（下次启动重试）。

**关键锚点**
`runMigrations` @ [`src/main.tsx:326`](../../../claude-code-main/src/main.tsx#L326)；`CURRENT_MIGRATION_VERSION` @ [`src/main.tsx:325`](../../../claude-code-main/src/main.tsx#L325)；`migrateConfigFields` @ [`src/utils/config.ts:912`](../../../claude-code-main/src/utils/config.ts#L912)；`migrateSonnet1mToSonnet45` @ [`src/migrations/migrateSonnet1mToSonnet45.ts:25`](../../../claude-code-main/src/migrations/migrateSonnet1mToSonnet45.ts#L25)；`migrateAutoUpdatesToSettings` @ [`src/migrations/migrateAutoUpdatesToSettings.ts:13`](../../../claude-code-main/src/migrations/migrateAutoUpdatesToSettings.ts#L13)。

**为什么这么设计**
迁移方向统一是 **GlobalConfig → settings**（把用户状态里表达过的意图固化成 `env` / `permissions` 键），然后从 GlobalConfig 删掉旧字段。`migrateSonnet1mToSonnet45` 的注释把理由说得很清楚：`sonnet` 别名现在指向 4.6，而当初设 `sonnet[1m]` 的人要的是 **4.5 的 1M**，所以必须钉到显式版本号；并且它**只读 `userSettings`**（不读合并结果），避免把项目级 `sonnet[1m]` 提升成全局默认。`migrationVersion` 门控的目的注释也写了：避免每次启动都跑 11 次 `saveGlobalConfig` 的加锁 + 重读。

**常见误解**
- 误解一：「迁移会修用户手写的错误配置」。不会；迁移只处理特定字段的**已知旧形态**。
- 误解二：「`migrateConfigFields` 属于 migrations 目录」。不属于，它在 `src/utils/config.ts` 内，且每次读都执行（有 `installMethod !== undefined` 短路）。
- 误解三：「`CURRENT_MIGRATION_VERSION` 不变就不会跑任何迁移」。异步的 `migrateChangelogFromConfig` 在门控**之外**，每次启动都跑。
- 误解四：「迁移失败会阻断启动」。同步迁移各自 try/catch 并 `logError`，`runMigrations` 本身不会因单个迁移失败而中断。

### 阶段 12：变更传播——文件监听、内部写屏蔽与重算

**做什么**
`settingsChangeDetector.initialize()`（[`src/utils/settings/changeDetector.ts:84`](../../../claude-code-main/src/utils/settings/changeDetector.ts#L84)）在 `init()` 之后被 `void` 调用（[`src/main.tsx:422`](../../../claude-code-main/src/main.tsx#L422)）。它用 `chokidar` 监听各来源的 settings 文件与 `managed-settings.d/`，并**跳过 `flagSettings`**（注释：CLI 提供、会话内不会变，且可能是 `$TMPDIR` 里的特殊文件导致 watcher 挂起）；`policySettings` 另有 `startMdmPoll` 轮询注册表/plist。

变更确认后 `fanOut(source)`（[`src/utils/settings/changeDetector.ts:437`](../../../claude-code-main/src/utils/settings/changeDetector.ts#L437)）→ `resetSettingsCache()` → `settingsChanged.emit(source)`。`applySettingsChange`（[`src/utils/settings/applySettingsChange.ts:33`](../../../claude-code-main/src/utils/settings/applySettingsChange.ts#L33)）是消费端：重读 `getInitialSettings()`、重算权限规则与 hooks 快照、把 `settings` 与 `toolPermissionContext` 写回 AppState，并在 `effortLevel` 变化时同步 `effortValue`（只在**新值已定义**时传播，避免清掉 `--effort` 的会话值）。

自己写文件时靠 `markInternalWrite`（[`src/utils/settings/internalWrites.ts:17`](../../../claude-code-main/src/utils/settings/internalWrites.ts#L17)）+ `consumeInternalWrite`（[`src/utils/settings/internalWrites.ts:26`](../../../claude-code-main/src/utils/settings/internalWrites.ts#L26)，5s 窗口）抑制回环：`updateSettingsForSource`（[`src/utils/settings/settings.ts:416`](../../../claude-code-main/src/utils/settings/settings.ts#L416)）在写盘前 `markInternalWrite(filePath)`。

**关键锚点**
`initialize` @ [`src/utils/settings/changeDetector.ts:84`](../../../claude-code-main/src/utils/settings/changeDetector.ts#L84)；`notifyChange` @ [`src/utils/settings/changeDetector.ts:447`](../../../claude-code-main/src/utils/settings/changeDetector.ts#L447)；`applySettingsChange` @ [`src/utils/settings/applySettingsChange.ts:33`](../../../claude-code-main/src/utils/settings/applySettingsChange.ts#L33)；`markInternalWrite` @ [`src/utils/settings/internalWrites.ts:17`](../../../claude-code-main/src/utils/settings/internalWrites.ts#L17)；`updateSettingsForSource` @ [`src/utils/settings/settings.ts:416`](../../../claude-code-main/src/utils/settings/settings.ts#L416)。

**为什么这么设计**
`updateSettingsForSource` 刻意**绕过每来源缓存**去读（调 `getSettingsForSourceUncached`），注释说明原因：`mergeWith` 会 mutate target（含嵌套引用），若用缓存对象做 target，写盘失败就会把未持久化的状态泄漏到缓存里。写成功后 `resetSettingsCache()`，`localSettings` 还会 `void addFileGlobRuleToGitignore(...)` 把 `.claude/settings.local.json` 加进 `.gitignore`。

**常见误解**
- 误解一：「所有来源都会热更新」。`flagSettings` 明确不监听。
- 误解二：「写 settings 后立即重算」。`markInternalWrite` 的 5s 窗口会让自己的写入**不**触发 `applySettingsChange`，所以 AppState 不会自动刷新（`effortLevel` 那段注释就是在描述这个后果）。
- 误解三：「远程托管设置的变更靠文件监听」。它靠 `notifyChange('policySettings')` 显式触发（[`src/services/remoteManagedSettings/index.ts:514`](../../../claude-code-main/src/services/remoteManagedSettings/index.ts#L514) 的 `loadRemoteManagedSettings` 拉到新值后）。
- 误解四：「删除 settings 键用 `delete`」。注释要求写成 `key: undefined`——`mergeWith` 的 customizer 只在「键存在且值为 undefined」时删。

## 4. 锚点表

| # | 符号 | 位置 | 说明 |
| --- | --- | --- | --- |
| 1 | `SETTING_SOURCES` | [`src/utils/settings/constants.ts:7`](../../../claude-code-main/src/utils/settings/constants.ts#L7) | 五个来源的声明顺序；注释写「later sources override earlier ones」 |
| 2 | `SettingSource` | [`src/utils/settings/constants.ts:24`](../../../claude-code-main/src/utils/settings/constants.ts#L24) | 由常量数组推导的联合类型，值域只有 5 个 |
| 3 | `parseSettingSourcesFlag` | [`src/utils/settings/constants.ts:128`](../../../claude-code-main/src/utils/settings/constants.ts#L128) | `--setting-sources` 解析；只认 user/project/local |
| 4 | `getEnabledSettingSources` | [`src/utils/settings/constants.ts:159`](../../../claude-code-main/src/utils/settings/constants.ts#L159) | 在 allowed 基础上无条件追加 policy 与 flag，顺序即合并顺序 |
| 5 | `isSettingSourceEnabled` | [`src/utils/settings/constants.ts:174`](../../../claude-code-main/src/utils/settings/constants.ts#L174) | 供 managedEnv 判断某个来源的 env 是否可注入 |
| 6 | `EditableSettingSource` | [`src/utils/settings/constants.ts:182`](../../../claude-code-main/src/utils/settings/constants.ts#L182) | 可写来源 = 排除 policy 与 flag |
| 7 | `getAllowedSettingSources` | [`src/bootstrap/state.ts:1226`](../../../claude-code-main/src/bootstrap/state.ts#L1226) | 从 bootstrap STATE 读 allowed 列表 |
| 8 | `getSettingsRootPathForSource` | [`src/utils/settings/settings.ts:239`](../../../claude-code-main/src/utils/settings/settings.ts#L239) | 各来源的根目录：user 用 config home，project/local/policy 用 originalCwd，flag 用 `dirname` |
| 9 | `getSettingsFilePathForSource` | [`src/utils/settings/settings.ts:274`](../../../claude-code-main/src/utils/settings/settings.ts#L274) | 各来源的完整文件路径；policy 固定返回 managed-settings.json |
| 10 | `getRelativeSettingsFilePathForSource` | [`src/utils/settings/settings.ts:298`](../../../claude-code-main/src/utils/settings/settings.ts#L298) | `.claude/settings.json` / `.claude/settings.local.json` |
| 11 | `getSettingsForSource` | [`src/utils/settings/settings.ts:309`](../../../claude-code-main/src/utils/settings/settings.ts#L309) | 分来源读取入口，带每来源缓存（entry_anchor） |
| 12 | `getSettingsForSourceUncached` | [`src/utils/settings/settings.ts:319`](../../../claude-code-main/src/utils/settings/settings.ts#L319) | policy 的四选一逻辑与 flag 的内联合并都在这里 |
| 13 | `loadSettingsFromDisk` | [`src/utils/settings/settings.ts:645`](../../../claude-code-main/src/utils/settings/settings.ts#L645) | 按 getEnabledSettingSources 顺序深合并成一份快照 |
| 14 | `getInitialSettings` | [`src/utils/settings/settings.ts:812`](../../../claude-code-main/src/utils/settings/settings.ts#L812) | 合并快照的正式入口 |
| 15 | `getSettings_DEPRECATED` | [`src/utils/settings/settings.ts:820`](../../../claude-code-main/src/utils/settings/settings.ts#L820) | 上者的别名，80 处调用方仍在用这个名字 |
| 16 | `getSettingsWithErrors` | [`src/utils/settings/settings.ts:856`](../../../claude-code-main/src/utils/settings/settings.ts#L856) | 快照 + 校验错误，带 session 级缓存 |
| 17 | `getSettingsWithSources` | [`src/utils/settings/settings.ts:836`](../../../claude-code-main/src/utils/settings/settings.ts#L836) | 每次先 resetSettingsCache 再读，保证 effective 与 sources 一致 |
| 18 | `updateSettingsForSource` | [`src/utils/settings/settings.ts:416`](../../../claude-code-main/src/utils/settings/settings.ts#L416) | 唯一写 settings 的入口；写前 markInternalWrite，成功后 resetSettingsCache |
| 19 | `settingsMergeCustomizer` | [`src/utils/settings/settings.ts:538`](../../../claude-code-main/src/utils/settings/settings.ts#L538) | 数组拼接去重，其余交给 lodash 默认深合并 |
| 20 | `parseSettingsFile` | [`src/utils/settings/settings.ts:178`](../../../claude-code-main/src/utils/settings/settings.ts#L178) | 读文件 + 剔除坏权限规则 + zod 校验，返回值会 clone |
| 21 | `loadManagedFileSettings` | [`src/utils/settings/settings.ts:74`](../../../claude-code-main/src/utils/settings/settings.ts#L74) | managed-settings.json 为基底，drop-in 目录按名排序覆盖 |
| 22 | `getPolicySettingsOrigin` | [`src/utils/settings/settings.ts:375`](../../../claude-code-main/src/utils/settings/settings.ts#L375) | 返回 remote/plist/hklm/file/hkcu 中真正生效的那一个 |
| 23 | `hasSkipDangerousModePermissionPrompt` | [`src/utils/settings/settings.ts:882`](../../../claude-code-main/src/utils/settings/settings.ts#L882) | 只查 user/local/flag/policy 四个来源，**排除 projectSettings** |
| 24 | `getAutoModeConfig` | [`src/utils/settings/settings.ts:936`](../../../claude-code-main/src/utils/settings/settings.ts#L936) | feature('TRANSCRIPT_CLASSIFIER') 内才合并 autoMode 配置 |
| 25 | `getManagedFilePath` | [`src/utils/settings/managedPath.ts:8`](../../../claude-code-main/src/utils/settings/managedPath.ts#L8) | macOS `/Library/Application Support/ClaudeCode`、Win `C:\Program Files\ClaudeCode`、其它 `/etc/claude-code` |
| 26 | `getManagedSettingsDropInDir` | [`src/utils/settings/managedPath.ts:32`](../../../claude-code-main/src/utils/settings/managedPath.ts#L32) | `managed-settings.d` 子目录 |
| 27 | `SettingsSchema` | [`src/utils/settings/types.ts:255`](../../../claude-code-main/src/utils/settings/types.ts#L255) | settings 的唯一校验 schema（lazySchema） |
| 28 | `SettingsJson` | [`src/utils/settings/types.ts:1104`](../../../claude-code-main/src/utils/settings/types.ts#L1104) | 从 SettingsSchema 推导的类型 |
| 29 | `apiKeyHelper` | [`src/utils/settings/types.ts:262`](../../../claude-code-main/src/utils/settings/types.ts#L262) | settings 侧的 helper 字段（GlobalConfig 里的同名已 deprecated） |
| 30 | `availableModels` | [`src/utils/settings/types.ts:380`](../../../claude-code-main/src/utils/settings/types.ts#L380) | 企业模型 allowlist，支持家族别名与版本前缀 |
| 31 | `modelOverrides` | [`src/utils/settings/types.ts:391`](../../../claude-code-main/src/utils/settings/types.ts#L391) | 规范 ID ↔ provider 具体 ID 的映射表 |
| 32 | `forceLoginMethod` | [`src/utils/settings/types.ts:624`](../../../claude-code-main/src/utils/settings/types.ts#L624) | 强制 claudeai / console 登录方式 |
| 33 | `markInternalWrite` | [`src/utils/settings/internalWrites.ts:17`](../../../claude-code-main/src/utils/settings/internalWrites.ts#L17) | 自写文件标记，配合 5s 窗口抑制 watcher 回环 |
| 34 | `getSessionSettingsCache` | [`src/utils/settings/settingsCache.ts:7`](../../../claude-code-main/src/utils/settings/settingsCache.ts#L7) | 整份快照的会话级缓存 |
| 35 | `getPluginSettingsBase` | [`src/utils/settings/settingsCache.ts:68`](../../../claude-code-main/src/utils/settings/settingsCache.ts#L68) | 合并时最低优先级的 plugin 基底 |
| 36 | `initialize` | [`src/utils/settings/changeDetector.ts:84`](../../../claude-code-main/src/utils/settings/changeDetector.ts#L84) | chokidar 启动；remote 模式直接 return |
| 37 | `notifyChange` | [`src/utils/settings/changeDetector.ts:447`](../../../claude-code-main/src/utils/settings/changeDetector.ts#L447) | 程序化通知（远程托管设置刷新用），内部即 fanOut |
| 38 | `applySettingsChange` | [`src/utils/settings/applySettingsChange.ts:33`](../../../claude-code-main/src/utils/settings/applySettingsChange.ts#L33) | 把新 settings 写回 AppState 并重算权限规则 |
| 39 | `startMdmRawRead` | [`src/utils/settings/mdm/rawRead.ts:120`](../../../claude-code-main/src/utils/settings/mdm/rawRead.ts#L120) | 模块求值期预发 plutil/reg query |
| 40 | `ensureMdmSettingsLoaded` | [`src/utils/settings/mdm/settings.ts:104`](../../../claude-code-main/src/utils/settings/mdm/settings.ts#L104) | preAction 里与 keychain 一起 await 的汇合点 |
| 41 | `getMdmSettings` | [`src/utils/settings/mdm/settings.ts:124`](../../../claude-code-main/src/utils/settings/mdm/settings.ts#L124) | plist/HKLM 缓存读取 |
| 42 | `getHkcuSettings` | [`src/utils/settings/mdm/settings.ts:132`](../../../claude-code-main/src/utils/settings/mdm/settings.ts#L132) | HKCU 缓存读取（policy 里优先级最低） |
| 43 | `GlobalConfig` | [`src/utils/config.ts:183`](../../../claude-code-main/src/utils/config.ts#L183) | `~/.claude.json` 的类型，无 schema 校验 |
| 44 | `getGlobalConfig` | [`src/utils/config.ts:1044`](../../../claude-code-main/src/utils/config.ts#L1044) | 内存快路径 + 一次同步慢路径 + freshness watcher（handoff 目标） |
| 45 | `saveGlobalConfig` | [`src/utils/config.ts:797`](../../../claude-code-main/src/utils/config.ts#L797) | 加锁写；带 wouldLoseAuthState 拒绝写守卫 |
| 46 | `migrateConfigFields` | [`src/utils/config.ts:912`](../../../claude-code-main/src/utils/config.ts#L912) | 每次读都跑的字段迁移（autoUpdaterStatus → installMethod） |
| 47 | `startGlobalConfigFreshnessWatcher` | [`src/utils/config.ts:997`](../../../claude-code-main/src/utils/config.ts#L997) | `fs.watchFile` 1s 轮询其它进程写入 |
| 48 | `writeThroughGlobalConfigCache` | [`src/utils/config.ts:1039`](../../../claude-code-main/src/utils/config.ts#L1039) | 写穿缓存，mtime 故意超前以跳过自身写入 |
| 49 | `enableConfigs` | [`src/utils/config.ts:1334`](../../../claude-code-main/src/utils/config.ts#L1334) | 打开 configReadingAllowed，此后才允许读配置 |
| 50 | `getGlobalClaudeFile` | [`src/utils/env.ts:14`](../../../claude-code-main/src/utils/env.ts#L14) | `~/.claude.json`（或 legacy `.config.json`）的路径解析 |
| 51 | `getClaudeConfigHomeDir` | [`src/utils/envUtils.ts:7`](../../../claude-code-main/src/utils/envUtils.ts#L7) | `$CLAUDE_CONFIG_DIR` 或 `~/.claude`，memoize |
| 52 | `isBareMode` | [`src/utils/envUtils.ts:60`](../../../claude-code-main/src/utils/envUtils.ts#L60) | `CLAUDE_CODE_SIMPLE` 或 argv 含 `--bare`；多个认证分支的总闸 |
| 53 | `applySafeConfigEnvironmentVariables` | [`src/utils/managedEnv.ts:124`](../../../claude-code-main/src/utils/managedEnv.ts#L124) | 信任前注入：trusted 全量 + project/local 仅 SAFE_ENV_VARS |
| 54 | `applyConfigEnvironmentVariables` | [`src/utils/managedEnv.ts:187`](../../../claude-code-main/src/utils/managedEnv.ts#L187) | 信任后注入：全量，并清 CA/proxy/mTLS 缓存 |
| 55 | `TRUSTED_SETTING_SOURCES` | [`src/utils/managedEnv.ts:105`](../../../claude-code-main/src/utils/managedEnv.ts#L105) | user/flag/policy 三个可信来源 |
| 56 | `SAFE_ENV_VARS` | [`src/utils/managedEnvConstants.ts:108`](../../../claude-code-main/src/utils/managedEnvConstants.ts#L108) | project/local env 的白名单 |
| 57 | `getSecureStorage` | [`src/utils/secureStorage/index.ts:9`](../../../claude-code-main/src/utils/secureStorage/index.ts#L9) | darwin 用 keychain+plaintext 组合，其它平台纯 plaintext |
| 58 | `startKeychainPrefetch` | [`src/utils/secureStorage/keychainPrefetch.ts:69`](../../../claude-code-main/src/utils/secureStorage/keychainPrefetch.ts#L69) | 并发发起两个 keychain 读取；非 darwin / bare 为 no-op |
| 59 | `getLegacyApiKeyPrefetchResult` | [`src/utils/secureStorage/keychainPrefetch.ts:104`](../../../claude-code-main/src/utils/secureStorage/keychainPrefetch.ts#L104) | 供 auth.ts 跳过同步 spawn |
| 60 | `createFallbackStorage` | [`src/utils/secureStorage/fallbackStorage.ts:7`](../../../claude-code-main/src/utils/secureStorage/fallbackStorage.ts#L7) | 主写成功则删副；主失败写副并尽力删主旧值 |
| 61 | `plainTextStorage` | [`src/utils/secureStorage/plainTextStorage.ts:19`](../../../claude-code-main/src/utils/secureStorage/plainTextStorage.ts#L19) | 读写 `.credentials.json` |
| 62 | `macOsKeychainStorage` | [`src/utils/secureStorage/macOsKeychainStorage.ts:26`](../../../claude-code-main/src/utils/secureStorage/macOsKeychainStorage.ts#L26) | `security find-generic-password`，带 TTL 与 stale-while-error |
| 63 | `isAnthropicAuthEnabled` | [`src/utils/auth.ts:100`](../../../claude-code-main/src/utils/auth.ts#L100) | 是否走 1P 认证；ANTHROPIC_UNIX_SOCKET 分支特殊处理 |
| 64 | `getAuthTokenSource` | [`src/utils/auth.ts:153`](../../../claude-code-main/src/utils/auth.ts#L153) | token 来源枚举，只判来源不取值 |
| 65 | `getAnthropicApiKey` | [`src/utils/auth.ts:214`](../../../claude-code-main/src/utils/auth.ts#L214) | API key 取值壳（exit_anchor） |
| 66 | `getAnthropicApiKeyWithSource` | [`src/utils/auth.ts:226`](../../../claude-code-main/src/utils/auth.ts#L226) | 六节点决策链的主体 |
| 67 | `getConfiguredApiKeyHelper` | [`src/utils/auth.ts:355`](../../../claude-code-main/src/utils/auth.ts#L355) | bare 模式只读 flagSettings，否则读合并 settings |
| 68 | `getApiKeyFromApiKeyHelper` | [`src/utils/auth.ts:469`](../../../claude-code-main/src/utils/auth.ts#L469) | 异步执行 helper，TTL + stale-while-revalidate |
| 69 | `getApiKeyFromConfigOrMacOSKeychain` | [`src/utils/auth.ts:1051`](../../../claude-code-main/src/utils/auth.ts#L1051) | keychain 预取命中 → 同步 spawn → GlobalConfig.primaryApiKey |
| 70 | `getClaudeAIOAuthTokens` | [`src/utils/auth.ts:1255`](../../../claude-code-main/src/utils/auth.ts#L1255) | env / FD / secureStorage 三级取 OAuth token |
| 71 | `saveOAuthTokensIfNeeded` | [`src/utils/auth.ts:1194`](../../../claude-code-main/src/utils/auth.ts#L1194) | 写 OAuth token，保留旧 subscriptionType/rateLimitTier |
| 72 | `shouldUseClaudeAIAuth` | [`src/services/oauth/client.ts:38`](../../../claude-code-main/src/services/oauth/client.ts#L38) | 仅看 scope 是否含 Claude.ai inference |
| 73 | `isRemoteManagedSettingsEligible` | [`src/services/remoteManagedSettings/syncCache.ts:49`](../../../claude-code-main/src/services/remoteManagedSettings/syncCache.ts#L49) | 远程托管设置的资格预判（3P/baseURL/local-agent 直接否） |
| 74 | `getRemoteManagedSettingsSyncFromCache` | [`src/services/remoteManagedSettings/syncCacheState.ts:70`](../../../claude-code-main/src/services/remoteManagedSettings/syncCacheState.ts#L70) | policy 里优先级最高的来源，从磁盘缓存同步读 |
| 75 | `loadRemoteManagedSettings` | [`src/services/remoteManagedSettings/index.ts:514`](../../../claude-code-main/src/services/remoteManagedSettings/index.ts#L514) | preAction 里非阻塞拉取，拉到后热更新 |
| 76 | `isPolicyLimitsEligible` | [`src/services/policyLimits/index.ts:167`](../../../claude-code-main/src/services/policyLimits/index.ts#L167) | 策略上限接口的资格预判 |
| 77 | `isPolicyAllowed` | [`src/services/policyLimits/index.ts:510`](../../../claude-code-main/src/services/policyLimits/index.ts#L510) | 业务侧按 policy 名查询是否放行（如 allow_remote_sessions） |
| 78 | `getAPIProvider` | [`src/utils/model/providers.ts:6`](../../../claude-code-main/src/utils/model/providers.ts#L6) | Bedrock/Vertex/Foundry/firstParty 的唯一判定处 |
| 79 | `MODEL_ALIASES` | [`src/utils/model/aliases.ts:1`](../../../claude-code-main/src/utils/model/aliases.ts#L1) | sonnet/opus/haiku/best/sonnet[1m]/opus[1m]/opusplan |
| 80 | `getUserSpecifiedModelSetting` | [`src/utils/model/model.ts:61`](../../../claude-code-main/src/utils/model/model.ts#L61) | override → ANTHROPIC_MODEL → settings.model，再过 allowlist |
| 81 | `getMainLoopModel` | [`src/utils/model/model.ts:92`](../../../claude-code-main/src/utils/model/model.ts#L92) | 有用户值则规范化，否则走默认 |
| 82 | `getBestModel` | [`src/utils/model/model.ts:100`](../../../claude-code-main/src/utils/model/model.ts#L100) | 直接返回 getDefaultOpusModel() |
| 83 | `getDefaultMainLoopModelSetting` | [`src/utils/model/model.ts:178`](../../../claude-code-main/src/utils/model/model.ts#L178) | Max/Team Premium→Opus，其余→Sonnet |
| 84 | `getRuntimeMainLoopModel` | [`src/utils/model/model.ts:145`](../../../claude-code-main/src/utils/model/model.ts#L145) | plan 模式下 opusplan→Opus、haiku→Sonnet |
| 85 | `parseUserSpecifiedModel` | [`src/utils/model/model.ts:445`](../../../claude-code-main/src/utils/model/model.ts#L445) | 别名解析、[1m] 剥离/重挂、legacy Opus 重映射、保留大小写 |
| 86 | `normalizeModelStringForAPI` | [`src/utils/model/model.ts:616`](../../../claude-code-main/src/utils/model/model.ts#L616) | 发给 API 前去掉 [1m]/[2m] 后缀 |
| 87 | `isModelAllowed` | [`src/utils/model/modelAllowlist.ts:100`](../../../claude-code-main/src/utils/model/modelAllowlist.ts#L100) | availableModels 的三级匹配；空数组表示全禁 |
| 88 | `validateModel` | [`src/utils/model/validateModel.ts:20`](../../../claude-code-main/src/utils/model/validateModel.ts#L20) | allowlist → 别名 → 自定义项 → 缓存 → 真发 sideQuery |
| 89 | `getModelCapability` | [`src/utils/model/modelCapabilities.ts:75`](../../../claude-code-main/src/utils/model/modelCapabilities.ts#L75) | 服务端能力缓存；仅 ant + firstParty 生效 |
| 90 | `resolveOverriddenModel` | [`src/utils/model/modelStrings.ts:84`](../../../claude-code-main/src/utils/model/modelStrings.ts#L84) | 反向查 modelOverrides，把 provider ID 映回规范 ID |
| 91 | `getModelDeprecationWarning` | [`src/utils/model/deprecation.ts:88`](../../../claude-code-main/src/utils/model/deprecation.ts#L88) | 按 provider 取 retirementDate 生成警告 |
| 92 | `is1mContextDisabled` | [`src/utils/context.ts:31`](../../../claude-code-main/src/utils/context.ts#L31) | `CLAUDE_CODE_DISABLE_1M_CONTEXT` 总闸 |
| 93 | `has1mContext` | [`src/utils/context.ts:35`](../../../claude-code-main/src/utils/context.ts#L35) | 是否带 [1m] 标记 |
| 94 | `modelSupports1M` | [`src/utils/context.ts:43`](../../../claude-code-main/src/utils/context.ts#L43) | 模型是否具备 1M 能力（字符串匹配） |
| 95 | `getContextWindowForModel` | [`src/utils/context.ts:51`](../../../claude-code-main/src/utils/context.ts#L51) | 上下文窗口的六级降级 |
| 96 | `checkOpus1mAccess` | [`src/utils/model/check1mAccess.ts:46`](../../../claude-code-main/src/utils/model/check1mAccess.ts#L46) | 1M 订阅资格 |
| 97 | `modelSupportsThinking` | [`src/utils/thinking.ts:90`](../../../claude-code-main/src/utils/thinking.ts#L90) | thinking 能力判定（含 3P override） |
| 98 | `shouldEnableThinkingByDefault` | [`src/utils/thinking.ts:146`](../../../claude-code-main/src/utils/thinking.ts#L146) | MAX_THINKING_TOKENS → alwaysThinkingEnabled → 默认 true |
| 99 | `modelSupportsAdvisor` | [`src/utils/advisor.ts:89`](../../../claude-code-main/src/utils/advisor.ts#L89) | advisor 能力判定 |
| 100 | `isAdvisorEnabled` | [`src/utils/advisor.ts:60`](../../../claude-code-main/src/utils/advisor.ts#L60) | advisor 总开关（env + 1P beta + 配置） |
| 101 | `initialPermissionModeFromCLI` | [`src/utils/permissions/permissionSetup.ts:689`](../../../claude-code-main/src/utils/permissions/permissionSetup.ts#L689) | 权限模式的优先级排序：CLI → settings.defaultMode |
| 102 | `eagerLoadSettings` | [`src/main.tsx:502`](../../../claude-code-main/src/main.tsx#L502) | init() 之前解析 --settings / --setting-sources |
| 103 | `runMigrations` | [`src/main.tsx:326`](../../../claude-code-main/src/main.tsx#L326) | 11 个同步迁移 + 1 个异步迁移，migrationVersion 门控 |
| 104 | `CURRENT_MIGRATION_VERSION` | [`src/main.tsx:325`](../../../claude-code-main/src/main.tsx#L325) | 当前为 11；新增同步迁移要 bump |
| 105 | `migrateSonnet1mToSonnet45` | [`src/migrations/migrateSonnet1mToSonnet45.ts:25`](../../../claude-code-main/src/migrations/migrateSonnet1mToSonnet45.ts#L25) | 只读 userSettings 的模型字符串迁移示例 |
| 106 | `init` | [`src/entrypoints/init.ts:57`](../../../claude-code-main/src/entrypoints/init.ts#L57) | enableConfigs → applySafeConfigEnvironmentVariables 的宿主 |

## 5. 数据结构与消息形态

### 5.1 `SettingSource` 与来源矩阵

```ts
// src/utils/settings/constants.ts:7
export const SETTING_SOURCES = [
  'userSettings', 'projectSettings', 'localSettings',
  'flagSettings', 'policySettings',
] as const
export type SettingSource = (typeof SETTING_SOURCES)[number]   // :24
export type EditableSettingSource =                            // :182
  Exclude<SettingSource, 'policySettings' | 'flagSettings'>
```

**配置来源 × 优先级 × 文件路径 × 是否可写**

| 优先级（合并顺序，低→高，默认配置下） | 来源 | 文件路径（`getSettingsFilePathForSource` 的算法） | 是否可写 | 是否受 `--setting-sources` 影响 |
| --- | --- | --- | --- | --- |
| 0（不在 `SETTING_SOURCES` 内，基底） | plugin settings | 无独立文件；`getPluginSettingsBase()` 读 plugin 侧聚合结果 | 否（本流程内无写入口） | 否 |
| 1 | `userSettings` | `resolve(getClaudeConfigHomeDir())/settings.json`，cowork 模式下为 `cowork_settings.json` | **是** | 是（`user`） |
| 2 | `projectSettings` | `resolve(getOriginalCwd())/.claude/settings.json` | **是** | 是（`project`） |
| 3 | `localSettings` | `resolve(getOriginalCwd())/.claude/settings.local.json` | **是**（写后自动加 `.gitignore`） | 是（`local`） |
| 4 | `flagSettings` | `getFlagSettingsPath()`：`--settings` 给的路径，或内联 JSON 生成的内容哈希临时文件；另叠加 `getFlagSettingsInline()` | **否**（`updateSettingsForSource` 直接返回 `{error:null}`） | **否**（恒启用） |
| 5 | `policySettings` | `getManagedFilePath()/managed-settings.json` + `managed-settings.d/*.json`；**实际数据**可能来自远程缓存 / plist / HKLM / HKCU（first-wins 四选一） | **否**（同上，且是四选一而非单文件） | **否**（恒启用） |

补充两条：
- `SETTING_SOURCES` 的顺序**就是**注释所称的优先级（[`src/utils/settings/constants.ts:5`](../../../claude-code-main/src/utils/settings/constants.ts#L5)：「Order matters - later sources override earlier ones」），但**实际合并顺序**取 `getEnabledSettingSources()` 的返回值；传入自定义 `--setting-sources` 时该顺序可能被 `Set` 插入序改写（见阶段 3 与 open_questions）。
- `SOURCES`（[`src/utils/settings/constants.ts:191`](../../../claude-code-main/src/utils/settings/constants.ts#L191)）是给权限规则 / hooks 保存 UI 用的**展示顺序**（local → project → user），与合并优先级不同。

### 5.2 settings 的类型边界

`SettingsJson = z.infer<ReturnType<typeof SettingsSchema>>`（[`src/utils/settings/types.ts:1104`](../../../claude-code-main/src/utils/settings/types.ts#L1104)），`SettingsSchema` 是 `lazySchema`（[`src/utils/settings/types.ts:255`](../../../claude-code-main/src/utils/settings/types.ts#L255)），外层 `.passthrough()`——**未声明的键不会被 strip 掉**，这是为什么「env-var-gated 的键在开关关闭时仍能存活」（注释见 [`src/utils/settings/types.ts:280-283`](../../../claude-code-main/src/utils/settings/types.ts#L280-L283) 关于 `xaaIdp`）。

本流程关心的关键字段（均在 `SettingsSchema` 内）：

| 字段（类型） | 位置 | 作用点 |
| --- | --- | --- |
| `apiKeyHelper`（string, optional） | [`src/utils/settings/types.ts:262`](../../../claude-code-main/src/utils/settings/types.ts#L262) | `getConfiguredApiKeyHelper` @ [`src/utils/auth.ts:355`](../../../claude-code-main/src/utils/auth.ts#L355) |
| `awsCredentialExport`（string, optional） | [`src/utils/settings/types.ts:266`](../../../claude-code-main/src/utils/settings/types.ts#L266) | `getAwsCredsFromCredentialExport` @ [`src/utils/auth.ts:705`](../../../claude-code-main/src/utils/auth.ts#L705) |
| `awsAuthRefresh`（string, optional） | [`src/utils/settings/types.ts:270`](../../../claude-code-main/src/utils/settings/types.ts#L270) | `runAwsAuthRefresh` @ [`src/utils/auth.ts:612`](../../../claude-code-main/src/utils/auth.ts#L612) |
| `gcpAuthRefresh`（string, optional） | [`src/utils/settings/types.ts:274`](../../../claude-code-main/src/utils/settings/types.ts#L274) | `runGcpAuthRefresh` @ [`src/utils/auth.ts:875`](../../../claude-code-main/src/utils/auth.ts#L875) |
| `env`（Record<string,string>, optional） | [`src/utils/settings/types.ts:333`](../../../claude-code-main/src/utils/settings/types.ts#L333) | `applySafeConfigEnvironmentVariables` @ [`src/utils/managedEnv.ts:124`](../../../claude-code-main/src/utils/managedEnv.ts#L124) 与 `applyConfigEnvironmentVariables` @ [`src/utils/managedEnv.ts:187`](../../../claude-code-main/src/utils/managedEnv.ts#L187) |
| `model`（string, optional） | [`src/utils/settings/types.ts:375`](../../../claude-code-main/src/utils/settings/types.ts#L375) | `getUserSpecifiedModelSetting` @ [`src/utils/model/model.ts:61`](../../../claude-code-main/src/utils/model/model.ts#L61) |
| `availableModels`（string[], optional） | [`src/utils/settings/types.ts:380`](../../../claude-code-main/src/utils/settings/types.ts#L380) | `isModelAllowed` @ [`src/utils/model/modelAllowlist.ts:100`](../../../claude-code-main/src/utils/model/modelAllowlist.ts#L100) |
| `modelOverrides`（Record<string,string>, optional） | [`src/utils/settings/types.ts:391`](../../../claude-code-main/src/utils/settings/types.ts#L391) | `resolveOverriddenModel` @ [`src/utils/model/modelStrings.ts:84`](../../../claude-code-main/src/utils/model/modelStrings.ts#L84) |
| `forceLoginMethod`（'claudeai' 或 'console', optional） | [`src/utils/settings/types.ts:624`](../../../claude-code-main/src/utils/settings/types.ts#L624) | 登录流程（本文未展开） |
| `forceLoginOrgUUID`（string, optional） | [`src/utils/settings/types.ts:631`](../../../claude-code-main/src/utils/settings/types.ts#L631) | `validateForceLoginOrg` @ [`src/utils/auth.ts:1923`](../../../claude-code-main/src/utils/auth.ts#L1923) |
| `otelHeadersHelper`（string, optional） | [`src/utils/settings/types.ts:635`](../../../claude-code-main/src/utils/settings/types.ts#L635) | `getOtelHeadersFromHelper` @ [`src/utils/auth.ts:1770`](../../../claude-code-main/src/utils/auth.ts#L1770) |
| `permissions.defaultMode` | [`src/utils/settings/types.ts:59`](../../../claude-code-main/src/utils/settings/types.ts#L59) | `initialPermissionModeFromCLI` @ [`src/utils/permissions/permissionSetup.ts:689`](../../../claude-code-main/src/utils/permissions/permissionSetup.ts#L689)（FLOW-04 消费） |
| `alwaysThinkingEnabled`（boolean, optional） | [`src/utils/settings/types.ts:696`](../../../claude-code-main/src/utils/settings/types.ts#L696) | `shouldEnableThinkingByDefault` @ [`src/utils/thinking.ts:146`](../../../claude-code-main/src/utils/thinking.ts#L146) |
| `effortLevel` | [`src/utils/settings/types.ts:703`](../../../claude-code-main/src/utils/settings/types.ts#L703) | `applySettingsChange` @ [`src/utils/settings/applySettingsChange.ts:33`](../../../claude-code-main/src/utils/settings/applySettingsChange.ts#L33) 同步到 AppState |
| `advisorModel`（string, optional） | [`src/utils/settings/types.ts:712`](../../../claude-code-main/src/utils/settings/types.ts#L712) | `getInitialAdvisorSetting` @ [`src/utils/advisor.ts:108`](../../../claude-code-main/src/utils/advisor.ts#L108) |
| `skipDangerousModePermissionPrompt`（boolean, optional） | [`src/utils/settings/types.ts:962`](../../../claude-code-main/src/utils/settings/types.ts#L962) | `hasSkipDangerousModePermissionPrompt` @ [`src/utils/settings/settings.ts:882`](../../../claude-code-main/src/utils/settings/settings.ts#L882) |
| `xaaIdp`（env-gated） | [`src/utils/settings/types.ts:286`](../../../claude-code-main/src/utils/settings/types.ts#L286) | 仅 `CLAUDE_CODE_ENABLE_XAA` 为真时进 schema |

### 5.3 `GlobalConfig` 的字段结构（节选，[`src/utils/config.ts:183`](../../../claude-code-main/src/utils/config.ts#L183)）

按语义分组（不是源码顺序）：

| 分组 | 代表字段 | 备注 |
| --- | --- | --- |
| 认证/账号（历史遗留） | `primaryApiKey?`（[`src/utils/config.ts:224`](../../../claude-code-main/src/utils/config.ts#L224)）、`customApiKeyResponses.approved/rejected`（[`src/utils/config.ts:220`](../../../claude-code-main/src/utils/config.ts#L220)）、`oauthAccount?: AccountInfo`（[`src/utils/config.ts:229`](../../../claude-code-main/src/utils/config.ts#L229)）、`apiKeyHelper?`（`@deprecated`，[`src/utils/config.ts:185`](../../../claude-code-main/src/utils/config.ts#L185)） | `primaryApiKey` 是 `/login managed key` 的落盘处之一 |
| 环境变量（历史遗留） | `env`（类型是 string→string 映射，声明见 [`src/utils/config.ts:239`](../../../claude-code-main/src/utils/config.ts#L239)；已标 deprecated，建议改用 settings.env） | 仍会被 `applySafeConfigEnvironmentVariables` 最先注入 |
| 模型相关缓存 | `s1mAccessCache`（[`src/utils/config.ts:289`](../../../claude-code-main/src/utils/config.ts#L289)）、`s1mNonSubscriberAccessCache`（[`src/utils/config.ts:296`](../../../claude-code-main/src/utils/config.ts#L296)）、`clientDataCache?`（被 `getSonnet1mExpTreatmentEnabled` 读） | 按 org ID 缓存 1M 访问资格 |
| 安装/更新 | `installMethod?`、`autoUpdates?`、`autoUpdatesProtectedForNative?`、`migrationVersion?`（[`src/utils/config.ts:577`](../../../claude-code-main/src/utils/config.ts#L577)） | `migrateConfigFields` 的目标 |
| UI/交互偏好 | `theme`、`verbose`、`editorMode?`、`diffTool?`、`tipsHistory`、`showTurnDuration`、`autoCompactEnabled`、`preferredNotifChannel` | 由 `GLOBAL_CONFIG_KEYS`（[`src/utils/config.ts:627`](../../../claude-code-main/src/utils/config.ts#L627)）限定可写范围 |
| 每项目状态 | `projects?: Record<string, ProjectConfig>`（`ProjectConfig` 在 [`src/utils/config.ts:76`](../../../claude-code-main/src/utils/config.ts#L76)） | 写回时 `removeProjectHistory` 会剥掉 history |
| 计数/统计 | `numStartups`、`memoryUsageCount`、`userID?`、`firstStartTime` | `getOrCreateUserID` / `recordFirstStartTime` |

`GLOBAL_CONFIG_KEYS`（[`src/utils/config.ts:627`](../../../claude-code-main/src/utils/config.ts#L627)）是**可写白名单**，`isGlobalConfigKey`（[`src/utils/config.ts:670`](../../../claude-code-main/src/utils/config.ts#L670)）用它做类型守卫；`PROJECT_CONFIG_KEYS`（[`src/utils/config.ts:674`](../../../claude-code-main/src/utils/config.ts#L674)）同理作用于 ProjectConfig。

### 5.4 认证侧的数据形态

```ts
// src/utils/auth.ts:208
export type ApiKeySource =
  | 'ANTHROPIC_API_KEY'
  | 'apiKeyHelper'
  | '/login managed key'
  | 'none'
```

- `getAuthTokenSource()` 的 `source` 值域**更大**：`apiKeyHelper | ANTHROPIC_AUTH_TOKEN | CLAUDE_CODE_OAUTH_TOKEN | CLAUDE_CODE_OAUTH_TOKEN_FILE_DESCRIPTOR | CCR_OAUTH_TOKEN_FILE | claude.ai | none`（[`src/utils/auth.ts:157-205`](../../../claude-code-main/src/utils/auth.ts#L157-L205)）。
- `SecureStorageData`：顶层 `claudeAiOauth?: OAuthTokens`；`OAuthTokens` 字段为 `accessToken / refreshToken / expiresAt / scopes / subscriptionType / rateLimitTier`（使用侧反推自 [`src/utils/auth.ts:1214-1234`](../../../claude-code-main/src/utils/auth.ts#L1214-L1234) 与 `:1262-1276`，`OAuthTokens` 类型定义在 `src/services/oauth/types.ts`）。
- 三处凭据落点：macOS keychain（service 名由 `getMacOsKeychainStorageServiceName()` 生成，OAuth 用 `CREDENTIALS_SERVICE_SUFFIX` 后缀）、`getClaudeConfigHomeDir()/.credentials.json`（`plainTextStorage`）、`GlobalConfig.primaryApiKey`（仅 legacy API key）。

### 5.5 模型侧的数据形态

```ts
// src/utils/model/model.ts:30-32
export type ModelShortName = string
export type ModelName = string          // 解析后的具体模型 ID 或 3P 部署 ID
export type ModelSetting = ModelName | ModelAlias | null
```

- `ModelAlias` = `MODEL_ALIASES` 的联合（[`src/utils/model/aliases.ts:10`](../../../claude-code-main/src/utils/model/aliases.ts#L10)）。
- `ModelCapability` = `{ id: string; max_input_tokens?: number; max_tokens?: number }`，`.strip()` 后持久化到 `~/.claude/cache/model-capabilities.json`（[`src/utils/model/modelCapabilities.ts:20-23`](../../../claude-code-main/src/utils/model/modelCapabilities.ts#L20-L23)）。
- `APIProvider` = `'firstParty' | 'bedrock' | 'vertex' | 'foundry'`（[`src/utils/model/providers.ts:4`](../../../claude-code-main/src/utils/model/providers.ts#L4)）。
- `ModelCapabilityOverride` = `'effort' | 'max_effort' | 'thinking' | 'adaptive_thinking' | 'interleaved_thinking'`（[`src/utils/model/modelSupportOverrides.ts:4`](../../../claude-code-main/src/utils/model/modelSupportOverrides.ts#L4)），由 `ANTHROPIC_DEFAULT_{OPUS,SONNET,HAIKU}_MODEL_SUPPORTED_CAPABILITIES` 提供。

### 5.6 受 `feature()` 控制的配置读取（flag 清单）

`feature('X')` 是**编译期**常量（`bun:bundle`），下列每一项在未启用该 flag 的构建里**整段不存在**；因此它们既不是「默认开启」，也不能当作「运行时开关」。

| flag | 受控的配置面 | 锚点 | 关闭时的形态 |
| --- | --- | --- | --- |
| `TRANSCRIPT_CLASSIFIER` | `permissions.defaultMode` 的可选值域（是否含 `auto`）；`permissions.disableAutoMode` 字段；`skipAutoPermissionPrompt` / `useAutoModeDuringPlan` / `autoMode` 三个字段；`hasAutoModeOptIn` 与 `getUseAutoModeDuringPlan` 返回常量；`getAutoModeConfig` 返回 undefined；`getManagedSettingsKeysForLogging` 的 `disableAutoMode` 展开项 | [`src/utils/settings/types.ts:61`](../../../claude-code-main/src/utils/settings/types.ts#L61)、[`src/utils/settings/types.ts:71`](../../../claude-code-main/src/utils/settings/types.ts#L71)、[`src/utils/settings/types.ts:968`](../../../claude-code-main/src/utils/settings/types.ts#L968)；[`src/utils/settings/settings.ts:577`](../../../claude-code-main/src/utils/settings/settings.ts#L577)、[`src/utils/settings/settings.ts:897`](../../../claude-code-main/src/utils/settings/settings.ts#L897)、[`src/utils/settings/settings.ts:919`](../../../claude-code-main/src/utils/settings/settings.ts#L919)、[`src/utils/settings/settings.ts:939`](../../../claude-code-main/src/utils/settings/settings.ts#L939)；[`src/main.tsx:337`](../../../claude-code-main/src/main.tsx#L337) | `defaultMode` 用 `EXTERNAL_PERMISSION_MODES`（无 auto）；上述三个字段不进 schema；`hasAutoModeOptIn` 返回 false、`getUseAutoModeDuringPlan` 返回 true |
| `LODESTONE` | `disableDeepLinkRegistration` | [`src/utils/settings/types.ts:808`](../../../claude-code-main/src/utils/settings/types.ts#L808) | 字段不进 schema（靠外层 `.passthrough()` 仍可存活但不校验） |
| `PROACTIVE` 或 `KAIROS` | `minSleepDurationMs` / `maxSleepDurationMs` | [`src/utils/settings/types.ts:841`](../../../claude-code-main/src/utils/settings/types.ts#L841) | 两个字段不进 schema |
| `VOICE_MODE` | `voiceEnabled` | [`src/utils/settings/types.ts:864`](../../../claude-code-main/src/utils/settings/types.ts#L864) | 字段不进 schema |
| `KAIROS` | `assistant` / `assistantName` 等 assistant 模式字段 | [`src/utils/settings/types.ts:872`](../../../claude-code-main/src/utils/settings/types.ts#L872) | 字段不进 schema |
| `KAIROS` 或 `KAIROS_BRIEF` | `defaultView`（chat / transcript） | [`src/utils/settings/types.ts:922`](../../../claude-code-main/src/utils/settings/types.ts#L922)；消费点 [`src/main.tsx:2184`](../../../claude-code-main/src/main.tsx#L2184) | 字段不进 schema 且不读 |
| `UPLOAD_USER_SETTINGS` | **写**方向的设置同步：`uploadUserSettingsInBackground()` 是否在 preAction 里发起 | [`src/main.tsx:963`](../../../claude-code-main/src/main.tsx#L963) | 不上传本地设置（下载侧在 `src/cli/print.ts`，不受此 flag 控制） |
| `CCR_AUTO_CONNECT` | `getRemoteControlAtStartup` 的第 2 优先级（CCR 自动连接默认值） | [`src/utils/config.ts:39`](../../../claude-code-main/src/utils/config.ts#L39)、[`src/utils/config.ts:1097`](../../../claude-code-main/src/utils/config.ts#L1097) | 跳过该分支，退化为「用户显式值或 false」 |
| `TEAMMEM` | `MemoryType` 是否合法、`getMemoryPath` 的 TeamMem 分支 | [`src/utils/config.ts:36`](../../../claude-code-main/src/utils/config.ts#L36)、[`src/utils/config.ts:1795`](../../../claude-code-main/src/utils/config.ts#L1795) | TeamMem 不是合法 MemoryType |

除 `feature()` 之外，还有一类**运行时 env 门控**常被误当成 flag，列出以便区分：

| env | 受控的配置面 | 锚点 |
| --- | --- | --- |
| `CLAUDE_CODE_ENABLE_XAA` | `xaaIdp` 是否进 schema | [`src/utils/settings/types.ts:284`](../../../claude-code-main/src/utils/settings/types.ts#L284) |
| `CLAUDE_CODE_DISABLE_1M_CONTEXT` | `has1mContext` / `modelSupports1M` / `checkOpus1mAccess` 等全部 1M 判定 | [`src/utils/context.ts:31`](../../../claude-code-main/src/utils/context.ts#L31) |
| `CLAUDE_CODE_DISABLE_ADVISOR_TOOL` | `isAdvisorEnabled` 直接 false | [`src/utils/advisor.ts:60`](../../../claude-code-main/src/utils/advisor.ts#L60) |
| `CLAUDE_CODE_MANAGED_SETTINGS_PATH` | 托管设置根目录覆盖（**仅 ant 构建**） | [`src/utils/settings/managedPath.ts:12`](../../../claude-code-main/src/utils/settings/managedPath.ts#L12) |
| USER_TYPE 为 ant（`process.env.USER_TYPE === 'ant'`） | `classifierPermissionsEnabled`、`effortLevel` 的 `max` 档、`autoMode.deny` 别名、`modelCapabilities` 缓存、`CLAUDE_CODE_MAX_CONTEXT_TOKENS` | [`src/utils/settings/types.ts:831`](../../../claude-code-main/src/utils/settings/types.ts#L831)、[`src/utils/settings/types.ts:833`](../../../claude-code-main/src/utils/settings/types.ts#L833)、[`src/utils/settings/types.ts:703`](../../../claude-code-main/src/utils/settings/types.ts#L703)；[`src/utils/model/modelCapabilities.ts:46`](../../../claude-code-main/src/utils/model/modelCapabilities.ts#L46)；[`src/utils/context.ts:51`](../../../claude-code-main/src/utils/context.ts#L51) |

## 6. 与其他流程的衔接

| 流程 | 方向 | 衔接点 | 说明 |
| --- | --- | --- | --- |
| FLOW-01 启动 | in | 汇合点 `ensureMdmSettingsLoaded` @ [`src/main.tsx:914`](../../../claude-code-main/src/main.tsx#L914)，随后 `getGlobalConfig` @ [`src/utils/config.ts:1044`](../../../claude-code-main/src/utils/config.ts#L1044) | handoff id H-BOOT-TO-CONFIG。启动流程保证「第一次 settings/config 读取之前，MDM 与 keychain 子进程已汇合」；这也是 `init()` 内 `enableConfigs` 能同步读盘而不额外付 65ms 的前提 |
| FLOW-01 启动 | 反向依赖 | `startMdmRawRead` @ [`src/utils/settings/mdm/rawRead.ts:120`](../../../claude-code-main/src/utils/settings/mdm/rawRead.ts#L120)、`startKeychainPrefetch` @ [`src/utils/secureStorage/keychainPrefetch.ts:69`](../../../claude-code-main/src/utils/secureStorage/keychainPrefetch.ts#L69) 都是 `src/main.tsx` 的**模块顶层**副作用 | 位置由本流程要求（必须早于一切 import 求值完成），执行者是 FLOW-01 |
| FLOW-04 权限 | out | `initialPermissionModeFromCLI` @ [`src/utils/permissions/permissionSetup.ts:689`](../../../claude-code-main/src/utils/permissions/permissionSetup.ts#L689) 读 `settings.permissions.defaultMode`；`hasSkipDangerousModePermissionPrompt` @ [`src/utils/settings/settings.ts:882`](../../../claude-code-main/src/utils/settings/settings.ts#L882) | 本流程只提供「权限模式这一配置项怎么被读到」；模式语义、规则判定、bypass 门控归 FLOW-04 |
| FLOW-04 权限 | 反向 | `getSettingsForSource` / `updateSettingsForSource` 被 `src/utils/permissions/PermissionUpdate.ts` 用于按来源改规则 | 本流程提供读写原语与来源可写性约束 |
| FLOW-09 设置 UI | out | `applySettingsChange` @ [`src/utils/settings/applySettingsChange.ts:33`](../../../claude-code-main/src/utils/settings/applySettingsChange.ts#L33)、`getSettingsWithSources` @ [`src/utils/settings/settings.ts:836`](../../../claude-code-main/src/utils/settings/settings.ts#L836) | UI 只消费「合并结果 + 每来源原文」，不自己合并 |
| FLOW-09 设置 UI | 反向 | `updateSettingsForSource` 是 UI 唯一的写盘通道 | 写入后靠 `markInternalWrite` 抑制 watcher，AppState 由 `applySettingsChange` 显式刷新 |
| FLOW-12 API/遥测 | out | `getAnthropicApiKey` @ [`src/utils/auth.ts:214`](../../../claude-code-main/src/utils/auth.ts#L214)、`getAuthTokenSource` @ [`src/utils/auth.ts:153`](../../../claude-code-main/src/utils/auth.ts#L153) | FLOW-12 只在 `getAnthropicClient` 里消费 `checkAndRefreshOAuthTokenIfNeeded()` 与 `configureApiKeyHeaders()`（[`src/services/api/client.ts:132/136`](../../../claude-code-main/src/services/api/client.ts#L132)），不重复实现取 key |
| FLOW-03 主循环 | out | `getMainLoopModel` @ [`src/utils/model/model.ts:92`](../../../claude-code-main/src/utils/model/model.ts#L92)、`getRuntimeMainLoopModel` @ [`src/utils/model/model.ts:145`](../../../claude-code-main/src/utils/model/model.ts#L145)、`getSmallFastModel` @ [`src/utils/model/model.ts:36`](../../../claude-code-main/src/utils/model/model.ts#L36) | 主循环每轮取当前模型；`[1m]` 后缀在发给 API 前由 `normalizeModelStringForAPI`（[`src/utils/model/model.ts:616`](../../../claude-code-main/src/utils/model/model.ts#L616)）剥掉 |

## 7. open_questions

1. **`--setting-sources` 会改变 flag 与 policy 的相对优先级**（默认 `[user, project, local, flag, policy]`，传 `--setting-sources user` 后变 `[user, policy, flag]`，flag 反而覆盖 policy）。是刻意设计还是 `Array.from(new Set(...))` 插入序的副作用？本树无 git，无法从提交历史判断。
2. **`getSettingsFilePathForSource('policySettings')` 的语义歧义**：它恒返回 `managed-settings.json` 路径，但该来源的真实数据可能来自远程缓存/注册表/drop-in。[`src/utils/permissions/filesystem.ts:196`](../../../claude-code-main/src/utils/permissions/filesystem.ts#L196) 与 [`src/utils/sandbox/sandbox-adapter.ts:232`](../../../claude-code-main/src/utils/sandbox/sandbox-adapter.ts#L232) 都用它做路径级处理——这些调用点是否错误地把 policy 当成单文件，需 FLOW-04 / 沙箱侧确认。
3. **`GlobalConfig.apiKeyHelper` 是否已是死字段**：类型上标 `@deprecated Use settings.apiKeyHelper instead.`，`getConfiguredApiKeyHelper` 只读 settings，`src/migrations/` 里没有对应迁移。若某用户的旧 `~/.claude.json` 里只有该字段，其 helper 是否会被静默忽略，本树内无法验证（需要运行）。
4. **`apiKeyHelper` 的 TTL 计算依赖什么**：`calculateApiKeyHelperTTL` @ [`src/utils/auth.ts:435`](../../../claude-code-main/src/utils/auth.ts#L435) 是值引用且实现存在，但其 TTL 语义与 `_runAndCache` 的 stale-while-revalidate 组合后，在「helper 持续失败」场景下的最终返回值只能是「旧值或 `' '` 哨兵」，调用方如何区分这两者（`' '` 是否会被当成合法 key 发出去）本树内未见消费点显式处理，需 FLOW-12 核对。
5. **`isRemoteManagedSettingsEligible` / `isPolicyLimitsEligible` 的 macOS 同步 keychain 开销未被预取完全覆盖**：预取只覆盖两个 `security` service name，而第三方 token / FD token 路径不经 keychain；不同账号状态下的实际启动耗时无法在本树内测量。
6. **`getModelCapability` 在外部构建中恒返回 `undefined`**（`isModelCapabilitiesEligible` 要求 `USER_TYPE === 'ant'`），意味着外部构建的 1M 上下文判定只依赖 `[1m]` 后缀字符串与 `modelSupports1M` 的 `claude-sonnet-4`/`opus-4-6` 匹配。这是否会让外部用户拿不到服务端声明的更大 `max_input_tokens`，本树内无法证实（`refreshModelCapabilities` 是网络路径）。
7. **`src/services/remoteManagedSettings/securityCheck.jsx.ts` 缺失**：[`src/services/remoteManagedSettings/index.ts:39`](../../../claude-code-main/src/services/remoteManagedSettings/index.ts#L39) 以值引用 import 它。`loadRemoteManagedSettings` 的安全校验步骤因此不可读；本文只能描述「拉到设置后经 `notifyChange('policySettings')` 热更新」，校验细节进本项。
8. **`saveConfigWithLock` 的锁语义不可验证**：[`src/utils/config.ts:1153`](../../../claude-code-main/src/utils/config.ts#L1153) 依赖外部 lockfile 实现；`saveGlobalConfig` 的 fallback 分支（错误日志里提到的 GH #3117 竞态）在真实并发下的行为只能靠代码注释，无测试可跑。
9. **`changeDetector` 对 `policySettings` 的三条更新路径（远程 notifyChange / MDM 轮询 / drop-in 文件监听）之间的一致性语义**：三者触发条件不同、去抖窗口不同（`FILE_STABILITY_THRESHOLD_MS = 1000`、`INTERNAL_WRITE_WINDOW_MS = 5000`），最终生效时序本树内只能按代码阅读描述。
10. **`forceLoginMethod` / `forceLoginOrgUUID` 的消费点在 `src/cli/handlers/auth.ts` 与 `validateForceLoginOrg`（[`src/utils/auth.ts:1923`](../../../claude-code-main/src/utils/auth.ts#L1923)）**，其与 `settings` 合并结果的交互（是否也读 policy）本文未展开，属 OAuth 授权流程细节，建议后续单开文档。
