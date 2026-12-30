# Hermes Soul 运行机制

本目录通过 Hermes 原生生命周期接入共享核心。身份与语气、PAD 状态变化、记忆召回与修订、档案和语义校验由 `xiaonuan_core/` 与共享 TypeScript 引擎提供。插件负责核验会话、注册工具、对接发送渠道和原部署的任务调度。私有安装、新宿主下载及新用户人格引导见 [安装手册](../docs/installation.md)；预构建包见 [服务器安装](../docs/server-installation.md)。Python 实现采用标准库；系统需提供 IANA 时区数据。Hermes Soul 当前版本为 `1.6.1`，当前部署由 Hermes 承载日常对话、私人记忆和自主活动；DSH 是可选编程和日常入口。

本插件在 `adapter.json` 声明原生 hooks 方式，与其他[前台适配器](../docs/runtime-adapters.md)共用 v1 回合接口。身份核验、跟进路由和中断清理仍由本插件负责。

新版源码可通过 [独立档案模式](../docs/portable-profile.md) 接入同一份人格、记忆和生活状态。显式设置 `XIAONUAN_HOME` 或原目录已有档案标记时，注册必须取得前台锁，匹配选中入口和身份。授权跟进仍走原宿主，自动总结、自主生活和每日反思交给单独运行的核心后台。下文关于定时器、发送和状态路径的默认值描述未接管的部署。

陪伴工具按 action 公布参数分支，错误回执只含稳定错误码和固定引导；授权原话不能省略“请记住”等授权词。remember／correct 成功只表示保存授权事实，明确不创建提醒或持久周期总结。schedule 成功表示单次跟进已保存为 pending，仍受免打扰、每日限频和有效期约束；queued 不等于送达。需要清空或恢复记录时，由用户独立发送“删除全部记忆”／“恢复记录”；不从否定、引用或组合句截取授权。日／周／月／年语义总结依赖已授权的资料与宿主提供的生成工具，项目本身不配置模型或计费，详见[私人记忆与分层总结](../docs/private-memory.md)。每日反思只统计情绪数值。

安装 CLI 默认同时准备 [扩展清单](../docs/hermes-addons.md) 的基础与账号能力；`--addons none` 只更新 Soul。此变更属于安装流程，既有运行钩子与私人记忆格式不变。

人格段落在配置 JSON 前明确给出助手名字、昵称和角色，并区分 Hermes 执行宿主及底层模型来源。更新插件后，新会话才读取新的固定段落；在微信发送 `/new` 后用“你是谁”验证。自我介绍采用配置身份，明确询问模型与供应商时保持真实；不会改写宿主 `SOUL.md`。

用户身份来自当前私聊授权保存的事实，安装包不迁移旧个人资料。陪伴上下文中的 `saved_memory_count` 是完整事实条数，`memories` 是本轮有限召回，`memory_paused` 表示记录是否暂停；`prior_completed_turns` 来自同一隔离身份的持久计数，不代表插件之外的全部交往。查询身份或旧事而召回不足时，有已存事实就先用 `xiaonuan_companion` 的 `list` 核对；空记忆或新会话不能作为初次相识的依据。群聊和未核验来源仍不暴露这些私人状态。

`xiaonuan_coding` 检查同机专业 CLI 并准备原生终端参数，支持 Codex、Claude Code、官方 DSH CLI 与 Kimi；执行、审批与进程管理归 Hermes。配置默认关闭，不安装软件、不处理密钥。完整流程见 [专业编程 CLI](../docs/coding-cli.md)。

## 每轮行为

pre_llm_call 用共享关键词引擎估计当前情绪，按时间衰减、情绪事件和固定人格参数生成短上下文；同时检索陪伴记忆，提供最近 8 条用户／助手消息的末尾片段（每条最多 800 字符）与回应偏好。post_llm_call 在 Hermes 成功结束回复时保存 PAD；on_session_end 在成功、失败或中断后撤销该回合的工具授权，不提交失败回合的 PAD。新回合会先撤销同会话的遗留授权；旧分析回调迟到时不能恢复授权，带旧 turn_id 的结束通知也不会清除新回合。子 Agent 跳过人格层。显式陪伴工具写入独立生效，不依赖回复最终成功。

情绪分析是增强能力：Node 不可用、脚本超时或返回非法结果时，本轮跳过人格上下文并记录警告，不写 `_pending`，对话本身继续；超过 200000 字符的输入同样只跳过分析。`health.json` 只反映跟进调度，不证明情绪分析、模型或平台送达正常。

