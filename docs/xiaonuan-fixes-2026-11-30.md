# 小暖 1.5.4：回归缺陷修复与服务器更新

## 交付范围

本地项目已修复下列已复现缺陷，用户 Linux 服务器的小暖 Soul 插件已从 `1.5.2` 更新并热重载到 `1.5.4`。Hermes 宿主继续使用原 `0.23.0`，本次没有升级宿主。默认扩展安装入口沿用 `1.5.3` 的完整清单；服务器本次使用 `--addons none` 仅更新 Soul。没有提交或推送 GitHub，没有向微信或邮箱发送测试消息。

这是对 [原回归报告](xiaonuan-regression-report-2026-11-30.md) 的后续修复记录，不改写原 [181 项台账](xiaonuan-regression-results-2026-11-30.md) 的历史结果，也不代表全功能生产验收已经通过。

## 已修复及改善

| 原问题 | 本次行为与证据 | 状态 |
| --- | --- | --- |
| REG-02：原生 Timeline 无法逐层聚合 | 正确识别事件标题与命名章节；7 个日／4 个周／12 个月文件能够生成非空上层文件，同一目标增量更新，保留已有 Summary、来源列表和实际写入时间 | 文件聚合故障已修复 |
| REG-03：Topic 丢历史、晋级后重建 staging | 原子写入、独占锁；合并旧 active／staging／legacy 可恢复的事件，当前状态保持唯一；晋级后继续追加与计数 | 已修复；已经丢失的历史无法凭空恢复 |
| REG-04：Topic 写后读不到 | `get_memory(type=topic)` 列举与读取 active／staging／legacy／archived，支持显式 `state`；保留路径限制 | 已修复 |
| REG-05：中文主题键碰撞 | 保留 Unicode 字符，发生清洗或截断时增加稳定散列；不猜测合并旧中文下划线键，旧记录仍可读取 | 新写入碰撞已修复 |
| REG-06：Markdown 失败仍报成功 | `memory_persistence` 分层报告 candidate、day／week／month／year／topic；日保存且所有适用层无失败时 `memory_saved=true`。候选 JSONL 单独成功仍如实显示 | 已修复 |
| REG-08：模型参数契约不清、错误被抹平 | ACTIONS 同源生成分 action schema 和运行校验，给出合法示例、必填／可用字段、稳定脱敏错误码；保留授权原话与私聊边界 | 工具契约已修复；真实模型 6 步样本通过 |
| REG-09：未建提醒却承诺提醒 | 保存事实回执明确 `scheduled=false`，schedule 落盘后才返回 pending／实际时间／免打扰；提示区分事实、登记、入队、送达 | 约束与样本已改善，仍需真实渠道持续复测，不承诺消除所有模型幻觉 |
| REG-10：自然遗忘／恢复与整句授权不兼容 | 不模糊扩大删除权限；失败提示准确独立命令“删除全部记忆”／“恢复记录”，明确新存原话与迁入资料的来源区别 | 命令引导与契约已改善；宽泛自然句仍受原安全门槛限制 |
| 追加边界：重复事件与并发 | 保留同秒同内容的独立事件；跨来源重复副本使用多重集去重；共享初始化 Promise 修复冷启动竞争，写队列及文件锁保护并发 | 新增默认回归并通过 |

## 没有完成的需求

- **REG-01：Hermes 私人经历分层语义总结仍未实现。** companion 继续保存授权事实，日反思继续处理情绪数值；工具上下文明示 `persistent_period_summaries=false`，保存回执明示 `period_summary_saved=false`。本次未新增后台模型调用或费用许可。
- **REG-07：Dialogue／Events／Facts／Open Loops 的结构化生成、授权 Facts→master 同步仍未实现。** 没有用空字段或重复粘贴原话冒充提取／总结，也未向其他身份自动同步。
- 原规则明确的是日→周→月→年四时间层，阈值 7／4／12；此前所说“三层”没有唯一总结定义。本次 MCP 使用最近下层文件的滚动事件聚合，保留累计历史，**不是固定自然周期快照或语义总结**，不能据此将 REQ-01～04 全部勾选通过。
- 专业 CLI、真实 Desktop、真实账号、实际外发与其余 skill 业务输出仍按原手册补齐前置条件和验收，本次未通过安装依赖或虚构结果来替代。

