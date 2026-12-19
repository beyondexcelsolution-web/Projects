package com.pramod.attendpro.location

import android.Manifest
import android.annotation.SuppressLint
import android.content.Context
import android.content.pm.PackageManager
import android.location.Location
import android.location.LocationManager
import android.os.Build
import androidx.core.content.ContextCompat
import com.google.android.gms.location.LocationServices
import com.google.android.gms.location.Priority
import com.google.android.gms.tasks.CancellationTokenSource
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.withTimeoutOrNull
import kotlin.coroutines.resume
import kotlin.math.roundToInt

data class GpsReading(
    val latitude: Double,
    val longitude: Double,
    val accuracyMeters: Float,
    val isMockLocation: Boolean,
    val provider: String,
    val timestamp: Long = System.currentTimeMillis()
)

class LocationHelper(private val context: Context) {

    fun hasLocationPermission(): Boolean {
        val fine = ContextCompat.checkSelfPermission(context, Manifest.permission.ACCESS_FINE_LOCATION) == PackageManager.PERMISSION_GRANTED
        val coarse = ContextCompat.checkSelfPermission(context, Manifest.permission.ACCESS_COARSE_LOCATION) == PackageManager.PERMISSION_GRANTED
        return fine || coarse
    }

    fun isLocationEnabled(): Boolean {
        val lm = context.getSystemService(Context.LOCATION_SERVICE) as LocationManager
        return try {
            lm.isProviderEnabled(LocationManager.GPS_PROVIDER) || lm.isProviderEnabled(LocationManager.NETWORK_PROVIDER)
        } catch (_: Exception) {
            false
        }
    }

    /**
     * Computes exact surface distance in meters using Android's built-in WGS84 ellipsoid calculation (100% Free, no Maps API).
     */
    fun calculateDistanceMeters(
        fromLat: Double,
        fromLng: Double,
        toLat: Double,
        toLng: Double
    ): Double {
        val results = FloatArray(1)
        Location.distanceBetween(fromLat, fromLng, toLat, toLng, results)
        return results[0].toDouble()
    }

    fun formatDistance(meters: Double): String {
        return if (meters < 1000.0) {
            "${meters.roundToInt()} m"
        } else {
            String.format("%.2f km", meters / 1000.0)
        }
    }

    @Suppress("DEPRECATION")
    private fun checkIsMock(location: Location): Boolean {
        return if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            location.isMock
        } else {
            location.isFromMockProvider
        }
    }

    @SuppressLint("MissingPermission")
    suspend fun fetchCurrentLocation(): Result<GpsReading> {
        if (!hasLocationPermission()) {
            return Result.failure(SecurityException("Location permission not granted. Please allow GPS access."))
        }
        if (!isLocationEnabled()) {
            return Result.failure(IllegalStateException("GPS / Location is turned OFF. Please enable Location in phone settings."))
        }

        // 1. Try high-accuracy FusedLocationProviderClient first
        val fusedResult = withTimeoutOrNull(8000L) {
            fetchViaFusedClient()
        }
        if (fusedResult != null) {
            return Result.success(fusedResult)
        }

        // 2. Fallback to Android native LocationManager last known location (GPS -> Network)
        val fallback = fetchViaLocationManager()
        if (fallback != null) {
            return Result.success(fallback)
        }

        return Result.failure(
            IllegalStateException("Unable to acquire GPS fix right now. Move near a window or outdoors and tap Refresh GPS.")
        )
    }

    @SuppressLint("MissingPermission")
    private suspend fun fetchViaFusedClient(): GpsReading? = suspendCancellableCoroutine { cont ->
        try {
            val client = LocationServices.getFusedLocationProviderClient(context)
            val cts = CancellationTokenSource()
            cont.invokeOnCancellation { cts.cancel() }

            client.getCurrentLocation(Priority.PRIORITY_HIGH_ACCURACY, cts.token)
                .addOnSuccessListener { loc ->
                    if (loc != null) {
                        if (cont.isActive) {
                            cont.resume(
                                GpsReading(
                                    latitude = loc.latitude,
                                    longitude = loc.longitude,
                                    accuracyMeters = loc.accuracy,
                                    isMockLocation = checkIsMock(loc),
                                    provider = loc.provider ?: "fused"
                                )
                            )
                        }
                    } else {
                        // Try lastLocation from fused client
                        client.lastLocation
                            .addOnSuccessListener { last ->
                                if (cont.isActive) {
                                    cont.resume(
                                        last?.let {
                                            GpsReading(
                                                latitude = it.latitude,
                                                longitude = it.longitude,
                                                accuracyMeters = it.accuracy,
                                                isMockLocation = checkIsMock(it),
                                                provider = it.provider ?: "fused-last"
                                            )
                                        }
                                    )
                                }
                            }
                            .addOnFailureListener {
                                if (cont.isActive) cont.resume(null)
                            }
                    }
                }
                .addOnFailureListener {
                    if (cont.isActive) cont.resume(null)
                }
        } catch (_: Exception) {
            if (cont.isActive) cont.resume(null)
        }
    }

    @SuppressLint("MissingPermission")
    private fun fetchViaLocationManager(): GpsReading? {
        return try {
            val lm = context.getSystemService(Context.LOCATION_SERVICE) as LocationManager
            val providers = listOf(
                LocationManager.GPS_PROVIDER,
                LocationManager.NETWORK_PROVIDER,
                LocationManager.PASSIVE_PROVIDER
            )
            val best = providers.mapNotNull { p ->
                try { lm.getLastKnownLocation(p) } catch (_: Exception) { null }
            }.minByOrNull { it.accuracy }

            best?.let {
                GpsReading(
                    latitude = it.latitude,
                    longitude = it.longitude,
                    accuracyMeters = it.accuracy,
                    isMockLocation = checkIsMock(it),
                    provider = it.provider ?: "gps"
                )
            }
        } catch (_: Exception) {
            null
        }
    }
}
