from pathlib import Path
import requests
from tqdm import tqdm

def download_file(url, path, force=False):
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists() and not force:
        print(f"Already exists: {path}")
        return path
    tmp=path.with_suffix(path.suffix+".part")
    with requests.get(url,stream=True,timeout=120) as r:
        r.raise_for_status()
        total=int(r.headers.get("content-length",0))
        with open(tmp,"wb") as f, tqdm(total=total,unit="B",unit_scale=True,desc=path.name) as bar:
            for chunk in r.iter_content(1024*1024):
                if chunk:
                    f.write(chunk); bar.update(len(chunk))
    tmp.replace(path)
    return path
