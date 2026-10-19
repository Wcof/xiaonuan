# Hermes Soul 运行机制

本目录复用项目的 TypeScript 情绪算法，通过 Hermes 原生生命周期接入。安装与启用命令见根目录 README.md；Python 实现采用标准库，不引入新依赖。

## 每轮行为

pre_llm_call 用共享关键词引擎估计当前情绪，按时间衰减、情绪事件和固定人格参数生成短上下文；同时检索陪伴记忆，提供最近 8 条用户／助手消息的末尾片段（每条最多 800 字符）与回应偏好。post_llm_call 在 Hermes 成功结束回复时保存 PAD；子 Agent 跳过人格层。显式陪伴工具写入独立生效，不依赖回复最终成功。

任务使用 direct 语气；情绪表达使用 warm、playful 或 supportive。人格层保持帮助能力与真实判断，不执行原始设计中的冷落、拒绝互动、攻击或强制打卡。

状态按平台和发送者的散列隔离；缺少发送者的远程会话按会话隔离，本地 CLI 会话共享本机使用者状态。回调按 session_id 和 turn_id 对应，保存最近 64 个已完成事件以防短期重复累计。

## 存储

默认位于 HERMES_HOME（未设置时 ~/.hermes）：

- `plugins/xiaonuan-soul/`：插件清单和指向运行副本的加载器。
- `runtime/xiaonuan-soul/<安装时间>/`：每次安装的独立引擎副本；旧副本保留，供旧加载器及恢复使用。
- `state/xiaonuan-soul/soul_configuration/traits_ocean.json`：可选的固定人格基准；未提供时使用代码默认值。
- `state/xiaonuan-soul/soul_variable/<用户散列>.json`：PAD、完成计数、去重记录、历史 personality_drift 和私有 companion（记忆、回应偏好、跟进原话与会话路由）。
- `state/xiaonuan-soul/soul_logs/<用户散列>.jsonl`：数值轨迹。
- `state/xiaonuan-soul/soul_logs/reflections/YYYY-MM-DD/`：每用户反思的 JSON 和 Markdown。
- `backups/soul-<安装时间>/`：更新前的插件与 systemd 单元副本。

新状态和反思文件权限为 0600，目录为 0700。状态原子写入，锁串行化同一用户的写入；文件损坏时报告错误并保留原文件。轨迹不保存消息、回复、凭证或发送者原始标识。历史轨迹和反思由本机管理员管理，不自动清空用户数据。

## 记忆、回应与跟进

工具 `xiaonuan_companion` 的身份来自宿主传入的 session_id 与当前活动回合，模型不能传入 owner。无法唯一绑定用户、回合结束或超过一小时后拒绝工具调用。纯技术任务默认直接行动；倾听、安慰、建议、行动提示是可被当前语境纠正的线索，由主模型结合对话理解，不是独立语义分类模型。

| 操作 | 行为 |
| --- | --- |
| list | 查询当前用户的记忆与回应偏好 |
| remember / correct | 保存或替换指定 key 的用户原话，kind 为 experience、preference 或 unfinished |
| forget | 移除指定记忆，并取消原话包含该 key 的待执行跟进 |
| preference | 保存用户明确要求的长期回应方式；need=auto 恢复按语境判断 |
| schedule | 创建指定 key 的单次跟进；due_at 必须带 UTC 偏移且在未来 90 天内 |
| status / cancel | 查看跟进状态或取消尚未提交的事项 |

写操作需要当前用户原话 evidence（最多 500 字符），并检查相应授权词；模型仍须判断真实意图，不应把引用、假设或第三人的话当授权。有否定词的记忆／跟进请求保守拒绝，用户可单独明确表达授权。不得虚构记忆、保存密钥或推断诊断。最多 100 条记忆；满时明确报错，由用户决定遗忘哪些。纠正覆盖旧值，不保存旧版本；遗忘不删除 Hermes 自身的对话历史、备份或已经进入模型的上下文。

检索使用名称、词片段匹配和更新时间排序，返回最多 6 条；需要其他内容时由模型调用 list。这是有限的本地检索，没有向量数据库。近期助手回复用于减少重复安慰，实际措辞仍由主模型生成。

