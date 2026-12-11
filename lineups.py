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
        if datetime.now(timezone.utc)>=kickoff: continue
        out[m['id']]={'match':{k:m.get(k) for k in ('id','time_utc','home_team','away_team','status')},'lineups':lineup,'observed_at':datetime.now(timezone.utc).isoformat()}
    Path('lineup-data.json').write_text(json.dumps({'source':'PitchAPI','updated_at':now.isoformat(),'eligible':eligible,'matches':out},ensure_ascii=False,separators=(',',':')))
    print('Incontri prossimi:',eligible,'Risposte formazioni:',len(out))
if __name__=='__main__': build()
