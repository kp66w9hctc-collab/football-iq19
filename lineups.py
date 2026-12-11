import json, os, re, unicodedata, urllib.request, urllib.parse, urllib.error
from datetime import datetime, timezone, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
BASE='https://api.pitchapi.dev/v1/'
ROME=ZoneInfo('Europe/Rome')
# Verified backup for the published 15th round only. Never extrapolate it.
ROUND_SOURCE='https://www.napolimagazine.com/in-evidenza/articolo/serie-a-napoli-milan-arbitra-marcenaro-di-genova-ecco-tutte-le-altre-designazioni-10-12-2026?categoryId=12'
ROUND_PUBLISHED='2026-12-10'
ROUND_15={
 ('2026-12-11','udinese','frosinone'):'Calzavara',
 ('2026-12-12','cagliari','venezia'):'Feliciani',
 ('2026-12-12','lecce','sassuolo'):'Mariani',
 ('2026-12-12','como','bologna'):'Guida',
 ('2026-12-13','lazio','roma'):'Maresca',
 ('2026-12-13','inter','torino'):'Zufferli',
 ('2026-12-13','parma','fiorentina'):'Massa',
 ('2026-12-13','napoli','milan'):'Matteo Marcenaro',
 ('2026-12-14','atalanta','genoa'):'Pairetto',
 ('2026-12-14','juventus','monza'):'Marchetti',
}
def key(s):
    s=re.sub('[^a-z0-9]','',unicodedata.normalize('NFKD',str(s or '')).lower())
    return {'acmilan':'milan','sscnapoli':'napoli','asroma':'roma','sslazio':'lazio','intermilan':'inter','internazionale':'inter','fcinternazionalemilano':'inter','uslecce':'lecce','acmonza':'monza','parmacalcio1913':'parma'}.get(s,s)
def get(path):
    req=urllib.request.Request(BASE+path,headers={'X-API-KEY':os.environ['PITCH_KEY']})
    with urllib.request.urlopen(req,timeout=30) as r: return json.load(r)['data']
def optional(path):
    try: return get(path)
    except urllib.error.HTTPError as e:
        if e.code not in (404,422): raise
        print('Dato non disponibile:',path,e.code); return None
def referee(m):
    if not isinstance(m,dict): return None
    if isinstance(m.get('match'),dict):
        nested=referee(m['match'])
        if nested: return nested
    r=m.get('referee')
    if isinstance(r,dict): r=r.get('name') or r.get('full_name') or r.get('fullName')
    return r.strip() if isinstance(r,str) and r.strip() else None
def kickoff_of(m):
    try:
        t=datetime.fromisoformat(m['time_utc'].replace('Z','+00:00'))
        return t if t.tzinfo else None
    except (KeyError,ValueError,TypeError,AttributeError): return None
def matchmeta(m):
    return {k:m.get(k) for k in ('id','time_utc','home_team','away_team','status')}
def collect_upcoming(matches,now,fetch=optional,clock=lambda:datetime.now(timezone.utc)):
    out={}; eligible=0
    for m in matches:
        kickoff=kickoff_of(m)
        if not kickoff or not now<kickoff<=now+timedelta(days=4): continue
        eligible+=1; mid=m['id']
        # The referee can be known several days before the XI is released.
        detail=fetch('matches/'+mid)
        ref=referee(detail) or referee(m); source='PitchAPI' if ref else None
        source_url=None; published=None
        if not ref:
            k=(kickoff.astimezone(ROME).date().isoformat(),key((m.get('home_team') or {}).get('name')),key((m.get('away_team') or {}).get('name')))
            if k in ROUND_15 and now.astimezone(ROME).date().isoformat()>=ROUND_PUBLISHED:
                ref=ROUND_15[k];source='Designazioni AIA riprese da Napoli Magazine';source_url=ROUND_SOURCE;published=ROUND_PUBLISHED
        lineup=fetch('matches/'+mid+'/lineups')
        if not isinstance(lineup,dict): lineup=None
        observed=clock()
        if observed>=kickoff: continue
        out[mid]={'match':matchmeta(m),'lineups':lineup,'referee':ref,'referee_source':source,'referee_url':source_url,'referee_published':published,'observed_at':observed.isoformat()}
    return out,eligible
def build():
    now=datetime.now(timezone.utc); y=now.year-(now.month<7)
    def matches(status):
        q=urllib.parse.urlencode({'season':f'{y}/{y+1}','status':status})
        data=get('leagues/l_0ALvwF/matches?'+q)
        return data if isinstance(data,list) else data['matches']
    upcoming=matches('upcoming');played=matches('played')
    old=Path('lineup-data.json')
    try: refs=json.loads(old.read_text()).get('referees',{})
    except (OSError,ValueError): refs={}
    for m in played:
        mid=m['id']
        if mid in refs and refs[mid].get('name'): continue
        name=referee(m) or referee(optional('matches/'+mid))
        if name: refs[mid]={'name':name,'match':matchmeta(m)}
    out,eligible=collect_upcoming(upcoming,now)
    output={'source':'PitchAPI','updated_at':datetime.now(timezone.utc).isoformat(),'eligible':eligible,'matches':out,'referees':refs}
    old.write_text(json.dumps(output,ensure_ascii=False,separators=(',',':')))
    print('Arbitri storici identificati:',len(refs))
    print('Incontri prossimi:',eligible,'Archiviati:',len(out))
    print('Designazioni disponibili:',sum(bool(r['referee']) for r in out.values()))
    print('XI completi:',sum(isinstance(r['lineups'],dict) and all(len((r['lineups'].get(s) or {}).get('starters') or [])==11 for s in ('home','away')) for r in out.values()))
    for r in out.values():
        print(r['match']['time_utc'], (r['match']['home_team'] or {}).get('name'), '-', (r['match']['away_team'] or {}).get('name'), '| arbitro:',r['referee'] or 'non disponibile','| fonte:',r['referee_source'] or '—')
if __name__=='__main__': build()
