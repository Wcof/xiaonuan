"""Private Alma Bot bootstrap and per-message PAD. No access to companion archives."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import uuid

from xiaonuan_core import locks, profile, soul, state, turns

ROOT = Path(__file__).resolve().parents[1]
HOME = Path.home() / '.xiaonuan' / 'alma-bots'


def digest(value):
    return hashlib.sha256(value.encode('utf-8')).hexdigest()


def alma(*args):
    return subprocess.run(['alma', 'bot', *args], stdin=subprocess.DEVNULL, capture_output=True,
                          encoding='utf-8', check=True, timeout=30).stdout.strip()


def render(slug, answers):
    if not isinstance(answers, dict) or answers.keys() - {'name', 'role', 'personality', 'address', 'guidance'}:
        raise ValueError('invalid_answers')
    ai = profile.checked_json(ROOT / 'config/persona.example.json')['ai']
    for key in ('name', 'role', 'personality'):
        ai[key] = answers[key]
    if not isinstance(ai['personality'], list) or not 1 <= len(ai['personality']) <= 8:
        raise ValueError('invalid_personality')
    ai['nickname'] = ai['name']
    for key in ('name', 'role', 'address', 'guidance'):
        if key in answers:
            value = answers[key]
            if not isinstance(value, str) or not value.strip() or value.startswith('-') or not value.isprintable():
                raise ValueError('invalid_answer')
    if 'address' in answers:
        ai['guidance'].append('用户希望被称为' + json.dumps(answers['address'], ensure_ascii=False) + '。')
    if 'guidance' in answers:
        ai['guidance'].append(answers['guidance'])
    ai = profile.validate_ai({'ai': ai})
    rules = (ROOT / 'SOUL.md').read_text(encoding='utf-8')
    # A unique installation marker prevents adopting an unrelated same-name Bot.
    prompt = soul.behavior_prompt(ai) + '\n\n' + rules.strip() + f'\n<!-- xiaonuan:{uuid.uuid4().hex} -->'
    return ai, prompt


def load(path):
    record = profile.checked_json(path)
    if record.get('mode') == 'attached':
        if (record['version'] != 2 or set(record) - {'version', 'mode', 'binding', 'traits', 'timestamp',
                'pad_vector', 'completed_turns', 'turn_count', 'last'} or not isinstance(record['binding'], list)
                or len(record['binding']) != 2 or not all(isinstance(v, str) and v for v in record['binding'])):
            raise ValueError('invalid_attachment')
    elif (record['version'] != 1 or not re.fullmatch('[0-9a-f]{64}', record['soul_hash'])
            or ('initial_soul_hash' in record
                and not re.fullmatch('[0-9a-f]{64}', str(record['initial_soul_hash'])))):
        raise ValueError('invalid_bot_record')
    soul.validate_traits(record['traits'])
    soul.decayed(record, time.time())
    done, count = record['completed_turns'], record['turn_count']
    if (type(count) is not int or count < 0 or not isinstance(done, list) or len(done) != min(count, 64)
            or any(not re.fullmatch('[0-9a-f]{64}', key) for key in done)):
        raise ValueError('invalid_turn_history')
    return record


def proposal(path, slug, answers):
    ai, prompt = render(slug, answers)
    marker = 'XiaoNuan-' + uuid.uuid4().hex[:20]
    rec = dict(version=1, soul_hash=digest(prompt), traits=ai['traits'], prompt=prompt,
               proposal=marker, name=ai['name'], pad_vector=soul.BASELINE, timestamp=time.time(),
               completed_turns=[], turn_count=0)
    with locks.acquire_lock(path.with_suffix('.lock')):
        if path.exists() or path.is_symlink():
            raise RuntimeError('concurrent_setup')
        state.write(path, rec)
    alma('propose', ai['name'], '--slug', slug, '--description', marker,
         '--reason', '创建独立的 XiaoNuan 私聊伙伴，确认后再绑定本地人格。')
    return {'status': 'awaiting_approval', 'slug': slug}


def current_dm():
    from . import hooks
    bot_id, thread = os.getenv('ALMA_BOT_ID'), os.getenv('ALMA_THREAD_ID')
    if not bot_id or not thread or not re.fullmatch(r'[a-zA-Z0-9_-]{1,160}', thread):
        raise RuntimeError('private_turn_required')
    info = hooks.query('alma', 'info', thread)
    slug = info['metadata'].get('botDm', {}).get('slug')
    if not slug or not hooks.private_thread(info, slug, [bot_id, thread]):
        raise RuntimeError('private_turn_required')
    return slug, [bot_id, thread]


def attachment(path, slug, bots, action, caller):
    from . import hooks
    matches = [b for b in bots if b['slug'] == slug]
    if len(matches) != 1 or matches[0].get('enabled') is not True or matches[0].get('isDefault'):
        raise RuntimeError('enabled_custom_bot_required')
    binding = [matches[0]['id'], matches[0].get('dmThreadId')]
    if not all(isinstance(v, str) and v for v in binding) or (caller and caller != binding):
        raise RuntimeError('binding_changed')
    if action not in ('attach', 'status', 'connect'):
        raise RuntimeError('slug_in_use')
    if action == 'attach':
        # Verify the shared build before persisting a binding. Never read the Bot's SOUL or memory.
        traits = soul.validate_traits(profile.checked_json(ROOT / 'config/persona.example.json')['ai']['traits'])
        turns.analyze('你好')
    with locks.acquire_lock(path.with_suffix('.lock')):
        if path.exists() or path.is_symlink():
            record = load(path)
            if record.get('mode') != 'attached' or record['binding'] != binding:
                raise RuntimeError('binding_changed')
        elif action == 'attach' and caller == binding:
            record = dict(version=2, mode='attached', binding=binding, traits=traits, timestamp=time.time(),
                          pad_vector=soul.BASELINE, completed_turns=[], turn_count=0)
            state.write(path, record)
        else:
            raise RuntimeError('missing_attachment')
    if action in ('attach', 'connect'):
        hooks.install(slug, binding[1])
    return {'status': 'ready', 'mode': 'attached', 'slug': slug, 'turns': record['turn_count'],
            'hook_registered': hooks.registered(slug, binding[1])}


def setup(path, slug, answers, action, caller):
    bots = json.loads(alma('list', '--all', '--json'))['bots']
    if not isinstance(bots, list):
        raise ValueError('invalid_bot_list')
    record = load(path) if path.exists() else None
    if action == 'attach' or (record and record.get('mode') == 'attached'):
        return attachment(path, slug, bots, action, caller)
    taken = any(b['slug'] == slug or b['id'] == slug for b in bots)
    if record:
        if not taken:
            if 'proposal' in record and 'binding' not in record:
                return {'status': 'approval_unconfirmed', 'slug': slug}
            raise RuntimeError('pending_or_missing_bot')
    else:
        if taken:
            raise RuntimeError('slug_in_use')
        if answers is None:
            return {'status': 'empty'}
        if action == 'propose' or os.getenv('ALMA_THREAD_ID') or os.getenv('ALMA_TURN_FILE'):
            return proposal(path, slug, answers)
        ai, prompt = render(slug, answers)
        record = dict(version=1, soul_hash=digest(prompt), traits=ai['traits'],
                      pad_vector=soul.BASELINE, timestamp=time.time(), completed_turns=[], turn_count=0)
        with locks.acquire_lock(path.with_suffix('.lock')):
            if path.exists() or path.is_symlink():
                raise RuntimeError('concurrent_setup')
            state.write(path, record)
        alma('create', ai['name'], '--slug', slug, '--soul', prompt)
    if 'proposal' in record:
        matches = [b for b in bots if b['slug'] == slug]
        if len(matches) != 1:
            raise RuntimeError('proposal_mismatch')
        bot = matches[0]
    else:
        bot = json.loads(alma('show', slug))
    if bot['slug'] != slug or not bot['id'] or bot.get('enabled') is not True:
        raise RuntimeError('bot_verification_failed')
    if 'proposal' in record:
        if digest(record['prompt']) != record['soul_hash'] or (
                'binding' not in record and (bot.get('description') != record['proposal']
                                             or bot['name'] != record['name'])):
            raise RuntimeError('proposal_mismatch')
        if 'binding' not in record and action != 'connect':
            return {'status': 'approved', 'slug': slug}
    elif 'binding' not in record or action == 'create':
        prompt = alma('soul', slug)
        marker = re.search(r'(?m)^<!-- xiaonuan:[a-f0-9]{32} -->$', prompt)
        if not marker or digest(prompt[:marker.end()]) != record['soul_hash']:
            raise RuntimeError('bot_verification_failed')
    if not bot.get('dmThreadId') and (answers is not None or action == 'connect') and 'binding' not in record:
        alma('dm', bot['id'])
        bot['dmThreadId'] = json.loads(alma('show', bot['id'])).get('dmThreadId')
    binding = [bot['id'], bot.get('dmThreadId')]
    if not all(isinstance(v, str) and v for v in binding):
        raise RuntimeError('missing_private_thread')
    if caller and caller != binding:
        raise RuntimeError('binding_changed')
    initial_soul = digest(alma('soul', slug)) if 'proposal' in record and 'binding' not in record else None
    with locks.acquire_lock(path.with_suffix('.lock')):
        stored = load(path)
        if stored['soul_hash'] != record['soul_hash'] or stored.get('binding', binding) != binding:
            raise RuntimeError('binding_changed')
        if 'binding' not in stored:
            stored['binding'] = binding
            if initial_soul is not None:
                stored['initial_soul_hash'] = initial_soul
            state.write(path, stored)
    from . import hooks
    if action == 'connect':
        hooks.install(slug, binding[1])
    return {'status': 'ready', 'slug': slug, 'turns': stored['turn_count'],
            'hook_registered': hooks.registered(slug, binding[1])}


def turn(path, request):
    if not isinstance(request, dict) or set(request) != {'text'}:
        raise ValueError('invalid_input')
    bot, thread, message = (os.getenv('ALMA_' + k + '_ID') for k in ('BOT', 'THREAD', 'MESSAGE'))
    if not message and os.getenv('ALMA_TURN_FILE'):
        current = profile.checked_json(Path(os.environ['ALMA_TURN_FILE']))
        if thread and thread == current['threadId']:
            message = current['messageId']
    record = load(path)
    if not bot or not thread or not isinstance(message, str) or not message or record.get('binding') != [bot, thread]:
        raise RuntimeError('private_turn_required')
    return advance(path, [bot, thread], message, request['text'])


def advance(path, binding, message, text, *, node='node'):
    analysis = turns.analyze(text, node=node)
    with locks.acquire_lock(path.with_suffix('.lock')):
        record = load(path)
        if record['binding'] != binding:
            raise RuntimeError('binding_changed')
        key = digest(message)
        if key in record['completed_turns']:
            if key != record['completed_turns'][-1]:
                raise RuntimeError('stale_turn')
            return record['last']
        now = time.time()
        pad, context = soul.plan_turn(record, analysis, record['traits'], now)
        result = {'xiaonuan_soul_context': context, 'intervention': analysis['intervention']}
        record.update(pad_vector=pad, timestamp=now, turn_count=record['turn_count'] + 1,
                      completed_turns=(record['completed_turns'] + [key])[-64:], last=result)
        state.write(path, record)
        return result


def run(action, slug=None, payload=None):
    caller = None
    if action == 'attach' or slug is None:
        if action not in ('attach', 'status', 'connect', 'disconnect') or payload is not None:
            raise ValueError('invalid_action')
        current, caller = current_dm()
        if slug is not None and slug != current:
            raise RuntimeError('wrong_private_bot')
        slug = current
    if not re.fullmatch('[a-z][a-z0-9-]{0,31}', slug) or slug == 'alma':
        raise ValueError('invalid_slug')
    HOME.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = HOME / (slug + '.json')
    if HOME.is_symlink() or path.is_symlink():
        raise ValueError('invalid_path')
    if action == 'turn':
        return turn(path, payload)
    if action in ('connect', 'disconnect') and path.exists():
        record = load(path)
        if record.get('mode') == 'attached' and any(os.getenv(k) for k in (
                'ALMA_BOT_ID', 'ALMA_THREAD_ID', 'ALMA_TURN_FILE')):
            current, caller = current_dm()
            if current != slug or record['binding'] != caller:
                raise RuntimeError('wrong_private_bot')
    if action == 'disconnect':
        from . import hooks
        hooks.uninstall(slug)
        return {'status': 'disconnected'}
    if action in ('create', 'propose') and not isinstance(payload, dict):
        raise ValueError('invalid_answers')
    return setup(path, slug, payload, action, caller)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['attach', 'status', 'create', 'propose', 'connect', 'disconnect', 'turn'])
    parser.add_argument('slug', nargs='?')
    args = parser.parse_args()
    try:
        data = None if args.action in ('attach', 'status', 'connect', 'disconnect') else json.loads(sys.stdin.buffer.read(1048577))
        print(json.dumps(run(args.action, args.slug, data), ensure_ascii=False))
    except subprocess.CalledProcessError as error:
        status = re.search(r'HTTP [0-9]{3}', str(error.stderr))
        code = status.group() if status else 'command_failed'
        sys.exit(f'{args.action}: {code}，检查 Alma 权限与核心构建。结果未确认时只用 status 核对。')
    except RuntimeError as error:
        sys.exit(str(error))
    except (OSError, subprocess.SubprocessError, KeyError, ValueError, TypeError, AttributeError):
        sys.exit('无法核验输入、核心构建、绑定或 Alma 调用。创建结果不明时只用 status 核对。')
