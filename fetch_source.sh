#!/usr/bin/env bash
# fetch_source.sh — 按文档目录名把对应的源码仓库拉到 source_learn 的上一级目录，
# 让文档中的源码锚点（如 ../../../vue/packages/...）能在 VSCode 中直接点击跳转。
#
# 用法:
#   ./fetch_source.sh <源码目录名> [<源码目录名> ...]
#   ./fetch_source.sh --list
#   ./fetch_source.sh --help
#
# 默认目标目录: <本脚本所在目录>/../<源码目录名>
# 目标目录已存在时不覆盖、直接跳过。
#
# 特殊情况:
#   claude-code-main  无公开 git 远端，从文档对应快照 <上一级>/claude-code-main.zip 解压
#   openharmony       用 repo 同步到 <上一级>/openharmony；manifest 固定为文档记录的
#                     f61cde98（源仓库 revision=master 由该 manifest 决定）
#   AOSP              文档链接指向 <上一级>/../AOSP/{aosp,kernel-4.19}；
#                     aosp 固定为 android-14.0.0_r75，kernel 固定为 4.19.325 对应 commit
#   webrtc            源码固定到文档 commit；另补 Chromium build 目录到文档对应 commit，
#                     以满足文档中 2 处 webrtc/build/* 链接
#
# 所有可版本化的源码均固定到 INDEX/plan 文档记录的分支 + commit，且只使用浅拷贝
# （git clone --depth 1 / repo --depth=1 --manifest-depth=1）；如果无法浅拉取到
# 该 commit 会报错退出，不会补全历史、不会使用分支最新版。
# 克隆并校验完成后移除 .git / .repo 等版本库元数据，只保留源码文件。
#
# 环境变量:
#   SOURCE_PARENT     覆盖目标父目录（默认是脚本目录的上一级，便于测试）
#   CLAUDE_CODE_ZIP   claude-code-main.zip 路径（默认 <上一级>/claude-code-main.zip）
#
# 依赖: git；openharmony/AOSP 还需要 repo；claude-code-main 需要 unzip。

set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
SOURCE_PARENT="${SOURCE_PARENT:-$(cd -- "$SCRIPT_DIR/.." && pwd)}"
AOSP_BASE="$(cd -- "$SOURCE_PARENT/.." && pwd)/AOSP"

info() { printf '[info] %s\n' "$*"; }
warn() { printf '[warn] %s\n' "$*" >&2; }
die()  { printf '[error] %s\n' "$*" >&2; exit 1; }

exists() { [ -e "$1" ] || [ -L "$1" ]; }

# 删除一棵目录树里的所有 git 元数据（.git 目录或 .git 文件，含子目录）
strip_git_metadata() {
  local dir="$1"
  local g
  while IFS= read -r -d '' g; do
    rm -rf -- "$g"
  done < <(find "$dir" -name .git -prune -print0 2>/dev/null)
}

usage() {
  cat <<'USAGE'
用法:
  ./fetch_source.sh <源码目录名> [<源码目录名> ...]
  ./fetch_source.sh --list
  ./fetch_source.sh --help

源码目录名:
  AOSP claude-code-main DanmakuFlameMaster deepseek-harness electron ffmpeg flutter
  flutter_ohos openharmony tauri v8 vue webrtc xHook

示例:
  ./fetch_source.sh vue
  ./fetch_source.sh electron tauri
USAGE
}

