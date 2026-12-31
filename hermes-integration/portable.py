"""Host paths and imports scoped to this particular plugin installation."""
import hashlib
import importlib
import importlib.util
import os
from pathlib import Path
import sys


def load_sibling(file, name, alias=None):
    path = Path(file).with_name(name)
    spec = importlib.util.spec_from_file_location(alias or f'xiaonuan_{path.stem}', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def core_module(name):
    folder = Path(__file__).resolve().parents[1] / 'xiaonuan_core'
    package = '_xiaonuan_' + hashlib.sha256(str(folder).encode()).hexdigest()
    if package not in sys.modules:
        spec = importlib.util.spec_from_file_location(package, folder / '__init__.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        sys.modules.setdefault(package, module)
    return importlib.import_module(f'{package}.{name}')


locks = core_module('locks')
acquire_lock = locks.acquire_lock


def default_home(environ=None, platform=None):
    environ = os.environ if environ is None else environ
    platform = os.name if platform is None else platform
    if environ.get('HERMES_HOME'): return Path(environ['HERMES_HOME']).expanduser()
    if platform == 'nt': return Path(environ.get('LOCALAPPDATA', str(Path.home() / 'AppData/Local'))) / 'hermes'
    return Path.home() / '.hermes'
