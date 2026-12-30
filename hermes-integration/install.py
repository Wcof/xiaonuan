"""Install the built Soul plugin without changing Hermes authentication or restarting it."""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from portable import acquire_lock, default_home


CORE_FILES = ('__init__.py', '__main__.py', 'analyze.mjs', 'soul.py', 'memory.py', 'archive.py', 'semantic.py',
              'state.py', 'legacy.py', 'locks.py', 'companion.py', 'life.py', 'outbox.py', 'archive_runner.py',
              'identity.mjs', 'profile.py', 'turns.py', 'growth.py', 'runtime.py', 'worker.py')


def write_file(path, text):
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix='.soul-')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def systemd_quote(value):
    return json.dumps(str(value), ensure_ascii=False).replace('%', '%%')


def install(home, units, node, service_mode='auto'):
    if service_mode not in {'auto', 'systemd', 'portable'}:
        raise ValueError('Unknown service mode')
    if service_mode == 'auto':
        service_mode = 'systemd' if sys.platform.startswith('linux') else 'portable'
    try:
        ZoneInfo('Asia/Shanghai')
    except ZoneInfoNotFoundError:
        raise RuntimeError('IANA timezones unavailable; install tzdata in the Hermes Python environment') from None
    source = Path(__file__).resolve().parents[1]
    dist = source / 'mcp-server/dist'
    if (not (dist / 'core.js').is_file() or not (dist / 'persona.js').is_file()
            or not all((source / 'xiaonuan_core' / name).is_file() for name in CORE_FILES)):
        raise RuntimeError('Build the engine first: cd mcp-server && npm ci && npm run build:core')
    if not node or not Path(node).is_file() or not os.access(node, os.X_OK):
        raise RuntimeError('Node.js executable not found')
    # Load the actual dependency graph before creating backups or a runtime.
    subprocess.run([node, str(source / 'xiaonuan_core/analyze.mjs')], input='{"text":"check"}',
                   text=True, capture_output=True, encoding='utf-8', timeout=8, check=True)
    result = subprocess.run([node, str(dist / 'persona.js')], text=True,
                            capture_output=True, encoding='utf-8', timeout=8, check=True)
    persona = json.loads(result.stdout)
    home = home.expanduser().resolve()
    units = units.expanduser().resolve()
    if any(ord(c) < 32 for value in (str(home), str(units), str(node), sys.executable) for c in value):
        raise ValueError('Control characters are not allowed in installation paths')
    home.mkdir(parents=True, exist_ok=True, mode=0o700)
    with acquire_lock(home / '.xiaonuan-soul-install.lock'):
        stamp = datetime.now().strftime('%Y%m%d-%H%M%S-%f')
        runtime = home / 'runtime/xiaonuan-soul' / stamp
        plugin = home / 'plugins/xiaonuan-soul'
        targets = [plugin] + ([units / 'xiaonuan-soul-decay.service',
                   units / 'xiaonuan-soul-decay.timer', units / 'xiaonuan-soul-reflection.service',
                   units / 'xiaonuan-soul-reflection.timer'] if service_mode == 'systemd' else [])
        existing = [p for p in targets if p.exists()]
        if existing:
            backup = home / 'backups' / f'soul-{stamp}'
            backup.mkdir(parents=True, mode=0o700)
            for i, target in enumerate(existing):
                dest = backup / f'{i}-{target.name}'
                if target.is_dir():
                    shutil.copytree(target, dest)
                else:
                    shutil.copy2(target, dest)
            print('Backup:', backup)
        core = runtime / 'xiaonuan_core'
        core.mkdir(parents=True, mode=0o700)
        for name in CORE_FILES:
            shutil.copy2(source / 'xiaonuan_core' / name, core / name)
        integration = runtime / 'hermes-integration'
        integration.mkdir(parents=True, exist_ok=True, mode=0o700)
        for name in ['__init__.py', 'adapter.json', 'companion.py', 'life.py', 'outbox.py', 'life-admin.py',
                     'host-check.py', 'analyze.mjs', 'maintenance.py', 'identity_binding.py', 'identity-admin.py',
                     'portable.py', 'coding.py', 'archive_runner.py', 'memory-admin.py']:
            shutil.copy2(source / 'hermes-integration' / name, integration / name)
        shutil.copytree(dist, runtime / 'mcp-server/dist', dirs_exist_ok=True)
        (runtime / 'mcp-server/package.json').write_text('{"type":"module"}\n')
        (runtime / 'config').mkdir(mode=0o700)
        write_file(runtime / 'config/persona.json', json.dumps(persona, ensure_ascii=False))
        shutil.copy2(source / 'config/life.example.json', runtime / 'config/life.example.json')
        shutil.copy2(source / 'config/coding.example.json', runtime / 'config/coding.example.json')
        shutil.copy2(source / 'config/memory.example.json', runtime / 'config/memory.example.json')
        plugin.mkdir(parents=True, exist_ok=True, mode=0o700)
        loader = (
            'import importlib.util\nfrom pathlib import Path\n'
            f'_spec = importlib.util.spec_from_file_location("xiaonuan_soul_runtime", {str(integration / "__init__.py")!r})\n'
            '_runtime = importlib.util.module_from_spec(_spec)\n_spec.loader.exec_module(_runtime)\n'
            f'_runtime.ROOT = Path({str(runtime)!r})\n_runtime.STATE = Path({str(home / "state/xiaonuan-soul")!r})\n'
            f'_runtime.NODE = {str(node)!r}\n'
            'register = _runtime.register\ndecay_all = _runtime.decay_all\ndaily_reflect_all = _runtime.daily_reflect_all\n'
        )
        write_file(plugin / '__init__.py', loader)
        write_file(plugin / 'plugin.yaml', (source / 'hermes-integration/plugin.yaml').read_text(encoding='utf-8'))
        write_file(runtime / 'maintenance.json', json.dumps({
            'environment': {'HERMES_HOME': str(home)},
            'hourly': [sys.executable, str(integration / 'maintenance.py')],
            'daily': [sys.executable, str(integration / 'maintenance.py'), 'daily'],
            'daily_timezone': 'Asia/Shanghai', 'daily_time': '02:00',
        }, ensure_ascii=False, indent=2))
        if service_mode == 'portable':
            print('Installed:', plugin)
            print('Maintenance commands (no scheduler created):', runtime / 'maintenance.json')
            return
        units.mkdir(parents=True, exist_ok=True)
        for kind, argument, calendar in [('decay', '', 'hourly'),
                                         ('reflection', ' daily', '*-*-* 02:00:00 Asia/Shanghai')]:
            name = f'xiaonuan-soul-{kind}'
            write_file(units / f'{name}.service',
                '[Unit]\nDescription=XiaoNuan Soul maintenance\n\n[Service]\nType=oneshot\nUMask=0077\n'
                f'Environment={systemd_quote("HERMES_HOME=" + str(home))}\n'
                f'ExecStart={systemd_quote(sys.executable)} {systemd_quote(integration / "maintenance.py")}{argument}\n')
            write_file(units / f'{name}.timer',
                f'[Unit]\nDescription=XiaoNuan Soul {kind}\n\n[Timer]\nOnCalendar={calendar}\n'
                f'Persistent=true\nUnit={name}.service\n\n[Install]\nWantedBy=timers.target\n')
        print('Installed:', plugin)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--home', type=Path, default=default_home())
    parser.add_argument('--units', type=Path, default=Path('~/.config/systemd/user'))
    parser.add_argument('--service-mode', choices=['auto', 'systemd', 'portable'], default='auto',
                        help='auto: generate systemd units on Linux; portable elsewhere. Never starts services.')
    parser.add_argument('--addons', choices=['all', 'base', 'accounts', 'none'], default='all',
                        help='Install the reviewed skills and dependencies (default: all); none updates only Soul.')
    parser.add_argument('--hermes-source', type=Path, help='Hermes checkout; defaults to <home>/hermes-agent')
    parser.add_argument('--hermes', help='Hermes executable; defaults to PATH or ~/.local/bin/hermes')
    args = parser.parse_args(argv)
    try:
        if args.addons != 'none':
            import addons
            home = args.home.expanduser().resolve()
            executable = args.hermes or shutil.which('hermes') or str(Path.home() / '.local/bin/hermes')
            options = argparse.Namespace(part=args.addons, home=home,
                                         source=args.hermes_source or home / 'hermes-agent',
                                         hermes=executable, apply=False)
            # Reject incompatible hosts before replacing any Soul files.
            addons.install(options)
        install(args.home, args.units, shutil.which('node'), args.service_mode)
        if args.addons != 'none':
            options.apply = True
            addons.install(options)
        print('Installation complete. Account authorization and service activation are separate steps.')
        return 0
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f'Installation stopped: {exc}\nCompleted steps are preserved; resolve the error and rerun.', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
