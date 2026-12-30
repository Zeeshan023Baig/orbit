"""Free-plan-only speech for public answers and routine prompts."""
import io
import time
import wave

import requests
from services import SERVICE, vault, ROOT
CHAT_OPT_IN = ROOT/'george-chat-enabled'

API = 'https://api.elevenlabs.io/v1/'
VOICE = 'JBFqnCBsd6RMkjVDRZzb'
SLOT = 'elevenlabs'
retry_at = 0


def remaining(key):
    r = requests.get(API+'user/subscription',headers={'xi-api-key':key},timeout=(3,5),allow_redirects=False)
    r.raise_for_status()
    data = r.json()
    if data.get('tier') != 'free':
        raise ValueError('Only free plans are enabled')
    return max(0,data['character_limit']-data['character_count'])


def generate(key,text):
    if not key or not text or len(text)>850 or remaining(key)<len(text):
        return None
    r = requests.post(API+'text-to-speech/'+VOICE,headers={'xi-api-key':key},
        params={'output_format':'pcm_16000'},timeout=(3,12),allow_redirects=False,
        json={'text':text,'model_id':'eleven_flash_v2_5',
              'voice_settings':{'stability':.48,'similarity_boost':.72,'speed':.96}})
    r.raise_for_status()
    if not r.headers.get('Content-Type','').startswith(('audio/','application/octet-stream')) or len(r.content)<100:
        return None
    data = io.BytesIO()
    with wave.open(data,'wb') as wav:
        wav.setparams((1,2,16000,0,'NONE','not compressed'))
        wav.writeframes(r.content)
    return data.getvalue()


def connect(key):
    global retry_at
    key = key.strip()
    if not key:
        return 'Enter a restricted key.'
    try:
        balance = remaining(key)
        vault.set_password(SERVICE,SLOT,key)
        retry_at = 0
        if balance < 14:
            return 'Free plan verified. Local speech will continue until the balance refreshes.'
        if not generate(key,'Hello, there.'):
            return 'Key saved. Using local speech until free audio is available.'
    except requests.HTTPError as exc:
        return 'ElevenLabs returned '+str(exc.response.status_code)+' at '+('plan check' if 'subscription' in exc.response.url else 'voice test')+'. Using the local voice.'
    except ValueError:
        return 'Could not verify a free plan. Using the local voice.'
    return 'George is connected. Private calendar and mail details use local speech.'


def render(text):
    global retry_at
    if time.monotonic()<retry_at:
        return None
    try:
        key = vault.get_password(SERVICE,SLOT)
        if not key:
            return None
        result = generate(key,text)
        if result:
            return result
    except Exception:
        pass
    retry_at = time.monotonic()+90
    return None
