# ROADMAP.md

## 当前状态

**2026-12-31 本地源码**　小暖核心（`xiaonuan_core/`）与前台适配层（`xiaonuan_adapters/`）独立于执行工具；项目不内置模型客户端或计费账本，模型、配额与账单由 Hermes、Alma、Codex、Claude、DSH 等宿主各自管理。当前生产主运行时为 Hermes Soul `1.6.1`，承载日常对话、能力调用、授权私人记忆（四区投影、日／ISO 周／自然月／自然年语义管线、Topic 生命周期）与受限自主生活；同机专业编程经 `xiaonuan_coding` 准备 Codex／Claude／DSH／Kimi 原生终端参数并由 Hermes 托管进程与审批。`dsh-xiaonuan 0.2.0` 适配 Desktop `0.2.2-rc.5`，提供 Hermes 日常与 DSH 编程双预设及本机只读生活台。已有单人档案可按 [档案接管与切换](docs/portable-profile.md) 和 [前台适配器 v1](docs/runtime-adapters.md) 显式切换前台。

历史线上记录：NAS 已部署 Soul `1.6.1` 并将 Hermes 更新至 `v0.23.6+4720.gbd47a86`（`bd47a86dd373`），网关、单后台线程、心跳与维护 timers 正常，保留原有身份、3 条授权记忆、OCEAN 覆盖与 23 个已启用 skills（扩展范围见 [扩展安装手册](docs/hermes-addons.md)）；微信旧凭据会话超时待本人重登，上游模型限流（429）触发的未决调用暂停机制已按设计保留。

## 最近完成

- **2026-12-31 Alma 对话创建兼容宿主三要素**：提议创建在首次 `connect` 核验提案并锁定 Bot ID 与私聊线程后，允许用户在 Alma 客户端直接微调职责、`SOUL.md`、记忆和显示名；未填写原生 `SOUL.md` 时以初始化人格兜底，保存自定义 `SOUL.md` 后钩子自动让出静态人格，仅注入动态 PAD 情绪与语气建议。

- **2026-12-31 15:26 Alma 手动 Bot 接入**：支持本人在已有 Bot 私聊中 attach，核对 Bot ID 和私聊元数据，仅追加情绪建议，保留原生职责、SOUL 和记忆。使用见 README。

- **2026-12-31 14:39 Alma 原生 Bot 初始化**：聊天内改用提议、本人确认、私聊绑定。chat.system.transform 按线程和 Bot 身份过滤，回复前注入人格和动态 PAD，无需模型运行演算命令。保留独立终端和旧接口。

- **2026-12-31 全仓精简与去重（删除超 50% 行数且零破坏）**：在不改变任何运行时契约、公开接口、安全边界及 7 份只读源规则（`src/`）的前提下，清理过时历史计划草稿、单次回归台账、根目录重复 `SKILL.md`、未引用的 `start-mcp.sh`/`gateway.yaml`/`mcp-server/README.md`、零调用死代码（旧 `end_of_turn` 钩子、空 barrel 文件、废弃 `life-client-entry.js`）及未使用的开发依赖（`ts-node`/`tsup`），并对 `mcp-server`、`xiaonuan_core`、`xiaonuan_adapters`、`hermes-integration`、`dsh-plugin` 与回归测试去重收紧；Git 跟踪文本由 `HEAD` 的 221 文件 / `30,326` 行降至 179 文件 / `14,886` 行（删减 `15,440` 行，缩减 `50.91%`）。
- **2026-12-30 核心解耦与去模型／去计费（四轮）**：提取 `xiaonuan_core/` 与 `xiaonuan_adapters/` v1，统一档案锁、原子提交、前台切换（Hermes／Alma／Codex／Claude／外部 JSON 转接）与独立后台 `worker`；移除内置模型参数、直连客户端与费用账本，改用 `memory-progress.json`、`review-call` 和 `review-run` 跟踪未决调用，由 `legacy.py` 无损兼容旧配置与暂停状态。
- **2026-12-09 人格分层设计**：新增 [ADR-0001 人格分层与受控成长](docs/adr-0001-persona-layers.md) 与可选 L1 结构化人设字段校验及 `eval/persona/` 离线评测流程。
- **2026-11-29 至 2026-12-08 Soul 1.5.1～1.6.1 演进与部署**：完成统一人格快照与新人初始化、MCP 7/4/12 时间层与 Topic 闭环、Hermes 23 项扩展与多账号邮箱安装器、四层语义总结与独立复核、跨进程调用间隔、私有快照导出及 NAS 主线升级。

