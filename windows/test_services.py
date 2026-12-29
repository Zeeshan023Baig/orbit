from unittest import TestCase, main
from unittest.mock import patch, MagicMock
from datetime import date
from icalendar import Calendar, Event
import services


class Checks(TestCase):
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
