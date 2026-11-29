# 大肥鱼系项目与 DeepSeek Desktop 插件调研

核验日期：2026-11-29。范围：公开作者材料、固定提交源码、npm 元数据及本机 Desktop 的只读包检查；没有安装第三方插件、登录平台、调用模型或执行外部发送。

**后续决定：**本文第五节记录改造前快照，第六节的 Desktop 主执行建议已被用户明确纠正并取代。当前方案是 **Hermes 主运行时，DSH 承接编程并提供 Hermes 日常渠道**，见 [架构决定与验收](desktop-bridge-plan.md) 和 [当前安装说明](../dsh-plugin/README.md)。第三方项目的调研结论仍按本文标注的来源与时间理解。

## 结论与证据等级

**小暖可以作为 DeepSeek Harness Desktop 的原生插件存在，并由 Desktop 自己执行会话、工具与后台活动。** 官方提供插件包、配置补丁、独立 Agent 预设和客户端扩展点。要实现这个目标，不能只把现有 Hermes 状态放进一个显示面板。

本报告使用三种标记：

- **源码确认**：本次实际读到代码、包清单或本机安装内容。只证明该版本存在相应实现，不等于真实模型与渠道验收。
- **作者说明**：项目作者的一手介绍；没有独立复现其效果、统计或全部运行状态。
- **建议／待验证**：面向小暖的方案，或者尚未通过目标 Desktop 组合测试的能力。

“近期受关注”是用户提供的背景，本次未统计热度，也不把 GitHub 项目数或演示效果当作流行程度证据。

## 一、先区分同名与近名项目

| 对象 | 已确认定位 | 与 Desktop 的关系 |
| --- | --- | --- |
| X 上 `@dafeifish`，作者 Eason | 作者 2026-10-26 的文章介绍云服务器常驻社交机器人、浏览器脚本收发、DeepSeek 生成、人设与分层记忆；文章当时表示暂不开源 | 本次材料没有证明它发布了可安装的 DSH Desktop 插件，不能把其他项目的插件算到它名下 |
| `Alterssss/dsh-bili-whale` | 开源 B 站鲸鱼；本次固定源码 `package.json` 为 `1.0.2` | 有明确的 Desktop 安装说明、Host 插件、客户端设置页和后台调度源码，是本报告的主要实现样本 |
| `lujingshi1978-glitch/ds-life-and-soul`，Feiyu Life | README 标记 `0.6.1`，本机持续生活智能体；记忆、关系、活动、生活台和平台连接 | 有 DSH 原生插件，但 Windows 独立启动器、生活台和桌面入口不等于嵌入官方 Desktop 设置页；源码中新小屋也不能当作已进入冻结发行包 |

X 原版值得学的是：把人设变成可检查的表达规则；静态提示置前、易变上下文置后；收件去重、优先队列、有限记忆、发送确认及独立健康监测。它的“今日状态”包含模型生成的角色日程，不能直接解释成发生过的现实活动。具体旧文核对见 [作者文章复盘](dafeifish-lessons.md)，其中小暖状态是当时快照，不代表现在仍未实现。

## 二、B 站鲸鱼的整体架构

**源码确认：**它通过 DSH 执行行为，自己实现与 B 站有关的素材、状态和调度业务。

```mermaid
flowchart TD
  UI[Desktop 设置中的养鱼界面] --> API[Host 插件 API 与配置校验]
  API --> CFG[本地配置与账号身份]
  CFG --> S[调度器与工作器]
  S --> SESSION[专用持久会话]
  SESSION --> AGENT[DSH Agent 工具循环]
  AGENT --> CLI[B 站 CLI：读素材与受限写操作]
  CLI --> E[来源事件与发送回执]
  E --> STATE[权威检查点与事务状态]
  STATE --> MEMORY[场景记忆、心情、话题和日记]
  MEMORY --> SESSION
  S --> LLM[宿主 LLM 服务：文本归纳与判断]
  LLM --> STATE
  STATE --> UI
```

### 核心模块及实际做法