list_repos() {
  cat <<'LIST'
支持的源码目录名及来源（目标目录默认在 source_learn 的上一级）:
  deepseek-harness  https://github.com/deepseek-ai/deepseek-harness.git  master @ da0d9842537f
  electron          https://github.com/electron/electron.git            main @ ef0697109f75
  ffmpeg            https://github.com/FFmpeg/FFmpeg.git                master @ f77f966ed096
  flutter           https://github.com/flutter/flutter.git              master @ b83ab5fcd42a
  flutter_ohos      https://atomgit.com/CPF-Flutter/flutter_flutter.git oh-3.35.7-release @ cf811c87cd65
  tauri             https://github.com/tauri-apps/tauri.git             dev @ f5702eddfb05
  v8                https://chromium.googlesource.com/v8/v8             main @ db3346ac7407
  vue               https://github.com/vuejs/core.git                   main @ 5cef53d1a8de
  webrtc            https://webrtc.googlesource.com/src                 main @ 66bfea489506
                    + chromium/src/build @ 20e150649816
  openharmony       repo manifest commit f61cde988c14 (branch master)
  AOSP              manifest android-14.0.0_r75 (e3b1a5113dae)
                    + kernel/common deprecated/android-4.19-stable @ a8bf86a0e0fa (4.19.325)
  claude-code-main  无公开 git 远端，从 <上一级>/claude-code-main.zip 解压（文档对应快照）
  DanmakuFlameMaster https://github.com/bilibili/DanmakuFlameMaster.git master @ e2846461a09e
  xHook             https://github.com/iqiyi/xHook.git                  master @ 391d0c410362

所有克隆均为 --depth 1 浅拷贝；校验文档 commit 后移除 .git / .repo 元数据，仅保留源码。
LIST
}

# clone_git <标签> <目标目录> <url> <分支> [文档记录的 commit]
# 仅做 --depth 1 浅克隆；检出并校验文档 commit 后删除 .git，只留源码。
clone_git() {
  local label="$1" target="$2" url="$3" branch="$4" commit="${5:-}"
  local head

  if exists "$target"; then
    info "$label: 已存在，跳过 ($target)"
    return 0
  fi

  info "$label: 浅克隆 $url (branch=$branch, depth=1) -> $target"
  if ! git clone --depth 1 --single-branch --branch "$branch" "$url" "$target"; then
    rm -rf -- "$target"
    printf '[error] %s: git clone 失败\n' "$label" >&2
    return 1
  fi

  if [ -n "$commit" ]; then
    head="$(git -C "$target" rev-parse HEAD)"
    if [[ "$head" != "$commit" ]]; then
      info "$label: 分支 HEAD ${head:0:12} 与文档 commit ${commit:0:12} 不同，浅拉取文档 commit"
      if ! git -C "$target" fetch --depth 1 origin "$commit" >/dev/null 2>&1; then
        rm -rf -- "$target"
        printf '[error] %s: 无法浅拉取文档 commit %s（不补全历史）\n' "$label" "${commit:0:12}" >&2
        return 1
      fi
      if ! git -C "$target" checkout --quiet "$commit"; then
        rm -rf -- "$target"
        printf '[error] %s: 检出文档 commit %s 失败\n' "$label" "${commit:0:12}" >&2
        return 1
      fi
    fi

    head="$(git -C "$target" rev-parse HEAD)"
    if [[ "$head" != "$commit" ]]; then
      rm -rf -- "$target"
      printf '[error] %s: 检出结果 %s 与文档 commit %s 不一致\n' "$label" "$head" "${commit:0:12}" >&2
      return 1
    fi
    info "$label: 已检出文档 commit ${commit:0:12}"
  fi

  rm -rf -- "$target/.git"
  info "$label: 已移除 .git（仅保留源码）"
}

fetch_single_git() {
  local name="$1" url="$2" branch="$3" commit="$4"
  clone_git "$name" "$SOURCE_PARENT/$name" "$url" "$branch" "$commit"
}

