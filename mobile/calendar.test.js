import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash,createCipheriv,randomBytes} from 'node:crypto';
const read=randomBytes(32).toString('hex');
const key=randomBytes(32);
process.env.ORBIT_CAL_KEY=key.toString('hex');
process.env.ORBIT_READ_HASH=createHash('sha256').update(read).digest('hex');
process.env.ORBIT_GOOGLE_ID='test';
process.env.ORBIT_GOOGLE_SECRET='test';
const {default:handler}=await import('./api/calendar.js');
async function invoke(request){
  const res={setHeader(){},end(){},status(code){this.code=code;return this},
    json(data){this.data=data},redirect(code,url){this.url=url}};
  await handler({method:'POST',headers:{authorization:'Bearer '+read},...request},res);
  return res;
}
test('requires pairing and rejects tampered state',async()=>{
  assert.equal((await invoke({headers:{}})).code,401);
  const {data}=await invoke({body:{action:'connect'}});
  const q=new URL(data.url).searchParams;
  assert.equal(q.get('code_challenge_method'),'S256');
  assert.equal(q.get('scope'),'openid email https://www.googleapis.com/auth/calendar.events.owned.readonly');
  assert.equal((await invoke({method:'GET',query:{code:'test',state:'xx'+q.get('state')}})).url,'/?calendar=failed');
});
test('refreshes without Windows, follows pages and skips declined and cancelled events',async t=>{
  const iv=randomBytes(12),cipher=createCipheriv('aes-256-gcm',key,iv);
  cipher.setAAD(Buffer.from('access'));
  const bytes=cipher.update(JSON.stringify({token:'demo',until:Date.now()+60000}));
  const cookie=Buffer.concat([iv,bytes,cipher.final(),cipher.getAuthTag()]).toString('base64url');
  const req={body:{action:'events'},cookies:{'__Host-orbitCal':cookie}};
  let added=false;
  t.mock.method(globalThis,'fetch',async url=>{
    assert.equal(new URL(url).pathname,'/calendar/v3/calendars/primary/events');
    return Response.json(url.includes('pageToken=two')?
      {items:added?[{summary:'Call',start:{date:'2027-01-01'},end:{date:'2027-01-02'}}]:[]}:
      {nextPageToken:'two',items:[{status:'cancelled'},{attendees:[{self:true,responseStatus:'declined'}]}]});
  });
  assert.deepEqual((await invoke(req)).data.events,[]);
  added=true;
  assert.equal((await invoke(req)).data.events[0].name,'Call');
});
