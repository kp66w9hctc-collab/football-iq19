import json, os, urllib.request, urllib.parse, urllib.error, time
from datetime import datetime, timezone
from pathlib import Path
BASE='https://api.pitchapi.dev/v1/'
def get(path):
    req=urllib.request.Request(BASE+path,headers={'X-API-KEY':os.environ['PITCH_KEY']})
    with urllib.request.urlopen(req,timeout=30) as r: return json.load(r)['data']
def records(x,key): return x if isinstance(x,list) else x[key]
def sides(m): return [m.get(k+'_team',{}) for k in ('home','away')]
def build():
    now=datetime.now(timezone.utc); y=now.year-(now.month<7); season=f'{y}/{y+1}'
    q=urllib.parse.urlencode({'season':season,'status':'played'})
    leagues=records(get('leagues'),'leagues')
    domestic=records(get('leagues/l_0ALvwF/matches?'+q),'matches')
    ids={t.get('id') for m in domestic for t in sides(m) if isinstance(t,dict) and t.get('id')}
    if len(ids)<15: raise RuntimeError('Identita squadre Serie A non verificata')
    path=Path('cup-data.json'); old=json.loads(path.read_text()) if path.exists() else {}
    archive=old.get('matches',{}); selected=[]; missing=[]
    targets=['champions league','europa league','conference league','coppa italia','supercoppa italiana']
    for target in targets:
        found=[l for l in leagues if l.get('name','').lower() in (target,'uefa '+target,'uefa europa conference league' if target=='conference league' else target) and (target not in targets[3:] or l.get('country_code')=='ITA')]
        if len(found)!=1: missing.append(target); continue
        l=found[0]; selected.append(l['name']); matches=records(get('leagues/'+l['id']+'/matches?'+q),'matches')
        for m in matches:
            if not any(t.get('id') in ids for t in sides(m) if isinstance(t,dict)): continue
            mid=m['id']; r=archive.get(mid,{})
            r.update(match=m,competition=l['name'],competition_id=l['id'])
            for endpoint in ['lineups','advanced','players']:
                if r.get(endpoint): continue
                try:
                    v=get('matches/'+mid+'/'+endpoint)
                    if endpoint=='players' and isinstance(v,list):
                        v=[{'player':p.get('player',{}),'team_id':p.get('team_id'),'stats':[{'stats':{n:s for n,s in g.get('stats',{}).items() if s.get('key') in ['minutes_played','expected_goals','expected_assists','chances_created','total_shots','defensive_actions','accurate_passes']}} for g in p.get('stats',[])]} for p in v]
                    r[endpoint]=v; time.sleep(.2)
                except urllib.error.HTTPError as e:
                    if e.code not in (404,422): raise
                    print(mid,endpoint,e.code)
            archive[mid]=r
    if not selected or not archive: raise RuntimeError('Nessuna coppa acquisita')
    path.write_text(json.dumps({'source':'PitchAPI','updated_at':now.isoformat(),'competitions':selected,'missing':missing,'matches':archive},ensure_ascii=False,separators=(',',':')))
    print('Partite coppe:',len(archive),'Competizioni:',selected,'Non identificate:',missing)
if __name__=='__main__': build()
