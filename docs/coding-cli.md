# Hermes 与专业编程 CLI

Hermes Soul `1.5.2` 将 Hermes 作为日常对话、工具、私人记忆和自主生活的主体。专业编程 CLI 与 Hermes 安装在同一台机器；DeepSeek Harness Desktop 是可选渠道。此适配不从远端服务器操作另一台电脑的代码。

## 调用流程

1. 用户提出编程任务，可指定 Codex、Claude Code、DeepSeek Harness CLI 或 Kimi。普通对话和简单任务继续使用 Hermes。
2. Hermes 调用 `xiaonuan_coding(action="prepare", provider="auto", workdir=绝对路径, prompt=任务)`。工具复核当前私人会话、管理员配置、同机 terminal 后端、目录与可执行文件。
3. 工具返回 `prepared` 和 `terminal_args`。这时尚未启动任何程序；Hermes 将参数交给自己的 `terminal`，原生终端审批继续生效。
4. Hermes 保存 terminal 返回的进程 ID，使用其原生 `process`／`process_manage` 查询输出、发送经用户授权的输入或停止进程。名称以目标宿主工具列表为准。
5. 专业 CLI 的结果回到 Hermes，由 Hermes 报告实际修改、测试和阻塞。交互 CLI 回答完成后可能仍等待下一轮输入，Hermes 应停止闲置进程。

`native` 只表示未启动且应使用当前 Hermes 工具，不递归启动 `hermes` 子进程。明确选择的工具缺失时返回 `unavailable`。任何已启动、失败、超时或结果不明的任务都不能自动换 CLI 重跑。这里复用模型与宿主的工具编排；它不是一个独立任务队列，也不保证模型总能自动完成原生 TUI 交互。

## 管理员配置

先将发行包 `config/coding.example.json` 复制到目标 `HERMES_HOME/state/xiaonuan-soul/coding.json`，编辑后显式启用。模型工具不能修改该配置。示例：

```json
{
  "version": 1,
  "enabled": true,
  "workspace_roots": ["/srv/projects"],
  "priority": ["codex", "claude", "deepseek", "kimi"],
  "providers": {
    "codex": {"enabled": true, "executable": "codex"},
    "claude": {"enabled": true, "executable": "claude"},
    "deepseek": {"enabled": true, "executable": "dsh"},
    "kimi": {"enabled": true, "executable": "kimi"}
  }
}
```

Windows 路径使用 JSON 转义，例如 `"C:\\projects"`；也可使用 `"C:/projects"`。服务进程 PATH 与登录终端可能不同，生产配置建议填写 CLI 绝对路径。适配器只检查文件存在，不启动 CLI 查询版本、不下载软件、不处理认证。`status` 可查看本会话中可发现的 CLI；存在不等于已登录或可用。

目录通过真实路径解析，拒绝相对路径和指向许可范围外的符号链接。该许可限制启动工作目录，不是操作系统文件沙箱；各 CLI 能访问哪些文件仍由其本身的权限、沙箱和运行账户决定。当前仅允许 Hermes `terminal` 的 `local` 后端；Docker、SSH 等后端不在此同机适配范围内。

## CLI 适配方式与边界

| 工具 | 启动方式 | 审批与结果 |
| --- | --- | --- |
| Codex CLI | 原生交互模式，`--sandbox workspace-write --ask-for-approval on-request` | 保留原生审批；Hermes PTY 托管。原生 TUI 与登录需在服务器验收 |
| Claude Code | 原生交互模式，任务作为一个参数 | 沿用管理员配置的权限策略，不添加跳过审批参数；PTY 托管 |
| DeepSeek CLI | 明确指官方 `dsh --profile headless --permission-mode workspace-write --approval-policy never --json` | `never` 表示需要批准的操作被拒绝；headless 没有实时批准通道。退出码为零且最终 `reason.kind=completed` 才可视为运行完成 |
| Kimi CLI | `kimi --prompt`，原生交互模式 | 保留原生审批；不用会自动批准工具的 `--print`／`--yolo`／`--afk` |
| Hermes | 当前会话自身工具 | 未配置或没有可用候选时兜底，不创建另一个 Hermes |

所有 CLI 使用自己的账号、模型、计费与会话目录，不自动继承 Hermes 的模型配置。DSH headless 默认使用运行环境或自身 `.env` 的 API 认证，不自动继承 Desktop 登录；本插件不读取这些密钥。外部 CLI 输出、提示与工程内容会进入 Hermes 的工具历史，须按私人项目数据管理。

macOS／Linux 使用 Hermes 的 POSIX shell。Windows 原生 Hermes 的终端需要 Git Bash；npm 的 `.cmd`／`.bat` 仅在存在同目录 POSIX shim 时转换为 `sh <shim>`，没有时明确拒绝，不通过 `cmd.exe` 二次解析任务。PTY 不可用或降级为管道时，不能假装交互审批可用；应停止该进程并由用户处理环境。

## 来源与验证

已核对官方 Hermes 提交 `bcda26ea60cd839f4f149e0d82b85ac669ec0da5` 的 `tools/terminal_tool.py`、`tools/process_registry.py` 和 `hermes_cli/plugins_context.py`。安装后可运行 `host-check.py --source <Hermes 源码目录> --coding` 核对当前终端参数和后端解析接口。此检查读取源码，不启动宿主。

DSH 依据官方 Desktop `0.2.2-rc.5` 内附 `dsh-headless` 与 `dsh-user-approval` 的源码、README；其 headless 单次运行、权限预设、审批拒绝与认证边界均为已确认信息。Kimi 依据 MoonshotAI/kimi-cli 的 `src/kimi_cli/cli/__init__.py`：print 模式设置 `runtime_afk` 并自动批准工具。Codex／Claude 参数依据本轮之前已存在命令的帮助输出。没有声称这是所有 CLI 的统一版本认证。

参考仓库：

- https://github.com/NousResearch/hermes-agent/tree/bcda26ea60cd839f4f149e0d82b85ac669ec0da5
- https://github.com/deepseek-ai/deepseek-harness
- https://github.com/MoonshotAI/kimi-cli
- https://github.com/openai/codex
- https://code.claude.com/docs/en/cli-reference

隔离回归覆盖四类 argv、shell 特殊字符、中文路径、缺失工具、目录逃逸、私人会话撤销、错误后端和 Windows shim 分支。实际专业 CLI、真实模型、Windows／Linux 实机及远程服务器执行留待部署后验收。桌面桥的真实宿主测试不能代替这些 CLI 的实测。
