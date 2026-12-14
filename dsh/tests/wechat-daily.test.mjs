import test from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import { join } from 'node:path'
import { tmpdir } from 'node:os'
import { daily,recordDay,topic } from '../wechat-daily.mjs'
test('Shanghai daily, scope, privacy, idempotence and uncertain delivery',async t=>{
 const base=fs.mkdtempSync(join(tmpdir(),'fish-day-'))
 t.after(()=>fs.rmSync(base,{recursive:true,force:true}))
 const root=join(base,'integrations','dsh-wechat')
 fs.mkdirSync(root,{recursive:true})
 const now=new Date('2026-12-14T15:50:00Z')
 recordDay(root,'other',{dailyTopics:new Set([topic('search')])},true,now)
 recordDay(root,'owner',{dailyTopics:new Set([topic('bash')]),args:'secret'},true,now)
 let calls=0
 const send=async msg=>{
   calls++
   const diary=fs.readFileSync(join(base,'whale-diary.md'),'utf8')
   assert.ok(diary.includes(msg))
   assert.doesNotMatch(diary,/secret|bash|查资料/)
   return 1
 }
 assert.equal(await daily(root,'owner',send,new Date(+now-60000)),undefined)
 assert.equal(await daily(root,'owner',send,now),'sent')
 await daily(root,'owner',send,now)
 assert.equal(calls,1)
 const tomorrow=new Date(+now+86400000)
 await assert.rejects(daily(root,'owner',async()=>{throw Error('unknown')},tomorrow))
 await daily(root,'owner',send,tomorrow)
 assert.equal(calls,1)
})
