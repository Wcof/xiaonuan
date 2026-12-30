# 安装与首次初始化

需要沿用已有小暖、从 Hermes 切换到 Alma、Codex、Claude 或独立运行后台时，请先读[私人档案与执行工具切换](portable-profile.md)。已有档案使用 adopt，init 仅用于全新身份。接管后使用[统一前台与适配器](runtime-adapters.md)选择工具。下文安装到 Hermes 的服务和管理步骤适用于原部署模式。

单独使用小暖核心无需安装 Hermes。源码在根目录运行 `npm --prefix mcp-server ci` 和 `npm --prefix mcp-server run build:core`。包含独立核心的预构建包可跳过构建。确认人格来源或完成新人初始化后，运行 `python3 -m xiaonuan_core` 并通过标准输入传入一条 JSON（例如 `{"text":"你好"}`）后结束输入，即可得到单轮上下文。此入口不调用模型或访问宿主私人状态。

以下步骤适用于选择 Hermes Agent 的部署。维护者从自己的私有库安装小暖，其他使用者创建属于自己的伙伴。DeepSeek Harness（DSH）是可选入口。

这条路径通过 Hermes 原生插件接入，安装到其插件目录并创建独立运行副本。无需修改 Hermes 核心源码；宿主缺少必要接口时先核对兼容性，不盲目覆盖代码。仅复制人格 Markdown 不能启用记忆工具、生命周期或跟进。

安装器支持 Linux／Ubuntu 的 systemd 模式和 macOS／Linux／Windows 的 portable 模式。portable 不创建计划任务，输出维护命令供管理员配置；下面的 systemctl 命令仅适用于 systemd。预构建服务器包、Windows 命令与运行边界见 [服务器安装包说明](server-installation.md)。

Hermes 安装入口默认按 [扩展清单](hermes-addons.md) 一次准备基础和邮箱账号两部分，无需安装完再逐个补 skill。根 `python3 install.py --hermes` 与 `python3 hermes-integration/install.py` 使用相同流程；`--addons none` 仅更新小暖。邮箱凭据与 OAuth 单独配置，不随源码或人格包迁移。

## 第一部分：从你的私有库安装小暖

### 1. 保留现有身份和数据

在准备运行 Hermes 的机器上取得自己的私有仓库，进入仓库根目录。继续使用现有 `config/persona.yaml`，不运行新人初始化。如果之前创建过 `config/persona.local.json`，它优先生效；先确认它属于当前伙伴。

已安装小暖时沿用原来的 `HERMES_HOME`，不要另建空 home 后误认为记忆丢失。安装器更新插件和运行代码，保留 `state/xiaonuan-soul/`、固定人格覆盖、模型配置、认证与 `SOUL.md`。仓库里的旧运行数据不会自动导入 Hermes。

可以把以下指令交给负责安装的 AI：

> 在这台 Linux／NAS／WSL2 主机上安装此私有仓库中的小暖。先检查 Hermes 是否存在，以及当前 HERMES_HOME 和插件接口；已有宿主则使用现有安装，不重复下载或改写核心源码。缺少 Hermes 时从官方安装入口安装，再由我完成模型认证，并核对扩展清单的固定版本要求。沿用我的现有人格和状态，构建并测试本项目，通过默认安装入口按 config/hermes-addons.json 一次准备所有基础和账号 skills，再启用 xiaonuan-soul，按当前宿主的实际运行方式重启并验证。邮箱账号由我分别授权，不创建未指定的监测任务。不要初始化新人格、清空记忆或向外部平台发送测试消息。

这段指令是实际部署时的操作授权。本手册的更新本身不会在当前机器安装宿主或启动服务。

### 2. 检查宿主；没有时先安装

在目标机器运行：

```bash
command -v hermes
hermes --version
hermes plugins --help
```

