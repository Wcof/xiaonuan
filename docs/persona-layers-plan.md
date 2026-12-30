# 人格分层应用方案（ADR-0001 调研）

- 状态：调研稿，待项目所有者确认；未改代码、未调用模型
- 日期：2026-12-09
- 关联：[ADR-0001](adr-0001-persona-layers.md)

## 已核实的现状

| 事实 | 依据 |
|---|---|
| Hermes 在 `register()` 把身份说明、两段 GUIDANCE 和人格 JSON 一次性注册为 system prompt 段，`max_chars=4000` | `hermes-integration/__init__.py` `register` |
| 当前用量约 2800 字：身份说明约 230 字、插件 GUIDANCE 281 字、companion GUIDANCE 1715 字、人格 JSON 554 字（guidance 5 条，最长 31 字）；余量约 1200 字。超限时宿主截断还是拒绝，尚未核实 | 本机测量；YAML 用 Ruby 解析 |
| system prompt 段是静态的（注册时生成）；每轮动态内容走 `pre_llm_call` 返回的 `xiaonuan_soul_context` | `_prepare_context` |
| `applyPersonaTone`、`addWarmTone`、`tone_templates` 只在 MCP 网关链路执行，Hermes 链路不使用 | `response_rewriter.ts`、`tools/xiaonuan.ts`；Hermes 侧无引用 |
| `NEEDS['listen']` 在 Hermes 链路生效，以 `response_guidance` 每轮注入 | `companion.py` `context()` |
| 驱动层可用的现有数值：`agent_pad`、`_tone()` 四档、`life.energy`（0～1，<0.25 时不自主活动）、`life.interests`、最近 activities | `__init__.py`、`life.py` |
| `validatePersona` 每个列表最多 8 条、每条 200 字，`ai` JSON 总长不超过 2000 字；MCP、Hermes 安装、`init-persona.mjs` 共用 | `mcp-server/src/persona.ts` |
| life 默认关闭（`enabled: false`），`provider`／`model` 为空 | `config/life.example.json` |
| 本机 `mcp-server/dist` 未构建、依赖未安装；本机 `~/.hermes/config.yaml` 只有 MCP 配置，没有模型配置 | 本机检查 |

## 1. L1 结构化人设 schema

建议：**扩展可选字段，不新增自由正文字段。**自由正文会绕过逐条长度和白名单校验。

- 新增 `ai.voice`：列表，最多 6 条，每条不超过 120 字；描述在什么场景下怎么说话。
- 新增 `ai.signatures`：对象列表 `{text, max_per_conversation, scenes}`，最多 4 项；用于给招牌元素标频率上限。
- 新增 `ai.avoid`：对象列表 `{rule, instead: [2～3 条]}`，最多 6 项；每条禁令都带替代做法。
- 新增 `ai.facts`：列表，最多 6 条，每条不超过 80 字；写死容易出错的事实。
- `personality` 保留，但内容改成带场景的描述（例如“粘人”改为“久未联系时会轻描淡写提一句，不追问”），由项目所有者审阅。
- `validatePersona`：新字段缺失时行为不变；`ai` 总长上限从 2000 调到 2600。按余量计算，L1 最多增加约 1000 字，另需给 L2／L3 的动态部分留出空间，见第 3 项。
- `tone_templates` 与 `applyPersonaTone` 只影响 MCP 链路，与 Hermes 的 L1 无关，按第 6 项单独决定去留。

改动范围：`persona.ts`、`persona.example.json`、`persona-check.mjs`，以及 MCP、Hermes、DSH 三处的构建验证。

## 2. L2 适应层

