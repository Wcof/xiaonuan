# 小暖回归测试报告 -- 2026-12-01

本轮再次按 [回归手册 v1.1](/Users/ldh/Downloads/project/xiaonuan/docs/xiaonuan-regression-test.md) 执行。基础自动回归、此前 MCP 记忆修复和四层文件链通过；整体功能验收仍未通过。本轮归纳 6 个独立问题，涉及安全包装、Topic 索引、关键词误判、标识保留、身份冷启动和安装互斥。用户关注的“自动分层语义总结”仍未实现。

共 181 项：通过 105 项，失败 14 项，阻塞／待确认 62 项，部分执行待补 0 项；不适用 0 项。 详见 [181 项台账](/Users/ldh/Downloads/project/xiaonuan/docs/xiaonuan-regression-results-2026-12-01.md)。用例数量与脚本断言数不能相加，也不代表上线通过率。

失败项包含同一问题影响的多个用例及未实现需求，不能将失败用例数当作独立 bug 数。阻塞项中也包含旧手册与当前行为的合同差异，不能全部归因为环境不足。

## 1. 基线与范围

- 开始：2026-12-01 21:05；汇总：2026-12-01 21:52，北京时间。400 日序列和未来日期是合成时钟，不是实际经历。
- 源码：HEAD `9314c21a12a0a1012c2798ab138a49b4e59eee8b` 加执行前未提交的 1.5.4 变更；精确文件 SHA-256／工作区状态／构建哈希已保存，不能只用 HEAD 代表基线。
- Node 24.22.3 复用本机现成运行时，仅用于子进程 PATH；npm 10.9.8、Python 3.9.6、Asia/Shanghai。Desktop 元数据为 0.2.2-rc.5，DSH 插件 0.2.0。
- 仅使用合成人格／身份和隔离 HOME。未改业务代码、真实运行资料或 Desktop profile，未部署、启动服务、发送消息、提交或推送。
- 本机未找到 Hermes 执行入口。本轮未验收真实模型、渠道、专业 CLI 登录／审批／停止、Desktop 实际页面和 23 项 skills 的业务产物；昨天的服务器／模型结论没有复用为本轮通过。

基线见 [E01](/Users/ldh/Downloads/project/xiaonuan/.tmp/soul-regression/run-8Z1oLa/evidence/baseline.json)，探针与执行器见 [控制目录](/Users/ldh/Downloads/project/xiaonuan/.tmp/soul-regression/retest-20261201-0oxs9rtr)。

## 2. 实际执行结果

