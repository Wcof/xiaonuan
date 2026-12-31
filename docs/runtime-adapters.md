# 小暖前台适配器与中间层契约

核心单人档案（`XIAONUAN_HOME`）是唯一真源，负责内在本质、输入分析、PAD 演化、档案事务、周／月／年进阶提炼与便携中性文档层（`portable/SOUL.md`、`MEMORY.md`、`day_memory/`）；所有外部宿主（Alma、Hermes、Codex、Claude 等）均视为可丢弃的执行层，通过适配器接入（模型与计费归执行工具自身）。

## 内置入口与使用

按 [档案接管与切换](portable-profile.md) 准备好单人档案后执行：

```bash
python3 -m xiaonuan_adapters list
python3 -m xiaonuan_adapters check alma-bot
python3 -m xiaonuan_adapters status "$XIAONUAN_HOME" alma-bot
python3 -m xiaonuan_adapters pull "$XIAONUAN_HOME" alma-bot [--full]
python3 -m xiaonuan_adapters push "$XIAONUAN_HOME" alma-bot --confirm [--only soul,memory]
python3 -m xiaonuan_adapters detach "$XIAONUAN_HOME" alma-bot
python3 -m xiaonuan_adapters switch "$XIAONUAN_HOME" codex
python3 -m xiaonuan_adapters chat "$XIAONUAN_HOME" codex
```

| 入口 | 传输方式 | 调用方式与边界 |
| --- | --- | --- |
| `alma-bot` | `hooks` | Alma 原生主伙伴适配器：支持 `inject`（稳定启动器钩子、裁剪 OCEAN 基准、低开销自动 `pull`）、显式 `pull`/`push`/`detach`/`status`；仅写入宿主公开支持的 `SOUL.md` 与 `MEMORY.md`，`day_memory` 完整留存核心 |
| `hermes` | `hooks` | Hermes 原生生命周期钩子：切换后由宿主启动，不可由 `chat` 模拟（与 `xiaonuan_coding` 独立），架构对称预留 `pull`/`push` 映射 |
| `alma` | `text` | `alma run` 原终端兼容入口，自动读取 `portable/SOUL.md` 与 `MEMORY.md` |
| `codex` | `text` | `codex exec` 只读临时会话（`--ephemeral`），关闭搜索与子代理，自动读取 `portable/` |
| `claude` | `text` | `claude --print` 关闭会话持久化与内置工具，自动读取 `portable/` |

## 中间层四动作契约（面向外部宿主）

| 动作 | 语义 | 安全与冲突规则 |
| --- | --- | --- |
| `inject` | 每轮把核心算出的动态情绪建议注入宿主系统提示 | 核验激活前台（`adapter`）与本人私聊身份；非绑定线程、群聊、其他 Bot 或非当前激活前台直接返回空且零写入 |
| `pull` | 单向只读收回宿主的 `SOUL.md`、`MEMORY.md` 与 `day_memory/` 到核心 `portable/` | 覆写非空文档前自动留档 `history/`；空内容默认拒绝清空非空核心文档；不影响核心周／月／年进阶提炼 |
| `push` | 把核心 `portable/` 写入当前或新绑定的外部宿主 | 必须显式 `--confirm`；先识别核心侧手改（`core-manual`）并校验宿主绑定 ID；宿主不支持的写入项如实报告并保留在核心 |
| `detach` | 断开外部宿主 | 默认先执行最后一次 `pull`（失败即中止，防丢改动），再卸载钩子并删除适配器本地绑定；核心 `XIAONUAN_HOME` 原样保留 |

在当前激活前台仍有活跃钩子（如 `alma-bot`）时，`switch` 会阻断并提示先执行 `detach`（除非显式 `--force`）。

## 外部命令行声明（`text`）与自定义转接协议（`json`）

1. **`text` 模式**：标准输入接收提示与上下文 JSON，标准输出仅返回非空最终回复。保存声明为绝对路径 JSON（或放入 `xiaonuan_adapters/specs/<id>.json` 随包发现），通过 `--manifest /abs/mytool.json` 调用 `check`/`switch`/`chat`：
   ```json
   {"version": 1, "id": "mytool", "transport": "text", "command": ["mytool", "run", "--plain"], "timeout": 180}
   ```
   `id` 为 `[a-z][a-z0-9_-]{0,47}` 且不可覆盖内置 id；`command` 不经 shell 展开，不接受模型选择字段，`timeout` 为 1～600 秒。
2. **`json` 模式**：`transport` 设为 `"json"`，子进程从标准输入读取 `{"version":1,"text":"...","system_prompt":"...","context":{...},"intervention":"..."}`，退出码为 0 时标准输出严格返回 `{"version":1,"reply":"..."}`（夹带额外字段、空回复或超时均取消当轮）。可用 `python3 tests/adapter_check.py` 验证。
3. **原生宿主钩子（`hooks`）**：在 `<dir>/adapter.json`（匹配 `*-integration/adapter.json` 或 `*_integration/adapter.json`）声明 `{"version":1,"id":"<id>","transport":"hooks"}`；可选提供同目录 `adapter.py` 实现 `pull`/`push`/`detach`/`status`/`is_active` 桥接。发现阶段绝不导入适配器代码。
