import { createClient } from './bridge-client.js';

export const zh = {
  title: '小暖 · Hermes', open: '打开小暖面板', close: '收起', connection: '连接设置', tasks: 'Hermes 任务', life: '生活档案',
  routing: '日常对话选择「Hermes 日常」预设；Vibe Coding 选择「DSH 编程」预设。长期记忆和自主活动由 Hermes 管理。',
  endpoint: 'Hermes API 地址', channel: '本人渠道标识', timeoutSeconds: '等待上限（秒）', apiKey: 'API 密钥（留空保留原值）',
  lifeRoot: 'Hermes 本机生活档案目录（可选）', worldId: '生活档案标识',
  saved: '连接配置已保存。', save: '保存配置', check: '检查已保存的连接', connected: 'Hermes API 已连接；小暖插件及私人身份仍需在 Hermes 端配置。',
  configured: '密钥已配置', unconfigured: '尚未配置密钥', loading: '正在处理…', refresh: '刷新', empty: '还没有记录。',
  failed: '操作未完成', unavailable: '请检查连接配置、密钥、宿主版本或 Hermes 运行状态。',
  unknown: '执行结果不明，请在 Hermes 中核对，勿重复提交。', stop: '请求停止', inspect: '查看状态',
  approve: '仅允许这一次', deny: '拒绝', answer: '回答', sendAnswer: '提交回答', pending: '待你处理',
  query: '查找档案', search: '搜索', previous: '上一页', next: '下一页', source: '查看来源',
  overview: '概览', activities: '活动', diaries: '日记', self_versions: '自述', sources: '来源', dialogue: '对话', outbox: '消息状态',
  stale: '状态已陈旧，请检查 Hermes。', readOnly: '此处只读。未配置本机档案时不显示远端 Hermes 的生活数据。',
  updated: '更新时间', state: '状态', enabled: '已启用', disabled: '未启用', paused: '已暂停',
  cost: '今日估算费用／上限（元）', unknownCost: '费用待核对，后台活动已暂停', plan: '当前计划',
  completed: '已完成', cancelled: '已取消', interrupted: '已中断', running: '执行中', queued: '已排队', started: '已接受',
  submitting: '正在提交', waiting_for_approval: '等待批准', stop_requested: '已请求停止，尚待确认', stopping: '正在停止',
  controlsMissing: '若 Hermes 正在等待操作，请在其原生入口处理；此宿主未提供可展示的批准内容。',
  privacy: '日常文本交给 Hermes；编程文本交给 DSH 配置的模型。密钥不进入模型上下文。遗忘不清除宿主聊天历史。',
  STATE_UNAVAILABLE: '本地配置或回执损坏。请保留文件并检查，插件不会重置数据。',
  CONFIG_CONFLICT: '配置已被其他页面更新，请刷新后重试。', BUSY: '仍有请求在进行，请稍后再改配置。',
  UNRESOLVED_TASK: '仍有未确认结束的任务，请先核对任务状态再更换连接或密钥。',
  CREDENTIAL_REQUIRED: '请先填写 Hermes API 密钥并保存。', HERMES_AUTH: 'Hermes 拒绝了密钥，请核对。',
  HERMES_INCOMPATIBLE: '此 Hermes 未提供所需的鉴权、任务查询或停止接口，请更新并启用 API。',
  UNKNOWN_SUBMISSION: '提交结果不明。请在 Hermes 中核对；插件不会自动重发。',
  LIFE_NOT_CONFIGURED: '尚未配置本机生活档案，可继续使用日常对话和编程。',
  INVALID_ENDPOINT: '使用 HTTPS 地址，或本机 http://127.0.0.1:8642；不要包含密钥、查询参数或 /v1。',
  STALE_CONTROL: '此批准已失效，请重新查看任务状态。', TIMEOUT: '等待超时，请核对 Hermes 任务状态。',
  CANCELLED: '请求已取消，请核对远端任务是否停止。', OWNER_REQUIRED: '此功能只向宿主本人开放。',
  NATIVE_APPROVAL_REQUIRED: '此操作需要查看完整编辑差异或批准信息，请在 Hermes 原生界面处理。',
  checked: '我已在 Hermes 核对执行结果；解除本地阻塞不会停止远端任务。', acknowledge: '确认已核对', acknowledged: '已人工核对，本地已解除阻塞',
};
export const en = {
  title: 'XiaoNuan · Hermes', open: 'Open XiaoNuan panel', close: 'Collapse', connection: 'Connection', tasks: 'Hermes tasks', life: 'Life archive',
  routing: 'Choose Hermes daily for everyday requests and DSH coding for Vibe Coding. Hermes owns long-term memory and autonomous activity.',
  endpoint: 'Hermes API address', channel: 'Owner channel identifier', timeoutSeconds: 'Wait limit (seconds)', apiKey: 'API key (leave blank to keep)',
  lifeRoot: 'Local Hermes life directory (optional)', worldId: 'Life archive identifier', saved: 'Connection saved.', save: 'Save connection',
  check: 'Check saved connection', connected: 'Hermes API is connected. Configure XiaoNuan and private identity on Hermes separately.',
  configured: 'Key configured', unconfigured: 'Key not configured', loading: 'Working…', refresh: 'Refresh', empty: 'No records yet.',
  failed: 'Operation failed', unavailable: 'Check the connection, credential, host version and Hermes runtime.',
  unknown: 'Execution outcome is unknown. Check Hermes before submitting again.', stop: 'Request stop', inspect: 'Inspect status',
  approve: 'Allow once', deny: 'Deny', answer: 'Answer', sendAnswer: 'Send answer', pending: 'Needs your input',
  query: 'Search archive', search: 'Search', previous: 'Previous', next: 'Next', source: 'View source',
  overview: 'Overview', activities: 'Activities', diaries: 'Diary', self_versions: 'Self descriptions', sources: 'Sources', dialogue: 'Conversations', outbox: 'Messages',
  stale: 'Status is stale. Check Hermes.', readOnly: 'Read only. Remote life data is unavailable without a local archive.',
  updated: 'Updated', state: 'Status', enabled: 'Enabled', disabled: 'Disabled', paused: 'Paused', cost: 'Daily estimated cost / limit (CNY)',
  unknownCost: 'Cost needs review; background activity is paused', plan: 'Current plan',
  completed: 'Completed', cancelled: 'Cancelled', interrupted: 'Interrupted', running: 'Running', queued: 'Queued', started: 'Accepted',
  submitting: 'Submitting', waiting_for_approval: 'Awaiting approval', stop_requested: 'Stop requested; confirmation pending', stopping: 'Stopping',
  controlsMissing: 'If Hermes needs approval, use its native interface. This host did not provide a displayable control.',
  privacy: 'Daily text goes to Hermes; coding text goes to the DSH model. Credentials never enter model context. Forgetting does not erase host history.',
  STATE_UNAVAILABLE: 'Local state is damaged. Preserve and inspect it; it will not be reset.',
  CONFIG_CONFLICT: 'Another page changed these settings. Refresh and retry.', BUSY: 'A request is active. Wait before changing settings.',
  UNRESOLVED_TASK: 'Inspect unfinished tasks before changing the connection or key.', CREDENTIAL_REQUIRED: 'Save a Hermes API key first.',
  HERMES_AUTH: 'Hermes rejected the API key.', HERMES_INCOMPATIBLE: 'Hermes lacks required authenticated runs/status/stop APIs. Update and enable the API.',
  UNKNOWN_SUBMISSION: 'Submission outcome is unknown. Check Hermes; no automatic resend will occur.',
  LIFE_NOT_CONFIGURED: 'No local life archive configured. Daily conversation and coding remain available.',
  INVALID_ENDPOINT: 'Use HTTPS or local http://127.0.0.1:8642, without credentials, query parameters or /v1.',
  STALE_CONTROL: 'This approval expired. Inspect current task status.', TIMEOUT: 'Timed out. Inspect the Hermes task.',
  CANCELLED: 'Request cancelled. Verify whether the remote task stopped.', OWNER_REQUIRED: 'Only the host owner can use this feature.',
  NATIVE_APPROVAL_REQUIRED: 'Review the full diff or approval in the native Hermes interface.',
  checked: 'I checked the outcome in Hermes. Releasing the local block does not stop remote work.', acknowledge: 'Confirm checked', acknowledged: 'Manually checked; local block released',
};

