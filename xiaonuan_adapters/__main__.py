"""Discover, validate and select trusted foreground tools."""
import argparse, sys
from pathlib import Path
from xiaonuan_core import profile, turns
from . import catalog, chat

ERRORS = {
    'profile_in_use': '档案已被占用，请先关闭原前台。', 'adapter_not_selected': '当前档案选用了其他入口，请先用 switch 切换。',
    'unknown_or_duplicate_adapter': '找不到唯一的适配器，请用 list 检查名称或显式指定 --manifest。',
    'executable_unavailable': '没有找到可执行文件，请检查安装位置和 PATH。档案未变更。',
    'absolute_non_conflicting_manifest_required': '外部声明需要绝对路径，且不能覆盖已有入口。',
    'invalid_adapter_identity_or_version': '请核对声明的 id 和 version。', 'invalid_transport_or_fields': '请核对 transport 和允许的字段。',
}

def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__); cmds = p.add_subparsers(dest='action', required=True); cmds.add_parser('list')
    for act in ('check', 'switch', 'chat'):
        c = cmds.add_parser(act)
        if act != 'check': c.add_argument('root', type=Path)
        c.add_argument('adapter'); c.add_argument('--manifest', type=Path, help='Absolute path to a trusted external manifest')
    args = p.parse_args(argv)
    try:
        if args.action == 'list':
            for n in catalog.names(): it = catalog.load(n); print(f'{it.id}\tv{turns.VERSION}\t{it.transport}')
            return
        ad = catalog.load(args.adapter, args.manifest)
        if args.action == 'chat': return sys.exit('该入口使用原生插件，请在选定后从宿主启动。') if ad.transport == 'hooks' else chat.interact(args.root, ad)
        ad.check()
        if args.action == 'switch': profile.configure(args.root, 'switch', ad.id); print('前台已切换到 ' + ad.id + '，未启动工具。')
        else: print('原生插件声明有效，未检查宿主或启动插件。' if ad.transport == 'hooks' else '适配器声明有效，已定位可执行文件。未调用模型。')
    except Exception as exc:
        sys.exit(ERRORS.get(str(exc), '请检查适配器、可执行文件、档案与前台锁。' + type(exc).__name__))

if __name__ == '__main__': main()
