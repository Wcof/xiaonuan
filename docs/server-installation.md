# 服务器安装包说明

浏览器、文档、RSS、多账号邮箱和默认 skills 随 `1.6.1` 打包，安装入口默认一次安装完整清单。范围、依赖和 AI 初始化指令见 [Hermes 扩展清单与初始化](hermes-addons.md)。

交付物为 `xiaonuan-server-1.6.1.zip`，内含预构建 Hermes Soul 插件及共享情绪引擎、人格初始化、扩展清单、授权资料与语义模块及离线检查。保留小暖的 AI 人格，使用者资料采用中性模板；不含维护者 `master` 资料、密钥、对话、状态、日志、Git 历史或 node_modules。可选 Desktop 包为 `dsh-xiaonuan-0.2.0.tgz`，两者分别安装。

安装代码不等于迁移私人身份：新服务器没有自动获得你的姓名、旧对话或本机记忆。本人私聊可通过明确的“请记住……”建立资料，再重开会话验证；迁移旧资料须先确定来源、目标身份和范围，不能将 `master` 放入所有会话共享的系统提示。`/new` 不删除已保存的插件记忆。

## 服务器前置条件

- 已安装并可正常对话的 Hermes；插件不自动安装 Hermes 或专业 CLI。
- Node.js 18+，以及 Hermes 使用的 Python 3.9+ 和 IANA 时区数据。Windows 环境若缺少时区，需在该 Python 环境提供 `tzdata`；离线检查会明确失败。
- Hermes 与专业 CLI 同机，使用同一运行账户；编程项目位于服务器。Windows 原生终端需 Git Bash。

Linux／Ubuntu、macOS、Windows 都有对应路径与锁实现。Windows 的数据保护依赖用户目录 ACL，POSIX `0600/0700` 不能宣称提供 Windows ACL 隔离；使用私人账户目录与本地文件系统。网络共享盘不在文件锁验收范围内。

## 解压与离线检查

将 ZIP 和 `.sha256` 上传到服务器，校验下载完整性并解压到自己的目录。此校验不是发行签名。进入解压的 `xiaonuan-server-1.6.1` 目录，执行：

```bash
python3 verify.py
```

Windows 使用 Hermes 所在 Python 的 `python verify.py`。脚本核对包文件哈希、Python／Node 版本、时区及人格解析，不启动宿主或编程 CLI。安装包已经预构建，不需要在服务器执行 `npm ci`。

默认扩展安装需要网络及已核验的 Hermes 源码版本；包不内置 Chromium、文档依赖或邮箱二进制。只更新 Soul 或离线安装运行代码时使用 `--addons none`，扩展之后单独安装；不能把离线预检通过解释为扩展已安装。

想创建自己的伙伴或设置使用者称呼时，运行 `node init-persona.mjs`；未初始化则沿用包内小暖人格和中性称呼。已存在 `config/persona.local.json` 时向导不会覆盖。新增该文件不改变原始包文件哈希。

安装前使用 Hermes 的 Python 对实际宿主源码执行接口预检：

```bash
python3 hermes-integration/host-check.py --source /absolute/hermes/source --coding --memory
```

检查器识别集中于 `hermes_cli/plugins.py` 和拆分到 `hermes_cli/plugins_context.py` 的接口布局，仍逐项检查钩子、会话范围、发送授权和终端参数。静态检查通过只说明源码契约匹配，安装后还需确认实际加载和工具注册。

## 安装到目标 Hermes

所有路径应指向服务器，不能照搬开发电脑路径。优先显式指定实际 Hermes home，并使用 Hermes 的 Python：

```bash
python3 hermes-integration/install.py --home /absolute/hermes/home --service-mode portable
```

Windows 示例：

```powershell
python hermes-integration/install.py --home "C:\Users\you\AppData\Local\hermes" --service-mode portable
```

未指定 home 时尊重 `HERMES_HOME`，否则 Unix 为 `~/.hermes`，Windows 为 `%LOCALAPPDATA%/hermes`。安装创建独立 runtime、插件加载器和更新备份，保留旧状态与固定人格覆盖。不会启用插件、重启宿主、创建认证或启动服务。

`portable` 不创建任何系统计划任务。安装器输出 runtime 内 `maintenance.json`，含真实 Python 路径、维护脚本路径和 `HERMES_HOME`。需自动反思时，由管理员使用该文件中的命令配置每小时衰减与北京时间每日 02:00 反思；macOS 可使用 launchd，Windows 可使用任务计划程序。未配置时普通对话会计算按时间衰减，定期反思不运行。

