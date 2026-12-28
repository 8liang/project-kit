# project-kit

个人项目的代理环境技能，合并自 `project-init`、`syncing-agent-mcp`、`project-memory`。

| 能力 | 说明 |
|---|---|
| 初始化 | [references/init.md](references/init.md) |
| 同步各端 MCP / skills / AGENTS.md | [references/sync.md](references/sync.md) |
| 项目记忆的位置与写法 | [references/memory.md](references/memory.md) |

`templates/` 是初始化用的模板，`skills/project-bootstrap/` 是同步时写进各项目的启动技能。

## 安装

```bash
npx skills add 8liang/project-kit -g -a claude-code -a codex -y
```

要直接改源码的机器，用克隆加链接：

```bash
git clone git@github.com:8liang/project-kit.git ~/Workspace/project-kit
ln -s ~/Workspace/project-kit ~/.agents/skills/project-kit
```

旧项目的 `scripts/setup-worktree.sh` 仍调用 `~/.claude/skills/syncing-agent-mcp/scripts/`，需要保留兼容目录（里面不放 `SKILL.md`，所以不会被识别成技能）：

```bash
mkdir -p ~/.agents/skills/syncing-agent-mcp
ln -s ~/.agents/skills/project-kit/scripts ~/.agents/skills/syncing-agent-mcp/scripts
```

## 测试

```bash
python3 scripts/sync_agent_config.py --self-test
```
