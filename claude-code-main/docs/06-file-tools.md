---
doc_id: FLOW-06
title: 文件工具族与读取缓存
owner: flow-file
status: done
confidence: high
source_root: /home/edwin/SourceCode/claude-code-main
source_rev: no-git
scope_in:
  - "src/tools/FileReadTool/ 的 FileReadTool、callInner 四路分派、imageProcessor、limits、prompt、UI"
  - "src/tools/FileEditTool/ 的 validateInput 读前校验、call 的原子读改写、utils 的引号归一与 patch 生成"
  - "src/tools/FileWriteTool/、src/tools/GlobTool/、src/tools/GrepTool/、src/tools/NotebookEditTool/"
  - "src/utils/fsOperations.ts 的 FsOperations 抽象、safeResolvePath、getPathsForPermissionCheck"
  - "src/utils/fileReadCache.ts、fileStateCache.ts、fileRead.ts、readFileInRange.ts、file.ts 的读取层"
  - "src/utils/ripgrep.ts、glob.ts、path.ts 的路径与搜索基础设施"
  - "src/utils/toolResultStorage.ts 的阈值判定、落盘、预览消息与每消息聚合预算"
  - "src/utils/pdf.ts、pdfUtils.ts、notebook.ts、imageResizer.ts、imageValidation.ts 的媒体分派"
  - "src/utils/fileHistory.ts、diff.ts、gitDiff.ts 的快照与 diff 计算"
scope_out:
  - "权限规则匹配算法、allow/deny/ask 决策与 cwd 白名单（FLOW-04）"
  - "diff 在终端里的 React/Ink 渲染组件（FLOW-09）"
  - "Bash 工具的命令语义解析与它自己的持久化路径（FLOW-05）"
  - "压缩阶梯与 microcompact 对 tool_result 的二次处理（FLOW-03）"
entry_anchor: "FileReadTool @ src/tools/FileReadTool/FileReadTool.ts:337"
exit_anchor: "safeResolvePath @ src/utils/fsOperations.ts:138"
handoff:
  - peer: FLOW-03
    direction: in
    anchor_id: "H-LOOP-TO-FILE"
    from: "runToolUse @ src/services/tools/toolExecution.ts:337"
    to:   "FileReadTool @ src/tools/FileReadTool/FileReadTool.ts:337"
  - peer: FLOW-03
    direction: in
    anchor_id: "H-LOOP-TO-FILE"
    from: "runToolUse @ src/services/tools/toolExecution.ts:337"
    to:   "FileEditTool @ src/tools/FileEditTool/FileEditTool.ts:86"
  - peer: FLOW-03
    direction: in
    anchor_id: "H-LOOP-TO-FILE"
    from: "runToolUse @ src/services/tools/toolExecution.ts:337"
    to:   "GrepTool @ src/tools/GrepTool/GrepTool.ts:160"
  - peer: FLOW-04
    direction: in
    anchor_id: "H-PERM-TO-FILE"
    from: "checkWritePermissionForTool @ src/utils/permissions/filesystem.ts:1205"
    to:   "checkPermissions @ src/tools/FileReadTool/FileReadTool.ts:398"
unverifiable:
  - "依赖版本（无 package.json、无 lockfile）"
  - "演化史（本树不是 git 仓库，无 commit/blame）"
  - "缺失模块（见 _missing-modules.md，75 个；本流程直接相关：types/notebook.ts、types/message.ts、types/tools.ts）"
  - "运行时行为（本树不可运行，无 node_modules，只能静态阅读）"
open_questions:
  - "MAX_LINES_TO_READ=2000 只在 prompt 文案与 attachment 截断处出现，FileReadTool.call 内部没有任何 2000 行上限；这是「文档承诺 > 代码强制」，还是 call() 曾有该上限后被移除？无 git 无法判定。"
  - "图片/PDF 分支在读完后不写 readFileState（只有 notebook 与 text 两支写），因此对这些文件 Read 之后 Edit/Write 仍会命中「未读过」校验；同时 FileEditTool 自身没有二进制后缀拦截。二者叠加的真实意图（有意阻断 / 遗漏）无法从本树判定。"
  - "fileReadCache 类注释称「cache key includes file path and modification time」，实现里 key 只有 filePath，mtime 仅作有效性比较；注释与实现不一致是否属于待修 bug，无 git 无法判定。"
  - "fileReadCache.invalidate / clear / getStats 在本树零调用点（全仓 grep 无命中），缓存失效只靠 mtime 比较与容量淘汰；是否存在树外调用方不可知。"
  - "toolResultStorage 的 GrowthBook 开关（tengu_satin_quoll / tengu_hawthorn_window / tengu_read_dedup_killswitch）实际下发值不可验证，本文一律按「默认值分支」描述。"
  - "countTokensWithAPI 在无 1P 计费端点（Bedrock/Vertex）上的回退路径只在注释中被提及，未逐行读实现，故 token 上限的执行强度标为部分不确定。"
  - "types/notebook.ts 缺失（3 处引用），NotebookCellSource / NotebookCell 的字段只能从 utils/notebook.ts 使用侧反推，标 inferred。"
  - "FileEditTool 的 gitDiff 字段依赖 feature('tengu_quartz_lantern') 与 CLAUDE_CODE_REMOTE，属非默认路径；该 flag 的默认值在代码中是 false，但生产下发值不可知。"
---

## 1. 一句话总览

五个文件工具共用一条「`expandPath` 归一 → `getFsImplementation` 抽象 FS → 权限层按 `getPathsForPermissionCheck` 展开的多路径逐一裁决 → 读走 `readFileInRange`/`readFileSyncWithMetadata`、搜走 `ripgrep` → 结果经 `toolResultStorage` 判定是否落盘」的流水线；**「先 Read 才能 Edit」不是提示词约束，而是 Edit/Write/NotebookEdit 三者在 `validateInput` 里查 `ToolUseContext.readFileState`（`FileStateCache`）的硬校验**；大文件按「字节上限 256KB + token 上限 25000 + 结果外置阈值」三层处理，二进制按后缀黑名单拒绝，图片走 sharp 压缩后 base64，PDF 走原生 document block 或 poppler 逐页转图，Notebook 解析成 cell 数组。

---

## 2. 时序图

```mermaid
sequenceDiagram
    autonumber
    participant RunTool as runToolUse<br/>toolExecution.ts:337
    participant Tool as FileReadTool / FileEditTool<br/>(buildTool 生成的 Tool 对象)
    participant Path as expandPath<br/>utils/path.ts:32
    participant Perm as checkReadPermissionForTool /<br/>checkWritePermissionForTool
    participant Fs as getFsImplementation()<br/>fsOperations.ts:621
    participant Read as readFileInRange /<br/>readFileSyncWithMetadata
    participant State as readFileState<br/>(FileStateCache)
    participant Store as toolResultStorage
    participant Hist as fileHistory

    RunTool->>Tool: validateInput(input, toolUseContext)
    Tool->>Path: expandPath(file_path)
    Path-->>Tool: 绝对路径（归一 / ~ 展开 / Windows 盘符）
    Tool->>Perm: matchingRuleForInput(deny 规则)
    alt deny 命中
        Tool-->>RunTool: {result:false, errorCode:1..2}
    end
    Note over Tool: Edit/Write/Notebook 额外查 readFileState<br/>FileEditTool.ts:275 / FileWriteTool.ts:198 / NotebookEditTool.ts:221
    alt readFileState 无条目或 isPartialView
        Tool-->>RunTool: "File has not been read yet..."
    end
    Tool-->>RunTool: {result:true, meta:{actualOldString}}

    RunTool->>Tool: checkPermissions(input, context)
    Tool->>Perm: getPathsForPermissionCheck(path)
    Perm->>Fs: lstatSync / readlinkSync / realpathSync 逐跳展开
    Perm-->>Tool: PermissionDecision(allow|ask|deny)

    RunTool->>Tool: call(input, context)
    alt 读取路径（Read）
        Tool->>Fs: readFileInRange / readFileBytes
        Fs-->>Tool: {content, lineCount, totalLines, mtimeMs}
        Tool->>Tool: validateContentTokens(content, ext, maxTokens)
        Tool->>State: set(fullFilePath, {content, timestamp, offset, limit})
    else 编辑路径（Edit）
        Tool->>Hist: fileHistoryTrackEdit(updateFileHistoryState, path, uuid)
        Tool->>Read: readFileSyncWithMetadata(path) → safeResolvePath
        Read-->>Tool: {content, encoding, lineEndings}
        Tool->>Tool: findActualString → preserveQuoteStyle → getPatchForEdit
        Tool->>Hist: writeTextContent(path, updatedFile, encoding, endings)
        Tool->>State: set(path, {content: updatedFile, timestamp, offset:undefined})
    end

    Tool-->>RunTool: ToolResult<T> {data, newMessages?}
    RunTool->>Store: processToolResultBlock(tool, data, toolUseID)
    Store->>Store: getPersistenceThreshold(name, maxResultSizeChars)
    alt size > threshold
        Store->>Fs: writeFile(<projectDir>/<session>/tool-results/<id>.txt, 'wx')
        Store-->>RunTool: ToolResultBlockParam 内容替换为 <persisted-output> + 2KB 预览
    else
        Store-->>RunTool: 原样 ToolResultBlockParam
    end
```

---

## 3. 分阶段正文

### 阶段 0：统一工具契约 —— 五个工具都是 `buildTool` 的产物

**做什么**
五个工具都通过 `buildTool` 注册为形状一致的 Tool 对象，声明 `name`、`maxResultSizeChars`、`getPath`、`checkPermissions`、`validateInput`、`call`、`mapToolResultToToolResultBlockParam` 等成员。`buildTool` 为可省略的方法（如 `isReadOnly`、`isConcurrencySafe`）补默认值，因此上层编排器不需要区分「哪个工具实现了什么」。

