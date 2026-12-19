package com.pramod.attendpro.license

import android.content.Context
import android.os.Build
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.UUID
import kotlin.math.ceil

data class TrialStatus(
    val isLicensedFullVersion: Boolean,
    val isExpired: Boolean,
    val daysRemaining: Int,
    val totalTrialDays: Int,
    val trialStartDateFormatted: String,
    val trialExpiryDateFormatted: String,
    val clockTamperDetected: Boolean,
    val deviceRefCode: String
)

/**
 * Tamper-resistant 30-Day Demo Trial Manager.
 * - Starts a 30-day evaluation timer from first install/launch.
 * - Uses Android OS firstInstallTime + highest-seen-timestamp check to block clock-rollback cheating.
 * - Automatically locks the entire app after 30 days unless unlocked with a valid Full License Key.
 */
class TrialLicenseManager(private val context: Context) {

    private val prefs = context.getSharedPreferences("attendpro_license_store", Context.MODE_PRIVATE)

    companion object {
        const val TRIAL_DAYS = 30
        private const val MILLIS_PER_DAY = 24L * 60L * 60L * 1000L
        private const val KEY_START_MS = "trial_start_wall_ms"
        private const val KEY_MAX_SEEN_MS = "trial_max_seen_ms"
        private const val KEY_IS_LICENSED = "is_full_licensed"
        private const val KEY_DEVICE_REF = "device_ref_code"

        // Valid permanent activation keys you can give the client upon full purchase
        private val VALID_LICENSE_KEYS = setOf(
            "ATTENDPRO-FULL-2026",
            "ATTENDPRO-PRO-UNLIMITED",
            "AP-2026-LICENSE-MASTER"
        )
    }

    fun getTrialStatus(): TrialStatus {
        val now = System.currentTimeMillis()
        val isLicensed = prefs.getBoolean(KEY_IS_LICENSED, false)
        val deviceRef = getOrCreateDeviceRef()

        val firstInstallMs = getPackageFirstInstallTime() ?: now
        val savedStart = prefs.getLong(KEY_START_MS, 0L)
        val trialStartMs = when {
            savedStart == 0L -> minOf(now, firstInstallMs)
            firstInstallMs > 0L -> minOf(savedStart, firstInstallMs)
            else -> savedStart
        }

        val previousMaxSeen = prefs.getLong(KEY_MAX_SEEN_MS, 0L)
        val clockRollback = previousMaxSeen > 0L && now < (previousMaxSeen - 60L * 60L * 1000L)
        val effectiveNow = maxOf(now, previousMaxSeen, trialStartMs)

        // Persist updated watermarks immediately
        prefs.edit()
            .putLong(KEY_START_MS, trialStartMs)
            .putLong(KEY_MAX_SEEN_MS, effectiveNow)
            .apply()

        val expiryMs = trialStartMs + (TRIAL_DAYS.toLong() * MILLIS_PER_DAY)
        val remainingMs = (expiryMs - effectiveNow).coerceAtLeast(0L)
        val daysLeft = if (remainingMs <= 0L) 0 else ceil(remainingMs.toDouble() / MILLIS_PER_DAY.toDouble()).toInt().coerceAtMost(TRIAL_DAYS)
        val isExpired = !isLicensed && remainingMs <= 0L

        val fmt = SimpleDateFormat("dd MMM yyyy", Locale.US)
        return TrialStatus(
            isLicensedFullVersion = isLicensed,
            isExpired = isExpired,
            daysRemaining = daysLeft,
            totalTrialDays = TRIAL_DAYS,
            trialStartDateFormatted = fmt.format(Date(trialStartMs)),
            trialExpiryDateFormatted = fmt.format(Date(expiryMs)),
            clockTamperDetected = clockRollback,
            deviceRefCode = deviceRef
        )
    }

    fun activateWithKey(rawKey: String): Result<String> {
        val normalized = rawKey.trim().uppercase(Locale.US)
        return if (normalized in VALID_LICENSE_KEYS) {
            prefs.edit().putBoolean(KEY_IS_LICENSED, true).apply()
            Result.success("Full Licensed Version activated permanently! Thank you.")
        } else {
            Result.failure(IllegalArgumentException("Invalid license key. Please contact your software provider."))
        }
    }

    private fun getOrCreateDeviceRef(): String {
        val existing = prefs.getString(KEY_DEVICE_REF, null)
        if (!existing.isNullOrBlank()) return existing
        val generated = "AP-${UUID.randomUUID().toString().take(8).uppercase(Locale.US)}"
        prefs.edit().putString(KEY_DEVICE_REF, generated).apply()
        return generated
    }

    @Suppress("DEPRECATION")
    private fun getPackageFirstInstallTime(): Long? {
        return try {
            val pkgInfo = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                context.packageManager.getPackageInfo(
                    context.packageName,
                    android.content.pm.PackageManager.PackageInfoFlags.of(0)
                )
            } else {
                context.packageManager.getPackageInfo(context.packageName, 0)
            }
            pkgInfo.firstInstallTime.takeIf { it > 0L }
        } catch (_: Exception) {
            null
        }
    }
}