## 验证结果

| 验证对象 | 结果与边界 |
| --- | --- |
| 本地项目 | `npm ci`、完整 `npm test` 通过；新增 memory-layer-check／topic-check，默认共 13 组脚本，含 TypeScript 构建与原有失败路径 |
| 原手册附录 A | 保持原断言运行，17／17 通过，原基线为 5／17；产物和回读保留；不代表总结语义质量通过 |
| Linux 中性源码隔离副本 | `npm ci`／完整 `npm test` 退出 0，分别约 5.13 秒／15.82 秒；未使用生产 Hermes home |
| 当前真实模型 | 6 步：保存→更正→新会话召回→长期偏好→清空→恢复，全部完成，工具调用全部成功，供应商接受新 oneOf schema；保存面试事实时明确说明未设置提醒 |
| 模型验证边界 | 真实配置模型＋候选插件 schema／hooks＋合成 CLI 身份，包含已成功回合历史；未经过微信或完整网关，未测试实际 schedule／送达 |
| 精确服务器 ZIP | SHA-256 一致；离线预检核验 72 个清单文件；包共 73 个条目（含 manifest） |
| 已安装 runtime | 53 个适用清单文件 SHA-256 一致，人格快照按结构比较保留；5 个修复后 MCP 编译模块与服务器源码重建结果一致；19 项宿主契约通过 |
| 部署安全 | 官方热重载成功，无需重启，3 个 hooks 立即生效，3 个工具／2 个提示段按宿主机制供新 agent 使用；私人状态、3 条原记忆、模型配置、凭据文件和原 SOUL 保留 |
| 收尾状态 | 网关 active／running，PID `25136`，NRestarts=0，微信 connected，health ok，无本轮合成标记；两个原维护 timer active／waiting |

## 安装与恢复位置

- 本地安装包：`dist/xiaonuan-server-1.5.4.zip`，同目录附 `.sha256`。
- SHA-256：`b9418ae17ac9f8abb982c75376109e513b1248117888ff41b197f44fcdf98090`。
- 服务器发布目录：`/home/ubuntu/xiaonuan/releases/xiaonuan-server-1.5.4`。
- 当前实际运行目录：`/home/ubuntu/.hermes/runtime/xiaonuan-soul/20261130-123151-643885`。
- 旧插件加载器与维护单元备份：`/home/ubuntu/.hermes/backups/soul-20261130-123151-643885`。
- 服务器发布目录内的 `installation-report.json`、`ROLLBACK.md` 记录安装与恢复方法；旧 runtime 保留。回退只恢复加载器和维护单元，再官方热重载，不回退或删除私人数据。

## 下次回归

1. 在实际使用渠道先发送 `/new`，让新会话取得新工具契约和提示；已有会话不会仅凭热重载自动更换全部缓存。
2. 优先复测 REAL-03／07／11 与记忆保存→更正→历史→撤销→遗忘→恢复；校验工具回执、持久化和最终回复三者一致。清空用隔离测试身份，不清空真实 3 条私人资料。
3. 复测“请记住面试时间”只保存事实，不承诺提醒；仅在另行登记接收端、次数和时间窗后测试实际 schedule／送达。
4. MCP 再跑 MEM-LAYER／MEM-TOPIC／MEM-WRITE；同时按“没有完成的需求”判定语义总结，不能因文件故障消失就把总结需求判通过。

## 证据入口

本地 `.tmp/soul-regression/fix-20261130/` 保存 `npm-test-local.log`、远端 `npm-test.log`、`standard-results.json`、`model-smoke-results.json`、`installation-report.json`、`final-state.json`；`appendix-a/evidence/` 保存原探针逐项回执。`summary-review.md` 与 `hermes-contract-results.md` 记录规格核验和补充红绿反例。这些为本次验证证据，正式运行不依赖临时目录。
