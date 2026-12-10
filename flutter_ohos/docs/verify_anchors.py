#!/usr/bin/env python3
"""锚点机械校验器（Flutter OHOS 版）

校验 docs/NN-*.md 里的锚点表：每条锚点的「位置」列必须是
`相对路径:行号`，且该文件包含「符号」列中的符号名。

与上游 flutter 版（source_learn/flutter/docs/verify_anchors.py）的差异：
1. 路径允许出现在三处：packages/、engine/src/flutter/、ci/ 等，统一相对 source_root。
2. .ets 路径很长，允许文档正文用 `.../` 省略，但**锚点表里必须写全路径**，本脚本只校验表。
3. 符号列允许带语言后缀，如 `OhosMain::Init`；比较时去掉反引号与空格。
4. 符号匹配容错：允许符号出现在该行 ±1 行内（多行声明、clang-format 折行）。

用法：
    python3 verify_anchors.py                # 校验 docs/ 下所有 .md
    python3 verify_anchors.py 05-arkts-embedding.md
    python3 verify_anchors.py --list-fail    # 只打印失败项

退出码：0 全通过；1 有失败；2 用法/环境错误。
"""

import os
import re
import sys
from pathlib import Path


def _unwrap_md_links(text):
    """Docs may wrap a source anchor in a markdown link for editor
    click-through:  [`path:line`](rel/path#Lline).  Strip the wrapper so the
    anchor text is read exactly as before the links were introduced."""
    text = re.sub(r"\[([^\[\]\n|]*)\]\(([^()\s]*)\)", r"\1", text)
    return text.replace("\\`", "`")


SOURCE_ROOT = Path("/home/edwin/SourceCode/flutter_ohos")
DOCS_DIR = Path(__file__).resolve().parent

# 锚点表行：| 1 | `symbol` | `path:line` | cpp | desc |
# 容许「位置」列没有反引号、允许符号列有反引号或没有
ROW_RE = re.compile(
    r"^\|\s*(?P<idx>\d+)\s*\|"          # 序号
    r"\s*(?P<sym>.+?)\s*\|"             # 符号
    r"\s*(?P<loc>.+?)\s*\|"             # 位置
    r"(?P<rest>.*)$"
)

LOC_RE = re.compile(r"`?(?P<path>[A-Za-z0-9_./\-*]+\.(?:dart|cpp|h|cc|ets|gn|yaml|sh|json5|gni|tmpl)):(?P<line>\d+)(?:-\d+)?`?")

SKIP_DIRS = {".git", "node_modules", "out", ".dart_tool"}


def strip_ticks(s: str) -> str:
    return s.replace("`", "").strip()


def iter_doc_files(argv):
    if argv and not argv[0].startswith("-"):
        for a in argv:
            if a.startswith("-"):
                continue
            p = Path(a)
            yield p if p.is_absolute() else DOCS_DIR / p
        return
    for p in sorted(DOCS_DIR.glob("*.md")):
        if p.name.startswith("_") or p.name == "INDEX.md":
            continue
        yield p


def check_symbol_at(root: Path, relpath: str, line: int, symbols, names):
    """在 path:line 附近（±1）找符号名。返回 (ok, detail)。"""
    fpath = root / relpath
    if not fpath.exists():
        return False, f"文件不存在: {relpath}"
    try:
        text = fpath.read_text(encoding="utf-8", errors="replace")
    except OSError as e:
        return False, f"读取失败: {e}"

    lines = text.splitlines()
    if line < 1 or line > len(lines):
        return False, f"行号越界: {relpath}:{line}（文件共 {len(lines)} 行）"

    # 取 ±1 行的窗口
    lo = max(0, line - 2)
    hi = min(len(lines), line + 1)
    window = "\n".join(lines[lo:hi])

    for name in names:
        if not name:
            continue
        # 直接子串匹配即可：符号名（如 OhosMain::Init）在声明行一定原样出现
        if name in window:
            return True, f"命中 {name}"
    return False, f"第 {line} 行±1 未找到任一符号: {sorted(names)}"


def check_file_anchors(doc: Path, root: Path):
    text = _unwrap_md_links(doc.read_text(encoding="utf-8", errors="replace"))
    results = []
    in_table = False
    for raw in text.splitlines():
        line = raw.rstrip()
        if line.startswith("|") and "---" in line:
            in_table = True
            continue
        if not line.startswith("|"):
            if in_table:
                in_table = False
            continue
        if not in_table:
            continue
        m = ROW_RE.match(line)
        if not m:
            continue
        raw_sym = m.group("sym")
        raw_loc = m.group("loc")
        # 跳过表头里的「符号 / 位置」等
        if strip_ticks(raw_sym) in {"符号", "symbol", "Symbol"}:
            continue
        loc = LOC_RE.search(raw_loc)
        if not loc:
            results.append((doc.name, raw_sym, raw_loc, False, "位置列无法解析为 path:line"))
            continue
        relpath = loc.group("path")
        lineno = int(loc.group("line"))

        # 符号列可能是 `a` / `a`\n`b` / a, b —— 拆成候选
        cand = strip_ticks(raw_sym)
        names = [c for c in re.split(r"[,、]\s*|\s{2,}", cand) if c]
        # 去掉可能的「(cpp)」后缀
        names = [re.sub(r"\s*\((?:dart|cpp|ets|gn|yaml|sh)\)\s*$", "", n).strip() for n in names]
        ok, detail = check_symbol_at(root, relpath, lineno, raw_sym, names)
        results.append((doc.name, raw_sym, f"{relpath}:{lineno}", ok, detail))
    return results


def main(argv):
    if not SOURCE_ROOT.is_dir():
        print(f"[FATAL] 源码根不存在: {SOURCE_ROOT}", file=sys.stderr)
        return 2

    only_fail = "--list-fail" in argv
    docs = list(iter_doc_files(argv))
    if not docs:
        print("[INFO] docs/ 下暂无流程文档（当前只有 INDEX.md / 校验脚本）。")
        print("       流程文档由各子 Agent 生成后，本脚本会自动纳入校验。")
        return 0

    total = 0
    failed = 0
    per_doc = {}

    for doc in docs:
        if not doc.exists():
            print(f"[FATAL] 文档不存在: {doc}", file=sys.stderr)
            return 2
        rows = check_file_anchors(doc, SOURCE_ROOT)
        f = [r for r in rows if not r[3]]
        per_doc[doc.name] = (len(rows), len(f))
        total += len(rows)
        failed += len(f)

        status = "OK  " if not f else "FAIL"
        print(f"[{status}] {doc.name}: {len(rows) - len(f)}/{len(rows)} 锚点通过")
        for (_, sym, loc, ok, detail) in f:
            if only_fail or True:
                print(f"        ✗ {sym}  @  {loc}")
                print(f"          {detail}")

    print("-" * 60)
    print(f"合计: {total - failed}/{total} 通过（{failed} 项失败）")
    if total == 0:
        print("[WARN] 未解析到任何锚点行；请确认锚点表使用 | # | 符号 | 位置 | 语言 | 说明 | 格式")
        return 0
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
