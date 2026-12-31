import { createClient } from './bridge-client.js';

export const zh = {
  title: '小暖 · Hermes', open: '打开小暖面板', close: '收起', connection: '连接设置', tasks: 'Hermes 任务', life: '生活档案',
  routing: '日常对话选择「Hermes 日常」预设；Vibe Coding 选择「DSH 编程」预设。长期记忆和自主活动由 Hermes 管理。',
  endpoint: 'Hermes API 地址', channel: '本人渠道标识', timeoutSeconds: '等待上限（秒）', apiKey: 'API 密钥（留空保留原值）',
  lifeRoot: 'Hermes 本机生活档案目录（可选）', worldId: '生活档案标识', saved: '连接配置已保存。', save: '保存配置', check: '检查已保存的连接',
  connected: 'Hermes API 已连接；小暖插件及私人身份仍需在 Hermes 端配置。', configured: '密钥已配置', unconfigured: '尚未配置密钥',
  loading: '正在处理…', refresh: '刷新', empty: '还没有记录。', failed: '操作未完成', unavailable: '请检查连接配置、密钥、宿主版本或 Hermes 运行状态。',
  unknown: '执行结果不明，请在 Hermes 中核对，勿重复提交。', stop: '请求停止', inspect: '查看状态', approve: '仅允许这一次', deny: '拒绝',
  answer: '回答', sendAnswer: '提交回答', pending: '待你处理', query: '查找档案', search: '搜索', previous: '上一页', next: '下一页', source: '查看来源',
  overview: '概览', activities: '活动', diaries: '日记', self_versions: '自述', sources: '来源', dialogue: '对话', outbox: '消息状态',
  stale: '状态已陈旧，请检查 Hermes。', readOnly: '此处只读。未配置本机档案时不显示远端 Hermes 的生活数据。', updated: '更新时间',
  state: '状态', enabled: '已启用', disabled: '未启用', paused: '已暂停', plan: '当前计划', problem: '运行提示', completed: '已完成',
  cancelled: '已取消', interrupted: '已中断', running: '执行中', queued: '已排队', started: '已接受', submitting: '正在提交',
  waiting_for_approval: '等待批准', stop_requested: '已请求停止，尚待确认', stopping: '正在停止',
  controlsMissing: '若 Hermes 正在等待操作，请在其原生入口处理；此宿主未提供可展示的批准内容。',
  privacy: '日常文本交给 Hermes；编程文本交给 DSH 配置的模型。密钥不进入模型上下文。遗忘不清除宿主聊天历史。',
  STATE_UNAVAILABLE: '本地配置或回执损坏。请保留文件并检查，插件不会重置数据。', CONFIG_CONFLICT: '配置已被其他页面更新，请刷新后重试。',
  BUSY: '仍有请求在进行，请稍后再改配置。', UNRESOLVED_TASK: '仍有未确认结束的任务，请先核对任务状态再更换连接或密钥。',
  CREDENTIAL_REQUIRED: '请先填写 Hermes API 密钥并保存。', HERMES_AUTH: 'Hermes 拒绝了密钥，请核对。',
  HERMES_INCOMPATIBLE: '此 Hermes 未提供所需的鉴权、任务查询或停止接口，请更新并启用 API。',
  UNKNOWN_SUBMISSION: '提交结果不明。请在 Hermes 中核对；插件不会自动重发。', LIFE_NOT_CONFIGURED: '尚未配置本机生活档案，可继续使用日常对话和编程。',
  INVALID_ENDPOINT: '使用 HTTPS 地址，或本机 http://127.0.0.1:8642；不要包含密钥、查询参数或 /v1。', STALE_CONTROL: '此批准已失效，请重新查看任务状态。',
  TIMEOUT: '等待超时，请核对 Hermes 任务状态。', CANCELLED: '请求已取消，请核对远端任务是否停止。', OWNER_REQUIRED: '此功能只向宿主本人开放。',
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
  approve: 'Allow once', deny: 'Deny', answer: 'Answer', sendAnswer: 'Send answer', pending: 'Needs your input', query: 'Search archive',
  search: 'Search', previous: 'Previous', next: 'Next', source: 'View source', overview: 'Overview', activities: 'Activities', diaries: 'Diary',
  self_versions: 'Self descriptions', sources: 'Sources', dialogue: 'Conversations', outbox: 'Messages', stale: 'Status is stale. Check Hermes.',
  readOnly: 'Read only. Remote life data is unavailable without a local archive.', updated: 'Updated', state: 'Status', enabled: 'Enabled',
  disabled: 'Disabled', paused: 'Paused', plan: 'Current plan', problem: 'Runtime notice', completed: 'Completed', cancelled: 'Cancelled',
  interrupted: 'Interrupted', running: 'Running', queued: 'Queued', started: 'Accepted', submitting: 'Submitting',
  waiting_for_approval: 'Awaiting approval', stop_requested: 'Stop requested; confirmation pending', stopping: 'Stopping',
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
    const t = ctx.locale.bind('xiaonuan.bridge'), client = createClient(ctx.connection);
    ctx.effect(() => () => client.dispose());
    const ctrl = { font: 'inherit', color: 'inherit', background: 'var(--dsw-alias-bg-layer-2)', border: '1px solid var(--dsw-alias-border-l2)', borderRadius: 6, minHeight: 36, padding: '6px 10px' };
    const btn = (label, onClick, more = {}) => h('button', { type: 'button', style: ctrl, onClick, ...more }, label);
    function useReq() {
      const [busy, setBusy] = React.useState(false), [notice, setNotice] = React.useState(''), cur = React.useRef(null);
      React.useEffect(() => () => cur.current?.abort(), []);
      const run = async (method, payload, accept, ok = '') => {
        cur.current?.abort(); const c = new AbortController(); cur.current = c; setBusy(true); setNotice('');
        try { const v = await client.call(method, payload, c.signal); if (!c.signal.aborted) { accept?.(v); setNotice(ok); } }
        catch (e) { if (!c.signal.aborted) setNotice(Object.hasOwn(zh, e.message) ? e.message : 'unavailable'); }
        finally { if (!c.signal.aborted) setBusy(false); }
      };
      return { busy, run, feedback: h('p', { role: notice && !['saved', 'connected'].includes(notice) ? 'alert' : 'status' }, busy ? t('loading') : notice ? t(notice) : '') };
    }
    function Settings() {
      const [val, setVal] = React.useState(null), [key, setKey] = React.useState(''), [cfgd, setCfgd] = React.useState(false), req = useReq();
      const accept = d => { setVal(d.config); setCfgd(d.credentialConfigured); setKey(''); }, load = () => req.run('settings', {}, accept);
      React.useEffect(() => { void load(); }, []);
      const fullInput = { ...ctrl, display: 'block', width: '100%', boxSizing: 'border-box' };
      return h('form', { onSubmit: e => { e.preventDefault(); void req.run('save', { config: val, ...(key ? { apiKey: key } : {}) }, accept, 'saved'); } },
        h('p', null, t('routing')), req.feedback,
        val && h('fieldset', { disabled: req.busy, style: { border: 0, padding: 0 } },
          ...['endpoint', 'channel', 'timeoutSeconds', 'lifeRoot', 'worldId'].map(f => h('label', { key: f, style: { display: 'block', margin: '12px 0' } },
            t(f), h('input', { value: val[f], type: f === 'timeoutSeconds' ? 'number' : 'text', min: f === 'timeoutSeconds' ? 30 : undefined, max: f === 'timeoutSeconds' ? 1800 : undefined,
              maxLength: f === 'lifeRoot' ? 4096 : 2048, style: fullInput, onChange: e => setVal({ ...val, [f]: f === 'timeoutSeconds' ? Number(e.target.value) : e.target.value }) }))),
          h('label', { style: { display: 'block', margin: '12px 0' } }, t('apiKey'), h('input', { type: 'password', value: key, autoComplete: 'new-password', maxLength: 8192, onChange: e => setKey(e.target.value), style: fullInput })),
          h('p', null, t(cfgd ? 'configured' : 'unconfigured')), h('button', { type: 'submit', style: ctrl }, t('save'))),
        btn(t('refresh'), load, { disabled: req.busy }), btn(t('check'), () => req.run('check', {}, null, 'connected'), { disabled: req.busy }));
    }
    function Tasks() {
      const [rows, setRows] = React.useState([]), [detail, setDetail] = React.useState(null), [answer, setAnswer] = React.useState(''), [checked, setChecked] = React.useState(''), [off, setOff] = React.useState(0), req = useReq();
      const load = () => req.run('tasks', {}, setRows);
      React.useEffect(() => { void load(); }, []);
      const respond = (p, extra) => req.run('respond', { id: detail.id, promptId: p.id, generation: p.generation, ...extra }, () => setDetail(null));
      return h('div', null, req.feedback, btn(t('refresh'), load, { disabled: req.busy }), !rows.length && h('p', null, t('empty')),
        ...rows.slice(off, off + 20).map(r => h('article', { key: r.id, style: { borderTop: '1px solid var(--dsw-alias-border-l2)', padding: '10px 0' } },
          h('p', null, new Date(r.at).toLocaleString() + ' · ' + t(r.status)),
          !r.hasRun && r.status !== 'acknowledged' && h('p', { role: 'status' }, t('unknown')),
          ['submitting', 'unknown'].includes(r.status) && h('div', null,
            h('label', null, h('input', { type: 'checkbox', checked: checked === r.id, onChange: e => setChecked(e.target.checked ? r.id : '') }), t('checked')),
            btn(t('acknowledge'), () => req.run('acknowledge', { id: r.id, checkedInHermes: true }, () => { setChecked(''); void load(); }), { disabled: req.busy || checked !== r.id })),
          btn(t('inspect'), () => req.run('inspect', { id: r.id }, v => { setDetail(v); setAnswer(''); }), { disabled: req.busy || !r.hasRun }),
          !['completed', 'failed', 'cancelled', 'interrupted', 'acknowledged'].includes(r.status) && btn(t('stop'), () => req.run('stop', { id: r.id }, setDetail), { disabled: req.busy || !r.hasRun }))),
        rows.length > 20 && h('div', null, btn(t('previous'), () => setOff(Math.max(0, off - 20)), { disabled: req.busy || !off }), btn(t('next'), () => setOff(off + 20), { disabled: req.busy || off + 20 >= rows.length })),
        detail && h('section', { 'aria-label': t('pending') }, h('p', null, t(detail.status)),
          detail.output && h('p', { style: { whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' } }, detail.output),
          detail.status === 'waiting_for_approval' && !detail.controls.length && h('p', null, t('controlsMissing')),
          ...detail.controls.map(p => h('article', { key: p.id }, h('pre', { style: { whiteSpace: 'pre-wrap', overflowWrap: 'anywhere', font: 'inherit' } }, p.text),
            p.kind === 'approval' ? h('div', null, !p.canApprove && h('p', null, t('NATIVE_APPROVAL_REQUIRED')), btn(t('approve'), () => respond(p, { choice: 'once' }), { disabled: req.busy || !p.canApprove }), btn(t('deny'), () => respond(p, { choice: 'deny' }), { disabled: req.busy }))
              : h('div', null, h('label', null, t('answer'), h('input', { value: answer, maxLength: 2000, style: ctrl, onChange: e => setAnswer(e.target.value) })), btn(t('sendAnswer'), () => respond(p, { answer }), { disabled: req.busy || !answer.trim() }))))));
    }
    function Life() {
      const [sec, setSec] = React.useState('overview'), [q, setQ] = React.useState(''), [data, setData] = React.useState(null), [flt, setFlt] = React.useState({ offset: 0 }), req = useReq();
      const load = (s = sec, f = flt) => req.run('life', { section: s, ...f }, setData);
      React.useEffect(() => { void load(); }, []);
      const choose = s => { setSec(s); setFlt({ offset: 0 }); setData(null); void load(s, { offset: 0 }); }, show = f => { setFlt(f); void load(sec, f); }, ov = data?.overview;
      return h('section', null, h('p', null, t('readOnly')), req.feedback,
        h('nav', { style: { display: 'flex', gap: 6, flexWrap: 'wrap' } }, ...['overview', 'activities', 'diaries', 'self_versions', 'sources', 'dialogue', 'outbox'].map(s => btn(t(s), () => choose(s), { key: s, 'aria-pressed': sec === s, disabled: req.busy }))),
        h('form', { onSubmit: e => { e.preventDefault(); show({ query: q, offset: 0 }); }, style: { margin: '12px 0' } },
          h('input', { 'aria-label': t('query'), value: q, maxLength: 200, onChange: e => setQ(e.target.value), style: ctrl }), h('button', { type: 'submit', style: ctrl, disabled: req.busy }, t('search')), btn(t('refresh'), () => load(), { disabled: req.busy })),
        ov && h('div', null, ov.stale && h('p', { role: 'status' }, t('stale')), h('p', null, t('updated') + '：' + new Date(ov.updatedAt * 1000).toLocaleString()), h('p', null, t('state') + '：' + t(ov.paused ? 'paused' : ov.enabled ? 'enabled' : 'disabled')),
          sec === 'overview' && h('div', null, h('p', null, t('plan') + '：' + (ov.plan || t('empty'))), ov.lastError && h('p', null, t('problem') + '：' + ov.lastError))),
        data && sec !== 'overview' && !data.items.length && h('p', null, t('empty')),
        ...(data?.items ?? []).map((r, i) => h('article', { key: r.ref ?? r.id ?? i, style: { padding: '10px 0', borderTop: '1px solid var(--dsw-alias-border-l2)' } },
          h('p', { style: { whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' } }, [r.date, r.text, r.plan, r.user, r.assistant, r.origin, r.source_kind, r.status].filter(Boolean).join('\n')),
          ...(r.refs ?? []).map(ref => btn(t('source') + ' ' + ref, () => { setSec('sources'); setFlt({ ref, offset: 0 }); void load('sources', { ref, offset: 0 }); }, { key: ref })))),
        data && sec !== 'overview' && h('div', null, btn(t('previous'), () => show({ ...flt, offset: Math.max(0, flt.offset - 20) }), { disabled: req.busy || !flt.offset }), btn(t('next'), () => show({ ...flt, offset: flt.offset + 20 }), { disabled: req.busy || flt.offset + 20 >= data.total })));
    }
    function Panel({ expanded = false } = {}) {
      React.useSyncExternalStore(fn => ctx.locale.subscribe(fn), () => ctx.locale.getSnapshot());
      const [opened, setOpened] = React.useState(expanded), [tab, setTab] = React.useState('connection');
      return h('section', { 'aria-label': t('title'), style: { color: 'var(--dsw-alias-label-primary)', font: 'inherit', width: '100%' } },
        !expanded && btn(t(opened ? 'close' : 'open'), () => setOpened(!opened), { 'aria-expanded': opened }),
        opened && h('div', { style: { padding: 12, maxHeight: expanded ? undefined : '55vh', overflow: 'auto' } },
          h('nav', { style: { display: 'flex', gap: 6, flexWrap: 'wrap' } }, ...['connection', 'tasks', 'life'].map(n => btn(t(n), () => setTab(n), { key: n, 'aria-pressed': tab === n }))),
          tab === 'connection' ? h(Settings) : tab === 'tasks' ? h(Tasks) : h(Life), h('p', null, t('privacy'))));
    }
    ctx.slots.inject('conversation.composer.dock', () => ctx.slots.register({ name: 'conversation.composer.dock', id: 'xiaonuan-bridge', order: 5 }, Panel));
    ctx.slots.inject('settings.section', () => {
      let rm; const reg = () => { rm?.(); rm = ctx.slots.register({ name: 'settings.section', id: 'xiaonuan', label: t('title'), order: 80 }, () => h(Panel, { expanded: true })); };
      reg(); const unsub = ctx.locale.subscribe(reg); return () => { unsub(); rm?.(); };
    });
  } };
} });
