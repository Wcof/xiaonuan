# 李小暖（XiaoNuan）

小暖的人格、情绪和记忆规则独立于执行工具。项目本身不提供模型或计费，模型与配额由 Hermes、Alma、Codex、Claude、DSH 等执行工具提供。更换工具时，身份、固定人格和记忆规则保持一致；具体工具调用与私人状态访问取决于接入方式和管理员授权。

## 已经在 Alma 手动创建了 Bot？

打开**你与目标 Bot 的一对一私聊**，发送下面这段话。可以直接使用已有 Bot，也可以先在 Alma「机器人 → 管理 → 新建机器人」中自行设置职责、SOUL 和记忆。

> 请从 https://github.com/Wcof/xiaonuan 获取项目，按根目录 SKILL.md 的「已有 Bot 接入」给你自己接入小暖。保留现有名字、职责、SOUL 和记忆，不创建新 Bot。我同意合并注册本地全局情绪钩子，只处理当前私聊。

**接入效果**：核心单人档案 `XIAONUAN_HOME`（默认 `~/.xiaonuan/personal`）是唯一真源，外部宿主（Alma、Hermes、Codex、Claude 等）全部可丢弃。主伙伴的角色、职责、外显 `SOUL.md`、永久 `MEMORY.md` 与每日笔记在运行期由 Alma 管理，钩子每轮经稳定启动器（`~/.xiaonuan/bin/alma-hook-runner.sh`）注入动态情绪与语气建议（不暴露核心 OCEAN 参数），并在超时预算内低开销单向收回（`pull`）变化到 `XIAONUAN_HOME/portable/`（带防误覆历史快照，且与核心周／月／年进阶提炼物理隔离）。你既可以在 Alma 客户端微调，也可以直接在核心侧优化后显式 `push --confirm` 下发。全局钩子先按线程和当前激活前台过滤，再核验 Bot 身份，仅适用于本人独占的主伙伴自定义 Bot。

首次接入由 Bot 在已构建的仓库中运行 `python3 -m alma_integration.bot attach`。无需填写 ID。必须使用 Alma 注入身份的原生私聊终端，普通外部终端、默认 Alma、群聊或身份不匹配时拒绝接入。若遇到旧版 `~/.xiaonuan/alma-bots/` 状态，先在本机终端运行 `python3 -m alma_integration.migrate "$HOME/.xiaonuan/personal" --slug <slug> --pull` 无损迁移（自动保留 `.bak` 备份）。不要手工设置身份变量。

- **验证**：看到 `mode: attached` 和 `hook_registered: true` 后再发普通私聊。用 `python3 -m alma_integration.bot status` 检查 `turns` 增长且 `hook_health.last_error` 为空。接入前的消息不会回填。
- **停用、同步与切换**：暂时停用钩子运行 `python3 -m alma_integration.bot disconnect`；彻底断开并准备换宿主时在本机终端运行 `python3 -m xiaonuan_adapters detach "$XIAONUAN_HOME" alma-bot`（自动先最后一次 `pull` 再卸载钩子，核心档案原样保留）；核心侧优化后写回 Alma 运行 `python3 -m xiaonuan_adapters push "$XIAONUAN_HOME" alma-bot --confirm`。
- **同名冲突**：已有主伙伴绑定、旧 Bot 被替换或私聊 ID 改变时，不会自动接管。不要删除记录或新建同名 Bot 来绕过核对。

## 还没有 Bot？在 Alma 里对话创建

在自己的 Alma 私聊里发送下面这句话。可以直接带上名字、性格和角色，也可以等 Alma 问你。

> 请读取 https://github.com/Wcof/xiaonuan 根目录的 SKILL.md，按它的步骤帮我新建一个独立的 Alma Bot。只问我还没说过的信息，保留现有 Bot 和全局设置。

例如，Alma 问「希望我叫什么、性格怎样、平时帮你做什么？」你可以回答：

> 叫小暖，温柔、有主见，做我的董事长秘书。叫我老板。复杂的事帮我安排分工，核对结果再汇报。

Alma 会把缺失的人格信息和本地钩子的授权放在一起询问。创建只需本人确认一次：

1. 在 Alma 左侧栏顶部找到「机器人（1 个新提案）」，点击同一行的「管理」，核对名字和标识后批准提案。
2. 回到原对话说「已确认」，等 Alma 核对绑定并注册钩子后，进入新 Bot 私聊发一条普通消息，并用 `status` 核对 `turns` 增长与 `hook_health.last_error` 为空。
3. **宿主与核心双向优化**：完成 `connect` 绑定后，你可以在 Alma 客户端自由修改职责、`SOUL.md`、记忆和每日笔记，钩子会自动单向收回（`pull`）到核心档案 `XIAONUAN_HOME/portable/` 并留档 `history/` 历史快照；也可以在核心侧优化 `portable/SOUL.md` 或 `MEMORY.md` 后，在本机终端运行 `python3 -m xiaonuan_adapters push "$XIAONUAN_HOME" alma-bot --confirm` 同步回 Alma（Alma CLI 不支持写入每日笔记，历史每日笔记完整保留在核心中）。若你在 Alma UI 拒绝了未绑定的提案，可用 `python3 -m alma_integration.bot reset-proposal xiaonuan` 清除草稿。

