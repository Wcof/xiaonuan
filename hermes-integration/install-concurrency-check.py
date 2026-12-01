"""Observe real installer critical sections in synthetic homes; never start services."""
from pathlib import Path
import subprocess
import sys
import tempfile
import time

root = Path(__file__).resolve().parents[1]
scratch = root / '.tmp/soul-regression'
scratch.mkdir(parents=True, exist_ok=True)
with tempfile.TemporaryDirectory(prefix='install-concurrency-', dir=scratch) as temporary:
    folder = Path(temporary)
    wrapper = folder / 'observe.py'
    wrapper.write_text('''import importlib.util, sys, time
from pathlib import Path
source, home, marks, label = map(Path, sys.argv[1:])
sys.path.insert(0, str(source / 'hermes-integration'))
spec = importlib.util.spec_from_file_location('installer', source / 'hermes-integration/install.py')
module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
original = module.write_file
def observed(path, text):
    if path.name == 'persona.json':
        (marks / (str(label) + '.entered')).touch()
        deadline = time.monotonic() + 15
        while not (marks / 'release').exists():
            if time.monotonic() > deadline: raise TimeoutError('test barrier timeout')
            time.sleep(.02)
    return original(path, text)
module.write_file = observed
(marks / (str(label) + '.started')).touch()
raise SystemExit(module.main(['--home', str(home), '--units', str(marks / 'unused'), '--addons', 'none', '--service-mode', 'portable']))
''', encoding='utf-8')

    def launch(label, home):
        return subprocess.Popen([sys.executable, str(wrapper), str(root), str(home), str(folder), label],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

    def wait_marker(label, timeout=8):
        deadline = time.monotonic() + timeout
        while not (folder / label).exists() and time.monotonic() < deadline:
            time.sleep(.02)
        assert (folder / label).exists(), 'Missing installer marker: ' + label

    processes = []
    try:
        processes.append(launch('A', folder / 'home'))
        wait_marker('A.entered')
        processes.append(launch('B', folder / 'home'))
        wait_marker('B.started')
        processes.append(launch('C', folder / 'independent-home'))
        wait_marker('C.entered')
        deadline = time.monotonic() + 1
        while time.monotonic() < deadline and not (folder / 'B.entered').exists(): time.sleep(.02)
        overlap = (folder / 'B.entered').exists()
    finally:
        (folder / 'release').touch()
        results = [process.communicate(timeout=20) for process in processes]
    assert all(process.returncode == 0 for process in processes), results
    assert not overlap, 'Two installers entered the same-home write transaction simultaneously'
    wait_marker('B.entered')
    runtimes = sorted((folder / 'home/runtime/xiaonuan-soul').iterdir())
    assert len(runtimes) == 2
    for runtime in runtimes:
        assert (runtime / 'config/persona.json').is_file()
        assert (runtime / 'maintenance.json').is_file()
    assert len(list((folder / 'home/backups').iterdir())) == 1
    assert not (folder / 'unused').exists()
print('PASS: same-home install serialization, independent homes, complete snapshots and backup')
