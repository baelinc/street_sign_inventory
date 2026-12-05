package com.example.signinventory

import android.content.Context
import android.content.Intent
import androidx.core.content.FileProvider
import java.io.File
import java.text.SimpleDateFormat
import java.util.*

object Exporter {
    private fun q(s: String) = "\"" + s.replace("\"", "\"\"") + "\""

    suspend fun export(ctx: Context): Intent {
        val rows = AppDb.get(ctx).dao().all()
        val stamp = SimpleDateFormat("yyyyMMdd_HHmm", Locale.US).format(Date())
        val dir = ctx.getExternalFilesDir(null)!!

        val csv = File(dir, "sign_inventory_$stamp.csv")
        csv.printWriter().use { w ->
            w.println("id,sign_type,lat,lon,condition_pct,dirt_pct,fade_pct,needs_cleaning,needs_replacement,confidence,gps_accuracy_m,heading_deg,first_seen,last_seen,image,sign_text")
            rows.forEach { r ->
                w.println(listOf(r.id, q(r.signType), r.lat, r.lon, r.conditionPct, r.dirtPct, r.fadePct,
                    r.needsCleaning, r.needsReplacement, "%.2f".format(r.confidence), r.gpsAccuracyM,
                    r.headingDeg, r.firstSeen, r.lastSeen, q(File(r.imagePath).name), q(r.signText)).joinToString(","))
            }
        }

        // GeoJSON loads straight into QGIS / ArcGIS / Google My Maps
        val geo = File(dir, "sign_inventory_$stamp.geojson")
        geo.printWriter().use { w ->
            w.println("""{"type":"FeatureCollection","features":[""")
            rows.forEachIndexed { i, r ->
                w.print("""{"type":"Feature","geometry":{"type":"Point","coordinates":[${r.lon},${r.lat}]},"properties":{"id":${r.id},"sign_type":${q(r.signType)},"condition_pct":${r.conditionPct},"dirt_pct":${r.dirtPct},"needs_cleaning":${r.needsCleaning},"needs_replacement":${r.needsReplacement},"image":${q(File(r.imagePath).name)},"sign_text":${q(r.signText)}}}""")
                w.println(if (i < rows.lastIndex) "," else "")
            }
            w.println("]}")
        }

        val uris = ArrayList(listOf(csv, geo).map {
            FileProvider.getUriForFile(ctx, "${ctx.packageName}.files", it)
        })
        return Intent(Intent.ACTION_SEND_MULTIPLE).apply {
            type = "*/*"
            putParcelableArrayListExtra(Intent.EXTRA_STREAM, uris)
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        }
    }
}