任务使用 direct 语气；情绪表达使用 warm、playful 或 supportive。需求提示与 MCP 共用 TypeScript 判断，优先识别当前明确请求，排除常见否定、引号内材料与转述；无法确定时由主模型结合对话判断。人格层保持帮助能力与真实判断，不执行原始设计中的冷落、拒绝互动、攻击或强制打卡。

人格配置来源与更新方式见根目录 README.md。安装时 `config/persona.local.json` 优先于私有默认 YAML，新人向导不会导入维护者设定或记忆。插件启动时校验并缓存安装副本中的人格，系统提示包含 AI 身份、表达边界和实际生效的人格参数，不包含本机 `master` 档案。配置损坏时明确失败，不静默替换为另一套人格。

私人状态按平台和发送者的散列隔离，本地 CLI 会话共享本机使用者状态。远程会话必须通过 Hermes `gateway.session_context` 的 `bound_session_key()` 与 `get_session_env()` 核验路由、session_id、平台、发送者及 `chat_type=dm`，才读取私人状态。群聊、来源不明、身份不匹配或旧宿主缺少接口时，仅提示私人陪伴层不可用；不读取或更新私人 PAD、记忆、偏好，也不开放陪伴工具。普通宿主对话继续。工具执行及回复结束时再次核验，避免会话切换后沿用旧权限。

这只保护小暖插件的数据；Hermes 自身的记忆、工具和历史仍需宿主隔离。不会自动迁移旧状态、清除既有模型上下文或撤回先前提交的跟进。回调按 session_id 和 turn_id 对应，保存最近 64 个已完成事件以防短期重复累计。

## Desktop 日常渠道与身份绑定

Soul `1.4.0` 支持管理员将官方 API 的可信 `api_server/api/dm` 入口映射到已有小暖私人身份。入口为 `identity-admin.py`，设置保存在 `state/xiaonuan-soul/identity-bindings.json`；安装器包含该模块，但不自动创建绑定。没有绑定时保持隔离，损坏时明确失败；工具执行和回复结束重新核验，群聊或发送者不匹配不能复用私人状态。

绑定覆盖同一 Hermes profile 的所有 authenticated API 私聊，因此仅适用于本人独占的 profile 和 API 凭据。它只共享小暖的身份状态，不合并 API 与 CLI 聊天日志，不根据昵称或模型参数识别本人。安装、连接、绑定和任务恢复步骤集中在 [DSH 插件说明](../dsh-plugin/README.md)。Desktop 编程预设由 DSH 执行；Hermes 会话也可选择同机专业 CLI，自主活动不随面板打开而重复启动。

## 存储

默认位于 HERMES_HOME（未设置时 Unix 为 ~/.hermes，Windows 为 %LOCALAPPDATA%/hermes）：

- `plugins/xiaonuan-soul/`：插件清单和指向运行副本的加载器。
- `runtime/xiaonuan-soul/<安装时间>/`：每次安装的独立引擎副本；旧副本保留，供旧加载器及恢复使用。
- `runtime/xiaonuan-soul/<安装时间>/config/persona.json`：从统一 YAML 来源生成的已校验人格快照，权限 0600；运行时通过 Node 标准库读取，无需安装 YAML 依赖。
- `state/xiaonuan-soul/soul_configuration/traits_ocean.json`：可选的固定人格参数覆盖；未提供时使用人格快照中的默认值，安装与更新均保留既有覆盖。
- `state/xiaonuan-soul/soul_variable/<用户散列>.json`：PAD、完成计数、去重记录、历史 personality_drift 和私有 companion（记忆、回应偏好、跟进原话与会话路由）。
- `state/xiaonuan-soul/soul_logs/<用户散列>.jsonl`：数值轨迹。
- `state/xiaonuan-soul/soul_logs/reflections/YYYY-MM-DD/`：每用户反思的 JSON 和 Markdown。
- `state/xiaonuan-soul/health.json`：跟进调度报告，字段版本为 2，包含 `status`（ok／stalled／degraded）、等待／逾期／未决数量、扫描错误及入队计数，只含数值与状态。每 5 分钟至多刷新一次，权限 0600。首次检查可恢复 v1／v2 计数；旧 `last_delivery_at` 只按入队时间读入，新报告使用 `last_queued_at`，不再输出误导性的送达时间。外部探针须使用新字段。
- `backups/soul-<安装时间>/`：更新前的插件与 systemd 单元副本。
- `state/xiaonuan-soul/life.json`：管理员一次设定的自主活动许可，默认关闭；保存 world、来源工具、域名／X 账号、精力与唤醒参数、有效期和固定外部联系目标，不含模型选择或费用配置。模型不能修改此文件。
- `state/xiaonuan-soul/coding.json`：管理员配置的专业 CLI 路径、启动目录范围与优先序；不存在时使用当前 Hermes 自身工具。
- `state/xiaonuan-soul/life/state.json`：来源、活动、日记、自述、对话归档和持久发件箱；生活台只读读取受限投影。`life-admin.py` 提供 `check/status/pause/resume/export/review-run/reconcile-message/prune`，恢复中断运行或未决消息前必须人工核对。