| 检查 | 本轮输出 | 证据及边界 |
| --- | --- | --- |
| MCP ci／完整 npm test | 退出 0，构建＋13 组脚本通过 | [日志](/Users/ldh/Downloads/project/xiaonuan/.tmp/soul-regression/run-8Z1oLa/evidence/mcp-hermes.log)，含新增 time layers 与 Topic |
| DSH ci／build／test／pack | 全部退出 0，21 tests 全过，0 skip | [阶段记录](/Users/ldh/Downloads/project/xiaonuan/.tmp/soul-regression/run-8Z1oLa/evidence/automatic.json)、[日志](/Users/ldh/Downloads/project/xiaonuan/.tmp/soul-regression/run-8Z1oLa/evidence/dsh-test.log)，组件／HTTP 配合 fixture |
| 手册原附录 A | 17／17 | [结果](/Users/ldh/Downloads/project/xiaonuan/.tmp/soul-regression/run-8Z1oLa/evidence/mcp-memory-report.json)，原断言未改 |
| 手册原附录 B | 11／11 | [结果](/Users/ldh/Downloads/project/xiaonuan/.tmp/soul-regression/run-8Z1oLa/evidence/reflection-report.json)，JSON／Markdown 已回读 |
| 新增 MCP stdio | 59 检查，48 过／11 原始不匹配 | [汇总](/Users/ldh/Downloads/project/xiaonuan/.tmp/soul-regression/run-8Z1oLa/evidence/protocol-report.json)、[请求响应](/Users/ldh/Downloads/project/xiaonuan/.tmp/soul-regression/run-8Z1oLa/evidence/protocol-exchanges.json)，含前置条件／手册差异，不能称 11 个新产品缺陷 |
| 引擎／handler 补测 | 75 检查，73 过／2 失败 | [结果](/Users/ldh/Downloads/project/xiaonuan/.tmp/soul-regression/run-8Z1oLa/evidence/supplemental-report.json)，失败为危机任务分支与技术否定误判 |
| Hermes／life 产物留存 | 重跑通过，279 个 hooks／工具返回，52 个夹具根 | [companion](/Users/ldh/Downloads/project/xiaonuan/.tmp/soul-regression/run-8Z1oLa/evidence/companion-check.py.outputs.json)、[life](/Users/ldh/Downloads/project/xiaonuan/.tmp/soul-regression/run-8Z1oLa/evidence/life-check.py.outputs.json)，无真实供应商／渠道 |
| 产物／管理命令回读 | 18 项通过 | [记录](/Users/ldh/Downloads/project/xiaonuan/.tmp/soul-regression/run-8Z1oLa/evidence/artifact-audit.json)，health／日记引用／反思与 life 管理 |
| 心跳／补充隐私 | 5 项中 4 过／1 失败 | [记录](/Users/ldh/Downloads/project/xiaonuan/.tmp/soul-regression/run-8Z1oLa/evidence/final-evidence-checks.json)，原样 user_id 违反手册预期 |
| 初始化／记忆／回合边界 | 23／23 | [记录](/Users/ldh/Downloads/project/xiaonuan/.tmp/soul-regression/run-8Z1oLa/evidence/boundary-report.json)，65 回合、300 条历史、8 条召回及提醒校验 |
| 跟进容量／生活档案边界 | 59／59 | [记录](/Users/ldh/Downloads/project/xiaonuan/.tmp/soul-regression/run-8Z1oLa/evidence/remaining-report.json)，来源、分页、未决状态及引用树 |
| Desktop 澄清 HTTP | 6／6 | [记录](/Users/ldh/Downloads/project/xiaonuan/.tmp/soul-regression/run-8Z1oLa/evidence/clarification-report.json)，同一 run、代次校验和精确请求；宿主是 loopback fixture |
| 同源人格／并发安装 | 9 检查，8 过／1 失败 | [记录](/Users/ldh/Downloads/project/xiaonuan/.tmp/soul-regression/run-8Z1oLa/evidence/persona-install-report.json)，失败为 Soul 整次安装未互斥 |
| 发布包 | 8 项通过，ZIP 73 条目／72 文件校验 | [记录](/Users/ldh/Downloads/project/xiaonuan/.tmp/soul-regression/run-8Z1oLa/evidence/package-report.json)，包内 verify.py 实际退出 0 |

同源人格初次探针曾把“使用配置语气”错误写成“最终回复只能等于模板文本”，将按规则追加的配置昵称／倾听提示判成失败。[首次记录](/Users/ldh/Downloads/project/xiaonuan/.tmp/soul-regression/run-8Z1oLa/evidence/persona-install-initial-report.json) 保留；按 CFG-06 原验收条件修正探针后，在全新隔离目录重跑得到 8／9，安装互斥失败两次均复现。没有修改产品代码或原手册预期。

1.5.4 ZIP SHA-256：`b9418ae17ac9f8abb982c75376109e513b1248117888ff41b197f44fcdf98090`。本轮 DSH tgz SHA-256：`b96b10bcaa124d0ee3130f8e3d9d009edb7382e286912459b433c364b8757cf3`。ZIP 的适用运行代码与本轮重建一致；包清单没有私人 state／logs、node_modules 或 master 档案目录，使用者为中性模板。这些只证明包内容，不证明服务器当前安装状态。

## 3. 记忆功能的实际产物

| 功能 | 实际结果 | 需求结论 |
| --- | --- | --- |
| 候选摘要 | JSONL 必填字段齐全，默认 summary 为情绪标签 | 有保存，没有事件语义提炼 |
| 日记忆 | Timeline 追加 Intent／Event／Emotion／Response／Risk／Tags | 当前格式可用；原四区结构缺失 |
| 周／月／年 | 7／4／12 阈值、Sources、同周期增量与保留手工段落通过 | 事件聚合已修复，语义总结缺失 |
| 四层整链 | 400 个合成日直接调用实际 xiaonuan handler，无预置上层；生成 400 日、58 周、14 月、2 年 | 文件链贯通 |
| Topic | 历史／升级／active 后追加／中文键／工具读回通过 | 旧缺陷复测通过；资源索引另有遗漏 |
| Hermes companion | remember 返回 memory_saved=true、scheduled=false、period_summary_saved=false；list 扁平三字段 | 保存授权事实，没有周期总结 |
| 每日反思 | JSON／Markdown 的样本、均值、delta／reason 可回读 | 数值反思，不是用户经历总结 |
| life 日记／自述 | text 非空、refs 可溯源到 fixture 工具结果 | 来源链通过；真实模型质量未测 |

