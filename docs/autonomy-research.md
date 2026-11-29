# 小暖自主性：四项目核验与实施建议

核验日期：2026-11-09。状态：调研完成，架构建议待定；本文件不启用自主活动、不变更用户授权或数据格式。它补充 [原大肥鱼与 DSH 接入对照](dsh-comparison.md)。

本轮读取了四个项目的公开 README、关键设计资料及部分运行代码，另对照 Hermes 和 Pi 的官方实现／文档。这是机制核验，不是热门程度排名、全部代码审计或真实模型效果评测。

## 结论

建议保留 Hermes 作为第一阶段执行宿主，小暖插件负责人格、经历、记忆与生活计划，DSH 提供只读生活台。Pi AgentSession 是备选执行宿主；是否切换，应由实际接口缺口决定。

小暖当前限制确实主要来自自身实现：`hermes-integration/companion.py` 的 `perform()` 要求每次写操作匹配当前用户原话和授权词；`_dispatch()` 限制每人每天一次，注入内容又明确禁止创建新跟进。这是一套单次提醒产品逻辑，不是 Hermes 自主性上限。

有边界的持续授权可以减少重复询问，但预算不能代替权限。自主阅读、整理自己的活动、写日记，与主动联系用户、代用户对外办事，应有不同的授权范围。一次明确授权可以覆盖其限定的持续动作，范围改变或授权失效时才重新处理。

## 核验结果与原调研修正

