import io, json, re, time, wave, winsound
import vosk
import sounddevice as sd
from services import ROOT
from brain import Conversation, route, DATE
from piper_tts import PiperVoice

_HOURS = 'one two three four five six seven eight nine ten eleven twelve'.split()
_SMALL = ('zero one two three four five six seven eight nine ten eleven twelve '
          'thirteen fourteen fifteen sixteen seventeen eighteen nineteen').split()
_CLOCK = re.compile(
    r'(?<![\w:])([01]?\d|2[0-3]):([0-5]\d)(?:[ \t]*([ap])\.?m)?(?!\w|:\d)',
    re.I)

def _minute_words(n):
    if n < 10:
        return 'oh ' + _SMALL[n]
    if n < 20:
        return _SMALL[n]
    return ('', '', 'twenty', 'thirty', 'forty', 'fifty')[n // 10] + (
        ' ' + _SMALL[n % 10] if n % 10 else '')

def spoken_times(text):
    def clock(match):
        hour, minute = int(match[1]), int(match[2])
        if match[3]:
            if not 1 <= hour <= 12:
                return match[0]
            hour = hour % 12 + (12 if match[3].lower() == 'p' else 0)
        # An unqualified single-digit hour doesn't specify morning or evening.
        known = bool(match[3]) or len(match[1]) == 2
        label = _HOURS[hour % 12 - 1]
        period = 'morning' if hour < 12 else 'afternoon' if hour < 18 else 'evening'
        suffix = f' in the {period}' if known else ''
        if minute == 0:
            if known and hour in (0, 12):
                return 'midnight' if hour == 0 else 'noon'
            return label + " o'clock" + suffix
        if minute % 5:
            return label + ' ' + _minute_words(minute) + suffix
        before = minute > 30
        target = (hour + int(before)) % 24
        amount = 60 - minute if before else minute
        phrase = {5:'five', 15:'quarter', 30:'half'}.get(amount) or _minute_words(amount)
        if known and target in (0, 12):
            destination = 'midnight' if target == 0 else 'noon'
        else:
            destination = _HOURS[target % 12 - 1] + suffix
        return phrase + (' to ' if before else ' past ') + destination
    return _CLOCK.sub(clock, text)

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


def event_time(words, now, default_day=''):
    from datetime import datetime, timedelta
    words = words.lower().replace('.', '').replace(',', ' ').strip()
    words = re.sub(r'^(?:for |on )', '', words)
    if default_day and not re.match(DATE, words):
        words = default_day+' '+words
    words = re.sub(r"^tonight\b", "today evening", words)
    words = re.sub(r"\bo['’ ]?clock\b", '', words)
    period_hint = re.search(r'\b(?:in the |this |at )?(morning|afternoon|evening|night)\b',words)
    if period_hint:
        words = words[:period_hint.start()]+' '+words[period_hint.end():]
    words = re.sub(r'([ap]) m$', r'\1m',' '.join(words.split()))
    if period_hint:
        suffix = 'am' if period_hint[1]=='morning' else 'pm'
        explicit = re.search(r'([ap]m)$', words)
        if explicit and explicit[1]!=suffix:
            raise ValueError()
        if not explicit:
            words += ' '+suffix
    words = re.sub(r'\bnoon$', '12 pm', words)
    clock24 = re.search(r'\b([01]\d|2[0-3]):([0-5]\d)$',words)
    if clock24:
        hour24 = int(clock24[1])
        words = words[:clock24.start()]+f"{hour24%12 or 12}:{clock24[2]} "+('am' if hour24<12 else 'pm')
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


def event_dialog(ask, save, muted, details=None):
    from datetime import datetime, timedelta, timezone
    details = dict(details or {})
    title = details.get('title') or ask('What should I call the event?')
    if not title or title in ('cancel','stop','never mind') or len(title)>140:
        return 'No problem. Nothing was saved.'
    when = details.get('when','')
    day = re.match(DATE,when)
    default_day = day[0] if day else ''
    for _ in range(3):
        if not when or when == default_day:
            when = ask(f'What future time {default_day}? Include A M or P M.' if default_day else
                       'When? Say today at five thirty P M, or a weekday and time.')
        if not when or when in ('cancel','stop','never mind'):
            return 'No problem. Nothing was saved.'
        try:
            day = re.match(DATE,when)
            if day:
                default_day = day[0]
            start = event_time(when, datetime.now(), default_day)
            break
        except ValueError:
            when = ''
            continue
    else:
        return 'I could not confirm a future date and time. Cancelled.'
    durations = {'fifteen minutes':15, 'half an hour':30, 'thirty minutes':30,
                 'forty five minutes':45, 'an hour':60, 'one hour':60, 'two hours':120}
    durations.update({'15 minutes':15,'30 minutes':30,'45 minutes':45,'60 minutes':60,
                      '1 hour':60,'2 hours':120,'an hour':60})
    minutes = durations.get(details.get('length')) or durations.get(ask('How long? Say thirty minutes, one hour, or two hours.'))
    if not minutes:
        return 'Sorry, I missed the duration. I have left your calendar unchanged.'
    end = (start.astimezone(timezone.utc)+timedelta(minutes=minutes)).astimezone()
    prompt = f'{title}. {start:%A, %B %d at %I:%M %p}, for {minutes} minutes. Say confirm event, or cancel.'
    if ask(prompt) != 'confirm event' or muted.is_set():
        return 'No problem. Nothing was saved.'
    if start <= datetime.now().astimezone():
        return 'That time has passed. Cancelled.'
    try:
        save(title, start, end)
    except Exception:
        return 'I could not verify the save. Check Google Calendar before trying again.'
    return 'Added to your Google calendar.'


