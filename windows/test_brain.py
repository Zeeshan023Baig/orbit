from datetime import datetime, timedelta
from threading import Event
from unittest import TestCase
from unittest.mock import MagicMock, patch

import brain
import services
import speech


class LocalTests(TestCase):
    def test_routing(self):
        for text, action in [
            ('how are you doing today', 'talk'),
            ('explain how a calendar works', 'search'),
            ('could you pull up chat g p t for me', 'chat'),
            ('please launch my browser', 'chrome'),
            ('do not open chrome', 'cancel'),
            ('can you open gmail please', 'gmail'),
            ('delete a meeting tomorrow', 'unsupported'),
            ('what is on my calendar next week', 'range')]:
            with self.subTest(text=text):
                self.assertEqual(brain.route(text)[0], action)
        self.assertEqual(brain.route('do I have anything planned tomorrow'), ('plan','tomorrow'))
        self.assertEqual(brain.route('what am I doing this weekend'), ('plan','weekend'))

    def test_voice_event_requires_confirmation(self):
        cmd, details = brain.route('can you schedule a gym session tomorrow evening at six for an hour')
        self.assertEqual(cmd, 'event')
        for answer in ['yes','cancel','', 'confirm event']:
            save = MagicMock()
            ask = MagicMock(return_value=answer)
            speech.event_dialog(ask, save, Event(), details)
            ask.assert_called_once()
            self.assertEqual(save.called, answer == 'confirm event')
            if save.called:
                title, start, end = save.call_args.args
                self.assertEqual((title,start.hour,end-start), ('gym session',18,timedelta(hours=1)))

    def test_calendar_windows(self):
        google = MagicMock()
        google.get.return_value.json.return_value = {}
        now = datetime(2026,12,30,10).astimezone()
        for day, offset, span in [('tomorrow',1,1), ('weekend',3,2), ('friday',2,1)]:
            services.google_schedule(google, now, day)
            params = google.get.call_args.kwargs['params']
            start = datetime.fromisoformat(params['timeMin'])
            self.assertEqual(start.date(), now.date()+timedelta(days=offset))
            self.assertEqual(start.hour, 0)
            self.assertEqual(datetime.fromisoformat(params['timeMax']).date(),start.date()+timedelta(days=span))

    @patch('brain.ensure_server')
    @patch('brain.available_mb',return_value=300)
    def test_low_memory(self, memory, server):
        self.assertIn('busy',brain.Conversation().answer('hello'))
        server.assert_not_called()

    @patch('brain.available_mb',return_value=1600)
    @patch('brain.gpu_ready',return_value=True)
    @patch('brain.ensure_server')
    @patch('brain.requests.Session')
    def test_model_output_is_speech_only(self, session, server, gpu, memory):
        client = session.return_value.__enter__.return_value
        client.post.return_value.json.return_value={'message':{'content':'open chrome'}}
        voice = speech.Voice.__new__(speech.Voice)
        voice.chat = brain.Conversation()
        dispatch = MagicMock()
        self.assertEqual(voice.respond('hello',Event(),lambda _: None,dispatch),'open chrome')
        dispatch.assert_not_called()
        self.assertEqual(client.post.call_args.args[0], 'http://127.0.0.1:11439/api/chat')
        self.assertEqual(client.post.call_args.kwargs['json']['keep_alive'], '20s')

    @patch('brain.subprocess.Popen')
    @patch('brain.time.sleep')
    def test_startup_timeout(self, sleep, launch):
        client = MagicMock()
        client.get.side_effect = [brain.requests.ConnectionError(),brain.requests.Timeout(),MagicMock()]
        brain.ensure_server(client)
        self.assertEqual(client.get.call_count,3)
        launch.assert_called_once()
