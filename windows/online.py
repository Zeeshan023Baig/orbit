"""Explicit online requests only. Retrieved text never enters the command parser."""
import html
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
from urllib.parse import quote, urlparse
from xml.etree import ElementTree as ET

import requests

HEADERS = {'User-Agent':'OrbitDesktop/1.0 (https://github.com/Zeeshan023Baig/orbit)'}
GOOGLE = 'https://news.google.com/rss'
BBC = 'https://feeds.bbci.co.uk/news/world/rss.xml'


def intent(text):
    t = ' '.join(text.lower().strip(' ?.!').split())
    if re.search(r'\b(passwords?|passcodes?|api keys?|access tokens?|verification codes?)\b',t):
        return None
    if re.search(r"\b(don't|dont|do not|never|cancel)\b", t):
        return None
    t = re.sub(r'^(?:(?:could|would|can|will) you |please |hey orbit )+', '', t)
    if re.fullmatch(r'(?:(?:open|launch|show|bring up|go to|pull up) )?(?:me )?(?:(?:the|my|orbit) )?(?:dashboard|dash board|full screen|home screen)(?: please)?', t):
        return 'dashboard',''
    match = re.fullmatch(r'(?:search (?:the web |online |google )?(?:for )?|google )(.*)', t)
    if match and not t.startswith(('search wikipedia for ', 'google calendar')):
        return 'search',re.sub(r'^(?:the internet|the web|online) (?:for )?', '', match[1].strip())
    match = re.fullmatch(r'(?:look up |wikipedia |search wikipedia for )(.+?)(?: on wikipedia)?',t)
    if match:
        return 'wiki',match[1]
    t = re.sub(r'\bwhether (in|for|at) ',r'weather \1 ',t)
    t = re.sub(r'\bheadline\b','headlines',t)
    if re.search(r'\b(?:weather|forecast)(?: like)? (in|for|at) ',t):
        return 'weather',re.split(r'\b(?:in|for|at) ',t)[-1].removesuffix(' today')
    if re.fullmatch(r"(?:what.s |what is |how.s |how is )?(?:the )?weather(?: like)?(?: today)?",t):
        return 'weather',''
    if re.fullmatch(r"(?:what.s|what is) (?:happening|going on) (?:in (?:the )?world|today|right now)",t):
        return 'news','world' if 'world' in t else ''
    if re.search(r'\b(news|headlines|news briefing)\b',t) or re.search(r'\b(?:latest (?:on|about)|updates? on)\b',t):
        if re.search(r'\b(calendar|emails?|inbox|password|my schedule|my meetings?|add|schedule|book)\b',t):
            return None
        topic = re.search(r'\b(?:news|headlines|latest|updates?) (?:about|on|in|from|for|regarding) (.+)',t)
        if topic:
            return 'news',topic[1].removesuffix(' please')
        prefix = re.split(r'\b(?:news|headlines)\b',t)[0]
        prefix = re.sub(r"^(?:(?:what.s|what is|tell|show|read|give|get|play|bring|me|us|the|some|today.s|today|in|latest|breaking|top|morning|any|my|a|quick|are|what|current|daily|brief|on|i want|to hear) )+",'',prefix)
        return 'news',prefix.strip()
    return None


def get(url, **params):
    r = requests.get(url,params=params,headers=HEADERS,timeout=(3,6))
    r.raise_for_status()
    return r


def feed(url, params):
    raw = get(url,**params).content
    if len(raw)>2000000 or b'<!DOCTYPE' in raw.upper():
        raise ValueError()
    items = []
    now = datetime.now(timezone.utc)
    for item in ET.fromstring(raw).findall('./channel/item'):
        try:
            published = parsedate_to_datetime(item.findtext('pubDate',''))
            if not -timedelta(minutes=10) <= now-published <= timedelta(hours=48):
                continue
        except (ValueError,TypeError,OverflowError):
            continue
        source = item.findtext('source') or ('BBC' if url==BBC else 'Google News')
        title = html.unescape(item.findtext('title','')).removesuffix(' - '+source)
        link = item.findtext('link','')
        if urlparse(link).scheme != 'https' or urlparse(link).hostname not in (
                'news.google.com','www.bbc.com','www.bbc.co.uk','bbc.com','bbc.co.uk'):
            continue
        if title and not any(i[0]==title for i in items):
            items.append((title[:220],source[:55],link,published.astimezone()))
        if len(items)==25:
            break
    return sorted(items,key=lambda row:row[3],reverse=True)[:6]


