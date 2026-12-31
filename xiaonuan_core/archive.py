"""Private, revisioned memory projections. The companion state is the sole writer."""
from datetime import date, datetime, timedelta
import hashlib, importlib.util, json, math, re
from pathlib import Path
from zoneinfo import ZoneInfo

MAX_RECORDS, MAX_PERIODS, MAX_TOPICS = 20000, 12000, 100
LEVELS = ('day', 'week', 'month', 'year')
PROFILE_FIELDS = {
    'basic': {'name', 'nickname', 'age', 'city', 'occupation', 'preferences', 'family', 'finance', 'learning', 'goals', 'timezone'},
    'health': {'height', 'weight', 'body_fat', 'allergies', 'medications', 'exercise', 'diet', 'checkup'},
}
digest = lambda v: hashlib.sha256(json.dumps(v, ensure_ascii=False, sort_keys=True, allow_nan=False).encode()).hexdigest()
finite = lambda v: type(v) in (int, float) and math.isfinite(v) and 0 <= v <= 32503680000
empty = lambda: dict(version=1, revision=0, sequence=0, records={}, current={}, periods={}, topics={}, failures={})

def text(v, limit=500):
    if not isinstance(v, str) or not v.strip() or len(v) > limit or '\0' in v: raise ValueError('invalid_archive_text')
    return v

def validate_projection(v, evidence):
    if (not isinstance(v, dict) or set(v) != {'section', 'field', 'value'} or v.get('section') not in PROFILE_FIELDS
            or v.get('field') not in PROFILE_FIELDS[v['section']] or text(v.get('value'), 200) not in evidence):
        raise ValueError('invalid_profile_projection')
    return v

def validate(a):
    if not isinstance(a, dict) or set(a) != set(empty()) or type(a['version']) is not int or a['version'] != 1: raise ValueError('invalid_memory_archive')
    if any(type(a[k]) is not int or a[k] < 0 for k in ('revision', 'sequence')): raise ValueError('invalid_archive_revision')
    for k, lim in [('records', MAX_RECORDS), ('current', 100), ('periods', MAX_PERIODS), ('topics', MAX_TOPICS), ('failures', MAX_PERIODS + MAX_TOPICS)]:
        if not isinstance(a[k], dict) or len(a[k]) > lim: raise ValueError('archive_capacity_or_corruption')
    req = {'key', 'text', 'kind', 'at', 'action', 'source_kind'}
    for ref, row in a['records'].items():
        if not re.fullmatch(r'source-[1-9][0-9]*', ref) or int(ref[7:]) > a['sequence']: raise ValueError('invalid_source_ref')
        if not isinstance(row, dict) or not req <= set(row) or set(row) - req - {'projection', 'response_need'}: raise ValueError('invalid_archive_source')
        text(row['key'], 80); text(row['text'])
        if row['kind'] not in {'experience', 'preference', 'unfinished'} or not finite(row['at']): raise ValueError('invalid_archive_source')
        if row['source_kind'] not in {'reported', 'legacy_authorized'} or row['action'] not in {'remember', 'correct', 'undo', 'migration', 'topic_archive'}:
            raise ValueError('invalid_archive_provenance')
        if 'projection' in row: validate_projection(row['projection'], row['text'])
        if 'response_need' in row and row['response_need'] not in {'auto', 'listen', 'comfort', 'advice', 'action'}: raise ValueError('invalid_response_preference')
    for k, ref in a['current'].items():
        if ref not in a['records'] or a['records'][ref]['key'] != k: raise ValueError('invalid_current_fact')
    for k, f in a['failures'].items():
        if (not isinstance(k, str) or not isinstance(f, dict) or set(f) != {'attempts', 'error', 'at'} or type(f['attempts']) is not int
                or not 1 <= f['attempts'] <= 3 or not finite(f['at']) or not isinstance(f['error'], str) or not re.fullmatch(r'[A-Za-z0-9_]{1,80}', f['error'])):
            raise ValueError('invalid_memory_failure')
    for k, it in a['periods'].items():
        if not isinstance(it, dict) or it.get('revision') != a['revision'] or k != f"{it.get('level', '')}:{it.get('period', '')}": raise ValueError('invalid_period_key')
        span(it['level'], it['period'], it.get('timezone')); validate_item(it, a)
    for k, it in a['topics'].items():
        text(k, 80)
        if not isinstance(it, dict) or it.get('state') not in {'staging', 'active', 'archived'} or not finite(it.get('first')) or not finite(it.get('last')):
            raise ValueError('invalid_topic_state')
        if not isinstance(it.get('episodes'), list) or len(it['episodes']) > 20: raise ValueError('invalid_topic_episodes')
        if 'review' in it: validate_item(it['review'], a)
        for ep in it['episodes']:
            if not isinstance(ep, dict) or set(ep) - {'archived_at', 'archive_reason', 'review', 'review_status'} or not finite(ep.get('archived_at')):
                raise ValueError('invalid_topic_episode')
            text(ep.get('archive_reason'))
            if ep.get('review_status', 'not_generated') not in {'ready', 'not_generated', 'invalidated'}: raise ValueError('invalid_topic_review_status')
            if 'review' in ep: validate_item(ep['review'], a)
    return a

