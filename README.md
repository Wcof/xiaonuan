# 李小暖（XiaoNuan）

小暖人格与情绪交互工程，包含规则文档、MCP 服务和 Hermes 原生 Soul 插件。`mcp-server/` 是本项目的实现子模块。

## 当前入口

| 入口 | 用途 |
| --- | --- |
| `src/` | 7 份原始规则文档，运行代码读取，不在修复中改写 |
| `config/` | 人格包生成所用的 YAML 配置 |
| `install.py --persona` | 生成人格 Markdown 包及 Cursor、Windsurf 规则文件 |
| `install.py --mcp --no-run` | 安装并构建 MCP 服务 |
| `mcp-server/dist/index.js` | 客户端通过标准输入／输出启动的 MCP 服务 |
| `hermes-integration/` | PAD 上下文、私有陪伴记忆、回应偏好、授权跟进、衰减与每日反思 |

规则文档是设计输入；实际启用的能力以调用入口为准。Hermes 通过原生插件接入情绪引擎，仅安装 Markdown 记忆技能不能自动启用这套流程。

## 构建与验证

需要 Node.js 18+、npm；Hermes 插件及完整回归检查需要 Python 3.9+ 和系统时区数据库。插件部署面向 Linux 的 systemd 用户服务。

```bash
cd mcp-server
npm ci
npm test
```

`npm test` 包括 TypeScript 构建、情绪案例、MCP 路径与隐私、生命周期、每日反思、跨会话陪伴场景、安装与维护入口检查。测试数据统一隔离在 `.tmp/soul-regression/`。

## Hermes 安装与更新

在运行 Hermes 的 Linux 主机上克隆本项目，执行上述构建与验证后，从项目根目录运行：

```bash
python3 hermes-integration/install.py
hermes plugins enable xiaonuan-soul
systemctl --user daemon-reload
systemctl --user enable --now xiaonuan-soul-decay.timer xiaonuan-soul-reflection.timer
systemctl --user start xiaonuan-soul-decay.service xiaonuan-soul-reflection.service
systemctl --user restart hermes-gateway.service
```

安装器默认使用 `HERMES_HOME`，未设置时使用 `~/.hermes`。可通过 `--home` 和 `--units` 指定安装目录和 systemd 用户单元目录。它记录实际 Node 与 Python 路径，每次创建独立运行副本，更新前备份已有插件和同名单元；不修改模型、认证、`config.yaml`、`SOUL.md` 或用户状态。安装命令本身不会启用插件、启动定时器或重启服务，后面的命令才执行这些动作。

已有 NAS 上的临时部署不会随本仓库改动自动更新。重复安装后需重新加载单元并重启 Hermes。systemd 用户会话退出后的运行时长由主机的用户服务配置决定。

检查状态：

```bash
hermes plugins list
systemctl --user status hermes-gateway.service xiaonuan-soul-decay.timer xiaonuan-soul-reflection.timer
systemctl --user list-timers xiaonuan-soul-reflection.timer
```

运行机制见 `hermes-integration/README.md`。接入接口依据 [Hermes 官方生命周期文档](https://github.com/NousResearch/hermes-agent/blob/38880bd2f1e90dbc9a1aeec03af62539ee64719a/website/docs/user-guide/features/hooks.md)。

## 陪伴功能

Hermes 模型可通过 `xiaonuan_companion` 工具保存用户明确要求记住的经历、偏好和未完成事项，并查询、更正或遗忘。每轮注入最多 6 条相关记忆和最近 8 条对话的有限片段；当前请求优先于历史回应偏好。核心人格不随用户的负面情绪降低亲和度。

例如：“请记住，我下周一有面试”“更正一下，面试改成周二”“忘掉面试这件事”“以后我难过时先听我说”。记忆写入以工具返回成功为准，不能只凭模型口头承诺判断。

主动跟进是用户授权的单次联系，默认北京时间 22:00 至 08:00 免打扰，每人每天最多一次。它使用运行中的 Hermes 插件和原生消息注入接口，不依赖衰减定时器。宿主须支持 `register_tool`、`on_unload`、`inject_message`，启用该工具集，并在本插件配置中允许 `allow_gateway_injection: true`；安装器不会替用户修改权限配置。详细状态、取消方式及隐私边界见 [运行机制](hermes-integration/README.md)。

## MCP 与人格包

MCP 客户端使用 `node` 启动本项目的 `mcp-server/dist/index.js` 绝对路径；不要把它当作网络监听服务。规则、数据和日志路径相对于项目根目录解析，不依赖客户端工作目录。

```bash
pip3 install -r requirements.txt
python3 install.py --persona
python3 install.py --mcp --no-run
```

MCP 的诊断日志不记录原始输入、下游回复或最终回复；网关默认将 JSONL 记忆摘要和轨迹中的原文移除。MCP Markdown 记忆和 Hermes companion 状态包含私有原话，必须作为私有数据管理。Hermes 数值轨迹不写对话原文；陪伴记忆保存在本机，检索结果和最近对话片段会进入所配置模型的上下文，不能称为完全不出本机。跟进还保存宿主会话路由，不能公开分享状态文件。

## 文档与数据

- `AGENTS.md`：项目工程规则与验证入口。
- `ROADMAP.md`：当前进度、待办与验证记录。
- `hermes-integration/README.md`：Soul 参数、状态路径、定时器与停用方法。
- `docs/`：历史设计和实现计划，不能作为当前功能已启用的证据。

状态、日志、日记忆、密钥与运行数据应保留在本机；`.gitignore` 不会撤销已经被 Git 跟踪的数据。项目没有自动云端同步入口。
