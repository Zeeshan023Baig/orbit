import {get,put} from '@vercel/blob';
import {createCipheriv,createDecipheriv,createHash,randomBytes,timingSafeEqual} from 'node:crypto';

const env=process.env;
const scope='https://www.googleapis.com/auth/calendar.events.owned.readonly';
const redirect_uri='https://orbit-pocket-zb1323.vercel.app/api/calendar';
const path='orbit/calendar-v1.enc';
const hash=s=>createHash('sha256').update(s).digest();
const client_id=env.ORBIT_GOOGLE_ID;
const secret=()=>Buffer.from(env.ORBIT_CAL_KEY,'hex');

function seal(kind,value){
  const iv=randomBytes(12),c=createCipheriv('aes-256-gcm',secret(),iv);
  c.setAAD(Buffer.from(kind));
  return Buffer.concat([iv,c.update(JSON.stringify(value)),c.final(),c.getAuthTag()]).toString('base64url');
}
function open(kind,value){
  const bytes=Buffer.from(value,'base64url');
  const c=createDecipheriv('aes-256-gcm',secret(),bytes.subarray(0,12));
  c.setAAD(Buffer.from(kind));
  c.setAuthTag(bytes.subarray(-16));
  return JSON.parse(Buffer.concat([c.update(bytes.subarray(12,-16)),c.final()]).toString());
}
async function exchange(params){
  const r=await fetch('https://oauth2.googleapis.com/token',{method:'POST',signal:AbortSignal.timeout(8000),
    body:new URLSearchParams({client_id,client_secret:env.ORBIT_GOOGLE_SECRET,...params})});
  const token=await r.json();
  if(token.error==='invalid_grant')return null;
  const scopes=(token.scope||'').split(' ');
  if(!r.ok||!token.access_token||!scopes.includes(scope)||
    scopes.some(s=>![scope,'openid','email','https://www.googleapis.com/auth/userinfo.email'].includes(s)))throw Error();
  return token;
}
const google=(url,token)=>fetch(url,{headers:{Authorization:'Bearer '+token},signal:AbortSignal.timeout(8000)});
async function callback(req,res){
  const {state,code}=req.query;
  if(!code||!state)return res.redirect(303,'/?calendar=cancelled');
  const {expires,verifier}=open('state',state);
  if(expires<Date.now())return res.redirect(303,'/?calendar=expired');
  const t=await exchange({code,redirect_uri,grant_type:'authorization_code',code_verifier:verifier}).catch(()=>null);
  if(!t?.refresh_token)return res.redirect(303,'/?calendar=grant');
  const user=await (await google('https://www.googleapis.com/oauth2/v3/userinfo',t.access_token)).json();
  if(!user.email_verified||user.email!==env.ORBIT_GOOGLE_EMAIL)return res.redirect(303,'/?calendar=account');
  await put(path,seal('refresh',t.refresh_token),{access:'private',allowOverwrite:true,addRandomSuffix:false});
  return res.redirect(303,'/?calendar=connected');
}
async function events(token,res){
  const synced=new Date().toISOString(),until=new Date(Date.now()+10*86400000).toISOString();
  const query=new URLSearchParams({timeMin:synced,timeMax:until,singleEvents:'true',orderBy:'startTime',
    maxResults:'250',fields:'nextPageToken,items(summary,start,end,status,attendees(self,responseStatus))'});
  const items=[];
  for(let i=0;i<10;i++){
    const r=await google('https://www.googleapis.com/calendar/v3/calendars/primary/events?'+query,token);
    if(!r.ok)throw Error();
    const page=await r.json();
    for(const e of page.items||[]){
      if(e.status==='cancelled'||e.attendees?.some(a=>a.self&&a.responseStatus==='declined'))continue;
      items.push({start:e.start.dateTime||e.start.date,end:e.end.dateTime||e.end.date,name:e.summary||'Busy'});
    }
    if(!page.nextPageToken)return res.json({events:items,calendarOK:true,synced,until});
    query.set('pageToken',page.nextPageToken);
  }
  throw Error();
}
export default async function handler(req,res){
  res.setHeader('Cache-Control','private, no-store');
  try{
    if(req.method==='GET')return await callback(req,res);
    if(req.method!=='POST')return res.status(405).end();
    const read=/^Bearer ([a-f0-9]{64})$/.exec(req.headers.authorization||'');
    if(!read||!timingSafeEqual(hash(read[1]),Buffer.from(env.ORBIT_READ_HASH,'hex')))return res.status(401).end();
    if(!env.ORBIT_GOOGLE_SECRET)return res.status(503).end();
    if(req.body?.action==='connect'){
      const verifier=randomBytes(32).toString('base64url');
      const state=seal('state',{verifier,expires:Date.now()+600000});
      const query=new URLSearchParams({client_id,redirect_uri,state,scope:'openid email '+scope,
        login_hint:env.ORBIT_GOOGLE_EMAIL,access_type:'offline',prompt:'consent',response_type:'code',
        code_challenge:hash(verifier).toString('base64url'),code_challenge_method:'S256'});
      return res.json({url:'https://accounts.google.com/o/oauth2/v2/auth?'+query});
    }
    if(req.body?.action!=='events')return res.status(400).end();
    let session;
    try{session=open('access',req.cookies?.['__Host-orbitCal'])}catch{}
    if(!session||session.until<=Date.now()){
      const f=await get(path,{access:'private',useCache:false});
      if(!f)return res.status(409).json({reason:'not_connected'});
      const refresh_token=open('refresh',await new Response(f.stream).text());
      const t=await exchange({refresh_token,grant_type:'refresh_token'});
      if(!t)return res.status(409).json({reason:'renewal_failed'});
      session={token:t.access_token,until:Date.now()+(t.expires_in-90)*1000};
      res.setHeader('Set-Cookie','__Host-orbitCal='+seal('access',session)+'; Path=/; HttpOnly; Secure; SameSite=Strict; Max-Age=3500');
    }
    return await events(session.token,res);
  }catch{
    if(req.method==='GET')return res.redirect(303,'/?calendar=failed');
    res.setHeader('Set-Cookie','__Host-orbitCal=; Path=/; HttpOnly; Secure; SameSite=Strict; Max-Age=0');
    return res.status(503).end();
  }
}
