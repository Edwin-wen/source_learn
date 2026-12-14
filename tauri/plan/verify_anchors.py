#!/usr/bin/env python3
"""
机械校验 source_learn/tauri/docs/*.md 里的源码锚点。

规则（来自 source_learn/prompt.md 第 3 条）：
  锚点格式 [文件名:行号](../../../tauri/相对路径#L行号)
  行段格式 [文件名:32-45](../../../tauri/相对路径#L32-L45)

校验项：
  1. 链接目标文件存在
  2. 链接里的 #L 行号 <= 目标文件总行数
  3. 行段起点 <= 终点
  4. 显示文字里的行号与链接里的行号一致（防止手改漏改）

用法：python3 verify_anchors.py [--verbose]
退出码：0 全部通过；1 有失败。
"""

import re
import sys
from pathlib import Path

DOCS = Path(__file__).resolve().parent.parent / "docs"
LINK_RE = re.compile(
    # 显示文字允许被反引号包裹（INDEX 里写成 [`file.ts:12`](...)），校验时忽略外层反引号
    r"\[`?(?P<text>[^\]]*?):(?P<line>\d+)(?:-(?P<end>\d+))?`?\]"
    r"\((?P<target>[^)]*?)(?:#L(?P<l1>\d+)(?:-L(?P<l2>\d+))?)\)"
)

_line_cache: dict[Path, int] = {}


def file_lines(p: Path) -> int:
    if p not in _line_cache:
        try:
            with p.open("rb") as f:
                _line_cache[p] = sum(1 for _ in f)
        except OSError:
            _line_cache[p] = 0
    return _line_cache[p]


def main() -> int:
    verbose = "--verbose" in sys.argv
    if not DOCS.is_dir():
        print(f"没有找到 docs 目录: {DOCS}")
        return 1

    docs = sorted(DOCS.glob("*.md"))
    if not docs:
        print("docs 目录下没有 markdown")
        return 1

    total = ok = 0
    failures: list[str] = []
    per_doc: list[tuple[str, int, int]] = []

    for doc in docs:
        text = doc.read_text(encoding="utf-8")
        n_total = n_ok = 0
        for m in LINK_RE.finditer(text):
            n_total += 1
            total += 1
            text_line, target = m.group("text"), m.group("target")
            l1 = int(m.group("l1"))
            l2 = int(m.group("l2")) if m.group("l2") else None
            shown = int(m.group("line"))
            shown_end = int(m.group("end")) if m.group("end") else None

            problems = []
            # 4. 显示行号 vs 链接行号
            if shown != l1:
                problems.append(f"显示行号 {shown} != 链接行号 {l1}")
            if shown_end is not None and l2 is not None and shown_end != l2:
                problems.append(f"显示行段尾 {shown_end} != 链接行段尾 {l2}")
            if (shown_end is None) != (l2 is None):
                problems.append("显示文字与链接的行段形态不一致")
            # 3. 行段有序
            if l2 is not None and l2 < l1:
                problems.append(f"行段倒序 {l1}-{l2}")

            # 1. 文件存在
            tpath = (doc.parent / target).resolve()
            if not tpath.is_file():
                problems.append(f"目标文件不存在: {target}")
            else:
                n = file_lines(tpath)
                # 2. 行号范围
                if l1 < 1 or l1 > n:
                    problems.append(f"行号 {l1} 越界（文件共 {n} 行）")
                if l2 is not None and (l2 < 1 or l2 > n):
                    problems.append(f"行段尾 {l2} 越界（文件共 {n} 行）")

            if problems:
                failures.append(
                    f"{doc.name}: [{text_line}:{shown}] -> {target} :: " + "; ".join(problems)
                )
                if verbose:
                    print(f"  FAIL {doc.name} {text_line}:{shown} {target}")
            else:
                n_ok += 1
                ok += 1
        per_doc.append((doc.name, n_total, n_ok))

    print("\n=== 逐文档统计 ===")
    print(f"{'文档':<32} {'锚点':>6} {'通过':>6} {'失败':>6}")
    for name, n_total, n_ok in per_doc:
        flag = "" if n_total == n_ok else "  <-- 有问题"
        print(f"{name:<32} {n_total:>6} {n_ok:>6} {n_total - n_ok:>6}{flag}")

    print(f"\n总计锚点 {total}，通过 {ok}，失败 {total - ok}")
    if failures:
        print("\n=== 失败明细 ===")
        for f in failures:
            print(" -", f)
        return 1
    print("全部通过 ✓")
    return 0


if __name__ == "__main__":
    sys.exit(main())
