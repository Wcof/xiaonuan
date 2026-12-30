"""Read one message from stdin. No host, credentials, memory access or state writes."""
import json
from pathlib import Path
import subprocess
import sys

from . import soul


def preview(request):
    if not isinstance(request, dict) or set(request) != {'text'}:
        raise ValueError('Expected only text')
    text = request['text']
    if not isinstance(text, str) or not text.strip() or len(text) > 200000:
        raise ValueError('Invalid text')
    result = subprocess.run(
        ['node', str(Path(__file__).with_name('analyze.mjs')), '--with-persona'],
        input=json.dumps(request), capture_output=True, encoding='utf-8', timeout=10, check=True)
    analysis = json.loads(result.stdout)
    ai = analysis.pop('ai')
    _, context = soul.plan_turn({'pad_vector': soul.BASELINE, 'timestamp': 0}, analysis, ai['traits'], 0)
    return {'system_prompt': soul.behavior_prompt(ai), 'xiaonuan_soul_context': context,
            'response_need': analysis['response_need'], 'intervention': analysis['intervention']}


if __name__ == '__main__':
    try:
        request = json.loads(sys.stdin.buffer.read().decode('utf-8'))
        sys.stdout.buffer.write((json.dumps(preview(request), ensure_ascii=False) + '\n').encode('utf-8'))
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
        sys.exit('Unable to preview turn. Check JSON input, core build and persona configuration.')
