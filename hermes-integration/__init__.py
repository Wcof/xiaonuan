"""Hermes lifecycle adapter for XiaoNuan's existing local emotion engine."""
from __future__ import annotations

from functools import lru_cache
import hashlib, importlib.util, json, logging, os, shutil, subprocess, threading, time
from pathlib import Path

_spec = importlib.util.spec_from_file_location('xiaonuan_portable', Path(__file__).with_name('portable.py'))
_portable = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(_portable)
HOME = _portable.default_home()
ROOT, STATE, NODE = HOME / 'runtime/xiaonuan-soul', HOME / 'state/xiaonuan-soul', shutil.which('node')
_soul, _profile, _turns, _state = (_portable.core_module(n) for n in ('soul', 'profile', 'turns', 'state'))
_managed = _lease = None
BASELINE, LOG = _soul.BASELINE, logging.getLogger(__name__)
_vector, _decayed, _drift = _soul.validate_vector, _soul.decayed, _soul.drift
_read, _write, _write_text = _state.read, _state.write, _state.write_text
_pending: dict[tuple[str, str], tuple[str, dict, float]] = {}
_preparing: dict[tuple[str, str], object] = {}
_pending_lock = threading.Lock()

_companion = _portable.load_sibling(__file__, 'companion.py'); companion = _companion.Companion(globals())
_life = _portable.load_sibling(__file__, 'life.py'); life = _life.Life(globals())
_bindings = _portable.load_sibling(__file__, 'identity_binding.py', 'xiaonuan_identity_binding')
_coding = _portable.load_sibling(__file__, 'coding.py'); coding = _coding.Coding(globals())
_archive_runner = _portable.load_sibling(__file__, 'archive_runner.py'); memory_archive = _archive_runner.ArchiveRunner(globals())
GUIDANCE, BEHAVIOR_LIMIT = 'Hermes 是执行宿主。\n记忆保存在本机私有状态，检索结果会提供给当前模型；不要读取密钥或无关私人档案。\n' + _companion.GUIDANCE, 3800

@lru_cache(maxsize=4)
def _load_persona(root, node):
    return json.loads(subprocess.run([node, str(Path(root) / 'mcp-server/dist/persona.js')], text=True, encoding='utf-8', capture_output=True, timeout=8, check=True).stdout)

_persona = lambda: {'ai': _managed['ai']} if _managed is not None else _load_persona(str(ROOT), NODE)
_turn_id = lambda key: hashlib.sha256((key[0] + '\0' + key[1]).encode()).hexdigest() if key[1] else None

def _traits():
    p = STATE / 'soul_configuration/traits_ocean.json'
    return _soul.validate_traits(json.loads(p.read_text(encoding='utf-8')) if p.exists() else _persona()['ai']['traits'])

def _identity(kwargs):
    if (b := _bindings.resolve(STATE, kwargs, _private_scope(kwargs))) is not None: return b
    plat = str(kwargs.get('platform') or 'cli')
    owner = str(kwargs.get('sender_id') or ('local-owner' if plat in {'cli', 'terminal'} else kwargs.get('session_id') or 'unknown'))
    return hashlib.sha256(f'{plat}:{owner}'.encode()).hexdigest()[:24]

def _private_scope(kwargs):
    plat, sess, sender = str(kwargs.get('platform') or 'cli'), str(kwargs.get('session_id') or ''), str(kwargs.get('sender_id') or '')
    if plat in {'cli', 'terminal'}: return (plat, sender, sess, '') if sess else None
    try:
        from gateway.session_context import bound_session_key, get_session_env
        route, exp = bound_session_key(), {'HERMES_SESSION_ID': sess, 'HERMES_SESSION_PLATFORM': plat, 'HERMES_SESSION_USER_ID': sender, 'HERMES_SESSION_CHAT_TYPE': 'dm'}
        if sess and sender and route and all(get_session_env(k) == v for k, v in exp.items()): return (plat, sender, sess, route)
    except (ImportError, AttributeError): pass
    return None

def _locked(owner):
    if _managed is not None and (not _lease or owner != _managed['owner']): raise PermissionError('wrong_owner')
    return _state.locked(STATE, owner, existing=_managed is not None)

def _clear_turns(sess, turn=''):
    for d in (_pending, _preparing):
        for k in [k for k in d if k[0] == sess and (not turn or k[1] == turn)]: d.pop(k)

def on_session_end(**kwargs):
    if sess := str(kwargs.get('session_id') or ''):
        with _pending_lock: _clear_turns(sess, str(kwargs.get('turn_id') or ''))

def pre_llm_call(**kwargs):
    if kwargs.get('parent_session_id'): return None
    key, token = (str(kwargs.get('session_id') or ''), str(kwargs.get('turn_id') or '')), object()
    with _pending_lock:
        _clear_turns(key[0])
        if len(_preparing) >= 512: _preparing.pop(next(iter(_preparing)))
        _preparing[key] = token
    try: return _prepare_context(kwargs, key, token)
    finally:
        with _pending_lock:
            if _preparing.get(key) is token: _preparing.pop(key)

