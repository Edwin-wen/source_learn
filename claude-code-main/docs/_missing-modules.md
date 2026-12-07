# 本树缺失模块清单（_missing-modules.md）

> 由总控用机械扫描生成（1902 个 `.ts/.tsx` 全量），**零 LLM 参与**。
> 判据：对 `from './x.js'` 依次尝试 `x.ts` / `x.tsx` / `x.js` / `x`；`src/` 别名先剥前缀再 normpath。

## 口径修订史（重要：数字变过两次）

| 版本 | 覆盖的引用形态 | 缺失数 | 说明 |
| --- | --- | ---: | --- |
| v1 | 仅 `import/export ... from` | 75 | **低估** |
| v2 | + 字面量 `require()` | 159 | 补上 244 处 require |
| **v3（当前）** | + 动态 `import()` + `typeof import()` | **188** | 最终口径 |

两次修正都不是笔误，而是**扫描口径遗漏**：`require()` 和 `import()` 恰恰集中在本树最「可选/内测」的功能上，
它们的实现最容易整块不在快照里。所以「缺失数」这件事本身也需要标定口径。

## 一、结论

**188 个模块被引用但文件不存在** —— 纯类型 33 个，**含值引用 155 个**。

含值引用的意思是：不只是类型签名丢了，**函数/类/常量的实现体也丢了**，这些功能在本树里无法读通。

这不是子 Agent 漏查，是本树（泄露的 `src/` 快照）自身的缺陷。使用规则见 `01-contract.md` §六。

## 二、按顶层目录分布

| 目录 | 缺失模块数 |
| --- | ---: |
| `src/skills/` | 33 |
| `src/tools/` | 28 |
| `src/services/` | 20 |
| `src/utils/` | 18 |
| `src/components/` | 18 |
| `src/commands/` | 15 |
| `src/types/` | 8 |
| `src/server/` | 8 |
| `src/cli/` | 6 |
| `src/entrypoints/` | 6 |
| `src/assistant/` | 4 |
| `src/ink/` | 4 |
| `src/proactive/` | 2 |
| `src/ssh/` | 2 |
| `src/tasks/` | 2 |
| `src/daemon/` | 2 |
| `src/bridge/` | 2 |
| `src/constants/` | 1 |
| `src/query/` | 1 |
| `src/jobs/` | 1 |
| `src/keybindings/` | 1 |
| `src//` | 1 |
| `src/memdir/` | 1 |
| `src/environment-runner/` | 1 |
| `src/self-hosted-runner/` | 1 |
| `src/hooks/` | 1 |
| `src/coordinator/` | 1 |

## 三、引用次数最多的 20 个

| 模块 | 总引用文件数 | 其中值引用 |
| --- | ---: | ---: |
| `types/message.ts` | 182 | 0 |
| `constants/querySource.ts` | 21 | 0 |
| `entrypoints/sdk/controlTypes.ts` | 19 | 0 |
| `services/contextCollapse/index.ts` | 18 | 9 |
| `keybindings/types.ts` | 17 | 0 |
| `proactive/index.ts` | 15 | 11 |
| `types/tools.ts` | 15 | 0 |
| `types/utils.ts` | 15 | 0 |
| `components/agents/new-agent-creation/types.ts` | 13 | 0 |
| `services/compact/snipCompact.ts` | 10 | 5 |
| `components/mcp/types.ts` | 10 | 0 |
| `services/oauth/types.ts` | 9 | 0 |
| `components/Spinner/types.ts` | 8 | 0 |
| `components/FeedbackSurvey/utils.ts` | 8 | 0 |
| `assistant/index.ts` | 6 | 4 |
| `services/compact/snipProjection.ts` | 6 | 3 |
| `tasks/MonitorMcpTask/MonitorMcpTask.ts` | 6 | 3 |
| `services/skillSearch/featureCheck.ts` | 6 | 3 |
| `commands/plugin/types.ts` | 6 | 0 |
| `tools/SendUserFileTool/prompt.ts` | 6 | 3 |

## 四、含值引用的缺失模块（155 个，实现不可得）

