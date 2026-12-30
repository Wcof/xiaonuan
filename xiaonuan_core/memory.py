"""Bounded lexical recall and reversible fact revisions; no external database."""
import json
import math
import re
import time


NEEDS = {
    'listen': '先倾听和复述具体感受，不急着分析或给建议。',
    'comfort': '简短安慰并回应具体处境，不重复万能安慰句。',
    'advice': '先确认目标，提供少量可选建议，保留用户决定权。',
    'action': '直接完成任务，情绪回应不得挤占实际结果。',
    'auto': '结合最近对话理解当前需要；不确定时只问一个简短问题。',
}


def response_context(p, text, recent, intent, response_need=None):
    need = 'action' if intent == 'task' else p['need']
    if response_need in NEEDS:
        need = response_need
    # Only explicit continuation may borrow topics, and only from the user's latest
    # prior message. Assistant guesses and older topics must not establish facts.
    topics = []
    if re.search(r'(?:那|这)(?:件事|个事|个结果)|(?:上次|刚才|之前)(?:说|聊|提)|后来(?:呢|怎么样)', text):
        previous = next((r['content'] for r in reversed(recent)
                         if r['role'] == 'user' and r['content'] != text[-800:]), '')
        topics = [k for k in p['memories'] if k in previous]
    memories, _ = recall(p['memories'], text, topics)
    return need, topics, memories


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
