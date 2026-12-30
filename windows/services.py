import json, re, os, subprocess, webbrowser
from pathlib import Path
from datetime import datetime, timedelta, date, time
from keyring.backends.Windows import WinVaultKeyring

vault = WinVaultKeyring()
SERVICE = 'OrbitAssistant'
SCOPE = 'https://www.googleapis.com/auth/gmail.modify'
MAIL = 'https://gmail.googleapis.com/gmail/v1/users/me/'
ROOT = Path(os.environ['LOCALAPPDATA']) / SERVICE


def agenda(credentials=None):
    import caldav

    raw = credentials or vault.get_password(SERVICE, 'calendar')
    if not raw:
        return 'Please connect iCloud Calendar in Orbit settings first.'
    user, password = json.loads(raw)
    zone = datetime.now().astimezone().tzinfo
    now = datetime.now(zone)
    tomorrow = datetime.combine(now.date()+timedelta(days=1), time.min, zone)
    events = []
    with caldav.DAVClient(url='https://caldav.icloud.com/', username=user,
                          password=password, timeout=12, enable_rfc6764=False) as client:
        for cal in client.principal().calendars():
            for obj in cal.search(start=now, end=tomorrow, event=True, expand=True):
                for item in obj.icalendar_instance.walk('VEVENT'):
                    if str(item.get('STATUS')) == 'CANCELLED':
                        continue
                    dt = item.decoded('DTSTART')
                    label = 'All day'
                    if isinstance(dt, datetime):
                        dt = dt.astimezone(zone)
                        label = 'In progress' if dt < now else dt.strftime('%I:%M %p')
                    else:
                        dt = datetime.combine(dt, time.min, zone)
                    events.append((dt, label + ', ' + str(item.get('SUMMARY','Busy'))[:100]))
    return ('Your schedule. ' + '. '.join(v for _,v in sorted(events))) if events else 'No remaining iCloud events today.'


def connect_mail(path):
    from google_auth_oauthlib.flow import InstalledAppFlow
    config = json.loads(Path(path).read_text())['installed']
    if config['auth_uri'] != 'https://accounts.google.com/o/oauth2/auth' or config['token_uri'] != 'https://oauth2.googleapis.com/token':
        raise ValueError('Expected Google desktop client')
    flow = InstalledAppFlow.from_client_config({'installed':config}, scopes=[SCOPE])
    creds = flow.run_local_server(host='127.0.0.1', port=0, timeout_seconds=150,
                                  prompt='consent', open_browser=True)
    if not creds.refresh_token:
        raise ValueError('No refresh token')
    profile = session(creds).get(MAIL+'profile',timeout=12)
    profile.raise_for_status()
    vault.set_password(SERVICE, 'gmail', creds.to_json(strip=['token','id_token']))
    return profile.json()['emailAddress']


def session(creds=None):
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import AuthorizedSession
    if creds is None:
        raw = vault.get_password(SERVICE, 'gmail')
        if not raw:
            raise ValueError('Connect Gmail first')
        creds = Credentials.from_authorized_user_info(json.loads(raw), [SCOPE])
    return AuthorizedSession(creds)


def preview(query):
    with session() as s:
        def get(path, **params):
            response = s.get(MAIL+path, params=params, timeout=12)
            response.raise_for_status()
            return response.json()
        account = get('profile')['emailAddress']
        rows = []
        for msg in get('messages',q=query, labelIds='INBOX', maxResults=10).get('messages',[]):
            item = get('messages/'+msg['id'],format='metadata', metadataHeaders=['From','Subject','Date'])
            h = {p['name'].lower():p['value'] for p in item['payload']['headers']}
            rows.append((msg['id'],' | '.join(' '.join(h.get(k,'').split())[:110] for k in ('from','subject','date'))))
        return account, rows


