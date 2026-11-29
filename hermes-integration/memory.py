"""Bounded lexical recall and reversible fact revisions; no external database."""
import json
import math
import re
import time


def terms(text):
    text = text.lower()
    return set(re.findall(r'[a-z0-9_]{2,}', text)) | {
        text[m.start():m.start() + 2] for m in re.finditer(r'(?=[\u4e00-\u9fff]{2})', text)}


def recall(memories, query, topics=(), now=None, budget=800):
    now = time.time() if now is None else now
    query_terms = terms(query[-2000:])
    documents = {k: terms(k + ' ' + v['text']) for k, v in memories.items()}
    scored = []
    for key, item in memories.items():
        matches = query_terms & documents[key]
        relevance = sum(math.log(1 + (len(memories) + 1) /
                                 (1 + sum(t in d for d in documents.values()))) for t in matches)
        freshness = 1 if item['kind'] == 'preference' else 2 ** (-max(0, now - item['updated_at']) / (30 * 86400))
        explicit = key in query or key in topics
        score = (100 if key in query else 50 if key in topics else 0) + relevance * freshness
        scored.append((score, item['updated_at'], key, item, explicit or bool(matches) or item['kind'] == 'preference'))
    selected, explanations = [], []
    for score, _, key, item, matched in sorted(scored, key=lambda row: row[:3], reverse=True):
        row = dict(key=key, **item)
        reason = 'no_match'
        if matched:
            reason = 'count_limit' if len(selected) >= 6 else 'character_budget'
            if len(selected) < 6 and len(json.dumps(selected + [row], ensure_ascii=False)) <= budget:
                selected.append(row); reason = 'selected'
        explanations.append(dict(key=key, reason=reason, score=round(score, 3)))
    return selected, explanations


def revise(profile, key, replacement):
    history = profile.setdefault('history', {})
    if sum(len(v) for v in history.values()) >= 300:
        raise ValueError('Memory revision capacity reached; export before further corrections')
    history.setdefault(key, []).append(dict(profile['memories'][key]))
    profile['memories'][key] = replacement


def restore(profile, key):
    history = profile.get('history', {}).get(key, [])
    if not history:
        raise ValueError('No memory revision to restore')
    previous = history[-1]
    # Keep both values: repeated undo toggles without erasing the audit trail.
    revise(profile, key, dict(previous))
