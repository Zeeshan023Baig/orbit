"""Read-only iPhone view. No credentials or tunnel addresses are persisted."""
import json
import os
import re
import secrets
import subprocess
import threading
import time
import tkinter as tk
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import requests
from PIL import ImageTk
import services
import online


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def do_GET(self):
        phone = self.server.phone
        if self.path=='/':
            body = phone.html
            kind = 'text/html; charset=utf-8'
        elif self.path=='/data':
            if not secrets.compare_digest(self.headers.get('Authorization','').encode(),
                                          ('Bearer '+phone.token).encode()):
                self.send_error(401)
                return
            body = phone.snapshot
            kind = 'application/json'
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Type',kind)
        self.send_header('Content-Length',str(len(body)))
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Content-Security-Policy',"default-src 'none'; connect-src 'self'; img-src data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(body)


class Companion:
    def __init__(self):
        self.token = secrets.token_urlsafe(32)
        self.html = Path(__file__).with_name('phone.html').read_bytes()
        self.snapshot = b'{}'
        self.server = ThreadingHTTPServer(('127.0.0.1',0),Handler)
        self.server.phone = self
        self.stop_event = threading.Event()
        self.url = ''
        self.process = None
        self.status = 'Connecting to localhost.run...'
        self.verified = False

    def start(self):
        for fn in (self.server.serve_forever,self.run,self.update):
            threading.Thread(target=fn,daemon=True).start()

    def run(self):
        try:
            ssh = Path(os.environ['SystemRoot'])/'System32'/'OpenSSH'/'ssh.exe'
            self.process = subprocess.Popen([str(ssh),'-F','none','-T','-o','BatchMode=yes',
                '-o','UserKnownHostsFile=relay_hosts','-o','StrictHostKeyChecking=yes',
                '-o','HostKeyAlgorithms=ssh-ed25519','-o','IdentityAgent=none',
                '-o','PubkeyAuthentication=no','-o','ServerAliveInterval=30',
                '-o','ServerAliveCountMax=3','-o','ConnectTimeout=12','-o','ExitOnForwardFailure=yes',
                '-R',f'80:127.0.0.1:{self.server.server_port}','nokey@localhost.run'],
                cwd=Path(__file__).parent,stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors='replace',
                creationflags=subprocess.CREATE_NO_WINDOW)
            if self.stop_event.is_set():
                self.process.terminate()
                return
            for line in self.process.stdout:
                match = re.search(r'https://[a-z0-9-]+\.(?:app\.)?lhr\.life(?=[/\s\x1b]|$)',line)
                if match and ('tunneled with tls' in line or 'rotated' in line) and match[0] != self.url:
                    self.verified = False
                    self.token = secrets.token_urlsafe(32)
                    self.url = match[0]
                    self.status = 'Checking the private link...'
                    threading.Thread(target=self.verify,args=(self.url,self.token),daemon=True).start()
            if not self.stop_event.is_set():
                self.status = 'Tunnel closed. Stop and start sharing again.'
        except OSError:
            self.status = 'Windows OpenSSH unavailable. Check the Orbit installation.'
        self.url = ''

    def verify(self,url,token):
        for delay in [2,3,5,8,10,15]:
            if self.stop_event.wait(delay) or self.url!=url:
                return
            try:
                with requests.Session() as client:
                    client.trust_env = False
                    def get(path,headers=None):
                        return client.get(url+path,headers=headers,timeout=12,allow_redirects=False)
                    if get('/').content != self.html or get('/data').status_code != 401:
                        continue
                    result = get('/data',{'Authorization':'Bearer '+token})
                    if result.status_code == 200 and 'plans' in result.json() and self.url==url:
                        self.verified = True
                        self.status = 'Private link verified'
                        return
            except (requests.RequestException,ValueError):
                continue
        if self.url==url:
            self.status = 'Could not verify the address. Sharing stopped.'
            self.close()

    def update(self):
        plans,news = {},[]
        refreshed = 0
        while not self.stop_event.is_set():
            if time.monotonic()-refreshed>=240 or not refreshed:
                for day in ('today','tomorrow','weekend'):
                    if self.stop_event.is_set():
                        return
                    try:
                        plans[day] = services.plan(day=day)
                    except Exception:
                        plans[day] = 'Calendar unavailable.'
                try:
                    news = [[title,source,url,dt.strftime('%d %b %H:%M')] for title,source,url,dt in online.headlines()]
                except Exception:
                    news = []
                refreshed = time.monotonic()
                stamp = datetime.now().strftime('%H:%M')
            try:
                data = json.loads((services.ROOT/'dashboard.json').read_text(encoding='utf8'))
            except (OSError,ValueError):
                data = {}
            tasks = [dict(name=t['name'],done=t['done'],alarm=t.get('alarm','')) for t in data.get('tasks',[])]
            self.snapshot = json.dumps(dict(plans=plans,news=news,tasks=tasks,
                theme=data.get('theme','Nebula'),stamp=stamp,date=datetime.now().strftime('%A, %d %B'))).encode()
            self.stop_event.wait(12)

    def close(self):
        self.stop_event.set()
        self.token = secrets.token_urlsafe(32)
        if self.process and self.process.poll() is None:
            self.process.terminate()
        self.server.shutdown()
        self.server.server_close()


class PhonePanel:
    def __init__(self,root):
        self.root = root
        self.session = self.window = None

    def stop(self):
        if self.session:
            self.session.close()
            self.session = None
        if self.window and self.window.winfo_exists():
            self.window.destroy()
        self.window = None

    def show(self,parent=None,start=False):
        import qrcode
        if self.window and self.window.winfo_exists():
            self.window.lift()
            return
        w = self.window = tk.Toplevel(parent or self.root)
        w.title('Orbit  /  iPhone')
        w.configure(bg='#171526')
        w.attributes('-topmost',True)
        def label(value,size=12):
            item = tk.Label(w,text=value,wraplength=430,bg='#171526',fg='#efeaff',font=('Segoe UI',size))
            item.pack(padx=22,pady=6)
            return item
        label('Orbit on iPhone',20)
        label('Read-only access to your schedule, tasks and headlines through localhost.run. Keep this QR link private.')
        note = label('Sharing is off.')
        image = label('')
        def hide():
            self.window = None
            w.destroy()
        def refresh():
            if self.window!=w or not self.session:
                return
            active = self.session
            note.configure(text=active.status)
            if active.verified and active.url and getattr(image,'address',None)!=active.url:
                code = qrcode.QRCode(box_size=6,border=4)
                code.add_data(active.url+'/#'+active.token)
                image.photo = ImageTk.PhotoImage(code.make_image().convert('RGB'))
                image.address = active.url
                image.configure(image=image.photo)
                w.title('Orbit  /  iPhone  /  Link verified')
            if not active.url or not active.verified:
                w.title('Orbit  /  iPhone')
                image.configure(image='')
                image.photo = None
                image.address = None
            w.after(1000,refresh)
        def begin():
            if not self.session:
                self.session = Companion()
                self.session.start()
            button.configure(text='Stop sharing',command=self.stop)
            refresh()
        label('Scan with Camera. In Safari, tap Share then Add to Home Screen. Keep Orbit running. Restarting sharing changes the link.',10)
        button = tk.Button(w,text='Start sharing',command=begin,padx=15,pady=5,bg='#c0a0ff',relief='flat')
        button.pack(pady=6)
        tk.Button(w,text='Close window',command=hide,relief='flat',padx=12).pack(pady=10)
        w.protocol('WM_DELETE_WINDOW',hide)
        w.bind('<Escape>',lambda e:hide())
        if start or self.session:
            begin()
