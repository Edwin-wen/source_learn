#!/usr/bin/env python3
"""
Vue 源码文档锚点校验脚本（plan/verify_anchors.py）

用途：机械校验 10 份流程文档里声明的 `符号 @ 文件:行号` 是否真实存在。
原理：读该文件第 N 行，检查该行是否包含声明的符号标识符。零 LLM 成本。

用法：
    # 默认以 docs/ 为文档根，以 /home/edwin/SourceCode/vue 为源码根
    python3 plan/verify_anchors.py

    # 显式指定
    VUE_ROOT=/path/to/vue python3 plan/verify_anchors.py
    python3 plan/verify_anchors.py /path/to/vue

    # 只校验某一份
    python3 plan/verify_anchors.py --doc 01

输出：
    终端汇总 + plan/_audit.md
"""

import os
import re
import sys
import glob


def _unwrap_md_links(text):
    """Docs may wrap a source anchor in a markdown link for editor
    click-through:  [`path:line`](rel/path#Lline).  Strip the wrapper so the
    anchor text is read exactly as before the links were introduced."""
    text = re.sub(r"\[([^\[\]\n|]*)\]\(([^()\s]*)\)", r"\1", text)
    return text.replace("\\`", "`")


HERE = os.path.dirname(os.path.abspath(__file__))
DOCS = os.path.normpath(os.path.join(HERE, "..", "docs"))
CONTRACT_DOCS = DOCS

DEFAULT_ROOT = "/home/edwin/SourceCode/vue"


# ---------------------------------------------------------------- 源码根定位
def find_root():
    if len(sys.argv) > 1 and not sys.argv[1].startswith("-"):
        cand = os.path.abspath(sys.argv[1])
        if os.path.isdir(os.path.join(cand, "packages")):
            return cand
        print(f"警告：{cand} 下没有 packages/，仍按此目录校验\n")
        return cand
    env = os.environ.get("VUE_ROOT")
    if env:
        return os.path.abspath(env)
    if os.path.isdir(os.path.join(DEFAULT_ROOT, "packages")):
        return DEFAULT_ROOT
    return None


ROOT = find_root()


# ---------------------------------------------------------------- 文档发现
def discover_docs(only=None):
    files = []
    for p in glob.glob(os.path.join(DOCS, "*.md")):
        name = os.path.basename(p)
        if name.startswith("_"):
            continue
        if not name[0].isdigit():
            continue
        if only and not name.startswith(only):
            continue
        files.append(name)
    return sorted(files)


# 锚点行：| `符号` | `path:line` | 作用 |
ROW_RE = re.compile(
    r"^\|\s*(?P<sym>.+?)\s*\|\s*`?(?P<path>[^|`]+?)\s*:\s*(?P<line>\d+)"
)
# front-matter 里的 entry_anchor / exit_anchor： "sym @ path:line"
ANCHOR_RE = re.compile(
    r"^(?P<field>entry_anchor|exit_anchor):\s*[\"']?(?P<sym>[^@\"']+?)\s*@\s*(?P<path>[^\"'\s:]+):(?P<line>\d+)",
    re.M,
)


def clean_symbol(sym):
    sym = sym.strip().strip("`*_ ")
    # 去掉中文注释、括号说明
    sym = re.split(r"[（(]", sym)[0].strip()
    return sym


IDENT_RE = re.compile(r"[A-Za-z_$][\w$]*")

KEYWORDS = {
    "export", "default", "function", "class", "const", "let", "var", "interface",
    "enum", "type", "async", "await", "import", "return", "new", "extends",
    "implements", "declare", "abstract", "public", "private", "protected",
    "static", "readonly", "get", "set", "of", "in", "as", "void", "true",
    "false", "null", "undefined", "this", "super",
}


def key_identifier(sym):
    """从锚点标签里取用于匹配的标识符。

    规则：
      1. 有反引号就只取反引号里的内容
      2. 去掉括号说明（中英文）
      3. 去掉类型注解（第一个半角冒号之后的内容）
      4. 取最后一个非关键字的标识符
    """
    m = re.search(r"`([^`]+)`", sym)
    if m:
        sym = m.group(1)
    # 中文括号里的补充说明直接丢掉；半角括号保留，因为 set(...) 这种签名要留着
    sym = re.split(r"[（]", sym)[0]
    # 去掉类型注解：`const patch: PatchFn` → `const patch`
    sym = sym.split(":")[0]
    all_ids = IDENT_RE.findall(sym)
    ids = [i for i in all_ids if i not in KEYWORDS]
    if ids:
        return ids[-1]
    # 全是关键字时（如方法名 `set` / `get`），退回用最后一个标识符
    return all_ids[-1] if all_ids else None


