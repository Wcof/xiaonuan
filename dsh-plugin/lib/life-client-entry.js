import { queryLife } from './life-client.js';

const zh = {
  title: '伙伴生活台', readOnly: '只读生活档案', overview: '概览', activities: '活动', diaries: '日记',
  self_versions: '自述版本', sources: '来源档案', dialogue: '对话记录', outbox: '消息状态',
  loading: '正在读取…', empty: '还没有记录。', refresh: '刷新', search: '查找档案', query: '关键词',
  previous: '上一页', next: '下一页', close: '收起', stale: '状态已陈旧，请检查 Hermes 是否运行。',
  unavailable: '生活台不可用，请检查显示插件配置、档案路径与宿主版本。',
  unsupported: '此生活台需要在本机 DSH Web 中打开。', paused: '已暂停', enabled: '自主活动已启用', disabled: '自主活动未启用',
  energy: '模拟精力', budget: '今日费用估算 / 上限（元）', unknown: '费用待核对，后台活动已暂停',
  plan: '当前计划', wake: '下次考虑活动', updated: '状态更新时间', none: '暂无', source: '查看来源',
  owner: '此世界', user: '用户', assistant: '伙伴', estimate: '费用为估算；搜索摘要、转述和理解不等于亲历。',
  problem: '运行提示', completed: '已完成', stopped: '已停止', delivered: '平台已接受', pending: '等待处理',
  uncertain: '结果不明，需核对', cancelled: '已取消', expired: '已过期', failed: '未完成', dispatching: '提交中',
  observed: '工具观察', reported: '他人转述', interpreted: '主观理解', interpretation: '主观理解',
  search_results: '搜索结果，尚未打开正文', page_excerpt: '页面摘录', cited_search_summary: '带引用的搜索摘要',
};
const en = {
  title: 'Companion life', readOnly: 'Read-only life archive', overview: 'Overview', activities: 'Activities', diaries: 'Diary',
  self_versions: 'Self descriptions', sources: 'Sources', dialogue: 'Conversations', outbox: 'Messages',
  loading: 'Loading…', empty: 'No records yet.', refresh: 'Refresh', search: 'Search archive', query: 'Keywords',
  previous: 'Previous', next: 'Next', close: 'Collapse', stale: 'Status is stale. Check that Hermes is running.',
  unavailable: 'Life view is unavailable. Check the display plugin, archive path and host version.',
  unsupported: 'Open this view in local DSH Web.', paused: 'Paused', enabled: 'Autonomy enabled', disabled: 'Autonomy disabled',
  energy: 'Simulated energy', budget: 'Estimated daily cost / limit (CNY)', unknown: 'Cost needs review; background work is paused',
  plan: 'Current plan', wake: 'Next activity consideration', updated: 'Status updated', none: 'None yet', source: 'View source',
  owner: 'World', user: 'User', assistant: 'Companion', estimate: 'Costs are estimates. Search summaries, reports and interpretations are not firsthand experience.',
  problem: 'Runtime notice', completed: 'Completed', stopped: 'Stopped', delivered: 'Accepted by platform', pending: 'Pending',
  uncertain: 'Uncertain; needs review', cancelled: 'Cancelled', expired: 'Expired', failed: 'Failed', dispatching: 'Submitting',
  observed: 'Tool observation', reported: 'Reported', interpreted: 'Interpretation', interpretation: 'Interpretation',
  search_results: 'Search results; page not opened', page_excerpt: 'Page excerpt', cited_search_summary: 'Cited search summary',
};

