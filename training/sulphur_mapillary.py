"""
Pull Mapillary's detected traffic signs for Sulphur, LA, count them by type, and save one
example photo per type.

Setup (5 minutes):
  1. Make a free account at mapillary.com, then open mapillary.com/dashboard/developers
  2. Register an application and copy its Client Token.
  3. pip install requests
  4. export MAPILLARY_TOKEN="MLY|...."       (Windows: set MAPILLARY_TOKEN=MLY|....)
  5. python sulphur_mapillary.py

Outputs (in ./mapillary_sulphur/):
  signs.csv        every detected sign: mapillary id, type, lat, lon, first/last seen
  summary.csv      count per Mapillary sign type (use this to see which types exist locally)
  examples/*.jpg   one nearby photo for each type, named by type

NOTE: written against the Mapillary API v4 docs but not yet run. If a field is rejected, the
error text will say which; remove it from FIELDS. Mapillary's terms (mapillary.com/terms) govern
what you may do with the images; check them before using photos for training or publishing.
"""
import csv, os, sys, time, collections
import requests

TOKEN = os.environ.get("MAPILLARY_TOKEN")
if not TOKEN:
    sys.exit("Set MAPILLARY_TOKEN first (see header).")

H = {"Authorization": f"OAuth {TOKEN}"}
# Approximate Sulphur, LA area (west, south, east, north). Adjust to the real city limits.
WEST, SOUTH, EAST, NORTH = -93.43, 30.19, -93.32, 30.28
STEPS_X, STEPS_Y = 6, 6          # split into small boxes so each request stays under API limits
FIELDS = "id,object_value,object_type,geometry,first_seen_at,last_seen_at"
OUT = "mapillary_sulphur"
os.makedirs(f"{OUT}/examples", exist_ok=True)

def get(url, **params):
    for attempt in range(4):
        r = requests.get(url, headers=H, params=params, timeout=60)
        if r.status_code == 200:
            return r.json()
        if r.status_code in (429, 500, 502, 503):
            time.sleep(2 * (attempt + 1)); continue
        sys.exit(f"{r.status_code}: {r.text[:300]}")
    sys.exit("Too many retries")

signs = {}
dx, dy = (EAST - WEST) / STEPS_X, (NORTH - SOUTH) / STEPS_Y
for i in range(STEPS_X):
    for j in range(STEPS_Y):
        bbox = f"{WEST+i*dx},{SOUTH+j*dy},{WEST+(i+1)*dx},{SOUTH+(j+1)*dy}"
        data = get("https://graph.mapillary.com/map_features",
                   bbox=bbox, fields=FIELDS, limit=5000)
        n_raw = len(data.get("data", []))
        if n_raw >= 4990:
            print(f"  WARNING box {i},{j} returned {n_raw} features (API limit 5000): some signs may be missing; raise STEPS_X/STEPS_Y")
        for f in data.get("data", []):
            if "traffic-sign" in f.get("object_type", "") or f.get("object_value", "").count("--") >= 2:
                signs[f["id"]] = f
        print(f"box {i},{j}: total signs so far {len(signs)}")

with open(f"{OUT}/signs.csv", "w", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["id", "object_value", "lon", "lat", "first_seen_at", "last_seen_at"])
    for f in signs.values():
        lon, lat = f["geometry"]["coordinates"]
        w.writerow([f["id"], f["object_value"], lon, lat, f.get("first_seen_at"), f.get("last_seen_at")])

counts = collections.Counter(f["object_value"] for f in signs.values())
with open(f"{OUT}/summary.csv", "w", newline="") as fh:
    w = csv.writer(fh); w.writerow(["object_value", "count"])
    for k, v in counts.most_common():
        w.writerow([k, v])
print(f"{len(signs)} signs, {len(counts)} types -> {OUT}/summary.csv")

# One example photo per type: the nearest image to one sign of that type.
# Resumable: skips photos already saved, retries, and never stops the whole run on one failure.
def download(url, path):
    for attempt in range(4):
        try:
            r = requests.get(url, timeout=60)
            r.raise_for_status()
            open(path, "wb").write(r.content)
            return True
        except Exception as e:
            time.sleep(2 * (attempt + 1))
    return False

done, failed = set(), 0
for f in signs.values():
    t = f["object_value"]
    if t in done:
        continue
    path = f"{OUT}/examples/{t.replace('--','_')}.jpg"
    if os.path.exists(path):
        done.add(t); continue
    lon, lat = f["geometry"]["coordinates"]
    e = 0.0004
    try:
        imgs = get("https://graph.mapillary.com/images",
                   bbox=f"{lon-e},{lat-e},{lon+e},{lat+e}",
                   fields="id,thumb_1024_url,captured_at", limit=1)
        url = imgs["data"][0].get("thumb_1024_url") if imgs.get("data") else None
    except BaseException as ex:
        if isinstance(ex, KeyboardInterrupt):
            raise
        url = None
    if url and download(url, path):
        done.add(t)
    else:
        failed += 1
print(f"saved {len(done)} example photos, {failed} types skipped (re-run to retry them)")
