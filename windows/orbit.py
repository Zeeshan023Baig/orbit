import sys, ctypes, json, math, os, queue, threading, webbrowser
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from PIL import Image, ImageDraw, ImageTk
import services as svc
from dashboard import Dashboard
from phone import PhonePanel
import eleven_voice
import laptop

mutex=ctypes.windll.kernel32.CreateMutexW(None,False,'Local\\OrbitAssistant_v1')
if ctypes.windll.kernel32.GetLastError()==183:
    raise SystemExit
ctypes.windll.user32.SetProcessDPIAware()
root=tk.Tk()
root.title('Orbit')
root.overrideredirect(True)
key='#010102'
root.attributes('-topmost',True,'-transparentcolor',key)
root.geometry(f'156x185+{root.winfo_screenwidth()-190}+{max(40,root.winfo_screenheight()-305)}')
canvas=tk.Canvas(root,bg=key,highlightthickness=0)
canvas.pack(fill='both',expand=True)
flag=svc.ROOT/'muted'
muted=threading.Event()
if flag.exists():
    muted.set()
updates=queue.Queue()
status=tk.StringVar(value='Loading')
phase=0
panel=None


def post(fn,*args):
    updates.put((fn,args))


def pump():
    while not updates.empty():
        fn,args=updates.get()
        try:
            fn(*args)
        except tk.TclError:
            pass
    root.after(80,pump)


def worker(fn):
    threading.Thread(target=fn,daemon=True).start()


def toggle():
    if muted.is_set():
        flag.unlink(missing_ok=True)
        muted.clear()
        status.set('Starting')
    else:
        muted.set()
        flag.touch()


def dispatch(cmd):
    if isinstance(cmd,tuple):
        return controls.run(cmd)
    if cmd in ('chrome','chat','gmail','plan','mail','dashboard','mute'):
        controls.log('Request • '+cmd)
    if cmd=='dashboard':
        post(dashboard.open)
        return 'Opening your dashboard.'
    if cmd in ('chrome','chat'):
        return svc.launch(cmd)
    if cmd=='gmail':
        webbrowser.open('https://mail.google.com/')
        return 'Opening Gmail.'
    if cmd=='mute':
        if not muted.is_set():
            post(toggle)
        return ''
    if cmd=='mail':
        post(settings,1)
        return 'Review your messages on screen.'
    if cmd=='plan':
        try:
            return svc.plan()
        except Exception:
            return 'I could not read your calendar. Check your connection and Orbit settings.'
    return 'Try add an event, open Chrome, open Chat GPT, clean up mail, or read my day.'


def start():
    try:
        from speech import Voice
        voice=Voice()
        (svc.ROOT/'ready.txt').write_text(str(os.getpid()))
        def report(value):
            post(status.set,value)
            if value in ('Ready','Mic error') and not (svc.ROOT/'mic-status.txt').exists():
                (svc.ROOT/'mic-status.txt').write_text(value)
        report('Muted' if muted.is_set() else 'Starting')
        voice.listen(muted,report,dispatch)
    except Exception as exc:
        (svc.ROOT/'error.txt').write_text(type(exc).__name__)
        post(status.set,'Setup error')


