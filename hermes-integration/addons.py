#!/usr/bin/env python3
"""Install reviewed Hermes capabilities on the explicitly selected host."""
from __future__ import annotations

import argparse, hashlib, json, os, platform, shutil, subprocess, sys, tarfile, tempfile, urllib.request
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANIFEST, MAIL_SKILL, MAX_DOWNLOAD = ROOT / 'config/hermes-addons.json', ROOT / 'hermes-integration/skills/xiaonuan-mail', 64 * 1024 * 1024
digest = lambda data: hashlib.sha256(data).hexdigest()

def run(argv, *, env=None, timeout=180) -> str:
    res = subprocess.run([str(v) for v in argv], env=env, text=True, encoding='utf-8', capture_output=True, timeout=timeout)
    if res.returncode: raise RuntimeError(f"{Path(str(argv[0])).name} {argv[1]} failed (exit {res.returncode}): {(res.stderr or res.stdout)[-1800:]}")
    return res.stdout.strip()

def atomic_new_or_equal(path: Path, content: bytes, mode=0o600) -> str:
    if any(p.is_symlink() for p in (path, *path.parents)): raise ValueError(f'Refusing symlink: {path}')
    if path.exists():
        if not path.is_file() or path.read_bytes() != content: raise ValueError(f'Existing file differs; preserved: {path}')
        return 'present'
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix='.addons-', dir=path.parent); temp = Path(name)
    try:
        with os.fdopen(fd, 'wb') as f: f.write(content); f.flush(); os.fsync(f.fileno())
        os.chmod(temp, mode); os.link(temp, path); return 'installed'
    finally: temp.unlink(missing_ok=True)

def target_name(system=None, machine=None) -> str:
    mach = {'amd64': 'x86_64', 'arm64': 'aarch64'}.get((m := (machine or platform.machine()).lower()), m)
    target = f"{mach}-{(system or platform.system()).lower()}"
    if target not in {'x86_64-linux', 'aarch64-linux', 'x86_64-darwin', 'aarch64-darwin', 'x86_64-windows'}: raise ValueError(f'No reviewed Himalaya binary for {target}')
    return target

def verified_binary(archive: Path, expected: str, binary_name: str) -> bytes:
    data = archive.read_bytes()
    if len(data) > MAX_DOWNLOAD or digest(data) != expected: raise ValueError('Himalaya archive checksum mismatch; nothing executed')
    with tarfile.open(archive, 'r:gz') as bundle:
        members = [m for m in bundle if m.name in (binary_name, './' + binary_name)]
        if len(members) != 1 or not members[0].isfile() or members[0].size > MAX_DOWNLOAD: raise ValueError('Release archive does not contain one regular executable')
        with bundle.extractfile(members[0]) as stream: return stream.read(MAX_DOWNLOAD + 1)

def download(url: str, path: Path) -> None:
    with urllib.request.urlopen(url, timeout=60) as resp:
        if not resp.url.startswith('https://'): raise ValueError('Non-HTTPS release redirect')
        payload = resp.read(MAX_DOWNLOAD + 1)
    if len(payload) > MAX_DOWNLOAD: raise ValueError('Release download exceeds size limit')
    atomic_new_or_equal(path, payload)

def install_binary(home: Path, tool: str, spec: dict) -> dict:
    target = target_name(); name = tool + ('.exe' if target.endswith('windows') else '')
    store = home / 'tools/xiaonuan-addons' / f"{tool}-{spec['version']}"; archive = store / f'{tool}.{target}.tgz'
    if any(p.is_symlink() for p in (archive, *archive.parents)): raise ValueError(f'Refusing symlink: {archive}')
    if not archive.exists(): download(f"https://github.com/pimalaya/{tool}/releases/download/v{spec['version']}/{archive.name}", archive)
    data = verified_binary(archive, spec['sha256'][target], name); binary = store / 'bin' / name
    action, version = atomic_new_or_equal(binary, data, 0o755), run([binary, '--version'], timeout=20)
    fields = version.splitlines()[0].split() if version else []
    if len(fields) < 2 or fields[0] != tool or fields[1].removeprefix('v') != spec['version']: raise ValueError('Downloaded CLI reports an unexpected version')
    return {'action': action, 'binary': str(binary), 'sha256': digest(data), 'version': version}

def install_mail(home: Path, manifest: dict) -> dict:
    dest, srcs = home / 'skills/email/xiaonuan-mail', [p for p in MAIL_SKILL.rglob('*') if p.is_file()]
    for src in srcs:
        tf = dest / src.relative_to(MAIL_SKILL)
        if any(p.is_symlink() for p in (tf, *tf.parents)): raise ValueError(f'Refusing symlink: {tf}')
        if tf.exists() and tf.read_bytes() != src.read_bytes(): raise ValueError(f'Existing mail skill differs; preserved: {tf}')
    clients = {n: install_binary(home, n, manifest[n]) for n in ('himalaya', 'ortie')}
    for src in sorted(srcs, key=lambda p: p.name == 'SKILL.md'): atomic_new_or_equal(dest / src.relative_to(MAIL_SKILL), src.read_bytes())
    return {'clients': clients, 'accounts': 'pending_user_authorization'}

