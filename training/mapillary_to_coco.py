"""
Build a STARTER training dataset from Mapillary's detections in Sulphur, so you can train a
first model before labeling any of your own photos.

Mapillary already outlines and classifies many signs. This script downloads photos that contain
them, converts every sign outline to a box, renames the classes to YOUR sign list, and writes
a COCO dataset that train_detector.py can read.

Run after sulphur_mapillary.py (needs mapillary_sulphur/signs.csv) and make_label_config.py
(needs classes.txt), with your spreadsheet CSV:

  pip install requests pillow mapbox-vector-tile
  set MAPILLARY_TOKEN=MLY|....
  python mapillary_to_coco.py "City Sign Inventory - Draft Class List.csv"

Options (edit the constants below): IMAGES_PER_CLASS, MAX_IMAGES.

Output: ./dataset/train and ./dataset/val  (images/ + labels.json each); upload to Colab.

IMPORTANT LIMITS
- These labels are Mapillary's automatic guesses: some are wrong (we saw US 90 shields labeled as
  speed limits). Treat this as a bootstrap. Use the first model to pre-label your own photos, fix
  mistakes in Label Studio, and retrain.
- Street name signs are NOT classified by Mapillary (they come back as generic signs), so they
  land in the Unknown sign class here. Label D3-1 yourself.
- Mapillary's terms (mapillary.com/terms) govern what you may do with the images.
- Not yet run against the live API. If a request is rejected, the error text names the field.
"""
import base64, collections, csv, hashlib, json, os, random, re, sys, time
import requests
from PIL import Image
import mapbox_vector_tile

TOKEN = os.environ.get("MAPILLARY_TOKEN") or sys.exit("Set MAPILLARY_TOKEN first.")
H = {"Authorization": f"OAuth {TOKEN}"}
SRC = "mapillary_sulphur/signs.csv"
IMAGES_PER_CLASS = 60        # photos fetched per sign type (more = better, slower)
MAX_IMAGES = 3000
MIN_BOX_PX = 12              # ignore tiny outlines
MIN_YEAR = "2019"
VAL_FRACTION = 0.15
UNKNOWN = "Custom_Unknown_sign"

if len(sys.argv) < 2:
    sys.exit('Usage: python mapillary_to_coco.py "<spreadsheet>.csv"')

def slug(code, name):
    return re.sub(r"[^A-Za-z0-9]+", "_", f"{code}_{name}").strip("_")

# Spreadsheet code -> class name, for rows marked Keep (must match make_label_config.py)
code_to_class = {}
with open(sys.argv[1], newline="", encoding="utf-8") as fh:
    for row in csv.DictReader(fh):
        if str(row.get("Keep", "")).strip().upper() in ("TRUE", "1", "YES"):
            code_to_class[row["Code"]] = slug(row["Code"], row["Sign name"])
classes = list(dict.fromkeys(code_to_class.values()))

