package com.pramod.attendpro.update

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.provider.Settings
import android.util.Base64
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
 * Resilient In-App OTA Updater connected to `beyondexcelsolution-web/Projects` (`ohcservice/update.json`).
 * Uses GitHub API (zero cache delay) + jsDelivr CDN (fast & unblocked on Indian mobile networks).
 * Always backs up local SQLite database safely BEFORE downloading and launching in-place APK overwrite.
 */
class AppUpdater(private val context: Context) {

    companion object {
        private const val GITHUB_API_MANIFEST =
            "https://api.github.com/repos/beyondexcelsolution-web/Projects/contents/ohcservice/update.json"
        private const val JSDELIVR_MANIFEST =
            "https://cdn.jsdelivr.net/gh/beyondexcelsolution-web/Projects@main/ohcservice/update.json"
        private const val RAW_GITHUB_MANIFEST =
            "https://raw.githubusercontent.com/beyondexcelsolution-web/Projects/main/ohcservice/update.json"
        private const val DEFAULT_CDN_APK_URL =
            "https://cdn.jsdelivr.net/gh/beyondexcelsolution-web/Projects@main/ohcservice/releases/OHC-Services-latest.apk"
    }

    suspend fun checkForUpdate(): Result<AppUpdateInfo> = withContext(Dispatchers.IO) {
        val ts = System.currentTimeMillis()
        var lastError: Exception? = null

        // 1. Primary: GitHub Contents API (zero cache delay + works reliably on Indian ISPs)
        try {
            val apiText = httpGetText("$GITHUB_API_MANIFEST?t=$ts")
            val wrapper = JSONObject(apiText)
            val b64 = wrapper.optString("content", "").replace("\n", "").replace("\r", "")
            if (b64.isNotBlank()) {
                val decoded = String(Base64.decode(b64, Base64.DEFAULT), Charsets.UTF_8)
                return@withContext Result.success(parseManifest(decoded))
            }
        } catch (e: Exception) {
            lastError = e
        }

        // 2. Fallback: jsDelivr CDN (fast global & India edge servers)
        try {
            val text = httpGetText("$JSDELIVR_MANIFEST?t=$ts")
            return@withContext Result.success(parseManifest(text))
        } catch (e: Exception) {
            lastError = e
        }

        // 3. Fallback: Raw GitHub
        try {
            val text = httpGetText("$RAW_GITHUB_MANIFEST?t=$ts")
            return@withContext Result.success(parseManifest(text))
        } catch (e: Exception) {
            lastError = e
        }

        Result.failure(Exception("Could not check updates: ${lastError?.localizedMessage ?: "Check internet"}"))
    }

    private fun httpGetText(urlStr: String): String {
        val conn = (URL(urlStr).openConnection() as HttpURLConnection).apply {
            requestMethod = "GET"
            connectTimeout = 10_000
            readTimeout = 10_000
            setRequestProperty("User-Agent", "OHC-Services-Android/${BuildConfig.VERSION_NAME}")
            setRequestProperty("Accept", "application/json")
            setRequestProperty("Cache-Control", "no-cache")
        }
        val code = conn.responseCode
        if (code != HttpURLConnection.HTTP_OK) {
            conn.disconnect()
            throw IllegalStateException("HTTP $code")
        }
        val body = conn.inputStream.bufferedReader().use { it.readText() }
        conn.disconnect()
        return body
    }

    private fun parseManifest(rawJson: String): AppUpdateInfo {
        val json = JSONObject(rawJson)
        val changesJson = json.optJSONArray("changes")
        val changes = mutableListOf<String>()
        if (changesJson != null) {
            for (i in 0 until changesJson.length()) {
                val item = changesJson.optString(i).trim()
                if (item.isNotEmpty()) changes.add(item)
            }
        }
        return AppUpdateInfo(
            versionCode = json.optInt("versionCode", BuildConfig.VERSION_CODE),
            versionName = json.optString("versionName", BuildConfig.VERSION_NAME),
            releaseDate = json.optString("releaseDate", ""),
            apkUrl = json.optString("apkUrl", DEFAULT_CDN_APK_URL).ifBlank { DEFAULT_CDN_APK_URL },
            changes = changes
        )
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
     * Automatically falls back to jsDelivr CDN if primary URL times out.
     */
    suspend fun downloadApk(
        apkUrl: String,
        onProgress: (percent: Int) -> Unit
    ): Result<File> = withContext(Dispatchers.IO) {
        val urlsToTry = listOf(apkUrl, DEFAULT_CDN_APK_URL).distinct().filter { it.isNotBlank() }
        var lastErr: Exception? = null

        for (targetUrl in urlsToTry) {
            try {
                val updateDir = File(context.cacheDir, "updates").apply { mkdirs() }
                val outFile = File(updateDir, "OHC-Services-update.apk")
                if (outFile.exists()) outFile.delete()

                val conn = (URL(targetUrl).openConnection() as HttpURLConnection).apply {
                    instanceFollowRedirects = true
                    connectTimeout = 15_000
                    readTimeout = 60_000
                    setRequestProperty("User-Agent", "OHC-Services-Android/${BuildConfig.VERSION_NAME}")
                }
                val code = conn.responseCode
                if (code != HttpURLConnection.HTTP_OK) {
                    conn.disconnect()
                    throw IllegalStateException("HTTP $code")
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

                if (outFile.length() >= 100_000L) {
                    onProgress(100)
                    return@withContext Result.success(outFile)
                }
            } catch (e: Exception) {
                lastErr = e
            }
        }
        Result.failure(Exception("Download failed: ${lastErr?.localizedMessage ?: "Check internet"}"))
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
