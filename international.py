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


# Independent archives. Current-season matches first; bounded requests per run.
LEAGUES={'E0':('ENG',('Premier League',)), 'SP1':('ESP',('LaLiga','La Liga')), 'D1':('GER',('Bundesliga',)), 'F1':('FRA',('Ligue 1',))}
COUNTRIES={'ENG':{'eng','gb','england','inghilterra'},'ESP':{'esp','es','spain','spagna'},'GER':{'ger','de','deu','germany','germania'},'FRA':{'fra','fr','france','francia'}}
def records(data,key):
    return data if isinstance(data,list) else data[key]
def resolve(catalog,code):
    country,names=LEAGUES[code]
    def valid(l):
        c=l.get('country'); vals=[l.get('country_code'),c]
        if isinstance(c,dict): vals.extend(c.values())
        return str(l.get('name','')).casefold() in {n.casefold() for n in names} and any(str(x).strip().lower() in COUNTRIES[country] for x in vals)
    found=[l for l in catalog if valid(l)]
    if len(found)!=1: raise RuntimeError(f'{code}: identificazione non univoca ({len(found)})')
    return found[0]['id']
def atomic(path,data):
    tmp=path.with_suffix('.tmp'); tmp.write_text(json.dumps(data,ensure_ascii=False,separators=(',',':'))); tmp.replace(path)
def meta(m): return {k:m.get(k) for k in ('id','time_utc','home_team','away_team','status','score_home','score_away')}
def build():
    from datetime import timedelta
    now=datetime.now(timezone.utc); y=now.year-(now.month<7); current=f'{y}/{y+1}'; previous=f'{y-1}/{y}'
    catalog=records(get('leagues'),'leagues'); errors=[]
    for code in LEAGUES:
        try:
            lid=resolve(catalog,code); path=Path(f'international-{code}.json')
            old=json.loads(path.read_text()) if path.exists() else {}
            archive=old.get('matches',{}) if old.get('league_id')==lid else {}
            expected={}; pending=[]; allowed=set()
            for season in (current,previous):
                ms=records(get(f'leagues/{lid}/matches?'+urllib.parse.urlencode({'season':season,'status':'played'})),'matches')
                expected[season]=len(ms); allowed.update(m['id'] for m in ms)
                pending.extend((season,m) for m in sorted(ms,key=lambda m:m.get('time_utc') or '',reverse=True) if m['id'] not in archive)
            archive={k:v for k,v in archive.items() if k in allowed}
            # Keep recent and old season distinct. Retry incomplete rows on future runs.
            for season,m in pending[:100]:
                mid=m['id']; p='matches/'+mid
                detail=optional(p); lineups=optional(p+'/lineups'); advanced=optional(p+'/advanced'); stats=optional(p+'/stats'); players=compact_players(optional(p+'/players'))
                row=basic(m,stats)
                if row is None: print(code,'risultato non riconosciuto',mid); continue
                row['l']=code
                archive[mid]={'match':meta(m),'lineups':lineups,'advanced':advanced,'players':players,'row':row,'referee':referee(detail) or referee(m),'season':season}
                time.sleep(.15)
            upcoming=records(get(f'leagues/{lid}/matches?'+urllib.parse.urlencode({'season':current,'status':'upcoming'})),'matches')
            fixtures=[]; snapshots={}
            for m in upcoming:
                try: kickoff=datetime.fromisoformat(m['time_utc'].replace('Z','+00:00'))
                except (KeyError,ValueError,TypeError,AttributeError): continue
                if kickoff<=now: continue
                fixtures.append(meta(m))
                if kickoff>now+timedelta(days=4): continue
                p='matches/'+m['id']; detail=optional(p); lineup=optional(p+'/lineups'); observed=datetime.now(timezone.utc)
                if observed<kickoff: snapshots[m['id']]={'match':meta(m),'lineups':lineup,'referee':referee(detail) or referee(m),'referee_source':'PitchAPI','observed_at':observed.isoformat()}
            output={'source':'PitchAPI','league':code,'league_id':lid,'updated_at':datetime.now(timezone.utc).isoformat(),'expected':expected,'matches':archive,'fixtures':fixtures,'prematch':snapshots}
            atomic(path,output)
            print(code,'archiviate',len(archive),'attese',expected,'tattica',sum(bool(r['advanced']) for r in archive.values()),'fixture',len(fixtures),'XI',sum(bool(r['lineups']) for r in snapshots.values()),flush=True)
        except Exception as e:
            # Never log headers or credentials. Existing archive remains intact.
            print(code,'errore',type(e).__name__,getattr(e,'code',''),flush=True); errors.append(code)
            if isinstance(e,urllib.error.HTTPError) and e.code in (401,403,429): break
    if errors: raise RuntimeError('Acquisizione incompleta: '+','.join(errors))
if __name__=='__main__': build()
