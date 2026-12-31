"""Alma chat.system.transform hook with stable runner, core PAD injection, low-overhead pull, and non-text health."""
from datetime import datetime, timedelta
import json, os, re, shlex, shutil, subprocess, sys, time
from pathlib import Path
from xiaonuan_core import locks, portable, profile, state
from . import bot

CONFIG, RUNNER_PATH = Path.home() / '.config/alma/hooks.json', Path.home() / '.xiaonuan/bin/alma-hook-runner.sh'
EVENT, HOOK_BUDGET_SECONDS, AUTO_PULL_MIN_INTERVAL, NO_DIR_PULL_INTERVAL = 'chat.system.transform', 7.2, 15.0, 300.0
tag = lambda slug: 'xiaonuan-private-v1/' + slug

def read_config():
    if CONFIG.is_symlink(): raise ValueError('invalid_hooks_path')
    raw = CONFIG.read_bytes() if CONFIG.exists() else None
    cfg = json.loads(raw) if raw is not None else {}
    if not isinstance(cfg, dict) or not isinstance(cfg.get('hooks', {}), dict): raise ValueError('invalid_hooks')
    entries = cfg.get('hooks', {}).get(EVENT, [])
    if not isinstance(entries, list) or any(not isinstance(v, dict) for v in entries): raise ValueError('invalid_hook_entries')
    return raw, cfg, entries

registered = lambda slug, thread: any(r.get('id') == tag(slug) and r.get('thread') == thread
                                      and any(h.get('enabled', True) and h.get('command') for h in r.get('hooks', [])) for r in read_config()[2])

def update(slug, entry):
    bot._ensure_adapter_dir()
    with locks.acquire_lock(bot.ADAPTER_HOME / 'hooks.lock'):
        raw, cfg, entries = read_config()
        keep = [r for r in entries if r.get('id') != tag(slug)] + ([entry] if entry else [])
        if keep == entries: return
        cfg.setdefault('hooks', {})[EVENT] = keep
        if not keep: cfg['hooks'].pop(EVENT, None)
        if read_config()[0] != raw: raise RuntimeError('hooks_changed')
        CONFIG.parent.mkdir(parents=True, exist_ok=True, mode=0o700); state.write(CONFIG, cfg)

def _durable_alma():
    alma_bin = shutil.which('alma')
    if alma_bin and Path.home() / '.config/alma/scratch' in Path(alma_bin).parents:
        alma_bin = shutil.which(str(Path.home() / '.local/bin/alma'))
    if not alma_bin and (cand := Path.home() / '.local/bin/alma').is_file() and os.access(cand, os.X_OK): alma_bin = str(cand)
    return alma_bin

def _write_runner(repo_root, fallback_py, fallback_node, fallback_alma):
    if RUNNER_PATH.is_symlink() or RUNNER_PATH.parent.is_symlink(): raise ValueError('invalid_runner_path')
    RUNNER_PATH.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if os.name != 'nt': os.chmod(RUNNER_PATH.parent, 0o700)
    q = shlex.quote
    state.write_text(RUNNER_PATH, (
        f"#!/bin/sh\nset -eu\nREPO={q(str(repo_root))}\nFALLBACK_ALMA={q(str(fallback_alma))}\n"
        f'PY="$(command -v python3 2>/dev/null || true)"\n'
        f'for c in "$PY" /opt/homebrew/bin/python3 /usr/local/bin/python3 /usr/bin/python3 {q(str(fallback_py))}; do [ -n "$c" ] && [ -x "$c" ] && PY="$c" && break; done\n'
        f'NODE="$(command -v node 2>/dev/null || true)"\n'
        f'if [ -z "$NODE" ] || [ ! -x "$NODE" ]; then for d in "${{NVM_DIR:-$HOME/.nvm}}"/versions/node/*/bin/node; do [ -x "$d" ] && NODE="$d"; done; fi\n'
        f'for c in "$NODE" /opt/homebrew/bin/node /usr/local/bin/node {q(str(fallback_node))}; do [ -n "$c" ] && [ -x "$c" ] && NODE="$c" && break; done\n'
        f'ALMA="$HOME/.local/bin/alma"\n'
        f'if [ ! -x "$ALMA" ]; then c="$(command -v alma 2>/dev/null || true)"; case "$c" in *"/.config/alma/scratch/"*) ALMA="" ;; *) ALMA="$c" ;; esac; fi\n'
        f'[ -n "$ALMA" ] && [ -x "$ALMA" ] || ALMA="$FALLBACK_ALMA"\n'
        f'cd "$REPO" && exec "$PY" -m alma_integration.hooks "$1" "$2" "$ALMA" "$NODE"\n'))
    if os.name != 'nt': os.chmod(RUNNER_PATH, 0o700)
    return RUNNER_PATH