def settings(tab=3):
    global panel
    if panel and panel.winfo_exists():
        panel.lift()
        panel.tabs.select(tab)
        return
    panel=w=tk.Toplevel(root)
    w.title('Orbit  /  Connections')
    w.geometry('770x490')
    w.attributes('-topmost',True)
    tabs=w.tabs=ttk.Notebook(w)
    tabs.pack(fill='both',expand=True,padx=16,pady=12)
    cal,mail,help_tab,google,audio=[ttk.Frame(tabs,padding=16) for _ in range(5)]
    for frame,name in zip((cal,mail,help_tab,google,audio),('Apple Calendar','Gmail cleanup','Commands','Google Calendar','Voice')):
        tabs.add(frame,text=name)
    tabs.select(tab)
    info=tk.StringVar(value='Credentials are saved in Windows Credential Manager.')
    ttk.Label(w,textvariable=info,wraplength=710).pack(pady=6)
    def run(task,done,error):
        info.set('Working…')
        def job():
            try:
                result=task()
                if w.winfo_exists():
                    post(done,result)
            except Exception:
                post(info.set,error)
        worker(job)
    def forget(slot):
        if svc.vault.get_password(svc.SERVICE,slot):
            svc.vault.delete_password(svc.SERVICE,slot)
        info.set('Local credential removed. Revoke access in your account settings if needed.')
    def label(parent,text):
        ttk.Label(parent,text=text,wraplength=690,justify='left').pack(anchor='w',pady=6)
    def button(parent,title,fn):
        ttk.Button(parent,text=title,command=fn).pack(anchor='w',pady=4)
    label(audio,'George  /  ElevenLabs  /  British English')
    label(audio,'News, weather, Wikipedia and routine prompts use free credits. Calendar and email speech stays local. Cloud speech for Qwen replies is optional. If the service is unavailable, Orbit uses the local voice.')
    label(audio,'Use a free-plan key with User and Text to Speech access. Connecting tests a short greeting using free credits.')
    button(audio,'Open ElevenLabs keys',lambda:webbrowser.open('https://elevenlabs.io/app/developers/api-keys'))
    api=ttk.Entry(audio,width=50,show='*')
    api.pack(anchor='w',pady=7)
    def link_voice():
        secret=api.get().strip()
        api.delete(0,'end')
        run(lambda:eleven_voice.connect(secret),info.set,'Check the free plan, credits, User and Text to Speech permissions. Local voice remains available.')
    button(audio,'Connect George',link_voice)
    chat_audio=tk.BooleanVar(value=eleven_voice.CHAT_OPT_IN.exists())
    def chat_policy():
        if chat_audio.get():
            eleven_voice.CHAT_OPT_IN.touch()
        else:
            eleven_voice.CHAT_OPT_IN.unlink(missing_ok=True)
    ttk.Checkbutton(audio,text='Also send Qwen reply text to ElevenLabs for speech (uses free credits)',
                    variable=chat_audio,command=chat_policy).pack(anchor='w',pady=5)
    def local_voice():
        chat_audio.set(False)
        chat_policy()
        forget(eleven_voice.SLOT)
    button(audio,'Use local voice only',local_voice)
    if svc.vault.get_password(svc.SERVICE,eleven_voice.SLOT):
        info.set('ElevenLabs key stored. Local speech is available as a fallback.')
    label(google,'Read the rest of today on your primary Google calendar. Google takes priority over iCloud when connected.')
    label(google,'Connect Gmail first, then sign in with the same account. Say Hey Orbit, add an event. Confirm the details by saying confirm event.')
    button(google,'Connect Google Calendar',lambda:run(svc.connect_google_calendar,info.set,'Check Gmail setup and approve both calendar permissions for the same account.'))
    button(google,'Check calendar',lambda:run(lambda:svc.plan(google_only=True),info.set,'Check your network or reconnect Google Calendar.'))
    button(google,'Forget Google Calendar',lambda:forget('google_calendar'))
    label(cal,'Read today’s remaining iCloud events. Calendars hosted by Google or Exchange are separate.')
    button(cal,'Open Apple Account',lambda:webbrowser.open('https://account.apple.com/'))
    label(cal,'Apple Account sign-in ID • Email or phone with country code')
    user=ttk.Entry(cal,width=52)
    user.pack(anchor='w')
    previous=svc.vault.get_password(svc.SERVICE,'calendar')
    if '--calendar-setup' in sys.argv:
        user.insert(0,os.environ.pop('ORBIT_SETUP_ID',''))
    elif previous:
        user.insert(0,json.loads(previous)[0])
    label(cal,'App-specific password only • Generate under Sign-In and Security → App-Specific Passwords')
    password=ttk.Entry(cal,width=52,show='*')
    password.pack(anchor='w')
    def save():
        try:
            identity=svc.apple_login(user.get())
        except ValueError as exc:
            info.set(str(exc))
            return
        if not password.get():
            info.set('Enter the app-specific password generated by Apple.')
            return
        secret=password.get().strip()
        password.delete(0,'end')
        run(lambda:svc.check_calendar(identity,secret),info.set,'Could not save the verified login.')
    button(cal,'Test and save',save)
    button(cal,'Check saved calendar',lambda:run(svc.check_calendar,info.set,'Calendar check failed.'))
    button(cal,'Forget calendar login',lambda:forget('calendar'))
    label(mail,'Use your Google desktop OAuth client JSON. Access includes reading and modifying Gmail. Review up to 10 inbox messages per search.')
    def connect():
        path=filedialog.askopenfilename(parent=w,filetypes=[('Google desktop credentials','*.json')])
        if path:
            w.attributes('-topmost',False)
            run(lambda:svc.connect_mail(path),lambda email:info.set('Connected '+email),'Google sign-in failed. Check the OAuth desktop client and test user.')
    bar=ttk.Frame(mail)
    bar.pack(fill='x')
    for name,fn in [('Connect Gmail',connect),('Forget Gmail',lambda:forget('gmail')),('Google Cloud',lambda:webbrowser.open('https://console.cloud.google.com/'))]:
        ttk.Button(bar,text=name,command=fn).pack(side='left',padx=3)
    query=ttk.Entry(mail)
    query.insert(0,'category:promotions older_than:30d')
    query.pack(fill='x',pady=6)
    rows=tk.Listbox(mail,selectmode='extended',height=9,exportselection=False)
    data=[]
    def show(result):
        account,items=result
        rows.delete(0,'end')
        data.clear()
        data.extend((account,items))
        for _,label_text in items:
            rows.insert('end',label_text)
        info.set(f'{account} • {len(items)} results. Ctrl-click to select several.')
    def find():
        term=query.get().strip()
        if term:
            show(('',[]))
            run(lambda:svc.preview(term),show,'Connect Gmail or check your search and network.')
    button(mail,'Preview inbox matches',find)
    rows.pack(fill='x')
    scroll=ttk.Scrollbar(mail,orient='horizontal',command=rows.xview)
    rows.config(xscrollcommand=scroll.set)
    scroll.pack(fill='x')
    def remove():
        if not data or not rows.curselection():
            return
        account,items=data
        chosen=[items[i] for i in rows.curselection()]
        if messagebox.askyesno('Move to Gmail Trash?',account+'\n\n'+'\n'.join(x[1][:95] for x in chosen)+f'\n\nMove these {len(chosen)} messages to Trash?',parent=w,default='no'):
            show(('',[]))
            run(lambda:svc.trash(account,[x[0] for x in chosen]),info.set,'Could not verify all moves. Check Gmail before retrying.')
    button(mail,'Move selected to Trash…',remove)
    label(help_tab,'Double-click the orb for Dashboard. Try latest news, weather in Chennai, look up Mars or search the web for a topic.')
    label(help_tab,'Local Qwen chat: try Hey Orbit, explain a solar eclipse. Start each follow-up with Hey Orbit. Chat pauses when memory is low or the GPU is busy.')
    label(help_tab,'Try What am I doing this weekend? Or Schedule a gym session tomorrow at six PM for an hour.')
    label(help_tab,'Say “Hey Orbit” followed by a command in the same sentence, or pause until Listening appears.')
    label(help_tab,'Open Chrome    •    Open Chat GPT    •    Open Gmail\nWhat’s my plan?    •    Read my day    •    Clean up mail    •    Mute microphone')
    label(help_tab,'Drag the orb to move it. Click MIC to mute or resume. Right-click for settings or exit. The mic closes while muted. No recordings or transcripts are saved.')
    label(help_tab,'Say Add an event, then give a title, day and time, and duration. Say confirm event to save. Voice detection happens locally. Siri and the Windows app operate separately.')
    button(help_tab,'Exit Orbit',root.destroy)


