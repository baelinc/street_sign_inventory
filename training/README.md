# Training the sign detector

## Fast start: train a first model from Mapillary photos (no labeling needed)
Mapillary already outlined and classified many signs in Sulphur. `mapillary_to_coco.py` turns
those into a starter dataset in your class names:

    pip install requests pillow mapbox-vector-tile
    python sulphur_mapillary.py                  # once, makes mapillary_sulphur/signs.csv
    python make_label_config.py "<spreadsheet>.csv"
    python mapillary_to_coco.py "<spreadsheet>.csv"   # makes ./dataset/train and ./dataset/val

Then zip `dataset`, upload it to Colab, and run `train_detector.py` (header explains the steps).
The labels are Mapillary's guesses, so expect some mistakes and weak results on rare signs and
on street names. Use this first model to pre-label your own photos, correct them, and retrain.

## Step 1 - Finalise the class list
Edit the "City Sign Inventory - Draft Class List" spreadsheet (uncheck signs you don't have),
download as CSV, then:

    python make_label_config.py "City Sign Inventory - Draft Class List.csv"

This writes `classes.txt` and `label_studio.xml`.

## Step 2 - Collect photos (no model needed)
In the app tap **Collect photos** and drive your routes. It saves a JPEG about every 1.5 s while
moving, with GPS in the file name, to Android/data/com.example.signinventory/files/collect/.
Tips:
- Daylight, plus some overcast, dusk and wet-road drives. Mount the phone at windshield height.
- Drive every street class: residential, arterial, downtown, school zones, rail crossings.
- Aim for **at least 100 labeled examples per sign class** to start (more for signs that look alike,
  such as the speed limit values). Rare signs: photograph them on foot too.
- Copy photos to a computer over USB.

## Step 3 - Label
Free tools: Label Studio (labelstud.io), CVAT, or Roboflow. Draw a box around each sign and pick
its class from `classes.txt`. Label EVERY sign in a photo, including small distant ones you want
the app to find. Use "Custom_Unknown_sign" for anything not on the list. Export as COCO.

Speed-up: once you have ~300 labeled photos, train a first model (step 4), run it over the
remaining photos to pre-label them, and just correct its mistakes.

## Step 4 - Train (Colab, free GPU)
See the header of `train_detector.py`. Result: `exported_model/signs.tflite`.
Check the per-class results. Classes with low AP need more or better examples.

## Step 5 - Put it in the app
Copy `signs.tflite` to `app/src/main/assets/`, rebuild, then drive a route you did NOT train on
and compare the app's inventory with a manual count. That miss/false-positive rate is your
real accuracy.
