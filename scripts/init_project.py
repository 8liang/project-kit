#!/usr/bin/env python3
"""项目初始化：本地代理配置、FNS vault、worktree 脚本、本地 Obsidian 目录。

  init_project.py run       --project DIR --vault NAME --title TITLE [--with-syncthing-art]  预检并执行全部步骤
  init_project.py syncthing --project DIR --vault NAME --title TITLE   为项目接入 Syncthing 美术资源同步模板
  init_project.py obsidian  --project DIR --vault NAME --title TITLE   只补做 Obsidian 步骤
  init_project.py agents    --project DIR --vault NAME --title TITLE   把 AGENTS.md 同步到 FNS
  init_project.py verify    --project DIR --vault NAME --title TITLE   核对结果（只读）

已有文件、笔记、目录一律不覆盖（agents 命令除外，它就是用来覆盖 fns://AGENTS.md 的）。
退出码：0 完成；1 出错；2 需要决策，尚未改动 FNS；3 除 Obsidian 外均已完成。
"""
import argparse
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
TPL = SKILL / "templates"
FILES = {
    "AGENTS.md": "AGENTS.template.md",
    ".agents/mcp.json": "mcp.json",
    ".claude/settings.local.json": "claude-settings.local.json",
    ".cursor/permissions.json": "cursor-permissions.json",
    "t3.json": "t3.json",
    ".gitignore": "gitignore",
    "scripts/setup-worktree.sh": "setup-worktree.sh",
}
NOTES = {
    "index.md": "notes/index.md",
    "memory/MEMORY.md": "notes/MEMORY.md",
    "memory/project-setup.md": "notes/project-setup.md",
}
LOCAL_ONLY = [".agents/mcp.json", ".agents/mcp_config.json", ".mcp.json", ".cursor/mcp.json",
              ".codex/config.toml", ".zcode/config.json", ".qoder/settings.json",
              ".claude/settings.local.json"]
PLUGIN = "plugins/fast-note-sync"


class Stop(Exception):
    def __init__(self, code, msg):
        super().__init__(msg)
        self.code = code


class Fns:
    """FNS MCP 的最小 HTTP 客户端。新项目的会话里还没有 FNS 工具，只能直连。"""

    def __init__(self, vault=None):
        cfg = json.loads((TPL / "mcp.json").read_text())["mcpServers"]["fns"]
        self.url = cfg["url"]
        self.h = dict(cfg["headers"], Accept="application/json, text/event-stream",
                      Authorization="Bearer " + os.environ[cfg["bearerTokenEnvVar"]])
        self.h["X-Client-Name"] = "project-kit"
        self.h.pop("X-Default-Vault-Name", None)
        if vault:
            self.h["X-Default-Vault-Name"] = vault
        self.rpc("initialize", {"protocolVersion": "2025-03-26", "capabilities": {},
                                "clientInfo": {"name": "project-kit", "version": "1"}})
        self.rpc("notifications/initialized", None, notify=True)

    def rpc(self, method, params, notify=False):
        body = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            body["params"] = params
        if not notify:
            body["id"] = 1
        req = urllib.request.Request(self.url, json.dumps(body).encode(), self.h)
        with urllib.request.urlopen(req, timeout=30) as r:
            sid, text = r.headers.get("Mcp-Session-Id"), r.read().decode()
        if sid:
            self.h["Mcp-Session-Id"] = sid
        if notify or not text:
            return None
        if not text.lstrip().startswith("{"):
            text = [l[5:] for l in text.splitlines() if l.startswith("data:")][-1]
        out = json.loads(text)
        if "error" in out or out["result"].get("isError"):
            raise RuntimeError(json.dumps(out, ensure_ascii=False))
        return out["result"]

    def call(self, tool, **args):
        return self.rpc("tools/call", {"name": tool, "arguments": args})

    def vaults(self):
        return [v["vault"] for v in self.call("vault_list")["structuredContent"]["vaults"]]

    def read(self, path):
        """返回笔记的原始响应文本；不存在返回 None，其它错误照抛。"""
        try:
            r = self.call("note_get", path=path)
        except RuntimeError as e:
            if "not exist" in str(e).lower() or "not found" in str(e).lower():
                return None
            raise
        return r["content"][0]["text"] + "\n" + str((r.get("structuredContent") or {}).get("content", ""))

    def write(self, path, text):
        self.call("note_create_or_update", path=path, content=text)
        if text.strip() not in (self.read(path) or ""):
            raise RuntimeError(f"写入后读回不一致：{path}")


