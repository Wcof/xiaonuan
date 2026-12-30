"""Hermes lifecycle adapter for XiaoNuan's existing local emotion engine."""
from __future__ import annotations

from functools import lru_cache
import hashlib
import importlib.util
import json
import logging
import os
from pathlib import Path
import subprocess
import shutil
import threading
import time

_portable_spec = importlib.util.spec_from_file_location('xiaonuan_portable', Path(__file__).with_name('portable.py'))
_portable = importlib.util.module_from_spec(_portable_spec)
_portable_spec.loader.exec_module(_portable)
HOME = _portable.default_home()
ROOT = HOME / "runtime" / "xiaonuan-soul"
NODE = shutil.which("node")
STATE = HOME / "state" / "xiaonuan-soul"
_soul = _portable.core_module('soul')
_profile = _portable.core_module('profile')
_turns = _portable.core_module('turns')
_managed = None
_lease = None
BASELINE = _soul.BASELINE
_vector, _decayed, _drift = _soul.validate_vector, _soul.decayed, _soul.drift
LOG = logging.getLogger(__name__)
_pending: dict[tuple[str, str], tuple[str, dict, float]] = {}
_preparing: dict[tuple[str, str], object] = {}
_pending_lock = threading.Lock()
_spec = importlib.util.spec_from_file_location('xiaonuan_companion', Path(__file__).with_name('companion.py'))
_companion = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_companion)
companion = _companion.Companion(globals())
_life_spec = importlib.util.spec_from_file_location('xiaonuan_life', Path(__file__).with_name('life.py'))
_life = importlib.util.module_from_spec(_life_spec)
_life_spec.loader.exec_module(_life)
life = _life.Life(globals())
_binding_spec = importlib.util.spec_from_file_location('xiaonuan_identity_binding', Path(__file__).with_name('identity_binding.py'))
_bindings = importlib.util.module_from_spec(_binding_spec)
_binding_spec.loader.exec_module(_bindings)
_coding_spec = importlib.util.spec_from_file_location('xiaonuan_coding', Path(__file__).with_name('coding.py'))
_coding = importlib.util.module_from_spec(_coding_spec)
_coding_spec.loader.exec_module(_coding)
coding = _coding.Coding(globals())
_archive_runner_spec = importlib.util.spec_from_file_location('xiaonuan_archive_runner', Path(__file__).with_name('archive_runner.py'))
_archive_runner = importlib.util.module_from_spec(_archive_runner_spec)
_archive_runner_spec.loader.exec_module(_archive_runner)
memory_archive = _archive_runner.ArchiveRunner(globals())
GUIDANCE = """Hermes 是执行宿主。
记忆保存在本机私有状态，检索结果会提供给当前模型；不要读取密钥或无关私人档案。
""" + _companion.GUIDANCE

BEHAVIOR_LIMIT = 3800  # host max_chars is 4000


@lru_cache(maxsize=4)
def _load_persona(root, node):
    result = subprocess.run([node, str(Path(root) / 'mcp-server/dist/persona.js')],
                            text=True, encoding="utf-8", capture_output=True, timeout=8, check=True)
    return json.loads(result.stdout)


def _persona():
    if _managed is not None:
        return {'ai': _managed['ai']}
    return _load_persona(str(ROOT), NODE)


def _traits():
    p = STATE / "soul_configuration" / "traits_ocean.json"
    values = json.loads(p.read_text(encoding='utf-8')) if p.exists() else _persona()['ai']['traits']
    return _soul.validate_traits(values)


def _identity(kwargs):
    # Only the administrator may opt this profile's authenticated API owner into
    # an existing identity; current gateway audience is rechecked on every turn.
    binding = _bindings.resolve(STATE, kwargs, _private_scope(kwargs))
    if binding is not None:
        return binding
    platform = str(kwargs.get("platform") or "cli")
    sender = kwargs.get("sender_id")
    # Messaging users remain separate; local CLI sessions share this owner's state.
    owner = str(sender or ("local-owner" if platform in {"cli", "terminal"} else kwargs.get("session_id") or "unknown"))
    return hashlib.sha256(f"{platform}:{owner}".encode()).hexdigest()[:24]


