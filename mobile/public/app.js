const $=s=>document.querySelector(s);
let day='today', data, busy=false, key=location.hash.slice(1);
if(!key){try{key=localStorage.getItem('orbit-pocket')||''}catch{}}
for(let i=0;i<28;i++){
 const e=document.createElementNS('http://www.w3.org/2000/svg','ellipse');
 e.setAttribute('rx',73);e.setAttribute('ry',32+9*Math.sin(i*.3));e.setAttribute('transform','rotate('+i*6.43+')');e.setAttribute('opacity','.74');$('svg').append(e);
}
function item(tag,parent,value,cls=''){let el=document.createElement(tag);el.textContent=value;el.className=cls;parent.append(el);return el}

const fmt=(date,options)=>new Date(date).toLocaleString('en-GB',options);
const short={day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'};
function plan(){
  document.querySelectorAll('[data-day]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.day===day));
  if(!data)return;
  const now=new Date(), start=new Date(now);
  start.setHours(0,0,0,0);
  if(day==='tomorrow')start.setDate(start.getDate()+1);
  if(day==='weekend'&&start.getDay()!==0)start.setDate(start.getDate()+6-start.getDay());
  const end=new Date(start);
  end.setDate(end.getDate()+((day==='weekend'&&start.getDay()===6)?2:1));
  const when=v=>new Date(v.length===10?v+'T00:00:00':v);
  const items=data.events.filter(e=>when(e.end)>Math.max(now,start)&&when(e.start)<end);
  const box=$('#agenda');box.replaceChildren();
  if(!data.calendarOK){box.textContent='Calendar was unavailable at last sync.';return}
  if(end>new Date(data.until)){box.textContent='Open Orbit on Windows to sync these dates.';return}
  for(const event of items){
    const at=when(event.start);
    const date=day==='weekend'?fmt(Math.max(at,start),{weekday:'short'})+' · ':'';
    const label=event.start.length===10?'All day':at<now?'In progress':fmt(at,{hour:'2-digit',minute:'2-digit'});
    item('small',box,date+label,'accent');item('div',box,event.name);
  }
  if(!items.length)box.textContent='No remaining events in the last sync.';
}
document.querySelectorAll('[data-day]').forEach(b=>b.onclick=()=>{day=b.dataset.day;plan()});
function render(){
  $('#calendar').hidden=$('#todo').hidden=$('#devices').hidden=!data;
  $('#pair').hidden=!!data;
  $('#date').textContent=fmt(Date.now(),{weekday:'long',day:'numeric',month:'long'});
  if(!data){$('#sync').textContent='Connect to see your agenda';return}
  document.body.dataset.theme=data.theme;
  $('#sync').textContent='Synced '+fmt(data.synced,short);
  plan();
  const tasks=$('#tasks');tasks.replaceChildren();
  $('#count').textContent=data.tasks.filter(t=>t.done).length+' / '+data.tasks.length+' complete';
  for(const t of data.tasks){
    let row=item('div',tasks,'','row');item('span',row,t.done?'✓':'○','accent');
    item('span',row,(t.alarm?t.alarm.slice(-5)+'  ':'')+t.name,t.done?'done':'');
  }
  if(!data.tasks.length)item('div',tasks,'Your list is clear.','row');
}
async function news(){
  try{
    const r=await fetch('/api/news',{signal:AbortSignal.timeout(15000)});
    if(!r.ok)throw Error();
    const {news}=await r.json();
    $('#news').replaceChildren();
    for(const [title,source,url,stamp] of news){
      if(!url.startsWith('https://news.google.com/'))continue;
      const a=item('a',$('#news'),'');a.href=url;a.target='_blank';a.rel='noreferrer noopener';
      item('small',a,source+' · '+fmt(stamp,short));item('span',a,title);
    }
    $('#feedtime').textContent='Live feed';
  }catch{$('#feedtime').textContent='Unavailable'}
}
async function openBox(pair,box){
  const secret=Uint8Array.from(pair.slice(64).match(/../g),x=>parseInt(x,16));
  const aes=await crypto.subtle.importKey('raw',secret,'AES-GCM',false,['decrypt']);
  const bytes=Uint8Array.from(atob(box),x=>x.charCodeAt(0));
  const decoded=await crypto.subtle.decrypt({name:'AES-GCM',iv:bytes.slice(0,12)},aes,bytes.slice(12));
  return JSON.parse(new TextDecoder().decode(decoded));
}
async function load(){
  if(busy||document.hidden)return;
  busy=true;$('#refresh').disabled=true;
  const updating=news();
  try{
    $('#message').textContent='';
    if(!key){render();return}
    if(!/^[a-f0-9]{128}$/.test(key))throw Error();
    const r=await fetch('/api/snapshot',{headers:{Authorization:'Bearer '+key.slice(0,64)},cache:'no-store',signal:AbortSignal.timeout(15000)});
    if(!r.ok)throw Error();
    data=await openBox(key,(await r.json()).box);
    try{localStorage.setItem('orbit-pocket',key)}catch{}
  }catch{
    data=null;
    $('#message').textContent='Could not unlock the latest sync. Retry or use your private pairing link.';
  }finally{
    render();await updating;busy=false;$('#refresh').disabled=false;
  }
}
$('#devices').onclick=()=>{
  if(!confirm('Remove access on this device?'))return;
  localStorage.removeItem('orbit-pocket');location.replace('/');
};
$('#connect').onclick=()=>{
  const input=$('#pair input'), value=input.value.trim().split('#').pop();
  if(!/^[a-f0-9]{128}$/.test(value)){$('#message').textContent='Paste the complete private link.';return}
  input.value='';key=value;history.replaceState(null,'','/#'+key);load();
};
$('#refresh').onclick=load;
let seen=Date.now();
document.addEventListener('visibilitychange',()=>{if(!document.hidden&&Date.now()-seen>60000){seen=Date.now();load()}});
setInterval(load,600000);load();
