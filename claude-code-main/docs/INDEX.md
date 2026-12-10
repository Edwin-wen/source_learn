---
doc_id: INDEX
title: Claude Code 源码探索 · 总索引
owner: lead
status: done
source_root: /home/edwin/SourceCode/claude-code-main
source_rev: no-git
completed_at: 2026-12-07
---

# Claude Code 源码探索 · 总索引（INDEX.md）

> 源码：`/home/edwin/SourceCode/claude-code-main`（2026-03-31 通过 npm source map 泄露的 `src/`）
> 规模：**1902 个文件 / 512,685 行**，纯 TypeScript + TSX
> 编排：1 总控 + **12 个流程 Agent**，分 3 批并行（每批 4 个）
> 产出：**12 份流程文档 / 7,546 行正文 / 1,543 条锚点（100% 机械校验通过）**

---

## 一、先读这一节：这个仓库是什么，以及它缺了什么

### 1.1 它是什么

Claude Code 的 CLI 全部源码：一个终端 REPL 外壳 + 一个 agent 主循环 + 40 余个工具 +
30 余个服务 + **一套自研的终端渲染器**（基于 React 但不用 react-dom，自己实现了 reconciler、
布局、屏幕缓冲与差量刷新）。

### 1.2 它缺了什么（**读任何一份文档前必须知道**）

| 缺失 | 后果 | 详见 |
| --- | --- | --- |
| **188 个被引用的模块文件不存在**（33 纯类型 / **155 含值引用**） | 大量功能"调用点在、实现在别处"，无法读通 | [`_missing-modules.md`](_missing-modules.md) |
| **没有 `package.json` / `tsconfig.json` / `node_modules` / `dist`** | 依赖版本、构建配置、路径别名规则全部不可确认 | 各文档 `unverifiable` |
| **不是 git 仓库** | 演化史、提交意图、blame 全部不可得 | 各文档 `open_questions` |
| **0 个测试文件** | 无法用测试当行为证据 | — |
| **20+ 个 feature flag + 302 处动态 `import()`** | 本树是"全特性源码"，**代码存在 ≠ 运行时会走到** | 各文档正文标注 flag 名 |

> **最重要的一条**：`src/types/message.ts` 被 **182 个文件**引用却**不存在**。
> `Message` / `AssistantMessage` 这些全系统的核心类型没有定义处，所有文档里的相关结构
> 都是从使用侧反推的（标注 `inferred`）。

### 1.3 所以本项目的方法论是

因为**不可运行**，唯一的机械防线是**锚点校验**：
每份文档声明的每一条 `符号 @ 文件:行号`，都由
[`verify_anchors.py`](verify_anchors.py) 机械校验（读该行，检查符号是否出现在该行 ±1 行）。
**1,543 条全部通过，失败 0。** 报告见 [`_audit.md`](_audit.md)。

校验脚本自身也被返修过 6 轮（见 [`plan/03-run-log.md`](../plan/03-run-log.md) §2.5），
每次都是因为某个 Agent 的合法写法被误判、或某个错误写法被漏过。它现在能识别：
简写行号（`:150` 继承最近路径）、Mermaid 图（不算锚点）、说明列交叉引用（不算锚点）、
中文概括（判为不合格）、handoff 的 `from`/`to`（**曾是完全的盲区，补上后立刻抓出 5 条真实错误**）。

---

## 二、12 份流程文档

| # | 文档 | 主题 | 锚点 | 行数 | 一句话 |
| --- | --- | --- | ---: | ---: | --- |
| 01 | [进程启动与初始化](01-bootstrap.md) | 启动 | 80 | 578 | `cli.tsx` 快速路由 → `main.tsx` → Commander → 分支判定 → Ink 首帧 |
| 02 | [配置、认证与模型选择](02-config-auth.md) | 配置 | 142 | 734 | 五来源配置如何合并、API key 的 8 节点判定链、模型如何降级 |
| 03 | [Agent 主循环与会话持久化](03-agent-loop.md) | **内核** | 144 | 810 | `query()` 的 `while(true)`、工具结果回灌、transcript、压缩阶梯 |
| 04 | [权限系统](04-permissions.md) | 安全 | 95 | 602 | allow/deny/ask 的编号步骤流水线，bypass 到底绕过什么 |
| 05 | [Bash 工具与命令安全](05-bash-tool.md) | 安全 | 84 | 718 | 一条 shell 字符串的三层解析、双轨判定、24,717 行的必要性 |
| 06 | [文件工具族与读取缓存](06-file-tools.md) | 工具 | 83 | 664 | 五工具共享的路径/缓存/截断基础设施，"先 Read 才能 Edit" |
| 07 | [子 Agent 与多 Agent 编排](07-subagent-swarm.md) | 内核 | 75 | 592 | 子 Agent / fork / 团队三种形态的隔离与权限代批 |
| 08 | [斜杠命令与输入分流](08-commands.md) | 输入 | 186 | 840 | 输入在哪一行分成三路、命令表何时构建、101 个命令怎么归类 |
| 09 | [终端 UI：REPL 与自研 Ink](09-tui-repl.md) | **最大** | 137 | 722 | token → 屏幕的 7 层管线、自研 reconciler、位打包屏幕缓冲 |
| 10 | [扩展系统：插件/技能/hooks](10-extensions.md) | 扩展 | 102 | 767 | 三类扩展的共同契约、加载时机、信任边界 |
| 11 | [IDE 桥接与无头模式](11-bridge-headless.md) | 前端 | 92 | 504 | 四前端不是同一入口分出来的；bridge ≠ remote |
| 12 | [模型 API 出站链路与遥测](12-api-telemetry.md) | 出站 | 323 | 1,016 | 请求组装、prompt caching、两层重试、成本与遥测 |
| | **合计** | | **1,543** | **7,546** | |

