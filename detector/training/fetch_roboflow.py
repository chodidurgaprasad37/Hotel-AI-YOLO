"""Download free Roboflow Universe datasets (YOLOv8 format) and merge them in.

Roboflow needs a free API key: create an account, open Settings > API Keys, copy
the *private* key. Datasets marked "Public" on Roboflow Universe are free to use;
check each project's licence on its page before you merge it.

Usage:
    export ROBOFLOW_API_KEY=xxxxxxxx
    python training/fetch_roboflow.py --dataset table-detect/table-detection-yolov8 3
    python training/fetch_roboflow.py --dataset ... --merge      # merge into data/hotel

Without --merge the download lands in detector/data/roboflow/<workspace>__<project>/.
With --merge, images whose class names map to our 5 classes are copied into
detector/data/hotel/ with the same 70/15/15 split used by prepare_datasets.py, so
one training run can use every source.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import shutil
import sys
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
RF_DIR = DATA / "roboflow"
OUT = DATA / "hotel"

CLASSES = ["person", "plate", "cup", "table", "leftover food"]
CLS = {name: i for i, name in enumerate(CLASSES)}
# Roboflow projects name classes differently; map the common spellings.
ALIASES = {
    "person": "person",
    "people": "person",
    "human": "person",
    "plate": "plate",
    "plates": "plate",
    "dish": "plate",
    "dishes": "plate",
    "bowl": "plate",
    "bowls": "plate",
    "tray": "plate",
    "cup": "cup",
    "cups": "cup",
    "glass": "cup",
    "wine glass": "cup",
    "mug": "cup",
    "table": "table",
    "dining table": "table",
    "restaurant table": "table",
    "leftover food": "leftover food",
    "leftovers": "leftover food",
    "leftover": "leftover food",
    "food waste": "leftover food",
    "food": "leftover food",
    "dirty plate": "leftover food",
}
SEED = 20261214


def api_get(url: str, key: str) -> dict:
    sep = "&" if "?" in url else "?"
    req = urllib.request.Request(f"{url}{sep}key={key}", headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        return json.load(resp)


def download_dataset(spec: str, version: str, key: str, fmt: str = "yolov8") -> Path:
    if "/" not in spec:
        raise SystemExit("dataset must look like <workspace>/<project>")
    workspace, project = spec.split("/", 1)
    if version == "latest":
        meta = api_get(f"https://api.roboflow.com/{workspace}/{project}", key)
        version = str(meta["project"]["versions"][-1]["id"]).split("/")[-1]
    info = api_get(f"https://api.roboflow.com/{workspace}/{project}/{version}/{fmt}", key)
    export = info.get("export") or (info.get("exports") or [{}])[-1]
    link = export.get("link")
    if not link:
        raise SystemExit(f"No export link in response: {json.dumps(info)[:300]}")
    target = RF_DIR / f"{workspace}__{project}"
    target.mkdir(parents=True, exist_ok=True)
    print(f"downloading {link}")
    with urllib.request.urlopen(link, timeout=600) as resp:
        blob = resp.read()
    with zipfile.ZipFile(io.BytesIO(blob)) as zf:
        zf.extractall(target)
    print(f"extracted to {target}")
    (target / "LICENCE_NOTE.txt").write_text(
        f"Roboflow dataset {spec} v{version}\n"
        "Check the project page on universe.roboflow.com for the exact licence.\n",
        encoding="utf-8",
    )
    return target


def split_of(key: str) -> str:
    h = int(hashlib.sha1(f"{SEED}:{key}".encode()).hexdigest()[:8], 16) / 0xFFFFFFFF
    if h < 0.70:
        return "train"
    if h < 0.85:
        return "val"
    return "test"


def find_root(folder: Path) -> Path:
    for candidate in [folder, *folder.rglob("*")]:
        if candidate.is_dir() and (candidate / "data.yaml").exists():
            return candidate
    raise SystemExit(f"no data.yaml found under {folder}")


def merge(folder: Path, tag: str) -> int:
    root = find_root(folder)
    names = yaml.safe_load((root / "data.yaml").read_text(encoding="utf-8"))["names"]
    if isinstance(names, dict):
        names = [names[k] for k in sorted(names)]
    remap = {}
    for idx, name in enumerate(names):
        ours = ALIASES.get(str(name).strip().lower())
        if ours:
            remap[idx] = CLS[ours]
    if not remap:
        print(f"  {tag}: no class names matched, skipped ({names})")
        return 0

    copied = 0
    for label in root.rglob("*.txt"):
        if label.parent.name == "labels" or (root / "labels") in label.parents:
            img = None
            for ext in (".jpg", ".jpeg", ".png"):
                cand = label.parent.parent / "images" / label.parent.name / (label.stem + ext)
                if cand.exists():
                    img = cand
                    break
            if img is None:
                continue
            lines, keep = [], False
            for raw in label.read_text(encoding="utf-8").splitlines():
                parts = raw.split()
                if len(parts) != 5:
                    continue
                src = int(float(parts[0]))
                if src not in remap:
                    continue
                keep = True
                lines.append(" ".join([str(remap[src]), *parts[1:]]))
            if not keep:
                continue
            split = split_of(f"rf:{tag}:{label.stem}")
            (OUT / "images" / split).mkdir(parents=True, exist_ok=True)
            (OUT / "labels" / split).mkdir(parents=True, exist_ok=True)
            shutil.copyfile(img, OUT / "images" / split / f"{tag}_{label.stem}{img.suffix}")
            (OUT / "labels" / split / f"{tag}_{label.stem}.txt").write_text(
                "\n".join(lines) + "\n", encoding="utf-8"
            )
            copied += 1
    print(f"  {tag}: merged {copied} images")
    return copied


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", required=True, help="<workspace>/<project>")
    parser.add_argument("--version", default="latest")
    parser.add_argument("--format", default="yolov8")
    parser.add_argument("--merge", action="store_true", help="merge into data/hotel")
    args = parser.parse_args()

    key = os.environ.get("ROBOFLOW_API_KEY")
    if not key:
        print("Set ROBOFLOW_API_KEY first (free key from roboflow.com > Settings > API Keys).")
        return 2
    folder = download_dataset(args.dataset, args.version, key, args.format)
    if args.merge:
        merge(folder, args.dataset.replace("/", "_"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
