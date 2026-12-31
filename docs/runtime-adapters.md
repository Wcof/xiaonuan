# 小暖前台适配器 v1

核心负责输入分析、上下文组装、档案事务与回合提交；适配器负责将上下文交给选定执行工具并取回回复（模型与计费归执行工具自身）。

## 内置入口与使用

按 [档案接管与切换](portable-profile.md) 准备好单人档案并关闭旧前台后执行：

```bash
python3 -m xiaonuan_adapters list
python3 -m xiaonuan_adapters check codex
python3 -m xiaonuan_adapters switch "$XIAONUAN_HOME" codex
python3 -m xiaonuan_adapters chat "$XIAONUAN_HOME" codex
```

| 入口 | 调用方式 | 边界 |
| --- | --- | --- |
| `alma` | `alma run` | 复用本机 Alma 配置，仅接当前交互终端 |
| `codex` | `codex exec` | 只读、临时会话（`--ephemeral`），关闭搜索与子代理 |
| `claude` | `claude --print` | 关闭会话持久化与内置工具 |
| `hermes` | 宿主原生生命周期钩子 | 切换后由宿主启动，不可由 `chat` 模拟（与 `xiaonuan_coding` 独立） |

本地终端仅处理本人直接输入的 `/记住`、`/更正`、`/忘掉`、`/偏好`、`/记忆`、`/近况`、`/退出`；启动子进程时剥离 `XIAONUAN_*` 环境变量并在空临时目录运行，消息仅走标准输入，失败不自动重试或提交回合。

## 外部命令行声明（`text`）与自定义转接协议（`json`）

1. **`text` 模式**：标准输入接收提示与上下文 JSON，标准输出仅返回非空最终回复。保存声明为绝对路径 JSON（或放入 `xiaonuan_adapters/specs/<id>.json` 随包发现），通过 `--manifest /abs/mytool.json` 调用 `check`/`switch`/`chat`：
   ```json
   {"version": 1, "id": "mytool", "transport": "text", "command": ["mytool", "run", "--plain"], "timeout": 180}
   ```
   `id` 为 `[a-z][a-z0-9_-]{0,47}` 且不可覆盖内置 id；`command` 不经 shell 展开，不接受模型选择字段，`timeout` 为 1～600 秒。
2. **`json` 模式**：`transport` 设为 `"json"`，子进程从标准输入读取 `{"version":1,"text":"...","system_prompt":"...","context":{...},"intervention":"..."}`，退出码为 0 时标准输出严格返回 `{"version":1,"reply":"..."}`（夹带额外字段、空回复或超时均取消当轮）。可用 `python3 tests/adapter_check.py` 验证。
3. **原生宿主钩子（`hooks`）**：在 `<id>-integration/adapter.json` 声明 `{"version":1,"id":"<id>","transport":"hooks"}`，通过 `profile.opened` 持锁、核验真实本人会话，并按 `turns.analyze` → `prepare` → 授权 `memory` → `finish`／清理接入，不另起第二套档案或生活调度。
