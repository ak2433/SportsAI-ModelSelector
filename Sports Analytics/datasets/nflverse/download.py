from pathlib import Path
import argparse, sys
sys.path.append(str(Path(__file__).resolve().parents[2]))
from datasets.common import download_file

HERE=Path(__file__).resolve().parent; RAW=HERE/"raw"
URL="https://github.com/nflverse/nflverse-data/releases/download/pbp/play_by_play_{year}.parquet"

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--start",type=int,default=1999)
    p.add_argument("--end",type=int,default=2026)
    p.add_argument("--force",action="store_true")
    a=p.parse_args()
    for y in range(a.start,a.end+1):
        try:
            download_file(URL.format(year=y),RAW/f"play_by_play_{y}.parquet",a.force)
        except Exception as e:
            print(f"{y}: skipped ({e})")

if __name__=="__main__": main()
