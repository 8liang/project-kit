# 项目初始化

把一个仓库配置成统一的代理开发环境：`AGENTS.md`、skills、MCP、独立 FNS vault、worktree 脚本、本地 Obsidian 同步。重复性操作都在脚本里，**不要手工重写模板或逐步仿做**。

## 流程

1. **定参数**。项目目录取用户所在仓库；vault 名默认与目录同名，用户指定了就用用户的；标题默认由目录名得出。能推断就直接做，在结果里说明所用名称。
2. **执行**（`<skill>` 为 `project-kit` 的安装目录）：

   ```bash
   python3 <skill>/scripts/init_project.py run --project <绝对路径> --vault <vault> --title '<标题>'
   ```

3. **按退出码处理**：

   | 退出码 | 含义 | 处理 |
   |---|---|---|
   | 0 | 全部完成 | 继续第 4 步 |
   | 1 | 预检或执行失败 | 按输出修复后重跑 |
   | 2 | 需要决策，尚无改动 | 见下方“已有内容” |
   | 3 | 只差 Obsidian | 请用户退出 Obsidian，再执行 `obsidian` 子命令；不要替用户强退 |

4. **打开并核对**：

   ```bash
   open "obsidian://open?vault=<vault>"
   python3 <skill>/scripts/init_project.py verify --project <绝对路径> --vault <vault> --title '<标题>'
   ```

   “已有提交”未过是正常的，见第 5 步；其余未过项按提示处理。
5. **收尾告知用户**：
   - 仓库没有提交就建不了 worktree。用户没要求提交时先问，不要自行提交。
   - 需在项目目录运行一次 `claude` 批准 `fns` 与 `codegraph`，重开会话后才有 FNS 工具。
   - `index.md` 的“项目目标”待补充；用户已说明产品定位时，直接替他们写进去。

## 已有内容

脚本从不覆盖已有文件和笔记。退出码 2 时：

- **vault 已存在**：可能是重名。向用户确认后，加 `--use-existing-vault` 或换名。
- **文件已存在且不同**：对照 `templates/` 把缺少的内容合并进原文件（`__VAULT__`、`__TITLE__` 换成实际值），保留用户原有规则；`CLAUDE.md` 的正文并入 `AGENTS.md` 后只留 `@AGENTS.md`。再加 `--accept-existing` 重跑。

## 按项目取舍

- 用户给了参考项目时，只搬通用规则与 skills；绑定业务或引擎的（发布、Cocos、叙事等）不搬，并在结果里列出没搬的。
- 技术栈确定后：依赖安装加进 `scripts/setup-worktree.sh` 的 codegraph 步骤之前；常用命令写进 `AGENTS.md`，然后执行 `agents` 子命令同步到 FNS。

## 可选：Syncthing 美术与媒体资源同步

项目包含大量不适合入 Git 的制作资料（游戏美术、自媒体视频/声纹母本等）时，复用 `templates/syncthing/` 模板，按 `<vault>`（项目 slug）做目录隔离，并通过符号链接让所有 worktree 零复制共享：

- **新项目初始化时一并启用**：在 `run` 命令加 `--with-syncthing-art`。
- **已有项目增量接入**：执行 `python3 <skill>/scripts/init_project.py syncthing --project <绝对路径> --vault <vault> --title '<标题>'`，自动写入 `art/scripts/sync-art-links.py`、`art/.gitignore` 并接入 `scripts/setup-worktree.sh`。
- **迁入本地已有忽略资料**：在项目根执行 `python3 art/scripts/sync-art-links.py --adopt`。
- **自媒体 / 媒体工具资料**：按 `templates/syncthing/README.md` 放至 `~/Sync/media-work/<vault>/` 并建符号链接回 `~/.local/share/`，`.stignore` 排除 `node_modules` / `.venv` / `__pycache__`，Python 虚拟环境保留在本地不入同步。

## 常见问题

| 现象 | 处理 |
|---|---|
| 会话里没有 FNS 工具 | 初始化期间属正常，脚本直连 HTTP；之后批准 MCP 并重开会话 |
| worktree 里 MCP 丢失 | 执行 `scripts/setup-worktree.sh`，覆盖旧配置加 `--force` |
| 改了 `.mcp.json` 又被还原 | 它是生成文件，改 `.agents/mcp.json` 后按 `references/sync.md` 重新同步 |
| 笔记没同步到本地 | Obsidian 在后台时连接可能断开，切回窗口会自动补齐 |
| 更换 FNS token | 各 Obsidian vault 共用 `core` 的 token，每个 vault 的插件设置都要改 |

维护：通用规范有变化时改 `templates/`，只影响之后的新项目。
