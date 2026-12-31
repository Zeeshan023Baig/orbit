"""Local Windows controls. No model output or screen content is an action."""
import asyncio
import ctypes as ct
from ctypes import wintypes as wt
from datetime import datetime, timedelta
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk
import webbrowser
from urllib.parse import quote_plus

import psutil
import services
import navigation

SYSTEM = Path(os.environ['SystemRoot']) / 'System32'
APPS = {'notepad':'notepad.exe', 'calculator':'calc.exe', 'file explorer':'explorer.exe',
        'task manager':'Taskmgr.exe', 'paint':'mspaint.exe'}
MEDIA = {'pause music':0xB3,'resume music':0xB3,'play music':0xB3,
         'next track':0xB0,'previous track':0xB1,'volume up':0xAF,'volume down':0xAE}
ACTIONS = {
    'show desktop':'desktop','show the desktop':'desktop','minimize chrome':'minimize',
    'minimise chrome':'minimize','open controls':'controls','show activity history':'controls',
    'show laptop controls':'controls','stop orbit':'stop','emergency stop':'stop',
    'pause screen awareness':'pause','stop watching my screen':'pause',
    'resume screen awareness':'resume','start watching my screen':'resume',
    'what is on my screen':'screen',"what's on my screen":'screen','read my screen':'screen',
    'what is on the screen':'screen','read the screen':'screen',
    'system status':'health','how is my laptop':'health','why is my laptop slow':'health',
    'why is my laptop running slowly':'health','lock my laptop':'lock','lock my computer':'lock',
    'open downloads':'downloads','find my latest downloaded pdf':'pdf','find my latest pdf':'pdf',
    'open spotify':'spotify','open apple music':'music','open settings':'settings',
    'open spotify and minimize chrome':'music_mode','open spotify and minimise chrome':'music_mode',
    'open work mode':'work','start work mode':'work','cancel shutdown':'cancel',
    'mute volume':'mute','unmute volume':'unmute','mute sound':'mute','unmute sound':'unmute',
    'turn up the volume':'volume up','turn down the volume':'volume down',
    'shut down my laptop':'off','shut down my computer':'off','restart my laptop':'restart',
    'restart my computer':'restart','shutdown':'off','shut down':'off',
}
ONES = 'zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen'.split()
NUMBERS = {word:i for i,word in enumerate(ONES)}
for i,word in enumerate('twenty thirty forty fifty sixty seventy eighty ninety'.split(),2):
    NUMBERS[word]=10*i
    for j in range(1,10):
        NUMBERS[word+' '+ONES[j]]=10*i+j
NUMBERS['one hundred']=100

def number(s):
    return int(s) if re.fullmatch(r'[0-9]{1,3}',s) else NUMBERS.get(s.replace('-',' '),-1)

def parse(text):
    text=' '.join(text.lower().strip(' .!?').replace('’',"'").split())
    text=re.sub(r'^(?:(?:can|could|would) you |please )+', '',text).removesuffix(' please')
    text=text.replace('p d f','pdf').replace('note pad','notepad')
    nav=navigation.parse(text)
    if nav:
        return 'navigate',nav
    search=re.fullmatch(r'(?:search (?:in )?chrome for|search google for) (.{1,220})',text)
    if search:
        return 'search',search[1]
    if text.startswith('open ') and text[5:] in APPS:
        return 'open',text[5:]
    if text in MEDIA or text in ACTIONS:
        return ACTIONS.get(text,text),None
    match=re.fullmatch(r'(?:set |change |turn )?(?:(?:the|my|screen) )?(brightness|volume) (?:to )?(.+?)(?: ?%| percent| per cent)?',text)
    if match:
        n=number(match[2])
        return (match[1],n) if 0<=n<=100 else ('invalid',None)
    match=re.fullmatch(r'shut ?down(?: my (?:laptop|computer))? in (.+?) minutes?',text)
    if match:
        n=number(match[1])
        return ('timer',n) if 1<=n<=120 else ('invalid',None)

def audio(action,n):
    import pythoncom
    pythoncom.CoInitialize()
    try:
        from pycaw.pycaw import AudioUtilities
        endpoint=AudioUtilities.GetSpeakers().EndpointVolume
        if action=='volume':
            endpoint.SetMasterVolumeLevelScalar(n/100,None)
        else:
            endpoint.SetMute(int(action=='mute'),None)
        del endpoint
    finally:
        pythoncom.CoUninitialize()

