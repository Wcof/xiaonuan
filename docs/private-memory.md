# Hermes 私人资料与分层总结

Soul 1.6.0 将用户授权事实、来源版本、资料投影、Topic 和周期总结接入同一个 Hermes 身份状态。DSH 日常入口使用该状态；MCP 的 Markdown 材料库保持独立，不能拿它的聚合文件代替 Hermes 总结。

## 保存和读取

用户在已核验的本人私聊明确要求保存，模型调用 xiaonuan_companion。身份来自宿主，不能传入 owner。保存原话上限 500 字符，最多 100 个当前事项和 20000 条来源；容量满明确拒绝，不自动删除旧资料。

| 操作 | 可核对的结果 |
| --- | --- |
| remember／correct／undo | 当前事实、来源及版本；更正和撤销立即使旧周期总结失效 |
| documents | Dialogue、Events、Facts、Open Loops，附原始来源；Dialogue 使用 offset／limit 分页 |
| profile | basic／health 当前字段和引用；它是 Facts 的投影，不改人格配置 |
| source／history | 按 ref 查原始证据，或按 key 查版本；旧值不参与当前事实召回 |
| summary／summaries | 指定周期的真实产物，或已保存产物列表；缺失返回 not_generated |
| summarize | 推进指定目标及前置依赖，受 max_jobs 限制；目标仍未生成时返回 not_generated |
| search | 本地有限规则检索，不调用生成工具 |
| semantic_search | 借助宿主辅助任务语义检索当前事实，返回逐字引文和相关原因；需启用后台总结许可 |
| topics／topic／topic_update | staging、active、archived，支持激活、归档、重开及有来源复盘 |
| forget／forget_all | 删除对应来源、旧版本和派生产物；清空后暂停记录 |

例如用户说“请记住，我住在合成城市”，模型可以调用：

    {"action":"remember","key":"居住城市","evidence":"请记住，我住在合成城市","section":"basic","field":"city","value":"合成城市"}

section／field／value 必须一起传入。value 必须逐字存在于本轮 evidence；已有字段更正沿用原 key 和字段。症状不能推导为诊断。profile 回读同时含 value 和 ref；不能用口头“已经同步”代替。长期回应偏好也进入有来源的 Facts。

清空与恢复分别要求独立整句“删除全部记忆”和“恢复记录”。遗忘不会删除 Hermes 聊天历史、备份、已导出副本或已经进入模型上下文的文字。

## 四个自然时间层

| level | period 格式 | 归纳重点 |
| --- | --- | --- |
| day | YYYY-MM-DD | 当天事项、进展、完成与未完成 |
| week | YYYY-Www，ISO 周年 | 周进展、状态变化与趋势 |
| month | YYYY-MM | 自然月的阶段变化和成果 |
| year | YYYY | 自然年的里程碑和转折 |

调度由插件现有生命周期触发，逐层补齐日→周→月→年；进行中快照与结束快照明确区分。ISO 周可以跨月或跨年，月、年按原始来源时间裁剪。上层消费下层结构化归纳，结论仍能展开到原始授权证据。周期以配置的 IANA 时区计算，支持夏令时。

总结含 Dialogue、Events、Facts、Open Loops、Progress、Trends、Milestones、Unknowns 八区，无对应资料的区为空。每条含 text、refs、quotes、status；Facts 只引用当前版本，未完成事项不得改成已完成。周期外的当前事实只作明确标记的 Facts 上下文。逐字引文、数字、有效来源由程序检查，再由单独模型调用核对事实和归纳；失败不保存为有效总结。

每份最多 60 条结论，每条最多 20 个来源、80 条引文；大输入分块归并，最多 128 次调用及 5 层归并。无法在容量内保留证据时明确失败，不截断或漏掉末尾材料。数字由逐字引文及同一引用来源的记录时间支持，记录时间不等于事件发生时间；模型同时收到周期起止、时区和结束状态。具体模型能否在 token 和时间额度内完成，必须用真实内容验收，脚本模型通过不代表真实质量合格。

每一层按事项分别归纳和复核，同一事项的版本按记录时间排序，再合入周期的八区。上层沿用原事项 key，历史变更之外保留可独立引用的当前事实，避免将一个事项的未完成状态写给另一个事项。不同事项之间不自动推断因果或共同趋势。每组只允许一次针对已知内容错误的完整纠正；第二次仍错、纠正输入过大或模型调用异常时停止，不截断反馈、不放宽引用校验。单独模型复核仍可能误判，不能视为语义真实性证明。

事实写入仍返回 period_summary_saved=false。只有 summary 回读为 ready 且内容合格，才说明对应产物存在。生成期间发生更正、遗忘或暂停，旧 revision 的结果会被丢弃。

Topic 同事项三次且跨度超过两天时升级，也可由用户明确激活。归档原因保留为授权来源，复盘按相同后台许可与校验规则生成；重开保留前段归档。再次更正该事项时，旧复盘失效。闲置仅标记待核对，不自动外发或认定完成。

Topic 状态修改要求独立直接命令：“激活＜key＞”“归档＜key＞，原因是……”或“重新开启＜key＞”，可在开头加“请”。否定句、引用和疑问不能截取为授权。用户主动 summarize 同样须是直接总结请求，不能从“不要总结”或引用中提取生成授权。