默认标识为 `xiaonuan`。再次使用会先检查状态，同名冲突或创建结果不明时不会覆盖或重复提交。初始化从[中性模板](config/persona.example.json)开始，不导入维护者身份或 Hermes 记忆。

### 情绪如何生效

真实聊天时，Alma 在模型回答前触发 `chat.system.transform`。本地处理器核对线程和 Bot 绑定，读取本轮文字，调用原有 OCEAN 和 PAD 算法，把人格、语气建议及风险提示追加到本轮系统提示。相同消息 ID 在最近 64 条内去重。情绪演算不需要模型调用 Bash。其他工作仍可使用 Alma 原生工具。

- **使用条件**：本人独占的 Alma、已配置模型、Git、Python 3.9+、Node.js 18+、npm、POSIX Shell 和支持 Bot、线程查询与文件钩子的 Alma CLI。首次构建和安装按 [SKILL.md](SKILL.md) 进行，可能触发宿主审批。保留仓库位置和运行环境。无需 Hermes 或独立服务。
- **隐私**：授权后合并写入 `~/.config/alma/hooks.json` 并生成稳定启动器 `~/.xiaonuan/bin/alma-hook-runner.sh`（自动解析 `node`/`python3`/`alma`，不写死 nvm 版本号）。处理器先按线程与当前激活前台过滤，不查询无关会话；情绪轮次与便携中性文档（`SOUL.md`、`MEMORY.md`、`day_memory/`，含私有明文、权限 `0700/0600`）保存在 `XIAONUAN_HOME`，宿主侧绑定与非原文 `hook_health` 保存在 `~/.xiaonuan/adapters/alma-bot.json`，不记录聊天原文。宿主和模型仍按自身设置处理内容。
- **核验与备份**：运行 `python3 -m alma_integration.bot status xiaonuan` 或 `python3 -m xiaonuan_adapters status "$XIAONUAN_HOME" alma-bot`，确认 `turns` 增长且 `hook_health.last_error` 为空。可用 `python3 -m xiaonuan_core.profile "$XIAONUAN_HOME" export <安全目录>` 一键导出含全量 SHA-256 的不可变备份，或用 `rollback` 恢复任意 `history/` 快照。
- **停用**：让 Alma 运行 `python3 -m alma_integration.bot disconnect xiaonuan`，只移除该标识的钩子项。重新启用用 `connect`。尚未在 Alma 客户端填写原生 `SOUL.md` 时，移除钩子、命令失效或宿主跳过该事件会让宿主只使用默认人格；已在 Alma 客户端保存原生职责、`SOUL.md` 和记忆的 Bot 则继续保留三要素设定。老版要求模型运行 Bash 的 Bot 不会自动迁移，请勿叠加两种方式。

### 后续增加能力

[SOUL.md](SOUL.md) 定义新伙伴的通用规则，办公、研发、委派等能力留在宿主技能中。修改模板只影响之后创建的伙伴。原有终端适配器与 Hermes 档案接管仍独立可用。

## 独立运行核心

需要 Node.js 18+ 和 Python 3.9+。新人格可在构建后运行 `node init-persona.mjs` 创建 `config/persona.local.json`。

```bash
npm --prefix mcp-server ci
npm --prefix mcp-server run build:core
printf '%s\n' '{"text":"请分析这个错误，每次都必须重新下载"}' | python3 -m xiaonuan_core
```

入口接收单条含 `text` 的 UTF-8 JSON，从基准状态输出 `system_prompt`、`xiaonuan_soul_context`、`response_need` 和 `intervention`（仅含 AI 人格，不含 `master`，不调用模型、不写状态或发消息）。`npm --prefix mcp-server run test:core` 在临时目录独立编译并验证。

## 换工具，保留同一份小暖档案

核心单人档案 `XIAONUAN_HOME` 是唯一真源，外部宿主（Alma、Hermes、Codex、Claude 等）全部可随时丢弃与切换，延续本质、互动计数、PAD、外显 `SOUL.md`、永久 `MEMORY.md`、每日 `day_memory/`、周／月／年进阶提炼及生活自述：

```bash
python3 -m xiaonuan_adapters list
python3 -m xiaonuan_adapters detach "$XIAONUAN_HOME" alma-bot
python3 -m xiaonuan_adapters switch "$XIAONUAN_HOME" codex
python3 -m xiaonuan_adapters chat "$XIAONUAN_HOME" codex
```

完整接管、同步、回滚与备份见 [档案接管与切换](docs/portable-profile.md)，统一中间层契约与自定义转接见 [前台适配器与中间层契约](docs/runtime-adapters.md)。每份档案同时仅允许一个前台和一个独立后台；切换前台不转移对外发信权限。

## 当前入口与安装

| 入口 | 用途 |
| --- | --- |
| `xiaonuan_core/` | 人格与 PAD 演算、档案锁与事务、`portable/` 中性文档层（含历史回滚与不可变导出）、记忆修订、每日反思、生活和语义总结 |
| `alma_integration/` | Alma 主伙伴适配器（`alma-bot`）、稳定钩子启动器、`pull`/`push`/`detach`、老状态无损迁移与原终端兼容入口 |
| `xiaonuan_adapters/` | 统一中间层契约（`list`/`check`/`switch`/`chat`/`pull`/`push`/`detach`/`status`）与本人独占交互终端 |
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
