"""Local-only foreground API. The caller is a trusted, privately operated adapter."""
import hashlib
import json
import logging
from pathlib import Path
import time
import uuid

from . import archive_runner, companion, life, locks, portable, profile, soul, state, turns


class Runtime:
    def __init__(self, root, identity):
        self.root, self.owner, self.ai = root, identity['owner'], identity['ai']
        ports = dict(STATE=root, owner=self.owner, _persona=lambda: {'ai': self.ai}, _portable=locks,
                     _companion=companion, _write=state.write, _read=state.read, _locked=self._locked,
                     LOG=logging.getLogger(__name__))
        self.life = life.Life(ports)
        self.memory_archive = archive_runner.ArchiveRunner(ports)

    def _locked(self, owner):
        if owner != self.owner:
            raise PermissionError('wrong_owner')
        return state.locked(self.root, owner, existing=True)

    _read = staticmethod(state.read)
    _write = staticmethod(state.write)


class LocalSession:
    """One local owner only. Never expose this constructor or user text as model tools."""
    def __init__(self, root, adapter):
        self.root, self.adapter = Path(root), adapter
        self.pending = None
        self.lease = None

    def __enter__(self):
        if self.lease is not None:
            raise RuntimeError('already_open')
        lease = profile.opened(self.root, self.adapter)
        identity = lease.__enter__()
        try:
            self.runtime = Runtime(self.root, identity)
        except BaseException:
            lease.__exit__(None, None, None)
            raise
        self.lease = lease
        return self

    def __exit__(self, *exc):
        self.pending = None
        lease, self.lease = self.lease, None
        lease.__exit__(*exc)

    def prepare(self, text, *, turn_id=None, history=()):
        self.pending = None
        if self.lease is None:
            raise ValueError('invalid_local_turn')
        r = self.runtime
        turn = hashlib.sha256(json.dumps([self.adapter, turn_id or uuid.uuid4().hex]).encode()).hexdigest()
        analysis = turns.analyze(text)
        context, _ = turns.prepare(r.root, r.owner, turn, text, list(history), analysis,
                                   r.ai['traits'], time.time(), managed=True, local=True)
        self.pending = (turn, analysis, text, time.monotonic())
        prompt = soul.behavior_prompt(r.ai)
        bundle = portable.read_bundle(r.root, sync_manual=False)
        if bundle['soul']:
            prompt += '\n\n## 外显人格（来自核心便携副本）\n' + bundle['soul']
        if bundle['memory']:
            prompt += '\n\n## 长期记忆（来自核心便携副本）\n' + bundle['memory']
        return {'system_prompt': prompt, 'xiaonuan_soul_context': context,
                'intervention': analysis['intervention']}

    def _turn(self):
        if not self.lease or not self.pending or time.monotonic() - self.pending[3] >= 3600:
            raise PermissionError('no_active_turn')
        return self.pending

    def memory(self, args):
        _, _, text, _ = self._turn()
        r = self.runtime
        return companion.execute(r, r.owner, text, args)

    def recent_life(self):
        self._turn()
        world = self.runtime.life.store.read()
        if world.get('owner') != self.runtime.owner and (world['self_versions'] or world['diaries']):
            raise PermissionError('life_owner_mismatch')
        return dict(self_versions=world['self_versions'][-1:], diaries=world['diaries'][-1:])

    def finish(self, reply):
        turn, analysis, text, _ = self._turn()
        self.pending = None
        if not isinstance(reply, str) or not reply.strip():
            raise ValueError('missing_reply')
        r = self.runtime
        return turns.finish(r.root, r.owner, turn, analysis, r.ai['traits'], time.time(), managed=True)

    def cancel(self):
        self.pending = None
