#!/usr/bin/env python3
"""
Electron 源码文档锚点校验脚本（plan/verify_anchors.py）

做两类校验，全部机械（零 LLM）：

  A. 语义校验（强）—— 只针对「锚点表」里的行：
     表格形状 `| `符号` | [文件名:行号](相对路径#L行号) | 作用 |`
     读目标文件第 N 行，检查该行（或紧随 5 行内）是否含声明的符号标识符。
     这是唯一能抓到「行号写错但文件对」的检查。

  B. 结构校验（弱）—— 针对正文里所有行内链接 `[文件名:行号](相对路径#L行号)`：
     目标文件存在、显示文字里的文件名与目标 basename 一致、行号在文件范围内、
     该行非空。抓「文件改名/路径写错/行号越界」。

用法：
    python3 plan/verify_anchors.py
    python3 plan/verify_anchors.py --doc 00
    ELECTRON_ROOT=/path/to/electron python3 plan/verify_anchors.py /path/to/electron

输出：
    终端汇总 + plan/_audit.md

退出码：语义校验或结构校验任一有失败 → 1
"""

import os
import re
import sys
import glob
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
DOCS = os.path.normpath(os.path.join(HERE, "..", "docs"))
DEFAULT_ROOT = "/home/edwin/SourceCode/electron"

# 多行声明容错：符号可能出现在声明行之后若干行
WINDOW = 5

SRC_EXT = r"(?:cc|h|mm|ts|js|mjs|mojom|gn|gni|json|md|py)"

# [显示文字](相对路径#L行号) —— 行号可选 L12 或 L12-L34
LINK_RE = re.compile(
    r"\[(?P<label>[^\[\]\n]+?)\]"
    r"\((?P<target>[^()\s]+?)(?:#L(?P<line>\d+)(?:-L(?P<end>\d+))?)?\)"
)

FILE_LINE_RE = re.compile(
    r"^(?P<fname>[^:]+\.%s):(?P<line>\d+)(?:-\d+)?$" % SRC_EXT
)

# 锚点表行：| `符号` | [文件名:行号](...) | 作用 |
TABLE_ROW_RE = re.compile(r"^\|\s*(?P<sym>[^|]+?)\s*\|\s*(?P<rest>.+?)\s*\|\s*[^|]*\|\s*$")

KEYWORDS = {
    "export", "default", "function", "class", "const", "let", "var", "interface",
    "enum", "type", "async", "await", "import", "return", "new", "extends",
    "implements", "declare", "abstract", "public", "private", "protected",
    "static", "readonly", "get", "set", "of", "in", "as", "void", "true",
    "false", "null", "undefined", "this", "super",
}


def find_root():
    if len(sys.argv) > 1 and not sys.argv[1].startswith("-"):
        cand = os.path.abspath(sys.argv[1])
        if os.path.isdir(os.path.join(cand, "shell")):
            return cand
        print(f"警告：{cand} 下没有 shell/，仍按此目录校验\n")
        return cand
    env = os.environ.get("ELECTRON_ROOT")
    if env:
        return os.path.abspath(env)
    if os.path.isdir(os.path.join(DEFAULT_ROOT, "shell")):
        return DEFAULT_ROOT
    return None


ROOT = find_root()


def discover_docs(only=None):
    """返回 [(显示名, 绝对路径, 是否做语义校验)]。

    - docs/NN-*.md  ：语义 + 结构（语义只在「第 7 节锚点表」内生效）
    - plan/plan.md  ：仅结构（它的锚点表列序不同，语义校验不适用）
    """
    out = []
    for p in glob.glob(os.path.join(DOCS, "*.md")):
        n = os.path.basename(p)
        if n.startswith("_") or not n[0].isdigit():
            continue
        if only and not n.startswith(only):
            continue
        out.append((n, p, True))
    plan_md = os.path.join(HERE, "plan.md")
    if os.path.isfile(plan_md) and (only is None or only in ("plan", "--plan")):
        out.append(("plan/plan.md", plan_md, False))
    return sorted(out, key=lambda x: x[0])