def trash(account, ids):
    with session() as s:
        profile = s.get(MAIL+'profile',timeout=12)
        profile.raise_for_status()
        if profile.json()['emailAddress'] != account:
            raise ValueError('Account changed')
        for mid in ids:
            if not re.fullmatch('[a-zA-Z0-9_-]+',mid):
                raise ValueError('Unexpected message ID')
            s.post(MAIL+'messages/'+mid+'/trash', timeout=12).raise_for_status()
    return 'Moved to Trash.'


def apple_login(identity):
    value = identity.strip()
    if re.fullmatch(r'[^@\s]+@[^@\s]+', value):
        return value
    phone = re.sub(r'[\s()-]', '', value)
    if re.fullmatch(r'\+[1-9][0-9]{6,14}', phone):
        return phone
    raise ValueError('Use your Apple Account email or phone number including the country code.')


def check_calendar(user=None, password=None):
    candidate = json.dumps([apple_login(user), password]) if user else None
    try:
        result = agenda(candidate)
    except Exception as err:
        status = getattr(err, 'status', None)
        if status in (401, 403):
            return f'Apple denied access ({status}). Check the Apple sign-in ID and app-specific password. Saved login unchanged.'
        return 'Calendar check failed. Check the network and iCloud service. Saved login unchanged.'
    if candidate:
        vault.set_password(SERVICE, 'calendar', candidate)
        return 'Connected. Your verified calendar login is saved.'
    return result if result.startswith('Please connect') else 'Connected. Orbit can read your iCloud schedule.'


def launch(name):
    profile_file = ROOT / 'chrome-profile.txt'
    profile = profile_file.read_text(encoding='utf-8-sig').strip() if profile_file.exists() else 'Default'
    if not re.fullmatch(r'Default|Profile [0-9]+', profile):
        return 'Check the Orbit Chrome profile setting.'
    for root in ('PROGRAMFILES','PROGRAMFILES(X86)','LOCALAPPDATA'):
        exe = Path(os.environ.get(root,'C:/Program Files'))/'Google/Chrome/Application/chrome.exe'
        if exe.is_file():
            args = [str(exe), '--profile-directory=' + profile]
            if name == 'chat':
                args.append('https://chatgpt.com/')
            else:
                args.append('--new-window')
            subprocess.Popen(args)
            return 'Opening Chat GPT.' if name == 'chat' else 'Opening Chrome.'
    return 'Chrome was not found.'


GOOGLE_SCOPES = ['https://www.googleapis.com/auth/calendar.events.owned',
                 'https://www.googleapis.com/auth/calendar.calendarlist.readonly']
CAL_API = 'https://www.googleapis.com/calendar/v3/'


def connect_google_calendar(expected=None):
    from google_auth_oauthlib.flow import InstalledAppFlow
    raw = vault.get_password(SERVICE, 'gmail')
    if not raw:
        raise ValueError('Connect Gmail first')
    client = json.loads(raw)
    if not expected:
        with session() as mail:
            profile = mail.get(MAIL+'profile', timeout=12)
            profile.raise_for_status()
            expected = profile.json()['emailAddress']
    config = dict(client_id=client['client_id'], client_secret=client['client_secret'],
                  auth_uri='https://accounts.google.com/o/oauth2/auth',
                  token_uri='https://oauth2.googleapis.com/token',
                  redirect_uris=['http://localhost'])
    flow = InstalledAppFlow.from_client_config({'installed': config}, scopes=GOOGLE_SCOPES)
    creds = flow.run_local_server(host='127.0.0.1', port=0, timeout_seconds=900,
                                  login_hint=expected, prompt='consent',
                                  authorization_prompt_message=None,
                                  success_message='Return to Orbit to check the calendar connection.')
    if not creds.refresh_token or not set(GOOGLE_SCOPES).issubset(creds.granted_scopes or creds.scopes):
        raise ValueError('Calendar permissions missing')
    with session(creds) as google:
        response = google.get(CAL_API+'users/me/calendarList/primary',
                              params={'fields':'id'}, timeout=12)
        response.raise_for_status()
        if response.json()['id'].casefold() != expected.casefold():
            raise ValueError('Google account mismatch')
        google_schedule(google)
    vault.set_password(SERVICE, 'google_calendar', creds.to_json(strip=['token','id_token']))
    return 'Google Calendar connected for ' + expected