dashboard=Dashboard(root,post,worker,status,muted,toggle,settings,dispatch)
controls=dashboard.controls=laptop.Controls(root,post,worker,muted)
import pocket
mobile=pocket.Pocket(root) if pocket.credentials() else PhonePanel(root)
dashboard.mobile=mobile


def frame(active):
    image=Image.new('RGB',(240,240),key)
    draw=ImageDraw.Draw(image)
    for r in range(110,0,-1):
        t=1-r/110
        color=(int(34+138*t),int(15+85*t),int(65+186*t)) if active else (43,39,57)
        draw.ellipse((120-r,120-r,120+r,120+r),fill=color)
    for i in range(10):
        draw.ellipse((27+i,63-i*3,213-i,177+i*3),outline=('#c8a4ff' if active else '#716d86'),width=2)
    return ImageTk.PhotoImage(image.resize((110,110),Image.Resampling.LANCZOS))


images=[frame(False),frame(True)]
orb=canvas.create_image(78,56,image=images[1])
canvas.create_rectangle(12,112,144,179,fill='#190f29',outline='#593f7d')
label_id=canvas.create_text(78,126,fill='#f3edff',font=('Segoe UI',10,'bold'))
switch=canvas.create_text(49,157,fill='#b7ffdb',font=('Segoe UI',10,'bold'),tags='mic')
canvas.create_text(120,157,text='⚙',font=('Segoe UI Symbol',15),fill='#d8bbff',tags='gear')
canvas.tag_bind('mic','<Button-1>',lambda e:toggle())
canvas.tag_bind('gear','<Button-1>',lambda e:settings())
menu=tk.Menu(root,tearoff=0)
menu.add_command(label='Dashboard',command=dashboard.open)
menu.add_command(label='Laptop controls & activity',command=controls.show)
menu.add_command(label='Pause screen awareness',command=lambda:controls.set_screen(False))
menu.add_command(label='Emergency stop',command=controls.stop)
menu.add_command(label='iPhone dashboard',command=mobile.show)
menu.add_command(label='Voice settings',command=lambda:settings(4))
menu.add_command(label='Connections',command=settings)
menu.add_command(label='Gmail cleanup',command=lambda:settings(1))
menu.add_command(label='Voice commands',command=lambda:settings(2))
menu.add_command(label='Mute / resume',command=toggle)
menu.add_command(label='Exit Orbit',command=root.destroy)
canvas.bind('<Button-3>',lambda e:menu.tk_popup(e.x_root,e.y_root))
def drag(e):
    root.geometry(f'+{max(0,e.x_root-78)}+{max(0,e.y_root-55)}')
