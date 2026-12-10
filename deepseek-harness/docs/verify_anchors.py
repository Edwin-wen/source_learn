#!/usr/bin/env python3
"""Mechanical anchor verification for source_learn/deepseek-harness docs.

Every anchor in an exploration doc must name a symbol that really appears in the
source tree at the recorded file:line. The script re-reads the source on disk and
reports mismatches; it never trusts a doc's own claims.

Recognized anchor forms:

    `Symbol @ path/to/file.ts:123`            inline, one symbol
    `Symbol @ path/to/file.ts:123-456`        inline, line range
    | `Symbol` | `path/file.ts:123` | note |  table row, one symbol
    | `Symbol` | note with `Other` | `path/file.ts:123` |  table row, several candidates

A table row passes when *any* backticked cell in it appears on the anchored line,
so a description cell that happens to be backticked cannot cause a false failure,
while a row whose every candidate is absent still fails. Symbols must be
repo-relative paths: a bare `plugin.ts:94` is prose shorthand, not an anchor.

Drift tolerance: the symbol may appear within one line of the recorded anchor,
because documents record measured line numbers and upstream edits shift them.

Usage:
    python3 verify_anchors.py                 # verify every docs/*.md
    python3 verify_anchors.py 03-*.md         # verify selected docs
    python3 verify_anchors.py '../plan/*.md'  # also verify plans
    python3 verify_anchors.py --list          # list parsed anchors only

Exit code: 0 all verified, 1 any failure, 2 usage error.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path


def _unwrap_md_links(text):
    """Docs may wrap a source anchor in a markdown link for editor
    click-through:  [`path:line`](rel/path#Lline).  Strip the wrapper so the
    anchor text is read exactly as before the links were introduced."""
    text = re.sub(r"\[([^\[\]\n|]*)\]\(([^()\s]*)\)", r"\1", text)
    return text.replace("\\`", "`")


DOCS_DIR = Path(__file__).resolve().parent
SOURCE_ROOT = DOCS_DIR.parents[2] / "deepseek-harness"

MAX_SYMBOL_DRIFT = 1  # symbol must appear within the anchor line +/- this window

# Repo-relative source paths only, rooted at a real top-level directory. Prose
# shorthand such as `.../index.ts` or `sandbox-policy/index.ts` is not an anchor.
TOP_LEVEL = (
    "packages|apps|vendor|scripts|docs|python|native|snapshots|benchmarks|website|"
    "sys|\\.agents|\\.github"
)
PATH_PATTERN = r"(?:" + TOP_LEVEL + r")/[A-Za-z0-9_.@-]+(?:/[A-Za-z0-9_.@-]+)*\.(?:ts|tsx|py|json|yml|yaml|md)"

# Inline anchor inside one backticked span: `Symbol @ path/file.ts:123`.
# Anchors are backticked by contract, which keeps prose like `回调 @ …` out.
INLINE_RE = re.compile(
    r"`(?P<symbol>[A-Za-z0-9_$:.~#<>/'*-]+)\s+@\s+(?P<path>" + PATH_PATTERN + r"):(?P<line>\d+)(?:-(?P<end>\d+))?`"
)
# Loose body forms: `Symbol` @ path:line, and `Symbol`（`path:line`） / `Symbol`(`path:line`).
# Exploration prose interleaves these with backticked locations, so both are anchors.
LOOSE_AT_RE = re.compile(
    r"`(?P<symbol>[A-Za-z0-9_$:.~#<>/'*-]+)`\s*@\s*`?(?P<path>" + PATH_PATTERN + r")`?:`?(?P<line>\d+)(?:-(?P<end>\d+))?"
)
PAREN_RE = re.compile(
    r"`(?P<symbol>[A-Za-z0-9_$:.~#<>/'*-]+)`\s*[（(]\s*`(?P<path>" + PATH_PATTERN + r"):(?P<line>\d+)(?:-(?P<end>\d+))?`\s*[）)]"
)
# Mermaid node labels: X["Symbol<br/>path/file.ts:123"].
MERMAID_RE = re.compile(
    r"\[\"(?P<symbol>[A-Za-z0-9_$:.~#<>/'*-]+)<br\s*/?>(?P<path>" + PATH_PATTERN + r"):(?P<line>\d+)(?:-(?P<end>\d+))?\"\]"
)
# Contract front-matter form: `Symbol` @ `path/file.ts:123`.
SPLIT_RE = re.compile(
    r"`(?P<symbol>[A-Za-z0-9_$:.~#<>/'*-]+)`\s+@\s+`(?P<path>" + PATH_PATTERN + r"):(?P<line>\d+)(?:-(?P<end>\d+))?`"
)
CELL_RE = re.compile(r"`([^`]+)`")
# Front-matter anchors: entry_anchor / exit_anchor / handoff `to:` are YAML scalars
# holding `Symbol` @ `path:line`. They are the document's declared endpoints, so a
# wrong one misleads every reader who starts from the front matter.
YAML_ANCHOR_RE = re.compile(
    r"^\s*(?:-\s+)?(?:entry_anchor|exit_anchor|to|code):\s*\"?`?(?P<symbol>[A-Za-z0-9_$:.~#<>/'*-]+)`?"
    r"\s+@\s+`?(?P<path>" + PATH_PATTERN + r"):(?P<line>\d+)(?:-(?P<end>\d+))?"
)
LOCATION_RE = re.compile(
    r"^(?P<path>" + PATH_PATTERN + r"):(?P<line>\d+)(?:-(?P<end>\d+))?$"
)

# Prose words that can precede `@ path:line` without naming a symbol.
STOPWORDS = {
    "jsdoc", "see", "line", "lines", "file", "path", "here", "since", "at",
    "cf", "note", "readme", "header", "comment", "export", "default",
}


def is_symbol(candidate: str) -> bool:
    """Reject prose, numerals, bare filenames, and directory references."""
    name = candidate.strip().strip("`")
    if not name or not any(ch.isalpha() for ch in name):
        return False
    if name.lower() in STOPWORDS:
        return False
    if re.search(r"\.(?:ts|tsx|py|md|json|ya?ml)$", name):
        return False
    if name.endswith("/") or any(ch in name for ch in "*?[]{}"):
        return False
    if " " in name or any(ch in name for ch in "&|<>"):
        return False
    # `package.json:145` is a location, not a symbol.
    if re.search(r":\d+(-\d+)?$", name):
        return False
    return True


def parse_doc(path: Path) -> list[tuple[int, tuple[str, ...], str, int, int]]:
    """Return (doc_line, candidate_symbols, rel_path, start, end) for one doc."""
    anchors = []
    for lineno, text in enumerate(_unwrap_md_links(path.read_text(encoding="utf-8")).splitlines(), 1):
        matches = (list(SPLIT_RE.finditer(text)) + list(INLINE_RE.finditer(text))
                   + list(LOOSE_AT_RE.finditer(text)) + list(PAREN_RE.finditer(text))
                   + list(MERMAID_RE.finditer(text)))
        for m in matches:
            symbol = re.sub(r"\s*\((?:ts|tsx|py|c\+\+|js)\)$", "", m.group("symbol").strip())
            if not is_symbol(symbol):
                continue
            anchors.append(
                (lineno, (symbol,), m.group("path"), int(m.group("line")), int(m.group("end") or m.group("line")))
            )
        for m in YAML_ANCHOR_RE.finditer(text):
            symbol = m.group("symbol").strip()
            if is_symbol(symbol):
                anchor = (lineno, (symbol,), m.group("path"), int(m.group("line")), int(m.group("end") or m.group("line")))
                if anchor not in anchors:
                    anchors.append(anchor)
        anchor = parse_table_row(text)
        if anchor is not None:
            candidates, rel_path, start, end = anchor
            anchors.append((lineno, candidates, rel_path, start, end))
    return anchors


def parse_table_row(text: str) -> tuple[tuple[str, ...], str, int, int] | None:
    """Extract one anchor from a canonical Markdown anchor-table row.

    Two shapes qualify:
      `| 12 | `Symbol` | `path/file.ts:123` | note |`   numbered table, symbol in cell 2
      `| `Symbol` | `path/file.ts:123` | note |`       two-cell form

    Everything else is treated as prose: decision tables that cite several
    locations in an evidence column would otherwise be paired with a command
    string and report a failure that says nothing about the document.
    """
    if not text.lstrip().startswith("|"):
        return None
    raw_cells = [c.strip() for c in text.strip().strip("|").split("|")]
    if len(raw_cells) < 2:
        return None
    cells = [c.strip("`").strip() if c.startswith("`") and c.endswith("`") else c for c in raw_cells]

    locations = [(i, c) for i, c in enumerate(cells) if LOCATION_RE.match(c)]
    if len(locations) != 1:
        return None
    location_index, location = locations[0]
    m = LOCATION_RE.match(location)
    assert m is not None

    if raw_cells[0].isdigit():
        symbol_index = 1
    elif location_index == 1 and raw_cells[0].startswith("`"):
        symbol_index = 0
    else:
        return None
    if symbol_index >= len(raw_cells) or not raw_cells[symbol_index].startswith("`"):
        return None
    # A cell may cite two adjacent symbols (`tool-subagent` `apply`); accept each,
    # so the row is verified instead of silently skipped.
    candidates = tuple(s for s in CELL_RE.findall(raw_cells[symbol_index]) if is_symbol(s))
    if not candidates:
        return None
    return (
        candidates,
        m.group("path"),
        int(m.group("line")),
        int(m.group("end") or m.group("line")),
    )


def symbol_on_line(candidate: str, lines: list[str], start: int, end: int) -> bool:
    """True when the candidate's last name component appears in the anchored range."""
    needle = candidate.split("::")[-1].split(".")[-1]
    needle = re.sub(r"\(.*\)$", "", needle).strip().strip("'\"")
    if not needle:
        return False
    lo = max(0, start - 1 - MAX_SYMBOL_DRIFT)
    hi = min(len(lines), end + MAX_SYMBOL_DRIFT)
    return any(needle in line for line in lines[lo:hi])


def verify(docs: list[Path]) -> tuple[int, list[str]]:
    total = 0
    failures: list[str] = []
    for doc in docs:
        for doc_line, candidates, rel_path, start, end in parse_doc(doc):
            total += 1
            label = f"{doc.name}:{doc_line} {' | '.join(candidates)} @ {rel_path}:{start}"
            target = SOURCE_ROOT / rel_path
            if not target.is_file():
                failures.append(f"{label} -> missing file {rel_path}")
                continue
            try:
                lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
            except OSError as exc:  # unreadable file is a doc defect, not a crash
                failures.append(f"{label} -> unreadable: {exc}")
                continue
            if start < 1 or end > len(lines):
                failures.append(f"{label} -> line {start}-{end} outside file (1-{len(lines)})")
                continue
            if not any(symbol_on_line(c, lines, start, end) for c in candidates):
                failures.append(f"{label} -> none of the recorded symbols appear on the line")
    return total, failures


def main(argv: list[str]) -> int:
    if "--list" in argv:
        for doc in sorted(DOCS_DIR.glob("*.md")):
            for doc_line, candidates, rel_path, start, _end in parse_doc(doc):
                print(f"{doc.name}:{doc_line}\t{'|'.join(candidates)}\t{rel_path}:{start}")
        return 0

    patterns = [a for a in argv if not a.startswith("-")]
    if patterns:
        # Patterns resolve against this package root so `../plan/*.md` also works.
        docs = [p for pat in patterns for p in sorted(DOCS_DIR.glob(pat))]
    else:
        # Generated reports carry verbatim copies of anchors already checked.
        docs = sorted(p for p in DOCS_DIR.glob("*.md") if not p.name.startswith("_"))
    if not docs:
        print("no documents matched", file=sys.stderr)
        return 2

    total, failures = verify(docs)
    for failure in failures:
        print(f"FAIL {failure}")
    checked = ", ".join(d.name for d in docs)
    print(f"\n{total} anchors in {len(docs)} doc(s) [{checked}], {len(failures)} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
