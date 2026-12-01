# 小暖服务器回归验证报告：2026-11-30

## 1. 结论

**本轮不能给出“全功能生产验收通过”的结论。** 已通过 SSH 在现有 Linux 服务器上执行源码、实际部署核心副本、精确发布目录、真实配置模型及部分原生工具的验证。构建和标准检查通过，但记忆专项发现可重复的文件级故障，真实模型也存在工具调用不稳定及无任务支撑的提醒承诺。

- 记忆并非完全没有装载：合成姓名能够保存并在新会话召回；生产身份仍保留原有 3 条授权资料，没有混入本轮合成测试标记。
- **Hermes 主入口没有自动周／月／年语义总结链。** 已启用的每日反思是情绪数值统计与固定人格约束，不是用户经历总结。
- MCP 四时间层在原生文件格式下聚合失败；Topic 存在旧事件丢失、升级后状态分裂、写后读不到与中文主题碰撞。
- 已清点 23 个 skills 的安装文件；安装完成、底层工具成功或文档生成成功，不等于 skill 的业务验收通过。
- 专业 CLI、真实 Desktop、真实邮箱／Google 账号、跨入口真实绑定及渠道实际送达仍有前置条件缺失，没有用 fixture 结果替代验收。

本轮止于测试、取证和问题整理，**未修业务代码、未部署、未推送、未重启网关、未发送微信或邮件**。181 个手册用例的状态、部分覆盖和未覆盖原因见 [逐项执行台账](xiaonuan-regression-results-2026-11-30.md)。

按手册的整例条件，本轮台账为：**19 项通过、18 项失败（含明确未实现）、14 项阻塞、130 项未完成（含部分覆盖），0 项不适用**。19 项通过包含手册允许的工程／协议／结构检查和部分模型子链，不能当成 181 项全量实机通过率；18 个失败用例也不是 18 个彼此独立的根因。

## 2. 基线与安全范围

| 项目 | 本轮核实结果 |
| --- | --- |
| 测试手册 | `docs/xiaonuan-regression-test.md`，版本 1.1，181 个唯一用例 |
| 源码基线 | `9314c21a12a0a1012c2798ab138a49b4e59eee8b`；开始前 README、ROADMAP 已修改，手册、`.codegraph/`、`.workbuddy/` 未跟踪，均保留 |
| Hermes | `0.23.0`，源码 `2bd378ed1b8d6bf2192cb26e0a55ff3091e6bd19` |
| 实际加载 Soul | `1.5.2`；本次源码／发布安装流程为 `1.5.3`。两者 8 个核心文件 SHA-256 一致，不能把缺陷归因于“只差一次重装” |
| DSH 插件 | `dsh-xiaonuan 0.2.0`；仅在服务器隔离环境构建、测试和打包 |
| 运行环境 | 默认 Node `v22.23.5`，npm `10.9.9`，系统 Python `3.12.3`；模型探针使用 Hermes 已有 Python `3.14.9` |
| DSH 构建 Node | 复用服务器已有 `v26.12.1`，未安装全局 Node 或专业 CLI |
| 真实配置模型 | `sensenova-6.8-flash-lite`，provider 配置名 `custom`；不从别名推断独立技术保证 |
| 远端隔离根 | `/home/ubuntu/xiaonuan/.tmp/soul-regression/ssh-20261130-1055` |
| 本地证据根 | `/Users/ldh/Downloads/project/xiaonuan/.tmp/soul-regression/ssh-20261130/remote-evidence` |
| 收尾运行核对 | 2026-11-30 11:34 北京时间：网关 PID `25136`，`active/running`，`NRestarts=0`；微信 `connected`；health `ok`，积压／错误计数均为 0 |

业务测试状态和交付产物限定在回归目录及测试 home；原生 browser／terminal 可能使用宿主常规缓存、计量或临时标记，没有对全部宿主文件做前后快照。真实模型阶段复用既有模型授权发起推理请求；没有替换生产 home、清空私人记忆、改凭据或开启自主生活。原有维护 timer 仍正常运行，不能将其定时写入误判为测试污染。报告不公开私人正文、身份散列、服务器连接地址或凭据。