fetch_claude_code_main() {
  local target="$SOURCE_PARENT/claude-code-main"
  local zip="${CLAUDE_CODE_ZIP:-$SOURCE_PARENT/claude-code-main.zip}"
  local tmp

  if exists "$target"; then
    info "claude-code-main: 已存在，跳过 ($target)"
    return 0
  fi
  [ -f "$zip" ] || die "claude-code-main: 找不到 $zip。该仓库无公开 git 远端，请提供 claude-code-main.zip（或用 CLAUDE_CODE_ZIP 指定）"
  command -v unzip >/dev/null 2>&1 || die "claude-code-main: 需要 unzip 命令"

  info "claude-code-main: 从 $zip 解压 -> $target"
  tmp="$(mktemp -d "$SOURCE_PARENT/.fetch-claude-code-main.XXXXXX")"
  if ! unzip -q "$zip" -d "$tmp"; then
    rm -rf -- "$tmp"
    die "claude-code-main: 解压失败"
  fi
  if [ -d "$tmp/claude-code-main" ]; then
    mv "$tmp/claude-code-main" "$target"
  else
    # 压缩包内没有顶层 claude-code-main/ 目录时，把解压内容作为目标目录
    mv "$tmp" "$target"
    tmp=""
  fi
  [ -n "$tmp" ] && rm -rf -- "$tmp"
  info "claude-code-main: 完成"
}

fetch_openharmony() {
  local target="$SOURCE_PARENT/openharmony"

  if exists "$target"; then
    info "openharmony: 已存在，跳过 ($target)"
    return 0
  fi
  command -v repo >/dev/null 2>&1 || die "openharmony: 需要 repo 工具（可从 depot_tools 安装）"

  local manifest_commit="f61cde988c14da22c86130a06b57b381a6251d48"

  mkdir -p "$target"
  info "openharmony: repo init（manifest commit f61cde98，upstream branch=master）"
  if ! (
    cd "$target"
    repo init -u https://gitcode.com/openharmony/manifest.git \
      -b "$manifest_commit" --manifest-upstream-branch=master \
      --depth=1 --manifest-depth=1
    repo sync -c -j"$(nproc)"
    actual="$(git -C .repo/manifests rev-parse HEAD)"
    if [ "$actual" != "$manifest_commit" ]; then
      echo "[error] openharmony: manifest HEAD $actual != 文档记录 $manifest_commit" >&2
      exit 1
    fi
  ); then
    rm -rf -- "$target"
    die "openharmony: repo 同步失败或 manifest 版本不一致"
  fi

  # 只保留文档链接实际引用的 .repo 清单文件（manifests/default.xml、ohos/ohos.xml、
  # chipsets/all.xml 以及 manifest.xml / project.list），其余 repo/git 元数据全部删除。
  if [ -d "$target/.repo" ]; then
    find "$target/.repo" -mindepth 1 -maxdepth 1 \
      ! -name manifests ! -name manifest.xml ! -name project.list \
      -exec rm -rf -- {} + 2>/dev/null || true
  fi
  strip_git_metadata "$target"
  info "openharmony: 完成（manifest f61cde98，仅保留源码与文档引用的 .repo 清单）"
}

fetch_aosp() {
  local aosp="$AOSP_BASE/aosp"
  local kernel="$AOSP_BASE/kernel-4.19"

  if exists "$aosp"; then
    info "AOSP/aosp: 已存在，跳过 ($aosp)"
  else
    command -v repo >/dev/null 2>&1 || die "AOSP: 需要 repo 工具（可从 depot_tools 安装）"
    local manifest_commit="e3b1a5113daede938922ed29c36806e0aac2ecb3"
    info "AOSP/aosp: repo init（manifest tag android-14.0.0_r75 = $manifest_commit）"
    mkdir -p "$aosp"
    if ! (
      cd "$aosp"
      repo init -u https://android.googlesource.com/platform/manifest -b android-14.0.0_r75 \
        --depth=1 --manifest-depth=1
      repo sync -c -j"$(nproc)"
      actual="$(git -C .repo/manifests rev-parse HEAD)"
      if [ "$actual" != "$manifest_commit" ]; then
        echo "[error] AOSP/aosp: manifest HEAD $actual != android-14.0.0_r75 ($manifest_commit)" >&2
        exit 1
      fi
    ); then
      rm -rf -- "$aosp"
      die "AOSP/aosp: repo 同步失败或 manifest 版本不一致"
    fi
    rm -rf -- "$aosp/.repo"
    strip_git_metadata "$aosp"
    info "AOSP/aosp: 完成（android-14.0.0_r75，仅保留源码）"
  fi

  if exists "$kernel"; then
    info "AOSP/kernel-4.19: 已存在，跳过 ($kernel)"
  else
    mkdir -p "$AOSP_BASE"
    if ! clone_git "AOSP/kernel-4.19" "$kernel" \
        https://android.googlesource.com/kernel/common \
        deprecated/android-4.19-stable a8bf86a0e0fa05070897a210d706d5c4d83c26ac; then
      die "AOSP/kernel-4.19: 拉取失败"
    fi
    info "AOSP/kernel-4.19: 完成（deprecated/android-4.19-stable @ a8bf86a0，4.19.325）"
  fi
}

