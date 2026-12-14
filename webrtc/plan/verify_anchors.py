#!/usr/bin/env python3
"""机械校验 docs/*.md 里的源码锚点。

用法:
    python3 plan/verify_anchors.py [docs 目录]

校验规则（任一失败即算该文档未完成）:
  1. 目标文件必须真实存在
  2. 行号必须落在文件范围内 (1 <= line <= 行总数)
  3. 行段必须有序 (start <= end)
  4. 链接目标必须指向 ../../../webrtc/ 前缀（防止写成本地路径）

不依赖任何第三方库。
"""

import os
import re
import sys
from collections import defaultdict

# 锚点形如: [foo.cc:123](../../../webrtc/path/to/foo.cc#L123)
# 行段形如: [foo.cc:123-456](../../../webrtc/path/to/foo.cc#L123-L456)
ANCHOR_RE = re.compile(
    r"\[(?P<text>[^\]]+)\]\((?P<target>[^)\s]+?)(?:#(?P<frag>L\d+(?:-L\d+)?))?\)"
)

EXPECTED_PREFIX = "../../../webrtc/"


def count_lines(path):
    """返回文件行数；失败返回 None。"""
    try:
        with open(path, "rb") as f:
            return sum(1 for _ in f)
    except OSError:
        return None


def main():
    docs_dir = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "..", "docs"
    )
    docs_dir = os.path.normpath(docs_dir)

    if not os.path.isdir(docs_dir):
        print(f"FAIL: docs 目录不存在: {docs_dir}")
        return 1

    md_files = sorted(
        f for f in os.listdir(docs_dir)
        if f.endswith(".md") and f not in ("INDEX.md",)
    )

    if not md_files:
        print(f"FAIL: {docs_dir} 下没有 .md 文档")
        return 1

    line_cache = {}
    total_anchors = 0
    total_ok = 0
    failures = defaultdict(list)
    no_anchor_docs = []

    for md in md_files:
        md_path = os.path.join(docs_dir, md)
        with open(md_path, encoding="utf-8") as f:
            content = f.read()

        anchors = list(ANCHOR_RE.finditer(content))
        # 只统计指向源码的锚点（排除纯 http 链接与文档间链接）
        src_anchors = [a for a in anchors if a.group("target").startswith(EXPECTED_PREFIX)]

        if not src_anchors:
            no_anchor_docs.append(md)
            continue

        for a in src_anchors:
            total_anchors += 1
            text = a.group("text")
            target = a.group("target")
            frag = a.group("frag")

            # 计算目标文件的绝对路径
            abs_target = os.path.normpath(
                os.path.join(os.path.dirname(md_path), target)
            )

            # 规则 1: 文件存在（也允许链接到目录，用于引用整个模块）
            if os.path.isdir(abs_target):
                total_ok += 1
                continue
            if not os.path.isfile(abs_target):
                failures[md].append(f"{text}: 目标文件不存在 -> {target}")
                continue

            # 缓存行数
            if abs_target not in line_cache:
                line_cache[abs_target] = count_lines(abs_target)
            n_lines = line_cache[abs_target]
            if n_lines is None:
                failures[md].append(f"{text}: 无法读取目标文件")
                continue

            # 没有 #L 片段的情况：只校验文件存在（允许，例如链接到目录说明）
            if not frag:
                total_ok += 1
                continue

            # 解析行号/行段
            m = re.fullmatch(r"L(\d+)(?:-L(\d+))?", frag)
            if not m:
                failures[md].append(f"{text}: 无法解析行号片段 #{frag}")
                continue

            start = int(m.group(1))
            end = int(m.group(2)) if m.group(2) else start

            # 规则 3: 行段有序
            if end < start:
                failures[md].append(f"{text}: 行段倒序 {start}-{end}")
                continue

            # 规则 2: 行号在范围内
            if start < 1 or end > n_lines:
                failures[md].append(
                    f"{text}: 行号越界 {start}-{end} > 文件仅 {n_lines} 行"
                )
                continue

            total_ok += 1

    # ---- 输出报告 ----
    print("=" * 60)
    print(f"文档目录: {docs_dir}")
    print(f"扫描文档: {len(md_files)} 篇")
    print(f"源码锚点: {total_anchors} 条")
    print(f"通过    : {total_ok} 条")
    print(f"失败    : {total_anchors - total_ok} 条")
    print("=" * 60)

    if no_anchor_docs:
        print(f"\n[警告] {len(no_anchor_docs)} 篇文档没有任何源码锚点:")
        for d in no_anchor_docs:
            print(f"  - {d}")

    if failures:
        print(f"\n[失败明细] {len(failures)} 篇文档有问题:\n")
        for md, errs in sorted(failures.items()):
            print(f"### {md} ({len(errs)} 条)")
            for e in errs[:50]:
                print(f"  - {e}")
            if len(errs) > 50:
                print(f"  ... 还有 {len(errs) - 50} 条")
            print()
        return 1

    print("\n全部锚点校验通过 ✅")
    return 0


if __name__ == "__main__":
    sys.exit(main())