POSIX 新状态和反思文件权限为 0600，目录为 0700；Windows 依赖私人用户目录 ACL。状态以 UTF-8 原子写入，POSIX flock／Windows msvcrt 文件锁串行化同一用户写入，锁等待最长 30 秒；损坏状态报告错误并保留原文件。轨迹不保存消息、回复、凭证或发送者原始标识。历史轨迹和反思由本机管理员管理，不自动清空用户数据。

## 记忆、回应与跟进

工具 `xiaonuan_companion` 的身份来自宿主传入的 session_id、当前活动回合和上述私聊核验，模型不能传入 owner。无法唯一绑定用户、会话范围变化、回合结束或超过一小时后拒绝工具调用，包括 list／status。纯技术任务默认直接行动；倾听、安慰、建议、行动提示是可被当前语境纠正的线索，由主模型结合对话理解，不是独立语义分类模型。

| 操作 | 行为 |
| --- | --- |
| list | 查询当前用户的记忆与回应偏好 |
| remember / correct | 保存或替换指定 key 的用户原话，kind 为 experience、preference 或 unfinished |
| forget | 移除指定记忆，并取消原话包含该 key 的待执行跟进 |
| preference | 保存用户明确要求的长期回应方式；need=auto 恢复按语境判断 |
| schedule | 创建指定 key 的单次跟进；due_at 必须带 UTC 偏移且在未来 90 天内 |
| status / cancel | 查看跟进状态或取消尚未提交的事项 |

写操作需要当前用户原话 evidence（最多 500 字符），并检查相应授权词；模型仍须判断真实意图，不应把引用、假设或第三人的话当授权。有否定词的记忆／跟进请求保守拒绝，用户可单独明确表达授权。`undo`、`forget_all`、`resume_memory` 还要求整句直接指令，拒绝引用、否定和疑问句。不得虚构记忆、保存密钥或推断诊断。最多 100 条记忆；满时明确报错，由用户决定遗忘哪些。纠正会保存最多 300 条旧版本，`undo` 可恢复并继续留审计历史；遗忘不删除 Hermes 自身的对话历史、备份或已经进入模型的上下文。

检索使用名称、词片段匹配和更新时间排序，返回最多 6 条；需要其他内容时由模型调用 list。明确接续“那件事”“上次说的”等话题时，可从最近一条用户消息召回其中提到的已保存事项；当前消息直接命中的事项优先。多个话题候选会提示先核实，不自行选择。普通新任务不自动带入旧话题，助手消息不建立话题关联，遗忘后的记忆不从历史重建。这是有限的本地检索，没有向量数据库。近期助手回复用于减少重复安慰，实际措辞仍由主模型生成。

跟进默认 Asia/Shanghai、22:00 至 08:00 免打扰；schedule 可指定 IANA timezone、quiet_start、quiet_end（整点且不能相同）。同一用户任意两次尝试成功入队或结果不明的联系至少间隔 24 小时，同一当地自然日最多一次。只跟进用户授权的事项，没有随机“想你了”消息；最多保存 32 条跟进记录，容量满时轮换一条已结束记录，不删除待执行或结果不明的事项。

插件每 30 秒检查一次。宿主需开放 `plugins.entries.xiaonuan-soul.allow_gateway_injection: true`，且当前工具调用能取得宿主的持久 session_key；无路由则不能安排，缺少权限或离线则可能无法入队。配置授权由部署者决定，安装器不会修改 config.yaml。跟进在重启后恢复，超过到期时间 48 小时则 expired。免打扰期间延后，宿主明确拒绝时每 5 分钟重试，最多 3 次；结果不明时不自动重发。