| 模块 | 实现入口 | 原理与边界 |
| --- | --- | --- |
| 插件激活与设置 API | `lib/index.js`、`cordis.patch.yml` | 加载时注入 `sessionController`、`webServer`、`connection`；注册设置、账号、状态等接口并启动调度，卸载时撤销路由和停止调度 |
| 桌面设置页 | `lib/client.js` | 浏览器插件工厂通过 `settings.section` 插槽注册“养鱼”；使用同源 `/dsh-bili/api/*` 访问后台，旧独立页面入口已退出使用 |
| 作息与监听 | `lib/scheduler.js`、`wake-run.js` | 轮询到期计划与入站消息；tick 不等于每次都调模型；维护忙碌、取消和健康状态，分离浏览、私信与公开任务 |
| 会话投递 | `scoped-delivery.js`、`session-delivery.js` | 按账号、主人、场景和会话角色隔离；创建或续接会话，拼接人格、行为章节与有界记忆，再调用 `sessionController.prompt()`；接受入队与平台发出分别记账 |
| 素材工具 | `tools/bili.mjs` 及工具模块 | 字幕、简介、评论等文本阅读；画面链由下载、ffmpeg 抽帧与拼图组成，需所选模型支持图像；不能把取到字幕等同看完整视频 |
| 归纳、心情、日记 | `formation-worker.js`、`affect-worker.js`、`diary-worker.js` | 从真实来源批量生成提案、话题和叙事；允许空结果，校验 JSON、来源、租约与有效期，不将模型输出直接视为事实 |
| 状态与恢复 | `LIFE-STATE-CONTRACT.md` 所列存储模块 | `checkpoint.json` 为权威，`state.json` 为兼容投影；锁、修订号、原子提交；已确认副作用不因投影失败而重放 |

长期记忆、心情和分享欲是不同状态。公开分享只使用满足公开来源条件的话题；“表达覆盖核对”确认正文确实表达了话题后才结算。两本日记的 Markdown 是已提交日记事件的派生视图，私人日记不主动推送。由此产生的连续性是工程化状态连续性，不是对意识或真实情感的证明。

**待验证：**本次没有运行鲸鱼全部测试或真实 B 站链路；README 所述效果、自然运行稳定性与全部权限覆盖不能仅凭源码存在判定通过。

## 三、它怎样调用 DeepSeek

**源码确认有两条调用路径。**

1. **需要工具的行为回合**：调度器 → 场景会话 → `sessionController.prompt({ requestId, sessionId, mode: 'queue', content }, signal)` → DSH Agent → 宿主选择的模型 → 工具执行与结果回填。模型负责决定和表达，宿主负责会话、执行与审批；平台工具另做业务范围和发送检查。
2. **不需要工具的后台整理**：`createHostTextComplete()` 读取 `agentDefaultModel.currentSelection()`，再调用 `ctx.llm.stream()`。归纳、心情和日记工作器使用这条短请求链，限制输入输出、超时和终止原因；遇到工具调用拒绝，不把正文中的指令拿去执行。

插件没有必要另外保存一份 DeepSeek API key。DSH 的模型提供方管理认证、模型路由、流式响应与用量；官方当前源码分别提供 API key 与账号认证入口，并说明二者不互相兜底。具体可选模型和图像能力以目标宿主当前配置及模型目录为准。

本次看到的是正常模型调用与应用编排，没有找到该鲸鱼项目训练专用模型或修改 DeepSeek 模型权重的证据。

## 四、以插件存在于 DeepSeek Harness Desktop 的具体机制

### 1．三个入口共同组成插件

| 入口 | 职责 |
| --- | --- |
| `package.json` 的根导出与 `dsh.bundle.patch` | 声明 Host 运行代码和配置补丁入口 |
| `cordis.patch.yml` | 把插件挂入 profile；也可注册专用 Agent 预设，限定人格与工具作用域 |
| `exports['./client']` 与 `dsh.client` | 声明客户端资源；工厂通过宿主插槽提供设置、面板或会话附属界面 |

`dsh.client.platform = 'web'` 并不表示只能在普通浏览器里使用。Desktop 是承载完整 DSH Web 客户端的 Electron 应用，客户端插件也在这个页面环境中加载。前端提供交互，Host 插件承担文件、模型、定时器和平台请求；UI 关闭或重绘不应创建第二套后台执行循环。

### 2．安装和版本选择

