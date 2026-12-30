"""Private, revisioned memory projections. The companion state is the sole writer."""
from datetime import date, datetime, timedelta
import hashlib
import json
import math
import re
from zoneinfo import ZoneInfo

MAX_RECORDS = 20000
MAX_PERIODS = 12000
MAX_TOPICS = 100
LEVELS = ('day', 'week', 'month', 'year')
PROFILE_FIELDS = {
    'basic': {'name', 'nickname', 'age', 'city', 'occupation', 'preferences', 'family', 'finance', 'learning', 'goals', 'timezone'},
    'health': {'height', 'weight', 'body_fat', 'allergies', 'medications', 'exercise', 'diet', 'checkup'},
}


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     allow_nan=False).encode()).hexdigest()


def finite(value):
    return type(value) in (int, float) and math.isfinite(value) and 0 <= value <= 32503680000


def text(value, limit=500):
    if not isinstance(value, str) or not value.strip() or len(value) > limit or '\0' in value:
        raise ValueError('invalid_archive_text')
    return value


def empty():
    return dict(version=1, revision=0, sequence=0, records={}, current={}, periods={}, topics={}, failures={})


def validate(a):
    if not isinstance(a, dict) or set(a) != set(empty()) or type(a['version']) is not int or a['version'] != 1:
        raise ValueError('invalid_memory_archive')
    if any(type(a[k]) is not int or a[k] < 0 for k in ('revision', 'sequence')):
        raise ValueError('invalid_archive_revision')
    for key, limit in [('records', MAX_RECORDS), ('current', 100), ('periods', MAX_PERIODS), ('topics', MAX_TOPICS), ('failures', MAX_PERIODS + MAX_TOPICS)]:
        if not isinstance(a[key], dict) or len(a[key]) > limit:
            raise ValueError('archive_capacity_or_corruption')
    for ref, row in a['records'].items():
        if not re.fullmatch(r'source-[1-9][0-9]*', ref):
            raise ValueError('invalid_source_ref')
        if int(ref[7:]) > a['sequence']:
            raise ValueError('invalid_source_sequence')
        required = {'key', 'text', 'kind', 'at', 'action', 'source_kind'}
        if not isinstance(row, dict) or not required <= set(row) or set(row) - required - {'projection', 'response_need'}:
            raise ValueError('invalid_archive_source')
        text(row['key'], 80); text(row['text'])
        if row['kind'] not in {'experience', 'preference', 'unfinished'} or not finite(row['at']):
            raise ValueError('invalid_archive_source')
        if row['source_kind'] not in {'reported', 'legacy_authorized'} or row['action'] not in {'remember', 'correct', 'undo', 'migration', 'topic_archive'}:
            raise ValueError('invalid_archive_provenance')
        if 'projection' in row:
            validate_projection(row['projection'], row['text'])
        if 'response_need' in row and row['response_need'] not in {'auto', 'listen', 'comfort', 'advice', 'action'}:
            raise ValueError('invalid_response_preference')
    for key, ref in a['current'].items():
        if ref not in a['records'] or a['records'][ref]['key'] != key:
            raise ValueError('invalid_current_fact')
    for key, failure in a['failures'].items():
        if (not isinstance(key, str) or not isinstance(failure, dict)
                or set(failure) != {'attempts', 'error', 'at'}
                or type(failure['attempts']) is not int or not 1 <= failure['attempts'] <= 3
                or not finite(failure['at']) or not isinstance(failure['error'], str)
                or not re.fullmatch(r'[A-Za-z0-9_]{1,80}', failure['error'])):
            raise ValueError('invalid_memory_failure')
    for key, item in a['periods'].items():
        if not isinstance(item, dict) or item.get('revision') != a['revision']:
            raise ValueError('invalid_period_revision')
        if key != item.get('level', '') + ':' + item.get('period', ''):
            raise ValueError('invalid_period_key')
        span(item['level'], item['period'], item.get('timezone'))
        validate_item(item, a)
    for key, item in a['topics'].items():
        text(key, 80)
        if not isinstance(item, dict) or item.get('state') not in {'staging', 'active', 'archived'}:
            raise ValueError('invalid_topic_state')
        if not finite(item.get('first')) or not finite(item.get('last')):
            raise ValueError('invalid_topic_time')
        if not isinstance(item.get('episodes'), list) or len(item['episodes']) > 20:
            raise ValueError('invalid_topic_episodes')
        if 'review' in item:
            validate_item(item['review'], a)
        for episode in item['episodes']:
            if (not isinstance(episode, dict) or set(episode) - {'archived_at', 'archive_reason', 'review', 'review_status'}
                    or not finite(episode.get('archived_at'))):
                raise ValueError('invalid_topic_episode')
            text(episode.get('archive_reason'))
            if episode.get('review_status', 'not_generated') not in {'ready', 'not_generated', 'invalidated'}:
                raise ValueError('invalid_topic_review_status')
            if 'review' in episode: validate_item(episode['review'], a)
    return a