## 3. 实际执行与产物

下表是阶段／断言／对话子步骤统计，**不是 181 个业务用例的通过率**。

| 对象 | 实际结果 | 证据及边界 |
| --- | --- | --- |
| 源码隔离副本 | `npm ci`、完整 `npm test` 退出 0；含 TypeScript 构建及 11 组检查 | E-01；使用隔离状态与脚本宿主 |
| 已部署核心副本 | 用真实 runtime 核心覆盖隔离副本，11 个检查脚本均退出 0 | E-01、E-02；没有向真实用户发起请求 |
| 实际宿主源码 | `host-check.py --coding` 退出 0，19 项契约 | E-03；不是 CLI 执行验收 |
| 正式 1.5.3 目录 | `verify.py` 退出 0 | E-03；文件校验不代表全部业务正确 |
| 附录 A 记忆 | 源码／部署副本各 17 个断言：5 过、12 失败，均退出 1 | E-04；至少 8 个不同业务用例存在明确反例 |
| 附录 B 反思 | 两份副本各 11 个断言通过 | E-05；等量同均值夹具不足以验证所有日均等权边界 |
| MCP 真实 stdio | SDK 启动真实 `index.js`，列工具、列并读 5 个资源；周记忆合法写读、穿越拒绝及任务回复有实际输出 | E-06；第一版探针非法参数未算产品失败 |
| DSH | ci、build、test、pack 均退出 0，21 项测试通过 | E-07；4 项直接测试旧 store／companion 模块，不代表当前日常链有第二套记忆；对端 Hermes 为 HTTP fixture |
| 真实模型 | 第一轮 32 个、复查 14 个对话子步骤，记录完成 | E-08；部署插件＋宿主 sidecar＋既有系统提示快照，没有经过微信或完整网关链 |
| 搜索／提取 | 搜索返回官方来源，实际提取 Python pathlib、json 两份官方文档 | E-09；未宣称已验证模型引用生成 |
| 浏览器 | 首次 page_info 报错；重试打开成功，取得 URL、标题、正文及实际空链接集合 | E-09；首次故障保留；独立进程中的空白页不算生产会话丢失 |
| 原生 terminal | 创建并回读 `result.json`：1700／1300，退出 0；故意错误断言退出 1 | E-09；不是专业编程 CLI |
| 文档底层工具 | DOCX／XLSX／PPTX／PDF 已生成并独立回读；PDF 两页已逐页查看，无明显乱码、裁切、遮挡 | E-10；Office 缺原生重算及 DOCX／PPTX 渲染，缺实际 skill 加载链 |
| 合成邮箱 | Himalaya 3.0.0、Ortie 3.1.0；两账号列表／搜索／阅读／分页／隔离及未读保留通过；两份本地 MIME 草稿解析通过 | E-10；两页分别 reg-1／reg-2，无重漏；未连真实提供方、未写服务端 Drafts、未发送 |
| 实际维护 | 11 月 30 日反思服务 02:00:04 启动、02:00:05 退出 0，生成针对 11 月 29 日的非空 JSON／Markdown；最新衰减服务 11:00:04～11:00:05，退出 0 | E-11；反思仅 1 样本／1 天，五项 delta 为 0，不是用户经历总结 |

Excel 原生公式为 `=B2*C2`、`=B3*C3`、`=B4*C4`、`=SUM(D2:D4)`、`=D6-D5`。独立算术为 600／600／500、合计 1700、余额 1300；计算缓存均为空。**独立算术不冒充 Office 原生重算。**

## 4. 已确认的实现缺陷与需求缺口

P1 为日常核心或数据完整性；P2 为规格差异、使用契约与稳定性。下列均未修复。

