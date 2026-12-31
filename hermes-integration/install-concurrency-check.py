"""Observe real installer critical sections in synthetic homes; never start services."""
from pathlib import Path
import subprocess, sys, tempfile, time

root = Path(__file__).resolve().parents[1]
scratch = root / '.tmp/soul-regression'; scratch.mkdir(parents=True, exist_ok=True)
with tempfile.TemporaryDirectory(prefix='install-concurrency-', dir=scratch) as temporary:
    folder = Path(temporary); wrapper = folder / 'observe.py'
    wrapper.write_text('''import importlib.util, sys, time
from pathlib import Path
source, home, marks, label = map(Path, sys.argv[1:])
sys.path.insert(0, str(source / 'hermes-integration'))
spec = importlib.util.spec_from_file_location('installer', source / 'hermes-integration/install.py')
mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod); orig = mod.write_file
def observed(path, text):
    if path.name == 'persona.json':
        (marks / (str(label) + '.entered')).touch(); dl = time.monotonic() + 15
        while not (marks / 'release').exists():
            if time.monotonic() > dl: raise TimeoutError
            time.sleep(.02)
    return orig(path, text)
mod.write_file = observed; (marks / (str(label) + '.started')).touch()
raise SystemExit(mod.main(['--home', str(home), '--units', str(marks / 'unused'), '--addons', 'none', '--service-mode', 'portable']))
''', encoding='utf-8')
    launch = lambda lb, home: subprocess.Popen([sys.executable, str(wrapper), str(root), str(home), str(folder), lb], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    def wait_marker(lb, timeout=8):
        dl = time.monotonic() + timeout
        while not (folder / lb).exists() and time.monotonic() < dl: time.sleep(.02)
        assert (folder / lb).exists(), 'Missing installer marker: ' + lb
    procs = []
    try:
        procs.append(launch('A', folder / 'home')); wait_marker('A.entered')
        procs.append(launch('B', folder / 'home')); wait_marker('B.started')
        procs.append(launch('C', folder / 'independent-home')); wait_marker('C.entered')
        dl = time.monotonic() + 1
        while time.monotonic() < dl and not (folder / 'B.entered').exists(): time.sleep(.02)
        overlap = (folder / 'B.entered').exists()
    finally:
        (folder / 'release').touch(); results = [p.communicate(timeout=20) for p in procs]
    assert all(p.returncode == 0 for p in procs), results
    assert not overlap; wait_marker('B.entered')
    runtimes = sorted((folder / 'home/runtime/xiaonuan-soul').iterdir())
    assert len(runtimes) == 2 and all((r / 'config/persona.json').is_file() and (r / 'maintenance.json').is_file() for r in runtimes)
    assert len(list((folder / 'home/backups').iterdir())) == 1 and not (folder / 'unused').exists()
print('PASS: same-home install serialization, independent homes, complete snapshots and backup')
