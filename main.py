"""Private football event monitor. No live odds or automated betting."""
import argparse
import logging
import os
import time
from datetime import datetime, timezone
import requests
from dotenv import load_dotenv

load_dotenv()
logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
LOG = logging.getLogger(__name__)
NAMES = ['Andrey Santos','David Brooks','Jefferson Lerma','Carlos Alcaraz','Wilfried Gnonto']
LIVE = {'2H','LIVE'}
GOALS = {'normal goal','own goal','penalty'}

def required(key):
    v = os.getenv(key, '').strip()
    if not v: raise ValueError(f'Missing variable: {key}')
    return v

def api(path, **params):
    r = requests.get('https://v3.football.api-sports.io/'+path, params=params,
                     headers={'x-apisports-key':required('FOOTBALL_API_KEY')}, timeout=20)
    if not r.ok: raise RuntimeError(f'Football API HTTP {r.status_code}')
    data=r.json()
    if data.get('errors'):
        errors=data['errors']
        known={'requests','rateLimit','rate_limit','plan','token','key','live','access','subscription','limit'}
        labels=sorted(k for k in errors if k in known) if isinstance(errors,dict) else []
        raise RuntimeError('Football API error categories: '+(', '.join(labels) or 'unclassified'))
    return data['response']

def live_premier_league():
    # The live parameter accepts 'all' or a hyphen-separated list of leagues.
    return [f for f in api('fixtures', live='all')
            if (f.get('league') or {}).get('id') == 39]

def telegram(method, **payload):
    try:
        r=requests.post('https://api.telegram.org/bot'+required('TELEGRAM_BOT_TOKEN')+'/'+method,
                        json=payload,timeout=20)
        data=r.json()
    except (requests.RequestException, ValueError):
        raise RuntimeError('Telegram request failed; check network and token') from None
    if not r.ok or not data.get('ok'):
        description=str(data.get('description','')).lower()
        reasons=('chat not found','not enough rights','bot is not a member','bot was kicked','chat_id is empty','message text is empty','unauthorized','forbidden','bot was blocked')
        reason=next((x for x in reasons if x in description),'unclassified error')
        raise RuntimeError(f'Telegram {method} failed (HTTP {r.status_code}): {reason}')
    return data['result']

def send(message):
    return telegram('sendMessage',chat_id=required('TELEGRAM_CHAT_ID'),text=message,disable_notification=False)

def store():
    from supabase import create_client
    return create_client(required('SUPABASE_URL'),required('SUPABASE_SECRET_KEY'))

def minute(e):
    t=e.get('time') or {}
    return (t.get('elapsed') or 0,t.get('extra') or 0)

def display_min(t): return str(t[0]) + ('+'+str(t[1]) if t[1] else '') + "′"

def actor(e, key='player'): return (e.get(key) or {}).get('id')

def type_of(e): return (e.get('type') or '').lower()

def evaluate(f, ids):
    """Return candidates only for internally consistent timelines and live matches."""
    fixture=f['fixture']; status=fixture['status']; teams=f['teams']; goals=f['goals']
    if status['short'] not in LIVE or (status.get('elapsed') or 0)<71: return []
    if not isinstance(f.get('events'),list): return []
    home,away=teams['home']['id'],teams['away']['id']
    score={home:0,away:0}; current={home:goals.get('home'),away:goals.get('away')}
    if None in current.values(): return []
    events=sorted(f['events'],key=minute)
    scored=[]
    for e in events:
        if type_of(e)!='goal': continue
        d=(e.get('detail') or '').lower(); team=(e.get('team') or {}).get('id')
        if d=='missed penalty': continue
        if d not in GOALS or team not in score: return []
        # API-Football goal team is the credited scoring team, including own goals.
        score[team]+=1; scored.append(e)
    if score!=current: return []  # missing or cancelled goals: fail closed
    result=[]
    for i,e in enumerate(events):
        if type_of(e)!='subst' or minute(e)[0]<71: continue
        pid=actor(e,'assist'); team=(e.get('team') or {}).get('id')
        if pid not in ids or team not in score: continue
        if any(minute(g)==minute(e) for g in scored): continue  # ambiguous score at entry
        if any(type_of(x)=='card' and actor(x)==pid for x in events): continue
        if any(type_of(x)=='subst' and actor(x)==pid for x in events[i+1:]): continue
        opponent=away if team==home else home
        entry={k:sum((g.get('team') or {}).get('id')==k and minute(g)<minute(e) for g in scored) for k in score}
        if entry[team]>=entry[opponent]: continue
        # Avoid stale substitution notices more than five match-clock minutes later.
        now=(status.get('elapsed') or 0,status.get('extra') or 0)
        age=sum(now)-sum(minute(e))
        if age<0 or age>5: continue
        result.append({'alert_id':f"late-card:{fixture['id']}:{pid}", 'fixture_id':fixture['id'],
                       'player_id':pid,'player_name':ids[pid], 'team':teams['home' if team==home else 'away']['name'],
                       'match':teams['home']['name']+' vs '+teams['away']['name'],
                       'entry_minute':display_min(minute(e)), 'current_minute':display_min(now),
                       'entry_score':f'{entry[team]}–{entry[opponent]}', 'current_score':f'{current[team]}–{current[opponent]}'})
    return result

