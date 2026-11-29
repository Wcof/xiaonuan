# Hermes 扩展清单与初始化

Hermes 已内置浏览器、联网搜索、终端、skills 和定时任务入口。小暖继续作为人格与私人记忆插件；日常能力通过宿主原生工具和按需加载的 skills 扩展。项目安装默认一次执行基础、账号两部分，清单唯一来源为 `config/hermes-addons.json`；`hermes-integration/addons.py` 也保留分阶段安装入口。

调研与服务器核验日期：2026-11-29。清单固定于已核验的 Hermes `0.23.0` 提交 `2bd378ed1b8d6bf2192cb26e0a55ff3091e6bd19`，不是“任意最新版都兼容”的承诺。宿主升级后应重新审核清单与安装接口，安装器遇到其他提交会停止；不要直接修改版本门槛绕过检查。

## 选择结果

| 能力 | 采用方式 | 当前安装结果 |
| --- | --- | --- |
| 浏览网页、执行网页操作 | Hermes 原生 `browser_exec`，官方 PM 管理 Chromium | 复用宿主浏览器，隔离页面读取验证通过 |
| 联网搜索、网页提取 | 原生 `web_search`、`web_extract` | 搜索实测通过；不再叠加重复 browser MCP |
| PDF、Word、Excel、PowerPoint | `pdf`、`microsoft-office`，官方 PM 的独立 documents 环境 | 四类文件创建与回读通过；未安装 LibreOffice 渲染服务 |
| 调研引用与受阻页面处理 | `grounded-citations`、`blocked-page-recovery` | 已安装操作 skill；不代表可以绕过网站访问限制 |
| 文档／会议转行动项 | `document-to-action-items`、`meeting-action-items` | 已安装；生成清单不等于已向他人发送或写入日历 |
| 周回顾 | `weekly-review-planning` | 已安装；没有新增自动执行计划 |
| RSS 信息订阅 | `official/research/rss-feeds` | 已安装，实际 RSS 拉取验证通过 |
| QQ、163、其他 IMAP、Gmail、Outlook／Microsoft 365 | Himalaya `3.0.0`、Ortie `3.1.0` 与本项目 `xiaonuan-mail` | 客户端及六种账号配置样例已验证；真实账号待分别授权 |
| Google 日历、Drive、Docs、Sheets | 官方 `google-workspace` skill | 已安装说明与脚本；额外依赖、服务选择和 OAuth 按需完成 |
| Hermes 使用与配置 | `hermes-agent` | 纳入重建清单，不依赖宿主恰好已经预装 |
| 写作润色、地图与论文检索 | `humanizer`、`maps`、`arxiv` | 原服务器已有，纳入重建清单 |
| 架构表达、定位问题与代码质量 | `architecture-diagram`、`systematic-debugging`、`requesting-code-review`、`test-driven-development`、`spike` | 原服务器已有；不安装专业 CLI 或修改编程执行路由 |
| 决策前收集缺失信息 | `official/productivity/decision-questionnaire` | 生成交给相关人员填写的问卷，不自动发送 |
| 收件箱分级与回复草稿 | `email-inbox-triage` | 工作流使用 `xiaonuan-mail` 或已授权的 Google Workspace 连接器；不使用旧版 Himalaya 命令 |
| 价格、库存与公司动态监测 | `product-price-monitor`、`competitor-news-monitor` | 安装操作说明；用户指定对象、频率和目的地后才建立任务 |

完整清单为 23 个 skills：基础部分 20 个，账号部分 3 个（含本项目 `xiaonuan-mail`）。第二轮新增 4 项，同时将服务器原有 9 项纳入可重建清单。这里的“基础”是小暖项目的推荐组合，不表示每个 Hermes 使用者都必须安装。Skill 是按需加载的操作说明与脚本，不能单凭出现在列表中就认定外部服务已连接。

查阅官方插件目录和社区精选列表后，以下能力保留为按需候选，不加入默认初始化：

