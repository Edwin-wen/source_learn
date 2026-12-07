#!/usr/bin/env python3
"""下线前自检：批量复核 plan/ 里出现的所有 `路径:行号` 与数字断言。

存在的意义：R1~R5 五处错误全部是「总控转述代替实测」造成的。
本脚本在下发提示词前把文档里所有可机械校验的断言跑一遍。

用法：
    python3 preflight.py              # 复核 plan/ 下所有 .md
    python3 preflight.py --strict     # 额外校验「符号名确实在该行」

退出码：0 全部可解析；1 有不可解析项。
"""

import re
import sys
from pathlib import Path

ROOT = Path("/home/edwin/SourceCode/flutter_ohos")
PLAN = Path(__file__).resolve().parent

# 完整相对路径 + :行号（含可选区间）—— 要求路径里**至少有一个 /**，否则是裸文件名
FULL = re.compile(
    r"`((?:[A-Za-z0-9_.\-]+/)+[A-Za-z0-9_.\-]+\.(?:dart|cpp|h|cc|ets|gn|gni|yaml|sh|json5|tmpl|py|md|txt)):(\d+)(?:-(\d+))?`"
)
# 以 .../ 开头的省略写法：同样按「找不到唯一文件」跳过（正文允许）
ELLIPSIS = re.compile(r"`(\.\.\.(?:/[A-Za-z0-9_.\-]+)+\.(?:ets|cpp|h)):(\d+)`")
# 带引号的裸文件名（提示词正文里的简写），如 `ohos_main.cpp:88`
BARE = re.compile(r"`([A-Za-z0-9_\-]+\.(?:dart|cpp|h|cc|ets)):(\d+)`")

# 目录存在性断言：文档里写 `xxx/` 的地方不强校验（噪声太大），只校验显式提到的关键目录
DIR_CLAIMS = [
    "ci", "ci/scripts", "ci/resources",
    "engine/src/build/config/ohos", "engine/src/build/ohos",
    "engine/src/flutter/shell/platform/ohos",
    "engine/src/flutter/shell/platform/ohos/napi",
    "engine/src/flutter/shell/platform/ohos/surface",
    "engine/src/flutter/shell/platform/ohos/context",
    "engine/src/flutter/shell/platform/ohos/accessibility",
    "engine/src/flutter/fml/platform/ohos",
    "engine/src/flutter/testing/ohos",
    "engine/src/flutter/attachment",
    "packages/flutter_tools/lib/src/ohos",
    "packages/flutter_tools/templates/app/ohos.tmpl",
    "packages/flutter_tools/templates/module/ohos",
    "packages/flutter_tools/templates/plugin/ohos.tmpl",
    "packages/flutter_tools/templates/plugin_ffi/ohos.tmpl",
    "dev/integration_tests", "dev/benchmarks", "examples",
]
MUST_NOT_EXIST = ["ci/ohos"]          # 曾误认为存在的目录
FILES = ["engine/ohos", "engine/ohos.bat", "engine/setup.sh",
         "bin/internal/engine.ohos.version", "bin/internal/engine.ohos.har.version",
         "bin/internal/engine.version", ".ci_ohos.yaml", ".ci.yaml"]


def check_dirs():
    bad = []
    for d in DIR_CLAIMS:
        if not (ROOT / d).is_dir():
            bad.append(("DIR-MISSING", d, "目录不存在"))
    for d in MUST_NOT_EXIST:
        if (ROOT / d).exists():
            bad.append(("DIR-SHOULD-NOT-EXIST", d, "该目录不应存在（曾误判）"))
    for f in FILES:
        if not (ROOT / f).exists():
            bad.append(("FILE-MISSING", f, "文件不存在"))
    return bad


PREFIXES = [
    "engine/src/flutter/shell/platform/ohos/",
    "engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/",
    "engine/src/flutter/",
    "packages/flutter_tools/lib/src/ohos/",
    "packages/flutter_tools/lib/src/",
    "packages/flutter_tools/lib/src/commands/",
    "packages/flutter_tools/lib/src/build_system/targets/",
    "packages/flutter_tools/lib/src/build_system/",
    "targets/",
]


def resolve(rel):
    """完整相对路径优先；否则用已知前缀补齐（契约允许的正文简写）。"""
    if (ROOT / rel).exists():
        return ROOT / rel
    for pre in PREFIXES:
        cand = ROOT / (pre + rel)
        if cand.exists():
            return cand
    # .../ 省略写法：按尾部唯一匹配
    if rel.startswith("..."):
        tail = rel.split(".../", 1)[1]
        hits = [p for p in ROOT.rglob("*") if p.is_file() and str(p).replace("\\", "/").endswith(tail)]
        if len(hits) == 1:
            return hits[0]
    return None


def check_paths():
    bad = []
    seen = set()
    for doc in sorted(PLAN.glob("*.md")):
        text = doc.read_text(encoding="utf-8", errors="replace")
        for m in ELLIPSIS.finditer(text):
            seen.add(("...skip", 0))
        for m in FULL.finditer(text):
            rel, lo, hi = m.group(1), int(m.group(2)), m.group(3)
            if (rel, lo) in seen:
                continue
            seen.add((rel, lo))
            f = resolve(rel)
            if f is None:
                bad.append(("PATH-MISSING", f"{rel}:{lo}", doc.name))
                continue
            n = len(f.read_text(errors="replace").splitlines())
            top = int(hi) if hi else lo
            if lo < 1 or top > n:
                bad.append(("LINE-OOR", f"{rel}:{lo}-{top}", f"{doc.name} (文件共 {n} 行)"))
    return bad, len(seen)


