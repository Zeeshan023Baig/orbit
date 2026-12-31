"""Local, foreground-only voice navigation for Windows."""
import asyncio
import ctypes as ct
from ctypes import wintypes as wt
import os
import re
import threading
import time
import tkinter as tk

from PIL import ImageGrab

user = ct.windll.user32
user.GetForegroundWindow.restype = wt.HWND
user.WindowFromPoint.argtypes = [wt.POINT]
user.WindowFromPoint.restype = wt.HWND
user.GetAncestor.argtypes = [wt.HWND, wt.UINT]
user.GetAncestor.restype = wt.HWND
user.GetGUIThreadInfo.argtypes = [wt.DWORD, ct.c_void_p]
DIGITS = 'zero one two three four five six seven eight nine'.split()
KEYS = {'next field': (9,), 'previous field': (16,9), 'press tab': (9,),
        'next tab': (17,9), 'previous tab': (17,16,9),
        'switch window': (18,9), 'switch apps': (18,9), 'switch windows': (18,9),
        'go back': (18,37), 'go forward': (18,39), 'press escape': (27,),
        'press enter': (13,), 'press space': (32,)}
DIRECT = {'show grid','show numbers','hide grid','cancel click','cancel navigation',
          'confirm click','confirm key','scroll up','scroll down','click here',
          'double click here','right click here','reset grid'}


def parse(text):
    # The offline recognizer sometimes hears the voiced ending in "confirm".
    if text in ('confirmed click','confirmed key'):
        text=text.replace('confirmed ','confirm ')
    if text in KEYS or text in DIRECT:
        return text, ''
    match = re.fullmatch(r'(zoom(?: in)?|grid|click|double click|right click)(?: on)?(?: number)? (.{1,70})',text)
    if not match:
        return
    verb, value = match.groups()
    if value in DIGITS:
        value = str(DIGITS.index(value))
    if verb.startswith('zoom') or verb == 'grid':
        return ('zoom',value) if re.fullmatch('[1-9]',value) else None
    return verb, value


def cell(bounds, number):
    x,y,right,bottom = bounds
    row,col = divmod(number-1,3)
    def edge(a,b,i):
        return a+(b-a)*i//3
    return (edge(x,right,col),edge(y,bottom,row),
            edge(x,right,col+1),edge(y,bottom,row+1))


def centre(bounds):
    x,y,r,b = bounds
    return (x+r)//2,(y+b)//2


def target():
    hwnd = user.GetForegroundWindow()
    if not hwnd or user.IsIconic(hwnd):
        return
    pid = wt.DWORD()
    user.GetWindowThreadProcessId(hwnd,ct.byref(pid))
    if pid.value == os.getpid():
        return
    rect = wt.RECT()
    if not user.GetWindowRect(hwnd,ct.byref(rect)):
        return
    # Clip to the visible portion of the foreground window on the primary display.
    box = (max(0,rect.left),max(0,rect.top),min(user.GetSystemMetrics(0),rect.right),
           min(user.GetSystemMetrics(1),rect.bottom))
    if box[2]-box[0]>10 and box[3]-box[1]>10:
        return hwnd,pid.value,box


def cursor():
    pt = wt.POINT()
    if user.GetCursorPos(ct.byref(pt)):
        return pt.x,pt.y


def hit(window,point):
    if not point or target()!=window:
        return
    x,y,r,b = window[2]
    if not (x<=point[0]<r and y<=point[1]<b):
        return
    child = user.WindowFromPoint(wt.POINT(*point))
    if child and user.GetAncestor(child,2)==window[0]:
        return child


def focus():
    # GUITHREADINFO: size, flags, six window handles and a caret rectangle.
    class Info(ct.Structure):
        _fields_ = [('size',wt.DWORD),('flags',wt.DWORD),('handles',wt.HWND*6),('rect',wt.RECT)]
    info=Info()
    info.size=ct.sizeof(info)
    if user.GetGUIThreadInfo(0,ct.byref(info)):
        return info.handles[1]


def fingerprint(box):
    import hashlib
    return hashlib.blake2s(ImageGrab.grab(bbox=box).tobytes()).digest()


def words(text):
    return re.findall(r'\w+',text.casefold())


def matches(lines,label):
    wanted=words(label)
    if not wanted:
        return []
    found=[]
    for line in lines:
        tokens=[(token,w.bounding_rect) for w in line.words for token in words(w.text)]
        for i in range(len(tokens)-len(wanted)+1):
            part=tokens[i:i+len(wanted)]
            if [t[0] for t in part]==wanted:
                first,last=part[0][1],part[-1][1]
                found.append((int((first.x+last.x+last.width)/2),int(first.y+first.height/2)))
    return found


