import { createHash } from 'node:crypto'
import { readFileSync, statSync } from 'node:fs'
import { join } from 'node:path'

export const name = 'whale-followup'
export const inject = ['systemPrompt']

export function followup(root, sessionId, now = Date.now()) {
  if (!sessionId) return ''
  try {
    const {botId,ownerId} = JSON.parse(readFileSync(join(root,'owner-agent.json'),'utf8'))
    if (!botId || !ownerId) return ''
    const key = 'p2p:' + botId + ':' + ownerId
    const state = JSON.parse(readFileSync(join(root,'state.json'),'utf8'))
    if (state.sessions[key] !== sessionId) return ''
    const stamp = state.bots[botId].contextTokens[ownerId]?.at
    if (!(stamp <= now && stamp > now - 180000)) return ''
    const last = state.outbound.findLast(e => e.botId === botId && e.toUserId === ownerId)?.at ?? 0
    const hash = createHash('sha256').update(key).digest('hex').slice(0,24)
    for (let back=0; back<3; back++) {
      const day = new Date(now+28800000-back*86400000).toISOString().slice(0,10)
      const path = join(root,'activity-'+hash+'-'+day+'.receipt')
      const file = statSync(path,{throwIfNoEntry:false})
      if (!file || last >= file.mtimeMs || stamp <= file.mtimeMs) continue
      if (readFileSync(path,'utf8').trim() === 'unconfirmed')
        return day+' 微信小记已落盘，推送未获确认。先回应老大当前的问题，再顺带提一句漏掉的小记，问老大要不要看。别重发旧消息。'
    }
    return '有未完的事、约好的回访或真实的新发现时，主动问一句具体的事。提醒先查重，用 schedule_create 定在当前会话，默认北京时间，标题简写具体待办。系统自动把新提醒同步到 Obsidian 的 TaskNotes/Tasks，勿另建副本，确认写入需用 read_note 核对。闲聊无需每轮追问。'
  } catch { return '' }
}

export function apply(ctx) {
  const root = join(process.env.DSH_HOME || join(process.env.HOME,'.dsh'),'integrations','dsh-wechat')
  ctx.systemPrompt.context({name:'whale-owner-followup',order:10108,interpolate:false,
    text: context => followup(root,context.session?.id)})
  console.info('whale-followup ready')
}