# Mapillary type (prefix) -> spreadsheet code. Checked against photos where noted in the chat.
PREFIX = {
    "regulatory--stop--": "R1-1", "regulatory--yield--": "R1-2",
    "regulatory--no-right-turn--": "R3-1", "regulatory--no-left-turn--": "R3-2",
    "regulatory--no-turns--": "R3-3", "regulatory--no-u-turn--": "R3-4",
    "regulatory--turn-right--": "R3-5", "regulatory--lane-control--": "R3-7",
    "regulatory--do-not-pass--": "R4-1", "regulatory--keep-right--": "R4-7",
    "regulatory--keep-left--": "R4-8", "regulatory--no-entry--": "R5-1",
    "regulatory--wrong-way--": "R5-1a", "regulatory--one-way-": "R6-1",
    "regulatory--no-parking--": "R8-3", "regulatory--no-parking-or-no-stopping--": "R7/R8 series",
    "regulatory--no-turn-on-red--": "R10-11", "regulatory--left-turn-yield-on-green--": "R10-12",
    "regulatory--maximum-speed-limit-90--": "M1-4",   # photos show US 90 shields, not speed limits
    "warning--turn-left--": "W1-1", "warning--turn-right--": "W1-1",
    "warning--curve-left--": "W1-2", "warning--curve-right--": "W1-2",
    "warning--double-turn-": "W1-3", "warning--double-curve-": "W1-4",
    "complementary--chevron-": "W1-8",
    "warning--junction-with-a-side-road-perpendicular-": "W2-2",
    "warning--stop-ahead--": "W3-1", "warning--yield-ahead--": "W3-2",
    "warning--traffic-signals--": "W3-3", "warning--traffic-merges-right--": "W4-1",
    "warning--road-narrows-": "W5-1", "warning--two-way-traffic--": "W6-3",
    "warning--road-bump--": "W8-1", "warning--railroad-crossing--g1": "W10-1",
    "warning--railroad-crossing--g4": "R15-1",
    "warning--bicycles-crossing--": "W11-1", "warning--pedestrians-crossing--": "W11-2",
    "warning--school-zone--": "S1-1", "information--interstate-route--": "M1-1",
}

def to_class(value):
    """Mapillary value -> class name, UNKNOWN for signs we can't map, None for non-signs."""
    for k, code in PREFIX.items():
        if value.startswith(k):
            return code_to_class.get(code) or UNKNOWN
    m = re.match(r"regulatory--maximum-speed-limit-(\d+)--", value)
    if m:
        return code_to_class.get(f"R2-1 ({m.group(1)})") or UNKNOWN
    if value.startswith("complementary--maximum-speed-limit-"):
        return code_to_class.get("W13-1P") or UNKNOWN
    if value.startswith(("regulatory--", "warning--", "information--", "complementary--",
                         "object--traffic-sign--front", "object--traffic-sign--direction-front")):
        return UNKNOWN
    return None   # poles, lights, markings, ads, backs of signs, construction: not labeled

def get(url, **params):
    for attempt in range(4):
        try:
            r = requests.get(url, headers=H, params=params, timeout=60)
        except requests.RequestException:
            time.sleep(2 * (attempt + 1)); continue
        if r.status_code == 200:
            return r.json()
        if r.status_code in (429, 500, 502, 503):
            time.sleep(2 * (attempt + 1)); continue
        return None
    return None

def download(url, path):
    for attempt in range(4):
        try:
            r = requests.get(url, timeout=60); r.raise_for_status()
            open(path, "wb").write(r.content); return True
        except Exception:
            time.sleep(2 * (attempt + 1))
    return False

def box_of(b64):
    raw = base64.decodebytes(b64.encode())
    try:
        tile = mapbox_vector_tile.decode(raw, y_coord_down=True)
    except TypeError:
        tile = mapbox_vector_tile.decode(raw, default_options={"y_coord_down": True})
    xs, ys = [], []
    for layer in tile.values():
        for f in layer["features"]:
            g = f["geometry"]
            rings = g["coordinates"] if g["type"] == "Polygon" else [c for p in g["coordinates"] for c in p]
            for ring in rings:
                for x, y in ring:
                    xs.append(x); ys.append(y)
    return (min(xs) / 4096, min(ys) / 4096, max(xs) / 4096, max(ys) / 4096) if xs else None

def image_id_of(d):
    im = d.get("image")
    return im["id"] if isinstance(im, dict) else im

# 1. Pick images: for each classified sign type, a few recent features -> the images they appear in
by_class = collections.defaultdict(list)
with open(SRC, newline="") as fh:
    for row in csv.DictReader(fh):
        c = to_class(row["object_value"])
        if c and c != UNKNOWN:
            by_class[c].append(row)
        elif c == UNKNOWN and row["object_value"].startswith("object--traffic-sign--front"):
            by_class[UNKNOWN].append(row)

