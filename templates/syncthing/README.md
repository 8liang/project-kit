# Syncthing 项目大文件同步与 Worktree 零复制共享模板

适用于需要长期备份/多机同步、但不适合进 Git 的项目大文件（游戏美术制作稿、自媒体视频与声纹母本等）。

## 目录隔离规范

Syncthing 根目录下按 `<project-slug>`（默认与项目 FNS vault 名一致）分目录，避免多项目混放：

| 类别 | 本机 Syncthing 路径 | NAS 对应路径 | 接入方式 |
|---|---|---|---|
| 游戏美术 / 仓库内制作资料 | `~/Sync/game-art/<project>/` | `/home/samba/Share/Sync/game-art/<project>/` | 仓库 `art/` 内通过 `sync-art-links.py` 建符号链接；所有 worktree 零复制共享 |
| 自媒体视频 / 媒体资料 | `~/Sync/media-work/<project>/media-pack/` | `/home/samba/Share/Sync/media-work/<project>/media-pack/` | 放到 `$HOME/.local/share/<project>-media-pack` 符号链接，所有 worktree 天然共享 |
| 声纹母本 / 独立参考音频 | `~/Sync/media-work/<project>/voice-refs/` | `/home/samba/Share/Sync/media-work/<project>/voice-refs/` | 仅同步 `.wav` 等小素材并建链回工具目录；Python 虚拟环境留在本地不入同步 |

## `.stignore` 推荐规则

`~/Sync/game-art/.stignore` 与 `~/Sync/media-work/.stignore` 建议至少包含：

```gitignore
(?d).DS_Store
(?d)._*
(?d)Thumbs.db
(?d)node_modules
(?d)__pycache__
(?d)*.pyc
(?d).venv
(?d).cache
(?d).remotion
```

## 启用方式

- **初始化新项目时**：
  ```bash
  python3 ~/.agents/skills/project-kit/scripts/init_project.py run \
    --project <绝对路径> --vault <slug> --title '<标题>' --with-syncthing-art
  ```
- **已有项目增量接入**：
  ```bash
  python3 ~/.agents/skills/project-kit/scripts/init_project.py syncthing \
    --project <绝对路径> --vault <slug> --title '<标题>'
  ```
- **迁入本地已有的 Git 忽略资料**（如在 `art/exports/` 或 `art/sources/` 新建了目录）：
  ```bash
  python3 art/scripts/sync-art-links.py --adopt
  ```

## 关键注意点

1. **`.gitignore` 不加尾随斜杠**：Git 对 `/work/` 仅匹配真实目录，不匹配符号链接；必须写 `/work`（或由脚本自动补进共享 `.git/info/exclude`）。
2. **绝不把虚拟环境与 `node_modules` 放进 Syncthing**：会破坏 venv 硬编码路径并产生数万个小文件同步抖动。
3. **CI / 无 Syncthing 机器兼容**：`sync-art-links.py` 在找不到 `~/Sync/game-art/<project>` 时自动打印提示并正常退出（exit 0），不阻塞 `setup-worktree.sh`。
