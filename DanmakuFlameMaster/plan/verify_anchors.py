#!/usr/bin/env python3
"""机械校验 docs/*.md 里的 DanmakuFlameMaster 源码锚点。

用法:
    python3 plan/verify_anchors.py

校验规则（任一失败即算该文档未完成）:
  1. 目标文件必须真实存在
  2. 行号必须落在文件范围内 (1 <= line <= 行总数)
  3. 行段必须有序 (start <= end)
  4. 链接目标必须是 ../../../DanmakuFlameMaster/ 前缀

不依赖任何第三方库。
"""

import os
import re
import sys
from collections import defaultdict

ANCHOR_RE = re.compile(
    r"\[(?P<text>[^\]]+)\]\((?P<target>[^)\s]+?)(?:#(?P<frag>L\d+(?:-L\d+)?))?\)"
)
EXPECTED_PREFIX = "../../../DanmakuFlameMaster/"


def count_lines(path):
    try:
        with open(path, "rb") as f:
            return sum(1 for _ in f)
    except OSError:
        return None


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    docs_dir = os.path.normpath(os.path.join(here, "..", "docs"))
    if len(sys.argv) > 1:
        docs_dir = os.path.abspath(sys.argv[1])

    if not os.path.isdir(docs_dir):
        print(f"FAIL: docs 目录不存在: {docs_dir}")
        return 1

    md_files = sorted(f for f in os.listdir(docs_dir) if f.endswith(".md"))
    if not md_files:
        print(f"FAIL: {docs_dir} 下没有 .md 文档")
        return 1

    line_cache = {}
    per_doc = {}
    total_anchors = 0
    total_ok = 0
    failures = defaultdict(list)

    for md in md_files:
        md_path = os.path.join(docs_dir, md)
        content = open(md_path, encoding="utf-8").read()
        anchors = [
            a for a in ANCHOR_RE.finditer(content)
            if a.group("target").startswith(EXPECTED_PREFIX)
        ]
        ok = 0
        for a in anchors:
            total_anchors += 1
            text = a.group("text")
            target = a.group("target")
            frag = a.group("frag")
            abs_target = os.path.normpath(
                os.path.join(os.path.dirname(md_path), target)
            )
            if not os.path.isfile(abs_target):
                failures[md].append(f"{text}: 目标文件不存在 -> {target}")
                continue
            if abs_target not in line_cache:
                line_cache[abs_target] = count_lines(abs_target)
            n_lines = line_cache[abs_target]
            if n_lines is None:
                failures[md].append(f"{text}: 无法读取目标文件")
                continue
            if not frag:
                ok += 1
                continue
            m = re.fullmatch(r"L(\d+)(?:-L(\d+))?", frag)
            if not m:
                failures[md].append(f"{text}: 无法解析行号片段 #{frag}")
                continue
            start = int(m.group(1))
            end = int(m.group(2)) if m.group(2) else start
            if end < start:
                failures[md].append(f"{text}: 行段倒序 {start}-{end}")
                continue
            if start < 1 or end > n_lines:
                failures[md].append(
                    f"{text}: 行号越界 {start}-{end} > 文件仅 {n_lines} 行"
                )
                continue
            ok += 1
        per_doc[md] = (len(anchors), ok)
        total_ok += ok

    print("=" * 60)
    print(f"文档目录: {docs_dir}")
    print(f"扫描文档: {len(md_files)} 篇")
    print(f"源码锚点: {total_anchors} 条")
    print(f"通过    : {total_ok} 条")
    print(f"失败    : {total_anchors - total_ok} 条")
    print("=" * 60)
    for md, (n, ok) in per_doc.items():
        print(f"  {md:48s} {ok:3d}/{n:3d}")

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
