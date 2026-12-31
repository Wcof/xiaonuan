# ROADMAP.md

## 当前状态

**2026-12-31 本地源码**　小暖核心（`xiaonuan_core/`）与前台适配层（`xiaonuan_adapters/`）独立于执行工具；项目不内置模型客户端或计费账本，模型、配额与账单由 Hermes、Alma、Codex、Claude、DSH 等宿主各自管理。当前生产主运行时为 Hermes Soul `1.6.1`，承载日常对话、能力调用、授权私人记忆（四区投影、日／ISO 周／自然月／自然年语义管线、Topic 生命周期）与受限自主生活；同机专业编程经 `xiaonuan_coding` 准备 Codex／Claude／DSH／Kimi 原生终端参数并由 Hermes 托管进程与审批。`dsh-xiaonuan 0.2.0` 适配 Desktop `0.2.2-rc.5`，提供 Hermes 日常与 DSH 编程双预设及本机只读生活台。已有单人档案可按 [档案接管与切换](docs/portable-profile.md) 和 [前台适配器 v1](docs/runtime-adapters.md) 显式切换前台。

历史线上记录：NAS 已部署 Soul `1.6.1` 并将 Hermes 更新至 `v0.23.6+4720.gbd47a86`（`bd47a86dd373`），网关、单后台线程、心跳与维护 timers 正常，保留原有身份、3 条授权记忆、OCEAN 覆盖与 23 个已启用 skills（扩展范围见 [扩展安装手册](docs/hermes-addons.md)）；微信旧凭据会话超时待本人重登，上游模型限流（429）触发的未决调用暂停机制已按设计保留。

## 最近完成

- **2026-12-31 小暖中间层生产落地（核心唯一真源 + 外部宿主可丢弃）**：
  - 在 `xiaonuan_core/portable.py` 建立单人档案便携中性文档层（`XIAONUAN_HOME/portable/`：`SOUL.md`、`MEMORY.md`、`day_memory/YYYY-MM-DD.md`、`manifest.json`、`history/` 防误覆快照与秒级 `rollback`、防空覆盖护栏、手改自动识别 `core-manual` 及全量不可变备份 `profile export`），与核心周／月／年进阶提炼 `companion.archive` 物理隔离；
  - 在 `xiaonuan_adapters/` 扩展统一四动作中间层契约（`inject` / `pull` / `push` / `detach` / `status`），注册原生主伙伴适配器 `alma-bot`（保留原 `alma` 终端兼容入口与 `hermes` 生产主运行时稳定），活跃钩子未 `detach` 时阻断误 `switch`，终端适配器自动读取 `portable/` 延续外显与记忆；
  - 升级 `alma_integration/`：情绪状态并入 `XIAONUAN_HOME`，宿主绑定落 `~/.xiaonuan/adapters/alma-bot.json`（完全可丢弃）；新增纯 POSIX 稳定钩子启动器 `~/.xiaonuan/bin/alma-hook-runner.sh`（零额外子进程开销、摆脱 nvm/路径硬编码）；适配层裁剪 OCEAN 参数不注入外部提示；钩子内全覆盖 `proposal`（过滤未编辑提案占位符、超时回退核心已收副本）与 `attached` 的低开销自动 `pull` 并记录非原文 `hook_health`；根治 `propose` 失败卡死并新增 `reset-proposal` 与幂等 `detach`；提供 `alma_integration.migrate` 无损迁移 `~/.xiaonuan/alma-bots/` 旧状态并归档不可变 `.bak`（避免 `detach` 后重触发迁移锁死）；新增中间层代码净增行数精简 `59%`（`+2,191` → `+899` 行）。

- **2026-12-31 Alma 对话创建兼容宿主三要素**：提议创建在首次 `connect` 核验提案并锁定 Bot ID 与私聊线程后，允许用户在 Alma 客户端直接微调职责、`SOUL.md`、记忆和显示名；未填写原生 `SOUL.md` 时以初始化人格兜底，保存自定义 `SOUL.md` 后钩子自动让出静态人格，仅注入动态 PAD 情绪与语气建议。

- **2026-12-31 15:26 Alma 手动 Bot 接入**：支持本人在已有 Bot 私聊中 attach，核对 Bot ID 和私聊元数据，仅追加情绪建议，保留原生职责、SOUL 和记忆。使用见 README。

- **2026-12-31 14:39 Alma 原生 Bot 初始化**：聊天内改用提议、本人确认、私聊绑定。chat.system.transform 按线程和 Bot 身份过滤，回复前注入人格和动态 PAD，无需模型运行演算命令。保留独立终端和旧接口。


- **2026-12-31 全仓精简、兼容性恢复与代码保真修复（缩减超 50% 行数）**：在不改变任何运行时契约、公开接口、安全边界及 7 份只读源规则（`src/`）的前提下，清理过时历史计划草稿、单次回归台账、根目录重复 `SKILL.md`、未引用的 `start-mcp.sh`/`gateway.yaml`/`mcp-server/README.md`、废弃 `life-client-entry.js` 及未使用开发依赖（`ts-node`/`tsup`），去重收紧核心与测试；同时修复安慰模式下语气模板与响应改写器对 `$&`/`$$` 等替换特殊模式展开及行首代码块围栏粘连的代码保真缺陷，恢复 `empathic_gateway/index.js`（40 项运行时导出）及各子目录 `index.js` 旧导入路径兼容，并恢复 `npm run dev` 编译后直接启动 stdio MCP 服务。Git 跟踪文本由 `679a66b` 的 221 文件 / `30,326` 行降至 187 文件 / `14,999` 行（净减 `15,327` 行，缩减 `50.54%`）。
- **2026-12-30 核心解耦与去模型／去计费（四轮）**：提取 `xiaonuan_core/` 与 `xiaonuan_adapters/` v1，统一档案锁、原子提交、前台切换（Hermes／Alma／Codex／Claude／外部 JSON 转接）与独立后台 `worker`；移除内置模型参数、直连客户端与费用账本，改用 `memory-progress.json`、`review-call` 和 `review-run` 跟踪未决调用，由 `legacy.py` 无损兼容旧配置与暂停状态。
- **2026-12-09 人格分层设计**：新增 [ADR-0001 人格分层与受控成长](docs/adr-0001-persona-layers.md) 与可选 L1 结构化人设字段校验及 `eval/persona/` 离线评测流程。
- **2026-11-29 至 2026-12-08 Soul 1.5.1～1.6.1 演进与部署**：完成统一人格快照与新人初始化、MCP 7/4/12 时间层与 Topic 闭环、Hermes 23 项扩展与多账号邮箱安装器、四层语义总结与独立复核、跨进程调用间隔、私有快照导出及 NAS 主线升级。

