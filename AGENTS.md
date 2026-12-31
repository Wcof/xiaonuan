# AGENTS.md

## 项目与目录

xiaonuan 是小暖人格与情绪交互工程。`mcp-server/` 是实现子模块，不是独立项目。

- `src/`：7 份原始 Markdown 规则，修复运行代码时保持只读；它们不是所有设计均已实现的证明。
- `config/`：人格包与运行时配置；`persona.local.json` 优先于私有默认 `persona.yaml`；`persona.example.json` 是不含维护者身份的新人模板。
- `init-persona.mjs`：新人格交互初始化，复用已构建的校验器，独占保存本地配置；不覆盖已有身份，不导入运行数据。安装工作流见 docs/installation.md。
- `xiaonuan_core/`：独立人格、情绪、记忆与档案事务、便携中性文档层（`portable/SOUL.md`、`MEMORY.md`、`day_memory/YYYY-MM-DD.md`、防误覆快照与全量不可变导出）、自述、反思、生活和语义任务。单轮预览只读。切换流程见 docs/portable-profile.md。
- `xiaonuan_adapters/`：前台适配器与统一中间层契约（`list`/`check`/`switch`/`chat` 及外部宿主 `pull`/`push`/`detach`/`status`）和本人独占终端。所有外部宿主（Alma、Hermes 及未来 Codex/Claude）均视为可丢弃的执行层，核心单人档案为唯一真源；新工具通过适配器声明或外部转接程序接入，不在核心增加宿主分支。协议与测试见 docs/runtime-adapters.md。模型只生成回答，记忆管理由本人命令触发。
- `alma_integration/`：保留原终端兼容入口（`alma`）并注册原生主伙伴钩子适配器（`alma-bot`）。仅主伙伴接入唯一单人档案 `XIAONUAN_HOME`（唯一 master），PAD、轮次与便携中性文档均落核心档案，宿主侧绑定、线程与非原文 `hook_health` 保存在 `~/.xiaonuan/adapters/alma-bot.json`（可丢弃）。原生 Bot 由根 `SKILL.md` 引导、`SOUL.md` 定义通用规则、`alma_integration.bot` 发起提议（先调 CLI 再落盘，避免失败卡死，支持 `reset-proposal`）并核对用户确认的私聊绑定；完成绑定后以 Bot ID 和私聊线程为准，允许用户在 Alma 客户端或核心侧优化 `SOUL.md`、`MEMORY.md` 与 `day_memory/`（不影响核心周／月／年进阶提炼），钩子经稳定启动器 `~/.xiaonuan/bin/alma-hook-runner.sh` 注入动态情绪（裁剪 OCEAN 基准参数）并在预算内低开销单向 `pull`；写入宿主仅允许用户显式 `--confirm` 执行 `push`（宿主不支持的每日笔记写入保留在核心，不绕过宿主）。已有手动 Bot 仅允许在本人当前私聊用 `attach` 绑定；老版 `~/.xiaonuan/alma-bots/` 状态由 `alma_integration.migrate` 备份并无损迁移。聊天内不得冒充本人创建或改写其他 Bot。非激活前台、群聊、非绑定线程或其他 Bot 一律拒绝。隔离验证见 `python3 tests/portable_check.py` 与 `python3 tests/alma_bot_check.py`。
- `drivers/` 放可选的受信后台适配器。
- `mcp-server/src/core.ts` 与 `persona.ts`：共享输入分析和人格校验，使用现有 TypeScript 构建目录，可独立于 MCP 服务编译。
- `hermes-integration/`：Hermes 生命周期插件、安装器、维护程序与回归检查。
- `hermes-integration/addons.py` 与 `config/hermes-addons.json`：扩展清单唯一来源及按阶段／全部安装入口；Hermes 安装 CLI 默认安装全部，`--addons none` 仅更新 Soul。根 `install.py --hermes` 透传到同一入口。`hermes-integration/skills/` 仅放本项目维护的 Hermes skills，账号样例放对应 skill 的 `assets/`，操作说明放 `references/`。安装回执和凭据不进入源码。
- `dsh-plugin/`：DeepSeek Harness Desktop 的 Hermes 日常对话入口、DSH 编程预设与只读生活台；目录规则见其 AGENTS.md。
- `data/`、`mcp-server/gateway_data/`、`logs/`：运行数据，不能以测试替换或清空。
- `docs/`：历史设计资料。当前使用入口以 README.md 为准。

进入项目先读本文件和 ROADMAP.md；安装、使用与功能任务同时读 README.md。CLAUDE.md 仅引用本文件。

## 实现边界

