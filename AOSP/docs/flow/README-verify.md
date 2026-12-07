# 文档校验工具

本目录（`docs/flow/`）下的所有文档都经过两道**机械校验**，不依赖人工检查。
两个脚本都可以随时重跑，用来验证改动没有引入错误。

---

## 零、为什么文档里有图片

GitHub 手机版**不渲染 mermaid 代码块**，只看得到一堆裸代码。所以每张图都
渲染成了 PNG，插在文档里，源码折叠在 `<details>` 里：

````markdown
![xxx 流程图 1](./images/xxx-fig1.png)

<details>
<summary>mermaid 源码（点击展开，手机端可不看）</summary>
```mermaid
sequenceDiagram
    A->>B: 示例
```
</details>
````

这样：
- **手机/网页**：直接看图片，可双指缩放
- **要改图**：展开 details 改源码，重新跑渲染脚本

### 渲染图片

```bash
cd docs/flow
npm install                      # 首次，装 mermaid + puppeteer-core
node render_mermaid.mjs --all    # 渲染所有文档的图
node render_mermaid.mjs 05       # 只渲染指定文档
```

输出到 `docs/flow/images/<文档名>-fig<N>.png`。

**依赖本地 Chrome**（脚本会找 `/usr/bin/google-chrome`），
没有的话用 `CHROME_PATH=/path/to/chrome node render_mermaid.mjs --all` 指定。

> 注意：`graph LR`（横向）在多节点时会被拉得极宽，手机上看不清。
> 节点多时改用 `graph TD`（纵向）。

### 重新插入图片

```bash
python3 insert_images.py --dry-run   # 先看会影响哪些文件
python3 insert_images.py             # 实际写入（自动备份 .bak）
```

---

## 一、两个校验脚本

| 脚本 | 校验什么 | 依赖 | 耗时 |
| --- | --- | --- | --- |
| `verify_anchors.py` | 每条 `file:line` 锚点是否真实存在 | Python 3（无第三方库） | <1s |
| `verify_mermaid.mjs` | 每张 mermaid 图语法是否可渲染 | Node 18+、mermaid、jsdom | ~5s |

**它们解决的问题不同**，都不能省：

- `verify_anchors.py` 防**编造行号**（说某符号在 `file:line`，实际不在）
- `verify_mermaid.mjs` 防**画不出来的图**（语法错误，GitHub/IDE 里渲染失败）

---

## 二、锚点校验（Python，零依赖）

```bash
# 在 AOSP 源码树内运行（自动定位源码根）
python3 docs/flow/verify_anchors.py

# 显式指定 AOSP 源码根
python3 docs/flow/verify_anchors.py /path/to/aosp
AOSP_ROOT=/path/to/aosp python3 docs/flow/verify_anchors.py
```

**工作原理**：读每个 `文件:行号` 指向的那一行，检查是否包含声明的符号名。

```
锚点：ProcessList.startProcessLocked @ frameworks/.../ProcessList.java:3021
                    ↓
读 ProcessList.java 第 3021 行 → "final ProcessRecord startProcessLocked(String processName,"
                    ↓
包含 startProcessLocked → ✓ 通过
```

**结果写入** `_audit.md`（同时入库，便于直接查看，不必先跑脚本）。

### 内核源码锚点

内核源码不在 AOSP 树内，是独立仓库。脚本会自动在 AOSP 根的兄弟目录找：

```bash
# 默认查找顺序
$AOSP_ROOT/../kernel-4.19/
$AOSP_ROOT/../kernel/
```

或显式指定：

```bash
KERNEL_ROOT=/path/to/kernel-4.19 python3 docs/flow/verify_anchors.py
```

**路径约定**（区分内核源码与 AOSP 自带的 kernel 目录）：

| 锚点路径 | 解析到 |
| --- | --- |
| `kernel/drivers/android/binder.c` | **内核源码树** |
| `kernel/prebuilts/4.19/arm64/System.map` | AOSP 树内（预编译产物） |
| `kernel/configs/`、`kernel/tests/` | AOSP 树内 |

---

## 三、mermaid 校验（Node）

### 首次安装

```bash
cd docs/flow
npm install
```

### 运行

```bash
# 检查全部文档
node docs/flow/verify_mermaid.mjs

# 只检查文件名含 05 / 10 的
node docs/flow/verify_mermaid.mjs 05 10

# JSON 输出（给 CI 用）
node docs/flow/verify_mermaid.mjs --json

# 通过 npm script
cd docs/flow && npm run verify
```

**退出码**：`0` 全通过 / `1` 有语法错误 / `2` 环境问题（依赖缺失）

### 为什么需要真实的解析器

mermaid 的语法陷阱靠肉眼看代码块配对**发现不了**。已遇到的真实案例：

**案例 1：stateDiagram 标签里的半角冒号**

```
stateDiagram-v2
    IN_USE --> FREE: releaseFrontend:1386      ← ✗ 解析中断
```

冒号在状态图里是「状态 → 标签」的分隔符，标签里再出现冒号就会截断。
改用全角冒号即可：

```
    IN_USE --> FREE: releaseFrontend：1386     ← ✓
```

这个错误最初被漏掉，直到引入真实解析器才发现——两张 stateDiagram 都受影响。

**案例 2：Node 环境缺少 DOM 导致的误报**

不用 jsdom 直接跑会报：

```
DOMPurify.addHook is not a function
```

这**不是语法问题**，而是 Node 里没有 DOM。本脚本已经用 jsdom 处理了，
所以报出的失败都是真实语法错误。

---

## 四、批量校验（推荐在提交前跑）

```bash
cd /path/to/AOSP_Learn

# 锚点（需要 AOSP 源码树）
python3 docs/flow/verify_anchors.py

# 图（需要 npm install）
node docs/flow/verify_mermaid.mjs

# 两个都过再提交
```

自己加一条 alias 或 git hook 也可以，例如 `.git/hooks/pre-commit`：

```bash
#!/bin/sh
cd "$(git rev-parse --show-toplevel)"
node docs/flow/verify_mermaid.mjs || exit 1
[ -d /path/to/aosp ] && python3 docs/flow/verify_anchors.py || true
```

---

## 五、当前状态

| 项 | 数值 |
| --- | ---: |
| 文档数 | 19 |
| 锚点总数 | **1206**（全部通过） |
| mermaid 图总数 | **28**（全部通过） |

---

## 六、两个脚本的局限（必须知道）

**锚点校验只验证「该行确实有这个名字」**，不验证：
- 文档对该代码的**解读是否正确**
- 这个符号是否是**最合适的锚点**（可能选了个不相关的同名函数）

**mermaid 校验只验证「语法可解析」**，不验证：
- 图的**逻辑是否正确**（箭头方向、参与者关系）
- 渲染**布局是否合理**（可能元素重叠、连线交叉）

也就是说：**两个脚本保证「没有低级错误」，不保证「内容正确」**。
内容的正确性依赖撰写时的源码核对（见各文档的 `open_questions` 字段，
那里诚实记录了「本树查不到」的部分）。