def validate_item(item, a):
    if (not isinstance(item, dict) or item.get('method') != 'semantic_evidence_reviewed'
            or item.get('revision') != a['revision'] or type(item.get('closed')) is not bool
            or not finite(item.get('generated_at')) or not isinstance(item.get('evidence'), dict)
            or not isinstance(item.get('source_refs'), list) or not item['source_refs']
            or len(set(item['source_refs'])) != len(item['source_refs'])
            or set(item['source_refs']) != set(item['evidence'])
            or not set(item['source_refs']) <= set(a['records'])):
        raise ValueError('invalid_period_summary')
    if item.get('digest') != digest({k: v for k, v in item.items() if k != 'digest'}):
        raise ValueError('invalid_summary_digest')
    for ref, row in item['evidence'].items():
        if not isinstance(row, dict) or any(row.get(k) != v for k, v in a['records'][ref].items()):
            raise ValueError('invalid_summary_evidence')
    # This import is lazy so reading legacy facts never needs a model module.
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location('xiaonuan_archive_semantic', Path(__file__).with_name('semantic.py'))
    semantic = importlib.util.module_from_spec(spec); spec.loader.exec_module(semantic)
    current = set(a['current'].values()) & set(item['evidence'])
    semantic.validate_summary({'sections': item.get('sections')}, item['evidence'], current, timezone=item['timezone'])


def ensure(p):
    if 'archive' not in p:
        a = empty()
        for key, row in sorted(p['memories'].items(), key=lambda item: (item[1]['updated_at'], item[0])):
            append(a, key, row, 'migration')
            a['topics'][key] = dict(state='staging', first=row['updated_at'], last=row['updated_at'], episodes=[])
        p['archive'] = a
    return validate(p['archive'])


def validate_projection(value, evidence):
    if (not isinstance(value, dict) or set(value) != {'section', 'field', 'value'}
            or value.get('section') not in PROFILE_FIELDS
            or value.get('field') not in PROFILE_FIELDS[value['section']]
            or text(value.get('value'), 200) not in evidence):
        raise ValueError('invalid_profile_projection')
    return value


def append(a, key, row, action, current=True, metadata=None):
    if len(a['records']) >= MAX_RECORDS:
        raise ValueError('archive_full_export_required')
    a['sequence'] += 1
    ref = 'source-' + str(a['sequence'])
    a['records'][ref] = dict(key=key, text=row['text'], kind=row['kind'], at=row['updated_at'],
                             action=action, source_kind='legacy_authorized' if action == 'migration' else 'reported')
    if metadata:
        a['records'][ref].update(metadata)
    if current:
        a['current'][key] = ref
    return ref


