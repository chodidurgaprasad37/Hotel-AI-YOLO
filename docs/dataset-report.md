# Dataset and model report

Result of the dataset + training task. Nothing in `backend/` or `frontend/` changed,
and no existing detector code was edited. New files only, all under `detector/`:

| File | Purpose |
| ---- | ------- |
| `detector/training/prepare_datasets.py` | downloads COCO 2017 val + Open Images V7, converts both to YOLO format, splits 70/15/15 |
| `detector/training/fetch_roboflow.py` | optional: downloads a free Roboflow Universe dataset and merges it into the same split |
| `detector/training/train.py` | trains from pretrained weights, evaluates on the test split, writes the report and `detector/weights/best.pt` |
| `detector/data/hotel.yaml` | dataset file (generated) |
| `detector/data/training_report.json` | metrics (generated) |

Generated data (`detector/data/`, `detector/runs/`, `detector/weights/`) is git-ignored
by the existing `.gitignore` rules, so nothing large goes into a commit.

---

## 1. Datasets used

Both are free, need no login, no API key and no payment. I checked the licence of each.

| Dataset | Classes used | Licence | Notes |
| ------- | ------------ | ------- | ----- |
| [COCO 2017 val](https://cocodataset.org) (`val2017`, 5 000 images) | person, dining table, bowl → `plate`, cup, wine glass → `cup` | Annotations **CC BY 4.0**. Photos are Flickr images, each under its own Creative Commons licence listed in `annotations/image_info` | Commercial use allowed; keep the attribution and check the per-image licence if you publish |
| [Open Images V7](https://storage.googleapis.com/openimages/web/index.html) (train + validation annotations) | Person, Plate, Bowl → `plate`, Coffee cup, Wine glass → `cup`, Kitchen & dining room table → `table`, Food → `leftover food` | Box annotations **CC BY 4.0**, images **CC BY 2.0** | Google only hosts images checked to be Creative Commons |

### Datasets I could not use without you

| Source | Why |
| ------ | --- |
| Roboflow Universe (best source of *dirty table* / *food waste* / *restaurant table* photos) | Every download needs a free Roboflow API key. Requires your account. |
| Kaggle datasets (e.g. "Food Waste", "Dirty Dishes") | Needs a Kaggle API token from your account. |
| Anything paid or gated | Excluded by your instruction. |

If you create a free Roboflow account and give me the private API key, one command adds
those images to the same dataset:

```bash
export ROBOFLOW_API_KEY=xxxxxxxx
cd detector
python training/fetch_roboflow.py --dataset <workspace>/<project> --merge
python training/train.py --epochs 25 --imgsz 512 --batch 8
```

`fetch_roboflow.py` maps Roboflow class names (`plate`, `dirty plate`, `food waste`,
`leftover`, `table`, …) onto the five classes below, and uses the same 70/15/15 split
function, so no image can land in both train and test.

Full list of sources and scene buckets per image: `detector/data/hotel/sources.csv`.

---

## 2. Classes

Five classes, chosen so the existing `detector/detector/inference.py`
`DEFAULT_CLASS_MAP` already understands the names:

```
0 person          detector semantic: person
1 plate           detector semantic: plate
2 cup             detector semantic: plate
3 table           detector semantic: table
4 leftover food   detector semantic: food
```

Table status is **not** a trained class. `EMPTY` / `OCCUPIED` / `DIRTY` stay the job of
`detector/status.py` and `backend/app/services/table_state.py`, as `docs/training.md`
requires. `CLEAN` is still only set by staff.

### How "clean table" and "dirty table" enter the dataset

The model sees objects, not statuses, so the two table states are represented by what
is on the table:

| Scene bucket | Definition | Images |
| ------------ | ---------- | ------ |
| `dirty_table` | a table box plus a plate and/or food box in the same photo | 105 |
| `food_scene` | food / leftovers visible (Open Images `Food`) | 250 |
| `plate_no_table` | plate or bowl, no table in frame | 282 |
| `clean_table` | a table with no plate, cup or food — hard negatives that stop the model from calling every empty table dirty | 342 |
| `person_scene` | a person next to a table or tableware | 198 |

---

## 3. Dataset build result

```
images: 1177   train 856 / val 159 / test 162
scenes: clean_table 342, plate_no_table 282, food_scene 250, person_scene 198, dirty_table 105
boxes:  person 1384, plate 1037, cup 967, leftover food 783, table 552   (total 4723)
image files on disk: 348 MB
```

- Split is 70 / 15 / 15, assigned from a hash of the image id, so it is deterministic
  and reproducible, and an image can never appear in two splits.
- Every image has a label file; no image is left unlabelled.
- COCO boxes are stored in pixels and were divided by the image size;
  Open Images boxes are already normalised to 0–1. Both are written as
  `class x_center y_center width height`.

Rebuild at any time:

```bash
cd detector
python -m venv .venv && source .venv/Scripts/activate
pip install ultralytics
python training/prepare_datasets.py     # downloads ~1.1 GB, writes data/hotel/
```

The scripts cache downloads in `detector/data/_downloads/` (~3 GB). Delete that folder
when you no longer need it.

---

## 4. Training

| Setting | Value |
| ------- | ----- |
| Base weights | `yolov8n.pt` (pretrained on COCO) |
| Image size | 512 |
| Batch | 8 |
| Epochs | 25 (early-stop patience 8) |
| Device | CPU (this machine has no CUDA GPU) |
| Augmentation | Ultralytics defaults, `flipud=0` (an upside-down plate is nonsense) |

CPU training is the reason for the small model and the 512 px size.
`docs/training.md` recommends `yolov8s.pt` at 640 px; on the same data a GPU machine
should run:

```bash
python training/train.py --model yolov8s.pt --epochs 100 --imgsz 640 --batch 16 --device cuda
```

### Results on the test split (never used during training)

```
test split: precision 0.483   recall 0.386   mAP50 0.352   mAP50-95 0.210

class          precision  recall   mAP50   mAP50-95
person            0.567    0.513   0.484    0.267
plate             0.430    0.478   0.391    0.281
cup               0.522    0.395   0.400    0.269
table             0.485    0.423   0.356    0.169
leftover food     0.413    0.122   0.127    0.063
```

Training took about 41 minutes on this CPU (25 epochs, ~98 s per epoch). Plots are in
`detector/runs/detect/hotel_v1/` (`results.png`, `confusion_matrix.png`,
`val_batch*.jpg`).

**These numbers are below the targets in `docs/training.md`** (person recall ≥ 0.90,
plate mAP50 ≥ 0.80). Reasons, in order of impact:

1. The photos are stock COCO / Open Images frames, not restaurant CCTV: wide shots,
   few overhead table views, plates are small.
2. No Roboflow data for dirty tables and food waste (no API key yet), so
   `leftover food` has only 783 noisy boxes and recall 0.12.
3. The model is `yolov8n` at 512 px, 25 epochs — the cheapest possible run on CPU.

To improve, in this order: add your own camera frames (Step 1 of `docs/training.md`),
add Roboflow plate/food-waste projects with `fetch_roboflow.py --merge`, then train
`yolov8s` at 640 px for 100 epochs on a free Colab/Kaggle GPU.

### Version note

The project pins `ultralytics==8.3.49`, which calls `numpy.trapz`. NumPy 2 removed that
function, so 8.3.49 fails on Python 3.13 when it computes metrics. I installed
`ultralytics 8.4.239` in the local `detector/.venv` only; `detector/requirements.txt`
is unchanged. Bump the pin when you next touch dependencies.

---

## 5. How to run the model

Weights are at `detector/weights/best.pt`.

```bash
cd detector
# .env
YOLO_WEIGHTS=weights/best.pt
YOLO_CONFIDENCE=0.35
YOLO_IMAGE_SIZE=512      # use the size the model was trained at
YOLO_DEVICE=cpu

python -m detector.main
```

Notes:

- The detector loads the weights and maps the five class names through
  `DEFAULT_CLASS_MAP`; no code change is needed.
- `python -m detector.main --mock` still works and does not use the model.
- Weights and `data/` are git-ignored. Move `best.pt` to another machine out of band.

Quick check on one image (no camera, no backend):

```bash
python -c "from ultralytics import YOLO; m=YOLO('weights/best.pt'); r=m.predict('data/hotel/images/test', imgsz=512, conf=0.35, verbose=False); print(r[0].names)"
```

---

## 6. What this model still needs

- **Field accuracy is not measured here.** The metrics above are on COCO and Open
  Images photos, not on your restaurant cameras. `docs/training.md` Step 1 still
  applies: collect frames from your own room, label 100 of them with your own rules,
  and check the model on those.
- `leftover food` comes from the Open Images `Food` class. It means "food visible",
  not strictly "leftover food". Expect false positives on full plates — treat the class
  as a hint, exactly as `docs/training.md` says.
- Cameras further than ~4 m from a table will not see plates. That is a hardware
  limit, not a training problem.
