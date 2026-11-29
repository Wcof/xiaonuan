"""Local life policy/status/archive management; never installs or starts Hermes."""
import argparse
from datetime import datetime
import importlib.util
import json
import os
from pathlib import Path
import time
from portable import default_home

spec = importlib.util.spec_from_file_location('xiaonuan_life_admin_runtime', Path(__file__).with_name('life.py'))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def exclusive_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        json.dump(value, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write('\n'); f.flush(); os.fsync(f.fileno())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--state', type=Path, default=default_home() / 'state/xiaonuan-soul')
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('init')
    sub.add_parser('check')
    sub.add_parser('status')
    sub.add_parser('pause')
    sub.add_parser('resume')
    export = sub.add_parser('export'); export.add_argument('destination', type=Path)
    recover = sub.add_parser('reconcile-cost'); recover.add_argument('--spent-cny', required=True, type=float)
    recover.add_argument('--note', required=True, help='Operator accounting reference, without credentials')
    message = sub.add_parser('reconcile-message'); message.add_argument('id'); message.add_argument('--result', required=True, choices=['delivered', 'failed'])
    message.add_argument('--message-id')
    prune = sub.add_parser('prune'); prune.add_argument('--before', required=True, help='ISO timestamp with UTC offset')
    prune.add_argument('--backup', required=True, type=Path, help='New private export path; refuses to overwrite')
    args = parser.parse_args(); life = module.Life({'STATE': args.state})
    if args.command == 'init':
        exclusive_json(args.state / 'life.json', module.DEFAULTS)
        print('Created disabled life.json; configure provider/model prices and explicit scopes before enabling.'); return
    if args.command == 'check':
        c = life.config(); s = life.store.read()
        issues = []
        if not c['enabled']: issues.append('disabled')
        if f"{c['provider']}/{c['model']}" not in c['prices']: issues.append('pricing_required')
        if any(t not in c['tool_costs'] for t in c['tools']): issues.append('tool_pricing_required')
        if s['world_id'] not in {None, c['world_id']}: issues.append('world_changed')
        if s['unknown_cost']: issues.append('cost_unknown')
        print(json.dumps(dict(valid=True, ready=not issues, issues=issues), ensure_ascii=False)); return
    if args.command == 'status': print(json.dumps(life.status(), ensure_ascii=False, indent=2)); return
    if args.command == 'export':
        # Atomic replacement by the writer makes a lock-free export a consistent snapshot.
        exclusive_json(args.destination, life.store.read()); print('Exported private archive.'); return
    if args.command == 'pause':
        with life.store.edit() as s: s['paused'] = True
        print('Paused; calls already in flight cannot be recalled.'); return
    lock = life.store.claim_runner()
    if lock is None: raise ValueError('runner_busy_pause_and_wait_before_recovery')
    try:
        with life.store.edit() as s:
            if args.command == 'resume':
                if s['active'] or s['unknown_cost']: raise ValueError('reconcile_interrupted_run_or_cost_first')
                s.update(paused=False, wake_at=time.time(), last_error=None)
            elif args.command == 'reconcile-cost':
                module.finite(args.spent_cny, 0, 1000000); module.bounded_text(args.note, 200)
                life._renew(s, life.config(), time.time())
                run = s['active']
                s['activities'].append(dict(id=run['id'] if run else 'accounting-' + str(time.time_ns()),
                                            kind='reconciliation', status='reviewed', started_at=time.time(), ended_at=time.time(),
                                            plan=args.note, refs=[]))
                s.update(spent_cny=args.spent_cny, unknown_cost=False, active=None, paused=True, last_error=None)
            elif args.command == 'reconcile-message':
                row = next(v for v in s['outbox'] if v['id'] == args.id)
                if row['status'] not in {'uncertain', 'dispatching'}: raise ValueError('message_not_unresolved')
                if args.result == 'delivered': module.bounded_text(args.message_id, 200)
                row.update(status=args.result, message_id=args.message_id if args.result == 'delivered' else None)
                for receipt in s['receipts']:
                    if receipt['id'] == row['id']: receipt.update(status=args.result, message_id=row['message_id'])
            elif args.command == 'prune':
                if s['active']: raise ValueError('reconcile_interrupted_run_first')
                before = datetime.fromisoformat(args.before)
                if before.tzinfo is None or before.timestamp() > time.time() - 7 * 86400: raise ValueError('keep_last_seven_days')
                cutoff = before.timestamp()
                exclusive_json(args.backup, s)
                for key, field in [('activities', 'ended_at'), ('diaries', 'at'), ('self_versions', 'at'), ('dialogue', 'at')]:
                    latest = s[key][-1:] if key == 'self_versions' else []
                    s[key] = [v for v in s[key] if v.get(field, 0) >= cutoff or v in latest]
                s['outbox'] = [v for v in s['outbox'] if v['created_at'] >= cutoff or v['status'] in {'pending', 'dispatching', 'uncertain'}]
                s['receipts'] = [v for v in s['receipts'] if v['at'] >= cutoff]
                refs = {r for k in ('activities', 'diaries', 'self_versions', 'outbox') for v in s[k] for r in v.get('refs', [])}
                refs.update(v['ref'] for v in s['sources'] if v['at'] >= cutoff)
                # Preserve the transitive source tree of all retained records.
                while True:
                    expanded = refs | {r for v in s['sources'] if v['ref'] in refs for r in v.get('refs', [])}
                    if expanded == refs: break
                    refs = expanded
                s['sources'] = [v for v in s['sources'] if v['ref'] in refs]
            s['updated_at'] = time.time()
        print('Updated local life state; no message sent or service started.')
    finally: lock.close()


if __name__ == '__main__':
    try: main()
    except (ValueError, KeyError, TypeError, OSError, StopIteration) as exc:
        # File paths/provider errors can contain private material; only stable categories.
        print(json.dumps({'ok': False, 'error': type(exc).__name__, 'action': '检查参数和配置；不要覆盖现有档案。'}, ensure_ascii=False))
        raise SystemExit(1)
