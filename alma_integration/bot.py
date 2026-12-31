"""Alma primary-partner Bot binding backed by the single-owner XIAONUAN_HOME core profile."""
import argparse, hashlib, json, os, re, subprocess, sys, time, uuid
from pathlib import Path
from xiaonuan_core import locks, portable, profile, soul, state, turns

ROOT, ADAPTER_ID = Path(__file__).resolve().parents[1], 'alma-bot'
ADAPTER_HOME, LEGACY_HOME, DEFAULT_PROFILE = (Path.home() / '.xiaonuan' / n for n in ('adapters', 'alma-bots', 'personal'))
_ALLOWED_KEYS = {'version', 'slug', 'mode', 'profile_home', 'repo_root', 'binding', 'proposal', 'name',
                 'soul_hash', 'prompt', 'initial_soul_hash', 'memory_dir', 'last_memory_sig', 'hook_health'}
_HEALTH_KEYS = {'last_ok_at', 'last_turn_count', 'last_pull_at', 'last_pull_mode', 'last_error', 'last_error_at', 'consecutive_errors'}

state_file = lambda: ADAPTER_HOME / 'alma-bot.json'
digest = lambda v: hashlib.sha256(v.encode('utf-8')).hexdigest()
trim_model_context = lambda ctx: {k: v for k, v in ctx.items() if k != 'effective_personality_parameters'}
empty_health = lambda: {'last_ok_at': None, 'last_turn_count': None, 'last_pull_at': None,
                        'last_pull_mode': None, 'last_error': None, 'last_error_at': None, 'consecutive_errors': 0}
portable_revisions = lambda m: {'soul': m['soul']['revision'] if m['soul'] else 0,
                                'memory': m['memory']['revision'] if m['memory'] else 0, 'day_memory_count': len(m['day_memory'])}
_valid_binding = lambda b: isinstance(b, list) and len(b) == 2 and all(isinstance(v, str) and v for v in b)

def alma(*args, cli='alma', timeout=30):
    return subprocess.run([cli, 'bot', *args], stdin=subprocess.DEVNULL, capture_output=True, encoding='utf-8', check=True, timeout=timeout).stdout.strip()

def render(slug, answers):
    if not isinstance(answers, dict) or answers.keys() - {'name', 'role', 'personality', 'address', 'guidance'}: raise ValueError('invalid_answers')
    ai = profile.checked_json(ROOT / 'config/persona.example.json')['ai']
    for k in ('name', 'role', 'personality'): ai[k] = answers[k]
    if not isinstance(ai['personality'], list) or not 1 <= len(ai['personality']) <= 8: raise ValueError('invalid_personality')
    ai['nickname'] = ai['name']
    for k in ('name', 'role', 'address', 'guidance'):
        if k in answers and (not isinstance(v := answers[k], str) or not v.strip() or v.startswith('-') or not v.isprintable()):
            raise ValueError('invalid_answer')
    if 'address' in answers: ai['guidance'].append('用户希望被称为' + json.dumps(answers['address'], ensure_ascii=False) + '。')
    if 'guidance' in answers: ai['guidance'].append(answers['guidance'])
    ai = profile.validate_ai({'ai': ai})
    return ai, soul.behavior_prompt(ai) + '\n\n' + (ROOT / 'SOUL.md').read_text(encoding='utf-8').strip() + f'\n<!-- xiaonuan:{uuid.uuid4().hex} -->'

def _ensure_adapter_dir():
    if ADAPTER_HOME.is_symlink(): raise ValueError('invalid_adapter_path')
    ADAPTER_HOME.mkdir(parents=True, exist_ok=True, mode=0o700)
    if os.name != 'nt': os.chmod(ADAPTER_HOME, 0o700)