def changed(p, action, key, now, metadata=None):
    a = ensure(p)
    if action in {'remember', 'correct', 'undo'}:
        if action == 'undo':
            previous = [row for row in a['records'].values() if row['key'] == key
                        and row['text'] == p['memories'][key]['text'] and row['kind'] == p['memories'][key]['kind']]
            metadata = {k: previous[-1][k] for k in ('projection', 'response_need') if previous and k in previous[-1]}
        append(a, key, p['memories'][key], action, metadata=metadata)
        a['records'][a['current'][key]]['at'] = now
        topic = a['topics'].setdefault(key, dict(state='staging', first=now, last=now, episodes=[]))
        if topic['state'] == 'archived':
            topic['new_material'] = True
        else:
            topic['last'] = now
            count = sum(row['key'] == key and row['action'] != 'topic_archive' for row in a['records'].values())
            if count >= 3 and now - topic['first'] > 2 * 86400:
                topic.update(state='active', activation_reason='three_reports_over_two_days')
    elif action == 'forget':
        a['records'] = {ref: row for ref, row in a['records'].items() if row['key'] != key}
        a['current'].pop(key, None)
        a['topics'].pop(key, None)
    elif action == 'forget_all':
        # Keep the monotonic generation: results already in flight can never
        # match a later archive even after deleting every source.
        a.update(records={}, current={}, periods={}, topics={})
    else:
        return
    a['revision'] += 1
    a['failures'] = {}
    # Every summary can mention current facts. Invalidate atomically rather
    # than attempting unreliable string redaction of semantic paraphrases.
    a['periods'] = {}
    for topic_key, topic in a['topics'].items():
        if topic_key == key or action == 'forget_all':
            topic.pop('review', None)
            for episode in topic['episodes']:
                if episode.pop('review', None) is not None: episode['review_status'] = 'invalidated'
        else:
            rebase_reviews(topic, a['revision'])
    validate(a)


def documents(p, offset=0, limit=50):
    a = ensure(p)
    refs = sorted(a['records'], key=lambda ref: (a['records'][ref]['at'], ref))
    selected = refs[offset:offset + limit]
    included = set(selected) | set(a['current'].values())
    sources = {ref: dict(a['records'][ref], current=ref == a['current'].get(a['records'][ref]['key'])) for ref in included}
    dialogue = [dict(ref=ref, **sources[ref]) for ref in selected]
    facts = [dict(key=key, ref=ref, **{k: a['records'][ref][k] for k in ('text', 'kind', 'at', 'source_kind')})
             for key, ref in sorted(a['current'].items())]
    return dict(revision=a['revision'], documents={
        'Dialogue': dialogue, 'Events': [row for row in dialogue if row['kind'] != 'preference'],
        'Facts': facts, 'Open Loops': [row for row in facts if row['kind'] == 'unfinished']},
        sources=sources, total=len(refs), offset=offset, next_offset=offset + limit if offset + limit < len(refs) else None,
        note='Dialogue 是授权保存的原话片段，不是完整聊天；Events 是用户报告，Facts 是当前版本，Open Loops 是明确未完成事项。')


def profile_view(p):
    a = ensure(p)
    result = dict(basic={}, health={}, revision=a['revision'])
    for key, ref in a['current'].items():
        row = a['records'][ref]
        if 'projection' not in row: continue
        value = row['projection']
        target = result[value['section']]
        existing = target.get(value['field'])
        if existing is None or (row['at'], int(ref[7:])) > (existing['at'], int(existing['ref'][7:])):
            target[value['field']] = dict(value=value['value'], ref=ref, key=key, at=row['at'], source_kind=row['source_kind'])
    return result