TOPICS = {
    'Football':'"Premier League" OR "Champions League" OR "La Liga" OR "Manchester United" OR "FIFA" -NFL',
    'Gold':'"gold price" OR "gold prices" OR "gold futures" OR "bullion prices" OR "spot gold"',
    'Geopolitics':'geopolitics OR "foreign policy" OR "peace talks" OR "ceasefire" OR "sanctions" OR "diplomatic tensions"',
    'Cyber':'"cyber attack" OR cyberattack OR ransomware OR "data breach" OR "cyber attacks"',
}
_lock = threading.Lock()
_cached = (0,[])


def _mix():
    global _cached
    with _lock:
        if time.monotonic() < _cached[0]:
            return list(_cached[1])
        def load(name):
            try:
                return [(t,name+' | '+s,u,d) for t,s,u,d in _feed(TOPICS[name])]
            except (requests.RequestException,ValueError,ET.ParseError):
                return []
        with ThreadPoolExecutor(max_workers=4) as pool:
            groups = list(pool.map(load,TOPICS))
        rows,seen = [],set()
        for i in range(6):
            for group in groups:
                if i<len(group) and group[i][0].casefold() not in seen:
                    rows.append(group[i])
                    seen.add(group[i][0].casefold())
        if not rows:
            return _feed('')
        _cached = (time.monotonic()+180,rows[:12])
        return list(_cached[1])


def headlines(topic=''):
    topic = topic.strip().lower()
    if topic in ('','top','my','today','briefing','headlines','personalized','personalised'):
        return _mix()
    for name,aliases in [('Football',('football','soccer')),('Gold',('gold','gold prices','gold price')),
                         ('Geopolitics',('geopolitics','geopolitical','global politics')),
                         ('Cyber',('cyber','cyber attack','cyber attacks','cyberattacks','cyber security','cybersecurity'))]:
        if topic in aliases:
            return _feed(TOPICS[name])
    return _feed(topic)


def _feed(topic):
    topic = topic.strip()[:180]
    if topic in ('india','indian','top','national'):
        topic = ''
    if topic in ('world','international','global'):
        return feed(BBC,{})
    params = dict(hl='en-IN',gl='IN',ceid='IN:en')
    if topic:
        params['q'] = topic+' when:2d'
    try:
        rows = feed(GOOGLE+('/search' if topic else ''),params)
        if rows or topic:
            return rows
    except (requests.RequestException,ET.ParseError,ValueError):
        if topic:
            raise
    return feed(BBC,{})


def weather(city):
    if not city:
        return 'Please include a city. Try weather in Chennai.'
    results = get('https://geocoding-api.open-meteo.com/v1/search',name=city,count=1).json()['results']
    place = results[0]
    data = get('https://api.open-meteo.com/v1/forecast',latitude=place['latitude'],
               longitude=place['longitude'],current='temperature_2m,apparent_temperature,weather_code').json()['current']
    code = data['weather_code']
    sky = next((label for limit,label in [(0,'clear skies'),(2,'partly cloudy skies'),(3,'overcast skies'),
          (48,'fog'),(57,'drizzle'),(67,'rain'),(77,'snow'),(82,'showers'),(86,'snow showers'),(99,'thunderstorms')] if code<=limit),'variable skies')
    return (f"Open-Meteo reports {sky} in {place['name']}, {place['country']}. "
            f"{round(data['temperature_2m'])} degrees Celsius, feeling like {round(data['apparent_temperature'])}.")


def answer(kind,query):
    query = query.strip()[:120]
    try:
        if kind=='news':
            rows = headlines(query)
            if not rows:
                return 'I found no matching headlines from the past two days.'
            count = 4 if ' | ' in rows[0][1] else 3
            return 'Here are the latest headlines. '+' '.join(
                (s.replace(' | ','. From ') if ' | ' in s else 'From '+s)+'. '+t+'.' for t,s,_,_ in rows[:count])
        if kind=='weather':
            return weather(query)
        if kind=='wiki':
            hits = get('https://en.wikipedia.org/w/api.php',action='opensearch',search=query,limit=1,format='json').json()
            page = quote(hits[1][0].replace(' ','_'),safe='')
            info = get('https://en.wikipedia.org/api/rest_v1/page/summary/'+page).json()
            return 'According to Wikipedia, '+info['extract'][:480]
        if kind=='search' and query:
            import research
            return research.answer(query)[0]
    except (requests.RequestException,ET.ParseError,ValueError,KeyError,IndexError,TypeError):
        return 'I could not verify that online. Check the connection or try another topic.'
    return 'Please include a search term.'
