import threading
import time
import unittest
from types import SimpleNamespace
from unittest.mock import Mock,patch

import brain
import navigation as nav
from speech import Voice


class Navigation(unittest.TestCase):
    def setUp(self):
        self.pc=Mock(screen=True,muted=threading.Event())
        self.pc.post=lambda fn:fn()
        self.nav=nav.Navigator(self.pc)
        self.nav.draw=Mock()
        self.nav.monitor=Mock()
        self.window=(100,200,(0,0,900,600))
        for name,value in [('target',self.window),('hit',101),('cursor',(450,300)),
                           ('fingerprint',b'picture'),('focus',47),('user',None)]:
            p=patch.object(nav,name,return_value=value)
            setattr(self,name,p.start())
            self.addCleanup(p.stop)
        self.user.GetAsyncKeyState.return_value=0

    def test_route(self):
        for text,cmd in [('show grid',('show grid','')),('zoom five',('zoom','5')),
                         ('click on save',('click','save')),('double click number three',('double click','3')),
                         ('confirm click',('confirm click','')),('scroll down',('scroll down',''))]:
            self.assertEqual(brain.route(text),('laptop',('navigate',cmd)))
        self.assertIsNone(nav.parse('do not click save'))
        self.assertIsNone(nav.parse('confirm click and send'))
        self.assertEqual(nav.parse('confirmed click'),('confirm click',''))
        self.assertIsNone(nav.parse('do not confirm click'))
        v=object.__new__(Voice)
        dispatch=Mock()
        v.respond('click save',threading.Event(),Mock(),dispatch)
        dispatch.assert_called_once_with(('navigate',('click','save')))
        self.assertFalse(v.public)

    def test_grid_and_single_use(self):
        self.nav.run('show grid','')
        self.nav.run('zoom','5')
        self.assertEqual(self.nav.grid[1],(300,200,600,400))
        self.cursor.return_value=nav.centre(nav.cell(self.nav.grid[1],5))
        self.nav.run('click','5')
        self.user.mouse_event.assert_not_called()
        self.assertEqual(self.nav.run('confirm click',''),'Click sent.')
        self.nav.run('confirm click','')
        self.assertEqual(self.user.mouse_event.call_count,2)

    def test_guards(self):
        for cause in ('window','pixels','time','pointer','cancel','keyboard','mute','pause'):
            self.nav.pending=(self.window,'click',(450,300),101,(400,280,500,320),b'picture',
                              time.monotonic()+(-1 if cause=='time' else 20))
            if cause=='window': self.target.return_value=None
            if cause=='pixels': self.fingerprint.return_value=b'different'
            if cause=='pointer': self.cursor.return_value=(20,20)
            if cause=='cancel': self.nav.run('cancel navigation','')
            if cause=='keyboard': self.user.GetAsyncKeyState.return_value=32768
            if cause=='mute': self.pc.muted.set()
            if cause=='pause': self.pc.screen=False
            self.nav.run('confirm click','')
            self.user.mouse_event.assert_not_called()
            self.target.return_value=self.window
            self.fingerprint.return_value=b'picture'
            self.cursor.return_value=(450,300)
            self.user.GetAsyncKeyState.return_value=0
            self.pc.muted.clear()

    def test_focus(self):
        self.nav.run('press enter','')
        self.user.keybd_event.assert_not_called()
        self.focus.return_value=55
        self.nav.run('confirm key','')
        self.user.keybd_event.assert_not_called()

    def test_duplicate(self):
        rect=SimpleNamespace(x=0,y=0,width=100,height=40)
        row=SimpleNamespace(words=[SimpleNamespace(text='Save',bounding_rect=rect)])
        self.assertEqual(nav.matches([row],'save'),[(50,20)])
        self.assertEqual(len(nav.matches([row,row],'save')),2)
        self.assertEqual(nav.matches([row],'send'),[])

    def test_ocr(self):
        from PIL import Image,ImageFont,ImageDraw
        image=Image.new('RGB',(550,140),'white')
        ImageDraw.Draw(image).text((70,30),'Orbit Sample',font=ImageFont.truetype('arial.ttf',40),fill='black')
        with patch.object(nav.ImageGrab,'grab',return_value=image):
            points=nav.asyncio.run(nav.locate((0,0,550,140),'orbit sample'))
            self.assertEqual(len(points),1)