def install(slug, thread, *, repo_root=None):
    node, alma_bin = shutil.which('node'), _durable_alma()
    if not node or not alma_bin or not re.fullmatch(r'[a-zA-Z0-9_-]{1,160}', thread): raise ValueError('invalid_hook_environment')
    runner = _write_runner(repo_root or bot.ROOT, sys.executable, node, alma_bin)
    update(slug, {'id': tag(slug), 'thread': thread, 'matcher': '.*',
                  'hooks': [{'type': 'command', 'command': 'exec ' + shlex.join([str(runner), slug, thread]), 'timeout': 8000}]})

uninstall = lambda slug: update(slug, None)
private_thread = lambda info, slug, b: (info['id'] == b[1] and not info.get('parentThreadId')
                                        and info['metadata'].get('botDm', {}).get('slug') == slug
                                        and info['metadata'].get('botDm', {}).get('botId') == b[0])
_run_cli = lambda argv, timeout: subprocess.run(argv, capture_output=True, stdin=subprocess.DEVNULL, encoding='utf-8', timeout=timeout, check=True).stdout
query = lambda cli, *args: json.loads(_run_cli([cli, 'thread', *args, '--json'], 2))
host_soul = lambda cli, slug: _run_cli([cli, 'bot', 'soul', slug], 1.5).strip()
host_memory_note = lambda cli, slug, day: _run_cli([cli, 'bot', 'memory', slug, 'note', portable.validate_date(day)], 1.5)

def host_memory_show(cli, slug):
    if not isinstance(data := json.loads(_run_cli([cli, 'bot', 'memory', slug, 'show', '--json'], 1.5)), dict): raise ValueError('invalid_host_memory')
    return data

is_unedited_proposal_soul = lambda rec, s: rec.get('mode') == 'proposal' and bool(
    portable.is_empty_content(s) or (rec.get('proposal') and rec['proposal'] in s) or bot.digest(s) == rec.get('initial_soul_hash'))

def extract_note_days(mem_data):
    days = []
    for item in (mem_data.get('notes') or []):
        day = item.get('date') if isinstance(item, dict) else (item if isinstance(item, str) else None)
        if isinstance(day, str):
            try: days.append(portable.validate_date(day))
            except ValueError: pass
    return sorted(set(days))

def _memory_dir_sig(memory_dir, now):
    root = Path(memory_dir) if memory_dir else None
    if not root or root.is_symlink() or not root.is_dir(): return None
    today = datetime.fromtimestamp(now).date()
    recent, parts = sorted({today.isoformat(), (today - timedelta(days=1)).isoformat()}), []
    if (mf := root / 'MEMORY.md').is_file() and not mf.is_symlink():
        st = mf.stat(); parts.append(f'M:{st.st_mtime_ns}:{st.st_size}')
    for sub in (root, root / 'notes', root / 'daily', root / 'day_memory'):
        if sub.is_dir() and not sub.is_symlink():
            for day in recent:
                if (fp := sub / f'{day}.md').is_file() and not fp.is_symlink():
                    st = fp.stat(); parts.append(f'D:{day}:{st.st_mtime_ns}:{st.st_size}')
    return '|'.join(parts) or None

def _auto_pull(profile_home, record, slug, cli, soul_text, deadline, now):
    updates, pull_mode, manifest = {}, None, portable.verify(profile_home)
    if soul_text is not None and not portable.is_empty_content(soul_text) and not is_unedited_proposal_soul(record, soul_text):
        if (manifest['soul']['sha256'] if manifest['soul'] else None) != portable.digest(soul_text):
            portable.pull_write(profile_home, source=bot.ADAPTER_ID, soul=soul_text, now=now); pull_mode = 'soul'
    if deadline - time.monotonic() < 2.2: return updates, pull_mode or 'deferred'
    last_pull_at = record.get('hook_health', {}).get('last_pull_at') or 0.0
    sig = _memory_dir_sig(record.get('memory_dir'), now)
    due = (sig != record.get('last_memory_sig') and (now - last_pull_at) >= AUTO_PULL_MIN_INTERVAL) if sig is not None else ((now - last_pull_at) >= NO_DIR_PULL_INTERVAL)
    if not due: return updates, pull_mode
    mem_data = host_memory_show(cli, slug)
    if isinstance(mem_data.get('dir'), str) and mem_data['dir']:
        updates['memory_dir'] = mem_data['dir']
        if (new_sig := _memory_dir_sig(mem_data['dir'], now)) is not None: updates['last_memory_sig'] = new_sig
    elif sig is not None: updates['last_memory_sig'] = sig
    day_payload = {}
    for day in reversed(extract_note_days(mem_data)[-2:]):
        if deadline - time.monotonic() < 1.8: break
        day_payload[day] = host_memory_note(cli, slug, day)
    portable.pull_write(profile_home, source=bot.ADAPTER_ID,
                        memory=mem_data['memory'] if isinstance(mem_data.get('memory'), str) else portable.UNSET,
                        day_memory=day_payload or None, now=now)
    return updates, 'soul+memory' if pull_mode else 'memory'

