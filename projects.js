'use strict'
const $=id=>document.getElementById(id),dlg=$('dialog'),local=location.protocol==='file:' && typeof devicePlanner==='undefined',key='focusplanner.projects.v1'
const {now,add,check,rows,lookup,states,record,validate,sum,status}=PM
const e=v=>String(v??'').replace(/[&<>"']/g,c=>'&#'+c.charCodeAt(0)+';')
const fmt=d=>new Date(d+'T12:00').toLocaleDateString('en-US',{month:'short',day:'numeric'}),date=()=>preview||now()
let db={version:1,rev:0,projects:[],active:''},p,s,tab=0,choice=0,preview='',timer,busy=false,query='',all=false
const btn=(t,fn,cl='')=>'<button type="button" class="'+cl+'" onclick="'+e(fn)+'">'+e(t)+'</button>',bar=(v,total)=>'<div class="bar"><i style="width:'+Math.min(100,100*v/(total||1))+'%"></i></div>'
const tag=v=>'<span class="tag">'+e(v)+'</span>',stat=(a,b,c)=>'<article><small>'+e(a)+'</small><strong>'+e(b)+'</strong><small>'+e(c)+'</small></article>'
function field(k,t,v='',type='text',extra=''){return '<label>'+e(t)+(type==='area'?'<textarea name="'+k+'" '+extra+'>'+e(v)+'</textarea>':'<input name="'+k+'" type="'+type+'" value="'+e(v)+'" '+extra+'>')+'</label>'}
const num=(k,t,v)=>field(k,t,v,'number','min="0" step="0.01" required')
const select=(k,t,v,options)=>'<label>'+e(t)+'<select name="'+k+'">'+options.map(item=>{let [id,text]=Array.isArray(item)?item:[item,item];return '<option value="'+e(id)+'" '+(String(id)===String(v)?'selected':'')+'>'+e(text)+'</option>'}).join('')+'</select></label>'
const pair=(a,b)=>'<div class="pair">'+a+b+'</div>'
function toast(t){$('notice').textContent=t;clearTimeout(timer);timer=setTimeout(()=>$('notice').textContent='',3500)}
function modal(name,html,button,fn){
if(preview && !['Your projects','Backups & exports'].includes(name)){toast('Preview mode. Reset to today to make changes.');return}
$('heading').textContent=name;$('fields').innerHTML=html;$('error').textContent='';$('submit').hidden=!button;$('submit').textContent=button||''
$('form').onsubmit=async ev=>{ev.preventDefault();if(!fn||busy)return;busy=true;$('submit').disabled=true
try{await fn(Object.fromEntries(new FormData(ev.target)))}catch(err){$('error').textContent=err.message;$('error').scrollIntoView({block:'nearest'})}finally{busy=false;$('submit').disabled=false}}
if(!dlg.open)dlg.showModal();dlg.scrollTop=0}
async function api(url,body){let r=await fetch(url,body?{method:'POST',headers:{'Content-Type':'application/json','X-FP':'1'},body:JSON.stringify(body)}:{});let v=await r.json();check(r.ok&&v.ok!==false,v.error||'Save failed');return v}
function verify(v){check(v?.version===1&&Array.isArray(v.projects)&&Number.isInteger(v.rev)&&v.rev>=0,'Unsupported backup')
let ids=new Set();for(const q of v.projects){check(/^[a-f0-9-]{36}$/.test(q.id)&&!ids.has(q.id),'Invalid project key');ids.add(q.id);validate(q)}
check(!v.projects.length||ids.has(v.active),'Missing project');return v}
async function persist(v,msg='Saved'){
v.rev=db.rev+1;verify(v)
if(local){let old=localStorage.getItem(key);check((JSON.parse(old)?.rev||0)===db.rev,'Reload first. Another window saved changes.');if(old)localStorage.setItem(key+'.previous',old);localStorage.setItem(key,JSON.stringify(v))}
else await api('/api/workspace',v)
db=v;dlg.close();draw();toast(msg)}
async function change(fn,msg){let v=structuredClone(db),q=v.projects.find(a=>a.id===db.active);fn(q);await persist(v,msg)}
async function init(){try{if(local)$('home').hidden=true
try{document.documentElement.dataset.theme=localStorage.getItem('fp.theme')||'light'}catch{}
let data=local?JSON.parse(localStorage.getItem(key)):await api('/api/workspace')
if(data&&Object.keys(data).length)db=verify(data);draw()}catch(err){$('page').innerHTML='<p class="warn">Unable to load. '+e(err.message)+' Try the local server or restore the previous copy.</p>'}}
function go(i){tab=i;query='';all=false;draw();window.scrollTo(0,0)}
function jump(n){choice=n;go(1)}
function resetView(){choice=0;preview='';tab=0;query='';all=false}
async function activate(id){resetView();try{await persist({...db,active:id},'Project selected')}catch(err){alert(err.message)}}
function draw(){
p=db.projects.find(x=>x.id===db.active);s=p?.sprints.find(t=>t.n===choice)|| (p&&PM.current(p,date()))
$('foot').textContent=(local?'Browser storage • Export before moving files or switching browsers':'Local planner storage')+' · No cloud sync'
$('top').innerHTML='';$('nav').innerHTML=''
if(!p){$('page').innerHTML='<section class="hero empty"><em>Project workspace</em><h1>What would you like to finish?</h1><p>Give your project a goal. Then choose what fits this sprint and schedule your first focus block.</p>'+btn('Create a project','settings(true)')+btn('Import a backlog','imports()')+'</section><div class="empty">'+btn('Restore a project backup','files()')+'</div>';return}
$('top').innerHTML='<div class="row"><select aria-label="Project" onchange="activate(this.value)">'+db.projects.map(x=>'<option value="'+x.id+'" '+(p===x?'selected':'')+'>'+e(x.name)+'</option>').join('')+'</select><span class="push"></span><select aria-label="Sprint" onchange="choice=+this.value;draw()"><option value="0">By date</option>'+p.sprints.map(t=>'<option '+(choice===t.n?'selected':'')+' value="'+t.n+'">Sprint '+t.n+(t.closed?' · Closed':'')+'</option>').join('')+'</select>'+btn('+ Sprint','newSprint()')+btn('+ Issue','edit()','primary')+'</div>'
$('nav').innerHTML=['Today','Board','Planning','Blockers','Review','History','Settings'].map((t,i)=>btn(t,'go('+i+')',i===tab?'chosen':'')).join('')
$('page').innerHTML='<div class="row" style="margin-bottom:14px">'+(s?tag('Sprint '+s.n+' · '+fmt(s.start)+' – '+fmt(s.end)+' · '+(s.closed?'Closed':s.commit?'Committed':'Draft')):'')+'<small>'+e(p.goal)+'</small><span class="push"></span><input aria-label="Preview date" type="date" value="'+date()+'" onchange="preview=this.value;choice=0;draw()">'+(preview||choice?btn('Reset to today','preview=\'\';choice=0;draw()'):'')+'</div>'+(preview?'<p class="warn">Preview only. Return to today before making changes.</p>':'')+[todayPage,board,planning,blockers,review,historyPage,settingsPage][tab]()
if(tab===1)lanes()}
function card(x){return '<button class="task" onclick="edit(\''+x.id+'\')"><small>'+e(x.id)+' · '+e(x.epic||'General')+'</small><b>'+e(x.title)+'</b>'+tag(status(p,x))+' <small>'+x.remaining+'h · '+e(x.owner||'Unassigned')+'</small></button>'}
function stats(){if(!s)return ''
let a=s.closed?s.final:rows(p,s),rem=sum(a,'remaining'),cap=PM.capacity(p,s),accepted=a.filter(x=>x.state==='Accepted').length
return '<div class="stats">'+stat('Accepted',accepted+' / '+a.length,'Reviewed issues')+stat('Remaining',rem+' h',sum(a,'actual')+' h logged')+stat('Team capacity',cap+' h',rem>cap?(rem-cap).toFixed(1)+' h over capacity':'Full sprint after leave')+stat('Personal review',p.review+' h','Per week · separate')+'</div>'}
function todayPage(){
if(!s)return '<section><h1>Plan your first sprint</h1><p>Add a sprint goal and dates, or bring in a CSV backlog.</p>'+btn('New sprint','newSprint()','primary')+btn('Import','imports()')+'</section>'
let a=PM.picks(p,s),x=a[0],list=rows(p,s),n=list.filter(y=>y.state==='Accepted').length,pct=Math.round(100*n/(list.length||1)),blocked=p.issues.filter(y=>status(p,y)==='Blocked'),doing=p.issues.filter(y=>y.state==='Doing'),reviews=p.issues.filter(y=>y.state==='Review'),last=p.events.filter(y=>y.kind==='Check-in').at(-1)
let retro=p.sprints.filter(t=>t.retro&&!t.retro.done)
return '<div class="grid"><section class="hero"><svg viewBox="0 0 120 120" aria-hidden="true"><circle cx="60" cy="60" r="50" stroke="#456b5e" stroke-width="8" fill="none"/><circle cx="60" cy="60" r="50" stroke="#d6efac" stroke-width="8" fill="none" pathLength="100" stroke-dasharray="'+pct+' 100" transform="rotate(-90 60 60)"/><text x="60" y="67" fill="white" font-size="21" text-anchor="middle">'+pct+'%</text></svg><em>'+e(new Date(date()+'T12:00').toLocaleDateString('en-US',{weekday:'long'}))+' · '+(date()<s.start?'Upcoming sprint':'Next focus')+'</em><h1>'+e(x?.title||(s.closed?'Sprint closed':reviews.length?'Review submitted work':'Check the sprint plan'))+'</h1><p>'+e(s.goal)+'</p>'+(x?'<p>'+e(x.id)+' · '+Math.min(50,Math.ceil(x.remaining*60))+' min · '+(x.state==='Doing'?'Continue active work':x.s<s.n?'Earlier work is still open':'Ready by priority and age')+'</p>'+btn('Open issue',"edit('"+x.id+"')")+btn('Schedule block',"schedule('"+x.id+"')"):btn('Review sprint','go(4)'))+'</section><section><em>Daily check-in</em><h2>Plan the evening</h2><p>'+e(last?.text||'What changed yesterday, what will you do next, and where do you need help?')+'</p>'+btn('Check in','checkin()','primary')+' '+btn('Export handoff','handoff()')+'</section></div>'+stats()+
(new Date(date()+'T12:00').getDay()===p.reviewDay?'<p class="warn">Review day · Check evidence and carryover before closing.</p>':'')+
(doing.some(t=>doing.filter(other=>other.owner===t.owner).length>1)?'<p class="warn">Multiple active issues for one owner. Finish a task before starting another.</p>':'')+
'<div class="grid"><section><h2>Up next</h2>'+(a.slice(1,3).map(card).join('')||'No other ready work.')+'</section><section><h2>Needs attention</h2>'+btn(blocked.length+' blocked','go(3)')+' '+btn(reviews.length+' for review','go(4)')+retro.map(t=>'<p>'+e(t.retro.action+' · '+t.retro.owner+' · '+t.retro.due)+' '+btn('Mark complete','finishRetro('+t.n+')')+'</p>').join('')+reviews.slice(0,2).map(card).join('')+'</section></div>'}
function board(){return '<div class="row"><input type="search" aria-label="Search issues" placeholder="Search issue, owner, label" value="'+e(query)+'" oninput="query=this.value;lanes()">'+btn(all?'Show sprint':'All issues & backlog','all=!all;draw()')+'</div><div class="board" id="lanes"></div>'}
function lanes(){let a=(all?p.issues:rows(p,s)).filter(x=>[x.id,x.title,x.owner,x.epic].join(' ').toLowerCase().includes(query.toLowerCase())).sort((x,y)=>x.priority-y.priority)
$('lanes').innerHTML=states.map(k=>{let list=a.filter(x=>status(p,x)===k);return '<div><b>'+k+' · '+list.length+'</b>'+list.map(card).join('')+'</div>'}).join('')}
function planning(){
let a=rows(p,s),cap=s?PM.capacity(p,s):0,h=sum(a,'remaining')
return '<h1>Plan the work</h1><p>'+p.issues.length+' issues · '+sum(p.issues,'h')+' planned hours · '+p.sprints.length+' sprints</p>'+stats()+(s&&!s.closed?'<section><h2>'+e(s.goal)+'</h2><p>'+a.filter(x=>status(p,x)==='Blocked').length+' blocked · '+a.filter(x=>!x.test||!x.owner).length+' missing criteria or owner</p>'+(h>cap?'<p class="warn">Move lower-priority items to the backlog or arrange '+(h-cap).toFixed(1)+' more team hours.</p>':'')+btn('Goal & leave','sprintSettings()')+' '+(!s.commit?btn('Commit sprint','commitSprint()','primary'):tag('Original commitment · '+sum(s.commit,'h')+'h'))+'</section>':'')+
p.sprints.map(t=>{let l=t.closed?t.final:rows(p,t);return '<details '+(t===s?'open':'')+'><summary>S'+t.n+' · '+e(t.goal)+' · '+sum(l,'remaining')+'h left</summary><p>'+t.start+' – '+t.end+' · '+(t.closed?'Closed':t.commit?'Committed':'Draft')+'</p>'+btn('Open board','jump('+t.n+')')+l.slice().sort((a,b)=>a.priority-b.priority).map(x=>card(lookup(p,x.id))).join('')+'</details>'}).join('')+'<section><h2>Unscheduled</h2>'+rows(p,null).map(card).join('')+'</section>'}
function blockers(){return '<h1>Remove blockers</h1>'+ (p.issues.filter(x=>status(p,x)==='Blocked').map(x=>{let n=PM.nights(p,x.since,date()),impact=p.issues.filter(y=>y.deps.includes(x.id))
return '<section>'+card(x)+'<p>'+e(x.block||'Waiting on prerequisites')+' '+e(PM.waits(p,x).join(', '))+'</p><p>'+e(x.next)+' '+e(x.follow)+'</p><small>Directly affects '+e(impact.map(t=>t.id).join(', ')||'no other issues')+'</small>'+(x.since?'<p class="warn">'+n+' working days · '+(n>=2?'Choose a substitute task or ask the owner for a new unblock plan.':n?'Follow up with '+e(x.owner):'Track next action')+'</p>':'')+'</section>'}).join('')||'<section>No active blockers.</section>')}
function review(){if(!s)return 'Add a sprint first.'
let a=s.closed?s.final:rows(p,s),before=s.commit||[],additions=a.filter(x=>!before.some(y=>y.id===x.id)),removed=before.filter(x=>!a.some(y=>y.id===x.id))
let elapsed=PM.days(s.start,s.end)+1
let carry=(s.final||[]).filter(x=>x.state!=='Accepted').map(x=>x.id)
let blockedDays=p.events.filter(t=>t.details?.before?.s===s.n&&t.details.before.state==='Blocked'&&t.details.after?.state!=='Blocked').reduce((n,t)=>n+PM.nights(p,t.details.before.since,t.date),0)
let events=new Map();for(let ev of p.events)for(let r of ev.totals)if(r.n===s.n)events.set(ev.date,r.h)
let history=p.sprints.filter(t=>t.closed&&t.n<s.n&&PM.days(t.start,t.end)===PM.days(s.start,s.end)),avg=history.reduce((n,t)=>n+sum(t.final.filter(x=>x.state==='Accepted'),'h'),0)/history.length
return '<h1>Sprint review</h1>'+stats()+'<section><h2>'+e(s.goal)+'</h2><p>'+blockedDays+' resolved blocker workdays · '+(s.closed?'Moved out at close '+e(carry.join(', ')||'none'):elapsed+' calendar days')+'</p>'+(s.commit?'<p>Committed '+sum(before,'h')+'h · Added '+e(additions.map(x=>x.id).join(', ')||'none')+' · Removed '+e(removed.map(x=>x.id).join(', ')||'none')+'</p>':btn('Plan & commit','go(2)'))+(s.closed?'<p>'+e(s.retro.helped)+' · '+e(s.retro.slowed)+'</p><b>'+e(s.retro.action+' · '+s.retro.owner+' · '+s.retro.due)+'</b>':s.commit?btn('Retrospective & close','closeSprint()','primary'):'')+'</section><div class="grid"><section><h2>Remaining hours</h2>'+([...events].map(([d,h])=>'<div class="chart">'+e(d)+bar(h,Math.max(...events.values(),1))+'<b>'+h+'h</b></div>').join('')||'No recorded snapshots yet.')+'<p class="muted">Only dates with recorded updates appear.</p><p>'+(avg>0?'Based on '+history.length+' same-length completed sprint(s), about '+Math.ceil(sum(p.issues,'remaining')/avg)+' sprints of work remain.':'Forecast pending completed comparable sprints.')+'</p></section><section><h2>Awaiting a decision</h2>'+(p.issues.filter(x=>x.state==='Review').map(card).join('')||'No pending reviews.')+'</section></div>'}
function historyPage(){return '<h1>Project history</h1><section>'+btn('Markdown handoff','handoff()')+' '+btn('CSV register','register()')+p.events.slice().reverse().map(x=>'<div class="line"><small>'+e(x.date)+' · '+e(x.kind)+'</small><div>'+e(x.text)+'</div></div>').join('')+'</section>'}
function settingsPage(){return '<section><h2>'+e(p.name)+'</h2><p>'+e(p.goal)+'</p><p>Team '+p.team+' h/week · Personal review '+p.review+' h/week · Assistant '+e(p.assistant||'Unassigned')+'</p>'+btn('Edit project','settings(false)')+' '+btn('New project','settings(true)')+' '+btn('Backup & restore','files()')+'</section>'}
function manage(){modal('Your projects',db.projects.map(t=>btn(t.name,"activate('"+t.id+"')",'task')).join('')+btn('+ New project','settings(true)','primary'))}
function settings(create){
let x=create?PM.project(''):p
modal(create?'Start a project':'Project settings',field('name','Project name',x.name,'text','required')+field('goal','Product goal',x.goal)+pair(num('team','Team delivery hours / week',x.team),num('review','Personal review hours / week',x.review))+field('assistant','Assistant or collaborator',x.assistant)+pair(field('work','Working days · Sun 0 through Sat 6',x.work),select('reviewDay','Review day',x.reviewDay,['Sun','Mon','Tue','Wed','Thu','Fri','Sat'].map((d,i)=>[i,d]))),'Save project',async f=>{
let q=structuredClone(x);Object.assign(q,f,{reviewDay:+f.reviewDay,team:+f.team,review:+f.review});validate(q)
record(q,'Project',create?'Project created':'Project settings changed · '+q.team+' team hours/week · '+q.assistant)
let v=structuredClone(db);if(create)v.projects.push(q);else v.projects[v.projects.findIndex(y=>y.id===q.id)]=q
v.active=q.id;resetView();await persist(v)})}
function newSprint(){let last=p.sprints.at(-1),start=last?add(last.end,1):now()
modal('Plan a sprint',field('goal','What outcome will you demonstrate?','','text','required')+pair(field('start','First day',start,'date','required'),field('end','Last day',add(start,13),'date','required')),'Add sprint',f=>change(q=>{let n=(last?.n||0)+1;q.sprints.push(PM.sprint(n,f.start,f.end,f.goal));validate(q);record(q,'Plan','Sprint '+n+' · '+f.goal);choice=n;tab=2}))}
function sprintSettings(){modal('Sprint '+s.n,field('goal','Sprint goal',s.goal,'text','required')+num('leave','Unavailable team hours this sprint',s.leave)+field('reason','Reason for change','','text','required'),'Save',f=>change(q=>{let x=q.sprints.find(t=>t.n===s.n);record(q,'Plan','S'+s.n+' · '+s.goal+' → '+f.goal+' · '+f.reason,{oldLeave:x.leave,newLeave:+f.leave});x.leave=+f.leave;x.goal=f.goal}))}
function commitSprint(){modal('Commit sprint '+s.n,'<p>'+e(s.goal)+'</p><p>This freezes the original issue list and estimates. Later changes require reasons.</p>'+rows(p,s).map(x=>'<div class="line">'+e(x.id+' · '+x.title+' · '+x.h+'h · '+status(p,x))+'</div>').join(''), 'Confirm commitment',()=>change(q=>PM.commit(q,q.sprints.find(t=>t.n===s.n))))}
function checkin(){modal('Daily check-in',field('last','What changed since yesterday?','','area')+field('next','What will you finish next?','','text','required')+field('block','What is in the way? Mark affected issues Blocked.'),'Record check-in',f=>change(q=>record(q,'Check-in',[f.last,f.next,f.block].filter(Boolean).join(' · '),f)))}
function edit(id){
let n=p.issues.length+1;while(lookup(p,'T-'+n))n++
let x=id?lookup(p,id):PM.issue('T-'+n,s&&!s.closed?s.n:0,'',1)
if(x.s&&p.sprints.find(t=>t.n===x.s)?.closed)return modal(x.id+' · Closed sprint','<p>'+e(x.title)+'</p><p>'+e(x.proof)+' · '+e(x.result)+' · '+e(x.reviewer)+'</p>')
let options=[[0,'Backlog'],...p.sprints.filter(t=>!t.closed).map(t=>[t.n,'S'+t.n+' · '+t.goal])]
let next=x.state==='Accepted'?['Ready']:states.filter(k=>k!=='Accepted'||x.state==='Review')
modal(id?x.id+' · Issue':'New issue',pair(field('id','Issue ID',x.id,'text',id?'readonly':'required'),select('s','Sprint',x.s,options))+field('title','Outcome',x.title,'text','required')+pair(field('epic','Epic or label',x.epic),field('owner','Owner',x.owner))+pair(select('priority','Priority',x.priority,[[1,'High'],[2,'Normal'],[3,'Low']]),select('state',x.state==='Accepted'?'Reopen for work':'Status',x.state,next))+field('deps','Prerequisite IDs · comma separated',x.deps.join(', '))+
'<div class="pair">'+num('h','Estimate (hours)',x.h)+num('actual','Logged hours',x.actual)+num('remaining','Remaining hours',x.remaining||x.h)+'<small>Original estimate '+x.baseline.h+'h · Sprint '+(x.baseline.s||'backlog')+'</small></div>'+field('test','Acceptance criteria',x.test,'area')+
'<details '+(x.state==='Blocked'?'open':'')+'><summary>Blocker & follow-up</summary>'+field('block','Reason',x.block)+pair(field('next','Next action',x.next),field('follow','Follow-up date',x.follow,'date'))+'</details>'+
'<details '+(['Review','Accepted'].includes(x.state)?'open':'')+'><summary>Review evidence</summary>'+field('proof','Evidence file or reference',x.proof)+field('result','Observed result',x.result,'area')+field('missing','Outstanding checks · enter None if complete',x.missing)+pair(field('reviewer','Reviewer',x.reviewer),select('verdict','Test result',x.verdict,['Not run','Pass','Fail','Recheck']))+'</details>'+field('reason','Reason for scope change or decision')+
(id&&['Ready','Doing'].includes(status(p,x))?btn('Schedule saved issue',"schedule('"+x.id+"')"):'')+'<p><small>Submit for review before accepting. Reopening flags affected work.</small></p>',x.state==='Accepted'?'Reopen issue':'Save issue',f=>change(q=>{
let y={...x,...f,s:+f.s,h:+f.h,priority:+f.priority,remaining:+f.remaining,actual:+f.actual,deps:[...new Set(f.deps.split(',').map(t=>t.trim()).filter(Boolean))]}
if(!id){check(!lookup(q,y.id),'Issue ID already exists');y.baseline={h:y.h,s:y.s}}
if(y.state==='Accepted')check(f.reason.trim(),'Record the approval decision.')
PM.update(q,y,f.reason)}))}
function closeSprint(){
let choices=[[0,'Backlog'],...p.sprints.filter(t=>t.n>s.n&&!t.closed).map(t=>[t.n,'Sprint '+t.n])]
let rest=rows(p,s).filter(t=>t.state!=='Accepted')
modal('Review & close sprint', '<p>Cancel to review unfinished issues first. Closing preserves a snapshot and moves each unfinished issue as selected.</p>'+rest.map(x=>select('move_'+x.id,x.id+' · '+x.title,choices[1]?.[0]||0,choices)).join('')+field('helped','What helped?','','text','required')+field('slowed','What slowed progress?','','text','required')+field('action','One improvement for next sprint','','text','required')+pair(field('owner','Action owner','','text','required'),field('due','Due date',add(s.end,7),'date','required')),'Close & carry over',f=>change(q=>{
let t=q.sprints.find(t=>t.n===s.n);PM.close(q,t,f,new Map(rest.map(x=>[x.id,+f['move_'+x.id]]))) }))}
function finishRetro(n){if(preview)return toast("Exit preview first");change(q=>{let t=q.sprints.find(v=>v.n===n);t.retro.done=now();record(q,'Improvement',t.retro.action+' completed')}).catch(err=>alert(err.message))}
function schedule(id){
let x=lookup(p,id)
modal('Schedule '+id,field('day','Day',now(),'date','required')+pair(field('time','Start','21:00','time','required'),num('mins','Duration in minutes',Math.min(50,Math.ceil(x.remaining*60))))+'<p>Use the saved issue title. Completion of this block never approves the issue.</p>',local?'Download calendar event':'Add to calendar',async f=>{
let [h,m]=f.time.split(':').map(Number),start=h*60+m,end=start+(+f.mins)
check(Number.isInteger(end)&&end>start&&end<1440,'Choose a positive whole number of minutes ending before midnight.')
let title=p.name+' · '+id+' · '+x.title
if(local){let time=n=>f.day.replaceAll('-','')+'T'+String(Math.floor(n/60)).padStart(2,'0')+String(n%60).padStart(2,'0')+'00'
download('Focus.ics',['BEGIN:VCALENDAR','VERSION:2.0','PRODID:-//Focus Planner//EN','BEGIN:VEVENT','UID:'+PM.uid(),'DTSTAMP:'+new Date().toISOString().replace(/[-:]/g,'').slice(0,15)+'Z','DTSTART:'+time(start),'DTEND:'+time(end),'SUMMARY:'+title.replace(/[\r\n,;\\]/g,' '),'END:VEVENT','END:VCALENDAR',''].join('\r\n'));dlg.close();return}
let a=await api('/api/state?date='+f.day)
check(!a.tasks.some(t=>t.start!=null&&t.start<end&&(t.end??t.start+1)>start),'Another task overlaps this time.')
let r=await api('/api/task',{action:'add',date:f.day,start,end,title,kind:'work',checkOverlap:true})
try{await change(q=>record(q,'Calendar',title+' · '+f.day+' '+f.time,{taskId:r.id,start,end}),'Added to personal calendar')}catch(err){throw Error('Calendar block was saved. The project log could not update. Reload before continuing.')}})}
function imports(){
modal('Import a backlog','<p>CSV columns map by name. Required fields are ID, Sprint, Start, End, Goal, Hours and Outcome. Use YYYY-MM-DD dates.</p>'+field('csv','Choose CSV','','file','accept=".csv" required')+select('target','Destination','new',[['new','New project'],...(p?[['current','Merge into '+p.name]]:[])])+field('name','New project name','My project')+'<p>Nothing changes until you confirm the preview.</p>','Preview import',async f=>{
let {q,count,skip,head}=PM.merge(f.target==='new'?PM.project(f.name):p,await f.csv.text())
let map={'Outcome':'Issue title','Track':'Epic','Proposed owner':'Owner','Prerequisites':'Dependencies','Acceptance':'Acceptance criteria','ID':'Issue ID','Start':'Sprint start','End':'Sprint end','Hours':'Estimate','Goal':'Sprint goal','Sprint':'Sprint number'}
modal('Preview · '+q.name,'<p>'+count+' new · '+skip+' unchanged · '+q.sprints.length+' sprints · '+sum(q.issues,'h')+'h total</p>'+head.map(k=>'<div class="line">'+e(k)+' → '+e(Object.hasOwn(map,k)?map[k]:'Ignored')+'</div>').join('')+'<p>'+q.issues.slice(0,3).map(t=>e(t.id+' · '+t.title)).join('<br>')+'</p>',count?'Apply import':'',async()=>{
let v=structuredClone(db);if(f.target==='new')v.projects.push(q);else v.projects[v.projects.findIndex(x=>x.id===q.id)]=q
v.active=q.id;resetView();await persist(v)})})}
function download(name,data){let a=document.createElement('a');a.href=URL.createObjectURL(new Blob([data],{type:'application/octet-stream'}));a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000)}
function files(){modal('Backups & exports',btn('Back up all projects','backup()','primary')+'<p>Includes project records and history. Personal planner data stays separate.</p>'+(p?btn('Markdown handoff','handoff()')+' '+btn('CSV register','register()'):'')+'<hr>'+field('json','Restore a version 1 projects backup','','file','accept=".json" required')+'<p>Restore replaces all projects. A backup of your current records will download first.</p>','Review restore',async f=>{
let v=verify(JSON.parse(await f.json.text()))
modal('Confirm restore','<p>Replace '+db.projects.length+' projects with '+v.projects.length+'?</p>'+v.projects.map(x=>'<p>'+e(x.name)+' · '+x.issues.length+' issues</p>').join(''),'Back up & restore',async()=>{backup();resetView();await persist(v)})})}
function backup(){download('FocusPlanner-'+now()+'.json',JSON.stringify(db,null,2))}
function register(){
let keys=['id','title','s','owner','epic','priority','h','actual','remaining','deps','test','proof','result','reviewer','missing','block','next','follow']
let csv=[['Status','Original sprint','Original hours',...keys],...p.issues.map(x=>[status(p,x),x.baseline.s,x.baseline.h,...keys.map(k=>x[k])])]
download('Register.csv','\uFEFF'+csv.map(row=>row.map(v=>'"'+String(v??'').replace(/^(?=\s*[=+@-])/,"'").replaceAll('"','""')+'"').join(',')).join('\r\n'))}
function handoff(){download('Handoff.md',['# '+p.name,now(),p.goal,'Assistant '+p.assistant,'Review goal '+(s?.goal||'Pending'),'Next ready issue '+(PM.picks(p,s)[0]?.id||'Review blockers'),'## Commitments',...p.sprints.map(t=>'S'+t.n+' '+t.start+' to '+t.end+' · '+t.goal+' · '+(t.closed?'Closed':t.commit?'Committed':'Draft')),'## Issues',...p.issues.map(x=>[x.id,x.title,status(p,x),x.owner,'S'+x.s,x.remaining+'h remaining','Waiting on '+PM.waits(p,x),x.block,x.next,x.follow,x.test,x.proof,x.result,x.missing,x.reviewer].filter(Boolean).join(' · ')),'## Recent decisions',...p.events.slice(-12).map(t=>t.date+' '+t.text)].join('\n\n'))}
let stamp=now()+new Date().getTimezoneOffset()
function tick(){let v=now()+new Date().getTimezoneOffset();if(v!==stamp&&!dlg.open){stamp=v;draw()}}
document.addEventListener('visibilitychange',tick);window.addEventListener('focus',tick);setInterval(tick,30000)
init()