跟进默认 Asia/Shanghai、22:00 至 08:00 免打扰；schedule 可指定 IANA timezone、quiet_start、quiet_end（整点且不能相同）。同一用户任意两次尝试成功入队或结果不明的联系至少间隔 24 小时，同一当地自然日最多一次。只跟进用户授权的事项，没有随机“想你了”消息；最多保存 32 条跟进记录，容量满时轮换一条已结束记录，不删除待执行或结果不明的事项。

插件每 30 秒检查一次。宿主需开放 `plugins.entries.xiaonuan-soul.allow_gateway_injection: true`，且当前工具调用能取得宿主的持久 session_key；无路由则不能安排，缺少权限或离线则可能无法入队。配置授权由部署者决定，安装器不会修改 config.yaml。跟进在重启后恢复，超过到期时间 48 小时则 expired。免打扰期间延后，宿主明确拒绝时每 5 分钟重试，最多 3 次；结果不明时不自动重发。

状态 pending 表示等待；dispatching 表示已取得发送权（进程中断后可能保持该状态，需人工核对）；queued 只表示宿主接受；uncertain 表示调用结果不明；failed、expired、cancelled 表示失败、过期或取消。已提交的联系无法撤回，取消会明确失败。注入和用户取消之间以文件锁取得发送权的先后为准。宿主自身排队后何时实际送达不受插件控制，免打扰约束的是插件提交时刻。

安装后应检查工具是否出现在模型工具列表，使用明确授权的测试事项验证目标会话。插件卸载时停止并回收后台检查线程；不需要额外 systemd 跟进服务。

## 衰减与每日反思

P 范围为 [-1, 1]，A、D 为 [0, 1]。基线为 P=0.5、A=0.2、D=0.6。经过 h 小时后，`V = baseline + (V - baseline) * 0.95 ** h`；纯任务不额外改变心情。每小时定时器和状态读取均应用实际经过时间的衰减。

每日北京时间 02:00 的定时器统计过去 14 个完整自然日，排除当天、纯任务、重复事件和缺失用户情绪估计的旧轨迹；先计算每日均值，再对各天等权平均。

情绪统计保留用于检查，不再驱动亲和度或神经质变化。有效人格始终使用固定基准；旧 personality_drift 保留并每日向零移动最多 0.01，不重置用户文件。回应方式仅根据用户明确表达的偏好更新。

这是一套确定性的模拟参数反思，不是心理治疗。基准文件不修改，同一日期重跑不重复累计；状态提交后反思输出中断，重跑可以补齐报告。

## 检查与停用

根项目 `mcp-server/` 中的 npm test 使用隔离合成数据检查引擎、MCP、状态、反思、陪伴工具、安装和维护入口。companion-check.py 覆盖跨会话／重启记忆、更正与遗忘、近期对话、偏好与任务优先级、用户隔离、跟进边界、并发、失败与卸载，以及 30 个模拟日的人格稳定性。每日检查中的 ValueError、JSONDecodeError 日志来自故意损坏的测试输入。这些检查验证控制逻辑，不证明真实模型已经达到伴侣级质量。

真实模型验收还应连续多轮观察：能否正确理解“只想倾听”的委婉表达；纠正误解后是否持续使用新事实；相似低落场景是否避免重复安慰；跨会话是否正确检索而不编造经历；拒绝跟进后是否停止；连续负面表达是否仍保持稳定、真实、尊重边界。每项记录输入、实际回复和失败原因，不能只给主观总分。

停用命令在部署主机执行：

```bash
hermes plugins disable xiaonuan-soul
systemctl --user disable --now xiaonuan-soul-decay.timer xiaonuan-soul-reflection.timer
systemctl --user restart hermes-gateway.service
```

停用保留状态。已安装版本不会自动从项目更新，需要重跑安装器及启用流程。Hermes 接口核对版本为 38880bd2f1e90dbc9a1aeec03af62539ee64719a；工具注册、卸载与消息注入依据 [PluginContext 源码](https://github.com/NousResearch/hermes-agent/blob/38880bd2f1e90dbc9a1aeec03af62539ee64719a/hermes_cli/plugins.py)，工具 session_id 由宿主 [model_tools.py](https://github.com/NousResearch/hermes-agent/blob/38880bd2f1e90dbc9a1aeec03af62539ee64719a/model_tools.py) 注入。其他版本应核对兼容性。
