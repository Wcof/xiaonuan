# 小暖 · Hermes 渠道与 DSH 编程插件

`dsh-xiaonuan 0.2.0` 为 DeepSeek Harness Desktop 增加原生预设、连接设置、任务面板和只读生活台。**Hermes 是主运行时，DSH 是可选的 Vibe Coding 渠道。** Hermes Soul `1.5.0` 还可通过原生终端调用同机专业 CLI；Desktop 编程预设则直接使用 DSH。

| 预设 | 执行方 | 作用 |
| --- | --- | --- |
| 小暖 · Hermes 日常（`xiaonuan`） | Hermes | 日常对话、能力调用、小暖私人记忆和既有自主生活 |
| 小暖 · DSH 编程（`xiaonuan-coding`） | DSH | 使用 DSH 配置的模型、编程工具与审批流程 |

用户在新会话中选择预设；插件不按关键词自动切换执行方。日常连接失败会报错，不交给 DSH 模型执行。两个预设采用同一 AI 人格配置，长期记忆与自主活动由 Hermes 持有。这里指 DeepSeek Harness Desktop，不代表其他同名 DeepSeek 桌面客户端。

## 版本与构建

精确适配 DSH `0.2.2-rc.5`，构建需要 Node.js `>=24.9.0`。所有 DSH peers 固定该发行版；Cordis 使用官方 `~4.1.0`。升级宿主时需重新做接口适配，不能只放宽版本声明。

从项目根目录执行：

```bash
cd mcp-server
npm ci
npm test
cd ../dsh-plugin
npm ci
npm run build
npm test
mkdir -p ../dist
npm pack --pack-destination ../dist
```

产物为 `dist/dsh-xiaonuan-0.2.0.tgz`。构建复用 `mcp-server/` 的 esbuild、TypeScript 情绪／需求算法和人格校验器，不另建算法或引入通用网络 SDK。运行仅依赖 Node 标准库和宿主官方服务。凭据使用官方 credentials peer，因为普通 JSON 文件不适合存储 API 密钥；鉴权连接测试使用同版本官方 connection 包。

人格来源依次为 `config/persona.local.json`、私有默认 `config/persona.yaml`。包仅包含 AI 人格，不含 `master` 档案、原始规则、密钥或运行数据。预设显示名使用伙伴昵称。需要不同人格时先在源码项目运行 `node init-persona.mjs`，再重新构建此包；详细步骤位于根项目 `docs/installation.md`。

## 安装到目标 Desktop

先在目标机器打开过一次 DeepSeek Harness，让应用初始化 Desktop profile，然后完全退出，再用该应用自带的 CLI 执行。macOS 默认应用目录的命令如下，安装包路径替换为该机器实际绝对路径：

```bash
"/Applications/DeepSeek Harness.app/Contents/Resources/runtime/cli/bin/dsh" plugin --profile desktop add /absolute/path/dsh-xiaonuan-0.2.0.tgz
```

重新打开 Desktop，在新建会话时选择“小暖 · Hermes 日常”或“小暖 · DSH 编程”。安装不会自动切换已有会话。其他机器需替换应用与安装包绝对路径；不要用 npm 版 CLI 管理 Desktop profile。安装需要插件管理器能够获取匹配的包依赖。

Web 也可以使用匹配版本的 CLI：`dsh plugin --profile web add <安装包绝对路径>`，然后启动 `dsh web`。两个 profile 的安装彼此独立。

从 `0.1.0` 升级后，请新建会话使用新预设；旧会话可能保留原预设修订。旧 `$DSH_HOME/xiaonuan/<散列>.json` 会话记忆保留，但新版本不读写、不自动迁移或合并。

## 配置 Hermes

### 1. Hermes 端

先按服务器 ZIP 内的 `INSTALL.md` 或源码项目 `docs/installation.md` 安装／更新小暖 Hermes Soul（当前 `1.5.0`，身份绑定最低 `1.4.0`），启用插件并重启对应 Hermes gateway。插件安装器不会替你配置 API 密钥、模型或启动服务。

Hermes gateway 必须启用官方 API server，并配置鉴权。例如，由部署者在 Hermes 自己的配置中设置：

