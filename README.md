# Sign Inventory (Android)

Drive a route with a phone on the dash. The app detects road signs, records type, GPS
position, a 0-100% condition score and a needs-cleaning / needs-replacement flag, then
exports CSV + GeoJSON (opens in QGIS, ArcGIS, Google My Maps).

## How it works

camera frame (CameraX, 720p) -> TFLite detector (class = sign type + box)
  -> crop -> ConditionAnalyzer (dirt %, fade %, wear -> condition %)
  -> GPS (Fused Location) + heading + pinhole range estimate -> sign lat/lon
  -> dedupe (same type within 20 m = same sign; keep the closest/sharpest view)
  -> Room database + saved crop photo -> export

## What is NOT included yet (needs your data)

1. **The sign-detection model (`app/src/main/assets/signs.tflite`). See `training/README.md` for the full workflow (collect photos in-app, label, train in Colab).** No ready-made model
   covers "every US road sign" at inventory quality. Train one:
   - Datasets: LISA Traffic Sign, Mapillary Traffic Sign Dataset (~300 classes, worldwide),
     plus your own frames from your roads (this matters most).
   - Train with MediaPipe Model Maker (`training/train_detector.py`); the app uses MediaPipe Tasks.
   - Use MUTCD codes as class names (R1-1, W11-2...). Add a catch-all "unknown_sign" class
     so unrecognised signs still get inventoried and can be labelled later.
2. **Calibrated condition scoring.** `ConditionAnalyzer` is a heuristic baseline.
   Have crews rate ~500-1000 signs (1-5 for condition, clean/not clean), then train a small
   MobileNet classifier on the saved crops and replace the heuristic. Tune
   `cleanThresholdDirtPct` / `replaceThresholdConditionPct` to your agency's policy.

## Known limits (plan around them)

- **Retroreflectivity cannot be measured with a phone camera.** MUTCD minimum-retroreflectivity
  compliance needs a retroreflectometer or a night-time calibrated method. This app gives
  daytime visual condition only. Use it to prioritise, then verify flagged signs.
- **Sign position accuracy is about 3-10 m** (phone GPS +/- range estimate). Fine for
  inventory and routing crews; not survey-grade. For better results use an external
  RTK GNSS receiver (e.g. Bluetooth) feeding Android's mock-location / location API.
- Sign backs, signs on side streets, and signs facing the opposite direction need a second
  pass in each direction (or a second camera).
- Night, glare, rain and motion blur lower accuracy; survey in daylight, dry conditions.
- Mount the phone rigidly, landscape, with a clear view; keep within local laws on device use,
  and have a passenger operate the app.

## Build

Open this folder in Android Studio (Koala or newer), add `signs.tflite` to
`app/src/main/assets/`, sync Gradle, run on a physical device (API 26+).
This code has not been compiled or run yet -- expect to fix small build issues on first sync.

## Roadmap

1. Train detector + collect field ratings (the real work)
2. Map view + review screen to fix mislabelled signs and merge duplicates
3. Learned condition/cleanliness classifier
4. Cloud sync (Firebase/Postgres+PostGIS) so multiple vehicles feed one inventory
5. Work-order export: "signs needing cleaning/replacement this month" by route
6. Repeat surveys yearly -> deterioration trend per sign -> replacement forecasting
