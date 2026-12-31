'''Local conversation. No model output is executed or used as calendar data.'''
import ctypes
import os
import re
import subprocess
import time

import requests

from services import ROOT

MODEL = 'qwen2.5:1.5b'
HOST = '127.0.0.1:11439'
BASE = 'http://' + HOST
SYSTEM = ('You are Orbit, a friendly British voice assistant. Speak plain English. '
          'Answer in one or two short sentences, no markdown. You cannot access live data, '
          'personal records or perform actions in chat. Never claim to have done so. '
          'For live news or weather say you have no live feed.')
DAYS = 'monday tuesday wednesday thursday friday saturday sunday'.split()
DATE = r'\b(day after tomorrow|tomorrow|today|tonight|' + '|'.join(DAYS) + r')\b'


def route(text):
    '''Only user speech can select a local operation.'''
    import laptop
    control = laptop.parse(text)
    if control:
        return 'laptop', control
    import online
    lookup = online.intent(text)
    if lookup:
        return lookup
    text = ' '.join(text.lower().strip(' .?!').split())
    if re.fullmatch(r"cancel|never mind|stop", text) or re.search(
            r"\b(do not|don't|dont|never)\b.*\b(open|start|add|create|schedule|launch|mute|read|show)\b", text):
        return 'cancel', ''
    if re.search(r'\b(open|launch|pull up|bring up|start|take me to|go to|show me)\b', text):
        if re.search(r'\bchat ?(g ?p ?t|gee pee tea|gbt|gpt)\b', text):
            return 'chat', ''
        if re.search(r'\bg ?mail\b', text):
            return 'gmail', ''
        if re.search(r'\b(chrome|browser)\b', text):
            return 'chrome', ''
    if re.search(r'\b(mute|turn off (?:the |your )?mic)', text):
        return 'mute', ''
    if re.search(r'\b(clean up|clear|delete|trash)\b.*\b(e?mails?|inbox)\b', text):
        return 'mail', ''
    if re.search(r'\b(delete|remove|reschedule|move|change)\b.*\b(event|meeting|appointment|calendar)\b', text):
        return 'unsupported', ''
    when = re.search(DATE, text)
    prefix = re.match(r'^(?:(?:can|could|would|will) you |please |i (?:want|need) (?:you )?to )*'
                      r'(?:schedule|book|arrange|set up|plan|create|add|put|make) (?:me )?(?:a |an |the )?', text)
    if prefix and not re.search(r'\b(my day|my schedule|my plans|my agenda)\b', text):
        if when or re.search(r'\b(appointment|meeting|event|calendar)\b', text):
            return 'event', event_parts(text[prefix.end():])
    if (re.search(r'\b(plans?|agenda|schedule|appointments?|meetings?|events?) (?:for |on )?(?:today|tomorrow|this weekend)\b', text)
            or re.search(r'\b(my schedule|my plans?|my agenda|my calendar|my day|my appointments?|my meetings?|my events?|coming up|scheduled|any meetings|any events|any appointments|on the calendar|on my plate)\b', text)
            or (when or 'weekend' in text) and re.search(r'\b(what am i doing|what are we doing|anything planned|am i busy|am i free|do i have|have i got|what.s on)\b', text)):
        if re.search(r'\b(next week|next month|yesterday|last week|next weekend|next (?:'+'|'.join(DAYS)+r'))\b', text):
            return 'range', ''
        return 'plan', 'weekend' if 'weekend' in text else when[1] if when else 'today'
    from research import automatic
    if automatic(text):
        return 'search',text
    return 'talk', text


def event_parts(text):
    text = re.sub(r'\bat ([^,]+?) (?:for )?(today|tomorrow|tonight)(?= for |$)',
                  r'\2 at \1', text) if not re.search(DATE,text.partition(' at ')[0]) else text
    match = re.search(DATE, text)
    if not match:
        return {}
    title = re.sub(r' (?:for|on|to my calendar|in my calendar)$', '', text[:match.start()].strip())
    if title in ('event', 'meeting called', 'calendar event') or not title:
        title = ''
    title = re.sub(r'^(?:event |meeting )?(?:called|named) ', '', title)
    when, _, length = text[match.start():].removesuffix(' please').partition(' for ')
    when = re.sub(r'\bat fix ([ap]m)$', r'at six \1', when)
    return dict(title=title, when=when, length=length)


def available_mb():
    # MEMORYSTATUSEX starts with two DWORDs, then total and available physical bytes.
    data = (ctypes.c_ulonglong * 8)()
    data[0] = ctypes.sizeof(data)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(data)):
        return 0
    return data[2] // (1024*1024)


def gpu_ready():
    try:
        out = subprocess.check_output(
            [os.path.join(os.environ['SystemRoot'], 'System32', 'nvidia-smi.exe'),
             '--query-gpu=memory.free,utilization.gpu','--format=csv,noheader,nounits'],
            creationflags=subprocess.CREATE_NO_WINDOW, timeout=3, text=True)
        free, busy = map(int, out.splitlines()[0].split(','))
        return free >= 1800 and busy < 75
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        return False


def ensure_server(client):
    try:
        client.get(BASE+'/api/version', timeout=(.3,6)).raise_for_status()
        return
    except requests.ConnectionError:
        pass
    env = dict(os.environ, OLLAMA_HOST=HOST, OLLAMA_NO_CLOUD='1',
               OLLAMA_NUM_PARALLEL='1', OLLAMA_CONTEXT_LENGTH='1024',
               OLLAMA_MAX_LOADED_MODELS='1', OLLAMA_KEEP_ALIVE='20s')
    subprocess.Popen([str(ROOT/'ollama'/'ollama.exe'), 'serve'], env=env,
                     creationflags=subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(6):
        time.sleep(.25)
        try:
            client.get(BASE+'/api/version', timeout=(.5,3)).raise_for_status()
            return
        except (requests.ConnectionError, requests.Timeout):
            pass
    raise OSError('Local Ollama unavailable')


class Conversation:
    def __init__(self):
        self.last = 0
        self.history = []

    def answer(self, text, system=None):
        if time.monotonic()-self.last > 120:
            self.history.clear()
        warm = time.monotonic() - self.last < 18 and self.last > 0
        if available_mb() < (512 if warm else 768) or not gpu_ready():
            return 'The laptop is busy. I can still handle your usual commands.'
        messages = [{'role':'system', 'content':system or SYSTEM}, *self.history,
                    {'role':'user','content':text[:1800 if system else 400]}]
        try:
            with requests.Session() as client:
                client.trust_env = False
                ensure_server(client)
                response = client.post(BASE+'/api/chat', timeout=(3,35), allow_redirects=False,
                    json=dict(model=MODEL, messages=messages, stream=False, keep_alive='20s',
                              options=dict(num_ctx=1024, num_thread=2, num_predict=80, temperature=.35)))
                response.raise_for_status()
                reply = response.json()['message']['content'].strip()
                if not reply:
                    raise ValueError()
        except (OSError, requests.RequestException, ValueError, KeyError, TypeError):
            return 'Local chat is unavailable. I can still handle your usual commands.'
        self.history = (messages[1:]+[{'role':'assistant','content':reply}])[-4:]
        self.last = time.monotonic()
        return reply
