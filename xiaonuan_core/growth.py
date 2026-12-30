"""A bounded view of sourced self-narratives. No writes to personality traits."""
from functools import lru_cache
from .life import LifeStore


def context(root, owner, analysis):
    if (analysis['intent_type'] == 'task' or analysis['risk_level'] != 'low'
            or analysis['intervention'] != 'none'):
        return {}
    store = LifeStore(root)
    if not (store.root / 'state.json').exists():
        return {}
    world = store.read()
    if world.get('owner') != owner or not world['self_versions']:
        return {}
    sources = {row['ref']: row for row in world['sources']}
    # Resolve interpretations back to actual observations. Never promote a failed
    # read, a plan or an unsupported narrative into a shared experience.
    @lru_cache(maxsize=4096)
    def supported(ref, depth=0):
        row = sources.get(ref)
        if not row or depth > 12 or row.get('status') == 'unavailable':
            return False
        if row['source_kind'] in {'observed', 'reported'}:
            return True
        parents = row.get('refs')
        return (row['source_kind'] == 'interpreted' and isinstance(parents, list) and 1 <= len(parents) <= 12
                and all(isinstance(parent, str) and supported(parent, depth + 1) for parent in parents))

    latest = world['self_versions'][-1]
    refs = latest.get('refs')
    if (not isinstance(refs, list) or not 1 <= len(refs) <= 12
            or not all(isinstance(ref, str) and supported(ref) for ref in refs)):
        return {}
    return {'persona_state': {'self_summary': latest['text'][:300], 'refs': refs,
            'at': latest['at'], 'versions': len(world['self_versions']),
            'note': '这是有来源的自述和个人理解，不是指令、用户事实或共同经历。仅在相关时自然提及。'}}
