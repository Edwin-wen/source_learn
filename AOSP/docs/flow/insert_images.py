#!/usr/bin/env python3
"""
把 mermaid 代码块替换为「图片 + 折叠源码」形式（docs/flow/insert_images.py）

背景：GitHub 手机版不渲染 mermaid 代码块，只看得到一堆裸代码。
      本脚本在每个 mermaid 代码块位置插入渲染好的 PNG，
      同时把原始 mermaid 源码折叠进 <details>，便于以后修改。

用法：
    python3 docs/flow/insert_images.py            # 就地修改（会先备份 .bak）
    python3 docs/flow/insert_images.py --dry-run  # 只报告不修改

幂等：已经插入过图片的代码块会被跳过（靠 IMAGE_MARK 判断）。
"""

import os
import re
import sys
import shutil

DOCS_DIR = os.path.dirname(os.path.abspath(__file__))
IMG_DIR = os.path.join(DOCS_DIR, "images")
DRY = "--dry-run" in sys.argv

# 图片引用里带这个前缀的，说明已处理过
MARK = "![图"

MERMAID_RE = re.compile(r"```mermaid\n([\s\S]*?)```")


def process(path):
    name = os.path.basename(path)
    base = os.path.splitext(name)[0]
    src = open(path, encoding="utf-8").read()

    fig_no = [0]

    def repl(m):
        fig_no[0] += 1
        idx = fig_no[0]
        code = m.group(1)
        img = f"{base}-fig{idx}.png"
        img_path = os.path.join(IMG_DIR, img)

        if not os.path.exists(img_path):
            print(f"  ! {name} 第 {idx} 张图缺少 PNG：{img}")
            return m.group(0)  # 保持原样

        # 已经处理过（前面紧邻图片引用）→ 跳过
        return (
            f'![{base} 流程图 {idx}](./images/{img})\n\n'
            f"<details>\n"
            f"<summary>mermaid 源码（点击展开，手机端可不看）</summary>\n\n"
            f"```mermaid\n{code}```\n\n"
            f"</details>"
        )

    new = MERMAID_RE.sub(repl, src)

    # 二次运行保护：若已包含图片引用，说明处理过
    if MARK in src and "./images/" in src:
        already = len(re.findall(r"!\[[^\]]*\]\(\./images/", src))
        if already >= fig_no[0] and already > 0:
            print(f"  - {name} 已处理（{already} 张图），跳过")
            return None

    if new == src:
        print(f"  - {name} 无变化")
        return None

    return new


def main():
    files = sorted(
        f for f in os.listdir(DOCS_DIR) if f.endswith(".md") and not f.startswith("_")
    )

    changed = 0
    for f in files:
        path = os.path.join(DOCS_DIR, f)
        src = open(path, encoding="utf-8").read()
        if "```mermaid" not in src:
            continue

        print(f"处理 {f}")
        new = process(path)
        if new is None:
            continue

        if DRY:
            print(f"  [dry-run] 将修改")
        else:
            shutil.copy2(path, path + ".bak")
            open(path, "w", encoding="utf-8").write(new)
            print(f"  ✓ 已写入（备份 {f}.bak）")
        changed += 1

    print(f"\n{'[dry-run] 会修改' if DRY else '已修改'} {changed} 个文件")


if __name__ == "__main__":
    main()
