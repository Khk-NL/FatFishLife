import net from 'node:net'
import dns from 'node:dns'
// DSH profile extension. Provider credentials remain in their native adapters.
export const name = 'whale-quota-route'
export const inject = ['llm']
const school = ['chatecnu', 'ecnu-max']
const buddy = ['workbuddy', 'deepseek-v4.1-flash']
const api = ['deepseek-official', 'deepseek-flash']
const exhausted = f => ['QUOTA_EXCEEDED','RATE_LIMIT','INSUFFICIENT_QUOTA'].includes(f?.code)
  || [402,429].includes(f?.status) || /insufficient[_ ](?:balance|quota|credits)|quota exceeded|余额不足|额度不足|积分不足|额度已用完|^402\b/i.test(f?.message ?? '')

export function apply(ctx) {
  dns.setDefaultResultOrder('ipv4first')
  if (net.getDefaultAutoSelectFamilyAttemptTimeout() < 2200) net.setDefaultAutoSelectFamilyAttemptTimeout(2200)
  const inner = new WeakSet()
  const pause = new Map()
  const supports = (o, pair) => o.provider === pair[0] && o.model === pair[1]
  console.info('whale-route ready')
  const timer = setTimeout(async () => {
    for (const [provider,model,reasoningEffort] of [[...school,'max'],[...buddy,'max'],['openai-codex','gpt-6.2-sol','xhigh']]) {
      try {
        const prepared = await ctx.llm.prepareCall({provider,model,reasoningEffort},AbortSignal.timeout(4000))
        console.info('whale-route capability',provider,prepared.config.reasoningEffort)
      } catch (e) { console.info('whale-route unavailable',provider,String(e.code).replace(/[^A-Z_]/g,'').slice(0,30)) }
    }
  }, 5500)
  ctx.effect(()=>()=>clearTimeout(timer))
  ctx.on('llm/stream', (o, next) => {
    if (inner.has(o)) return next()
    if (o.provider === 'openai-codex' && o.model === 'gpt-6.2-sol') return explicitGPT(o,next)
    if (![school,buddy,api].some(p => supports(o,p))) return next()
    return route(o)
  }, {global:true})
  async function* explicitGPT(o,next) {
    let effort
    try {
      const resolved = await ctx.llm.prepareCall({provider:o.provider,model:o.model,reasoningEffort:'xhigh'},o.signal)
      effort = resolved.config.reasoningEffort
    } catch { return yield* next() }
    yield* request(o,[o.provider,o.model],effort)
  }
  function request(o, [provider,model], reasoningEffort='max') {
    const input = {...o, provider, model, reasoningEffort, ...(provider === 'chatecnu' ? {maxTokens:Math.min(o.maxTokens ?? 64000,64000)} : {})}
    inner.add(input)
    return ctx.llm.stream(input)
  }
  async function* route(o) {
    for (const pair of [school, buddy, api]) {
      if (o.signal?.aborted) return
      if (Date.now() < pause.get(pair)) continue
      if (pair === buddy) {
        let q
        try { q = await ctx.get('fatfishWorkBuddyQuota')?.read(AbortSignal.timeout(3500)) } catch {}
        if (!q || q.modelAvailable !== true || !(q.giftCredits > 0) || q.expiresAt && q.expiresAt <= Date.now()) continue
      }
      let started = false
      const buffered = []
      let fallback = false
      for await (const part of request(o,pair)) {
        if (!started && part.type === 'usage') { buffered.push(part); continue }
        if (!started && part.type === 'finish' && part.reason?.kind === 'error'
          && pair !== api && !o.signal?.aborted && exhausted(part.reason.failure)) {
          pause.set(pair, Date.now() + (part.reason.failure.code === 'RATE_LIMIT' ? 60000 : 900000))
          ctx.logger.info('whale-route quota fallback ' + pair[0])
          fallback = true
          break
        }
        if (!started) {
          started = true
          if (pair !== school) ctx.logger.info('whale-route selected ' + pair[0])
          yield* buffered
        }
        yield part
      }
      if (!fallback) return
    }
  }
}
