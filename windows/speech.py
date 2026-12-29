import io, json, re, time, wave, winsound
import vosk
import sounddevice as sd
from services import ROOT
from piper_tts import PiperVoice

COMMANDS = {
    "what's my plan":"plan", "what is my plan":"plan", "what's my plan today":"plan",
    "what is my plan today":"plan", "read my day":"plan", "my schedule":"plan",
    "what's my schedule":"plan", "open chrome":"chrome", "open google chrome":"chrome",
    "open chat g p t":"chat", "open chat gee pee tea":"chat", "open chat":"chat",
    "clean up mail":"mail", "delete emails":"mail", "delete mail":"mail", "open gmail":"gmail",
    "mute microphone":"mute", "mute":"mute", "help":"help"
}
WAKE = ['hey orbit','hey or bit']
GRAMMAR = json.dumps(WAKE + list(COMMANDS) + ['[unk]'])


def parse(words, armed=False):
    words = ' '.join(words.lower().replace('chatgpt','chat g p t').split())
    for wake in WAKE:
        if words == wake:
            return 'wake'
        if words.startswith(wake+' '):
            return COMMANDS.get(words[len(wake)+1:], 'retry')
    return COMMANDS.get(words) if armed else None


class Voice:
    def __init__(self):
        vosk.SetLogLevel(-1)
        self.model = vosk.Model(str(ROOT/'vosk-model-small-en-us-0.15'))
        self.voice = PiperVoice.load(str(ROOT/'alan.onnx'))

    def recognizer(self):
        return vosk.KaldiRecognizer(self.model,16000,GRAMMAR)

    def render(self, text):
        data = io.BytesIO()
        with wave.open(data,'wb') as f:
            self.voice.synthesize_wav(text, f)
        return data.getvalue()

    def speak(self, text, muted):
        for line in re.split(r'(?<=\.)\s+',text):
            if muted.is_set():
                break
            audio = self.render(line)
            if not muted.is_set():
                winsound.PlaySound(audio, winsound.SND_MEMORY)

    def listen(self, muted, status, dispatch):
        while True:
            if muted.is_set():
                time.sleep(.15)
                continue
            cmd = None
            try:
                rec = self.recognizer()
                until = 0
                with sd.RawInputStream(channels=1, samplerate=16000, dtype='int16',blocksize=1600) as stream:
                    status('Ready')
                    while not muted.is_set():
                        audio, _ = stream.read(1600)
                        if until and time.monotonic()>until:
                            until=0
                            status('Ready')
                        if not rec.AcceptWaveform(bytes(audio)):
                            continue
                        words=json.loads(rec.Result()).get('text','')
                        cmd=parse(words, time.monotonic()<until)
                        if cmd=='wake':
                            until=time.monotonic()+6
                            status('Listening')
                        elif cmd:
                            break
            except Exception:
                status('Mic error')
                time.sleep(3)
                continue
            if cmd and not muted.is_set():
                status('Working')
                try:
                    reply=dispatch(cmd)
                    if reply and not muted.is_set():
                        status('Speaking')
                        self.speak(reply,muted)
                except Exception:
                    status('Check setup')
                    time.sleep(3)
