"""Host-independent portable Markdown mirror (SOUL, MEMORY, day_memory) with history and export."""
from contextlib import contextmanager
from datetime import datetime
import hashlib, json, math, os, re, time
from pathlib import Path
from . import locks, state

DIR, MANIFEST, LOCK = 'portable', 'manifest.json', 'portable.lock'
SOUL_FILE, MEMORY_FILE, DAY_DIR, HISTORY_DIR = 'SOUL.md', 'MEMORY.md', 'day_memory', 'history'
MAX_DOC_BYTES, MAX_DAY_BYTES, MAX_DAYS = 512 * 1024, 256 * 1024, 3660
HISTORY_LIMITS, UNSET = {'soul': 20, 'memory': 20, 'day_memory': 5}, object()
_SOURCE_RE, _SHA_RE = re.compile(r'^[a-z][a-z0-9_-]{0,47}$'), re.compile(r'^[0-9a-f]{64}$')
_DATE_RE, _SNAP_RE = re.compile(r'^[0-9]{4}-[0-9]{2}-[0-9]{2}$'), re.compile(r'^[0-9]{13}-[0-9a-f]{12}$')

digest = lambda text: hashlib.sha256(text.encode('utf-8')).hexdigest()
empty_manifest = lambda: {'version': 1, 'soul': None, 'memory': None, 'day_memory': {}}
is_empty_content = lambda text: text is None or not text.strip() or text.strip() == '(empty)'

def validate_date(day):
    if not isinstance(day, str) or not _DATE_RE.fullmatch(day): raise ValueError('invalid_day_memory_date')
    try: datetime.strptime(day, '%Y-%m-%d')
    except ValueError as exc: raise ValueError('invalid_day_memory_date') from exc
    return day

def validate_source(source):
    if not isinstance(source, str) or not _SOURCE_RE.fullmatch(source): raise ValueError('invalid_portable_source')
    return source

def validate_text(text, limit):
    if not isinstance(text, str) or '\0' in text: raise ValueError('invalid_portable_text')
    if len(enc := text.encode('utf-8')) > limit: raise ValueError('portable_document_too_large')
    return enc

def _no_link(path):
    if path.is_symlink(): raise ValueError('invalid_portable_link')
    return path

def _private_dir(path):
    _no_link(path)
    if path.exists() and not path.is_dir(): raise ValueError('invalid_portable_path')
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    if os.name != 'nt': os.chmod(path, 0o700)
    return path

def _write_private(path, text):
    _no_link(path); _private_dir(path.parent); state.write_text(path, text)
    if os.name != 'nt': os.chmod(path, 0o600)

def _validate_entry(e, limit):
    if (not isinstance(e, dict) or set(e) != {'sha256', 'bytes', 'updated_at', 'source', 'revision'}
            or not isinstance(e['sha256'], str) or not _SHA_RE.fullmatch(e['sha256'])
            or type(e['bytes']) is not int or not 0 <= e['bytes'] <= limit
            or isinstance(e['updated_at'], bool) or not isinstance(e['updated_at'], (int, float))
            or not math.isfinite(e['updated_at']) or e['updated_at'] < 0
            or type(e['revision']) is not int or e['revision'] < 1):
        raise ValueError('invalid_portable_manifest')
    validate_source(e['source']); return e

def validate_manifest(data):
    if not isinstance(data, dict) or set(data) != {'version', 'soul', 'memory', 'day_memory'} or type(data['version']) is not int or data['version'] != 1:
        raise ValueError('invalid_portable_manifest')
    for k in ('soul', 'memory'):
        if data[k] is not None: _validate_entry(data[k], MAX_DOC_BYTES)
    if not isinstance(days := data['day_memory'], dict) or len(days) > MAX_DAYS: raise ValueError('invalid_portable_manifest')
    for day, entry in days.items(): validate_date(day); _validate_entry(entry, MAX_DAY_BYTES)
    return data

def _read_manifest(base):
    mpath = _no_link(base / MANIFEST)
    if not mpath.exists(): return empty_manifest()
    if not mpath.is_file() or mpath.stat().st_size > 2 * 1024 * 1024: raise ValueError('invalid_portable_manifest')
    try: return validate_manifest(json.loads(mpath.read_text(encoding='utf-8')))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc: raise ValueError('invalid_portable_manifest') from exc

