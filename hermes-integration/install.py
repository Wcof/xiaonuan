"""Install the built Soul plugin without changing Hermes authentication or restarting it."""
import argparse, json, os, shutil, subprocess, sys, tempfile
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from portable import acquire_lock, default_home

CORE_FILES = ('__init__.py', '__main__.py', 'analyze.mjs', 'soul.py', 'memory.py', 'archive.py', 'semantic.py', 'state.py', 'legacy.py',
              'locks.py', 'companion.py', 'life.py', 'outbox.py', 'archive_runner.py', 'identity.mjs', 'portable.py', 'profile.py', 'turns.py', 'growth.py', 'runtime.py', 'worker.py')
INTEGRATION_FILES = ('__init__.py', 'adapter.json', 'companion.py', 'life.py', 'outbox.py', 'life-admin.py', 'host-check.py', 'analyze.mjs',
                     'maintenance.py', 'identity_binding.py', 'identity-admin.py', 'portable.py', 'coding.py', 'archive_runner.py', 'memory-admin.py')
systemd_quote = lambda v: json.dumps(str(v), ensure_ascii=False).replace('%', '%%')

def write_file(path, text):
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix='.soul-')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f: f.write(text); f.flush(); os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def install(home, units, node, service_mode='auto'):
    if service_mode not in {'auto', 'systemd', 'portable'}: raise ValueError('Unknown service mode')
    if service_mode == 'auto': service_mode = 'systemd' if sys.platform.startswith('linux') else 'portable'
    try: ZoneInfo('Asia/Shanghai')
    except ZoneInfoNotFoundError: raise RuntimeError('IANA timezones unavailable; install tzdata in the Hermes Python environment') from None
    source = Path(__file__).resolve().parents[1]; dist = source / 'mcp-server/dist'
    if not (dist / 'core.js').is_file() or not (dist / 'persona.js').is_file() or not all((source / 'xiaonuan_core' / n).is_file() for n in CORE_FILES):
        raise RuntimeError('Build the engine first: cd mcp-server && npm ci && npm run build:core')
    if not node or not Path(node).is_file() or not os.access(node, os.X_OK): raise RuntimeError('Node.js executable not found')
    subprocess.run([node, str(source / 'xiaonuan_core/analyze.mjs')], input='{"text":"check"}', text=True, capture_output=True, encoding='utf-8', timeout=8, check=True)
    persona = json.loads(subprocess.run([node, str(dist / 'persona.js')], text=True, capture_output=True, encoding='utf-8', timeout=8, check=True).stdout)
    home, units = home.expanduser().resolve(), units.expanduser().resolve()
    if any(ord(c) < 32 for val in (str(home), str(units), str(node), sys.executable) for c in val): raise ValueError('Control characters are not allowed in installation paths')
    home.mkdir(parents=True, exist_ok=True, mode=0o700)
    with acquire_lock(home / '.xiaonuan-soul-install.lock'):
        stamp = datetime.now().strftime('%Y%m%d-%H%M%S-%f')
        runtime, plugin = home / 'runtime/xiaonuan-soul' / stamp, home / 'plugins/xiaonuan-soul'
        existing = [p for p in [plugin, *([units / f'xiaonuan-soul-{k}.{ext}' for k in ('decay', 'reflection') for ext in ('service', 'timer')] if service_mode == 'systemd' else [])] if p.exists()]
        if existing:
            backup = home / 'backups' / f'soul-{stamp}'; backup.mkdir(parents=True, mode=0o700)
            for i, t in enumerate(existing): (shutil.copytree if t.is_dir() else shutil.copy2)(t, backup / f'{i}-{t.name}')
            print('Backup:', backup)
        for folder, names in (('xiaonuan_core', CORE_FILES), ('hermes-integration', INTEGRATION_FILES)):
            (runtime / folder).mkdir(parents=True, exist_ok=True, mode=0o700)
            for n in names: shutil.copy2(source / folder / n, runtime / folder / n)
        shutil.copytree(dist, runtime / 'mcp-server/dist', dirs_exist_ok=True); (runtime / 'mcp-server/package.json').write_text('{"type":"module"}\n')
        (runtime / 'config').mkdir(mode=0o700); write_file(runtime / 'config/persona.json', json.dumps(persona, ensure_ascii=False))
        for n in ('life.example.json', 'coding.example.json', 'memory.example.json'): shutil.copy2(source / 'config' / n, runtime / 'config' / n)
        plugin.mkdir(parents=True, exist_ok=True, mode=0o700); integ = runtime / 'hermes-integration'
        write_file(plugin / '__init__.py', f'import importlib.util\nfrom pathlib import Path\n_spec = importlib.util.spec_from_file_location("xiaonuan_soul_runtime", {str(integ / "__init__.py")!r})\n_runtime = importlib.util.module_from_spec(_spec)\n_spec.loader.exec_module(_runtime)\n_runtime.ROOT = Path({str(runtime)!r})\n_runtime.STATE = Path({str(home / "state/xiaonuan-soul")!r})\n_runtime.NODE = {str(node)!r}\nregister, decay_all, daily_reflect_all = _runtime.register, _runtime.decay_all, _runtime.daily_reflect_all\n')
        write_file(plugin / 'plugin.yaml', (source / 'hermes-integration/plugin.yaml').read_text(encoding='utf-8'))
        write_file(runtime / 'maintenance.json', json.dumps({'environment': {'HERMES_HOME': str(home)}, 'hourly': [sys.executable, str(integ / 'maintenance.py')], 'daily': [sys.executable, str(integ / 'maintenance.py'), 'daily'], 'daily_timezone': 'Asia/Shanghai', 'daily_time': '02:00'}, ensure_ascii=False, indent=2))
        if service_mode == 'portable': print('Installed:', plugin); print('Maintenance commands (no scheduler created):', runtime / 'maintenance.json'); return
        units.mkdir(parents=True, exist_ok=True)
        for kind, arg, cal in [('decay', '', 'hourly'), ('reflection', ' daily', '*-*-* 02:00:00 Asia/Shanghai')]:
            name = f'xiaonuan-soul-{kind}'
            write_file(units / f'{name}.service', f'[Unit]\nDescription=XiaoNuan Soul maintenance\n\n[Service]\nType=oneshot\nUMask=0077\nEnvironment={systemd_quote("HERMES_HOME=" + str(home))}\nExecStart={systemd_quote(sys.executable)} {systemd_quote(integ / "maintenance.py")}{arg}\n')
            write_file(units / f'{name}.timer', f'[Unit]\nDescription=XiaoNuan Soul {kind}\n\n[Timer]\nOnCalendar={cal}\nPersistent=true\nUnit={name}.service\n\n[Install]\nWantedBy=timers.target\n')
        print('Installed:', plugin)

def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--home', type=Path, default=default_home()); p.add_argument('--units', type=Path, default=Path('~/.config/systemd/user'))
    p.add_argument('--service-mode', choices=['auto', 'systemd', 'portable'], default='auto')
    p.add_argument('--addons', choices=['all', 'base', 'accounts', 'none'], default='all')
    p.add_argument('--hermes-source', type=Path); p.add_argument('--hermes'); a = p.parse_args(argv)
    try:
        if a.addons != 'none':
            import addons
            home = a.home.expanduser().resolve(); exe = a.hermes or shutil.which('hermes') or str(Path.home() / '.local/bin/hermes')
            opts = argparse.Namespace(part=a.addons, home=home, source=a.hermes_source or home / 'hermes-agent', hermes=exe, apply=False)
            addons.install(opts)
        install(a.home, a.units, shutil.which('node'), a.service_mode)
        if a.addons != 'none': opts.apply = True; addons.install(opts)
        print('Installation complete. Account authorization and service activation are separate steps.'); return 0
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f'Installation stopped: {exc}\nCompleted steps are preserved; resolve the error and rerun.', file=sys.stderr); return 1

if __name__ == '__main__': sys.exit(main())
