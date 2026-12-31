# 李小暖（XiaoNuan）

小暖的人格、情绪和记忆规则独立于执行工具。项目本身不提供模型或计费，模型与配额由 Hermes、Alma、Codex、Claude、DSH 等执行工具提供。更换工具时，身份、固定人格和记忆规则保持一致；具体工具调用与私人状态访问取决于接入方式和管理员授权。

## 独立运行核心

需要 Node.js 18+ 和 Python 3.9+。新人格可在构建后运行 `node init-persona.mjs` 创建 `config/persona.local.json`。

```bash
npm --prefix mcp-server ci
npm --prefix mcp-server run build:core
printf '%s\n' '{"text":"请分析这个错误，每次都必须重新下载"}' | python3 -m xiaonuan_core
```

入口接收单条含 `text` 的 UTF-8 JSON，从基准状态输出 `system_prompt`、`xiaonuan_soul_context`、`response_need` 和 `intervention`（仅含 AI 人格，不含 `master`，不调用模型、不写状态或发消息）。`npm --prefix mcp-server run test:core` 在临时目录独立编译并验证。

## 换工具，保留同一份小暖档案

已有 Hermes 私人档案可离线接管（`adopt`），在 Hermes 原生插件、Alma、Codex CLI、Claude Code 本地终端之间切换前台，延续原人格、互动计数、PAD 状态、记忆修订、回应偏好、日记和自述：

```bash
python3 -m xiaonuan_adapters list
python3 -m xiaonuan_adapters check codex
python3 -m xiaonuan_adapters switch "$XIAONUAN_HOME" codex
python3 -m xiaonuan_adapters chat "$XIAONUAN_HOME" codex
```

完整接管与独立后台见 [档案接管与切换](docs/portable-profile.md)，新工具声明与 JSON 转接协议见 [前台适配器 v1](docs/runtime-adapters.md)。每份档案同时仅允许一个前台和一个独立后台；切换前台不转移对外发信权限。

## 当前入口与安装

| 入口 | 用途 |
| --- | --- |
| `xiaonuan_core/` | 人格与 PAD 演算、档案锁与事务、记忆修订与来源、每日反思、生活和语义总结 |
| `xiaonuan_adapters/` / `alma_integration/` | 前台适配器 v1、本人独占交互终端与原 Alma 兼容命令 |
| `drivers/https_reader.py` | 限定白名单的公开 HTTPS 文本读取驱动（不含模型接口） |
| `mcp-server/src/core.ts` & `persona.ts` | 共享意图、PAD、需求、风险判断与人格配置校验 |
| `mcp-server/dist/index.js` | 标准输入／输出 MCP 服务（含 Markdown 7/4/12 时间层滚动聚合与 Topic 读写） |
| `hermes-integration/` | Hermes 生命周期钩子、私聊核验、`xiaonuan_companion`/`xiaonuan_life`/`xiaonuan_coding`、扩展安装与打包 |
| `dsh-plugin/` | DeepSeek Harness Desktop `0.2.2-rc.5` 双预设（Hermes 日常 / DSH 编程）、连接任务面板与只读生活台 |
| `install.py` / `init-persona.mjs` | 生成人格包（`--persona`）、安装 MCP（`--mcp`）、透传 Hermes 安装（`--hermes`）及新人格初始化 |

- **Hermes 部署**：见 [安装手册](docs/installation.md)、[服务器安装包说明](docs/server-installation.md) 与 [Hermes 运行机制](hermes-integration/README.md)。默认按 [扩展清单](docs/hermes-addons.md) 准备 23 个 skills 与邮箱工具；`--addons none` 仅更新 Soul。同机编程委派见 [专业编程 CLI](docs/coding-cli.md)。
- **Hermes 安装与启用示例（Linux systemd）**：
  ```bash
  python3 hermes-integration/install.py
  hermes plugins enable xiaonuan-soul
  systemctl --user daemon-reload
  systemctl --user enable --now xiaonuan-soul-decay.timer xiaonuan-soul-reflection.timer
  ```
  macOS／Windows 或无 systemd 环境使用 `--service-mode portable`，维护命令写入 runtime 的 `maintenance.json`。更新后在聊天发送 `/new` 刷新人格提示。
- **陪伴与分层记忆**：`xiaonuan_companion` 按 action 校验本轮逐字 `evidence`；清空／恢复要求独立整句“删除全部记忆”／“恢复记录”。授权资料提供四区投影、日／ISO 周／月／年语义总结与 Topic 生命周期（默认关闭后台模型总结，需管理员启用宿主 `xiaonuan_memory` 辅助任务），详见 [私人记忆与分层总结](docs/private-memory.md)。
- **Desktop 插件**：构建需 Node.js `>=24.9.0`，配置与身份绑定见 [DSH 插件说明](dsh-plugin/README.md)。
- **MCP 与人格包**：优先读取 `config/persona.local.json`，否则读取 `config/persona.yaml`，损坏不静默回退。诊断日志采用 SHA-256 假名且不记录对话原文；Markdown 记忆与 companion 状态含授权原话，按本机私有数据管理。

## 构建与验证

```bash
cd mcp-server && npm ci && npm test
```

所有回归数据隔离在 `.tmp/soul-regression/`，不触碰真实宿主 home、运行数据或外部渠道。架构演进与限制见 `ROADMAP.md` 及 [ADR-0001](docs/adr-0001-persona-layers.md)。
