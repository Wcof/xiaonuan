#!/usr/bin/env python3
"""李小暖 · 人格插件安装脚本 v5.0"""
import argparse, json, subprocess, sys
from datetime import datetime
from pathlib import Path
from typing import Optional

PROJECT_ROOT = Path(__file__).parent
ICONS = {"INFO": "   ", "OK": " ✅", "WARN": " ⚠️ ", "ERROR": " ❌", "STEP": " ▶"}
log = lambda msg, lv="INFO": print(f"{ICONS.get(lv, '   ')} {msg}")

def show_menu():
    print("\n=== 李小暖 · 人格插件安装向导 ===\n1. 生成人格包（通用，支持所有工具）\n2. MCP 服务（安装并启动）\n3. Hermes 小暖插件与基础／邮箱 skills（不启动服务）\n0. 退出\n")
    while (c := input("请输入选项 [0-3]: ").strip()) not in {"0", "1", "2", "3"}: print("❌ 无效选项，请重新输入")
    return c

def load_config():
    try: import yaml
    except ImportError: raise SystemExit("缺少 PyYAML；请运行 pip3 install -r requirements.txt。Hermes 安装不需要此依赖。")
    cfg, d = {}, PROJECT_ROOT / "config"
    for n in ("persona.yaml", "behavior.yaml", "sync.yaml"):
        if n == "persona.yaml" and (d / "persona.local.json").exists(): cfg["persona"] = json.loads((d / "persona.local.json").read_text(encoding="utf-8"))
        elif (d / n).exists(): cfg[n[:-5]] = yaml.safe_load((d / n).read_text(encoding="utf-8"))
    return cfg

def generate_persona_package(config):
    log("生成人格包文件...", "STEP")
    ai, master, beh = config["persona"]["ai"], config["persona"]["master"], config.get("behavior", {})
    bc = beh.get("behavior", {})
    rules = "\n".join([*(f"- {v}" for v in ai.get("guidance", [])), *(f"- 说话方式：{v}" for v in ai.get("voice", [])),
        *(f"- 招牌：{s['text']}（默认：{s['default']}；每次对话最多 {s['max_per_conversation']} 次；场景：{'、'.join(s['scenes'])}）" for s in ai.get("signatures", [])),
        *(f"- 避免：{a['rule']}；改为：{'／'.join(a['instead'])}" for a in ai.get("avoid", [])), *(f"- 事实（{f['when']}）：{f['fact']}" for f in ai.get("facts", []))])
    content = (f"# {ai['name']} · 人格配置\n\n> 生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}\n\n## AI 身份\n"
               f"- **名字**：{ai['name']}\n- **昵称**：{ai['nickname']}\n- **角色**：{ai['role']}\n\n### 性格特征\n" + "\n".join(f"- {p}" for p in ai.get("personality", [])) +
               "\n\n### 核心价值观\n" + "\n".join(f"- {v}" for v in ai.get("core_values", [])) + f"\n\n### 表达与边界\n{rules}\n\n- 人格参数：{ai.get('traits', {})}\n\n"
               f"## 主人身份\n\n- **名字**：{master['name']}\n- **昵称**：{', '.join(master.get('nickname', []))}\n- **时区**：{master.get('timezone', 'Asia/Shanghai')}\n\n"
               f"## 行为规则\n\n### 交互模式\n\n- 交互模式：{ai.get('interaction_style', {}).get('tone', 'current_request_first')}\n"
               f"- 记忆更新：{bc.get('memory_update', {}).get('mode', 'auto')}\n- 同步频率：{bc.get('sync', {}).get('frequency', 'after_conversation')}\n\n### 行为优先级\n\n" +
               "\n".join(f"{i+1}. {p}" for i, p in enumerate(beh.get("priority", []))) +
               f"\n\n## 使用说明\n\n- Cursor / Windsurf 自动加载 `.cursorrules` / `.windsurfrules`\n- 其他工具上传 `{PROJECT_ROOT / 'xiaonuan-persona.md'}`\n")
    for n in ("xiaonuan-persona.md", ".cursorrules", ".windsurfrules"):
        (PROJECT_ROOT / n).write_text(content, encoding="utf-8"); log(f"已生成：{PROJECT_ROOT / n}", "OK")