def _private_scope(kwargs):
    platform = str(kwargs.get('platform') or 'cli')
    session = str(kwargs.get('session_id') or '')
    sender = str(kwargs.get('sender_id') or '')
    if platform in {'cli', 'terminal'}:
        return (platform, sender, session, '') if session else None
    try:
        from gateway.session_context import bound_session_key, get_session_env
        route = bound_session_key()  # No process-wide environment fallback.
        expected = {'HERMES_SESSION_ID': session, 'HERMES_SESSION_PLATFORM': platform,
                    'HERMES_SESSION_USER_ID': sender, 'HERMES_SESSION_CHAT_TYPE': 'dm'}
        if (session and sender and route
                and all(get_session_env(k) == value for k, value in expected.items())):
            return (platform, sender, session, route)
    except (ImportError, AttributeError):
        pass  # Older hosts without trustworthy audience metadata cannot expose private state.
    return None


_state = _portable.core_module('state')
_read, _write, _write_text = _state.read, _state.write, _state.write_text


def _locked(owner):
    if _managed is not None and (not _lease or owner != _managed['owner']):
        raise PermissionError('wrong_owner')
    return _state.locked(STATE, owner, existing=_managed is not None)


def _clear_turns(session, turn=''):
    # Caller holds _pending_lock. Invalidating an in-flight pre hook prevents it
    # from restoring authorization after cancellation or a newer turn.
    for entries in (_pending, _preparing):
        for key in list(entries):
            if key[0] == session and (not turn or key[1] == turn):
                entries.pop(key)


def on_session_end(**kwargs):
    session = str(kwargs.get('session_id') or '')
    turn = str(kwargs.get('turn_id') or '')
    if not session:
        return
    with _pending_lock:
        _clear_turns(session, turn)


def pre_llm_call(**kwargs):
    if kwargs.get("parent_session_id"):
        return None
    # A new host turn supersedes abandoned authorization even when no end hook
    # arrived. Revoke before any validation or analysis that can fail/skip.
    key = (str(kwargs.get('session_id') or ''), str(kwargs.get('turn_id') or ''))
    token = object()
    with _pending_lock:
        _clear_turns(key[0])
        if len(_preparing) >= 512:
            _preparing.pop(next(iter(_preparing)))
        _preparing[key] = token
    try:
        return _prepare_context(kwargs, key, token)
    finally:
        with _pending_lock:
            if _preparing.get(key) is token:
                _preparing.pop(key)


def _turn_id(key):
    return hashlib.sha256((key[0] + "\0" + key[1]).encode()).hexdigest() if key[1] else None


def _prepare_context(kwargs, key, token):
    text = kwargs.get("user_message", "")
    if not isinstance(text, str) or not text.strip():
        return None
    if len(text) > 200000:
        LOG.warning("xiaonuan-soul analysis skipped: oversized input")
        return None
    scope = _private_scope(kwargs)
    if scope is None:
        return {'context': 'xiaonuan_soul_context：当前会话未核验为本人私聊，私人记忆、回应偏好和跟进工具不可用。'
                           '依据当前会话回应，不声称已读取或保存私人记忆，不从其他文件补查私人信息。'}
    if not NODE:
        LOG.warning("xiaonuan-soul analysis skipped: node unavailable")
        return None
    try:
        analysis = _turns.analyze(text, node=NODE)
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError) as exc:
        # The emotion layer is an enhancement: degrade to no context instead of breaking the turn.
        LOG.warning("xiaonuan-soul analysis unavailable: %s", type(exc).__name__)
        return None
    # Internally injected follow-ups must never authorize another write or follow-up.
    analysis['_user_text'] = '' if text.startswith('这是用户授权的单次陪伴跟进。') else text
    analysis['_private_scope'] = scope
    owner = _identity(kwargs)
    if _managed is not None and (not _lease or owner != _managed['owner']):
        return {'context': '当前身份没有私人档案权限，不读取私人记忆或使用陪伴工具。'}
    now = time.time()
    turn = _turn_id(key)
    context, replay = _turns.prepare(STATE, owner, turn, text, kwargs.get('conversation_history', []),
                                     analysis, _traits(), now, managed=_managed is not None, local=False)
    if replay:
        analysis['_user_text'] = ''  # A completed host turn cannot authorize writes again.
    with _pending_lock:
        if _preparing.get(key) is not token:
            return None
        for old in list(_pending):
            if now - _pending[old][2] > 86400:
                _pending.pop(old)
        if len(_pending) >= 512:
            _pending.pop(next(iter(_pending)))
        _pending[key] = (owner, analysis, now)
    LOG.info("xiaonuan-soul pre turn: context ready, intent=%s tone=%s", analysis["intent_type"], context["tone"])
    return {"context": "xiaonuan_soul_context（本地估计，可由用户表达纠正）：\n" + json.dumps(context, ensure_ascii=False)}


