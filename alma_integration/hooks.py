"""Alma file hook. No prompts or message text are logged or stored by this handler."""
import json
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys

from xiaonuan_core import locks, state
from . import bot

CONFIG = Path.home() / '.config/alma/hooks.json'
EVENT = 'chat.system.transform'


def read_config():
    if CONFIG.is_symlink():
        raise ValueError('invalid_hooks_path')
    raw = CONFIG.read_bytes() if CONFIG.exists() else None
    config = json.loads(raw) if raw is not None else {}
    if not isinstance(config, dict) or not isinstance(config.get('hooks', {}), dict):
        raise ValueError('invalid_hooks')
    entries = config.get('hooks', {}).get(EVENT, [])
    if not isinstance(entries, list) or any(not isinstance(v, dict) for v in entries):
        raise ValueError('invalid_hook_entries')
    return raw, config, entries


def tag(slug):
    return 'xiaonuan-private-v1/' + slug


def registered(slug, thread):
    return any(row.get('id') == tag(slug) and row.get('thread') == thread
               and any(h.get('enabled', True) and h.get('command') for h in row.get('hooks', []))
               for row in read_config()[2])


def update(slug, entry):
    with locks.acquire_lock(bot.HOME / 'hooks.lock'):
        raw, config, entries = read_config()
        keep = [row for row in entries if row.get('id') != tag(slug)]
        if entry:
            keep.append(entry)
        if keep == entries:
            return
        if keep:
            config.setdefault('hooks', {})[EVENT] = keep
        else:
            config['hooks'].pop(EVENT)
        if read_config()[0] != raw:
            raise RuntimeError('hooks_changed')
        state.write(CONFIG, config)


def install(slug, thread):
    node, alma = shutil.which('node'), shutil.which('alma')
    # Alma prepends a per-process scratch CLI to a chat's PATH. It expires on restart.
    if alma and Path.home() / '.config/alma/scratch' in Path(alma).parents:
        alma = shutil.which(str(Path.home() / '.local/bin/alma'))
    if not node or not alma or not re.fullmatch(r'[a-zA-Z0-9_-]{1,160}', thread):
        raise ValueError('invalid_hook_environment')
    cmd = 'cd ' + shlex.quote(str(bot.ROOT)) + ' && exec ' + shlex.join(
        [sys.executable, '-m', 'alma_integration.hooks', slug, thread, alma, node])
    update(slug, {'id': tag(slug), 'thread': thread, 'matcher': '.*',
                  'hooks': [{'type': 'command', 'command': cmd, 'timeout': 8000}]})


def uninstall(slug):
    update(slug, None)


def query(cli, *args):
    return json.loads(subprocess.run([cli, 'thread', *args, '--json'], capture_output=True,
                                     stdin=subprocess.DEVNULL, encoding='utf-8', timeout=2, check=True).stdout)


def host_soul(cli, slug):
    return subprocess.run([cli, 'bot', 'soul', slug], capture_output=True,
                          stdin=subprocess.DEVNULL, encoding='utf-8', timeout=2, check=True).stdout.strip()


def private_thread(info, slug, binding):
    dm = info['metadata'].get('botDm', {})
    return (info['id'] == binding[1] and not info.get('parentThreadId')
            and dm.get('slug') == slug and dm.get('botId') == binding[0])


def transform(event, slug, thread, cli, node):
    if event.get('hook') != EVENT or event['input'].get('threadId') != thread:
        return {}
    prompt = event['input']['systemPrompt']
    if not isinstance(prompt, str) or not prompt or not re.fullmatch('[a-z][a-z0-9-]{0,31}', slug):
        return {}
    path = bot.HOME / (slug + '.json')
    record = bot.load(path)
    if record['binding'][1] != thread:
        return {}
    info = query(cli, 'info', thread)
    if not private_thread(info, slug, record['binding']):
        return {}
    total = info['messagesTotal']
    page = query(cli, 'messages', thread, '2', '--full', '--offset', str(max(0, total - 2)))
    if page['total'] != total or page.get('sourceTextTruncated') or page.get('hasMore'):
        return {}
    row = next((m for m in reversed(page['messages']) if m['message']['role'] == 'user'), None)
    if not row or row['threadId'] != thread or not row['id'] or row['id'] not in info['metadata']['activePath']:
        return {}
    text = '\n'.join(p['text'] for p in row['message']['parts'] if p['type'] == 'text')
    if not text.strip():
        return {}
    host_managed = record.get('mode') == 'attached'
    if 'proposal' in record:
        if bot.digest(record['prompt']) != record['soul_hash']:
            return {}
        soul_text = host_soul(cli, slug)
        host_managed = bool(soul_text and soul_text != '(empty)'
                            and record['proposal'] not in soul_text
                            and bot.digest(soul_text) != record.get('initial_soul_hash'))
        if not host_managed:
            prompt += '\n\n' + record['prompt']
    result = bot.advance(path, record['binding'], row['id'], text, node=node)
    extra = json.dumps(result, ensure_ascii=False, separators=(',', ':'))
    notice = ('本轮情绪已由 XiaoNuan 自动分析并保存，不要再调用 alma emotion、set-context、'
              'set-base 或其他命令来查询、写入或同步情绪。单纯表达感受时直接对话，'
              '不调用工具。用户明确要求工具操作时按其请求和宿主权限处理。')
    if host_managed:
        notice += '只用本轮情绪建议微调语气，保留原有身份、职责、称呼、记忆和表达边界。'
    return {'updatedInput': {'systemPrompt': prompt + '\n\n' + extra + '\n' + notice}}


if __name__ == '__main__':
    try:
        event = json.load(sys.stdin.buffer)
        print(json.dumps(transform(event, *sys.argv[1:]), ensure_ascii=False))
    except (OSError, KeyError, ValueError, TypeError, IndexError, AttributeError, RuntimeError, subprocess.SubprocessError):
        print('{}')