官方 CLI 明确区分 npm 版命令与 Desktop 自带命令：管理 `desktop` profile 必须使用对应 Desktop 安装提供的 `dsh`。npm 版命令不负责管理它，Web profile 的安装结果也不会自然出现在 Desktop。

以下是说明用命令，本次未执行：

```bash
# 使用目标 Desktop 提供的 dsh；先确认应用版本和运行状态。
dsh --version
dsh plugin --profile desktop add /absolute/path/to/plugin-package.tgz

# 本地开发目录方式，鲸鱼 README 使用这类入口。
dsh plugin --profile desktop add link:/absolute/path/to/dsh-bili-whale
```

实际也可以使用宿主 Plugin Manager。保存配置、装入包、启用 bundle、Host 激活和客户端显示是不同结果；应分别核对。替换已加载 JavaScript 包后按宿主要求重启，不凭安装命令成功宣称已经生效。

版本事实：

- 本机 `/Applications/DeepSeek Harness.app` 的 Info.plist 和包内两个 `package.json` 均为 `0.2.2-rc.5`。
- 本次 npm 查询的 `latest` 与 `next` 均为 `0.2.2-rc.5`，该版发布时间为 2026-11-18；`alpha` 为 `0.2.3-alpha.3`。不同标签不能混称同一个“最新版”。
- 鲸鱼固定源码标记 `1.0.2`；查询 npm 同名包返回 404，因此本报告不提供“直接从 npm 同名包安装”的保证。
- 官方仓库仍标明开发预览与可能发生不兼容变更。主线源码与本机发行版分别核对，不能互相替代。

### 3．普通聊天与自主活动的调用边界

普通聊天可通过专用预设注册人格与记忆工具，在 `agent/pre-step` 组装有来源的当前上下文，交给宿主 AgentLoop。工具返回才代表具体操作结果，模型口头说“记住了”不算持久化成功。

后台活动由 Host 中唯一的调度所有者触发。鲸鱼使用自己的定时器和专用会话；新插件也可以按锁定版本采用官方 Agent／调度服务。二者不可未经协调同时调度同一角色。不要把“伪装成用户发了一条消息”当作当前用户授权：本机 `rc.5` 的 `sessionController.prompt()` 会生成 `source.kind = user`，因此新设计的内部唤醒还需要可信的业务来源和授权范围，不能只检查消息角色。

### 4．Desktop 生命周期与交互边界

- 官方 Desktop 文档说明：关闭主窗口通常隐藏窗口，Host 继续运行；完全退出会关闭 Host。计算机休眠、退出、重启之后的持续运行不能由“关窗口继续跑”推导出来。
- 当前 Desktop 页面使用 `dsh-app://app/`。Electron 向自有 Host 转发请求并处理认证；插件应使用宿主支持的通信与信任检查，不把随机后台端口或自身 HTTP 同源假设硬编码进去。
- 设置页选择账号、主人、范围、作息、限额和开启状态；模型不能自行扩大这些配置。平台写权限、模型执行权限和网页读取权限应独立解释。
- Host 插件是本机代码；官方安全说明并未承诺第三方插件具有完整安全沙箱。前端显示为插件卡片不构成隔离保证。
- 工具原始结果、记忆与日记进入模型时仍会传给模型提供方；“本地存储”不等于内容从不出设备。

## 五、小暖改造前的能力与差距

**本地源码确认：**

| 项目 | 当前事实 | Desktop 影响 |
| --- | --- | --- |
| 原生预设与工具 | 已有 `dsh-xiaonuan` 包、独立预设、scoped prompt、`agent/pre-step` 与记忆工具 | 有原生插件基础，无需把 Hermes 整体塞进 Desktop |
| 兼容版本 | `engines.dsh` 及 DSH peers 仍锁定 `0.2.2-rc.1` | 本机 `rc.5` 不在当前声明范围，不能靠放宽版本字符串代替迁移测试 |
| 生活台 | 目前查询 Hermes 状态，前端仅接受 `http:`／`https:` | 当前 `dsh-app:` 会进入 unsupported 分支；后台还限定本机 HTTP 同源，需要按 Desktop 通信契约改造 |
| 自主生活 | 执行所有者是 Hermes；DSH 不创建生活循环 | Desktop 还不能独立承接已有完整生活能力 |
| 记忆身份 | DSH 按会话 ID 隔离；Hermes 按宿主身份管理 | 不能把“同一个昵称”当成跨宿主同一身份，也不能宣称已跨会话连续 |
| 验证 | 已有 `rc.1` 隔离组件测试及前续 Hermes 检查 | 尚不能声称 `rc.5` Desktop 的界面、卸载、恢复与真实模型链已验收 |

