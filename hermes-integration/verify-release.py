"""Read-only runtime preflight. No host/plugin/CLI installation and no model calls."""
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
from zoneinfo import ZoneInfo


def main():
    root = Path(__file__).resolve().parent
    manifest = json.loads((root / 'manifest.json').read_text(encoding='utf-8'))
    for name, expected in manifest['files'].items():
        path = (root / name).resolve()
        if root not in path.parents or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError('release_file_mismatch')
    if sys.version_info < (3, 9): raise ValueError('python_3_9_required')
    ZoneInfo('Asia/Shanghai')
    node = shutil.which('node')
    if not node: raise ValueError('node_required')
    version = subprocess.check_output([node, '--version'], text=True, timeout=5).strip()
    if int(version.lstrip('v').split('.')[0]) < 18: raise ValueError('node_18_required')
    persona = subprocess.run([node, str(root / 'mcp-server/dist/persona.js')],
                             capture_output=True, text=True, encoding='utf-8', timeout=10, check=True)
    if not json.loads(persona.stdout).get('ai'): raise ValueError('invalid_persona')
    probe = subprocess.run([sys.executable, '-B', '-m', 'xiaonuan_core'], cwd=root,
                           input='{"text":"check"}', capture_output=True, text=True, encoding='utf-8',
                           check=True, timeout=15)
    if 'xiaonuan_soul_context' not in json.loads(probe.stdout):
        raise ValueError('invalid_core_preview')
    subprocess.run([sys.executable, '-B', '-m', 'xiaonuan_adapters', 'list'], cwd=root,
                   capture_output=True, check=True, timeout=10)
    for name in ['portable', 'coding', 'archive_runner', 'soul', 'memory', 'archive', 'semantic']:
        folder = 'xiaonuan_core' if name in {'soul', 'memory', 'archive', 'semantic'} else 'hermes-integration'
        path = root / folder / f'{name}.py'
        spec = importlib.util.spec_from_file_location('verify_' + name, path)
        module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    print(json.dumps({'ok': True, 'version': manifest['version'], 'files_checked': len(manifest['files']),
                      'python': sys.version.split()[0], 'node': version,
                      'scope': 'offline_runtime_preflight', 'model_or_host_tested': False}, ensure_ascii=False))


if __name__ == '__main__':
    try: main()
    except Exception as exc:
        print(json.dumps({'ok': False, 'error': type(exc).__name__,
                          'next': '检查安装包完整性、Node.js 18+、Python 3.9+ 和 IANA 时区数据库。'}, ensure_ascii=False))
        raise SystemExit(1)
