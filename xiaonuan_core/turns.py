"""Shared foreground contract for verified host hooks and local sessions."""
import json
from pathlib import Path
import subprocess

from . import companion, growth, soul, state

VERSION = 1


def analyze(text, *, node='node'):
    if not isinstance(text, str) or not text.strip() or len(text) > 200000:
        raise ValueError('invalid_turn')
    result = subprocess.run([node, str(Path(__file__).with_name('analyze.mjs'))],
                            input=json.dumps({'text': text}), capture_output=True,
                            encoding='utf-8', timeout=8, check=True)
    analysis = json.loads(result.stdout)
    soul.validate_vector(analysis['pad_vector'])
    if not all(key in analysis for key in ('intent_type', 'intervention', 'risk_level')):
        raise ValueError('incomplete_analysis')
    return analysis


def prepare(root, owner, turn, text, history, analysis, traits, now, *, managed, local):
    """Read one coherent identity snapshot after the adapter has verified the caller."""
    with state.locked(root, owner, existing=managed) as path:
        current = state.read(path)
        replay = bool(turn and turn in current.get('completed_turns', []))
        if replay and local:
            raise ValueError('duplicate_turn')
        _, context = soul.plan_turn(current, analysis, traits, now)
        context['companion'] = companion.context(current, text, history, analysis['intent_type'],
                                                  analysis.get('response_need'), local=local)
    if managed:
        context.update(growth.context(root, owner, analysis))
    return context, replay


def finish(root, owner, turn, analysis, traits, now, *, managed):
    return state.commit(root, owner, turn, analysis, traits, now, existing=managed)
