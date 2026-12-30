# 李小暖（XiaoNuan）

小暖的人格、情绪和记忆规则独立于执行工具。项目本身不提供模型或计费，模型由 Hermes、Alma、Codex、Claude 等执行工具提供。更换工具时，身份、固定人格和记忆规则保持一致，能调用哪些工具、能否访问私人状态取决于具体接入和授权。

## 独立运行核心

在仓库根目录运行以下命令，需要 Node.js 18+ 和 Python 3.9+。已有依赖时可跳过第一行。使用自己的配置前请先确认人格来源，新用户可在构建后执行 `node init-persona.mjs`。

```bash
npm --prefix mcp-server ci
npm --prefix mcp-server run build:core
printf '%s\n' '{"text":"请分析这个错误，每次都必须重新下载"}' | python3 -m xiaonuan_core
```

入口只接受一条包含 `text` 的 UTF-8 JSON。它从基准状态生成 `system_prompt`、`xiaonuan_soul_context`、`response_need` 和 `intervention`，供调用方组合当前消息和模型请求。它不会生成聊天回复、读取宿主状态、写记忆、发消息或启动定时器。输出含配置的 AI 人格，不含 `master`。调用方不能借输入指定用户、修改人格或声明授权。

`npm --prefix mcp-server run test:core` 在临时目录独立编译并验证。TypeScript 源和构建产物沿用 `mcp-server/` 目录，核心运行无需 MCP 服务或 SDK。当前仅接通下文列出的入口，独立预览不代表 Alma、Codex 或 Claude 已有完整的原生陪伴插件。

## 换工具，保留同一份小暖档案

已有 Hermes 私人档案可以离线接管。前台在 Hermes 原生插件、Alma、Codex CLI 和 Claude Code 本地终端之间切换时，继续使用原人格、互动次数、情绪、记忆修订、回应偏好、日记和自述。旧档案必须先核实唯一身份，不能用新建命令替代接管。

- [接管、切换与后台运行](docs/portable-profile.md) 提供完整命令。三个 CLI 通过本项目的交互终端接入，不会自动接管桌面应用或现有会话。
- [运行工具适配器 v1](docs/runtime-adapters.md) 说明如何检查、切换和接入新工具。普通命令行工具可以只添加一份声明，复杂协议由外部转接程序处理。
- 一个档案同时只允许一个前台和一个独立后台。后台保留暂停状态、进行中任务和唤醒时间。启用自主阅读或语义总结需要管理员配置有效许可和工具驱动。切换不会授权新工具发消息。
- 新版源码提供此模式。已有 NAS 和历史安装包需要分别更新，现有数据不会自动迁移。下文的 Hermes 安装、定时任务和渠道操作按未接管模式说明。

已经接管个人档案后，可在关闭旧前台后运行以下命令。替换 codex 为 alma 或 claude 即可使用其他本地工具。Hermes 选中后从宿主启动原生插件。

```bash
python3 -m xiaonuan_adapters list
python3 -m xiaonuan_adapters check codex
python3 -m xiaonuan_adapters switch "$XIAONUAN_HOME" codex
python3 -m xiaonuan_adapters chat "$XIAONUAN_HOME" codex
```

## 安装入口

如需使用当前 Hermes 陪伴插件，安装按 [安装与首次初始化手册](docs/installation.md) 分为两条路径：

- 自己的私有安装：沿用小暖人格与原 Hermes home；已有宿主直接安装原生插件，缺少宿主时先从官方安装，再接入。
- 其他使用者：在独立、无私人数据的代码目录运行 `node init-persona.mjs`，创建自己的名字、性格、相处方式与称呼，再安装到自己的 Hermes。向导保存 `config/persona.local.json`，不覆盖维护者配置或导入旧记忆。

当前完整陪伴部署以 Hermes 为主运行时，负责日常对话、私人记忆、能力执行和自主活动。专业编程可交给同机 Codex CLI、Claude Code、DeepSeek Harness CLI 或 Kimi CLI；通过 `xiaonuan_coding` 准备参数，由 Hermes 原生终端执行和管理进程。未启动且没有可用 CLI 时由当前 Hermes 工具兜底。配置与边界见 [专业编程 CLI](docs/coding-cli.md)。

