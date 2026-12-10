#!/usr/bin/env python3
"""
锚点机械校验脚本 (source_learn/flutter/docs/verify_anchors.py)

用途：逐条校验流程文档里声明的「符号 @ 文件:行号」是否真实。
原理：读该文件第 N 行，检查该行（或 ±SLACK 行）是否出现声明的符号标识符。
不调用任何 LLM，零 token 成本。

用法：
    python3 verify_anchors.py                     # 校验 docs/ 下全部文档，只打印汇总
    python3 verify_anchors.py 05-frame-lifecycle.md  # 只校验指定文档（可多个）
    python3 verify_anchors.py --verbose           # 打印每个失败项
    python3 verify_anchors.py --write-audit       # 生成 _audit.md
    FLUTTER_ROOT=/path/to/flutter python3 verify_anchors.py

支持的锚点写法（三选一，可混用）：
    1. 表格行： | 1 | `Symbol.name` | `packages/flutter/lib/src/a.dart:123` | 说明 |
    2. 内联：   `Symbol.name @ packages/flutter/lib/src/a.dart:123`
    3. front-matter: entry_anchor: "Symbol @ path:123"
"""

import os
import re
import sys


def _unwrap_md_links(text):
    """Docs may wrap a source anchor in a markdown link for editor
    click-through:  [`path:line`](rel/path#Lline).  Strip the wrapper so the
    anchor text is read exactly as before the links were introduced."""
    text = re.sub(r"\[([^\[\]\n|]*)\]\(([^()\s]*)\)", r"\1", text)
    return text.replace("\\`", "`")


DOCS = os.path.dirname(os.path.abspath(__file__))
SLACK = 1  # 允许行号偏差（符号可能落在上一行或下一行）

# 只认这些前缀开头的路径，避免把 URL、绝对路径误当锚点
PATH_PREFIXES = ("packages/", "engine/", "dev/", "bin/", "examples/", "docs/", "third_party/")

# `path:123` 或 `path:123-456`
PATH_LINE_RE = re.compile(r"`((?:%s)[^`\s:]+):(\d+)(?:-(\d+))?`" % "|".join(PATH_PREFIXES))
# 内联 `Symbol @ path:123`
INLINE_RE = re.compile(r"`([^`@\n]+?)\s*@\s*((?:%s)[^`\s:]+):(\d+)(?:-(\d+))?`" % "|".join(PATH_PREFIXES))
# front-matter: entry_anchor: "Symbol @ path:123"
FM_RE = re.compile(r"^(entry_anchor|exit_anchor):\s*\"(.+?)\"\s*$", re.M)

IDENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def find_flutter_root():
    """定位 Flutter 源码根。优先级：环境变量 > 参数 > 自动向上查找 > 报错。"""
    env = os.environ.get("FLUTTER_ROOT")
    if env and os.path.isfile(os.path.join(env, "packages", "flutter", "pubspec.yaml")):
        return os.path.abspath(env)
    cur = DOCS
    for _ in range(8):
        if os.path.isfile(os.path.join(cur, "packages", "flutter", "pubspec.yaml")):
            return cur
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    # 开发期常用位置
    for cand in (
        "/home/edwin/SourceCode/flutter",
        os.path.expanduser("~/SourceCode/flutter"),
    ):
        if os.path.isfile(os.path.join(cand, "packages", "flutter", "pubspec.yaml")):
            return cand
    sys.exit("错误：找不到 Flutter 源码根，请设置环境变量 FLUTTER_ROOT")


def identifier_variants(symbol):
    """从符号串里提取可用于匹配的标识符，去掉模块前缀与尖括号/模板参数。

    例：
      Fork of `SchedulerBinding.handleBeginFrame` → ['SchedulerBinding.handleBeginFrame', 'handleBeginFrame']
      `Engine::Run(RunConfiguration)`            → ['Engine::Run', 'Run']
      `void runApp`                              → ['runApp']
    """
    s = symbol.strip().strip("`")
    # 去掉括号参数
    s = re.sub(r"\(.*\)\s*$", "", s).strip()
    # 去掉返回类型等前置 token：保留最后一段含 :: 或 . 的表达式
    parts = s.split()
    if len(parts) > 1:
        s = parts[-1]
    variants = [s]
    # 取最后一段（. 或 :: 分隔）
    for sep in ("::", "."):
        if sep in s:
            tail = s.rsplit(sep, 1)[-1]
            if tail and tail not in variants:
                variants.append(tail)
    return [v for v in variants if v and IDENT_RE.search(v)]