def _prepare_context(kwargs, key, token):
    text = kwargs.get('user_message', '')
    if not isinstance(text, str) or not text.strip(): return None
    if len(text) > 200000: LOG.warning('xiaonuan-soul analysis skipped: oversized input'); return None
    scope = _private_scope(kwargs)
    if scope is None: return {'context': 'xiaonuan_soul_context：当前会话未核验为本人私聊，私人记忆、回应偏好和跟进工具不可用。依据当前会话回应，不声称已读取或保存私人记忆，不从其他文件补查私人信息。'}
    if not NODE: LOG.warning('xiaonuan-soul analysis skipped: node unavailable'); return None
    try: analysis = _turns.analyze(text, node=NODE)
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError) as exc: LOG.warning('xiaonuan-soul analysis unavailable: %s', type(exc).__name__); return None
    analysis['_user_text'], analysis['_private_scope'], owner = ('' if text.startswith('这是用户授权的单次陪伴跟进。') else text), scope, _identity(kwargs)
    if _managed is not None and (not _lease or owner != _managed['owner']): return {'context': '当前身份没有私人档案权限，不读取私人记忆或使用陪伴工具。'}
    now = time.time()
    context, replay = _turns.prepare(STATE, owner, _turn_id(key), text, kwargs.get('conversation_history', []), analysis, _traits(), now, managed=_managed is not None, local=False)
    if replay: analysis['_user_text'] = ''
    with _pending_lock:
        if _preparing.get(key) is not token: return None
        for old in [o for o in _pending if now - _pending[o][2] > 86400]: _pending.pop(old)
        if len(_pending) >= 512: _pending.pop(next(iter(_pending)))
        _pending[key] = (owner, analysis, now)
    LOG.info('xiaonuan-soul pre turn: context ready, intent=%s tone=%s', analysis['intent_type'], context['tone'])
    return {'context': 'xiaonuan_soul_context（本地估计，可由用户表达纠正）：\n' + json.dumps(context, ensure_ascii=False)}

def post_llm_call(**kwargs):
    key = (str(kwargs.get('session_id') or ''), str(kwargs.get('turn_id') or ''))
    with _pending_lock: pending = _pending.pop(key, None)
    if pending is None: return
    owner, analysis, _ = pending; scope = analysis['_private_scope']
    if _private_scope({**kwargs, 'sender_id': kwargs.get('sender_id') or scope[1]}) != scope: return
    if _identity(dict(platform=scope[0], sender_id=scope[1], session_id=scope[2])) != owner or (_managed is not None and (not _lease or owner != _managed['owner'])): return
    turn = _turn_id(key); count = _turns.finish(STATE, owner, turn, analysis, _traits(), time.time(), managed=_managed is not None)
    if count is None: return
    LOG.info('xiaonuan-soul post turn: persisted, turns=%s', count)
    try: life.record_dialogue(owner, turn, analysis.get('_user_text', ''), kwargs.get('assistant_response'))
    except Exception as exc: LOG.error('life dialogue archive failed: %s', type(exc).__name__)

decay_all = lambda: _state.decay_all(STATE)
daily_reflect_all = lambda now=None: _state.daily_reflect_all(STATE, now)

def _release_profile():
    global _lease
    if _lease:
        with _pending_lock: _pending.clear(); _preparing.clear()
        _lease.__exit__(None, None, None); _lease = None

def register(ctx):
    global STATE, _managed, _lease
    desc = _profile.checked_json(Path(__file__).with_name('adapter.json'))
    if desc != dict(id='hermes', version=_turns.VERSION, transport='hooks') or type(desc['version']) is not int: raise ValueError('invalid_hermes_adapter')
    ext = os.environ.get('XIAONUAN_HOME'); root = Path(ext).expanduser() if ext else STATE; marker = root / _profile.FILE
    if ext or marker.exists() or marker.is_symlink():
        if _lease: raise RuntimeError('already_registered')
        lease = _profile.opened(root, desc['id'], NODE); _managed, _lease, STATE = lease.__enter__(), lease, root
    try:
        if not NODE: raise RuntimeError('Node.js is required for XiaoNuan analysis')
        if not (ROOT / 'xiaonuan_core/analyze.mjs').is_file(): raise RuntimeError('XiaoNuan engine not installed')
        guidance = _soul.behavior_prompt({**_persona()['ai'], 'traits': _traits()}, GUIDANCE)
        if len(guidance) > BEHAVIOR_LIMIT: raise RuntimeError(f'behavior section exceeds {BEHAVIOR_LIMIT} chars ({len(guidance)})')
        ctx.register_system_prompt_section('xiaonuan-soul.behavior', guidance, max_chars=4000)
        for name, fn in (('pre_llm_call', pre_llm_call), ('post_llm_call', post_llm_call), ('on_session_end', on_session_end)): ctx.register_hook(name, fn)
        life.connect(ctx); memory_archive.register(ctx); life.register(ctx); companion.register(ctx); coding.register(ctx)
        LOG.info('xiaonuan-soul loaded: local PAD engine and persistence enabled')
    except BaseException: _release_profile(); raise
