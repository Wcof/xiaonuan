"""Unified xiaonuan_adapters bridge (pull/push/detach/status) for Alma primary-partner Bot."""
import json, re, subprocess, time
from pathlib import Path
from xiaonuan_core import locks, portable
from . import bot, hooks

def _require_binding(root):
    root, path = Path(root).resolve(), bot.state_file()
    if not path.exists(): raise RuntimeError('alma_bot_not_bound')
    rec = bot.load(path)
    if Path(rec['profile_home']).resolve() != root: raise RuntimeError('profile_binding_mismatch')
    if 'binding' not in rec: raise RuntimeError('alma_bot_not_bound')
    return path, rec

def is_bound(root):
    root, path = Path(root).resolve(), bot.state_file()
    if not path.exists() or path.is_symlink(): return False
    rec = bot.load(path)
    if Path(rec['profile_home']).resolve() != root: raise RuntimeError('profile_binding_mismatch')
    return 'binding' in rec

def is_active(root):
    if not (path := bot.state_file()).exists() or path.is_symlink(): return False
    try:
        rec = bot.load(path)
        return Path(rec['profile_home']).resolve() == Path(root).resolve() and 'binding' in rec and hooks.registered(rec['slug'], rec['binding'][1])
    except (OSError, ValueError): return False

def pull(root, *, full=False, allow_empty=False, cli='alma'):
    root = Path(root).resolve(); path, rec = _require_binding(root); slug = rec['slug']
    raw_soul, mem_data = hooks.host_soul(cli, slug), hooks.host_memory_show(cli, slug)
    soul_val = portable.UNSET if (hooks.is_unedited_proposal_soul(rec, raw_soul) and not allow_empty) else raw_soul
    mem_text = mem_data['memory'] if isinstance(mem_data.get('memory'), str) else portable.UNSET
    known_days, unique_days = set(portable.verify(root)['day_memory']), hooks.extract_note_days(mem_data)
    recent = set(unique_days[-3:])
    fetch_days = unique_days if full else [d for d in unique_days if d not in known_days or d in recent]
    day_payload = {day: hooks.host_memory_note(cli, slug, day) for day in fetch_days}
    now = time.time()
    summary = portable.pull_write(root, source=bot.ADAPTER_ID, soul=soul_val, memory=mem_text,
                                  day_memory=day_payload or None, allow_empty=allow_empty, now=now)
    with locks.acquire_lock(path.with_suffix('.lock')):
        latest = bot.load(path)
        if isinstance(mem_data.get('dir'), str) and mem_data['dir']:
            latest['memory_dir'] = mem_data['dir']
            if (sig := hooks._memory_dir_sig(mem_data['dir'], now)) is not None: latest['last_memory_sig'] = sig
        latest['hook_health'] = {**bot.empty_health(), **latest.get('hook_health', {}),
                                 'last_pull_at': now, 'last_pull_mode': 'explicit_full' if full else 'explicit'}
        bot.save(latest, path)
    return {'status': 'pulled', 'adapter': bot.ADAPTER_ID, 'slug': slug, 'days_fetched': len(fetch_days), **summary}

def push(root, *, only=None, cli='alma'):
    root = Path(root).resolve(); _, rec = _require_binding(root); slug = rec['slug']
    matches = [b for b in json.loads(bot.alma('list', '--all', '--json', cli=cli))['bots'] if b.get('slug') == slug]
    if len(matches) != 1 or [matches[0].get('id'), matches[0].get('dmThreadId')] != rec['binding']: raise RuntimeError('binding_changed')
    bundle, targets = portable.read_bundle(root, sync_manual=True), ({'soul', 'memory', 'day_memory'} if only is None else set(only))
    report = {'status': 'pushed', 'adapter': bot.ADAPTER_ID, 'slug': slug, 'soul': {'pushed': False, 'reason': 'not_selected'},
              'memory': {'pushed': False, 'reason': 'not_selected'},
              'day_memory': {'pushed': False, 'reason': 'not_selected', 'retained_in_core': len(bundle['day_memory'])}}
    try:
        for field in ('soul', 'memory'):
            if field in targets:
                if bundle[field]:
                    enc = portable.validate_text(bundle[field], portable.MAX_DOC_BYTES)
                    bot.alma(field, slug, 'set', bundle[field], cli=cli); report[field] = {'pushed': True, 'bytes': len(enc)}
                else: report[field] = {'pushed': False, 'reason': 'empty_in_core'}
        if 'day_memory' in targets:
            report['day_memory'] = {'pushed': False, 'reason': 'unsupported_by_host', 'retained_in_core': len(bundle['day_memory'])}
    except subprocess.CalledProcessError as err:
        if re.search(r'HTTP 403', str(err.stderr)): raise RuntimeError('host_write_forbidden_in_chat_run_in_local_terminal') from err
        raise
    return report

def detach(root):
    root, path = Path(root).resolve(), bot.state_file()
    if not path.exists(): return {'status': 'already_detached', 'adapter': bot.ADAPTER_ID, 'core_profile_preserved': True}
    rec = bot.load(path)
    if Path(rec['profile_home']).resolve() != root: raise RuntimeError('profile_binding_mismatch')
    hooks.uninstall(rec['slug'])
    with locks.acquire_lock(path.with_suffix('.lock')):
        if path.exists(): path.unlink()
    return {'status': 'detached', 'adapter': bot.ADAPTER_ID, 'slug': rec['slug'], 'core_profile_preserved': True}

def status(root):
    root, path = Path(root).resolve(), bot.state_file()
    base = {'adapter': bot.ADAPTER_ID, 'profile_home': str(root), 'turns': bot.read_core_turns(root)[0],
            'portable_revisions': bot.portable_revisions(portable.verify(root))}
    if not path.exists(): return {**base, 'bound': False, 'hook_registered': False}
    rec = bot.load(path)
    if Path(rec['profile_home']).resolve() != root: return {**base, 'bound': False, 'hook_registered': False, 'bound_to_other_profile': True}
    bound = 'binding' in rec
    return {**base, 'bound': bound, 'slug': rec['slug'], 'mode': rec['mode'],
            'hook_registered': hooks.registered(rec['slug'], rec['binding'][1]) if bound else False,
            'hook_health': rec.get('hook_health', bot.empty_health())}
