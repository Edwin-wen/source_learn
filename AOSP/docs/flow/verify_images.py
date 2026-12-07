#!/usr/bin/env python3
"""
图片引用检查（docs/flow/verify_images.py）

检查每份文档里 `![...](./images/xxx.png)` 引用的图片是否真实存在，
以及是否每张 mermaid 图都配了图片、<details> 标签是否配对。

会跳过围栏代码块（``` / ````）内的内容——文档里的格式示例不算真引用。

用法：
    python3 docs/flow/verify_images.py
    python3 docs/flow/verify_images.py --json

退出码：0 全部正常 / 1 有问题
"""

import os
import re
import sys
import json

DOCS_DIR = os.path.dirname(os.path.abspath(__file__))
IMG_DIR = os.path.join(DOCS_DIR, "images")
JSON_MODE = "--json" in sys.argv

# 匹配围栏代码块（含四反引号），整体跳过
FENCE_RE = re.compile(r"^(`{3,4})[^\n]*\n[\s\S]*?^\1\s*$", re.MULTILINE)
IMG_REF_RE = re.compile(r"!\[[^\]]*\]\(\./images/([^)]+)\)")


INLINE_CODE_RE = re.compile(r"`[^`\n]+`")


def strip_code_blocks(text):
    """把围栏代码块和行内代码替换成等长空行/空串，避免格式示例被当成真内容。"""
    def blank(m):
        seg = m.group(0)
        n = seg.count("\n")
        return "\n" * n

    text = FENCE_RE.sub(blank, text)
    # 行内代码（如 `<details>` 这样的说明文字）不算真实标签
    text = INLINE_CODE_RE.sub("", text)
    return text


def main():
    if not os.path.isdir(IMG_DIR):
        print(f"图片目录不存在：{IMG_DIR}")
        return 1

    docs = sorted(
        f for f in os.listdir(DOCS_DIR) if f.endswith(".md") and not f.startswith("_")
    )

    total_refs = 0
    missing = []
    mismatched = []
    rows = []

    for name in docs:
        raw = open(os.path.join(DOCS_DIR, name), encoding="utf-8").read()
        body = strip_code_blocks(raw)

        refs = IMG_REF_RE.findall(body)
        total_refs += len(refs)

        # 缺失的图片文件
        for ref in refs:
            if not os.path.exists(os.path.join(IMG_DIR, ref)):
                missing.append((name, ref))

        # mermaid 块数量（原文里数，因为它们现在在 details 内、仍是被围栏包着的）
        mermaid_n = len(re.findall(r"```mermaid\n", raw))

        # details 配对
        open_d = body.count("<details>")
        close_d = body.count("</details>")

        if mermaid_n or refs:
            rows.append(
                {
                    "file": name,
                    "images": len(refs),
                    "mermaid": mermaid_n,
                    "details": f"{open_d}/{close_d}",
                }
            )

        if refs and mermaid_n and len(refs) != mermaid_n:
            mismatched.append((name, len(refs), mermaid_n))
        if open_d != close_d:
            mismatched.append((name, f"details 不配对 {open_d}/{close_d}", ""))

    if JSON_MODE:
        print(
            json.dumps(
                {
                    "total_refs": total_refs,
                    "files": rows,
                    "missing": missing,
                    "mismatched": mismatched,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        print("=" * 68)
        print("图片引用检查")
        print("=" * 68)
        print(f"{'文档':<34}{'图片':>6}{'mermaid':>9}{'details':>10}")
        print("-" * 68)
        for r in rows:
            flag = ""
            if r["images"] and r["mermaid"] and r["images"] != r["mermaid"]:
                flag = " ✗"
            print(
                f"{r['file']:<34}{r['images']:>6}{r['mermaid']:>9}{r['details']:>10}{flag}"
            )
        print("-" * 68)
        print(f"图片引用合计：{total_refs}")

        if missing:
            print(f"\n✗ 缺失 {len(missing)} 个图片文件：")
            for n, r in missing:
                print(f"    {n} -> images/{r}")

        if mismatched:
            print(f"\n✗ {len(mismatched)} 处不一致：")
            for item in mismatched:
                print(f"    {item}")

        if not missing and not mismatched:
            print("\n✓ 全部正常：图片齐全、图数匹配、details 配对")

    bad = len(missing) + len(mismatched)
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
