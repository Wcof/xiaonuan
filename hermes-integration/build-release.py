"""Build a credential/data-free Hermes runtime ZIP from the tested local build."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[1]
VERSION = '1.5.1'
MODULES = ['__init__.py', 'analyze.mjs', 'coding.py', 'companion.py', 'host-check.py',
           'identity-admin.py', 'identity_binding.py', 'install.py', 'life-admin.py',
           'life.py', 'maintenance.py', 'memory.py', 'outbox.py', 'plugin.yaml', 'portable.py']


def build():
    node = shutil.which('node')
    if not node or not (ROOT / 'mcp-server/dist/persona.js').is_file():
        raise RuntimeError('Build mcp-server first and make Node available')
    persona = json.loads(subprocess.check_output([node, str(ROOT / 'mcp-server/dist/persona.js')],
                                                text=True, encoding='utf-8', timeout=10))
    # Preserve the character, never ship the maintainer's personal profile.
    template = json.loads((ROOT / 'config/persona.example.json').read_text(encoding='utf-8'))
    persona['master'] = template['master']
    files = {f'hermes-integration/{name}': (ROOT / 'hermes-integration' / name).read_bytes() for name in MODULES}
    for path in sorted((ROOT / 'mcp-server/dist').rglob('*.js')):
        if path.is_symlink(): raise ValueError('symlink_build_artifact')
        files[path.relative_to(ROOT).as_posix()] = path.read_bytes()
    files['mcp-server/package.json'] = b'{"type":"module"}\n'
    for name in ['coding.example.json', 'life.example.json', 'persona.example.json']:
        files['config/' + name] = (ROOT / 'config' / name).read_bytes()
    files['config/persona.json'] = (json.dumps(persona, ensure_ascii=False, indent=2) + '\n').encode()
    files['init-persona.mjs'] = (ROOT / 'init-persona.mjs').read_bytes()
    files['INSTALL.md'] = (ROOT / 'docs/server-installation.md').read_bytes()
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
