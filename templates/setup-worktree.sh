#!/usr/bin/env bash
# worktree 创建后的初始化脚本（由 T3 / Orca setup hook 调用）。
#
# 依次完成：
#   1. 从主检出复制 .agents/mcp.json（MCP 配置唯一源，不入库）与 .claude/settings.local.json
#   2. 用 project-kit 生成各端 MCP 配置（.mcp.json / .cursor/mcp.json / .codex/config.toml 等）
#   3. 建立 codegraph 索引（.codegraph/ 是机器本地的，必须就地重建）
#
# 幂等：重复执行安全。已存在的本机配置默认保留，--force 才用主检出覆盖。
#
# 用法：scripts/setup-worktree.sh [--force] [目标目录]
#   目标目录缺省为脚本所在的仓库根。
#
# 环境变量：
#   SYNC_SKILL_DIR   project-kit skill 目录（缺省 ~/.claude/skills/project-kit）
#   SYNC_PYTHON      支持 tomllib 的 Python 3.11+ 解释器

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd -P)"
SKILL_DIR="${SYNC_SKILL_DIR:-$HOME/.claude/skills/project-kit}"

log()  { printf '  %s\n' "$*"; }
step() { printf '\n== %s ==\n' "$*"; }
warn() { printf '  ! %s\n' "$*" >&2; }
die()  { printf '\nERROR: %s\n' "$*" >&2; exit 1; }

find_primary_checkout() {
  local target="$1" primary common

  primary="$(git -C "$target" worktree list --porcelain 2>/dev/null \
    | awk '/^worktree /{ print substr($0, 10); exit }')"

  if [ -n "$primary" ] && [ -d "$primary" ]; then
    (cd "$primary" && pwd -P)
    return 0
  fi

  common="$(git -C "$target" rev-parse --git-common-dir 2>/dev/null)" || return 1
  case "$common" in
    /*) ;;
    *) common="$target/$common" ;;
  esac
  common="$(cd "$(dirname "$common")" && pwd -P)" || return 1

  [ -d "$common" ] || return 1
  printf '%s\n' "$common"
}

FORCE=0
TARGET=""

while [ $# -gt 0 ]; do
  case "$1" in
    --force) FORCE=1; shift ;;
    --)      shift; break ;;
    -*)      die "未知参数：$1" ;;
    *)       [ -z "$TARGET" ] || die "只接受一个目标目录：$1"
             TARGET="$1"; shift ;;
  esac
done

[ -n "$TARGET" ] || TARGET="$REPO_ROOT"
[ -d "$TARGET" ] || die "目标目录不存在：$TARGET"
TARGET="$(cd "$TARGET" && pwd -P)"

git -C "$TARGET" rev-parse --git-dir >/dev/null 2>&1 \
  || die "不是 git 仓库：$TARGET"

PRIMARY="$(find_primary_checkout "$TARGET")" \
  || die "无法定位主检出"

step "本机配置"

[ -f "$PRIMARY/.agents/mcp.json" ] \
  || die "主检出缺少 $PRIMARY/.agents/mcp.json —— 请先在主检出配好 MCP"

# 从主检出复制一个不入库的文件；已存在时仅 --force 覆盖。
copy_local() {
  local rel="$1" src="$PRIMARY/$1" dst="$TARGET/$1"
  [ -f "$src" ] || { log "主检出没有 ${rel}，跳过"; return 0; }
  if [ -f "$dst" ] && [ "$FORCE" -ne 1 ]; then
    if cmp -s "$src" "$dst"; then
      log "$rel 已存在且与主检出一致，保留"
    else
      warn "$rel 已存在但与主检出不同，保留（要覆盖加 --force）"
    fi
    return 0
  fi
  mkdir -p "$(dirname "$dst")"
  cp "$src" "$dst"
  log "复制 $rel <- 主检出"
}

if [ "$TARGET" = "$PRIMARY" ]; then
  log "目标即主检出，跳过复制"
else
  copy_local .agents/mcp.json
  copy_local .claude/settings.local.json
fi

step "派生编辑器配置"
SYNC_SCRIPT="$SKILL_DIR/scripts/sync_agent_config.py"
[ -f "$SYNC_SCRIPT" ] || die "找不到生成器 $SYNC_SCRIPT；先安装 project-kit：npx skills add 8liang/project-kit -g -a claude-code -a codex -y"

SYNC_PYTHON="${SYNC_PYTHON:-python3}"
if ! "$SYNC_PYTHON" -c 'import tomllib' >/dev/null 2>&1; then
  if "$HOME/.pyenv/shims/python3" -c 'import tomllib' >/dev/null 2>&1; then
    SYNC_PYTHON="$HOME/.pyenv/shims/python3"
  else
    die "MCP 生成器需要 Python 3.11+；请用 SYNC_PYTHON 指定解释器"
  fi
fi

"$SYNC_PYTHON" "$SYNC_SCRIPT" "$TARGET" --skip-docs

step "codegraph 索引"
command -v codegraph >/dev/null 2>&1 || die "找不到 codegraph 命令"
(cd "$TARGET" && codegraph init -i && codegraph sync --quiet)

if [ -f "$TARGET/art/scripts/sync-art-links.py" ]; then
  step "Syncthing 美术资源挂载"
  python3 "$TARGET/art/scripts/sync-art-links.py" "$TARGET"
fi

printf '\n== 完成 ==\n'
