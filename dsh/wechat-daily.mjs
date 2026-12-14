import { appendFileSync, readFileSync, writeFileSync, existsSync } from 'node:fs'
import { join } from 'node:path'
import { createHash } from 'node:crypto'

const dayOf = now => new Date(+now + 28800000).toISOString().slice(0, 16)
const scope = key => createHash('sha256').update(key).digest('hex').slice(0, 24)
const topics = ['查资料','处理文件','查笔记','处理影音','检查运行环境','查日程','用其他工具']
export function topic(name) {
  return topics[[/search|fetch|web/i,/file|read|edit|write/i,/obsidian|note|memory/i,/bili|video|image/i,/bash|shell|status/i,/calendar|remind|schedule/i].findIndex(re=>re.test(name))] ?? topics.at(-1)
}
function read(file) {
  try { return readFileSync(file, 'utf8') } catch(e) { if(e.code !== 'ENOENT') throw e; return '' }
}
export function recordDay(root,key,pending,ok,now=new Date()) {
  const day=dayOf(now).slice(0,10)
  const categories=topics.filter(t=>pending.dailyTopics?.has(t))
  appendFileSync(join(root,'activity-'+scope(key)+'-'+day+'.jsonl'),JSON.stringify({ok,categories})+'\n',{mode:0o600})
}
export async function daily(root,key,send,now=new Date()) {
  const [day,time]=dayOf(now).split('T')
  if(time<'23:50') return
  const prefix=join(root,'activity-'+scope(key)+'-'+day)
  if(existsSync(prefix+'.receipt')) return
  const rows=read(prefix+'.jsonl').split('\n').filter(Boolean).map(JSON.parse)
  const count=rows.filter(r=>r.ok).length
  const used=topics.filter(t=>rows.some(r=>r.categories.includes(t)))
  const report=rows.length ? '老大，今天本鱼在微信回了'+count+'轮'+
    (used.length?'，用过的工具涉及'+used.join('、'):'')+
    (rows.length>count?'，还有'+(rows.length-count)+'轮没正常结束':'') :
    '老大，今天本鱼这边没记到微信任务'
  const file=join(root,'../../whale-diary.md')
  const marker='<!-- wechat-daily '+day+' -->'
  if(!read(file).includes(marker)) appendFileSync(file,'\n## '+day+' ｜ 微信小记\n'+report+'\n'+marker+'\n',{mode:0o600})
  try { writeFileSync(prefix+'.receipt','claimed',{flag:'wx',mode:0o600}) }
  catch(e){ if(e.code==='EEXIST') return; throw e }
  const sent=await send(report)
  const status=sent===1?'sent':'unconfirmed'
  writeFileSync(prefix+'.receipt',status)
  return status
}