def read_lines(path):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return f.read().splitlines()
    except OSError:
        return None


def check_one(root, path, line_no, symbol):
    """返回 (ok, detail)。ok=False 时 detail 说明原因。"""
    full = os.path.join(root, path)
    lines = read_lines(full)
    if lines is None:
        return False, "文件不存在"
    total = len(lines)
    if line_no < 1 or line_no > total:
        return False, f"行号越界（文件共 {total} 行）"
    if not symbol:
        return True, "无可匹配符号（仅校验行号）"

    variants = identifier_variants(symbol)
    for delta in range(0, SLACK + 1):
        for signed in ({0, delta, -delta} if delta else {0}):
            ln = line_no + signed
            if 1 <= ln <= total:
                text = lines[ln - 1]
                for v in variants:
                    if v in text:
                        return True, ""
    return False, f"第 {line_no} 行未见符号 {variants[0] if variants else symbol!r}"


ANCHOR_ID_RE = re.compile(r"^H-[A-Z0-9-]+$")
FENCE_RE = re.compile(r"^\s*```.*?^\s*```\s*$", re.M | re.S)


def strip_fences(md_text):
    """去掉 ``` 围栏代码块（模板/示例不算锚点）。"""
    return FENCE_RE.sub("\n", md_text)


def _pick_symbol(cell, path_str):
    """在一个表格单元格里挑出与 path 配对的符号。

    优先：出现在 path 之前、离 path 最近的代码段；否则取该单元格里第一个非路径代码段。
    跳过 anchor_id（H-XXX）与路径本身。
    """
    spans = [(m.start(), m.group(1)) for m in re.finditer(r"`([^`]+)`", cell)]
    pos = cell.find(path_str)
    before = [
        (i, t)
        for i, t in spans
        if not PATH_LINE_RE.search(t) and not _looks_like_path(t) and not _is_line_ref(t)
    ]
    cand = [(i, t) for i, t in before if pos < 0 or i < pos]
    pool = cand or before
    if not pool:
        return ""
    if cand:
        return cand[-1][1]
    return pool[0][1]


def _looks_like_path(text):
    return text.startswith(PATH_PREFIXES)


def _is_line_ref(text):
    """`:1241` / `1234` 这类纯行号引用不是符号。"""
    return bool(re.match(r"^[\s:]?[\d-]+$", text))


