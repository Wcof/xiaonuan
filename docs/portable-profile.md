# 同一个小暖，切换执行工具

小暖核心直接操作同一份本机单人私有档案，切换前台只更新选中的入口标识（不导出再导入记忆，也不新建第二个人格）。每份档案包含 AI 人格快照、`traits_ocean.json` 覆盖、PAD 与回合计数、授权记忆与修订、回应偏好、周期总结、Topic 及生活自述／日记。需要 Python 3.9+（含 IANA 时区数据）与 Node.js 18+；源码先运行 `npm --prefix mcp-server ci && npm --prefix mcp-server run build:core`。

## 接管已有档案或初始化新伙伴

档案目录必须为本人独占的本地绝对路径（含明文记忆与路由，勿放仓库或同步盘）。二选一：

1. **从已有 Hermes 接管（`adopt`）**：先停止使用该状态的所有网关、CLI 与维护定时器并完整备份；核对 `soul_variable/` 下唯一 24 位十六进制文件名与 `life.json` owner 一致，并指定原运行副本的 `config/persona.json`：
   ```bash
   export XIAONUAN_HOME="/绝对路径/小暖档案"
   python3 -m xiaonuan_core.profile "$XIAONUAN_HOME" adopt --adapter hermes --owner "$OWNER" --persona "$SNAPSHOT"
   ```
2. **全新身份（`init`）**：确认人格配置（或先 `node init-persona.mjs`）后指定尚不存在的目录：
   ```bash
   export XIAONUAN_HOME="$HOME/.xiaonuan/personal"
   python3 -m xiaonuan_core.profile "$XIAONUAN_HOME" init --adapter alma
   ```

## 切换前台与本地交互

关闭旧前台释放前台锁后切换（可选 `alma`、`codex`、`claude` 或外部声明，详见 [前台适配器 v1](runtime-adapters.md)；原 `python3 -m alma_integration "$XIAONUAN_HOME"` 保持兼容）：

```bash
python3 -m xiaonuan_adapters check alma
python3 -m xiaonuan_adapters switch "$XIAONUAN_HOME" alma
python3 -m xiaonuan_adapters chat "$XIAONUAN_HOME" alma
```

终端内仅用户直接输入的 `/记住`、`/更正`、`/记忆`、`/偏好`、`/近况`、`/忘掉`、`/退出` 由本地执行（不发给模型；模型回复中的同名文本不触发写入）。切回 Hermes 时执行 `python3 -m xiaonuan_adapters switch "$XIAONUAN_HOME" hermes`，并以相同 `XIAONUAN_HOME` 启动新版 Hermes 插件。

## 独立后台与受信驱动

接管后 Hermes 停止自动生活与语义总结调度，改由单实例独立后台承担（无对外消息发送器，前台切换无需重启后台）：

```bash
python3 -m xiaonuan_core.worker "$XIAONUAN_HOME"
python3 -m xiaonuan_core.worker "$XIAONUAN_HOME" --driver /绝对路径/my_tool_driver.py --life --summaries --loop
```

默认仅执行每日反思；加 `--life`／`--summaries` 须由管理员指定提供 `generate(messages, **options)`（及可选 `read(tool, args)`）的本机 Python 驱动，读取 `life.json` 与 `memory.json` 许可。`drivers/https_reader.py` 仅提供读取环境变量 `XIAONUAN_TEXT_URLS` 白名单内公开 HTTPS 纯文本／Markdown 的 `read(tool, args)`，不含模型接口或凭据读取。