- 小暖的身份和行为规则独立于宿主与模型。项目本身不提供模型或计费，模型与账单由 Hermes、Alma、Codex、Claude 等可选执行工具各自提供。只能由适配层依赖核心，核心不导入宿主 SDK、不读取宿主 home、不按工具名改变人格或授权。新宿主只接入已验证的能力，不自动承接私人状态或调度权。
- Hermes 复用 TypeScript 情绪算法，通过 pre_llm_call 与 post_llm_call 接入；不能把安装规则文档当作运行插件。
- 当前部署以 Hermes 为主运行时。DSH 日常预设经官方 API 交给 Hermes 执行；编程预设使用 DSH 的模型和工具。路由由用户选择预设，不以关键词猜测，不静默降级换宿主；DSH 不新建私人记忆写入器或自主调度器。构建复用共享算法及 AI 人格，分发包不得包含 `master` 档案或用户数据。旧 DSH 会话记忆保留，不自动迁移或合并。
- 专业编程 CLI 与 Hermes 同机。`xiaonuan_coding` 只核验配置、工作目录与可执行文件并准备原生 terminal 参数；执行、审批、进程和取消归 Hermes。未启动且没有可用 CLI 时回到当前 Hermes 工具，不递归启动 Hermes；已启动或结果不明的任务不能自动换 CLI 重跑。CLI 自身审批不由模型自动同意，不使用跳过审批参数。
- 跨平台代码采用 UTF-8、POSIX／Windows 文件锁及宿主默认 home；安装器只在 Linux 的 systemd 模式生成单元，便携模式不改服务。平台分支测试不等同 Windows／Linux 实机验收。
- Desktop 交互使用 DSH 的鉴权连接服务，凭据仅经宿主 credentials 服务读取。Hermes API 任务携带稳定会话 ID 与幂等键；未知执行状态不自动重发。跨入口私人身份仅通过 Hermes 管理员显式配置且经真实会话上下文复核的绑定共享。
- 纯任务保持直接表达；情绪只影响外围语气，不得破坏事实、代码和命令，不能以冷落、拒绝互动、攻击或强制要求表现人格。
- PAD 坐标以代码为准：P 为 [-1, 1]，A、D 为 [0, 1]。关键词结果是估计，不是心理诊断。
- 固定人格基准保持只读，不根据用户情绪改变亲和度；历史 personality_drift 保留并逐日回归零。
- 人格包、MCP、Hermes 和 DSH 构建共用上述人格配置优先级；本地配置损坏必须报错，不回退到维护者身份。Hermes 安装副本使用经校验的 JSON 快照。已有 `traits_ocean.json` 是保留的本机参数覆盖，安装器不修改它；不再从原始 Markdown 示例提取运行人格。
- Hermes 状态使用散列身份隔离、文件锁和原子替换；损坏状态必须报错，不得静默重置。
- 诊断日志不写原始对话。Hermes companion 状态中的用户授权记忆与跟进路由、MCP Markdown 记忆均为私有数据，不得宣称已经脱敏；仅数值轨迹不含原文。
- 陪伴工具身份来自宿主会话，禁止模型指定用户；主动跟进必须有当前用户明确授权，遵守免打扰、频率限制和宿主注入权限。接受入队不等于消息送达。
- 原部署自主活动由 Hermes 插件唯一调度。显式接管后每份单人档案仅允许一个前台和一个核心后台，Hermes 停止自动总结和生活调度，原宿主跟进权限不随前台转移。部署者通过独立 life 配置一次设定允许动作、资料范围与有效期，模型不能扩大许可。每次调用前复核许可；工具执行结果不明时暂停新增后台活动，保留普通用户对话。对外联系仅可进入配置中明确授权的目标与额度，不从阅读许可推导发送权限。
- 自主观察只来自受信适配器的真实工具结果，保留来源引用；模型解释、角色设定与计划不升级为已发生事实。日记与自述由模型生成并引用已有来源；DSH 只读展示，不发起第二套自主循环。
- Hermes 私人陪伴层只向本地 CLI 或经宿主上下文核验的本人私聊开放；群聊、来源缺失或身份不匹配时不读取私人状态、不开放陪伴工具。API owner 的显式管理员绑定仅适用于本人独占的 Hermes profile／密钥；其他跨平台身份绑定与群聊记忆另行设计，不能仅凭同名或用户 ID 共用。
- 共享路径来自 mcp-server/src/utils.ts；不能依赖 process.cwd() 定位项目数据。
- Hermes 授权资料的事实源与派生记忆保存在同一身份状态事务中；四时间层采用日、ISO 周、自然月、自然年，Topic 使用 staging／active／archived。派生内容必须携带来源与修订号，更正或遗忘时立即失效，后台工具生成结果用修订号核对后提交。历史设计见 docs/personal-agent-completion.md，当前无模型与无计费契约以代码及 docs/private-memory.md 为准。

## 修改与验证

先搜索调用方并复现具体错误，再做最小修复；不得覆盖用户运行数据。跨模块修复覆盖实际调用链与失败路径。

标准检查：在 mcp-server/ 运行 npm ci，然后 npm test（含可单独运行的 npm run test:core）；提交交付前运行 git diff --check。无独立 lint 配置，TypeScript 检查由构建完成。

涉及 DSH 插件时，另按 dsh-plugin/README.md 用 Node >=24.9.0 完成构建、测试和打包；验证使用隔离的 DSH_HOME，不改真实 profile。

回归数据仅放入 .tmp/soul-regression/；验证不操作真实 Hermes home、不启用系统服务，也不向微信发送消息。部署安装与服务启用是不同动作，除非任务授权部署，否则只交付本地修复。

完成开发后同步 ROADMAP.md；影响安装或使用事实时同步 README.md。7 份源规则不为文档维护而改写。