def brightness(n):
    if type(n) is not int or not 0<=n<=100:
        raise ValueError()
    script=("$ErrorActionPreference='Stop'; $m=Get-CimInstance -Namespace root/WMI "
            "-ClassName WmiMonitorBrightnessMethods | Select-Object -First 1; "
            "$r=Invoke-CimMethod -InputObject $m -MethodName WmiSetBrightness "
            "-Arguments @{Timeout=[uint32]1;Brightness=[byte]"+str(n)+"}; if($r.ReturnValue){exit 1}")
    subprocess.run([str(SYSTEM/'WindowsPowerShell/v1.0/powershell.exe'),'-NoProfile',
                    '-NonInteractive','-Command',script],creationflags=subprocess.CREATE_NO_WINDOW,
                   timeout=8,check=True,capture_output=True)

def minimize_chrome():
    user=ct.windll.user32
    @ct.WINFUNCTYPE(wt.BOOL,wt.HWND,wt.LPARAM)
    def visit(hwnd,_):
        pid=wt.DWORD()
        user.GetWindowThreadProcessId(hwnd,ct.byref(pid))
        try:
            if (user.IsWindowVisible(hwnd) and user.GetWindowTextLengthW(hwnd)
                    and psutil.Process(pid.value).name().lower()=='chrome.exe'):
                user.ShowWindowAsync(hwnd,6)
        except psutil.Error:
            pass
        return True
    user.EnumWindows(visit,0)

def active():
    user=ct.windll.user32
    if not user.GetForegroundWindow():
        return False
    # Input desktop access fails on lock and secure desktops.
    user.OpenInputDesktop.restype=wt.HANDLE
    desktop=user.OpenInputDesktop(0,False,0x0100)
    if not desktop:
        return False
    user.CloseDesktop(wt.HANDLE(desktop))
    return True

async def recognize(image):
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.graphics.imaging import SoftwareBitmap,BitmapPixelFormat,BitmapAlphaMode
    from winrt.windows.storage.streams import DataWriter
    engine=OcrEngine.try_create_from_user_profile_languages()
    if not engine:
        raise RuntimeError('No local OCR language')
    writer=DataWriter()
    writer.write_bytes(image.convert('RGBA').tobytes('raw','BGRA'))
    bitmap=SoftwareBitmap.create_copy_from_buffer(writer.detach_buffer(),BitmapPixelFormat.BGRA8,
        image.width,image.height,BitmapAlphaMode.IGNORE)
    try:
        result=await engine.recognize_async(bitmap)
        return result.text[:3000]
    finally:
        bitmap.close()
        writer.close()

def upcoming(now):
    from google.oauth2.credentials import Credentials
    raw=services.vault.get_password(services.SERVICE,'google_calendar')
    if not raw:
        return []
    params=dict(timeMin=now.isoformat(),timeMax=(now+timedelta(minutes=10)).isoformat(),
        singleEvents='true',orderBy='startTime',fields='items(id,start,hangoutLink,status,attendees(self,responseStatus))')
    with services.session(Credentials.from_authorized_user_info(json.loads(raw))) as google:
        r=google.get(services.CAL_API+'calendars/primary/events',params=params,timeout=12)
        r.raise_for_status()
        return [e for e in r.json().get('items',[]) if e.get('status')!='cancelled'
                and e.get('start',{}).get('dateTime') and not any(
                a.get('self') and a.get('responseStatus')=='declined' for a in e.get('attendees',[]))]

