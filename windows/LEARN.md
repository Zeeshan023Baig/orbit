# Learn Python with Orbit

## Follow a meeting request

Open PowerShell in the repository root. On a Windows computer with Orbit installed, run this small experiment. It only parses text and prints the result. It never calls Google.

```powershell
Set-Location windows
@'
from datetime import datetime
from brain import route
from speech import event_time

action, details = route("add a meeting for today")
print(action, details)
now = datetime(2026, 12, 30, 10, 0)
start = event_time("seven thirty pm", now, details["when"])
print(start.strftime("%A %H:%M"))
'@ | & "$env:LOCALAPPDATA\OrbitAssistant\venv\Scripts\python.exe" -B -
```

The example sets a pretend clock to 10 in the morning. You should see the action `event`, a dictionary containing `title`, `when` and `length`, then `Wednesday 19:30`.

1. [brain.py](brain.py) uses `route` to choose an action. The two names before the equals sign capture the two values it returns. This is called unpacking.
2. [speech.py](speech.py) uses `event_dialog` to remember the day. The expression `details["when"]` looks up a value by its key. Passing that value to `event_time` lets a short reply like “seven thirty PM” complete the request.
3. [dashboard.py](dashboard.py) uses `typed_event` to show questions and a confirmation window. The voice path uses the same dialogue with spoken prompts. Both supply a function called `save` that the dialogue calls only after confirmation and a final time check.
4. [test_today.py](test_today.py) replaces the real save function with a mock. Checking `save.called` tells you whether Orbit would have tried to create an event.

Try changing the reply to `"22:15"`. Then try `"eight am"`. The second experiment raises `ValueError` because that time has already passed on the pretend clock.

## Follow one animation frame

In [dashboard.py](dashboard.py), find `animate`. Tkinter runs it again after a short delay. The line `self.win.after(delay,self.animate)` passes the function itself so Tkinter can call it later.

Inside `paint_core`, `dt` is elapsed time in seconds. Orbit adds a little to `self.phase` each frame. The rings use that changing value as an angle, while sine and cosine turn it into motion.

```python
x = centre_x + radius * math.cos(angle)
y = centre_y + radius * math.sin(angle)
```

Imagine a clock hand. At angle zero its tip is at three o'clock. At `math.pi / 2` it points down to six because canvas coordinates increase downwards. A negative speed reverses direction.

**Experiment** — Find the two satellite speeds `(1,-.62)`. Predict what happens if both are positive. To keep the dots aligned with the arcs, change the matching track speed in `draw` too. The installed app has its own copy of these files, so repository edits alone won't change the running orb.

## Run the meeting tests

From the `windows` directory, run

```powershell
& "$env:LOCALAPPDATA\OrbitAssistant\venv\Scripts\python.exe" -B -m unittest -v test_today
```