def post_llm_call(**kwargs):
    key = (str(kwargs.get("session_id") or ""), str(kwargs.get("turn_id") or ""))
    with _pending_lock:
        pending = _pending.pop(key, None)
    if pending is None:
        return
    owner, analysis, _ = pending
    # Hermes post hooks omit sender_id; retain the pre-hook identity and recheck
    # it against the still-bound gateway context before committing private state.
    scope = analysis['_private_scope']
    if _private_scope({**kwargs, 'sender_id': kwargs.get('sender_id') or scope[1]}) != scope:
        return
    if _identity(dict(platform=scope[0], sender_id=scope[1], session_id=scope[2])) != owner:
        return
    turn = _turn_id(key)
    now = time.time()
    if _managed is not None and (not _lease or owner != _managed['owner']):
        return
    count = _turns.finish(STATE, owner, turn, analysis, _traits(), now, managed=_managed is not None)
    if count is None:
        return
    LOG.info("xiaonuan-soul post turn: persisted, turns=%s", count)
    try:
        life.record_dialogue(owner, turn, analysis.get('_user_text', ''), kwargs.get('assistant_response'))
    except Exception as exc:
        LOG.error('life dialogue archive failed: %s', type(exc).__name__)


def decay_all():
    return _state.decay_all(STATE)


def daily_reflect_all(now=None):
    return _state.daily_reflect_all(STATE, now)


def _release_profile():
    global _lease
    if _lease:
        with _pending_lock:
            _pending.clear()
            _preparing.clear()
        _lease.__exit__(None, None, None)
        _lease = None


def register(ctx):
    global STATE, _managed, _lease
    descriptor = _profile.checked_json(Path(__file__).with_name('adapter.json'))
    if (descriptor != dict(id='hermes', version=_turns.VERSION, transport='hooks')
            or type(descriptor['version']) is not int):
        raise ValueError('invalid_hermes_adapter')
    external = os.environ.get('XIAONUAN_HOME')
    root = Path(external).expanduser() if external else STATE
    marker = root / _profile.FILE
    if external or marker.exists() or marker.is_symlink():
        if _lease:
            raise RuntimeError('already_registered')
        lease = _profile.opened(root, descriptor['id'], NODE)
        _managed = lease.__enter__()
        _lease = lease
        STATE = root
    try:
        _register(ctx)
    except BaseException:
        _release_profile()
        raise


def _register(ctx):
    if not NODE:
        raise RuntimeError("Node.js is required for XiaoNuan analysis")
    if not (ROOT / "xiaonuan_core" / "analyze.mjs").is_file():
        raise RuntimeError("XiaoNuan engine not installed")
    persona = {**_persona()['ai'], 'traits': _traits()}
    guidance = _soul.behavior_prompt(persona, GUIDANCE)
    # Hermes drops an over-limit section whole (persona included); fail loudly with headroom instead.
    if len(guidance) > BEHAVIOR_LIMIT:
        raise RuntimeError(f"behavior section exceeds {BEHAVIOR_LIMIT} chars ({len(guidance)})")
    ctx.register_system_prompt_section("xiaonuan-soul.behavior", guidance, max_chars=4000)
    ctx.register_hook("pre_llm_call", pre_llm_call)
    ctx.register_hook("post_llm_call", post_llm_call)
    ctx.register_hook("on_session_end", on_session_end)
    life.connect(ctx)
    memory_archive.register(ctx)
    life.register(ctx)
    companion.register(ctx)
    coding.register(ctx)
    LOG.info("xiaonuan-soul loaded: local PAD engine and persistence enabled")
