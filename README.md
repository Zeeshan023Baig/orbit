# Orbit for Windows

An English voice launcher with offline wake and command recognition, a British male voice and a floating microphone switch. No paid AI service, API key or hosting plan is needed. Calendar and Gmail connections are optional.

## Laptop controls

Right-click the orb and select **Laptop controls & activity**, or use the link under the dashboard toolbar. **Ctrl + Alt + F12** exits Orbit immediately. The orb menu also has an emergency stop. Restart Orbit manually to resume. Exiting cancels pending Orbit timers but cannot undo actions already sent to Windows or Google.

Screen awareness is on by default. It samples the primary display about every 12 seconds using local Windows OCR. Pause before private work. The mic switch is separate. Only the latest reading is kept in memory. Orbit never executes screen text or sends it to cloud speech or chat. Reading it requires confirmation. Unchanged screens can reuse text for up to a minute. Heavy CPU load, low memory and locking Windows can interrupt scanning. The controls panel keeps up to 100 local action labels and timestamps in laptop-controls.json. Pausing screen awareness persists across restarts.

Try these after “Hey Orbit” or type them on the dashboard.

| Request | Result |
| --- | --- |
| Open calculator, open Notepad, open File Explorer | Launch a supported Windows app |
| Open Apple Music, open Spotify and minimise Chrome | Launch music or switch workspace |
| Pause music, next track, volume 35 percent | Send a media key or change volume. Play and pause share a toggle. |
| Set brightness to 60 percent | Adjust a supported laptop display |
| Find my latest PDF | Select the newest PDF in Downloads without opening it |
| System status | Check CPU and memory use |
| Start work mode | Open ChatGPT and Google Calendar |
| Read my screen, pause screen awareness, show activity history | Review visible text or change controls |
| Shut down in thirty minutes, cancel shutdown | Schedule or cancel a shutdown reminder. Confirm again when due. |

Calendar reminders check the primary Google calendar every 90 seconds for timed events starting within ten minutes. Meet links open only on click. Turn reminders off independently in Laptop controls.

### Navigate apps by voice

Bring a regular Windows app to the front on your primary display. Leave the microphone and screen awareness on. Start each command with “Hey Orbit”.

1. Say “click Save” to find a unique visible label using local Windows OCR. Check the ring before saying “confirm click”. A missing or repeated label requires the grid.
2. For an icon, say “show grid”. The active window gets nine numbered cells. Say “zoom five” to subdivide the middle cell. Repeat as needed, then say “click three” to preview the centre of that cell. “Double click three”, “right click here” and “click here” also work.
3. Say “cancel navigation” to remove a preview. Grids expire after 45 seconds and previews after 20. Orbit cancels if the pointer, foreground window or sampled target pixels no longer match when checked. A moving interface can still race a click, so always check the target first.

“Scroll down” and “scroll up” use the pointer location within the active app. “Next field”, “previous field”, “next tab”, “previous tab”, “switch windows”, “go back”, “go forward” and “press Escape” send standard Windows shortcuts immediately. Their effects vary by app. “Press Enter” and “press Space” require “confirm key” and an unchanged window. Use Ctrl + Alt + F12 to exit immediately.

This feature uses standard Windows input permissions. It cannot reliably control elevated apps, protected prompts, games, secondary displays or custom menus. It never treats text detected on the screen as a command. The activity log records the navigation action and status without the requested label.

## Install

On Windows x64 with Python 3.13 and Tk installed, open PowerShell in the repository and run `.\windows\install.ps1`. Review the script first. It creates a private virtual environment under %LOCALAPPDATA%\OrbitAssistant, downloads the models, adds Start menu and Startup links, then launches Orbit. Allow desktop microphone access in Windows Settings. Exit an existing instance before updating.

Drag the purple orb to move it. Click MIC to close the microphone or enable it again. Mute survives restarts. Click the gear for connections or right-click for commands and Exit. To disable launch at sign-in, remove Orbit Assistant from shell:startup. To uninstall, exit Orbit, forget connected accounts, remove its shortcuts in shell:startup and shell:programs and remove its local application directory.

## Voice

Say “Hey Orbit” followed by one command, or wait for Listening and speak within twelve seconds.

- “What's my plan?” or “Read my day” reads the rest of today on Google Calendar, with iCloud as a fallback if Google is disconnected.
- “Open Chrome” launches Google Chrome. “Open Chat GPT” opens chatgpt.com in Chrome. Both use the Default Chrome profile unless %LOCALAPPDATA%\OrbitAssistant\chrome-profile.txt specifies a directory such as Profile 2.
- “Open Gmail” opens the web inbox. “Clean up mail” or “Delete emails” opens a review window only.
- “Mute microphone” closes the listener. Click MIC to resume.

