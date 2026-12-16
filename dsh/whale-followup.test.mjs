import {followup} from './whale-followup.mjs'
import {mkdtempSync,writeFileSync,rmSync} from 'node:fs'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {createHash} from 'node:crypto'
import assert from 'node:assert/strict'
const d=mkdtempSync(join(tmpdir(),'whale-follow-'))
try {
  const key='p2p:bot:user'
  const now=Date.now()+5000
  const day=new Date(now+28800000).toISOString().slice(0,10)
  const hash=createHash('sha256').update(key).digest('hex').slice(0,24)
  writeFileSync(join(d,'owner-agent.json'),JSON.stringify({botId:'bot',ownerId:'user'}))
  writeFileSync(join(d,'activity-'+hash+'-'+day+'.receipt'),'unconfirmed')
  const state={sessions:{[key]:'s'},bots:{bot:{contextTokens:{user:{at:now}}}},outbound:[]}
  const save=()=>writeFileSync(join(d,'state.json'),JSON.stringify(state))
  save()
  assert.match(followup(d,'s',now),/小记/)
  assert.equal(followup(d,'other',now),'')
  assert.equal(followup(d,'s',now+200000),'')
  state.outbound.push({botId:'bot',toUserId:'user',at:now})
  save()
  assert.doesNotMatch(followup(d,'s',now),/小记/)
} finally {rmSync(d,{recursive:true})}
