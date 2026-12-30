"""Validated, transactional memory operations for a trusted private turn."""
from datetime import datetime
import math
import re
import time
from zoneinfo import ZoneInfo

from . import memory, archive

NEEDS = memory.NEEDS
PREFERENCE_KEY = '@response_preference'
MEMORY_CAPABILITIES = {'authorized_facts': True, 'persistent_period_summaries': True,
                       'structured_documents': True, 'topic_lifecycle': True}
ACTIONS = {
    'list': ((), ()), 'profile': ((), ()), 'status': ((), ()), 'search': (('query',), ()),
    'documents': ((), ('offset', 'limit')),
    'semantic_search': (('query',), ()),
    'summary': (('level', 'period'), ()),
    'summarize': (('level', 'period', 'evidence'), ()),
    'summaries': ((), ('offset', 'limit')),
    'topic': (('key',), ()), 'topics': ((), ()),
    'topic_update': (('key', 'operation', 'evidence'), ()),
    'source': (('ref',), ()),
    'history': (('key',), ()), 'undo': (('key', 'evidence'), ()),
    'forget_all': (('evidence',), ()), 'resume_memory': (('evidence',), ()),
    'remember': (('key', 'evidence'), ('kind', 'section', 'field', 'value')),
    'correct': (('key', 'evidence'), ('kind', 'section', 'field', 'value')), 'forget': (('key', 'evidence'), ()),
    'preference': (('evidence', 'need'), ()), 'cancel': (('key', 'evidence'), ()),
    'schedule': (('key', 'evidence', 'due_at'), ('timezone', 'quiet_start', 'quiet_end')),
}

SCHEMA = {
    'name': 'xiaonuan_companion',
    'description': ('管理当前用户私有记忆、长期回应偏好和授权单次跟进。严格按 action 分支传参，不添加无关字段。'
                    'evidence 逐字保留本轮授权原话，包括“请记住”“更正”“以后”等授权词，不能只截取事实。'
                    '例：{"action":"remember","key":"颜色","evidence":"请记住，我喜欢蓝色","kind":"preference"}；'
                    '{"action":"correct","key":"颜色","evidence":"更正一下，颜色改成绿色"}；'
                    '{"action":"preference","need":"listen","evidence":"以后我难过时先听我说"}。'
                    'remember 不安排提醒；schedule 成功才登记单次跟进，pending／queued 不等于已送达。'),
    'parameters': {'type': 'object', 'additionalProperties': False,
        'properties': {
            'action': {'type': 'string', 'enum': list(ACTIONS)},
            'query': {'type': 'string', 'minLength': 1, 'maxLength': 2000, 'description': '仅 search 使用。'},
            'key': {'type': 'string', 'minLength': 1, 'maxLength': 80, 'description': '稳定事项名称；先 list 核对已有 key，再更正、遗忘或撤销；preference 不传 key。'},
            'evidence': {'type': 'string', 'minLength': 1, 'maxLength': 500, 'description': '逐字引用本轮用户授权原话，必须保留授权词，不仅引用事实；禁止转述或补写。'},
            'kind': {'type': 'string', 'enum': ['experience', 'preference', 'unfinished']},
            'section': {'type': 'string', 'enum': list(archive.PROFILE_FIELDS)},
            'field': {'type': 'string', 'enum': sorted(set.union(*archive.PROFILE_FIELDS.values()))},
            'value': {'type': 'string', 'minLength': 1, 'maxLength': 200, 'description': '结构化字段值，必须逐字包含于本轮 evidence；与 section、field 一起传，不推断诊断。'},
            'need': {'type': 'string', 'enum': list(NEEDS)},
            'due_at': {'type': 'string', 'minLength': 1, 'maxLength': 64, 'description': '仅 schedule 使用，带 UTC 偏移的 ISO 8601 时间，未来 90 天内；不明确先问用户。'},
            'timezone': {'type': 'string', 'minLength': 1, 'maxLength': 80, 'description': '仅 schedule 使用，IANA 时区，默认 Asia/Shanghai。'},
            'quiet_start': {'type': 'integer', 'minimum': 0, 'maximum': 23},
            'quiet_end': {'type': 'integer', 'minimum': 0, 'maximum': 23},
            'offset': {'type': 'integer', 'minimum': 0, 'maximum': 20000},
            'limit': {'type': 'integer', 'minimum': 1, 'maximum': 100},
            'level': {'type': 'string', 'enum': list(archive.LEVELS)},
            'period': {'type': 'string', 'minLength': 4, 'maxLength': 10, 'description': 'day: YYYY-MM-DD；week: ISO YYYY-Www；month: YYYY-MM；year: YYYY。'},
            'operation': {'type': 'string', 'enum': ['activate', 'archive', 'reopen']},
            'ref': {'type': 'string', 'minLength': 1, 'maxLength': 80},
        }, 'required': ['action']},
}
# One source defines both the advertised action contract and runtime validation.
SCHEMA['parameters']['oneOf'] = [
    {'type': 'object', 'additionalProperties': False,
     'properties': {'action': {'enum': [action]}, **{field: {} for field in required + optional}},
     'required': ['action', *required]}
    for action, (required, optional) in ACTIONS.items()
]


