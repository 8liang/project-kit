---
name: project-setup
description: 项目初始化时的配置决策
---

# 项目初始化

- 由全局 skill `project-kit` 初始化：本地仓库 `__PROJECT__`，FNS vault `__VAULT__`，本地 Obsidian 目录 `__OBSIDIAN__`。
- `.agents/mcp.json` 不入库，新机器克隆后须先建好它，再运行 `scripts/setup-worktree.sh`。
- `scripts/setup-worktree.sh` 初始不安装依赖；引入包管理器后需补上对应步骤。
