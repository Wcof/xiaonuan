"""Read official Hermes source contracts with AST; no imports, installation or credentials."""
import argparse, ast, hashlib, json
from pathlib import Path

FILES = {'context': 'hermes_cli/plugins_context.py', 'llm': 'agent/plugin_llm.py', 'session': 'gateway/session_context.py',
         'finalizer': 'agent/turn_finalizer.py', 'send': 'gateway/outbound/send.py', 'web': 'tools/web_tools.py', 'x': 'tools/x_search_tool.py'}
SNAPSHOTS = {'context': 'hermes_cli_plugins_context.py', 'llm': 'agent_plugin_llm.py', 'session': 'hermes-gateway_session_context.py',
             'finalizer': 'hermes-agent_turn_finalizer.py', 'send': 'gateway_outbound_send.py', 'web': 'tools_web_tools.py', 'x': 'tools_x_search_tool.py'}

def check(root, snapshots=False, coding=False, memory=False):
    rows, trees, texts = [], {}, {}
    for k, rel in (SNAPSHOTS if snapshots else FILES).items():
        path, src = root / rel, FILES[k]
        if k == 'context' and not path.is_file(): path, src = root / ('hermes_cli_plugins.py' if snapshots else 'hermes_cli/plugins.py'), 'hermes_cli/plugins.py'
        if k == 'send' and not path.is_file(): path, src = root / ('tools_send_message_tool.py' if snapshots else 'tools/send_message_tool.py'), 'tools/send_message_tool.py'
        if not path.is_file(): raise ValueError('missing_source:' + FILES[k])
        raw = path.read_bytes(); text = raw.decode(); trees[k], texts[k] = ast.parse(text), text
        rows.append(dict(file=src, sha256=hashlib.sha256(raw).hexdigest()))
    fns = lambda k, n: [nd for nd in ast.walk(trees[k]) if isinstance(nd, (ast.FunctionDef, ast.AsyncFunctionDef)) and nd.name == n]
    checks = {f'{k}.{n}': bool(fns(k, n)) for k, n in [('context', 'register_tool'), ('context', 'register_hook'), ('context', 'on_unload'),
              ('context', 'dispatch_tool'), ('context', 'inject_message'), ('llm', 'complete'), ('session', 'bound_session_key'), ('session', 'get_session_env'), ('send', 'send_message_tool')]}
    args = {a.arg for nd in fns('llm', 'complete') for a in nd.args.kwonlyargs + nd.args.args}
    checks['llm.parameters'] = {'messages', 'timeout', 'purpose'} <= args
    if memory: checks.update({'memory.auxiliary_task': bool(fns('context', 'register_auxiliary_task')), 'memory.llm_task_parameter': 'task' in args})
    checks['llm.trust_error'] = any(isinstance(nd, ast.ClassDef) and nd.name == 'PluginLlmTrustError' for nd in ast.walk(trees['llm']))
    calls = lambda h: [nd for nd in ast.walk(trees['finalizer']) if isinstance(nd, ast.Call) and nd.args and isinstance(nd.args[0], ast.Constant) and nd.args[0].value == h]
    checks['post_hook.fields'] = any({'session_id', 'turn_id', 'user_message', 'assistant_response', 'platform'} <= {kw.arg for kw in nd.keywords} for nd in calls('post_llm_call'))
    checks['end_hook.fields'] = any({'session_id', 'turn_id'} <= {kw.arg for kw in nd.keywords} for nd in calls('on_session_end'))
    checks['send.retains_authorization'] = '_authorize_relay_target(' in texts['send']
    checks['web.parameters'] = all(x in texts['web'] for x in ['char_limit', 'urls', 'limit', 'query'])
    checks['x.filters'] = all(x in texts['x'] for x in ['allowed_x_handles', 'citations', 'degraded'])
    if coding:
        raw = (root / ('terminal_tool.py' if snapshots else 'tools/terminal_tool.py')).read_bytes(); tree = ast.parse(raw.decode())
        rows.append(dict(file='tools/terminal_tool.py', sha256=hashlib.sha256(raw).hexdigest()))
        tfns = {nd.name: nd for nd in ast.walk(tree) if isinstance(nd, (ast.FunctionDef, ast.AsyncFunctionDef))}
        checks['coding.backend_resolver'] = '_get_env_config' in tfns and 'env_type' in raw.decode()
        term = tfns.get('terminal_tool')
        checks['coding.terminal_parameters'] = bool(term) and {'command', 'workdir', 'background', 'pty', 'notify_on_complete'} <= {a.arg for a in term.args.args + term.args.kwonlyargs}
    return dict(ok=all(checks.values()), mode='static_source_contract', checks=checks, files=rows, limitation='Source shape only; does not verify credentials, platform delivery or model quality.')

if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__); g = p.add_mutually_exclusive_group(required=True)
    g.add_argument('--source', type=Path); g.add_argument('--snapshot', type=Path)
    p.add_argument('--coding', action='store_true'); p.add_argument('--memory', action='store_true'); a = p.parse_args()
    try: res = check(a.source or a.snapshot, bool(a.snapshot), a.coding, a.memory); print(json.dumps(res, indent=2)); raise SystemExit(0 if res['ok'] else 1)
    except (ValueError, OSError, SyntaxError) as exc: print(json.dumps(dict(ok=False, error=type(exc).__name__, action='Use a complete official source checkout and compatible Python parser.'))); raise SystemExit(1)