class RequestError(ValueError):
    def __init__(self, code, guidance, **details):
        super().__init__(code)
        self.response = {'ok': False, 'error': code, 'action': guidance, **details}


def validate_request(args):
    if not isinstance(args, dict) or set(args) - set(SCHEMA['parameters']['properties']):
        raise RequestError('INVALID_ARGUMENTS', '仅传工具声明的字段；不要添加 owner、用户身份或其他字段。')
    action = args.get('action')
    if not isinstance(action, str) or action not in ACTIONS:
        raise RequestError('UNKNOWN_ACTION', 'action 必须是工具声明的操作名称。')
    required, optional = ACTIONS[action]
    fields = set(required + optional)
    details = {'allowed_fields': sorted(fields), 'required_fields': list(required)}
    if set(args) - fields - {'action'}:
        raise RequestError('UNEXPECTED_FIELDS', '删除当前 action 不允许的字段，再按分支契约调用。', **details)
    if set(required) - set(args):
        raise RequestError('MISSING_FIELDS', '补齐当前 action 的必填字段；授权或时间不明确时先询问用户。', **details)
    for field, value in args.items():
        schema = SCHEMA['parameters']['properties'][field]
        if schema['type'] == 'string' and (not isinstance(value, str) or not value.strip()
                or len(value) > schema.get('maxLength', 2000) or chr(0) in value):
            raise RequestError('INVALID_FIELD', '检查字段的类型、非空要求和长度上限。')
        if schema['type'] == 'integer' and (type(value) is not int or not schema['minimum'] <= value <= schema['maximum']):
            raise RequestError('INVALID_FIELD', '整数字段须在工具声明的范围内。')
        if 'enum' in schema and value not in schema['enum']:
            raise RequestError('INVALID_FIELD', '字段必须使用工具声明的枚举值。')
    return action