fetch_webrtc() {
  local target="$SOURCE_PARENT/webrtc"

  fetch_single_git webrtc https://webrtc.googlesource.com/src main \
    66bfea4895067dbfbbc4f3983158e6a79d68b9fe

  # 文档中有 2 处链接指向 webrtc/build/*，该目录来自 Chromium DEPS；
  # 简单 clone webrtc/src 不包含它，这里补拉同一个 build 仓库。
  if exists "$target" && [ ! -e "$target/build" ]; then
    clone_git "webrtc/build" "$target/build" \
      https://chromium.googlesource.com/chromium/src/build \
      main 20e15064981677e8b44edc323f149369704089e2 \
      || warn "webrtc: Chromium build 补充目录拉取失败（其余源码不受影响）"
  fi
}

fetch_one() {
  local name="$1"
  case "$name" in
    --help|-h) usage ;;
    --list|-l) list_repos ;;
    deepseek-harness)
      fetch_single_git deepseek-harness https://github.com/deepseek-ai/deepseek-harness.git master da0d9842537f4ce472691d53ad9467eaa5a0b0a8 ;;
    electron)
      fetch_single_git electron https://github.com/electron/electron.git main ef0697109f759a152baff3811df4e5975d733513 ;;
    ffmpeg)
      fetch_single_git ffmpeg https://github.com/FFmpeg/FFmpeg.git master f77f966ed096fac80006be3000222e09369536be ;;
    flutter)
      fetch_single_git flutter https://github.com/flutter/flutter.git master b83ab5fcd42aaa70398c5673f687eb7957676fe9 ;;
    flutter_ohos)
      fetch_single_git flutter_ohos https://atomgit.com/CPF-Flutter/flutter_flutter.git oh-3.35.7-release cf811c87cd6558db48bbf95c17cf5bf46f865bb8 ;;
    tauri)
      fetch_single_git tauri https://github.com/tauri-apps/tauri.git dev f5702eddfb05dd99207091e3e2ff562f322f93d7 ;;
    v8)
      fetch_single_git v8 https://chromium.googlesource.com/v8/v8 main db3346ac740702d9ab733c15df676938ee136afc ;;
    vue)
      fetch_single_git vue https://github.com/vuejs/core.git main 5cef53d1a8de26cde91e4d2ee0ac26104875679e ;;
    webrtc) fetch_webrtc ;;
    openharmony) fetch_openharmony ;;
    AOSP) fetch_aosp ;;
    claude-code-main) fetch_claude_code_main ;;
    DanmakuFlameMaster)
      fetch_single_git DanmakuFlameMaster https://github.com/bilibili/DanmakuFlameMaster.git master e2846461a09e33720a049f628f09c653f55531f0 ;;
    xHook)
      fetch_single_git xHook https://github.com/iqiyi/xHook.git master 391d0c4103626bf39d54a1d9c7a10965c82ff8d2 ;;
    *) die "未知源码目录名: $name（用 --list 查看支持列表）" ;;
  esac
}

if [ "$#" -eq 0 ]; then
  usage
  exit 1
fi

for name in "$@"; do
  fetch_one "$name"
done