def span(level, label, zone='Asia/Shanghai'):
    tz = ZoneInfo(text(zone, 80))
    if level not in LEVELS or not isinstance(label, str):
        raise ValueError('invalid_period')
    if level == 'day' and re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', label):
        start = date.fromisoformat(label); end = start + timedelta(days=1)
    elif level == 'week' and re.fullmatch(r'[0-9]{4}-W[0-9]{2}', label):
        start = date.fromisocalendar(int(label[:4]), int(label[-2:]), 1); end = start + timedelta(days=7)
    elif level == 'month' and re.fullmatch(r'[0-9]{4}-[0-9]{2}', label):
        year, month = map(int, label.split('-'))
        start = date(year, month, 1); end = date(year + (month == 12), month % 12 + 1, 1)
    elif level == 'year' and re.fullmatch(r'[0-9]{4}', label):
        start = date(int(label), 1, 1); end = date(int(label) + 1, 1, 1)
    else:
        raise ValueError('invalid_period')
    return (datetime.combine(start, datetime.min.time(), tz).timestamp(),
            datetime.combine(end, datetime.min.time(), tz).timestamp())


def label_at(level, stamp, zone):
    local = datetime.fromtimestamp(stamp, ZoneInfo(zone))
    if level == 'week':
        iso = local.isocalendar(); return f'{iso[0]:04d}-W{iso[1]:02d}'
    return local.strftime({'day': '%Y-%m-%d', 'month': '%Y-%m', 'year': '%Y'}[level])


def sources_for(a, refs):
    return {ref: dict(a['records'][ref], current=a['current'].get(a['records'][ref]['key']) == ref)
            for ref in sorted(refs, key=lambda ref: (a['records'][ref]['at'], ref))}


def period_current(a, level, label, zone, now):
    item = a['periods'].get(level + ':' + label)
    if not item or item['timezone'] != zone or item['revision'] != a['revision']:
        return False
    if item['closed'] != (now >= span(level, label, zone)[1]):
        return False
    for link in item['children']:
        if level == 'day' or link['level'] != LEVELS[LEVELS.index(level) - 1]:
            raise ValueError('invalid_summary_child_level')
        if not period_current(a, link['level'], link['period'], zone, now):
            return False
        if a['periods'][link['level'] + ':' + link['period']]['digest'] != link['digest']:
            return False
    return True


def save_period(a, key, item):
    a['periods'][key] = item
    # Once a child is replaced, no read may return a parent citing its old digest.
    for level in LEVELS[LEVELS.index(item['level']) + 1:]:
        for parent_key, parent in list(a['periods'].items()):
            if parent['level'] == level and any(
                    a['periods'].get(link['level'] + ':' + link['period'], {}).get('digest') != link['digest']
                    for link in parent['children']):
                del a['periods'][parent_key]


def material(p, level, label, zone, now):
    a = ensure(p)
    start, end = span(level, label, zone)
    refs = {ref for ref, row in a['records'].items() if start <= row['at'] < end}
    keys = {a['records'][ref]['key'] for ref in refs}
    current = {a['current'][key] for key in keys if key in a['current']}
    children = []
    if level != 'day':
        child_level = LEVELS[LEVELS.index(level) - 1]
        labels = sorted({label_at(child_level, a['records'][ref]['at'], zone) for ref in refs})
        for child_label in labels:
            child = a['periods'].get(child_level + ':' + child_label)
            if not period_current(a, child_level, child_label, zone, now):
                return dict(status='pending_dependencies', dependencies=[dict(level=child_level, period=child_label)])
            # Only the exact in-period structured provenance travels upwards.
            # Cross-month ISO weeks cannot leak out-of-month narrative.
            children.append(dict(level=child_level, period=child_label, digest=child['digest'],
                                 sections=child['sections'],
                                 evidence=child['evidence'],
                                 source_refs=[ref for ref in child['source_refs'] if ref in refs]))
    sources = sources_for(a, refs | current)
    for ref, row in sources.items():
        row['context_only'] = ref not in refs
    return dict(status='ready' if refs else 'no_sources', level=level, period=label, timezone=zone,
                start=start, end=end, closed=now >= end, revision=a['revision'], sources=sources,
                current_refs=sorted(current), children=children)


