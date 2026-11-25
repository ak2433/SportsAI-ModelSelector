#!/usr/bin/env python3
from __future__ import annotations
import csv, json, re, sys, time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
DATASETS = ROOT / "datasets"
REGISTRY = DATASETS / "sports_source_registry.json"
OUTDIR = DATASETS / "coverage"
TIMEOUT = 8
WORKERS = 10

URL_KEYS = ("download_url","api_url","url","repository","repo","homepage","source_url","data_url","docs_url")
NAME_KEYS = ("name","source_name","dataset","provider","title")
SPORT_KEYS = ("sport","sport_family","category")
AUTH_KEYS = ("auth","authentication","api_key","requires_key","access")
LICENSE_KEYS = ("license","licence","terms")
NOTES_KEYS = ("notes","description","status","access_notes")

def scalar_text(v: Any) -> str:
    if v is None: return ""
    if isinstance(v, bool): return "yes" if v else "no"
    if isinstance(v, (str,int,float)): return str(v)
    if isinstance(v, (list,tuple)): return "; ".join(scalar_text(x) for x in v if scalar_text(x))
    if isinstance(v, dict): return "; ".join(f"{k}={scalar_text(x)}" for k,x in v.items())
    return str(v)

def first_value(d: dict, keys) -> str:
    for k in keys:
        if k in d and scalar_text(d[k]).strip():
            return scalar_text(d[k]).strip()
    return ""

def pick_url(d: dict) -> str:
    for k in URL_KEYS:
        v=d.get(k)
        if isinstance(v,str) and v.startswith(("http://","https://")): return v.strip()
    for nk in ("links","source","urls"):
        v=d.get(nk)
        if isinstance(v,dict):
            for k in URL_KEYS:
                x=v.get(k)
                if isinstance(x,str) and x.startswith(("http://","https://")): return x.strip()
    return ""

def looks_like_source(d: dict) -> bool:
    if pick_url(d): return True
    keys={str(k).lower() for k in d}
    return bool(keys.intersection({"provider","source_name","dataset","authentication","license"}))

def flatten_sources(obj: Any, inherited_sport: str="") -> list[dict]:
    out=[]
    if isinstance(obj,list):
        for item in obj: out.extend(flatten_sources(item,inherited_sport))
        return out
    if not isinstance(obj,dict): return out
    explicit=first_value(obj,SPORT_KEYS) or inherited_sport
    if isinstance(obj.get("sources"),list):
        for item in obj["sources"]:
            if isinstance(item,dict):
                item=dict(item)
                if explicit and not first_value(item,SPORT_KEYS): item["sport"]=explicit
            out.extend(flatten_sources(item,explicit))
        return out
    if looks_like_source(obj):
        item=dict(obj)
        if explicit and not first_value(item,SPORT_KEYS): item["sport"]=explicit
        out.append(item); return out
    ignored={"metadata","generated_at","version","description","schema"}
    for k,v in obj.items():
        if k in ignored: continue
        next_sport=explicit
        if not next_sport and isinstance(v,(dict,list)) and re.fullmatch(r"[A-Za-z0-9_\- ]{2,60}",str(k)):
            next_sport=str(k)
        out.extend(flatten_sources(v,next_sport))
    return out

def slug(s:str)->str:
    return re.sub(r"[^a-z0-9]+","_",s.strip().lower()).strip("_")

LOCAL_ALIASES={
    "retrosheet":["retrosheet"], "nflverse":["nflverse"], "cricsheet":["cricsheet"],
    "statsbomb":["statsbomb"], "openpowerlifting":["powerlifting"], "sackmann":["tennis"],
    "jolpica":["formula_1"], "openf1":["formula_1"]
}

def candidate_dirs(entry:dict):
    name=first_value(entry,NAME_KEYS).lower()
    provider=scalar_text(entry.get("provider")).lower()
    sport=first_value(entry,SPORT_KEYS)
    out=[]
    if sport: out.append(DATASETS/slug(sport))
    blob=f"{name} {provider}"
    for needle,dirs in LOCAL_ALIASES.items():
        if needle in blob: out.extend(DATASETS/d for d in dirs)
    seen=set(); final=[]
    for p in out:
        if p not in seen: seen.add(p); final.append(p)
    return final

def dir_stats(path:Path):
    if not path.exists(): return 0,0
    c=s=0
    for p in path.rglob("*"):
        if p.is_file():
            try: c+=1; s+=p.stat().st_size
            except OSError: pass
    return c,s

def human(n:int):
    x=float(n)
    for u in ("B","KB","MB","GB","TB"):
        if x<1024: return f"{x:.1f} {u}"
        x/=1024
    return f"{x:.1f} PB"

def local_presence(entry:dict):
    best=None
    for base in candidate_dirs(entry):
        rf,rs=dir_stats(base/"raw"); pf,ps=dir_stats(base/"processed")
        row={"local_dir":str(base.relative_to(ROOT)),"raw_files":rf,"raw_bytes":rs,
             "processed_files":pf,"processed_bytes":ps}
        if best is None or rf+pf > best["raw_files"]+best["processed_files"]: best=row
    if best is None:
        best={"local_dir":"","raw_files":0,"raw_bytes":0,"processed_files":0,"processed_bytes":0}
    best["local_data"]=bool(best["raw_files"] or best["processed_files"])
    return best

def metadata_access(entry:dict):
    name=first_value(entry,NAME_KEYS)
    provider=scalar_text(entry.get("provider"))
    auth=first_value(entry,AUTH_KEYS).lower()
    notes=first_value(entry,NOTES_KEYS).lower()
    blob=f"{name} {provider} {auth} {notes}".lower()
    if "world rowing" in blob: return "restricted_bulk"
    if "world athletics" in blob or "world aquatics" in blob: return "public_results_no_verified_bulk"
    if "valorant" in blob and "riot" in blob: return "requires_approval_or_key"
    if "riot" in blob or "api key" in blob or "api_key" in blob or "requires key" in blob: return "downloadable_with_key"
    if any(x in auth for x in ("key","token","oauth","approval")): return "downloadable_with_key"
    return ""

