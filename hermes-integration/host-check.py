"""Read official Hermes source contracts with AST; no imports, installation or credentials."""
import argparse
import ast
import hashlib
import json
from pathlib import Path

FILES = {
    'context': 'hermes_cli/plugins_context.py', 'llm': 'agent/plugin_llm.py',
    'session': 'gateway/session_context.py', 'finalizer': 'agent/turn_finalizer.py',
    'send': 'gateway/outbound/send.py', 'web': 'tools/web_tools.py', 'x': 'tools/x_search_tool.py',
}
SNAPSHOTS = {
    'context': 'hermes_cli_plugins_context.py', 'llm': 'agent_plugin_llm.py',
    'session': 'hermes-gateway_session_context.py', 'finalizer': 'hermes-agent_turn_finalizer.py',
    'send': 'gateway_outbound_send.py', 'web': 'tools_web_tools.py', 'x': 'tools_x_search_tool.py',
}


def check(root, snapshots=False, coding=False, memory=False):
    rows, trees, texts = [], {}, {}
    for key, relative in (SNAPSHOTS if snapshots else FILES).items():
        path = root / relative
        source_file = FILES[key]
        if key == 'context' and not path.is_file():
            path = root / ('hermes_cli_plugins.py' if snapshots else 'hermes_cli/plugins.py')
            source_file = 'hermes_cli/plugins.py'
        if key == 'send' and not path.is_file():
            path = root / ('tools_send_message_tool.py' if snapshots else 'tools/send_message_tool.py')
            source_file = 'tools/send_message_tool.py'
        if not path.is_file(): raise ValueError('missing_source:' + FILES[key])
        raw = path.read_bytes(); text = raw.decode()
        trees[key] = ast.parse(text); texts[key] = text
        rows.append(dict(file=source_file, sha256=hashlib.sha256(raw).hexdigest()))
    functions = lambda key, name: [n for n in ast.walk(trees[key]) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name]
    required = [('context', 'register_tool'), ('context', 'register_hook'), ('context', 'on_unload'),
                ('context', 'dispatch_tool'), ('context', 'inject_message'), ('llm', 'complete'),
                ('session', 'bound_session_key'), ('session', 'get_session_env'), ('send', 'send_message_tool')]
    checks = {f'{k}.{n}': bool(functions(k, n)) for k, n in required}
    complete = functions('llm', 'complete')
    arguments = {a.arg for n in complete for a in n.args.kwonlyargs + n.args.args}
    checks['llm.parameters'] = {'messages', 'provider', 'model', 'timeout', 'max_tokens', 'purpose'} <= arguments
    if memory:
        checks['memory.auxiliary_task'] = bool(functions('context', 'register_auxiliary_task'))
        checks['memory.llm_task_parameter'] = 'task' in arguments
    checks['llm.trust_error'] = any(isinstance(n, ast.ClassDef) and n.name == 'PluginLlmTrustError'
                                  for n in ast.walk(trees['llm']))
    hooks = [n for n in ast.walk(trees['finalizer']) if isinstance(n, ast.Call) and n.args and
             isinstance(n.args[0], ast.Constant) and n.args[0].value == 'post_llm_call']
    checks['post_hook.fields'] = any({'session_id', 'turn_id', 'user_message', 'assistant_response', 'platform'} <= {k.arg for k in n.keywords} for n in hooks)
    end_hooks = [n for n in ast.walk(trees['finalizer']) if isinstance(n, ast.Call) and n.args and
                 isinstance(n.args[0], ast.Constant) and n.args[0].value == 'on_session_end']
    checks['end_hook.fields'] = any({'session_id', 'turn_id'} <= {k.arg for k in n.keywords} for n in end_hooks)
    checks['send.retains_authorization'] = '_authorize_relay_target(' in texts['send']
    checks['web.parameters'] = all(x in texts['web'] for x in ['char_limit', 'urls', 'limit', 'query'])
    checks['x.filters'] = all(x in texts['x'] for x in ['allowed_x_handles', 'citations', 'degraded'])
    checks['usage.fields'] = all(x in texts['llm'] for x in ['cost_usd', 'input_tokens', 'output_tokens', 'provider', 'model'])
    if coding:
        path = root / ('terminal_tool.py' if snapshots else 'tools/terminal_tool.py')
        raw = path.read_bytes()
        tree = ast.parse(raw.decode())
        rows.append(dict(file='tools/terminal_tool.py', sha256=hashlib.sha256(raw).hexdigest()))
        functions = {n.name: n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
        checks['coding.backend_resolver'] = '_get_env_config' in functions and 'env_type' in raw.decode()
        terminal = functions.get('terminal_tool')
        checks['coding.terminal_parameters'] = bool(terminal) and {
            'command', 'workdir', 'background', 'pty', 'notify_on_complete'
        } <= {a.arg for a in terminal.args.args + terminal.args.kwonlyargs}
    return dict(ok=all(checks.values()), mode='static_source_contract', checks=checks, files=rows,
                limitation='Source shape only; does not verify credentials, platform delivery or model quality.')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument('--source', type=Path); group.add_argument('--snapshot', type=Path)
    p.add_argument('--coding', action='store_true', help='Also check co-located terminal preparation contracts')
    p.add_argument('--memory', action='store_true', help='Also check private summary auxiliary-task contracts')
    args = p.parse_args()
    try:
        result = check(args.source or args.snapshot, bool(args.snapshot), args.coding, args.memory)
        print(json.dumps(result, indent=2)); raise SystemExit(0 if result['ok'] else 1)
    except (ValueError, OSError, SyntaxError) as exc:
        print(json.dumps(dict(ok=False, error=type(exc).__name__, action='Use a complete official source checkout and compatible Python parser.')))
        raise SystemExit(1)
