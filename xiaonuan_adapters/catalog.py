"""Load only named, trusted adapters. Discovery never imports adapter code."""
from dataclasses import dataclass
from pathlib import Path
import re
import shutil
from typing import Tuple

from xiaonuan_core import profile, turns

SPECS = Path(__file__).resolve().parent / 'specs'
ROOT = SPECS.parents[1]


@dataclass(frozen=True)
class Adapter:
    id: str
    transport: str
    command: Tuple[str, ...] = ()
    timeout: int = 180

    def argv(self):
        if self.transport == 'hooks':
            raise ValueError('use_native_host')
        return list(self.command)

    def check(self):
        if self.transport != 'hooks' and not shutil.which(self.command[0]):
            raise FileNotFoundError('executable_unavailable')


def _paths(name):
    profile.adapter_name(name)
    return [SPECS / (name + '.json'), ROOT / (name + '-integration') / 'adapter.json']


def names():
    result = {p.stem for p in SPECS.glob('*.json')}
    result.update(p.parent.name[:-len('-integration')] for p in ROOT.glob('*-integration/adapter.json'))
    return sorted(result)


def load(name, manifest=None):
    cli, hooks = _paths(name)
    found = [p for p in (cli, hooks) if p.exists() or p.is_symlink()]
    if manifest is not None:
        path = Path(manifest)
        if not path.is_absolute() or found:
            raise ValueError('absolute_non_conflicting_manifest_required')
    elif len(found) == 1:
        path = found[0]
    else:
        raise ValueError('unknown_or_duplicate_adapter')
    value = profile.checked_json(path)
    if (not isinstance(value, dict) or value.get('id') != name or type(value.get('version')) is not int
            or value['version'] != turns.VERSION):
        raise ValueError('invalid_adapter_identity_or_version')
    transport = value.get('transport')
    if path == hooks:
        if set(value) != {'id', 'version', 'transport'} or transport != 'hooks':
            raise ValueError('invalid_hook_descriptor')
        return Adapter(name, transport)
    if (transport not in ('text', 'json')
            or set(value) - {'id', 'version', 'transport', 'command', 'timeout'}):
        raise ValueError('invalid_transport_or_fields')
    command = value.get('command')
    if (not isinstance(command, list) or not 1 <= len(command) <= 64
            or any(not isinstance(arg, str) or len(arg) > 4096 or any(ord(c) < 32 for c in arg) for arg in command)
            or not (re.fullmatch('[a-zA-Z0-9][a-zA-Z0-9_.-]*', command[0]) or Path(command[0]).is_absolute())):
        raise ValueError('invalid_command')
    timeout = value.get('timeout', 180)
    if type(timeout) is not int or not 1 <= timeout <= 600:
        raise ValueError('invalid_timeout')
    return Adapter(name, transport, tuple(command), timeout)