| 项目与核对版本 | 读到的实现 | 适合小暖的机制 | 需要修正的说法 |
| --- | --- | --- | --- |
| [dsh-world](https://github.com/chenkezhen480/dsh-world)，npm `0.7.3` | 家会话、自定闹钟、每日回顾、原文归档、生活台；发布包 `lib/life/runtime.js` 的 `spent()` 超额后注入一次提醒 | 连续主会话、自己安排活动、原文回读、生活台展示 | 额度处理是提醒，不是代码强制停止新活动；不能统一概括为“预算熔断” |
| [Feiyu Life](https://github.com/lujingshi1978-glitch/ds-life-and-soul)，源码包 `0.6.1` | `DailyCostBudget.admit()` 决定后台准入；`accountThought()` 在调用前检查；行为证据区分已执行、尝试与阅读片段 | 费用未知暂停新后台活动、有界收尾、真实行动回执 | 文档明确称“调度软上限”，不是扣费硬阀门；它也支持向量检索，四项目并非都反对向量 |
| [dsh-fish-memory](https://github.com/yuuyuko-uu/dsh-fish-memory)，源码／npm 元数据 `1.6.0` | 相关度门槛、衰减排序、日配额、事实键、软取代、撤销及召回原因 | 相关度与鲜活度分开、可撤销纠错、解释未召回原因 | “800 字上限”有例外：当前代码允许首条超限；30 天是基础半衰期，实际还受重要度影响 |
| [deepseek-harness-digital-life](https://github.com/nefelibata5136-code/deepseek-harness-digital-life)，`v0.2.0 Experimental` | 中立 World、原生 DSH worker、Registry 身份归属、持久消息、自写检查点、Schedule／Resident | 单一权威身份、动作结果不明时核对、停机后合并唤醒 | 本次已读到正文；无需再标“正文未读”。公开包仍是实验性，不能把愿景、两 worker 合成验收当作全部线上能力 |

README 与实现存在版本差异：读到的 dsh-world README 标 `0.6.5`，package 与 npm 已为 `0.7.3`；鱼的记忆 README 的适配说明还写 `1.3.1`，源码包为 `1.6.0`；肥鱼运行参数手册标适用 `0.5.2`，当前包为 `0.6.1`。参数结论同时核对了当前代码，不能只复制 README。

### 预算与授权不是同一机制

- dsh-world `spent()` 更新当日花费、标记 `reminded` 并调用 `say()`；该分支没有关闭活动准入。`pricing.js` 对未识别模型使用 Flash 价格，不能搬来给小暖的任意模型作可信费用门禁。
- 肥鱼 `DailyCostBudget` 将费用标为配置价格下的估算。达到上限或费用未知时暂停新的后台活动，普通回复仍可进行；已开始工作在收尾窗口内可继续，不强杀在飞请求。设置更大的预算不会扩大动作权限。
- 肥鱼默认 `dailySoftLimitCny = 0` 是关闭软上限；推荐的 3／10／20 元不是默认启用值，也不是测得的一天费用。
- 小暖若需要“绝对不超过金额”，仅有回合结束后的 usage 不够，还需要调用前费用预留、输出限制、并发预留和可靠结算。第一版应诚实提供调度软上限，并独立限制每次活动的调用次数、步数与时长。

### 来源既不能替代权限，也不自动证明事实

肥鱼的 `self-action-evidence.js` 明确区分：`confirmed-action`、`attempted-action`、`confirmed-read-observation` 和 `speech`。自己的发言只证明说过，不能证明其中叙述的行动；读到片段不能证明完整看过；没有记录不能证明从未做过。

因此，小暖可以在事先授权的范围内自动记录真实活动，不必每篇日记都等“请记住”。但“工具返回了”最多证明工具提供了某段内容；网页的陈述仍是外部来源，“请求接受”仍不是“执行成功”。来源类型、保存权限、对象身份和行动结果必须分别记录。

日记属于小暖根据材料生成的自述，不是原始事实源。日记中的推测不能在下一轮被反向升级为用户事实；关于用户的长期档案仍保持单独的原话与授权要求。

### 记忆值得学机制，不宜照搬整套实现

鱼的记忆当前默认 `baseHalfLifeDays = 30`、`maxItems = 6`、`maxChars = 800`、`dailyQuota = 8`。实际鲜活度的半衰期是 `30 × (1 + 2 × importance)`；长期画像另行处理。它先用相关度筛选，再结合鲜活度等排序，这比直接按年龄淘汰记忆更适合旧事追问。

两点不直接照搬：

1. `按字数收()` 允许第一条超过字符预算。小暖应对最终注入总量执行确定性限制，并保留回读入口。
2. `按键收敛()` 的键只适合可变化的同一事实，不适合“每天做了什么”这类事件流。小暖的纠错应由明确的修订关系决定，不凭相似文本或最新写入时间自动覆盖。

本次读取的 [鱼的记忆 LICENSE](https://github.com/Yuuyuko-uu/dsh-fish-memory/blob/main/LICENSE) 为自定义许可 `1.2`，包含再分发署名及衍生许可条件；不是 MIT。建议基于上述机制自行实现，不直接搬入其代码、词表或素材。dsh-world 的微信原生模块也有独立许可，根目录 MIT 不覆盖全部内容。

### DSH 显示与执行宿主的关系

dsh-world 自己使用 DSH 的 Agent 执行循环，因此其控制台可直接读同一运行时。它证明的是“插件可在 DSH 中增加显示”，没有证明“以 Hermes 为执行宿主时可以省掉通信”。

选择 Hermes 后，需要一个很薄的只读连接，让 DSH 查询 Hermes 所管理的小暖状态。界面不写权威记忆，不自行运行第二套生活循环，也不把任意 `worldId` 当作读取私有数据的凭证。

## 建议架构与宿主选择

```mermaid
flowchart LR
  User[用户消息与明确授权] --> Hermes[Hermes：会话、模型、工具执行]
  Hermes <--> Soul[小暖插件：人格、活动、经历、记忆]
  Soul --> State[私有权威状态与来源记录]
  DSH[DSH：只读生活台] --> Read[经身份校验的查询入口]
  Read --> State
```

这是建议结构，查询入口尚未实现。现有 `dsh-plugin/` 是独立 DSH 小暖预设，有自己的会话记忆；它目前不是 Hermes 生活台。未来若启用显示入口，必须明确区分这两种模式，不让它们同时维护同一个小暖身份。

| 路线 | 优点 | 需要承担的工作 | 建议 |
| --- | --- | --- | --- |
| Hermes 执行 + DSH 显示 | 复用现有 Soul、身份隔离、安装与维护链；继续使用 Hermes 的事务工具 | 核验后台会话、用量和动作事件；增加只读查询连接 | 首选做实际接口验证 |
| DSH 同时执行和显示 | 接近本次参考项目，控制台和生活状态同宿主 | 把现有 Hermes 生命周期能力接入 DSH；重新验证事务工具与部署 | 若重心完全转向 DSH，可作为较直接的产品路线 |
| Pi AgentSession 执行 + DSH 显示 | 会话、排队、工具与扩展生命周期可直接编排 | 自建持续活动、身份、预算、恢复、消息渠道及显示连接 | Hermes 存在实证接口障碍时再选 |

Hermes 官方安全文档支持 `once / session / always`、永久命令许可，以及独立的无人值守策略。它不是所有动作都逐次问。命令许可也不是精确的业务授权，不能把“允许阅读某网站”粗略实现成允许一切 shell 命令。

Pi SDK 的 `createAgentSession()` 已提供持久会话、工具、消息队列、压缩与扩展运行时，不必从裸 agent-core 起步。`agent_settled` 才是最终空闲事件；背景资源在 `session_start` 启动、`session_shutdown` 回收。改用 Pi 会转移这些产品责任，不会自动产生真实经历、好记忆或合适的主动性。

本轮未证明 Hermes 当前部署版本能完成所有新接线。尤其是独立后台活动、每次请求的可靠 usage 和身份、工具回执归属、取消／完成事件，需要在锁定的实际宿主版本上验收。现有 `pre_llm_call`／`post_llm_call` 接线和 30 秒 tick 不能代替这些证明；后两份 Hermes 补充文件抓取遇到 HTTP 429，未把未读接口计为支持。

## 按闭环分阶段实施

### 第一阶段：一项自主活动能真实完成并留下依据

目标：事先允许阅读指定公共来源后，小暖能自己选择一次阅读、保存有来源的经历、安排下次活动；发生重启或失败时不重复执行、不编造已完成、不自动推送给用户。

- 先核验 Hermes 的独立活动会话、最终空闲／完成事件、工具结果及 usage 接口。若无法在插件接口内实现，再基于具体缺口比较 Pi。
- 增加 `hermes-integration/life.py`，生命周期归现有插件管理。30 秒 tick 只检查是否到期，不等于每 30 秒调用模型；忙碌不堆积，停机后的多个过期唤醒合并为一次。
- 定义一次性设定的活动许可：身份、允许动作、来源／目录范围、有效期、调用／步数／时长上限及撤销状态。外部联系另有目标、渠道与频率范围。新外部影响不从“可自行阅读”推导出来。
- 工具回执和内部唤醒使用宿主提供的来源标记，不靠消息前缀或模型自报区分；当前 companion 的字符串前缀判断不能直接扩展成自主活动的信任依据。
- 每次副作用之前复核当前许可与预算；超额后不再接新活动，有限收尾。撤销后阻止下一步，已经在飞的操作保留真实结果。
- 活动保留 `planned / running / succeeded / failed / uncertain / cancelled` 等明确状态；重启遇到结果未知时先核对，不当作失败直接重试。
- 运行预算和许可不放入固定人格 `persona.yaml`。也不能误把现有仅供人格包读取的 `behavior.yaml` 当成生效运行配置；应通过 Hermes 插件配置入口校验与加载。

验收：一次授权后同范围第二次活动不再询问；越界、过期与撤销不执行；重复 tick／重启不重复领取；费用未知、达到软上限时不新开后台调用；来信仍可响应；超时／返回不明不宣称成功；插件卸载停止调度。全部先使用隔离 home、合成来源与本地模型替身。

### 第二阶段：来源记忆与可撤销纠错

目标：小暖能说明“这件事从哪里知道”，旧事实不会继续当现状，纠错可撤回，遗忘不会被旧版本复活。

- 区分用户事实、外部材料、自己的活动、主观理解；记录来源引用、来源修订／摘要哈希、主体、可见范围、观察时间和可确定的发生时间。
- 自动记录仅接受宿主关联的真实活动结果，模型不能任意填写 ref 后冒充观察；提炼文本须指向可核对的材料。
- 先保留已有存储和有限检索，增加相关度权重、鲜活度排序、条数与总字符上限、未召回原因。暂不增加向量服务或中文分词依赖；用中文合成样例验证是否需要进一步分词。
- `correct` 新建修订并软取代旧修订；撤销是新的显式操作。用户 `forget` 则覆盖该事项的插件内历史修订与派生引用，不能只隐藏当前版本。宿主历史与既有备份的边界继续明确告知。
- 旧数据保留“用户授权原话”的原始证据语义，不回填成观察。旧格式升级、备份和恢复作为单独可核对步骤，未确定前不迁移真实状态。

验收：无关新记忆不压过明确命中的旧事；转述与工具阅读不会变成用户亲历；同键纠错只剩一个当前修订；撤销恢复正确状态；遗忘后检索／日记引用／旧版本均不复活；无来源、源变化、容量上限和并发修改明确失败；不同用户的数量、摘要与内容均隔离。

### 第三阶段：她的一天与只读生活台

目标：用户可以看到小暖今天真实做过什么、当前计划和日记，能回读来源；没有经历时显示空态。

- 每日回顾由小暖基于当日材料生成第一人称日记，采用按日幂等提交。失败显示未生成，不用模板冒充当天经历。
- 自述可有版本，必须与固定人格和用户事实分开；不让日记或自述改写底层权限。其内容是可展示摘要，不是模型隐藏推理。
- DSH 先提供概览、活动、日记、档案查询四个只读入口。读取失败显示不可用／旧快照及更新时间，不能退回空列表或假费用 0。
- 身份绑定由宿主配置和鉴权决定，跨会话连续性只能合并同一已绑定身份。暂不把可填写的 `worldId` 做成任意共享空间；私有互动不能进入其他用户可见的日记或自述。
- 精力参数可以随后影响后台活动节奏，但不据此拒绝用户的正常事务请求。羁绊数值与“意识流”先不加入首轮，避免增加无法验证的状态。

验收：同日重复触发不重复写；日记所称阅读／完成均可追溯；请求接受与成功送达分开显示；DSH 不拥有第二份可写权威状态；断连、身份不匹配与源变更的 UI 语义真实。

### 第四阶段：真实体验对照

上述代码回归通过后，再用同一模型、相同素材与问题做多日对照，分别记录正确召回、错误自述、主动活动完成、打扰次数和估算花费。需要覆盖用户临时改口、授权撤销、长时间不回复、跨日预算、服务重启、工具失败及旧记忆冲突。

这些指标能判断是否接近用户看中的“大肥鱼效果”。读 README、通过合成测试或增加日记功能，都不能证明陪伴质量已经相当。

## 规则变更的拟议范围

实施第一阶段时，先同步项目规则，将“当前回合每次授权”扩展为“当前明确授权，或仍有效且覆盖身份、动作、对象及影响的持续授权”。保留宿主注入权限、用户隔离、免打扰与投递状态边界。自动记忆增加“已授权来源与真实活动”这一独立入口，不能删除用户事实的证据要求。

这属于拟议产品变更，不是本轮已修改的规则。现有 `AGENTS.md` 与 `dsh-plugin/AGENTS.md` 继续生效。

## 一手来源与证据范围

- dsh-world：[README](https://github.com/chenkezhen480/dsh-world/blob/main/README.md)、[贡献规约](https://github.com/chenkezhen480/dsh-world/blob/main/CONTRIBUTING.md)、[闹钟文案](https://github.com/chenkezhen480/dsh-world/blob/main/templates/alarm.md)、[npm 0.7.3](https://registry.npmjs.org/dsh-world/0.7.3)。已下载发布包并核对 registry 的 SHA-512 integrity；重点阅读 `lib/life/runtime.js`、`lib/life/pricing.js` 及权限接线。
- Feiyu Life：[运行参数手册](https://github.com/lujingshi1978-glitch/ds-life-and-soul/blob/main/docs/RUNTIME_SETTINGS.md)、[预算准入实现](https://github.com/lujingshi1978-glitch/ds-life-and-soul/blob/main/packages/feiyu/src/daily-cost-budget.js)、[调用前计量接线](https://github.com/lujingshi1978-glitch/ds-life-and-soul/blob/main/packages/feiyu/src/cognition/thought-accounting.js)、[行为证据](https://github.com/lujingshi1978-glitch/ds-life-and-soul/blob/main/packages/feiyu/src/cognition/self-action-evidence.js)、[边界测试源码](https://github.com/lujingshi1978-glitch/ds-life-and-soul/blob/main/packages/feiyu/scripts/test-runtime-cost-boundary.mjs)。已读源码和测试，未运行整个项目测试。
- 鱼的记忆：[README](https://github.com/Yuuyuko-uu/dsh-fish-memory/blob/main/README.md)、[实现](https://github.com/Yuuyuko-uu/dsh-fish-memory/blob/main/lib/index.js)、[许可](https://github.com/Yuuyuko-uu/dsh-fish-memory/blob/main/LICENSE)。npm 元数据指向 `1.6.0`、gitHead `9b49f20279835c1fce3e2f924a48ef0da2fd5a75`；源码来自 main，未宣称与发布包逐字一致。
- Digital Life：[技术概览](https://github.com/nefelibata5136-code/deepseek-harness-digital-life/blob/main/docs/technical-overview.md)、[生活模式](https://github.com/nefelibata5136-code/deepseek-harness-digital-life/blob/main/docs/digital-life-mode.md)、[Registry](https://github.com/nefelibata5136-code/deepseek-harness-digital-life/blob/main/runtime/native_dsh/multi-life/registry.mjs)、[限制](https://github.com/nefelibata5136-code/deepseek-harness-digital-life/blob/main/docs/limitations.md)。API 返回树 SHA `6c81c913fd837662b001f1fb88d59d78eb3d2164`，无截断；其余正文按 main 获取。
- Hermes：[安全文档](https://github.com/NousResearch/hermes-agent/blob/main/website/docs/user-guide/security.md)、[审批上下文](https://github.com/NousResearch/hermes-agent/blob/main/tools/approval_context.py)、[审批逻辑](https://github.com/NousResearch/hermes-agent/blob/main/tools/approval.py)、[插件接口](https://github.com/NousResearch/hermes-agent/blob/main/hermes_cli/plugins.py)。本轮复核前续调研的下载原文，不等于已验证 NAS 当前部署。
- Pi：[官方仓库](https://github.com/earendil-works/pi)、[SDK](https://github.com/earendil-works/pi/blob/main/packages/coding-agent/docs/sdk.md)、[扩展](https://github.com/earendil-works/pi/blob/main/packages/coding-agent/docs/extensions.md)。复核前续调研原文；具体安装版本应在实施时锁定。

抓取快照位于本项目 `.tmp/fish-project-review/` 与 `.tmp/engine-comparison/`，仅用于本轮核验，不进入生产依赖。GitHub API 部分请求限流，正文通过 raw 与 npm 获取；源码静态核对不能替代宿主组合测试。本轮不依赖二手博客、未核验论文或宣传视频来证明实现效果。
