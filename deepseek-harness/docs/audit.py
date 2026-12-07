#!/usr/bin/env python3
"""Aggregate the exploration docs into `_audit.md`.

Runs the anchor verifier over every `docs/*.md`, then reports per-document
contract compliance: front-matter fields, required sections, handoff anchor ids,
and the counts the plan's acceptance criteria ask for.

Usage:
    python3 audit.py               # write _audit.md and print a summary
    python3 audit.py --check       # print the summary only, write nothing

Exit code: 0 when every document satisfies the contract and every anchor
verifies, 1 otherwise.
"""

from __future__ import annotations

import datetime
import re
import subprocess
import sys
from pathlib import Path

DOCS_DIR = Path(__file__).resolve().parent
# Exploration documents only; generated reports and helper scripts are excluded.
EXPLORE_GLOBS = ("[01][0-9]-*.md",)
PACKAGE_ROOT = DOCS_DIR.parent
REQUIRED_FIELDS = [
    "doc_id", "title", "owner", "status", "confidence", "source_root",
    "source_rev", "scope_in", "scope_out", "entry_anchor", "exit_anchor",
    "handoff", "unverifiable", "conflicts", "open_questions",
]
# Each required section matches any of its accepted headings: a flow whose subject
# is a decision tree or an ordering renders a "判定图"/"关卡顺序图" instead of a
# sequence diagram, and that satisfies the diagram requirement.
REQUIRED_SECTIONS = [
    ("一句话总览", ("一句话总览",)),
    ("图/时序图", ("时序图", "判定图", "关卡顺序图", "流程图", "mermaid")),
    ("分阶段正文", ("分阶段正文",)),
    ("锚点表", ("锚点表",)),
    ("边界说明", ("边界说明",)),
    ("与其他流程的衔接", ("与其他流程的衔接",)),
    ("open_questions", ("open_questions",)),
]
# Frozen handoff ids from plan/00-execution-plan.md §3.
HANDOFF_IDS = {
    "H-BOOT-TO-TREE", "H-PROFILE-TO-BUNDLE", "H-CMD-TO-PROFILE", "H-CTX-TO-PLUGIN",
    "H-CTX-TO-SERVICE", "H-PLUGIN-TO-EFFECT", "H-TREE-TO-AGENT", "H-TURN-TO-LLM",
    "H-TURN-TO-TOOL", "H-TURN-TO-SUBAGENT", "H-TURN-TO-UI", "H-TOOL-TO-PROMPT",
    "H-LOG-TO-PROMPT", "H-LOG-TO-RPC", "H-RPC-TO-CLIENT", "H-SEAM-TO-SANDBOX",
    "H-TOOL-TO-APPROVAL", "H-LOG-TO-PERSIST",
}


def front_matter(text: str) -> tuple[str, str]:
    """Return (front-matter, body) split on the closing `---` line."""
    if not text.startswith("---"):
        return "", text
    end = text.find("\n---", 3)
    if end < 0:
        return "", text
    return text[3:end], text[end + 4:]


def list_items(value: str) -> int:
    """Count entries in one YAML list field, written inline or as a block.

    Only the field's own block counts: `field_value` already stops at the next
    top-level key, so body prose never reaches here.
    """
    stripped = value.strip()
    if not stripped:
        return 0
    if stripped.startswith("[]"):
        return 0
    inline = re.findall(r'"(?:[^"\\]|\\.)*"', stripped)
    if inline and not re.search(r"^\s+-\s", stripped, re.MULTILINE):
        return len(inline)
    return len(re.findall(r"^\s+-\s+\S", stripped, re.MULTILINE))


def field_value(fm: str, name: str) -> str:
    """Extract a top-level front-matter field, including its indented block."""
    pattern = re.compile(rf"^{re.escape(name)}:(.*?)(?=^[A-Za-z_]+:|\Z)", re.MULTILINE | re.DOTALL)
    m = pattern.search(fm)
    return m.group(1) if m else ""


