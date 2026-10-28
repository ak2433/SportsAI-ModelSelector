from pathlib import Path
import argparse, duckdb
HERE=Path(__file__).resolve().parent; RAW=HERE/"raw"/"csv"; OUT=HERE/"processed"
def q(p): return str(Path(p).resolve()).replace("'","''")
def main():
    p=argparse.ArgumentParser(); p.add_argument("--only",nargs="*"); p.add_argument("--force",action="store_true"); a=p.parse_args()
    csvs=sorted(RAW.rglob("*.csv"))
    if a.only: csvs=[x for x in csvs if x.stem in set(a.only)]
    if not csvs: raise SystemExit("Run download.py first")
    OUT.mkdir(parents=True,exist_ok=True)
    for src in csvs:
        dst=OUT/f"{src.stem}.parquet"
        if dst.exists() and not a.force: continue
        print("Converting",src.name)
        duckdb.sql(f"""COPY (SELECT * FROM read_csv_auto('{q(src)}',header=true,sample_size=-1,union_by_name=true))
                       TO '{q(dst)}' (FORMAT PARQUET,COMPRESSION ZSTD)""")
if __name__=="__main__": main()
