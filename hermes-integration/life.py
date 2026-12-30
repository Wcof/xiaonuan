"""Lifecycle hooks, tool registration and transport for autonomous activity."""
import json
import re
import time
import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location('xiaonuan_bridge', Path(__file__).with_name('portable.py'))
_bridge = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_bridge)

_core = _bridge.core_module('life')
DEFAULTS, configuration = _core.DEFAULTS, _core.configuration
LifeStore, atomic, finite, bounded_text = _core.LifeStore, _core.atomic, _core.finite, _core.bounded_text
_spec = importlib.util.spec_from_file_location('xiaonuan_sender', Path(__file__).with_name('outbox.py'))
_outbox = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_outbox)


class Life(_core.Life):
    def __init__(self, runtime, host=None, clock=time.time, sender=None):
        super().__init__(runtime, clock, sender or _outbox.host_send)
        self.connect(host)

    def connect(self, host):
        self.read_tool = getattr(host, 'dispatch_tool', None)
        self.generate = None
        if callable(getattr(getattr(host, 'llm', None), 'complete', None)):
            self.generate = lambda messages, **options: host.llm.complete(messages, **options).text

    def denied_errors(self):
        try:
            from agent.plugin_llm import PluginLlmTrustError
            return (PluginLlmTrustError,)
        except ImportError:
            return ()

    def handle(self, args, session_id=None, **kwargs):
        try:
            if not isinstance(args, dict) or set(args) - {'action', 'query', 'ref', 'offset'}: raise ValueError('invalid_arguments')
            action = args.get('action')
            if action not in {'status', 'sources', 'diaries', 'self', 'pause', 'wake'}: raise ValueError('invalid_action')
            r = self.runtime
            with r['_pending_lock']:
                candidates = [v for k, v in r['_pending'].items() if k[0] == session_id and self.clock() - v[2] < 3600]
            if not session_id or len(candidates) != 1: raise ValueError('no_private_turn')
            owner, analysis, _ = candidates[0]; scope = analysis['_private_scope']
            if owner != self.config()['owner'] or r['_private_scope'](dict(platform=scope[0], sender_id=scope[1], session_id=session_id)) != scope:
                raise ValueError('not_world_owner')
            self.status()  # A config identity change cannot reassign an existing archive.
            if action in {'pause', 'wake'}:
                pattern = r'(?:请)?暂停自主活动[。！!\s]*' if action == 'pause' else r'(?:请)?唤醒自主活动[。！!\s]*'
                if not re.fullmatch(pattern, analysis['_user_text'].strip()): raise ValueError('explicit_command_required')
                with self.store.edit() as s:
                    if action == 'pause': s['paused'] = True
                    else: s['wake_at'] = self.clock()  # Does not clear pause or expand a grant.
                result = {'ok': True, 'action': action}
            elif action == 'status': result = self.status()
            else:
                s = self.store.read()
                rows = s[{'sources': 'sources', 'diaries': 'diaries', 'self': 'self_versions'}[action]]
                query = args.get('query', ''); ref = args.get('ref', '')
                if not isinstance(query, str) or len(query) > 200 or not isinstance(ref, str) or len(ref) > 80:
                    raise ValueError('invalid_query')
                offset = args.get('offset', 0)
                if type(offset) is not int or not 0 <= offset <= 2000: raise ValueError('invalid_offset')
                rows = [v for v in reversed(rows) if (not ref or v.get('ref') == ref)
                        and (not query or query.lower() in v.get('text', '').lower())]
                result = dict(items=rows[offset:offset + 6], total=len(rows), offset=offset,
                              note='工具观察、转述和模型理解按 source_kind 区分；不代表所有陈述均已核实。')
            return json.dumps(result, ensure_ascii=False)
        except Exception as exc:
            return json.dumps(dict(ok=False, error=type(exc).__name__, action='检查当前身份、明确指令和生活配置。'), ensure_ascii=False)

    def register(self, ctx):
        schema = dict(name='xiaonuan_life', description='世界所有者查询生活状态、来源、日记、自述；明确指令可暂停或设置唤醒。不能启用许可或扩大活动范围。',
                      parameters={'type': 'object', 'additionalProperties': False, 'required': ['action'], 'properties': {
                          'action': {'type': 'string', 'enum': ['status', 'sources', 'diaries', 'self', 'pause', 'wake']},
                          'query': {'type': 'string', 'maxLength': 200}, 'ref': {'type': 'string', 'maxLength': 80},
                          'offset': {'type': 'integer', 'minimum': 0, 'maximum': 2000}}})
        ctx.register_tool(name='xiaonuan_life', toolset='xiaonuan-soul', schema=schema, handler=self.handle)