class Controls:
    def __init__(self,root,post,worker,muted):
        self.root,self.post,self.worker,self.muted=root,post,worker,muted
        self.file=services.ROOT/'laptop-controls.json'
        try:
            data=json.loads(self.file.read_text())
        except (OSError,ValueError):
            data={}
        self.screen=data.get('screen',True)
        self.reminders=data.get('reminders',True)
        self.history=data.get('history',[])[:100]
        self.lock=threading.Lock()
        self.hotkey=threading.Event()
        self.cache=None
        self.generation=0
        self.mode='Starting'
        self.timer=None
        self.panel=None
        self.seen=set()
        self.wake=threading.Event()
        self.navigator=navigation.Navigator(self)

    def log(self,label):
        with self.lock:
            self.history.insert(0,datetime.now().strftime('%d %b %H:%M:%S   ')+label)
            del self.history[100:]
            try:
                tmp=self.file.with_suffix('.tmp')
                tmp.write_text(json.dumps(dict(screen=self.screen,reminders=self.reminders,history=self.history)))
                tmp.replace(self.file)
            except OSError:
                pass

    def start(self):
        self.worker(self.emergency_key)
        self.root.after(900,self.begin)
        self.root.after(15000,self.check)

    def begin(self):
        if not self.hotkey.is_set():
            self.set_screen(False)
            messagebox.showwarning('Orbit','Ctrl+Alt+F12 is unavailable. Screen awareness is paused. Use Stop Orbit in the orb menu.')
        self.log('Controls ready' if self.hotkey.is_set() else 'Shortcut unavailable')
        self.worker(self.watch)

    def emergency_key(self):
        user=ct.windll.user32
        if not user.RegisterHotKey(None,77,0x4003,0x7B):
            return
        self.hotkey.set()
        msg=wt.MSG()
        while user.GetMessageW(ct.byref(msg),None,0,0)>0:
            if msg.message==0x0312 and msg.wParam==77:
                self.stop()

    def stop(self):
        self.muted.set()
        self.screen=False
        self.cache=None
        # Terminate even during modal dialogs, audio playback or blocked network calls.
        os._exit(0)

    def set_screen(self,on):
        self.screen=bool(on and self.hotkey.is_set())
        self.generation+=1
        self.cache=None
        self.mode='Starting' if self.screen else 'Off'
        self.log('Screen awareness '+('enabled' if self.screen else 'paused'))
        self.wake.set()

    def watch(self):
        from PIL import ImageGrab
        psutil.cpu_percent()
        while True:
            self.wake.clear()
            gen=self.generation
            delay=12
            try:
                if not self.screen or not active():
                    self.cache=None
                    self.mode='Paused'
                elif psutil.virtual_memory().available<800*1024**2 or psutil.cpu_percent()>80:
                    self.mode='Low resources'
                    self.cache=None
                    delay=25
                else:
                    self.mode='On'
                    image=ImageGrab.grab()
                    image.thumbnail((1440,900))
                    # Ignore the moving floating orb in the bottom right for change detection.
                    thumb=image.resize((64,36)).convert('L')
                    thumb.paste(0,(54,25,64,36))
                    digest=hashlib.blake2s(thumb.tobytes()).digest()
                    old=self.cache
                    if old and old[0]==digest and time.monotonic()-old[3]<55:
                        text,stamp=old[1],old[3]
                    else:
                        text=asyncio.run(recognize(image))
                        stamp=time.monotonic()
                    if self.screen and gen==self.generation and active():
                        self.cache=(digest,text,time.monotonic(),stamp)
                    del image,thumb,text,old
            except Exception:
                self.cache=None
                self.mode='OCR unavailable'
                delay=30
            self.wake.wait(delay)

    def check(self):
        self.root.after(90000,self.check)
        if not self.reminders or not active():
            return
        def load():
            try:
                events=upcoming(datetime.now().astimezone())
            except Exception:
                return
            self.post(self.notify,events)
        self.worker(load)

    def notify(self,events):
        now=datetime.now().astimezone()
        self.seen={key for key in self.seen if key[1]>now}
        for event in events:
            start=datetime.fromisoformat(event['start']['dateTime'])
            key=(event['id'],start)
            if not self.reminders or not active() or key in self.seen or not now<start<=now+timedelta(minutes=10):
                continue
            self.seen.add(key)
            url=event.get('hangoutLink') or ''
            offer=bool(re.fullmatch(r'https://meet\.google\.com/[a-z]{3}-[a-z]{4}-[a-z]{3}',url))
            self.log('Upcoming calendar reminder')
            note=tk.Toplevel(self.root)
            note.title('Orbit reminder')
            note.attributes('-topmost',True)
            ttk.Label(note,text='Your next event starts at '+start.astimezone().strftime('%I:%M %p'),padding=16).pack()
            if offer:
                def join(link=url,window=note):
                    window.destroy()
                    webbrowser.open(link)
                    self.log('Meet link opened')
                ttk.Button(note,text='Open Google Meet',command=join).pack(pady=6)
            ttk.Button(note,text='Dismiss',command=note.destroy).pack(pady=8)
            note.after(45000,note.destroy)

    def show(self):
        if self.panel and self.panel.winfo_exists():
            self.panel.lift()
            return
        w=self.panel=tk.Toplevel(self.root)
        w.title('Orbit  /  Laptop controls')
        w.attributes('-topmost',True)
        w.configure(bg='#111321')
        def label(text,size=11):
            o=tk.Label(w,text=text,font=('Segoe UI',size),bg='#111321',fg='#d6ceff',justify='left')
            o.pack(anchor='w',padx=20,pady=5)
            return o
        label('Laptop controls',18)
        label('Ctrl + Alt + F12   •   Emergency exit' if self.hotkey.is_set() else 'Global shortcut unavailable')
        state=label('')
        label('Local screen reading every 12 seconds. Pause before private work.\nNo screenshots saved. Mic mute is separate.',10)
        bar=ttk.Frame(w)
        bar.pack(fill='x',padx=20,pady=8)
        def reminders():
            self.reminders=not self.reminders
            self.log('Reminders '+('enabled' if self.reminders else 'paused'))
        toggle=ttk.Button(bar,command=lambda:self.set_screen(not self.screen))
        alerts=ttk.Button(bar,command=reminders)
        for b in (toggle,alerts,ttk.Button(bar,text='Cancel shutdown',command=lambda:self.run(('cancel',None)))):
            b.pack(side='left',fill='x',expand=True)
        label('Try “volume 35%”, “open calculator”, “read my screen”,\n“find my latest PDF” or “system status”.',10)
        label('In another app: “show grid” → “zoom five” → “click three”.\nCheck the ring, then “Hey Orbit, confirm click” or “Hey Orbit, cancel navigation”.',10)
        label('Activity   /   last 100 actions',13)
        box=tk.Listbox(w,width=60,height=10,bg='#1e2336',fg='#e3e9ff',font=('Segoe UI',10),bd=0)
        box.pack(fill='both',expand=True,padx=20)
        def clear():
            with self.lock:
                self.history.clear()
            self.log('History cleared')
        footer=tk.Frame(w,bg='#111321')
        footer.pack(fill='x',padx=20,pady=16)
        ttk.Button(footer,text='Clear history',command=clear).pack(side='left')
        tk.Button(footer,text='Stop Orbit',bg='#ae2347',fg='white',command=self.stop).pack(side='right')
        def update():
            state.config(text='Screen: '+(self.mode if self.screen else 'Off')+
                         ('    •    Shutdown scheduled' if self.timer else ''))
            toggle.config(text='Pause screen' if self.screen else 'Resume screen')
            alerts.config(text='Reminders: '+('On' if self.reminders else 'Off'))
            rows=tuple(self.history)
            if box.get(0,'end')!=rows:
                box.delete(0,'end')
                box.insert('end',*rows)
            w.after(500,update)
        update()

    def confirm(self,question):
        done=threading.Event()
        answer=[]
        def ask():
            try:
                answer.append(messagebox.askyesno('Orbit • Confirm action',question,
                              default='no',parent=self.root))
            finally:
                done.set()
        self.post(ask)
        return done.wait(60) and bool(answer and answer[0])

    def run(self,command):
        action,n=command
        if action=='navigate':
            result=self.navigator.run(*n)
            self.log('Navigation • '+n[0]+' • '+result[:32])
            return result
        label=action.replace('_',' ')+(' '+str(n) if n is not None and action!='search' else '')
        try:
            question={'off':'Shut down Windows now?', 'restart':'Restart Windows now?',
                      'lock':'Lock this laptop?', 'timer':f'Schedule shutdown in {n} minutes?',
                      'resume':'Resume local screen reading? Visible information may be private.',
                      'screen':'Read visible text? This may include private data and may be spoken aloud.'}.get(action)
            if action=='volume' and n>75:
                question=f'Raise volume to {n}%? Check your headphones first.'
            if action=='brightness' and n<10:
                question=f'Reduce brightness to {n}%? This may make the screen hard to see.'
            if question and not self.confirm(question):
                self.log('Cancelled • '+label)
                return 'Cancelled.'
            result=self.execute(action,n)
            self.log('Request • '+label)
            return result
        except Exception:
            self.log('Failed • '+label)
            return 'That control is unavailable. Check the app or device.'

    def execute(self,action,n):
        if action=='search':
            if not self.confirm('Send this search to Google?\n\n'+n):
                return 'Cancelled.'
            webbrowser.open('https://www.google.com/search?q='+quote_plus(n))
            return 'Opening Google search.'
        if action=='stop':
            self.stop()
        if action=='controls':
            self.post(self.show)
            return 'Opening laptop controls.'
        if action=='invalid':
            return 'Use zero to one hundred percent, or one to 120 minutes for shutdown.'
        if action in ('pause','resume'):
            self.set_screen(action=='resume')
            return 'Screen awareness is on.' if self.screen else 'Screen awareness is off.'
        if action=='screen':
            cached=self.cache
            if not self.screen or not cached or time.monotonic()-cached[2]>25 or not active():
                return 'No recent screen reading. Check Laptop controls.'
            text=cached[1]
            if re.search(r'password|passcode|verification code|one.time code|secret key|recovery phrase|security code',text,re.I):
                return 'This screen may contain sensitive information. I will skip reading it.'
            return 'Recent screen text. '+text[:320] if text else 'No readable text found.'
        if action=='health':
            ram=psutil.virtual_memory()
            cpu=psutil.cpu_percent(interval=.3)
            return (f'CPU usage is {round(cpu)} percent. Memory is {round(ram.percent)} percent full. '
                    f'{ram.available/1024**3:.1f} gigabytes available. '+
                    ('Try closing unused tabs.' if ram.percent>85 else ''))
        if action in MEDIA:
            key=MEDIA[action]
            ct.windll.user32.keybd_event(key,0,0,0)
            ct.windll.user32.keybd_event(key,0,2,0)
            return 'Media key sent.'
        if action in ('volume','mute','unmute'):
            audio(action,n)
            return f'Volume set to {n} percent.' if action=='volume' else 'Sound updated.'
        if action=='brightness':
            brightness(n)
            return f'Brightness set to {n} percent.'
        if action=='open':
            subprocess.Popen([str(SYSTEM/APPS[n] if n!='file explorer' else SYSTEM.parent/'explorer.exe')])
            return 'Opening '+n+'.'
        if action in ('music_mode','minimize'):
            minimize_chrome()
            if action=='minimize':
                return 'Sent the minimise request to Chrome.'
        if action in ('spotify','music_mode','settings','music'):
            if action=='music':
                subprocess.Popen([str(SYSTEM.parent/'explorer.exe'),
                                  r'shell:AppsFolder\AppleInc.AppleMusicWin_nzyj5cx40ttqa!App'])
            else:
                os.startfile('ms-settings:' if action=='settings' else 'spotify:')
            return 'Opening the app.'
        if action=='desktop':
            ct.windll.user32.keybd_event(0x5B,0,0,0)
            try:
                ct.windll.user32.keybd_event(0x44,0,0,0)
                ct.windll.user32.keybd_event(0x44,0,2,0)
            finally:
                ct.windll.user32.keybd_event(0x5B,0,2,0)
            return 'Desktop toggled.'
        if action=='work':
            services.launch('chat')
            webbrowser.open('https://calendar.google.com/')
            return 'Opening Chat GPT and Calendar.'
        if action in ('downloads','pdf'):
            folder=Path.home()/'Downloads'
            if action=='downloads':
                os.startfile(folder)
                return 'Opening Downloads.'
            pdf=max((p for p in folder.glob('*.pdf') if p.is_file() and not p.is_symlink()),
                    key=lambda p:p.stat().st_mtime,default=None)
            if not pdf:
                return 'No PDF found in Downloads.'
            subprocess.Popen([str(SYSTEM.parent/'explorer.exe'),'/select,',str(pdf)])
            return 'I selected the latest PDF in Downloads.'
        if action=='lock':
            if not ct.windll.user32.LockWorkStation():
                raise OSError()
            return ''
        if action=='cancel':
            if self.timer:
                self.timer.cancel()
                self.timer=None
                return 'Orbit shutdown cancelled.'
            return 'No Orbit shutdown scheduled.'
        if action=='timer':
            if self.timer:
                return 'Cancel the existing shutdown first.'
            self.timer=threading.Timer(n*60,self.shutdown_due)
            self.timer.daemon=True
            self.timer.start()
            return f'Shutdown reminder set for {n} minutes. Confirm again when due.'
        if action in ('off','restart'):
            subprocess.run([str(SYSTEM/'shutdown.exe'),'/s' if action=='off' else '/r','/t','0'],
                           check=True,creationflags=subprocess.CREATE_NO_WINDOW)
            return 'Windows power request sent.'
        raise ValueError()

    def shutdown_due(self):
        self.timer=None
        self.run(('off',None))