def validate_item(it, a):
    if (not isinstance(it, dict) or it.get('method') != 'semantic_evidence_reviewed' or it.get('revision') != a['revision'] or type(it.get('closed')) is not bool
            or not finite(it.get('generated_at')) or not isinstance(it.get('evidence'), dict) or not isinstance(it.get('source_refs'), list) or not it['source_refs']
            or len(set(it['source_refs'])) != len(it['source_refs']) or set(it['source_refs']) != set(it['evidence']) or not set(it['source_refs']) <= set(a['records'])):
        raise ValueError('invalid_period_summary')
    if it.get('digest') != digest({k: v for k, v in it.items() if k != 'digest'}): raise ValueError('invalid_summary_digest')
    for ref, row in it['evidence'].items():
        if not isinstance(row, dict) or any(row.get(k) != v for k, v in a['records'][ref].items()): raise ValueError('invalid_summary_evidence')
    spec = importlib.util.spec_from_file_location('xiaonuan_archive_semantic', Path(__file__).with_name('semantic.py'))
    sem = importlib.util.module_from_spec(spec); spec.loader.exec_module(sem)
    sem.validate_summary({'sections': it.get('sections')}, it['evidence'], set(a['current'].values()) & set(it['evidence']), timezone=it['timezone'])

def ensure(p):
    if 'archive' not in p:
        a = empty()
        for k, row in sorted(p['memories'].items(), key=lambda i: (i[1]['updated_at'], i[0])):
            append(a, k, row, 'migration'); a['topics'][k] = dict(state='staging', first=row['updated_at'], last=row['updated_at'], episodes=[])
        p['archive'] = a
    return validate(p['archive'])

def append(a, key, row, action, current=True, metadata=None):
    if len(a['records']) >= MAX_RECORDS: raise ValueError('archive_full_export_required')
    a['sequence'] += 1; ref = f"source-{a['sequence']}"
    a['records'][ref] = dict(key=key, text=row['text'], kind=row['kind'], at=row['updated_at'], action=action,
                             source_kind='legacy_authorized' if action == 'migration' else 'reported', **(metadata or {}))
    if current: a['current'][key] = ref
    return ref

def changed(p, action, key, now, metadata=None):
    a = ensure(p)
    if action in {'remember', 'correct', 'undo'}:
        if action == 'undo':
            prev = [r for r in a['records'].values() if r['key'] == key and r['text'] == p['memories'][key]['text'] and r['kind'] == p['memories'][key]['kind']]
            metadata = {k: prev[-1][k] for k in ('projection', 'response_need') if prev and k in prev[-1]}
        append(a, key, p['memories'][key], action, metadata=metadata); a['records'][a['current'][key]]['at'] = now
        t = a['topics'].setdefault(key, dict(state='staging', first=now, last=now, episodes=[]))
        if t['state'] == 'archived': t['new_material'] = True
        else:
            t['last'] = now
            if sum(r['key'] == key and r['action'] != 'topic_archive' for r in a['records'].values()) >= 3 and now - t['first'] > 2 * 86400:
                t.update(state='active', activation_reason='three_reports_over_two_days')
    elif action == 'forget':
        a['records'] = {r: row for r, row in a['records'].items() if row['key'] != key}; a['current'].pop(key, None); a['topics'].pop(key, None)
    elif action == 'forget_all': a.update(records={}, current={}, periods={}, topics={})
    else: return
    a['revision'] += 1; a['failures'], a['periods'] = {}, {}
    for tk, t in a['topics'].items():
        if tk == key or action == 'forget_all':
            t.pop('review', None)
            for ep in t['episodes']:
                if ep.pop('review', None) is not None: ep['review_status'] = 'invalidated'
        else: rebase_reviews(t, a['revision'])
    validate(a)