| 候选 | 适用条件与决定 |
| --- | --- |
| 官方 Home Assistant、Spotify | 需要相应设备或账号时安装；当前日常对话没有这项依赖 |
| 官方 Snyk | 有代码安全扫描需求且准备配置账号时再接入 |
| 官方 Memory Wiki | 需要浏览宿主历史时可评估；它不替代小暖私人记忆 |
| 官方 Langfuse | 需要模型调用观测并明确日志保存范围时再接入 |
| 社区记忆服务、自动优化和清理工具 | 不作为默认依赖；避免未经设计就增加第二套记忆写入或修改现有人格／数据 |

社区列表用于发现候选，列表里的成熟度标签不是本项目的验收结论。没有按热度批量安装全部插件。

## 一次安装：手动或交给 AI

源码完成构建后，在目标服务器的项目根目录运行：

```bash
python3 install.py --hermes
```

等价底层入口是 `python3 hermes-integration/install.py`。默认先校验全部扩展所需的宿主版本与来源，再安装小暖插件和全部 skills／依赖；不自动登录邮箱、启用插件或重启服务。跨平台服务参数沿用 `--service-mode portable`／`systemd`，显式 home 使用 `--home /absolute/hermes/home`；源码位置用 `--hermes-source` 指定，CLI 位置在底层入口使用 `--hermes` 指定。

`node init-persona.mjs` 只创建独立人格，完成后会打印上述接入指引；在目标服务器接入时自动安装清单。已有自己的人格时不必重新运行人格初始化。根目录交互式 `python3 install.py` 选择 `3` 也执行同一安装链。

给 AI 的初始化指令：

> 在我指定的服务器检查现有 Hermes home、源码和 CLI，按本项目的安装手册构建并验证小暖，再运行 Hermes 安装入口；默认按 config/hermes-addons.json 一次安装基础和账号能力。保留已有身份、模型和私人数据，不重新初始化现有人格。宿主版本不兼容或某一步失败时停止并报告，不能跳过校验后声称全部完成。邮箱和第三方账号由我分别授权，监测任务等我指定对象后再创建；不在开发电脑安装这些服务。

仅更新小暖插件、不处理扩展时，显式使用 `python3 hermes-integration/install.py --addons none`。若只想补齐扩展而不更新插件，使用下述 `addons.py --part all` 或分阶段命令。

## 执行前提

- 只在准备运行 Hermes 的目标机器执行，以 Hermes 的同一用户身份运行。
- 已有可用的 Hermes home、源码 checkout、CLI，以及 Python 3.9+ 和 Git。
- 下述命令从本项目源码根目录或 `xiaonuan-server-1.5.3` 解压根目录执行。`1.5.3` ZIP 包含完整扩展清单、安装器及邮箱 skill；旧 `1.5.2` ZIP 不含这些文件。
- 默认 Unix home 为 `$HOME/.hermes`；如果 Hermes 的实际源码或 CLI 不在示例位置，替换 `--source`、`--hermes`。安装器显式使用 `--home`，不会按当前目录猜测数据位置。
- 两部分都可以单独执行，`--part all` 一次执行两部分（也是 `addons.py` 的默认值）；去掉 `--apply` 只检查前提并打印计划，不写入宿主。该预览开关只适用于 `addons.py`。

## 第一部分：基础能力

Linux／Ubuntu／macOS，在项目根目录运行：

```bash
export HERMES_HOME="${HERMES_HOME:-$HOME/.hermes}"
HERMES_BIN="$(command -v hermes || printf '%s' "$HOME/.local/bin/hermes")"
python3 hermes-integration/addons.py --part base \
  --home "$HERMES_HOME" --source "$HERMES_HOME/hermes-agent" \
  --hermes "$HERMES_BIN" --apply
```

安装器调用宿主原生 `hermes skills install`，不使用 `--force`；通过 `hermes pm environment documents --extra documents --extra documents-pdf` 准备独立文档依赖，再通过 `hermes pm install chromium` 确保浏览器包存在。不会修改模型、搜索供应商或浏览器配置；已有配置仍需指向可用浏览器。

## 第二部分：邮箱与账号能力

沿用第一部分的路径变量：

```bash
python3 hermes-integration/addons.py --part accounts \
  --home "$HERMES_HOME" --source "$HERMES_HOME/hermes-agent" \
  --hermes "$HERMES_BIN" --apply
```