def validate_record(record):
    if (not isinstance(record, dict) or set(record) - _ALLOWED_KEYS
            or type(record.get('version')) is not int or record['version'] != 3
            or not isinstance(record.get('slug'), str) or not re.fullmatch('[a-z][a-z0-9-]{0,31}', record['slug']) or record['slug'] == 'alma'
            or record.get('mode') not in ('proposal', 'attached', 'direct')
            or not isinstance(record.get('profile_home'), str) or not record['profile_home'] or not Path(record['profile_home']).is_absolute()
            or ('binding' in record and not _valid_binding(record['binding']))
            or (record['mode'] in ('proposal', 'direct') and not re.fullmatch('[0-9a-f]{64}', str(record.get('soul_hash', ''))))
            or ('initial_soul_hash' in record and not re.fullmatch('[0-9a-f]{64}', str(record['initial_soul_hash'])))
            or ('hook_health' in record and (not isinstance(record['hook_health'], dict) or set(record['hook_health']) - _HEALTH_KEYS))):
        raise ValueError('invalid_adapter_record')
    return record

load = lambda path=None: validate_record(profile.checked_json(state_file() if path is None else Path(path)))

def save(record, path=None):
    validate_record(record); path = state_file() if path is None else Path(path); _ensure_adapter_dir()
    if path.is_symlink(): raise ValueError('invalid_adapter_path')
    state.write(path, record)
    if os.name != 'nt' and path.exists(): os.chmod(path, 0o600)
    return record

def load_legacy(path):
    record = profile.checked_json(path)
    if record.get('mode') == 'attached':
        if (record.get('version') != 2 or set(record) - {'version', 'mode', 'binding', 'traits', 'timestamp', 'pad_vector', 'completed_turns', 'turn_count', 'last'}
                or not _valid_binding(record.get('binding'))): raise ValueError('invalid_attachment')
    elif (record.get('version') != 1 or not re.fullmatch('[0-9a-f]{64}', str(record.get('soul_hash', '')))
            or ('binding' in record and not _valid_binding(record['binding']))
            or ('initial_soul_hash' in record and not re.fullmatch('[0-9a-f]{64}', str(record['initial_soul_hash'])))): raise ValueError('invalid_bot_record')
    soul.validate_traits(record['traits']); soul.decayed(record, time.time())
    done, count = record['completed_turns'], record['turn_count']
    if type(count) is not int or count < 0 or not isinstance(done, list) or len(done) != min(count, 64) or any(not re.fullmatch('[0-9a-f]{64}', k) for k in done):
        raise ValueError('invalid_turn_history')
    return record

def resolve_profile_home(explicit=None, record=None):
    p = Path(explicit if explicit is not None else (os.getenv('XIAONUAN_HOME') or (record and record.get('profile_home')) or DEFAULT_PROFILE)).expanduser().resolve()
    if not p.is_absolute(): raise ValueError('absolute_private_directory_required')
    return p

def _check_selectable(profile_home):
    if ((p := Path(profile_home) / profile.FILE).exists() or p.is_symlink()) and profile.load(profile_home)['adapter'] != ADAPTER_ID:
        raise PermissionError('adapter_not_selected')

def ensure_profile(profile_home, *, ai=None, node='node'):
    profile_home = Path(profile_home).resolve(); pfile = profile_home / profile.FILE
    if not (pfile.exists() or pfile.is_symlink()):
        if profile_home.is_symlink(): raise ValueError('invalid_profile_link')
        profile_home.mkdir(mode=0o700, parents=True, exist_ok=True)
        if os.name != 'nt': os.chmod(profile_home, 0o700)
        checked_ai = profile.validate_ai({'ai': profile.checked_json(ROOT / 'config/persona.example.json')['ai'] if ai is None else ai}, node=node)
        with profile.claim(profile_home):
            if not (pfile.exists() or pfile.is_symlink()):
                owner = profile.LOCAL_OWNER
                with state.locked(profile_home, owner) as spath: state.write(spath, state.read(spath))
                profile.validate_layout(profile_home, owner)
                state.write(pfile, dict(version=1, owner=owner, adapter=ADAPTER_ID, ai=checked_ai))
    rec = profile.load(profile_home, node=node)
    if rec['adapter'] != ADAPTER_ID: raise PermissionError('adapter_not_selected')
    return rec