def documents(p, offset=0, limit=50):
    a = ensure(p); refs = sorted(a['records'], key=lambda r: (a['records'][r]['at'], r)); sel = refs[offset:offset + limit]
    sources = {r: dict(a['records'][r], current=r == a['current'].get(a['records'][r]['key'])) for r in set(sel) | set(a['current'].values())}
    dlg = [dict(ref=r, **sources[r]) for r in sel]
    facts = [dict(key=k, ref=r, **{f: a['records'][r][f] for f in ('text', 'kind', 'at', 'source_kind')}) for k, r in sorted(a['current'].items())]
    return dict(revision=a['revision'], documents={'Dialogue': dlg, 'Events': [r for r in dlg if r['kind'] != 'preference'], 'Facts': facts,
                'Open Loops': [r for r in facts if r['kind'] == 'unfinished']}, sources=sources, total=len(refs), offset=offset,
                next_offset=offset + limit if offset + limit < len(refs) else None,
                note='Dialogue 是授权保存的原话片段，不是完整聊天；Events 是用户报告，Facts 是当前版本，Open Loops 是明确未完成事项。')

def profile_view(p):
    a = ensure(p); res = dict(basic={}, health={}, revision=a['revision'])
    for k, ref in a['current'].items():
        row = a['records'][ref]
        if 'projection' not in row: continue
        proj = row['projection']; tgt = res[proj['section']]; old = tgt.get(proj['field'])
        if old is None or (row['at'], int(ref[7:])) > (old['at'], int(old['ref'][7:])):
            tgt[proj['field']] = dict(value=proj['value'], ref=ref, key=k, at=row['at'], source_kind=row['source_kind'])
    return res

def span(level, label, zone='Asia/Shanghai'):
    tz = ZoneInfo(text(zone, 80))
    if level not in LEVELS or not isinstance(label, str): raise ValueError('invalid_period')
    if level == 'day' and re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', label): start = date.fromisoformat(label); end = start + timedelta(days=1)
    elif level == 'week' and re.fullmatch(r'[0-9]{4}-W[0-9]{2}', label): start = date.fromisocalendar(int(label[:4]), int(label[-2:]), 1); end = start + timedelta(days=7)
    elif level == 'month' and re.fullmatch(r'[0-9]{4}-[0-9]{2}', label): y, m = map(int, label.split('-')); start, end = date(y, m, 1), date(y + (m == 12), m % 12 + 1, 1)
    elif level == 'year' and re.fullmatch(r'[0-9]{4}', label): start, end = date(int(label), 1, 1), date(int(label) + 1, 1, 1)
    else: raise ValueError('invalid_period')
    return datetime.combine(start, datetime.min.time(), tz).timestamp(), datetime.combine(end, datetime.min.time(), tz).timestamp()

def label_at(level, stamp, zone):
    loc = datetime.fromtimestamp(stamp, ZoneInfo(zone))
    return f'{loc.isocalendar()[0]:04d}-W{loc.isocalendar()[1]:02d}' if level == 'week' else loc.strftime({'day': '%Y-%m-%d', 'month': '%Y-%m', 'year': '%Y'}[level])

sources_for = lambda a, refs: {r: dict(a['records'][r], current=a['current'].get(a['records'][r]['key']) == r) for r in sorted(refs, key=lambda r: (a['records'][r]['at'], r))}

def period_current(a, level, label, zone, now):
    it = a['periods'].get(f'{level}:{label}')
    if not it or it['timezone'] != zone or it['revision'] != a['revision'] or it['closed'] != (now >= span(level, label, zone)[1]): return False
    for lk in it['children']:
        if level == 'day' or lk['level'] != LEVELS[LEVELS.index(level) - 1]: raise ValueError('invalid_summary_child_level')
        if not period_current(a, lk['level'], lk['period'], zone, now) or a['periods'][f"{lk['level']}:{lk['period']}"]['digest'] != lk['digest']: return False
    return True