def render(a, name):
    s = (TPL / name).read_text()
    for k, v in (("__VAULT__", a.vault), ("__TITLE__", a.title), ("__PROJECT__", str(a.project)),
                 ("__OBSIDIAN__", str(a.obsidian_root / a.vault))):
        s = s.replace(k, v)
    return s


def git(a, *args):
    return subprocess.run(["git", "-C", str(a.project), *args], capture_output=True, text=True)


def preflight(a):
    """在产生任何改动之前查完所有前提。"""
    bad = []
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", a.vault):
        bad.append("vault 名只能用小写字母、数字与连字符")
    if not os.environ.get("FNS_API_KEY"):
        bad.append("缺少环境变量 FNS_API_KEY")
    for c in ("git", "codegraph"):
        if not shutil.which(c):
            bad.append(f"找不到命令 {c}")
    if not (SKILL / "scripts/sync_agent_config.py").is_file():
        bad.append(f"project-kit 安装不完整，缺少 {SKILL}/scripts/sync_agent_config.py")
    if not (a.obsidian_root / "core/.obsidian" / PLUGIN / "data.json").is_file():
        bad.append(f"找不到 Obsidian 模板库：{a.obsidian_root}/core")
    if a.project.is_dir():
        top = git(a, "rev-parse", "--show-toplevel")
        if top.returncode == 0 and Path(top.stdout.strip()).resolve() != a.project:
            bad.append(f"目标目录位于另一个仓库内：{top.stdout.strip()}")
    if bad:
        raise Stop(1, "预检未通过，尚无改动：\n  - " + "\n  - ".join(bad))

    ask = []
    if a.vault in Fns().vaults() and not a.use_existing_vault:
        ask.append(f"FNS vault `{a.vault}` 已存在。确认就是要用它时加 --use-existing-vault，否则换名")
    diff = [p for p, t in FILES.items()
            if (a.project / p).exists() and (a.project / p).read_text() != render(a, t)]
    claude = a.project / "CLAUDE.md"
    if claude.exists() and claude.read_text().strip() != "@AGENTS.md":
        diff.append("CLAUDE.md")
    if diff and not a.accept_existing:
        ask.append("以下文件已存在且内容不同，请先把模板内容合并进去，再加 --accept-existing 重跑：" + ", ".join(diff))
    if ask:
        raise Stop(2, "需要决策，尚无改动：\n  - " + "\n  - ".join(ask))
    print("预检通过")


def step_files(a):
    a.project.mkdir(parents=True, exist_ok=True)
    if git(a, "rev-parse", "--git-dir").returncode:
        subprocess.run(["git", "init", "-q", str(a.project)], check=True)
        print("已初始化 git 仓库")
    todo = {p: render(a, t) for p, t in FILES.items()}
    todo["CLAUDE.md"] = "@AGENTS.md\n"
    for p, text in todo.items():
        f = a.project / p
        if f.exists():
            print("保留已有", p)
            continue
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)
        print("已写入", p)
    (a.project / "scripts/setup-worktree.sh").chmod(0o755)


def step_fns(a):
    c = Fns()
    if a.vault in c.vaults():
        print("使用已有 vault", a.vault)
    else:
        c.call("vault_create_or_update", vault=a.vault)
        print("已创建 vault", a.vault)
    c = Fns(a.vault)
    notes = {p: render(a, t) for p, t in NOTES.items()}
    notes["AGENTS.md"] = (a.project / "AGENTS.md").read_text()
    for p, text in notes.items():
        if c.read(p) is None:
            c.write(p, text)
            print("已写入 fns://" + p)
        else:
            print("保留已有 fns://" + p)


