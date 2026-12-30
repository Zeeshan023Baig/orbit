import base64
import json
import secrets
from unittest import TestCase
from unittest.mock import patch

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
import pocket


class PocketTests(TestCase):
    def setUp(self):
        self.profile = {k: secrets.token_hex(32) for k in ('key','read','write')}
        self.data = {'tasks':[{'name':'Private meeting'}], 'events':[]}

    def test_encrypted_roundtrip(self):
        first = pocket.seal(self.profile,self.data)
        self.assertNotEqual(first,pocket.seal(self.profile,self.data))
        raw = base64.b64decode(first)
        aes = AESGCM(bytes.fromhex(self.profile['key']))
        self.assertEqual(json.loads(aes.decrypt(raw[:12],raw[12:],None)),self.data)

    @patch('pocket.requests.get')
    @patch('pocket.requests.put')
    def test_upload_and_readback(self,put,get):
        put.return_value.status_code = 204
        get.return_value.status_code = 200
        get.return_value.json.side_effect = lambda:put.call_args.kwargs['json']
        pocket.sync(self.profile,self.data)
        self.assertEqual(set(put.call_args.kwargs['json']),{'box'})
        self.assertNotIn('Private meeting',str(put.call_args))
        self.assertNotIn(self.profile['key'],str(put.call_args)+str(get.call_args))
        self.assertNotIn(self.profile['write'],str(get.call_args))
        self.assertNotIn(self.profile['read'],str(put.call_args))

    @patch('pocket.requests.get')
    @patch('pocket.requests.put')
    def test_failed_upload(self,put,get):
        put.return_value.status_code = 403
        with self.assertRaises(ValueError):
            pocket.sync(self.profile,self.data)
        get.assert_not_called()
