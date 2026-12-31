"""Unified pull/push/detach/status bridge for external host adapters."""
import importlib, importlib.util, sys
from pathlib import Path
from xiaonuan_core import profile
from . import catalog

VALID_PUSH_FIELDS = frozenset({'soul', 'memory', 'day_memory'})

def _load_bridge(ad):
    if ad.integration_dir is None or (bf := ad.integration_dir / 'adapter.py').is_symlink() or not bf.is_file():
        raise RuntimeError('adapter_sync_not_supported')
    if (ad.integration_dir / '__init__.py').is_file() and (pkg := ad.integration_dir.name).isidentifier():
        if (r := str(ad.integration_dir.parent)) not in sys.path: sys.path.insert(0, r)
        return importlib.import_module(f'{pkg}.adapter')
    spec = importlib.util.spec_from_file_location(f'_xiaonuan_adapter_{ad.id.replace("-", "_")}', bf)
    if spec is None or spec.loader is None: raise RuntimeError('adapter_sync_not_supported')
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod); return mod

def _open(root, adapter_id, *, require_selected=True):
    root, ad = Path(root), catalog.load(adapter_id)
    bridge, rec = _load_bridge(ad), profile.load(root)
    if require_selected and rec['adapter'] != ad.id: raise PermissionError('adapter_not_selected')
    return root, ad, bridge, rec

def has_active_hook(root, adapter_id):
    try: fn = getattr(_load_bridge(catalog.load(adapter_id)), 'is_active', None)
    except (ValueError, RuntimeError): return False
    return bool(fn and fn(Path(root)))

def pull(root, adapter_id, *, full=False, allow_empty=False):
    root, _, bridge, _ = _open(root, adapter_id)
    return bridge.pull(root, full=full, allow_empty=allow_empty)

def push(root, adapter_id, *, confirm=False, only=None):
    if not confirm: raise PermissionError('push_confirmation_required')
    root, _, bridge, _ = _open(root, adapter_id)
    selected = {s.strip() for s in only if s.strip()} if only is not None else None
    if only is not None and (not selected or selected - VALID_PUSH_FIELDS): raise ValueError('invalid_push_fields')
    return bridge.push(root, only=selected)

def detach(root, adapter_id, *, skip_pull=False):
    root, _, bridge, _ = _open(root, adapter_id, require_selected=False)
    pull_summary = bridge.pull(root, full=False, allow_empty=False) if (not skip_pull and getattr(bridge, 'is_bound', lambda _: True)(root)) else None
    return {**bridge.detach(root), 'final_pull': pull_summary}

def status(root, adapter_id):
    root, ad, bridge, rec = _open(root, adapter_id, require_selected=False)
    return {**bridge.status(root), 'profile_adapter': rec['adapter'], 'profile_active': rec['adapter'] == ad.id}
