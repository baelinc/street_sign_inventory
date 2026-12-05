package com.example.signinventory

import android.graphics.Bitmap
import com.google.android.gms.tasks.Tasks
import com.google.mlkit.vision.common.InputImage
import com.google.mlkit.vision.text.TextRecognition
import com.google.mlkit.vision.text.latin.TextRecognizerOptions

/** Reads the words on a sign crop (on-device, no internet). Used for street name signs. */
object StreetText {
    private val recognizer by lazy { TextRecognition.getClient(TextRecognizerOptions.DEFAULT_OPTIONS) }

    /** Returns normalised upper-case text such as "PHILLIPS ST", or "" if nothing was read. Blocking: call off the main thread. */
    fun read(crop: Bitmap): String = try {
        val r = Tasks.await(recognizer.process(InputImage.fromBitmap(crop, 0)))
        r.text.uppercase().replace(Regex("[^A-Z0-9 ]"), " ").replace(Regex("\\s+"), " ").trim()
    } catch (e: Exception) { "" }
}