def profile(state):
    p = state.get('companion', {'memories': {}, 'need': 'auto', 'followups': {}, 'last_contact': None})
    required = {'memories', 'need', 'followups', 'last_contact'}
    if not isinstance(p, dict) or not required <= set(p) or set(p) - required - {'history', 'memory_paused', 'archive'}:
        raise ValueError('Invalid companion state')
    if 'archive' in p:
        archive.validate(p['archive'])
    if type(p.get('memory_paused', False)) is not bool or not isinstance(p.get('history', {}), dict):
        raise ValueError('Invalid memory controls')
    history = p.get('history', {})
    if sum(len(v) for v in history.values() if isinstance(v, list)) > 300:
        raise ValueError('Memory revision capacity exceeded')
    for key, versions in history.items():
        short(key, 80)
        if not isinstance(versions, list) or key not in p['memories']:
            raise ValueError('Invalid memory revisions')
        for item in versions:
            if not isinstance(item, dict) or set(item) != {'text', 'kind', 'updated_at'}:
                raise ValueError('Invalid memory revision')
            short(item['text'], 500); number(item['updated_at'])
            if item['kind'] not in {'experience', 'preference', 'unfinished'}:
                raise ValueError('Invalid memory revision kind')
    if p['need'] not in NEEDS or not isinstance(p['memories'], dict) or not isinstance(p['followups'], dict):
        raise ValueError('Invalid companion entries')
    if len(p['memories']) > 100 or len(p['followups']) > 32:
        raise ValueError('Companion capacity exceeded')
    if p['last_contact'] is not None:
        number(p['last_contact'])
    for key, item in p['memories'].items():
        short(key, 80)
        if set(item) != {'text', 'kind', 'updated_at'} or item['kind'] not in {'experience', 'preference', 'unfinished'}:
            raise ValueError('Invalid memory')
        short(item['text'], 500)
        number(item['updated_at'])
    if 'archive' in p:
        a = p['archive']
        if set(a['current']) != set(p['memories']) or any(
                a['records'][ref]['text'] != p['memories'][key]['text'] or
                a['records'][ref]['kind'] != p['memories'][key]['kind']
                for key, ref in a['current'].items()):
            raise ValueError('Memory archive and current facts disagree')
    for key, item in p['followups'].items():
        short(key, 80)
        if set(item) != {'evidence', 'due', 'timezone', 'quiet_start', 'quiet_end', 'route', 'status', 'attempts', 'retry_at'}:
            raise ValueError('Invalid follow-up')
        short(item['evidence'], 500)
        short(item['route'], 1024)
        number(item['due']); number(item['retry_at'])
        quiet(item['timezone'], item['quiet_start'], item['quiet_end'])
        if item['status'] not in {'pending', 'dispatching', 'queued', 'failed', 'uncertain', 'expired', 'cancelled'}:
            raise ValueError('Invalid follow-up status')
        if type(item['attempts']) is not int or not 0 <= item['attempts'] <= 3:
            raise ValueError('Invalid attempts')
    return p


def short(value, limit):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError('Invalid text length')
    return value


def number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
        raise ValueError('Invalid timestamp')
    return value


def quiet(zone, start, end):
    if not isinstance(zone, str) or len(zone) > 80:
        raise ValueError('Invalid timezone')
    tz = ZoneInfo(zone)
    if any(type(x) is not int or not 0 <= x <= 23 for x in (start, end)) or start == end:
        raise ValueError('Quiet hours must be distinct hours from 0 to 23')
    return tz


def contact_allowed(p, item, now):
    tz = quiet(item['timezone'], item['quiet_start'], item['quiet_end'])
    local = datetime.fromtimestamp(now, tz)
    start, end = item['quiet_start'], item['quiet_end']
    sleeping = start <= local.hour < end if start < end else local.hour >= start or local.hour < end
    last = p['last_contact']
    return not sleeping and (last is None or (
        now - last >= 86400 and datetime.fromtimestamp(last, tz).date() != local.date()))


def followup_counts(p, now):
    items = list(p['followups'].values())
    return {
        'pending': sum(v['status'] == 'pending' for v in items),
        'overdue': sum(v['status'] == 'pending' and v['due'] < now - 3600 and contact_allowed(p, v, now)
                       for v in items),
        'uncertain': sum(v['status'] == 'uncertain' for v in items),
        'dispatching': sum(v['status'] == 'dispatching' for v in items),
    }


