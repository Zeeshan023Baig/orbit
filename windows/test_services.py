from unittest import TestCase, main
from unittest.mock import patch, MagicMock
from datetime import date
from icalendar import Calendar, Event
import services


class Checks(TestCase):
    def test_apple_identifiers(self):
        self.assertEqual(services.apple_login('+1 (202) 555-0100'), '+12025550100')
        self.assertEqual(services.apple_login(' a@example.org '), 'a@example.org')
        for invalid in ('', '12345', 'abc', 'foo@'):
            with self.assertRaises(ValueError):
                services.apple_login(invalid)

    @patch('services.subprocess.Popen')
    @patch('services.Path.is_file', return_value=True)
    @patch('services.Path.exists', return_value=False)
    def test_chrome(self, exists, file, launch):
        for cmd, target in [('chat','https://chatgpt.com/'), ('chrome','--new-window')]:
            services.launch(cmd)
            args = launch.call_args.args[0]
            self.assertTrue(args[0].endswith('chrome.exe'))
            self.assertEqual(args[1:], ['--profile-directory=Default',target])

    @patch('services.vault')
    @patch('services.agenda')
    def test_rejected_login_keeps_saved_credential(self, agenda, vault):
        error=Exception()
        error.status=403
        agenda.side_effect=error
        self.assertIn('403', services.check_calendar('test@example.org','dummy'))
        vault.set_password.assert_not_called()

    @patch('services.vault')
    @patch('services.agenda', return_value='No remaining iCloud events today.')
    def test_verified_login(self, agenda, vault):
        self.assertIn('Connected',services.check_calendar('test@example.org','dummy'))
        vault.set_password.assert_called_once()

    @patch('services.vault')
    @patch('caldav.DAVClient')
    def test_icloud(self, client, vault):
        vault.get_password.return_value='["example","test"]'
        item=Event()
        item.add('summary','Example')
        item.add('dtstart',date.today())
        cal=Calendar()
        cal.add_component(item)
        mock=MagicMock()
        mock.search.return_value=[MagicMock(icalendar_instance=cal)]
        client.return_value.__enter__.return_value.principal.return_value.calendars.return_value=[mock]
        self.assertIn('All day, Example', services.agenda())

    @patch('services.session')
    def test_no_move_if_account_changed(self, session):
        s=session.return_value.__enter__.return_value
        s.get.return_value.json.return_value={'emailAddress':'other@example.org'}
        with self.assertRaises(ValueError):
            services.trash('test@example.org',['abc'])
        s.post.assert_not_called()

    @patch('services.session')
    def test_selected_only(self, session):
        s=session.return_value.__enter__.return_value
        s.get.return_value.json.return_value={'emailAddress':'test@example.org'}
        services.trash('test@example.org',['abc'])
        s.post.assert_called_once_with(services.MAIL+'messages/abc/trash',timeout=12)
        s.delete.assert_not_called()

if __name__=='__main__':
    main()
