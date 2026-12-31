"""Daily reflection regression checks; all trajectories and states are synthetic."""
import concurrent.futures, importlib.util, json, tempfile
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

spec = importlib.util.spec_from_file_location('daily_check', Path(__file__).with_name('__init__.py'))
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); m.ROOT = Path(__file__).resolve().parents[1]
now = datetime(2026, 10, 10, 2, tzinfo=ZoneInfo('Asia/Shanghai')); end = now.replace(hour=0)
scratch = m.ROOT / '.tmp/soul-regression'; scratch.mkdir(parents=True, exist_ok=True)
with tempfile.TemporaryDirectory(prefix='soul-daily-check-', dir=scratch) as temp:
    m.STATE = Path(temp); config = m.STATE / 'soul_configuration'; config.mkdir()
    baseline = config / 'traits_ocean.json'; baseline.write_text(json.dumps(m._traits())); original = baseline.read_bytes()
    for owner in ['alice', 'bob']:
        with m._locked(owner) as path: m._write(path, {'pad_vector': m.BASELINE, 'timestamp': now.timestamp(), 'turn_count': 0})
    assert m.daily_reflect_all(now.timestamp())[0]['status'] == 'insufficient_history'
    alice = m.STATE / 'soul_variable/alice.json'
    assert all(v == 0 for v in m._read(alice)['personality_drift']['delta'].values()) and (m.STATE / 'soul_logs/reflections/2026-10-09/alice.md').is_file()
    before = alice.read_bytes()
    assert all(r['status'] == 'already_reviewed' for r in m.daily_reflect_all(now.timestamp())) and alice.read_bytes() == before
    rows = [{'timestamp': (end - timedelta(days=d) + timedelta(hours=12)).timestamp(), 'turn_count': d * 10 + t, 'intent': 'emotion',
             'user_affect_estimate': {'pleasure': -0.8, 'arousal': 0.8, 'dominance': 0.2}} for d in range(1, 4) for t in range(4)]
    (m.STATE / 'soul_logs/alice.jsonl').write_text('\n'.join(json.dumps(r) for r in rows + [rows[0], dict(rows[0], timestamp=(end + timedelta(days=2)).timestamp()),
        {'timestamp': end.timestamp() - 1, 'turn_count': 900, 'intent': 'emotion', 'pad_vector': m.BASELINE}]) + '\n{broken\n')
    tomorrow = now + timedelta(days=1); m.daily_reflect_all(tomorrow.timestamp())
    state = m._read(alice); drift = state['personality_drift']
    assert drift['delta']['agreeableness'] == 0 and drift['delta']['neuroticism'] == 0
    assert drift['reflection']['evidence']['samples'] == 12 and drift['reflection']['evidence']['active_days'] == 3
    assert m._soul.effective_traits(state, m._traits())['neuroticism'] == json.loads(original)['neuroticism']
    analysis = {'intent_type': 'emotion', 'intervention': 'none', 'cognitive_hints': [], 'pad_vector': {'pleasure': -0.8, 'arousal': 0.8, 'dominance': 0.2}, 'risk_level': 'high'}
    assert m._soul.plan_turn(state, analysis, m._traits(), state['timestamp']) == m._soul.plan_turn({k: v for k, v in state.items() if k != 'personality_drift'}, analysis, m._traits(), state['timestamp'])
    analysis['_private_scope'] = m._private_scope(dict(session_id='verify'))
    m._pending[('verify', 'persist-drift')] = ('alice', analysis, now.timestamp()); m.post_llm_call(session_id='verify', turn_id='persist-drift')
    assert m._read(alice)['personality_drift'] == drift and m._soul.effective_traits(m._read(m.STATE / 'soul_variable/bob.json'), m._traits()) == m._traits()
    report = m.STATE / 'soul_logs/reflections/2026-10-10/alice.md'; report.unlink(); saved = alice.read_bytes()
    m.daily_reflect_all(tomorrow.timestamp()); assert report.is_file() and alice.read_bytes() == saved
    m.decay_all(); assert m._read(alice)['personality_drift']['delta'] == drift['delta']
    with concurrent.futures.ThreadPoolExecutor(2) as pool: list(pool.map(m.daily_reflect_all, [(tomorrow + timedelta(days=1)).timestamp()] * 2))
    assert m._read(alice)['personality_drift']['delta']['neuroticism'] == 0
    for k in drift['delta']: drift['delta'][k] = 0.15 if k == 'neuroticism' else -0.15
    state['personality_drift'] = drift; m._write(alice, state)
    later = now + timedelta(days=40); m.daily_reflect_all(later.timestamp())
    assert m._read(alice)['personality_drift']['delta']['neuroticism'] == 0.14 and all(abs(v) <= 0.15 for v in m._drift(m._read(alice)).values())
    assert baseline.read_bytes() == original and (report.stat().st_mode & 0o777) == 0o600
    invalid = m._read(alice); invalid['personality_drift'] = {'last_review_date': '2026-10-10'}; m._write(alice, invalid); unchanged = alice.read_bytes()
    try: m.daily_reflect_all((later + timedelta(days=1)).timestamp()); raise AssertionError
    except RuntimeError: assert alice.read_bytes() == unchanged
    alice.write_text('{broken'); unchanged = alice.read_bytes()
    try: m.daily_reflect_all((later + timedelta(days=1)).timestamp()); raise AssertionError
    except RuntimeError: assert alice.read_bytes() == unchanged
print('PASS: evidence threshold, closed calendar days, replay, user isolation, effective traits, recovery, concurrency, ROM, bounds, corruption')
