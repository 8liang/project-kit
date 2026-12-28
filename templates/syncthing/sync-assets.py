#!/usr/bin/env python3
"""将 Syncthing 中的项目美术/大文件制作资料以符号链接挂载到本仓库（或任意 worktree）。

设计目标：
  1. 项目隔离：同步根默认为 ~/Sync/game-art/__VAULT__（可用 PROJECT_ART_SYNC_DIR 覆盖）。
  2. 零复制共享：所有 worktree 通过符号链接共享同一份 Syncthing 目录，不产生多份大文件副本。
  3. Git 安全：动态读取 git ls-files <asset_dir>/，绝不覆盖任何已入库的文本脚本、清单或 Git LFS 资源。
  4. 幂等且可降级：若本机未配置 Syncthing 同步目录，仅提示并正常退出，不阻塞 CI 或其他机器。

用法：
  python3 art/scripts/sync-art-links.py [目标仓库路径]          # 将 Syncthing 中的目录/文件链接到目标 worktree
  python3 art/scripts/sync-art-links.py --adopt [目标仓库路径]  # 将本地被 git 忽略的制作资料迁入 Syncthing 并建链
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

PROJECT_SLUG = "__VAULT__"
DEFAULT_ASSET_DIR = "art"
DEFAULT_SYNC_ROOT = Path.home() / "Sync" / "game-art" / PROJECT_SLUG
MANAGED_ROOTS = ("references", "work", "concepts", "backups", "exports", "sources")
ENSURE_SYNC_DIRS = ("references", "work", "concepts", "exports", "sources")
TOP_SYMLINK_DIRS = ("references", "work", "concepts", "backups")
ALWAYS_RECURSE_DIRS = {"exports", "sources"}
SKIP_NAMES = {".DS_Store", "Thumbs.db", "__pycache__", ".stfolder", ".stignore"}


def should_skip(name: str) -> bool:
    return name in SKIP_NAMES or name.startswith("._") or name.endswith(".pyc")


def get_tracked_sets(repo_root: Path, asset_dir_name: str) -> tuple[set[str], set[str]]:
    """返回 (tracked_files, tracked_dirs)，均为相对于 asset_dir 的 POSIX 路径。"""
    prefix = f"{asset_dir_name}/"
    proc = subprocess.run(
        ["git", "-C", str(repo_root), "ls-files", "-z", prefix],
        capture_output=True,
        check=True,
    )
    tracked_files: set[str] = set()
    tracked_dirs: set[str] = set()
    raw = proc.stdout.decode("utf-8", errors="surrogateescape")
    for entry in raw.split("\0"):
        if not entry or not entry.startswith(prefix):
            continue
        rel = entry[len(prefix):]
        tracked_files.add(rel)
        parts = rel.split("/")
        for i in range(1, len(parts)):
            tracked_dirs.add("/".join(parts[:i]))
    return tracked_files, tracked_dirs


def is_git_ignored(repo_root: Path, asset_dir_name: str, rel: str) -> bool:
    proc = subprocess.run(
        ["git", "-C", str(repo_root), "check-ignore", "-q", f"{asset_dir_name}/{rel}"],
        capture_output=True,
    )
    return proc.returncode == 0


def dir_all_files_git_ignored(repo_root: Path, asset_dir: Path, asset_dir_name: str, rel: str) -> bool:
    """当目录因 `!*/` 规则本身未被 check-ignore 命中，但内部所有文件均被 git 忽略时返回 True。"""
    target = asset_dir / rel
    file_rels: list[str] = []
    for dirpath, dirnames, filenames in os.walk(target):
        dirnames[:] = [d for d in dirnames if not should_skip(d)]
        for fn in filenames:
            if should_skip(fn):
                continue
            p = Path(dirpath) / fn
            file_rels.append(f"{asset_dir_name}/{p.relative_to(asset_dir).as_posix()}")
    if not file_rels:
        return True
    proc = subprocess.run(
        ["git", "-C", str(repo_root), "check-ignore", "--stdin", "-z"],
        input=("\0".join(file_rels) + "\0").encode("utf-8"),
        capture_output=True,
    )
    if proc.returncode not in (0, 1):
        return False
    ignored = {p for p in proc.stdout.decode("utf-8", errors="surrogateescape").split("\0") if p}
    return len(ignored) == len(file_rels)


def ensure_common_exclude(repo_root: Path, asset_dir_name: str) -> None:
    """在共享 .git/info/exclude 中补充顶层符号链接忽略规则，兼容尚未合并新 .gitignore 的旧分支 worktree。"""
    proc = subprocess.run(
        ["git", "-C", str(repo_root), "rev-parse", "--git-common-dir"],
        capture_output=True,
        text=True,
        check=True,
    )
    common_dir = Path(proc.stdout.strip())
    if not common_dir.is_absolute():
        common_dir = (repo_root / common_dir).resolve()
    exclude_file = common_dir / "info" / "exclude"
    exclude_file.parent.mkdir(parents=True, exist_ok=True)
    existing = exclude_file.read_text(encoding="utf-8") if exclude_file.exists() else ""
    existing_lines = set(existing.splitlines())
    needed = [f"/{asset_dir_name}/{name}" for name in TOP_SYMLINK_DIRS]
    missing = [line for line in needed if line not in existing_lines]
    if missing:
        prefix = "" if (not existing or existing.endswith("\n")) else "\n"
        block = prefix + f"\n# Syncthing {asset_dir_name} 顶层符号链接（兼容旧分支 worktree）\n" + "\n".join(missing) + "\n"
        with exclude_file.open("a", encoding="utf-8") as f:
            f.write(block)


def merge_move(src: Path, dst: Path, stats: dict[str, int]) -> None:
    """将 src 移动到 dst；若 dst 已存在且双方都是目录，则递归合并不冲突项。"""
    if not dst.exists() and not dst.is_symlink():
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dst))
        stats["adopted"] += 1
        return

    if src.is_dir() and not src.is_symlink() and dst.is_dir() and not dst.is_symlink():
        for child in sorted(src.iterdir()):
            if should_skip(child.name):
                continue
            merge_move(child, dst / child.name, stats)
        remaining = [c for c in src.iterdir() if not should_skip(c.name)]
        if not remaining:
            shutil.rmtree(src)
        return

    print(f"  ! 跳过冲突（目标已存在）：{src} -> {dst}", file=sys.stderr)
    stats["skipped"] += 1


def adopt_entry(
    repo_root: Path,
    asset_dir: Path,
    asset_dir_name: str,
    sync_root: Path,
    rel: str,
    tracked_files: set[str],
    tracked_dirs: set[str],
    stats: dict[str, int],
) -> None:
    local_path = asset_dir / rel
    if not local_path.exists() and not local_path.is_symlink():
        return
    if local_path.is_symlink() or rel in tracked_files:
        return

    if rel in tracked_dirs or rel in ALWAYS_RECURSE_DIRS:
        if local_path.is_dir():
            for child in sorted(local_path.iterdir()):
                if should_skip(child.name):
                    continue
                adopt_entry(
                    repo_root, asset_dir, asset_dir_name, sync_root,
                    f"{rel}/{child.name}", tracked_files, tracked_dirs, stats,
                )
        return

    ignored = is_git_ignored(repo_root, asset_dir_name, rel)
    if not ignored and local_path.is_dir():
        ignored = dir_all_files_git_ignored(repo_root, asset_dir, asset_dir_name, rel)
    if not ignored:
        print(f"  ! 未被 git 忽略，保持原位：{asset_dir_name}/{rel}", file=sys.stderr)
        stats["skipped"] += 1
        return

    sync_path = sync_root / rel
    merge_move(local_path, sync_path, stats)
    if not local_path.exists() and not local_path.is_symlink() and sync_path.exists():
        local_path.parent.mkdir(parents=True, exist_ok=True)
        local_path.symlink_to(sync_path)
        stats["linked"] += 1


def link_entry(
    asset_dir: Path,
    asset_dir_name: str,
    sync_root: Path,
    rel: str,
    tracked_files: set[str],
    tracked_dirs: set[str],
    stats: dict[str, int],
) -> None:
    sync_path = sync_root / rel
    if not sync_path.exists() or rel in tracked_files:
        return

    local_path = asset_dir / rel

    if rel in tracked_dirs or rel in ALWAYS_RECURSE_DIRS:
        if sync_path.is_dir():
            local_path.mkdir(parents=True, exist_ok=True)
            for child in sorted(sync_path.iterdir()):
                if should_skip(child.name):
                    continue
                link_entry(
                    asset_dir, asset_dir_name, sync_root,
                    f"{rel}/{child.name}", tracked_files, tracked_dirs, stats,
                )
        return

    if local_path.is_symlink():
        if local_path.resolve() == sync_path.resolve():
            stats["unchanged"] += 1
            return
        local_path.unlink()
    elif local_path.exists():
        print(
            f"  ! 本地已存在非符号链接路径，跳过（可先执行 --adopt 合并）：{asset_dir_name}/{rel}",
            file=sys.stderr,
        )
        stats["skipped"] += 1
        return

    local_path.parent.mkdir(parents=True, exist_ok=True)
    local_path.symlink_to(sync_path)
    stats["linked"] += 1


def main() -> int:
    parser = argparse.ArgumentParser(description="同步挂载 Syncthing 项目大文件/美术资源符号链接")
    parser.add_argument(
        "target",
        nargs="?",
        default=str(Path(__file__).resolve().parents[2]),
        help="目标仓库或 worktree 根目录（默认当前脚本所在仓库根）",
    )
    parser.add_argument(
        "--asset-dir",
        default=os.environ.get("PROJECT_SYNC_ASSET_DIR", DEFAULT_ASSET_DIR),
        help=f"仓库内资源目录名（默认 {DEFAULT_ASSET_DIR}）",
    )
    parser.add_argument(
        "--sync-root",
        default=os.environ.get("PROJECT_ART_SYNC_DIR", str(DEFAULT_SYNC_ROOT)),
        help=f"Syncthing 项目同步目录（默认 {DEFAULT_SYNC_ROOT}）",
    )
    parser.add_argument(
        "--adopt",
        action="store_true",
        help="将目标目录中被 git 忽略的制作资料迁入 Syncthing 目录并替换为符号链接",
    )
    args = parser.parse_args()

    repo_root = Path(args.target).resolve()
    asset_dir_name = args.asset_dir.strip("/")
    asset_dir = repo_root / asset_dir_name
    sync_root = Path(args.sync_root).expanduser().resolve()

    if not asset_dir.is_dir():
        print(f"  ! 未找到 {asset_dir_name} 目录，跳过：{asset_dir}", file=sys.stderr)
        return 0

    if args.adopt:
        for d in ENSURE_SYNC_DIRS:
            (sync_root / d).mkdir(parents=True, exist_ok=True)
    elif not sync_root.is_dir():
        print(f"  ! 未找到 Syncthing 目录，跳过挂载：{sync_root}", file=sys.stderr)
        return 0

    tracked_files, tracked_dirs = get_tracked_sets(repo_root, asset_dir_name)
    ensure_common_exclude(repo_root, asset_dir_name)
    stats = {"adopted": 0, "linked": 0, "unchanged": 0, "skipped": 0}

    if args.adopt:
        for root_name in MANAGED_ROOTS:
            adopt_entry(
                repo_root, asset_dir, asset_dir_name, sync_root,
                root_name, tracked_files, tracked_dirs, stats,
            )

    for root_name in MANAGED_ROOTS:
        if (sync_root / root_name).exists():
            link_entry(asset_dir, asset_dir_name, sync_root, root_name, tracked_files, tracked_dirs, stats)

    print(
        f"  {asset_dir_name} Syncthing 挂载完成（{sync_root}）："
        f"新增链接 {stats['linked']}，已存在 {stats['unchanged']}"
        + (f"，迁入 {stats['adopted']}" if args.adopt else "")
        + (f"，跳过 {stats['skipped']}" if stats["skipped"] else "")
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
