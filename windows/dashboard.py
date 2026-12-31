"""Orbit's on-demand Windows dashboard."""
import math
import time
import threading
import json
import tkinter as tk
from tkinter import simpledialog, messagebox
from datetime import datetime
import webbrowser
import random
import textwrap

import online
import brain
import services

THEMES = {
    'Nebula': ('#0d0c16','#181625','#302944','#c0a0ff','#7654fa','#70dfeb','#f6f4ff','#a7a3bb'),
    'Tide': ('#07151a','#0e222b','#223f4d','#64e7d7','#188cc9','#bbffc8','#eeffff','#90b4bc'),
    'Ember': ('#181010','#251918','#47312c','#ffb586','#ef6249','#ffda91','#fff7ee','#c6aba5'),
}
FILE = services.ROOT/'dashboard.json'


_GRID = [(math.cos(a),math.sin(a),math.cos(3*a),math.sin(3*a),math.cos(5*a),math.sin(5*a))
         for a in (math.tau*i/80 for i in range(81))]


class Dashboard:
    def __init__(self, root, post, worker, status, muted, toggle, settings, dispatch):
        self.root, self.post, self.worker = root, post, worker
        self.status, self.muted, self.toggle = status, muted, toggle
        self.settings, self.dispatch = settings, dispatch
        self.win = None
        self.chat = brain.Conversation()
        self.tasks, self.theme = [], 'Nebula'
        try:
            data = json.loads(FILE.read_text(encoding='utf8'))
            self.tasks = data['tasks']
            if data['theme'] in THEMES:
                self.theme = data['theme']
        except (OSError,ValueError,KeyError,TypeError):
            pass
        self.rows, self.agenda, self.reply = [], 'Checking calendar...', ''
        self.feed_note = 'Updating...'
        self.busy = False
        self.query = tk.StringVar(master=root)
        self.day = 'today'
        self.offset = 0
        self.history = []
        self.sources = []
        self.loading = False
        self.check_reminders()

    def save(self):
        tmp = FILE.with_suffix('.tmp')
        tmp.write_text(json.dumps(dict(theme=self.theme,tasks=self.tasks)),encoding='utf8')
        tmp.replace(FILE)

    def check_reminders(self):
        now = datetime.now().strftime('%Y-%m-%d %H:%M')
        due = [t for t in self.tasks if not t['done'] and t.get('alarm') and t['alarm']<=now]
        if due:
            for t in due:
                t['alarm'] = ''
            self.save()
            self.draw()
            messagebox.showinfo('Orbit reminder','\n'.join(t['name'] for t in due),parent=self.win or self.root)
        self.root.after(20000,self.check_reminders)

    def open(self):
        if self.win:
            self.win.lift()
            return
        w = self.win = tk.Toplevel(self.root)
        w.title('Orbit  /  Dashboard')
        w.configure(bg=THEMES[self.theme][0])
        w.attributes('-fullscreen',True)
        self.root.attributes('-topmost',False)
        w.protocol('WM_DELETE_WINDOW',self.close)
        w.bind('<Escape>',lambda e:self.close())
        self.c = tk.Canvas(w,highlightthickness=0)
        self.c.pack(fill='both',expand=True)
        self.entry = tk.Entry(w,textvariable=self.query,bd=0,relief='flat')
        self.entry.bind('<Return>',lambda e:self.ask())
        w.update_idletasks()
        self.phase=self.energy=0
        self.gaze=(0,0)
        self.last_frame=time.monotonic()
        self.draw()
        self.animate()
        self.tick()
        self.refresh()
        w.lift()
        self.entry.focus_set()

    def close(self):
        if self.win:
            self.win.destroy()
            self.win = None
            self.root.attributes('-topmost',True)

    def animate(self):
        if not self.win:
            return
        now=time.monotonic()
        elapsed=min(.1,now-self.last_frame)
        self.last_frame=now
        delay=300
        if self.win.winfo_viewable():
            self.paint_core(elapsed)
            delay=160 if self.muted.is_set() and not self.busy else (33 if self.energy>.2 else 50)
        self.win.after(delay,self.animate)

    def paint_core(self,dt):
        c=self.c
        x,y,k,tracks,satellites,mesh,eye,bars=self.core
        state='Thinking' if self.busy else 'Muted' if self.muted.is_set() else self.status.get()
        working=state in ('Thinking','Working','Looking up')
        speaking=state=='Speaking'
        listening=state=='Listening'
        quiet=state=='Muted'
        target=1 if speaking else .83 if working else .55 if listening else 0
        self.energy+=(target-self.energy)*(1-math.exp(-dt*7))
        e=self.energy
        self.phase+=dt*(.18 if quiet else .85+1.8*e)
        t=self.phase
        pulse=math.sin(t*2.2)
        for arc,speed,offset in tracks:
            c.itemconfigure(arc,start=(offset+speed*t*42)%360)
        for obj,r,speed in zip(satellites,(155,175),(1,-.62)):
            a=-math.radians(r+63+speed*t*42)
            u,v=x+k*r*math.cos(a),y+k*r*math.sin(a)
            c.coords(obj,u-3*k,v-3*k,u+3*k,v+3*k)

        # Interlaced ribbons share a polar grid and reuse their canvas objects.
        for i,obj in enumerate(mesh):
            layer=i//12
            f=i%12/11
            a=(1 if layer else -1)*t+f*2.8
            b=2*t+f*3.1+layer*math.pi
            base=88+26*f+4*pulse+5*e
            m,n=(15+4*e)*math.cos(a),(15+4*e)*math.sin(a)
            q,w=8*math.cos(b),8*math.sin(b)
            pts=[]
            for u,v,h,j,l,z in _GRID:
                r=k*(base+m*h+n*j+q*l+w*z)
                pts.extend((x+r*u,y+r*v))
            c.coords(obj,*pts)

        dx,dy=self.gaze
        px,py=c.winfo_pointerxy()
        aim=0 if quiet or working or speaking or listening else 10*k
        ease=1-math.exp(-dt*6)
        dx+=(aim*math.tanh((px-c.winfo_rootx()-x)/(300*k))-dx)*ease
        dy+=(aim*math.tanh((py-c.winfo_rooty()-y)/(300*k))-dy)*ease
        self.gaze=dx,dy
        for i,obj in enumerate(eye):
            r=k*((42-i*2.4) if i<14 else (10,7,3)[i-14])*(.72 if quiet else 1+.055*pulse+.12*e)
            u,v=x+dx*i/16,y+dy*i/16
            c.coords(obj,u-r,v-r,u+r,v+r)
        for i,obj in enumerate(bars):
            u=x+(i-6)*5*k
            h=k*(3+21*(.5+.5*math.sin(6*t+i*.9))*math.sin((i+1)*math.pi/14))
            c.coords(obj,u,y-h,u,y+h)
            c.itemconfigure(obj,state='normal' if speaking else 'hidden')

    def tick(self):
        if not self.win:
            return
        self.c.itemconfigure('clock',text=datetime.now().strftime('%I:%M %p').lstrip('0'))
        self.c.itemconfigure('status',text='MIC OFF' if self.muted.is_set() else self.status.get().upper())
        self.win.after(900,self.tick)

    def refresh(self):
        if self.loading:
            return
        self.loading = True
        self.feed_note = 'Updating...'
        self.rows = []
        self.draw()
        def load():
            try:
                rows = online.headlines()
                note = ('Your briefing' if ' | ' in rows[0][1] else 'General news')+'   /   '+datetime.now().strftime('%H:%M') if rows else 'No recent matches'
            except Exception:
                rows, note = [], 'Offline  /  Retry'
            self.post(self.feed_ready,rows,note)
        self.worker(load)
        self.schedule(self.day)

    def feed_ready(self,rows,note):
        self.rows,self.feed_note,self.loading = rows,note,False
        self.draw()

    def schedule(self,day):
        self.day = day
        self.agenda = 'Checking calendar...'
        self.draw()
        def load():
            try:
                answer = services.plan(day=day)
            except Exception:
                answer = 'Calendar unavailable. Check Connections.'
            self.post(self.agenda_ready,day,answer)
        self.worker(load)

    def agenda_ready(self,day,text):
        if self.day == day:
            self.agenda = text
            self.draw()

    def change_theme(self,name):
        self.theme = name
        self.save()
        self.draw()

    def add(self):
        value = simpledialog.askstring('Add a task','Task name (optional reminder today, e.g. Call Sam @18:30)',parent=self.win)
        if not value or not value.strip():
            return
        name, mark, clock = value.strip().rpartition(' @')
        alarm = ''
        if mark:
            try:
                target = datetime.strptime(clock,'%H:%M').time()
                at = datetime.combine(datetime.now().date(),target)
                if at <= datetime.now() or not name.strip():
                    raise ValueError()
                alarm = at.strftime('%Y-%m-%d %H:%M')
            except ValueError:
                messagebox.showinfo('Reminder','Enter a future time today in 24-hour format.',parent=self.win)
                return
        self.tasks.insert(0,dict(name=(name if mark else value).strip()[:130],alarm=alarm,done=False))
        self.offset = 0
        self.save()
        self.draw()

    def task(self,t,remove=False):
        if remove:
            self.tasks.remove(t)
        else:
            t['done'] = not t['done']
        self.offset = min(self.offset,max(0,len(self.tasks)-4))
        self.save()
        self.draw()

    def scroll(self,d):
        self.offset = max(0,min(self.offset+d,len(self.tasks)-4))
        self.draw()

    def ask(self):
        prompt = self.query.get().strip()
        if self.busy or not prompt:
            return
        self.query.set('')
        self.busy = True
        self.reply = 'Working...'
        self.draw()
        def job():
            links = []
            try:
                cmd,data = brain.route(prompt)
                if cmd=='laptop':
                    answer = self.dispatch(data)
                    if data[0]=='screen':
                        self.post(self.private_screen,answer)
                        return
                elif cmd=='talk':
                    answer = self.chat.answer(data)
                elif cmd=='search':
                    import research
                    answer,links = research.answer(data)
                elif cmd in ('news','weather','wiki'):
                    answer = online.answer(cmd,data)
                elif cmd=='plan':
                    answer = services.plan(day=data)
                elif cmd in ('chat','chrome','gmail','mail','mute'):
                    answer = self.dispatch(cmd) or 'Microphone muted.'
                elif cmd=='event':
                    answer = self.typed_event(data)
                else:
                    answer = 'Try a news topic, a weather request or a question about your schedule.'
            except Exception:
                answer = 'That request failed. Check your connection and try again.'
            self.post(self.answered,prompt,answer,links)
        self.worker(job)

    def typed_event(self,data):
        from speech import event_dialog
        if not services.can_create_event():
            return 'Reconnect Google Calendar in Orbit settings to add events.'
        window = self.win
        def ask(question):
            done = threading.Event()
            result = ['']
            def show():
                try:
                    if not window or self.win is not window:
                        return
                    suffix = ' Say confirm event, or cancel.'
                    if question.endswith(suffix):
                        if messagebox.askyesno('Add to Google Calendar?',
                                question.removesuffix(suffix),parent=window,default='no'):
                            result[0] = 'confirm event'
                    else:
                        result[0] = (simpledialog.askstring('New meeting',
                            question.replace('Say ', 'Enter '),parent=window) or '').strip()
                finally:
                    done.set()
            self.post(show)
            done.wait()
            return result[0]
        # A typed request uses the explicit confirmation dialog even with the mic off.
        return event_dialog(ask,services.create_event,threading.Event(),data)

    def private_screen(self,answer):
        self.busy=False
        self.reply='Screen reading complete.'
        self.draw()
        if self.win:
            self.details('Local screen reading',answer)

    def answered(self,prompt,answer,links):
        self.sources = links
        self.busy = False
        self.reply = answer
        self.history = (self.history+[(prompt,answer)])[-6:]
        self.draw()
        if self.win and answer == 'Added to your Google calendar.':
            self.schedule(self.day)

    def details(self,title,text):
        w = tk.Toplevel(self.win)
        w.title(title)
        w.geometry('620x440')
        bg,panel,_,accent,_,_,ink,_ = THEMES[self.theme]
        w.configure(bg=bg)
        tk.Button(w,text='Close',command=w.destroy,bg=accent,fg=bg,relief='flat',padx=20).pack(side='bottom',pady=12)
        box = tk.Text(w,bg=panel,fg=ink,wrap='word',font=('Segoe UI',12),padx=24,pady=18,relief='flat')
        box.pack(fill='both',expand=True)
        box.insert('1.0',text)
        box.configure(state='disabled')
        w.bind('<Escape>',lambda e:w.destroy())
        w.transient(self.win)
        w.focus_set()

    def draw(self):
        if not self.win:
            return
        c = self.c
        c.delete('all')
        bg,panel,line,accent,deep,glow,ink,sub = THEMES[self.theme]
        c.configure(bg=bg,cursor='')
        width,height = c.winfo_width(),c.winfo_height()
        k = min(width/1440,height/870)
        ox,oy = (width-1440*k)/2,(height-870*k)/2
        def x(a): return ox+a*k
        def y(b): return oy+b*k
        def font(size,bold=False):
            return ('Segoe UI',-max(10,round(size*k)),'bold' if bold else 'normal')
        def text(a,b,s,size=15,color=ink,bold=False,anchor='w',tag=''):
            return c.create_text(x(a),y(b),text=s,anchor=anchor,font=font(size,bold),fill=color,tags=tag)
        def rule(a,b,d,e):
            c.create_line(x(a),y(b),x(d),y(e),fill=line)
        def rect(a,b,w,h,color,r=16):
            pts = [(a+r,b),(a+w-r,b),(a+w,b),(a+w,b+r),(a+w,b+h-r),(a+w,b+h),
                   (a+w-r,b+h),(a+r,b+h),(a,b+h),(a,b+h-r),(a,b+r),(a,b)]
            return c.create_polygon(*[v for i,j in pts for v in (x(i),y(j))],smooth=True,fill=color)
        def bind(item,cmd):
            c.tag_bind(item,'<Button-1>',lambda e:cmd())
            c.tag_bind(item,'<Enter>',lambda e:c.configure(cursor='hand2'))
            c.tag_bind(item,'<Leave>',lambda e:c.configure(cursor=''))
        def button(a,b,w,label,cmd,active=False):
            box = rect(a,b,w,36,accent if active else line,12)
            t = text(a+w/2,b+18,label,14,bg if active else ink,True,'center')
            for obj in [box,t]: bind(obj,cmd)
        def lines(a,b,s,limit,count,size=16):
            parts = textwrap.wrap(s,limit,max_lines=count,placeholder='...') or ['']
            return [text(a,b+i*(size+6),v,size) for i,v in enumerate(parts)]
        def dot(a,b,r,fill,outline=''):
            return c.create_oval(x(a-r),y(b-r),x(a+r),y(b+r),fill=fill,outline=outline,width=2)
        now = datetime.now()
        dot(62,52,15,'',accent)
        dot(74,43,5,glow)
        text(92,51,'O R B I T',22,ink,True)
        text(248,52,now.strftime('%A, %d %B'),16,sub)
        text(486,52,now.strftime('%I:%M %p').lstrip('0'),16,ink,True,tag='clock')
        button(619,34,112,'iPhone',lambda:self.mobile.show(self.win))
        for i,name in enumerate(THEMES):
            button(752+98*i,34,90,name,lambda n=name:self.change_theme(n),name==self.theme)
        button(1064,34,142,'Connections',self.settings)
        button(1218,34,176,'Back to orb   Esc',self.close)
        if hasattr(self,'controls'):
            bind(text(720,109,'Laptop controls   ·   Screen '+('ON' if self.controls.screen else 'OFF')+
                      '   ·   Activity history',13,accent,True,'center','laptop'),self.controls.show)
        rule(46,96,1394,96)
        rect(46,124,354,298,panel)
        text(70,163,'Agenda',24,ink,True)
        button(256,145,120,'Refresh',lambda:self.schedule(self.day))
        for i,d in enumerate(['today','tomorrow','weekend']):
            button(69+i*104,204,98,d.title(),lambda day=d:self.schedule(day),self.day==d)
        rule(70,259,375,259)
        for obj in lines(70,292,self.agenda.removeprefix('Your schedule. '),32,4):
            bind(obj,lambda:self.details('Agenda',self.agenda))
        bind(text(70,392,'View schedule   >',15,accent,True),lambda:self.details('Agenda',self.agenda))
        rect(46,440,354,300,panel)
        text(70,478,'Tasks',24,ink,True)
        button(287,460,88,'+  Add',self.add,True)
        if not self.tasks:
            text(70,548,'Your list is clear.',18,ink)
            text(70,582,'Add a task or a timed reminder.',15,sub)
        for i,t in enumerate(self.tasks[self.offset:self.offset+4]):
            b = 532+i*44
            rule(70,b-22,375,b-22)
            bind(dot(80,b,8,accent if t['done'] else '',accent),lambda task=t:self.task(task))
            name = (t['alarm'][-5:]+'  ' if t['alarm'] else '')+t['name']
            bind(text(100,b,textwrap.shorten(name,26,placeholder='...'),15,sub if t['done'] else ink),
                 lambda task=t:self.details('Task',task['name']+'\n'+task['alarm']))
            bind(text(356,b,'x',16,sub),lambda task=t:self.task(task,True))
        text(70,707,f"{sum(t['done'] for t in self.tasks)} of {len(self.tasks)} complete",14,sub)
        if len(self.tasks)>4:
            button(260,687,48,'<',lambda:self.scroll(-4))
            button(321,687,48,'>',lambda:self.scroll(4))
        rect(1040,124,354,616,panel)
        text(1064,163,'Headlines',24,ink,True)
        button(1281,145,88,'Refresh',self.refresh)
        text(1064,204,self.feed_note,13,sub)
        rule(1064,227,1370,227)
        for i,(title,source,url,stamp) in enumerate(self.rows[:5]):
            b=251+i*98
            link=lambda u=url:webbrowser.open(u)
            bind(text(1064,b,source[:25]+'   /   '+stamp.strftime('%d %b  %H:%M'),13,accent,True),link)
            for obj in lines(1064,b+27,title,32,2,15):
                bind(obj,link)
            if i<4: rule(1064,b+73,1370,b+73)

        def mix(u,v,f):
            return '#'+''.join(f'{round(int(u[j:j+2],16)*(1-f)+int(v[j:j+2],16)*f):02x}' for j in (1,3,5))
        cx,cy=720,320
        for r in range(195,0,-3):
            dot(cx,cy,r,mix(bg,deep,.5*(1-r/195)**1.5))
        rng=random.Random(6)
        for _ in range(100):
            a,b=rng.uniform(433,1007),rng.uniform(140,490)
            dot(a,b,rng.uniform(.5,1.4),mix(bg,accent,rng.uniform(.15,.85)))
        def polar(r,a):
            return x(cx+r*math.cos(a)),y(cy+r*math.sin(a))
        for i in range(96):
            a=math.tau*i/96
            major=i%8==0
            c.create_line(*polar(183 if major else 187,a),*polar(191,a),
                          fill=mix(bg,accent,.76 if major else .32),width=2 if major else 1)
        tracks=[]
        for r,speed,colour in [(155,1,accent),(175,-.62,glow),(53,-1.4,deep)]:
            dot(cx,cy,r,'',mix(bg,deep,.28))
            for i,extent in enumerate((63,18,34)):
                arc=c.create_arc(x(cx-r),y(cy-r),x(cx+r),y(cy+r),style=tk.ARC,
                                 extent=extent,outline=colour if not i else mix(bg,colour,.5),
                                 width=max(1,k*(2.5 if not i else 1.5)))
                tracks.append((arc,speed,120*i+r))
        satellites=[dot(cx,cy,3.5,glow) for _ in range(2)]
        mesh=[c.create_line(0,0,1,1,width=max(1,k),fill=mix(deep,glow if i<12 else accent,
              .18+.8*math.sin(math.pi*(i%12)/12)**2)) for i in range(24)]
        eye=[dot(cx,cy,1,mix(bg,deep,.28+.72*(i/13)**2)) for i in range(14)]
        eye.extend([dot(cx,cy,1,accent),dot(cx,cy,1,glow),dot(cx,cy,1,ink)])
        bars=[c.create_line(0,0,1,1,fill=glow,width=max(1,2*k),capstyle=tk.ROUND) for _ in range(13)]
        self.core=(x(cx),y(cy),k,tracks,satellites,mesh,eye,bars)
        self.paint_core(0)
        text(720,533,'Good '+('morning' if now.hour<12 else 'afternoon' if now.hour<18 else 'evening')+'.',33,ink,True,'center')
        if self.reply:
            for i,row in enumerate(textwrap.wrap(self.reply,57,max_lines=3,placeholder='...')):
                bind(text(720,585+i*24,row,17,ink,False,'center'),lambda:self.details('Orbit',self.reply))
        else:
            text(720,590,'“Hey Orbit, what’s in the news today?”',19,sub,False,'center')
            text(720,628,'Ask by voice or type below.',15,sub,False,'center')
        if self.sources and not self.busy:
            for i,(domain,url) in enumerate(self.sources):
                bind(text(720+170*(i-(len(self.sources)-1)/2),656,domain[:20],13,accent,True,'center'),lambda u=url:webbrowser.open(u))
        text(720,677,'MIC OFF' if self.muted.is_set() else self.status.get().upper(),13,glow,True,'center','status')
        button(450,704,152,'Enable mic' if self.muted.is_set() else 'Mute mic',self.switch)
        button(612,704,160,'Recent replies',lambda:self.details('This session','\n\n'.join(q+'\n'+a for q,a in reversed(self.history)) or 'No typed requests yet.'))
        button(782,704,99,'Chrome',lambda:self.worker(lambda:self.dispatch('chrome')))
        button(891,704,99,'ChatGPT',lambda:self.worker(lambda:self.dispatch('chat')))
        rect(46,769,1348,74,line,21)
        text(70,806,'Ask Orbit',18,accent,True)
        self.entry.configure(bg=line,fg=ink,insertbackground=ink,font=font(18))
        self.entry.place(x=x(200),y=y(784),width=1020*k,height=44*k)
        button(1252,788,116,'Wait' if self.busy else 'Ask   >',self.ask,True)

    def switch(self):
        self.toggle()
        if self.muted.is_set():
            self.chat.history.clear()
        self.draw()