| # | 模块（相对 `src/`） | 值引用文件数 | 引用形态 |
| --- | --- | ---: | --- |
| 1 | `proactive/index.ts` | 11 | dynamic, require, typeimport |
| 2 | `services/contextCollapse/index.ts` | 9 | dynamic, require, typeimport |
| 3 | `services/compact/snipCompact.ts` | 5 | dynamic, require, typeimport |
| 4 | `assistant/index.ts` | 4 | dynamic, require, typeimport |
| 5 | `types/connectorText.ts` | 4 | import |
| 6 | `utils/udsMessaging.ts` | 3 | dynamic, require |
| 7 | `utils/attributionHooks.ts` | 3 | dynamic |
| 8 | `services/compact/snipProjection.ts` | 3 | dynamic, require, typeimport |
| 9 | `tasks/MonitorMcpTask/MonitorMcpTask.ts` | 3 | dynamic, import, require, typeimport |
| 10 | `tools/TungstenTool/TungstenTool.ts` | 3 | dynamic, import |
| 11 | `services/skillSearch/featureCheck.ts` | 3 | dynamic, require, typeimport |
| 12 | `tools/SendUserFileTool/prompt.ts` | 3 | dynamic, require, typeimport |
| 13 | `components/agents/SnapshotUpdateDialog.ts` | 2 | dynamic |
| 14 | `services/compact/reactiveCompact.ts` | 2 | dynamic, require, typeimport |
| 15 | `services/skillSearch/prefetch.ts` | 2 | dynamic, require, typeimport |
| 16 | `jobs/classifier.ts` | 2 | dynamic, require, typeimport |
| 17 | `tasks/LocalWorkflowTask/LocalWorkflowTask.ts` | 2 | dynamic, import, require, typeimport |
| 18 | `services/skillSearch/localSearch.ts` | 2 | dynamic, require, typeimport |
| 19 | `tools/MonitorTool/MonitorTool.ts` | 2 | dynamic, require, typeimport |
| 20 | `tools/OverflowTestTool/OverflowTestTool.ts` | 2 | dynamic, require, typeimport |
| 21 | `tools/WorkflowTool/WorkflowTool.ts` | 2 | dynamic, require, typeimport |
| 22 | `tools/WorkflowTool/constants.ts` | 2 | dynamic, import, require, typeimport |
| 23 | `services/contextCollapse/operations.ts` | 2 | dynamic, require, typeimport |
| 24 | `memdir/memoryShapeTelemetry.ts` | 2 | dynamic, require, typeimport |
| 25 | `services/contextCollapse/persist.ts` | 2 | dynamic, require, typeimport |
| 26 | `utils/udsClient.ts` | 2 | dynamic, require, typeimport |
| 27 | `services/sessionTranscript/sessionTranscript.ts` | 2 | dynamic, require, typeimport |
| 28 | `services/compact/cachedMicrocompact.ts` | 2 | dynamic, typeimport |
| 29 | `skills/mcpSkills.ts` | 2 | dynamic, require, typeimport |
| 30 | `assistant/gate.ts` | 1 | dynamic, require, typeimport |
| 31 | `utils/eventLoopStallDetector.ts` | 1 | dynamic |
| 32 | `server/parseConnectUrl.ts` | 1 | dynamic |
| 33 | `utils/sdkHeapDumpMonitor.ts` | 1 | dynamic |
| 34 | `utils/sessionDataUploader.ts` | 1 | dynamic |
| 35 | `ssh/createSSHSession.ts` | 1 | dynamic, import |
| 36 | `assistant/sessionDiscovery.ts` | 1 | dynamic, import |
| 37 | `utils/ccshareResume.ts` | 1 | dynamic |
| 38 | `server/server.ts` | 1 | dynamic |
| 39 | `server/sessionManager.ts` | 1 | dynamic |
| 40 | `server/backends/dangerousBackend.ts` | 1 | dynamic |
| 41 | `server/serverBanner.ts` | 1 | dynamic |
| 42 | `server/serverLog.ts` | 1 | dynamic |
| 43 | `server/lockfile.ts` | 1 | dynamic |
| 44 | `server/connectHeadless.ts` | 1 | dynamic |
| 45 | `cli/up.ts` | 1 | dynamic |
| 46 | `cli/rollback.ts` | 1 | dynamic |
| 47 | `cli/handlers/ant.ts` | 1 | dynamic |
| 48 | `assistant/AssistantSessionChooser.ts` | 1 | dynamic |
| 49 | `commands/assistant/assistant.ts` | 1 | dynamic |
| 50 | `utils/taskSummary.ts` | 1 | dynamic, require, typeimport |
| 51 | `commands/agents-platform/index.ts` | 1 | require |
| 52 | `commands/proactive.ts` | 1 | require |
| 53 | `commands/assistant/index.ts` | 1 | require |
| 54 | `commands/remoteControlServer/index.ts` | 1 | require |
| 55 | `commands/force-snip.ts` | 1 | require |
| 56 | `commands/workflows/index.ts` | 1 | dynamic, require, typeimport |
| 57 | `commands/subscribe-pr.ts` | 1 | require |
| 58 | `commands/torch.ts` | 1 | require |
| 59 | `commands/peers/index.ts` | 1 | dynamic, require, typeimport |
| 60 | `commands/fork/index.ts` | 1 | dynamic, require, typeimport |
| 61 | `commands/buddy/index.ts` | 1 | dynamic, require, typeimport |
| 62 | `tools/WorkflowTool/createWorkflowCommand.ts` | 1 | dynamic, require, typeimport |
| 63 | `tools/REPLTool/REPLTool.ts` | 1 | require |
| 64 | `tools/SuggestBackgroundPRTool/SuggestBackgroundPRTool.ts` | 1 | require |
| 65 | `tools/SleepTool/SleepTool.ts` | 1 | require |
| 66 | `tools/SendUserFileTool/SendUserFileTool.ts` | 1 | require |
| 67 | `tools/PushNotificationTool/PushNotificationTool.ts` | 1 | require |
| 68 | `tools/SubscribePRTool/SubscribePRTool.ts` | 1 | require |
| 69 | `tools/VerifyPlanExecutionTool/VerifyPlanExecutionTool.ts` | 1 | require |
| 70 | `tools/CtxInspectTool/CtxInspectTool.ts` | 1 | require |
| 71 | `tools/TerminalCaptureTool/TerminalCaptureTool.ts` | 1 | require |
| 72 | `tools/WebBrowserTool/WebBrowserTool.ts` | 1 | require |
| 73 | `tools/SnipTool/SnipTool.ts` | 1 | require |
| 74 | `tools/ListPeersTool/ListPeersTool.ts` | 1 | require |
| 75 | `tools/WorkflowTool/bundled/index.ts` | 1 | require |
| 76 | `services/compact/cachedMCConfig.ts` | 1 | dynamic, require, typeimport |
| 77 | `tools/DiscoverSkillsTool/prompt.ts` | 1 | dynamic, require, typeimport |
| 78 | `ink/devtools.ts` | 1 | dynamic |
| 79 | `utils/ultraplan/prompt.txt.ts` | 1 | require |
| 80 | `utils/protectedNamespace.ts` | 1 | dynamic, require, typeimport |
| 81 | `tools/SnipTool/prompt.ts` | 1 | dynamic, require, typeimport |
| 82 | `utils/postCommitAttribution.ts` | 1 | dynamic |
| 83 | `entrypoints/sdk/runtimeTypes.ts` | 1 | import |
| 84 | `utils/attributionTrailer.ts` | 1 | dynamic |
| 85 | `tools/TerminalCaptureTool/prompt.ts` | 1 | dynamic, require, typeimport |
| 86 | `tools/VerifyPlanExecutionTool/constants.ts` | 1 | dynamic, require, typeimport |
| 87 | `utils/permissions/yolo-classifier-prompts/auto_mode_system_prompt.txt.ts` | 1 | require |
| 88 | `utils/permissions/yolo-classifier-prompts/permissions_external.txt.ts` | 1 | require |
| 89 | `utils/permissions/yolo-classifier-prompts/permissions_anthropic.txt.ts` | 1 | require |
| 90 | `utils/filePersistence/types.ts` | 1 | import |
| 91 | `entrypoints/sdk/toolTypes.ts` | 1 | import |
| 92 | `daemon/workerRegistry.ts` | 1 | dynamic |
| 93 | `daemon/main.ts` | 1 | dynamic |
| 94 | `cli/bg.ts` | 1 | dynamic |
| 95 | `cli/handlers/templateJobs.ts` | 1 | dynamic |
| 96 | `environment-runner/main.ts` | 1 | dynamic |
| 97 | `self-hosted-runner/main.ts` | 1 | dynamic |
| 98 | `entrypoints/sdk/coreTypes.generated.ts` | 1 | import |
| 99 | `tools/TungstenTool/TungstenLiveMonitor.ts` | 1 | import |
| 100 | `components/FeedbackSurvey/useFrustrationDetection.ts` | 1 | dynamic, require, typeimport |
| 101 | `hooks/notifs/useAntOrgWarningNotification.ts` | 1 | dynamic, require, typeimport |
| 102 | `proactive/useProactive.ts` | 1 | require |
| 103 | `components/AntModelSwitchCallout.ts` | 1 | require |
| 104 | `components/UndercoverAutoCallout.ts` | 1 | require |
| 105 | `tools/WebBrowserTool/WebBrowserPanel.ts` | 1 | dynamic, require, typeimport |
| 106 | `skills/bundled/dream.ts` | 1 | require |
| 107 | `skills/bundled/hunter.ts` | 1 | require |
| 108 | `skills/bundled/runSkillGenerator.ts` | 1 | require |
| 109 | `skills/bundled/claude-api/csharp/claude-api.md.ts` | 1 | import |
| 110 | `skills/bundled/claude-api/curl/examples.md.ts` | 1 | import |
| 111 | `skills/bundled/claude-api/go/claude-api.md.ts` | 1 | import |
| 112 | `skills/bundled/claude-api/java/claude-api.md.ts` | 1 | import |
| 113 | `skills/bundled/claude-api/php/claude-api.md.ts` | 1 | import |
| 114 | `skills/bundled/claude-api/python/agent-sdk/patterns.md.ts` | 1 | import |
| 115 | `skills/bundled/claude-api/python/agent-sdk/README.md.ts` | 1 | import |
| 116 | `skills/bundled/claude-api/python/claude-api/batches.md.ts` | 1 | import |
| 117 | `skills/bundled/claude-api/python/claude-api/files-api.md.ts` | 1 | import |
| 118 | `skills/bundled/claude-api/python/claude-api/README.md.ts` | 1 | import |
| 119 | `skills/bundled/claude-api/python/claude-api/streaming.md.ts` | 1 | import |
| 120 | `skills/bundled/claude-api/python/claude-api/tool-use.md.ts` | 1 | import |
| 121 | `skills/bundled/claude-api/ruby/claude-api.md.ts` | 1 | import |
| 122 | `skills/bundled/claude-api/SKILL.md.ts` | 1 | import |
| 123 | `skills/bundled/claude-api/shared/error-codes.md.ts` | 1 | import |
| 124 | `skills/bundled/claude-api/shared/live-sources.md.ts` | 1 | import |
| 125 | `skills/bundled/claude-api/shared/models.md.ts` | 1 | import |
| 126 | `skills/bundled/claude-api/shared/prompt-caching.md.ts` | 1 | import |
| 127 | `skills/bundled/claude-api/shared/tool-use-concepts.md.ts` | 1 | import |
| 128 | `skills/bundled/claude-api/typescript/agent-sdk/patterns.md.ts` | 1 | import |
| 129 | `skills/bundled/claude-api/typescript/agent-sdk/README.md.ts` | 1 | import |
| 130 | `skills/bundled/claude-api/typescript/claude-api/batches.md.ts` | 1 | import |
| 131 | `skills/bundled/claude-api/typescript/claude-api/files-api.md.ts` | 1 | import |
| 132 | `skills/bundled/claude-api/typescript/claude-api/README.md.ts` | 1 | import |
| 133 | `skills/bundled/claude-api/typescript/claude-api/streaming.md.ts` | 1 | import |
| 134 | `skills/bundled/claude-api/typescript/claude-api/tool-use.md.ts` | 1 | import |
| 135 | `skills/bundled/verify/examples/cli.md.ts` | 1 | import |
| 136 | `skills/bundled/verify/examples/server.md.ts` | 1 | import |
| 137 | `skills/bundled/verify/SKILL.md.ts` | 1 | import |
| 138 | `coordinator/workerAgent.ts` | 1 | dynamic, require, typeimport |
| 139 | `services/skillSearch/remoteSkillState.ts` | 1 | dynamic, require, typeimport |
| 140 | `services/skillSearch/remoteSkillLoader.ts` | 1 | dynamic, require, typeimport |
| 141 | `services/skillSearch/telemetry.ts` | 1 | dynamic, require, typeimport |
| 142 | `bridge/peerSessions.ts` | 1 | dynamic, require, typeimport |
| 143 | `components/messages/SnipBoundaryMessage.ts` | 1 | dynamic, require, typeimport |
| 144 | `components/messages/UserGitHubWebhookMessage.ts` | 1 | dynamic, require, typeimport |
| 145 | `components/messages/UserForkBoilerplateMessage.ts` | 1 | dynamic, require, typeimport |
| 146 | `components/messages/UserCrossSessionMessage.ts` | 1 | dynamic, require, typeimport |
| 147 | `tools/ReviewArtifactTool/ReviewArtifactTool.ts` | 1 | dynamic, require, typeimport |
| 148 | `components/permissions/ReviewArtifactPermissionRequest/ReviewArtifactPermissionRequest.ts` | 1 | dynamic, require, typeimport |
| 149 | `tools/WorkflowTool/WorkflowPermissionRequest.ts` | 1 | dynamic, require, typeimport |
| 150 | `components/permissions/MonitorPermissionRequest/MonitorPermissionRequest.ts` | 1 | dynamic, require, typeimport |
| 151 | `components/tasks/WorkflowDetailDialog.ts` | 1 | dynamic, require, typeimport |
| 152 | `components/tasks/MonitorMcpDetailDialog.ts` | 1 | dynamic, require, typeimport |
| 153 | `utils/systemThemeWatcher.ts` | 1 | dynamic |
| 154 | `services/remoteManagedSettings/securityCheck.jsx.ts` | 1 | import |
| 155 | `bridge/webhookSanitizer.ts` | 1 | dynamic, require, typeimport |