def probe(url:str):
    if not url: return {"http_status":"","reachable":False,"probe_error":"no URL"}
    headers={"User-Agent":"SportsAI-ModelSelector-Coverage-Audit/1.0","Accept":"*/*"}
    for method in ("HEAD","GET"):
        h=dict(headers)
        if method=="GET": h["Range"]="bytes=0-0"
        req=Request(url,headers=h,method=method)
        try:
            with urlopen(req,timeout=TIMEOUT) as r:
                st=getattr(r,"status",None) or r.getcode()
                return {"http_status":int(st),"reachable":200<=int(st)<400,"probe_error":""}
        except HTTPError as e:
            if method=="HEAD" and e.code in (400,403,405,406,429,500,501): continue
            return {"http_status":int(e.code),"reachable":False,"probe_error":f"HTTP {e.code}"}
        except (URLError,TimeoutError,OSError) as e:
            if method=="HEAD": continue
            return {"http_status":"","reachable":False,"probe_error":str(e)[:160]}
    return {"http_status":"","reachable":False,"probe_error":"probe failed"}

def final_status(entry,local,net):
    if local["local_data"]: return "already_downloaded"
    meta=metadata_access(entry)
    if meta: return meta
    st=net.get("http_status")
    if st in (401,403): return "access_controlled_or_blocked"
    if net.get("reachable"): return "downloadable_or_publicly_reachable"
    if st==404: return "source_not_found"
    if not pick_url(entry): return "needs_source_validation"
    return "needs_manual_validation"

def main():
    if not REGISTRY.exists():
        print(f"ERROR: registry not found: {REGISTRY}",file=sys.stderr); return 1
    registry=json.loads(REGISTRY.read_text(encoding="utf-8"))
    entries=flatten_sources(registry)
    if not entries:
        print("ERROR: no source entries parsed.",file=sys.stderr); return 2
    print(f"Registry source entries parsed: {len(entries)}")

    rows=[]
    for i,e in enumerate(entries,1):
        local=local_presence(e)
        rows.append({"_entry":e,"index":i,"sport":first_value(e,SPORT_KEYS) or "unknown",
                     "name":first_value(e,NAME_KEYS) or f"source_{i:03d}",
                     "provider":scalar_text(e.get("provider")) or first_value(e,NAME_KEYS),
                     "url":pick_url(e),"authentication":first_value(e,AUTH_KEYS),
                     "license":first_value(e,LICENSE_KEYS),**local})

    urls=sorted({r["url"] for r in rows if r["url"]})
    print(f"Public URLs to probe: {len(urls)}")
    probes={}
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        futs={pool.submit(probe,u):u for u in urls}
        done=0
        for fut in as_completed(futs):
            u=futs[fut]
            try: probes[u]=fut.result()
            except Exception as e: probes[u]={"http_status":"","reachable":False,"probe_error":str(e)[:160]}
            done+=1
            if done%10==0 or done==len(urls): print(f"  probed {done}/{len(urls)}")

    final=[]
    for r in rows:
        e=r.pop("_entry")
        net=probes.get(r["url"],{"http_status":"","reachable":False,"probe_error":"no URL"})
        r.update(net)
        r["status"]=final_status(e,r,net)
        r["raw_size"]=human(r["raw_bytes"]); r["processed_size"]=human(r["processed_bytes"])
        final.append(r)

    OUTDIR.mkdir(parents=True,exist_ok=True)
    (OUTDIR/"coverage_report.json").write_text(json.dumps(final,indent=2,ensure_ascii=False),encoding="utf-8")

    fields=["index","sport","name","provider","status","local_data","local_dir","raw_files","raw_size",
            "processed_files","processed_size","reachable","http_status","url","authentication","license","probe_error"]
    with (OUTDIR/"coverage_report.csv").open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction="ignore"); w.writeheader(); w.writerows(final)

    counts={}
    for r in final: counts[r["status"]]=counts.get(r["status"],0)+1
    md=["# Sports Dataset Coverage Audit","",f"- Registry entries: **{len(final)}**",
        f"- Distinct sport labels: **{len(set(r['sport'] for r in final))}**",
        f"- Entries mapped to local data: **{sum(bool(r['local_data']) for r in final)}**",
        f"- Audit generated: **{time.strftime('%Y-%m-%d %H:%M:%S')}**","",
        "## Status summary","","| Status | Count |","|---|---:|"]
    for s,c in sorted(counts.items(),key=lambda x:(-x[1],x[0])): md.append(f"| {s} | {c} |")
    md += ["","## Sources","","| # | Sport | Source | Status | Local | HTTP |","|---:|---|---|---|---|---:|"]
    for r in final:
        md.append(f"| {r['index']} | {r['sport']} | {r['name']} | {r['status']} | {'yes' if r['local_data'] else 'no'} | {r['http_status'] or '-'} |")
    (OUTDIR/"coverage_report.md").write_text("\n".join(md)+"\n",encoding="utf-8")

    print("\nStatus summary:")
    for s,c in sorted(counts.items(),key=lambda x:(-x[1],x[0])): print(f"  {s:38} {c:3d}")
    print("\nReports written:")
    print("  datasets/coverage/coverage_report.json")
    print("  datasets/coverage/coverage_report.csv")
    print("  datasets/coverage/coverage_report.md")
    return 0

if __name__=="__main__":
    raise SystemExit(main())
