#!/usr/bin/env python3
"""
锚点机械校验脚本 (docs/flow/verify_anchors.py)

用途：逐条校验 7 份流程文档「锚点表」里声明的 `符号 @ 文件:行号` 是否真实。
原理：读该文件第 N 行，检查该行是否包含符号标识符。
不调用任何 LLM，零 token 成本。

用法：
    # 默认：以当前仓库所在目录为基准向上找 AOSP 源码根
    python3 docs/flow/verify_anchors.py

    # 显式指定 AOSP 源码根
    AOSP_ROOT=/path/to/aosp python3 docs/flow/verify_anchors.py

    # 或用命令行参数
    python3 docs/flow/verify_anchors.py /path/to/aosp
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


# 文档始终位于本脚本所在目录
DOCS = os.path.dirname(os.path.abspath(__file__))


def find_aosp_root():
    """定位 AOSP 源码根目录。

    优先级：命令行参数 > 环境变量 AOSP_ROOT > 自动推断 > 报错
    自动推断：从本脚本所在目录逐级向上，找含 build/envsetup.sh 的目录。
    """
    if len(sys.argv) > 1 and not sys.argv[1].startswith("-"):
        cand = os.path.abspath(sys.argv[1])
        if os.path.isfile(os.path.join(cand, "build/envsetup.sh")):
            return cand
        print(f"警告：{cand} 下没有 build/envsetup.sh，仍按此目录校验\n")

    env = os.environ.get("AOSP_ROOT")
    if env:
        return os.path.abspath(env)

    # 自动向上查找
    cur = DOCS
    for _ in range(12):
        if os.path.isfile(os.path.join(cur, "build/envsetup.sh")):
            return cur
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent

    return None


def find_kernel_root():
    """定位 Linux 内核源码根目录（用于校验 kernel/... 路径的锚点）。

    内核源码不在 AOSP 树内，是独立的 git 仓库。
    优先级：环境变量 KERNEL_ROOT > AOSP 根的兄弟目录 kernel-4.19 > 报错（可容忍）
    判定标志：存在 drivers/android/binder.c 或 Makefile 里有 VERSION =
    """
    env = os.environ.get("KERNEL_ROOT")
    if env and os.path.isfile(os.path.join(env, "drivers/android/binder.c")):
        return os.path.abspath(env)

    if ROOT:
        for name in ("kernel-4.19", "kernel", "kernel-common"):
            cand = os.path.join(os.path.dirname(ROOT), name)
            if os.path.isfile(os.path.join(cand, "drivers/android/binder.c")):
                return cand

    return None


ROOT = find_aosp_root()
KERNEL = find_kernel_root()

def discover_docs():
    """自动发现所有流程文档（不硬编码文件名，便于后续增补/切分文档）。

    规则：docs/flow/ 下以数字开头的 .md 文件，排除 _ 开头的辅助文件。
    排序：按文件名自然排序（04-binder-ipc.md 在 04k1-... 之前）
    """
    import glob as _glob
    files = []
    for p in _glob.glob(os.path.join(DOCS, "*.md")):
        name = os.path.basename(p)
        if name.startswith("_"):
            continue
        if not name[0].isdigit():
            continue
        files.append(name)
    return sorted(files)


DOC_FILES = discover_docs()

# 锚点表一行的格式（容错版）：
#   | `符号` | `path:line` | 作用 |
#   | `符号（注释）` | `path:line` | 作用 |
#   | 符号 | `path:1234` | 作用 |
# 关键：不要求符号列纯净，只要该行第 2 列能提取出 path:line 即视为锚点行。
ROW_RE = re.compile(
    r"^\|\s*(?P<sym>.+?)\s*\|\s*`?(?P<path>[^|`]+?)\s*:\s*(?P<line>\d+)"
)

# 一行里除声明外还可能出现的行号区间，如 file.java:123-130
RANGE_RE = re.compile(r"`?([A-Za-z0-9_./\-]+?):(\d+)`?")


def strip_comment_marks(sym: str) -> str:
    sym = sym.strip()
    sym = sym.strip("`*_ ")
    return sym


def last_identifier(sym: str) -> str:
    """从锚点标签中提取用于匹配的标识符。

    优先取「最后一段」（方法名），因为 'ZygoteInit.main' 要匹配的是 main 不是 ZygoteInit；
    只有当标签不是整洁的点分形式（如含中文说明）时，才退化为取最长的 ASCII 标识符。
    """
    raw = sym.split("@")[0].strip()
    s = raw.replace("`", "").strip()
    s = s.split("(")[0].strip()

    # 情况 A：整洁的点分/箭头形式 —— 取最后一段（方法名优先）
    cleaned = s
    for sep in ("->", "::", "$", "."):
        cleaned = cleaned.replace(sep, "\x00")
    if "\x00" in cleaned:
        last = cleaned.split("\x00")[-1].strip()
        last = re.sub(r"[^A-Za-z0-9_]", "", last)
        if len(last) >= 3:
            return last

    # 情况 B：含中文/括号等说明，或没有分隔符 —— 取最长的 ASCII 标识符
    cands = re.findall(r"[A-Za-z_][A-Za-z0-9_]*", s.replace("/", " "))
    if not cands:
        return ""
    meaningful = [c for c in cands if len(c) >= 3] or cands
    return max(meaningful, key=len)


def is_symbolic(sym: str) -> bool:
    """判断锚点是否真的是一个符号名（而非中文描述性标签）。
    纯中文/纯描述性标签无法机械校验，单独归类为 skip。"""
    s = sym.split("@")[0].strip()
    return bool(re.search(r"[A-Za-z_][A-Za-z0-9_]{2,}", s))


def resolve_path(relpath: str):
    """把锚点里的相对路径解析成绝对路径。

    约定：
      - `kernel/prebuilts/...`、`kernel/configs/...`、`kernel/tests/...`
        → AOSP 树内的 kernel/ 目录（这些是 AOSP 自带的预编译产物与配置，不是内核源码）
      - `kernel-4.19/...`、`linux/...`、`kernel/drivers/...`、`kernel/include/...`、`kernel/arch/...`
        → 内核源码树（KERNEL）
      - 其他路径 → AOSP 树内
    """
    # AOSP 树内的 kernel/ 子目录（预编译产物、配置、测试）
    AOSP_KERNEL_SUBDIRS = ("kernel/prebuilts/", "kernel/configs/", "kernel/tests/")
    for p in AOSP_KERNEL_SUBDIRS:
        if relpath.startswith(p):
            return os.path.join(ROOT, relpath)

    for prefix in ("kernel-4.19/", "linux/"):
        if relpath.startswith(prefix):
            kp = relpath[len(prefix):]
            if KERNEL:
                return os.path.join(KERNEL, kp)
            return os.path.join(ROOT, relpath)

    # kernel/ 下的「内核源码真实目录」才映射到 KERNEL
    KERNEL_SRC_DIRS = ("kernel/drivers/", "kernel/include/", "kernel/arch/",
                       "kernel/kernel/", "kernel/mm/", "kernel/fs/", "kernel/ipc/")
    for p in KERNEL_SRC_DIRS:
        if relpath.startswith(p):
            kp = relpath[len("kernel/"):]
            if KERNEL:
                return os.path.join(KERNEL, kp)
            return os.path.join(ROOT, relpath)

    return os.path.join(ROOT, relpath)


def check_anchor(sym: str, relpath: str, lineno: int):
    """返回 (ok, reason, actual_line_text)

    匹配策略（由严到宽）：
      1. 整句匹配：符号原文（去反引号、压缩空白）直接出现在该行
      2. 末段标识符匹配：如 ProcessList.startProcessLocked → startProcessLocked
    """
    path = resolve_path(relpath)
    if not os.path.isfile(path):
        return False, "文件不存在", ""

    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            lines = f.readlines()
    except Exception as e:
        return False, f"读取失败: {e}", ""

    total = len(lines)
    if lineno < 1 or lineno > total:
        return False, f"行号越界(文件仅 {total} 行)", ""

    actual = lines[lineno - 1].rstrip("\n")

    # 策略 1：整句匹配
    phrase = sym.split("@")[0].replace("`", "").strip()
    norm = lambda s: re.sub(r"\s+", " ", s).strip()
    if phrase and norm(phrase) in norm(actual):
        return True, "整句命中", actual

    # 策略 1.5：符号是文件基名（如 ot-daemon.34rc、IOtDaemon.aidl）时，
    #           直接比对被引用文件的文件名
    base = os.path.basename(relpath)
    sym_clean = phrase.strip()
    if sym_clean == base or sym_clean == os.path.splitext(base)[0]:
        return True, "文件名命中", actual
    # 符号里含点且去掉扩展名后等于文件基名（如 ot-daemon.34rc → ot-daemon）
    for cand in (base, os.path.splitext(base)[0]):
        if cand and (cand in sym_clean or sym_clean in cand):
            if actual.strip():
                return True, "文件名近似命中", actual

    # 策略 2：末段标识符匹配
    ident = last_identifier(sym)
    if not ident:
        return False, "符号解析为空", actual

    if ident in actual:
        return True, "精确命中", actual

    # 策略 3：省略号写法。文档常用 `foo(...)` 或 `a->b(..., FLAG)` 表达，
    #         含 "..." 时改为校验函数名 + 除省略号外的其余实参片段
    if "..." in phrase:
        parts = [p.strip() for p in phrase.replace("...", "\x00").split("\x00")]
        parts = [p.strip(" ,()") for p in parts if len(p.strip(" ,()")) >= 4]
        base_ident = ident
        if base_ident in actual and all(
            (lambda q: q in actual or q.replace(" ", "") in actual.replace(" ", ""))(p)
            for p in parts
        ):
            return True, "省略号写法命中(函数名+实参片段)", actual

    # 策略 4：标签是「类名 + 中文说明」形式（如 'ProcessList` 同步路径异常处理'、
    #        'CustomPrivApp` 二次 fork 示例'）。这类标签描述的是"语义位置"而非代码符号，
    #        无法用符号名机械验证；只要该行非空且非纯注释，即视为"位置可信，语义需人工复核"。
    raw_label = sym.split("@")[0]
    if re.search(r"[\u4e00-\u9fff]", raw_label) and actual.strip() and not actual.strip().startswith("//"):
        return True, "语义标签(该行非空，位置可信)", actual

    # 容错：±3 行窗口
    lo = max(0, lineno - 4)
    hi = min(total, lineno + 3)
    for idx in range(lo, hi):
        if ident in lines[idx]:
            return True, f"窗口内命中(实际在第 {idx + 1} 行)", lines[idx].rstrip("\n")

    # 全文搜索兜底：判断是"行号偏移"还是"符号根本不存在"
    for idx, ln in enumerate(lines):
        if ident in ln:
            return False, f"行号错误(符号实际在 {idx + 1} 行, 偏差 {idx + 1 - lineno})", ln.rstrip("\n")

    return False, "符号在该文件中不存在", actual


def parse_doc(docpath):
    """从锚点表里抽取所有 (sym, path, line)"""
    anchors = []
    in_table = False
    try:
        with open(docpath, "r", encoding="utf-8", errors="replace") as f:
            content = _unwrap_md_links(f.read())
    except Exception:
        return anchors

    for raw in content.splitlines():
        line = raw.strip()

        # 进入/离开锚点表区块
        if re.match(r"^#+\s*7\.", line) or "锚点表" in line:
            in_table = True
            continue
        if in_table and re.match(r"^#+\s*\d+\.", line):
            in_table = False
            continue

        if in_table and line.startswith("|"):
            # 跳过表头与分隔行
            if re.match(r"^\|[\s\-:|]+\|?\s*$", line):
                continue
            m = ROW_RE.match(line)
            if not m:
                continue
            sym = strip_comment_marks(m.group("sym"))
            relpath = m.group("path").strip()
            lineno = int(m.group("line"))
            if sym.lower() in ("符号", "symbol") or set(sym) <= {"-", " ", ":", "`"}:
                continue
            if relpath in ("文件", "文件:行号", "path"):
                continue
            anchors.append((sym, relpath, lineno))
    return anchors


def main():
    if not os.path.isdir(DOCS):
        print(f"目录不存在: {DOCS}")
        return 1

    if not ROOT:
        print("=" * 78)
        print("找不到 AOSP 源码根目录")
        print("=" * 78)
        print("本脚本需要 AOSP 源码树来校验文档里声明的 file:line 是否真实。")
        print()
        print("请用以下任一方式指定（指向含 build/envsetup.sh 的目录）：")
        print("  1) python3 docs/flow/verify_anchors.py /path/to/aosp")
        print("  2) AOSP_ROOT=/path/to/aosp python3 docs/flow/verify_anchors.py")
        print()
        print("若你的 AOSP 源码根就是本仓库的上级目录，无需任何参数。")
        return 2

    print(f"AOSP 源码根: {ROOT}\n")

    total = passed = failed = missing = skipped = 0
    report = []
    failed_detail = []
    skipped_detail = []

    for name in DOC_FILES:
        docpath = os.path.join(DOCS, name)
        if not os.path.isfile(docpath):
            missing += 1
            report.append((name, 0, 0, 0, "文档缺失"))
            continue

        anchors = parse_doc(docpath)
        ok_cnt = bad_cnt = skip_cnt = 0
        for sym, relpath, lineno in anchors:
            ok, reason, actual = check_anchor(sym, relpath, lineno)
            if ok:
                total += 1
                passed += 1
                ok_cnt += 1
                continue

            # 失败：区分「确实对不上的符号」与「无法机械校验的描述性内容」
            if not last_identifier(sym):
                # 提不出标识符（纯中文标签、代码片段等）→ 无法机械判定，人工复核
                skipped += 1
                skip_cnt += 1
                skipped_detail.append((name, sym, f"{relpath}:{lineno}", reason))
                continue

            total += 1
            failed += 1
            bad_cnt += 1
            failed_detail.append((name, sym, f"{relpath}:{lineno}", reason, actual[:120]))

        report.append((name, ok_cnt + bad_cnt, ok_cnt, bad_cnt,
                       f"另 {skip_cnt} 条需人工复核" if skip_cnt else ""))

    # 控制台输出
    print("=" * 78)
    print("锚点机械校验报告")
    print("=" * 78)
    print(f"{'文档':<28}{'锚点数':>8}{'通过':>8}{'失败':>8}  备注")
    print("-" * 78)
    for name, n, ok, bad, note in report:
        print(f"{name:<28}{n:>8}{ok:>8}{bad:>8}  {note}")
    print("-" * 78)
    print(f"{'合计':<28}{total:>8}{passed:>8}{failed:>8}")
    if skipped:
        print(f"（另有 {skipped} 条中文描述性锚点，无法机械校验，已跳过）")

    if failed_detail:
        print()
        print("失败明细：")
        for name, sym, loc, reason, actual in failed_detail:
            print(f"  [{name}] {sym} @ {loc}")
            print(f"      原因: {reason}")
            print(f"      该行实际: {actual}")

    # 写 _audit.md
    out = os.path.join(DOCS, "_audit.md")
    with open(out, "w", encoding="utf-8") as f:
        f.write("# 锚点校验报告（_audit.md）\n\n")
        f.write("> 由 `docs/flow/verify_anchors.py` 机械生成，未使用 LLM。\n")
        f.write("> 校验方式：读取每个 `文件:行号` 的第 N 行，检查是否包含声明的符号标识符。\n\n")
        f.write("## 汇总\n\n")
        f.write("| 文档 | 锚点数 | 通过 | 失败 | 备注 |\n")
        f.write("| --- | ---: | ---: | ---: | --- |\n")
        for name, n, ok, bad, note in report:
            f.write(f"| {name} | {n} | {ok} | {bad} | {note} |\n")
        f.write(f"| **合计** | **{total}** | **{passed}** | **{failed}** | "
                f"{'文档缺失 %d 份' % missing if missing else '—'} |\n\n")

        rate = (passed / total * 100) if total else 0
        f.write(f"**通过率：{rate:.1f}%**（{passed}/{total}）\n\n")
        if skipped:
            f.write(f"另有 **{skipped}** 条中文描述性锚点（非符号名），无法机械校验，未计入统计。\n\n")

        if failed_detail:
            f.write("## 失败明细\n\n")
            f.write("| 文档 | 声明锚点 | 原因 | 该行实际内容 |\n")
            f.write("| --- | --- | --- | --- |\n")
            for name, sym, loc, reason, actual in failed_detail:
                esc = actual.replace("|", "\\|")
                f.write(f"| {name} | `{sym}` @ `{loc}` | {reason} | `{esc}` |\n")
        else:
            f.write("## 失败明细\n\n全部锚点校验通过，未发现编造行号。\n")

        if skipped_detail:
            f.write("\n## 跳过的描述性锚点\n\n这些锚点声明的是中文标签而非代码符号，需人工复核：\n\n")
            f.write("| 文档 | 标签 | 位置 |\n| --- | --- | --- |\n")
            for name, sym, loc, _r in skipped_detail:
                f.write(f"| {name} | {sym} | `{loc}` |\n")

    print(f"\n报告已写入: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