def message(a):
    return (f"🟨 LATE SUBSTITUTE WATCH\n{a['player_name']} · {a['team']}\n{a['match']}\n"
            f"Entered: {a['entry_minute']} | Team score: {a['entry_score']} (losing)\n"
            f"Latest: {a['current_minute']} | Team score: {a['current_score']}\n"
            "No card recorded so far. Statistical watch only; not a predicted outcome.")

def deliver(db,a):
    # Unique primary key + ignore duplicate: claim before sending. Single worker only.
    row={'alert_id':a['alert_id'],'payload':a,'status':'claimed'}
    res=db.table('football_alerts').upsert(row,on_conflict='alert_id',ignore_duplicates=True).execute()
    if not res.data: return False
    try:
        sent=send(message(a))
    except Exception:
        # Delivery may have succeeded before timeout; do not blindly resend.
        db.table('football_alerts').update({'status':'delivery_uncertain'}).eq('alert_id',a['alert_id']).execute()
        raise
    db.table('football_alerts').update({'status':'sent','telegram_message_id':sent['message_id']}).eq('alert_id',a['alert_id']).execute()
    return True

def watch_ids():
    import json
    raw=json.loads(required('WATCHLIST_JSON'))
    if set(raw)!=set(NAMES) or len(set(raw.values()))!=5 or not all(type(v) is int and v>0 for v in raw.values()):
        raise ValueError('WATCHLIST_JSON must map the five full names to distinct confirmed numeric API player IDs')
    return {v:k for k,v in raw.items()}

def poll(db,ids):
    matches=live_premier_league()
    count=0
    for f in matches:
        for a in evaluate(f,ids):
            if deliver(db,a): count+=1
    LOG.info('Live fixtures: %d | New alerts: %d',len(matches),count)

def main():
    p=argparse.ArgumentParser(); p.add_argument('mode',nargs='?',default=os.getenv('APP_MODE','test'),choices=['test','live','once','chats','lookup']); p.add_argument('search',nargs='?'); args=p.parse_args()
    if args.mode=='chats':
        for u in telegram('getUpdates',allowed_updates=['channel_post','message','my_chat_member']):
            e=u.get('channel_post') or u.get('message') or u.get('my_chat_member') or {}; c=e.get('chat') or {}
            if c: print(c.get('title') or c.get('first_name'),c.get('id'))
        return
    if args.mode=='lookup':
        if not args.search: p.error('Provide a surname or search term')
        for r in api('players/profiles',search=args.search):
            a=r['player']; print(a['id'],a.get('name'),a.get('firstname'),a.get('lastname'),a.get('birth',{}).get('date'))
        return
    if args.mode=='test':
        db_ok=football_ok=telegram_ok=False
        LOG.info('TEST 1/3: Checking Supabase database')
        try:
            db=store()
            db.table('football_alerts').select('alert_id').limit(1).execute()
            db_ok=True
            LOG.info('PASS: Supabase')
        except Exception as e:
            LOG.error('FAIL: Supabase (%s)',type(e).__name__)
        LOG.info('TEST 2/3: Checking API-Football live fixtures')
        try:
            matches=live_premier_league()
            football_ok=True
            LOG.info('PASS: API-Football (%d live fixtures)',len(matches))
        except Exception as e:
            LOG.error('FAIL: API-Football (%s)',type(e).__name__)
            if type(e) is RuntimeError and str(e).startswith(('Football API HTTP ','Football API error categories: ')):
                LOG.error('%s',str(e))
        LOG.info('TEST 3/3: Checking Telegram independently')
        try:
            send('✅ Football Alert Centre — Telegram connection test\n'
                 f'Supabase: {"PASS" if db_ok else "FAIL"}\n'
                 f'Football API: {"PASS" if football_ok else "FAIL"}\n'
                 'Telegram delivery: successful if you receive this message.\nThis is a test, not a live alert.')
            telegram_ok=True
            LOG.info('PASS: Telegram')
        except Exception as e:
            LOG.error('FAIL: Telegram (%s)',type(e).__name__)
            if type(e) is RuntimeError and str(e).startswith(('Telegram sendMessage failed (HTTP ','Telegram request failed;')):
                LOG.error('%s',str(e))
        LOG.info('Connection checks: Supabase=%s Football=%s Telegram=%s',db_ok,football_ok,telegram_ok)
        LOG.info('Test complete; exiting normally to avoid restart loops. Live monitoring is NOT active.')
        return
    db=store()
    ids=watch_ids(); required('TELEGRAM_CHAT_ID'); required('TELEGRAM_BOT_TOKEN')
    interval=int(os.getenv('POLL_SECONDS','900'))
    if interval<15: raise ValueError('POLL_SECONDS must be at least 15')
    while True:
        try: poll(db,ids)
        except Exception as e:
            # Avoid leaking tokens/headers or remote payloads in cloud logs.
            LOG.error('Polling failed (%s); check credentials, API quota and database setup',type(e).__name__)
            if args.mode=='once': raise SystemExit(1)
            time.sleep(max(interval,60)); continue
        if args.mode=='once': return
        time.sleep(interval)

if __name__=='__main__':
    try: main()
    except Exception as e:
        LOG.error('Startup failed (%s). %s',type(e).__name__,'Check configuration and service access.')
        raise SystemExit(1)
