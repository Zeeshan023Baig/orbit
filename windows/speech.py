import io, json, re, time, wave, winsound
import vosk
import sounddevice as sd
from services import ROOT
from piper_tts import PiperVoice

COMMANDS = {
    "add event":"event", "add an event":"event",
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



DAYS = 'monday tuesday wednesday thursday friday saturday sunday'.split()
NUM = 'zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen'.split()
NUM += [t + (' '+u if u != 'zero' else '') for t in ['twenty','thirty','forty','fifty'] for u in NUM[:10]]


def event_time(words, now):
    from datetime import datetime, timedelta
    words = re.sub(r'([ap]) m$', r'\1m', words.lower().replace('.', '').strip())
    match = re.fullmatch(r'(today|tomorrow|day after tomorrow|'+'|'.join(DAYS)+r') (?:at )?(.+?) ?(am|pm)', words)
    if not match:
        raise ValueError()
    day, clock, period = match.groups()
    offset = ((DAYS.index(day)-now.weekday()) % 7 if day in DAYS
              else ['today','tomorrow','day after tomorrow'].index(day))
    clock = clock.replace(':',' ').replace(' oh ',' ')
    hour, _, minute = clock.partition(' ')
    h = int(hour) if hour.isdigit() else NUM.index(hour)
    m = (int(minute) if minute.isdigit() else NUM.index(minute)) if minute else 0
    if not 1 <= h <= 12 or m > 59:
        raise ValueError()
    start = datetime.combine(now.date()+timedelta(days=offset), datetime.min.time()).replace(
        hour=h%12+12*(period=='pm'), minute=m)
    if day in DAYS and start <= now:
        start += timedelta(days=7)
    if start <= now or start.astimezone().replace(tzinfo=None) != start:
        raise ValueError()
    return start.astimezone()


def event_dialog(ask, save, muted):
    from datetime import datetime, timedelta, timezone
    title = ask('What should I call the event?')
    if not title or title in ('cancel','stop','never mind') or len(title)>140:
        return 'Cancelled.'
    for _ in range(2):
        when = ask('When? Say tomorrow at five thirty P M, or a weekday and time.')
        if not when or when in ('cancel','stop','never mind'):
            return 'Cancelled.'
        try:
            start = event_time(when, datetime.now())
            break
        except ValueError:
            continue
    else:
        return 'I could not confirm a future date and time. Cancelled.'
    durations = {'fifteen minutes':15, 'half an hour':30, 'thirty minutes':30,
                 'forty five minutes':45, 'an hour':60, 'one hour':60, 'two hours':120}
    minutes = durations.get(ask('How long? Say thirty minutes, one hour, or two hours.'))
    if not minutes:
        return 'Duration unclear. Cancelled.'
    end = (start.astimezone(timezone.utc)+timedelta(minutes=minutes)).astimezone()
    prompt = f'{title}. {start:%A, %B %d at %I:%M %p}, for {minutes} minutes. Say confirm event, or cancel.'
    if ask(prompt) != 'confirm event' or muted.is_set():
        return 'Cancelled.'
    if start <= datetime.now().astimezone():
        return 'That time has passed. Cancelled.'
    try:
        save(title, start, end)
    except Exception:
        return 'I could not verify the save. Check Google Calendar before trying again.'
    return 'Added to your Google calendar.'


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

    def create_event(self, muted, status):
        import services
        if not services.can_create_event():
            return 'Reconnect Google Calendar in Orbit settings to add events.'

        def ask(prompt):
            if muted.is_set():
                return ''
            status('Speaking')
            self.speak(prompt, muted)
            if muted.is_set():
                return ''
            rec = vosk.KaldiRecognizer(self.model, 16000)
            with sd.RawInputStream(channels=1, samplerate=16000, dtype='int16', blocksize=1600) as stream:
                status('Listening')
                deadline = time.monotonic()+14
                while not muted.is_set() and time.monotonic()<deadline:
                    audio, overflow = stream.read(1600)
                    if overflow:
                        return ''
                    if rec.AcceptWaveform(bytes(audio)):
                        words = json.loads(rec.Result()).get('text','').strip()
                        if words:
                            status('Working')
                            return words
            return ''
        return event_dialog(ask, services.create_event, muted)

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
                    reply=self.create_event(muted,status) if cmd=='event' else dispatch(cmd)
                    if reply and not muted.is_set():
                        status('Speaking')
                        self.speak(reply,muted)
                except Exception:
                    status('Check setup')
                    time.sleep(3)