def _write_manifest(base, manifest):
    validate_manifest(manifest)
    _write_private(base / MANIFEST, json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False))

def _read_doc(path, limit):
    _no_link(path)
    if not path.exists(): return None
    if not path.is_file(): raise ValueError('invalid_portable_path')
    if path.stat().st_size > limit: raise ValueError('portable_document_too_large')
    text = path.read_text(encoding='utf-8'); validate_text(text, limit); return text

def _scan_disk(base):
    soul, memory, day_dir, days = _read_doc(base / SOUL_FILE, MAX_DOC_BYTES), _read_doc(base / MEMORY_FILE, MAX_DOC_BYTES), _no_link(base / DAY_DIR), {}
    if day_dir.exists():
        if not day_dir.is_dir(): raise ValueError('invalid_portable_path')
        for item in sorted(day_dir.iterdir()):
            if _no_link(item).is_file() and item.suffix == '.md': days[validate_date(item.stem)] = _read_doc(item, MAX_DAY_BYTES)
        if len(days) > MAX_DAYS: raise ValueError('portable_day_limit_exceeded')
    return soul, memory, days

_make_entry = lambda text, src, now, prev: {'sha256': digest(text), 'bytes': len(text.encode('utf-8')), 'updated_at': now, 'source': src, 'revision': (prev['revision'] + 1) if prev else 1}

def _hist_folder(base, kind, day):
    if kind == 'day_memory': return base / HISTORY_DIR / DAY_DIR / validate_date(day)
    if kind in ('soul', 'memory'): return base / HISTORY_DIR / kind
    raise ValueError('invalid_portable_kind')

def _archive_snapshot(base, kind, old_text, *, day=None, now=None):
    stamp_ms, short_sha, folder = int((time.time() if now is None else now) * 1000), digest(old_text)[:12], _private_dir(_hist_folder(base, kind, day))
    while (target := folder / f'{stamp_ms:013d}-{short_sha}.md').exists(): stamp_ms += 1
    _write_private(target, old_text)
    for oldest in sorted((p for p in folder.iterdir() if p.is_file() and p.suffix == '.md'), key=lambda p: p.name)[:-HISTORY_LIMITS[kind]]:
        _no_link(oldest).unlink()
    return target.stem

def _sync_manual(base, manifest, now):
    soul, memory, disk_days = _scan_disk(base); changed = False
    for kind, disk in (('soul', soul), ('memory', memory)):
        entry = manifest[kind]
        if is_empty_content(disk):
            if entry is not None: manifest[kind], changed = None, True
        elif entry is None or entry['sha256'] != digest(disk):
            manifest[kind], changed = _make_entry(disk, 'core-manual', now, entry), True
    for d in [d for d in manifest['day_memory'] if is_empty_content(disk_days.get(d))]:
        del manifest['day_memory'][d]; changed = True
    for day, text in disk_days.items():
        if not is_empty_content(text) and ((e := manifest['day_memory'].get(day)) is None or e['sha256'] != digest(text)):
            manifest['day_memory'][day], changed = _make_entry(text, 'core-manual', now, e), True
    if changed: _write_manifest(base, manifest)
    return soul, memory, disk_days

@contextmanager
def locked(root, *, create=False):
    base = _no_link(Path(root) / DIR)
    if not base.exists():
        if not create: yield None; return
        _private_dir(base)
    elif not base.is_dir(): raise ValueError('invalid_portable_path')
    with locks.acquire_lock(base / LOCK): yield base

def verify(root):
    base = _no_link(Path(root) / DIR)
    if not base.exists(): return empty_manifest()
    if not base.is_dir(): raise ValueError('invalid_portable_path')
    for sub in (MANIFEST, SOUL_FILE, MEMORY_FILE, DAY_DIR, HISTORY_DIR): _no_link(base / sub)
    manifest = _read_manifest(base); _scan_disk(base); return manifest