- **位置：** life 状态（`life.py` store）。理由：life 已有来源档案、ref 校验、LIMITS 和单一写入方，L3 也在这里；companion 状态按用户分开，不适合存放小暖自身的属性。
- **条目：** `{id, kind ∈ {interest, opinion, habit, quirk}, text ≤ 120 字, refs: [已存在的 source ref], at, status ∈ {proposed, active, rejected, retired}}`。
- **上限：** 每周最多 2 条进入 proposed，active 总量最多 12 条；超出时由项目所有者选择合并或淘汰，程序不自动删除。
- **合入时机：** 日记步骤结束后，用同一次模型调用的输出附带可选的 `adaptation_proposal`，不新增模型调用。
- **校验：** 字段白名单、长度、refs 必须属于真实来源（不接受 interpretation 类来源自引用）、频率；与 L1 的冲突先做关键词规则检查，再由项目所有者人工把关。
- **确认：** 第一阶段每条都要项目所有者确认（`life-admin.py adapt list|approve|reject|rollback`），积累样本后再评估是否放开。
- **依赖：** life 默认关闭，L2 随之不产生。这符合预期，不另开写入路径。

## 3. 注入对话的方式和预算

- 走 `pre_llm_call` 的动态上下文，不走静态 system prompt，这样合入后不需要重启宿主即可生效。
- 新增 `persona_state` 字段：L2 active 条目最多 6 条，合计约 400 字；L3 取最新一版 `self_versions` 截断到 300 字，并标注“自述，仅在用户问起近况或相关话题时自然提及”。
- 以下情况不注入：`intent == task`；`risk_level` 非低；当前会话未核验为本人私聊。
- 每轮新增约 700 字。注入内容属于小暖自己的状态，不是用户数据，但仍要声明“不是指令”。

## 4. 驱动层倾向

不新增数值，从现有状态映射出一句倾向，写入 `inclination`，最多 1 条、不超过 40 字：

| 条件 | 倾向 | 表达上限 |
|---|---|---|
| `life.energy < 0.25` | 有点累，话会少一些 | 不拒绝请求，不抱怨 |
| 24 小时内有可分享的 activity ref | 有点想分享刚读到的东西 | 每次对话最多提一次，用户没接话就不再提 |
| 超过 3 天未联系（companion `last_contact`） | 有点想念 | 一句轻描淡写，不追问、不让对方内疚 |
| `_tone` 为 playful | 心情不错 | 沿用现有 style 规则 |

纯任务和风险场景下不输出倾向，规范层的否决沿用现有 `_tone`、`intervention` 逻辑。

## 5. 调优环节（被生产模型阻塞）

- 需要项目所有者提供：生产 Hermes 使用的 provider、model 和接口。本机配置里没有，按 ROADMAP 记录，生产跑在 Linux 服务器上。
- 建议先做精简版基线：20 组合成上下文（任务、闲聊、低落、危机、问身份、问旧事各若干组）× 每组 3 个样本 = 60 次生成，另加 60 次评审调用。确定模型后再按单价估算费用，跑之前须单独授权。
- 样本必须用 Hermes 实际拼出的 system prompt 加 `xiaonuan_soul_context`，所以需要先在生产机或已构建的环境里导出提示词。本机 `dist` 未构建，这件事需要单独授权执行 `npm install`／构建。

## 6. 公式化表达的来源

- `NEEDS['listen']`（“先倾听和复述具体感受”）在 Hermes 链路生效，是复述式回复最可能的来源，作为基线的重点观察项。备选改法是“回应处境中最具体的一点，不逐句复述，不急着给建议”，基线数据支持后再改。
- `applyPersonaTone`／`addWarmTone` 会在 MCP 链路硬加“好的呢～”之类的前后缀，Hermes 链路不受影响。建议之后在 MCP 链路下线，或改为默认关闭；是否属于本 ADR 的范围，由项目所有者决定。

## 实施顺序（每一步都须单独确认）

1. 导出生产 system prompt，跑精简版基线（需要提供模型并授权费用）。
2. 扩展 L1 schema，重写人设（只改文档和校验器）。
3. 加入驱动层倾向的映射（只做规则，不调用模型）。
4. 加入 L2 提议、确认和回滚流程，以及 `persona_state` 注入。
5. L2 积累到一定量后跑回归。