def _classify_error(exc):
    code = str(exc) if isinstance(exc, (ValueError, RuntimeError, PermissionError)) else ''
    if re.fullmatch(r'[a-z][a-z0-9_]{1,63}', code): return code
    if isinstance(exc, subprocess.TimeoutExpired): return 'subprocess_timeout'
    if isinstance(exc, subprocess.CalledProcessError): return 'subprocess_failed'
    return 'executable_or_file_missing' if isinstance(exc, FileNotFoundError) else type(exc).__name__

def transform(event, slug, thread, cli, node):
    deadline = time.monotonic() + HOOK_BUDGET_SECONDS
    if event.get('hook') != EVENT or event['input'].get('threadId') != thread: return {}
    prompt = event['input']['systemPrompt']
    if not isinstance(prompt, str) or not prompt or not re.fullmatch('[a-z][a-z0-9-]{0,31}', slug) or not (path := bot.state_file()).exists(): return {}
    record = bot.load(path)
    if (record['slug'] != slug or record.get('binding', [None, None])[1] != thread
            or (record['mode'] == 'proposal' and bot.digest(record['prompt']) != record['soul_hash'])): return {}
    profile_home = Path(record['profile_home'])
    if profile.load(profile_home, node=node)['adapter'] != bot.ADAPTER_ID: return {}
    info = query(cli, 'info', thread)
    if not private_thread(info, slug, record['binding']): return {}
    total = info['messagesTotal']
    page = query(cli, 'messages', thread, '2', '--full', '--offset', str(max(0, total - 2)))
    if page['total'] != total or page.get('sourceTextTruncated') or page.get('hasMore'): return {}
    row = next((m for m in reversed(page['messages']) if m['message']['role'] == 'user'), None)
    if not row or row['threadId'] != thread or not row['id'] or row['id'] not in info['metadata']['activePath']: return {}
    if not (text := '\n'.join(p['text'] for p in row['message']['parts'] if p['type'] == 'text')).strip(): return {}

    result, turn_count = bot.advance_core(profile_home, row['id'], text, node=node)
    soul_text = pull_error = pull_mode = None; state_updates, now = {}, time.time()
    try:
        if deadline - time.monotonic() > 1.8: soul_text = host_soul(cli, slug)
        state_updates, pull_mode = _auto_pull(profile_home, record, slug, cli, soul_text, deadline, now)
    except Exception as exc: pull_error = 'pull_' + _classify_error(exc)

    host_managed = record['mode'] == 'attached'
    if record['mode'] == 'proposal':
        saved_soul = portable.verify(profile_home).get('soul') if soul_text is None else None
        host_managed = bool(saved_soul and saved_soul.get('source') == bot.ADAPTER_ID) if soul_text is None else not is_unedited_proposal_soul(record, soul_text)
        if not host_managed: prompt += '\n\n' + record['prompt']

    extra = json.dumps(result, ensure_ascii=False, separators=(',', ':'))
    notice = ('本轮情绪已由 XiaoNuan 自动分析并保存，不要再调用 alma emotion、set-context、'
              'set-base 或其他命令来查询、写入或同步情绪。单纯表达感受时直接对话，'
              '不调用工具。用户明确要求工具操作时按其请求和宿主权限处理。')
    if host_managed: notice += '只用本轮情绪建议微调语气，保留原有身份、职责、称呼、记忆和表达边界。'
    health_patch = {'last_ok_at': now, 'last_turn_count': turn_count, 'last_error': pull_error,
                    'last_error_at': now if pull_error else None, 'consecutive_errors': 0,
                    **({'last_pull_at': now, 'last_pull_mode': pull_mode} if pull_mode and pull_mode != 'deferred' else {})}
    try:
        with locks.acquire_lock(path.with_suffix('.lock'), timeout=1.5):
            latest = bot.load(path); latest.update(state_updates)
            latest['hook_health'] = {**bot.empty_health(), **latest.get('hook_health', {}), **health_patch}; bot.save(latest, path)
    except Exception: pass
    return {'updatedInput': {'systemPrompt': prompt + '\n\n' + extra + '\n' + notice}}

if __name__ == '__main__':
    try: print(json.dumps(transform(json.load(sys.stdin.buffer), *sys.argv[1:]), ensure_ascii=False))
    except Exception as exc:
        try:
            prev = bot.load().get('hook_health', {}).get('consecutive_errors', 0) if bot.state_file().exists() else 0
            bot.update_health({'last_error': _classify_error(exc), 'last_error_at': time.time(), 'consecutive_errors': int(prev) + 1})
        except Exception: pass
        print('{}')
