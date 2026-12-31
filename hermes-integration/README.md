# Hermes Soul 运行机制

本目录通过 Hermes 原生生命周期钩子接入 `xiaonuan_core/` 与共享 TypeScript 情绪引擎（当前版本 `1.6.1`，需 Python 3.9+、IANA 时区数据与 Node.js 18+）。安装与新人引导见 [安装手册](../docs/installation.md) 和 [服务器安装](../docs/server-installation.md)；扩展清单见 [扩展说明](../docs/hermes-addons.md)；独立档案接管模式（设置 `XIAONUAN_HOME` 或存在 `xiaonuan-profile.json` 时启用前台锁并停用插件内置生活／总结线程）见 [档案接管](../docs/portable-profile.md) 与 [前台适配器](../docs/runtime-adapters.md)。

## 每轮钩子与私聊边界

- **`pre_llm_call` / `post_llm_call` / `on_session_end`**：`pre_llm_call` 调用本地引擎计算 PAD 衰减、语气（`direct`/`warm`/`playful`/`supportive`）与需求提示，注入最多 6 条相关记忆、完整事实计数（`saved_memory_count`）、已完成回合数（`prior_completed_turns`）和最近 8 条对话片段（每条 ≤ 800 字）；`post_llm_call` 提交完成回合的 PAD 与数值轨迹；`on_session_end` 及新回合开始前立即撤销旧回合工具授权（子 Agent、超 200000 字输入或 Node 异常时优雅跳过分析且不授权写操作）。
- **身份隔离与 Desktop 绑定**：本地 CLI 共享 `cli:local-owner`；远程渠道必须经 `gateway.session_context` 核验匹配的 `session_id`、平台、发送者、`chat_type=dm` 与持久路由，群聊或未核验会话不读取私人状态、不开放陪伴工具。本人独占 profile 下可由管理员运行 `identity-admin.py` 创建 `state/xiaonuan-soul/identity-bindings.json`，将 `api_server/api/dm` 映射到既有身份（详见 [DSH 插件说明](../dsh-plugin/README.md)）。
- **人格提示与专业 CLI**：系统提示明确助手名字／角色并区分宿主与底层模型（不含 `master`；更新后 `/new` 生效）。`xiaonuan_coding` 仅核验 `coding.json` 并准备同机 CLI 的原生 `terminal` 参数（见 [专业编程 CLI](../docs/coding-cli.md)）。

## 存储结构（默认 `$HERMES_HOME`）

- `plugins/xiaonuan-soul/` 与 `runtime/xiaonuan-soul/<时间戳>/`：插件加载器、独立运行副本、已校验 `config/persona.json`（`0600`）与 portable `maintenance.json`；更新前备份至 `backups/soul-<时间戳>/`。
- `state/xiaonuan-soul/`：`soul_configuration/traits_ocean.json`（可选固定参数覆盖）、`soul_variable/<散列>.json`（PAD、计数、漂移与私有 companion 档案）、`soul_logs/<散列>.jsonl`（纯数值轨迹）与 `reflections/YYYY-MM-DD/`、`health.json`（v2 跟进健康报告，含 `status` 与 `last_queued_at`）、`memory.json`／`memory-progress.json`、`life.json`／`life/state.json`、`coding.json`。状态均以 `0600`/`0700`、跨平台文件锁与原子替换写入，损坏报错不静默重置。

## 陪伴工具、分层总结、自主生活与反思

- **`xiaonuan_companion`**：支持 `list`、`remember`、`correct`、`undo`、`forget`、`forget_all`、`resume_memory`、`preference`、`search`、`semantic_search`、`documents`、`profile`、`source`、`history`、`summary`、`summaries`、`summarize`、`topics`、`topic`、`topic_update`、`schedule`、`status`、`cancel`。写操作须带本轮逐字含授权词的 `evidence`；清空／恢复要求独立整句“删除全部记忆”／“恢复记录”。单次跟进默认 `Asia/Shanghai` 22:00–08:00 免打扰、每自然日最多一次、逾期 48 小时失效、需宿主 `allow_gateway_injection: true`；`queued` 仅代表入队，结果不明（`uncertain`/`dispatching`）不重发。
- **分层总结与自主生活**：均默认关闭。四时间层与 Topic 复盘经宿主 `xiaonuan_memory` 辅助任务生成与独立复核（见 [私人记忆手册](../docs/private-memory.md)）。自主生活由 `life-admin.py` 管理 `life.json` 范围与有效期，经宿主 `ctx.llm.complete` 和只读搜索／提取工具记录带来源观察、日记与 `self_versions`；`PluginLlmTrustError` 不触发持久暂停，超时或未知异常则暂停待 `review-run`／`resume` 核对；对外分享经幂等 outbox 走宿主官方发送接口，未知结果不重发。
- **衰减与每日反思**：`V = baseline + (V - baseline) * 0.95 ** h`（基线 `P=0.5, A=0.2, D=0.6`）；每日北京时间 02:00 统计过去 14 个完整自然日情绪样本，固定人格保持只读，历史 `personality_drift` 逐日向零回归 ≤ 0.01。

## 检查与停用

在 `mcp-server/` 运行 `npm test` 执行全套离线合成回归；宿主升级前先运行 `host-check.py --source <Hermes源码> --coding --memory`。停用（保留状态）：

```bash
hermes plugins disable xiaonuan-soul
systemctl --user disable --now xiaonuan-soul-decay.timer xiaonuan-soul-reflection.timer
```