def model_material(snapshot):
    """Upper layers consume lower-layer claims, with exact calendar clipping."""
    if not snapshot.get('children'):
        return snapshot['sources'], set(snapshot['current_refs']), {}
    units, expansion = {}, {}
    permitted = set(snapshot['sources'])
    in_period = {ref for ref, row in snapshot['sources'].items() if not row.get('context_only')}
    covered = set()
    for child in snapshot['children']:
        for section, claims in child['sections'].items():
            for i, claim in enumerate(claims):
                leaves = set(claim['refs'])
                if not leaves or not leaves <= permitted: continue
                if section != 'Facts' and not leaves <= in_period: continue
                ref = f"lower-{child['level']}-{child['period']}-{section}-{i}"
                keys = {snapshot['sources'][leaf]['key'] for leaf in leaves}
                units[ref] = dict(text=claim['text'], key=next(iter(keys)) if len(keys) == 1 else ref, kind='unfinished' if section == 'Open Loops' else 'experience',
                                  at=min(snapshot['sources'][leaf]['at'] for leaf in leaves), source_kind='interpreted',
                                  current=leaves <= set(snapshot['current_refs']), context_only=not bool(leaves & in_period))
                expansion[ref] = dict(refs=claim['refs'], quotes=claim['quotes'])
                covered |= leaves
        # A cross-month claim may contain several dates and cannot be copied
        # wholesale. Use its lower-layer structured evidence for exact clipping.
        for leaf in child['source_refs']:
            if leaf not in covered:
                ref = 'clipped-' + leaf
                units[ref] = dict(snapshot['sources'][leaf])
                expansion[ref] = dict(refs=[leaf], quotes=[dict(ref=leaf, quote=units[ref]['text'])])
                covered.add(leaf)
    # A change narrative may cite both old and current versions. It is not a
    # current-only Fact, so retain a separate current anchor for upper layers.
    current_leaves = set(snapshot['current_refs'])
    represented_current = {leaf for value in expansion.values() if set(value['refs']) <= current_leaves
                           for leaf in value['refs']}
    supplemental = (permitted - covered) | (current_leaves - represented_current)
    for leaf in sorted(supplemental, key=lambda leaf: (snapshot['sources'][leaf]['at'], leaf)):
        ref = 'current-' + leaf
        units[ref] = dict(snapshot['sources'][leaf])
        expansion[ref] = dict(refs=[leaf], quotes=[dict(ref=leaf, quote=units[ref]['text'])])
    current = {ref for ref, value in expansion.items() if set(value['refs']) <= set(snapshot['current_refs'])}
    return units, current, expansion


def expand_summary(generated, expansion):
    if not expansion: return generated
    for claims in generated['sections'].values():
        for claim in claims:
            refs, quotes = set(), []
            for ref in claim['refs']:
                item = expansion[ref]
                refs.update(item['refs'])
                for quote in item['quotes']:
                    if quote not in quotes: quotes.append(quote)
            claim.update(refs=sorted(refs), quotes=quotes)
    generated['lineage'] = dict(semantic=generated.get('lineage', {}), lower_layers=expansion)
    return generated


def summary(p, level, label, zone):
    span(level, label, zone)
    a = ensure(p)
    item = a['periods'].get(level + ':' + label)
    if not item or item['timezone'] != zone:
        return dict(status='not_generated', level=level, period=label, revision=a['revision'])
    return dict(status='ready', summary=item, markdown=render(item))


def render(item):
    lines = ['# ' + item.get('level', 'topic') + ' ' + item.get('period', ''), '',
             'Method: ' + item['method'], 'Revision: ' + str(item['revision']), '']
    for section, claims in item['sections'].items():
        lines.extend(['## ' + section, ''])
        lines.extend('- ' + format_text(claim['text']) + ' [' + ', '.join(claim['refs']) + ']' for claim in claims)
        if not claims: lines.append('无已核验的相关资料。')
        lines.append('')
    return '\n'.join(lines)