window.__ModuleLoader__.load({
  id: 'dsh-xiaonuan',
  factory(require) {
    const React = require('react');
    const h = React.createElement;
    return {
      inject: ['slots', 'locale'],
      apply(ctx) {
        ctx.effect(() => ctx.locale.register('xiaonuan.life', { zh, en }));
        const t = ctx.locale.bind('xiaonuan.life');
        const buttonStyle = { font: 'inherit', color: 'inherit', minHeight: 32, padding: '4px 10px',
          background: 'var(--dsw-alias-bg-layer-2)', border: '1px solid var(--dsw-alias-border-l2)', borderRadius: 6, cursor: 'pointer' };
        const btn = (label, onClick, extra = {}) => h('button', { type: 'button', style: buttonStyle, onClick, ...extra }, label);
        function LifePanel() {
          const [opened, setOpened] = React.useState(false);
          const [section, setSection] = React.useState('overview');
          const [draft, setDraft] = React.useState('');
          const [query, setQuery] = React.useState('');
          const [ref, setRef] = React.useState('');
          const [offset, setOffset] = React.useState(0);
          const [revision, setRevision] = React.useState(0);
          const [data, setData] = React.useState(null);
          const [status, setStatus] = React.useState('empty');
          React.useEffect(() => {
            if (!opened) return;
            if (!['http:', 'https:'].includes(window.location.protocol)) { setStatus('unsupported'); return; }
            const controller = new AbortController();
            let active = true;
            const timeout = setTimeout(() => controller.abort(), 8000);
            setStatus('loading');
            queryLife({ section, query, ref, offset }, controller.signal).then(value => {
              if (active) { setData(value); setStatus('ready'); }
            }).catch(() => { if (active) setStatus('unavailable'); }).finally(() => clearTimeout(timeout));
            return () => { active = false; clearTimeout(timeout); controller.abort(); };
          }, [opened, section, query, ref, offset, revision]);
          const date = value => value ? new Date(value * 1000).toLocaleString() : t('none');
          const choose = value => { setSection(value); setOffset(0); setRef(''); setData(null); };
          const lookup = value => { choose('sources'); setQuery(''); setDraft(''); setRef(value); };
          const overview = data?.overview;
          const rowText = row => row.text ?? row.plan ?? '';
          return h('section', { 'aria-label': t('title'), style: { font: 'inherit', color: 'var(--dsw-alias-label-primary)', width: '100%' } },
            btn(opened ? t('close') : t('title'), () => setOpened(!opened), { 'aria-expanded': opened }),
            opened && h('div', { style: { padding: 12, marginTop: 8, maxHeight: '55vh', overflow: 'auto',
              border: '1px solid var(--dsw-alias-border-l2)', background: 'var(--dsw-alias-bg-layer-2)', borderRadius: 8 } },
              h('p', null, t('readOnly')),
              h('nav', { 'aria-label': t('title'), style: { display: 'flex', gap: 6, flexWrap: 'wrap' } },
                ...['overview', 'activities', 'diaries', 'self_versions', 'sources', 'dialogue', 'outbox'].map(key =>
                  btn(t(key), () => choose(key), { key, 'aria-pressed': key === section }))),
              h('form', { onSubmit: event => { event.preventDefault(); setQuery(draft); setRef(''); setOffset(0); setRevision(revision + 1); },
                style: { display: 'flex', flexWrap: 'wrap', gap: 6, margin: '12px 0' } },
                h('input', { 'aria-label': t('query'), value: draft, maxLength: 200, onChange: e => setDraft(e.target.value), style: buttonStyle }),
                h('button', { type: 'submit', style: buttonStyle }, t('search')),
                btn(t('refresh'), () => setRevision(revision + 1))),
              status !== 'ready' && h('p', { role: status === 'unavailable' ? 'alert' : 'status' }, t(status)),
              overview && h('div', null,
                overview.stale && h('p', { role: 'status' }, t('stale')),
                h('p', null, t('owner') + '：' + overview.worldId + ' · ' + t(overview.paused ? 'paused' : overview.enabled ? 'enabled' : 'disabled')),
                h('p', null, t('updated') + '：' + date(overview.updatedAt)),
                section === 'overview' && h('dl', null,
                  ...[[t('energy'), Number.isFinite(overview.energy) ? Math.round(overview.energy * 100) + '%' : t('none')],
                    [t('budget'), overview.unknownCost ? t('unknown') : `${Number(overview.spentCny).toFixed(3)} / ${overview.budgetCny}`],
                    [t('plan'), overview.plan || t('none')], [t('wake'), date(overview.wakeAt)],
                    ...(overview.lastError ? [[t('problem'), overview.lastError]] : [])].flatMap(([key, value]) => [
                      h('dt', { key: key + '-label' }, key), h('dd', { key, style: { marginBottom: 10 } }, value)]))),
              status === 'ready' && section !== 'overview' && !data.items.length && h('p', null, t('empty')),
              ...((data?.items ?? []).map((row, index) => h('article', { key: row.ref ?? row.id ?? row.turn_id ?? index,
                style: { borderTop: '1px solid var(--dsw-alias-border-l2)', padding: '12px 0', overflowWrap: 'anywhere' } },
                h('p', null, row.date ?? date(row.at ?? row.started_at ?? row.created_at)),
                row.source_kind && h('p', null, t(row.source_kind)),
                row.status && h('p', null, Object.hasOwn(zh, row.status) ? t(row.status) : row.status),
                rowText(row) && h('p', { style: { whiteSpace: 'pre-wrap' } }, rowText(row)),
                row.user && h('p', { style: { whiteSpace: 'pre-wrap' } }, t('user') + '：' + row.user),
                row.assistant && h('p', { style: { whiteSpace: 'pre-wrap' } }, t('assistant') + '：' + row.assistant),
                row.error && h('p', null, t('problem') + '：' + row.error),
                ...(row.refs ?? []).map((source, i) => btn(t('source') + ' ' + (i + 1), () => lookup(source), { key: source }))))),
              data && section !== 'overview' && h('div', { style: { display: 'flex', gap: 8 } },
                btn(t('previous'), () => setOffset(Math.max(0, offset - 20)), { disabled: offset === 0 }),
                btn(t('next'), () => setOffset(offset + 20), { disabled: offset + 20 >= data.total })),
              h('p', null, t('estimate'))));
        }
        ctx.slots.inject('conversation.composer.dock', () => ctx.slots.register({
          name: 'conversation.composer.dock', id: 'xiaonuan-life', order: 5,
        }, LifePanel));
      },
    };
  },
});
