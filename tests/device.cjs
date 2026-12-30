const {test}=require('node:test')
const assert=require('node:assert/strict')
const engine=require('../ui/device.js')
function setup(){
  let saved=new Map()
  let store={getItem:k=>saved.get(k)??null,setItem:(k,v)=>saved.set(k,v)}
  let time=()=>new Date(2027,0,25,21,0)
  return [engine(store,time),()=>engine(store,time)]
}
test('schedule a project block, reject overlaps and preserve across restart',()=>{
  const [call,reload]=setup()
  const body={action:'add',date:'2027-01-25',start:1260,end:1310,title:'Design',kind:'work',checkOverlap:true}
  const {id}=call('/api/task',body)
  assert.throws(()=>call('/api/task',body))
  call('/api/task',{id,action:'check',done:true})
  assert.equal(reload()('/api/week').days[0].tasks[0].done,true)
  assert.equal(call('/api/state').life.garden.steps,2)
  call('/api/task',{id,action:'delete'})
  assert.equal(call('/api/state').tasks.length,0)
})
test('reading, habits, preferences and garden',()=>{
  const [call]=setup()
  call('/api/prefs',{theme:'dark'})
  const {id}=call('/api/habit/add',{name:'Walk',days:[0]})
  for(let i=0;i<2;i++)call('/api/habit/check',{id,done:true})
  assert.equal(call('/api/life').habits.weekDone,1)
  assert.equal(call('/api/life').garden.steps,1)
  call('/api/habit/archive',{id,archived:true})
  assert.equal(call('/api/state').life.habits.length,0)
  const book=call('/api/book/add',{title:'Book',kind:'pages',progress:1,total:3,status:'reading'})
  call('/api/book/progress',{id:book.id,delta:2})
  assert.equal(call('/api/life').books[0].status,'done')
  assert.equal(call('/api/state').life.prefs.theme,'dark')
})
test('budget uses integer cents and calendar months',()=>{
  const [call]=setup()
  let v={type:'expense',category:'Food',amount:'2.12',date:'2027-01-25'}
  call('/api/budget/add',v)
  assert.throws(()=>call('/api/budget/add',{...v,amount:'2.345'}))
  call('/api/budget/add',{...v,type:'income',amount:'30'})
  assert.equal(call('/api/life').budget.netCents,2788)
  assert.equal(call('/api/life?month=2027-02').budget.entries.length,0)
})
test('device workspace survives reload and rejects stale writes',()=>{
  const [call,reload]=setup()
  let data={rev:1,version:1,projects:[]}
  call('/api/workspace',data)
  assert.throws(()=>call('/api/workspace',data))
  assert.deepEqual(reload()('/api/workspace'),data)
})
