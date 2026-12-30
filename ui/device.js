// Static installation only. The Windows server supplies a no-op at this path.
// Match the personal planner API so both editions can share the original UI.
function devicePlanner(storage, clock = () => new Date()) {
  const key = 'focus.personal.v1', workspace = 'focus.projects.v1'
  const read = (k, fallback) => JSON.parse(storage.getItem(k)) || fallback
  const pad = n => String(n).padStart(2,'0')
  const iso = d => [d.getFullYear(),pad(d.getMonth()+1),pad(d.getDate())].join('-')
  const date = d => new Date(d+'T12:00:00')
  const shift = (d,n) => { const a=date(d); a.setDate(a.getDate()+n); return iso(a) }
  const weekday = d => (date(d).getDay()+6)%7
  const monday = d => shift(d,-weekday(d))
  const sum = a => a.reduce((x,y)=>x+y,0)
  const requireValue = (ok,msg) => { if(!ok) throw Error(msg) }

  return function request(url,body) {
    const [path,query] = url.split('?'), params = new URLSearchParams(query)
    const time=clock(), today=iso(time), b=body||{}
    if(path==='/api/workspace'){
      const old=read(workspace,{})
      if(!body) return old
      requireValue(b.version===1 && (old.rev||0)+1===b.rev,'Project changed. Reload first.')
      if(old.rev) storage.setItem(workspace+'.previous',JSON.stringify(old))
      storage.setItem(workspace,JSON.stringify(body))
      return {ok:true}
    }
    const data=read(key,{tasks:[],habits:[],books:[],entries:[],prefs:{}})
    const {tasks,habits,books,entries,prefs}=data
    const rows=d=>tasks.filter(t=>t.date===d).sort((a,b)=>(a.start??1441)-(b.start??1441))
        .map(t=>({...t,state:t.done?'done':'open'}))
    const due=(h,d)=>h.ticks.includes(d)||(h.start<=d&&h.days.includes(weekday(d)))
    const activeOn=d=>habits.filter(h=>!h.archived&&due(h,d))
    const state=d=>({date:d,today,isToday:d===today,clock:time.getHours()*60+time.getMinutes(),tasks:rows(d),life:summary()})
    function groups(){
      const weekStart=monday(today)
      const list=habits.map(h=>{
        const week=Array.from({length:7},(_,i)=>{
          const d=shift(weekStart,i)
          return {date:d,done:h.ticks.includes(d),planned:due(h,d),future:d>today,today:d===today}
        })
        return {...h,today:due(h,today),done:h.ticks.includes(today),week,
          weekDue:week.filter(t=>t.planned).length,weekDone:week.filter(t=>t.done).length}
      })
      const active=list.filter(h=>!h.archived)
      return {active,weekStart,archived:list.filter(h=>h.archived),
        weekDone:sum(active.map(h=>h.weekDone)),weekDue:sum(active.map(h=>h.weekDue))}
    }
    function garden(){
      const focus=tasks.filter(t=>t.done).map(t=>({type:'focus',date:t.date,label:t.title,w:2}))
      const habit=habits.flatMap(h=>h.ticks.map(d=>({type:'habit',date:d,label:'Habit: '+h.name,w:1})))
      const all=focus.concat(habit), steps=focus.length*2+habit.length
      const plots=Math.max(0,Math.floor((steps-1)/48)),filled=steps-plots*48
      return {steps,plots,filled,plotSize:48,slots:12,focus:focus.length,habit:habit.length,
        stages:Array.from({length:12},(_,i)=>Math.min(4,Math.max(0,filled-i*4))),
        today:sum(all.filter(t=>t.date===today).map(t=>t.w)),
        recent:all.sort((a,b)=>b.date.localeCompare(a.date)).slice(0,8)}
    }
    function summary(){
      const g=groups(),due=g.active.filter(h=>h.today)
      return {habits:due,habitsDone:due.filter(h=>h.done).length,habitCount:g.active.length,
        weekDone:g.weekDone,weekDue:g.weekDue,reading:books.filter(t=>t.status==='reading'),garden:garden(),prefs}
    }
    function full(month){
      month=month||today.slice(0,7)
      const adjacent=n=>{let d=date(month+'-01');d.setMonth(d.getMonth()+n);return iso(d).slice(0,7)}
      const expenseCategories=['Food','Home','Transport','Study','Health','Fun','Other']
      const incomeCategories=['Pay','Stipend','Gift','Other']
      const list=entries.filter(t=>t.date.startsWith(month)).sort((a,b)=>b.date.localeCompare(a.date))
      const total=type=>sum(list.filter(t=>t.type===type).map(t=>t.cents))
      const incomeCents=total('income'),expenseCents=total('expense')
      const categories=[...new Set([...expenseCategories,...incomeCategories,...entries.map(t=>t.category)])]
      const breakdown=categories.map(category=>{
        const cents=sum(list.filter(t=>t.type==='expense'&&t.category===category).map(t=>t.cents))
        return {category,cents,pct:expenseCents?Math.round(cents*100/expenseCents):0}
      }).filter(t=>t.cents).sort((a,b)=>b.cents-a.cents)
      return {today,habits:groups(),books,garden:garden(),prefs,budget:{month,prev:adjacent(-1),next:adjacent(1),
        entries:list,incomeCents,expenseCents,netCents:incomeCents-expenseCents,categories,expenseCategories,incomeCategories,breakdown}}
    }
    if(path==='/api/week'){
      const start=monday(params.get('start')||today)
      const days=Array.from({length:7},(_,i)=>{
        const d=shift(start,i),a=activeOn(d)
        return {date:d,isToday:d===today,isPast:d<today,tasks:rows(d),habits:{due:a.length,done:a.filter(h=>h.ticks.includes(d)).length}}
      })
      return {today,start,end:shift(start,6),days}
    }
    if(path==='/api/state') return state(params.get('date')||today)
    if(path==='/api/life') return full(params.get('month'))
    requireValue(body,'Unknown request')
    const [, ,kind,op]=path.split('/')
    let id=b.id
    if(kind==='prefs') prefs.theme=b.theme
    else {
      const list={task:tasks,habit:habits,book:books,budget:entries}[kind],action=op||b.action
      requireValue(Array.isArray(list),'Unknown list')
      if(action==='add'){id=crypto.randomUUID();list.unshift({id})}
      const item=list.find(t=>t.id===id)
      requireValue(item,'The item moved or was removed. Reload first.')
      if(action==='delete') list.splice(list.indexOf(item),1)
      else if(kind==='task'){
        if(action==='check') item.done=!!b.done
        else {
          requireValue(b.title.trim()&&(b.end==null||b.start!=null&&b.start<b.end),'Enter a title and a valid time range.')
          if(b.checkOverlap) requireValue(!rows(b.date).some(t=>t.start!=null&&t.start<b.end&&(t.end??t.start+1)>b.start),'That time is already taken.')
          Object.assign(item,{date:b.to||b.date,title:b.title.trim(),start:b.start,end:b.end,kind:b.kind,done:!!item.done})
        }
      }else if(kind==='habit'){
        if(action==='archive')item.archived=b.archived
        else if(action==='check'){
          const set=new Set(item.ticks)
          if(b.done)set.add(today);else set.delete(today)
          item.ticks=[...set]
        }else{
          requireValue(b.name.trim()&&b.days.length,'Provide a habit and at least one day.')
          Object.assign(item,{name:b.name.trim(),days:b.days,archived:false,start:item.start||today,ticks:item.ticks||[]})
        }
      }else if(kind==='book'){
        if(action!=='progress'){
          requireValue(b.title.trim()&&(b.total==null||Number.isInteger(b.total)&&b.total>0),'Check title and total.')
          Object.assign(item,{title:b.title.trim(),total:b.total,kind:b.kind,status:b.status})
        }
        let n=b.progress??item.progress+b.delta
        requireValue(Number.isInteger(n),'Enter a whole number.')
        item.progress=Math.max(0,Math.min(n,item.total??100000))
        if(item.total&&item.progress===item.total)item.status='done'
        else if(action==='progress'&&item.status==='done')item.status='reading'
        if(item.status==='done'&&item.total)item.progress=item.total
      }else{
        const amount=String(b.amount).trim(),cents=Math.round(Number(amount)*100)
        requireValue(/^\d+(\.\d{1,2})?$/.test(amount)&&cents>0&&cents<=99999999999&&b.date,'Check date and amount.')
        Object.assign(item,{type:b.type,category:b.category||'Other',date:b.date,note:b.note,cents})
      }
    }
    const response={ok:true,id,state:state(b.view||b.date||today),full:full(b.month)}
    storage.setItem(key,JSON.stringify(data))
    return response
  }
}
if(typeof module!=='undefined')module.exports=devicePlanner
else {
  const original=window.fetch.bind(window)
  const request=devicePlanner(localStorage)
  window.fetch=async (url,options={})=>{
    if(typeof url!=='string'||!url.startsWith('/api/'))return original(url,options)
    try{return new Response(JSON.stringify(request(url,options.body?JSON.parse(options.body):null)))}
    catch(err){return new Response(JSON.stringify({ok:false,error:err.message}),{status:400})}
  }
  if('serviceWorker' in navigator) navigator.serviceWorker.register('./sw.js').catch(console.warn)
  window.addEventListener('DOMContentLoaded',()=>{
    const quit=document.getElementById('quit')
    if(!quit)return
    quit.textContent='Install'
    quit.onclick=()=>alert('iPhone: in Safari, tap Share, then Add to Home Screen. Turn on Open as Web App if shown. Desktop: use Install in your browser menu. Your records stay on this device. Install before entering data.')
  })
}
