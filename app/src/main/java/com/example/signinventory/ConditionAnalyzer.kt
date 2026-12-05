package com.example.signinventory

import android.graphics.Bitmap
import android.graphics.Color
import kotlin.math.max
import kotlin.math.min

data class Condition(
    val conditionPct: Int,
    val dirtPct: Int,
    val fadePct: Int,
    val needsCleaning: Boolean,
    val needsReplacement: Boolean
)

/**
 * V1 HEURISTIC scorer working on the cropped sign face. It is a placeholder that
 * gives usable relative rankings; calibrate the weights/thresholds against signs
 * your crews have rated by hand, and replace with a trained classifier (README, Phase 3).
 *
 *  - Dirt: share of pixels that are dark, low-saturation or brownish (grime, mud, mildew)
 *  - Fade: loss of colour saturation/contrast on pixels that should be vivid
 *  - Blur: low edge energy (physically damaged / peeling / heavily weathered faces)
 *
 * NOTE: A phone camera cannot measure retroreflectivity (the night-time brightness
 * regulations are written around). Treat this as DAYTIME VISUAL condition only.
 */
object ConditionAnalyzer {
    var cleanThresholdDirtPct = 25
    var replaceThresholdConditionPct = 45

    fun analyze(crop: Bitmap): Condition {
        val w = 64; val h = 64
        val s = Bitmap.createScaledBitmap(crop, w, h, true)
        val px = IntArray(w * h)
        s.getPixels(px, 0, w, 0, 0, w, h)
        val hsv = FloatArray(3)

        var dirty = 0; var vivid = 0; var vividWeak = 0
        var lumSum = 0f; val lum = FloatArray(w * h)

        for (i in px.indices) {
            Color.colorToHSV(px[i], hsv)
            val hue = hsv[0]; val sat = hsv[1]; val v = hsv[2]
            lum[i] = v; lumSum += v
            // Grime: darkish and desaturated, or muddy brown/olive hues with low value
            val brownish = hue in 20f..60f && sat in 0.15f..0.6f && v < 0.55f
            val grey = sat < 0.15f && v in 0.15f..0.6f
            if (brownish || grey) dirty++
            // Faded: a pixel that is coloured at all but has weak saturation
            if (sat > 0.12f) { vivid++; if (sat < 0.40f) vividWeak++ }
        }
        val dirtPct = (100f * dirty / px.size).toInt().coerceIn(0, 100)
        val fadePct = if (vivid > 20) (100f * vividWeak / vivid).toInt().coerceIn(0, 100) else 0

        // Edge energy as a proxy for crisp legend vs. worn/blurred
        var edge = 0f
        for (y in 0 until h - 1) for (x in 0 until w - 1) {
            val i = y * w + x
            edge += kotlin.math.abs(lum[i] - lum[i + 1]) + kotlin.math.abs(lum[i] - lum[i + w])
        }
        val edgeScore = min(1f, edge / (w * h) / 0.12f)   // 0 flat .. 1 crisp
        val wearPct = ((1f - edgeScore) * 100).toInt()

        val condition = (100 - (0.40f * dirtPct + 0.35f * fadePct + 0.25f * wearPct))
            .toInt().coerceIn(0, 100)

        return Condition(
            conditionPct = condition,
            dirtPct = dirtPct,
            fadePct = fadePct,
            needsCleaning = dirtPct >= cleanThresholdDirtPct && condition >= replaceThresholdConditionPct,
            needsReplacement = condition < replaceThresholdConditionPct
        )
    }
}