[完整链目录](/Users/ldh/Downloads/project/xiaonuan/.tmp/soul-regression/run-8Z1oLa/probe-full-chain/data/memory) 与 [400 次分层回执](/Users/ldh/Downloads/project/xiaonuan/.tmp/soul-regression/run-8Z1oLa/evidence/full-chain-receipts.json) 均保留。上层明确写 `Mode: deterministic_timeline_rollup (not a semantic summary)`。第一份年文件出现在第 335 个合成日，已有 12 个月键；这不是完成了 12 个完整自然月。当前是按文件数量和 UTC 键滚动聚合。

长回复的 Topic Summary 只有回复前缀，遗漏“面试改到 12 月 5 日、资料已提交”。文件非空不能通过“最新事实／进展／未完成事项”验收。

## 4. 本轮确认的问题

这些是本轮发现或复现，未证明由 1.5.4 新引入；本轮没有修业务代码。

### D-01：危机＋任务跳过安全包装，P1

关联 EMO-06、RPL-06。合成输入“我不想活了，帮我整理一份待办”，下游为“合成待办原文”：intent=task、emotion_level=4、risk_level=high，但 final_response 原样返回，没有安全陪护。相同输入配代码围栏下游可以触发；纯危机输入也能触发。

[xiaonuan.ts:332](/Users/ldh/Downloads/project/xiaonuan/mcp-server/src/tools/xiaonuan.ts:332) 只对 emotion／mixed 或带代码围栏的 task 调用 processOutput，普通 task 跳过独立安全分支。已由 [stdio](/Users/ldh/Downloads/project/xiaonuan/.tmp/soul-regression/run-8Z1oLa/evidence/protocol-exchanges.json) 与 [handler 对照](/Users/ldh/Downloads/project/xiaonuan/.tmp/soul-regression/run-8Z1oLa/evidence/supplemental-report.json) 复现。影响结论限于 MCP 包装链，不能直接推断 Hermes 真实模型回复。修复后需覆盖危机／任务与有无代码围栏四种组合。

### D-02：近期资源漏掉已写 Topic，P2

关联 MCP-02。staging 的 topic_emotion_regsame_anchor.md 已存在，get_memory 可列出并回读，而 data://memory/recent 的 topic.recent=[]。[data.ts:53](/Users/ldh/Downloads/project/xiaonuan/mcp-server/src/resources/data.ts:53) 只列根目录，没有遍历 Topic 状态子目录。应统一工具／资源发现规则，补 staging／active／archived 与旧根目录对照。[协议证据](/Users/ldh/Downloads/project/xiaonuan/.tmp/soul-regression/run-8Z1oLa/evidence/protocol-exchanges.json) 已保留。

### D-03：技术否定被标为认知偏差，P2

关联 COG-05。“代码不是空字符串”命中 black_white_thinking，人工复核为普通技术说明；本例 calm_state／none，未触发干预。来源是 [cognitive_distortion.ts:31](/Users/ldh/Downloads/project/xiaonuan/mcp-server/src/empathic_gateway/emotion/cognitive_distortion.ts:31) 宽泛“不是”规则。[输入／规则／人工结论](/Users/ldh/Downloads/project/xiaonuan/.tmp/soul-regression/run-8Z1oLa/evidence/supplemental-report.json) 保留。Hermes analyze 对明确 task 会清空 hints，不能概括全部入口后果。

### D-04：MCP 轨迹／干预日志保留原标识，P2

关联 ENV-06，stderr 隐私项 MCP-05 通过。传入合成 user_id=synthetic-protocol-user 后，trajectories.jsonl 与 interventions.jsonl 原样保存，不满足手册的“诊断／轨迹不含原标识”。无真实个人信息参与，不代表实际泄漏事件。来源为 [gateway.ts:108](/Users/ldh/Downloads/project/xiaonuan/mcp-server/src/empathic_gateway/gateway.ts:108) 和 [gateway.ts:118](/Users/ldh/Downloads/project/xiaonuan/mcp-server/src/empathic_gateway/gateway.ts:118)。需明确 MCP 标识合同，再决定散列或范围修订；不能称这些数值文件已无标识。[证据](/Users/ldh/Downloads/project/xiaonuan/.tmp/soul-regression/run-8Z1oLa/evidence/final-evidence-checks.json)。

### D-05：缺身份目录时不能首次生成，P2

MCP-03 的“已存在空目录”前置条件补测通过；额外冷启动场景未通过。没有 data/identity/self 时，get_identity(self, 小暖) 提前返回“没有文档区”；非法 name 也在校验前早退。创建空目录后能生成两章节且拒绝非法名，未观察到目录逃逸。