DeepSeek Harness Desktop 提供“小暖 · Hermes 日常”和“小暖 · DSH 编程”两个预设：前者将当前文本交给 Hermes，后者使用 DSH 模型和编程工具。用户明确选择执行入口，不按关键词切换预设；DSH 不创建第二套私人记忆或自主循环。Hermes 安装无需同时安装 DSH。

服务器预构建安装包为 `dist/xiaonuan-server-1.6.1.zip`，附 SHA-256 文件；安装方法见 [服务器安装包说明](docs/server-installation.md)。包内保留 AI 人格，使用者资料采用中性模板，不带本机私人资料、运行数据或凭据。解压后可运行 `python3 verify.py` 做离线检查，再由使用者安装到服务器。

构建后运行 `python3 install.py --hermes`，或根目录交互安装选择 `3`，会安装小暖并自动准备清单中的 23 个 skills、文档／浏览器依赖及多账号邮箱工具；`1.6.1` ZIP 包含相同扩展入口。人格初始化完成后再在目标服务器执行该接入命令。清单、AI 初始化指令和分阶段命令见 [Hermes 扩展清单与初始化](docs/hermes-addons.md)；邮箱账号仍需分别授权。

## 当前入口

| 入口 | 用途 |
| --- | --- |
| `xiaonuan_core/` | 人格与情绪、档案事务、记忆与来源、独立反思、生活和语义总结 |
| `xiaonuan_adapters/` | 前台声明、统一终端、命令校验、标准输入输出协议 |
| `alma_integration/` | 兼容原有 Alma 启动命令 |
| `drivers/https_reader.py` | 可选的限定公开 HTTPS 文本网址读取器（不含模型接口） |
| `mcp-server/src/core.ts` | 共享的意图、情绪、回应需求、风险与干预判断 |
| `src/` | 7 份原始规则文档，运行代码读取，不在修复中改写 |
| `config/` | 人格包、MCP 与 Hermes 共用的人格配置，以及人格包行为配置 |
| `install.py --persona` | 生成人格 Markdown 包及 Cursor、Windsurf 规则文件 |
| `install.py --mcp --no-run` | 安装并构建 MCP 服务 |
| `install.py --hermes` | 安装小暖插件及完整扩展清单 |
| `node init-persona.mjs` | 从中性模板交互创建其他使用者的本地人格 |
| `mcp-server/dist/index.js` | 客户端通过标准输入／输出启动的 MCP 服务 |
| `hermes-integration/` | 宿主钩子、身份核验、渠道发送、工具与旧部署调度适配 |
| `dsh-plugin/` | Hermes 日常渠道、DSH 编程预设、连接／任务面板和本机只读生活台 |

规则文档是设计输入；实际启用的能力以调用入口为准。Hermes 通过原生插件接入情绪引擎，仅安装 Markdown 记忆技能不能自动启用这套流程。

## 构建与验证

源码构建需要 Node.js 18+、npm；Hermes 插件及完整回归检查需要 Python 3.9+ 和 IANA 时区数据库。安装器支持 Linux systemd 与跨 macOS／Linux／Windows 的 portable 模式；安装包运行不需要 npm 依赖。

```bash
cd mcp-server
npm ci
npm test
```

`npm test` 包括 TypeScript 构建、情绪案例、MCP 路径与隐私、7／4／12 时间层与 Topic 读写闭环、生命周期、每日反思、跨会话陪伴场景、安装与维护入口检查，以及扩展安装器的重复执行、归档与失败保护检查；另含 Hermes 结构化资料、四层语义协议、Topic 复盘、未决调用恢复及私有导出。测试数据统一隔离在 `.tmp/soul-regression/`。

## DeepSeek Harness 插件

`dsh-xiaonuan 0.2.0` 精确适配本机 Desktop `0.2.2-rc.5`，构建需要 Node.js `>=24.9.0`。安装包位于 `dist/dsh-xiaonuan-0.2.0.tgz`，用 Desktop 自带 CLI 安装到 `desktop` profile。设置页和会话面板通过宿主鉴权连接服务工作，支持保存 Hermes 地址与凭据、检查连接、查询任务、请求停止、处理可展示的批准／澄清，以及只读查询本机生活档案。

