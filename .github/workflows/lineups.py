import json, os, urllib.request, urllib.parse, urllib.error
from datetime import datetime, timezone, timedelta
from pathlib import Path
BASE='https://api.pitchapi.dev/v1/'
def get(path):
    req=urllib.request.Request(BASE+path,headers={'X-API-KEY':os.environ['PITCH_KEY']})
    with urllib.request.urlopen(req,timeout=30) as r: return json.load(r)['data']
def build():
    now=datetime.now(timezone.utc); y=now.year-(now.month<7)
    q=urllib.parse.urlencode({'season':f'{y}/{y+1}','status':'upcoming'})
    data=get('leagues/l_0ALvwF/matches?'+q); matches=data if isinstance(data,list) else data['matches']
    out={}; eligible=0
    # Small incremental archive of documented referee assignments.
    old=Path('lineup-data.json')
    try: refs=json.loads(old.read_text()).get('referees',{})
    except (OSError,ValueError): refs={}
    played=get('leagues/l_0ALvwF/matches?'+urllib.parse.urlencode({'season':f'{y}/{y+1}','status':'played'}))
    played=played if isinstance(played,list) else played['matches']
    def referee(m):
        r=m.get('referee')
        if isinstance(r,dict): return r.get('name') or r.get('full_name')
        return r if isinstance(r,str) and r.strip() else None
    for m in played:
        mid=m['id']
        if mid in refs and refs[mid].get('name'): continue
        try: detail=get('matches/'+mid)
        except urllib.error.HTTPError as e:
            if e.code not in (404,422): raise
            continue
        name=referee(detail)
        if name: refs[mid]={'name':name,'match':{k:m.get(k) for k in ('id','time_utc','home_team','away_team')}}
    print('Arbitri storici identificati:',len(refs))
    for m in matches:
        try: kickoff=datetime.fromisoformat(m['time_utc'].replace('Z','+00:00'))
        except (KeyError,ValueError,TypeError): continue
        if not now<kickoff<=now+timedelta(days=3): continue
        eligible+=1
        try: lineup=get('matches/'+m['id']+'/lineups')
        except urllib.error.HTTPError as e:
            if e.code not in (404,422): raise
            continue
        if not isinstance(lineup,dict): continue
        try: ref=referee(get('matches/'+m['id']))
        except urllib.error.HTTPError as e:
            if e.code not in (404,422): raise
            ref=None
        if datetime.now(timezone.utc)>=kickoff: continue
        out[m['id']]={'match':{k:m.get(k) for k in ('id','time_utc','home_team','away_team','status')},'lineups':lineup,'referee':ref,'observed_at':datetime.now(timezone.utc).isoformat()}
    Path('lineup-data.json').write_text(json.dumps({'source':'PitchAPI','updated_at':now.isoformat(),'eligible':eligible,'matches':out,'referees':refs},ensure_ascii=False,separators=(',',':')))
    print('Incontri prossimi:',eligible,'Risposte formazioni:',len(out))
if __name__=='__main__': build()