def step_setup(a):
    r = subprocess.run([str(a.project / "scripts/setup-worktree.sh")], stdin=subprocess.DEVNULL,
                       capture_output=True, text=True, env={"SYNC_SKILL_DIR": str(SKILL), **os.environ})
    if r.returncode:
        raise Stop(1, "setup-worktree.sh 失败：\n" + (r.stdout + r.stderr)[-3000:])
    print("已生成各端 MCP 配置、skills 链接与 codegraph 索引")


def step_syncthing(a):
    """接入 Syncthing 项目隔离大文件/美术同步模板（零复制 worktree 符号链接）。"""
    sync_script = a.project / "art/scripts/sync-art-links.py"
    if not sync_script.exists():
        sync_script.parent.mkdir(parents=True, exist_ok=True)
        sync_script.write_text(render(a, "syncthing/sync-assets.py"))
        sync_script.chmod(0o755)
        print("已写入 art/scripts/sync-art-links.py")
    else:
        print("保留已有 art/scripts/sync-art-links.py")

    art_gi = a.project / "art/.gitignore"
    if not art_gi.exists():
        art_gi.parent.mkdir(parents=True, exist_ok=True)
        art_gi.write_text(render(a, "syncthing/art.gitignore"))
        print("已写入 art/.gitignore")
    else:
        print("保留已有 art/.gitignore")

    setup_sh = a.project / "scripts/setup-worktree.sh"
    if setup_sh.is_file():
        content = setup_sh.read_text()
        if "sync-art-links.py" not in content:
            hook = (
                '\nif [ -f "$TARGET/art/scripts/sync-art-links.py" ]; then\n'
                '  step "Syncthing 美术资源挂载"\n'
                '  python3 "$TARGET/art/scripts/sync-art-links.py" "$TARGET"\n'
                "fi\n"
            )
            marker = "\nprintf '\\n== 完成 ==\\n'"
            if marker in content:
                content = content.replace(marker, hook + marker, 1)
            else:
                content = content.rstrip() + "\n" + hook
            setup_sh.write_text(content)
            print("已向 scripts/setup-worktree.sh 接入 Syncthing 挂载步骤")

    base_sync = Path.home() / "Sync" / "game-art"
    if base_sync.is_dir():
        proj_sync = base_sync / a.vault
        for sub in ("references", "work", "concepts", "exports", "sources"):
            (proj_sync / sub).mkdir(parents=True, exist_ok=True)
        print("已就绪 Syncthing 项目目录", proj_sync)
        subprocess.run([sys.executable, str(sync_script), str(a.project)], check=True)
    else:
        print(f"未检测到 {base_sync}，已写入模板脚本，配置 Syncthing 后重跑 scripts/setup-worktree.sh 即可挂载")


def step_obsidian(a):
    src, vault = a.obsidian_root / "core/.obsidian", a.obsidian_root / a.vault
    dst = vault / ".obsidian"
    reg = json.loads(a.obsidian_registry.read_text())
    listed = any(v["path"] == str(vault) for v in reg["vaults"].values())
    if listed and vault.exists():
        print("保留已有 Obsidian 目录", vault)
        return
    # Obsidian 运行中会用内存里的列表覆盖注册表，改了也会丢。
    if subprocess.run(["pgrep", "-x", "Obsidian"], capture_output=True).returncode == 0:
        raise Stop(3, "Obsidian 正在运行，未创建本地目录。请用户退出 Obsidian 后执行 obsidian 子命令")
    if not vault.exists():
        (dst / PLUGIN).mkdir(parents=True)
        for f in ("app", "appearance", "community-plugins", "core-plugins", "graph"):
            shutil.copy(src / f"{f}.json", dst)
        # 只复制程序文件；fileHashMap / syncHashMap / folderSnapshot 是 core 的同步状态，不能带。
        for f in ("main.js", "manifest.json", "styles.css"):
            shutil.copy(src / PLUGIN / f, dst / PLUGIN)
        d = json.loads((src / PLUGIN / "data.json").read_text())
        d["vault"] = a.vault
        (dst / PLUGIN / "data.json").write_text(json.dumps(d, indent=2, ensure_ascii=False))
    if not listed:
        shutil.copy2(a.obsidian_registry, str(a.obsidian_registry) + ".bak")
        reg["vaults"][secrets.token_hex(8)] = {"path": str(vault), "ts": int(time.time() * 1000)}
        a.obsidian_registry.write_text(json.dumps(reg, separators=(",", ":"), ensure_ascii=False))
    print("已创建 Obsidian 目录", vault)