def read_core_turns(profile_home, *, node='node'):
    rec = profile.load(profile_home, node=node)
    with state.locked(profile_home, rec['owner'], existing=True) as spath: return state.read(spath).get('turn_count', 0), rec

def advance_core(profile_home, message_id, text, *, node='node'):
    profile_home = Path(profile_home).resolve(); rec = profile.load(profile_home, node=node)
    if rec['adapter'] != ADAPTER_ID: raise PermissionError('adapter_not_selected')
    analysis, owner, key, now = turns.analyze(text, node=node), rec['owner'], digest(message_id), time.time()
    with state.locked(profile_home, owner, existing=True) as spath:
        st = state.read(spath); done = st.get('completed_turns', [])
        if key in done:
            if key != done[-1]: raise RuntimeError('stale_turn')
            mode, style = soul.tone(st['pad_vector'], analysis)
            ctx = {'agent_pad': {k: round(v, 3) for k, v in st['pad_vector'].items()}, 'tone': mode, 'intent': analysis['intent_type'],
                   'style': style, 'user_affect_estimate': soul.validate_vector(analysis['pad_vector']), 'risk_hint': analysis['risk_level']}
            return {'xiaonuan_soul_context': ctx, 'intervention': analysis['intervention']}, st.get('turn_count', 0)
        cur, ctx = soul.plan_turn(st, analysis, rec['ai']['traits'], now); cnt = st.get('turn_count', 0) + 1
        state.write(spath, {**st, 'version': 1, 'pad_vector': cur, 'timestamp': now, 'turn_count': cnt, 'tone': ctx['tone'],
                            'intent_type': analysis['intent_type'], 'user_affect_estimate': analysis['pad_vector'], 'completed_turns': (done + [key])[-64:]})
        hist = profile_home / 'soul_logs'; hist.mkdir(parents=True, exist_ok=True, mode=0o700); lp = hist / f'{owner}.jsonl'
        with lp.open('a', encoding='utf-8') as log:
            if os.name != 'nt': os.chmod(lp, 0o600)
            log.write(json.dumps({'timestamp': now, 'pad_vector': cur, 'tone': ctx['tone'], 'intent': analysis['intent_type'],
                                  'turn_count': cnt, 'user_affect_estimate': analysis['pad_vector'], 'cognitive_hints': analysis.get('cognitive_hints', [])}, ensure_ascii=False) + '\n')
    return {'xiaonuan_soul_context': trim_model_context(ctx), 'intervention': analysis['intervention']}, cnt

def update_health(patch_fields, path=None):
    path = state_file() if path is None else Path(path)
    if not path.exists() or path.is_symlink(): return
    try:
        with locks.acquire_lock(path.with_suffix('.lock'), timeout=2):
            rec = load(path); rec['hook_health'] = {**empty_health(), **rec.get('hook_health', {}), **patch_fields}; save(rec, path)
    except Exception: pass

def current_dm():
    from . import hooks
    bot_id, thread = os.getenv('ALMA_BOT_ID'), os.getenv('ALMA_THREAD_ID')
    if not bot_id or not thread or not re.fullmatch(r'[a-zA-Z0-9_-]{1,160}', thread): raise RuntimeError('private_turn_required')
    info = hooks.query('alma', 'info', thread); slug = info['metadata'].get('botDm', {}).get('slug')
    if not slug or not hooks.private_thread(info, slug, [bot_id, thread]): raise RuntimeError('private_turn_required')
    return slug, [bot_id, thread]

def _ready_status(slug, profile_home, record, thread):
    from . import hooks
    turn_count, rec = read_core_turns(profile_home)
    return {'status': 'ready', 'mode': record['mode'], 'slug': slug, 'profile_home': str(profile_home),
            'profile_active': rec['adapter'] == ADAPTER_ID, 'turns': turn_count, 'hook_registered': hooks.registered(slug, thread),
            'portable_revisions': portable_revisions(portable.verify(profile_home)), 'hook_health': record.get('hook_health', empty_health())}