def save_period(a, key, item):
    a['periods'][key] = item
    for lv in LEVELS[LEVELS.index(item['level']) + 1:]:
        for pk, par in list(a['periods'].items()):
            if par['level'] == lv and any(a['periods'].get(f"{l['level']}:{l['period']}", {}).get('digest') != l['digest'] for l in par['children']): del a['periods'][pk]

def material(p, level, label, zone, now):
    a = ensure(p); start, end = span(level, label, zone)
    refs = {r for r, row in a['records'].items() if start <= row['at'] < end}
    cur = {a['current'][a['records'][r]['key']] for r in refs if a['records'][r]['key'] in a['current']}; children = []
    if level != 'day':
        cl = LEVELS[LEVELS.index(level) - 1]
        for clb in sorted({label_at(cl, a['records'][r]['at'], zone) for r in refs}):
            if not period_current(a, cl, clb, zone, now): return dict(status='pending_dependencies', dependencies=[dict(level=cl, period=clb)])
            c = a['periods'][f'{cl}:{clb}']
            children.append(dict(level=cl, period=clb, digest=c['digest'], sections=c['sections'], evidence=c['evidence'], source_refs=[r for r in c['source_refs'] if r in refs]))
    sources = sources_for(a, refs | cur)
    for r, row in sources.items(): row['context_only'] = r not in refs
    return dict(status='ready' if refs else 'no_sources', level=level, period=label, timezone=zone, start=start, end=end,
                closed=now >= end, revision=a['revision'], sources=sources, current_refs=sorted(cur), children=children)

def model_material(snap):
    if not snap.get('children'): return snap['sources'], set(snap['current_refs']), {}
    units, exp, covered, perm = {}, {}, set(), set(snap['sources'])
    in_p, cur_l = {r for r, row in snap['sources'].items() if not row.get('context_only')}, set(snap['current_refs'])
    for ch in snap['children']:
        for sec, claims in ch['sections'].items():
            for i, cl in enumerate(claims):
                lvs = set(cl['refs'])
                if not lvs or not lvs <= perm or (sec != 'Facts' and not lvs <= in_p): continue
                ref = f"lower-{ch['level']}-{ch['period']}-{sec}-{i}"; keys = {snap['sources'][l]['key'] for l in lvs}
                units[ref] = dict(text=cl['text'], key=next(iter(keys)) if len(keys) == 1 else ref, kind='unfinished' if sec == 'Open Loops' else 'experience',
                                  at=min(snap['sources'][l]['at'] for l in lvs), source_kind='interpreted', current=lvs <= cur_l, context_only=not bool(lvs & in_p))
                exp[ref] = dict(refs=cl['refs'], quotes=cl['quotes']); covered |= lvs
        for l in ch['source_refs']:
            if l not in covered:
                ref = 'clipped-' + l; units[ref] = dict(snap['sources'][l]); exp[ref] = dict(refs=[l], quotes=[dict(ref=l, quote=units[ref]['text'])]); covered.add(l)
    rep_cur = {l for v in exp.values() if set(v['refs']) <= cur_l for l in v['refs']}
    for l in sorted((perm - covered) | (cur_l - rep_cur), key=lambda x: (snap['sources'][x]['at'], x)):
        ref = 'current-' + l; units[ref] = dict(snap['sources'][l]); exp[ref] = dict(refs=[l], quotes=[dict(ref=l, quote=units[ref]['text'])])
    return units, {r for r, v in exp.items() if set(v['refs']) <= cur_l}, exp

def expand_summary(gen, exp):
    if not exp: return gen
    for claims in gen['sections'].values():
        for cl in claims:
            refs, quotes = set(), []
            for r in cl['refs']:
                refs.update(exp[r]['refs'])
                for q in exp[r]['quotes']:
                    if q not in quotes: quotes.append(q)
            cl.update(refs=sorted(refs), quotes=quotes)
    gen['lineage'] = dict(semantic=gen.get('lineage', {}), lower_layers=exp)
    return gen