def audit_doc(path: Path) -> tuple[list[str], dict[str, object]]:
    text = path.read_text(encoding="utf-8")
    fm, body = front_matter(text)
    problems: list[str] = []
    if not fm:
        problems.append("missing front-matter")
    for field in REQUIRED_FIELDS:
        if not field_value(fm, field):
            problems.append(f"missing field `{field}`")
    for label, headings in REQUIRED_SECTIONS:
        if not any(heading in body for heading in headings):
            problems.append(f"missing section 「{label}」")
    handoffs = re.findall(r"anchor_id:\s*\"([^\"]+)\"", fm)
    for handoff in handoffs:
        if handoff not in HANDOFF_IDS:
            problems.append(f"unknown handoff id `{handoff}`")
    source_rev = re.search(r"^source_rev:\s*(\S+)", fm, re.MULTILINE)
    if source_rev and source_rev.group(1) != "da0d984253":
        problems.append(f"source_rev is {source_rev.group(1)}, expected da0d984253")
    lines = int(re.search(r"^status:\s*(\S+)", fm, re.MULTILINE).group(1) == "done") if "status:" in fm else 0
    stats = {
        "lines": len(text.splitlines()),
        "status": (re.search(r"^status:\s*(\S+)", fm, re.MULTILINE) or [None, "?"])[1] if "status:" in fm else "?",
        "confidence": (re.search(r"^confidence:\s*(\S+)", fm, re.MULTILINE) or [None, "?"])[1] if "confidence:" in fm else "?",
        "handoffs": len(handoffs),
        "unverifiable": list_items(field_value(fm, "unverifiable")),
        "conflicts": list_items(field_value(fm, "conflicts")),
        "open_questions": list_items(field_value(fm, "open_questions")),
        "done": lines,
    }
    return problems, stats


def run_verifier() -> tuple[str, int]:
    proc = subprocess.run(
        [sys.executable, str(DOCS_DIR / "verify_anchors.py"), *EXPLORE_GLOBS],
        capture_output=True, text=True, cwd=DOCS_DIR,
    )
    return (proc.stdout + proc.stderr).strip(), proc.returncode


def main(argv: list[str]) -> int:
    check_only = "--check" in argv
    # Flow documents only: INDEX.md is navigation and _audit.md is this report.
    docs = sorted(
        p for p in DOCS_DIR.glob("*.md")
        if p.name[:2].isdigit() and not p.name.startswith(("_", "INDEX"))
    )
    if not docs:
        print("no exploration documents found", file=sys.stderr)
        return 2

    rows = []
    all_problems: list[str] = []
    for doc in docs:
        problems, stats = audit_doc(doc)
        for problem in problems:
            all_problems.append(f"{doc.name}: {problem}")
        rows.append((doc, stats))

    verifier_output, verifier_code = run_verifier()
    anchor_total = 0
    anchor_failed = 0
    m = re.search(r"(\d+) anchors in .*?, (\d+) failed", verifier_output)
    if m:
        anchor_total, anchor_failed = int(m.group(1)), int(m.group(2))

    ok = not all_problems and verifier_code == 0
    print(f"{len(docs)} document(s), {anchor_total} anchors, {anchor_failed} anchor failures, "
          f"{len(all_problems)} contract problem(s)")
    for problem in all_problems:
        print(f"  CONTRACT {problem}")
    for line in verifier_output.splitlines():
        if line.startswith("FAIL"):
            print(f"  {line}")
    if check_only:
        return 0 if ok else 1

    today = datetime.datetime.now().astimezone().strftime("%Y-%m-%d %H:%M %Z")
    out = [
        "# 锚点与契约校验报告（_audit.md）",
        "",
        "> 由 `docs/audit.py` 生成，勿手改。重新生成：`python3 docs/audit.py`",
        "",
        f"- 生成时间：{today}",
        "- 源码版本：`da0d984253`（0.2.3-alpha.4）",
        f"- 覆盖文档：{len(docs)} 份",
        f"- 锚点总数：{anchor_total}，失败：{anchor_failed}",
        f"- 契约问题：{len(all_problems)}",
        f"- 结论：{'**通过**' if ok else '**未通过**'}",
        "",
        "## 一、逐文档统计",
        "",
        "| 文档 | status | confidence | 行数 | handoff | unverifiable | conflicts | open_questions |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for doc, stats in rows:
        out.append(
            f"| `{doc.name}` | {stats['status']} | {stats['confidence']} | {stats['lines']} | "
            f"{stats['handoffs']} | {stats['unverifiable']} | {stats['conflicts']} | {stats['open_questions']} |"
        )
    out += ["", "## 二、锚点校验原始输出", "", "```text", verifier_output, "```", ""]
    out += ["## 三、契约问题", ""]
    out += [f"- {problem}" for problem in all_problems] or ["无。"]
    out.append("")
    (DOCS_DIR / "_audit.md").write_text("\n".join(out), encoding="utf-8")
    print(f"wrote {DOCS_DIR / '_audit.md'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
