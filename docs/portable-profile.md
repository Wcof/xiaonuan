# 同一个小暖，切换执行工具

核心直接使用一份本机私人档案。切换只更新档案中选定的前台入口。不会导出再导入记忆，也不会在另一个工具里创建第二个人格。现有 Hermes 部署默认沿用原模式，必须显式接管。

| 归属 | 内容 |
| --- | --- |
| 小暖档案 | AI 人格快照、原有 OCEAN 覆盖、情绪和互动次数、明确授权的记忆与更正记录、回应偏好、资料来源、周期总结和话题 |
| 小暖后台 | 每日反思、历史漂移回归、阅读、暂停与唤醒时间、来源记录、日记和不同版本的自述 |
| 前台入口 | 真实会话核验、执行工具自身的模型与计费、临时聊天上下文、审批、渠道凭据与主动联系能力 |

成长保留有来源的经历和自述。低风险、非纯任务且无需干预时，两个入口可以使用最近一版有来源支持的自述。自述表达自己的理解，不能证明用户经历。每日反思不因用户情绪改写固定人格。模型、表达效果和宿主能力仍可能不同。

## 先准备

在包含 `xiaonuan_core/` 和 `alma_integration/` 的项目根目录或新版解压包根目录执行。需要 Python 3.9+、IANA 时区数据、Node.js 18+。源码先执行 `npm --prefix mcp-server ci` 和 `npm --prefix mcp-server run build:core`。预构建包跳过编译。Hermes 也必须更新到支持档案锁的插件后才可接入。旧版本不识别锁。

只在本人独占、限制其他账户访问并支持文件锁和原子替换的本地目录使用。档案含私人原话、历史资料、跟进路由等明文。锁用于防止并发操作，不能阻止同一账户运行的恶意程序。不要放在代码仓库、公共目录或双向同步盘。下面两种方式只选一种。

### 已有小暖，从 Hermes 接管

1. 先停止使用这份状态的所有旧网关、CLI、后台任务和维护定时器。确认没有执行中的任务，离线备份完整状态目录及正在使用的运行副本。不要把备份当第二份在线档案。
2. 原目录通常是 `$HERMES_HOME/state/xiaonuan-soul`。可以原地接管，也可以停机后整体移到独立私有目录。核对 `soul_variable/` 内唯一一份 JSON 文件的 24 位十六进制文件名和本人身份。确认 `life.json`、生活档案的 owner 与其相符。仅支持单人目录，多身份目录会拒绝接管，不能通过删除其他身份或改名绕过。
3. 找到正在使用的 Hermes 插件对应的 `runtime/xiaonuan-soul/<版本目录>/config/persona.json`。用实际路径和核验过的 owner 替换下面的变量。不要用仓库示例人格代替旧人格。

```bash
export XIAONUAN_HOME="/绝对路径/小暖档案"
OWNER="核验过的24位文件名去掉扩展名"
SNAPSHOT="/绝对路径/原运行副本/config/persona.json"
python3 -m xiaonuan_core.profile "$XIAONUAN_HOME" adopt --adapter hermes --owner "$OWNER" --persona "$SNAPSHOT"
```

接管会创建 `xiaonuan-profile.json` 并保留原有文件，标记中只保存版本、owner、入口和通过校验的 AI 配置，不复制 master。既有 `soul_configuration/traits_ocean.json` 继续覆盖参数。以后更新宿主或仓库配置不会替换这份人格。原有私有信息仍在目录中。MCP Markdown、Alma 记忆库及其他聊天软件的数据不会自动合并。

### 全新伙伴

仅在确实要从零开始时使用。先核对生效人格，必要时用 `node init-persona.mjs` 创建自己的配置。指定尚不存在的独立目录。

```bash
export XIAONUAN_HOME="$HOME/.xiaonuan/personal"
python3 -m xiaonuan_core.profile "$XIAONUAN_HOME" init --adapter alma
```

## 切换前台

可选入口与外部工具接入方式见[前台适配器 v1](runtime-adapters.md)。关闭原前台并等待退出。前台锁被占用时切换会失败。无需关闭下文的独立后台。

```bash
python3 -m xiaonuan_adapters check alma
python3 -m xiaonuan_adapters switch "$XIAONUAN_HOME" alma
python3 -m xiaonuan_adapters chat "$XIAONUAN_HOME" alma
```

将以上命令中的 alma 替换为 codex 或 claude 可用对应的 CLI。原有 `python3 -m alma_integration "$XIAONUAN_HOME"` 命令仍可用。