def summary(p, level, label, zone):
    span(level, label, zone); a = ensure(p); it = a['periods'].get(f'{level}:{label}')
    return dict(status='not_generated', level=level, period=label, revision=a['revision']) if not it or it['timezone'] != zone else dict(status='ready', summary=it, markdown=render(it))

def render(it):
    lines = [f"# {it.get('level', 'topic')} {it.get('period', '')}", '', f"Method: {it['method']}", f"Revision: {it['revision']}", '']
    for sec, claims in it['sections'].items():
        lines.extend([f'## {sec}', '', *([f"- {format_text(c['text'])} [{', '.join(c['refs'])}]" for c in claims] or ['无已核验的相关资料。']), ''])
    return '\n'.join(lines)

def format_text(v):
    parts = re.split(r'(```[\s\S]*?```|`[^`\n]+`|https?://[^\s<>]+)', v)
    for i in range(0, len(parts), 2):
        pr = re.sub(r'([A-Za-z0-9])([\u4e00-\u9fff])', r'\1 \2', re.sub(r'([\u4e00-\u9fff])([A-Za-z0-9])', r'\1 \2', parts[i].replace('—', '--')))
        for s, t in [(',', '，'), (':', '：'), (';', '；'), ('!', '！'), ('?', '？')]:
            pr = re.sub(re.escape(s) + r'(?=[\u4e00-\u9fff])', t, re.sub(r'(?<=[\u4e00-\u9fff])' + re.escape(s), t, pr))
        parts[i] = re.sub(r'(?<=[\u4e00-\u9fff])\.(?=\s|$)', '。', pr)
    return ''.join(parts)

def due(p, zone, now):
    a = ensure(p)
    for lv in LEVELS:
        for lb in sorted({label_at(lv, r['at'], zone) for r in a['records'].values()}):
            if not period_current(a, lv, lb, zone, now): yield lv, lb

def topic_update(p, key, operation, evidence, now):
    a = ensure(p); rows = [r for r in a['records'].values() if r['key'] == key]
    if not rows: raise ValueError('topic_not_found')
    it = a['topics'].setdefault(key, dict(state='staging', first=min(r['at'] for r in rows), last=max(r['at'] for r in rows), episodes=[]))
    if operation == 'activate':
        if it['state'] == 'archived': raise ValueError('topic_requires_reopen')
        it.update(state='active', activation_reason='explicit_authorization')
    elif operation == 'archive':
        if it['state'] == 'archived': return
        append(a, key, dict(text=evidence, kind='experience', updated_at=now), 'topic_archive', current=False)
        it.update(state='archived', archived_at=now, archive_reason=evidence, new_material=False); it.pop('review', None)
    elif operation == 'reopen':
        if it['state'] != 'archived': raise ValueError('topic_not_archived')
        if len(it['episodes']) >= 20: raise ValueError('topic_episode_capacity')
        it['episodes'].append(dict({k: it[k] for k in ('archived_at', 'archive_reason', 'review') if k in it}, review_status='ready' if 'review' in it else 'not_generated'))
        for f in ('archived_at', 'archive_reason', 'review', 'new_material'): it.pop(f, None)
        it.update(state='active', activation_reason='explicit_reopen', last=now)
    else: raise ValueError('invalid_topic_operation')
    a['revision'] += 1; a['periods'], a['failures'] = {}, {}
    for t in a['topics'].values(): rebase_reviews(t, a['revision'])

def rebase_reviews(topic, rev):
    for c in [topic, *topic['episodes']]:
        if 'review' in c: c['review']['revision'] = rev; c['review']['digest'] = digest({k: v for k, v in c['review'].items() if k != 'digest'})

def topic(p, key, now):
    a = ensure(p)
    if key not in a['topics']: return dict(status='not_found')
    it = a['topics'][key]; refs = [r for r, row in a['records'].items() if row['key'] == key and row['at'] <= it.get('archived_at', now)]
    return dict(status='ready', key=key, **it, occurrences=sum(a['records'][r]['action'] != 'topic_archive' for r in refs), sources=sources_for(a, refs),
                needs_review=it['state'] != 'archived' and now - it['last'] >= 90 * 86400, note='归档冻结当时资料；新资料需明确重新开启。闲置只标记待核对，不未经授权联系用户。')
