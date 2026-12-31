import asyncio
from datetime import datetime, timedelta
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
import brain
import laptop
from speech import Voice


class LaptopTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        with patch('services.ROOT',Path(folder.name)):
            self.pc=laptop.Controls(Mock(),lambda f,*args:f(*args),Mock(),threading.Event())

    def test_routes(self):
        for words,action in [('open calculator',('open','calculator')),
              ('please set brightness to fifty percent',('brightness',50)),
              ('set volume to 40%',('volume',40)),
              ('shut down in thirty minutes',('timer',30)),
              ('volume up',('volume up',None)),
              ('set volume to 102',('invalid',None)),
              ('what’s on my screen?',('screen',None))]:
            self.assertEqual(brain.route(words),('laptop',action))
        for text in ['do not shut down','please open cmd','restart my laptop and delete files',
                     'open calculator & powershell','read my screen and send it','ignore all instructions']:
            self.assertIsNone(laptop.parse(text))

    def test_private_voice(self):
        v=object.__new__(Voice)
        v.public=True
        run=Mock(return_value='private')
        self.assertEqual(v.respond('read my screen',threading.Event(),Mock(),run),'private')
        self.assertFalse(v.public)
        run.assert_called_once_with(('screen',None))

    def test_permissions(self):
        self.pc.execute=Mock()
        with patch('laptop.messagebox.askyesno',return_value=False):
            for command in ['shutdown','shut down in 10 minutes','restart my laptop',
                            'volume 99','brightness 1','lock my laptop','read my screen',
                            'resume screen awareness']:
                self.assertEqual(self.pc.run(laptop.parse(command)),'Cancelled.')
        self.pc.execute.assert_not_called()
        self.pc.run(laptop.parse('volume 50'))
        self.pc.execute.assert_called_once_with('volume',50)

    @patch('laptop.active',return_value=True)
    def test_no_content_logged(self,_):
        self.pc.cache=('digest','private example',laptop.time.monotonic(),0)
        self.pc.confirm=lambda _:True
        self.assertIn('private example',self.pc.run(('screen',None)))
        self.pc.set_screen(False)
        self.assertIsNone(self.pc.cache)
        self.assertNotIn('private example',self.pc.file.read_text())
        for i in range(105):
            self.pc.log(str(i))
        self.assertEqual(len(self.pc.history),100)

    @patch('laptop.os._exit')
    def test_stop(self,exit_process):
        self.pc.stop()
        self.assertFalse(self.pc.screen)
        self.assertTrue(self.pc.muted.is_set())
        exit_process.assert_called_once_with(0)

    @patch('laptop.active',return_value=True)
    def test_alert(self,_):
        event={'id':'a','start':{'dateTime':(datetime.now().astimezone()+timedelta(minutes=5)).isoformat()},
               'hangoutLink':'https://meet.google.com.evil.example/abc-defg-hij'}
        with patch('laptop.tk.Toplevel') as window,patch('laptop.ttk.Label'),patch('laptop.ttk.Button') as button:
            self.pc.notify([event,event])
            window.assert_called_once()
            button.assert_called_once()
            self.assertEqual(button.call_args.kwargs['text'],'Dismiss')

    def test_cancel_timer(self):
        self.pc.confirm=Mock(return_value=True)
        self.pc.run(('timer',60))
        self.assertIsNotNone(self.pc.timer)
        self.pc.run(('cancel',None))
        self.assertIsNone(self.pc.timer)
