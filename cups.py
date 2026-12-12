"""Shared current-season cup archive for the five supported domestic leagues."""
import json, time, urllib.parse, urllib.error
from pathlib import Path
from datetime import datetime, timezone
from international import get, records, resolve, optional, compact_players, atomic, meta

TARGETS = {
 'champions league': ('champions league','uefa champions league'),
 'europa league': ('europa league','uefa europa league'),
 'conference league': ('conference league','uefa conference league','uefa europa conference league','europa conference league'),
 'coppa italia': ('coppa italia',),
 'supercoppa italiana': ('supercoppa italiana',),
}
LIMIT=100

def teams(m):
    return {t['id'] for t in (m.get('home_team'),m.get('away_team')) if isinstance(t,dict) and t.get('id')}

def query(season):
    return urllib.parse.urlencode({'season':season,'status':'played'})

def build():
    now=datetime.now(timezone.utc); y=now.year-(now.month<7); season=f'{y}/{y+1}'
    q=query(season); catalog=records(get('leagues'),'leagues')
    league_ids={'I1':'l_0ALvwF', **{code:resolve(catalog,code) for code in ('E0','SP1','D1','F1')}}
    membership={}
    for code,lid in league_ids.items():
        matches=records(get(f'leagues/{lid}/matches?'+q),'matches')
        membership[code]=set().union(*(teams(m) for m in matches))
        if len(membership[code])<15: raise RuntimeError(f'{code}: identità squadre insufficiente')
    all_ids=set().union(*membership.values()); selected=[]; missing=[]; candidates={}
    for label,aliases in TARGETS.items():
        found=[l for l in catalog if str(l.get('name','')).strip().casefold() in aliases and (label not in ('coppa italia','supercoppa italiana') or l.get('country_code')=='ITA')]
        if len(found)!=1: missing.append(label); continue
        l=found[0]; selected.append(l['name'])
        for m in records(get('leagues/'+l['id']+'/matches?'+q),'matches'):
            if teams(m)&(membership['I1'] if label in ('coppa italia','supercoppa italiana') else all_ids):
                candidates[m['id']]=(m,l)
    if not candidates: raise RuntimeError('Nessuna gara di coppa identificata')
    path=Path('cup-data.json'); old=json.loads(path.read_text()) if path.exists() else {}
    archive=old.get('matches',{}) if old.get('season',season)==season else {}
    archive={k:v for k,v in archive.items() if k in candidates}
    pending=sorted(candidates,key=lambda k:(k not in archive, candidates[k][0].get('time_utc') or ''),reverse=True)
    pending=[k for k in pending if k not in archive or not all(archive[k].get(e) is not None for e in ('lineups','advanced','players'))]
    for mid in pending[:LIMIT]:
        m,l=candidates[mid]; r=archive.get(mid,{})
        r.update(match=meta(m),competition=l['name'],competition_id=l['id'])
        for ep in ('lineups','advanced','players'):
            if r.get(ep) is not None: continue
            v=optional('matches/'+mid+'/'+ep)
            r[ep]=compact_players(v) if ep=='players' else v
            time.sleep(.15)
        archive[mid]=r
    counts={code:sum(bool(teams(v['match'])&ids) for v in archive.values()) for code,ids in membership.items()}
    expected={code:sum(bool(teams(m)&ids) for m,l in candidates.values()) for code,ids in membership.items()}
    atomic(path,{'source':'PitchAPI','season':season,'updated_at':datetime.now(timezone.utc).isoformat(),'competitions':selected,'missing':missing,'matches':archive,'expected':len(candidates),'by_league':counts,'expected_by_league':expected})
    print('Coppe archiviate:',len(archive),'attese:',len(candidates),'tattica:',sum(bool(r.get('advanced')) for r in archive.values()),'formazioni:',sum(bool(r.get('lineups')) for r in archive.values()),'giocatori:',sum(bool(r.get('players')) for r in archive.values()))
    print('Per campionato:',counts,'attese:',expected,'(gare condivise non additive)')
    print('Competizioni:',selected,'Non identificate:',missing)
if __name__=='__main__': build()
