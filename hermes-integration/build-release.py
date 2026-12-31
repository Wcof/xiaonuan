"""Build a credential/data-free Hermes runtime ZIP from the tested local build."""
import hashlib, json, shutil, subprocess, zipfile
from pathlib import Path
from install import CORE_FILES

ROOT, VERSION = Path(__file__).resolve().parents[1], '1.6.1'
MODULES = ['__init__.py', 'adapter.json', 'analyze.mjs', 'coding.py', 'companion.py', 'host-check.py', 'identity-admin.py',
           'identity_binding.py', 'install.py', 'life-admin.py', 'life.py', 'maintenance.py', 'outbox.py', 'plugin.yaml',
           'portable.py', 'addons.py', 'archive_runner.py', 'memory-admin.py']
DOCS = ['server-installation.md', 'installation.md', 'hermes-addons.md', 'coding-cli.md', 'private-memory.md',
        'portable-profile.md', 'runtime-adapters.md', 'personal-agent-completion.md']

def build():
    node = shutil.which('node')
    if not node or not all((ROOT / 'mcp-server/dist' / n).is_file() for n in ('persona.js', 'core.js')):
        raise RuntimeError('Build mcp-server first and make Node available')
    persona = json.loads(subprocess.check_output([node, str(ROOT / 'mcp-server/dist/persona.js')], text=True, encoding='utf-8', timeout=10))
    persona['master'] = json.loads((ROOT / 'config/persona.example.json').read_text(encoding='utf-8'))['master']
    files = {f'hermes-integration/{n}': (ROOT / 'hermes-integration' / n).read_bytes() for n in MODULES}
    files['drivers/https_reader.py'] = (ROOT / 'drivers/https_reader.py').read_bytes()
    for n in ('__init__.py', '__main__.py', 'adapter.json', 'adapter.py', 'bot.py', 'hooks.py', 'migrate.py'): files['alma_integration/' + n] = (ROOT / 'alma_integration' / n).read_bytes()
    for n in ('__init__.py', '__main__.py', 'catalog.py', 'transport.py', 'chat.py', 'sync.py'): files['xiaonuan_adapters/' + n] = (ROOT / 'xiaonuan_adapters' / n).read_bytes()
    for n in CORE_FILES: files[f'xiaonuan_core/{n}'] = (ROOT / 'xiaonuan_core' / n).read_bytes()
    for p in [*sorted((ROOT / 'xiaonuan_adapters/specs').glob('*.json')), *sorted((ROOT / 'mcp-server/dist').rglob('*.js')), *sorted((ROOT / 'hermes-integration/skills/xiaonuan-mail').rglob('*'))]:
        if p.is_file() or p.is_symlink():
            if p.is_symlink(): raise ValueError('symlink_artifact')
            files[p.relative_to(ROOT).as_posix()] = p.read_bytes()
    files['mcp-server/package.json'] = b'{"type":"module"}\n'
    for n in ['coding.example.json', 'life.example.json', 'memory.example.json', 'persona.example.json', 'hermes-addons.json']:
        files['config/' + n] = (ROOT / 'config' / n).read_bytes()
    files['config/persona.json'] = (json.dumps(persona, ensure_ascii=False, indent=2) + '\n').encode()
    files['init-persona.mjs'] = (ROOT / 'init-persona.mjs').read_bytes()
    files['install.py'] = b'import runpy, sys\nfrom pathlib import Path\nif "--hermes" in sys.argv[1:]: sys.argv.remove("--hermes")\nf = Path(__file__).resolve().parent / "hermes-integration"\nsys.path.insert(0, str(f))\nrunpy.run_path(str(f / "install.py"), run_name="__main__")\n'
    for n in DOCS: files['docs/' + n] = (ROOT / 'docs' / n).read_bytes()
    files['hermes-integration/README.md'] = (ROOT / 'hermes-integration/README.md').read_bytes()
    files['dsh-plugin/README.md'] = files['DESKTOP.md'] = (ROOT / 'dsh-plugin/README.md').read_bytes()
    files['INSTALL.md'] = files['docs/server-installation.md'].replace(b'](hermes-addons.md)', b'](docs/hermes-addons.md)').replace(b'](private-memory.md)', b'](docs/private-memory.md)')
    files['CODING.md'], files['verify.py'] = files['docs/coding-cli.md'], (ROOT / 'hermes-integration/verify-release.py').read_bytes()
    files['manifest.json'] = (json.dumps({'version': VERSION, 'kind': 'xiaonuan-hermes-runtime', 'files': {n: hashlib.sha256(v).hexdigest() for n, v in files.items()}}, indent=2) + '\n').encode()
    target = ROOT / 'dist' / f'xiaonuan-server-{VERSION}.zip'; target.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(target, 'w', compression=zipfile.ZIP_DEFLATED) as ar:
        for n, data in sorted(files.items()):
            e = zipfile.ZipInfo(f'xiaonuan-server-{VERSION}/{n}', date_time=(2026, 1, 1, 0, 0, 0))
            e.compress_type, e.external_attr = zipfile.ZIP_DEFLATED, 0o100600 << 16; ar.writestr(e, data)
    dig = hashlib.sha256(target.read_bytes()).hexdigest()
    target.with_suffix('.zip.sha256').write_text(f'{dig}  {target.name}\n', encoding='utf-8')
    print(json.dumps({'path': str(target), 'files': len(files), 'sha256': dig}))

if __name__ == '__main__': build()