## 管理员启用与恢复

安装不会自动启用模型总结。在目标安装副本执行：

    python3 hermes-integration/memory-admin.py init
    python3 hermes-integration/memory-admin.py check
    python3 hermes-integration/memory-admin.py status

默认使用该机器的 HERMES_HOME。测试须加 --state /absolute/path/to/isolated/state。init 独占创建 state/xiaonuan-soul/memory.json，已有文件不会覆盖。配置模板为 config/memory.example.json。

启用须设置未来的 `expires_at`（Unix 秒），并显式设置 `enabled=true`。项目本身不选择模型也不做费用核算，旧 `memory.json` 中的模型与单价／预算字段在读取时自动忽略。每批最多 `max_jobs`（默认 4）个 job，批次间隔由 `interval_seconds` 控制；本地 `check` 不证明宿主权限或认证就绪。

插件注册原生 `xiaonuan_memory` 辅助任务，生成、单独复核和语义检索均经 `ctx.llm.complete(task="xiaonuan_memory")` 执行。模型、配额与计费由管理员在 Hermes 的 `auxiliary.xiaonuan_memory` 中自行管理，插件不覆盖 `provider` 或 `model`，也不修改普通对话的全局模型。例如，经核实支持关闭思考的模型可在宿主侧设置该任务的 `reasoning_effort: none`；不能将此参数套用于不支持的模型。缺少宿主辅助任务接口时调用前拒绝，不绕过宿主直连。

自定义供应商使用专用密钥变量时，辅助任务也须显式填写与主模型相同的 `key_env` 和 `api_mode`；只复制 provider／model／base_url 不能证明认证一致。下面的值须逐项取自当前主模型配置，`key_env` 填变量名，不复制密钥正文：

```yaml
auxiliary:
  xiaonuan_memory:
    provider: YOUR_PROVIDER
    model: YOUR_MODEL
    base_url: YOUR_BASE_URL
    key_env: YOUR_EXISTING_KEY_ENV_NAME
    api_mode: YOUR_API_MODE
```

先通过宿主原生解析器核对该任务的账号、接口和协议，再验证真实生成及独立复核。模型列表查询成功不证明辅助任务使用了同一认证。认证失败与 HTTP 429 分别诊断，不通过修改全局模型或复制凭据兜底。

日、周、月或年结束后，请求高层总结会先更新到期的下层。下层产物更新时，引用其旧摘要的上层会失效并按需重建。

后台按身份顺序处理任务。`max_jobs` 控制每批任务数，`interval_seconds` 控制批次间隔。从 1.6.1 起，`min_call_interval_seconds` 控制相邻记忆模型请求的最短启动间隔，适用于生成、独立复核、内容纠正和语义检索。默认 65 秒，已有配置自动生效。跨进程和重载沿用同一个时间记录。等待期间可以更正或遗忘资料，下一次请求会复查资料修订号。供应商仍可按共享账号或单次输入限制 RPM／TPM。

调用开始前在 `memory-progress.json` 记录 `inflight`（调用编号与时间戳），返回后清除。超时、崩溃或上游异常导致执行结果不明时保留 `inflight`，暂停新的生成调用（返回 `memory_result_unknown`）；普通对话和事实保存继续。宿主能证明调用前拒绝权限（`PluginLlmTrustError`）时，直接清除该次 `inflight`。旧安装的 `memory-ledger.json` 保留原文件，仅接续其中未决调用与运行计数，不导入金额字段。

上游返回 HTTP 429 时，`memory-progress.json` 保留 `memory_upstream_rate_limit` 原因与当前 `inflight`，后续巡检暂停调用，不消耗内容重试次数。

同一 revision 的同一 job 连续三次已知内容失败后返回 `failed_retry_required`，不无限重复请求。管理员核对原因后可清除指定失败计数，命令本身不调用生成工具：

    python3 hermes-integration/memory-admin.py retry --owner OWNER_HASH --level day --period 2026-12-02

存在未决调用（`inflight` 非空）时先在宿主核对执行状态，再执行：

    python3 hermes-integration/memory-admin.py review-call --call-id CALL_ID

必须匹配当前未决调用编号。命令仅解除暂停并清除 `inflight`，不会重发原任务。

## 私有导出

    python3 hermes-integration/memory-admin.py export --owner OWNER_HASH /absolute/path/to/new-private-directory

导出必须是尚不存在的目录，含完整私有 JSON、四区资料、周期 Markdown、Topic JSON 和 SHA-256 清单；POSIX 目录 0700、文件 0600。完整来源在 memory.json；current-documents.json 导出全部授权 Dialogue，不受交互查询的 100 条单页限制，Facts 仍只含当前版本。已有目录不覆盖。

导出含授权原话，不是匿名包；以后遗忘不能撤回副本。当前不自动上传 GitHub、Notion 或其他云服务；旧 config/sync.yaml 不是运行入口，其 enabled 值不代表发生同步。启用外部存储前仍需确定私人目标、鉴权、冲突与撤回策略。

## 回归入口

在 mcp-server 运行 npm test，包含 semantic-check、archive-check、archive-runtime-check 和 memory-admin-check。真实模型、自然周期内容和部署后状态另按 [整体回归手册](xiaonuan-regression-test.md) 验收，保留失败、阻塞和实际产物，不以退出 0 代替内容质量。
