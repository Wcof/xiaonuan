"""Offline, single-owner profile adoption and exclusive foreground handover."""
import argparse, hashlib, json, re, subprocess, sys
from contextlib import contextmanager
from pathlib import Path
from . import life, locks, portable, soul, state

FILE, LOCAL_OWNER = 'xiaonuan-profile.json', hashlib.sha256(b'cli:local-owner').hexdigest()[:24]

def checked_json(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 65536: raise ValueError('invalid_profile_file')
    return json.loads(path.read_text(encoding='utf-8'))

validate_ai = lambda payload, node='node': json.loads(subprocess.run([node, str(Path(__file__).with_name('identity.mjs'))], input=json.dumps(payload), capture_output=True, encoding='utf-8', timeout=10, check=True).stdout)

def adapter_name(name):
    if not isinstance(name, str) or not re.fullmatch('[a-z][a-z0-9_-]{0,47}', name): raise ValueError('invalid_adapter')
    return name

def validate_layout(root, owner):
    if not isinstance(owner, str) or not re.fullmatch('[a-f0-9]{24}', owner): raise ValueError('invalid_profile_owner')
    if any((root / n).is_symlink() for n in ('soul_variable', 'soul_logs', 'soul_configuration', 'life', 'life/state.json', 'life.json', 'portable', 'portable/manifest.json', 'portable/day_memory', 'portable/history')): raise ValueError('invalid_profile_link')
    files = list((root / 'soul_variable').glob('*.json'))
    if files != [root / 'soul_variable' / f'{owner}.json']: raise ValueError('expected_one_existing_identity')
    state.read(files[0]); portable.verify(root); world = life.LifeStore(root).read()
    if world.get('owner') != owner and (world.get('owner') is not None or world['active'] or any(world[k] for k in life.LIMITS)): raise ValueError('life_owner_mismatch')
    if (root / 'life.json').exists():
        cfg = life.configuration(checked_json(root / 'life.json'))
        if cfg['owner'] != owner or world['world_id'] not in (None, cfg['world_id']): raise ValueError('life_binding_mismatch')

def load(root, node='node'):
    rec = checked_json(root / FILE)
    if not isinstance(rec, dict) or set(rec) != {'version', 'owner', 'adapter', 'ai'} or type(rec['version']) is not int or rec['version'] != 1: raise ValueError('invalid_profile')
    adapter_name(rec['adapter']); validate_layout(root, rec['owner'])
    if (ai := validate_ai({'ai': rec['ai']}, node)) != rec['ai']: raise ValueError('invalid_ai_snapshot')
    ov = root / 'soul_configuration/traits_ocean.json'
    if ov.exists() or ov.is_symlink(): ai['traits'] = soul.validate_traits(checked_json(ov))
    return {**rec, 'ai': ai}

def claim(root, name='foreground'):
    if not root.is_absolute() or root.is_symlink() or not root.is_dir(): raise ValueError('absolute_private_directory_required')
    if (lease := locks.acquire_lock(root / f'xiaonuan-{name}.lock', blocking=False)) is None: raise RuntimeError('profile_in_use')
    return lease

@contextmanager
def opened(root, adapter, node='node'):
    with claim(root):
        rec = load(root, node)
        if rec['adapter'] != adapter: raise PermissionError('adapter_not_selected')
        yield rec

def configure(root, operation, adapter, *, owner=None, persona=None):
    adapter_name(adapter)
    if operation == 'init':
        if not root.is_absolute(): raise ValueError('absolute_private_directory_required')
        ai = validate_ai({'current': True}); root.mkdir(mode=0o700, parents=True, exist_ok=False)
    with claim(root):
        path = root / FILE
        if operation == 'switch': load(root); state.write(path, {**checked_json(path), 'adapter': adapter}); return
        if path.exists() or path.is_symlink(): raise FileExistsError('profile_already_exists')
        if operation == 'init':
            owner = LOCAL_OWNER
            with state.locked(root, owner) as t: state.write(t, state.read(t))
        elif operation == 'adopt': ai = validate_ai({'ai': checked_json(persona)['ai']})
        else: raise ValueError('unknown_operation')
        validate_layout(root, owner); ov = root / 'soul_configuration/traits_ocean.json'
        if ov.exists() or ov.is_symlink(): soul.validate_traits(checked_json(ov))
        state.write(path, dict(version=1, owner=owner, adapter=adapter, ai=ai))

def main():
    p = argparse.ArgumentParser(description=__doc__); p.add_argument('root', type=Path); sub = p.add_subparsers(dest='operation', required=True)
    for op in ('init', 'adopt', 'switch'):
        c = sub.add_parser(op); c.add_argument('--adapter', required=True)
        if op == 'adopt': c.add_argument('--owner', required=True); c.add_argument('--persona', type=Path, required=True)
    exp = sub.add_parser('export'); exp.add_argument('destination', type=Path)
    hist = sub.add_parser('history'); hist.add_argument('kind', choices=['soul', 'memory', 'day_memory']); hist.add_argument('--day')
    rb = sub.add_parser('rollback'); rb.add_argument('kind', choices=['soul', 'memory', 'day_memory']); rb.add_argument('snapshot_id'); rb.add_argument('--day')
    a = p.parse_args()
    try:
        if a.operation == 'export':
            print(json.dumps(portable.export_profile(a.root, a.destination), ensure_ascii=False, indent=2)); return
        if a.operation == 'history':
            load(a.root)
            print(json.dumps(portable.list_history(a.root, a.kind, day=a.day), ensure_ascii=False, indent=2)); return
        if a.operation == 'rollback':
            with claim(a.root):
                load(a.root)
                print(json.dumps(portable.rollback(a.root, a.kind, a.snapshot_id, day=a.day), ensure_ascii=False, indent=2)); return
        configure(a.root, a.operation, a.adapter, owner=getattr(a, 'owner', None), persona=getattr(a, 'persona', None))
    except (ValueError, KeyError, TypeError, OSError, RuntimeError, subprocess.SubprocessError) as exc:
        sys.exit('Profile unavailable: ' + (str(exc) if type(exc) in (ValueError, RuntimeError) and re.fullmatch('[a-z_]+', str(exc)) else type(exc).__name__))
    print('Profile ready. No services started.')

if __name__ == '__main__': main()
