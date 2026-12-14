#!/usr/bin/env python3
"""
Electron 源码文档结构校验（plan/verify_structure.py）

做四件事（全部机械，零 LLM）：
  1. front-matter：YAML 是否可解析、必填字段是否齐
  2. 正文结构：流程文档必须有 7 个固定二级标题；第 2 节必须含 mermaid；第 7 节表头必须正确
  3. 锚点表规模：第 7 节至少要有 N 行数据行（防止「有表头无内容」）
  4. handoff 双向闭合：A 声明 peer=B/out/X，则 B 必须声明 peer=A/in/X

结构豁免：
  - FLOW-00 是路由文档（不产生新结论），豁免 7 节模板，
    但必须保留「第 1 节总览 + 第 2 节 mermaid」两条硬要求。

广播型 anchor：单向发出，不要求接收方反向声明。

用法：
    python3 plan/verify_structure.py
    python3 plan/verify_structure.py --doc 00

输出：
    终端汇总 + plan/_structure.md
"""

import os
import re
import sys
import glob

HERE = os.path.dirname(os.path.abspath(__file__))
DOCS = os.path.normpath(os.path.join(HERE, "..", "docs"))

REQUIRED_FM = [
    "doc_id", "title", "owner", "status", "confidence", "repo", "version",
    "commit", "scope_in", "scope_out", "entry_anchor", "exit_anchor",
    "handoff", "open_questions",
]

# 广播型锚点：**一对多**，单向发出，不要求接收方反向声明。
# 判定依据：plan.md 第三节 anchor 表里「产出方 → 消费方」是多于一个文档的，
# 一律进这个白名单；只有严格一对一的锚点才做双向闭合校验。
BROADCAST_ANCHORS = {
    # 一对一 → 必须双向闭合
    #   H-BROWSER-CONTEXT: 03 → 05
    #   H-NATIVE-WINDOW:   04 → 05
    #   H-IPC-MOJOM:       06 → 07
    #   H-PRELOAD:         07 → 06
    # 一对多 → 广播，不走闭合
    "H-PROC-ENTRY",      # 01 → 全部
    "H-MAIN-PARTS",      # 01 → 03/04/05
    "H-APP-READY",       # 01 → 03/04
    "H-BINDING-TABLE",   # 02 → 03/04/05/06/07
    "H-JS2C-BUNDLE",     # 02 → 07/08
    "H-MODULE-LIST",     # 02 → 03/04/05/06
    "H-SESSION",         # 03 → 05/06
    "H-WEB-CONTENTS",    # 05 → 04/06/07
    "H-BUNDLE-BUILD",    # 08 → 02/07
    "H-PATCH-ALL",       # 08 → 全部
}

# 结构豁免：路由文档
STRUCTURE_EXEMPT = {
    "FLOW-00": "路由文档：章节为 总览/时序图/时间线分解/横向对比/排查/衔接/自检问题/锚点表",
}

REQUIRED_SECTIONS = [
    "## 1. 一句话总览",
    "## 2. 时序图",
    "## 3. 分阶段详解",
    "## 4. ",
    "## 5. 排查手段",
    "## 6. 与其他流程的衔接",
    "## 7. 锚点表",
]

# 锚点表最少数据行数（防「有表头无内容」）
MIN_ANCHOR_ROWS = 20

ANCHOR_TABLE_HEADER = "| 符号 | 文件:行号 | 作用 |"

# 文档间互链：[文字](./NN-xxx.md) 或 [文字](NN-xxx.md)
DOC_LINK_RE = re.compile(r"\[[^\]\n]+\]\((?:\./)?(\d\d-[\w-]+\.md)(?:#[^)]*)?\)")


def discover_docs(only=None):
    out = []
    for p in glob.glob(os.path.join(DOCS, "*.md")):
        n = os.path.basename(p)
        if n.startswith("_") or not n[0].isdigit():
            continue
        if only and not n.startswith(only):
            continue
        out.append(n)
    return sorted(out)