Linux 若使用 systemd，可将安装命令改为 `--service-mode systemd`。该模式只生成用户服务单元；下面的启用命令才会修改运行状态，应在服务器执行：

```bash
export HERMES_HOME="/absolute/hermes/home"
hermes plugins enable xiaonuan-soul
hermes plugins list
```

Windows 使用 `$env:HERMES_HOME = "C:\Users\you\AppData\Local\hermes"`。之后重开 Hermes CLI，或按服务器现有进程管理方式重启网关。仅 systemd 模式可执行：

```bash
systemctl --user daemon-reload
systemctl --user enable --now xiaonuan-soul-decay.timer xiaonuan-soul-reflection.timer
```

不要假设服务器一定存在 `hermes-gateway.service`；以实际部署为准。

## 启用专业 CLI

管理员将 `config/coding.example.json` 复制到 `<Hermes home>/state/xiaonuan-soul/coding.json`，填写允许的项目根目录、CLI 可执行路径和优先顺序，再将 `enabled` 改为 `true`。默认关闭。完整参数、原生审批与故障边界见同包 `CODING.md`，源码目录中对应 `docs/coding-cli.md`。

不必安装所有 CLI。自动选择仅跳过未启用或未发现的候选；明确选中的工具缺失会报不可用。登录失败、审批阻塞或执行失败不会自动换工具重跑。

## Desktop 远程连接

可选的 DSH 插件安装在 Desktop 所在机器，精确适配 `0.2.2-rc.5`。它提供 Hermes 日常和 DSH 编程两个预设，日常连接服务器上的 Hermes Runs API。远程地址必须 HTTPS；HTTP 仅允许 loopback，因此 SSH 隧道也可以连接本机 loopback。插件不替你开放端口、配置 TLS 或修改防火墙。

地址、凭据、任务控制和身份绑定按同包 `DESKTOP.md` 操作，源码中对应 `dsh-plugin/README.md`。本人独占 profile／API key 时，可在服务器显式执行 `identity-admin.py`，将 API 入口映射到 CLI 的小暖状态。未绑定时保持身份隔离。只读生活台读取 Desktop 本机路径；它不会通过远程 API 同步服务器档案。

## 私人资料与总结模型

安装包包含授权资料、分层语义模块、`memory-admin.py` 和 `config/memory.example.json`。安装不会启用后台总结，也不迁入私人来源。项目不提供模型或计费；启用、自然周期、宿主辅助任务、未决调用恢复和私有导出按 [私人记忆手册](private-memory.md) 执行。

## 服务器验收

1. 离线检查成功；插件列表中启用 `xiaonuan-soul`，能调用 `xiaonuan_companion`、`xiaonuan_life` 和 `xiaonuan_coding`。微信发送 `/new` 后，再发普通消息“你是谁”，确认回答使用配置中的助手名字；另外询问底层模型时应如实回答。`/new` 的模型信息是宿主回执，不是人格自我介绍；`/newsession` 不是本次验收宿主的有效命令。
2. 在隔离身份用合成姓名验证“请记住，我叫测试甲”保存成功后，`/new` 再问“我是谁”；另测无已存姓名时不捏造身份、不声称初次相识。继续验证更正、遗忘、暂停和其他用户隔离；普通对话不启动专业 CLI。
3. 在独立测试项目发起一个编程任务：确认选择的 CLI、真实目录、原生审批、输出、退出状态和改动；实际运行测试，不能只看模型说“完成”。
4. 验证缺失工具、错误目录、拒绝审批、中断和进程停止；已启动任务不被其他 CLI 自动重复执行。
5. 若启用 Desktop，验证日常回复由 Hermes 返回、DSH 编程预设保留原生工具，以及网络断连后可查原任务、不重复提交。

自主生活和外部联系仍默认关闭，启用需要另行填写有效期、来源与目标许可，模型与计费由宿主自身管理；安装体验不要求开启。当前交付通过代码与隔离回归，真实服务器、宿主工具、CLI 登录及原生 Windows／Linux 运行应以这份验收结果为准。

同一 Hermes home 的 Soul 更新使用独占事务锁，覆盖备份、运行副本和入口发布；锁等待最多 30 秒。锁文件存在不代表仍有安装进程，正常结束由操作系统释放锁，不要删除正在使用的锁文件。
