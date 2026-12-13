# Model training guide

This document covers the **perception layer only**: teaching YOLO to see people,
plates and leftover food. Table statuses are not trained — they are computed from
detections by `detector/status.py` and `backend/app/services/table_state.py`.

Read `docs/architecture.md` first if you have not. The whole pipeline is:

```
frame → YOLO → detections → ROI polygon → per-table counts → status rules → WebSocket
```

Nine steps, in order. Do not skip Step 0 and Step 2; they are where projects stall.

| Step | Output | Typical effort |
|---|---|---|
| 0. Decide scope | class list, target metrics, camera decision | 2 h |
| 1. Collect frames | 800–2000 raw images | 1–2 days |
| 2. Write labeling rules | one-page class definition | 2 h |
| 3. Label | YOLO-format dataset | 4–6 days part-time |
| 4. Split and package | `data/hotel.yaml` + train/val/test dirs | 2 h |
| 5. Train | `best.pt` + training curves | 2–6 h GPU time |
| 6. Evaluate | metrics report, accept/reject | 1 h |
| 7. Integrate | `best.pt` running in the detector | 2 h |
| 8. Field-tune | tuned thresholds, ROI fixes | 2–3 days on site |

---

## Step 0 — Decide the scope

**Goal:** fix what the model must predict before anyone labels anything.

Decide and write down:

1. **Classes.** Recommended:
   - `person`
   - `plate`
   - `leftover_food`
2. **Do not train a `table` class.** Tables are defined by ROI polygons in
   `detector/config/cameras.yaml`. A `table` box is redundant, easy to lose behind
   plates, and would only add labeling work and ambiguity.
3. **Camera placement.** At 4 m a plate is ~20 px wide; YOLO cannot see it. Either
   mount cameras closer/overhead, or accept person-only detection for distant tables.
   This is a hardware decision, and it caps accuracy — no training fixes it.
4. **Acceptance targets** (used in Step 6):
   - `person` recall ≥ 0.90 — a missed person shows an occupied table as EMPTY.
   - `plate` mAP50 ≥ 0.80.
   - `leftover_food` mAP50 ≥ 0.50, treated as a hint rather than ground truth.

**Done when:** the class list, target metrics and camera positions are written in this
file's companion issue (or the team wiki) and both teammates agree.

---

## Step 1 — Collect raw frames

**Goal:** a dataset that looks like production footage.

From your own recordings — never stock images. Angle, lens, lighting and table layout
must match the deployment room.

- Sample **1 frame every 2–5 seconds** across several hours: lunch, dinner, empty
  periods, night/IR mode.
- Target **800–2000 images**.
- Deliberately include hard cases: crowded tables, stacked plates, plates half-hidden
  behind a guest, window glare, a waiter walking through a table ROI, chairs pushed in.
- Use several days so people and meals differ.

```bash
# 1 frame every 3 s from a recording
ffmpeg -i hall_monday.mp4 -vf fps=1/3 detector/data/raw/mon_%05d.jpg
```

Store raw frames in `detector/data/raw/` — it is git-ignored, so never commit footage.

### Where to get images

Use three sources. Keep your own footage as most of the dataset.

| Source | What it gives you | Notes |
|---|---|---|
| **Your cameras** | the real angle, light, table layout, plates | at least 70% of the set; no public data replaces this |
| **COCO** (`cocodataset.org`) | `person`, `dining table` | already used by `yolov8n.pt`; do not re-download unless you need raw frames |
| **Open Images V7** | `person`, `plate`, `tableware`, food classes | very large; download only the classes you need; each image has its own licence |
| **Roboflow Universe** | ready YOLO datasets | search "plate detection", "food tray waste", "table cleanliness"; filter by licence and class count |
| **Kaggle datasets** | food images, tray waste, canteen data | check the annotation format; many are classification only, no boxes |
| **UEC Food-256** | food dishes with boxes | food appearance only; no plates on tables, no CCTV view |
| **CrowdHuman, MOT17, MOT20** | people in CCTV-like scenes | helps `person` recall; no hotel tables or plates |

Rules for public data:

1. Check the licence. Some datasets are research-only. Write the licence in your report and
the dataset notes.
2. Check the annotation format. You need YOLO boxes. Classification folders are not
usable for detection without new labeling.
3. Look at 20 random images before you download 20 GB. If the camera height, angle or
room do not match yours, the data will not help.
4. Keep a source list: image file, dataset name, licence. You need this for the report.
5. Convert to YOLO format and merge into `data/labeled/`. Label classes with your own
rules from Step 2. A public label for `plate` may not mean the same as yours.

A model trained only on public food photos will fail in your dining room. Public data
adds class variety. Your footage decides accuracy.

**Deliverable:** `detector/data/raw/` with 800+ images.
**Pitfall:** exporting 10 frames per second instead of 1 per 3 s. You get thousands of
near-duplicates and a dataset that is 95% one scene.