```dotenv
API_SERVER_ENABLED=true
API_SERVER_KEY=<你自己生成的强随机密钥>
```

默认 API 地址是 `http://127.0.0.1:8642`。远端 Hermes 使用正确配置的 HTTPS 地址；不要为了连接把无鉴权服务公开到网络。插件检查 `/v1/capabilities` 中的鉴权、任务提交、状态与停止能力；旧宿主缺少能力会明确拒绝。Hermes 使用其自身已配置的模型和工具，无需在 DSH 中重复填写 Hermes 的模型密钥。

接口依据固定官方 [Hermes API 文档](https://github.com/NousResearch/hermes-agent/blob/bcda26ea60cd839f4f149e0d82b85ac669ec0da5/website/docs/user-guide/features/api-server.md)。不同 Hermes 版本是否启用了 gateway API，需要在目标部署核对。

### 2. Desktop 连接设置

打开 Desktop 设置中的“小暖 · Hermes”，或会话输入区的“打开小暖面板”。填写后点击“保存配置”，再点击“检查已保存的连接”：

| 配置 | 含义 |
| --- | --- |
| Hermes API 地址 | 本机回环 HTTP 或远端 HTTPS；不加 `/v1`，不含凭据或查询参数；支持 `/p/<profile>` |
| 本人渠道标识 | 默认 `desktop-owner`，同一使用者保持稳定；仅用于会话／记忆作用域，不是认证或身份绑定 |
| 等待上限 | 30 至 1800 秒，默认 300 秒；超时后请求停止已知任务，再在任务面板核对 |
| API 密钥 | Hermes 的 API key，经 DSH credentials 保存；留空保持原值，页面不回显已存密钥 |
| Hermes 本机生活档案目录 | 可选，指向 `HERMES_HOME/state/xiaonuan-soul` 的绝对路径 |
| 生活档案标识 | 与 `life.json` 的 `world_id` 一致，默认 `companion` |

连接检查通过表示 API 可达且接口匹配，不等于小暖已启用或身份绑定正确。配置成功后先发送一个普通日常请求，核对 Hermes 端运行状态；编程会话按 DSH 正常方式选择模型和工作目录。

### 3. 与原 Hermes 小暖共享私人记忆

默认 API 入口与 CLI 身份隔离。仅在**本人独占的 Hermes profile 与 API 密钥**下，由管理员显式绑定已有小暖身份。下面示例绑定本机 CLI 的 `cli:local-owner`，命令须在 Hermes 所在机器、本项目根目录执行：

```bash
python3 hermes-integration/identity-admin.py --home /绝对路径/hermes-home --owner-platform cli --owner-id local-owner
```

远程渠道的 platform／sender ID 必须以原宿主记录为准，不能凭昵称推断。文件独占创建，已有绑定不会被覆盖；配置损坏时报错，不回退到其他人。绑定位于 `state/xiaonuan-soul/identity-bindings.json`，只映射身份，不复制、迁移或清空状态。

**绑定覆盖此 profile 所有经认证的 `api_server/api` 私聊。** Hermes API 的该身份不是逐个密钥使用者的独立身份证明，因此不能把共享 API profile 的多个使用者绑定为本人。插件仍核对真实会话上下文、私聊与发送者；模型不能指定 owner。共享的是小暖私人状态，API 和 CLI 的原聊天记录仍是各自独立的会话。解除绑定需管理员处理该文件并结束正在使用旧身份的回合；不清除既有宿主历史。

## 调用流程与交互边界

```mermaid
flowchart LR
  D[Desktop 日常预设] --> A[本轮真实用户文本]
  A --> R[Hermes Runs API]
  R --> H[Hermes Agent 与工具]
  H --> S[小暖人格与私人状态]
  H --> CLI[同机专业编程 CLI]
  H --> O[最终回复与任务状态]
  O --> D
  C[Desktop 编程预设] --> T[DSH 模型与编程工具]
  P[设置与任务面板] --> Q[DSH 鉴权 RPC]
  Q --> R
```

日常预设经 scoped `agent/pre-step` 校验当前输入，再由 `LlmAdapter` 调用 Hermes。仅发送本轮真实用户文本，不将 DSH 的系统提示、旧聊天记录或注入消息重放成新授权。相同 DSH 会话对应稳定 Hermes API 会话；独立新会话保持独立 transcript。当前支持文本输入与最终完整回复，不转发附件、token 级流或 Hermes 工具过程到 DSH 工具链。

编程预设复用 AI 人格和共享需求判断，保留 DSH 工具。它没有小暖私人记忆写入器，也不假装已读取 Hermes 档案。两种预设之间不自动共享聊天历史。

客户端通过官方 `connection.rpc.call('/xiaonuan', ...)` 与 Host 通信。Host 使用 `connection.rpc.handle`，由宿主校验登录态和来源，再限制 owner。Desktop 的 `dsh-app:` 请求由应用自己的转发机制承载；插件不修改 Desktop 文件、不绕过鉴权、不暴露管理工具给模型。

任务创建携带稳定幂等键，提交前先落回执。重复处理同一用户消息只查询已知 run；提交结果不明时不盲目重新发送。任务面板显示最近 100 条回执，每页 20 条，可查看状态和最终回复。运行原文不写入桥接回执。

- “请求停止”只是停止请求；以 Hermes 查询得到的终态为准。取消、超时和插件卸载会对已知任务尝试有界停止，不能把 HTTP 断开当成远端已停止。
- 允许与拒绝必须匹配当前 prompt ID 和执行代次，过期批准被拒绝。涉及编辑差异或无法完整展示的批准，必须在 Hermes 原生入口查看，面板不会提供可用的通用“允许”按钮。
- 澄清答案经对应任务接口提交，不创建另一个模型回合。
- 未知提交可能已经执行。先在 Hermes 核对，再勾选“我已在 Hermes 核对执行结果”并确认，仅解除本地配置阻塞；不会重发任务，也不表示远端已停止。
- 运行中和未决任务阻止更换 endpoint、渠道或密钥。先检查任务状态，不能通过切换配置掩盖未决执行。

生活台只读查询管理员指定的本机档案，支持分页、搜索和来源查找。没有配置、文件损坏、档案身份不符或数据陈旧时明确提示；远端 Hermes 私有档案不会自动同步到 Desktop。自主生活仍仅由 Hermes 调度。

## 数据、停用与验证入口

普通连接配置和有界任务回执位于 `$DSH_HOME/xiaonuan/bridge/`；默认 DSH home 由宿主决定。配置／回执文件权限 0600、目录 0700，采用排他锁与原子替换；损坏不会静默重置。原始请求、回复和密钥不进入该回执文件，诊断也不写对话原文。DSH credentials 的实际存储与保护方式由宿主负责，不另写密钥副本。

进程崩溃可能留下 `settings.json.lock` 或 `receipts.json.lock`，此时返回 `STATE_BUSY`，不猜测进程是否死亡并抢锁。管理员先完全停止所有共用该 DSH_HOME 的宿主，备份 bridge 目录，再只移走对应 `.lock` 后重启；保留 JSON 回执并核对远端未决任务，不能以删除回执来恢复。Windows 文件保密性依赖用户目录 ACL，POSIX 权限数字不代表 Windows ACL 已配置。

日常文本会进入 Hermes 历史与其模型，最终回复也会进入 DSH 聊天历史；编程文本进入 DSH 模型和历史。Hermes companion 与生活档案是私有原文数据。遗忘小暖记忆不清除两端历史、备份或已发出的模型上下文。

退出 Desktop 后可用同一自带 CLI 执行 `plugin --profile desktop remove dsh-xiaonuan` 停用；或者在宿主插件页面关闭。关闭旧会话并重启宿主后核对。移除插件保留状态与凭据，不删除远端任务；先在任务面板核对在途工作。

`npm test` 覆盖真实发布版 Cordis／AgentLoop 路由、HTTP 调用、Connection 鉴权、身份边界、未知提交、取消、审批、并发、损坏、人格打包和生命周期。全部使用隔离数据和本地脚本模型，测试目录为项目 `.tmp/soul-regression/`。实际执行记录与真实部署的验收范围见源码项目 `ROADMAP.md`。
