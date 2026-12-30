from datetime import datetime, timedelta
from unittest import TestCase
from unittest.mock import MagicMock, patch

import services


class GoogleCalendarTests(TestCase):
    def test_remaining_events(self):
        now = datetime.now().astimezone().replace(hour=10, minute=0)
        client = MagicMock()
        client.get.return_value.json.side_effect = [
            {'items': [{'start': {'date': now.date().isoformat()}, 'summary': 'Holiday'},
                       {'status': 'cancelled'},
                       {'attendees': [{'self': True, 'responseStatus': 'declined'}]},
                       {'start': {'dateTime': (now-timedelta(hours=1)).isoformat()}, 'summary': 'Study'}],
             'nextPageToken': 'second'},
            {'items': [{'start': {'dateTime': (now+timedelta(hours=1)).isoformat()}, 'summary': 'Meeting'}]}]
        self.assertEqual(services.google_schedule(client, now),
                         'Your schedule. All day, Holiday. In progress, Study. 11:00 AM, Meeting')
        params = client.get.call_args.kwargs['params']
        self.assertEqual(params['pageToken'], 'second')
        self.assertEqual(datetime.fromisoformat(params['timeMax']).date(), now.date()+timedelta(days=1))

    def test_empty(self):
        client = MagicMock()
        client.get.return_value.json.return_value = {}
        self.assertEqual(services.google_schedule(client), 'No remaining Google Calendar events today.')

    @patch('services.vault')
    @patch('services.session')
    @patch('google_auth_oauthlib.flow.InstalledAppFlow.from_client_config')
    def test_wrong_account_never_saved(self, flow, session, vault):
        vault.get_password.return_value = '{"client_id":"test","client_secret":"fake"}'
        session.return_value.__enter__.return_value.get.return_value.json.return_value = {'id':'other@example.org'}
        flow.return_value.run_local_server.return_value.granted_scopes = services.GOOGLE_SCOPES
        with self.assertRaisesRegex(ValueError, 'mismatch'):
            services.connect_google_calendar('example@example.org')
        vault.set_password.assert_not_called()

    def test_voice_confirmation(self):
        from speech import event_dialog
        from threading import Event
        for answer in ['cancel', '', 'confirm', 'do not confirm event', 'confirm event']:
            save = MagicMock()
            replies = iter(['team meeting','tomorrow at five thirty p m','one hour',answer])
            event_dialog(lambda prompt: next(replies), save, Event())
            if answer == 'confirm event':
                title, start, end = save.call_args.args
                self.assertEqual((title,start.hour,start.minute), ('team meeting',17,30))
                self.assertEqual(end-start,timedelta(hours=1))
            else:
                save.assert_not_called()

    @patch('services.vault')
    @patch('services.session')
    def test_primary_event_only(self, session, vault):
        import json
        vault.get_password.return_value = json.dumps(dict(scopes=services.GOOGLE_SCOPES,
            refresh_token='test',client_id='example',client_secret='fake'))
        post = session.return_value.__enter__.return_value.post
        post.return_value.json.side_effect = lambda: dict(id=post.call_args.kwargs['json']['id'],status='confirmed')
        start = datetime.now().astimezone()+timedelta(days=1)
        services.create_event('test', start, start+timedelta(minutes=30))
        post.assert_called_once()
        self.assertEqual(post.call_args.args[0],services.CAL_API+'calendars/primary/events')
        self.assertNotIn('attendees',post.call_args.kwargs['json'])

    def test_time_validation(self):
        from speech import event_time
        for words in ['today at one am','tomorrow five','friday at thirteen pm']:
            with self.assertRaises(ValueError):
                event_time(words, datetime(2026,12,30,10))
