package com.example.signinventory

import kotlin.math.*

object GeoUtil {
    private const val R = 6_371_000.0

    /** Move a point `dist` metres along compass `bearingDeg`. */
    fun project(lat: Double, lon: Double, bearingDeg: Double, dist: Double): Pair<Double, Double> {
        val b = Math.toRadians(bearingDeg); val d = dist / R
        val la1 = Math.toRadians(lat); val lo1 = Math.toRadians(lon)
        val la2 = asin(sin(la1) * cos(d) + cos(la1) * sin(d) * cos(b))
        val lo2 = lo1 + atan2(sin(b) * sin(d) * cos(la1), cos(d) - sin(la1) * sin(la2))
        return Math.toDegrees(la2) to Math.toDegrees(lo2)
    }

    /** Pinhole-model range to a sign from its pixel width. Approximate (+/- 25%). */
    fun estimateDistanceM(
        boxWidthPx: Float, frameWidthPx: Int,
        hFovDeg: Double = 65.0, signWidthM: Double = 0.75
    ): Double {
        val focalPx = (frameWidthPx / 2.0) / tan(Math.toRadians(hFovDeg / 2))
        return (focalPx * signWidthM / max(1f, boxWidthPx)).coerceIn(2.0, 60.0)
    }

    /**
     * Angle (degrees, + = right of camera axis) of the sign's centre from the optical axis.
     * Assumes the phone points straight along the direction of travel.
     */
    fun angleOffDeg(boxCenterX: Float, frameWidthPx: Int, hFovDeg: Double = 65.0): Double {
        val focalPx = (frameWidthPx / 2.0) / tan(Math.toRadians(hFovDeg / 2))
        return Math.toDegrees(atan((boxCenterX - frameWidthPx / 2.0) / focalPx))
    }

    /** Lat/lon bounding box of +/- radiusM around a point. */
    fun box(lat: Double, lon: Double, radiusM: Double): DoubleArray {
        val dLat = Math.toDegrees(radiusM / R)
        val dLon = Math.toDegrees(radiusM / (R * cos(Math.toRadians(lat))))
        return doubleArrayOf(lat - dLat, lat + dLat, lon - dLon, lon + dLon)
    }
}