canvas.tag_bind(orb,'<B1-Motion>',drag)
canvas.tag_bind(orb,'<Double-Button-1>',lambda e:dashboard.open())


screen_id=canvas.create_text(78,100,text='SCREEN',fill='#bbffed',font=('Segoe UI',8,'bold'))
canvas.tag_bind(screen_id,'<Button-1>',lambda e:controls.show())

def paint():
    global phase
    phase+=.23
    on=not muted.is_set()
    screen='ON' if controls.screen else 'OFF'
    canvas.itemconfig(screen_id,text='SCREEN '+screen,fill='#bbffed' if controls.screen else '#ffbbaa')
    if dashboard.win:
        dashboard.c.itemconfigure('laptop',text='Laptop controls   ·   Screen '+screen+'   ·   Activity history')
    canvas.itemconfig(orb,image=images[int(on)])
    canvas.coords(orb,78,56+(3*math.sin(phase) if on else 0))
    canvas.itemconfig(label_id,text=status.get() if on else 'Muted')
    canvas.itemconfig(switch,text='● MIC ON' if on else '○ MIC OFF',fill='#a1fbd5' if on else '#ffacba')
    root.after(90,paint)


pump()
paint()
controls.start()
worker(start)
if '--calendar' in sys.argv or '--calendar-setup' in sys.argv:
    root.after(350,settings,0)
if '--voice-setup' in sys.argv:
    root.after(350,settings,4)
if '--dashboard' in sys.argv:
    root.after(400,dashboard.open)
if '--share-phone' in sys.argv:
    root.after(1000,lambda:mobile.show(dashboard.win,start=True))
try:
    root.mainloop()
finally:
    if mobile.session:
        mobile.session.close()
