const PM=(()=>{
const uid=()=>crypto.randomUUID(),iso=d=>[d.getFullYear(),String(d.getMonth()+1).padStart(2,'0'),String(d.getDate()).padStart(2,'0')].join('-'),now=()=>iso(new Date()),add=(d,n)=>{let t=new Date(d+'T12:00');t.setDate(t.getDate()+n);return iso(t)},days=(a,b)=>Math.round((Date.parse(b)-Date.parse(a))/86400000)
function check(v,msg){if(!v)throw Error(msg)}
const states=['Ready','Doing','Blocked','Review','Accepted'],sum=(a,k)=>+a.reduce((n,t)=>n+t[k],0).toFixed(2)
function project(name){return {id:uid(),name,goal:'',team:7,review:7,assistant:'',work:'12345',reviewDay:0,issues:[],sprints:[],events:[],imports:[]}}
function sprint(n,start,end,goal){return {n,start,end,goal,leave:0,commit:null,closed:false,retro:null}}
function issue(id,s,title,h){return {id,s,title,h,baseline:{s,h},remaining:h,actual:0,owner:'',epic:'',priority:2,deps:[],test:'',state:'Ready',result:'',proof:'',missing:'',reviewer:'',block:'',next:'',follow:'',since:'',created:now()}}
function current(p,date){return p.sprints.find(s=>s.start<=date&&date<=s.end)||p.sprints.find(s=>s.start>date)||p.sprints.at(-1)}
function rows(p,s){return p.issues.filter(x=>x.s===(s?.n||0))}
function lookup(p,id){return p.issues.find(t=>t.id===id)}
function waits(p,x){return x.deps.filter(id=>lookup(p,id)?.state!=='Accepted')}
function status(p,x){return waits(p,x).length?'Blocked':x.state}
function picks(p,s){if(!s||s.closed)return []
return p.issues.filter(x=>x.s&&x.s<=s.n&&['Doing','Ready'].includes(status(p,x))).sort((a,b)=>(b.state==='Doing')-(a.state==='Doing')||a.priority-b.priority||a.s-b.s||a.created.localeCompare(b.created))}
function nights(p,a,b){if(!a||a>b)return 0;let n=days(a,b),v=Math.floor(n/7)*p.work.length;for(let i=0;i<n%7;i++)v+=+p.work.includes(new Date(add(a,i)+'T12:00').getDay());return v}
function capacity(p,s){return Math.max(0,+(p.team*nights(p,s.start,add(s.end,1))/p.work.length-s.leave).toFixed(2))}
function validate(p){
check(p.name.trim()&&/^[0-6]+$/.test(p.work)&&new Set(p.work).size===p.work.length&&[p.team,p.review].every(n=>Number.isFinite(n)&&n>=0),'Check name, hours and unique working days (0–6).')
check(Array.isArray(p.events)&&Array.isArray(p.imports)&&p.events.every(v=>Array.isArray(v.totals)&&v.totals.every(r=>Number.isFinite(r.h)&&Number.isInteger(r.n))),'Invalid history')
check(typeof p.work==='string'&&Number.isInteger(p.reviewDay)&&p.reviewDay>=0&&p.reviewDay<=6,'Check working days.')
const range=new Set([0]),map=new Map()
let prev='',previousNumber=0
for(const s of p.sprints){
check(Number.isInteger(s.n)&&s.n>previousNumber&&s.n<10000&&!range.has(s.n)&&s.start>prev&&s.start<=s.end&&[s.start,s.end].every(d=>/^20\d\d-\d\d-\d\d$/.test(d)&&add(d,0)===d)&&Number.isFinite(s.leave)&&s.leave>=0,'Check sprint number and dates. Sprint dates must be valid and cannot overlap.')
check(typeof s.goal==='string'&&s.goal.trim()&&(s.commit===null||Array.isArray(s.commit))&&(!s.closed||(Array.isArray(s.final)&&s.retro&&s.commit)),'Incomplete sprint or goal')
range.add(s.n);prev=s.end;previousNumber=s.n}
for(const x of p.issues){
check(typeof x.id==='string'&&Array.isArray(x.deps)&&Number.isInteger(x.baseline.s)&&typeof x.created==='string','Invalid issue record')
check(/^[A-Za-z0-9_.-]{1,60}$/.test(x.id)&&!map.has(x.id)&&x.title.trim()&&range.has(x.s)&&states.includes(x.state)&&[x.h,x.actual,x.remaining,x.baseline.h].every(n=>Number.isFinite(n)&&n>=0)&&x.h>0&&x.priority>=1&&x.priority<=3,'Check issue ID, title, sprint, or estimates for '+x.id)
check(x.state==='Accepted'?x.remaining===0:x.remaining>0,'Open issues need positive remaining hours.')
if(x.state==='Blocked')check(x.block.trim()&&x.next.trim()&&x.owner.trim()&&x.follow&&x.since,'Record the blocker, owner, next action and follow-up date.')
if(['Review','Accepted'].includes(x.state))check([x.test,x.proof,x.result,x.missing,x.reviewer].every(v=>v.trim()),'Include criteria, evidence, result, outstanding checks and reviewer.')
if(x.state==='Accepted')check(x.verdict==='Pass'&&x.missing.trim().toLowerCase()==='none','Acceptance needs passing checks and “None” under outstanding checks.')
map.set(x.id,x)}
let visiting=new Set(),done=new Set()
function visit(x){if(done.has(x.id))return;check(!visiting.has(x.id),'Dependency cycle at '+x.id);visiting.add(x.id)
for(let id of x.deps){let y=map.get(id);check(y,'Missing prerequisite '+id+' for '+x.id);visit(y);if(['Doing','Review','Accepted'].includes(x.state))check(y.state==='Accepted','Prior issue '+id+' is still open.')}
done.add(x.id);visiting.delete(x.id)}
p.issues.forEach(visit)
return p}
function record(p,kind,text,details={}){
p.events.push({id:uid(),date:now(),at:new Date().toISOString(),kind,text,details,totals:p.sprints.filter(s=>s.commit&&!s.closed).map(s=>({n:s.n,h:sum(rows(p,s),'remaining')}))})}
function update(p,y,reason){
let old=lookup(p,y.id), prior=old?.state
if(prior==='Blocked'&&y.state!=='Blocked'){
 y.block='';y.follow='';y.next=''
}
if(y.state!=='Accepted'&&prior==='Accepted')y.verdict='Recheck'
let changed=old&&(old.s!==y.s||old.h!==y.h||old.title!==y.title||old.test!==y.test||String(old.deps)!==String(y.deps))
if(p.sprints.some(s=>s.closed&&(s.n===y.s||s.n===old?.s)))throw Error('Closed sprint. Use an open sprint for new work.')
if((!old||changed)&&p.sprints.some(s=>s.commit&&(s.n===y.s||s.n===old?.s)))check(reason.trim(),'Give a scope change reason.')
if(y.state==='Accepted'){
check(prior==='Review','Submit for review first.');check(!changed,'Save scope changes and review them before acceptance.');y.remaining=0
}
if(prior==='Accepted')check(y.state==='Ready','Reopen to Ready before editing accepted work.')
y.since=y.state==='Blocked'?old?.since||now():''
if(old)p.issues[p.issues.indexOf(old)]=y;else p.issues.push(y)
let flagged=[],again=true
while(again){again=false;for(let t of p.issues)if(t!==y&&['Doing','Review','Accepted'].includes(t.state)&&waits(p,t).length){t.state='Ready';t.remaining=t.remaining||t.h;t.verdict='Recheck';flagged.push(t.id);again=true}}
validate(p);record(p,changed||!old?'Scope':'Issue',y.id+' → '+y.state+(reason?' · '+reason:'')+(flagged.length?' · Recheck '+flagged.join(', '):''),{before:old,after:structuredClone(y),flagged})}
function commit(p,s){
let list=rows(p,s);check(!s.commit&&list.length&&s.goal.trim(),'Set a goal and add work first.')
s.commit=list.map(x=>({id:x.id,h:x.h}));record(p,'Commit','Sprint '+s.n+' · '+sum(list,'h')+'h',s.commit)}
function close(p,s,retro,moves){
check(s.commit&&!s.closed&&retro.owner.trim()&&retro.action.trim()&&retro.due,'Commit the sprint first and assign a retrospective action.')
let list=rows(p,s);let frozen=structuredClone(list)
for(const x of list.filter(x=>x.state!=='Accepted')){
let n=moves.get(x.id);check(n===0||p.sprints.some(t=>t.n===n&&n>s.n&&!t.closed),'Choose backlog or a later open sprint for '+x.id);x.s=n}
for(let n of new Set(moves.values()))if(n){
 let dest=p.sprints.find(t=>t.n===n)
 if(dest.commit)record(p,'Scope','Carryover from sprint '+s.n+' to committed sprint '+n,{ids:[...moves].filter(t=>t[1]===n).map(t=>t[0])})
}
s.final=frozen;s.retro={...retro,id:uid()};s.closed=true;record(p,'Close','Sprint '+s.n+' · '+retro.action,{moves:[...moves],retro:s.retro})}
function parse(text){
let a=[],row=[],field='',quoted=false
text=text.replace(/^\uFEFF/,'').replace(/\r\n?/g,'\n')+'\n'
for(let i=0;i<text.length;i++){let c=text[i]
if(c==='"'){if(quoted&&text[i+1]==='"'){field+='"';i++}else quoted=!quoted}
else if(!quoted&&[',','\n'].includes(c)){row.push(field.trim());field='';if(c==='\n'){if(row.some(Boolean))a.push(row);row=[]}}
else field+=c}
check(!quoted&&a.length>1,'Check CSV quotes and rows.');return a}
function merge(p,raw){
let q=structuredClone(p),[head,...data]=parse(raw),count=0,skip=0
for(const h of ['ID','Sprint','Start','End','Goal','Hours','Outcome'])check(head.includes(h),'Missing column '+h)
check(new Set(head).size===head.length,'Duplicate headers')
for(const [i,r] of data.entries()){
check(r.length===head.length,'Wrong column count on row '+(i+2))
let v=Object.fromEntries(head.map((k,j)=>[k,r[j]])),n=+v.Sprint,prior=q.imports.find(t=>t.id===v.ID),sig=JSON.stringify(v)
if(prior){check(prior.sig===sig,'Conflicting duplicate '+v.ID);skip++;continue}
check(!lookup(q,v.ID),'Existing ID '+v.ID)
check(Number.isInteger(n)&&n>0&&v.Goal,'Check sprint and goal on row '+(i+2))
let s=q.sprints.find(x=>x.n===n)
if(!s)q.sprints.push(s=sprint(n,v.Start,v.End,v.Goal))
check(!s.commit&&s.start===v.Start&&s.end===v.End&&s.goal===v.Goal,'Sprint '+n+' conflicts with an existing plan. Import into a new project.')
let x=issue(v.ID,n,v.Outcome,+v.Hours)
Object.assign(x,{owner:v['Proposed owner']||'',epic:v.Track||'',test:v.Acceptance||'',deps:(v.Prerequisites||'').split(/[,;]/).map(k=>k.trim()).filter(Boolean)})
q.issues.push(x);q.imports.push({id:v.ID,sig});count++}
q.sprints.sort((a,b)=>a.n-b.n);validate(q);if(count)record(q,'Import',count+' issues');return {q,count,skip,head}}
return {uid,now,add,days,check,states,sum,project,sprint,issue,current,rows,lookup,waits,status,picks,nights,capacity,validate,record,update,commit,close,merge}
})()
if(typeof module!=='undefined')module.exports=PM
