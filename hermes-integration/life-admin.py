"""Local life policy/status/archive management; never installs or starts Hermes."""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import time
from portable import default_home, load_sibling

module = load_sibling(__file__, 'life.py', 'xiaonuan_life_admin_runtime')


def exclusive_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        json.dump(value, f, ensure_ascii=False, indent=2, allow_nan=False); f.write('\n'); f.flush(); os.fsync(f.fileno())


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--state', type=Path, default=default_home() / 'state/xiaonuan-soul')
    sub = p.add_subparsers(dest='command', required=True)
    for cmd in ('init', 'check', 'status', 'pause', 'resume'): sub.add_parser(cmd)
    sub.add_parser('export').add_argument('destination', type=Path)
    sub.add_parser('review-run').add_argument('--run-id', required=True)
    msg = sub.add_parser('reconcile-message'); msg.add_argument('id'); msg.add_argument('--result', required=True, choices=['delivered', 'failed']); msg.add_argument('--message-id')
    prn = sub.add_parser('prune'); prn.add_argument('--before', required=True); prn.add_argument('--backup', required=True, type=Path)
    args = p.parse_args(); life = module.Life({'STATE': args.state})
    if args.command == 'init':
        exclusive_json(args.state / 'life.json', module.DEFAULTS); print('Created disabled life.json; configure explicit scopes and expiry before enabling.'); return
    if args.command == 'check':
        c, s = life.config(), life.store.read()
        issues = [*([] if c['enabled'] else ['disabled']), *(['expiry_required'] if c['expires_at'] is None or c['expires_at'] <= time.time() else []),
                  *(['review_required'] if s['paused'] or s['active'] else []), *(['world_changed'] if s['world_id'] not in {None, c['world_id']} else [])]
        print(json.dumps(dict(valid=True, ready=not issues, issues=issues), ensure_ascii=False)); return
    if args.command == 'status': print(json.dumps(life.status(), ensure_ascii=False, indent=2)); return
    if args.command == 'export': exclusive_json(args.destination, life.store.read()); print('Exported private archive.'); return
    if args.command == 'pause':
        with life.store.edit() as s: s['paused'] = True
        print('Paused; calls already in flight cannot be recalled.'); return
    lock = life.store.claim_runner()
    if lock is None: raise ValueError('runner_busy_pause_and_wait_before_recovery')
    try:
        with life.store.edit() as s:
            if args.command == 'resume':
                if s['active']: raise ValueError('review_interrupted_run_first')
                s.update(paused=False, wake_at=time.time(), last_error=None)
            elif args.command == 'review-run':
                run = s['active']
                if not run or run['id'] != args.run_id: raise ValueError('run_mismatch')
                s['activities'].append(dict(id=run['id'], kind=run.get('kind', 'activity'), status='interrupted', started_at=run['started_at'], ended_at=time.time(), plan='', refs=[]))
                s.update(active=None, paused=True, last_error=None)
            elif args.command == 'reconcile-message':
                row = next(v for v in s['outbox'] if v['id'] == args.id)
                if row['status'] not in {'uncertain', 'dispatching'}: raise ValueError('message_not_unresolved')
                if args.result == 'delivered': module.bounded_text(args.message_id, 200)
                row.update(status=args.result, message_id=args.message_id if args.result == 'delivered' else None)
                for r in s['receipts']:
                    if r['id'] == row['id']: r.update(status=args.result, message_id=row['message_id'])
            elif args.command == 'prune':
                if s['active']: raise ValueError('reconcile_interrupted_run_first')
                before = datetime.fromisoformat(args.before)
                if before.tzinfo is None or before.timestamp() > time.time() - 7 * 86400: raise ValueError('keep_last_seven_days')
                cutoff = before.timestamp(); exclusive_json(args.backup, s)
                for k, f in [('activities', 'ended_at'), ('diaries', 'at'), ('self_versions', 'at'), ('dialogue', 'at')]:
                    latest = s[k][-1:] if k == 'self_versions' else []
                    s[k] = [v for v in s[k] if v.get(f, 0) >= cutoff or v in latest]
                s['outbox'] = [v for v in s['outbox'] if v['created_at'] >= cutoff or v['status'] in {'pending', 'dispatching', 'uncertain'}]
                s['receipts'] = [v for v in s['receipts'] if v['at'] >= cutoff]
                refs = {r for k in ('activities', 'diaries', 'self_versions', 'outbox') for v in s[k] for r in v.get('refs', [])} | {v['ref'] for v in s['sources'] if v['at'] >= cutoff}
                while (expanded := refs | {r for v in s['sources'] if v['ref'] in refs for r in v.get('refs', [])}) != refs: refs = expanded
                s['sources'] = [v for v in s['sources'] if v['ref'] in refs]
            s['updated_at'] = time.time()
        print('Updated local life state; no message sent or service started.')
    finally: lock.close()


if __name__ == '__main__':
    try: main()
    except (ValueError, KeyError, TypeError, OSError, StopIteration) as exc:
        print(json.dumps({'ok': False, 'error': type(exc).__name__, 'action': '检查参数和配置；不要覆盖现有档案。'}, ensure_ascii=False))
        raise SystemExit(1)
