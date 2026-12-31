# 服务器安装包说明

交付物 `xiaonuan-server-1.6.1.zip` 内含预构建 Hermes Soul 插件、共享情绪引擎、独立核心与前台适配器、人格初始化、扩展清单（范围见 [Hermes 扩展清单与初始化](hermes-addons.md)）、分层语义模块及离线检查脚本 `verify.py`。包内保留小暖 AI 人格并使用中性使用者模板，不含维护者 `master` 资料、密钥、运行数据或 `node_modules`。可选 Desktop 包 `dsh-xiaonuan-0.2.0.tgz` 单独安装。

## 前置条件与离线预检

- 目标服务器已安装可正常对话的 Hermes、Node.js 18+，以及含 IANA 时区数据（Windows 需 `tzdata`）的 Python 3.9+。专业 CLI 须与 Hermes 同机同账户（Windows 终端需 Git Bash）。
- 校验 `.sha256` 并解压后，在 `xiaonuan-server-1.6.1` 目录执行离线预检（无需 `npm ci`）：
  ```bash
  python3 verify.py
  python3 hermes-integration/host-check.py --source /absolute/hermes/source --coding --memory
  ```
- 如需自定义伙伴名字与称呼，先运行 `node init-persona.mjs` 生成 `config/persona.local.json`（不覆盖已有文件）。

## 安装与启用

```bash
python3 hermes-integration/install.py --home /absolute/hermes/home --service-mode portable
```

- 默认同时安装扩展清单（需网络与匹配的 Hermes 源码版本）；离线或仅更新 Soul 请加 `--addons none`。同一 home 由文件锁串行化备份、独立 runtime 复制与加载器发布。
- `portable` 模式不建系统定时任务，维护命令写入 runtime 的 `maintenance.json`；Linux 使用 `--service-mode systemd` 生成用户单元后，再显式启用：
  ```bash
  export HERMES_HOME="/absolute/hermes/home"
  hermes plugins enable xiaonuan-soul
  systemctl --user daemon-reload
  systemctl --user enable --now xiaonuan-soul-decay.timer xiaonuan-soul-reflection.timer
  ```

## 可选能力与验收要点

- **专业编程 CLI**：将 `config/coding.example.json` 复制为 `<HERMES_HOME>/state/xiaonuan-soul/coding.json`，配置允许目录与可执行路径后启用，详见包内 `CODING.md`（源码 `docs/coding-cli.md`）。
- **Desktop 连接**：按包内 `DESKTOP.md`（源码 `dsh-plugin/README.md`）连接 HTTPS 或本机回环（含 SSH 隧道）Runs API；本人独占 profile 时可用 `identity-admin.py` 显式绑定身份。
- **分层记忆总结**：默认关闭，按 [私人记忆手册](private-memory.md) 配置 `memory.json` 与宿主 `xiaonuan_memory` 辅助任务。
- **部署验收**：`/new` 后用“你是谁”确认助手身份；用合成事项验证 `xiaonuan_companion` 保存、`/new` 跨会话读取、更正、遗忘与多用户隔离；编程任务核对真实退出码、原生审批与不自动换 CLI 重跑。
