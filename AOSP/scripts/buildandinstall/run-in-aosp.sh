#!/bin/bash
# run-in-aosp.sh —— 在 AOSP 源码根目录执行 buildandinstall/ 下的脚本
#
# 背景：buildPixel5a.sh 等原件是按「位于 AOSP 根目录、用 $PWD 取路径」写的，
#       直接在本仓库里跑会找不到 build/envsetup.sh 和 out/。
#       本脚本负责定位 AOSP 根目录、cd 过去，再调用原件，原件保持逐字节不变。
#
# 用法：
#   ./run-in-aosp.sh buildPixel5a.sh          # 编译 Pixel 5a
#   ./run-in-aosp.sh installImage.sh          # 烧录
#   ./run-in-aosp.sh initEnv.sh               # 只初始化环境（不编译）
#   AOSP_ROOT=/path/to/aosp ./run-in-aosp.sh buildPixel5a.sh
#
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# ---------- 定位 AOSP 根目录 ----------
find_aosp_root() {
    # 1) 显式环境变量优先
    if [ -n "${AOSP_ROOT:-}" ]; then
        if [ -f "$AOSP_ROOT/build/envsetup.sh" ]; then
            echo "$AOSP_ROOT"; return 0
        fi
        echo "错误：AOSP_ROOT=$AOSP_ROOT 下没有 build/envsetup.sh" >&2
        return 1
    fi

    # 2) 从本脚本所在目录逐级向上查找
    local cur="$SCRIPT_DIR"
    local i
    for i in $(seq 1 12); do
        if [ -f "$cur/build/envsetup.sh" ]; then
            echo "$cur"; return 0
        fi
        local parent
        parent="$(dirname "$cur")"
        [ "$parent" = "$cur" ] && break
        cur="$parent"
    done

    return 1
}

if ! ROOT="$(find_aosp_root)"; then
    cat >&2 <<'EOF'
================================================================================
找不到 AOSP 源码根目录
================================================================================
本脚本需要在 AOSP 源码树内（含 build/envsetup.sh 的目录）调用。

请用以下任一方式指定：
  1) AOSP_ROOT=/path/to/aosp ./run-in-aosp.sh buildPixel5a.sh
  2) 把本仓库放在 AOSP 源码树内部（例如 <aosp>/AOSP_Learn/），即可自动识别
  3) 手动 cd 到 AOSP 根目录后执行：
       cd /path/to/aosp && bash /path/to/AOSP_Learn/scripts/buildandinstall/buildPixel5a.sh
================================================================================
EOF
    exit 1
fi

# ---------- 选择要执行的脚本 ----------
TARGET="${1:-}"
if [ -z "$TARGET" ]; then
    echo "用法: $0 <脚本名> [参数...]" >&2
    echo "" >&2
    echo "可用脚本：" >&2
    for f in "$SCRIPT_DIR"/*.sh; do
        base="$(basename "$f")"
        # 排除自己
        [ "$base" = "run-in-aosp.sh" ] && continue
        echo "  $base" >&2
    done
    exit 1
fi
shift || true

SRC="$SCRIPT_DIR/$TARGET"
if [ ! -f "$SRC" ]; then
    echo "错误：找不到脚本 $SRC" >&2
    exit 1
fi

echo "AOSP 源码根 : $ROOT"
echo "待执行脚本   : $SRC"
echo "----------------------------------------------------------------------"

cd "$ROOT"
exec bash "$SRC" "$@"