---

## Step 2 — Write the labeling rules

**Goal:** two people labeling the same image should produce the same boxes.

Write these rules down and keep them next to the labeling tool:

| Class | Include | Exclude |
|---|---|---|
| `person` | seated or standing guests and staff, partial bodies at frame edges | reflections, posters, mannequins |
| `plate` | any plate, bowl, dish, tray on a table, including partially occluded | cups and cutlery alone, plates being carried |
| `leftover_food` | food residue on a plate or table after a guest leaves: scraps, bones, sauce | food being eaten, full servings, drinks |

Rules that prevent most rework:

- A plate under a person's hand: **label it** if a human could still recognize it.
- `leftover_food` is about *state*, not *quantity*: one French fry left still counts.
- Label one plate, not each item on it. Stacks of plates = one box per visible plate.
- Do not box the whole table as a "plate". One box per object.

Then do a **calibration batch**: both teammates label the same 100 images
independently, then compare. Fix disagreements and update the rules before continuing.
One hour here saves days of relabeling.

**Deliverable:** a one-page rules document + 100 calibration images labeled twice.
**Pitfall:** skipping calibration. Class definitions drift by image 900 and the model
learns noise.

---

## Step 3 — Label the dataset

**Goal:** YOLO-format annotations for every collected frame.

Use **Roboflow** (fastest start, free tier), **CVAT**, or **Label Studio**. Export in
**YOLO format**: one `.txt` per image with lines

```
class_id x_center y_center width height
```

all values normalized 0–1. Empty images (an empty table) still need an empty `.txt`
file — they are valuable negatives that stop false positives.

Practical rhythm:

- 100–150 images per sitting. Labeling tired produces bad boxes.
- Label sequentially through the day so context stays consistent.
- Every ~200 images, spot-check 10 random files for boxes on the wrong object.

**Deliverable:** `detector/data/labeled/` with images + `.txt` files.
**Pitfall:** forgetting negatives. Train only on occupied tables and the model will
hallucinate plates on every empty one.

---

## Step 4 — Split and package the dataset

**Goal:** a train/val/test split without leakage.

Split **by session or camera**, never randomly by frame: consecutive frames are
near-duplicates, and a random split puts near-identical images on both sides, inflating
metrics to mAP 0.95 and hiding real failure.

```bash
cd detector
mkdir -p data/hotel/images/{train,val,test} data/hotel/labels/{train,val,test}
# train: Mon–Wed   val: Thu   test: Fri dinner
# move matching .jpg + .txt pairs into each split
```

Target 70 / 15 / 15.

Then create `detector/data/hotel.yaml`:

```yaml
path: ../data/hotel
train: images/train
val: images/val
test: images/test

names:
  0: person
  1: plate
  2: leftover_food
```

Class IDs must match the order above — YOLO stores integers, not names.

**Deliverable:** `detector/data/hotel.yaml` and the three split directories.
**Done when:** every image has a matching label file and no image appears in two splits.

---

## Step 5 — Train

**Goal:** a weight file that generalizes beyond the training room.

Use a GPU. Colab's free T4 or Kaggle's 30 h/week are enough; CPU training is not
realistic at 1500 images.

```bash
pip install ultralytics

# start from the small COCO model, not nano
yolo detect train data=detector/data/hotel.yaml model=yolov8s.pt \
  epochs=100 imgsz=640 batch=16 patience=20
```

Recommended settings:

| Setting | Value | Why |
|---|---|---|
| `model` | `yolov8s.pt` | `n` underfits plates; `m` costs time |
| `imgsz` | 640 | matches `YOLO_IMAGE_SIZE` default at inference |
| `epochs` | 100 | usually enough for ~1500 images |
| `patience` | 20 | stops early, saves GPU hours |
| augmentation | defaults | do **not** enable vertical flips — ceiling plates are nonsense |

Keep the run directory; the curves are part of the deliverable.

**Deliverable:** `runs/detect/train/weights/best.pt` + `results.png`, `confusion_matrix.png`.
**Pitfall:** training on a laptop CPU and concluding the approach doesn't work.

---

## Step 6 — Evaluate before integrating

**Goal:** decide with numbers, not a single lucky screenshot.

```bash
yolo detect val model=runs/detect/train/weights/best.pt data=detector/data/hotel.yaml
```

Check, in this order:

1. **Per-class mAP50 and recall**, against the Step 0 targets.
2. **`test` split**, not `val` — it was never used for tuning.
3. **Confusion matrix.** If `plate` is often predicted as `leftover_food`, the labeling
   rules are fuzzy (Step 2), not the model.
4. **Ten random test images viewed by eye.** Metrics hide systematic misses.

