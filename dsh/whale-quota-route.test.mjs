import { apply } from './whale-quota-route.mjs'
import assert from 'node:assert/strict'
for (const [route,quota,errors,expected] of [
 ['chatecnu',5,0,'chatecnu'],
 ['chatecnu',5,1,'chatecnu workbuddy'],
 ['chatecnu',0,1,'chatecnu deepseek-official'],
 ['chatecnu',5,2,'chatecnu workbuddy deepseek-official'],
 ['openai-codex',5,0,'openai-codex'],
 ['chatecnu',5,-1,'chatecnu']
]){
 let hook
 const called=[]
 const llm={prepareCall:async config=>({config}),stream:o=>hook(o,async function*(){
   called.push(o.provider)
   assert.equal(o.reasoningEffort,route==='openai-codex'?'xhigh':'max')
   if(errors<0)yield {type:'block-start'}
   yield {type:'finish',reason:called.length<=Math.abs(errors)?{kind:'error',failure:{status:402}}:{kind:'completed'}}
 })}
 apply({llm,effect:f=>f()(),on:(_,f)=>hook=f,logger:{info(){}},get:()=>({read:async()=>({giftCredits:quota,modelAvailable:true})})})
 for await (const chunk of llm.stream({provider:route,model:route==='openai-codex'?'gpt-6.2-sol':'ecnu-max'})) {}
 assert.equal(called.join(' '),expected)
}
console.log('six routes OK')
