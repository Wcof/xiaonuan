"""Version-compatible identity state, completed turns and daily reflection."""
import contextlib, json, logging, math, os, re, tempfile, time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from . import companion, locks, soul

LOG, BASELINE = logging.getLogger(__name__), soul.BASELINE
_vector, _decayed, _drift = soul.validate_vector, soul.decayed, soul.drift

@contextlib.contextmanager
def locked(root, owner, *, existing=False):
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,80}', owner): raise ValueError('invalid_owner')
    folder = root / 'soul_variable'
    if existing and (folder.is_symlink() or not folder.is_dir()): raise ValueError('missing_private_directory')
    if not existing: folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    with locks.acquire_lock(folder / f'{owner}.lock'):
        p = folder / f'{owner}.json'
        if existing and (p.is_symlink() or not p.is_file()): raise ValueError('missing_private_state')
        yield p

def read(path):
    if path.is_symlink(): raise ValueError('invalid_state_link')
    if not path.exists(): return {'pad_vector': BASELINE.copy(), 'timestamp': time.time(), 'turn_count': 0, 'completed_turns': []}
    if path.stat().st_size > 16000000: raise ValueError('Invalid or oversized private state')
    st = json.loads(path.read_text(encoding='utf-8'))
    _decayed(st, time.time()); _drift(st); companion.profile(st); done = st.get('completed_turns', [])
    if type(st.get('turn_count', 0)) is not int or st.get('turn_count', 0) < 0 or not isinstance(done, list) or any(not isinstance(v, str) for v in done):
        raise ValueError('invalid_turn_history')
    return st

def write_text(path, text):
    fd, name = tempfile.mkstemp(prefix='.state-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f: f.write(text); f.flush(); os.fsync(f.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name): os.unlink(name)

def write(path, value):
    raw = json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False)
    if len(raw.encode()) > 16000000: raise ValueError('Private state capacity reached; export and review before continuing')
    write_text(path, raw)

def commit(root, owner, turn, analysis, traits, now, *, existing=False):
    with locked(root, owner, existing=existing) as path:
        st = read(path); done = st.get('completed_turns', [])
        if turn and turn in done: return
        cur, plan = soul.plan_turn(st, analysis, traits, now); tone, cnt = plan['tone'], st.get('turn_count', 0) + 1
        write(path, {**st, 'version': 1, 'pad_vector': cur, 'timestamp': now, 'turn_count': cnt, 'tone': tone, 'intent_type': analysis['intent_type'],
                     'user_affect_estimate': analysis['pad_vector'], 'completed_turns': (done + ([turn] if turn else []))[-64:]})
        hist = root / 'soul_logs'; hist.mkdir(parents=True, exist_ok=True, mode=0o700); lp = hist / f'{owner}.jsonl'
        with lp.open('a', encoding='utf-8') as log:
            os.chmod(lp, 0o600)
            log.write(json.dumps({'timestamp': now, 'pad_vector': cur, 'tone': tone, 'intent': analysis['intent_type'], 'turn_count': cnt,
                                  'user_affect_estimate': analysis['pad_vector'], 'cognitive_hints': analysis.get('cognitive_hints', [])}) + '\n')
    return cnt

def decay_all(root):
    for p in (root / 'soul_variable').glob('*.json'):
        with locked(root, p.stem) as t:
            st, now = read(t), time.time(); st['pad_vector'], st['timestamp'] = _decayed(st, now), now; write(t, st)

def _review_history(root, owner, end):
    start, per_day, seen, skipped, p = end - timedelta(days=14), {}, set(), 0, root / 'soul_logs' / f'{owner}.jsonl'
    if not p.exists(): return {'samples': 0, 'active_days': 0, 'mean_pleasure': None, 'skipped_rows': 0}
    with p.open(encoding='utf-8') as f:
        for line in f:
            try:
                row = json.loads(line); stamp, cnt = row['timestamp'], row['turn_count']
                if isinstance(stamp, bool) or not isinstance(stamp, (float, int)) or not math.isfinite(stamp) or isinstance(cnt, bool) or not isinstance(cnt, int) or cnt <= 0:
                    raise ValueError
                when = datetime.fromtimestamp(stamp, end.tzinfo)
                if not start <= when < end or row.get('intent') not in {'emotion', 'mixed'} or cnt in seen: continue
                pad = _vector(row['user_affect_estimate']); seen.add(cnt); per_day.setdefault(when.date().isoformat(), []).append(pad['pleasure'])
            except (ValueError, KeyError, TypeError, OverflowError): skipped += 1
    means = [sum(s) / len(s) for s in per_day.values()]
    return {'samples': len(seen), 'active_days': len(means), 'mean_pleasure': sum(means) / len(means) if means else None, 'skipped_rows': skipped}

def _write_reflection(root, owner, rep):
    datetime.strptime(rep['review_date'], '%Y-%m-%d')
    folder = root / 'soul_logs/reflections' / rep['review_date']; folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    write(folder / f'{owner}.json', rep)
    write_text(folder / f'{owner}.md', f"# 小暖每日反思：{rep['review_date']}\n\n- 观察：过去 14 个完整自然日，有效情绪样本 {rep['evidence']['samples']} 条，覆盖 {rep['evidence']['active_days']} 天。\n- 自动推断：{rep['reason']}\n- 复核：关键词估计可能有误，用户暂时的心情不能证明任何人的真实人格。\n- 替代解释：负面表达可能是在请求支持，不应被当成对助手的攻击。\n- 行动：保留温暖、真实和任务能力；参数每日变化不超过 0.01，累计不超过 ±0.15。\n- 模拟漂移：{json.dumps(rep['delta'], ensure_ascii=False)}\n\n这是确定性的模拟人格反思，不是心理治疗或医学评价。\n")

def daily_reflect_all(root, now=None, owner_filter=None):
    now = time.time() if now is None else now
    end = datetime.fromtimestamp(now, ZoneInfo('Asia/Shanghai')).replace(hour=0, minute=0, second=0, microsecond=0)
    rdate, results, failures = (end - timedelta(days=1)).date().isoformat(), [], []
    for p in (root / 'soul_variable').glob('*.json'):
        owner = p.stem
        if owner_filter is not None and owner != owner_filter: continue
        try:
            with locked(root, owner, existing=True) as t:
                st = read(t); prev = st.get('personality_drift', {}); last = prev.get('last_review_date')
                if last: datetime.strptime(last, '%Y-%m-%d')
                if last and last >= rdate:
                    _write_reflection(root, owner, prev['reflection']); results.append({'status': 'already_reviewed', 'owner': owner}); continue
                ev, delta = _review_history(root, owner, end), soul.daily_delta(st)
                rep = {'version': 1, 'review_date': rdate, 'timestamp': now, 'evidence': ev, 'delta': delta, 'reason': '保留情绪统计，不从用户心情推断人格；历史漂移缓慢回归零，回应偏好仅由用户明确表达更新。'}
                st['personality_drift'] = {'delta': delta, 'last_review_date': rdate, 'reflection': rep}
                write(t, st); _write_reflection(root, owner, rep)
                results.append({'status': 'updated' if ev['samples'] >= 12 and ev['active_days'] >= 3 else 'insufficient_history', 'owner': owner})
        except Exception as exc: LOG.error('xiaonuan-soul daily review failed for %s: %s', owner, type(exc).__name__); failures.append(owner)
    if failures: raise RuntimeError(f'Daily review failed for {len(failures)} user(s); no state reset performed')
    return results