这部分安装 `google-workspace`、`email-inbox-triage`、`xiaonuan-mail` 以及独立版本目录中的 Himalaya 和 Ortie。二进制按 `config/hermes-addons.json` 的 SHA-256 校验，不安装全局包、不修改 shell PATH。下载归档中的其他路径和链接不被解包。

| 内容 | 目标位置，相对于 Hermes home |
| --- | --- |
| 邮箱 skill、账号样例和连接说明 | `skills/email/xiaonuan-mail/` |
| 邮箱客户端 | `tools/xiaonuan-addons/himalaya-3.0.0/bin/himalaya` |
| OAuth 客户端 | `tools/xiaonuan-addons/ortie-3.1.0/bin/ortie` |
| 管理员后续创建的邮箱配置 | `addons/xiaonuan/accounts.toml` |
| 管理员后续创建的 OAuth 配置 | `addons/xiaonuan/oauth.toml` |

安装器不创建后两份真实账号配置。Himalaya `3.0.0` 在 2026-11-26 发布，Ortie `3.1.0` 在 2026-11-28 发布；本项目固定这些经过核验的版本，不运行浮动升级。Himalaya 3 使用 `--json`、`mailbox`、`envelope search`，与宿主旧 `himalaya` skill 的 v1 命令和配置不兼容，所以本清单不安装旧 skill。

Windows 使用 PowerShell，显式指定实际 home、源码和 CLI；CLI 由 `Get-Command hermes` 找到：

```powershell
$hermesHome = if ($env:HERMES_HOME) { $env:HERMES_HOME } else { Join-Path $env:LOCALAPPDATA "hermes" }
$hermesCli = (Get-Command hermes -ErrorAction Stop).Source
python hermes-integration/addons.py --part base --home $hermesHome --source (Join-Path $hermesHome "hermes-agent") --hermes $hermesCli --apply
python hermes-integration/addons.py --part accounts --home $hermesHome --source (Join-Path $hermesHome "hermes-agent") --hermes $hermesCli --apply
```

邮箱二进制清单覆盖 Linux／macOS 的 x64、ARM64 和 Windows x64，Windows 文件名带 `.exe`。原生 Windows ARM64 未纳入清单，会明确拒绝。安装器的平台映射测试通过不等于上述每个平台实机验收；本次实际安装验证为 Ubuntu x64。

## 所有邮箱类型如何接入

“所有的”落实为支持多种供应商和多个独立账号，不代表一个授权可以连接全部邮箱，也不代表获得全部读写权限。

1. QQ／163／其他 IMAP：由账号所有者开启服务商的 IMAP／SMTP，并将客户端授权码放入部署者的安全存储；账号配置通过 secret command 读取。
2. Gmail：账号允许时使用应用密码接 IMAP，或注册自己的 Desktop OAuth client，通过 Ortie 管理刷新，再接 Gmail API。
3. Outlook／Microsoft 365：使用 Microsoft Graph OAuth；设备码登录取决于应用注册及租户政策。企业账号可能需要管理员同意。
4. Google 日历／网盘等：按 `google-workspace` 选择服务再授权，不因安装邮箱就默认授予全 Workspace 权限。该 skill 与 Ortie 邮箱连接是独立的授权入口。

完整步骤与样例见 [账号连接说明](../hermes-integration/skills/xiaonuan-mail/references/accounts.md)。样例中的 `exit 78` 故意拒绝取凭据，必须替换成真实安全存储命令；不要在聊天里粘贴邮箱密码、授权码或 token。OAuth 样例仅请求读邮件权限，发送需要另行授权。

授权后按账号执行 `account check`、`mailbox list` 与少量 `envelope list`。`account list` 仅证明配置可解析，不能代替真实连接验证。阅读默认不加 `--seen`；发送默认先生成草稿。遇到已发送但保存副本失败或结果未知时核对回执，不自动重发。

## 重复安装与恢复

