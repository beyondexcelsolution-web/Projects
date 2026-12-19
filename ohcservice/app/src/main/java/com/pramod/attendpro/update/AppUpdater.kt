package com.pramod.attendpro.update

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.provider.Settings
import androidx.core.content.FileProvider
import com.pramod.attendpro.BuildConfig
import com.pramod.attendpro.data.db.AttendanceDbHelper
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.io.File
import java.io.FileOutputStream
import java.net.HttpURLConnection
import java.net.URL
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

data class AppUpdateInfo(
    val versionCode: Int,
    val versionName: String,
    val releaseDate: String,
    val apkUrl: String,
    val changes: List<String>
) {
    val isNewerThanInstalled: Boolean
        get() = versionCode > BuildConfig.VERSION_CODE
}

/**
 * Lightweight In-App OTA Updater connected directly to the GitHub Projects repo (`ohcservice/update.json`).
 * Always backs up local SQLite database safely BEFORE downloading and launching in-place APK overwrite,
 * so the client's existing database, users, and attendance records stay 100% intact.
 */
class AppUpdater(private val context: Context) {

    companion object {
        const val UPDATE_MANIFEST_URL =
            "https://raw.githubusercontent.com/beyondexcelsolution-web/Projects/main/ohcservice/update.json"
    }

    suspend fun checkForUpdate(): Result<AppUpdateInfo> = withContext(Dispatchers.IO) {
        try {
            val urlWithBust = "$UPDATE_MANIFEST_URL?t=${System.currentTimeMillis()}"
            val conn = (URL(urlWithBust).openConnection() as HttpURLConnection).apply {
                requestMethod = "GET"
                connectTimeout = 12_000
                readTimeout = 12_000
                setRequestProperty("Cache-Control", "no-cache")
            }
            val code = conn.responseCode
            if (code != HttpURLConnection.HTTP_OK) {
                return@withContext Result.failure(IllegalStateException("Update server returned HTTP $code"))
            }
            val body = conn.inputStream.bufferedReader().use { it.readText() }
            conn.disconnect()

            val json = JSONObject(body)
            val changesJson = json.optJSONArray("changes")
            val changes = mutableListOf<String>()
            if (changesJson != null) {
                for (i in 0 until changesJson.length()) {
                    val item = changesJson.optString(i).trim()
                    if (item.isNotEmpty()) changes.add(item)
                }
            }

            Result.success(
                AppUpdateInfo(
                    versionCode = json.optInt("versionCode", BuildConfig.VERSION_CODE),
                    versionName = json.optString("versionName", BuildConfig.VERSION_NAME),
                    releaseDate = json.optString("releaseDate", ""),
                    apkUrl = json.optString("apkUrl", ""),
                    changes = changes
                )
            )
        } catch (e: Exception) {
            Result.failure(Exception("Could not check updates: ${e.localizedMessage ?: "Check internet"}"))
        }
    }

    /**
     * Step 1 before updating: Safely creates a local copy of the SQLite database (`attendpro.db`)
     * inside app storage (`filesDir/backups/`) so client data is doubly protected before overwrite.
     */
    suspend fun createSafeDatabaseBackup(): Result<File> = withContext(Dispatchers.IO) {
        try {
            val dbFile = context.getDatabasePath(AttendanceDbHelper.DATABASE_NAME)
            if (!dbFile.exists()) {
                return@withContext Result.failure(IllegalStateException("Local database not found yet."))
            }
            val backupDir = File(context.filesDir, "backups").apply { mkdirs() }
            val stamp = SimpleDateFormat("yyyyMMdd_HHmmss", Locale.US).format(Date())
            val backupFile = File(backupDir, "ohc_db_backup_v${BuildConfig.VERSION_NAME}_$stamp.db")
            dbFile.copyTo(backupFile, overwrite = true)

            // Keep only latest 5 backups to keep storage clean
            backupDir.listFiles()
                ?.sortedByDescending { it.lastModified() }
                ?.drop(5)
                ?.forEach { it.delete() }

            Result.success(backupFile)
        } catch (e: Exception) {
            Result.failure(Exception("Database backup failed: ${e.localizedMessage}"))
        }
    }

    /**
     * Step 2: Downloads the signed APK cleanly into `cacheDir/updates/` with live percentage progress.
     */
    suspend fun downloadApk(
        apkUrl: String,
        onProgress: (percent: Int) -> Unit
    ): Result<File> = withContext(Dispatchers.IO) {
        if (apkUrl.isBlank()) {
            return@withContext Result.failure(IllegalArgumentException("Update download URL is missing."))
        }
        try {
            val updateDir = File(context.cacheDir, "updates").apply { mkdirs() }
            val outFile = File(updateDir, "OHC-Services-update.apk")
            if (outFile.exists()) outFile.delete()

            val conn = (URL(apkUrl).openConnection() as HttpURLConnection).apply {
                instanceFollowRedirects = true
                connectTimeout = 20_000
                readTimeout = 60_000
            }
            val code = conn.responseCode
            if (code != HttpURLConnection.HTTP_OK) {
                return@withContext Result.failure(IllegalStateException("Download failed (HTTP $code)"))
            }

            val totalBytes = conn.contentLengthLong
            var downloaded = 0L
            var lastPct = -1

            conn.inputStream.use { input ->
                FileOutputStream(outFile).use { output ->
                    val buf = ByteArray(16 * 1024)
                    while (true) {
                        val read = input.read(buf)
                        if (read <= 0) break
                        output.write(buf, 0, read)
                        downloaded += read
                        if (totalBytes > 0) {
                            val pct = ((downloaded * 100L) / totalBytes).toInt().coerceIn(0, 100)
                            if (pct != lastPct) {
                                lastPct = pct
                                onProgress(pct)
                            }
                        }
                    }
                    output.flush()
                }
            }
            conn.disconnect()

            if (outFile.length() < 100_000L) {
                return@withContext Result.failure(IllegalStateException("Downloaded file is incomplete."))
            }
            onProgress(100)
            Result.success(outFile)
        } catch (e: Exception) {
            Result.failure(Exception("Download failed: ${e.localizedMessage ?: "Check internet"}"))
        }
    }

    /**
     * Step 3: Launches Android's native Package Installer to overwrite/upgrade the app in-place.
     * Existing SQLite database (`attendpro.db`) & Firebase connection stay 100% preserved!
     */
    fun launchInPlaceInstall(apkFile: File): Result<Unit> {
        return try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O && !context.packageManager.canRequestPackageInstalls()) {
                val settingsIntent = Intent(
                    Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                    Uri.parse("package:${context.packageName}")
                ).apply { addFlags(Intent.FLAG_ACTIVITY_NEW_TASK) }
                context.startActivity(settingsIntent)
                return Result.failure(
                    IllegalStateException("Please allow 'Install unknown apps' for OHC Services, then tap Download & Update again.")
                )
            }

            val apkUri = FileProvider.getUriForFile(context, "${context.packageName}.fileprovider", apkFile)
            val installIntent = Intent(Intent.ACTION_VIEW).apply {
                setDataAndType(apkUri, "application/vnd.android.package-archive")
                addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            }
            context.startActivity(installIntent)
            Result.success(Unit)
        } catch (e: Exception) {
            Result.failure(Exception("Installer could not open: ${e.localizedMessage}"))
        }
    }
}