class Voice:
    def __init__(self):
        self.chat = Conversation()
        vosk.SetLogLevel(-1)
        self.model = vosk.Model(str(ROOT/'vosk-model-small-en-us-0.15'))
        self.voice = PiperVoice.load(str(ROOT/'alan.onnx'))

    def recognizer(self):
        rec = vosk.KaldiRecognizer(self.model,16000,GRAMMAR)
        rec.SetWords(True)
        return rec

    def render(self, text):
        data = io.BytesIO()
        with wave.open(data,'wb') as f:
            self.voice.synthesize_wav(text, f)
        return data.getvalue()

    def speak(self, text, muted, public=False):
        text = spoken_times(text)
        if public and not muted.is_set():
            import eleven_voice
            clip = eleven_voice.render(text)
            if clip and not muted.is_set():
                winsound.PlaySound(clip, winsound.SND_MEMORY)
                return
        for line in re.split(r'(?<=\.)\s+',text):
            if muted.is_set():
                break
            audio = self.render(line)
            if not muted.is_set():
                winsound.PlaySound(audio, winsound.SND_MEMORY)

    def create_event(self, muted, status, details=None):
        import services
        if not services.can_create_event():
            return 'Reconnect Google Calendar in Orbit settings to add events.'

        def ask(prompt):
            if muted.is_set():
                return ''
            status('Speaking')
            self.speak(prompt, muted, public=prompt.startswith(('What should','When?','How long?')) and 'confirm event' not in prompt)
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
        return event_dialog(ask, services.create_event, muted, details)

    def transcribe(self, audio, result=None, elapsed=0):
        result = result or {}
        hint = result.get('text', '')
        tokens = result.get('result', [])
        wake = next((w for w in WAKE if hint.startswith(w+' ')), '')
        if wake and tokens:
            stop = tokens[len(wake.split())-1]['end']
            offset = int((stop-.04)*16000)*2 - (elapsed-len(audio))
            if 0 < offset < len(audio):
                audio = audio[offset:]

        rec = vosk.KaldiRecognizer(self.model, 16000)
        rec.AcceptWaveform(bytes(audio))
        words = json.loads(rec.FinalResult()).get('text', '')
        if 'open chrome' in hint:
            words = re.sub(r'\bopen (?:crime|crow|crone)\b', 'open chrome', words)
        if 'chat gee pee tea' in hint or 'chat g p t' in hint:
            words = re.sub(r'\b(?:chat|check) (?:g ?)+p ?t\b', 'chat g p t', words)
        if 'schedule' in hint or re.search(r'\b(tomorrow|today|tonight)\b', words):
            words = re.sub(r'^(?:shed you|shared you|shed your|schedule) (?:the |a )?', 'schedule ', words)
        return re.sub(r'^(?:hey |hi |a |the |hay )?(?:orbit|or bit|orb it|orbits|or but) *', '', words).strip()

    def respond(self, words, muted, status, dispatch):
        import services
        cmd, data = route(words)
        self.public = cmd in ('news','weather','wiki','chrome','chat','dashboard')
        if cmd == 'laptop':
            return dispatch(data)
        if cmd in ('news','wiki','weather','search'):
            import online
            status('Looking up')
            return online.answer(cmd,data)
        if cmd == 'talk':
            from eleven_voice import CHAT_OPT_IN
            self.public = CHAT_OPT_IN.exists()
            status('Thinking')
            return self.chat.answer(data)
        if cmd == 'event':
            return self.create_event(muted, status, data)
        if cmd == 'plan':
            try:
                return services.plan(day=data)
            except Exception:
                return 'I could not read Google Calendar. Check your connection.'
        if cmd == 'cancel':
            return 'Okay.'
        if cmd == 'unsupported':
            return 'I can add events and read your schedule. Please edit existing events in Calendar.'
        if cmd == 'range':
            return 'Try today, tomorrow, a weekday, or this weekend.'
        return dispatch(cmd)

    def listen(self, muted, status, dispatch):
        while True:
            if muted.is_set():
                self.chat.history.clear()
                time.sleep(.15)
                continue
            cmd = None
            spoken = None
            buffer = bytearray()
            elapsed = 0
            try:
                rec = self.recognizer()
                until = 0
                with sd.RawInputStream(channels=1, samplerate=16000, dtype='int16',blocksize=1600) as stream:
                    status('Ready')
                    while not muted.is_set():
                        audio, overflow = stream.read(1600)
                        if overflow:
                            break
                        elapsed += len(audio)
                        buffer.extend(bytes(audio))
                        del buffer[:-16000*2*15]
                        if until and time.monotonic()>until:
                            break
                        if not rec.AcceptWaveform(bytes(audio)):
                            continue
                        result = json.loads(rec.Result())
                        words = result.get('text','')
                        cmd=parse(words, bool(until))
                        if cmd == 'retry' or (until and not cmd and words):
                            spoken = bytes(buffer)
                            cmd = 'natural'
                            break
                        buffer.clear()
                        if cmd=='wake':
                            cmd = None
                            until=time.monotonic()+12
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
                    self.public = cmd in ('chrome','chat','help','dashboard')
                    if cmd == 'natural':
                        words = self.transcribe(spoken, result, elapsed)
                        reply = self.respond(words,muted,status,dispatch) if words and not muted.is_set() else 'Sorry, could you say that again?'
                    else:
                        reply=self.create_event(muted,status) if cmd=='event' else dispatch(cmd)
                    if reply and not muted.is_set():
                        status('Speaking')
                        self.speak(reply,muted,public=self.public)
                except Exception:
                    status('Check setup')
                    time.sleep(3)