def symbol_of(text):
    """从「符号」列或行内反引号里取出用于匹配的标识符。

    规则：优先取**最后一个**反引号片段（锚点表里符号常写成 `A` → `B`，
    真正落在目标行的是后者）；去掉中文/半角括号说明；去类型注解；
    取最后一个非关键字标识符。
    """
    ticks = re.findall(r"`([^`]+)`", text)
    sym = ticks[-1] if ticks else text
    sym = re.split(r"[（(]", sym)[0]
    # 只在不含 `::`（C++ 作用域）时，把 " : " 当成类型注解切掉
    if "::" not in sym:
        sym = sym.split(":")[0]
    ids = [i for i in re.findall(r"[A-Za-z_$][\w$]*", sym) if i not in KEYWORDS]
    if not ids:
        ids = re.findall(r"[A-Za-z_$][\w$]*", sym)
    return ids[-1] if ids else None


def resolve(doc_path, target):
    target = urllib.parse.unquote(target.split("#")[0])
    if target.startswith(("http://", "https://")):
        return None
    if not re.search(r"\.%s$" % SRC_EXT, target):
        return None
    return os.path.normpath(os.path.join(os.path.dirname(doc_path), target))


def read_lines(fp):
    return open(fp, encoding="utf-8", errors="replace").read().split("\n")


def semantic_check(fp, line, symbol):
    """读第 N 行，检查是否含 symbol（含 WINDOW 行容错）。返回 (status, detail)。"""
    lines = read_lines(fp)
    if line < 1 or line > len(lines):
        return "noline", f"行号越界: 只有 {len(lines)} 行"
    if symbol in lines[line - 1]:
        return "ok", ""
    end = min(len(lines), line - 1 + WINDOW)
    for i in range(line, end):
        if symbol in lines[i]:
            return "window", f"符号在 {i + 1} 行（声明为多行表达式）"
    return "mismatch", (f"第 {line} 行起 {WINDOW} 行内都不含 `{symbol}`，"
                        f"实际: {lines[line - 1].strip()[:110]}")


def structural_check(fp, label, line, target):
    """文件存在 + 显示的文件名与目标一致 + 行号在范围内 + 该行非空。"""
    if not os.path.isfile(fp):
        return "nofile", f"文件不存在: {os.path.relpath(fp, ROOT)}"
    lines = read_lines(fp)
    if line < 1 or line > len(lines):
        return "noline", f"行号越界: {os.path.basename(fp)} 只有 {len(lines)} 行"

    m = FILE_LINE_RE.match(label.strip())
    if m:
        shown = os.path.basename(m.group("fname").strip())
        if shown != os.path.basename(fp):
            return "mismatch", f"显示的文字是 `{shown}`，实际指向 `{os.path.basename(fp)}`"

    if not lines[line - 1].strip():
        return "mismatch", f"第 {line} 行是空行"
    return "ok", ""