## 最近验证

- **2026-12-31 三要素兼容隔离验证**：隔离暂存源码运行 `npm ci`、`npm test`（含 11 项 Alma Bot 测试），覆盖提议绑定后修改职责／名称／`SOUL.md`／记忆、自动切换宿主静态真源、停用重连保留情绪计数与异号拦截，`git diff --check` 通过。

- **2026-12-31 15:26 手动接入隔离验证**：复现已有标识冲突，隔离暂存源码运行 npm ci、npm test（含 10 项 Bot 测试），覆盖重接、错绑、损坏、卸载与恢复。Skill 和 git diff --check 通过。

- **2026-12-31 14:39 Alma 0.4.3220 实机**：复现直接创建 HTTP 403，从本地 SKILL 发起提议，经本人授权以 CLI 批准、原聊天 connect。7 条私聊与 7 次状态更新逐条匹配；第三轮额外的 Alma 情绪工具请求被拒绝，补充提示后 4 轮无工具调用。清除两组测试 Bot、会话、工作区、私有状态及临时钩子，原有 Bot 仍为 5 个。npm test（含 7 项 Bot 测试）、Skill 校验和 git diff --check 通过。
- **2026-12-31 14:22 Alma 实机部分通过**：本地 SKILL 引导成功，Alma 对话内创建失败，确认列表和单项均无 Bot 后从本机项目入口创建成功。实际 Bot 私聊 4 轮均触发核心，核对身份、称呼、独立消息计数、PAD 跨轮变化与纯任务语气。开心输入的连续 P 为 0.381，独立基准重算为 0.605。已删除测试 Bot、两个会话、临时工作区与本地测试状态，核验原有 Bot 数量不变。

- **2026-12-31 精简后全量回归**：`mcp-server` 完整 `npm ci` 与 `npm test`（TypeScript 全量与独立 `build:core`、`test:core`、跨入口接管切换、适配器协议及 19 组 MCP／Hermes 集成回归）全部通过；使用 Node `24.22.3` 在隔离目录完成 `dsh-plugin` 构建、20 项测试及 `npm pack` 打包核验；`build-release.py` 生成的 `xiaonuan-server-1.6.1.zip`（106 项文件清单）通过 `verify.py` 离线预检，`git diff --check` 无格式或空白异常。全程隔离于 `.tmp/soul-regression/`，未触碰 `src/`、真实宿主 home、运行数据或外部渠道。

## 后续与限制

- **2026-12-31 14:39 Alma 兼容性**：本机以当前仓库与已有构建测试，未验证远端全新下载、跨版本钩子行为或应用重启。包含「旅行计划」的开心表达可能被核心判为任务。旧 Bash 版 Bot 不自动迁移。

- **宿主与实机验收**：扩展安装器固定已审 Hermes 提交（升级宿主需重审清单，Windows ARM64 无已审邮箱二进制）；微信重登后的新会话体验、四类专业 CLI 实机登录与 TUI 审批、Desktop 远程联调、真实邮箱 OAuth 授权及跨年完整语义质量仍待实机补验。
- **架构与数据边界**：单人档案支持显式前台切换，暂不开放多人合并、群聊记忆或跨工具自动转移外发权限；ADR-0001 的 L2 适应层存储与合入待调研实施。关键词情绪估计不作心理诊断；轨迹、反思、MCP Markdown 与 companion 状态包含或关联私有数据，保留在本机由管理员管理，不自动云端同步。