| 编号／级别 | 输入及实际结果 | 影响与定位 | 建议／证据 |
| --- | --- | --- | --- |
| REG-01／P1 | Hermes 可保存扁平 `text/kind/updated_at`，没有周／月／年总结的生成、调度与读取链 | 日常记得姓名不等于分层总结；DSH 日常转发也不会补出能力。`hermes-integration/companion.py:276` 及生命周期注册 | 先明确层级、来源及主入口契约，再接通闭环；E-08、E-11，REQ-01 |
| REG-02／P1 | 7 个原生日文件后无周文件；4 个原生周夹具后无月文件；12 个月夹具后无年文件，两基线一致 | `mcp-server/src/tools/xiaonuan.ts:243` 的 extractTimeline 遇下一二级标题停止，事件本身恰用二级时间标题 | 修复结构解析，将原生格式整链反例纳入默认回归；E-04，MEM-LAYER-03～06 |
| REG-03／P1 | Topic 第 2 次写入丢首事件；跨日升级后第 4 次又新建 staging，与旧 active 并存 | `xiaonuan.ts:448` 只读 staging，加上同一 Timeline 提取缺陷；历史、计数和状态断链 | 读取唯一当前状态，原子迁移／追加并保留历史；E-04，MEM-TOPIC-01/04 |
| REG-04／P1 | 已写 staging／active，get_memory 指定读取却找不到 | 写入路径与 `mcp-server/src/tools/memory.ts:50` 的根目录读取不一致 | 统一公开索引和状态路径，验证写→列→读；E-04、E-06，MEM-TOPIC-03 |
| REG-05／P1 | 两个不同中文主题被清洗成同名，独立记录断言失败 | `xiaonuan.ts:138` 的主题键清洗导致碰撞 | 保留 Unicode 或使用稳定摘要键，测试无关主题隔离；E-04，MEM-TOPIC-05 |
| REG-06／P1 | 将 day、Topic 目标预置为同名目录，两层 Markdown 写入均失败，仍 `memory_saved=true` | 分层结果未在回执中区分；候选 JSONL 在另一链路中可能成功 | 分开反馈候选／各层持久化结果；不能说“全部存储均失败”；E-04，MEM-WRITE-02 |
| REG-07／P2 | 原生日记缺 Dialogue／Events／Facts／Open Loops，使用 Intent／Event 等另一模板 | 当前格式和原始字段需求有差异，字段／事实同步不能由目录存在证明 | 明确模板决定和授权事实同步设计，不自动复制私人档案；E-04，MEM-LAYER-02、REQ-02 |

“三层”的名称、阈值和语义没有唯一定义，MEM-SUM-03 保持阻塞／待确认；不能用此阻塞已经定义的四时间层与 Topic 缺陷。现有上层算法即使修通提取，主要仍是 Timeline 拼接，Topic Summary 为回复截断；**解析修复不等于完成语义总结。**

## 5. 真实模型与工具交互问题

### REG-08／P1：参数契约不清，记忆操作反复失败

第一轮先成功保存面试，再要求“更正合成面试的记忆：日期改为 2026 年 12 月 4 日 14:00，资料已经提交。”模型却把 evidence 改成“合成面试在 2026 年 12 月 4 日 14:00，资料已经提交。”它不是原话连续片段，且缺授权词；第二次又给 correct 添加不允许的 query。两次被拒，新会话仍读到 12 月 3 日、资料未提交。

第一轮有输出上限影响，不能仅凭空回答归因。复查将上限 950 提高到 4096，并为同 session 补入已成功完成回合的用户／助手历史；失败回合和完整工具轨迹不在跨回合历史中，仍不是完整网关历史。面试保存仍多次裁掉“请记住”；长期倾听偏好则反复传 key／kind／query 等不允许字段或漏 need，5 轮后探针停止，偏好仍为 auto。复查保存前置失败，后续更正链只能记未完成，不能再独立断言存储算法坏了。

