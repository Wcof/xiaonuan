"""Discover, validate, select and synchronize trusted foreground tools."""
import argparse, json, sys
from pathlib import Path
from xiaonuan_core import profile, turns
from . import catalog, chat, sync

ERRORS = {
    'profile_in_use': '档案已被占用，请先关闭原前台。',
    'adapter_not_selected': '当前档案选用了其他入口，请先用 switch 切换。',
    'unknown_or_duplicate_adapter': '找不到唯一的适配器，请用 list 检查名称或显式指定 --manifest。',
    'executable_unavailable': '没有找到可执行文件，请检查安装位置和 PATH。档案未变更。',
    'absolute_non_conflicting_manifest_required': '外部声明需要绝对路径，且不能覆盖已有入口。',
    'invalid_adapter_identity_or_version': '请核对声明的 id 和 version。',
    'invalid_transport_or_fields': '请核对 transport 和允许的字段。',
    'adapter_sync_not_supported': '该适配器暂未实现 pull/push/detach 同步协议。',
    'push_confirmation_required': '写入外部宿主必须显式传入 --confirm 确认。',
    'invalid_push_fields': '--only 仅允许 soul,memory,day_memory 的组合。',
    'active_hook_detach_required': '当前前台钩子仍处于激活状态，请先执行 detach 完成最后一次 pull 并卸载钩子（或加 --force 强制切换）。',
    'alma_bot_not_bound': '当前适配器尚未完成私聊绑定，请先完成 connect 或 attach。',
    'profile_binding_mismatch': '宿主绑定指向其他档案路径，拒绝跨档案操作。',
    'binding_changed': '宿主 Bot ID 或私聊线程与本地绑定不一致，拒绝写入。',
    'host_write_forbidden_in_chat_run_in_local_terminal': '聊天沙箱禁止跨 Bot 写入宿主，请在本机终端执行 push --confirm。',
}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    cmds = p.add_subparsers(dest='action', required=True)
    cmds.add_parser('list')
    for act in ('check', 'switch', 'chat', 'pull', 'push', 'detach', 'status'):
        c = cmds.add_parser(act)
        if act != 'check': c.add_argument('root', type=Path)
        c.add_argument('adapter')
        if act in ('check', 'switch', 'chat'): c.add_argument('--manifest', type=Path)
        if act == 'switch': c.add_argument('--force', action='store_true')
        if act == 'pull':
            c.add_argument('--full', action='store_true'); c.add_argument('--allow-empty', action='store_true')
        if act == 'push':
            c.add_argument('--confirm', action='store_true'); c.add_argument('--only')
        if act == 'detach': c.add_argument('--skip-pull', action='store_true')

    a = p.parse_args(argv)
    try:
        if a.action == 'list':
            for n in catalog.names():
                it = catalog.load(n); print(f'{it.id}\tv{turns.VERSION}\t{it.transport}')
            return
        if a.action in ('pull', 'push', 'detach', 'status'):
            res = (sync.pull(a.root, a.adapter, full=a.full, allow_empty=a.allow_empty) if a.action == 'pull' else
                   sync.push(a.root, a.adapter, confirm=a.confirm, only=a.only.split(',') if a.only else None) if a.action == 'push' else
                   sync.detach(a.root, a.adapter, skip_pull=a.skip_pull) if a.action == 'detach' else
                   sync.status(a.root, a.adapter))
            print(json.dumps(res, ensure_ascii=False, indent=2)); return
        ad = catalog.load(a.adapter, a.manifest)
        if a.action == 'chat':
            return sys.exit('该入口使用原生插件，请在选定后从宿主启动。') if ad.transport == 'hooks' else chat.interact(a.root, ad)
        ad.check()
        if a.action == 'switch':
            cur = profile.load(a.root)['adapter']
            if cur != ad.id and not a.force and sync.has_active_hook(a.root, cur):
                raise RuntimeError('active_hook_detach_required')
            profile.configure(a.root, 'switch', ad.id)
            print('前台已切换到 ' + ad.id + '，未启动工具。')
        else:
            print('原生插件声明有效，未检查宿主或启动插件。' if ad.transport == 'hooks' else '适配器声明有效，已定位可执行文件。未调用模型。')
    except Exception as exc:
        sys.exit(ERRORS.get(str(exc), '请检查适配器、可执行文件、档案与前台锁。' + type(exc).__name__))


if __name__ == '__main__':
    main()