def verify(a):
    ok = True

    def check(name, good, hint=""):
        nonlocal ok
        ok &= bool(good)
        print(("[通过] " if good else "[未过] ") + name + ("" if good or not hint else " — " + hint))

    for p in [*FILES, "CLAUDE.md"]:
        if not (a.project / p).is_file():
            check(f"本地文件 {p}", False)
    leaked = [p for p in LOCAL_ONLY if (a.project / p).exists() and git(a, "check-ignore", "-q", p).returncode]
    check("本机配置均已被 git 忽略", not leaked, "补进 .gitignore：" + ", ".join(leaked))
    names = {json.loads((a.project / f).read_text())["mcpServers"]["fns"]["headers"]["X-Default-Vault-Name"]
             for f in (".agents/mcp.json", ".mcp.json") if (a.project / f).is_file()}
    check("MCP 指向本项目 vault", names == {a.vault}, f"实际为 {names}")
    check("skills 链接", (a.project / ".claude/skills/project-bootstrap/SKILL.md").is_file())

    c = Fns(a.vault) if a.vault in Fns().vaults() else None
    check(f"FNS vault {a.vault}", c)
    if c:
        check("fns://AGENTS.md 与本地一致",
              (a.project / "AGENTS.md").read_text().strip() in (c.read("AGENTS.md") or ""), "执行 agents 子命令")
        missing = [p for p in NOTES if c.read(p) is None]
        check("初始笔记齐全", not missing, "缺 " + ", ".join(missing))

    vault, want = a.obsidian_root / a.vault, ["AGENTS.md", *NOTES]
    cfg = vault / ".obsidian" / PLUGIN / "data.json"
    check("Obsidian 插件配置", cfg.is_file() and json.loads(cfg.read_text())["vault"] == a.vault)
    if cfg.is_file():
        end = time.time() + a.wait
        while not all((vault / p).is_file() for p in want) and time.time() < end:
            time.sleep(0.5)
        check("笔记已同步到本地", all((vault / p).is_file() for p in want),
              f'执行 open "obsidian://open?vault={a.vault}"；若弹出信任提示需用户点击')
    check("已有提交（worktree 的前提）", git(a, "rev-parse", "-q", "--verify", "HEAD").returncode == 0, "首次提交后才能建 worktree")
    return 0 if ok else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["run", "syncthing", "obsidian", "agents", "verify"])
    ap.add_argument("--project", required=True, type=lambda p: Path(p).expanduser().resolve())
    ap.add_argument("--vault", required=True)
    ap.add_argument("--title", required=True)
    ap.add_argument("--use-existing-vault", action="store_true", help="确认使用已存在的 vault")
    ap.add_argument("--accept-existing", action="store_true", help="已合并好已有文件，保留它们继续")
    ap.add_argument("--with-syncthing-art", action="store_true", help="同时接入 Syncthing 美术资源同步与 worktree 零复制挂载模板")
    ap.add_argument("--wait", type=float, default=15, help="verify 等待 Obsidian 同步的秒数")
    ap.add_argument("--obsidian-root", type=Path, default=Path.home() / "Documents/Obsitian")
    ap.add_argument("--obsidian-registry", type=Path,
                    default=Path.home() / "Library/Application Support/obsidian/obsidian.json")
    a = ap.parse_args(argv)
    try:
        if a.command == "verify":
            return verify(a)
        if a.command == "agents":
            Fns(a.vault).write("AGENTS.md", (a.project / "AGENTS.md").read_text())
            print("已同步 fns://AGENTS.md")
        elif a.command == "syncthing":
            step_syncthing(a)
        elif a.command == "obsidian":
            step_obsidian(a)
        else:
            preflight(a)
            steps = [step_files, step_fns]
            if a.with_syncthing_art:
                steps.append(step_syncthing)
            steps.extend([step_setup, step_obsidian])
            for step in steps:
                step(a)
    except Stop as e:
        print(e, file=sys.stderr)
        return e.code
    return 0


if __name__ == "__main__":
    sys.exit(main())