def read_bundle(root, *, sync_manual=True, now=None):
    now = time.time() if now is None else now
    with locked(root, create=False) as base:
        if base is None: return {'soul': None, 'memory': None, 'day_memory': {}, 'manifest': empty_manifest()}
        manifest = _read_manifest(base)
        soul, memory, days = _sync_manual(base, manifest, now) if sync_manual else _scan_disk(base)
        return {'soul': None if is_empty_content(soul) else soul, 'memory': None if is_empty_content(memory) else memory,
                'day_memory': {d: t for d, t in days.items() if not is_empty_content(t)}, 'manifest': manifest}

def pull_write(root, *, source, soul=UNSET, memory=UNSET, day_memory=None, allow_empty=False, now=None):
    validate_source(source); now = time.time() if now is None else now
    if day_memory is not None and not isinstance(day_memory, dict): raise ValueError('invalid_day_memory_payload')
    summary = {'updated': [], 'unchanged': [], 'skipped_empty': [], 'cleared': [], 'snapshots': []}
    with locked(root, create=True) as base:
        manifest, dirty = _read_manifest(base), False; _sync_manual(base, manifest, now)
        def apply_doc(kind, path, limit, value, *, day=None):
            nonlocal dirty
            label, existing = (f'day_memory:{day}' if day else kind), _read_doc(path, limit)
            has_existing = not is_empty_content(existing)
            if is_empty_content(value):
                if has_existing and not allow_empty: summary['skipped_empty'].append(label)
                elif has_existing:
                    summary['snapshots'].append({'kind': label, 'id': _archive_snapshot(base, kind, existing, day=day, now=now)})
                    path.unlink(); manifest['day_memory'].pop(day, None) if day else manifest.__setitem__(kind, None)
                    summary['cleared'].append(label); dirty = True
                return
            validate_text(value, limit)
            if has_existing and digest(existing) == digest(value): summary['unchanged'].append(label); return
            if has_existing: summary['snapshots'].append({'kind': label, 'id': _archive_snapshot(base, kind, existing, day=day, now=now)})
            _write_private(path, value)
            entry = _make_entry(value, source, now, manifest['day_memory'].get(day) if day else manifest[kind])
            if day:
                if day not in manifest['day_memory'] and len(manifest['day_memory']) >= MAX_DAYS: raise ValueError('portable_day_limit_exceeded')
                manifest['day_memory'][day] = entry
            else: manifest[kind] = entry
            summary['updated'].append(label); dirty = True
        if soul is not UNSET: apply_doc('soul', base / SOUL_FILE, MAX_DOC_BYTES, soul)
        if memory is not UNSET: apply_doc('memory', base / MEMORY_FILE, MAX_DOC_BYTES, memory)
        if day_memory:
            day_root = _private_dir(base / DAY_DIR)
            for day in sorted(day_memory): apply_doc('day_memory', day_root / f'{validate_date(day)}.md', MAX_DAY_BYTES, day_memory[day], day=day)
        if dirty or not (base / MANIFEST).exists(): _write_manifest(base, manifest)
        summary['revisions'] = {'soul': manifest['soul']['revision'] if manifest['soul'] else 0,
                                'memory': manifest['memory']['revision'] if manifest['memory'] else 0,
                                'day_memory_count': len(manifest['day_memory'])}
    return summary

def list_history(root, kind, *, day=None):
    with locked(root, create=False) as base:
        if base is None or not (folder := _no_link(_hist_folder(base, kind, day))).is_dir(): return []
        return [{'id': _no_link(p).stem, 'bytes': p.stat().st_size}
                for p in sorted(folder.iterdir(), key=lambda p: p.name, reverse=True)
                if p.is_file() and p.suffix == '.md' and _SNAP_RE.fullmatch(p.stem)]

