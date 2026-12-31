"""Lossless one-time migration from legacy ~/.xiaonuan/alma-bots/<slug>.json to XIAONUAN_HOME."""
import argparse, json, re, sys, time
from pathlib import Path
from xiaonuan_core import portable, profile, soul, state
from . import adapter, bot, hooks

def migrate(profile_home, *, slug, pull_now=False, cli='alma', node='node'):
    if not isinstance(slug, str) or not re.fullmatch('[a-z][a-z0-9-]{0,31}', slug) or slug == 'alma': raise ValueError('invalid_slug')
    profile_home = Path(profile_home).expanduser().resolve()
    if not profile_home.is_absolute(): raise ValueError('absolute_private_directory_required')
    legacy_path = bot.LEGACY_HOME / f'{slug}.json'
    if legacy_path.is_symlink() or not legacy_path.is_file(): raise FileNotFoundError('legacy_record_not_found')
    legacy, state_path = bot.load_legacy(legacy_path), bot.state_file()
    if state_path.exists() or state_path.is_symlink(): raise RuntimeError('adapter_already_migrated_or_bound')

    pfile = profile_home / profile.FILE
    if pfile.exists() or pfile.is_symlink():
        core_rec = profile.load(profile_home, node=node)
        with state.locked(profile_home, core_rec['owner'], existing=True) as spath:
            if state.read(spath).get('turn_count', 0) > 0 and legacy['turn_count'] > 0:
                raise RuntimeError('conflicting_turn_history_in_target_profile')
        if core_rec['adapter'] != bot.ADAPTER_ID: profile.configure(profile_home, 'switch', bot.ADAPTER_ID)
    else:
        ai = profile.checked_json(bot.ROOT / 'config/persona.example.json')['ai']; ai['traits'] = soul.validate_traits(legacy['traits'])
        if legacy.get('name'): ai['name'] = ai['nickname'] = legacy['name']
        core_rec = bot.ensure_profile(profile_home, ai=ai, node=node)

    stamp = int(time.time())
    while (backup_path := bot.LEGACY_HOME / f'{slug}.json.migrated.{stamp}.bak').exists(): stamp += 1
    portable._exclusive_write(backup_path, legacy_path.read_bytes())
    with state.locked(profile_home, core_rec['owner'], existing=True) as spath:
        state.write(spath, {**state.read(spath), 'version': 1, 'pad_vector': legacy['pad_vector'],
                            'timestamp': legacy['timestamp'], 'turn_count': legacy['turn_count'], 'completed_turns': list(legacy['completed_turns'])})
    if not (ocean_file := profile_home / 'soul_configuration/traits_ocean.json').exists() and not ocean_file.is_symlink():
        ocean_file.parent.mkdir(parents=True, exist_ok=True, mode=0o700); state.write(ocean_file, soul.validate_traits(legacy['traits']))

    mode = 'attached' if legacy.get('mode') == 'attached' else ('proposal' if 'proposal' in legacy else 'direct')
    new_rec = {'version': 3, 'slug': slug, 'mode': mode, 'profile_home': str(profile_home), 'repo_root': str(bot.ROOT), 'hook_health': bot.empty_health(),
               **{k: legacy[k] for k in ('binding', 'proposal', 'name', 'soul_hash', 'prompt', 'initial_soul_hash') if k in legacy}}
    bot._save_new(state_path, new_rec); legacy_path.unlink()
    hook_updated = False
    if 'binding' in new_rec:
        try: hooks.install(slug, new_rec['binding'][1], repo_root=bot.ROOT); hook_updated = True
        except ValueError: pass
    return {'migrated': True, 'slug': slug, 'mode': mode, 'profile_home': str(profile_home), 'turns_preserved': legacy['turn_count'],
            'backup_file': str(backup_path), 'hook_updated': hook_updated,
            'initial_pull': adapter.pull(profile_home, full=True, allow_empty=False, cli=cli) if (pull_now and 'binding' in new_rec) else None}

if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('profile_home', type=Path); p.add_argument('--slug', required=True); p.add_argument('--pull', action='store_true')
    args = p.parse_args()
    try: print(json.dumps(migrate(args.profile_home, slug=args.slug, pull_now=args.pull), ensure_ascii=False, indent=2))
    except Exception as exc: sys.exit(f'迁移失败（原状态未损坏）：{exc}')