@contextmanager
def install_lock(home: Path):
    path = home / '.xiaonuan-addons.lock'; fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try: os.write(fd, str(os.getpid()).encode()); os.close(fd); yield
    finally: path.unlink()

def source_skill(source: Path, identifier: str) -> Path:
    if identifier.startswith('official/'):
        p = source / 'optional-skills' / identifier[9:] / 'SKILL.md'
        if not p.is_file(): raise ValueError(f'Missing pinned source skill: {identifier}')
        return p
    paths = list((source / 'skills').glob(f'*/{identifier}/SKILL.md'))
    if len(paths) != 1: raise ValueError(f'Ambiguous or missing pinned source skill: {identifier}')
    return paths[0]

def install(args) -> dict:
    home, source, cli = Path(args.home).expanduser().resolve(), Path(args.source).expanduser().resolve(), Path(args.hermes).expanduser().absolute()
    if not home.is_dir() or not (home / 'config.yaml').is_file() or not cli.is_file(): raise ValueError('Select an existing configured Hermes home and its executable')
    manifest, commit = json.loads(MANIFEST.read_text(encoding='utf-8')), run(['git', '-C', source, 'rev-parse', 'HEAD'])
    if commit != manifest['hermes_commit']: raise ValueError('Hermes revision differs from reviewed manifest; review compatibility first')
    base, accounts = args.part in ('base', 'all'), args.part in ('accounts', 'all')
    idents = (manifest['base_skills'] if base else []) + (manifest['account_skills'] if accounts else [])
    run(['git', '-C', source, 'diff', '--quiet', 'HEAD', '--', *[source_skill(source, i).parent.relative_to(source) for i in idents], 'hermes_cli', 'tools', 'pm', 'pyproject.toml', 'uv.lock'])
    if accounts: target_name()
    plan = {'part': args.part, 'home': str(home), 'source_commit': commit, 'skills': idents, 'mail': accounts, 'documents_environment': base, 'apply': args.apply}
    print(json.dumps(plan, ensure_ascii=False, indent=2), flush=True)
    if not args.apply: return plan
    env = {**os.environ, 'HERMES_HOME': str(home), 'PYTHONUTF8': '1', 'PATH': str(cli.parent) + os.pathsep + os.environ.get('PATH', '')}
    with install_lock(home):
        backup = home / 'backups' / f"addons-{args.part}-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S-%fZ')}"; backup.mkdir(parents=True, mode=0o700)
        if (home / 'skills').exists(): shutil.copytree(home / 'skills', backup / 'skills', symlinks=True)
        receipt = {**plan, 'backup': str(backup), 'results': [], 'status': 'running'}
        try:
            for ident in idents:
                out, name = run([cli, 'skills', 'install', ident, '--yes'], env=env), ident.rsplit('/', 1)[-1]
                found = list((home / 'skills').glob(f'*/{name}/SKILL.md'))
                if not found: raise RuntimeError(f'Skill {name} not present after CLI installation: {out[-500:]}')
                receipt['results'].append({'skill': ident, 'path': str(found[0]), 'sha256': digest(found[0].read_bytes())})
            if base:
                docs_py = run([cli, 'pm', 'environment', 'documents', '--extra', 'documents', '--extra', 'documents-pdf'], env=env, timeout=900)
                if not Path(docs_py).is_file(): raise RuntimeError('Hermes PM did not return a documents interpreter')
                run([docs_py, '-c', 'import docx,pptx,openpyxl,pypdf,pdfplumber,pypdfium2,reportlab'], env=env)
                receipt['documents_python'] = docs_py; run([cli, 'pm', 'install', 'chromium'], env=env, timeout=900); receipt['browser'] = 'package_present; live_probe_required'
            if accounts: receipt['mail'] = install_mail(home, manifest)
            receipt['status'] = 'complete'
        except BaseException: receipt['status'] = 'failed; completed steps preserved; rerun after resolving failure'; raise
        finally: atomic_new_or_equal(backup / 'receipt.json', (json.dumps(receipt, ensure_ascii=False, indent=2) + '\n').encode())
        return receipt

def main():
    p = argparse.ArgumentParser(description=__doc__); p.add_argument('--part', default='all', choices=('all', 'base', 'accounts'))
    for f in ('--home', '--source', '--hermes'): p.add_argument(f, required=True)
    p.add_argument('--apply', action='store_true')
    try: install(p.parse_args()); return 0
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as exc: print(f'Installation stopped: {exc}', file=sys.stderr); return 1

if __name__ == '__main__': sys.exit(main())
