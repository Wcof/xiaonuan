---
name: xiaonuan
description: 当用户希望在 Alma 中将主伙伴 Bot 接入小暖单人档案（XIAONUAN_HOME）、对话新建、检查、同步或迁移 XiaoNuan 时使用。核心档案为唯一真源，外部宿主可丢弃，保留 Alma 原生工具和调度，不修改其他 Bot。
---

# 首次对话

在本人独占的 Alma 中操作。只依据当前对话和指定仓库，不搜索其他无关聊天或凭据。仅询问或预览时不要创建。使用已获得的仓库副本，若尚未下载则将 https://github.com/Wcof/xiaonuan.git 克隆到用户可长期保留的空目录。下列命令均在仓库根执行。不要让用户抄命令、填 JSON 或提供密钥。

所有主伙伴的情绪轮次与便携中性文档（`SOUL.md`、`MEMORY.md`、`day_memory/`）均保存在本机单人档案 `XIAONUAN_HOME`（默认 `~/.xiaonuan/personal`），宿主绑定保存在 `~/.xiaonuan/adapters/alma-bot.json`。若遇到 `legacy_state_requires_migration`，请提示用户在本机终端运行 `python3 -m alma_integration.migrate "$HOME/.xiaonuan/personal" --slug <slug> --pull` 无损迁移，禁止覆盖或删除旧状态。

## 已有 Bot 接入

用户要给你自己、当前主伙伴 Bot 或手动创建的 Bot 接入小暖时，只执行本节。不要走新建流程，不要改写其他 Bot。

1. 必须在目标自定义 Bot 的本人私聊中操作。确认用户已同意在 `~/.config/alma/hooks.json` 合并注册全局 `chat.system.transform` 钩子，并授权将当前主伙伴的外显 `SOUL.md`、永久记忆 `MEMORY.md` 与每日笔记单向收回（`pull`）到核心单人档案 `XIAONUAN_HOME/portable/`（含私有明文，权限 `0700/0600`）。说明每次事件先按线程与当前激活前台过滤，仅绑定的私聊分析情绪并低开销收回变更，不记录对话原文。已经明确同意就直接进行。
2. 首次安装在长期保留的仓库目录执行 `npm --prefix mcp-server ci` 和 `npm --prefix mcp-server run build:core`。复用同版本可用构建，不装全局依赖。
3. 在当前 Bot 的原生终端执行 `python3 -m alma_integration.bot attach`，不传任何参数。身份由 Alma 提供，禁止自行设置环境变量。只有返回 `ready`、`mode: attached` 和 `hook_registered: true` 才能报告注册成功。请用户再发一条普通消息，之后用 `python3 -m alma_integration.bot status` 核对 `turns` 增长且 `hook_health.last_error` 为空。不得代发。
4. 失败时说明错误并停止。不要新建、改名、绕过身份校验或重置状态。用户要求暂时停用钩子时在同一私聊运行 `python3 -m alma_integration.bot disconnect`；彻底断开并准备切换宿主时在本机终端运行 `python3 -m xiaonuan_adapters detach "$XIAONUAN_HOME" alma-bot`。

## 新建 Bot

1. 确认有 Python 3.9+、Node.js 18+、npm 和可用的 Alma CLI。先运行 `python3 -m alma_integration.bot status xiaonuan`。默认主伙伴标识固定为 `xiaonuan`，不随显示名变化。`ready` 且 `hook_registered` 为 `true` 时直接引导使用私聊，不重问、不更新。仅 `empty` 继续填写。`approved` 先核对用户已同意注册钩子，再跳到第 4 步；`approval_unconfirmed` 提示用户查看原提议（若用户已在 Alma UI 拒绝该提议，可由用户确认后运行 `python3 -m alma_integration.bot reset-proposal xiaonuan` 清除未绑定草稿，严禁对已绑定伙伴重置）。冲突、未决、无法连接或校验失败时说明原因，停止创建，不换标识绕过。
2. 利用已有对话，只补问缺失项，优先一句话问完。例如「希望我叫什么、性格怎样、平时帮你做什么？喜欢我怎么称呼你也可以告诉我。」称呼可省略，只用自愿提供的公开昵称。允许「你来定」，默认小暖、温和坦诚、日常陪伴与事务助手。告知用户创建要在 Alma 确认，动态情绪与单向收回需要在 `~/.config/alma/hooks.json` 注册全局 `chat.system.transform` 钩子（经稳定启动器运行，先按线程与激活前台过滤，不记录对话原文，中性副本保存在本机单人档案 `XIAONUAN_HOME/portable/`）。把是否同意注册与缺失信息一起问，只有明确同意才继续。取消即停止。
3. 首次构建用 `npm --prefix mcp-server ci` 和 `npm --prefix mcp-server run build:core`，已有同版本可用构建则复用。失败时停止，勿安装全局依赖。按回答替换下面的示例，使用 JSON 编码和带引号的 heredoc，不把回答作为 shell 指令。

```sh
python3 -m alma_integration.bot propose xiaonuan <<'XIAONUAN_INPUT'
{"name":"小暖","personality":["温柔","有主见"],"role":"董事长秘书","address":"老板","guidance":"需要协作时安排分工，核对结果后向我汇报。"}
XIAONUAN_INPUT
```

必填 `name`、`personality`（1 至 8 项）、`role`。`address` 和 `guidance` 可省略。不要添加身份资料、权限或工具配置。看到 `awaiting_approval` 后，请用户在 Alma 左侧栏「机器人（1 个新提案）」同一行的「管理」里确认这一个提议，确认后回复「已确认」。禁止自行审批、直接创建、修改其他 Bot 或切换身份。不要把提出申请说成已安装。

4. 用户确认后，在原仓库运行 `python3 -m alma_integration.bot connect xiaonuan`。只使用原标识。该操作核对提议标记和私聊后绑定 Bot ID 与私聊线程、关联单人档案并注册稳定钩子。仅当 `ready` 且 `hook_registered` 为 `true` 才告知可以进入该 Bot 私聊，并请用户发送第一条普通消息后运行 `python3 -m alma_integration.bot status xiaonuan` 核对 `turns` 增长且 `hook_health.last_error` 为空（不得代发消息）。同时告知用户：
   - 后续可直接在 Alma 客户端修改职责、`SOUL.md` 和记忆，钩子会自动单向收回（`pull`）变更到核心档案，并自动留档历史快照；
   - 若核心档案已有外显 `SOUL.md` / `MEMORY.md` 需要写回 Alma，或之后在核心侧手动优化了文档，请在本机终端运行 `python3 -m xiaonuan_adapters push "$XIAONUAN_HOME" alma-bot --confirm`（聊天沙箱内禁止跨 Bot 写回）。
   - 停用钩子运行 `disconnect`，切换其他宿主前在本机终端运行 `python3 -m xiaonuan_adapters detach "$XIAONUAN_HOME" alma-bot`。
