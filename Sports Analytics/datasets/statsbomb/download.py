from pathlib import Path
import argparse, zipfile, shutil, sys
sys.path.append(str(Path(__file__).resolve().parents[2]))
from datasets.common import download_file
URL="https://github.com/statsbomb/open-data/archive/refs/heads/master.zip"
HERE=Path(__file__).resolve().parent; RAW=HERE/"raw"; ZIP=RAW/"statsbomb-open-data.zip"; EXTRACT=RAW/"repo"
def main():
    p=argparse.ArgumentParser(); p.add_argument("--force",action="store_true"); a=p.parse_args()
    download_file(URL,ZIP,a.force)
    if a.force and EXTRACT.exists(): shutil.rmtree(EXTRACT)
    if not EXTRACT.exists():
        EXTRACT.mkdir(parents=True)
        with zipfile.ZipFile(ZIP) as z: z.extractall(EXTRACT)
    print(EXTRACT)
if __name__=="__main__": main()
