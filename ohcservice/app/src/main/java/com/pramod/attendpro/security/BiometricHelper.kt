package com.pramod.attendpro.security

import android.annotation.SuppressLint
import android.content.Context
import android.hardware.biometrics.BiometricManager
import android.hardware.biometrics.BiometricPrompt
import android.os.Build
import android.os.CancellationSignal
import android.provider.Settings
import androidx.core.content.ContextCompat

data class BiometricCapability(
    val isAvailable: Boolean,
    val statusMessage: String
)

/**
 * Native Android Hardware Fingerprint / Biometric Verifier + 1-Employee-1-Phone Device ID Lock.
 * Uses Android Framework BiometricPrompt (zero external dependencies, hardware-backed verification).
 */
class BiometricHelper(private val context: Context) {

    @SuppressLint("HardwareIds")
    fun getDeviceId(): String {
        return try {
            Settings.Secure.getString(context.contentResolver, Settings.Secure.ANDROID_ID) ?: "UNKNOWN_DEVICE"
        } catch (_: Exception) {
            "UNKNOWN_DEVICE"
        }
    }

    fun shortDeviceLabel(deviceId: String?): String {
        if (deviceId.isNullOrBlank()) return "Not Bound Yet"
        return "DEV-${deviceId.take(8).uppercase()}"
    }

    fun checkBiometricStatus(): BiometricCapability {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.P) {
            return BiometricCapability(
                isAvailable = false,
                statusMessage = "Biometric prompt requires Android 9 or above."
            )
        }
        return if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            val bm = context.getSystemService(BiometricManager::class.java)
            val result = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                bm?.canAuthenticate(BiometricManager.Authenticators.BIOMETRIC_STRONG or BiometricManager.Authenticators.BIOMETRIC_WEAK)
            } else {
                @Suppress("DEPRECATION")
                bm?.canAuthenticate()
            }
            when (result) {
                BiometricManager.BIOMETRIC_SUCCESS ->
                    BiometricCapability(true, "Fingerprint sensor ready")
                BiometricManager.BIOMETRIC_ERROR_NONE_ENROLLED ->
                    BiometricCapability(false, "No fingerprint enrolled in Phone Settings -> Security. Please add your fingerprint.")
                BiometricManager.BIOMETRIC_ERROR_NO_HARDWARE ->
                    BiometricCapability(false, "This device does not have a fingerprint sensor.")
                BiometricManager.BIOMETRIC_ERROR_HW_UNAVAILABLE ->
                    BiometricCapability(false, "Fingerprint sensor is temporarily unavailable.")
                else ->
                    BiometricCapability(false, "Biometric authentication unavailable on this device.")
            }
        } else {
            // Android 9 (API 28) supports BiometricPrompt natively
            BiometricCapability(true, "Fingerprint sensor ready")
        }
    }

    /**
     * Triggers Android's native Fingerprint / Biometric Scanner popup.
     * Attendance is marked ONLY when hardware fingerprint verification succeeds!
     */
    fun promptFingerprintVerification(
        title: String = "Fingerprint Attendance Verification",
        subtitle: String = "Touch the fingerprint sensor to confirm your identity",
        description: String = "Your fingerprint must match the registered owner of this phone to mark attendance.",
        onSuccess: () -> Unit,
        onError: (String) -> Unit
    ) {
        val capability = checkBiometricStatus()
        if (!capability.isAvailable) {
            onError(capability.statusMessage)
            return
        }

        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.P) {
            onError("Fingerprint attendance requires Android 9 or higher.")
            return
        }

        try {
            val executor = ContextCompat.getMainExecutor(context)
            val cancellationSignal = CancellationSignal()

            val builder = BiometricPrompt.Builder(context)
                .setTitle(title)
                .setSubtitle(subtitle)
                .setDescription(description)
                .setNegativeButton("Cancel", executor) { _, _ ->
                    onError("Fingerprint verification cancelled.")
                }

            val prompt = builder.build()
            prompt.authenticate(
                cancellationSignal,
                executor,
                object : BiometricPrompt.AuthenticationCallback() {
                    override fun onAuthenticationSucceeded(result: BiometricPrompt.AuthenticationResult?) {
                        super.onAuthenticationSucceeded(result)
                        onSuccess()
                    }

                    override fun onAuthenticationFailed() {
                        super.onAuthenticationFailed()
                        // User can retry automatically inside system dialog
                    }

                    override fun onAuthenticationError(errorCode: Int, errString: CharSequence?) {
                        super.onAuthenticationError(errorCode, errString)
                        onError(errString?.toString()?.ifBlank { "Fingerprint verification failed." } ?: "Fingerprint verification failed.")
                    }
                }
            )
        } catch (e: Exception) {
            onError("Could not start fingerprint scanner: ${e.localizedMessage}")
        }
    }
}
