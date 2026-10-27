"""Generate deterministic starter experiments from any prepared Parquet table."""
from pathlib import Path
import argparse, json, random
import pandas as pd
from stats.stats_functions import mean, median, standard_deviation, pearson_correlation

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--table",required=True)
    p.add_argument("--count",type=int,default=100)
    p.add_argument("--seed",type=int,default=42)
    p.add_argument("--output",default="experiments/generated_experiments.jsonl")
    a=p.parse_args()

    path=Path(a.table); df=pd.read_parquet(path)
    numeric=[c for c in df.columns if pd.api.types.is_numeric_dtype(df[c]) and df[c].notna().sum()>=20]
    if len(numeric)<2: raise SystemExit("Need >=2 numeric columns")
    rng=random.Random(a.seed); rows=[]
    for i in range(a.count):
        kind=rng.choice(["mean","median","std","pearson"])
        if kind=="pearson":
            x,y=rng.sample(numeric,2); truth=pearson_correlation(df[x],df[y])
            q=f"What is the Pearson correlation between {x} and {y} in {path.stem}?"
            funcs=["pearson_correlation"]
        else:
            c=rng.choice(numeric)
            if kind=="mean": truth=mean(df[c]); q=f"What is the mean of {c} in {path.stem}?"; funcs=["mean"]
            elif kind=="median": truth=median(df[c]); q=f"What is the median of {c} in {path.stem}?"; funcs=["median"]
            else: truth=standard_deviation(df[c]); q=f"What is the sample standard deviation of {c} in {path.stem}?"; funcs=["standard_deviation"]
        rows.append({"experiment_id":f"exp_{i+1:05d}","dataset_table":str(path),
                     "question":q,"required_functions":funcs,"ground_truth":truth,"difficulty":"easy"})
    out=Path(a.output); out.parent.mkdir(parents=True,exist_ok=True)
    with open(out,"w") as f:
        for r in rows: f.write(json.dumps(r)+"\n")
    print(f"Wrote {len(rows)} experiments -> {out}")

if __name__=="__main__": main()
