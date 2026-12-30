"""Build a credential/data-free Hermes runtime ZIP from the tested local build."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import zipfile

from install import CORE_FILES

ROOT = Path(__file__).resolve().parents[1]
VERSION = '1.6.1'
MODULES = ['__init__.py', 'adapter.json', 'analyze.mjs', 'coding.py', 'companion.py', 'host-check.py',
           'identity-admin.py', 'identity_binding.py', 'install.py', 'life-admin.py',
           'life.py', 'maintenance.py', 'outbox.py', 'plugin.yaml', 'portable.py', 'addons.py',
           'archive_runner.py', 'memory-admin.py']


def build():
    node = shutil.which('node')
    if not node or not all((ROOT / 'mcp-server/dist' / name).is_file() for name in ('persona.js', 'core.js')):
        raise RuntimeError('Build mcp-server first and make Node available')
    persona = json.loads(subprocess.check_output([node, str(ROOT / 'mcp-server/dist/persona.js')],
                                                text=True, encoding='utf-8', timeout=10))
    # Preserve the character, never ship the maintainer's personal profile.
    template = json.loads((ROOT / 'config/persona.example.json').read_text(encoding='utf-8'))
    persona['master'] = template['master']
    files = {f'hermes-integration/{name}': (ROOT / 'hermes-integration' / name).read_bytes() for name in MODULES}
    files['drivers/https_reader.py'] = (ROOT / 'drivers/https_reader.py').read_bytes()
    for name in ('__init__.py', '__main__.py'):
        files['alma_integration/' + name] = (ROOT / 'alma_integration' / name).read_bytes()
    for name in ('__init__.py', '__main__.py', 'catalog.py', 'transport.py', 'chat.py'):
        files['xiaonuan_adapters/' + name] = (ROOT / 'xiaonuan_adapters' / name).read_bytes()
    for path in sorted((ROOT / 'xiaonuan_adapters/specs').glob('*.json')):
        if path.is_symlink(): raise ValueError('symlink_adapter')
        files[path.relative_to(ROOT).as_posix()] = path.read_bytes()
    for name in CORE_FILES:
        files[f'xiaonuan_core/{name}'] = (ROOT / 'xiaonuan_core' / name).read_bytes()
    for path in sorted((ROOT / 'mcp-server/dist').rglob('*.js')):
        if path.is_symlink(): raise ValueError('symlink_build_artifact')
        files[path.relative_to(ROOT).as_posix()] = path.read_bytes()
    files['mcp-server/package.json'] = b'{"type":"module"}\n'
    for name in ['coding.example.json', 'life.example.json', 'memory.example.json', 'persona.example.json', 'hermes-addons.json']:
        files['config/' + name] = (ROOT / 'config' / name).read_bytes()
    files['config/persona.json'] = (json.dumps(persona, ensure_ascii=False, indent=2) + '\n').encode()
    files['init-persona.mjs'] = (ROOT / 'init-persona.mjs').read_bytes()
    files['install.py'] = (
        '"""Install the packaged Hermes plugin and reviewed addons."""\n'
        'import runpy\nimport sys\nfrom pathlib import Path\n'
        'if "--hermes" in sys.argv[1:]: sys.argv.remove("--hermes")\n'
        'folder = Path(__file__).resolve().parent / "hermes-integration"\n'
        'sys.path.insert(0, str(folder))\n'
        'runpy.run_path(str(folder / "install.py"), run_name="__main__")\n'
    ).encode()
    for path in sorted((ROOT / 'hermes-integration/skills/xiaonuan-mail').rglob('*')):
        if path.is_file():
            if path.is_symlink(): raise ValueError('symlink_skill_artifact')
            files[path.relative_to(ROOT).as_posix()] = path.read_bytes()
    # Keep the documentation's relative links valid in the standalone package.
    for name in ['server-installation.md', 'installation.md', 'hermes-addons.md', 'coding-cli.md',
                 'private-memory.md', 'portable-profile.md', 'runtime-adapters.md', 'personal-agent-completion.md', 'xiaonuan-regression-test.md']:
        files['docs/' + name] = (ROOT / 'docs' / name).read_bytes()
    files['hermes-integration/README.md'] = (ROOT / 'hermes-integration/README.md').read_bytes()
    files['dsh-plugin/README.md'] = (ROOT / 'dsh-plugin/README.md').read_bytes()
    files['INSTALL.md'] = (ROOT / 'docs/server-installation.md').read_bytes().replace(
        b'](hermes-addons.md)', b'](docs/hermes-addons.md)').replace(
        b'](private-memory.md)', b'](docs/private-memory.md)')
    files['CODING.md'] = (ROOT / 'docs/coding-cli.md').read_bytes()
    files['DESKTOP.md'] = (ROOT / 'dsh-plugin/README.md').read_bytes()
    files['verify.py'] = (ROOT / 'hermes-integration/verify-release.py').read_bytes()
    files['manifest.json'] = (json.dumps({
        'version': VERSION, 'kind': 'xiaonuan-hermes-runtime',
        'files': {name: hashlib.sha256(value).hexdigest() for name, value in files.items()},
    }, indent=2) + '\n').encode()
    target = ROOT / 'dist' / f'xiaonuan-server-{VERSION}.zip'
    target.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(target, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in sorted(files.items()):
            entry = zipfile.ZipInfo(f'xiaonuan-server-{VERSION}/{name}', date_time=(2026, 1, 1, 0, 0, 0))
            entry.compress_type = zipfile.ZIP_DEFLATED
            entry.external_attr = 0o100600 << 16
            archive.writestr(entry, data)
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    target.with_suffix('.zip.sha256').write_text(f'{digest}  {target.name}\n', encoding='utf-8')
    print(json.dumps({'path': str(target), 'files': len(files), 'sha256': digest}))


if __name__ == '__main__':
    build()
