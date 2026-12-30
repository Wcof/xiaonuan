"""Adapter for the host auxiliary model permission contract."""
import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location('xiaonuan_bridge', Path(__file__).with_name('portable.py'))
_bridge = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_bridge)

module = _bridge.core_module
_core = module('archive_runner')
DEFAULTS, configuration = _core.DEFAULTS, _core.configuration


class ArchiveRunner(_core.ArchiveRunner):
    def denied_errors(self):
        try:
            from agent.plugin_llm import PluginLlmTrustError
            return (PluginLlmTrustError,)
        except ImportError:
            return ()

    def register(self, host):
        self.generate = None
        if callable(getattr(getattr(host, 'llm', None), 'complete', None)):
            self.generate = lambda messages, **options: host.llm.complete(
                messages, task='xiaonuan_memory', **options).text
        self._task_ready = False
        register = getattr(host, 'register_auxiliary_task', None)
        if callable(register):
            register('xiaonuan_memory', display_name='小暖私人记忆',
                     description='有来源的私人资料归纳、独立复核与语义检索。')
            self._task_ready = True