def parse_front_matter(text):
    """极简 YAML front-matter 解析：只取顶层 key，值原样返回（够做字段齐全校验）。"""
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not m:
        return None, "没有 front-matter（首行必须是 ---）"
    body = m.group(1)
    fm = {}
    cur = None
    for raw in body.splitlines():
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        if raw[0] in " \t" and cur:
            # 列表项或续行，不覆盖 key
            continue
        mm = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", raw)
        if mm:
            cur = mm.group(1)
            fm[cur] = mm.group(2).strip()
    return fm, None


def parse_handoff(fm_text, text):
    """从 front-matter 的 handoff 块里解析出 [{anchor, peer, dir}]。

    支持两种写法：
      handoff:
        - anchor: H-X
          peer: FLOW-02
          dir: out
      handoff: ["H-X -> FLOW-02/out"]
    """
    out = []
    # 注意：必须是 [ \t]* 而不是 \s* —— \s 会连换行一起吞掉，
    # 那样块式 handoff 的 `- anchor:` 会被当成 inline 值，整块解析为空。
    m = re.search(r"^handoff:[ \t]*(.*)$", text, re.M)
    if not m:
        return out
    inline = m.group(1).strip()
    if inline and inline not in ("[]", ""):
        for item in re.findall(r"[Hh]-[A-Za-z0-9-]+\s*->\s*FLOW-\d+/(?:in|out)", inline):
            a, rest = item.split("->")
            peer, d = rest.strip().split("/")
            out.append({"anchor": a.strip(), "peer": peer.strip(),
                        "dir": d.strip().lower()})
        return out
    # 块写法
    for bm in re.finditer(
            r"anchor:[ \t]*\"?([Hh]-[A-Za-z0-9-]+)\"?[ \t]*\n[ \t]*"
            r"peer:[ \t]*\"?(FLOW-\d+)\"?[ \t]*\n[ \t]*"
            r"dir:[ \t]*\"?(in|out)\"?", text):
        out.append({"anchor": bm.group(1), "peer": bm.group(2),
                    "dir": bm.group(3).lower()})
    return out


def anchor_table_rows(text):
    """返回第 7 节锚点表的数据行（跳过表头与分隔行）。"""
    rows = []
    in_sec = False
    for raw in text.splitlines():
        if raw.startswith("## "):
            in_sec = "锚点表" in raw
            continue
        if not in_sec or not raw.startswith("|"):
            continue
        if raw.startswith("| 符号") or set(raw) <= set("|- :"):
            continue
        if raw.count("|") < 4:
            continue
        rows.append(raw)
    return rows