def format_text(value):
    """Normalize generated Chinese prose while preserving quoted evidence/code."""
    parts = re.split(r'(```[\s\S]*?```|`[^`\n]+`|https?://[^\s<>]+)', value)
    for i in range(0, len(parts), 2):
        prose = parts[i].replace('—', '--')
        prose = re.sub(r'([\u4e00-\u9fff])([A-Za-z0-9])', r'\1 \2', prose)
        prose = re.sub(r'([A-Za-z0-9])([\u4e00-\u9fff])', r'\1 \2', prose)
        for source, target in [(',', '，'), (':', '：'), (';', '；'), ('!', '！'), ('?', '？')]:
            prose = re.sub(r'(?<=[\u4e00-\u9fff])' + re.escape(source), target, prose)
            prose = re.sub(re.escape(source) + r'(?=[\u4e00-\u9fff])', target, prose)
        prose = re.sub(r'(?<=[\u4e00-\u9fff])\.(?=\s|$)', '。', prose)
        parts[i] = prose
    return ''.join(parts)


def due(p, zone, now):
    a = ensure(p)
    for level in LEVELS:
        labels = sorted({label_at(level, row['at'], zone) for row in a['records'].values()})
        for label in labels:
            if not period_current(a, level, label, zone, now):
                yield level, label


def topic_update(p, key, operation, evidence, now):
    a = ensure(p)
    rows = [row for row in a['records'].values() if row['key'] == key]
    if not rows: raise ValueError('topic_not_found')
    item = a['topics'].setdefault(key, dict(state='staging', first=min(row['at'] for row in rows),
                                           last=max(row['at'] for row in rows), episodes=[]))
    if operation == 'activate':
        if item['state'] == 'archived': raise ValueError('topic_requires_reopen')
        item.update(state='active', activation_reason='explicit_authorization')
    elif operation == 'archive':
        if item['state'] == 'archived': return
        append(a, key, dict(text=evidence, kind='experience', updated_at=now), 'topic_archive', current=False)
        item.update(state='archived', archived_at=now, archive_reason=evidence, new_material=False)
        item.pop('review', None)
    elif operation == 'reopen':
        if item['state'] != 'archived': raise ValueError('topic_not_archived')
        if len(item['episodes']) >= 20: raise ValueError('topic_episode_capacity')
        item['episodes'].append(dict({k: item[k] for k in ('archived_at', 'archive_reason', 'review') if k in item},
                                     review_status='ready' if 'review' in item else 'not_generated'))
        for field in ('archived_at', 'archive_reason', 'review', 'new_material'):
            item.pop(field, None)
        item.update(state='active', activation_reason='explicit_reopen', last=now)
    else: raise ValueError('invalid_topic_operation')
    a['revision'] += 1
    a['periods'] = {}
    a['failures'] = {}
    # Metadata changes do not alter the cited facts. Retain the frozen review
    # and refresh its generation guard; actual fact changes invalidate it.
    for topic in a['topics'].values():
        rebase_reviews(topic, a['revision'])


def rebase_reviews(topic, revision):
    for container in [topic, *topic['episodes']]:
        if 'review' in container:
            review = container['review']
            review['revision'] = revision
            review['digest'] = digest({k: v for k, v in review.items() if k != 'digest'})


def topic(p, key, now):
    a = ensure(p)
    if key not in a['topics']:
        return dict(status='not_found')
    item = a['topics'][key]
    cutoff = item.get('archived_at', now)
    refs = [ref for ref, row in a['records'].items() if row['key'] == key and row['at'] <= cutoff]
    return dict(status='ready', key=key, **item, occurrences=sum(a['records'][ref]['action'] != 'topic_archive' for ref in refs), sources=sources_for(a, refs),
                needs_review=item['state'] != 'archived' and now - item['last'] >= 90 * 86400,
                note='归档冻结当时资料；新资料需明确重新开启。闲置只标记待核对，不未经授权联系用户。')
