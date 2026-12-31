# Hermes 与专业编程 CLI

`xiaonuan_coding` 让主运行时 Hermes 将专业编程任务委派给**同机同账户**安装的 Codex CLI、Claude Code、DeepSeek Harness CLI 或 Kimi CLI：本工具仅核验私人会话、配置范围与可执行文件并生成 `terminal_args`，实际启动、原生审批与进程生命周期（`process`／`process_manage`）均归 Hermes 原生 `terminal`（仅限 `local` 后端，不支持 Docker／SSH 远端）。

## 调用与兜底规则

1. 用户在已核验本人私聊发起编程任务 → Hermes 调用 `xiaonuan_coding(action="prepare", provider="auto"|指定工具, workdir=绝对路径, prompt=任务)` → 返回 `prepared` 与 `terminal_args` 后交给原生 `terminal` 执行，任务结束关闭闲置交互进程。
2. 未启用或 `auto` 无可用候选且**尚未启动**时返回 `native`，由当前 Hermes 自身工具兜底（绝不递归启动 `hermes` 子进程）；显式指定的工具缺失返回 `unavailable`。已启动、拒绝审批、超时或结果未知的任务**禁止自动换 CLI 重跑**。

## 管理员配置与各 CLI 边界

将 `config/coding.example.json` 复制到 `HERMES_HOME/state/xiaonuan-soul/coding.json` 并显式设 `enabled: true`（模型不可修改；目录按真实路径校验防符号链接逃逸；Windows `.cmd`/`.bat` 仅在存在同目录 POSIX shim 时转为 `sh <shim>`，不走 `cmd.exe`）：

| 工具 | 准备参数 | 审批与运行边界 |
| --- | --- | --- |
| `codex` | `--sandbox workspace-write --ask-for-approval on-request -- <prompt>` | PTY 托管，保留原生交互审批 |
| `claude` | `-- <prompt>` | PTY 托管，沿用本机权限策略，不加跳过审批参数 |
| `deepseek` | `dsh --profile headless --permission-mode workspace-write --approval-policy never --json <prompt>` | 非 PTY；`never` 拒绝需批准操作，不绕过沙箱；拒绝 `-` 开头 prompt |
| `kimi` | `kimi --prompt <prompt>` | PTY 托管，保留原生审批，禁用自动批准的 `--print`/`--yolo` |
| `hermes` | 返回 `status="native"` | 当前会话原生工具兜底 |

各 CLI 使用自身认证、模型与计费；请勿向 `prompt` 附加小暖私人记忆或密钥。部署前可用 `python3 hermes-integration/host-check.py --source <Hermes源码> --coding` 校验宿主终端契约。
