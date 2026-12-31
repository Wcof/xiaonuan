"""Load only named, trusted adapters. Discovery never imports adapter code."""
from dataclasses import dataclass
from pathlib import Path
import re, shutil
from typing import Optional, Tuple
from xiaonuan_core import profile, turns

SPECS = Path(__file__).resolve().parent / 'specs'
ROOT = SPECS.parents[1]


@dataclass(frozen=True)
class Adapter:
    id: str
    transport: str
    command: Tuple[str, ...] = ()
    timeout: int = 180
    integration_dir: Optional[Path] = None

    def argv(self):
        if self.transport == 'hooks': raise ValueError('use_native_host')
        return list(self.command)

    def check(self):
        if self.transport != 'hooks' and not shutil.which(self.command[0]):
            raise FileNotFoundError('executable_unavailable')


def _hook_descriptors():
    found, dupes = {}, set()
    for path in sorted(set(ROOT.glob('*-integration/adapter.json')) | set(ROOT.glob('*_integration/adapter.json'))):
        try:
            val = profile.checked_json(path)
            name = profile.adapter_name(val.get('id')) if isinstance(val, dict) else None
        except (OSError, ValueError, TypeError):
            continue
        if not name: continue
        dupes.add(name) if name in found else found.__setitem__(name, path)
    for name in dupes: found[name] = None
    return found


def names():
    return sorted({p.stem for p in SPECS.glob('*.json')} | {k for k, v in _hook_descriptors().items() if v is not None})


def load(name, manifest=None):
    profile.adapter_name(name)
    cli, hooks_map = SPECS / f'{name}.json', _hook_descriptors()
    hook_path = hooks_map.get(name)
    if name in hooks_map and hook_path is None: raise ValueError('unknown_or_duplicate_adapter')
    found = [p for p in (cli, hook_path) if p is not None and (p.exists() or p.is_symlink())]
    if manifest is not None:
        path = Path(manifest)
        if not path.is_absolute() or found: raise ValueError('absolute_non_conflicting_manifest_required')
    elif len(found) == 1:
        path = found[0]
    else:
        raise ValueError('unknown_or_duplicate_adapter')
    val = profile.checked_json(path)
    if not isinstance(val, dict) or val.get('id') != name or type(val.get('version')) is not int or val['version'] != turns.VERSION:
        raise ValueError('invalid_adapter_identity_or_version')
    tr = val.get('transport')
    if path == hook_path:
        if set(val) != {'id', 'version', 'transport'} or tr != 'hooks': raise ValueError('invalid_hook_descriptor')
        return Adapter(name, tr, integration_dir=path.parent)
    if tr not in ('text', 'json') or set(val) - {'id', 'version', 'transport', 'command', 'timeout'}:
        raise ValueError('invalid_transport_or_fields')
    cmd, timeout = val.get('command'), val.get('timeout', 180)
    if (not isinstance(cmd, list) or not 1 <= len(cmd) <= 64 or any(not isinstance(a, str) or len(a) > 4096 or any(ord(c) < 32 for c in a) for a in cmd)
            or not (re.fullmatch('[a-zA-Z0-9][a-zA-Z0-9_.-]*', cmd[0]) or Path(cmd[0]).is_absolute())):
        raise ValueError('invalid_command')
    if type(timeout) is not int or not 1 <= timeout <= 600: raise ValueError('invalid_timeout')
    return Adapter(name, tr, tuple(cmd), timeout)
