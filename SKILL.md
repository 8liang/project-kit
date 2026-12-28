---
name: project-kit
description: 项目代理环境的统一入口，取代 project-init、syncing-agent-mcp、project-memory（文档里提到这三个旧名时用本技能）。Use when 初始化 / 新建项目（AGENTS.md、FNS vault、worktree 脚本、Obsidian、Syncthing 美术同步）；同步或修复 Cursor、Claude Code、Codex、Zcode、Qoder、Antigravity / T3 Code 的 MCP、skills、AGENTS.md 配置漂移与认证；or when project history may affect a task, or a durable decision, constraint, or pitfall should be read from or saved to shared project memory (FNS memory/, else docs/memory/).
---

# Project Kit

一个技能管三件事。先判断属于哪一件，**只读对应的 reference**，再按它执行。

| 要做的事 | 读 | 脚本 |
|---|---|---|
| 初始化新项目，或给已有项目接入 Syncthing 美术同步 | `references/init.md` | `scripts/init_project.py` |
| 对齐各端 MCP / skills / `AGENTS.md`，排查某一端 MCP 连不上 | `references/sync.md` | `scripts/sync_agent_config.py` |
| 查历史决策，或写入长期记忆 | `references/memory.md` | 无 |

路径都相对本技能目录。脚本从这里直接运行，不要拷进业务仓库。

## 没说具体做什么时

用户只调用技能、没给任务时，看项目根目录：

- 有 `.agents/mcp.json` 或任一端的 MCP 配置 → 按同步处理。
- 没有，但有 `scripts/setup-worktree.sh`（多半是新 worktree）→ 运行它。
- 都没有 → 按初始化处理。初始化会新建 FNS vault，先报出项目目录和 vault 名，等用户确认再执行。

记忆不需要单独触发：任务受历史决策影响时先查，得到长期有效的结论时写回。

## 三件事的衔接

- 初始化已包含一次同步，并建好 FNS 记忆索引，做完不用再跑同步。
- 初始化或同步中做出的非显而易见的取舍，按 `references/memory.md` 写进项目记忆。

## 始终成立的约束

- **记忆只有一个位置**：有 FNS 工具就写 FNS `memory/`，没有才写仓库 `docs/memory/`，不双写。索引 `MEMORY.md` 一条一行，正文放目标笔记。
- **MCP 只有一个源**：`.agents/mcp.json`。各端文件是生成的，不手改。
- **Skills 只有一个源**：`.agents/skills/`。各端目录是指向它的 symlink。
- **指引只有一个源**：`AGENTS.md`。`CLAUDE.md` 固定为 `@AGENTS.md`。
- 项目自己的 `AGENTS.md` 有更严的规定时，以项目为准。