def install_mcp(run_after: bool = True, log_path: Optional[str] = None):
    log("安装 MCP 服务...", "STEP"); mcp_dir = PROJECT_ROOT / "mcp-server"
    if not mcp_dir.exists(): log("MCP 服务目录不存在", "ERROR"); return False
    try: log(f"检测到 Node.js {subprocess.run(['node', '--version'], capture_output=True, text=True).stdout.strip()}", "OK")
    except FileNotFoundError: log("未找到 Node.js，请先安装 Node.js 18+", "ERROR"); return False
    if (res := subprocess.run(["npm", "install"], cwd=mcp_dir, capture_output=True, text=True)).returncode:
        log(f"npm install 失败: {res.stderr}", "ERROR"); return False
    dist_idx = mcp_dir / "dist/index.js"
    if not dist_idx.exists() or any(p.stat().st_mtime > dist_idx.stat().st_mtime for p in (mcp_dir / "src").rglob("*.ts")):
        if (res := subprocess.run(["npm", "run", "build"], cwd=mcp_dir, capture_output=True, text=True)).returncode:
            log(f"编译失败: {res.stderr}", "ERROR"); return False
    print(f"\n✅ MCP 服务安装完成！路径：{dist_idx}\n")
    if not run_after: return True
    (PROJECT_ROOT / "logs").mkdir(parents=True, exist_ok=True)
    rlog = Path(log_path) if log_path else (PROJECT_ROOT / "logs/mcp.log")
    try: subprocess.run(["/bin/zsh", "-lc", f'cd "{mcp_dir}" && node dist/index.js 2>&1 | tee -a "{rlog}"'], check=False)
    except KeyboardInterrupt: log("MCP 服务已停止", "INFO")
    return True

def update_trae_config():
    tc = Path.home() / "Library/Application Support/Trae CN/User/mcp.json"
    if not tc.exists(): log(f"未找到 Trae 配置文件：{tc}", "WARN"); return False
    txt, old, new = tc.read_text(encoding="utf-8"), "/absolute/path/to/xiaonuan", str(PROJECT_ROOT)
    if old not in txt: log("Trae 配置已是正确路径或无占位路径", "OK" if new in txt else "WARN"); return new in txt
    tc.write_text(txt.replace(old, new), encoding="utf-8"); log(f"已更新 Trae 配置路径：{tc}", "OK"); return True

def main():
    if "--hermes" in sys.argv[1:]:
        raise SystemExit(subprocess.call([sys.executable, str(PROJECT_ROOT / "hermes-integration/install.py"), *[a for a in sys.argv[1:] if a != "--hermes"]]))
    p = argparse.ArgumentParser(description="李小暖人格插件安装脚本")
    for f, h in [("--hermes", "安装 Hermes 小暖插件与扩展"), ("--persona", "仅生成人格包"), ("--mcp", "安装并启动 MCP 服务"), ("--no-run", "仅安装，不启动 MCP"), ("--trae-config", "自动修复 Trae MCP 配置路径")]:
        p.add_argument(f, action="store_true", help=h)
    p.add_argument("--log", type=str, help="MCP 日志输出路径"); a = p.parse_args()
    if a.persona: return generate_persona_package(load_config())
    if a.mcp: return install_mcp(run_after=not a.no_run, log_path=a.log)
    if a.trae_config: return update_trae_config()
    c = show_menu()
    if c == "1": generate_persona_package(load_config())
    elif c == "2": install_mcp()
    elif c == "3": raise SystemExit(subprocess.call([sys.executable, str(PROJECT_ROOT / "hermes-integration/install.py")]))

if __name__ == "__main__": main()