def context(state, text, history, intent, response_need=None, *, local=False):
    p = profile(state)
    prior_turns = state.get('turn_count', 0)
    if type(prior_turns) is not int or prior_turns < 0:
        raise ValueError('Invalid completed turn count')
    # Bounded recent context lets the host model resolve negation and conversational intent.
    recent = [{'role': r['role'], 'content': r['content'][-800:]}
              for r in (history[-8:] if isinstance(history, list) else [])
              if isinstance(r, dict) and r.get('role') in {'user', 'assistant'} and isinstance(r.get('content'), str)]
    need, topics, memories = memory.response_context(p, text, recent, intent, response_need)
    result = {'need_hint': need, 'response_guidance': NEEDS[need], 'memories': memories,
            'saved_memory_count': len(p['memories']), 'prior_completed_turns': prior_turns,
            'memory_paused': p.get('memory_paused', False),
            'memory_capabilities': dict(MEMORY_CAPABILITIES),
            'saved_summary_count': len(p.get('archive', {}).get('periods', {})),
            'followup_status_counts': {status: sum(v['status'] == status for v in p['followups'].values())
                                       for status in ('pending', 'dispatching', 'queued', 'uncertain', 'failed', 'expired', 'cancelled')},
            'followup_note': '记忆不等于提醒；只有真实 schedule 成功回执才表示已登记，pending 尚未入队，queued 不代表送达。',
            'recent_dialogue': recent,
            'memory_note': ('近期用户话题有多个候选，先核实所指事项，不得自行确定。' if len(topics) > 1 else '')
                           + ('仅为有限检索结果。当前明确请求优先。' if local else
                              '仅为有限检索结果；需要其他记忆时调用 list。当前明确请求优先。')}
    if local:
        result.pop('followup_status_counts')
        result.pop('memory_capabilities')
        result['followup_note'] = '当前入口未提供提醒、对外联系或模型写入工具。'
    return result