def google_schedule(google, now=None, day='today'):
    now = now or datetime.now().astimezone()
    names = 'monday tuesday wednesday thursday friday saturday sunday'.split()
    if day in names:
        offset = (names.index(day)-now.weekday()) % 7
    elif day == 'weekend':
        offset = max(0,5-now.weekday())
    else:
        offset = {'today':0, 'tonight':0, 'tomorrow':1, 'day after tomorrow':2}[day]
    if offset:
        now = datetime.combine(now.date()+timedelta(days=offset), time.min).astimezone()
    if day == 'tonight' and now.hour < 18:
        now = now.replace(hour=18,minute=0,second=0,microsecond=0)
    span = 2 if day == 'weekend' and now.weekday()==5 else 1
    end = datetime.combine(now.date()+timedelta(days=span), time.min).astimezone()
    params = dict(timeMin=now.isoformat(), timeMax=end.isoformat(), singleEvents='true',
                  orderBy='startTime', fields='nextPageToken,items(status,summary,start,attendees(self,responseStatus))')
    events = []
    while True:
        response = google.get(CAL_API+'calendars/primary/events', params=params, timeout=12)
        response.raise_for_status()
        data = response.json()
        for event in data.get('items', []):
            if event.get('status') == 'cancelled' or any(
                    a.get('self') and a.get('responseStatus') == 'declined'
                    for a in event.get('attendees', [])):
                continue
            start = event['start'].get('dateTime')
            label = 'All day'
            if start:
                dt = datetime.fromisoformat(start.replace('Z', '+00:00')).astimezone()
                label = 'In progress' if dt < now else dt.strftime('%I:%M %p')
            if day == 'weekend':
                event_date = dt.date() if start else date.fromisoformat(event['start']['date'])
                label = max(event_date, now.date()).strftime('%A ') + label
            events.append(label + ', ' + (event.get('summary') or 'Busy')[:100])
        if not data.get('nextPageToken'):
            break
        params['pageToken'] = data['nextPageToken']
    if day != 'today' and not events:
        return 'No events for ' + ('this weekend' if day == 'weekend' else day) + '.'
    return 'Your schedule. ' + '. '.join(events) if events else 'No remaining Google Calendar events today.'


def plan(google_only=False, day='today'):
    from google.oauth2.credentials import Credentials
    raw = vault.get_password(SERVICE, 'google_calendar')
    if not raw:
        if day == 'today' and not google_only and vault.get_password(SERVICE, 'calendar'):
            return agenda()
        return 'Please connect Google Calendar in Orbit settings first.'
    with session(Credentials.from_authorized_user_info(json.loads(raw))) as google:
        return google_schedule(google, day=day)


def can_create_event():
    raw = vault.get_password(SERVICE, 'google_calendar')
    return bool(raw and GOOGLE_SCOPES[0] in json.loads(raw).get('scopes', []))


def create_event(title, start, end):
    from google.oauth2.credentials import Credentials
    from uuid import uuid4
    info = json.loads(vault.get_password(SERVICE, 'google_calendar'))
    if GOOGLE_SCOPES[0] not in info.get('scopes', []):
        raise ValueError('Reconnect Google Calendar')
    body = {'id': uuid4().hex, 'summary': title,
            'start': {'dateTime': start.isoformat()}, 'end': {'dateTime': end.isoformat()}}
    with session(Credentials.from_authorized_user_info(info)) as google:
        response = google.post(CAL_API+'calendars/primary/events', json=body,
                               params={'fields':'id,status'}, timeout=15)
        response.raise_for_status()
        result = response.json()
        if result.get('id') != body['id'] or result.get('status') != 'confirmed':
            raise ValueError('Save not verified')
