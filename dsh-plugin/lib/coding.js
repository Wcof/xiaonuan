import { readFile } from 'node:fs/promises';
import { scopeOf, scopeChainOf } from '@deepseek-ai/dsh-scope';
import { createUserMessage } from '@deepseek-ai/dsh-llm';
import { classifyResponseNeed } from '../dist/engine.js';
import { problem } from './bridge-state.js';

export const inject = ['systemPrompt'];
export async function apply(ctx) {
  const scope = scopeOf(ctx);
  if (!scope) problem('PRESET_REQUIRED');
  const persona = JSON.parse(await readFile(new URL('../dist/persona.json', import.meta.url), 'utf8'));
  ctx.systemPrompt.section({ name: 'deployment:persona-prefix', order: 0, interpolate: false,
    text: `你是 ${persona.name}，昵称 ${persona.nickname}。人格配置：${JSON.stringify(persona)}\n当前是 DSH 编程渠道，使用宿主工具完成用户任务。Hermes 负责日常陪伴、长期记忆和自主活动。这里没有长期记忆写入工具，不声称已记住、安排跟进或读过 Hermes 私人档案。任务、事实和代码优先，情绪只影响外围表达，不以拒绝、攻击或施压表现人格。` });
  ctx.systemPrompt.section({ name: 'deployment:persona-suffix', order: 10200, text: '', interpolate: false });
  ctx.on('agent/pre-step', async ({ agent, messages, signal }, next) => {
    const decision = await next();
    if (!scopeChainOf(agent).includes(scope) || decision.kind !== 'enter') return decision;
    signal.throwIfAborted();
    const user = messages.findLast(m => m.role === 'user' && m.source?.kind === 'user');
    const text = user?.content.filter(b => b.type === 'text').map(b => b.text).join('\n');
    if (!text || text.length > 200000) return decision;
    return { ...decision, messages: [...decision.messages, createUserMessage({ source: { kind: 'xiaonuan' },
      content: [{ type: 'text', text: `当前请求优先，表达提示（有限规则估计）：${classifyResponseNeed(text)}。保持 DSH 编程工具能力；不得假装共享了 Hermes 的私人记忆。` }] })] };
  });
}
