# Hermes 扩展清单与初始化

小暖作为人格与私人记忆插件运行，日常能力通过 Hermes 原生工具与按需 skills 扩展。唯一清单为 `config/hermes-addons.json`（共 23 个 skills：基础 20 个，账号 3 个含 `xiaonuan-mail`），固定于已审 Hermes `0.23.0` 提交 `2bd378ed1b8d6bf2192cb26e0a55ff3091e6bd19`；宿主版本不符时安装器立即停止。

## 能力清单概览

| 能力域 | 采用方式 | 边界说明 |
| --- | --- | --- |
| 网页与搜索 | 原生 `browser_exec`（PM 安装 Chromium）、`web_search`、`web_extract`、`grounded-citations`、`blocked-page-recovery` | 复用宿主浏览器与搜索，不绕过访问控制 |
| 文档与办公 | `pdf`、`microsoft-office`（PM `documents`／`documents-pdf` 隔离环境）、`document-to-action-items`、`meeting-action-items`、`weekly-review-planning`、`official/productivity/decision-questionnaire` | 创建与回读文档；不自动外发或写日历 |
| 订阅与监测 | `official/research/rss-feeds`、`product-price-monitor`、`competitor-news-monitor` | 仅安装 skill，用户指定对象后才建周期任务 |
| 多账号邮箱与 Workspace | Himalaya `3.0.0`、Ortie `3.1.0`、`xiaonuan-mail`、`email-inbox-triage`、`google-workspace` | 二进制按 SHA-256 校验落入独立目录，账号与 OAuth 需所有者分别授权 |
| 通用与工程辅助 | `hermes-agent`、`humanizer`、`maps`、`arxiv`、`architecture-diagram`、`systematic-debugging`、`requesting-code-review`、`test-driven-development`、`spike` | 按需加载说明，不改变 `xiaonuan_coding` 路由 |

## 一次安装与分阶段命令

构建后在目标服务器运行 `python3 install.py --hermes`（等价于 `python3 hermes-integration/install.py`），默认先校验宿主版本与源码干净度，再安装 Soul 与全部扩展；仅更新 Soul 用 `--addons none`。

单独运行扩展安装器（去掉 `--apply` 仅做只读预检并打印计划）：

```bash
export HERMES_HOME="${HERMES_HOME:-$HOME/.hermes}"
HERMES_BIN="$(command -v hermes || printf '%s' "$HOME/.local/bin/hermes")"
python3 hermes-integration/addons.py --part base --home "$HERMES_HOME" --source "$HERMES_HOME/hermes-agent" --hermes "$HERMES_BIN" --apply
python3 hermes-integration/addons.py --part accounts --home "$HERMES_HOME" --source "$HERMES_HOME/hermes-agent" --hermes "$HERMES_BIN" --apply
```

Windows PowerShell 显式传入 `--home`、`--source` 与 `(Get-Command hermes).Source`（支持 Linux／macOS x64/ARM64 与 Windows x64；Windows ARM64 明确拒绝）。

## 邮箱目录、授权与恢复边界

- **落盘位置（相对 `HERMES_HOME`）**：`skills/email/xiaonuan-mail/`、`tools/xiaonuan-addons/himalaya-3.0.0/bin/himalaya`、`tools/xiaonuan-addons/ortie-3.1.0/bin/ortie`；管理员后续自行配置 `addons/xiaonuan/accounts.toml` 与 `oauth.toml`。
- **接入方式**：QQ／163／通用 IMAP 通过安全存储 secret command 读取授权码；Gmail 用应用密码或 Ortie Desktop OAuth；Outlook／M365 用 Graph OAuth；详见 [账号连接说明](../hermes-integration/skills/xiaonuan-mail/references/accounts.md)。默认阅读不标已读，发送先生成草稿，结果未知不重发。
- **幂等与恢复**：同一 home 使用 `.xiaonuan-addons.lock` 互斥，执行前备份 `skills/` 到 `backups/addons-<part>-<UTC>/` 并写 `receipt.json`。已有文件哈希一致则跳过（`present`），内容冲突则拒绝覆盖；中途失败保留已完成步骤供修复后重跑。