## 最近验证

- **2026-12-31 小暖中间层生产全量隔离验证**：隔离运行 `npm ci && npm test`（覆盖新增 `tests/portable_check.py`、扩展 `tests/adapter_check.py` 与 `tests/alma_bot_check.py` 14 项测试、原有 `core_check.py`/`handover_check.py` 及 19 组 MCP/Hermes 集成回归），实测新建→绑定→多轮→SOUL/MEMORY/day_memory 自动与显式 `pull`→`detach`→彻底删除模拟 Alma 数据→切换 `codex` 与新模拟 Alma Bot `push --confirm`→防空覆盖与快照回滚→全量不可变导出→`propose` 恢复→稳定启动器→非原文 `hook_health`→老状态无损迁移全部通过，`git diff --check` 无异常。

- **2026-12-31 三要素兼容隔离验证**：隔离暂存源码运行 `npm ci`、`npm test`（含 11 项 Alma Bot 测试），覆盖提议绑定后修改职责／名称／`SOUL.md`／记忆、自动切换宿主静态真源、停用重连保留情绪计数与异号拦截，`git diff --check` 通过。

- **2026-12-31 15:26 手动接入隔离验证**：复现已有标识冲突，隔离暂存源码运行 npm ci、npm test（含 10 项 Bot 测试），覆盖重接、错绑、损坏、卸载与恢复。Skill 和 git diff --check 通过。

- **2026-12-31 14:39 Alma 0.4.3220 实机**：复现直接创建 HTTP 403，从本地 SKILL 发起提议，经本人授权以 CLI 批准、原聊天 connect。7 条私聊与 7 次状态更新逐条匹配；第三轮额外的 Alma 情绪工具请求被拒绝，补充提示后 4 轮无工具调用。清除两组测试 Bot、会话、工作区、私有状态及临时钩子，原有 Bot 仍为 5 个。npm test（含 7 项 Bot 测试）、Skill 校验和 git diff --check 通过。

- **2026-12-31 14:22 Alma 实机部分通过**：本地 SKILL 引导成功，Alma 对话内创建失败，确认列表和单项均无 Bot 后从本机项目入口创建成功。实际 Bot 私聊 4 轮均触发核心，核对身份、称呼、独立消息计数、PAD 跨轮变化与纯任务语气。开心输入的连续 P 为 0.381，独立基准重算为 0.605。已删除测试 Bot、两个会话、临时工作区与本地测试状态，核验原有 Bot 数量不变。

- **2026-12-31 13:55 Alma Bot 隔离回归**：npm ci、build:core、npm test（含 4 项 Bot 测试）、Skill 校验和 git diff --check 通过。本机 Alma CLI 连接本地模拟 API，核对创建、SOUL 读回、两轮计数和 supportive／direct 输出。短句「今天很难过」返回 direct，保留现有关键词算法。

- **2026-12-31 精简与兼容修复后全量回归**：`mcp-server` 完整 `npm ci` 与 `npm test`（TypeScript 全量与独立 `build:core`、`test:core`、跨入口接管切换、适配器协议及 19 组 MCP／Hermes 集成回归，含安慰模式 `$&`/`$$` 代码保真与 `empathic_gateway/index.js` 40 项旧导出断言）以及 `npm run dev` stdio MCP 连通性全部通过；使用 Node `24.22.3` 在隔离目录完成 `dsh-plugin` 构建、20 项测试及 `npm pack` 打包核验；`build-release.py` 生成的 `xiaonuan-server-1.6.1.zip`（114 项校验文件）通过 `verify.py` 离线预检，`git diff --check` 无格式或空白异常。全程隔离于 `.tmp/soul-regression/`，未触碰 `src/`、真实宿主 home、运行数据或外部渠道。

## 后续与限制

- **2026-12-31 14:39 Alma 兼容性**：本机以当前仓库与已有构建测试，未验证远端全新下载、跨版本钩子行为或应用重启。包含「旅行计划」的开心表达可能被核心判为任务。旧 Bash 版 Bot 不自动迁移。


- **宿主与实机验收**：扩展安装器固定已审 Hermes 提交（升级宿主需重审清单，Windows ARM64 无已审邮箱二进制）；微信重登后的新会话体验、四类专业 CLI 实机登录与 TUI 审批、Desktop 远程联调、真实邮箱 OAuth 授权及跨年完整语义质量仍待实机补验。
- **架构与数据边界**：单人档案支持显式前台切换，暂不开放多人合并、群聊记忆或跨工具自动转移外发权限；ADR-0001 的 L2 适应层存储与合入待调研实施。关键词情绪估计不作心理诊断；轨迹、反思、MCP Markdown 与 companion 状态包含或关联私有数据，保留在本机由管理员管理，不自动云端同步。