Accept if `person` recall ≥ 0.90 and `plate` mAP50 ≥ 0.80. Otherwise, in this order:
add more hard negatives → relabel ambiguous plates → train `yolov8m` → extend epochs.

If `leftover_food` stays below ~0.50, choose one:
- merge it into `plate` and let "plate present + no person" imply dirty, or
- keep it but treat it as a confidence-weighted hint, never a hard status.

**Deliverable:** a short metrics note in the PR and a copy of the confusion matrix.
**Pitfall:** tuning thresholds on the test set. Use `val` for tuning, `test` only once.

---

## Step 7 — Integrate the weights

**Goal:** real footage driving the dashboards.

```bash
mkdir -p detector/weights
cp runs/detect/train/weights/best.pt detector/weights/best.pt
```

```bash
# detector/.env
YOLO_WEIGHTS=weights/best.pt
YOLO_CONFIDENCE=0.40
YOLO_DEVICE=cuda        # or cpu
```

- Weights (`*.pt`), `weights/` and `detector/data/` are git-ignored. Distribute them
  out of band — a GitHub release asset or shared drive. Never commit model binaries.
- If your class names differ, extend `DEFAULT_CLASS_MAP` in
  `detector/detector/inference.py`. That mapping is the only place raw model labels
  become `person` / `plate` / `food`.
- Class names are matched case-insensitively; `leftover food`, `leftover_food` and
  `leftovers` are all recognized once mapped.

Verify:

```bash
python -m detector.main          # real cameras
# then watch a table card flip to OCCUPIED within a few seconds in the dashboard
```

**Deliverable:** one camera, one table, correct status transitions on the dashboard.
**Pitfall:** expecting `--mock` to test the model. Mock mode bypasses inference entirely.

---

## Step 8 — Field-tune and close the loop

**Goal:** handle the room the dataset didn't capture.

During one real lunch service, watch the dashboard and classify each mistake:

| Symptom | Cause | Fix |
|---|---|---|
| Occupied table shows EMPTY | person missed, or polygon excludes the chair | lower `YOLO_CONFIDENCE`, widen ROI |
| Empty table shows DIRTY | salt shakers / napkins as plates | raise `YOLO_CONFIDENCE`, add negatives |
| Table flips every few seconds | borderline confidence or occlusion | smooth over 2–3 frames in the detector |
| Edge table never updates | ROI polygon narrow | re-measure coordinates against live view |
| Plates missed only under guests | occlusion | label occluded plates more aggressively, retrain |

Then close the feedback loop: save the frame whenever a status transition looks wrong
(hard examples), add them to the next training round. This is how accuracy improves
after v1 — not by more epochs on the same data.

**Deliverable:** a changelog of threshold/ROI changes and a folder of hard examples.

---

## Splitting the work between two people

| Step | Owner | Reviewer |
|---|---|---|
| 0 scope + camera check | both | — |
| 1 collection | whoever is on site | other |
| 2 labeling rules | other | both |
| 3 labeling | both, calibrated together | spot-checks |
| 4 split | model owner | other |
| 5 training | model owner | other |
| 6 evaluation | other (independent check) | model owner |
| 7 integration | model owner | other |
| 8 field tuning | whoever is on site | — |

Nothing on this list blocks dashboard work, and dashboard work doesn't block labeling.
That is the point of the mock mode: frontend and backend progress in parallel.

---

## Pre-flight checklist

- [ ] Class list agreed: `person`, `plate`, `leftover_food` (no `table`)
- [ ] Camera positions checked for plate visibility
- [ ] 800+ frames collected from the real cameras, including empty tables
- [ ] Labeling rules written; 100-image calibration done by both people
- [ ] Split by day/session, not by random frame
- [ ] `data/hotel.yaml` present, class IDs match label files
- [ ] Training run on GPU with `yolov8s.pt`, `imgsz=640`, `patience=20`
- [ ] Per-class metrics on the test split meet the targets
- [ ] `best.pt` copied to `detector/weights/`, env vars set, mock disabled
- [ ] One real service watched end to end; hard examples saved

## Troubleshooting

| Symptom | Likely cause |
|---|---|
| `train` loss falls, `val` rises | overfitting — fewer epochs, more augmentation, more data |
| All classes mAP near 0 | class IDs in `hotel.yaml` don't match label files |
| `person` good, `plate` terrible | plates too small in frame — move the camera, or train at `imgsz=960` |
| Valid images flagged as "no labels found" | missing or misnamed `.txt` files |
| Training OOM | reduce `batch` to 8 or 4; `imgsz=640` first |
| Detector reports everything as 0 | wrong weights path, or ROIs not covering the tables |

## Privacy and data handling

Footage contains people. Keep inference on-premise (the architecture already does —
images never leave the building), put up signage where customers are filmed, store
recordings only as long as you need them, and keep raw frames out of git.
