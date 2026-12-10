#!/usr/bin/env python3
"""Mechanical anchor verification for source_learn/v8 docs.

Every anchor in an exploration doc must name a symbol that really appears in the
V8 source tree at the recorded file:line. The script re-reads the source on disk
and reports mismatches; it never trusts a doc's own claims.

Canonical anchor syntax (anywhere outside fenced code blocks):

    `Symbol @ src/execution/tiering-manager.cc:602`        inline form
    `Symbol @ src/heap/heap.cc:1339-1360`                  line range
    | `Symbol` | `src/heap/heap.cc:1339` | 说明 |           anchor-table row

Fenced code blocks (```) are skipped on purpose: prompt templates and YAML
samples contain placeholder anchors that are not real references.

A symbol passes when its full text (or, failing that, its last component) is
found on the anchored line within a one-line drift window.

Usage:
    python3 verify_anchors.py                 # verify every docs/*.md
    python3 verify_anchors.py 01-*.md         # verify selected docs
    python3 verify_anchors.py '../plan/*.md'  # also verify plans
    python3 verify_anchors.py --list          # list parsed anchors only
    python3 verify_anchors.py --strict        # zero drift window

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
SOURCE_ROOT = DOCS_DIR.parents[2] / "v8"

EXTS = r"(?:cc|h|tq|py|gn|gni|md|js|inc|status|json|yaml|yml)"

# Symbol characters cover qualified names, macros, operators and templates.
ANCHOR_RE = re.compile(
    r"`?(?P<symbol>[\w:.~$#<>/'*\"-]+)"
    r"\s*@\s*`?"
    r"(?P<path>[\w./@+-]+?\." + EXTS + r")"
    r":(?P<line>\d+)(?:-(?P<end>\d+))?"
    r"`?"
)

MAX_SYMBOL_DRIFT = 1

CELL_RE = re.compile(r"`([^`]+)`")
LOCATION_RE = re.compile(
    r"^(?P<path>[\w./@+-]+?\." + EXTS + r"):(?P<line>\d+)(?:-(?P<end>\d+))?$"
)


def parse_table_row(text: str) -> list[tuple[str, str, int, int]]:
    """Extract (symbol, path, start, end) from one Markdown table row."""
    if not text.lstrip().startswith("|"):
        return []
    cells = [c.strip() for c in CELL_RE.findall(text)]
    locations = []
    for cell in cells:
        m = LOCATION_RE.match(cell)
        if m:
            locations.append(
                (m.group("path"), int(m.group("line")), int(m.group("end") or m.group("line")))
            )
            continue
        # Inline form inside a table cell: `Symbol @ path:123`.
        for m2 in ANCHOR_RE.finditer(cell):
            locations.append(
                (
                    m2.group("path"),
                    int(m2.group("line")),
                    int(m2.group("end") or m2.group("line")),
                )
            )
    if not locations:
        return []
    # Skip location cells, inline-anchor cells, bare numbers and handoff ids
    # (`H-FOO-BAR`), so `| H-X | … | `Sym` | `path:1` |` picks `Sym`.
    candidates = [
        c
        for c in cells
        if not LOCATION_RE.match(c)
        and "@" not in c
        and not c.isdigit()
        and not re.fullmatch(r"H-[A-Z0-9-]+", c)
    ]
    if not candidates:
        return []
    symbol = candidates[0]
    return [(symbol, path, start, end) for path, start, end in locations]


def iter_content_lines(path: Path):
    """Yield (lineno, text) skipping fenced code blocks."""
    in_fence = False
    for lineno, text in enumerate(_unwrap_md_links(path.read_text(encoding="utf-8")).splitlines(), 1):
        if text.lstrip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        yield lineno, text


def parse_doc(path: Path) -> list[tuple[int, str, str, int, int]]:
    anchors: list[tuple[int, str, str, int, int]] = []
    for lineno, text in iter_content_lines(path):
        for m in ANCHOR_RE.finditer(text):
            symbol = m.group("symbol").strip()
            symbol = re.sub(r"\s*\((?:x64|arm64|ia32|arm|riscv|s390|ppc|loong64|mips64)\)$", "", symbol)
            anchor = (
                lineno,
                symbol,
                m.group("path"),
                int(m.group("line")),
                int(m.group("end") or m.group("line")),
            )
            if anchor not in anchors:
                anchors.append(anchor)
        for symbol, rel_path, start, end in parse_table_row(text):
            anchor = (lineno, symbol, rel_path, start, end)
            if anchor not in anchors:
                anchors.append(anchor)
    return anchors


def needles(symbol: str) -> list[str]:
    """Candidate search strings, strongest first."""
    raw = symbol.strip().strip("`").strip()
    out = []
    if raw:
        out.append(raw)
        # `Foo::Bar` -> `Bar`; `v8::Isolate::New` -> `New`
        if "::" in raw:
            out.append(raw.split("::")[-1])
        # `v8_executable("d8")` -> `v8_executable` ; `int main` -> `main`
        token = re.sub(r"\(.*\)$", "", raw).strip().strip("\"'")
        if token and token not in out:
            out.append(token)
        last = re.split(r"[\s.:<>()\"']+", token)[-1] if token else ""
        if last and last not in out:
            out.append(last)
    return [n for n in out if n]


def symbol_on_line(symbol: str, lines: list[str], start: int, end: int, drift: int) -> bool:
    lo = max(0, start - 1 - drift)
    hi = min(len(lines), end + drift)
    window = lines[lo:hi]
    for needle in needles(symbol):
        if any(needle in line for line in window):
            return True
    return False


def verify(docs: list[Path], drift: int) -> tuple[int, list[str]]:
    total = 0
    failures: list[str] = []
    for doc in docs:
        for doc_line, symbol, rel_path, start, end in parse_doc(doc):
            total += 1
            target = SOURCE_ROOT / rel_path
            label = f"{doc.name}:{doc_line} {symbol} @ {rel_path}:{start}"
            if not target.is_file():
                failures.append(f"{label} -> missing file {rel_path}")
                continue
            try:
                lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
            except OSError as exc:
                failures.append(f"{label} -> unreadable: {exc}")
                continue
            if start < 1 or end > len(lines):
                failures.append(f"{label} -> line {start}-{end} outside file (1-{len(lines)})")
                continue
            if not symbol_on_line(symbol, lines, start, end, drift):
                got = lines[start - 1].strip()[:90] if start <= len(lines) else ""
                failures.append(f"{label} -> symbol not found (line reads: {got})")
    return total, failures


def main(argv: list[str]) -> int:
    drift = 0 if "--strict" in argv else MAX_SYMBOL_DRIFT
    if "--list" in argv:
        for doc in sorted(DOCS_DIR.glob("*.md")):
            for doc_line, symbol, rel_path, start, _end in parse_doc(doc):
                print(f"{doc.name}:{doc_line}\t{symbol}\t{rel_path}:{start}")
        return 0

    patterns = [a for a in argv if not a.startswith("-")]
    if patterns:
        docs = [p for pat in patterns for p in sorted(DOCS_DIR.glob(pat))]
    else:
        # `_`-prefixed files (e.g. `_audit.md`, `_seed-anchors.md`) are machine
        # generated reports, not exploration docs: skip them by default so the
        # audit does not count its own table as anchors.
        docs = sorted(p for p in DOCS_DIR.glob("*.md") if not p.name.startswith("_"))
    if not docs:
        print("no documents matched", file=sys.stderr)
        return 2

    total, failures = verify(docs, drift)
    for failure in failures:
        print(f"FAIL {failure}")
    checked = ", ".join(d.name for d in docs)
    ok = total - len(failures)
    print(f"\n{total} anchors in {len(docs)} doc(s) [{checked}], {ok} ok, {len(failures)} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
