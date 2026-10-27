from pathlib import Path
import json, pyarrow.parquet as pq
ROOT=Path(__file__).resolve().parent
rows=[]
for sport_dir in sorted(ROOT.iterdir()):
    if not sport_dir.is_dir(): continue
    processed=sport_dir/"processed"
    for p in sorted(processed.glob("*.parquet")) if processed.exists() else []:
        pf=pq.ParquetFile(p)
        rows.append({"dataset":sport_dir.name,"table":p.stem,"rows":pf.metadata.num_rows,
                     "columns":len(pf.schema_arrow.names),"path":str(p)})
print(json.dumps(rows,indent=2))
