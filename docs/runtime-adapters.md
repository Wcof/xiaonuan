# 小暖前台适配器 v1

小暖核心负责分析输入、准备上下文、维护私人档案和提交成功回合。适配器负责把上下文交给选定的运行工具，并把回答交回来。运行工具的型号、命令行参数和返回格式只出现在适配层。

## 使用现有入口

先按[档案接管与切换](portable-profile.md)准备好单人档案，关闭旧前台。以下命令在源码根目录或含适配器目录的解压包根目录执行。

```bash
python3 -m xiaonuan_adapters list
python3 -m xiaonuan_adapters check codex
python3 -m xiaonuan_adapters switch "$XIAONUAN_HOME" codex
python3 -m xiaonuan_adapters chat "$XIAONUAN_HOME" codex
```

把 codex 换成 alma 或 claude 即可选用其他本地 CLI。切换命令通过检查后才会改动档案中的入口名。chat 必须与当前选项一致，退出用 `/退出`。项目本身不选择模型或计费，所用模型与额度由各执行工具自身配置提供。旧命令 `python3 -m alma_integration "$XIAONUAN_HOME"` 继续可用。

| 入口 | 使用方式 | 能力边界 |
| --- | --- | --- |
| alma | 交互终端调用 alma run | 沿用 Alma 的模型配置与自身管线 |
| codex | 交互终端调用 codex exec | 只读、临时会话，关闭网页搜索、已有记忆读取和子代理 |
| claude | 交互终端调用 claude --print | 关闭会话持久化、内置工具和斜杠命令，限制额外 MCP 服务 |
| hermes | 切换后从宿主加载原生插件 | 由已验证的会话触发钩子，不能由 chat 模拟私聊 |

`check` 只检查声明和命令是否存在。对原生插件只检查声明。不会启动工具或验证登录、模型额度和实际兼容性。版本不支持所列参数时请调整该适配器，系统不会静默重试或切到其他工具。此处的对话入口与 Hermes 委派专业编程的 `xiaonuan_coding` 相互独立。

本地入口要求本人独占的交互终端。仅用户直接输入的 `/记住`、`/更正`、`/忘掉`、`/偏好`、`/记忆`、`/近况` 由本地处理。模型回复中的同名命令只会显示。切换保留授权记忆，当前进程的短期消息不会复制到下一入口。后台模型、资料读取和发送许可不随前台切换。

## 新增命令行工具

工具能从标准输入读取提示并把最终回答单独写到标准输出时，增加一份 JSON 文件即可。将下列内容保存为独立目录下的 `mytool.json`，把命令替换成实际工具的非交互参数。

```json
{
  "version": 1,
  "id": "mytool",
  "transport": "text",
  "command": ["mytool", "run", "--plain"],
  "timeout": 180
}
```

```bash
SPEC="/绝对路径/mytool.json"
python3 -m xiaonuan_adapters check mytool --manifest "$SPEC"
python3 -m xiaonuan_adapters switch "$XIAONUAN_HOME" mytool --manifest "$SPEC"
python3 -m xiaonuan_adapters chat "$XIAONUAN_HOME" mytool --manifest "$SPEC"
```

外部声明需在每次使用时显式指定，路径必须为绝对路径。档案只保存 id，不保存可执行命令。外部声明不能覆盖内置 id。希望随项目分发时，可把审核过的公开声明放入 `xiaonuan_adapters/specs/<id>.json`，会自动出现在 list 和新版分发包中，无须编辑注册表。私人配置、凭据、内部路径和未审核的文件不得放在分发目录。

- id 为小写英文字母开头的 1 至 48 位小写字母、数字、下划线或连字符。version 固定为整数 1。
- command 是参数数组，首项为可执行文件名或绝对路径。没有 shell 展开和字符串插值，工具在空的临时工作目录执行。脚本路径应使用绝对路径。声明不接受模型选择字段，模型由工具自身配置决定。timeout 可省略，默认 180 秒，可设置 1 至 600 秒。
- text 模式把回答要求和请求 JSON 一起写入标准输入。要求工具在成功时只输出非空的最终答复，错误时以非零状态结束。需要从事件流、文件或复杂对象取结果时使用下方 json 模式。
- chat 不会把消息放入命令行参数。工具收到的输入包含 AI 人格、本轮消息、有限召回、可能的自述和近期至多 8 条对话。启动工具时过滤 XIAONUAN_ 开头的环境变量，不传档案路径、身份句柄或写入接口。其他环境变量、宿主权限、插件和独立历史仍可能可用。进程运行在当前用户权限下，临时目录不提供安全隔离。只使用可信程序并核对其数据留存方式。

## 需要自定义协议时

将 transport 设为 `json`，command 指向任意语言实现的转接程序。一次启动处理一个 UTF-8 JSON 对象，读至标准输入结束。下例缩短了上下文内容。

```json
{"version":1,"text":"面试是什么时候？","system_prompt":"已验证的 AI 人格及行为边界","context":{"companion":{"memories":[]}},"intervention":"none"}
```

适配器把 system_prompt 作为行为要求，text 作为用户输入，context 作为只读参考，遵守 intervention 提供的干预要求。用量、事件和调试信息不能混入标准输出。成功时退出码为零，标准输出只允许下列字段。

```json
{"version":1,"reply":"你之前说是周二。"}
```

超时、异常退出、无效版本、空回答或附带写入指令等额外字段都会取消当轮，不推进情绪或回合计数，不重试。项目本身不计费，费用与配额以所用外部工具为准。可用 `python3 tests/adapter_check.py` 检查外部转接程序示例、跨入口召回、失败路径及内置参数。测试只用合成档案和替身程序。

## 原生生命周期与后台

需要在宿主内部接收事件时，在 `<id>-integration/adapter.json` 声明 `{"version":1,"id":"<id>","transport":"hooks"}`，并在同目录实现宿主自己的插件。声明用于发现和检查，安装与加载由该宿主负责。参考 Hermes 插件的处理顺序。

1. 启动时校验声明版本，通过 `profile.opened` 持有档案前台锁。按宿主可信会话核验本人身份，拒绝模型提交身份。多人或群聊不能借用本地单用户会话。
2. 使用 `xiaonuan_core.turns.analyze` 和 `prepare` 取得上下文与重复回合标记。保留唯一会话与回合标识，重复回合不再授权写入。
3. 只在当前回合且本人明确授权时调用核心记忆接口。成功后复核会话并调用 `finish`。失败、中断和卸载时撤销临时授权，卸载后释放锁。
4. 不复制核心档案，不启动另一套自主生活循环。后台仍按[独立后台约定](portable-profile.md)显式接入 `generate` 和 `read`。拥有聊天能力不会自动获得后台任务、私人资料或主动联系权限。
