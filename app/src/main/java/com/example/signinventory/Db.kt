package com.example.signinventory

import android.content.Context
import androidx.room.*

@Entity(tableName = "signs")
data class SignRecord(
    @PrimaryKey(autoGenerate = true) val id: Long = 0,
    val signType: String,          // class label from the detector, e.g. "R1-1 Stop"
    val lat: Double,               // estimated SIGN position (not vehicle position)
    val lon: Double,
    val vehicleLat: Double,
    val vehicleLon: Double,
    val gpsAccuracyM: Float,
    val headingDeg: Float,
    val confidence: Float,         // detector confidence 0..1
    val conditionPct: Int,         // 0..100, 100 = like new
    val dirtPct: Int,              // 0..100, share of face that looks dirty/obscured
    val fadePct: Int,              // 0..100, colour fade estimate
    val needsCleaning: Boolean,
    val needsReplacement: Boolean,
    val bboxArea: Float,           // fraction of frame; larger = closer, better view
    val imagePath: String,
    val firstSeen: Long,
    val lastSeen: Long,
    val signText: String = ""      // text read from the sign face (street names), upper-case
)

@Dao
interface SignDao {
    @Insert suspend fun insert(r: SignRecord): Long
    @Update suspend fun update(r: SignRecord)

    @Query("""SELECT * FROM signs WHERE signType = :type
              AND lat BETWEEN :latMin AND :latMax AND lon BETWEEN :lonMin AND :lonMax
              LIMIT 1""")
    suspend fun findNear(type: String, latMin: Double, latMax: Double,
                         lonMin: Double, lonMax: Double): SignRecord?

    @Query("""SELECT * FROM signs WHERE signType = :type AND signText = :text
              AND lat BETWEEN :latMin AND :latMax AND lon BETWEEN :lonMin AND :lonMax
              LIMIT 1""")
    suspend fun findNearText(type: String, text: String, latMin: Double, latMax: Double,
                             lonMin: Double, lonMax: Double): SignRecord?

    @Query("SELECT * FROM signs ORDER BY firstSeen") suspend fun all(): List<SignRecord>
    @Query("SELECT COUNT(*) FROM signs") suspend fun count(): Int
}

@Database(entities = [SignRecord::class], version = 2, exportSchema = false)
abstract class AppDb : RoomDatabase() {
    abstract fun dao(): SignDao
    companion object {
        @Volatile private var inst: AppDb? = null
        fun get(c: Context): AppDb = inst ?: synchronized(this) {
            inst ?: Room.databaseBuilder(c.applicationContext, AppDb::class.java, "signs.db")
                .fallbackToDestructiveMigration()   // test data only: schema changes wipe the DB
                .build().also { inst = it }
        }
    }
}