**关键锚点**
- [`FileReadTool @ src/tools/FileReadTool/FileReadTool.ts:337`](../../../claude-code-main/src/tools/FileReadTool/FileReadTool.ts#L337)，`maxResultSizeChars: Infinity`（显式退出外置，见阶段 7）
- [`FileEditTool @ src/tools/FileEditTool/FileEditTool.ts:86`](../../../claude-code-main/src/tools/FileEditTool/FileEditTool.ts#L86)，`maxResultSizeChars: 100_000`
- [`FileWriteTool @ src/tools/FileWriteTool/FileWriteTool.ts:94`](../../../claude-code-main/src/tools/FileWriteTool/FileWriteTool.ts#L94)
- [`GlobTool @ src/tools/GlobTool/GlobTool.ts:57`](../../../claude-code-main/src/tools/GlobTool/GlobTool.ts#L57)
- [`GrepTool @ src/tools/GrepTool/GrepTool.ts:160`](../../../claude-code-main/src/tools/GrepTool/GrepTool.ts#L160)，`maxResultSizeChars: 20_000`
- [`buildTool @ src/Tool.ts:783`](../../../claude-code-main/src/Tool.ts#L783)，[`maxResultSizeChars @ src/Tool.ts:466`](../../../claude-code-main/src/Tool.ts#L466)
- [`runToolUse @ src/services/tools/toolExecution.ts:337`](../../../claude-code-main/src/services/tools/toolExecution.ts#L337)（执行器统一调用 `validateInput` 与 `checkPermissions`）

**为什么这么设计**
执行器（`runToolUse`）只面对 `Tool` 接口，读、写、搜共享同一套「校验 → 权限 → 执行 → 结果映射」时序。`maxResultSizeChars` 被放在工具定义上而非全局常量，使「搜索类结果更该压缩、Read 结果不该外置」这种策略差异可以就近声明，同时仍被 `getPersistenceThreshold` 用全局 50_000 封顶。

**常见误解**
- 误以为「文件工具内部自己管权限」。实际上五个工具的 `checkPermissions` 都只是把 `getPath(input)` 的结果转交给 `checkReadPermissionForTool` / `checkWritePermissionForTool`，工具本身不做规则匹配。
- 误以为 `maxResultSizeChars` 越大越宽松。它只是上限，真正生效值还要 `Math.min` 上全局 `DEFAULT_MAX_RESULT_SIZE_CHARS`（50_000）；`Glob/Edit/Write/NotebookEdit` 声明的 100_000 实际被压到 50_000。`FileReadTool` 的 `Infinity` 是唯一豁免。

### 阶段 1：路径解析 —— `expandPath` 是唯一入口，`safeResolvePath` 只负责「优雅地解符号链接」

**做什么**
所有工具第一步都把用户给的路径交给 `expandPath`：处理 `~`、`~/x`、相对路径（相对 `getCwd()`）、空串、NUL 字节、Windows 上的 POSIX 风格 `/c/Users/...`，最后 `normalize` + `normalize('NFC')`。此后权限层用 `getPathsForPermissionCheck` 把一个路径展开成**一组**路径逐一裁决；真正读文件时才用 `safeResolvePath` 拿 `realpath`。

**关键锚点**
- [`expandPath @ src/utils/path.ts:32`](../../../claude-code-main/src/utils/path.ts#L32)；[`toRelativePath @ src/utils/path.ts:95`](../../../claude-code-main/src/utils/path.ts#L95)（把 cwd 下路径改成相对，省 token）
- [`containsPathTraversal @ src/utils/path.ts:133`](../../../claude-code-main/src/utils/path.ts#L133) —— `..` 穿越的判定在这里，**不在** `safeResolvePath`
- [`safeResolvePath @ src/utils/fsOperations.ts:138`](../../../claude-code-main/src/utils/fsOperations.ts#L138)
- [`getPathsForPermissionCheck @ src/utils/fsOperations.ts:288`](../../../claude-code-main/src/utils/fsOperations.ts#L288)
- [`resolveDeepestExistingAncestorSync @ src/utils/fsOperations.ts:215`](../../../claude-code-main/src/utils/fsOperations.ts#L215)
- [`getFsImplementation @ src/utils/fsOperations.ts:621`](../../../claude-code-main/src/utils/fsOperations.ts#L621)，[`NodeFsOperations @ src/utils/fsOperations.ts:384`](../../../claude-code-main/src/utils/fsOperations.ts#L384)
- [`hasSuspiciousWindowsPathPattern @ src/utils/permissions/filesystem.ts:537`](../../../claude-code-main/src/utils/permissions/filesystem.ts#L537)

**为什么这么设计**
`safeResolvePath` 的注释把它定位成「错误处理策略」而非安全边界：它做三件具体的事——
1. **先拦 UNC**（`//` 或 `\\` 开头直接返回原路径），避免在 Windows 上 `lstatSync` 触发 SMB/DNS 网络请求、泄漏 NTLM 凭据；
2. **`realpathSync` 之前先 `lstat` 判特殊文件类型**（FIFO / socket / 字符设备 / 块设备），因为 `realpathSync` 会在 FIFO 上等写者而挂死；
3. 任何异常（ENOENT、断链、EACCES、ELOOP）都**返回原路径**并标 `isSymlink:false`，好让「创建新文件」这类调用继续走下去；成功时返回 `isCanonical:true`，调用方可跳过后续重复解链。

`getPathsForPermissionCheck` 返回**多个**路径，是因为「逻辑路径」和「物理路径」的权限语义不同：`test.txt -> /etc/passwd -> /private/etc/passwd` 这条链上，如果只检查 `test.txt`，一条针对 `/etc/passwd` 的 deny 规则就被绕过（macOS 的 `/private` 前缀让情况更糟）。所以它把**原始路径 + 每一跳中间 target + 最终 realpath** 全部塞进 `Set`（`maxDepth = 40` 防环），对**不存在的路径**再调 `resolveDeepestExistingAncestorSync` 补上「最深已存在祖先解链后 + 尾部拼接」的结果——这挡住 `./data -> /etc/cron.d/`（活的父目录符号链接）与 `./evil.txt -> ~/.ssh/authorized_keys2`（悬空文件符号链接）两种越界写。

**常见误解**
- 误以为 `safeResolvePath` 会拦 `..`。它不会：`..` 在 `expandPath` 里就被 `normalize`/`resolve` 消掉了，残留的 `..` 只在权限层由 `containsPathTraversal` 判定。
- 误以为 Windows 盘符在 `safeResolvePath` 里处理。盘符相关的处理分散在三处：`expandPath` 里 `/c/...` → `C:\...` 的转换、`utils/glob.ts` 里 `C:` → `C:\` 的根补全、权限层的 `hasSuspiciousWindowsPathPattern`（ADS 冒号、`GIT~1` 8.3 短名、`\\?\` 长路径前缀、结尾点/空格、`CON/PRN/...` 设备名、`...` 连续三点、UNC）。
- 误以为 Read 会先 `realpath` 再读。`FileReadTool.call` 把 `fullFilePath` 同时当作 `resolvedFilePath` 传入 `callInner`，文本读取走 `readFileInRange`（直接 `fsStat`/`open`，不经 `safeResolvePath`）。符号链接的真实解析发生在 Edit/Write/Notebook 的 `readFileSyncWithMetadata` 里，Read 侧只是「自然跟随」。

### 阶段 2：读取分派 —— 按后缀四路，顺序写死在 `callInner`

**做什么**
`callInner` 按固定顺序判断：`ipynb` → 图片（`png/jpg/jpeg/gif/webp`）→ PDF → 其余全部当文本。在进入 `callInner` 之前，`validateInput` 已用**后缀黑名单**把二进制挡掉，并挡住会挂死的设备文件。

**关键锚点**
- [`callInner @ src/tools/FileReadTool/FileReadTool.ts:804`](../../../claude-code-main/src/tools/FileReadTool/FileReadTool.ts#L804)
- 文本分支 [`readFileInRange @ src/tools/FileReadTool/FileReadTool.ts:1022`](../../../claude-code-main/src/tools/FileReadTool/FileReadTool.ts#L1022)
- [`BINARY_EXTENSIONS @ src/constants/files.ts:5`](../../../claude-code-main/src/constants/files.ts#L5)，[`hasBinaryExtension @ src/constants/files.ts:117`](../../../claude-code-main/src/constants/files.ts#L117)
- 二进制拒绝点：[`src/tools/FileReadTool/FileReadTool.ts:473`](../../../claude-code-main/src/tools/FileReadTool/FileReadTool.ts#L473)，错误文案「This tool cannot read binary files…」
- [`isBlockedDevicePath @ src/tools/FileReadTool/FileReadTool.ts:117`](../../../claude-code-main/src/tools/FileReadTool/FileReadTool.ts#L117)（`/dev/zero`、`/dev/random` 等无限输出或阻塞输入）
- [`readImageWithTokenBudget @ src/tools/FileReadTool/FileReadTool.ts:1097`](../../../claude-code-main/src/tools/FileReadTool/FileReadTool.ts#L1097)
- [`readPDF @ src/utils/pdf.ts:34`](../../../claude-code-main/src/utils/pdf.ts#L34)，[`extractPDFPages @ src/utils/pdf.ts:179`](../../../claude-code-main/src/utils/pdf.ts#L179)，[`isPDFExtension @ src/utils/pdfUtils.ts:67`](../../../claude-code-main/src/utils/pdfUtils.ts#L67)
- [`readNotebook @ src/utils/notebook.ts:164`](../../../claude-code-main/src/utils/notebook.ts#L164)，[`mapNotebookCellsToToolResult @ src/utils/notebook.ts:188`](../../../claude-code-main/src/utils/notebook.ts#L188)

**为什么这么设计**
- **后缀黑名单而非 MIME 嗅探**：`validateInput` 里明确「不做 I/O」——权限尚未授予时不能碰文件系统，所以只能用后缀字符串判断；真正的字节级 `isBinaryContent` 只被 `utils/git.ts` 使用，不在 Read 路径上。`.pdf` 虽然在 `BINARY_EXTENSIONS` 里，但被显式排除（`!isPDFExtension(ext)`），图片后缀同理。
- **图片单独限额**：图片不吃文本的 256KB 字节上限，而吃 token 预算 + 压缩，因为「一张 300KB 的 PNG」对模型来说是几百 token，按字节判会误杀。
- **PDF 两条路**：模型支持原生 document block 且文件 ≤3MB 时直接把整份 PDF 以 base64 送进一条 `isMeta` 的 user 消息；否则用 `pdftoppm -jpeg -r 100` 拆页成 jpg，再把每页当图片送。`readPDF` 还校验 `%PDF-` 魔数——注释说明这是为了阻止「HTML 改名成 .pdf」进入会话历史后让**后续每一次** API 调用都 400 且无法恢复。
- **Notebook 走 JSON 模型**：`.ipynb` 是 JSON，读成 cell 数组后 `mapNotebookCellsToToolResult` 把相邻 text block 合并，图片输出转成 base64 image block。

**常见误解**
- 误以为 `.svg` 是图片。`IMAGE_EXTENSIONS` 只有 `png/jpg/jpeg/gif/webp`，`BINARY_EXTENSIONS` 里也没有 `.svg`，所以 SVG 走**文本**分支。
- 误以为图片读取会写 `readFileState`。图片、PDF、`parts` 三个分支都不写；只有 notebook 与 text 写。这直接影响阶段 4 的「先读才能改」。
- 误以为 PDF 的 `pages` 参数只是分页。它是**绕过 10 页硬阈值**的唯一手段：不带 `pages` 且页数 > `PDF_AT_MENTION_INLINE_THRESHOLD`（10）直接抛错。

### 阶段 3：读取状态与两层缓存 —— `FileStateCache`（模型视角）与 `fileReadCache`（进程内 I/O 缓存）

**做什么**
每次 Read 成功，都往 `ToolUseContext.readFileState`（一个 `FileStateCache`）写一条 `{content, timestamp, offset, limit, isPartialView?}`。另一条完全独立的缓存 `fileReadCache` 只服务于工具内部的**同步读**（Edit 的等价性比较、`normalizeFileEditInput`），不参与任何模型可见状态。

**关键锚点**
- [`FileState @ src/utils/fileStateCache.ts:4`](../../../claude-code-main/src/utils/fileStateCache.ts#L4)，[`isPartialView @ src/utils/fileStateCache.ts:14`](../../../claude-code-main/src/utils/fileStateCache.ts#L14)
- [`FileStateCache @ src/utils/fileStateCache.ts:30`](../../../claude-code-main/src/utils/fileStateCache.ts#L30)，[`READ_FILE_STATE_CACHE_SIZE @ src/utils/fileStateCache.ts:18`](../../../claude-code-main/src/utils/fileStateCache.ts#L18)
- `readFileState` 挂在上下文上：[`ToolUseContext @ src/Tool.ts:158`](../../../claude-code-main/src/Tool.ts#L158)、[`readFileState: FileStateCache @ src/Tool.ts:181`](../../../claude-code-main/src/Tool.ts#L181)
- 写状态：[`src/tools/FileReadTool/FileReadTool.ts:1032`](../../../claude-code-main/src/tools/FileReadTool/FileReadTool.ts#L1032)（文本）、[`src/tools/FileReadTool/FileReadTool.ts:842`](../../../claude-code-main/src/tools/FileReadTool/FileReadTool.ts#L842)（notebook）
- [`fileReadCache @ src/utils/fileReadCache.ts:96`](../../../claude-code-main/src/utils/fileReadCache.ts#L96)，[`readFile @ src/utils/fileReadCache.ts:22`](../../../claude-code-main/src/utils/fileReadCache.ts#L22)
- 唯一消费者：[`readFileSyncCached @ src/utils/file.ts:349`](../../../claude-code-main/src/utils/file.ts#L349)
- `isPartialView` 的写入方：[`src/utils/attachments.ts:1742`](../../../claude-code-main/src/utils/attachments.ts#L1742)（自动注入的 CLAUDE.md 类记忆文件，内容与磁盘不一致时）

**为什么这么设计**
两者解决的问题**不同**：

| | `FileStateCache` | `fileReadCache` |
| --- | --- | --- |
| 位置 | `ToolUseContext` 上，随会话/子 Agent 走 | 模块级单例，进程内全局 |
| 容量 | LRU：100 条 + 25MB | 1000 条，插入序 FIFO 淘汰 |
| key | `path.normalize(key)` 后的路径 | 原始 `filePath` 字符串（不归一） |
| value | 模型**看到过**的内容 + mtime + offset/limit | 磁盘内容 + 编码 + mtime |
| 失效 | LRU 淘汰；`/clear` 清空；compact 可清 | mtime 变化；stat 抛错时 delete 并 rethrow |
| 用途 | 读前校验、重复读去重、外部改动检测 | 减少 Edit 内部重复 I/O |
| 典型误用后果 | 编辑了模型没看过的内容 → 数据丢失 | 只是多一次 syscall |

`timestamp` 一律 `Math.floor(mtimeMs)`（`getFileModificationTime` 同语义），所以比较是**秒级**的，代码为此专门加了「时间戳变了但内容没变」的兜底（Windows 云同步/杀软会改 mtime）。`offset/limit` 被复用成语义标记：Read 写真实值，Edit/Write/Notebook 写 `undefined`——这既表示「整文件已读」，也让 Read 的去重逻辑能排除「编辑后写入的条目」（否则会拿编辑前的旧内容回给模型）。

**常见误解**
- 误以为 `fileReadCache` 的 key 含 mtime。类注释这么写，实现只有 `const cacheKey = filePath`；mtime 是**命中后的有效性比较**。
- 误以为 `fileReadCache` 是 LRU。淘汰是 `this.cache.keys().next().value`，即 Map 插入顺序，最老的一条——不是最近最少使用。
- 误以为两缓存会互相失效。Edit 写盘后只更新 `readFileState`，不碰 `fileReadCache`；`fileReadCache` 靠下一次 stat 到新 mtime 自然失效（同毫秒内写入则可能读到旧值，代码没有为此加显式 invalidate；`invalidate()` 在全树零调用）。
- 误以为 `isPartialView` 是「读了一部分」。它专指「自动注入的内容与磁盘不一致」（剥了 HTML 注释/frontmatter、MEMORY.md 被截断），此时缓存里存的是**原始磁盘字节**以便 `getChangedFiles` 做 diff。

### 阶段 4：Read-before-Edit 的强制点与陈旧检测

**做什么**
Edit、Write、NotebookEdit 三个写入工具在 `validateInput` 里查 `readFileState.get(path)`：没有条目、或条目被标 `isPartialView`，就直接返回 `result:false`；有条目但磁盘 mtime 更新，再走一次「整文件读 + 内容逐字相等」的兜底，仍不等就报「已被修改」。这一校验发生在**权限检查之前**（`validateInput` 早于 `checkPermissions`），因此失败时不会弹权限框。

**关键锚点**
- Edit 主强制点：[`src/tools/FileEditTool/FileEditTool.ts:275`](../../../claude-code-main/src/tools/FileEditTool/FileEditTool.ts#L275)，条件 `!readTimestamp || readTimestamp.isPartialView`，`errorCode: 6`，文案「File has not been read yet. Read it first before writing to it.」
- Write 主强制点：[`src/tools/FileWriteTool/FileWriteTool.ts:198`](../../../claude-code-main/src/tools/FileWriteTool/FileWriteTool.ts#L198)，同文案，`errorCode: 2`
- Notebook 主强制点：[`src/tools/NotebookEditTool/NotebookEditTool.ts:221`](../../../claude-code-main/src/tools/NotebookEditTool/NotebookEditTool.ts#L221)，同文案，`errorCode: 9`（**未检查** `isPartialView`）
- Edit 陈旧检测：[`src/tools/FileEditTool/FileEditTool.ts:292`](../../../claude-code-main/src/tools/FileEditTool/FileEditTool.ts#L292)，`errorCode: 7`，文案「File has been modified since read, either by the user or by a linter. Read it again before attempting to write it.」
- call 期二次陈旧检测（抛异常）：[`src/tools/FileEditTool/FileEditTool.ts:465`](../../../claude-code-main/src/tools/FileEditTool/FileEditTool.ts#L465) → [`FILE_UNEXPECTEDLY_MODIFIED_ERROR @ src/tools/FileEditTool/constants.ts:10`](../../../claude-code-main/src/tools/FileEditTool/constants.ts#L10)
- 校验调用方：[`src/services/tools/toolExecution.ts:683`](../../../claude-code-main/src/services/tools/toolExecution.ts#L683)，失败被包成 `<tool_use_error>…</tool_use_error>` 且 `is_error: true`
- 期望管理（提示词侧）：[`src/tools/FileEditTool/prompt.ts:5`](../../../claude-code-main/src/tools/FileEditTool/prompt.ts#L5)、[`src/tools/FileWriteTool/prompt.ts:7`](../../../claude-code-main/src/tools/FileWriteTool/prompt.ts#L7)

**为什么这么设计**
`old_string` 替换是**盲替换**：模型若没见过文件当前内容，`old_string` 就可能匹配到它想象出来的文本，或匹配到一处它没打算改的地方。用「模型看到过的内容」当权威副本，等于把「编辑」变成「基于已知快照的补丁」——这也是 `FileState.content` 要存**完整内容**而不只是 mtime 的原因：仅仅比较 mtime 无法发现「文件被改写但 mtime 因文件系统精度未变」。

双保险的层次是：`validateInput` 给**可读的拒绝理由**（不消耗一次写盘）；`call` 里的二次检查（`FILE_UNEXPECTEDLY_MODIFIED_ERROR`）覆盖「校验通过到真正写盘之间」的窗口——`call` 的注释明确要求这一段不得插入 await，以维持读-改-写的原子性。

**常见误解**
- 误以为这是提示词约束。「You must use your Read tool at least once」只是**文案**；真正的强制是 `validateInput` 的三处 return，模型绕过提示词也会被 `is_error` 打回。
- 误以为所有工具都检查 `isPartialView`。只有 Edit 与 Write 检查；NotebookEdit 只判「有无条目」，所以记忆文件被自动注入后可以直接 NotebookEdit（这是一个可观测的不一致）。
- 误以为读图片/PDF 也算「读过」。这两支不写 `readFileState`，所以对 `.png` 先 Read 再 Edit 仍会报「未读过」。此外 `FileEditTool` 自身没有二进制后缀拦截，只有 `MAX_EDIT_FILE_SIZE`（1 GiB）与 `old_string` 找不到两道关。
- 误以为「mtime 变了就一定拒绝」。对**整文件读过**（`offset === undefined && limit === undefined`）的条目，会比对内容，内容相同则放行——这是为 Windows 上「mtime 无内容变化也会跳」的场景准备的。

### 阶段 5：字符串替换与 diff 计算

**做什么**
`old_string` 必须**唯一**（否则要求 `replace_all: true` 或提供更多上下文）；匹配前先做「弯引号 → 直引号」归一，命中后再把 `new_string` 恢复成文件的弯引号风格；替换用 `String.prototype.replace/replaceAll` 的**函数**形式以避免 `$&`/`$1` 被当替换模式；替换后的全文与旧全文交给 `structuredPatch` 生成 hunk，同时统计增删行数。

**关键锚点**
- 唯一性校验：[`src/tools/FileEditTool/FileEditTool.ts:332`](../../../claude-code-main/src/tools/FileEditTool/FileEditTool.ts#L332)，`matches = file.split(actualOldString).length - 1`，`matches > 1 && !replace_all` → `errorCode: 9`，文案「Found N matches of the string to replace, but replace_all is false…」
- 未命中：[`src/tools/FileEditTool/FileEditTool.ts:321`](../../../claude-code-main/src/tools/FileEditTool/FileEditTool.ts#L321)，`errorCode: 8`，文案「String to replace not found in file.」
- 空 `old_string` 语义：新建文件（`:243`）、文件已存在则拒绝（`errorCode: 3`）、空文件可写（`:259`）
- `.ipynb` 拦截：[`src/tools/FileEditTool/FileEditTool.ts:270`](../../../claude-code-main/src/tools/FileEditTool/FileEditTool.ts#L270)，要求改用 NotebookEdit
- [`findActualString @ src/tools/FileEditTool/utils.ts:73`](../../../claude-code-main/src/tools/FileEditTool/utils.ts#L73)，[`preserveQuoteStyle @ src/tools/FileEditTool/utils.ts:104`](../../../claude-code-main/src/tools/FileEditTool/utils.ts#L104)，[`applyEditToFile @ src/tools/FileEditTool/utils.ts:206`](../../../claude-code-main/src/tools/FileEditTool/utils.ts#L206)
- [`getPatchForEdit @ src/tools/FileEditTool/utils.ts:234`](../../../claude-code-main/src/tools/FileEditTool/utils.ts#L234) → [`getPatchForEdits @ src/tools/FileEditTool/utils.ts:262`](../../../claude-code-main/src/tools/FileEditTool/utils.ts#L262)
- [`getPatchFromContents @ src/utils/diff.ts:81`](../../../claude-code-main/src/utils/diff.ts#L81)，[`countLinesChanged @ src/utils/diff.ts:49`](../../../claude-code-main/src/utils/diff.ts#L49)
- 写盘：[`src/tools/FileEditTool/FileEditTool.ts:491`](../../../claude-code-main/src/tools/FileEditTool/FileEditTool.ts#L491)（`writeTextContent` 会按原 `lineEndings` 还原 CRLF）
- 可选 git diff：[`src/tools/FileEditTool/FileEditTool.ts:551`](../../../claude-code-main/src/tools/FileEditTool/FileEditTool.ts#L551)（受 `CLAUDE_CODE_REMOTE` 与 `tengu_quartz_lantern` 双重门控，**非默认路径**）

**为什么这么设计**
- **唯一性**把「模型表达意图」变成可机械验证的条件：只有一处能匹配时，「替换它」才等于「改我想改的地方」。`replace_all` 是显式的「我确实要改全部」声明，用于变量重命名。
- **引号归一**是因为模型输出的是直引号，而英文/中文技术文档里常见弯引号；不强归一会让 edit 大面积失败。归一后还要 `preserveQuoteStyle` 把 `new_string` 改回弯引号，否则每次编辑都会悄悄把排版风格改掉。
- **函数式替换**避免 `new_string` 里的 `$&`、`$1` 被 JS 当作反向引用（`applyEditToFile` 里两个闭包都写成 `() => replace`）。
- **diff 用于展示与统计**：`getPatchForEdits` 注释明确「返回的 patch 仅用于展示，tab 已换成空格」；真正的 `updatedFile` 保留原始 tab。`DIFF_TIMEOUT_MS = 5000` 与 `CONTEXT_LINES = 3` 控制大文件上的耗时与可读性。

**常见误解**
- 误以为 `replace_all: false` 时只替换第一处。它**先拒绝**（多匹配就报错），不会静默取第一个。
- 误以为 `old_string` 匹配是纯字面比较。会先试字面，再试「双向弯引号归一后」比较；两次都失败才报错。
- 误以为多编辑会相互独立。同一批 `edits` 里，若某个 `old_string` 是**前一个 `new_string` 的子串**，直接抛「Cannot edit file: old_string is a substring of a new_string from a previous edit.」——避免后一次编辑吃掉前一次刚写入的文本。
- 误以为 `gitDiff` 一定会有。它是 `CLAUDE_CODE_REMOTE` + GrowthBook flag 下的**可选字段**，本地默认不存在；常规 diff 来自 `structuredPatch`，与 git 无关。

### 阶段 6：搜索 —— Grep/Glob 都只是 ripgrep 的参数构造器

**做什么**
`GrepTool` 把结构化入参翻译成 `rg` 参数（`-l`/`-c`/`-n`、`-A/-B/-C`、`--type`、`--glob`、`-U --multiline-dotall`…），`GlobTool` 则用 `rg --files --glob <pattern> --sort=modified` 列文件名。两者都只解析 rg 的**行输出**，之后的过滤、去重、相对化、分页全在 JS 侧做。

**关键锚点**
- [`ripGrep @ src/utils/ripgrep.ts:345`](../../../claude-code-main/src/utils/ripgrep.ts#L345)（唯一执行入口），[`ripgrepCommand @ src/utils/ripgrep.ts:67`](../../../claude-code-main/src/utils/ripgrep.ts#L67)
- Grep 参数构造：[`GrepTool @ src/tools/GrepTool/GrepTool.ts:160`](../../../claude-code-main/src/tools/GrepTool/GrepTool.ts#L160)，`call` 在 [`src/tools/GrepTool/GrepTool.ts:310`](../../../claude-code-main/src/tools/GrepTool/GrepTool.ts#L310)，起始参数 [`src/tools/GrepTool/GrepTool.ts:330`](../../../claude-code-main/src/tools/GrepTool/GrepTool.ts#L330)
- `DEFAULT_HEAD_LIMIT = 250`：[`src/tools/GrepTool/GrepTool.ts:108`](../../../claude-code-main/src/tools/GrepTool/GrepTool.ts#L108)
- Glob 参数构造：[`glob @ src/utils/glob.ts:66`](../../../claude-code-main/src/utils/glob.ts#L66)，[`src/utils/glob.ts:101`](../../../claude-code-main/src/utils/glob.ts#L101)（`'--files'`）
- [`extractGlobBaseDirectory @ src/utils/glob.ts:17`](../../../claude-code-main/src/utils/glob.ts#L17)（绝对 pattern 拆分基点，因为 `--glob` 只吃相对）
- [`GlobTool.call @ src/tools/GlobTool/GlobTool.ts:154`](../../../claude-code-main/src/tools/GlobTool/GlobTool.ts#L154)

**为什么这么设计**
- **不自己遍历**：ripgrep 自带 .gitignore/ignore 语义、并行目录遍历、mmap 与 SIMD 正则，Node 侧 `fs.readdir` 递归在万级文件仓库上慢一个数量级；两个工具复用同一进程调用也意味着「忽略规则、超时、EAGAIN、缓冲上限」只有一份实现。
- **可观测的错误语义**：`rg` 退出码 1 = 无匹配（正常返回 `[]`），不等于失败；超时（默认 20s，WSL 60s）、`EAGAIN` 重试 `-j 1`、20MB stdout 上限、超时无结果抛 `RipgrepTimeoutError`——注释强调超时必须**报错**，否则模型会把「没搜完」当成「没有匹配」。
- **Glob 的绝对路径处理**：`--glob` 只接受相对模式，所以 `isAbsolute(pattern)` 时先用 `extractGlobBaseDirectory` 把静态前缀拆成搜索目录，剩下的相对模式交给 rg。
- **order 在 JS 侧**：Glob 用 `--sort=modified`，Grep 的 `files_with_matches` 模式则是拿到结果后逐个 `stat` 再按 mtime 排序（单条 stat 失败按 mtime 0 处理，用 `Promise.allSettled` 防止一个 ENOENT 毁掉整批）。

**常见误解**
- 误以为 `head_limit` 是传给 rg 的。它是**拿到全部结果后**在 JS 里 `slice`，且只有真的截断了才回填 `appliedLimit`，让模型知道可以翻页。
- 误以为两者共用一套默认值。Glob 默认 `--no-ignore`（`CLAUDE_CODE_GLOB_NO_IGNORE` 默认 `'true'`）与 `--hidden`；Grep 是 `--hidden` + 逐个 `!<vcs>` 排除 6 个版本库目录 + `--max-columns 500` 防 base64/压缩代码刷屏。
- 误以为 Glob 会跟随 .gitignore。默认**不**跟随（`--no-ignore`），这跟 `rg`/系统 grep 的直觉相反。
- 误以为 Grep 的正则等价于 GNU grep。用的是 Rust regex（提示词明说「literal braces need escaping」），且 `pattern` 以 `-` 开头时会自动加 `-e` 防止被当成选项。

### 阶段 7：结果回灌 —— 阈值判定、落盘、预览与每消息聚合预算

**做什么**
工具返回 `ToolResult<T>` 后，执行器调 `processToolResultBlock` 把它映射成 `ToolResultBlockParam`，再按该工具的阈值判断是否外置：超阈值就整块写到 `<projectDir>/<sessionId>/tool-results/<tool_use_id>.{txt,json}`，把消息体换成 `<persisted-output>` 包裹的「大小 + 路径 + 前 2000 字节预览」。下一轮模型用 Read 打开那个路径即可拿回全文（Read 工具对该目录有读取豁免）。

**关键锚点**
- [`ToolResult @ src/Tool.ts:321`](../../../claude-code-main/src/Tool.ts#L321)
- [`getPersistenceThreshold @ src/utils/toolResultStorage.ts:55`](../../../claude-code-main/src/utils/toolResultStorage.ts#L55)（`Infinity` 直接返回；否则 GrowthBook 覆盖 > `Math.min(declared, 全局)`）
- [`DEFAULT_MAX_RESULT_SIZE_CHARS @ src/constants/toolLimits.ts:13`](../../../claude-code-main/src/constants/toolLimits.ts#L13)（50_000）
- [`maybePersistLargeToolResult @ src/utils/toolResultStorage.ts:272`](../../../claude-code-main/src/utils/toolResultStorage.ts#L272)；图片跳过在 [`src/utils/toolResultStorage.ts:302`](../../../claude-code-main/src/utils/toolResultStorage.ts#L302)；阈值比较在 [`src/utils/toolResultStorage.ts:309`](../../../claude-code-main/src/utils/toolResultStorage.ts#L309)
- [`persistToolResult @ src/utils/toolResultStorage.ts:137`](../../../claude-code-main/src/utils/toolResultStorage.ts#L137)（`flag: 'wx'` 幂等，EEXIST 视为已落盘）
- [`buildLargeToolResultMessage @ src/utils/toolResultStorage.ts:189`](../../../claude-code-main/src/utils/toolResultStorage.ts#L189)，`PREVIEW_SIZE_BYTES = 2000`：[`src/utils/toolResultStorage.ts:109`](../../../claude-code-main/src/utils/toolResultStorage.ts#L109)
- [`getToolResultsDir @ src/utils/toolResultStorage.ts:104`](../../../claude-code-main/src/utils/toolResultStorage.ts#L104)，[`ensureToolResultsDir @ src/utils/toolResultStorage.ts:122`](../../../claude-code-main/src/utils/toolResultStorage.ts#L122)
- 回读豁免：[`src/utils/permissions/filesystem.ts:1656`](../../../claude-code-main/src/utils/permissions/filesystem.ts#L1656) → 「Tool result files are allowed for reading」
- 聚合预算：[`MAX_TOOL_RESULTS_PER_MESSAGE_CHARS @ src/constants/toolLimits.ts:49`](../../../claude-code-main/src/constants/toolLimits.ts#L49)（200_000），执行点 [`applyToolResultBudget @ src/query.ts:379`](../../../claude-code-main/src/query.ts#L379)

**为什么这么设计**
截断会**丢信息且不可恢复**，外置则把「省 token」和「保全数据」分开：模型只看到 2KB 预览 + 一句「Full output saved to: …」，需要细节时主动 Read。目录选在会话目录下（`<project>/<session>/tool-results`）而不是 /tmp，是为了让 `/resume`、审计和清理（`utils/cleanup.ts`）都能按会话定位。

`Read` 用 `maxResultSizeChars: Infinity` 硬退出这套机制，理由写在定义上方的注释里：**把 Read 的结果外置，等于让模型用 Read 去读 Read 存的文件，构成循环**。Read 自己靠 token 上限自限。

**常见误解**
- 误以为所有工具都在 50_000 落盘。是「每工具声明值」与 50_000 取小：Grep 实际 20_000，Edit/Write/Glob/NotebookEdit 实际 50_000（声明的 100_000 被压），Read 永不落盘。
- 误以为图片也会外置。含 image block 的结果直接原样返回——base64 转成文本文件再让模型读没有意义。
- 误以为外置只在单条结果上发生。还有「单条 user 消息内所有 tool_result 合计 200_000 字符」的聚合预算，超出时把该消息里最大的几条换成预览；替换决策被记录进 transcript，以便 resume 时做出**相同**选择（保持 prompt cache 前缀稳定）。
- 误以为落盘消息可以随便重写。`'wx'` 表示同一 `tool_use_id` 只写一次；microcompact 重放原始消息时不会反复覆盖。

### 阶段 8：文件历史 —— 编辑前备份，用户消息处快照，`/rewind` 回放

**做什么**
三个写入工具在**真正写盘之前**调 `fileHistoryTrackEdit`，把该文件当前内容备份成 v1（key 为内容哈希）；每接受一条用户消息，`fileHistoryMakeSnapshot` 为这条消息的 `uuid` 建一个快照，把已跟踪文件中有变化的再备份成 v(n+1)。`/rewind` 只是打开消息选择器，真正回滚由 `fileHistoryRewind` 按选中消息的 `uuid` 找快照并还原/删除文件。

**关键锚点**
- [`fileHistoryEnabled @ src/utils/fileHistory.ts:63`](../../../claude-code-main/src/utils/fileHistory.ts#L63)（交互式：`config.fileCheckpointingEnabled !== false` 且未设 `CLAUDE_CODE_DISABLE_FILE_CHECKPOINTING`；非交互式：必须 `CLAUDE_CODE_ENABLE_SDK_FILE_CHECKPOINTING`）
- [`fileHistoryTrackEdit @ src/utils/fileHistory.ts:86`](../../../claude-code-main/src/utils/fileHistory.ts#L86)
- [`fileHistoryMakeSnapshot @ src/utils/fileHistory.ts:198`](../../../claude-code-main/src/utils/fileHistory.ts#L198)（`MAX_SNAPSHOTS = 100`：[`src/utils/fileHistory.ts:54`](../../../claude-code-main/src/utils/fileHistory.ts#L54)）
- [`fileHistoryRewind @ src/utils/fileHistory.ts:347`](../../../claude-code-main/src/utils/fileHistory.ts#L347)
- 调用点（写入侧）：[`src/tools/FileEditTool/FileEditTool.ts:435`](../../../claude-code-main/src/tools/FileEditTool/FileEditTool.ts#L435)、[`src/tools/FileWriteTool/FileWriteTool.ts:259`](../../../claude-code-main/src/tools/FileWriteTool/FileWriteTool.ts#L259)、[`src/tools/NotebookEditTool/NotebookEditTool.ts:312`](../../../claude-code-main/src/tools/NotebookEditTool/NotebookEditTool.ts#L312)
- 调用点（快照侧）：[`src/utils/handlePromptSubmit.ts:528`](../../../claude-code-main/src/utils/handlePromptSubmit.ts#L528)、[`src/QueryEngine.ts:645`](../../../claude-code-main/src/QueryEngine.ts#L645)、[`src/screens/REPL.tsx:3094`](../../../claude-code-main/src/screens/REPL.tsx#L3094)
- 命令入口：[`src/commands/rewind/index.ts:3`](../../../claude-code-main/src/commands/rewind/index.ts#L3)（`/rewind`，别名 `checkpoint`，`load` 懒加载 `./rewind.js`）
- 回滚执行：[`src/screens/REPL.tsx:4912`](../../../claude-code-main/src/screens/REPL.tsx#L4912)（MessageSelector 的 `onRestoreCode`）

**为什么这么设计**
- **备份在写前**：注释强调 `fileHistoryTrackEdit` 必须「before the file is actually added or edited」，且在原子临界区**之前**调用是安全的（幂等、按内容哈希），这样即使后续陈旧检测失败，最多留一个没用的备份，而不是坏状态。
- **快照锚在消息而非时间**：`/rewind` 的语义是「回到某轮对话时的代码状态」，所以 `messageId` 就是索引键；`snapshotSequence` 单调递增，用来在快照数触顶（100）后仍能给 UI 一个「有新活动」的信号。
- **文件被删也要记录**：`backupFileName: null` 表示「该文件在那一版不存在」，回滚时执行 `unlink` 而不是还原——否则「新建文件」这个动作无法撤销。

**常见误解**
- 误以为快照是定时的。只有「接受用户消息」和「即将编辑某文件」两个触发点；纯读取不产生快照。
- 误以为 `/rewind` 命令本体做回滚。`src/commands/rewind/rewind.ts` 只调 `context.openMessageSelector()` 然后返回 `{type:'skip'}`，回滚动作在 REPL 的选择器回调里。
- 误以为所有文件都被跟踪。只有**被 Edit/Write/NotebookEdit 碰过**的文件进 `trackedFiles`；`/rewind` 不会去动别的文件。
- 误以为 SDK/非交互模式默认开启。恰好相反：非交互会话需要显式 `CLAUDE_CODE_ENABLE_SDK_FILE_CHECKPOINTING`。

---

## 4. 锚点表

| # | 符号 | 位置 | 说明 |
| --- | --- | --- | --- |
| 1 | `FileReadTool` | [`src/tools/FileReadTool/FileReadTool.ts:337`](../../../claude-code-main/src/tools/FileReadTool/FileReadTool.ts#L337) | Read 工具定义，`maxResultSizeChars: Infinity` 退出外置 |
| 2 | `FileEditTool` | [`src/tools/FileEditTool/FileEditTool.ts:86`](../../../claude-code-main/src/tools/FileEditTool/FileEditTool.ts#L86) | Edit 工具定义，`maxResultSizeChars: 100_000` |
| 3 | `FileWriteTool` | [`src/tools/FileWriteTool/FileWriteTool.ts:94`](../../../claude-code-main/src/tools/FileWriteTool/FileWriteTool.ts#L94) | Write 工具定义，整文件覆盖 |
| 4 | `GlobTool` | [`src/tools/GlobTool/GlobTool.ts:57`](../../../claude-code-main/src/tools/GlobTool/GlobTool.ts#L57) | Glob 工具定义，结果上限来自 `globLimits.maxResults ?? 100` |
| 5 | `GrepTool` | [`src/tools/GrepTool/GrepTool.ts:160`](../../../claude-code-main/src/tools/GrepTool/GrepTool.ts#L160) | Grep 工具定义，`maxResultSizeChars: 20_000` 最低阈值 |
| 6 | `callInner` | [`src/tools/FileReadTool/FileReadTool.ts:804`](../../../claude-code-main/src/tools/FileReadTool/FileReadTool.ts#L804) | 四路分派：ipynb → 图片 → PDF → 文本 |
| 7 | `readImageWithTokenBudget` | [`src/tools/FileReadTool/FileReadTool.ts:1097`](../../../claude-code-main/src/tools/FileReadTool/FileReadTool.ts#L1097) | 单次读字节 → 标准压缩 → token 超限再激进压缩 |
| 8 | `MaxFileReadTokenExceededError` | [`src/tools/FileReadTool/FileReadTool.ts:175`](../../../claude-code-main/src/tools/FileReadTool/FileReadTool.ts#L175) | token 上限异常，文案含 offset/limit 指引 |
| 9 | `validateContentTokens` | [`src/tools/FileReadTool/FileReadTool.ts:755`](../../../claude-code-main/src/tools/FileReadTool/FileReadTool.ts#L755) | 粗估 > maxTokens/4 才调 API 精确计数 |
| 10 | `getDefaultFileReadingLimits` | [`src/tools/FileReadTool/limits.ts:53`](../../../claude-code-main/src/tools/FileReadTool/limits.ts#L53) | 记忆化读取上限：env > GrowthBook > 常量 |
| 11 | `MAX_LINES_TO_READ` | [`src/tools/FileReadTool/prompt.ts:10`](../../../claude-code-main/src/tools/FileReadTool/prompt.ts#L10) | 2000，仅出现在提示词与 attachment 截断，非 call 强制 |
| 12 | `FILE_UNCHANGED_STUB` | [`src/tools/FileReadTool/prompt.ts:7`](../../../claude-code-main/src/tools/FileReadTool/prompt.ts#L7) | 重复读去重时回给模型的桩文本 |
| 13 | `safeResolvePath` | [`src/utils/fsOperations.ts:138`](../../../claude-code-main/src/utils/fsOperations.ts#L138) | 拦 UNC、跳特殊文件、失败回退原路径的解链器 |
| 14 | `getPathsForPermissionCheck` | [`src/utils/fsOperations.ts:288`](../../../claude-code-main/src/utils/fsOperations.ts#L288) | 原始路径 + 每跳 symlink target + 最终 realpath |
| 15 | `resolveDeepestExistingAncestorSync` | [`src/utils/fsOperations.ts:215`](../../../claude-code-main/src/utils/fsOperations.ts#L215) | 新文件写入时解析「最深已存在祖先」，挡悬空链接越界 |
| 16 | `isDuplicatePath` | [`src/utils/fsOperations.ts:187`](../../../claude-code-main/src/utils/fsOperations.ts#L187) | 按解链后路径去重（插件加载用，不在五工具主路径） |
| 17 | `NodeFsOperations` | [`src/utils/fsOperations.ts:384`](../../../claude-code-main/src/utils/fsOperations.ts#L384) | 默认 FsOperations 实现，可被测试/沙箱替换 |
| 18 | `getFsImplementation` | [`src/utils/fsOperations.ts:621`](../../../claude-code-main/src/utils/fsOperations.ts#L621) | 取当前 FS 实现的唯一入口 |
| 19 | `expandPath` | [`src/utils/path.ts:32`](../../../claude-code-main/src/utils/path.ts#L32) | 唯一路径归一入口：`~`、相对、NUL、Windows POSIX 风格 |
| 20 | `containsPathTraversal` | [`src/utils/path.ts:133`](../../../claude-code-main/src/utils/path.ts#L133) | `..` 穿越判定，真正在权限层被调用 |
| 21 | `toRelativePath` | [`src/utils/path.ts:95`](../../../claude-code-main/src/utils/path.ts#L95) | cwd 内路径相对化，省 token |
| 22 | `FileState` | [`src/utils/fileStateCache.ts:4`](../../../claude-code-main/src/utils/fileStateCache.ts#L4) | `{content, timestamp, offset, limit, isPartialView?}` |
| 23 | `isPartialView` | [`src/utils/fileStateCache.ts:14`](../../../claude-code-main/src/utils/fileStateCache.ts#L14) | 自动注入内容与磁盘不一致的标记，Edit/Write 拒绝 |
| 24 | `FileStateCache` | [`src/utils/fileStateCache.ts:30`](../../../claude-code-main/src/utils/fileStateCache.ts#L30) | LRU(100 条 / 25MB)，key 经 `path.normalize` |
| 25 | `fileReadCache` | [`src/utils/fileReadCache.ts:96`](../../../claude-code-main/src/utils/fileReadCache.ts#L96) | 进程级单例，1000 条 FIFO，仅服务同步读 |
| 26 | `readFileSyncWithMetadata` | [`src/utils/fileRead.ts:75`](../../../claude-code-main/src/utils/fileRead.ts#L75) | 一次 `safeResolvePath` + 读，返回内容/编码/行尾 |
| 27 | `readFileInRange` | [`src/utils/readFileInRange.ts:73`](../../../claude-code-main/src/utils/readFileInRange.ts#L73) | <10MB 走 fast path，否则流式；行区间读取 |
| 28 | `FileTooLargeError` | [`src/utils/readFileInRange.ts:57`](../../../claude-code-main/src/utils/readFileInRange.ts#L57) | 文件总字节超 `maxSizeBytes` 时**读前**抛出 |
| 29 | `MAX_OUTPUT_SIZE` | [`src/utils/file.ts:48`](../../../claude-code-main/src/utils/file.ts#L48) | 256KB，文本读取的默认 `maxSizeBytes` |
| 30 | `addLineNumbers` | [`src/utils/file.ts:290`](../../../claude-code-main/src/utils/file.ts#L290) | `cat -n` 风格行号；compact 开关改 `N\t` 或 `N→` |
| 31 | `getPersistenceThreshold` | [`src/utils/toolResultStorage.ts:55`](../../../claude-code-main/src/utils/toolResultStorage.ts#L55) | 工具声明值与 50_000 取小，`Infinity` 豁免 |
| 32 | `persistToolResult` | [`src/utils/toolResultStorage.ts:137`](../../../claude-code-main/src/utils/toolResultStorage.ts#L137) | 落盘到 `tool-results/<id>.{txt,json}`，`wx` 幂等 |
| 33 | `buildLargeToolResultMessage` | [`src/utils/toolResultStorage.ts:189`](../../../claude-code-main/src/utils/toolResultStorage.ts#L189) | `<persisted-output>` + 大小 + 路径 + 2KB 预览 |
| 34 | `getToolResultsDir` | [`src/utils/toolResultStorage.ts:104`](../../../claude-code-main/src/utils/toolResultStorage.ts#L104) | `<projectDir>/<sessionId>/tool-results`，Read 对该目录豁免 |
| 35 | `readPDF` | [`src/utils/pdf.ts:34`](../../../claude-code-main/src/utils/pdf.ts#L34) | 校验 `%PDF-` 魔数 + 20MB 上限后 base64 化 |
| 36 | `extractPDFPages` | [`src/utils/pdf.ts:179`](../../../claude-code-main/src/utils/pdf.ts#L179) | `pdftoppm -jpeg -r 100` 拆页到 tool-results 子目录 |
| 37 | `readNotebook` | [`src/utils/notebook.ts:164`](../../../claude-code-main/src/utils/notebook.ts#L164) | 整文件读 + JSON 解析 + cell 处理 |
| 38 | `mapNotebookCellsToToolResult` | [`src/utils/notebook.ts:188`](../../../claude-code-main/src/utils/notebook.ts#L188) | cell → text/image block，并合并相邻 text |
| 39 | `maybeResizeAndDownsampleImageBuffer` | [`src/utils/imageResizer.ts:169`](../../../claude-code-main/src/utils/imageResizer.ts#L169) | ≤3.75MB 且 ≤2000×2000 时原样返回 |
| 40 | `getImageProcessor` | [`src/tools/FileReadTool/imageProcessor.ts:37`](../../../claude-code-main/src/tools/FileReadTool/imageProcessor.ts#L37) | 懒加载 sharp / `image-processor-napi`，双形态 default 解包 |
| 41 | `ripGrep` | [`src/utils/ripgrep.ts:345`](../../../claude-code-main/src/utils/ripgrep.ts#L345) | 唯一 rg 执行器：超时、EAGAIN 重试、退出码 1 = 无匹配 |
| 42 | `glob` | [`src/utils/glob.ts:66`](../../../claude-code-main/src/utils/glob.ts#L66) | `rg --files` + 忽略规则 + 结果绝对化与截断 |
| 43 | `findActualString` | [`src/tools/FileEditTool/utils.ts:73`](../../../claude-code-main/src/tools/FileEditTool/utils.ts#L73) | 字面匹配失败后按弯引号归一重试 |
| 44 | `preserveQuoteStyle` | [`src/tools/FileEditTool/utils.ts:104`](../../../claude-code-main/src/tools/FileEditTool/utils.ts#L104) | 把 `new_string` 恢复成文件原本的弯引号风格 |
| 45 | `applyEditToFile` | [`src/tools/FileEditTool/utils.ts:206`](../../../claude-code-main/src/tools/FileEditTool/utils.ts#L206) | 函数式 replace/replaceAll，避免 `$&` 被当模式 |
| 46 | `getPatchForEdit` | [`src/tools/FileEditTool/utils.ts:234`](../../../claude-code-main/src/tools/FileEditTool/utils.ts#L234) | 生成 hunk + 更新后全文，不落盘 |
| 47 | `FILE_UNEXPECTEDLY_MODIFIED_ERROR` | [`src/tools/FileEditTool/constants.ts:10`](../../../claude-code-main/src/tools/FileEditTool/constants.ts#L10) | call 期陈旧检测抛出的错误文本 |
| 48 | `MAX_EDIT_FILE_SIZE` | [`src/tools/FileEditTool/FileEditTool.ts:84`](../../../claude-code-main/src/tools/FileEditTool/FileEditTool.ts#L84) | 1 GiB，防 OOM 的 stat 级上限 |
| 49 | `countLinesChanged` | [`src/utils/diff.ts:49`](../../../claude-code-main/src/utils/diff.ts#L49) | 从 hunk 统计增删行，写入 LOC 计数与埋点 |
| 50 | `fileHistoryTrackEdit` | [`src/utils/fileHistory.ts:86`](../../../claude-code-main/src/utils/fileHistory.ts#L86) | 写盘前备份 v1，按内容哈希幂等 |
| 51 | `fileHistoryMakeSnapshot` | [`src/utils/fileHistory.ts:198`](../../../claude-code-main/src/utils/fileHistory.ts#L198) | 每条用户消息一个快照，上限 100 |
| 52 | `fileHistoryRewind` | [`src/utils/fileHistory.ts:347`](../../../claude-code-main/src/utils/fileHistory.ts#L347) | 按 messageId 找快照，还原或删除文件 |
| 53 | `checkWritePermissionForTool` | [`src/utils/permissions/filesystem.ts:1205`](../../../claude-code-main/src/utils/permissions/filesystem.ts#L1205) | 写类工具统一权限入口，逐路径查 deny |
| 54 | `hasSuspiciousWindowsPathPattern` | [`src/utils/permissions/filesystem.ts:537`](../../../claude-code-main/src/utils/permissions/filesystem.ts#L537) | ADS/8.3 短名/`\\?\`/设备名/`...` 的后置防线 |
| 55 | `runToolUse` | [`src/services/tools/toolExecution.ts:337`](../../../claude-code-main/src/services/tools/toolExecution.ts#L337) | 调用 validateInput → checkPermissions → call 的编排点 |

### 五工具 × 共享基础设施矩阵

> 表中「✔」= 直接调用；「via」= 经中间层间接使用；空格 = 未使用。为避免与本表的锚点校验混淆，此表不写 `文件:行号`，行号见上方锚点表。

| 基础设施 | Read | Edit | Write | Glob | Grep |
| --- | --- | --- | --- | --- | --- |
| `expandPath`（路径归一） | ✔ `call` 与 `backfillObservableInput` | ✔ 同上 | ✔ 同上 | ✔ `getPath`/`validateInput` | ✔ `validateInput`/`call` |
| `getFsImplementation`（FS 抽象） | ✔ stat / readFileBytes | ✔ stat / readFileBytes / mkdir | ✔ stat / mkdir | ✔ stat | ✔ stat（排序用） |
| `matchingRuleForInput`（deny 规则） | ✔ `read` | ✔ `edit` | ✔ `edit` | via 权限层 | via 权限层 |
| `checkReadPermissionForTool` | ✔ | | | ✔ | ✔ |
| `checkWritePermissionForTool` | | ✔ | ✔ | | |
| `getPathsForPermissionCheck` | via 权限层 | via 权限层 | via 权限层 | via 权限层 | via 权限层 |
| `safeResolvePath` | via 权限层 | via `readFileSyncWithMetadata` | via `readFileSyncWithMetadata` | | |
| `readFileInRange` | ✔ 文本分支 | | | | |
| `readFileSyncWithMetadata` | | ✔ `readFileForEdit` | ✔ | | |
| `fileStateCache`（readFileState） | ✔ 写 + 去重读 | ✔ 读 + 写回 | ✔ 读 + 写回 | | |
| `fileReadCache` | | via `utils.ts` 等价性比较 | | | |
| `readFileSyncCached` | | ✔ `normalizeFileEditInput` | | | |
| `tokenEstimation`（粗估/API 计数） | ✔ `validateContentTokens` | | | | |
| `imageResizer` / `imageProcessor` | ✔ 图片与 PDF 拆页 | | | | |
| `pdf` / `pdfUtils` | ✔ | | | | |
| `notebook` | ✔ 读 | via 拒绝并转 NotebookEdit | | | |
| `ripgrep` | | | | ✔ | ✔ |
| `glob` | | | | ✔ | |
| `toolResultStorage` | ✔ `Infinity`（豁免） | ✔ 50_000 | ✔ 50_000 | ✔ 50_000 | ✔ 20_000 |
| `fileHistory` | | ✔ 写前备份 | ✔ 写前备份 | | |
| `diff`（`structuredPatch`） | | ✔ 结构化 patch | ✔ 整文件 patch | | |
| `gitDiff`（可选） | | ✔ 远程+flag 门控 | ✔ 远程+flag 门控 | | |
| `LSP` 通知（didChange/didSave） | | ✔ | ✔ | | |
| `toRelativePath`（省 token） | | | | ✔ | ✔ |

---

## 5. 数据结构与消息形态

### 5.1 `ToolResult<T>`（存在，[`src/Tool.ts:321`](../../../claude-code-main/src/Tool.ts#L321)）

```ts
export type ToolResult<T> = {
  data: T
  newMessages?: (UserMessage | AssistantMessage | AttachmentMessage | SystemMessage)[]
  // 仅对非并发安全的工具生效
  contextModifier?: (context: ToolUseContext) => ToolUseContext
  mcpMeta?: { _meta?: Record<string, unknown>; structuredContent?: Record<string, unknown> }
}
```

`newMessages` 是 Read 的关键出口：图片的尺寸元信息、PDF 拆页后的 image blocks、整份 PDF 的 document block 都从这里以 `isMeta: true` 的 user 消息插入，**不占** `tool_result` 的正文。

### 5.2 `FileReadOutput`（Read 的实际返回，[`src/tools/FileReadTool/FileReadTool.ts:248`](../../../claude-code-main/src/tools/FileReadTool/FileReadTool.ts#L248)）

`outputSchema` 是 `z.discriminatedUnion('type', [...])`，六种形态：

```ts
type Output =
  | { type: 'text'; file: { filePath: string; content: string; numLines: number;
                            startLine: number; totalLines: number } }
  | { type: 'image'; file: { base64: string
                            type: 'image/jpeg'|'image/png'|'image/gif'|'image/webp'
                            originalSize: number
                            dimensions?: { originalWidth?: number; originalHeight?: number
                                          displayWidth?: number; displayHeight?: number } } }
  | { type: 'notebook'; file: { filePath: string; cells: unknown[] } }
  | { type: 'pdf';      file: { filePath: string; base64: string; originalSize: number } }
  | { type: 'parts';    file: { filePath: string; originalSize: number
                                count: number; outputDir: string } }
  | { type: 'file_unchanged'; file: { filePath: string } }
```

字段语义与「谁序列化成什么」：

| type | `tool_result` 正文 | 额外消息 |
| --- | --- | --- |
| `text` | 行号前缀 + 内容（或空文件/offset 越界的 `<system-reminder>`） | 无 |
| `image` | 一个 `image` block（base64 + media_type） | 有尺寸时插一条 `isMeta` 文本 |
| `notebook` | 合并后的 text + image block | 无 |
| `pdf` | **仅一行元信息**「PDF file read: …」 | 一条带 `document` block 的 `isMeta` user 消息 |
| `parts` | 仅一行元信息「PDF pages extracted: N page(s)…」 | 每页一张 image block 的 `isMeta` user 消息 |
| `file_unchanged` | `FILE_UNCHANGED_STUB` 常量文本 | 无 |

### 5.3 `FileEditOutput`（存在，`src/tools/FileEditTool/types.ts`）

```ts
{
  filePath: string
  oldString: string            // 实际被替换的文本（可能经引号归一）
  newString: string             // 实际写入的文本（可能恢复了弯引号风格）
  originalFile: string
  structuredPatch: StructuredPatchHunk[]   // { oldStart, oldLines, newStart, newLines, lines[] }
  userModified: boolean
  replaceAll: boolean
  gitDiff?: { filename; status: 'modified'|'added'; additions; deletions;
              changes; patch; repository?: string|null }
}
```

`FileWriteOutput` 形状类似但用 `type: 'create' | 'update'` 与 `originalFile: string | null`（新文件为 null）。

### 5.4 `FileState`（存在，[`src/utils/fileStateCache.ts:4`](../../../claude-code-main/src/utils/fileStateCache.ts#L4)）

```ts
type FileState = {
  content: string
  timestamp: number          // Math.floor(mtimeMs)
  offset: number | undefined // Read 写真实值；Edit/Write/Notebook 写 undefined
  limit: number | undefined
  isPartialView?: boolean
}
```

### 5.5 `NotebookCellSource`（**inferred** —— `src/types/notebook.ts` 缺失）

`types/notebook.ts` 被 3 个文件引用但文件不存在。以下结构从 `utils/notebook.ts` 的**使用侧**反推：

```ts
// inferred from utils/notebook.ts:92-123 的 processCell 构造与 utils/notebook.ts:130-159 的消费
type NotebookCellSource = {
  cellType: 'code' | 'markdown' | 'raw'
  source: string
  execution_count?: number
  cell_id: string
  language?: string                 // 仅 code cell
  outputs?: NotebookCellSourceOutput[]
}
// 输出为联合：
type NotebookCellSourceOutput =
  | { output_type: 'stream'; text?: string }
  | { output_type: 'execute_result' | 'display_data'; text?: string; image?: NotebookOutputImage }
  | { output_type: 'error'; text?: string }
type NotebookOutputImage = { image_data: string; media_type: 'image/png' | 'image/jpeg' }
```

依据：`cellContentToToolResult` 读 `cell.cellType` / `cell.language` / `cell.cell_id` / `cell.source`，`cellOutputToToolResult` 读 `output.text` 与 `output.image.image_data` + `output.image.media_type`。`processCell` 的返回值只赋这四个字段加 `outputs`。

### 5.6 `PermissionDecision` 与校验结果

**校验结果** `ValidationResult`（存在，[`src/Tool.ts:95`](../../../claude-code-main/src/Tool.ts#L95)）：

```ts
export type ValidationResult =
  | { result: true }
  | { result: false; message: string; errorCode: number }
```

值得注意的一处**实现超出声明**：`FileEditTool.validateInput` 的失败返回值里额外带了 `behavior: 'ask'` 与 `meta`（如 `meta.isFilePathAbsolute`、`meta.actualOldString`），这两个字段不在 `ValidationResult` 的声明里——因为该方法没有写返回类型标注，靠推断通过 `satisfies ToolDef`。实际消费方 `runToolUse` 只读 `result` / `message` / `errorCode`，并把失败包成 `<tool_use_error>…</tool_use_error>` 且 `is_error: true`（[`src/services/tools/toolExecution.ts:720`](../../../claude-code-main/src/services/tools/toolExecution.ts#L720)）。因此 `behavior` 在这里**不影响执行结果**，只是被顺带带出。

**权限结果** `PermissionDecision`（存在，`src/types/permissions.ts`，非缺失模块）：

```ts
export type PermissionBehavior = 'allow' | 'deny' | 'ask'

export type PermissionDecision<Input> =
  | { behavior: 'allow'; updatedInput?: Input; userModified?: boolean
      decisionReason?: PermissionDecisionReason; toolUseID?: string
      acceptFeedback?: string; contentBlocks?: ContentBlockParam[] }
  | { behavior: 'ask'; message: string; updatedInput?: Input
      decisionReason?: PermissionDecisionReason; suggestions?: PermissionUpdate[]
      blockedPath?: string; metadata?: PermissionMetadata
      isBashSecurityCheckForMisparsing?: boolean
      pendingClassifierCheck?: PendingClassifierCheck
      contentBlocks?: ContentBlockParam[] }
  | { behavior: 'deny'; message: string
      decisionReason: PermissionDecisionReason; toolUseID?: string }
```

`PermissionResult = PermissionDecision | { behavior: 'passthrough'; … }`；`Tool.checkPermissions` 声明返回的是 `PermissionResult`（[`src/Tool.ts:500`](../../../claude-code-main/src/Tool.ts#L500)）。`PermissionDecisionReason` 是 11 元的判别联合（`rule` / `mode` / `subcommandResults` / `permissionPromptTool` / `hook` / `asyncAgent` / `sandboxOverride` / `classifier` / `workingDir` / `safetyCheck` / `other`）。

**顺序契约**：`Tool.ts` 的注释明确写着 `checkPermissions` 是「Only called after validateInput() passes」（[`src/Tool.ts:495`](../../../claude-code-main/src/Tool.ts#L495)）。这正是阶段 4 里「未读先改」不会弹权限框的原因。

### 5.7 外置结果的消息形态

```
<persisted-output>
Output too large (128.4KB). Full output saved to: /home/u/.claude/projects/<sanitized-cwd>/<sessionId>/tool-results/toolu_01ABC.txt

Preview (first 2KB):
<前 2000 字节，尽量在换行处截断>
...
</persisted-output>
```

`formatFileSize` 的规则是「<1KB 显示 bytes，否则一位小数并去掉 `.0`」，所以 2000 字节显示成 `2KB` 而不是 `2.0KB`。预览截断点取「最后一个换行符」——仅当它落在上限的后半段，否则硬切在 `maxBytes`。

空结果会被替换成 `(<toolName> completed with no output)`——注释说明这是为了避免「空 `tool_result` 触发某些模型的 `\n\nHuman:` 停止序列、直接结束回合且零输出」。

---

## 6. 与其他流程的衔接

### H-LOOP-TO-FILE（FLOW-03 → 本流程，in）

主循环通过 [`runToolUse @ src/services/tools/toolExecution.ts:337`](../../../claude-code-main/src/services/tools/toolExecution.ts#L337) 驱动每个工具：`validateInput` → `checkPermissions` → `call` → `processToolResultBlock`。本流程贡献给主循环的三件事：

1. **结果回灌形态**：`ToolResult<T>` → `ToolResultBlockParam`，超阈值时变成 `<persisted-output>` 预览（[`processToolResultBlock @ src/utils/toolResultStorage.ts:205`](../../../claude-code-main/src/utils/toolResultStorage.ts#L205)）。
2. **每消息聚合预算**：主循环在 [`applyToolResultBudget @ src/query.ts:379`](../../../claude-code-main/src/query.ts#L379) 处对单条 user 消息的全部 tool_result 施加 200_000 字符上限，替换决策写进 transcript 以保持 resume 后 prompt cache 前缀一致。
3. **重复读去重**：`FileReadTool.call` 在 `readFileState` 命中同文件同区间且 mtime 未变时返回 `file_unchanged` 桩，避免同一份内容在上下文里出现两次（注释给出约 18% 的 Read 调用属同文件重复的观测）。去重受 `tengu_read_dedup_killswitch` 控制，**flag 为 false 时才启用**，属默认路径但可被远端关掉。

### H-PERM-TO-FILE（FLOW-04 → 本流程，in）

FLOW-04 提供三个决策入口，本流程只负责把路径交过去：

- [`checkReadPermissionForTool @ src/utils/permissions/filesystem.ts:1030`](../../../claude-code-main/src/utils/permissions/filesystem.ts#L1030)（Read/Glob/Grep）
- [`checkWritePermissionForTool @ src/utils/permissions/filesystem.ts:1205`](../../../claude-code-main/src/utils/permissions/filesystem.ts#L1205)（Edit/Write/NotebookEdit）
- `matchingRuleForInput`（validateInput 阶段的 deny 预检，先于弹窗）

**关键契约**：五个工具的 `checkPermissions` 都先调 `getPathsForPermissionCheck(tool.getPath(input))` 或让权限层内部调用它——即权限判定单位是「一组路径」而非一个路径。任何新增文件工具若绕过 `getPath`，`checkReadPermissionForTool` 会直接回 `ask` 并提示「tool didn't provide a path」。

另有一条双向约定：Read 对 `tool-results/`、会话 plan 文件、scratchpad 目录有**内置放行**（[`src/utils/permissions/filesystem.ts:1656`](../../../claude-code-main/src/utils/permissions/filesystem.ts#L1656)），这既是权限逻辑也是「外置结果能被自己读回」的前提。

### 与其他流程

- **FLOW-09（diff 渲染）**：本流程只产出 `structuredPatch` 与可选的 `gitDiff`（[`ToolUseDiff @ src/utils/gitDiff.ts:386`](../../../claude-code-main/src/utils/gitDiff.ts#L386)），终端里怎么画由 UI 层决定。`getPatchForEdits` 明确「patch 仅供展示，tab 已换空格」，所以渲染层拿到的不是可直接写回的文本。
- **FLOW-11（TUI/REPL）**：`src/screens/REPL.tsx` 直接持有 `fileHistory` 状态并调用 `fileHistoryMakeSnapshot` / `fileHistoryRewind`，`/rewind` 的交互完全在 REPL 的 MessageSelector。
- **FLOW-12（API/计费）**：`validateContentTokens` 的精确计数依赖 `countTokensWithAPI`；图片按 `ceil(base64长 * 0.125)` 估 token，PDF 按原生 document block 计入请求体。
- **FLOW-05（Bash）**：共享 `expandPath`、`getFsImplementation`、`toolResultStorage`、`fileReadCache` 无关但共享 `ripgrep`；Bash 的结果外置走自己的 `<persisted-output>` 构造路径（[`src/tools/BashTool/BashTool.tsx:589`](../../../claude-code-main/src/tools/BashTool/BashTool.tsx#L589)），与本流程共用同一个目录与标签。
- **FLOW-07（子 Agent）**：`readFileState` 在 fork 时被克隆（[`src/utils/forkedAgent.ts:379`](../../../claude-code-main/src/utils/forkedAgent.ts#L379)），意味着子 Agent 继承父会话的「已读」视图；`isolatedToolUseContext` 则会 `clear()`。

---

## 7. open_questions

1. **2000 行上限是否曾经强制**：`MAX_LINES_TO_READ = 2000` 只出现在 Read 的提示词模板与 attachment 截断（`utils/attachments.ts` 里显式传 `limit: MAX_LINES_TO_READ`），`FileReadTool.call` 内部没有任何行数上限；文本读取真正被限的是 256KB 字节与 25000 token。这是「文档承诺 > 代码强制」的现状。是否曾有 `call` 内的行数截断后被移除，本树无 git 无法判定。
2. **图片/PDF 读完不写 `readFileState`**：只有 notebook 与 text 两支调用 `readFileState.set`。因此「Read 一张 png 再 Edit 它」会命中「File has not been read yet」；而 `FileEditTool` 自身没有 `hasBinaryExtension` 拦截（Read 有）。二者叠加是「有意的多层阻断」还是「遗漏的对称性缺口」，无法从代码判定。
3. **`fileReadCache` 注释与实现不一致**：类注释称 cache key 含 path 与 mtime，实现 key 只有 `filePath`。另 `invalidate` / `clear` / `getStats` 在全树零调用，失效只靠 mtime 比较与 1000 条 FIFO 淘汰；同毫秒内「写后读」可能读到旧内容（代码无显式 invalidate）。是否有树外调用方不可知。
4. **GrowthBook 开关的实际下发值**：`tengu_amber_wren`（读取上限）、`tengu_satin_quoll`（落盘阈值覆盖）、`tengu_hawthorn_window`（每消息预算）、`tengu_read_dedup_killswitch`（去重）、`tengu_quartz_lantern`（gitDiff）、`tengu_compact_line_prefix_killswitch`（行号格式）。本文一律按「代码内默认值」分支描述；生产值不可验证。
5. **`countTokensWithAPI` 的非 1P 回退**：`validateContentTokens` 在粗估不足 `maxTokens/4` 时直接用粗估，否则调 API；若 API 计数不可用（Bedrock/Vertex），回退到 `roughTokenCountEstimationForFileType`（json 按 2 bytes/token，其余 4）。回退实现未逐行读，故「25000 token 上限在第三方 provider 上的实际强度」标为部分不确定。
6. **`types/notebook.ts` 缺失**：`NotebookCellSource` / `NotebookOutputImage` 只能从使用侧反推（见 5.5），字段可选性是推断而非契约。
7. **`FileEditTool.validateInput` 的返回类型未标注**：它返回了 `behavior: 'ask'` 与 `meta` 等 `ValidationResult` 未声明的字段，靠推断 + `satisfies ToolDef` 通过。消费方只读 `result`/`message`/`errorCode`，所以这些字段当前是死数据；是否为将来「校验失败直接转成权限询问」预留，无 git/blame 无法判定。
8. **`isPartialView` 在 NotebookEdit 缺位**：Edit/Write 都拒绝 `isPartialView` 条目，NotebookEdit 只判「有无条目」。自动注入的记忆文件若被标 partial，理论上可直接 NotebookEdit，但对 `.ipynb` 几乎不会命中——这是实际无影响还是待补齐的对称性，无法判定。
9. **`validateInputForSettingsFileEdit` 的实现未展开**：Edit 对 settings 类文件额外调这个校验（[`FileEditTool.ts:345`](../../../claude-code-main/src/tools/FileEditTool/FileEditTool.ts#L345) 附近），它会把「模拟后的最终内容」交出去；其规则内容属 FLOW-04/FLOW-08 交叉区，本文未读。
10. **`attachments.ts`（3997 行）只取了文件转附件的片段**：即 `MAX_LINES_TO_READ` 截断、`isPartialView` 写入、`getChangedFiles` 三处；其余附件形态（`compact_file_reference`、`edited_image_file` 等）未系统覆盖，可能遗漏与本流程相关的读取路径。