def _save_new(path, record):
    _ensure_adapter_dir()
    with locks.acquire_lock(path.with_suffix('.lock')):
        if path.exists() or path.is_symlink(): raise RuntimeError('concurrent_setup')
        save(record, path)

def proposal(path, slug, answers, profile_home):
    ai, prompt = render(slug, answers); marker = 'XiaoNuan-' + uuid.uuid4().hex[:20]; _check_selectable(profile_home)
    alma('propose', ai['name'], '--slug', slug, '--description', marker, '--reason', '创建独立的 XiaoNuan 私聊伙伴，确认后再绑定本地单人档案。')
    ensure_profile(profile_home, ai=ai)
    _save_new(path, {'version': 3, 'slug': slug, 'mode': 'proposal', 'profile_home': str(profile_home), 'repo_root': str(ROOT),
                     'soul_hash': digest(prompt), 'prompt': prompt, 'proposal': marker, 'name': ai['name'], 'hook_health': empty_health()})
    return {'status': 'awaiting_approval', 'slug': slug, 'profile_home': str(profile_home)}

def attachment(path, slug, bots, action, caller, profile_home):
    from . import hooks
    matches = [b for b in bots if b['slug'] == slug]
    if len(matches) != 1 or matches[0].get('enabled') is not True or matches[0].get('isDefault'): raise RuntimeError('enabled_custom_bot_required')
    binding = [matches[0]['id'], matches[0].get('dmThreadId')]
    if not _valid_binding(binding) or (caller and caller != binding): raise RuntimeError('binding_changed')
    if action not in ('attach', 'status', 'connect'): raise RuntimeError('slug_in_use')
    if action == 'attach': turns.analyze('你好')
    _ensure_adapter_dir()
    with locks.acquire_lock(path.with_suffix('.lock')):
        if path.exists() or path.is_symlink():
            record = load(path)
            if record['slug'] != slug or record.get('mode') != 'attached' or record.get('binding') != binding: raise RuntimeError('binding_changed')
            profile_home = Path(record['profile_home']); profile.load(profile_home)
        elif action == 'attach' and caller == binding:
            ensure_profile(profile_home)
            record = save({'version': 3, 'slug': slug, 'mode': 'attached', 'profile_home': str(profile_home),
                           'repo_root': str(ROOT), 'binding': binding, 'hook_health': empty_health()}, path)
        else: raise RuntimeError('missing_attachment')
    if action in ('attach', 'connect'): hooks.install(slug, binding[1], repo_root=ROOT)
    return _ready_status(slug, profile_home, record, binding[1])

def reset_proposal(path, slug):
    if not path.exists(): return {'status': 'empty'}
    record = load(path)
    if record['slug'] != slug or record['mode'] != 'proposal' or 'binding' in record: raise RuntimeError('cannot_reset_bound_partner')
    if any(b['slug'] == slug or b['id'] == slug for b in json.loads(alma('list', '--all', '--json'))['bots']):
        raise RuntimeError('proposal_already_exists_in_host')
    with locks.acquire_lock(path.with_suffix('.lock')):
        if 'binding' in (cur := load(path)) or cur['mode'] != 'proposal': raise RuntimeError('cannot_reset_bound_partner')
        path.unlink()
    return {'status': 'proposal_reset', 'slug': slug, 'core_profile_preserved': True}

