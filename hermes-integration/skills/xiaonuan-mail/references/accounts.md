# 邮箱账号连接

安装只准备工具。实际使用必须由账号所有者分别启用邮件协议／同意 OAuth；能解析账号样例不表示已登录，也不能保证所有企业租户政策都允许连接。

## 私有配置

从同一 skill 的 `assets/accounts.example.toml` 取所需账号段落，保存为 `<Hermes home>/addons/xiaonuan/accounts.toml`。保留已有文件，追加时核对账号名不冲突；不原样启用全部样例。POSIX 目录使用 0700、文件使用 0600；Windows 使用当前用户私有目录的 ACL。

`email`／`username` 填实际邮箱。把 `exit 78` 换成部署者选用的密码管理器或 OAuth token 获取命令；样例故意失败，不包含密码。凭据不得存进此 skill、Git、普通配置、命令行参数或聊天。客户端读取 secret command 的 stdout，不要单独执行该命令来把密码／token 打印给模型。

## 三类供应商

| 类型 | 登录条件 | 连接方式 |
| --- | --- | --- |
| QQ／163／普通 IMAP | 启用 IMAP／SMTP，取得供应商要求的客户端授权码 | 对应 IMAP／SMTP 样例；主机、端口以账号服务商为准 |
| Gmail | 账号允许应用密码时使用应用密码；否则 OAuth | IMAP 样例或 `gmail-api`；本地化文件夹用实际列表核对 |
| Outlook／Microsoft 365 | OAuth，组织可能要求管理员批准 | `outlook` 的 Microsoft Graph 样例；不能将登录密码当作 Graph token |

多个 QQ、Gmail 或 Outlook 账号可以分别命名，如 `qq-personal`、`gmail-work`。所有命令显式带 `-a`；配置最多一个 `default = true`。

OAuth token 必须有自动刷新来源，不能把短期 access token 写死。扩展包同时安装 Ortie 3.1.0，位于 `<Hermes home>/tools/xiaonuan-addons/ortie-3.1.0/bin/ortie`（Windows 为 `.exe`）。通过 `token show` 的输出供 Himalaya 的 secret command 消费，模型不单独调用它查看 token。

`assets/oauth.example.toml` 提供 Google 只读邮箱和 Microsoft Graph 只读邮箱的起点。填入本人注册的应用 client ID、实际安全存储读写命令，再保存到 `<Hermes home>/addons/xiaonuan/oauth.toml`；不直接照抄第三方应用的全量权限。Microsoft 的 device flow 必须由应用注册和租户政策允许；Google 使用 Desktop OAuth client 与服务器 loopback 重定向，远程登录需要对应 SSH 端口转发。凭据管理器须先配置为当前运行用户可用，不能把没有初始化的 `pass`／keyring 当作可用存储。

首次登录由用户完成提供商授权，登录后只检查元数据：

```bash
OAUTH="$HERMES_HOME/tools/xiaonuan-addons/ortie-3.1.0/bin/ortie"
OAUTH_CONFIG="$HERMES_HOME/addons/xiaonuan/oauth.toml"
"$OAUTH" -c "$OAUTH_CONFIG" -a outlook auth get
"$OAUTH" -c "$OAUTH_CONFIG" -a outlook token inspect --json
```

Himalaya 的 `msgraph.auth.token.command` 填上面 Ortie 的**绝对路径**与 `-c`、账号名、`token show` 参数数组。它自行取 token 并刷新，终端回执不应打印 token。Google API 同理使用 `gmail.auth.token.command`。发送权限不包含在只读样例中，后续有需要时再增加并重新授权；工具本身不是强制隔离沙箱，权限范围由 OAuth／邮箱服务端实际执行。

Google 日历／网盘／表格的连接由 `google-workspace/scripts/setup.py` 管理；先 `--check`，选择服务范围后再按该 skill 完成 OAuth。它与邮箱客户端是两个独立授权入口，安装一个不代表另一个已登录。

## 连接验证

```bash
MAIL="$HERMES_HOME/tools/xiaonuan-addons/himalaya-3.0.0/bin/himalaya"
MAIL_CONFIG="$HERMES_HOME/addons/xiaonuan/accounts.toml"
"$MAIL" -c "$MAIL_CONFIG" account list --json
"$MAIL" -c "$MAIL_CONFIG" -a qq account check --json
"$MAIL" -c "$MAIL_CONFIG" -a qq mailbox list --json
"$MAIL" -c "$MAIL_CONFIG" -a qq envelope list --page-size 5 --json
```

`account list` 只验证配置与编译支持；`account check` 才尝试真实后端连接。测试不发送邮件，不移动／删除／标记邮件。报告各账号的已连接、缺少授权、被供应商拒绝和未验证状态，不能合并成一个“全部可用”。

官方依据：

- https://github.com/pimalaya/himalaya/tree/v3.0.0
- https://github.com/pimalaya/himalaya/blob/v3.0.0/config.sample.toml
- https://github.com/pimalaya/himalaya/blob/v3.0.0/MIGRATION.md
- https://github.com/pimalaya/ortie