---

## 三、流程之间的衔接（handoff 图）

```mermaid
flowchart LR
  subgraph BOOT["启动"]
    F01["FLOW-01 启动初始化"]
  end
  subgraph CORE["内核"]
    F03["FLOW-03 主循环"]
    F07["FLOW-07 子Agent"]
    F04["FLOW-04 权限"]
  end
  subgraph IO["前端与输入"]
    F09["FLOW-09 TUI"]
    F08["FLOW-08 命令分流"]
    F11["FLOW-11 桥接/无头"]
  end
  subgraph TOOLS["工具"]
    F05["FLOW-05 Bash"]
    F06["FLOW-06 文件"]
  end
  subgraph SUPPORT["支撑"]
    F02["FLOW-02 配置认证"]
    F10["FLOW-10 扩展"]
    F12["FLOW-12 API/遥测"]
  end

  F01 --> F02
  F01 --> F03
  F01 --> F09
  F01 --> F11
  F09 --> F03
  F09 --> F08
  F08 --> F10
  F03 --> F12
  F12 --> F03
  F03 --> F04
  F04 --> F05
  F05 --> F04
  F04 --> F06
  F03 --> F06
  F03 --> F07
  F04 --> F07
  F07 --> F03
  F10 --> F07
  F03 --> F11
```

**24 个 anchor_id 的完整定义（含两端实测行号）在**
[`plan/01-contract.md`](../plan/01-contract.md) §二 与 [`plan/00-execution-plan.md`](../plan/00-execution-plan.md) §四。

---

## 四、按场景的阅读路径

### 「我想懂一次对话是怎么跑起来的」
```
FLOW-01 启动（3 节：分支判定）
  → FLOW-03 主循环（核心：3.1 入口 / 3.4 工具回灌 / 3.10 持久化）
    → FLOW-04 权限（工具执行前的裁决）
      → FLOW-12 API（请求怎么发出去）
```

### 「我想加一个新工具」
```
FLOW-06 文件工具族（3.1-3.3：Tool 定义 + 共享基础设施）
  → FLOW-04 权限（checkPermissions 与规则）
    → FLOW-07 工具编排（runTools / StreamingToolExecutor）
      → FLOW-10 扩展（如果要做成插件）
```

### 「我想懂 Bash 工具为什么这么大」
```
FLOW-05（3.2 三层解析 / 3.5 双轨判定 / 3.9 示例剖析）
  ← FLOW-04（权限流水线里 Bash 的专属部分）
```

### 「我想懂多 Agent」
```
FLOW-07（6.1 三形态对比 / 6.2 权限代批双通道）
  ← FLOW-03（子 Agent 复用同一个 query()）
  ← FLOW-04（三段顺序回退的权限 handler）
```

### 「我想懂那个终端 UI 怎么画的」
```
FLOW-09（3.x 渲染管线 7 层 / 屏幕缓冲 / 虚拟化）
  → FLOW-08（输入提交后的分流）
```

### 「我想改配置 / 换模型 / 接第三方 API」
```
FLOW-02（3.2 五来源合并 / 3.5 API key 判定链 / 3.8 模型解析）
  → FLOW-12（3.x provider 分支、重试、限流）
```

### 「我想接 IDE / 做无头集成」
```
FLOW-11（3.x 四前端对比 / bridge vs remote）
  ← FLOW-03（QueryEngine.submitMessage 是对外接口）
```

---

## 五、本次探索中「推翻既有认知」的发现

这些是 12 个 Agent 在实测中纠正的、与直觉或与规划期假设相反的结论：