def resolve_path(rel):
    rel = rel.strip().strip("`")
    rel = rel.replace("\\", "/")
    if rel.startswith("./"):
        rel = rel[2:]
    return os.path.join(ROOT, rel)


# 允许的多行表达式窗口：声明行是 `if (`、`const x =` 这类开头，
# 真正的符号可能在紧随其后的几行里。
WINDOW = 5


def check_one(path, line, symbol):
    """返回 (status, detail)。status: ok | window | mismatch | noline | nofile | skip"""
    fp = resolve_path(path)
    if not os.path.isfile(fp):
        return "nofile", f"文件不存在: {path}"
    try:
        with open(fp, encoding="utf-8", errors="replace") as f:
            lines = f.readlines()
    except OSError as e:
        return "nofile", f"读不了: {e}"
    if line < 1 or line > len(lines):
        return "noline", f"行号越界: {path} 只有 {len(lines)} 行"
    actual = lines[line - 1]
    key = key_identifier(symbol)
    if key is None:
        return "skip", "无法提取标识符"
    if key in actual:
        return "ok", ""
    # 容错一：多行表达式，符号出现在紧随其后的 WINDOW 行内
    end = min(len(lines), line - 1 + WINDOW)
    for i in range(line, end):
        if key in lines[i]:
            return "window", f"符号在 {i + 1} 行（声明行为多行表达式开头）"
    return "mismatch", f"第 {line} 行起 {WINDOW} 行内都不含 `{key}`，实际: {actual.strip()[:120]}"


