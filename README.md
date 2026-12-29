# Orbit for Windows

An English voice launcher with offline wake and command recognition, a British male voice and a floating microphone switch. No paid AI service, API key or hosting plan is needed. Calendar and Gmail connections are optional.

## Install

On Windows x64 with Python 3.13 and Tk installed, open PowerShell in the repository and run `.\windows\install.ps1`. Review the script first. It creates a private virtual environment under %LOCALAPPDATA%\OrbitAssistant, downloads the models, adds Start menu and Startup links, then launches Orbit. Allow desktop microphone access in Windows Settings. Exit an existing instance before updating.

Drag the purple orb to move it. Click MIC to close the microphone or enable it again. Mute survives restarts. Click the gear for connections or right-click for commands and Exit. To disable launch at sign-in, remove Orbit Assistant from shell:startup. To uninstall, exit Orbit, forget connected accounts, remove its shortcuts in shell:startup and shell:programs and remove its local application directory.

## Voice

Say “Hey Orbit” followed by one command, or wait for Listening and speak within six seconds.

- “What's my plan?” or “Read my day” reads remaining iCloud events, including all-day events.
- “Open Chrome” launches Google Chrome. “Open Chat GPT” opens chatgpt.com in Chrome. Both use the Default Chrome profile unless %LOCALAPPDATA%\OrbitAssistant\chrome-profile.txt specifies a directory such as Profile 2.
- “Open Gmail” opens the web inbox. “Clean up mail” or “Delete emails” opens a review window only.
- “Mute microphone” closes the listener. Click MIC to resume.

The listener matches a fixed set of phrases and never executes arbitrary dictated commands. It uses [Vosk](https://alphacephei.com/vosk/models) and [Piper Alan](https://huggingface.co/rhasspy/piper-voices/tree/main/en/en_GB/alan/medium). Audio and transcripts are processed locally without saving recordings. A wake phrase does not authenticate the speaker. Mute before private conversations or when others could hear your schedule.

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