| # | 常见认知 | 实测结论 | 出处 |
| --- | --- | --- | --- |
| 1 | 入口是 `main.tsx` | 真入口是 [`src/entrypoints/cli.tsx:302`](../../../claude-code-main/src/entrypoints/cli.tsx#L302) 的 `void main()`；`main.tsx` 是被动态 import 的第二跳 | [01](01-bootstrap.md) |
| 2 | IDE 桥接是启动分支之一 | 全树无以 IDE 为条件的启动判定；`--ide` 只是透传布尔；桥接是 [`cli.tsx:112`](../../../claude-code-main/src/entrypoints/cli.tsx#L112) 的独立快速路径，**不经过 main.tsx** | [01](01-bootstrap.md) / [11](11-bridge-headless.md) |
| 3 | `SETTING_SOURCES` 的书写顺序 = 覆盖优先级 | 实际顺序来自 `getEnabledSettingSources()` 的 Set 构造，**flagSettings 恒在末尾即最高** | [02](02-config-auth.md) |
| 4 | `bypassPermissions` 完全绕过权限 | 只跳过 2a 及其之后；`1a/1d/1e/1f/1g` 全部照常否决，**`.git/`、`.claude/`、`.vscode/` 免疫 bypass** | [04](04-permissions.md) |
| 5 | `MAX_LINES_TO_READ=2000` 是读取硬上限 | 只用于文案与附件截断；真正限制是 256KB / 25000 token | [06](06-file-tools.md) |
| 6 | 「先 Read 才能 Edit」是权限规则 | 在 `validateInput` 里，**早于** `checkPermissions`，所以不弹权限框 | [06](06-file-tools.md) |
| 7 | `/xxx` 每次输入都去查命令表 | 命令表在**启动期**构建并 memoize；提交时只做字符串匹配 | [08](08-commands.md) |
| 8 | 输入有 `#` 记忆模式 | **本树不存在**（规划期假设错误，已更正）。`@` 文件引用也不是独立分流 | [08](08-commands.md) |
| 9 | 子 Agent 有嵌套深度限制 | 没有深度计数器；限制来自**工具集裁剪**（外部构建无嵌套） | [07](07-subagent-swarm.md) |
| 10 | bridge 与 remote 是同一套 | 零互相 import，**连传输层都不共用**；bridge=本机当 worker，remote=本机当 viewer | [11](11-bridge-headless.md) |
| 11 | Bash 安全判定是单轨 | AST 与 legacy **双轨**；`CLAUDE_CODE_DISABLE_COMMAND_INJECTION_CHECK` 一个开关短路 4 处 | [05](05-bash-tool.md) |
| 12 | 自研 Ink 是社区 ink 的分支 | 位打包 `Int32Array` 屏幕缓冲 + damage 矩形 + blit，**不是字符串行数组**；自带 DOM/事件/焦点/命中测试 | [09](09-tui-repl.md) |

---

## 六、文档规范

每份文档都遵循同一套格式（契约见 [`plan/01-contract.md`](../plan/01-contract.md) §三）：

```yaml
---
doc_id: FLOW-0X
title: ...
owner: flow-xxx
status: done
confidence: high
source_root: /home/edwin/SourceCode/claude-code-main
source_rev: no-git
scope_in / scope_out
entry_anchor / exit_anchor
handoff（只用契约白名单的 anchor_id）
unverifiable / open_questions
---
```

正文 7 节固定：**一句话总览 / 时序图 / 分阶段正文 / 锚点表 / 数据结构 / 流程衔接 / open_questions**。
分阶段正文里每个阶段都是四段式：**做什么 / 关键锚点 / 为什么这么设计 / 常见误解**。

---

## 七、文件清单

```
source_learn/claude-code-main/
├── plan/
│   ├── 00-execution-plan.md    摸底 + 12 流程划分 + 24 anchor + 契约 + 验收标准
│   ├── 01-contract.md          流程边界 + 全树事实 + 陷阱清单 + 7 轮修订记录
│   ├── 02-agent-prompts.md     §0 通用前缀 + 12 条自包含提示词
│   └── 03-run-log.md           批次、每 Agent 偏差、契约修订、脚本加固史
└── docs/
    ├── INDEX.md                ← 本文件
    ├── _audit.md               锚点校验报告（脚本生成）
    ├── _missing-modules.md     188 个缺失模块清单（v3 口径）
    ├── verify_anchors.py       零依赖校验脚本
    └── 01..12-*.md             12 份流程文档
```

---

## 八、怎么自己复现校验

```bash
cd /home/edwin/SourceCode/source_learn/claude-code-main/docs
python3 verify_anchors.py                  # 全部文档汇总
python3 verify_anchors.py 03-agent-loop.md --verbose   # 单份文档，列出失败项
python3 verify_anchors.py --write-audit    # 重新生成 _audit.md
```

脚本零依赖，只用标准库；源码根可用 `CLAUDE_CODE_ROOT` 环境变量覆盖。
返回码 0 = 全部通过，1 = 有失败。
