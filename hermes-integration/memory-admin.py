"""Private memory configuration, unresolved-call recovery and immutable exports."""
import argparse
from datetime import datetime
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
from zoneinfo import ZoneInfo


def load():
    spec = importlib.util.spec_from_file_location('xiaonuan_memory_admin', Path(__file__).with_name('__init__.py'))
    runtime = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runtime)
    return runtime


def exclusive(path, value):
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as stream:
        stream.write(value); stream.flush(); os.fsync(stream.fileno())


def export(runtime, owner, destination):
    if not re.fullmatch(r'[a-f0-9]{24}', owner): raise ValueError('invalid_owner')
    with runtime._locked(owner) as path:
        if not path.exists(): raise ValueError('owner_not_found')
        state = runtime._read(path)
        p = runtime._companion.profile(state)
        a = runtime._companion.archive.ensure(p)
        snapshot = dict(version=1, owner=owner, revision=a['revision'], archive=a,
                        memories=p['memories'], history=p.get('history', {}), need=p['need'],
                        memory_paused=p.get('memory_paused', False))
    destination = destination.expanduser().absolute()
    # A new directory is the overwrite guard for the entire multi-file export.
    destination.mkdir(mode=0o700, parents=False)
    files = {}
    def write(name, content):
        target = destination / name
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        exclusive(target, content)
        files[name] = hashlib.sha256(content.encode()).hexdigest()
    write('memory.json', json.dumps(snapshot, ensure_ascii=False, indent=2, allow_nan=False))
    documents = runtime._companion.archive.documents(p, 0, max(1, len(a['records'])))
    write('current-documents.json', json.dumps(documents, ensure_ascii=False, indent=2))
    for item in a['periods'].values():
        write(item['level'] + '/' + item['period'] + '.md', runtime._companion.archive.render(item))
    for key, topic in a['topics'].items():
        slug = hashlib.sha256(key.encode()).hexdigest()[:24]
        write('topics/' + slug + '.json', json.dumps(dict(key=key, **topic), ensure_ascii=False, indent=2))
    exclusive(destination / 'manifest.json', json.dumps(dict(version=1, revision=a['revision'], files=files), indent=2))
    return dict(exported=True, revision=a['revision'], files=len(files),
                note='这是含授权原话的私有快照；以后遗忘不会远程删除已经导出的副本。')


def main():
    runtime = load()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--state', type=Path, default=runtime.STATE)
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('init'); sub.add_parser('check'); sub.add_parser('status')
    recovery = sub.add_parser('review-call')
    recovery.add_argument('--call-id', required=True)
    target = sub.add_parser('export')
    target.add_argument('--owner', required=True); target.add_argument('destination', type=Path)
    retry = sub.add_parser('retry', help='Reset the bounded failure counter; does not call a model')
    retry.add_argument('--owner', required=True)
    retry.add_argument('--level', required=True, choices=['day', 'week', 'month', 'year', 'topic'])
    retry.add_argument('--period', required=True)
    args = parser.parse_args(); runtime.STATE = args.state.expanduser().resolve()
    runner = runtime.memory_archive
    if args.command == 'init':
        runtime.STATE.mkdir(parents=True, exist_ok=True, mode=0o700)
        exclusive(runtime.STATE / 'memory.json', json.dumps(runtime._archive_runner.DEFAULTS, indent=2))
        result = dict(created=True, enabled=False)
    elif args.command == 'check':
        c = runner.config()
        s = runner.status()
        issues = []
        if not c['enabled']: issues.append('disabled')
        if c['expires_at'] is not None and runner.clock() >= c['expires_at']: issues.append('grant_expired')
        if s['inflight']: issues.append('result_unknown')
        result = dict(valid=True, ready=not issues, issues=issues,
                      host_permissions='must_be_verified_in_the_running_Hermes')
    elif args.command == 'status': result = runner.status()
    elif args.command == 'export': result = export(runtime, args.owner, args.destination)
    elif args.command == 'retry':
        if not re.fullmatch(r'[a-f0-9]{24}', args.owner): raise ValueError('invalid_owner')
        if args.level == 'topic': runtime._companion.archive.text(args.period, 80)
        else: runtime._companion.archive.span(args.level, args.period, runner.config()['timezone'])
        with runtime._locked(args.owner) as path:
            if not path.exists(): raise ValueError('owner_not_found')
            state = runtime._read(path); p = runtime._companion.profile(state)
            a = runtime._companion.archive.ensure(p)
            removed = a['failures'].pop(args.level + ':' + args.period, None)
            state['companion'] = p; runtime._write(path, state)
        result = dict(reset=removed is not None, model_called=False)
    else:
        lock = runtime._portable.acquire_lock(runtime.STATE / 'memory-runner.lock', blocking=False)
        if lock is None: raise ValueError('memory_runner_busy')
        try:
            with runner.progress() as s:
                if not s['inflight'] or s['inflight']['id'] != args.call_id:
                    raise ValueError('call_not_found')
                s.update(inflight=None, last_error=None)
            result = dict(reviewed=True, note='已解除暂停，未重发原任务。')
        finally: lock.close()
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    try: main()
    except (ValueError, KeyError, TypeError, OSError, ImportError):
        print(json.dumps(dict(ok=False, error='MEMORY_ADMIN_REJECTED',
                             action='核对路径、配置、调用编号；保留原状态，不覆盖已有导出。'), ensure_ascii=False))
        raise SystemExit(1)
