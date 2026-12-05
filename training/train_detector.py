"""
Train the sign detector. Run in Google Colab (Runtime > Change runtime type > GPU).

    !pip install mediapipe-model-maker
    # upload dataset.zip (COCO format, see README) then:
    !unzip -q dataset.zip
    !python train_detector.py

Expected layout after unzip:
    dataset/train/images/*.jpg   dataset/train/labels.json
    dataset/val/images/*.jpg     dataset/val/labels.json
(Label Studio: Export > COCO. CVAT / Roboflow: export "COCO". Split ~85% train / 15% val,
 and split by DRIVE/ROUTE rather than random frames so val is honest.)
"""
from mediapipe_model_maker import object_detector

train = object_detector.Dataset.from_coco_folder("dataset/train", cache_dir="/tmp/od_cache/train")
val = object_detector.Dataset.from_coco_folder("dataset/val", cache_dir="/tmp/od_cache/val")
print("classes:", train.label_map)

options = object_detector.ObjectDetectorOptions(
    supported_model=object_detector.SupportedModels.MOBILENET_MULTI_AVG,  # fast on phones
    hparams=object_detector.HParams(
        export_dir="exported_model",
        batch_size=16,
        learning_rate=0.3,
        epochs=50,
    ),
)
model = object_detector.ObjectDetector.create(train_data=train, validation_data=val, options=options)

loss, coco_metrics = model.evaluate(val, batch_size=4)
print("validation loss:", loss)
print("COCO metrics (look at AP50 and per-class results):", coco_metrics)

model.export_model("signs.tflite")   # -> exported_model/signs.tflite
print("Copy exported_model/signs.tflite into app/src/main/assets/")