window.__ModuleLoader__.load({ id: 'dsh-xiaonuan', factory(require) {
  const React = require('react'), h = React.createElement;
  return { inject: ['slots', 'locale', 'connection'], apply(ctx) {
    ctx.effect(() => ctx.locale.register('xiaonuan.bridge', { zh, en }));
    const t = ctx.locale.bind('xiaonuan.bridge');
    const client = createClient(ctx.connection);
    ctx.effect(() => () => client.dispose());
    const control = { font: 'inherit', color: 'inherit', background: 'var(--dsw-alias-bg-layer-2)',
      border: '1px solid var(--dsw-alias-border-l2)', borderRadius: 6, minHeight: 36, padding: '6px 10px' };
    const button = (label, onClick, more = {}) => h('button', { type: 'button', style: control, onClick, ...more }, label);
    function useRequest() {
      const [busy, setBusy] = React.useState(false), [notice, setNotice] = React.useState('');
      const current = React.useRef(null);
      React.useEffect(() => () => current.current?.abort(), []);
      const run = async (method, payload, accept, success = '') => {
        current.current?.abort(); const controller = new AbortController(); current.current = controller;
        setBusy(true); setNotice('');
        try { const value = await client.call(method, payload, controller.signal);
          if (!controller.signal.aborted) { accept?.(value); setNotice(success); }
        } catch (e) { if (!controller.signal.aborted) setNotice(Object.hasOwn(zh, e.message) ? e.message : 'unavailable'); }
        finally { if (!controller.signal.aborted) setBusy(false); }
      };
      return { busy, run, feedback: h('p', { role: notice && !['saved', 'connected'].includes(notice) ? 'alert' : 'status' }, busy ? t('loading') : notice ? t(notice) : '') };
    }
    function Settings() {
      const [value, setValue] = React.useState(null), [key, setKey] = React.useState(''), [configured, setConfigured] = React.useState(false);
      const request = useRequest();
      const accept = data => { setValue(data.config); setConfigured(data.credentialConfigured); setKey(''); };
      const load = () => request.run('settings', {}, accept);
      React.useEffect(() => { void load(); }, []);
      return h('form', { onSubmit: e => { e.preventDefault(); void request.run('save', { config: value, ...(key ? { apiKey: key } : {}) }, accept, 'saved'); } },
        h('p', null, t('routing')), request.feedback,
        value && h('fieldset', { disabled: request.busy, style: { border: 0, padding: 0 } },
          ...['endpoint', 'channel', 'timeoutSeconds', 'lifeRoot', 'worldId'].map(field => h('label', { key: field, style: { display: 'block', margin: '12px 0' } },
            t(field), h('input', { value: value[field], type: field === 'timeoutSeconds' ? 'number' : 'text',
              min: field === 'timeoutSeconds' ? 30 : undefined, max: field === 'timeoutSeconds' ? 1800 : undefined,
              maxLength: field === 'lifeRoot' ? 4096 : 2048, style: { ...control, display: 'block', width: '100%', boxSizing: 'border-box' },
              onChange: e => setValue({ ...value, [field]: field === 'timeoutSeconds' ? Number(e.target.value) : e.target.value }) }))),
          h('label', { style: { display: 'block', margin: '12px 0' } }, t('apiKey'), h('input', { type: 'password', value: key,
            autoComplete: 'new-password', maxLength: 8192, onChange: e => setKey(e.target.value), style: { ...control, display: 'block', width: '100%', boxSizing: 'border-box' } })),
          h('p', null, t(configured ? 'configured' : 'unconfigured')), h('button', { type: 'submit', style: control }, t('save'))),
        button(t('refresh'), load, { disabled: request.busy }),
        button(t('check'), () => request.run('check', {}, null, 'connected'), { disabled: request.busy }));
    }
    function Tasks() {
      const [rows, setRows] = React.useState([]), [detail, setDetail] = React.useState(null), [answer, setAnswer] = React.useState(''), [checked, setChecked] = React.useState('');
      const [offset, setOffset] = React.useState(0);
      const request = useRequest();
      const load = () => request.run('tasks', {}, setRows);
      React.useEffect(() => { void load(); }, []);
      const inspect = id => request.run('inspect', { id }, value => { setDetail(value); setAnswer(''); });
      const respond = (p, extra) => request.run('respond', { id: detail.id, promptId: p.id, generation: p.generation, ...extra }, () => setDetail(null));
      return h('div', null, request.feedback, button(t('refresh'), load, { disabled: request.busy }),
        !rows.length && h('p', null, t('empty')),
        ...rows.slice(offset, offset + 20).map(row => h('article', { key: row.id, style: { borderTop: '1px solid var(--dsw-alias-border-l2)', padding: '10px 0' } },
          h('p', null, new Date(row.at).toLocaleString() + ' · ' + t(row.status)),
          !row.hasRun && row.status !== 'acknowledged' && h('p', { role: 'status' }, t('unknown')),
          ['submitting', 'unknown'].includes(row.status) && h('div', null,
            h('label', null, h('input', { type: 'checkbox', checked: checked === row.id, onChange: e => setChecked(e.target.checked ? row.id : '') }), t('checked')),
            button(t('acknowledge'), () => request.run('acknowledge', { id: row.id, checkedInHermes: true }, () => { setChecked(''); void load(); }), { disabled: request.busy || checked !== row.id })),
          button(t('inspect'), () => inspect(row.id), { disabled: request.busy || !row.hasRun }),
          !['completed', 'failed', 'cancelled', 'interrupted', 'acknowledged'].includes(row.status) && button(t('stop'), () => request.run('stop', { id: row.id }, setDetail), { disabled: request.busy || !row.hasRun }))),
        rows.length > 20 && h('div', null,
          button(t('previous'), () => setOffset(Math.max(0, offset - 20)), { disabled: request.busy || !offset }),
          button(t('next'), () => setOffset(offset + 20), { disabled: request.busy || offset + 20 >= rows.length })),
        detail && h('section', { 'aria-label': t('pending') }, h('p', null, t(detail.status)),
          detail.output && h('p', { style: { whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' } }, detail.output),
          detail.status === 'waiting_for_approval' && !detail.controls.length && h('p', null, t('controlsMissing')),
          ...detail.controls.map(p => h('article', { key: p.id },
            h('pre', { style: { whiteSpace: 'pre-wrap', overflowWrap: 'anywhere', font: 'inherit' } }, p.text),
            p.kind === 'approval' ? h('div', null,
              !p.canApprove && h('p', null, t('NATIVE_APPROVAL_REQUIRED')),
              button(t('approve'), () => respond(p, { choice: 'once' }), { disabled: request.busy || !p.canApprove }),
              button(t('deny'), () => respond(p, { choice: 'deny' }), { disabled: request.busy })) : h('div', null,
              h('label', null, t('answer'), h('input', { value: answer, maxLength: 2000, style: control, onChange: e => setAnswer(e.target.value) })),
              button(t('sendAnswer'), () => respond(p, { answer }), { disabled: request.busy || !answer.trim() }))))));
    }
    function Life() {
      const [section, setSection] = React.useState('overview'), [query, setQuery] = React.useState('');
      const [data, setData] = React.useState(null), [filter, setFilter] = React.useState({ offset: 0 });
      const request = useRequest();
      const load = (s = section, f = filter) => request.run('life', { section: s, ...f }, setData);
      React.useEffect(() => { void load(); }, []);
      const choose = s => { setSection(s); setFilter({ offset: 0 }); setData(null); void load(s, { offset: 0 }); };
      const show = f => { setFilter(f); void load(section, f); };
      const overview = data?.overview;
      return h('section', null, h('p', null, t('readOnly')), request.feedback,
        h('nav', { style: { display: 'flex', gap: 6, flexWrap: 'wrap' } }, ...['overview', 'activities', 'diaries', 'self_versions', 'sources', 'dialogue', 'outbox'].map(s =>
          button(t(s), () => choose(s), { key: s, 'aria-pressed': section === s, disabled: request.busy }))),
        h('form', { onSubmit: e => { e.preventDefault(); show({ query, offset: 0 }); }, style: { margin: '12px 0' } },
          h('input', { 'aria-label': t('query'), value: query, maxLength: 200, onChange: e => setQuery(e.target.value), style: control }),
          h('button', { type: 'submit', style: control, disabled: request.busy }, t('search')), button(t('refresh'), () => load(), { disabled: request.busy })),
        overview && h('div', null,
          overview.stale && h('p', { role: 'status' }, t('stale')),
          h('p', null, t('updated') + '：' + new Date(overview.updatedAt * 1000).toLocaleString()),
          h('p', null, t('state') + '：' + t(overview.paused ? 'paused' : overview.enabled ? 'enabled' : 'disabled')),
          section === 'overview' && h('div', null,
            h('p', null, t('cost') + '：' + (overview.unknownCost ? t('unknownCost') : `${overview.spentCny} / ${overview.budgetCny}`)),
            h('p', null, t('plan') + '：' + (overview.plan || t('empty'))))),
        data && section !== 'overview' && !data.items.length && h('p', null, t('empty')),
        ...(data?.items ?? []).map((row, index) => h('article', { key: row.ref ?? row.id ?? index, style: { padding: '10px 0', borderTop: '1px solid var(--dsw-alias-border-l2)' } },
          h('p', { style: { whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' } }, [row.date, row.text, row.plan, row.user, row.assistant, row.origin, row.source_kind, row.status].filter(Boolean).join('\n')),
          ...(row.refs ?? []).map(ref => button(t('source') + ' ' + ref, () => { setSection('sources'); setFilter({ ref, offset: 0 }); void load('sources', { ref, offset: 0 }); }, { key: ref })))),
        data && section !== 'overview' && h('div', null,
          button(t('previous'), () => show({ ...filter, offset: Math.max(0, filter.offset - 20) }), { disabled: request.busy || !filter.offset }),
          button(t('next'), () => show({ ...filter, offset: filter.offset + 20 }), { disabled: request.busy || filter.offset + 20 >= data.total })));
    }
    function Panel({ expanded = false } = {}) {
      React.useSyncExternalStore(fn => ctx.locale.subscribe(fn), () => ctx.locale.getSnapshot());
      const [opened, setOpened] = React.useState(expanded), [tab, setTab] = React.useState('connection');
      return h('section', { 'aria-label': t('title'), style: { color: 'var(--dsw-alias-label-primary)', font: 'inherit', width: '100%' } },
        !expanded && button(t(opened ? 'close' : 'open'), () => setOpened(!opened), { 'aria-expanded': opened }),
        opened && h('div', { style: { padding: 12, maxHeight: expanded ? undefined : '55vh', overflow: 'auto' } },
          h('nav', { style: { display: 'flex', gap: 6, flexWrap: 'wrap' } }, ...['connection', 'tasks', 'life'].map(name =>
            button(t(name), () => setTab(name), { key: name, 'aria-pressed': tab === name }))),
          tab === 'connection' ? h(Settings) : tab === 'tasks' ? h(Tasks) : h(Life), h('p', null, t('privacy'))));
    }
    ctx.slots.inject('conversation.composer.dock', () => ctx.slots.register({ name: 'conversation.composer.dock', id: 'xiaonuan-bridge', order: 5 }, Panel));
    ctx.slots.inject('settings.section', () => {
      let remove;
      const register = () => { remove?.(); remove = ctx.slots.register({ name: 'settings.section', id: 'xiaonuan', label: t('title'), order: 80 }, () => h(Panel, { expanded: true })); };
      register();
      const unsubscribe = ctx.locale.subscribe(register);
      return () => { unsubscribe(); remove?.(); };
    });
  } };
} });