def main():
    only = None
    if "--doc" in sys.argv:
        i = sys.argv.index("--doc")
        if i + 1 < len(sys.argv):
            only = sys.argv[i + 1]

    if ROOT is None:
        print("错误：找不到 Electron 源码根，请设 ELECTRON_ROOT 或用参数指定")
        return 2
    if not os.path.isdir(DOCS):
        print(f"错误：文档目录不存在: {DOCS}")
        return 2

    docs = discover_docs(only)
    if not docs:
        print(f"错误：{DOCS} 下没有可校验的文档（以数字开头、不以 _ 开头）")
        return 2

    # 统计桶：sem(语义) / struct(结构)
    sem = {"total": 0, "ok": 0, "fail": 0, "win": 0}
    stc = {"total": 0, "ok": 0, "fail": 0, "skip": 0}
    rows = []
    sem_fail, stc_fail, windowed, skipped = [], [], [], []

    for name, path, do_semantic in docs:
        text = open(path, encoding="utf-8", errors="replace").read()

        s_tot = s_ok = s_win = 0
        t_tot = t_ok = t_skip = 0
        in_fence = False
        in_anchor_table = False   # 只在「锚点表」小节内做语义校验
        sem_spans = set()   # 已做语义校验的 (行号, 列偏移)，避免重复按结构再算一次

        for lineno, raw in enumerate(text.splitlines(), 1):
            if raw.lstrip().startswith("```"):
                in_fence = not in_fence
                continue
            if in_fence:
                continue

            if raw.startswith("## "):
                in_anchor_table = "锚点表" in raw
                continue

            # ---- A. 锚点表行 → 语义校验（仅流程文档）
            tm = TABLE_ROW_RE.match(raw) if (in_anchor_table and do_semantic) else None
            if tm:
                sym_cell = tm.group("sym")
                lm = LINK_RE.search(tm.group("rest"))
                if lm and lm.group("line") and "`" in sym_cell:
                    symbol = symbol_of(sym_cell)
                    fp = resolve(path, lm.group("target"))
                    if symbol and fp:
                        s_tot += 1
                        sem_spans.add((lineno, lm.start("label")))
                        st, d = semantic_check(fp, int(lm.group("line")), symbol)
                        if st == "ok":
                            s_ok += 1
                        elif st == "window":
                            s_ok += 1
                            s_win += 1
                            windowed.append((name, f"L{lineno}", symbol,
                                             lm.group("target"), lm.group("line"), d))
                        elif st in ("noline", "mismatch"):
                            sem_fail.append((name, f"L{lineno}", symbol,
                                             lm.group("target"), lm.group("line"), d))
                        else:
                            s_tot -= 1
                            sem_spans.discard((lineno, lm.start("label")))

            # ---- B. 正文所有行内链接 → 结构校验
            for lm in LINK_RE.finditer(raw):
                if not lm.group("line"):
                    continue
                if (lineno, lm.start("label")) in sem_spans:
                    continue
                fp = resolve(path, lm.group("target"))
                if not fp:
                    t_skip += 1
                    skipped.append((name, f"L{lineno}", lm.group("label"),
                                    lm.group("target"), "非源码文件或外链"))
                    continue
                t_tot += 1
                st, d = structural_check(fp, lm.group("label"),
                                        int(lm.group("line")), lm.group("target"))
                if st == "ok":
                    t_ok += 1
                else:
                    stc_fail.append((name, f"L{lineno}", lm.group("label"),
                                     lm.group("target"), lm.group("line"), d))

        sem["total"] += s_tot
        sem["ok"] += s_ok
        sem["win"] += s_win
        sem["fail"] += s_tot - s_ok
        stc["total"] += t_tot
        stc["ok"] += t_ok
        stc["fail"] += t_tot - t_ok
        stc["skip"] += t_skip
        rows.append((name, s_tot, s_ok, s_tot - s_ok, t_tot, t_ok, t_tot - t_ok))

    print(f"\nElectron 源码根: {ROOT}")
    print(f"文档目录:        {DOCS}\n")
    print(f"{'文档':<24}{'语义':>6}{'通过':>6}{'失败':>6}{'结构':>6}{'通过':>6}{'失败':>6}")
    print("-" * 60)
    for name, st_, so, sf, tt, to, tf in rows:
        print(f"{name:<24}{st_:>6}{so:>6}{sf:>6}{tt:>6}{to:>6}{tf:>6}")
    print("-" * 60)
    print(f"{'合计':<24}{sem['total']:>6}{sem['ok']:>6}{sem['fail']:>6}"
          f"{stc['total']:>6}{stc['ok']:>6}{stc['fail']:>6}")

    sem_rate = (sem["ok"] / sem["total"] * 100) if sem["total"] else 0.0
    stc_rate = (stc["ok"] / stc["total"] * 100) if stc["total"] else 0.0
    print(f"\n语义校验通过率: {sem_rate:.1f}%  ({sem['ok']}/{sem['total']}，"
          f"其中 {sem['win']} 条走多行窗口容错)")
    print(f"结构校验通过率: {stc_rate:.1f}%  ({stc['ok']}/{stc['total']}，"
          f"跳过 {stc['skip']} 条非源码链接)")

    if sem_fail:
        print("\n语义校验失败（行号/符号对不上）：")
        for d in sem_fail:
            print(f"  [{d[0]}] {d[1]} `{d[2]}` → {d[3]}:{d[4]}")
            print(f"      {d[5]}")
    if stc_fail:
        print("\n结构校验失败（文件/行号/文件名不一致）：")
        for d in stc_fail:
            print(f"  [{d[0]}] {d[1]} {d[2]} → {d[3]}:{d[4]}")
            print(f"      {d[5]}")

    out = os.path.join(HERE, "_audit.md")
    with open(out, "w", encoding="utf-8") as f:
        f.write("# 锚点校验报告（_audit.md）\n\n")
        f.write("> 由 `plan/verify_anchors.py` 机械生成，未使用 LLM。\n\n")
        f.write(f"- 源码根：`{ROOT}`\n- 文档目录：`{DOCS}`\n\n")
        f.write("## 两类校验的定义\n\n")
        f.write("| 类别 | 适用范围 | 检查内容 | 强度 |\n| --- | --- | --- | --- |\n")
        f.write("| **语义** | 第 7 节锚点表的 `| `符号` | [文件:行号](link) | 作用 |` 行 | "
                "读第 N 行，确认含该符号（多行声明允许后 5 行内） | 强，能抓错行号 |\n")
        f.write("| **结构** | 正文所有 `[文件名:行号](相对路径#L行号)` | "
                "文件存在、显示文件名与目标一致、行号在范围内、该行非空 | 弱，抓改名/越界 |\n\n")

        f.write("## 汇总\n\n")
        f.write("| 文档 | 语义锚点 | 语义通过 | 语义失败 | 结构锚点 | 结构通过 | 结构失败 |\n")
        f.write("| --- | ---: | ---: | ---: | ---: | ---: | ---: |\n")
        for name, st_, so, sf, tt, to, tf in rows:
            f.write(f"| {name} | {st_} | {so} | {sf} | {tt} | {to} | {tf} |\n")
        f.write(f"| **合计** | **{sem['total']}** | **{sem['ok']}** | **{sem['fail']}** | "
                f"**{stc['total']}** | **{stc['ok']}** | **{stc['fail']}** |\n\n")
        f.write(f"- 语义校验通过率：**{sem_rate:.1f}%**（{sem['ok']}/{sem['total']}，"
                f"其中 {sem['win']} 条走多行窗口容错）\n")
        f.write(f"- 结构校验通过率：**{stc_rate:.1f}%**（{stc['ok']}/{stc['total']}，"
                f"跳过 {stc['skip']} 条非源码链接）\n\n")

        f.write("## 走多行窗口容错的锚点\n\n")
        if not windowed:
            f.write("无。\n")
        else:
            f.write("| 文档 | 位置 | 符号 | 目标 | 说明 |\n| --- | --- | --- | --- | --- |\n")
            for d in windowed:
                f.write(f"| {d[0]} | {d[1]} | `{d[2]}` | `{d[3]}` | {d[5]} |\n")

        f.write("\n## 语义校验失败\n\n")
        if not sem_fail:
            f.write("无。未发现编造或错位的行号。\n")
        else:
            f.write("| 文档 | 位置 | 符号 | 目标 | 问题 |\n| --- | --- | --- | --- | --- |\n")
            for d in sem_fail:
                f.write(f"| {d[0]} | {d[1]} | `{d[2]}` | `{d[3]}:{d[4]}` | {d[5]} |\n")

        f.write("\n## 结构校验失败\n\n")
        if not stc_fail:
            f.write("无。\n")
        else:
            f.write("| 文档 | 位置 | 标签 | 目标 | 问题 |\n| --- | --- | --- | --- | --- |\n")
            for d in stc_fail:
                f.write(f"| {d[0]} | {d[1]} | `{d[2]}` | `{d[3]}:{d[4]}` | {d[5]} |\n")

    print(f"\n报告已写入: {out}")
    return 0 if (sem["fail"] == 0 and stc["fail"] == 0) else 1


if __name__ == "__main__":
    sys.exit(main())
