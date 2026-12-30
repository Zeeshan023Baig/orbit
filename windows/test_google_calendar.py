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
        with self.assertRaisesRegex(ValueError, 'mismatch'):
            services.connect_google_calendar('example@example.org')
        vault.set_password.assert_not_called()
