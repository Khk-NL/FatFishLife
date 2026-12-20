import {test} from 'node:test'
import assert from 'node:assert/strict'
import {mkdtempSync,writeFileSync,rmSync} from 'node:fs'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {syncTasks,taskNote} from './whale-tasknotes.mjs'

const task = {id:'test', title:'提交作业', scheduledAt:'2026-12-24T16:30:00Z',
  createdAt:'2026-12-21T01:00:00Z',status:'active',target:{kind:'session',sessionId:'s'},
  involvedSessionIds:['s'],rrule:'RRULE:FREQ=DAILY;COUNT=1'}

test('TaskNotes filename, local time, absolute reminder and recurrence',()=>{
  const {path,content} = taskNote(task)
  assert.equal(path,'TaskNotes/Tasks/提交作业.md')
  assert.match(content,/"absoluteTime":"2026-12-25T00:30:00.000\+08:00"/)
  assert.doesNotMatch(content,/recurrence/)
  assert.match(taskNote({...task,rrule:'RRULE:FREQ=WEEKLY'}).content,/recurrence: "FREQ=WEEKLY"/)
  assert.throws(()=>taskNote({...task,title:'../..'}))
})

test('only owner schedules, never overwrite, readback before deduplication',async t=>{
  const root=mkdtempSync(join(tmpdir(),'tasknote-'))
  t.after(()=>rmSync(root,{recursive:true}))
  writeFileSync(join(root,'owner-agent.json'),JSON.stringify({botId:'b',ownerId:'o'}))
  writeFileSync(join(root,'state.json'),JSON.stringify({sessions:{'p2p:b:o':'s'}}))
  const path=taskNote(task).path
  const notes=new Map([[path,'manual']])
  let writes=0
  const request=async (key,body)=>{
    if(body){writes++;notes.set(key,body)}
    return notes.get(key)??null
  }
  await syncTasks(root,[{...task,status:'ended'},{...task,involvedSessionIds:['x','s']},
    {...task,target:{kind:'session',sessionId:'x'}}],request)
  assert.equal(writes,0)
  await syncTasks(root,[task,task],request)
  assert.equal(notes.get(path),'manual')
  assert.equal(writes,1)
  assert.equal(notes.size,2)
})