def main():
    only = None
    if "--doc" in sys.argv:
        i = sys.argv.index("--doc")
        if i + 1 < len(sys.argv):
            only = sys.argv[i + 1]

    if ROOT is None:
        print("错误：找不到 Vue 源码根，请设 VUE_ROOT 或用参数指定")
        return 2
    if not os.path.isdir(DOCS):
        print(f"错误：文档目录不存在: {DOCS}")
        return 2

    docs = discover_docs(only)
    if not docs:
        print(f"错误：{DOCS} 下没有可校验的文档（以数字开头、不以 _ 开头）")
        return 2

    total = ok = fail = skip = win = 0
    rows = []
    details = []
    skipped = []
    windowed = []

    for name in docs:
        path = os.path.join(DOCS, name)
        with open(path, encoding="utf-8", errors="replace") as f:
            text = _unwrap_md_links(f.read())

        n = n_ok = n_fail = n_skip = n_win = 0

        # 1) front-matter 的 entry_anchor / exit_anchor
        for m in ANCHOR_RE.finditer(text):
            n += 1
            st, d = check_one(m.group("path"), int(m.group("line")), m.group("sym"))
            if st == "ok":
                n_ok += 1
            elif st == "window":
                n_ok += 1
                n_win += 1
                windowed.append((name, m.group("field"), m.group("sym"),
                                 m.group("path"), m.group("line"), d))
            elif st == "skip":
                n_skip += 1
                skipped.append((name, m.group("field"), m.group("sym"),
                                m.group("path"), m.group("line")))
            else:
                n_fail += 1
                details.append((name, m.group("field"), m.group("sym"),
                                m.group("path"), m.group("line"), d))

        # 2) 正文表格里的锚点
        for lineno, raw in enumerate(text.splitlines(), 1):
            m = ROW_RE.match(raw)
            if not m:
                continue
            sym = m.group("sym")
            p = m.group("path").strip()
            ln = int(m.group("line"))
            # 跳过表头分隔行
            if set(p) <= set("- "):
                continue
            if not p.startswith("packages") and not p.startswith("scripts") \
               and not p.startswith("pnpm-workspace") and not p.startswith("vitest") \
               and not p.startswith("rollup") and not p.startswith("tsconfig"):
                continue
            n += 1
            st, d = check_one(p, ln, sym)
            if st == "ok":
                n_ok += 1
            elif st == "window":
                n_ok += 1
                n_win += 1
                windowed.append((name, f"L{lineno}", sym, p, ln, d))
            elif st == "skip":
                n_skip += 1
                skipped.append((name, f"L{lineno}", sym, p, ln))
            else:
                n_fail += 1
                details.append((name, f"L{lineno}", sym, p, ln, d))

        total += n
        ok += n_ok
        fail += n_fail
        skip += n_skip
        win += n_win
        rows.append((name, n, n_ok, n_fail, n_skip, n_win))

    # ---- 终端输出
    print(f"\nVue 源码根: {ROOT}")
    print(f"文档目录:   {DOCS}\n")
    print(f"{'文档':<38}{'锚点':>6}{'通过':>6}{'失败':>6}{'跳过':>6}{'窗口':>6}")
    print("-" * 70)
    for name, n, a, b, c, w in rows:
        print(f"{name:<38}{n:>6}{a:>6}{b:>6}{c:>6}{w:>6}")
    print("-" * 70)
    rate = (ok / (total - skip) * 100) if (total - skip) else 0.0
    print(f"{'合计':<38}{total:>6}{ok:>6}{fail:>6}{skip:>6}{win:>6}")
    print(f"\n通过率: {rate:.1f}%  ({ok}/{total - skip})")

    if skipped:
        print("\n跳过的锚点（标签里提不出标识符，需人工复核）：")
        for d in skipped:
            print(f"  [{d[0]}] {d[1]} {d[2]} → {d[3]}:{d[4]}")

    if details:
        print("\n失败明细：")
        for d in details:
            print(f"  [{d[0]}] {d[1]} {d[2]} → {d[3]}:{d[4]}")
            print(f"      {d[5]}")

    # ---- 写 _audit.md
    out = os.path.join(HERE, "_audit.md")
    with open(out, "w", encoding="utf-8") as f:
        f.write("# 锚点校验报告（_audit.md）\n\n")
        f.write("> 由 `plan/verify_anchors.py` 机械生成，未使用 LLM。\n")
        f.write("> 校验方式：读取每个 `文件:行号` 的第 N 行，检查是否包含声明的符号标识符。\n\n")
        f.write(f"- 源码根：`{ROOT}`\n")
        f.write(f"- 文档目录：`{DOCS}`\n\n")
        f.write("## 汇总\n\n")
        f.write("| 文档 | 锚点数 | 通过 | 失败 | 跳过 | 窗口通过 |\n| --- | ---: | ---: | ---: | ---: | ---: |\n")
        for name, n, a, b, c, w in rows:
            f.write(f"| {name} | {n} | {a} | {b} | {c} | {w} |\n")
        f.write(f"| **合计** | **{total}** | **{ok}** | **{fail}** | **{skip}** | **{win}** |\n\n")
        f.write(f"**通过率：{rate:.1f}%**（{ok}/{total - skip}）\n\n")
        f.write("## 窗口通过的锚点\n\n")
        f.write("> 声明行是 `if (`、`const x =` 这类多行表达式开头，符号实际出现在随后 5 行内。\n\n")
        if not windowed:
            f.write("无。\n")
        else:
            f.write("| 文档 | 位置 | 标签 | 声明 | 说明 |\n| --- | --- | --- | --- | --- |\n")
            for d in windowed:
                f.write(f"| {d[0]} | {d[1]} | `{d[2]}` | `{d[3]}:{d[4]}` | {d[5]} |\n")
        f.write("\n## 跳过的描述性锚点\n\n")
        if not skipped:
            f.write("无。\n")
        else:
            f.write("| 文档 | 位置 | 标签 | 声明位置 |\n| --- | --- | --- | --- |\n")
            for d in skipped:
                f.write(f"| {d[0]} | {d[1]} | {d[2]} | `{d[3]}:{d[4]}` |\n")
        f.write("\n## 失败明细\n\n")
        if not details:
            f.write("全部锚点校验通过，未发现编造行号。\n")
        else:
            f.write("| 文档 | 位置 | 符号 | 声明 | 问题 |\n| --- | --- | --- | --- | --- |\n")
            for d in details:
                f.write(f"| {d[0]} | {d[1]} | `{d[2]}` | `{d[3]}:{d[4]}` | {d[5]} |\n")
    print(f"\n报告已写入: {out}")
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
