# 安装与首次初始化

需要沿用已有小暖并在 Hermes、Alma、Codex、Claude 之间切换前台或运行独立后台时，先读 [档案接管与切换](portable-profile.md) 与 [前台适配器 v1](runtime-adapters.md)（已有档案用 `adopt`，全新身份才用 `init`）。单独预览核心仅需 `npm --prefix mcp-server ci && npm --prefix mcp-server run build:core`，再向 `python3 -m xiaonuan_core` 标准输入传入 `{"text":"你好"}`。

以下适用于 Hermes Agent 原生部署：支持 Linux `systemd` 与跨平台 `portable` 模式（预构建包见 [服务器安装包说明](server-installation.md)）。`python3 install.py --hermes` 与 `python3 hermes-integration/install.py` 默认按 [扩展清单](hermes-addons.md) 一次准备基础与邮箱 skills；`--addons none` 仅更新 Soul。

## 一、从私有库安装小暖（维护者）

1. **保留身份与状态**：沿用现有 `config/persona.yaml`（若有 `config/persona.local.json` 则优先）和原 `HERMES_HOME`。安装器更新插件与运行副本，保留 `state/xiaonuan-soul/`、`traits_ocean.json`、宿主配置、认证与 `SOUL.md`。
2. **检查或安装宿主**：运行 `command -v hermes && hermes --version`。确认缺失时按官方脚本安装并初始化：
   ```bash
   mkdir -p .tmp/hermes-install
   curl -fL --proto '=https' --tlsv1.2 https://hermes-agent.nousresearch.com/install.sh -o .tmp/hermes-install/install.sh &&
     bash .tmp/hermes-install/install.sh
   hermes setup
   ```
3. **构建、验证与安装**（需 Node.js 18+、npm、Python 3.9+ 及系统 IANA 时区数据）：
   ```bash
   cd mcp-server && npm ci && npm test && cd ..
   python3 hermes-integration/install.py
   hermes plugins enable xiaonuan-soul
   hermes plugins list
   ```
   自定义路径可传 `--home "$HERMES_HOME" --units "/absolute/path/to/systemd-user-units"`。部署前可用 `python3 hermes-integration/host-check.py --source /absolute/path/to/hermes-agent --coding --memory` 静态校验宿主源码契约。
4. **启用维护任务与验收（仅 Linux systemd）**：
   ```bash
   systemctl --user daemon-reload
   systemctl --user enable --now xiaonuan-soul-decay.timer xiaonuan-soul-reflection.timer
   systemctl --user start xiaonuan-soul-decay.service xiaonuan-soul-reflection.service
   ```
   按实际进程管理方式重启 Hermes 网关或重开 CLI。用合成事项验证身份自我介绍、纯任务直接响应、`xiaonuan_companion` 保存／更正／遗忘、跨会话保留及群聊隔离。主动跟进需宿主开放 `allow_gateway_injection: true`；自主生活与分层总结默认关闭，配置见 [Hermes 运行机制](../hermes-integration/README.md)。

## 二、其他使用者创建自己的伙伴

切勿复制维护者的 `config/persona.yaml`、`data/`、`logs/`、`mcp-server/gateway_data/` 或 Hermes state。在干净代码目录构建并运行向导：

```bash
cd mcp-server && npm ci && npm run build && cd ..
node init-persona.mjs
cd mcp-server && npm test && cd ..
```

向导从中性模板 `config/persona.example.json` 交互生成 `config/persona.local.json`（权限 `0600`，拒绝覆盖已有配置，损坏不回退）。完成后按第一部分安装到使用者自己的干净 `HERMES_HOME`。

## 三、DSH 可选入口与配置优先级

- **DSH 插件**：`dsh-xiaonuan 0.2.0` 适配 Desktop `0.2.2-rc.5`（构建需 Node.js `>=24.9.0`），提供 **Hermes 日常**与 **DSH 编程**双预设，详见 [DSH 插件手册](../dsh-plugin/README.md)。
- **人格优先级**：`config/persona.local.json` > `config/persona.yaml` > Hermes 安装副本内 `config/persona.json` 快照（系统提示只注入 AI 配置，不含 `master`；本机 `traits_ocean.json` 覆盖继续生效）。修改源配置后需重新安装并重启宿主。
