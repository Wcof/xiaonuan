"""Lifecycle hooks, tool registration and transport for autonomous activity."""
import importlib.util
import json
from pathlib import Path
import re
import time

_spec = importlib.util.spec_from_file_location('xiaonuan_bridge', Path(__file__).with_name('portable.py'))
_bridge = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(_bridge)
_core = _bridge.core_module('life')
DEFAULTS, configuration, LifeStore, atomic, finite, bounded_text = _core.DEFAULTS, _core.configuration, _core.LifeStore, _core.atomic, _core.finite, _core.bounded_text
_outbox = _bridge.load_sibling(__file__, 'outbox.py', 'xiaonuan_sender')


class Life(_core.Life):
    def __init__(self, runtime, host=None, clock=time.time, sender=None):
        super().__init__(runtime, clock, sender or _outbox.host_send); self.connect(host)

    def connect(self, host):
        self.read_tool = getattr(host, 'dispatch_tool', None)
        self.generate = (lambda messages, **opts: host.llm.complete(messages, **opts).text) if callable(getattr(getattr(host, 'llm', None), 'complete', None)) else None

    def denied_errors(self):
        try:
            from agent.plugin_llm import PluginLlmTrustError
            return (PluginLlmTrustError,)
        except ImportError: return ()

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
            self.status()
            if action in {'pause', 'wake'}:
                pat = r'(?:请)?暂停自主活动[。！!\s]*' if action == 'pause' else r'(?:请)?唤醒自主活动[。！!\s]*'
                if not re.fullmatch(pat, analysis['_user_text'].strip()): raise ValueError('explicit_command_required')
                with self.store.edit() as s:
                    if action == 'pause': s['paused'] = True
                    else: s['wake_at'] = self.clock()
                res = {'ok': True, 'action': action}
            elif action == 'status': res = self.status()
            else:
                s = self.store.read()
                q, ref, off = args.get('query', ''), args.get('ref', ''), args.get('offset', 0)
                if not isinstance(q, str) or len(q) > 200 or not isinstance(ref, str) or len(ref) > 80: raise ValueError('invalid_query')
                if type(off) is not int or not 0 <= off <= 2000: raise ValueError('invalid_offset')
                rows = [v for v in reversed(s[{'sources': 'sources', 'diaries': 'diaries', 'self': 'self_versions'}[action]])
                        if (not ref or v.get('ref') == ref) and (not q or q.lower() in v.get('text', '').lower())]
                res = dict(items=rows[off:off + 6], total=len(rows), offset=off, note='工具观察、转述和模型理解按 source_kind 区分；不代表所有陈述均已核实。')
            return json.dumps(res, ensure_ascii=False)
        except Exception as exc:
            return json.dumps(dict(ok=False, error=type(exc).__name__, action='检查当前身份、明确指令和生活配置。'), ensure_ascii=False)

    def register(self, ctx):
        schema = dict(name='xiaonuan_life', description='世界所有者查询生活状态、来源、日记、自述；明确指令可暂停或设置唤醒。不能启用许可或扩大活动范围。',
                      parameters={'type': 'object', 'additionalProperties': False, 'required': ['action'], 'properties': {
                          'action': {'type': 'string', 'enum': ['status', 'sources', 'diaries', 'self', 'pause', 'wake']},
                          'query': {'type': 'string', 'maxLength': 200}, 'ref': {'type': 'string', 'maxLength': 80},
                          'offset': {'type': 'integer', 'minimum': 0, 'maximum': 2000}}})
        ctx.register_tool(name='xiaonuan_life', toolset='xiaonuan-soul', schema=schema, handler=self.handle)