def extract_anchors(md_text, include_fenced=False):
    """从文档文本提取 (kind, symbol, path, line_no) 列表，去重保序。"""
    if not include_fenced:
        md_text = strip_fences(md_text)
    found = []
    seen = set()

    def add(kind, symbol, path, line_no):
        key = (path, int(line_no), symbol.strip().strip("`"))
        if key in seen:
            return
        seen.add(key)
        found.append((kind, symbol, path, int(line_no)))

    for raw in md_text.splitlines():
        if raw.lstrip().startswith("|"):
            cells = [c.strip() for c in raw.strip().strip("|").split("|")]
            path_cell = sym = None
            m = None
            for c in cells:
                m = PATH_LINE_RE.search(c)
                if m:
                    path_cell = c
                    break
            if not m:
                continue
            sym = _pick_symbol(path_cell, m.group(0))
            if not sym:
                # path 与符号分在不同单元格：取第一个不是 anchor_id 的代码段
                for c in cells:
                    if c is path_cell:
                        continue
                    for bt in re.findall(r"`([^`]+)`", c):
                        if _looks_like_path(bt) or ANCHOR_ID_RE.match(bt) or PATH_LINE_RE.search(bt) or _is_line_ref(bt):
                            continue
                        if IDENT_RE.search(bt):
                            sym = bt
                            break
                    if sym:
                        break
            add("table", sym or "", m.group(1), m.group(2))
            continue
        for m in INLINE_RE.finditer(raw):
            add("inline", m.group(1), m.group(2), m.group(3))

    for m in FM_RE.finditer(md_text):
        val = m.group(2)
        mm = re.match(r"(.+?)\s*@\s*((?:%s)[^:\s]+):(\d+)" % "|".join(PATH_PREFIXES), val)
        if mm:
            add("front-matter:" + m.group(1), mm.group(1), mm.group(2), mm.group(3))
    return found


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    verbose = "--verbose" in sys.argv
    write_audit = "--write-audit" in sys.argv
    include_fenced = "--include-fenced" in sys.argv
    root = find_flutter_root()

    if args:
        targets = []
        for a in args:
            p = a if os.path.isabs(a) else os.path.join(DOCS, a)
            targets.append(p)
    else:
        targets = sorted(
            os.path.join(DOCS, f)
            for f in os.listdir(DOCS)
            if f.endswith(".md") and not f.startswith(("_", "INDEX"))
        )

    rows = []
    grand_total = grand_ok = 0
    for path in targets:
        name = os.path.basename(path)
        if not os.path.isfile(path):
            print(f"[跳过] 不存在：{path}")
            continue
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            text = _unwrap_md_links(f.read())
        anchors = extract_anchors(text, include_fenced=include_fenced)
        ok = 0
        fails = []
        for kind, sym, p, ln in anchors:
            good, detail = check_one(root, p, ln, sym)
            if good:
                ok += 1
            else:
                fails.append((sym, p, ln, detail))
        rows.append((name, len(anchors), ok, len(fails), fails))
        grand_total += len(anchors)
        grand_ok += ok
        if verbose:
            for sym, p, ln, detail in fails:
                print(f"[FAIL] {name}: {sym} @ {p}:{ln} — {detail}")

    print(f"\n源码根：{root}\n")
    print(f"{'文档':<32}{'锚点':>6}{'通过':>6}{'失败':>6}")
    print("-" * 52)
    for name, total, ok, bad, _ in rows:
        print(f"{name:<32}{total:>6}{ok:>6}{bad:>6}")
    print("-" * 52)
    print(f"{'合计':<32}{grand_total:>6}{grand_ok:>6}{grand_total - grand_ok:>6}")
    rate = (grand_ok / grand_total * 100) if grand_total else 100.0
    print(f"\n通过率：{rate:.2f}%")

    if write_audit:
        out = os.path.join(DOCS, "_audit.md")
        with open(out, "w", encoding="utf-8") as f:
            f.write("# 锚点校验报告（_audit.md）\n\n")
            f.write("> 由 `docs/verify_anchors.py` 机械生成，未使用 LLM。\n")
            f.write("> 校验方式：读取每个 `文件:行号` 的第 N 行（允许 ±%d 行），检查是否包含声明的符号标识符。\n" % SLACK)
            f.write(f"> 源码根：`{root}`\n\n## 汇总\n\n")
            f.write("| 文档 | 锚点数 | 通过 | 失败 |\n| --- | ---: | ---: | ---: |\n")
            for name, total, ok, bad, _ in rows:
                f.write(f"| {name} | {total} | {ok} | {bad} |\n")
            f.write(f"| **合计** | **{grand_total}** | **{grand_ok}** | **{grand_total - grand_ok}** |\n")
            f.write(f"\n通过率：**{rate:.2f}%**\n")
            any_fail = any(r[3] for r in rows)
            if any_fail:
                f.write("\n## 失败明细\n\n")
                for name, _, _, _, fails in rows:
                    if not fails:
                        continue
                    f.write(f"### {name}\n\n| 符号 | 位置 | 原因 |\n| --- | --- | --- |\n")
                    for sym, p, ln, detail in fails:
                        f.write(f"| `{sym}` | `{p}:{ln}` | {detail} |\n")
                    f.write("\n")
        print(f"已写入 {out}")

    return 0 if grand_ok == grand_total else 1


if __name__ == "__main__":
    sys.exit(main())