def rollback(root, kind, snapshot_id, *, day=None, now=None):
    if not isinstance(snapshot_id, str) or not _SNAP_RE.fullmatch(snapshot_id): raise ValueError('invalid_snapshot_id')
    now = time.time() if now is None else now
    with locked(root, create=False) as base:
        if base is None: raise FileNotFoundError('missing_portable_store')
        folder, manifest = _hist_folder(base, kind, day), _read_manifest(base); _sync_manual(base, manifest, now)
        if not (snap_path := _no_link(folder / f'{snapshot_id}.md')).is_file(): raise FileNotFoundError('snapshot_not_found')
        limit = MAX_DAY_BYTES if kind == 'day_memory' else MAX_DOC_BYTES
        target = (_private_dir(base / DAY_DIR) / f'{day}.md') if kind == 'day_memory' else (base / (SOUL_FILE if kind == 'soul' else MEMORY_FILE))
        if is_empty_content(restored := _read_doc(snap_path, limit)): raise ValueError('invalid_snapshot_content')
        existing = _read_doc(target, limit)
        prev_snap = _archive_snapshot(base, kind, existing, day=day, now=now) if not is_empty_content(existing) and digest(existing) != digest(restored) else None
        _write_private(target, restored)
        entry = _make_entry(restored, 'core-rollback', now, manifest['day_memory'].get(day) if day else manifest[kind])
        if day: manifest['day_memory'][day] = entry
        else: manifest[kind] = entry
        _write_manifest(base, manifest)
        return {'rolled_back': True, 'kind': f'day_memory:{day}' if day else kind, 'restored_snapshot': snapshot_id,
                'previous_archived_as': prev_snap, 'revision': entry['revision']}

def _exclusive_write(path, raw_bytes):
    _no_link(path); _private_dir(path.parent)
    with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), 'wb') as f:
        f.write(raw_bytes); f.flush(); os.fsync(f.fileno())

def export_profile(root, destination, *, profile_record=None):
    from . import profile as profile_mod
    root, rec = Path(root), (profile_mod.load(root) if profile_record is None else profile_record)
    owner, dest = rec['owner'], _no_link(Path(destination).expanduser().absolute())
    if dest.exists(): raise FileExistsError('export_destination_exists')
    anc, tail = dest, []
    while not anc.exists() and anc != anc.parent: _no_link(anc); tail.append(anc.name); anc = anc.parent
    resolved_dest, root_res = anc.resolve().joinpath(*reversed(tail)), root.resolve()
    if resolved_dest == root_res or root_res in resolved_dest.parents or resolved_dest in root_res.parents:
        raise ValueError('export_destination_inside_profile')
    payloads = {profile_mod.FILE: (root / profile_mod.FILE).read_bytes()}
    for opt in ('soul_configuration/traits_ocean.json', 'life.json', 'memory.json', 'life/state.json', f'soul_logs/{owner}.jsonl'):
        if (p := root / opt).exists() or p.is_symlink(): payloads[opt] = _no_link(p).read_bytes()
    with state.locked(root, owner, existing=True) as spath:
        state.read(spath); payloads[f'soul_variable/{owner}.json'] = spath.read_bytes()
    with locked(root, create=False) as base:
        if base is not None:
            soul, memory, days = _sync_manual(base, _read_manifest(base), time.time())
            if (base / MANIFEST).exists(): payloads[f'{DIR}/{MANIFEST}'] = (base / MANIFEST).read_bytes()
            for fname, text in ((SOUL_FILE, soul), (MEMORY_FILE, memory)):
                if not is_empty_content(text): payloads[f'{DIR}/{fname}'] = text.encode('utf-8')
            for day, text in days.items():
                if not is_empty_content(text): payloads[f'{DIR}/{DAY_DIR}/{day}.md'] = text.encode('utf-8')
    dest.mkdir(mode=0o700, parents=False); hashes = {}
    for rel, raw in sorted(payloads.items()): _exclusive_write(dest / rel, raw); hashes[rel] = hashlib.sha256(raw).hexdigest()
    meta = {'version': 1, 'exported_at': time.time(), 'owner': owner, 'adapter': rec['adapter'], 'files': hashes}
    _exclusive_write(dest / 'backup-manifest.json', json.dumps(meta, ensure_ascii=False, indent=2, sort_keys=True).encode('utf-8'))
    return {'exported': True, 'destination': str(dest), 'files': len(hashes),
            'note': '这是含私有明文（外显 SOUL、记忆与情绪状态）的不可变备份，未脱敏，请仅保存在本人独占安全位置。'}
