# DSH 插件目录约定

`dsh-plugin/` 是可独立安装到 DeepSeek Harness Desktop profile 的小暖渠道插件，不属于 `mcp-server/` 的运行入口。Hermes 是日常对话、私人记忆和自主活动的唯一主运行时，DSH 只执行用户选定的编程任务。

- `lib/`：ESM 宿主适配、Hermes 连接与回执存储；旧记忆模块仅保留源码和历史数据兼容检查，不进入分发包。运行依赖为 DSH 官方 peer 包和 Node 标准库。
- `engine.mjs`、`build.mjs`：复用现有 TypeScript 算法与构建依赖，生成 `dist/engine.js` 和仅含 AI 的已校验人格快照；不能在此维护第二套情绪算法或人格默认值。
- `tests/`：在 `.tmp/soul-regression/` 隔离数据，使用发布版 Cordis、预设加载器和 AgentLoop，加上无网络的模型适配器检查完整调用链。
- `cordis.patch.yml`：全局连接服务与 `xiaonuan` 日常、`xiaonuan-coding` 编程预设模板；构建生成 `dist/cordis.patch.yml`，显示名称采用生效人格昵称，包清单引用生成文件。人格只在所选会话生效，禁止注册到全局。
- 连接配置与任务回执位于 `$DSH_HOME/xiaonuan/bridge/`。凭据使用宿主 credentials 服务，不进普通配置、诊断、分发包或模型输入。旧会话记忆保留，不自动读取、写入、合并。

生活台通过宿主鉴权 RPC 只读投影管理员指定的 Hermes 状态根目录与 worldId；客户端查询不能指定文件路径，不向 DSH 模型注入生活档案，不创建第二个调度器。使用真实 `dsh-app:` 连接服务，不放宽旧 HTTP 同源保护。

日常预设只转发本轮真实用户文本给 Hermes，宿主历史和系统提示不能作为新用户授权重放；编程预设提供固定人格和当前请求提示，保留 DSH 原生工具。连接失败、超时、取消和未知回执明确呈现，不自动切换到其他模型执行。不伪造浏览经历、不自动向外部平台发送消息，也不直接修改 DSH Session 日志。

先完成根项目构建，再在此目录运行 `npm ci`、`npm run build`、`npm test`。需要 Node >=24.9.0；版本兼容性锁定为 DSH 0.2.2-rc.5。安装流程与打包入口以本目录 README.md 为准。验证使用隔离 DSH_HOME，不安装到真实 Desktop。
