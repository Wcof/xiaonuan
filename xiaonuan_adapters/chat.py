"""Trusted, local terminal. Adapters may generate replies, never execute memory commands."""
import json
import subprocess
import sys

from xiaonuan_core.companion import RequestError
from xiaonuan_core.runtime import LocalSession
from . import transport


HELP = """普通消息会连同人格、相关记忆和近期对话一起提供给所选模型。
以下本地命令由本人输入，不交给模型执行。
/记住 面试 周二面试
/更正 面试 改到周三
/忘掉 面试
/偏好 listen 以后我难过时先听我说
/记忆  /近况  /退出"""


def local_command(session, text):
    if text == '/近况':
        latest = session.recent_life()
        return {'自述': latest['self_versions'], '日记': latest['diaries']}
    if text == '/记忆':
        return session.memory({'action': 'list'})['memories']
    parts = text.split(maxsplit=2)
    if len(parts) < 2:
        raise ValueError('missing_key')
    command, key = parts[:2]
    if command == '/偏好' and len(parts) == 3:
        return session.memory(dict(action='preference', need=key, evidence=parts[2]))
    action = {'/记住': 'remember', '/更正': 'correct', '/忘掉': 'forget'}.get(command)
    if not action or len(parts) != (2 if action == 'forget' else 3):
        raise ValueError('unknown_command')
    return session.memory(dict(action=action, key=key, evidence=text[1:]))


def run_turn(session, adapter, text, history):
    if adapter.id != session.adapter or adapter.transport == 'hooks':
        raise PermissionError('adapter_mismatch')
    plan = session.prepare(text, history=history)
    try:
        if text.startswith('/'):
            result = local_command(session, text)
            history.clear()
            return json.dumps(result, ensure_ascii=False)
        reply = transport.answer(adapter, text, plan)
        session.finish(reply)
        history.extend([dict(role='user', content=text[-800:]), dict(role='assistant', content=reply[-800:])])
        del history[:-8]
        return reply
    finally:
        session.cancel()


def interact(root, adapter):
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        sys.exit('请在本人独占的交互终端中运行。')
    with LocalSession(root, adapter.id) as session:
        history = []
        print('当前入口为 ' + adapter.id + '。' + HELP)
        while True:
            try:
                text = input('> ').strip()
                if text == '/退出':
                    return
                if text:
                    print(run_turn(session, adapter, text, history))
            except RequestError as exc:
                print(exc.response['action'])
            except (EOFError, KeyboardInterrupt):
                return
            except (OSError, ValueError, subprocess.SubprocessError) as exc:
                print('本轮未能正常返回，请核对结果。未重试或更换工具。', type(exc).__name__)
