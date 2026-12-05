package com.example.signinventory

import android.content.Context
import android.graphics.Bitmap
import android.graphics.RectF
import com.google.mediapipe.framework.image.BitmapImageBuilder
import com.google.mediapipe.tasks.core.BaseOptions
import com.google.mediapipe.tasks.vision.core.RunningMode
import com.google.mediapipe.tasks.vision.objectdetector.ObjectDetector

data class Detection(val label: String, val score: Float, val box: RectF)

/**
 * Wraps a MediaPipe object detector. Put the model trained by training/train_detector.py
 * at app/src/main/assets/signs.tflite. Its class list is your sign taxonomy.
 */
class SignDetector(context: Context, minScore: Float = 0.5f) {
    private val detector: ObjectDetector = ObjectDetector.createFromOptions(
        context,
        ObjectDetector.ObjectDetectorOptions.builder()
            .setBaseOptions(BaseOptions.builder().setModelAssetPath("signs.tflite").build())
            .setRunningMode(RunningMode.IMAGE)
            .setMaxResults(8)
            .setScoreThreshold(minScore)
            .build()
    )

    fun detect(frame: Bitmap): List<Detection> =
        detector.detect(BitmapImageBuilder(frame).build()).detections().mapNotNull { d ->
            val c = d.categories().firstOrNull() ?: return@mapNotNull null
            Detection(c.categoryName(), c.score(), d.boundingBox())
        }

    fun close() = detector.close()
}
