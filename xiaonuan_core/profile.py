"""Offline, single-owner profile adoption and exclusive foreground handover."""
import argparse
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

from . import life, locks, soul, state

FILE = 'xiaonuan-profile.json'
LOCAL_OWNER = hashlib.sha256(b'cli:local-owner').hexdigest()[:24]


def checked_json(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 65536:
        raise ValueError('invalid_profile_file')
    return json.loads(path.read_text(encoding='utf-8'))


def validate_ai(payload, node='node'):
    result = subprocess.run([node, str(Path(__file__).with_name('identity.mjs'))],
                            input=json.dumps(payload), capture_output=True, encoding='utf-8',
                            timeout=10, check=True)
    return json.loads(result.stdout)


def adapter_name(name):
    if not isinstance(name, str) or not re.fullmatch('[a-z][a-z0-9_-]{0,47}', name):
        raise ValueError('invalid_adapter')
    return name


def validate_layout(root, owner):
    if not isinstance(owner, str) or not re.fullmatch('[a-f0-9]{24}', owner):
        raise ValueError('invalid_profile_owner')
    for name in ('soul_variable', 'soul_logs', 'soul_configuration', 'life', 'life/state.json', 'life.json'):
        if (root / name).is_symlink():
            raise ValueError('invalid_profile_link')
    files = list((root / 'soul_variable').glob('*.json'))
    if files != [root / 'soul_variable' / (owner + '.json')]:
        raise ValueError('expected_one_existing_identity')
    state.read(files[0])
    world = life.LifeStore(root).read()
    if world.get('owner') != owner and (world.get('owner') is not None
            or world['active'] or any(world[key] for key in life.LIMITS)):
        raise ValueError('life_owner_mismatch')
    if (root / 'life.json').exists():
        config = life.configuration(checked_json(root / 'life.json'))
        if config['owner'] != owner or world['world_id'] not in (None, config['world_id']):
            raise ValueError('life_binding_mismatch')


def load(root, node='node'):
    record = checked_json(root / FILE)
    if (not isinstance(record, dict) or set(record) != {'version', 'owner', 'adapter', 'ai'}
            or type(record['version']) is not int or record['version'] != 1):
        raise ValueError('invalid_profile')
    adapter_name(record['adapter'])
    validate_layout(root, record['owner'])
    ai = validate_ai({'ai': record['ai']}, node)
    if ai != record['ai']:
        raise ValueError('invalid_ai_snapshot')
    override = root / 'soul_configuration/traits_ocean.json'
    if override.exists() or override.is_symlink():
        ai['traits'] = soul.validate_traits(checked_json(override))
    return {**record, 'ai': ai}


def claim(root, name='foreground'):
    if not root.is_absolute() or root.is_symlink() or not root.is_dir():
        raise ValueError('absolute_private_directory_required')
    lease = locks.acquire_lock(root / ('xiaonuan-' + name + '.lock'), blocking=False)
    if lease is None:
        raise RuntimeError('profile_in_use')
    return lease


@contextmanager
def opened(root, adapter, node='node'):
    with claim(root):
        record = load(root, node)
        if record['adapter'] != adapter:
            raise PermissionError('adapter_not_selected')
        yield record


def configure(root, operation, adapter, *, owner=None, persona=None):
    adapter_name(adapter)
    if operation == 'init':
        if not root.is_absolute():
            raise ValueError('absolute_private_directory_required')
        ai = validate_ai({'current': True})
        root.mkdir(mode=0o700, parents=True, exist_ok=False)
    with claim(root):
        path = root / FILE
        if operation == 'switch':
            load(root)
            # Never absorb a machine-local OCEAN override into the fixed snapshot.
            state.write(path, {**checked_json(path), 'adapter': adapter})
            return
        if path.exists() or path.is_symlink():
            raise FileExistsError('profile_already_exists')
        if operation == 'init':
            owner = LOCAL_OWNER
            with state.locked(root, owner) as target:
                state.write(target, state.read(target))
        elif operation == 'adopt':
            ai = validate_ai({'ai': checked_json(persona)['ai']})
        else:
            raise ValueError('unknown_operation')
        validate_layout(root, owner)
        override = root / 'soul_configuration/traits_ocean.json'
        if override.exists() or override.is_symlink():
            soul.validate_traits(checked_json(override))
        state.write(path, dict(version=1, owner=owner, adapter=adapter, ai=ai))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    sub = parser.add_subparsers(dest='operation', required=True)
    for operation in ('init', 'adopt', 'switch'):
        command = sub.add_parser(operation)
        command.add_argument('--adapter', required=True)
        if operation == 'adopt':
            command.add_argument('--owner', required=True)
            command.add_argument('--persona', type=Path, required=True)
    args = parser.parse_args()
    try:
        configure(args.root, args.operation, args.adapter, owner=getattr(args, 'owner', None),
                  persona=getattr(args, 'persona', None))
    except (ValueError, KeyError, TypeError, OSError, RuntimeError, subprocess.SubprocessError) as exc:
        code = str(exc) if type(exc) in (ValueError, RuntimeError) and re.fullmatch('[a-z_]+', str(exc)) else type(exc).__name__
        sys.exit('Profile unavailable: ' + code)
    print('Profile ready. No services started.')


if __name__ == '__main__':
    main()
