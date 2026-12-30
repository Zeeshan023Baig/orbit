import unittest
import threading
from unittest.mock import patch
import requests
import brain
import phone
import research


class CompanionTests(unittest.TestCase):
    def test_access(self):
        c = phone.Companion()
        c.snapshot = b'{"private":true}'
        threading.Thread(target=c.server.serve_forever,daemon=True).start()
        try:
            base = 'http://127.0.0.1:'+str(c.server.server_port)
            html = requests.get(base,timeout=3)
            self.assertNotIn(c.token,html.text)
            self.assertNotIn('{"private":true}',html.text)
            self.assertEqual(requests.get(base+'/data',timeout=3).status_code,401)
            self.assertEqual(requests.get(base+'/data',headers={'Authorization':'Bearer invalid'},timeout=3).status_code,401)
            response = requests.get(base+'/data',headers={'Authorization':'Bearer '+c.token},timeout=3)
            self.assertEqual(response.content,c.snapshot)
            self.assertEqual(response.headers['Cache-Control'],'no-store')
            self.assertEqual(requests.post(base+'/data',timeout=3).status_code,501)
            self.assertEqual(requests.get(base+'/dashboard.json',timeout=3).status_code,404)
        finally:
            c.close()

    def test_routing(self):
        for prompt in ['what is a solar eclipse','who won the race','search the web for sports','how tall is everest']:
            self.assertEqual(brain.route(prompt)[0],'search')
        for prompt in ['what is my plan today','how are you','what is my password','read my day','open chrome','what is my email']:
            self.assertNotEqual(brain.route(prompt)[0],'search')

    @patch('research.socket.create_connection')
    def test_untrusted_urls(self,connect):
        for url in ('http://example.com','file:///etc','https://127.0.0.1','https://10.0.0.1/a','https://example.org:444/'):
            self.assertEqual(research.read_page(url,{'example'}),'')
        connect.assert_not_called()

    @patch('research.sources',return_value=[(4,'example.com','https://example.com','Test','This is the source excerpt.')])
    @patch('research.read_page',return_value='')
    @patch('brain.Conversation.answer',return_value='The source says 975.')
    def test_unsupported_number(self,*args):
        answer,links = research.answer('what is a source')
        self.assertIn('This is the source excerpt.',answer)
        self.assertNotIn('975',answer)
        self.assertEqual(links[0][0],'example.com')
