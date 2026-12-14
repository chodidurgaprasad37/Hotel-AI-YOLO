"""Build the hotel table-monitoring YOLO dataset from free, openly licensed sources.

Sources (no login, no API key, no payment):
  1. COCO 2017 val - https://cocodataset.org
     Annotations CC BY 4.0; each photo keeps its own Flickr Creative Commons
     licence (COCO ships the licence list with the annotations).
     Classes used: person, dining table, bowl (-> plate), cup, wine glass (-> cup).
  2. Open Images V7 (train + validation) - https://storage.googleapis.com/openimages
     Box annotations CC BY 4.0, images CC BY 2.0 (checked by Google to be
     Creative Commons).
     Classes used: Person, Plate, Bowl, Coffee cup, Wine glass,
     Kitchen & dining room table, Food.

Output layout (matches docs/training.md):

    detector/data/hotel/
        images/{train,val,test}/*.jpg
        labels/{train,val,test}/*.txt
        sources.csv          # source and scene bucket of every image
    detector/data/hotel.yaml

Class ids 0..4 are named so detector/detector/inference.py DEFAULT_CLASS_MAP
already understands them: person, plate, cup, table, "leftover food".

Scene buckets (this is how "clean table" and "dirty table" enter the model):
    dirty_table    table with a plate and/or food on it
    food_scene     food or leftovers visible (Open Images "Food")
    plate_no_table plate/bowl close-up, no table in frame
    clean_table    a table with no plate, cup or food - hard negatives, they stop
                   the model from marking every empty table DIRTY
    person_scene   person next to a table or tableware

Usage:
    python training/prepare_datasets.py
    python training/prepare_datasets.py --dry-run     # counts only, no images
    python training/prepare_datasets.py --keep        # keep existing images
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import random
import shutil
import sys
import urllib.request
import zipfile
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]  # detector/
DATA = ROOT / "data"
WORK = DATA / "_downloads"
OUT = DATA / "hotel"
YAML_PATH = DATA / "hotel.yaml"

CLASSES = ["person", "plate", "cup", "table", "leftover food"]
CLS = {name: i for i, name in enumerate(CLASSES)}

COCO_ZIP = "http://images.cocodataset.org/zips/val2017.zip"
COCO_ANN = "http://images.cocodataset.org/annotations/annotations_trainval2017.zip"

OI_SPLITS = {
    "train": (
        "https://storage.googleapis.com/openimages/v6/oidv6-train-annotations-bbox.csv",
        "https://open-images-dataset.s3.amazonaws.com/train/{id}.jpg",
    ),
    "validation": (
        "https://storage.googleapis.com/openimages/v5/validation-annotations-bbox.csv",
        "https://open-images-dataset.s3.amazonaws.com/validation/{id}.jpg",
    ),
}

# COCO category name -> our class name
COCO_MAP = {
    "person": "person",
    "bowl": "plate",
    "cup": "cup",
    "wine glass": "cup",
    "dining table": "table",
}

# Open Images label id -> our class name
OI_MAP = {
    "/m/01g317": "person",
    "/m/050gv4": "plate",
    "/m/04kkgm": "plate",
    "/m/02p5f1q": "cup",
    "/m/09tvcd": "cup",
    "/m/0h8n5zk": "table",
    "/m/02wbm": "leftover food",
}

COCO_BUDGET = 400
OI_BUDGET = {  # images per scene bucket
    "dirty_table": 350,
    "food_scene": 250,
    "plate_no_table": 200,
    "clean_table": 150,
    "person_scene": 150,
}
SEED = 20261214
SPLIT = (0.70, 0.15, 0.15)


def log(msg: str) -> None:
    print(msg, flush=True)


def download(url: str, dest: Path) -> Path:
    if dest.exists() and dest.stat().st_size > 1000:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    log(f"  downloading {url}")
    req = urllib.request.Request(url, headers={"User-Agent": "hotel-ai-dataset/1.0"})
    with urllib.request.urlopen(req, timeout=600) as resp, open(tmp, "wb") as fh:
        shutil.copyfileobj(resp, fh, length=1 << 20)
    tmp.replace(dest)
    return dest


def split_of(key: str) -> str:
    """Deterministic 70/15/15 split from a stable key."""
    h = int(hashlib.sha1(f"{SEED}:{key}".encode()).hexdigest()[:8], 16) / 0xFFFFFFFF
    if h < SPLIT[0]:
        return "train"
    if h < SPLIT[0] + SPLIT[1]:
        return "val"
    return "test"


def clamp(value: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, value))


def yolo_line(cls_id: int, xmin: float, xmax: float, ymin: float, ymax: float) -> str | None:
    """Normalised corners -> YOLO centre/width/height line."""
    xmin, xmax = sorted((clamp(xmin), clamp(xmax)))
    ymin, ymax = sorted((clamp(ymin), clamp(ymax)))
    w, h = xmax - xmin, ymax - ymin
    if w < 0.01 or h < 0.01:
        return None
    return f"{cls_id} {(xmin + xmax) / 2:.6f} {(ymin + ymax) / 2:.6f} {w:.6f} {h:.6f}"


def scene_of(found: set[str]) -> str | None:
    """Assign one bucket per image, highest priority first."""
    if "table" in found and ({"plate", "leftover food"} & found):
        return "dirty_table"
    if "leftover food" in found:
        return "food_scene"
    if "plate" in found:
        return "plate_no_table"
    if "table" in found:
        return "clean_table"
    if "person" in found and ({"cup", "table"} & found):
        return "person_scene"
    return None


def write_sample(split: str, name: str, image_bytes: bytes, lines: list[str], meta: dict) -> None:
    img_dir = OUT / "images" / split
    lbl_dir = OUT / "labels" / split
    img_dir.mkdir(parents=True, exist_ok=True)
    lbl_dir.mkdir(parents=True, exist_ok=True)
    (img_dir / f"{name}.jpg").write_bytes(image_bytes)
    (lbl_dir / f"{name}.txt").write_text("\n".join(lines) + ("\n" if lines else ""))
    meta["image"] = f"{split}/{name}.jpg"
    meta["boxes"] = len(lines)


# --------------------------------------------------------------------------- COCO
def coco_images() -> list[tuple[str, bytes, list[str], str]]:
    ann_zip = download(COCO_ANN, WORK / "annotations_trainval2017.zip")
    img_zip = download(COCO_ZIP, WORK / "val2017.zip")
    with zipfile.ZipFile(ann_zip) as zf:
        inst = json.loads(zf.read("annotations/instances_val2017.json"))

    cat_name = {c["id"]: c["name"] for c in inst["categories"]}
    image_meta = {im["id"]: im for im in inst["images"]}
    by_image: dict[int, list[str]] = defaultdict(list)
    for ann in inst["annotations"]:
        mapped = COCO_MAP.get(cat_name.get(ann["category_id"], ""))
        if mapped is None:
            continue
        info = image_meta[ann["image_id"]]
        x, y, w, h = ann["bbox"]  # pixels
        line = yolo_line(
            CLS[mapped],
            x / info["width"],
            (x + w) / info["width"],
            y / info["height"],
            (y + h) / info["height"],
        )
        if line:
            by_image[ann["image_id"]].append(line)

    candidates = []
    for image_id, lines in by_image.items():
        found = {CLASSES[int(ln.split()[0])] for ln in lines}
        scene = scene_of(found)
        if scene is None:
            continue
        candidates.append((image_meta[image_id]["file_name"], image_id, lines, scene))
    candidates.sort(key=lambda item: item[0])  # stable order before capping
    candidates = candidates[:COCO_BUDGET]

    out = []
    with zipfile.ZipFile(img_zip) as zf:
        for file_name, image_id, lines, scene in candidates:
            try:
                blob = zf.read(f"val2017/{file_name}")
            except KeyError:
                continue
            out.append((Path(file_name).stem, blob, lines, scene))
    return out


# -------------------------------------------------------------------- Open Images
def oi_candidates(budget: dict[str, int]) -> list[tuple[str, str, list[str], str]]:
    parsed: list[tuple[str, str, str, dict]] = []
    for split, (ann_url, img_url) in OI_SPLITS.items():
        ann = download(ann_url, WORK / f"oi_{split}_annotations_bbox.csv")
        parsed.append((split, str(ann), img_url, budget))

    buckets: dict[str, list[tuple[str, str, list[str], str]]] = {k: [] for k in budget}
    for split, ann_path, img_url, _ in parsed:
        by_image: dict[str, list[str]] = defaultdict(list)
        found: dict[str, set[str]] = defaultdict(set)
        with open(ann_path, newline="", encoding="utf-8") as fh:
            reader = csv.DictReader(fh)
            for row in reader:
                mapped = OI_MAP.get(row["LabelName"])
                if mapped is None:
                    continue
                if row["Confidence"] != "1" or row["IsDepiction"] == "1" or row["IsGroupOf"] == "1":
                    continue
                if row["IsInside"] == "1":  # inset picture, not the scene
                    continue
                line = yolo_line(
                    CLS[mapped],
                    float(row["XMin"]),
                    float(row["XMax"]),
                    float(row["YMin"]),
                    float(row["YMax"]),
                )
                if line:
                    by_image[row["ImageID"]].append(line)
                    found[row["ImageID"]].add(mapped)
        for image_id in sorted(by_image):
            scene = scene_of(found[image_id])
            if scene:
                buckets[scene].append((image_id, img_url, by_image[image_id], scene))
        log(f"  {split}: {len(by_image)} candidate images read")

    rnd = random.Random(SEED)
    picked: list[tuple[str, str, list[str], str]] = []
    for scene, cap in budget.items():
        items = buckets[scene]
        rnd.shuffle(items)
        picked.extend(items[:cap])
    picked.sort(key=lambda item: item[0])
    return picked


def oi_download(selected: list[tuple[str, str, list[str], str]]) -> list[tuple[str, bytes, list[str], str]]:
    (WORK / "oi_images").mkdir(parents=True, exist_ok=True)
    out = []

    def fetch(item):
        image_id, img_url, lines, scene = item
        cache = WORK / "oi_images" / f"{image_id}.jpg"
        if cache.exists() and cache.stat().st_size > 1000:
            return image_id, cache.read_bytes(), lines, scene
        req = urllib.request.Request(
            img_url.format(id=image_id), headers={"User-Agent": "hotel-ai-dataset/1.0"}
        )
        try:
            with urllib.request.urlopen(req, timeout=90) as resp:
                blob = resp.read()
        except Exception as exc:  # noqa: BLE001 - one bad image must not stop the build
            log(f"  skip {image_id}: {exc}")
            return None
        cache.write_bytes(blob)
        return image_id, blob, lines, scene

    with ThreadPoolExecutor(max_workers=16) as pool:
        futures = [pool.submit(fetch, item) for item in selected]
        for i, fut in enumerate(as_completed(futures), 1):
            res = fut.result()
            if res:
                out.append(res)
            if i % 200 == 0:
                log(f"  Open Images: {i}/{len(selected)} handled")
    return out


# ------------------------------------------------------------------------- output
def build(dry_run: bool, keep: bool) -> None:
    log("Preparing hotel table-monitoring dataset")
    log(f"Output -> {OUT}")
    if OUT.exists() and not keep:
        shutil.rmtree(OUT)
        log("  removed the previous build")

    log("[1/3] COCO 2017 val")
    coco = [] if dry_run else coco_images()
    if not dry_run:
        log(f"  selected {len(coco)} COCO images")

    log("[2/3] Open Images V7")
    oi_sel = oi_candidates(dict(OI_BUDGET))
    log(f"  selected {len(oi_sel)} Open Images images")
    oi = [] if dry_run else oi_download(oi_sel)
    if not dry_run:
        log(f"  downloaded {len(oi)} Open Images images")

    log("[3/3] writing YOLO dataset")
    for split in ("train", "val", "test"):
        for sub in ("images", "labels"):
            (OUT / sub / split).mkdir(parents=True, exist_ok=True)

    records: list[dict] = []
    for name, blob, lines, scene in coco:
        meta = {"source": "coco2017-val", "scene": scene, "id": name}
        write_sample(split_of(f"coco:{name}"), f"coco_{name}", blob, lines, meta)
        records.append(meta)

    for image_id, blob, lines, scene in oi:
        meta = {"source": "openimages-v7", "scene": scene, "id": image_id}
        write_sample(split_of(f"oi:{image_id}"), f"oi_{image_id}", blob, lines, meta)
        records.append(meta)

    with open(OUT / "sources.csv", "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=["image", "source", "scene", "id", "boxes"])
        writer.writeheader()
        writer.writerows(records)

    # Ultralytics resolves a relative `path` against its global datasets_dir, so the
    # absolute path is written here. Move the folder and you must update this line.
    YAML_PATH.write_text(
        "# Generated by training/prepare_datasets.py - do not edit by hand.\n"
        f"path: {OUT.as_posix()}\n"
        "train: images/train\n"
        "val: images/val\n"
        "test: images/test\n"
        "\n"
        "names:\n" + "".join(f"  {i}: {name}\n" for i, name in enumerate(CLASSES)),
        encoding="utf-8",
    )

    split_counts = Counter(r["image"].split("/")[0] for r in records)
    box_counts = Counter()
    for r in records:
        lbl = OUT / "labels" / r["image"].split("/")[0] / (Path(r["image"]).stem + ".txt")
        for line in lbl.read_text(encoding="utf-8").splitlines():
            box_counts[CLASSES[int(line.split()[0])]] += 1

    log("")
    log(f"images: {len(records)}  {dict(split_counts)}")
    log(f"scenes: {dict(Counter(r['scene'] for r in records))}")
    log(f"boxes:  {dict(box_counts)}")
    log(f"dataset yaml: {YAML_PATH}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="count candidates, download no images")
    parser.add_argument("--keep", action="store_true", help="keep existing images in data/hotel")
    args = parser.parse_args()
    build(args.dry_run, args.keep)
    return 0


if __name__ == "__main__":
    sys.exit(main())
