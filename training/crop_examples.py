"""
Make CLOSE-UP crops of Mapillary-detected signs so you can check what each type really is.

Run AFTER sulphur_mapillary.py (it reads mapillary_sulphur/signs.csv, so no new bulk download).

  pip install requests pillow mapbox-vector-tile
  set MAPILLARY_TOKEN=MLY|....        (Mac/Linux: export MAPILLARY_TOKEN="MLY|....")
  python crop_examples.py

Outputs in ./mapillary_sulphur/crops/:
  <type>__<n>.jpg    close-up crop of the sign (3 samples per type, newest imagery first)
  contact_sheet_1.jpg, contact_sheet_2.jpg ...   labeled grids (attach these to the chat)

Not yet run against the live API. Mapillary returns each detection's outline as an encoded
vector-tile polygon; this script decodes it to find the sign inside the photo. If a request is
rejected, the error text says which field to change.
"""
import base64, csv, os, sys, time, collections
import requests
from PIL import Image, ImageDraw
import mapbox_vector_tile

TOKEN = os.environ.get("MAPILLARY_TOKEN") or sys.exit("Set MAPILLARY_TOKEN first.")
H = {"Authorization": f"OAuth {TOKEN}"}
OUT = "mapillary_sulphur"
SAMPLES_PER_TYPE = 3
MIN_YEAR = "2019"          # prefer newer imagery; falls back to older if nothing newer exists
SIGN_PREFIXES = ("regulatory--", "warning--", "information--", "complementary--")
GENERIC = ("object--traffic-sign--front", "object--traffic-sign--direction-front")
os.makedirs(f"{OUT}/crops", exist_ok=True)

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

def download(url):
    for attempt in range(4):
        try:
            r = requests.get(url, timeout=60); r.raise_for_status(); return r.content
        except Exception:
            time.sleep(2 * (attempt + 1))
    return None

def polygon_bbox(b64):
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
    if not xs:
        return None
    return min(xs) / 4096, min(ys) / 4096, max(xs) / 4096, max(ys) / 4096   # fractions of image

# Choose sample features per type (newest first)
by_type = collections.defaultdict(list)
with open(f"{OUT}/signs.csv", newline="") as fh:
    for row in csv.DictReader(fh):
        t = row["object_value"]
        if t.startswith(SIGN_PREFIXES) or t in GENERIC:
            by_type[t].append(row)
for t in by_type:
    rows = sorted(by_type[t], key=lambda r: r["last_seen_at"], reverse=True)
    recent = [r for r in rows if r["last_seen_at"] >= MIN_YEAR]
    by_type[t] = (recent or rows)[:SAMPLES_PER_TYPE + 2]   # a couple of spares for failures

made = []   # (label, path)
for t, rows in sorted(by_type.items(), key=lambda kv: -len(kv[1])):
    n = 0
    for row in rows:
        if n >= SAMPLES_PER_TYPE:
            break
        det = get(f"https://graph.mapillary.com/{row['id']}/detections", fields="image,geometry,value")
        if not det or not det.get("data"):
            continue
        d = det["data"][0]
        img = get(f"https://graph.mapillary.com/{d['image']['id'] if isinstance(d['image'], dict) else d['image']}",
                  fields="thumb_2048_url")
        if not img or not img.get("thumb_2048_url"):
            continue
        try:
            box = polygon_bbox(d["geometry"])
        except Exception:
            box = None
        data = download(img["thumb_2048_url"])
        if not box or not data:
            continue
        path_full = f"{OUT}/crops/_tmp.jpg"
        open(path_full, "wb").write(data)
        im = Image.open(path_full).convert("RGB")
        W, Hh = im.size
        x0, y0, x1, y1 = box
        pad = 0.25 * max(x1 - x0, y1 - y0)
        l, t_, r, b = (max(0, x0 - pad) * W, max(0, y0 - pad) * Hh,
                       min(1, x1 + pad) * W, min(1, y1 + pad) * Hh)
        crop = im.crop((int(l), int(t_), int(r), int(b)))
        if crop.width < 20 or crop.height < 20:
            continue
        n += 1
        name = f"{t.replace('--', '_')}__{n}.jpg"
        crop.save(f"{OUT}/crops/{name}", quality=90)
        made.append((f"{t} [{crop.width}x{crop.height}px]", f"{OUT}/crops/{name}"))
    print(f"{t}: {n} crops")
if os.path.exists(f"{OUT}/crops/_tmp.jpg"):
    os.remove(f"{OUT}/crops/_tmp.jpg")

# Labeled contact sheets, 24 crops each, easy to attach back to the chat
CELL, COLS, PER = 300, 6, 24
for s in range(0, len(made), PER):
    chunk = made[s:s + PER]
    rows_n = (len(chunk) + COLS - 1) // COLS
    sheet = Image.new("RGB", (COLS * CELL, rows_n * (CELL + 16)), (255, 255, 255))
    dr = ImageDraw.Draw(sheet)
    for k, (label, path) in enumerate(chunk):
        im = Image.open(path); im.thumbnail((CELL, CELL))
        x, y = (k % COLS) * CELL, (k // COLS) * (CELL + 16)
        sheet.paste(im, (x, y + 16))
        dr.text((x + 2, y + 2), label[:48], fill=(0, 0, 0))
    sheet.save(f"{OUT}/crops/contact_sheet_{s // PER + 1}.jpg", quality=85)
print(f"Done: {len(made)} crops. Attach the contact_sheet_*.jpg files to the chat.")
