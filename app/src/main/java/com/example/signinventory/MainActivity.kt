package com.example.signinventory

import android.Manifest
import android.content.pm.PackageManager
import android.graphics.Bitmap
import android.graphics.Matrix
import android.location.Location
import android.os.Bundle
import android.os.Looper
import android.widget.Button
import android.widget.TextView
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.camera.core.*
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.camera.view.PreviewView
import androidx.core.content.ContextCompat
import com.google.android.gms.location.*
import kotlinx.coroutines.*
import java.io.File
import java.util.concurrent.Executors

class MainActivity : AppCompatActivity() {

    private val analysisExecutor = Executors.newSingleThreadExecutor()
    private val scope = CoroutineScope(Dispatchers.IO + SupervisorJob())
    private var detector: SignDetector? = null
    @Volatile private var collecting = false
    private var lastCollect = 0L
    private lateinit var db: AppDb
    private lateinit var status: TextView
    private lateinit var toggle: Button

    @Volatile private var surveying = false
    @Volatile private var lastLoc: Location? = null
    private val fused by lazy { LocationServices.getFusedLocationProviderClient(this) }

    private val locCb = object : LocationCallback() {
        override fun onLocationResult(r: LocationResult) { lastLoc = r.lastLocation }
    }

    private val perms = registerForActivityResult(
        ActivityResultContracts.RequestMultiplePermissions()
    ) { if (it.values.all { ok -> ok }) startAll() else status.text = "Camera + location permission required" }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)
        status = findViewById(R.id.status)
        toggle = findViewById(R.id.toggle)
        db = AppDb.get(this)
        // Collection mode works even before a trained model exists
        detector = try { SignDetector(this) } catch (e: Exception) { null }

        toggle.setOnClickListener {
            surveying = !surveying
            toggle.text = if (surveying) "Stop survey" else "Start survey"
        }
        findViewById<Button>(R.id.collect).setOnClickListener { b ->
            collecting = !collecting
            (b as Button).text = if (collecting) "Stop collecting" else "Collect photos"
        }
        findViewById<Button>(R.id.export).setOnClickListener {
            scope.launch { val i = Exporter.export(this@MainActivity)
                withContext(Dispatchers.Main) { startActivity(android.content.Intent.createChooser(i, "Export")) } }
        }
        perms.launch(arrayOf(Manifest.permission.CAMERA, Manifest.permission.ACCESS_FINE_LOCATION))
    }

    private fun startAll() {
        startLocation()
        startCamera()
    }

    @Suppress("MissingPermission")
    private fun startLocation() {
        val req = LocationRequest.Builder(Priority.PRIORITY_HIGH_ACCURACY, 500L)
            .setMinUpdateIntervalMillis(250L).build()
        fused.requestLocationUpdates(req, locCb, Looper.getMainLooper())
    }

    private fun startCamera() {
        val fut = ProcessCameraProvider.getInstance(this)
        fut.addListener({
            val provider = fut.get()
            val preview = Preview.Builder().build()
                .also { it.setSurfaceProvider(findViewById<PreviewView>(R.id.preview).surfaceProvider) }
            val analysis = ImageAnalysis.Builder()
                .setTargetResolution(android.util.Size(1920, 1080))
                .setBackpressureStrategy(ImageAnalysis.STRATEGY_KEEP_ONLY_LATEST)
                .setOutputImageFormat(ImageAnalysis.OUTPUT_IMAGE_FORMAT_RGBA_8888)
                .build()
            analysis.setAnalyzer(analysisExecutor) { proxy -> processFrame(proxy) }
            provider.unbindAll()
            provider.bindToLifecycle(this, CameraSelector.DEFAULT_BACK_CAMERA, preview, analysis)
        }, ContextCompat.getMainExecutor(this))
    }

    private fun processFrame(proxy: ImageProxy) {
        try {
            val loc = lastLoc
            if ((!surveying && !collecting) || loc == null) return
            // Skip frames while GPS is poor: bad coordinates are worse than no record
            if (loc.hasAccuracy() && loc.accuracy > 15f) {
                runOnUiThread { status.text = "GPS accuracy ${loc.accuracy.toInt()} m - waiting" }
                return
            }
            val rot = proxy.imageInfo.rotationDegrees.toFloat()
            val raw = proxy.toBitmap()
            val frame = if (rot != 0f) Bitmap.createBitmap(raw, 0, 0, raw.width, raw.height,
                Matrix().apply { postRotate(rot) }, true) else raw

            if (collecting) saveCollectFrame(frame, loc)
            if (!surveying) return
            val det = detector ?: run {
                runOnUiThread { status.text = "No model installed (signs.tflite) - use Collect photos" }
                return
            }
            val dets = det.detect(frame)
            for (d in dets) handleDetection(frame, d, loc)
            val n = dets.size
            runOnUiThread { status.text = "Surveying | in view: $n | ${loc.speed * 2.237f} mph | GPS ±${loc.accuracy.toInt()} m" }
        } finally {
            proxy.close()
        }
    }

    /** Training-photo capture: one JPEG every ~1.5 s while moving, GPS in the file name. */
    private fun saveCollectFrame(frame: Bitmap, loc: Location) {
        val now = System.currentTimeMillis()
        if (now - lastCollect < 1500 || loc.speed < 1f) return
        lastCollect = now
        val name = "f_${now}_${"%.6f".format(java.util.Locale.US, loc.latitude)}_${"%.6f".format(java.util.Locale.US, loc.longitude)}.jpg"
        val dir = getExternalFilesDir("collect")!!
        File(dir, name).outputStream().use { frame.compress(Bitmap.CompressFormat.JPEG, 92, it) }
        runOnUiThread { status.text = "Collecting photos: ${dir.list()?.size ?: 0} saved" }
    }

    private fun handleDetection(frame: Bitmap, d: Detection, loc: Location) {
        val b = d.box
        val l = b.left.toInt().coerceIn(0, frame.width - 2)
        val t = b.top.toInt().coerceIn(0, frame.height - 2)
        val w = b.width().toInt().coerceAtMost(frame.width - l)
        val h = b.height().toInt().coerceAtMost(frame.height - t)
        if (w < 64 || h < 64) return                       // too small to judge condition (needs >= ~64 px)
        val crop = Bitmap.createBitmap(frame, l, t, w, h)
        val cond = ConditionAnalyzer.analyze(crop)
        val area = (w * h).toFloat() / (frame.width * frame.height)

        // Sign position = vehicle position pushed forward along heading by estimated range
        val bearing = if (loc.hasBearing() && loc.speed > 1f) loc.bearing.toDouble() else 0.0
        val dist = GeoUtil.estimateDistanceM(b.width(), frame.width)
        // Add the sign's left/right angle in the frame so roadside signs land beside the road
        val angle = GeoUtil.angleOffDeg(b.centerX(), frame.width)
        val (sLat, sLon) = GeoUtil.project(loc.latitude, loc.longitude, bearing + angle, dist)

        val isStreet = d.label.startsWith("D3_1")          // street name class from classes.txt
        scope.launch {
            val dao = db.dao()
            val text = if (isStreet) StreetText.read(crop) else ""
            val bb = GeoUtil.box(sLat, sLon, 20.0)          // same type within 20 m = same sign
            // Two street blades on one pole are different signs: tell them apart by their text
            val existing = if (isStreet && text.isNotEmpty())
                dao.findNearText(d.label, text, bb[0], bb[1], bb[2], bb[3])
            else dao.findNear(d.label, bb[0], bb[1], bb[2], bb[3])
            val now = System.currentTimeMillis()
            if (existing == null) {
                val f = File(getExternalFilesDir("crops"), "sign_$now.jpg")
                f.outputStream().use { crop.compress(Bitmap.CompressFormat.JPEG, 90, it) }
                dao.insert(SignRecord(signType = d.label, lat = sLat, lon = sLon,
                    vehicleLat = loc.latitude, vehicleLon = loc.longitude,
                    gpsAccuracyM = loc.accuracy, headingDeg = bearing.toFloat(),
                    confidence = d.score, conditionPct = cond.conditionPct,
                    dirtPct = cond.dirtPct, fadePct = cond.fadePct,
                    needsCleaning = cond.needsCleaning, needsReplacement = cond.needsReplacement,
                    bboxArea = area, imagePath = f.absolutePath, firstSeen = now, lastSeen = now,
                    signText = text))
            } else if (area > existing.bboxArea * 1.2f) {
                // A closer / sharper view of a sign we already have: refresh its scores
                File(existing.imagePath).outputStream().use { crop.compress(Bitmap.CompressFormat.JPEG, 90, it) }
                dao.update(existing.copy(lat = sLat, lon = sLon, confidence = maxOf(existing.confidence, d.score),
                    conditionPct = cond.conditionPct, dirtPct = cond.dirtPct, fadePct = cond.fadePct,
                    needsCleaning = cond.needsCleaning, needsReplacement = cond.needsReplacement,
                    bboxArea = area, lastSeen = now,
                    signText = if (text.isNotEmpty()) text else existing.signText))
            } else {
                dao.update(existing.copy(lastSeen = now))
            }
        }
    }

    override fun onDestroy() {
        super.onDestroy()
        fused.removeLocationUpdates(locCb)
        detector?.close()
        scope.cancel()
    }
}
