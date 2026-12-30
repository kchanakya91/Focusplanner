const fs=require('fs'),vm=require('vm'),assert=require('node:assert/strict'),PM=require('../ui/scrum.js')
const els={},store={},document={addEventListener(){},getElementById(id){return els[id]??={close(){},showModal(){},scrollIntoView(){}}}}
const env={PM,document,location:{protocol:'file:'},window:{addEventListener(){},scrollTo(){}},localStorage:{getItem:k=>store[k]||null,setItem(k,v){store[k]=v}},setTimeout(){},setInterval(){},clearTimeout(){},console,structuredClone,FormData:class{constructor(t){return Object.entries(t)}},assert}
let src=fs.readFileSync('ui/projects.js','utf8')
vm.runInNewContext(src+`
;(async()=>{
assert($('page').innerHTML.includes('Create a project'))
const submit=async f=>{await $('form').onsubmit({target:f,preventDefault(){}});assert.equal($('error').textContent,'')}
settings(true);await submit({name:'First',team:'7',review:'7',assistant:'',goal:'Plan',work:'12345',reviewDay:'0'})
newSprint();await submit({start:'2027-01-25',end:'2027-02-07',goal:'Brief'})
edit();await submit({id:'T-1',s:'1',title:'Design',owner:'Me',priority:'1',state:'Ready',h:'2',remaining:'2',actual:'0',deps:'',reason:'',test:'Test',epic:'Study'})
assert.equal(p.issues.length,1);commitSprint();await submit({})
checkin();await submit({last:'Tested',next:'Check',block:''})
for(let j=0;j<=6;j++){go(j);assert($('page').innerHTML.length>100)}
go(0);assert($('page').innerHTML.includes('Design'))
for(let fn of [imports,files,manage,()=>edit('T-1'),()=>schedule('T-1'),closeSprint,sprintSettings])fn()
let old=p.id;settings(true);await submit({name:'Second',team:'30',review:'7',goal:'B',assistant:'',work:'12345',reviewDay:'0'})
assert.equal(p.issues.length,0);await activate(old);assert.equal(p.issues.length,1)
let r=verify(JSON.parse(localStorage.getItem(key)));assert.equal(r.projects.length,2);console.log('Project views and form handlers passed')
})()`,env)