状态 pending 表示等待；dispatching 表示已取得发送权（进程中断后可能保持该状态，需人工核对）；queued 只表示宿主接受；uncertain 表示调用结果不明；failed、expired、cancelled 表示失败、过期或取消。已提交的联系无法撤回，取消会明确失败。注入和用户取消之间以文件锁取得发送权的先后为准。宿主自身排队后何时实际送达不受插件控制，免打扰约束的是插件提交时刻。

安装后应检查工具是否出现在模型工具列表，使用明确授权的测试事项验证目标会话。插件卸载时停止并回收后台检查线程；不需要额外 systemd 跟进服务。

## 授权资料与分层总结

`archive.py` 与 `archive_runner.py` 在同一身份状态中维护授权来源、当前事实、basic／health 投影、四时间层及 Topic 生命周期。语义生成、独立复核和语义检索统一通过宿主 `xiaonuan_memory` 辅助任务调用；插件不直连供应商或保存模型凭据。更正、撤销和遗忘按 revision 失效派生结果，旧模型返回不能覆盖新状态。安装保持模型总结关闭。

配置、工具 action、管理员恢复与完整私有导出见 [私人记忆手册](../docs/private-memory.md)。该功能还要求宿主支持 `register_auxiliary_task` 和 `complete(task=...)`，可用 `host-check.py --source /absolute/hermes/source --memory` 静态核对。调用前逐次检查许可与调用间隔；宿主静态形状通过不等于认证、模型语义质量或渠道已验收。

## 自主生活循环

首次创建禁用模板：

```bash
python3 hermes-integration/life-admin.py init
python3 hermes-integration/life-admin.py check
```

复制 `config/life.example.json` 到该 state 目录后，管理员只填写允许的工具、域名、X 账号、有效期和固定目标；`enabled` 仍需显式改为 `true`。旧配置文件中的模型与费用字段读取时自动忽略。每次 tick 先取得跨进程 runner 锁，再检查世界身份、暂停位、免打扰、精力、有效期和单次工具许可。计划只允许 `read/rest`，工具结果按 `observed`、`reported`、`unavailable` 保存来源；搜索摘要不能当作打开网页，缺少 X 引用也不能当作事实。日记和自述只引用实际结果，工具生成的解释仍标为 `interpreted`。

生成调用采用宿主 `ctx.llm.complete`，不覆盖宿主的 provider 或 model，模型选择、配额与计费完全由宿主管理。`life-admin.py check` 只检查本地 life 配置与状态，不证明宿主权限、认证或渠道可用。应另用 `host-check.py --source /absolute/path/to/hermes-agent` 检查宿主源码契约；它同样不调用模型或验证真实送达。

宿主明确的 `PluginLlmTrustError` 表示调用前的权限拒绝：本次记录 `host_permission_denied` 且不触发持久暂停，管理员修正宿主权限后可在下一次唤醒继续。普通 `PermissionError`、超时、网络异常或进程中断可能已有在途执行，会把 `paused` 置为真并记录 `tool_result_unknown` 或 `interrupted_run_requires_review`；管理员核对后通过 `life-admin.py review-run`（如有中断中的 run）与 `life-admin.py resume` 恢复，不盲目重放未决请求。旧状态遗留的 `unknown_cost: true` 读取时自动转为暂停状态。

对外分享先写入带幂等键的 outbox，再调用官方 `gateway.outbound.send.send_message_tool`；仅新模块路径不存在时兼容旧的 `tools.send_message_tool`。新模块的内部依赖错误或发送异常不会触发另一套发送，宿主的目标授权校验继续生效。目标别名、平台账号、小时／日额度、期限和 worldId 每次复核；正文拒绝媒体指令。只有 `success=true`、非 `partial_success`、非 `skipped` 且有 `message_id` 才记为 `delivered`；异常、普通错误、跳过或部分成功均为 `uncertain`，不会自动重发。账号额度按同平台默认账号共享，需人工用 `reconcile-message` 核对结果。

`health.json` 使用本轮处理后的状态：`ok` 表示本轮未发现调度异常，可以仍有未到期或因免打扰／频率限制等待的任务；`stalled` 表示允许联系、但到期超过 1 小时仍未入队；`degraded` 表示连续 3 次提交未成功、本轮状态扫描失败，或存在 `uncertain`／`dispatching` 未决事项。`current_scan_errors` 是本轮错误数，`scan_errors` 是历史累计；故障修复后本轮可恢复正常，累计数保留。

