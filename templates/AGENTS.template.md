> **启动约定**：凡 `fns://` 路径一律用 FNS MCP 工具读写（vault：`__VAULT__`），不得用本地文件工具。修改本文件后必须同步至 `fns://AGENTS.md`。

# __TITLE__

代码在本地仓库；文档、规则、设计稿、计划、长期记忆的唯一权威在 FNS `__VAULT__` 仓库。

## 知识库访问（按需）

- 需要查架构、规则、设计或工具说明时，读取 `fns://index.md`；仅做局部改动且规则明确时可跳过。
- **FNS 直接调用签名**（懒加载 MCP 可直接调用，无需先读 schema 或 `vault_list`）：
  - 读：`call_mcp_tool(ServerName="fns", ToolName="note_get", Arguments={"path": "index.md"})`
  - 写：`call_mcp_tool(ServerName="fns", ToolName="note_create_or_update", Arguments={"path": "<路径>", "content": "<全文>"})`
  - 查：`call_mcp_tool(ServerName="fns", ToolName="note_list", Arguments={"keyword": "<关键词>", "searchMode": "path"})`（`searchMode`: `"path"` | `"content"`）

## 存储位置与语言规则

| 内容 | 位置 |
|---|---|
| 架构 / 规则 | FNS `architecture/`、`rules/` |
| 设计稿 / 实施计划 | FNS `docs/superpowers/specs/`、`docs/superpowers/plans/` |
| 工具说明 / 调研 | FNS `docs/tools/`、`docs/research/` |
| 长期记忆 | FNS `memory/`（索引 `memory/MEMORY.md`） |
| 凭证 | FNS `memory/credentials.md`（唯一一份，其它文档只链接不抄值） |
| 临时会话 | FNS `sessions/`（定期清理，不存永久知识） |
| 代码 | 本地仓库 |

- 任何 skill（如 `brainstorming`、`writing-plans`）默认输出路径与上表冲突时，**以上表为准，一律存 FNS**。
- FNS 文档一律用**中文**撰写（仅 API 名、标识符、路径、代码块、命令、URL 保留英文）；摘录英文材料须翻译。

## 必须遵守的开发规则

- **知识库同步**：新增或修改功能前先读对应 FNS 文档，改动后同步更新。
- **MCP 配置**：唯一源为 `.agents/mcp.json`（不入库）；改动后用 `project-kit` 技能生成各端配置，不要手改生成文件。
- **Skills**：项目技能只放 `.agents/skills/`，各端 `skills` 目录均为指向它的 symlink。
- **Worktree**：新建后执行 `scripts/setup-worktree.sh`（T3 Code 通过 `t3.json` 自动调用）；它复制 MCP 源、生成各端配置并建立 codegraph 索引。项目新增依赖安装等初始化步骤时，一并加进该脚本。
- **TypeSafe（按需）**：仅涉及 AI 语义判断 / 分类 / 路由 / 提取时使用 `typesafe-ai` 技能，凭据只留服务端；普通任务无需加载。

## 记忆与索引体积红线

- 长期知识用 `project-kit` 技能维护在 FNS `memory/`；历史上下文可能影响决策时按需检索，不作为每轮必读。
- `memory/MEMORY.md` **只做索引**（≤ 15 KB）：一条一行 `- [[目标笔记]] — 一句话钩子`（≤ 80 字）；正文写目标笔记，禁写变更日志、多段正文或流水。
- `index.md` **只做一级导航**（≤ 8 KB）；专题内容增多后挂二级索引。
