import {createHash} from 'node:crypto'
import {readFileSync, writeFileSync, existsSync, mkdirSync} from 'node:fs'
import {join} from 'node:path'

const json = path => JSON.parse(readFileSync(path, 'utf8'))
const shanghai = time => new Date(Date.parse(time) + 28800000).toISOString().replace('Z', '+08:00')

export function taskNote(task) {
  const title = task.title.normalize('NFC').replace(/[<>:"/\\|?*#^[\]\x00-\x1f]/g, ' ')
    .replace(/\s+/g, ' ').trim().replace(/^[. ]+|[. ]+$/g, '')
  if (!title || Buffer.byteLength(title) > 220 || /^(con|prn|aux|nul|com\d|lpt\d)(\.|$)/i.test(title))
    throw Error('invalid-title')
  const id = 'dsh-' + createHash('sha256').update(task.id).digest('hex').slice(0,24)
  const when = shanghai(task.scheduledAt)
  const created = shanghai(task.createdAt)
  const rule = task.rrule?.match(/^RRULE:(.+)$/m)?.[1]
  const fields = {id, tags:['task'], status:'open', priority:'normal', scheduled:when,
    dateCreated:created, dateModified:created, reminders:[{id,type:'absolute',absoluteTime:when}]}
  if (rule && !/(^|;)COUNT=1(;|$)/.test(rule)) fields.recurrence = rule
  const content = ['---', ...Object.entries(fields).map(([key,value]) =>
    key + ': ' + JSON.stringify(value)), '---', ''].join('\n')
  return {id, path:'TaskNotes/Tasks/'+title+'.md', content}
}

export async function syncTasks(root, tasks, request) {
  const {botId,ownerId} = json(join(root,'owner-agent.json'))
  const sid = json(join(root,'state.json')).sessions['p2p:'+botId+':'+ownerId]
  if (!botId || !ownerId || !sid) throw Error('owner-unavailable')
  const dir = join(root,'tasknotes-receipts')
  mkdirSync(dir,{recursive:true,mode:0o700})
  for (const task of tasks) {
    if (task.status !== 'active' || task.target?.kind !== 'session' || task.target.sessionId !== sid ||
        task.involvedSessionIds?.length !== 1 || task.involvedSessionIds[0] !== sid) continue
    try {
      const note = taskNote(task)
      const receipt = join(dir,note.id)
      if (existsSync(receipt)) continue
      let before = await request(note.path)
      if (before !== null && before !== note.content) {
        if (before.includes(note.id)) throw Error('title-conflict')
        note.path = note.path.slice(0,-3)+' ('+note.id.slice(-8)+').md'
        before = await request(note.path)
      }
      if (before === null) await request(note.path,note.content)
      const actual = before ?? await request(note.path)
      if (actual !== note.content) throw Error(before === null ? 'readback-mismatch' : 'title-conflict')
      writeFileSync(receipt,JSON.stringify({at:new Date().toISOString(),scheduled:task.scheduledAt}),
        {flag:'wx',mode:0o600})
      console.info('whale-tasknotes verified',note.id)
    } catch (e) {
      console.warn('whale-tasknotes failed',/^(invalid-title|readback-mismatch|title-conflict|fns-\d+)$/.test(e.message) ? e.message : 'sync-error')
    }
  }
}

export async function requestNote(path, content) {
  const token = readFileSync(join(process.env.HOME,'.config/fatfishlife/fns-api-token'),'utf8').trim()
  if (!token) throw Error('token-unavailable')
  const params = {vault:'Note',path}
  const write = content !== undefined
  const response = await fetch('http://127.0.0.1:9000/api/note'+(write?'':'?'+new URLSearchParams(params)),{
    method:write?'POST':'GET',redirect:'error',signal:AbortSignal.timeout(8000),
    headers:{Authorization:'Bearer '+token,'Content-Type':'application/json'},
    body:write?JSON.stringify({...params,content}):undefined
  })
  const result = await response.json()
  if (!write && response.ok && result.code === 430) return null
  if (!response.ok || result.code !== 1) throw Error('fns-'+Number(result.code))
  if (!write && typeof result.data?.content !== 'string') throw Error('invalid-response')
  return result.data?.content
}

export const name = 'whale-tasknotes'
export const inject = ['schedule']
export function apply(ctx) {
  const root = join(process.env.DSH_HOME || join(process.env.HOME,'.dsh'),'integrations','dsh-wechat')
  let queue = Promise.resolve()
  const sync = () => {
    queue = queue.then(async () => syncTasks(root,await ctx.schedule.catalog(),requestNote))
      .catch(() => console.warn('whale-tasknotes unavailable'))
  }
  ctx.on('schedule/changed',sync)
  ctx.on('ready',sync)
  console.info('whale-tasknotes ready')
}
