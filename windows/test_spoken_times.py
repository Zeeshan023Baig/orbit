import unittest
from speech import spoken_times


class SpokenTimes(unittest.TestCase):
    def test_schedule(self):
        self.assertEqual(spoken_times('07:00 PM, Dinner. 9:00 am, Work.'),
                         "seven o'clock in the evening, Dinner. nine o'clock in the morning, Work.")

    def test_confirmation(self):
        self.assertEqual(spoken_times('at 12:00 PM, for 30 minutes.'),
                         "at noon, for 30 minutes.")

    def test_other_times(self):
        text = '17:00 PM, 24:01, 10:65, 12:30:45, 2026-12-31T09:30'
        self.assertEqual(spoken_times(text), text)

    def test_minutes(self):
        for clock, expected in [
            ('07:05 PM', 'five past seven in the evening'),
            ('7:15pm', 'quarter past seven in the evening'),
            ('7:30 PM', 'half past seven in the evening'),
            ('19:45', 'quarter to eight in the evening'),
            ('2:30 PM', 'half past two in the afternoon'),
            ('17:59', 'five fifty nine in the afternoon'),
            ('18:00', "six o'clock in the evening"),
            ('7:55', 'five to eight'),
            ('7:03 AM', 'seven oh three in the morning'),
            ('19:42', 'seven forty two in the evening'),
            ('11:45 am', 'quarter to noon'),
            ('23:50', 'ten to midnight'),
            ('12:00 AM', 'midnight'),
            ('12:15 p.m.', 'quarter past noon.'),
        ]:
            self.assertEqual(spoken_times(clock), expected, clock)

    def test_every_minute(self):
        for hour in range(24):
            for minute in range(60):
                clock = f'{hour:02}:{minute:02}'
                twelve = f"{hour % 12 or 12}:{minute:02} {'PM' if hour >= 12 else 'AM'}"
                spoken = spoken_times(clock)
                self.assertEqual(spoken, spoken_times(twelve), clock)
                self.assertNotRegex(spoken, r'[\d:]')
                self.assertNotRegex(spoken, r'\b[AP] ?M\b')
