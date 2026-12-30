"""Upload only an encrypted read-only view. Device secrets live in Windows Credential Manager."""
import base64
from datetime import datetime, timedelta, time as day_start
import json
import os
import threading
import time
import tkinter as tk
from tkinter import messagebox
import requests
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
import services as svc

SITE = 'https://orbit-pocket-zb1323.vercel.app'
SLOT = 'pocket_v1'
ENDPOINT = SITE+'/api/snapshot'


def credentials():
    raw=svc.vault.get_password(svc.SERVICE,SLOT)
    return json.loads(raw) if raw else None


def events(start,end):
    from google.oauth2.credentials import Credentials
    raw=svc.vault.get_password(svc.SERVICE,'google_calendar')
    if not raw:
        raise ValueError('Google Calendar disconnected')
    params=dict(timeMin=start.isoformat(),timeMax=end.isoformat(),singleEvents='true',orderBy='startTime',
                fields='nextPageToken,items(status,summary,start,end,attendees(self,responseStatus))')
    result=[]
    with svc.session(Credentials.from_authorized_user_info(json.loads(raw))) as google:
        while True:
            response=google.get(svc.CAL_API+'calendars/primary/events',params=params,timeout=15)
            response.raise_for_status()
            payload=response.json()
            for event in payload.get('items',[]):
                if event.get('status')=='cancelled' or any(
                    a.get('self') and a.get('responseStatus')=='declined' for a in event.get('attendees',[])):
                    continue
                def value(field):
                    return event[field].get('dateTime') or event[field]['date']
                result.append(dict(start=value('start'),end=value('end'),name=(event.get('summary') or 'Busy')[:120]))
            if not payload.get('nextPageToken'):
                return result
            params['pageToken']=payload['nextPageToken']


def view():
    file=svc.ROOT/'dashboard.json'
    data=json.loads(file.read_text(encoding='utf8')) if file.exists() else {}
    tasks=[dict(name=t['name'],alarm=t.get('alarm',''),done=t['done']) for t in data.get('tasks',[])]
    today=datetime.now().date()
    start=datetime.combine(today,day_start.min).astimezone()
    end=datetime.combine(today+timedelta(days=30),day_start.min).astimezone()
    return dict(events=events(start,end),until=end.isoformat(),theme=data.get('theme','Nebula'),
                tasks=tasks,calendarOK=True)


def seal(profile,data):
    nonce=os.urandom(12)
    aes=AESGCM(bytes.fromhex(profile['key']))
    cipher=aes.encrypt(nonce,json.dumps(data,ensure_ascii=False).encode(),None)
    return base64.b64encode(nonce+cipher).decode()


def sync(profile,data):
    body=seal(profile,dict(data,synced=datetime.now().astimezone().isoformat()))
    r=requests.put(ENDPOINT,headers={'Authorization':'Bearer '+profile['write']},
                   json={'box':body},timeout=22,allow_redirects=False)
    if r.status_code!=204:
        raise ValueError('Upload failed '+str(r.status_code))
    r=requests.get(ENDPOINT,headers={'Authorization':'Bearer '+profile['read']},timeout=20,allow_redirects=False)
    if r.status_code!=200 or r.json()['box']!=body:
        raise ValueError('Readback failed '+str(r.status_code))


class Pocket:
    def __init__(self,root):
        self.root=root
        self.profile=credentials()
        self.window=None
        self.session=None
        self.request=threading.Event()
        self.note='Checking encrypted sync...'
        self.paused=svc.ROOT/'pocket-paused'
        self.ready=False
        threading.Thread(target=self.worker,daemon=True).start()

    def worker(self):
        previous=None
        last=0
        forced=True
        while True:
            if self.paused.exists():
                self.note='Sync paused. Your last saved view is still available.'
            else:
                try:
                    data=view()
                    if forced or data!=previous or time.monotonic()-last>14400:
                        sync(self.profile,data)
                        self.ready=True
                        previous=data
                        last=time.monotonic()
                    self.note='Verified sync at '+datetime.now().strftime('%H:%M')+'  /  30-day calendar'
                except Exception:
                    self.note='Could not sync. Check Google Calendar or your internet connection. The last sync is preserved.'
            forced=self.request.wait(300)
            self.request.clear()

    def show(self,parent=None,start=False):
        import qrcode
        from PIL import ImageTk
        if self.window and self.window.winfo_exists():
            self.window.lift()
            return
        w=self.window=tk.Toplevel(parent or self.root)
        w.title('Orbit Pocket  /  iPhone')
        w.configure(bg='#171526')
        w.attributes('-topmost',True)
        def label(s,size=12):
            t=tk.Label(w,text=s,wraplength=435,bg='#171526',fg='#efeaff',font=('Segoe UI',size))
            t.pack(padx=22,pady=7)
            return t
        label('Orbit Pocket',21)
        label('Scan once in Safari, then tap Share and Add to Home Screen. Keep this code private.')
        status=label(self.note,11)
        qr=qrcode.QRCode(box_size=5,border=4)
        qr.add_data(SITE+'/#'+self.profile['read']+self.profile['key'])
        image=label('')
        image.photo=ImageTk.PhotoImage(qr.make_image().convert('RGB'))
        image.configure(image=image.photo)
        label('Live news and the last encrypted calendar and task sync stay available when your laptop is off.',10)
        holder=tk.Frame(w,bg='#171526')
        holder.pack(pady=12)
        def pause():
            if self.paused.exists():
                self.paused.unlink()
            else:
                self.paused.touch()
            self.request.set()
        def button(s,fn):
            b=tk.Button(holder,text=s,command=fn,relief='flat',padx=12,pady=5)
            b.pack(side='left',padx=6)
            return b
        def force():
            self.note='Checking encrypted sync...'
            self.request.set()
        force_button=button('Sync now',force)
        toggle=button('Pause',pause)
        button('Close',w.destroy)
        def tick():
            status.configure(text=self.note)
            toggle.configure(text='Resume sync' if self.paused.exists() else 'Pause sync')
            force_button.configure(state='disabled' if self.paused.exists() else 'normal')
            if self.ready:
                w.title('Orbit Pocket  /  Sync verified')
            w.after(1000,tick)
        w.bind('<Escape>',lambda e:w.destroy())
        tick()