def setup(path, slug, answers, action, caller, profile_home):
    from . import hooks
    if not isinstance(bots := json.loads(alma('list', '--all', '--json'))['bots'], list): raise ValueError('invalid_bot_list')
    record = load(path) if path.exists() else None
    if record is None:
        if (legacy := LEGACY_HOME / f'{slug}.json').exists() or legacy.is_symlink(): raise RuntimeError('legacy_state_requires_migration')
    elif record['slug'] != slug: raise RuntimeError('primary_partner_already_bound')
    if action == 'attach' or (record and record['mode'] == 'attached'): return attachment(path, slug, bots, action, caller, profile_home)
    taken = any(b['slug'] == slug or b['id'] == slug for b in bots)
    if record:
        profile_home = Path(record['profile_home'])
        if not taken:
            if record['mode'] == 'proposal' and 'binding' not in record:
                return {'status': 'approval_unconfirmed', 'slug': slug, 'profile_home': str(profile_home)}
            raise RuntimeError('pending_or_missing_bot')
    else:
        if taken: raise RuntimeError('slug_in_use')
        if answers is None: return {'status': 'empty'}
        if action == 'propose' or os.getenv('ALMA_THREAD_ID') or os.getenv('ALMA_TURN_FILE'): return proposal(path, slug, answers, profile_home)
        ai, prompt = render(slug, answers); _check_selectable(profile_home); ensure_profile(profile_home, ai=ai)
        record = {'version': 3, 'slug': slug, 'mode': 'direct', 'profile_home': str(profile_home),
                  'repo_root': str(ROOT), 'soul_hash': digest(prompt), 'hook_health': empty_health()}
        try: alma('create', ai['name'], '--slug', slug, '--soul', prompt)
        except subprocess.TimeoutExpired:
            _ensure_adapter_dir()
            with locks.acquire_lock(path.with_suffix('.lock')):
                if not path.exists() and not path.is_symlink(): save(record, path)
            raise
        _save_new(path, record)

    if record['mode'] == 'proposal':
        if len(matches := [b for b in bots if b['slug'] == slug]) != 1: raise RuntimeError('proposal_mismatch')
        bot_info = matches[0]
    else: bot_info = json.loads(alma('show', slug))
    if bot_info['slug'] != slug or not bot_info['id'] or bot_info.get('enabled') is not True: raise RuntimeError('bot_verification_failed')
    if record['mode'] == 'proposal':
        if digest(record['prompt']) != record['soul_hash'] or ('binding' not in record and (bot_info.get('description') != record['proposal'] or bot_info['name'] != record['name'])):
            raise RuntimeError('proposal_mismatch')
        if 'binding' not in record and action != 'connect': return {'status': 'approved', 'slug': slug, 'profile_home': str(profile_home)}
    elif 'binding' not in record or action == 'create':
        prompt = alma('soul', slug); marker = re.search(r'(?m)^<!-- xiaonuan:[a-f0-9]{32} -->$', prompt)
        if not marker or digest(prompt[:marker.end()]) != record['soul_hash']: raise RuntimeError('bot_verification_failed')
    if not bot_info.get('dmThreadId') and (answers is not None or action == 'connect') and 'binding' not in record:
        alma('dm', bot_info['id']); bot_info['dmThreadId'] = json.loads(alma('show', bot_info['id'])).get('dmThreadId')
    binding = [bot_info['id'], bot_info.get('dmThreadId')]
    if not _valid_binding(binding): raise RuntimeError('missing_private_thread')
    if caller and caller != binding: raise RuntimeError('binding_changed')
    initial_soul = digest(alma('soul', slug)) if record['mode'] == 'proposal' and 'binding' not in record else None
    dirty = False
    with locks.acquire_lock(path.with_suffix('.lock')):
        stored = load(path)
        if stored.get('soul_hash') != record.get('soul_hash') or stored.get('binding', binding) != binding: raise RuntimeError('binding_changed')
        if 'binding' not in stored:
            stored['binding'], dirty = binding, True
            if initial_soul is not None: stored['initial_soul_hash'] = initial_soul
        if stored.get('repo_root') != str(ROOT): stored['repo_root'], dirty = str(ROOT), True
        if dirty: save(stored, path)
    if action == 'connect' or (dirty and hooks.registered(slug, binding[1])):
        try: hooks.install(slug, binding[1], repo_root=ROOT)
        except ValueError:
            if action == 'connect': raise
    return _ready_status(slug, profile_home, stored, binding[1])

