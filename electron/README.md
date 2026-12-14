# source_learn/electron

Electron 源码探索工作区。源码根 `/home/edwin/SourceCode/electron`
（`main` 分支 / commit `ef0697109f` / Chromium `161.0.8214.0` / Node `v26.15.0`）。

规则来自 [../prompt.md](../prompt.md)：每个源码仓库在 `source_learn/` 下建同名子目录，
`plan/` 放计划与提示词，`docs/` 放探索结果；源码位置一律写成 VSCode 可点击锚点
`[文件名:行号](../../../electron/相对路径#L行号)`。

## 当前状态

| 批次 | 内容 | 状态 |
| --- | --- | --- |
| 批次 0 | `plan/plan.md`（切分方案与格式契约）+ `docs/00-overview.md`（架构总览） | ✅ 完成 |
| 批次 1 | FLOW-01 启动 / FLOW-02 绑定 / FLOW-06 IPC / FLOW-08 构建 | ✅ 完成 |
| 批次 2 | FLOW-03 app+session / FLOW-04 窗口 / FLOW-05 webContents / FLOW-07 渲染进程 | ✅ 完成 |

**9 份文档全部交付，共 8,833 行 / 797 KB，1,065 个语义锚点 + 2,741 个结构链接，两个校验脚本均 0 失败。**

## 目录

```
plan/
├── plan.md                 切分方案、8 条主线边界、anchor_id 契约、文档格式约定
├── prompts/                8 份子 Agent 提示词（01~08，与 docs/ 一一对应）
├── verify_anchors.py       锚点校验（语义 + 结构两类）→ plan/_audit.md
├── verify_structure.py     结构 + handoff 双向闭合校验 → plan/_structure.md
├── _audit.md               校验报告（机械生成）
└── _structure.md           校验报告（机械生成）

docs/
├── INDEX.md                索引：文档清单 + 按问题索引 + 各文档「一句话要害」
├── 00-overview.md          架构总览（路由文档，豁免 7 节模板）
└── 01~08                   8 份流程文档，均满足 7 节模板
```

## 校验

```bash
cd /home/edwin/SourceCode/source_learn/electron

# 锚点：语义（锚点表逐条读第 N 行核对符号）+ 结构（所有链接的文件/行号/文件名）
python3 plan/verify_anchors.py
python3 plan/verify_anchors.py --doc 00     # 只校验某一份

# 结构：front-matter 字段、7 节模板、mermaid、锚点表规模、handoff 双向闭合
python3 plan/verify_structure.py
```

当前结果：语义 **1065/1065**，结构 **2741/2741**，结构校验问题 **0**（23 条 handoff 全部双向闭合）。
两个脚本都零 LLM 成本，纯正则 + 文件读，可直接进 CI。

## 约定

- **只读**：所有子 Agent 不得修改 `/home/edwin/SourceCode/electron`。
- **禁用 `npx`**（仓库 `CLAUDE.md` 硬规则）：用 `node script/xxx.js` 或
  `node_modules/.bin/<tool>` 直呼。
- 拿不到的信息在文档里如实标注，不要编造行号 —— `verify_anchors.py` 就是拦这个的。