async def locate(box,label):
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.graphics.imaging import SoftwareBitmap,BitmapPixelFormat,BitmapAlphaMode
    from winrt.windows.storage.streams import DataWriter
    engine=OcrEngine.try_create_from_user_profile_languages()
    image=ImageGrab.grab(bbox=box)
    writer=DataWriter()
    writer.write_bytes(image.convert('RGBA').tobytes('raw','BGRA'))
    bitmap=SoftwareBitmap.create_copy_from_buffer(writer.detach_buffer(),BitmapPixelFormat.BGRA8,
        image.width,image.height,BitmapAlphaMode.IGNORE)
    try:
        result=await engine.recognize_async(bitmap)
        return [(box[0]+x,box[1]+y) for x,y in matches(result.lines,label)]
    finally:
        bitmap.close()
        writer.close()


def send_keys(keys):
    pressed=[]
    try:
        for key in keys:
            user.keybd_event(key,0,0,0)
            pressed.append(key)
    finally:
        for key in reversed(pressed):
            user.keybd_event(key,0,2,0)


class Navigator:
    def __init__(self,controls):
        self.pc=controls
        self.lock=threading.Lock()
        self.overlay=None
        self.grid=None
        self.pending=None
        self.revision=0

    def ui(self,fn):
        done=threading.Event()
        result=[]
        def show():
            try:
                if not done.is_set():
                    fn()
                    result.append(True)
            finally:
                done.set()
        self.pc.post(show)
        if not done.wait(3) or not result:
            done.set()
            raise RuntimeError('Overlay unavailable')

    def hide(self):
        if self.overlay:
            self.overlay.destroy()
            self.overlay=None

    def draw(self,box,point=None,caption=''):
        self.hide()
        left,top,right,bottom=box
        width,height=right-left,bottom-top
        # One non-activating click-through overlay. No global input hooks.
        w=self.overlay=tk.Toplevel(self.pc.root)
        w.withdraw()
        w.overrideredirect(True)
        w.geometry(f'{width}x{height}+{left}+{top}')
        key='#010203'
        w.attributes('-transparentcolor',key)
        c=tk.Canvas(w,bg=key,highlightthickness=0)
        c.pack(fill='both',expand=True)
        if not caption:
            for i in range(1,10):
                bounds=cell((0,0,width,height),i)
                x,y=centre(bounds)
                c.create_rectangle(*bounds,outline='#57e7e0',width=2)
                c.create_oval(x-13,y-13,x+13,y+13,fill='#192442',outline='#57e7e0')
                c.create_text(x,y,text=str(i),fill='white',font=('Segoe UI',12,'bold'))
        else:
            y=height-19 if point and point[1]-top<height/2 else 19
            c.create_rectangle(0,y-17,width,y+17,fill='#321d52',outline='#c6aaff')
            c.create_text(width//2,y,text=caption,fill='white',font=('Segoe UI',10,'bold'))
            if point:
                x,y=point[0]-left,point[1]-top
                for radius,color in ((20,'#16102b'),(17,'#ffcd69')):
                    c.create_oval(x-radius,y-radius,x+radius,y+radius,outline=color,width=3)
        w.update_idletasks()
        hwnd=wt.HWND(user.GetAncestor(w.winfo_id(),2))
        style=user.GetWindowLongW(hwnd,-20)
        user.SetWindowLongW(hwnd,-20,style|0x08000000|0x20|0x80000|0x80)
        w.deiconify()
        user.SetWindowPos(hwnd,wt.HWND(-1),left,top,width,height,0x0010|0x0040)
        w.update_idletasks()

    def reset(self):
        self.revision+=1
        self.pending=self.grid=None
        self.ui(self.hide)

    def monitor(self,window,until):
        revision=self.revision
        def check():
            if self.revision!=revision:
                return
            if time.monotonic()>until or target()!=window or self.pc.muted.is_set() or not self.pc.screen:
                self.revision+=1
                self.pending=self.grid=None
                self.hide()
            else:
                self.pc.root.after(200,check)
        self.pc.post(check)

    def run(self,verb,label):
        if not self.lock.acquire(False):
            return 'Navigation is busy.'
        try:
            return self.command(verb,label)
        except Exception:
            self.reset()
            return 'Navigation stopped. Try the grid in a standard Windows app.'
        finally:
            self.lock.release()

    def command(self,verb,label):
        pending,grid=self.pending,self.grid
        self.reset()
        if verb in ('cancel click','cancel navigation','hide grid'):
            return 'Cancelled.'
        window=target()
        if not window:
            return 'Bring the app you want to control to the front, then ask by voice.'
        if not self.pc.hotkey.is_set() or self.pc.muted.is_set():
            return 'Voice navigation is paused.'
        if any(user.GetAsyncKeyState(k)&0x8000 for k in (1,2,16,17,18,91,92)):
            return 'Release the mouse buttons and modifier keys first.'
        if verb in ('scroll up','scroll down'):
            if not hit(window,cursor()):
                return 'Move the pointer over the active app first.'
            user.mouse_event(0x0800,0,0,360 if verb=='scroll up' else -360,0)
            return 'Scrolled.'
        if verb in KEYS and verb not in ('press enter','press space'):
            if target()!=window:
                return 'Window changed.'
            send_keys(KEYS[verb])
            return 'Done.'
        if not self.pc.screen:
            return 'Resume screen awareness for click previews.'
        if verb.startswith('confirm '):
            if not pending:
                return 'Nothing pending.'
            old,action,point,child,box,digest,deadline=pending
            if old!=window or time.monotonic()>deadline or verb!=('confirm click' if point else 'confirm key'):
                return 'Preview expired or target changed.'
            time.sleep(.08)
            if (fingerprint(box)!=digest or self.pc.muted.is_set() or not self.pc.screen
                    or time.monotonic()>deadline):
                return 'The target changed. Please try again.'
            if point:
                if cursor()!=point or hit(window,point)!=child:
                    return 'Pointer or window changed. Cancelled.'
                down,up=(8,16) if action=='right click' else (2,4)
                for _ in range(2 if action=='double click' else 1):
                    if (hit(window,point)!=child or cursor()!=point or self.pc.muted.is_set()
                            or not self.pc.screen):
                        break
                    user.mouse_event(down,0,0,0,0)
                    user.mouse_event(up,0,0,0,0)
                return 'Click sent.'
            if target()!=window or not child or focus()!=child:
                return 'Keyboard focus changed. Cancelled.'
            send_keys(KEYS[action])
            return 'Key sent.'
        bounds=window[2]
        if verb in ('show grid','show numbers','reset grid','zoom'):
            if verb=='zoom':
                if not grid or grid[0]!=window or time.monotonic()>grid[2]:
                    return 'Say show grid first.'
                bounds=cell(grid[1],int(label))
                if min(bounds[2]-bounds[0],bounds[3]-bounds[1])<40:
                    return 'That area is too small. Show grid to start again.'
            deadline=time.monotonic()+45
            self.ui(lambda:self.draw(bounds))
            self.grid=(window,bounds,deadline)
            self.monitor(window,deadline)
            return 'Grid ready.'
        point=None
        if verb in ('press enter','press space'):
            child=focus()
            box=bounds
        else:
            if verb.endswith(' here'):
                point=cursor()
                verb=verb.removesuffix(' here')
            elif re.fullmatch('[1-9]',label):
                if not grid or grid[0]!=window or time.monotonic()>grid[2]:
                    return 'Show grid first.'
                point=centre(cell(grid[1],int(label)))
            else:
                time.sleep(.08)
                points=asyncio.run(locate(bounds,label))
                if len(points)!=1:
                    return 'No unique match. Say show grid.'
                point=points[0]
            child=hit(window,point)
            if not child:
                return 'Target is covered or outside the active app.'
            user.SetCursorPos(*point)
            time.sleep(.25)
            if hit(window,point)!=child or cursor()!=point:
                return 'Pointer changed. Cancelled.'
            x,y=point
            box=(max(0,x-46),max(0,y-16),min(bounds[2],x+46),min(bounds[3],y+16))
        digest=fingerprint(box)
        deadline=time.monotonic()+20
        if target()!=window or not self.pc.screen or self.pc.muted.is_set():
            return 'Preview cancelled.'
        confirmation='confirm click' if point else 'confirm key'
        self.ui(lambda:self.draw(bounds,point,verb.upper()+'    •    Hey Orbit, '+confirmation+'    /    cancel navigation'))
        self.pending=(window,verb,point,child,box,digest,deadline)
        self.monitor(window,deadline)
        return 'Check the ring, then confirm or cancel.' if point else 'Check keyboard focus, then confirm or cancel.'