日常预设只转发本轮真实用户文本，通过 Hermes Runs API 等待最终回复；不重放 DSH 系统提示或旧历史，不在连接失败时切换到 DSH 执行。编程预设复用固定 AI 人格和共享需求判断，使用 DSH 原生工具。跨入口共享小暖私人记忆需在 Hermes Soul `1.4.0+` 端显式绑定身份；API 对话记录与 CLI 对话记录仍分开。生活台需要本机可读档案，远端数据不自动同步。构建、连接、安装和升级边界见 [DSH 插件说明](dsh-plugin/README.md)。

## Hermes 安装与更新

源码安装先执行上述构建与验证。macOS、Windows 或不使用 systemd 的 Linux 使用 `python3 hermes-integration/install.py --service-mode portable`（Windows 按环境使用 `python`）；不会创建系统任务。Linux systemd 部署可从项目根目录运行：

```bash
python3 hermes-integration/install.py
hermes plugins enable xiaonuan-soul
systemctl --user daemon-reload
systemctl --user enable --now xiaonuan-soul-decay.timer xiaonuan-soul-reflection.timer
systemctl --user start xiaonuan-soul-decay.service xiaonuan-soul-reflection.service
systemctl --user restart hermes-gateway.service
```

安装器默认使用 `HERMES_HOME`，未设置时 Unix 使用 `~/.hermes`，Windows 使用 `%LOCALAPPDATA%/hermes`。可通过 `--home` 和 `--units` 指定安装目录和 systemd 用户单元目录。默认 `--addons all` 会先核验固定宿主版本，再准备完整扩展；仅更新 Soul 可显式使用 `--addons none`。`--service-mode auto` 在 Linux 生成 systemd 单元，其他平台使用 portable。它记录实际 Node 与 Python 路径，每次创建独立运行副本，更新前备份已有插件和同名单元；Soul 的备份、复制和入口发布由同一 home 的文件锁串行化，等待最多 30 秒；不修改模型、认证、`config.yaml`、`SOUL.md` 或用户状态。安装命令本身不会启用插件、启动定时器或重启服务，后面的命令才执行这些动作。portable 的维护命令保存在 runtime 的 `maintenance.json`。

已有 NAS 上的临时部署不会随本仓库改动自动更新。重复安装后需重新加载单元，并通过宿主支持的插件热重载或重启 Hermes 加载新代码；已有对话再用 `/new` 刷新人格提示。systemd 用户会话退出后的运行时长由主机的用户服务配置决定。

检查状态：

```bash
hermes plugins list
systemctl --user status hermes-gateway.service xiaonuan-soul-decay.timer xiaonuan-soul-reflection.timer
systemctl --user list-timers xiaonuan-soul-reflection.timer
```