- 每次执行先备份现有 skills 到 `<Hermes home>/backups/addons-<part>-<UTC>/skills/`，最终写入同目录 `receipt.json`。备份可能含用户自建资料，按私有数据管理。
- 同一 home 使用独占安装锁；相同二进制与本项目 skill 文件保持原样，内容冲突时停止，不能用强制覆盖绕过。官方 skill 沿用宿主的“已安装则保留”行为。
- 安装失败时保留已完成步骤并写失败回执；不是全局事务回滚。先看回执修复失败原因，再重跑对应部分。已存在但被修改的 skill 不会自动还原。
- 进程被强制杀死可能留下 `.xiaonuan-addons.lock`；确认记录的进程已退出后，由管理员处理该锁。不要删除仍在执行的锁文件。
- 需要回退时，依据回执和安装前备份逐项恢复；仅移除本次新增项，不能用整目录覆盖其他更新。客户端位于独立版本目录，不必改动系统包。
- 安装器不自动清理旧备份或账号数据，不重启 gateway。现有聊天可发送 `/new` 刷新本轮能力上下文；小暖的持久记忆仍保留。

## 本次验证范围

已确认：两部分真实安装和重复执行成功，扩展清单补齐后共 23 个 skills 启用；邮箱二进制重复执行报告 `present`；浏览器真实打开页面、原生联网搜索、RSS 拉取、四类文档创建及回读通过。邮箱使用合成 Maildir 邮件验证列举、搜索、阅读，阅读后仍未读；六种账号样例与两种 OAuth 样例均可被实际客户端解析。既有模型配置、环境文件、SOUL 与私人状态的哈希保持一致，网关与微信连接正常。

未验证：真实邮箱登录、邮件收发、Google Workspace OAuth、Office 页面渲染、监测任务实际周期执行，以及 macOS／Windows 实机安装。没有创建价格／公司监测任务或发送邮件、微信测试消息。新增操作型 skills 已核对内容和实际安装路径，不把“已安装”当作真实模型已完成所有业务场景。桌面／专业编程 CLI 的已有联调限制见项目 `ROADMAP.md`。

## 调研来源

官方文档、固定宿主源码与发行说明用于核对接口；社区清单只用于发现候选。本次网页检索工具未返回可用结果，以下内容通过 HTTPS 直接读取官方页面、GitHub 文件与发行 API 核对，不据此声称覆盖整个市场或形成热度排名。

- [Hermes 官方浏览器说明](https://hermes-agent.nousresearch.com/docs/user-guide/features/browser/)
- [固定宿主源码与 skills](https://github.com/NousResearch/hermes-agent/tree/2bd378ed1b8d6bf2192cb26e0a55ff3091e6bd19)
- [收件箱分级工作流](https://github.com/NousResearch/hermes-agent/blob/2bd378ed1b8d6bf2192cb26e0a55ff3091e6bd19/skills/email/email-inbox-triage/SKILL.md)
- [决策问卷](https://github.com/NousResearch/hermes-agent/blob/2bd378ed1b8d6bf2192cb26e0a55ff3091e6bd19/optional-skills/productivity/decision-questionnaire/SKILL.md)
- [价格监测](https://github.com/NousResearch/hermes-agent/blob/2bd378ed1b8d6bf2192cb26e0a55ff3091e6bd19/skills/productivity/product-price-monitor/SKILL.md)
- [公司动态监测](https://github.com/NousResearch/hermes-agent/blob/2bd378ed1b8d6bf2192cb26e0a55ff3091e6bd19/skills/research/competitor-news-monitor/SKILL.md)
- [Hermes 官方插件集合](https://github.com/NousResearch/hermes-official-plugins)
- [Himalaya 3.0.0 发行说明](https://github.com/pimalaya/himalaya/releases/tag/v3.0.0)
- [Himalaya 3 迁移说明](https://github.com/pimalaya/himalaya/blob/v3.0.0/MIGRATION.md)
- [Himalaya 3 配置](https://github.com/pimalaya/himalaya/blob/v3.0.0/config.sample.toml)
- [Ortie 3.1.0](https://github.com/pimalaya/ortie/tree/v3.1.0)
- [社区英文精选列表](https://github.com/0xNyk/awesome-hermes-agent)
- [社区中文精选列表](https://github.com/jefferyjob/awesome-hermes-agent-zh)