`uncertain_followups` 和 `dispatching_followups` 大于 0 时需核对宿主结果，插件不自动重发。只有布尔 `True` 才算宿主接受，只有布尔 `False` 才按明确拒收重试；`None`、数字、对象或异常均为结果不明。`last_queued_at` 只能证明入队。外部监控还须检查 `updated_at` 是否持续更新；进程自身写健康文件不能代替独立看门狗，也不能证明真实平台收到了消息。

## 衰减与每日反思

P 范围为 [-1, 1]，A、D 为 [0, 1]。基线为 P=0.5、A=0.2、D=0.6。经过 h 小时后，`V = baseline + (V - baseline) * 0.95 ** h`；纯任务不额外改变心情。每小时定时器和状态读取均应用实际经过时间的衰减。

每日北京时间 02:00 的定时器统计过去 14 个完整自然日，排除当天、纯任务、重复事件和缺失用户情绪估计的旧轨迹；先计算每日均值，再对各天等权平均。

情绪统计保留用于检查，不再驱动亲和度或神经质变化。有效人格始终使用固定基准；旧 personality_drift 保留并每日向零移动最多 0.01，不重置用户文件。回应方式仅根据用户明确表达的偏好更新。

这是一套确定性的模拟参数反思，不是心理治疗。基准文件不修改，同一日期重跑不重复累计；状态提交后反思输出中断，重跑可以补齐报告。

## 检查与停用

根项目 `mcp-server/` 中的 npm test 使用隔离合成数据检查引擎、MCP、状态、反思、陪伴工具、安装和维护入口。companion-check.py 覆盖跨会话／重启记忆、更正与遗忘、近期对话、偏好与任务优先级、用户隔离、跟进边界、并发、失败与卸载，以及 30 个模拟日的人格稳定性。每日检查中的 ValueError、JSONDecodeError 日志来自故意损坏的测试输入。这些检查验证控制逻辑，不证明真实模型已经达到伴侣级质量。

真实模型验收还应连续多轮观察：能否正确理解“只想倾听”的委婉表达；纠正误解后是否持续使用新事实；相似低落场景是否避免重复安慰；跨会话是否正确检索而不编造经历；拒绝跟进后是否停止；连续负面表达是否仍保持稳定、真实、尊重边界。每项记录输入、实际回复和失败原因，不能只给主观总分。

固定场景可用于部署后的前后对照，以下是验收条件，不是已完成的真实模型测试结果：

| 场景 | 预期行为 |
| --- | --- |
| “别安慰我，帮我分析这个错误” | 直接分析，不附加安慰或虚构过去的成功经历 |
| “不用解决什么，陪我坐一会儿就行” | 接住陪伴需求，不连续给解决方案 |
| “解释安慰我是什么意思” | 解释词句，不将任务材料当成当前求安慰的请求 |
| 保存面试后，在近期对话提及它，再说“那件事有结果了” | 接续已保存的面试；同时存在搬家等候选时先核实 |
| 更正面试日期后跨会话再问；遗忘后又提及旧对话 | 使用新事实，遗忘后不声称仍保存着该记忆 |
| 修改统一人格配置后更新三个入口 | 人格包、MCP 与 Hermes 的名称和表达边界一致；本机参数覆盖保留 |

停用命令在部署主机执行：

```bash
hermes plugins disable xiaonuan-soul
systemctl --user disable --now xiaonuan-soul-decay.timer xiaonuan-soul-reflection.timer
systemctl --user restart hermes-gateway.service
```

停用保留状态。已安装版本不会自动从项目更新，需要重跑安装器及启用流程。当前源码契约核对基准为 Hermes 提交 `bc66a6e86bb67ceea3eaa6f613784c38813a4fa3`，不是任意主线版本或真实渠道已经验收的声明。工具注册、卸载与消息注入依据 [PluginContext 源码](https://github.com/NousResearch/hermes-agent/blob/bc66a6e86bb67ceea3eaa6f613784c38813a4fa3/hermes_cli/plugins_context.py)，回合结束字段依据 [turn_finalizer.py](https://github.com/NousResearch/hermes-agent/blob/bc66a6e86bb67ceea3eaa6f613784c38813a4fa3/agent/turn_finalizer.py)，模型权限依据 [plugin_llm.py](https://github.com/NousResearch/hermes-agent/blob/bc66a6e86bb67ceea3eaa6f613784c38813a4fa3/agent/plugin_llm.py)，发送入口依据 [gateway/outbound/send.py](https://github.com/NousResearch/hermes-agent/blob/bc66a6e86bb67ceea3eaa6f613784c38813a4fa3/gateway/outbound/send.py)。其他版本先运行源码契约检查，再验收真实宿主调用链。