若 `hermes` 不在 PATH，先检查是否已安装但尚未载入 shell 环境；不能因为一个命令找不到就覆盖已有安装。只有确认没有宿主时，按 [Hermes 官方安装说明](https://github.com/NousResearch/hermes-agent#quick-install) 安装。Linux／WSL2 可在本仓库根目录下载并运行官方安装器：

```bash
mkdir -p .tmp/hermes-install
curl -fL --proto '=https' --tlsv1.2 https://hermes-agent.nousresearch.com/install.sh -o .tmp/hermes-install/install.sh &&
  bash .tmp/hermes-install/install.sh
```

下载失败时停止，不执行旧的安装文件。官方安装器会安装宿主及其运行依赖，具体修改与交互以它的提示为准。完成后按提示打开新终端或重新加载 shell 环境，再检查 `hermes --version`。

新宿主运行：

```bash
hermes setup
```

模型供应商、账号和 API 密钥在 Hermes 的配置流程中设置，不放进人格文件。已有宿主不必重做 setup。官方 setup 可能提供其他 Agent 的资料导入；是否导入需核对对象，不能把检测到的目录自动等同于需要迁移的数据。

### 3. 构建、验证并接入

从项目根目录开始，需要 Node.js 18+、npm 和 Python 3.9+；完整回归也使用 Python 的系统时区数据库。

```bash
cd mcp-server
npm ci
npm test
cd ..
python3 hermes-integration/install.py
hermes plugins enable xiaonuan-soul
hermes plugins list
```

`npm test` 必须通过后再安装。人格解析失败会在写入宿主前停止，不能跳过错误继续安装。

如果目标 home 或用户单元目录不是默认位置，使用明确的路径，并让 Hermes 命令与安装器使用同一 home：

```bash
export HERMES_HOME="/absolute/path/to/hermes-home"
python3 hermes-integration/install.py --home "$HERMES_HOME" --units "/absolute/path/to/systemd-user-units"
hermes plugins enable xiaonuan-soul
```

`--units` 应指向该目标用户实际使用的 systemd 单元目录；通常为 `~/.config/systemd/user`。不要在其他用户身份下运行部署命令。

### 4. 启用维护任务并验证

安装器只写入文件。下面才是启动动作：

```bash
systemctl --user daemon-reload
systemctl --user enable --now xiaonuan-soul-decay.timer xiaonuan-soul-reflection.timer
systemctl --user start xiaonuan-soul-decay.service xiaonuan-soul-reflection.service
systemctl --user status xiaonuan-soul-decay.timer xiaonuan-soul-reflection.timer
systemctl --user list-timers xiaonuan-soul-reflection.timer
```

已经以 `hermes-gateway.service` 运行的实例，再执行：

```bash
systemctl --user restart hermes-gateway.service
```

CLI 用户退出并重新打开 Hermes 即可加载插件；使用其他网关启动方式时按其实际进程管理方式重启，不假设所有安装都有同名 systemd 服务。NAS 常驻运行还需确认用户会话与服务管理配置，安装插件本身不保证后台永久在线。

在本地 Hermes 会话中检查：

1. 插件列表中出现并启用 `xiaonuan-soul`，模型工具列表包含 `xiaonuan_companion`。
2. 询问名字，确认使用自己的小暖身份；“别安慰我，帮我分析这个错误”应优先处理任务。
3. 使用合成事项验证“请记住”“更正”“忘掉”，以工具成功结果为准。不要把真实敏感资料作为安装测试。
4. 重开同一用户的会话，确认授权保存的合成事项仍存在；遗忘后不再由插件召回。
5. 中断一次回复后继续当前会话，确认记忆工具仍可用；被中断回合的原话不能继续授权新写入。

主动跟进还需要宿主允许 `plugins.entries.xiaonuan-soul.allow_gateway_injection: true`、工具集和持久路由。安装器不自动开放这项权限；只有准备启用主动联系时才配置，具体状态和限制见 [Hermes 运行机制](../hermes-integration/README.md)。`queued` 仅表示宿主接受，不代表终端用户收到。

启用自主生活还须按运行机制设置本插件的 `llm.allow_provider_override`、`llm.allow_model_override` 和对应白名单；仅通过 `life-admin.py check` 不代表宿主权限已经就绪。部署前可用 `python3 hermes-integration/host-check.py --source /absolute/path/to/hermes-agent` 核对实际宿主源码，报告会标明采用的新旧发送路径；缺少回合结束字段或调用接口时先适配，不跳过检查。源码检查不使用凭证，不代替真实模型和消息渠道验收。

远程私人记忆还要求宿主提供 `gateway.session_context.bound_session_key()` 和 `get_session_env()`，并绑定匹配的会话、平台、发送者及 `chat_type=dm`。安装后分别验证私聊记忆可用、同一用户在群聊中无法读取或修改私人记忆；旧宿主缺少这些接口时私人陪伴层会关闭，不应靠删除校验恢复。CLI 不依赖网关上下文。已有外部健康探针需改读 v2 的 `last_queued_at`，同时检查 `updated_at`，不能把入队当送达。

## 第二部分：其他使用者创建自己的伙伴

### 1. 使用程序模板，不复制维护者的生活

新使用者需要自己的名字、人格、使用者称呼和空白记忆，无需沿用“小暖”这个名字，也无需从零编写七份原始规则。

当前仓库是维护者的私有工作区，不能直接把整个目录或整个 Git 历史发给别人。对外提供代码前，应准备不含私人内容的分发源，核对 `config/persona.yaml`、原始规则中的个人资料、已跟踪数据、旧人格包和历史提交；仅增加 `.gitignore` 不会移除这些内容。单独服务器包已排除私人配置和运行数据，不代表整个仓库已经适合公开发行。

不要给新使用者复制维护者的 `data/`、`logs/`、`mcp-server/gateway_data/`、Hermes state／backups、模型凭证或现成私有人格包。新用户的记忆由自己的互动产生，导入其本人旧资料是独立操作。

### 2. 运行人格初始化向导

从其独立代码目录开始：

```bash
cd mcp-server
npm ci
npm run build
cd ..
node init-persona.mjs
```

向导从 `config/persona.example.json` 中性模板开始，不从维护者的私有 YAML 派生。依次引导：

| 项目 | 示例／含义 |
| --- | --- |
| 伙伴姓名、昵称 | “阿禾”，可自行命名 |
| 角色 | 日常陪伴、读书伙伴、事务助手等 |
| 性格关键词 | 温和、好奇、坦诚，最多 8 项 |
| 相处方式 | “先听我说，需要建议时再分析” |
| 使用者称呼 | 可以使用化名，不要求真实姓名 |
| IANA 时区 | 如 `Asia/Shanghai`、`Europe/London` |
| 保存前预览 | 核对后保存，取消则不写入 |

结果保存在 `config/persona.local.json`，文件权限为 0600，已加入 Git 忽略。该文件是完整人格配置，优先于 `config/persona.yaml`；损坏时明确报错，不静默回退到维护者的小暖。向导拒绝覆盖已有本地配置，中断或取消不会生成半份配置。

相处方式作为表达指导，由模型结合当前请求使用；不会改变权限、制造共同经历或替代长期记忆。OCEAN 参数采用模板初值，可在本地文件中进一步编辑；不根据几个性格关键词自动推导心理数值。时区保存为人格资料，当前 Hermes 维护任务仍固定北京时间，跟进使用其单独的时区参数，不能将向导选择解释为已经改动全部定时器。

### 3. 安装到其自己的 Hermes

人格初始化后，完成检查：

```bash
cd mcp-server
npm test
cd ..
```

再执行第一部分的宿主检测、缺少时安装、模型配置、插件接入与验证。安装器自动采用 `persona.local.json`，不会复制项目历史对话。首次部署应使用其本人的干净 Hermes home；已有另一个伙伴的 home 不能仅改名字后当作新伙伴，否则旧状态仍会保留。

如果只是更新同一个伙伴，保持原 home 和本地配置，重跑构建、测试、安装与重启流程；不要重新初始化。换人格与创建新身份不是同一操作。已有 `traits_ocean.json` 覆盖继续优先生效，需要改参数时先核对该文件，而不是以为重新安装会覆盖它。

模型认证沿用 Hermes 官方流程，初始化向导不接收密钥。默认安装不导入旧关系、日记、记忆或主动联系授权，也不会为新用户伪造“已经相处了很久”。

### 4. 第一次对话建立偏好

可以让新伙伴先介绍配置中的身份，然后询问当前希望怎样相处。长期记忆用明确请求保存，例如“以后我难过时先听我说”“请记住，我喜欢周末读书”。当前的保存、更正、遗忘和单次跟进能力见 [Hermes 运行机制](../hermes-integration/README.md)。

安装完成后检查自己的名字、角色与记忆隔离；不应出现维护者的姓名、昵称或共同经历。发现这类内容时先定位来源配置或旧 home，不用追加一句新提示掩盖数据混用。

## DSH 可选入口

当前 `dsh-xiaonuan 0.2.0` 提供两个入口：**Hermes 日常**经官方 API 使用 Hermes 执行、记忆和工具；**DSH 编程**使用 DSH 原生模型与工具。日常连接失败不会切换执行方；两种预设由用户选择，不自动判定请求类型。DSH 不运行第二套长期记忆或自主生活循环。

按 [DSH 插件手册](../dsh-plugin/README.md) 安装到 Desktop `0.2.2-rc.5`，并配置已启用的 Hermes API。Hermes Soul `1.4.0` 的管理员身份绑定可以共享同一人的小暖私人状态，不能合并原聊天日志；绑定只适用于本人独占的 Hermes profile 与 API 密钥。旧 DSH 会话记忆保留，不自动迁移。构建采用当前 AI 人格，预设 ID 为 `xiaonuan`／`xiaonuan-coding`。DSH 构建需要 Node.js `>=24.9.0`，不能套用 Hermes 模块的 Node 18 要求。

## 配置优先级与安装后的修改

1. 开发／安装时优先读取 `config/persona.local.json`；不存在时使用 `config/persona.yaml`。
2. Hermes 安装时生成私有 `config/persona.json` 快照，运行时使用快照；修改源配置后重新安装并重启才生效。AI 系统提示不注入 `master` 档案。
3. 人格包生成器同样读取本地配置；DSH 构建仅打包 AI 配置。人格包可能包含使用者称呼，不能当作无个人信息的公共模板。
4. 权限、工具路由、费用预算和宿主密钥属于运行配置，不通过修改人格绕过。

维护者的 YAML、其他人的本地 JSON、Hermes 运行快照分别对应已有配置、个性化来源和安装产物，不应长期手工同时维护三份。

官方安装入口于 2026-11-09 核对 [Hermes README](https://github.com/NousResearch/hermes-agent/blob/main/README.md)。小暖接入接口版本与测试边界见 [运行机制](../hermes-integration/README.md)；官方宿主“可安装”不等于任意未来版本都已通过小暖兼容性验证。