def main():
    only = None
    if "--doc" in sys.argv:
        i = sys.argv.index("--doc")
        if i + 1 < len(sys.argv):
            only = sys.argv[i + 1]

    if not os.path.isdir(DOCS):
        print(f"错误：文档目录不存在: {DOCS}")
        return 2
    docs = discover_docs(only)
    if not docs:
        print(f"错误：{DOCS} 下没有可校验的文档（以数字开头、不以 _ 开头）")
        return 2

    # --doc 只过滤「报告对象」，不过滤「handoff 闭合集合」。
    # 否则 A 声明 -> B、B 的回执存在，但 --doc A 时 B 被过滤掉，永远判未闭合。
    report_names = set(docs)
    all_paths = sorted(glob.glob(os.path.join(DOCS, "*.md")))
    closure_texts = {}
    for p_ in all_paths:
        n_ = os.path.basename(p_)
        if n_.startswith("_") or not n_[0].isdigit():
            continue
        closure_texts[n_] = open(p_, encoding="utf-8", errors="replace").read()

    problems = []            # (doc, 类别, 说明)
    rows = []                # 汇总表数据
    handoffs = []            # (doc_id, anchor, peer, dir)
    doc_ids = {}

    for name in docs:
        path = os.path.join(DOCS, name)
        text = open(path, encoding="utf-8", errors="replace").read()
        doc_problems = []

        # ---- 1. front-matter
        fm, err = parse_front_matter(text)
        if err:
            doc_problems.append(("front-matter", err))
            fm = {}
        else:
            missing = [k for k in REQUIRED_FM if k not in fm]
            if missing:
                doc_problems.append(("front-matter", f"缺字段: {', '.join(missing)}"))
            doc_id = fm.get("doc_id", "").strip('"\' ')
            if doc_id:
                doc_ids[doc_id] = name
            for k in ("entry_anchor", "exit_anchor"):
                v = fm.get(k, "")
                if v and v.strip() not in ('""', "''", "[]"):
                    if not re.search(r"@\s*[\w./-]+:\d+", v):
                        doc_problems.append(
                            ("front-matter", f"{k} 不是 `符号 @ 路径:行号` 格式: {v}"))

        doc_id = fm.get("doc_id", "").strip('"\' ') or name
        exempt = doc_id in STRUCTURE_EXEMPT

        # ---- 2. 正文结构
        if exempt:
            if "## 1. " not in text and "## 1." not in text:
                doc_problems.append(("结构", f"豁免文档也必须有第 1 节（{STRUCTURE_EXEMPT[doc_id]}）"))
            if "## 2. " not in text and "## 2." not in text:
                doc_problems.append(("结构", "豁免文档也必须有第 2 节"))
        else:
            for sec in REQUIRED_SECTIONS:
                if not re.search(r"^" + re.escape(sec), text, re.M):
                    doc_problems.append(("结构", f"缺章节 `{sec}`"))

        # 第 2 节必须含 mermaid
        m = re.search(r"^## 2\..*?$(.*?)(?=^## |\Z)", text, re.M | re.S)
        if not m:
            doc_problems.append(("结构", "找不到第 2 节"))
        elif "```mermaid" not in m.group(1):
            doc_problems.append(("结构", "第 2 节没有 ```mermaid``` 图"))

        # ---- 3. 锚点表
        arows = anchor_table_rows(text)
        if not exempt:
            if ANCHOR_TABLE_HEADER not in text:
                doc_problems.append(
                    ("锚点表", f"第 7 节表头不是 `{ANCHOR_TABLE_HEADER}`"))
            elif len(arows) < MIN_ANCHOR_ROWS:
                doc_problems.append(
                    ("锚点表", f"只有 {len(arows)} 行数据行，少于 {MIN_ANCHOR_ROWS}"))

        # ---- 4. handoff
        # 自己的 handoff（用于报告与本文件校验）
        ho = parse_handoff(fm.get("handoff", ""), text)
        for h in ho:
            handoffs.append((doc_id, h["anchor"], h["peer"], h["dir"]))

        # ---- 5. 文档间互链（目标必须存在，不能指向未写的文档）
        for lineno, raw in enumerate(text.splitlines(), 1):
            if raw.lstrip().startswith("```"):
                continue
            for lm in DOC_LINK_RE.finditer(raw):
                target = lm.group(1)
                if target == name:
                    continue
                if not os.path.isfile(os.path.join(DOCS, target)):
                    doc_problems.append(
                        ("互链", f"L{lineno} 指向不存在的文档 `{target}`"))

        rows.append((name, doc_id, len(arows), len(ho), len(doc_problems),
                     "exempt" if exempt else "7 节"))
        for cat, msg in doc_problems:
            problems.append((name, cat, msg))

    # ---- handoff 双向闭合
    # declared 必须是「全部文档」的 handoff 并集，而不是仅本次报告的文档。
    # 否则 --doc A 时，B 对 A 的回执被过滤掉，会误判为未闭合。
    declared = {(d, a, p, dr) for d, a, p, dr in handoffs}
    for n_, t_ in closure_texts.items():
        if n_ in report_names:
            continue          # 已在上面处理过
        fm_, _err = parse_front_matter(t_)
        nid = (fm_ or {}).get("doc_id", "").strip('"\' ') or n_
        for h in parse_handoff((fm_ or {}).get("handoff", ""), t_):
            declared.add((nid, h["anchor"], h["peer"], h["dir"]))
    for doc_id, anchor, peer, direction in sorted(declared):
        if anchor in BROADCAST_ANCHORS:
            continue
        want_dir = "in" if direction == "out" else "out"
        peer_doc_id = peer
        if (peer_doc_id, anchor, doc_id, want_dir) not in declared:
            problems.append(
                (doc_ids.get(doc_id, doc_id), "handoff",
                 f"{doc_id} 声明 {anchor} -> {peer}/{direction}，"
                 f"但 {peer} 没有对应的 {anchor} -> {doc_id}/{want_dir}"))

    # ---- 终端输出
    print(f"\n文档目录: {DOCS}\n")
    print(f"{'文档':<34}{'doc_id':<12}{'锚点行':>7}{'handoff':>8}{'问题':>6}  类型")
    print("-" * 82)
    for name, doc_id, na, nh, np_, kind in rows:
        print(f"{name:<34}{doc_id:<12}{na:>7}{nh:>8}{np_:>6}  {kind}")
    print("-" * 82)
    print(f"共 {len(rows)} 份文档，handoff 声明 {len(handoffs)} 条，"
          f"问题 {len(problems)} 条")

    if problems:
        print("\n问题明细：")
        for name, cat, msg in problems:
            print(f"  [{name}] ({cat}) {msg}")

    out = os.path.join(HERE, "_structure.md")
    with open(out, "w", encoding="utf-8") as f:
        f.write("# 结构与 handoff 校验报告（_structure.md）\n\n")
        f.write("> 由 `plan/verify_structure.py` 机械生成，未使用 LLM。\n\n")
        f.write("## 文档概览\n\n")
        f.write("| 文档 | doc_id | 锚点表数据行 | handoff | 结构类型 | 问题数 |\n")
        f.write("| --- | --- | ---: | ---: | --- | ---: |\n")
        for name, doc_id, na, nh, np_, kind in rows:
            f.write(f"| {name} | {doc_id} | {na} | {nh} | {kind} | {np_} |\n")
        f.write(f"\n共 {len(rows)} 份文档，handoff 声明 {len(handoffs)} 条。\n\n")

        f.write("## handoff 声明\n\n")
        if not handoffs:
            f.write("无。\n")
        else:
            f.write("| 声明方 | anchor | 对端 | 方向 |\n| --- | --- | --- | --- |\n")
            for d, a, p, dr in sorted(handoffs):
                f.write(f"| {d} | `{a}` | {p} | {dr} |\n")

        f.write("\n## 待对端交付的 handoff\n\n")
        pending = []
        for doc_id, anchor, peer, direction in sorted(declared):
            if anchor in BROADCAST_ANCHORS:
                continue
            want_dir = "in" if direction == "out" else "out"
            if (peer, anchor, doc_id, want_dir) not in declared:
                pending.append((doc_id, anchor, peer, direction))
        if not pending:
            f.write("无。所有 handoff 双向闭合。\n")
        else:
            f.write("| 声明方 | anchor | 对端 | 方向 |\n| --- | --- | --- | --- |\n")
            for d, a, p, dr in pending:
                f.write(f"| {d} | `{a}` | {p} | {dr} |\n")

        f.write("\n## 问题清单\n\n")
        if not problems:
            f.write("全部通过。\n")
        else:
            f.write("| 文档 | 类别 | 说明 |\n| --- | --- | --- |\n")
            for name, cat, msg in problems:
                f.write(f"| {name} | {cat} | {msg} |\n")

    print(f"\n报告已写入: {out}")
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
