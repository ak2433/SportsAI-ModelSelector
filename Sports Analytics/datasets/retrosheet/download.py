from pathlib import Path
import zipfile, shutil, argparse, sys
sys.path.append(str(Path(__file__).resolve().parents[2]))
from datasets.common import download_file

URL="https://www.retrosheet.org/downloads/csvdownloads.zip"
HERE=Path(__file__).resolve().parent
RAW=HERE/"raw"; ZIP=RAW/"csvdownloads.zip"; EXTRACT=RAW/"csv"

def main():
    p=argparse.ArgumentParser(); p.add_argument("--force",action="store_true"); a=p.parse_args()
    download_file(URL,ZIP,a.force)
    if a.force and EXTRACT.exists(): shutil.rmtree(EXTRACT)
    if not EXTRACT.exists():
        EXTRACT.mkdir(parents=True)
        with zipfile.ZipFile(ZIP) as z: z.extractall(EXTRACT)
    print(EXTRACT)

if __name__=="__main__": main()