random.seed(1)
chosen = {}      # image_id -> True
for c, rows in by_class.items():
    rows.sort(key=lambda r: r["last_seen_at"], reverse=True)
    recent = [r for r in rows if r["last_seen_at"] >= MIN_YEAR] or rows
    got = 0
    for row in recent:
        if got >= IMAGES_PER_CLASS or len(chosen) >= MAX_IMAGES:
            break
        det = get(f"https://graph.mapillary.com/{row['id']}/detections", fields="image")
        if not det or not det.get("data"):
            continue
        for d in det["data"][:2]:
            iid = image_id_of(d)
            if iid and iid not in chosen:
                chosen[iid] = True; got += 1
    print(f"{c}: {got} images")
print(f"{len(chosen)} images selected")

# 2. For each image: all its detections -> boxes in YOUR classes; download photo
os.makedirs("dataset/_tmp", exist_ok=True)
records = []     # (split, image_id, file_name, W, H, [(class, x, y, w, h)])
for n, iid in enumerate(chosen, 1):
    meta = get(f"https://graph.mapillary.com/{iid}", fields="thumb_2048_url,sequence")
    dets = get(f"https://graph.mapillary.com/{iid}/detections", fields="geometry,value")
    if not meta or not meta.get("thumb_2048_url") or not dets:
        continue
    tmp = f"dataset/_tmp/{iid}.jpg"
    if not download(meta["thumb_2048_url"], tmp):
        continue
    W, Hh = Image.open(tmp).size
    anns = []
    for d in dets.get("data", []):
        c = to_class(d.get("value", ""))
        if not c:
            continue
        try:
            b = box_of(d["geometry"])
        except Exception:
            b = None
        if not b:
            continue
        x, y, w, h = b[0] * W, b[1] * Hh, (b[2] - b[0]) * W, (b[3] - b[1]) * Hh
        if w >= MIN_BOX_PX and h >= MIN_BOX_PX:
            anns.append((c, x, y, w, h))
    if not anns:
        os.remove(tmp); continue
    # split by drive (sequence) so validation photos come from different drives than training
    seq = str(meta.get("sequence", iid))
    split = "val" if int(hashlib.md5(seq.encode()).hexdigest(), 16) % 100 < VAL_FRACTION * 100 else "train"
    records.append((split, iid, f"{iid}.jpg", W, Hh, anns))
    if n % 50 == 0:
        print(f"  processed {n}/{len(chosen)} images")

# 3. Drop classes with too few examples; write COCO
counts = collections.Counter(a[0] for r in records for a in r[5] if r[0] == "train")
keep = sorted(c for c, k in counts.items() if k >= 15)
dropped = sorted(set(counts) - set(keep))
print(f"{len(keep)} classes kept; dropped (under 15 training boxes): {dropped}")
cat_id = {c: i + 1 for i, c in enumerate(keep)}

for split in ("train", "val"):
    os.makedirs(f"dataset/{split}/images", exist_ok=True)
    images, annotations, aid = [], [], 1
    for sp, iid, fn, W, Hh, anns in records:
        if sp != split:
            continue
        anns = [a for a in anns if a[0] in cat_id]
        if not anns:
            continue
        os.replace(f"dataset/_tmp/{fn}", f"dataset/{split}/images/{fn}")
        images.append({"id": int(iid), "file_name": fn, "width": W, "height": Hh})
        for c, x, y, w, h in anns:
            annotations.append({"id": aid, "image_id": int(iid), "category_id": cat_id[c],
                                "bbox": [round(x, 1), round(y, 1), round(w, 1), round(h, 1)],
                                "area": round(w * h, 1), "iscrowd": 0})
            aid += 1
    json.dump({"images": images, "annotations": annotations,
               "categories": [{"id": i, "name": c} for c, i in cat_id.items()]},
              open(f"dataset/{split}/labels.json", "w"))
    print(f"{split}: {len(images)} images, {len(annotations)} boxes")
print("Done. Zip the 'dataset' folder, upload it to Colab, and run train_detector.py.")
