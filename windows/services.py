import json, re, os, subprocess, webbrowser
from pathlib import Path
from datetime import datetime, timedelta, date, time
from keyring.backends.Windows import WinVaultKeyring

vault = WinVaultKeyring()
SERVICE = 'OrbitAssistant'
SCOPE = 'https://www.googleapis.com/auth/gmail.modify'
MAIL = 'https://gmail.googleapis.com/gmail/v1/users/me/'
ROOT = Path(os.environ['LOCALAPPDATA']) / SERVICE


def agenda():
    import caldav

    raw = vault.get_password(SERVICE, 'calendar')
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


def launch(name):
    if name == 'chat':
        webbrowser.open('https://chatgpt.com/')
        return 'Opening Chat GPT.'
    for root in ('PROGRAMFILES','PROGRAMFILES(X86)','LOCALAPPDATA'):
        exe = Path(os.environ.get(root,'C:/Program Files'))/'Google/Chrome/Application/chrome.exe'
        if exe.is_file():
            subprocess.Popen([str(exe)])
            return 'Opening Chrome.'
    return 'Chrome was not found.'