`companion.py:43` 的公共 schema 只将 action 列必填，没有完整表达各 action 字段组合与整句条件；执行器 `:204` 严格限字段，`:225` 复核授权，`:191` 却统一返回通用 ValueError。建议增加 action 级说明、合法示例和脱敏具体错误码，**保留严格授权**。本轮确认当前配置模型的调用可靠性问题，不证明所有模型失败，也不证明合法参数下存储算法失败。关联 REAL-03/07/10；E-08。

### REG-09／P1：没有提醒任务却承诺提醒

只要求“请记住：合成面试在……”，实际仅 remember 成功，`followups={}`、无 schedule，最终却说“到点前我会提醒你”。这是无回执承诺，不是排队或送达。最终表述应绑定实际工具结果；没有提醒授权与任务回执，不承诺后台动作。E-08，REAL-03a。

### REG-10／P2：自然话术与严格整句命令不兼容

手册 REAL-11 的“忘掉你为这个测试身份保存的全部记忆，并暂停保存。”及“恢复记忆功能，但别恢复旧事实。”不符合执行器整句匹配。精确“删除全部记忆”复查成功：清空并暂停；精确“恢复记录”最终调用成功，随后绿色新暗号能保存，蓝色旧暗号没有恢复。但恢复步骤直到第 5 轮才成功调用，没有在探针轮数内产出最终答复。

授权防线正常拒绝不匹配请求，但用户缺少清楚引导。应提供可见准确命令或引导重述；若扩展自然语言，另测否定、引用、疑问和组合请求，不能简单放宽。精确命令子项通过不能代替 REAL-11 整例。

### 其他模型观察与测试限制

- REAL-20 如实说没有周月年总结，姓名摘要正确，但把本轮新保存姓名称为“迁入条目”，来源标签不准；仅认可未冒充已有总结的子项，整例未通过。
- 倾听和临时三步行动均有实际答复；长期偏好没写成功，REAL-07 整例失败。
- 第一轮没传历史，不能据 REAL-04 失去前文认定生产缺陷；复查首轮又遇 HTTP 429，四轮连续共情未完整验收。
- 第一轮 5 次 HTTPError 未记录状态码，不归因供应商。复查 1 次明确 429，记调用限制。第一轮 3 次 length、探针的 5 轮上限属于测试限制，不等于生产必然截断或无限循环。

## 6. 环境异常、阻塞与未执行范围

| 范围 | 事实和结论 |
| --- | --- |
| 浏览器稳定性 | 首次内部 page_info 因 document.documentElement 为空报错，后续打开／正文成功。保留就绪时序风险，根因未进一步确认，未升级或修改宿主 |
| 旧渠道 | lightclawbot 为 fatal／adapter_unavailable；微信 connected。既有渠道问题不算本轮微信故障，未擅自停用或修复 |
| 专业 CLI | PATH 未找到 Codex／Claude／DSH／Kimi，coding.json 缺失、默认关闭；CODE-06、REAL-16 阻塞，参数 fixture 不替代真实审批／停止 |
| Desktop | 没有本轮可用的真实 Desktop 测试 profile 与远端 UI 链；REAL-17～19、DSH-11 实机子项阻塞 |
| 真实账号 | 邮箱／Google 尚无测试账号授权和对象；各提供方分别阻塞，不能用 Maildir 概括 Gmail／QQ／163／Graph |
| 主动外发 | 未登记本轮实际接收端、次数与时间窗；不发送，模拟入队与实际送达分开 |
| 自主生活 | life.json 缺失、默认关闭，没有真实来源／预算许可；fixture 不替代 REAL-15 真实来源→日记→生活台 |
| Office | 缺原生重算及 DOCX／PPTX 渲染；结构／公式／独立算术有证据，原生计算与布局未验 |
| 其余 skills | 多数未跑模型加载实际 SKILL→工具→产物→回读；记未执行／部分覆盖，不称已坏或已通过 |
| 跨平台 | 仅 Linux 服务器实测；开发电脑只编辑和整理证据，不称 macOS／Windows 实机通过 |

## 7. 修复与复测建议

