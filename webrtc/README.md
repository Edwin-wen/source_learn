# WebRTC 源码探索

`/home/edwin/SourceCode/webrtc`（WebRTC `main` @ `66bfea4895`，2026-12-14）的源码链路分析文档。

- **从这里开始**：[docs/00-overview.md](docs/00-overview.md) —— 含「必须先纠正的 5 个前提」
- **文档索引**：[docs/INDEX.md](docs/INDEX.md) —— 按问题查找
- **探索计划**：[plan/plan.md](plan/plan.md) —— 切分原则、Agent 编制、契约定义
- **Agent 提示词**：[plan/prompts/agents.md](plan/prompts/agents.md)
- **锚点校验**：`python3 plan/verify_anchors.py`

## 规模

| 项 | 值 |
| --- | ---: |
| 文档 | 14 篇（1 总览 + 13 主题）+ 1 索引 |
| 正文 | 6,746 行 |
| 源码锚点 | 2,789 条，**全部机械校验通过** |

## 校验

```bash
python3 plan/verify_anchors.py
# 扫描文档: 14 篇 / 源码锚点: 2789 条 / 通过: 2789 / 失败: 0
```

所有源码位置写成 `[文件名:行号](../../../webrtc/相对路径#L行号)`，VSCode 中 Ctrl/Cmd+点击可跳转。
