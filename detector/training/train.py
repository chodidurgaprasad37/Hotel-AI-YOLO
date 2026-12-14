"""Train and evaluate the hotel table-monitoring YOLO model.

Trains from pretrained COCO weights, then evaluates on the held-out test split and
writes a metrics report. Never overwrites an existing weights file unless --force.

    python training/train.py --epochs 25 --imgsz 640 --batch 8
    python training/train.py --model yolov8s.pt --epochs 100      # on a GPU

Outputs:
    detector/runs/detect/<name>/weights/best.pt     raw training output
    detector/weights/best.pt                        copy used by the detector
    detector/data/training_report.json              metrics (per class)
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_YAML = ROOT / "data" / "hotel.yaml"
WEIGHTS = ROOT / "weights" / "best.pt"
REPORT = ROOT / "data" / "training_report.json"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", default=str(DATA_YAML))
    parser.add_argument("--model", default="yolov8n.pt")
    parser.add_argument("--epochs", type=int, default=25)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--batch", type=int, default=8)
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--patience", type=int, default=8)
    parser.add_argument("--name", default="hotel_v1")
    parser.add_argument("--force", action="store_true", help="overwrite detector/weights/best.pt")
    args = parser.parse_args()

    if not Path(args.data).exists():
        print(f"dataset yaml missing: {args.data} (run prepare_datasets.py first)")
        return 2

    from ultralytics import YOLO

    model = YOLO(args.model)
    model.train(
        data=args.data,
        epochs=args.epochs,
        imgsz=args.imgsz,
        batch=args.batch,
        device=args.device,
        workers=args.workers,
        patience=args.patience,
        project=str(ROOT / "runs" / "detect"),
        name=args.name,
        exist_ok=True,
        seed=0,
        deterministic=True,
        # A ceiling plate upside down is nonsense; keep default hsv/scale/mosaic.
        flipud=0.0,
        plots=True,
        val=True,
    )

    run_dir = ROOT / "runs" / "detect" / args.name
    best = run_dir / "weights" / "best.pt"
    if not best.exists():
        print(f"training finished without weights: {best}")
        return 1

    print("evaluating on the test split")
    trained = YOLO(str(best))
    metrics = trained.val(data=args.data, split="test", imgsz=args.imgsz, device=args.device)
    names = trained.names
    per_class = {}
    for idx, name in names.items():
        per_class[str(name)] = {
            "precision": round(float(metrics.box.p[idx]), 4),
            "recall": round(float(metrics.box.r[idx]), 4),
            "mAP50": round(float(metrics.box.ap50[idx]), 4),
            "mAP50-95": round(float(metrics.box.ap[idx]), 4),
        }
    report = {
        "model": args.model,
        "epochs": args.epochs,
        "imgsz": args.imgsz,
        "batch": args.batch,
        "device": args.device,
        "dataset": args.data,
        "test_split": {
            "precision": round(float(metrics.box.mp), 4),
            "recall": round(float(metrics.box.mr), 4),
            "mAP50": round(float(metrics.box.map50), 4),
            "mAP50-95": round(float(metrics.box.map), 4),
        },
        "per_class": per_class,
        "weights": str(best),
    }
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))

    if WEIGHTS.exists() and not args.force:
        print(f"kept existing {WEIGHTS} (use --force to replace)")
    else:
        WEIGHTS.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(best, WEIGHTS)
        print(f"saved {WEIGHTS}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