## 五、纯类型缺失（33 个，可从使用侧反推，须标 inferred）

| # | 模块（相对 `src/`） | import type 引用文件数 |
| --- | --- | ---: |
| 1 | `/types/message.ts` | 1 |
| 2 | `cli/transports/Transport.ts` | 4 |
| 3 | `commands/install-github-app/types.ts` | 5 |
| 4 | `commands/plugin/types.ts` | 6 |
| 5 | `commands/plugin/unifiedTypes.ts` | 2 |
| 6 | `components/FeedbackSurvey/utils.ts` | 8 |
| 7 | `components/Spinner/types.ts` | 8 |
| 8 | `components/agents/new-agent-creation/types.ts` | 13 |
| 9 | `components/mcp/types.ts` | 10 |
| 10 | `components/ui/option.ts` | 1 |
| 11 | `components/wizard/types.ts` | 4 |
| 12 | `constants/querySource.ts` | 21 |
| 13 | `entrypoints/sdk/controlTypes.ts` | 19 |
| 14 | `entrypoints/sdk/sdkUtilityTypes.ts` | 3 |
| 15 | `entrypoints/sdk/settingsTypes.generated.ts` | 1 |
| 16 | `ink/cursor.ts` | 1 |
| 17 | `ink/events/paste-event.ts` | 1 |
| 18 | `ink/events/resize-event.ts` | 1 |
| 19 | `keybindings/types.ts` | 17 |
| 20 | `query/transitions.ts` | 1 |
| 21 | `services/lsp/types.ts` | 5 |
| 22 | `services/oauth/types.ts` | 9 |
| 23 | `services/skillSearch/signals.ts` | 1 |
| 24 | `services/tips/types.ts` | 2 |
| 25 | `ssh/SSHSessionManager.ts` | 1 |
| 26 | `types/fileSuggestion.ts` | 2 |
| 27 | `types/message.ts` | 182 |
| 28 | `types/messageQueueTypes.ts` | 3 |
| 29 | `types/notebook.ts` | 3 |
| 30 | `types/statusLine.ts` | 2 |
| 31 | `types/tools.ts` | 15 |
| 32 | `types/utils.ts` | 15 |
| 33 | `utils/secureStorage/types.ts` | 6 |
