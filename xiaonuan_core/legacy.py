"""Read old installations without selecting a backend or importing financial data."""
import json


def policy(value, kind):
    if not isinstance(value, dict):
        return value
    discarded = {'provider', 'model', 'max_tokens', 'daily_budget_cny', 'usd_cny'}
    discarded.update({'prices', 'tool_costs'} if kind == 'life' else
                     {'input_cny_per_million', 'output_cny_per_million'})
    return {k: v for k, v in value.items() if k not in discarded}


def life_state(value):
    if isinstance(value, dict):
        unknown = value.pop('unknown_cost', False)
        if type(unknown) is not bool:
            raise ValueError('invalid_legacy_control')
        value.pop('spent_cny', None)
        if unknown:
            value.update(paused=True, last_error='tool_result_unknown')
    return value


def previous_jobs(root):
    # Carry over only operational status. Leave historical files untouched.
    path = root / 'memory-ledger.json'
    if path.is_symlink() or (path.exists() and path.stat().st_size > 64000):
        raise ValueError('invalid_legacy_status')
    if not path.exists():
        return dict(version=1, inflight=None, last_error=None, jobs=0, last_success=None)
    data = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(data, dict) or not {'version', 'inflight', 'last_error', 'jobs', 'last_success'} <= set(data):
        raise ValueError('invalid_legacy_status')
    result = {key: data[key] for key in ('version', 'inflight', 'last_error', 'jobs', 'last_success')}
    if result['inflight'] is not None:
        if not isinstance(result['inflight'], dict) or not {'id', 'at'} <= set(result['inflight']):
            raise ValueError('invalid_legacy_status')
        result['inflight'] = {key: result['inflight'][key] for key in ('id', 'at')}
        if result['last_error'] in (None, 'memory_cost_unknown'):
            result['last_error'] = 'memory_result_unknown'
    return result