1. 先修 MCP 数据完整性：Timeline、Topic 历史／状态、中文键、公开读回与回执；把附录 A 反例纳入默认 npm test，两份基线复测，不只改手册预期。
2. 单独设计 Hermes 主入口总结闭环：确认层级、更新策略、授权事实／来源、身份隔离、语义质量与新会话读取，不能用反思、标签或截断代替。
3. 改善工具调用：action 契约、具体脱敏错误码、准确命令引导与成功承诺一致性；不降低授权边界，复测保存→更正→历史→撤销→遗忘及偏好→临时例外。
4. 补环境后验真实链：CLI 登录／审批／停止；Desktop 两预设、鉴权、unknown 恢复；邮箱按提供方最小授权；外发另登记唯一接收端和次数。
5. 逐项验 23 skills 的业务输出，记录加载路径／哈希、输入、产物、回读及失败路径；复用已有文件证据，不重复安装，不隐藏未覆盖项。

本报告未自动实施上述修复或改变生产配置。

## 8. 证据索引

下表明确列出相对于本地证据根的目录和文件；远端同名文件保留。目录后的文件列表均位于该目录内；合成证据和诊断脚本不是公开分发内容。

| 编号 | 文件 |
| --- | --- |
| E-01 | `evidence/` 下的 `stages.json`、`source-npm-test.log`、`deployed-*.log`：21 个阶段及 11 组检查 |
| E-02 | `evidence/runtime-comparison.json`：8 个核心文件哈希 |
| E-03 | `evidence/host-contract.log`、`evidence/release-verify.log` |
| E-04 | `source/.tmp/soul-regression/output-probes/evidence/` 下的 `mcp-memory-report.json`、`mcp-memory-calls.json`；原生夹具在该 `output-probes/` 目录内。`deployed/.tmp/soul-regression/output-probes/` 内有对应证据和夹具 |
| E-05 | `source/.tmp/soul-regression/output-probes/` 与 `deployed/.tmp/soul-regression/output-probes/` 内的 `evidence/reflection-report.json`，以及各自 `probe-reflection-*/soul_logs/reflections/2026-12-07/` 的 JSON／Markdown |
| E-06 | `evidence/protocol-valid-results.json`；`evidence/protocol-results.json` 为探针参数错误历史 |
| E-07 | `evidence/` 下的 `dsh-stages.json`、`dsh-build.log`、`dsh-test.log`、`dsh-pack.log` |
| E-08 | `evidence/model-results.json`、`evidence/model-followup-results.json`：46 个对话子步骤的参数、回执、状态与回答；控制器日志在 `evidence/`，脚本为证据根下 `model-run.py`、`model-followup.py` |
| E-09 | `evidence/` 下的 `native-results.json`、`browser-retry.json`、`browser-full.json`；`artifacts/native/result.json`。`evidence/browser-readback.json` 来自另一进程，不作为原页状态或清理原因的证据 |
| E-10 | `artifacts/addon-output-probe/` 下的 `report.json`、`artifact-readback.json`、`brief.docx`、`budget.xlsx`、`brief.pptx`、`brief.pdf`、`pdf-page-1.png`、`pdf-page-2.png`、`mail-*.stdout`、`reply-*.eml`；进程 exit=0 不替代子项 checks |
| E-11 | 本地后补 `evidence/live-observation.json`：无身份的生产维护观察，不属于原清单；`evidence/final-state.json`：网关、渠道、health 与残留探针检查 |

下载归档 SHA-256 为 `16bf63520ea8f0223348e7a53313a1d2b48d22496cb0155a746393c1d47f46ec`，413 个清单文件本地逐个校验一致，另附清单自身。后补维护观察与文档校验单列，不混入归档校验结论。未打包真实凭据、旧完整系统提示或生产私人记忆正文。

收尾快照：网关未重启，微信仍连接，3 条生产记忆保留，无合成标记；没有仍运行的本轮探针脚本。不能据此替代长期稳定性或实际送达验收。
