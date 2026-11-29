import { scopeOf, scopeChainOf } from '@deepseek-ai/dsh-scope';
import { PROVIDER, MODEL } from './bridge.js';
import { problem } from './bridge-state.js';

export const inject = ['xiaonuanBridge'];
export function apply(ctx) {
  const scope = scopeOf(ctx);
  if (!scope) problem('PRESET_REQUIRED');
  const local = agent => scopeChainOf(agent).includes(scope);
  ctx.on('agent/created', ({ agent }) => { if (local(agent)) agent.model.select({ provider: PROVIDER, model: MODEL }); });
  ctx.on('agent/pre-step', async ({ agent, messages, modelSelection, signal }, next) => {
    const decision = await next();
    if (!local(agent) || decision.kind !== 'enter') return decision;
    signal.throwIfAborted();
    if (modelSelection.provider !== PROVIDER || modelSelection.model !== MODEL) problem('USE_CODING_PRESET');
    // Only claimed user input can become a new Hermes turn, never generated context or tool output.
    ctx.xiaonuanBridge.admit(agent, messages);
    return decision;
  });
  ctx.on('agent/request-error', ({ agent }, next) => local(agent) ? undefined : next());
  ctx.on('agent/status', ({ agent, status }) => { if (local(agent) && status === 'idle') ctx.xiaonuanBridge.release(agent.id); });
  ctx.on('agent/disposed', ({ agent }) => { if (local(agent)) ctx.xiaonuanBridge.release(agent.id); });
}
