"""Read-only runtime preflight. No host/plugin/CLI installation and no model calls."""
import hashlib, importlib.util, json, shutil, subprocess, sys
from pathlib import Path
from zoneinfo import ZoneInfo

def main():
    root = Path(__file__).resolve().parent; manifest = json.loads((root / 'manifest.json').read_text(encoding='utf-8'))
    for name, exp in manifest['files'].items():
        p = (root / name).resolve()
        if root not in p.parents or hashlib.sha256(p.read_bytes()).hexdigest() != exp: raise ValueError('release_file_mismatch')
    if sys.version_info < (3, 9): raise ValueError('python_3_9_required')
    ZoneInfo('Asia/Shanghai')
    if not (node := shutil.which('node')): raise ValueError('node_required')
    ver = subprocess.check_output([node, '--version'], text=True, timeout=5).strip()
    if int(ver.lstrip('v').split('.')[0]) < 18: raise ValueError('node_18_required')
    if not json.loads(subprocess.run([node, str(root / 'mcp-server/dist/persona.js')], capture_output=True, text=True, encoding='utf-8', timeout=10, check=True).stdout).get('ai'):
        raise ValueError('invalid_persona')
    if 'xiaonuan_soul_context' not in json.loads(subprocess.run([sys.executable, '-B', '-m', 'xiaonuan_core'], cwd=root, input='{"text":"check"}', capture_output=True, text=True, encoding='utf-8', check=True, timeout=15).stdout):
        raise ValueError('invalid_core_preview')
    subprocess.run([sys.executable, '-B', '-m', 'xiaonuan_adapters', 'list'], cwd=root, capture_output=True, check=True, timeout=10)
    for n in ['portable', 'coding', 'archive_runner', 'soul', 'memory', 'archive', 'semantic']:
        sp = importlib.util.spec_from_file_location('verify_' + n, root / ('xiaonuan_core' if n in {'soul', 'memory', 'archive', 'semantic'} else 'hermes-integration') / f'{n}.py')
        m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
    print(json.dumps({'ok': True, 'version': manifest['version'], 'files_checked': len(manifest['files']), 'python': sys.version.split()[0], 'node': ver, 'scope': 'offline_runtime_preflight', 'model_or_host_tested': False}, ensure_ascii=False))

if __name__ == '__main__':
    try: main()
    except Exception as exc: print(json.dumps({'ok': False, 'error': type(exc).__name__, 'next': '检查安装包完整性、Node.js 18+、Python 3.9+ 和 IANA 时区数据库。'}, ensure_ascii=False)); raise SystemExit(1)
