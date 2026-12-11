"""Incremental previous-season archive; no API key in output."""
import json, os, time, urllib.request, urllib.parse, urllib.error
from pathlib import Path
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
BASE='https://api.pitchapi.dev/v1/'
PLAYER_KEYS={'minutes_played','expected_goals','expected_assists','chances_created','total_shots','defensive_actions','accurate_passes'}
STAT_KEYS={'total_shots':'S','shots':'S','shots_on_target':'ST','shots_on_goal':'ST','corners':'C','corner_kicks':'C','fouls':'F','yellow_cards':'Y','red_cards':'R'}
STAT_TITLES={'total shots':'S','shots on target':'ST','corner kicks':'C','corners':'C','fouls committed':'F','yellow cards':'Y','red cards':'R'}

def get(path):
    req=urllib.request.Request(BASE+path,headers={'X-API-KEY':os.environ['PITCH_KEY']})
    with urllib.request.urlopen(req,timeout=25) as r: return json.load(r)['data']
def optional(path):
    try: return get(path)
    except urllib.error.HTTPError as e:
        if e.code in (404,422): return None
        raise

def number(v):
    try:
        n=float(v)
        return int(n) if n>=0 and n.is_integer() else None
    except (ValueError,TypeError,OverflowError): return None

def basic(m,stats):
    try: d=datetime.fromisoformat(m['time_utc'].replace('Z','+00:00')).astimezone(ZoneInfo('Europe/Rome')).date().isoformat()
    except (KeyError,ValueError,TypeError,AttributeError): return None
    h=(m.get('home_team') or {}).get('name'); a=(m.get('away_team') or {}).get('name')
    hg=number(m.get('score_home')); ag=number(m.get('score_away'))
    if not h or not a or hg is None or ag is None: return None
    row={'d':d,'l':'I1','h':h,'a':a,'HG':hg,'AG':ag}
    for p in (stats or {}).get('periods',[]):
        if p.get('period')!='All': continue
        for g in p.get('groups',[]):
            for i in g.get('items',[]):
                k=STAT_KEYS.get(i.get('key')) or STAT_TITLES.get(str(i.get('title','')).lower())
                if k:
                    for side,prefix in [('home','H'),('away','A')]:
                        v=number(i.get(side))
                        if v is not None: row[prefix+k]=v
    return row

def compact_players(data):
    if not isinstance(data,list): return None
    return [{'player':{'id':(p.get('player') or {}).get('id'),'name':(p.get('player') or {}).get('name')},'team_id':p.get('team_id'),'stats':[{'stats':{n:s for n,s in g.get('stats',{}).items() if s.get('key') in PLAYER_KEYS}} for g in p.get('stats',[])]} for p in data]
def referee(data):
    r=(data or {}).get('referee')
    if isinstance(r,dict): r=r.get('name') or r.get('full_name')
    return r if isinstance(r,str) and r.strip() else None

def build():
    now=datetime.now(timezone.utc); y=now.year-(now.month<7)-1; season=f'{y}/{y+1}'
    path=Path('history-data.json'); old=json.loads(path.read_text()) if path.exists() else {}
    archive=old.get('matches',{}) if old.get('season')==season else {}
    q=urllib.parse.urlencode({'season':season,'status':'played'}); data=get('leagues/l_0ALvwF/matches?'+q); matches=data if isinstance(data,list) else data['matches']
    if not matches: raise RuntimeError('Catalogo storico vuoto')
    pending=[m for m in matches if m['id'] not in archive]; failures=0
    for m in pending[:120]:
        mid=m['id']; prefix='matches/'+mid
        try:
            detail=optional(prefix); lineups=optional(prefix+'/lineups'); advanced=optional(prefix+'/advanced'); stats=optional(prefix+'/stats'); players=compact_players(optional(prefix+'/players'))
        except (urllib.error.URLError,TimeoutError) as e:
            print('Interruzione acquisizione:',type(e).__name__); failures+=1; break
        row=basic(m,stats)
        if row is None:
            print('Risultato non riconosciuto:',mid); continue
        archive[mid]={'match':m,'lineups':lineups,'advanced':advanced,'players':players,'row':row,'referee':referee(detail) or referee(m)}
        time.sleep(.1)
    if not archive: raise RuntimeError('Nessuna gara storica salvabile')
    output={'source':'PitchAPI','season':season,'updated_at':now.isoformat(),'expected':len(matches),'matches':archive}
    tmp=path.with_suffix('.tmp'); tmp.write_text(json.dumps(output,ensure_ascii=False,separators=(',',':'))); tmp.replace(path)
    print('Stagione:',season,'Archiviate:',len(archive),'Attese:',len(matches),'Con tattica:',sum(bool(r['advanced']) for r in archive.values()),'Con arbitro:',sum(bool(r['referee']) for r in archive.values()),'Interruzioni:',failures)
if __name__=='__main__': build()