运行机制与宿主源码检查入口见 `hermes-integration/README.md`。接入接口依据 [Hermes 官方生命周期文档](https://github.com/NousResearch/hermes-agent/blob/bc66a6e86bb67ceea3eaa6f613784c38813a4fa3/website/docs/user-guide/features/hooks.md)，成功、失败和中断结束后均清理本轮工具授权。

## 陪伴功能

Hermes 模型可通过 `xiaonuan_companion` 工具保存用户明确要求记住的经历、偏好和未完成事项，并查询、更正或遗忘。每轮注入最多 6 条相关记忆和最近 8 条对话的有限片段；当前请求优先于历史回应偏好。核心人格不随用户的负面情绪降低亲和度。

“你是谁”验证小暖的 AI 人格，“我是谁”验证当前用户的身份资料，两者独立。安装包不迁移个人资料或历史记忆，源配置中的 `master` 也不进入共享人格提示。可在本人私聊明确说“请记住，我叫……，请叫我……”，以记忆工具成功为准，再用 `/new` 和“我是谁”验证跨会话记忆。私人上下文区分已保存条数、有限召回、暂停状态和本插件已完成回合；没有召回结果不能推断没有记忆，也不能据此声称初次相识。

需求提示识别常见否定、引用和前后改口，例如“别安慰我，帮我分析这个错误”和“陪我坐一会儿”。说“那件事有结果了”时，检索可参考最近一条用户消息里的已保存事项；多个候选会提示先核实。助手自己的猜测不作为话题依据，遗忘后的事项不会因旧对话被重新加入记忆。这仍是有限规则检索，最终理解由主模型结合语境完成。

例如：“请记住，我下周一有面试”“更正一下，面试改成周二”“忘掉面试这件事”“以后我难过时先听我说”。记忆写入以工具返回成功为准，不能只凭模型口头承诺判断。

工具按 action 声明必填与可用字段，`evidence` 必须逐字保留本轮授权词。保存事实的回执明确 `scheduled=false`、`period_summary_saved=false`；只有 `schedule` 成功持久化才返回 `pending` 跟进回执，也不保证准点或实际送达。清空与恢复记录分别使用独立整句“删除全部记忆”和“恢复记录”；工具会给出准确命令和脱敏错误码。`summary` 为 `not_generated` 时不能声称已有周期产物。

Hermes 授权资料提供 Dialogue／Events／Facts／Open Loops 四区、basic／health 资料投影和带版本的来源查询。日、ISO 周、自然月、自然年语义总结逐层消费下层资料，另有 Topic 的激活、归档复盘与重开；更正或遗忘会使派生结果立即失效。工具生成后还须通过程序来源校验和单独复核。安装默认关闭后台总结，管理员须配置宿主 `xiaonuan_memory` 辅助任务、批次与间隔限制及有效期；调用结果不明会暂停新的生成调用。语义检索、状态核对、恢复与私有导出见 [私人记忆与分层总结](docs/private-memory.md)。

主动跟进是用户授权的单次联系，默认北京时间 22:00 至 08:00 免打扰，每人每天最多一次。自主生活循环另外使用 Hermes 的 `ctx.llm.complete` 和只读工具，在 `config/life.example.json` 的管理员范围内运行；默认关闭，必须填写来源范围和有效期，模型与计费由宿主自身管理。宿主明确的调用前权限拒绝不会触发暂停；超时和结果不明会暂停后台活动，普通对话继续。对外分享必须配置固定目标，兼容官方新旧发送模块；结果不明不重发。详细状态、恢复和隐私边界见运行机制。

## MCP 与人格包

`config/persona.yaml` 是私有安装的默认人格来源；存在 `config/persona.local.json` 时，优先使用本地完整配置。两者通过同一运行校验器提供身份、性格表达、边界、默认 OCEAN 参数和 MCP 语气模板，损坏配置不会静默回退。原始 Markdown 继续提供记忆与安全规则，不再充当运行人格配置。MCP 的自我介绍和回应署名使用配置中的名称；明确要求倾听、建议、行动或拒绝安慰时，不额外拼接普通安慰模板，危机处理保持独立。

修改人格配置后，人格包需重新生成，MCP 需重启进程；Hermes 需重新安装，再热重载插件或重启宿主。Hermes 安装器先校验配置，再将 JSON 快照保存到独立运行副本中，运行时不需要 YAML 依赖。已有的 `state/xiaonuan-soul/soul_configuration/traits_ocean.json` 参数覆盖继续生效，安装器不会覆盖。快照包含本机配置，按私有文件管理；Hermes 的共享人格提示仅注入 AI 配置，不注入本机 `master` 档案。

Hermes 人格提示明确区分助手身份、执行宿主和底层模型：日常自我介绍使用配置中的名字与角色，询问技术来源时如实说明。更新后需在消息渠道发送 `/new` 开始新会话，以刷新宿主缓存的人格提示；重置确认仍由 Hermes 显示模型信息，不代表小暖身份失效。身份效果应再用普通消息“你是谁”验证。

MCP 客户端使用 `node` 启动本项目的 `mcp-server/dist/index.js` 绝对路径；不要把它当作网络监听服务。规则、数据和日志路径相对于项目根目录解析，不依赖客户端工作目录。

MCP Markdown 的时间层按最近 7 个日文件、4 个周文件和 12 个月文件滚动聚合，保留来源和写入时间，并更新同一目标文件中的 Timeline。这是可追溯的事件材料聚合，不是模型语义总结或完整自然周期复盘。`xiaonuan` 返回的 `memory_persistence` 分别报告候选 JSONL、日／周／月／年和 Topic 的保存、跳过或失败；`memory_saved` 仅在日记忆保存且所有适用层均无失败时为 true。Topic 支持 staging／active／archived 和旧根目录读取，`get_memory(type=topic,state=...)` 可指定状态；已丢失的旧事件不能凭空恢复，旧中文下划线主题保留可读，不自动猜测合并。

```bash
pip3 install -r requirements.txt
python3 install.py --persona
python3 install.py --mcp --no-run
```

MCP 的诊断日志不记录原始输入、下游回复或最终回复；新增轨迹与干预日志的用户标识使用稳定 SHA-256 假名，查询兼容旧标识，旧文件不自动改写，不能把历史记录或可关联假名称为完全匿名；网关默认将 JSONL 记忆摘要和轨迹中的原文移除。MCP Markdown 记忆和 Hermes companion 状态包含私有原话，必须作为私有数据管理。Hermes 数值轨迹不写对话原文；陪伴记忆保存在本机，检索结果和最近对话片段会进入所配置模型的上下文，不能称为完全不出本机。跟进还保存宿主会话路由，不能公开分享状态文件。

## 文档与数据

- `AGENTS.md`：项目工程规则与验证入口。
- `ROADMAP.md`：当前进度、待办与验证记录。
- `hermes-integration/README.md`：Soul 参数、状态路径、定时器与停用方法。
- [安装与首次初始化](docs/installation.md)：私有安装、宿主缺失时的官方安装、新用户人格引导与数据隔离。
- [Hermes 扩展清单与初始化](docs/hermes-addons.md)：23 项默认 skills、一次安装指令、浏览器／文档、多供应商邮箱、账号授权、重复安装与调研依据。
- [私人记忆与分层总结](docs/private-memory.md)：来源、资料投影、自然周期、Topic、宿主辅助任务、未决调用恢复和私有导出。
- [2026-12-02 实现与交付记录](docs/xiaonuan-completion-2026-12-02.md)：新记忆入口、实际回归、模型配额阻塞及尚未完成的范围；不代表 205 项全通过。
- [整体回归测试](docs/xiaonuan-regression-test.md)：205 项结果验收、合成输入、产物位置、隔离探针及需求符合性判定。
- [2026-12-01 隔离回归报告](docs/xiaonuan-regression-report-2026-12-01.md) 与 [181 项执行台账](docs/xiaonuan-regression-results-2026-12-01.md)：工具返回、记忆文件链、产物内容、边界矩阵及真实宿主待验范围。
- [2026-11-30 服务器回归报告](docs/xiaonuan-regression-report-2026-11-30.md) 与 [181 项执行台账](docs/xiaonuan-regression-results-2026-11-30.md)：已验证范围、记忆缺陷、模型调用问题及待补前置条件。
- [1.5.5 回归修复与交付](docs/xiaonuan-fixes-2026-12-01.md)：6 个明确缺陷的修复、输出验证及服务器更新记录。
- [1.5.4 修复与服务器更新](docs/xiaonuan-fixes-2026-11-30.md)：MCP 记忆闭环、Hermes 工具契约、部署结果及仍未实现的语义总结。
- `dsh-plugin/README.md`：DSH 版本要求、打包、安装、Hermes 连接与身份绑定及隐私边界。
- [Desktop 渠道改造](docs/desktop-bridge-plan.md)：Hermes 主运行时、DSH 编程分工和验收边界。
- [专业编程 CLI](docs/coding-cli.md)：同机工具选择、配置、原生执行与审批边界。
- [服务器安装包](docs/server-installation.md)：跨平台部署、离线预检与远程验收。
- [自主性调研与实施建议](docs/autonomy-research.md)：四个参考项目的源码核验、Hermes／Pi／DSH 分工及分阶段验收依据。
- [大肥鱼系项目与 DeepSeek Desktop 插件调研](docs/deepseek-desktop-research.md)：区分同名项目，核对原生插件入口、模型调用和桌面运行边界，并记录小暖的 Desktop 适配缺口。
- [大肥鱼两篇文章的故障复盘](docs/dafeifish-lessons.md)：作者公开经历、使用规则变化、与小暖的对应风险及已落地修复。
- `docs/`：历史设计和实现计划，不能作为当前功能已启用的证据。

状态、日志、日记忆、密钥与运行数据应保留在本机；`.gitignore` 不会撤销已经被 Git 跟踪的数据。项目没有自动云端同步入口。