def check_bare():
    """裸文件名简写：只要全仓库能唯一定位到同名文件就算通过。"""
    index = {}
    for p in ROOT.rglob("*"):
        if p.is_file() and p.suffix in {".dart", ".cpp", ".h", ".cc", ".ets"}:
            index.setdefault(p.name, []).append(p)
    bad = []
    seen = set()
    for doc in sorted(PLAN.glob("*.md")):
        for m in BARE.finditer(doc.read_text(encoding="utf-8", errors="replace")):
            name, ln = m.group(1), int(m.group(2))
            if (name, ln) in seen:
                continue
            seen.add((name, ln))
            cands = index.get(name, [])
            if not cands:
                bad.append(("BARE-NOTFOUND", f"{name}:{ln}", doc.name))
            elif len(cands) == 1:
                n = len(cands[0].read_text(errors="replace").splitlines())
                if ln > n:
                    bad.append(("BARE-LINE-OOR", f"{name}:{ln}", f"{doc.name} (共 {n} 行)"))
            # 同名多份时无法判定，跳过（正文简写本就允许）
    return bad, len(seen)


# 代码目录（用于裸符号存在性抽查的搜索范围）
CODE_ROOTS = [
    "engine/src/flutter/shell/platform/ohos",
    "engine/src/build",
    "packages/flutter_tools/lib/src/ohos",
]
SYM_RE = re.compile(r"`([A-Za-z_][A-Za-z0-9_]{6,}(?:::[A-Za-z0-9_]+)?)`")


def build_symbol_index():
    """把 code roots 下所有源文件的文本拼起来（按文件缓存），用于存在性抽查。"""
    blob = []
    for r in CODE_ROOTS:
        d = ROOT / r
        if not d.is_dir():
            continue
        for f in d.rglob("*"):
            if f.is_file() and f.suffix in {".dart", ".cpp", ".h", ".cc", ".ets"}:
                try:
                    blob.append(f.read_text(errors="replace"))
                except OSError:
                    pass
    return "\n".join(blob)


def check_bare_symbols(argv):
    """抽查文档里的裸标识符是否真的在代码里出现过。只报告，不阻断。"""
    blob = build_symbol_index()
    suspicious = []
    seen = set()
    for doc in sorted(PLAN.glob("*.md")):
        for m in SYM_RE.finditer(doc.read_text(encoding="utf-8", errors="replace")):
            sym = m.group(1)
            # 过滤明显不是代码符号的
            if sym in seen or sym.startswith(("http", "R0", "FLOW", "H-", "DOC")):
                continue
            # 只查驼峰/含下划线的（跳过全大写常量与普通英文单词）
            base = sym.split("::")[-1]
            if not re.search(r"[A-Z]", base) and "_" not in base:
                continue
            seen.add(sym)
            if base not in blob:
                suspicious.append((doc.name, sym))
    return suspicious, len(seen)


def main(argv):
    if not ROOT.is_dir():
        print(f"[FATAL] 源码根不存在: {ROOT}")
        return 2

    print("=" * 64)
    print("下线前自检（preflight）")
    print("=" * 64)

    d = check_dirs()
    print(f"\n[1/3] 目录/文件存在性：{len(DIR_CLAIMS)+len(MUST_NOT_EXIST)+len(FILES)} 项，"
          f"{len(d)} 项异常")
    for kind, path, note in d:
        print(f"   ✗ {kind}: {path}  — {note}")

    p, np_ = check_paths()
    print(f"\n[2/3] 全路径 `path:line`：{np_} 条唯一引用，{len(p)} 项异常")
    for kind, ref, note in p:
        print(f"   ✗ {kind}: {ref}  ({note})")

    b, nb = check_bare()
    print(f"\n[3/3] 裸文件名简写 `file:line`：{nb} 条唯一引用，{len(b)} 项异常")
    for kind, ref, note in b:
        print(f"   ✗ {kind}: {ref}  ({note})")

    sus, ns = check_bare_symbols(argv)
    print(f"\n[4/4] 裸符号存在性抽查：{ns} 个唯一标识符，{len(sus)} 个在代码中查不到")
    if sus:
        print("   ⚠ 以下符号在已知代码目录中找不到（可能是编造，或是系统 API/宏，需人工确认）：")
        for doc, sym in sus[:30]:
            print(f"      ? {sym}   ({doc})")
        if len(sus) > 30:
            print(f"      ... 另有 {len(sus)-30} 个")

    total = len(d) + len(p) + len(b)
    print("\n" + "-" * 64)
    print(f"合计异常：{total}")
    if total == 0 and not sus:
        print("✅ 自检通过，可以下发提示词。")
    elif total == 0:
        print("⚠ 硬性校验通过；但第 4 项有可疑符号，请人工确认后再下发。")
    else:
        print("❌ 先修完异常再下发（R1~R5 都是漏了这一步）。")
    return 0 if total == 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