以 Alma 为例，需要本机已配置的 `alma run`；所用模型与账单由 Alma 自身配置决定，小暖不传模型参数也不计费。这个入口只接本人交互终端，没有接入 Alma 桌面所有会话。直接打开 Alma 桌面、Codex 或 Claude 不会自动获得档案。普通消息会把 AI 人格、相关记忆、可能的自述和本次会话最近至多 8 条消息交给 Alma。调用使用标准输入，超时不自动重试。请先检查 Alma 自身的系统提示、插件、工具、日志和数据留存设置。`--tools none` 不能提供进程隔离。

本地命令由本人输入，不发送给模型。可以依次尝试 `/记住 面试 周二面试`、`/更正 面试 改到周三`、`/记忆`、`/偏好 listen 以后先倾听`、`/近况`、`/忘掉 面试`。普通聊天成功才提交情绪和回合计数。此入口不自动归档整段聊天，也不代发消息、安排提醒。遗忘只影响核心相应记忆及派生内容，不会清除第三方服务的历史。

用 `/退出` 关闭终端会话，然后切回。

```bash
python3 -m xiaonuan_adapters switch "$XIAONUAN_HOME" hermes
```

让实际启动新版 Hermes 插件的进程使用相同的 `XIAONUAN_HOME` 绝对路径，再启动网关。服务进程未必继承当前终端变量。原地接管时新版插件也会识别默认状态目录的标记。不要让旧插件或未设置新路径的服务另起一份状态。仅原来经核验且匹配档案 owner 的本人私聊可访问，切换不会把其他平台 ID 绑定成本人。旧跟进仍只由原 Hermes 渠道处理，恢复前核对路线、有效期和账号。旧管理脚本和 DSH 只读视图仍按原部署路径寻址，移出原目录后勿用它们管理新位置。

## 独立后台

接管后 Hermes 停止调度自主生活和自动语义总结。需要由管理员单独启动同一档案的后台。每个档案仅允许一个独立后台，前台切换无需重启它。系统不会自动部署常驻服务。

```bash
python3 -m xiaonuan_core.worker "$XIAONUAN_HOME"
```

默认只做每日反思。加 `--loop` 每 30 秒检查一次，按上海时区每天复核前一日。情绪衰减在下一轮交互时计算。项目本身不提供模型或计费；启用阅读或语义总结要分别显式加 `--life`、`--summaries`，并提供对接执行工具的可信本机驱动。驱动是本机可执行 Python 代码，只允许管理员选择。

- 自主生活读取档案下的 `life.json`，字段见 `config/life.example.json`。核对 owner 和 world_id，设置 enabled、未来的 expires_at（Unix 秒）、允许的资料范围和免打扰时段；旧配置中的模型与费用字段读取时自动忽略。原有暂停状态、中断任务、下一次唤醒和日记日期均保留。调用结果不明时先人工核对，不能盲目重试。
- 语义总结读取 `memory.json`，字段见 `config/memory.example.json`。明确授权后，驱动调用的执行工具会收到相关私人资料。使用 `memory-progress.json` 记录在途调用并校验来源修订号；调用间隔、依赖层级和独立复核仍限制生成。未连接驱动时，记忆保存、更正、召回与遗忘仍可用。
- 独立后台没有对外消息发送器，既不发送旧发件箱，也不接受新的分享目标。切回 Hermes 前台也不会自动恢复自主分享。不要并行启动旧生活调度器。

### 驱动接口与公开文本读取器

自定义驱动提供 `generate(messages, **options)`，由管理员桥接到所选执行工具并返回生成的纯文本字符串；无需返回供应商、模型名或 token 用量。读取接口 `read(tool, args)` 返回真实工具结果，例如 `web_extract` 返回含 `results` 列表的字典，每项含 `url`、`content`。

附带的 `drivers/https_reader.py` 仅提供 `read(tool, args)`，读取管理员明确授权的固定公开 HTTPS 文本地址，不包含任何模型客户端或密钥读取。可在自定义驱动中导入 `from drivers.https_reader import read` 并搭配你自己的工具 `generate` 函数使用：生活配置的 `tools` 填 `web_extract`，`domains` 填允许的域名，并把允许的确切网址列入环境变量 `XIAONUAN_TEXT_URLS` 的 JSON 字符串数组。只允许原址 HTTPS 的 UTF-8 纯文本或 Markdown，不跟随跳转，不支持网页搜索。

```bash
python3 -m xiaonuan_core.worker "$XIAONUAN_HOME" --driver /绝对路径/my_tool_driver.py --life --loop
```

模型不能提供身份、改档案路径或选择驱动。新增前台可在受信本地进程中使用 `xiaonuan_core.runtime.LocalSession`，按 prepare、本人授权的 memory、成功时 finish 或失败时 cancel 接入。远程或多人入口必须另做真实身份核验。
