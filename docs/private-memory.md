# Hermes 私人资料与分层总结

Soul `1.6.0+` 将用户授权事实、来源版本、资料投影、Topic 与四时间层语义总结保存在同一 Hermes 身份状态事务中（DSH 日常预设共用该状态；MCP 的 Markdown 滚动聚合与之独立）。

## 保存、读取与契约

在已核验本人私聊中由模型调用 `xiaonuan_companion`（身份来自宿主，禁止传 `owner`；单条原话 ≤ 500 字，最多 100 个当前事项、20000 条来源，满额拒绝不静默淘汰）：

| 操作 | 作用与约束 |
| --- | --- |
| `remember` / `correct` / `undo` | 保存、更正或撤销事实（更正／撤销立即按 `revision` 失效旧周期总结）；传 `section`/`field`/`value` 时 `value` 必须逐字出自本轮 `evidence` |
| `documents` / `profile` / `source` / `history` | 读取 `Dialogue`/`Events`/`Facts`/`Open Loops` 四区、`basic`/`health` 当前投影、单条来源或历史版本 |
| `summary` / `summaries` / `summarize` | 读取或按 `max_jobs` 有界推进 `day`（`YYYY-MM-DD`）、`week`（ISO `YYYY-Www`）、`month`（`YYYY-MM`）、`year`（`YYYY`）总结；缺失返回 `not_generated` |
| `search` / `semantic_search` | 本地规则检索，或经宿主辅助任务对当前事实做带引文语义检索 |
| `topics` / `topic` / `topic_update` | 管理 `staging`/`active`/`archived`（同事项 ≥3 次且跨 2 天自动升级，或用独立整句“激活＜key＞”“归档＜key＞，原因是……”“重新开启＜key＞”） |
| `forget` / `forget_all` / `resume_memory` | 删除对应来源与派生产物；清空与恢复要求独立整句“删除全部记忆”／“恢复记录”（不删宿主聊天历史或已导出副本） |

周期总结含 `Dialogue`、`Events`、`Facts`、`Open Loops`、`Progress`、`Trends`、`Milestones`、`Unknowns` 八区（最多 60 条结论），上层消费下层并按日历边界精确裁剪。程序校验逐字 `quotes`、有效 `refs` 与数字来源后，再经独立模型调用复核；每组最多一次已知内容纠正，生成期间资料变更则丢弃旧结果。

## 管理员启用、限流恢复与私有导出

安装默认关闭后台总结。在目标环境执行（测试须加 `--state /isolated/path`）：

```bash
python3 hermes-integration/memory-admin.py init
python3 hermes-integration/memory-admin.py check
python3 hermes-integration/memory-admin.py status
```

1. **配置与宿主辅助任务**：编辑 `state/xiaonuan-soul/memory.json`（模板 `config/memory.example.json`），设置未来 `expires_at`、`enabled=true`、`max_jobs`、`interval_seconds` 及 `min_call_interval_seconds`（默认 65 秒跨进程限频；旧模型／预算字段自动忽略）。插件注册 `xiaonuan_memory` 辅助任务并经 `ctx.llm.complete(task="xiaonuan_memory")` 调用；自定义供应商须在宿主 `auxiliary.xiaonuan_memory` 配齐与主模型一致的 `provider`、`model`、`base_url`、`key_env`、`api_mode`。
2. **未决调用与失败恢复**：调用前在 `memory-progress.json` 记录 `inflight`（兼容承接旧 `memory-ledger.json` 的未决状态）。超时、崩溃或 HTTP 429 保留 `inflight` 与原因（如 `memory_upstream_rate_limit`）并暂停后续模型调用；宿主调用前明确拒绝权限（`PluginLlmTrustError`）则直接清除。核对宿主状态后解除暂停或重置连续 3 次内容失败计数：
   ```bash
   python3 hermes-integration/memory-admin.py review-call --call-id CALL_ID
   python3 hermes-integration/memory-admin.py retry --owner OWNER_HASH --level day --period 2026-12-02
   ```
3. **私有导出**：`python3 hermes-integration/memory-admin.py export --owner OWNER_HASH /new/private/dir` 独占创建含完整 JSON、全量授权 `Dialogue`、周期 Markdown、Topic 与 SHA-256 清单的 `0700`/`0600` 目录（含私有原话，不自动上传云端）。
4. **回归入口**：在 `mcp-server` 运行 `npm test`（含 `semantic-check`、`archive-check`、`archive-runtime-check`、`memory-admin-check`）；真实模型语义质量需结合实际产物单独验收。
