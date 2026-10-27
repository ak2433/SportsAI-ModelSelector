from pathlib import Path
import json, pandas as pd
HERE=Path(__file__).resolve().parent; RAW=HERE/"raw"/"json"; OUT=HERE/"processed"; OUT.mkdir(parents=True,exist_ok=True)
matches=[]; deliveries=[]
for path in sorted(RAW.glob("*.json")):
    try: obj=json.loads(path.read_text(encoding="utf-8"))
    except Exception: continue
    info=obj.get("info",{})
    match_id=path.stem
    dates=info.get("dates") or []
    matches.append({
        "match_id":match_id,
        "date":str(dates[0]) if dates else None,
        "city":info.get("city"),
        "venue":info.get("venue"),
        "gender":info.get("gender"),
        "match_type":info.get("match_type"),
        "teams":" | ".join(info.get("teams",[])),
        "winner":(info.get("outcome") or {}).get("winner"),
    })
    for inn_no,inning in enumerate(obj.get("innings",[]),1):
        team=inning.get("team")
        for over in inning.get("overs",[]):
            over_no=over.get("over")
            for ball_no,d in enumerate(over.get("deliveries",[]),1):
                runs=d.get("runs") or {}
                deliveries.append({
                    "match_id":match_id,"inning":inn_no,"batting_team":team,
                    "over":over_no,"ball":ball_no,
                    "batter":d.get("batter"),"bowler":d.get("bowler"),"non_striker":d.get("non_striker"),
                    "runs_batter":runs.get("batter",0),"runs_extras":runs.get("extras",0),"runs_total":runs.get("total",0),
                    "is_wicket":bool(d.get("wickets")),
                })
pd.DataFrame(matches).to_parquet(OUT/"matches.parquet",index=False)
pd.DataFrame(deliveries).to_parquet(OUT/"deliveries.parquet",index=False)
print(f"matches={len(matches):,} deliveries={len(deliveries):,}")