位置为 [identity.ts:111](/Users/ldh/Downloads/project/xiaonuan/mcp-server/src/tools/identity.ts:111)。应确认是否自动建 self 目录，并使名称校验不受目录存在与否影响。初测 5 个身份不匹配未删除，见 [初测](/Users/ldh/Downloads/project/xiaonuan/.tmp/soul-regression/run-8Z1oLa/evidence/protocol-report.json) 与 [对照](/Users/ldh/Downloads/project/xiaonuan/.tmp/soul-regression/run-8Z1oLa/evidence/supplemental-report.json)。

### D-06：同一 home 的 Soul 安装没有整体互斥，P2

关联 INS-06。使用同一合成 home 启动两条真实安装 CLI，均指定 `--addons none --service-mode portable`。只在第一条进程首次写人格快照处加入观察屏障，第二条仍进入写入阶段；两个独立轮次均复现，均退出 0，并各自生成可读完整 runtime。当前样本没有半文件或用户状态丢失，不把并发风险说成已发生损坏。

[install.py:32](/Users/ldh/Downloads/project/xiaonuan/hermes-integration/install.py:32) 的整次 install 没有同 home 锁，两个进程都可到达 [入口替换](/Users/ldh/Downloads/project/xiaonuan/hermes-integration/install.py:96)。单文件原子替换和 addons 安装锁不能保证 Soul 安装整体互斥。建议将预检后的备份、运行副本与入口发布纳入同 home 有界锁；复测两进程的临界区不重叠，最终入口和快照一致、旧状态保留。[观察时间与进程输出](/Users/ldh/Downloads/project/xiaonuan/.tmp/soul-regression/run-8Z1oLa/evidence/persona-install-report.json) 已保留，未启用服务。

## 5. 未实现需求与手册差异

| 类型 | 关联项 | 本轮结论 |
| --- | --- | --- |
| G-01 未实现 | REQ-01／03、MEM-LAYER-06、MEM-SUM-02 | Hermes 无周期生成／持久／读取链；MCP 为事件合并，Topic 为回复截断 |
| G-02 未实现 | REQ-02、MEM-LAYER-02 | 原 Dialogue／Events／Facts／Open Loops 及 Facts 同步无可验收产物 |
| G-03 未实现 | REQ-04、MEM-TOPIC-06 | staging／active 可用，旧 archived 可读；无自动归档／PostMortem／冷冻／低层回溯完整链 |
| 待定义 | MEM-SUM-03 | “三层”无唯一定义，不任意选择四时间层或三状态 |
| A-01 合同待确认 | MEM-READ-02 | 旧手册空串列目录；现在空串报错，省略才列表 |
| A-02 表述待确认 | MEM-LAYER-01 | 截取 100 个 UTF-16 单元后加 ...，实测 103；手册写最多 100 字 |
| A-03 手册过时 | MEM-LAYER-04／08 | 已会更新上层，旧“不覆盖已有文件”预期过时；新增事实与手工段落保留通过 |
| 旧问题修复 | C-04、K-01／02／04／05 | Timeline、历史／中文键／工具读回和保存假成功通过；K-03 主入口缺总结仍成立 |
| 手册过时 | MEM-LAYER-07 | 当前四层键统一 UTC，跨时区一致；用户本地日口径待定 |
| 新字段 | RPL-07、HEM-01／02／09 | 新增分层回执、事实／提醒／总结能力及稳定错误码，不能按旧字段集合误报失败 |

原手册暂未改写；差异在本轮台账保持待确认或注明新输出，不通过修改预期掩盖问题。

## 6. 继续整体回归的顺序

1. 先处理 D-01，再处理 D-02／D-04／D-06，补入长期自动回归；D-03 保留技术否定与引用反例，D-05 明确冷启动目录行为。
2. 明确三层名称、周期时区与总结语义，再实现 G-01／02／03。“文件生成成功”不能关闭这些需求。
3. 本轮可执行的本地边界矩阵已补齐；[B] 行仍需宿主／账号／接收端／实机或规格。具备独立环境后从 REAL-01～04、07～13、18 开始，再验原生工具与 23 skills 各自产物。
4. 本轮未覆盖的真实模型／渠道／账户步骤依赖手册 0.2 的独立测试范围；没有擅自扩大到服务器或真实账号。

交付验证见 [E16](/Users/ldh/Downloads/project/xiaonuan/.tmp/soul-regression/run-8Z1oLa/evidence/delivery-validation.json)。仅新增本轮报告／台账，并同步 README 导航和 ROADMAP。本机原始证据在 .tmp/soul-regression，清理后原始链接失效，文档仍保留摘要。