def turn(path, request):
    if not isinstance(request, dict) or set(request) != {'text'}: raise ValueError('invalid_input')
    bot_id, thread, message = (os.getenv(f'ALMA_{k}_ID') for k in ('BOT', 'THREAD', 'MESSAGE'))
    if not message and os.getenv('ALMA_TURN_FILE'):
        cur = profile.checked_json(Path(os.environ['ALMA_TURN_FILE']))
        if thread and thread == cur['threadId']: message = cur['messageId']
    record = load(path)
    if not bot_id or not thread or not isinstance(message, str) or not message or record.get('binding') != [bot_id, thread]:
        raise RuntimeError('private_turn_required')
    return advance_core(Path(record['profile_home']), message, request['text'])[0]

def run(action, slug=None, payload=None, *, profile_home=None):
    caller, path = None, state_file()
    if action == 'attach' or slug is None:
        if action not in ('attach', 'status', 'connect', 'disconnect', 'reset-proposal') or payload is not None: raise ValueError('invalid_action')
        if action == 'status' and slug is None and path.exists() and not os.getenv('ALMA_THREAD_ID'): slug = load(path)['slug']
        else:
            current, caller = current_dm()
            if slug is not None and slug != current: raise RuntimeError('wrong_private_bot')
            slug = current
    if not re.fullmatch('[a-z][a-z0-9-]{0,31}', slug) or slug == 'alma': raise ValueError('invalid_slug')
    _ensure_adapter_dir()
    if path.is_symlink(): raise ValueError('invalid_path')
    existing = load(path) if path.exists() else None
    resolved_home = resolve_profile_home(profile_home, existing)
    if action == 'turn':
        if existing is None or existing['slug'] != slug: raise RuntimeError('private_turn_required')
        return turn(path, payload)
    if action == 'reset-proposal': return reset_proposal(path, slug)
    if action in ('connect', 'disconnect') and existing is not None:
        if existing['slug'] != slug: raise RuntimeError('primary_partner_already_bound')
        if existing['mode'] == 'attached' and any(os.getenv(k) for k in ('ALMA_BOT_ID', 'ALMA_THREAD_ID', 'ALMA_TURN_FILE')):
            current, caller = current_dm()
            if current != slug or existing.get('binding') != caller: raise RuntimeError('wrong_private_bot')
    if action == 'disconnect':
        from . import hooks
        hooks.uninstall(slug); return {'status': 'disconnected', 'slug': slug, 'core_profile_preserved': True}
    if action in ('create', 'propose') and not isinstance(payload, dict): raise ValueError('invalid_answers')
    return setup(path, slug, payload, action, caller, resolved_home)

if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('action', choices=['attach', 'status', 'create', 'propose', 'connect', 'disconnect', 'reset-proposal', 'turn'])
    p.add_argument('slug', nargs='?'); p.add_argument('--profile', type=Path, default=None); args = p.parse_args()
    try:
        data = None if args.action in ('attach', 'status', 'connect', 'disconnect', 'reset-proposal') else json.loads(sys.stdin.buffer.read(1048577))
        print(json.dumps(run(args.action, args.slug, data, profile_home=args.profile), ensure_ascii=False))
    except subprocess.CalledProcessError as error:
        m = re.search(r'HTTP [0-9]{3}', str(error.stderr))
        sys.exit(f'{args.action}: {m.group() if m else "command_failed"}，检查 Alma 权限与核心构建。结果未确认时只用 status 核对。')
    except RuntimeError as error: sys.exit(str(error))
    except (OSError, subprocess.SubprocessError, KeyError, ValueError, TypeError, AttributeError, PermissionError):
        sys.exit('无法核验输入、核心构建、档案、绑定或 Alma 调用。创建结果不明时只用 status 核对。')
