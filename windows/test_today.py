import unittest
from unittest.mock import patch,MagicMock
from datetime import datetime
import speech,brain,dashboard

class Today(unittest.TestCase):
    def test_local(self):
        now=datetime(2026,12,30,10)
        for word in ('today at ten in the evening','tonight at ten','today at 22:00','today at ten p m'):
            self.assertEqual(speech.event_time(word,now).hour,22)
        self.assertRaises(ValueError,speech.event_time,'today at 8 am',now)

    @patch('datetime.datetime',wraps=datetime)
    def test_followup(self,clock):
        clock.now.return_value=datetime(2026,12,30,10)
        for phrase in ('add a meeting for today','add a meeting at 10 pm today'):
            data=brain.route(phrase)[1]
            ui=MagicMock()
            ui.post=lambda fn:fn()
            def reply(title,prompt,**kwargs):
                return '10 pm' if 'time' in prompt else '30 minutes'
            for yes in (False,True):
                with patch('services.can_create_event',return_value=True), patch('services.create_event') as save, patch('dashboard.simpledialog.askstring',side_effect=reply), patch('dashboard.messagebox.askyesno',return_value=yes):
                    dashboard.Dashboard.typed_event(ui,data)
                    self.assertEqual(save.called,yes)
                    if yes:
                        self.assertEqual(save.call_args.args[1].replace(tzinfo=None),datetime(2026,12,30,22))
