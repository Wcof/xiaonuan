# 小暖 · Hermes 渠道与 DSH 编程插件

`dsh-xiaonuan 0.2.0` 精确适配 DeepSeek Harness Desktop `0.2.2-rc.5`（构建需 Node.js `>=24.9.0`），提供双预设、鉴权连接设置、任务控制面板和本机只读生活台：

| 预设 | 执行方 | 用途与边界 |
| --- | --- | --- |
| 小暖 · Hermes 日常（`xiaonuan`） | Hermes Runs API | 仅转发本轮真实用户文本，由 Hermes 执行日常对话、能力调用、私人记忆与自主生活；失败报错不降级到 DSH |
| 小暖 · DSH 编程（`xiaonuan-coding`） | DSH | 复用同一 AI 人格与共享需求判断，使用 DSH 原生模型、编程工具与审批，无私人记忆写入器 |

## 构建、打包与安装

```bash
cd mcp-server && npm ci && npm test
cd ../dsh-plugin && npm ci && npm run build && npm test
mkdir -p ../dist && npm pack --pack-destination ../dist
```

构建复用 `mcp-server/` 的 esbuild、TypeScript 情绪算法与人格校验器（`persona.local.json` 优先于 `persona.yaml`，仅打包 AI 人格，不含 `master` 或运行数据，详细初始化见根项目 `docs/installation.md`）。先打开一次 Desktop 初始化 profile 后完全退出，再用应用自带 CLI 安装：

```bash
"/Applications/DeepSeek Harness.app/Contents/Resources/runtime/cli/bin/dsh" plugin --profile desktop add /absolute/path/dsh-xiaonuan-0.2.0.tgz
```

停用执行 `plugin --profile desktop remove dsh-xiaonuan`。旧 `0.1.0` 的 `$DSH_HOME/xiaonuan/<散列>.json` 会话记忆保留不自动合并。

## Hermes API 配置、连接设置与身份绑定

1. **Hermes 端**：安装启用小暖 Soul（见服务器包 `INSTALL.md` 或 `docs/installation.md`），并在 Hermes 配置中开启鉴权 API（`API_SERVER_ENABLED=true`、`API_SERVER_KEY=<强随机密钥>`，默认本机 `http://127.0.0.1:8642`，远端须 HTTPS，不含 `/v1`、凭据或查询参数，支持 `/p/<profile>`）。
2. **Desktop 面板**：在设置“小暖 · Hermes”或会话输入区面板填写 API 地址、本人渠道标识（默认 `desktop-owner`）、等待上限（30–1800 秒）、API 密钥（经宿主 `credentials` 存储，不写入 JSON）及可选本机生活档案目录（`HERMES_HOME/state/xiaonuan-soul`）与 `worldId`（默认 `companion`），保存后点击“检查已保存的连接”。
3. **跨入口共享私人记忆**：仅在**本人独占的 Hermes profile 与 API 密钥**下，由管理员在 Hermes 机器显式绑定既有身份（如绑定本机 CLI）：
   ```bash
   python3 hermes-integration/identity-admin.py --home /绝对路径/hermes-home --owner-platform cli --owner-id local-owner
   ```
   绑定独占写入 `state/xiaonuan-soul/identity-bindings.json`，共享小暖私人状态但不合并聊天记录。

## 调用链、任务控制与数据安全

```mermaid
flowchart LR
  D["Desktop 日常预设"] --> R["Hermes Runs API"] --> H["Hermes Agent / 小暖私人状态 / 同机 CLI"]
  C["Desktop 编程预设"] --> T["DSH 模型与原生工具"]
  P["设置 / 任务 / 只读生活面板"] --> Q["DSH 鉴权 RPC (/xiaonuan)"] --> R
```

- **幂等与未决保护**：提交前先在 `$DSH_HOME/xiaonuan/bridge/`（`0700`/`0600` 排他锁与原子替换，不含对话原文或密钥）落回执；未知提交（`submitting`/`unknown`）不盲目重发，并阻止更换连接或密钥，须在 Hermes 核对后勾选确认解除本地阻塞。
- **停止与审批**：取消／超时会发送独立 `/stop` 请求，终态以 Hermes 查询为准；审批校验 `promptId` 与 `execution_generation`，涉及文件编辑差异的审批须在 Hermes 原生界面查看处理。生活台仅只读投影本机档案，不远程同步。