def execute(r, owner, user_text, args, *, route_for_schedule=None, expected_route=None):
    """Adapter supplies verified identity and original message, never tool arguments."""
    action = validate_request(args)
    key = short(args.get('key'), 80) if 'key' in args else None
    if action not in {'list', 'profile', 'status', 'search', 'semantic_search', 'history', 'documents', 'summary', 'summaries', 'topics', 'topic', 'source'}:
        evidence = short(args.get('evidence'), 500)
        if evidence not in user_text:
            raise RequestError('EVIDENCE_NOT_CURRENT', 'evidence 必须逐字来自本轮真实用户消息，不得转述、拼接或复用旧回合授权。')
        if action in {'forget_all', 'resume_memory', 'undo'}:
            # Match the entire current request, not a model-picked substring of
            # a quotation, negation, question or hypothetical instruction.
            commands = {
                'forget_all': r'(?:请)?(?:忘了我|别记住我|删掉我的记忆|删除全部记忆|forget me)',
                'resume_memory': r'(?:请)?(?:重新记住我|可以记住我了|恢复记录)',
                'undo': r'(?:请)?(?:撤销|撤回|恢复|改回)(?:对)?\s*' + re.escape(key or '') + r'\s*(?:的)?(?:最近一次更正|上次更正|更正|旧版本)?',
            }
            if not re.fullmatch(commands[action] + r'[。！!\s]*', user_text.strip()):
                command = {'forget_all': '删除全部记忆', 'resume_memory': '恢复记录',
                           'undo': '撤销＜已有 key＞更正'}[action]
                raise RequestError('STANDALONE_COMMAND_REQUIRED',
                                   '请用户重新发送独立整句“' + command + '”；不能从否定、引用、疑问或组合句截取授权。')
        patterns = {'remember': r'记住|记下来|记一下', 'correct': r'更正|改成|记错|纠正',
                    'forget': r'忘掉|忘记|删除', 'preference': r'以后|今后|一直',
                    'schedule': r'提醒我|问问我|联系我|找我|跟进',
                    'cancel': r'取消|别再|不要|不用', 'undo': r'撤销|撤回|恢复|改回',
                    'forget_all': r'忘了我|别记住我|删掉我的记忆|删除全部记忆|forget me',
                    'resume_memory': r'重新记住我|可以记住我了|恢复记录'}
        patterns['topic_update'] = {'activate': r'激活|重点跟踪|持续跟踪', 'archive': r'归档|放弃|不再继续',
                                    'reopen': r'重新开启|重新开始|重开|继续跟踪'}[args.get('operation', 'activate')]
        patterns['summarize'] = r'总结|归纳|复盘|整理'
        if action == 'topic_update':
            command = r'(?:请)?(?:' + patterns[action] + r')\s*' + re.escape(key)
            reason = r'(?:[，,](?:原因是|因为)[^？?]{1,400})?' if args['operation'] == 'archive' else ''
            if not re.fullmatch(command + reason + r'[。！!\s]*', user_text.strip()):
                raise RequestError('STANDALONE_COMMAND_REQUIRED',
                    '请用户独立发送“激活＜key＞”“归档＜key＞，原因是……”或“重新开启＜key＞”；不能从否定、引用或疑问截取授权。')
        if action == 'summarize' and (not re.fullmatch(r'(?:请帮我|帮我|请)?(?:' + patterns[action] + r')[^？?]*',
                user_text.strip()) or re.search(r'不要|不用|不必|不需要|别', user_text)):
            raise RequestError('AUTHORIZATION_REQUIRED', '请用户直接提出总结请求；不能从否定、引用或疑问截取生成授权。')
        if not re.search(patterns[action], evidence) or (
            action in {'remember', 'schedule'} and re.search(r'不要|不用|别|不必|不想|不需要|不再|取消', user_text)):
            raise RequestError('AUTHORIZATION_REQUIRED', 'evidence 必须保留本轮明确授权词及原话；例如“请记住……”“更正……”“以后……”。没有明确授权时先询问，不得补写授权。')
    now = time.time()
    metadata = {}
    if set(args) & {'section', 'field', 'value'}:
        projection = {k: args.get(k) for k in ('section', 'field', 'value')}
        metadata['projection'] = archive.validate_projection(projection, evidence)
    if action == 'semantic_search':
        return r.memory_archive.search(owner, args['query'])
    if action == 'summarize':
        zone = r.memory_archive.config()['timezone']
        archive.span(args['level'], args['period'], zone)
        batch = r.memory_archive.request(owner, args['level'], args['period'])
        with r._locked(owner) as path:
            state = r._read(path)
            result = archive.summary(profile(state), args['level'], args['period'], zone)
        return dict(ok=True, action=action, batch=batch, **result)
    new_followup = None
    if action == 'schedule':
        try:
            due = datetime.fromisoformat(args['due_at'])
        except ValueError:
            raise RequestError('INVALID_DUE_TIME', 'due_at 必须是带 UTC 偏移的 ISO 8601 时间；不明确先询问用户。') from None
        if due.tzinfo is None or not now < due.timestamp() <= now + 90 * 86400:
            raise RequestError('INVALID_DUE_TIME', '跟进时间必须带时区，且在未来 90 天内；不明确先询问用户。')
        zone, start, end = args.get('timezone', 'Asia/Shanghai'), args.get('quiet_start', 22), args.get('quiet_end', 8)
        try:
            quiet(zone, start, end)
        except (ValueError, KeyError):
            raise RequestError('INVALID_QUIET_HOURS', '使用有效 IANA 时区及两个不同的 0 至 23 整数小时。') from None
        route = route_for_schedule() if route_for_schedule else None
        if (not isinstance(route, str) or not route.strip() or len(route) > 1024
                or (expected_route and route != expected_route)):
            raise RequestError('FOLLOWUP_ROUTE_UNAVAILABLE', '宿主跟进路由缺失或不匹配；未安排提醒，请管理员检查当前私聊路由。')
        new_followup = dict(evidence=evidence, due=due.timestamp(), timezone=zone, quiet_start=start,
                            quiet_end=end, route=route, status='pending', attempts=0, retry_at=0)
    with r._locked(owner) as path:
        state = r._read(path)
        p = profile(state)
        archive.ensure(p)
        if action == 'profile':
            return dict(ok=True, **archive.profile_view(p))
        if action == 'documents':
            return {'ok': True, **archive.documents(p, args.get('offset', 0), args.get('limit', 50))}
        if action == 'summary':
            return {'ok': True, **archive.summary(p, args['level'], args['period'],
                r.memory_archive.config()['timezone'])}
        if action == 'summaries':
            items = [dict(level=v['level'], period=v['period'], timezone=v['timezone'],
                          generated_at=v['generated_at'], closed=v['closed'], revision=v['revision'])
                     for _, v in sorted(p['archive']['periods'].items())]
            offset, limit = args.get('offset', 0), args.get('limit', 50)
            return dict(ok=True, summaries=items[offset:offset + limit], total=len(items),
                        next_offset=offset + limit if offset + limit < len(items) else None)
        if action == 'source':
            ref = args['ref']
            return dict(ok=True, source=archive.sources_for(p['archive'], [ref]).get(ref)) if ref in p['archive']['records'] else dict(ok=True, source=None)
        if action == 'topics':
            return dict(ok=True, topics=[dict(key=k, state=v['state'], first=v['first'], last=v['last'],
                        needs_review=v['state'] != 'archived' and now - v['last'] >= 90 * 86400)
                        for k, v in sorted(p['archive']['topics'].items())])
        if action == 'topic':
            return dict(ok=True, **archive.topic(p, key, now))
        if action == 'topic_update':
            if p.get('memory_paused', False):
                raise RequestError('MEMORY_PAUSED', '记忆记录已暂停；须在新回合明确恢复记录。')
            archive.topic_update(p, key, args['operation'], evidence, now)
        if action == 'list':
            return {'ok': True, 'memories': p['memories'], 'need': p['need'], 'memory_paused': p.get('memory_paused', False),
                    'memory_capabilities': dict(MEMORY_CAPABILITIES),
                    'source_kind': 'reported', 'source_note': '条目默认是用户授权保存的原话；只有 text 明示迁入来源才按迁入资料解释。不要把新存原话称为迁入资料，也不当作小暖亲历。'}
        if action == 'search':
            selected, reasons = memory.recall(p['memories'], short(args.get('query'), 2000))
            return {'ok': True, 'memories': selected, 'explanations': reasons, 'source_kind': 'reported'}
        if action == 'history':
            return {'ok': True, 'versions': p.get('history', {}).get(key, []), 'current': p['memories'].get(key)}
        if action == 'status':
            return {'ok': True, 'followups': {k: {f: v[f] for f in ('due', 'status', 'timezone', 'quiet_start', 'quiet_end')}
                                            for k, v in p['followups'].items()},
                    'memory_summaries': r.memory_archive.status()}
        if action in {'remember', 'correct'}:
            if key == PREFERENCE_KEY:
                raise RequestError('USE_PREFERENCE_ACTION', '回应偏好请使用 preference，保持行为与授权来源一致。')
            if p.get('memory_paused', False):
                raise RequestError('MEMORY_PAUSED', '记忆记录已暂停。仅当用户在新一轮独立发送“恢复记录”后调用 resume_memory；旧记忆不会恢复。')
            if action == 'remember' and key in p['memories']:
                raise RequestError('MEMORY_EXISTS', '已有同 key 记忆；先 list 核对，只有本轮明确更正授权才用 correct。')
            if action == 'correct' and key not in p['memories']:
                raise RequestError('MEMORY_NOT_FOUND', '未找到该 key；先 list 核对，不把更正自动改成新建。')
            existing_ref = p['archive']['current'].get(key)
            existing_projection = p['archive']['records'].get(existing_ref, {}).get('projection')
            if existing_projection and ('projection' not in metadata or any(
                    metadata['projection'][k] != existing_projection[k] for k in ('section', 'field'))):
                raise RequestError('PROFILE_FIELDS_REQUIRED', '更正已有字段时保留原 section 和 field，并传逐字来自 evidence 的新 value。')
            if 'projection' in metadata:
                for other_key, ref in p['archive']['current'].items():
                    other = p['archive']['records'][ref].get('projection')
                    if other_key != key and other and all(other[k] == metadata['projection'][k] for k in ('section', 'field')):
                        raise RequestError('PROFILE_FIELD_EXISTS', '该资料字段已有来源；先用 profile 核对原 key，再明确更正，不能创建平行旧值。')
            kind = args.get('kind', 'experience')
            if kind not in {'experience', 'preference', 'unfinished'}:
                raise ValueError('Unknown memory kind')
            replacement = dict(text=evidence, kind=kind, updated_at=now)
            if action == 'correct':
                memory.revise(p, key, replacement)
            else:
                p['memories'][key] = replacement
        elif action == 'undo':
            if not p.get('history', {}).get(key):
                raise RequestError('NO_REVISION', '该 key 没有可撤销旧版本；用 history 核对，不宣称恢复成功。')
            memory.restore(p, key)
        elif action == 'forget_all':
            p.update(memories={}, history={}, need='auto', memory_paused=True)
            for item in p['followups'].values():
                if item['status'] == 'pending':
                    item.update(status='cancelled', evidence='用户已遗忘全部记忆')
                elif item['status'] in {'cancelled', 'expired', 'failed', 'queued'}:
                    item['evidence'] = '用户已遗忘全部记忆'
        elif action == 'resume_memory':
            p['memory_paused'] = False
        elif action == 'forget':
            if key not in p['memories']:
                raise RequestError('MEMORY_NOT_FOUND', '未找到该 key；先 list 核对，不宣称已删除。')
            del p['memories'][key]
            if key == PREFERENCE_KEY:
                p['need'] = 'auto'
            p.get('history', {}).pop(key, None)
            for item in p['followups'].values():
                if key in item['evidence'] and item['status'] == 'pending':
                    item['status'] = 'cancelled'
                    item['evidence'] = '用户已遗忘关联记忆'
        elif action == 'preference':
            if p.get('memory_paused', False):
                raise RequestError('MEMORY_PAUSED', '记忆记录已暂停。仅当用户在新一轮独立发送“恢复记录”后调用 resume_memory；旧记忆不会恢复。')
            if args.get('need') not in NEEDS:
                raise ValueError('Unknown need')
            p['need'] = args['need']
            metadata['response_need'] = args['need']
            key = PREFERENCE_KEY
            replacement = dict(text=evidence, kind='preference', updated_at=now)
            if key in p['memories']:
                memory.revise(p, key, replacement)
            else:
                p['memories'][key] = replacement
        elif action == 'schedule':
            if key in p['followups']:
                raise RequestError('FOLLOWUP_EXISTS', '跟进 key 已存在；先用 status 核对，不能假设失败并创建重复提醒。')
            # Bound the ledger without silently deleting pending requests.
            if len(p['followups']) >= 32:
                finished = next((k for k, v in p['followups'].items() if v['status'] in {'queued', 'cancelled', 'expired', 'failed'}), None)
                if finished is None:
                    raise RequestError('FOLLOWUP_CAPACITY', '跟进记录已满；先核对并取消不需要的任务，未创建新提醒。')
                del p['followups'][finished]
            p['followups'][key] = new_followup
        elif action == 'cancel':
            if key not in p['followups']:
                raise RequestError('FOLLOWUP_NOT_FOUND', '未找到跟进 key；先用 status 核对，不宣称已取消。')
            item = p['followups'][key]
            if item['status'] in {'dispatching', 'queued', 'uncertain'}:
                raise RequestError('FOLLOWUP_ALREADY_SUBMITTED', '任务已提交或状态不明，无法保证撤回；不要宣称已取消或重新安排。')
            item['status'] = 'cancelled'
            item['evidence'] = '用户已取消'
        archive.changed(p, 'correct' if action == 'preference' else action, key, now, metadata=metadata)
        if action == 'undo' and key == PREFERENCE_KEY:
            p['need'] = p['archive']['records'][p['archive']['current'][key]].get('response_need', 'auto')
        state['companion'] = p
        profile(state)
        r._write(path, state)
    result = {'ok': True, 'action': action, 'key': key}
    if action in {'remember', 'correct'}:
        result.update(memory_saved=True, scheduled=False, period_summary_saved=False,
                      source_kind='reported', structured_documents_saved=True,
                      summary_revision=p['archive']['revision'],
                      note='已保存本轮用户授权原话及结构化资料；没有创建提醒。分层总结由后台另行生成，以 summary 回读为准。')
    elif action == 'schedule':
        result.update(scheduled=True, followup_status='pending', delivered=False,
                      due_at=due.isoformat(), timezone=zone, quiet_start=start, quiet_end=end,
                      note='已登记单次跟进，尚未入队或送达；受免打扰、每日限频和 48 小时有效期约束，不保证准点送达。')
    return result
