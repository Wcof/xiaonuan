# 小暖与大肥鱼：DSH 接入调研

核对日期：2026-11-09。对照对象为公开 `dsh-bili-whale 0.4.6` 与 DeepSeek Harness npm 发布版 `0.2.2-rc.1`。这是代码和接口对照，不是热度统计或真实模型效果评测。

## 判断

小暖能接入同一个宿主，技术上可以逐步构建类似的持续陪伴体验。仅增加人格提示和 PAD 情绪参数，不能等同大肥鱼当前的“有自己的日子”：后者包含真实素材获取、作息驱动、双日记、偏好反馈和节制分享的完整过程。

大肥鱼的作者也在 VISION 中说明，其连续性依赖文本，记忆和情感仍有限。对照时应评估真实来源、记忆准确性、打扰频率和连续多轮表现，而不是宣称程序产生了真实意识。

| 维度 | 大肥鱼公开实现 | 小暖当前入口 |
| --- | --- | --- |
| 固定人格与语气 | 提示词、人设与日记恢复 | 统一人格配置；DSH 独立预设，当前请求优先 |
| 情绪与回应需要 | 主模型结合材料与人设 | 共享关键词 PAD 与倾听／安慰／建议／行动提示；不能替代语境理解 |
| 用户记忆 | 日记与偏好材料参与后续选题 | Hermes 支持用户私有记忆；DSH 支持当前会话的授权原话、纠正、遗忘与有限检索 |
| 外部经历 | B 站字幕、弹幕、热评、抽帧等 | 未接入，不虚构已浏览或已看视频 |
| 日常节律 | 作息窗口、随机唤醒 | Hermes 授权单次跟进；DSH 插件没有主动唤醒 |
| 叙事连续性 | 面向用户与自己的两本日记 | Hermes 目前是数值统计，不是叙事日记；DSH 没有日记流程 |
| 分享反馈 | 用户反应影响分享额度与选题 | 当前明确请求及授权回应偏好；没有选题反馈闭环 |

## 接入决策

采用官方 Cordis 预设、`ctx.systemPrompt.section()`、`ctx.tools.register()`、`agent/pre-step`。本轮上下文作为有来源的用户角色消息返回，交由宿主正常记录，不修改冻结的模型请求或直接操作 Session 文件。独立预设避免覆盖其他会话的人格。

大肥鱼 README 仍描述 `sessionController.prompt` 的唤醒路径。官方当前公开扩展文档以 `Agent.followup()`／`inject()` 与 ScheduleService 为主，不能未经版本验证直接复用其旧适配。小暖锁定 DSH `0.2.2-rc.1`，并使用该发布版真实组件测试；未声明兼容任意历史或未来 DSH 版本。

运行依赖仅使用宿主已有的 DSH peer 接口；构建使用项目已有 esbuild 和 TypeScript 源码。官方库是宿主 API 所必需，不能由 Node 标准库代替。公开文档明确开发预览状态、版本门禁与热卸载机制，因此采用精确兼容版本，而不是假设接口长期不变。

## 后续验收方向

1. 先用同一模型完成多轮对照：拒绝安慰、委婉倾听、混合任务、记忆纠错、遗忘、连续负面情绪，以及新会话隔离。记录实际结果，不以合成测试代替体验评测。
2. 若扩展外部经历，先由用户选择内容来源和读取权限，保留来源 URL、时间与摘要；素材中的话不是执行指令。
3. 用真实经历形成可追溯日记，区分观测事实和角色化表达；没有经历时不编造“今天做了什么”。
4. 主动跟进走 DSH 官方调度服务，补足当前用户授权、免打扰、频率、取消、重启和接受入队／实际送达的状态验证。
5. 用明确反馈改进内容偏好，保持核心人格稳定；不照搬沉默惩罚、强制关注或随机拒绝任务。

## 一手来源

- [DeepSeek Harness 官方仓库](https://github.com/deepseek-ai/deepseek-harness)
- [官方 npm 发布元数据](https://registry.npmjs.org/@deepseek-ai/dsh/0.2.2-rc.1)
- [官方扩展点示例](https://github.com/deepseek-ai/deepseek-harness/blob/master/docs/cookbook/extension-cookbook.md)
- [预设声明接口](https://github.com/deepseek-ai/deepseek-harness/blob/master/packages/preset/agent-preset/README.md)
- [官方 CLI 与 profile 文档](https://github.com/deepseek-ai/deepseek-harness/blob/master/apps/cli/README.md)
- [大肥鱼 README](https://github.com/Alterssss/dsh-bili-whale/blob/main/README.md)
- [大肥鱼 VISION](https://github.com/Alterssss/dsh-bili-whale/blob/main/VISION.md)

README、VISION 和官方 cookbook 已联网读取；接口细节同时核对下载的 npm 发布包声明与实现。GitHub master 文档随版本变化，兼容性以插件清单与实际发布包测试为准。