代码依据：[包清单](../dsh-plugin/package.json)、[预设入口](../dsh-plugin/lib/index.js)、[客户端入口](../dsh-plugin/lib/life-client-entry.js)、[生活台后端](../dsh-plugin/lib/life-panel.js)、[DSH 目录规则](../dsh-plugin/AGENTS.md)。

## 六、已被取代的 Desktop 优先建议

**建议，尚未实施：**把 Desktop 的小暖原生预设和生活插件作为主产品入口；共享人格配置、情绪算法、来源与状态语义，Hermes 保留另一宿主适配。同一角色的自主活动和权威记忆同时只由一个宿主拥有，另一端要么只读，要么使用明确独立的身份。

这与旧报告“优先 Hermes 执行、DSH 只显示”的建议不同，是根据本次 Desktop 优先目标提出的新方案。当前项目规则与运行代码尚未切换，不把建议写成已实现状态。

实施顺序：

1. 以本机 `rc.5` 为目标，迁移并验证预设、钩子、工具、包元数据及依赖范围；先用脚本模型跑完整会话、取消与卸载。
2. 实现原生设置和生活页，使用 Desktop 支持的通信方式；验收 `dsh-app:`、登录态、失败显示及重启，不仅检查浏览器 Web。
3. 增加 DSH 的后台生活适配，接通受限调用、用量、来源、日记、取消、恢复和静默时段。迁移 Hermes 中 Python 逻辑时应复用行为规范与测试，不假设现有 Python 模块可以直接作为 JS 插件导入。
4. 明确角色与所有者绑定、跨会话记忆和宿主切换协议，禁止双调度和双写同一份权威状态。
5. 最后做真实模型与一项实际渠道验收，测量错误记忆、虚构经历、打扰次数、费用与重启恢复。没有需要时，不把 B 站发布、评论或私信功能硬塞进小暖。

验收应区分：可安装、可激活、可显示、可完成任务、可恢复、真实体验达标。人格拟真程度没有“完美级”的客观保证，应该用具体场景和可复现结果判断。

## 一手来源与核验范围

- X 作者原文：`https://x.com/Remake___/status/2114696368883429580`。本次通过 FxTwitter 返回的作者文章正文复核；未取得作者运行源码，也未证明文章之后仍然不开源。
- 鲸鱼固定提交：`10af44cd4b8249de064e4b662aa2b8e73fb0c58e`，仓库 `https://github.com/Alterssss/dsh-bili-whale`。已读 README、package、bundle、Host、Client、调度、会话投递、模型调用、三个工作器及状态契约。
- Feiyu Life：`https://github.com/lujingshi1978-glitch/ds-life-and-soul` 的当前 README。本轮只用于区分项目与产品入口，不宣称重新审计其全部代码。
- 官方 DSH 固定提交：`841f76d3c51966375ebed9b25512ebce4ac02079`，仓库 `https://github.com/deepseek-ai/deepseek-harness`。重点核对 `apps/desktop/README.md`、`apps/cli/README.md`、Agent preset、UI/Host 插件参考、LLM DeepSeek 适配与安全说明。
- npm：`https://registry.npmjs.org/@deepseek-ai/dsh`。标签和发布时间来自本次返回的 registry 元数据。
- 本机发行版：只读检查 `/Applications/DeepSeek Harness.app/Contents/Info.plist` 与 `Contents/Resources/app.asar`，提取 `rc.5` 官方 UI/Host 插件参考及 `dsh-api-session-controller` 源码；没有修改应用、profile、凭据或用户会话。

临时来源快照：项目 `.tmp/soul-regression/desktop-fish-research-3bfddpau/`。最终结论保存在本文，不依赖临时目录运行。没有进行热度统计、完整第三方代码安全审计、第三方插件实装、真实模型评测或外部发送；这些范围不标记为已验证。
