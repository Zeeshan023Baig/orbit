import {get,put,del} from '@vercel/blob';
import {createHash,timingSafeEqual} from 'node:crypto';

const path='orbit/v1.enc';
export default async function handler(req,res){
  res.setHeader('Cache-Control','private, no-store');
  const method=req.method;
  if(!['GET','PUT','DELETE'].includes(method))return res.status(405).end();
  const hash=method==='GET'?process.env.ORBIT_READ_HASH:process.env.ORBIT_WRITE_HASH;
  const match=/^Bearer ([a-f0-9]{64})$/.exec(req.headers.authorization||'');
  if(!match||!/^[a-f0-9]{64}$/.test(hash||'')||
     !timingSafeEqual(createHash('sha256').update(match[1]).digest(),Buffer.from(hash,'hex')))
    return res.status(401).end();
  try{
    if(method==='PUT'){
      const {box}=req.body||{};
      if(typeof box!=='string'||box.length>500000||!/^[A-Za-z0-9+/]{38,}={0,2}$/.test(box))return res.status(400).end();
      await put(path,box,{access:'private',addRandomSuffix:false,allowOverwrite:true,contentType:'text/plain'});
      return res.status(204).end();
    }
    if(method==='DELETE'){
      await del(path);
      return res.status(204).end();
    }
    const file=await get(path,{access:'private',useCache:false});
    if(!file)return res.status(404).end();
    return res.status(200).json({box:await new Response(file.stream).text()});
  }catch{return res.status(503).end()}
}
