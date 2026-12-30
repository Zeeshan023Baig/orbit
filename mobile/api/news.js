import {XMLParser} from 'fast-xml-parser';
const feeds={
  Football:'"Premier League" OR "Champions League" OR "La Liga" OR "FIFA" -NFL',
  Gold:'"gold price" OR "gold prices" OR "gold futures" OR "bullion prices" OR "spot gold"',
  Geopolitics:'geopolitics OR "foreign policy" OR "peace talks" OR "ceasefire" OR sanctions',
  Cyber:'"cyber attack" OR cyberattack OR ransomware OR "data breach" OR "cyber attacks"'
};
const parser=new XMLParser({ignoreAttributes:true,parseTagValue:false});
async function stories(topic){
  const params=new URLSearchParams({q:feeds[topic]+' when:2d',hl:'en-IN',gl:'IN',ceid:'IN:en'});
  const r=await fetch('https://news.google.com/rss/search?'+params,{signal:AbortSignal.timeout(7000)});
  if(!r.ok)throw Error();
  const xml=await r.text();
  if(xml.length>2000000||/<!DOCTYPE/i.test(xml))throw Error();
  return [parser.parse(xml).rss.channel.item].flat().filter(x=>x?.title&&
    /^https:\/\/news\.google\.com\//.test(x.link)&&Date.parse(x.pubDate)>Date.now()-172800000)
    .sort((a,b)=>Date.parse(b.pubDate)-Date.parse(a.pubDate)).slice(0,3)
    .map(x=>[x.title.split(' - '+x.source)[0].replaceAll('&amp;','&'),topic+' · '+x.source,x.link,x.pubDate]);
}
export default async function handler(req,res){
  if(req.method!=='GET')return res.status(405).end();
  const results=await Promise.all(Object.keys(feeds).map(x=>stories(x).catch(()=>[])));
  const news=[0,1,2].flatMap(i=>results.map(group=>group[i]).filter(Boolean));
  res.setHeader('Cache-Control','public, max-age=300, s-maxage=900, stale-while-revalidate=3600');
  return res.status(news.length?200:503).json({news});
}
