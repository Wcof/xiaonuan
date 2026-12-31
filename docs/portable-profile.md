# 同一个小暖，切换执行工具

小暖核心单人私有档案（`XIAONUAN_HOME`）是唯一真源；所有外部宿主（Alma、Hermes、Codex、Claude 等）均视为可丢弃的执行层。切换前台时不从 0 开始，同一份本机单人档案保存：

- **内在本质**：AI 人格种子（`xiaonuan-profile.json`）与可选 `soul_configuration/traits_ocean.json` 覆盖（只读基准，不写入外部宿主文件）；
- **动态情绪与进阶记忆**：`soul_variable/<owner>.json` 中的 PAD、回合计数、去重消息哈希、授权记忆及日／ISO 周／自然月／自然年进阶提炼与 Topic，以及 `soul_logs/<owner>.jsonl` 无原文轨迹；
- **便携中性文档层（`portable/`）**：对应外部宿主通用结构的 `SOUL.md`（外显灵魂）、`MEMORY.md`（永久记忆）、`day_memory/YYYY-MM-DD.md`（永久每日记忆），附 `manifest.json` 哈希修订与 `history/` 防误覆自动快照（与核心周／月／年进阶提炼物理隔离，互不污染）。

需要 Python 3.9+（含 IANA 时区数据）与 Node.js 18+；源码先运行 `npm --prefix mcp-server ci && npm --prefix mcp-server run build:core`。

## 接管已有档案或初始化新伙伴

档案目录必须为本人独占的本地绝对路径（含明文记忆与路由，权限 `0700/0600`，勿放仓库或同步盘）。三选一：

1. **全新身份（`init`）**：确认人格配置（或先 `node init-persona.mjs`）后指定尚不存在的目录：
   ```bash
   export XIAONUAN_HOME="$HOME/.xiaonuan/personal"
   python3 -m xiaonuan_core.profile "$XIAONUAN_HOME" init --adapter alma-bot
   ```
2. **从已有 Hermes 接管（`adopt`）**：先停止使用该状态的所有网关、CLI 与维护定时器并完整备份；核对 `soul_variable/` 下唯一 24 位十六进制文件名与 `life.json` owner 一致，并指定原运行副本的 `config/persona.json`：
   ```bash
   export XIAONUAN_HOME="/绝对路径/小暖档案"
   python3 -m xiaonuan_core.profile "$XIAONUAN_HOME" adopt --adapter hermes --owner "$OWNER" --persona "$SNAPSHOT"
   ```
3. **从旧版 Alma Bot 无损迁移（`migrate`）**：将 `~/.xiaonuan/alma-bots/<slug>.json` 的 PAD、轮次与 traits 迁入单人档案（原文件归档为不可变 `.bak` 备份），加 `--pull` 同步收回当前 SOUL、MEMORY 与每日笔记：
   ```bash
   python3 -m alma_integration.migrate "$XIAONUAN_HOME" --slug xiaonuan --pull
   ```

## 切换前台与外部宿主同步

外部宿主通过统一四动作（`inject` / `pull` / `push` / `detach`）接入，详见 [前台适配器与中间层契约](runtime-adapters.md)。推荐切换流程为「最后一次 `pull` → 旧宿主 `detach` → `switch` → 新宿主 `push`」：

```bash
# 从当前激活宿主（如 alma-bot）显式拉取 SOUL / MEMORY / day_memory
python3 -m xiaonuan_adapters pull "$XIAONUAN_HOME" alma-bot --full

# 断开旧宿主（默认先做最后一次 pull，再卸载钩子并清理本地绑定，核心档案原样保留）
python3 -m xiaonuan_adapters detach "$XIAONUAN_HOME" alma-bot

# 切换前台到新宿主（如 codex / claude / alma / hermes / alma-bot）
python3 -m xiaonuan_adapters switch "$XIAONUAN_HOME" codex
python3 -m xiaonuan_adapters chat "$XIAONUAN_HOME" codex

# 若切到需要写入宿主文件的外部 Bot（如新 Alma Bot），完成绑定后显式确认下发：
python3 -m xiaonuan_adapters push "$XIAONUAN_HOME" alma-bot --confirm
```

切到终端适配器（`alma`、`codex`、`claude`）时，`LocalSession` 会自动把 `portable/SOUL.md` 和 `portable/MEMORY.md` 纳入系统提示；原 `python3 -m alma_integration "$XIAONUAN_HOME"` 保持兼容。终端内仅用户直接输入的 `/记住`、`/更正`、`/记忆`、`/偏好`、`/近况`、`/忘掉`、`/退出` 由本地执行（不发给模型）。

## 防误覆回滚与全量不可变备份

每次 `pull` 覆盖非空文档前，核心都会自动将旧版归档到 `portable/history/`（`soul`/`memory` 各保留最近 20 份，每日 `day_memory` 保留最近 5 份）；宿主返回空内容时默认拒绝清空核心非空文档。

```bash
# 查看历史快照并秒级回滚（回滚本身也可逆）
python3 -m xiaonuan_core.profile "$XIAONUAN_HOME" history soul
python3 -m xiaonuan_core.profile "$XIAONUAN_HOME" rollback soul <snapshot_id>

# 全量不可变备份整个单人档案（目标目录不能已存在，含未脱敏私有明文与全量 SHA-256 清单）
python3 -m xiaonuan_core.profile "$XIAONUAN_HOME" export /绝对安全路径/xiaonuan-backup-2026-12-31
```

## 独立后台与受信驱动

接管后 Hermes 停止自动生活与语义总结调度，改由单实例独立后台承担（无对外消息发送器，前台切换无需重启后台）：

```bash
python3 -m xiaonuan_core.worker "$XIAONUAN_HOME"
python3 -m xiaonuan_core.worker "$XIAONUAN_HOME" --driver /绝对路径/my_tool_driver.py --life --summaries --loop
```

默认仅执行每日反思；加 `--life`／`--summaries` 须由管理员指定提供 `generate(messages, **options)`（及可选 `read(tool, args)`）的本机 Python 驱动，读取 `life.json` 与 `memory.json` 许可。`drivers/https_reader.py` 仅提供读取环境变量 `XIAONUAN_TEXT_URLS` 白名单内公开 HTTPS 纯文本／Markdown 的 `read(tool, args)`，不含模型接口或凭据读取。
