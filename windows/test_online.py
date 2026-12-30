import unittest
from datetime import datetime, timezone, timedelta
from email.utils import format_datetime
from unittest.mock import patch, MagicMock
import io
import wave
import brain
import online
import eleven_voice as voice


class WebTests(unittest.TestCase):
    @patch('online._cached',(0,[]))
    @patch('online._feed')
    def test_personal_briefing(self,feed):
        def articles(q):
            return [(q+str(i),'Publisher','https://example.org',None) for i in range(4)]
        feed.side_effect = articles
        rows = online.headlines()
        self.assertEqual([r[1].split(' | ')[0] for r in rows[:4]],list(online.TOPICS))
        self.assertEqual(feed.call_count,4)
        self.assertIn('Cyber. From Publisher',online.answer('news',''))
        self.assertEqual(feed.call_count,4)
        online.headlines('soccer')
        feed.assert_called_with(online.TOPICS['Football'])
        online.headlines('cyber attacks')
        feed.assert_called_with(online.TOPICS['Cyber'])

    @patch('online._cached',(0,[]))
    @patch('online._feed')
    def test_partial_outage(self,feed):
        def articles(q):
            if q==online.TOPICS['Gold']:
                raise online.requests.Timeout()
            return [(q,'Publisher','https://example.org',None)]
        feed.side_effect = articles
        self.assertEqual(len(online.headlines()),3)

    def test_intents(self):
        for words, result in [
            ("what's in the news today", ('news','')),
            ("give me the latest formula one news", ('news','formula one')),
            ("what's the latest on space", ('news','space')),
            ("read the headline", ('news','')),
            ("what's the weather like in London", ('weather','london')),
            ("open dashboard", ('dashboard','')),
            ("look up mars", ('wiki','mars')),
            ("search the web for cricket scores", ('search','cricket scores'))]:
            self.assertEqual(brain.route(words),result,words)

    def test_privacy(self):
        for text in ['what is on my calendar','open gmail','do not search for news',
                     'tell me the latest on my emails','schedule a news meeting tomorrow',
                     'show me my schedule','what is my password','what is my news password']:
            self.assertIsNone(online.intent(text))

    @patch('online.get')
    def test_feed(self,get):
        now = datetime.now(timezone.utc)
        def item(title, link, age):
            date = format_datetime(now-timedelta(hours=age))
            return f'<item><title>{title}</title><link>{link}</link><pubDate>{date}</pubDate></item>'
        link = 'https://news.google.com/rss/articles/123'
        get.return_value.content = ('<rss><channel>'+item('Old',link,72)+
            item('Invalid','file:///a',0)+item('Fresh',link,1)*2+'</channel></rss>').encode()
        rows = online.headlines('sport')
        self.assertEqual([i[0] for i in rows],['Fresh'])

    @patch('online.get',side_effect=online.requests.ConnectionError)
    def test_offline(self,get):
        self.assertIn('could not verify',online.answer('news',''))

    @patch('eleven_voice.requests.post')
    @patch('eleven_voice.requests.get')
    def test_free_only(self,get,post):
        for tier,left in [('creator',500),('free',1)]:
            get.return_value.json.return_value=dict(tier=tier,character_limit=left,character_count=0)
            try:
                self.assertIsNone(voice.generate('fake','Hello'))
            except ValueError:
                self.assertNotEqual(tier,'free')
        post.assert_not_called()

    @patch('eleven_voice.remaining',return_value=100)
    @patch('eleven_voice.requests.post')
    def test_wav(self,post,quota):
        post.return_value.headers={'Content-Type':'audio/pcm'}
        post.return_value.content=bytes(3200)
        with wave.open(io.BytesIO(voice.generate('fake','Hello'))) as audio:
            self.assertEqual(audio.getframerate(),16000)
            self.assertEqual(audio.getnframes(),1600)
