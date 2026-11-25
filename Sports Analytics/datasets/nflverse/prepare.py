from pathlib import Path
import duckdb
HERE=Path(__file__).resolve().parent; RAW=HERE/"raw"; OUT=HERE/"processed"; OUT.mkdir(parents=True,exist_ok=True)
files=sorted(RAW.glob("play_by_play_*.parquet"))
if not files: raise SystemExit("Run download.py first")
paths="["+",".join("'"+str(x.resolve()).replace("'","''")+"'" for x in files)+"]"
dst=str((OUT/"plays.parquet").resolve()).replace("'","''")
duckdb.sql(f"""COPY (SELECT * FROM read_parquet({paths},union_by_name=true))
               TO '{dst}' (FORMAT PARQUET,COMPRESSION ZSTD)""")
print(OUT/"plays.parquet")