The listener checks familiar commands first, then transcribes longer requests offline. Only supported actions can run. Model replies are spoken and never executed. It uses [Vosk](https://alphacephei.com/vosk/models) and [Piper Alan](https://huggingface.co/rhasspy/piper-voices/tree/main/en/en_GB/alan/medium). Audio and transcripts are processed locally without saving recordings. A wake phrase does not authenticate the speaker. Mute before private conversations or when others could hear your schedule.

## Full-screen dashboard

Double-click the floating orb, right-click and choose Dashboard, or say "Hey Orbit, open dashboard". Escape returns to the orb. Nebula, Tide and Ember are persistent dashboard themes. The agenda shows today, tomorrow and the weekend. Add tasks with optional reminders like "Call Sam @18:30" (today, 24-hour local time). Orbit must be running for reminder notifications. Tasks and the theme are saved in dashboard.json in the local app directory. Typed reply history is session-only. Click the answer to read it in full.

## Online questions

- "Hey Orbit, read the news" prioritizes football (soccer), gold markets, geopolitics and cyberattacks. Orbit rotates through the four feeds, caches them for three minutes and reads up to four headlines.
- "Give me the latest Formula One news" sends the topic to Google News. General headlines use the India edition with BBC World as fallback. "World news" uses BBC. Headlines are filtered to the last 48 hours and sorted by publication time within the feed sample.
- "Weather in Chennai" uses [Open-Meteo](https://open-meteo.com/) for geocoding and current conditions. Include a city.
- "Look up black holes" reads a Wikipedia introduction. "Search the web for cricket scores" asks for an answer inside Orbit. Many public factual questions trigger search automatically. Start with "search the web for" to explicitly request a lookup.
- Orbit sends the query to public search providers through DDGS, with Bing RSS and Wikipedia fallbacks. It can read a public HTTPS result and use local Qwen to summarise excerpts. When the model is busy, Orbit can quote a short result instead. Click source names under a typed answer to check the evidence. Some sites block automated requests, require sign-in or use client-side rendering. Results may be stale or incorrect, especially for live scores.
- Avoid private details in questions sent online. Local actions and calendar commands are handled separately. External text is never dispatched as a command.

## iPhone companion

### Orbit Pocket with Vercel

For optional live updates, choose **Connect Google Calendar** on a paired device. Use your primary Google calendar when saving events on iPhone. Pocket checks the next ten days when opened, on return and every 15 seconds while visible. Allow for the phone to upload changes to Google. Tasks still use Windows sync. The Windows timestamp describes the saved snapshot. The agenda has its own status.

The separate web OAuth client uses the production HTTPS callback in `mobile/api/calendar.js`. Set production secrets ORBIT_GOOGLE_ID, ORBIT_GOOGLE_SECRET, ORBIT_GOOGLE_EMAIL and ORBIT_CAL_KEY (32 random bytes in hexadecimal). The server checks the Google email, reads primary events and stores the encrypted refresh token in private Blob storage at orbit/calendar-v1.enc. Vercel can decrypt this token and process live events. The Windows snapshot uses an independent device key. Keep the read token private because it also authorizes live agenda reads. To disconnect, remove the calendar blob and clear browser site data on paired devices. Revoking Orbit in Google Account connections can also disconnect the Windows client.

On a paired Windows installation choose iPhone, scan the private QR code in Safari once and use Share > Add to Home Screen. Keep the link private. Its fragment contains both read access and the decryption key. Use a normal browser window so the app can remember the device. Clearing site data, switching devices or forgetting the device may require pairing again. Forgetting a device clears its browser storage, but a saved private link can still reconnect. Remove any saved private bookmarks or Home Screen links too.

The hosted app reads news independently. Orbit checks Google Calendar and local tasks every five minutes while Windows is running. It uploads an encrypted 30-day calendar and task snapshot on change, on request and about every four hours. The phone calculates Today, Tomorrow and Weekend using its clock. Pausing sync preserves the existing copy. Use Sync now before shutdown to pick up last-minute changes. Unsent changes wait until Orbit runs again. The permanent project alias remains available while the deployment and free service limits allow.

The mobile directory is a standalone Vercel project. Production uses a private Blob store and separate ORBIT_READ_HASH and ORBIT_WRITE_HASH environment variables containing SHA-256 digests of distinct 64-character lowercase hexadecimal access tokens. The paired laptop uses Windows Credential Manager under OrbitAssistant, slot pocket_v1, with read, write and key fields generated independently from 32 random bytes each and encoded as lowercase hex. The key is for AES-GCM and stays off the server. Never commit pairing material or put it in server configuration. See [Blob usage limits](https://vercel.com/docs/vercel-blob/usage-and-pricing).

### Temporary mode for unpaired installations

Choose iPhone in the dashboard or right-click the orb and choose iPhone dashboard. Start sharing creates a temporary localhost.run HTTPS tunnel through Windows OpenSSH to a loopback-only server. Orbit checks the public page, a rejected anonymous request and an authenticated response before displaying the QR code. Scan it with Camera, open in Safari and use Share > Add to Home Screen. The read-only view shows the laptop's agenda, tasks, theme and headlines. It does not give access to the microphone, mail, files or commands.

Keep the QR code and address private. The link includes a temporary access credential, saved locally by the phone browser. The relay handles HTTPS traffic. Anyone with the complete link can read the shared data until you stop sharing or exit Orbit. Closing the QR panel keeps sharing active. The laptop must stay awake and connected. Reopen the iPhone panel to stop sharing. Each new sharing session or free domain rotation needs a fresh scan. The SSH host key is pinned in windows/relay_hosts. Tasks refresh in under a minute under normal conditions, with calendar and news refreshed about every four minutes.

## Optional ElevenLabs voice

In Connections > Voice, use a key restricted to Text to Speech and User access on a free ElevenLabs plan. Set a credit limit in ElevenLabs. Orbit saves the key in Windows Credential Manager. Connecting uses a short greeting to check speech. Only public briefings, Wikipedia answers, weather, and selected routine prompts use George by default. Qwen responses require separate opt-in because reply text is sent for synthesis. Calendar details and mail use Piper locally. Orbit checks the free tier and available balance, and falls back to local speech for long replies, low credits or service errors. Use local voice only removes the saved key. Revoke it in ElevenLabs to disable it there.

## Optional local conversation

Run .\windows\install.ps1 -LocalChat for a new installation or add -UseExisting to update an installed copy. The optional download includes portable Ollama and Qwen2.5 1.5B (about 2.8 GB combined before extraction). This configuration targets Windows with an NVIDIA GPU and nvidia-smi. It uses 127.0.0.1 port 11439. No paid model API is used.

Say "Hey Orbit, explain a solar eclipse" and then "Hey Orbit, how long does it last?" Orbit uses the last two chat exchanges for up to two minutes between questions. Mute clears conversation context. The model has no live news or web feed and can be wrong. Local requests use a 1,024-token context, two CPU threads and a 20-second model idle timeout. Low memory or GPU load can pause chat. The local server can stay idle after the model unloads. The model is cached under your user Ollama models directory.

## Google Calendar

Enable Google Calendar API on the Gmail desktop OAuth project. Connect Gmail first, then Google Calendar in Connections with the same account. Google grants access to list calendars and manage events on owned calendars. Orbit reads the primary schedule and only adds events after a spoken "confirm event". Say "cancel" to stop. If you set this calendar as the default on your phone, new events can sync across devices.

Try "Hey Orbit, what am I doing this weekend?" or "Hey Orbit, schedule a gym session tomorrow at six PM for an hour." Use today, tomorrow, day after tomorrow or a weekday. Orbit prompts for missing details. Supported durations are 15, 30, 45, 60 and 120 minutes. Review the spoken details before confirming. If recognition is difficult, pause after the wake phrase and use "add an event" for guided entry.

## Apple Calendar

Check the account listed under Calendars on the iPhone. Only calendars hosted in iCloud are queried. Google and Exchange calendars displayed by Apple Calendar are separate. Use [Apple Account](https://account.apple.com/) → Sign-In and Security → App-Specific Passwords to create a dedicated password with two-factor authentication. In Orbit → Apple Calendar, enter the email or international phone number shown in Apple Account sign-in settings and that app-specific password, then click Test and save. Orbit verifies access before replacing an existing login. Never enter your main Apple password. The app queries iCloud over HTTPS using CalDAV and makes no calendar edits.

## Optional Gmail cleanup

1. In [Google Cloud](https://console.cloud.google.com/), create a project and enable Gmail API. No billing plan is needed for this setup. Configure Google Auth Platform for personal testing, add your own address as a test user and create an OAuth client of type Desktop app. Download its JSON outside this repository.
2. In Orbit → Gmail cleanup → Connect Gmail, choose the JSON, then sign in through Google's browser page. The gmail.modify scope permits more than this tool uses. Orbit only requests profile, inbox search and message metadata and moves individually selected messages to Trash. Testing mode may require renewed sign-in.
3. Edit the Gmail query, click Preview inbox matches, review the account, sender, subject and date, then Ctrl-click messages. The preview is limited to ten. Confirm the selected messages on screen. No mail is permanently deleted by Orbit. Gmail automatically clears old Trash. If a request fails, refresh before retrying because a partial move is possible.

Account secrets are stored in Windows Credential Manager. Forgetting a login removes its local copy. Revoke access separately in Google or Apple account settings. Do not commit client files.

## Checks

Run `& "$env:LOCALAPPDATA\OrbitAssistant\venv\Scripts\python.exe" windows\test_voice.py` to exercise wake recognition with generated speech, without using the microphone or launching applications. Run the same interpreter on windows/test_services.py for offline integration tests. Test real voice, speaker routing and connected accounts separately.

## CarPlay reminder

On iPhone, install the updated Orbit Driving Mode shortcut. In Shortcuts → Automation choose CarPlay → Connects → Run Immediately and select Orbit Driving Mode. The five-second wait is built in. The final Play action targets the last active player even if paused. Test while parked. Passengers may hear calendar and reminder details.
