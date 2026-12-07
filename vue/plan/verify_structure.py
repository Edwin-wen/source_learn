#!/usr/bin/env python3
"""
Vue 源码文档结构 + handoff 双向闭合校验（plan/verify_structure.py）

做三件事（全部机械，零 LLM）：
  1. front-matter：必填字段是否齐、YAML 是否可解析
  2. 正文结构：7 个固定 `## ` 标题是否齐、第 2 节是否含 mermaid、第 7 节表头是否正确
  3. handoff 双向闭合：A 声明 peer=B/out/X，则 B 必须声明 peer=A/in/X

用法：
    python3 plan/verify_structure.py
    python3 plan/verify_structure.py --doc 04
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

# 广播型锚点：单向发出，不要求接收方反向声明
BROADCAST_ANCHORS = {"H-BUILD-ALL"}

# 结构豁免：这两份不是「流程正文」，允许偏离 7 节模板
#   FLOW-00 是路由文档（不产生新结论，无锚点表）
#   FLOW-10 是实验报告（有专门的实验章节）
# handoff 豁免：FLOW-10 是验证者，不参与链路握手，它对 01/02/04 的关系是「验证」不是「handoff」
HANDOFF_EXEMPT = {"FLOW-10"}

STRUCTURE_EXEMPT = {
    "FLOW-00": "路由文档：章节为 总览/时序图/时间线分解/横向对比/衔接/自检问题/目录",
    "FLOW-10": "实验报告：章节为 总览/实验环境与方法/实验清单/差异/复现步骤/衔接/锚点表",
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


def split_front_matter(text):
    """返回 (fm_text, body) ；没有 front-matter 返回 (None, text)"""
    if not text.startswith("---"):
        return None, text
    m = re.match(r"^---\r?\n(.*?)\r?\n---\r?\n", text, re.S)
    if not m:
        return None, text
    return m.group(1), text[m.end():]


def parse_fm(fm):
    """极简 YAML 解析：只处理本契约用到的扁平 key、列表、以及 handoff 的 list-of-dict。
    够用即可，不追求通用。"""
    data = {}
    cur_key = None
    cur_item = None
    for raw in fm.splitlines():
        line = raw.rstrip()
        if not line.strip() or line.strip().startswith("#"):
            continue
        # 顶层 key
        m = re.match(r"^([A-Za-z_][\w]*):\s*(.*)$", line)
        if m and not line.startswith(" "):
            key, val = m.group(1), m.group(2).strip()
            cur_key = key
            if val == "":
                data[key] = []
            elif val.startswith("[") and val.endswith("]"):
                inner = val[1:-1].strip()
                data[key] = [x.strip().strip("\"'") for x in inner.split(",")] if inner else []
            else:
                data[key] = val.strip("\"'")
            cur_item = None
            continue
        if cur_key is None:
            continue
        s = line.strip()
        # handoff 的 "- peer: X" 或 "- key: val"
        m = re.match(r"^-\s+([A-Za-z_][\w]*):\s*(.*)$", s)
        if m:
            cur_item = {m.group(1): m.group(2).strip().strip("\"'")}
            data[cur_key].append(cur_item)
            continue
        # 续行的 "    key: val"
        m = re.match(r"^([A-Za-z_][\w]*):\s*(.*)$", s)
        if m and isinstance(cur_item, dict) and isinstance(data.get(cur_key), list):
            cur_item[m.group(1)] = m.group(2).strip().strip("\"'")
            continue
        # 列表项 "  - \"xxx\""
        m = re.match(r"^-\s+(.*)$", s)
        if m and isinstance(data.get(cur_key), list):
            data[cur_key].append(m.group(1).strip().strip("\"'"))
    return data


def collect_handoffs(docs_data):
    """返回 {(peer_pair): set(anchor_ids)} 以及问题列表"""
    declared = []   # (owner_doc, doc_id, peer, direction, anchor_id)
    for name, d in docs_data.items():
        doc_id = d.get("doc_id", "?")
        hs = d.get("handoff") or []
        if not isinstance(hs, list):
            continue
        for h in hs:
            if not isinstance(h, dict):
                continue
            declared.append((
                name, doc_id,
                h.get("peer", "").strip(),
                h.get("direction", "").strip(),
                h.get("anchor_id", "").strip().strip("\"'"),
            ))
    return declared


def main():
    only = None
    if "--doc" in sys.argv:
        i = sys.argv.index("--doc")
        if i + 1 < len(sys.argv):
            only = sys.argv[i + 1]

    # 注意：--doc 只影响「报告/结构检查的范围」，不影响 handoff 闭合的对端查找。
    # 闭合校验必须能看到全量文档，否则单文档模式会把所有对端误报成「未交付」。
    all_names = discover_docs(None)
    names = discover_docs(only)
    if not names:
        print(f"错误：{DOCS} 下没有可校验的文档")
        return 2

    problems = []
    pending = []
    docs_data = {}
    all_docs_data = {}
    stats = []

    for name in names:
        path = os.path.join(DOCS, name)
        text = open(path, encoding="utf-8", errors="replace").read()
        fm, body = split_front_matter(text)

        if fm is None:
            problems.append(f"[{name}] 缺少 front-matter（文件必须以 --- 开头）")
            continue
        data = parse_fm(fm)
        docs_data[name] = data

        doc_id = data.get("doc_id", "?")
        exempt = doc_id in STRUCTURE_EXEMPT

        # 1) 必填字段
        for key in REQUIRED_FM:
            if key not in data:
                problems.append(f"[{name}] front-matter 缺字段: {key}")

        # 2) 正文结构（豁免文档只检查「有一句总览」和「第 2 节是时序图」）
        if exempt:
            if not re.search(r"^## 1\. ", body, re.M):
                problems.append(f"[{name}] 缺第 1 节总览")
            if not re.search(r"^## 2\..*?(?=^## 3\.)", body, re.S | re.M):
                problems.append(f"[{name}] 缺第 2 节")
            elif "```mermaid" not in re.search(r"^## 2\..*?(?=^## 3\.)", body, re.S | re.M).group(0):
                problems.append(f"[{name}] 第 2 节没有 ```mermaid 代码块")
        else:
            for sec in REQUIRED_SECTIONS:
                if not re.search(r"^" + re.escape(sec), body, re.M):
                    problems.append(f"[{name}] 缺章节: {sec}")

        # 第 2 节含 mermaid（豁免文档已在上面单独检查）
        if not exempt:
            m2 = re.search(r"^## 2\..*?(?=^## 3\.)", body, re.S | re.M)
            if m2 and "```mermaid" not in m2.group(0):
                problems.append(f"[{name}] 第 2 节没有 ```mermaid 代码块")

        # 第 7 节表头
        m7 = re.search(r"^## 7\..*", body, re.S | re.M)
        if exempt:
            anchors = len(re.findall(r"^\|[^|\n]+\|\s*`?[^|`]*?:\d+", body, re.M))
        elif m7:
            seg = m7.group(0)
            if not re.search(r"\|\s*符号\s*\|\s*文件\s*[:：]\s*行号\s*\|", seg):
                problems.append(f"[{name}] 第 7 节表头不是 `| 符号 | 文件:行号 | 作用 |`")
            anchors = len(re.findall(r"^\|[^|\n]+\|\s*`?[^|`]*?:\d+", seg, re.M))
        else:
            anchors = 0

        body_lines = body.count("\n") + 1
        stats.append((name, body_lines, anchors,
                      data.get("status", "?"), data.get("confidence", "?")))

    # 3) handoff 双向闭合：对端查询用全量文档，避免 --doc 模式误判
    all_docs_data = dict(docs_data)
    for name in all_names:
        if name in all_docs_data:
            continue
        text = open(os.path.join(DOCS, name), encoding="utf-8", errors="replace").read()
        fm, _ = split_front_matter(text)
        if fm is None:
            continue
        all_docs_data[name] = parse_fm(fm)

    declared = collect_handoffs(docs_data)
    by_doc = {d.get("doc_id", "?"): (n, d) for n, d in all_docs_data.items()}

    def find_peer(peer_id):
        return by_doc.get(peer_id)

    for name, doc_id, peer, direction, anchor in declared:
        if doc_id in HANDOFF_EXEMPT:
            continue
        if not peer or not anchor:
            problems.append(f"[{name}] handoff 条目缺 peer 或 anchor_id: {peer}/{anchor}")
            continue
        if direction not in ("in", "out", "both"):
            problems.append(f"[{name}] handoff direction 非法: {direction}")
            continue
        if peer not in by_doc:
            pending.append(f"[{name}] handoff 对端 {peer} 尚未交付")
            continue
        if anchor in BROADCAST_ANCHORS:
            continue
        # 反查
        pname, pdata = by_doc[peer]
        found = False
        for h in (pdata.get("handoff") or []):
            if not isinstance(h, dict):
                continue
            if h.get("peer", "").strip() != doc_id:
                continue
            if h.get("anchor_id", "").strip().strip("\"'") != anchor:
                continue
            want = {"in": "out", "out": "in", "both": "both"}[direction]
            if h.get("direction", "").strip() in (want, "both"):
                found = True
                break
        if not found:
            problems.append(
                f"[{name}] handoff 未闭合: 本文件声明 peer={peer} {direction} {anchor}，"
                f"但 {pname} 没有对应的 {anchor} 反向声明"
            )

    # ---- 输出
    print(f"\n文档目录: {DOCS}\n")
    print(f"{'文档':<38}{'正文行':>7}{'锚点行':>7}  status / confidence")
    print("-" * 78)
    for name, lines, anchors, status, conf in stats:
        print(f"{name:<38}{lines:>7}{anchors:>7}  {status} / {conf}")
    print("-" * 78)
    print(f"共 {len(stats)} 份文档；handoff 声明 {len(declared)} 条\n")

    if pending:
        print(f"待对端交付的 handoff（{len(pending)} 条，不算失败）：")
        for p_ in pending:
            print(f"  - {p_}")
        print()

    if problems:
        print(f"发现 {len(problems)} 个问题：")
        for p in problems:
            print(f"  - {p}")
    else:
        print("结构与 handoff 校验全部通过（对账见上方待交付清单）。")

    # 写报告
    out = os.path.join(HERE, "_structure.md")
    with open(out, "w", encoding="utf-8") as f:
        f.write("# 结构与 handoff 校验报告（_structure.md）\n\n")
        f.write("> 由 `plan/verify_structure.py` 机械生成，未使用 LLM。\n\n")
        f.write("## 文档概览\n\n")
        f.write("| 文档 | 正文行 | 锚点行 | status | confidence |\n| --- | ---: | ---: | --- | --- |\n")
        for name, lines, anchors, status, conf in stats:
            f.write(f"| {name} | {lines} | {anchors} | {status} | {conf} |\n")
        f.write(f"\n共 {len(stats)} 份文档，handoff 声明 {len(declared)} 条。\n\n")
        f.write("## 待对端交付的 handoff\n\n")
        if not pending:
            f.write("无。\n")
        else:
            for p_ in pending:
                f.write(f"- {p_}\n")
        f.write("\n## 问题清单\n\n")
        if not problems:
            f.write("全部通过。\n")
        else:
            for p in problems:
                f.write(f"- {p}\n")
    print(f"\n报告已写入: {out}")
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
