import io, wave, json, array
from speech import Voice, parse

def check():
    v=Voice()
    for phrase, expected in [('Hey Orbit, add an event.', 'event'),('Hey Orbit, open Chrome.', 'chrome'),('Hey Orbit, open Chat G P T.', 'chat'),("Hey Orbit, what's my plan?",'plan'),('Hey Orbit, clean up mail.','mail'),('Open Chrome.',None)]:
        r=v.recognizer()
        with wave.open(io.BytesIO(v.render(phrase))) as f:
            samples=array.array('h',f.readframes(f.getnframes()))
            rate=f.getframerate()
            audio=array.array('h',(samples[int(i*rate/16000)] for i in range(int(len(samples)*16000/rate))))
        r.AcceptWaveform(audio.tobytes())
        words=json.loads(r.FinalResult())['text']
        print(phrase,words,parse(words)==expected,flush=True)
if __name__=='__main__':
    check()
