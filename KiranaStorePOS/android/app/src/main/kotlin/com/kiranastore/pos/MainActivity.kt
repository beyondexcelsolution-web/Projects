package com.kiranastore.pos

import android.Manifest
import android.app.Activity
import android.bluetooth.BluetoothAdapter
import android.bluetooth.BluetoothDevice
import android.bluetooth.BluetoothManager
import android.bluetooth.BluetoothSocket
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioManager
import android.media.AudioTrack
import android.media.ToneGenerator
import android.net.Uri
import android.os.Build
import android.os.VibrationEffect
import android.os.Vibrator
import android.provider.DocumentsContract
import android.provider.MediaStore
import android.provider.Settings
import androidx.core.content.FileProvider
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel
import java.io.File
import java.io.FileOutputStream
import java.io.OutputStream
import java.util.UUID

class MainActivity: FlutterActivity() {
    private val CHANNEL = "com.kiranastore.pos/camera"
    private val FEEDBACK_CHANNEL = "com.kiranastore.pos/feedback"
    private val DRIVE_CHANNEL = "com.kiranastore.pos/drive"
    private val BT_CHANNEL = "com.kiranastore.pos/bluetooth"
    private val UPDATER_CHANNEL = "com.kiranastore.pos/updater"
    private val REQUEST_IMAGE_CAPTURE = 1001
    private val REQUEST_CAMERA_PERMISSION = 1002
    private val REQUEST_DRIVE_FOLDER = 2001
    private val REQUEST_BLUETOOTH_PERMISSION = 3001
    private val REQUEST_ENABLE_BT = 3002
    private val SPP_UUID: UUID = UUID.fromString("00001101-0000-1000-8000-00805F9B34FB")

    private var pendingResult: MethodChannel.Result? = null
    private var pendingDriveResult: MethodChannel.Result? = null
    private var pendingBtPermissionResult: MethodChannel.Result? = null
    private var pendingBtEnableResult: MethodChannel.Result? = null
    private var currentPhotoPath: String? = null
    private var toneGenerator: ToneGenerator? = null
    private var scannerAudioTrack: AudioTrack? = null

    @Volatile
    private var btSocket: BluetoothSocket? = null
    @Volatile
    private var btOutputStream: OutputStream? = null
    @Volatile
    private var btConnectedAddress: String? = null
    private val btLock = Any()

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)

        // AudioTrack & ToneGenerator are initialized lazily on first scanner beep
        // to guarantee zero startup crashes on any Android OEM / audio policy.

        // Dedicated sound beep, vibration, and WhatsApp launcher channel
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, FEEDBACK_CHANNEL).setMethodCallHandler { call, result ->
            when (call.method) {
                "playScannerBeepAndVibrate" -> {
                    playScannerBeepAndVibrate()
                    result.success(true)
                }
                "openWhatsApp" -> {
                    val phone = call.argument<String>("phone") ?: ""
                    val text = call.argument<String>("text") ?: ""
                    try {
                        val encoded = java.net.URLEncoder.encode(text, "UTF-8")
                        val uri = if (phone.isNotBlank()) {
                            Uri.parse("whatsapp://send?phone=$phone&text=$encoded")
                        } else {
                            Uri.parse("whatsapp://send?text=$encoded")
                        }
                        val intent = Intent(Intent.ACTION_VIEW, uri)
                        intent.flags = Intent.FLAG_ACTIVITY_NEW_TASK
                        try {
                            startActivity(intent)
                            result.success(true)
                        } catch (e: Exception) {
                            val webUri = if (phone.isNotBlank()) {
                                Uri.parse("https://api.whatsapp.com/send?phone=$phone&text=$encoded")
                            } else {
                                Uri.parse("https://api.whatsapp.com/send?text=$encoded")
                            }
                            val webIntent = Intent(Intent.ACTION_VIEW, webUri)
                            webIntent.flags = Intent.FLAG_ACTIVITY_NEW_TASK
                            startActivity(webIntent)
                            result.success(true)
                        }
                    } catch (ex: Exception) {
                        result.error("WHATSAPP_FAILED", ex.message, null)
                    }
                }
                else -> {
                    result.notImplemented()
                }
            }
        }

        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, DRIVE_CHANNEL).setMethodCallHandler { call, result ->
            when (call.method) {
                "launchGoogleDriveApp" -> {
                    try {
                        val filePath = call.argument<String>("filePath") ?: ""
                        val title = call.argument<String>("title") ?: "Kirana_Store_Backup.json"
                        val file = File(filePath)
                        if (!file.exists()) {
                            result.error("FILE_NOT_FOUND", "Backup file does not exist", null)
                            return@setMethodCallHandler
                        }
                        val contentUri = FileProvider.getUriForFile(
                            this@MainActivity,
                            "${applicationContext.packageName}.fileprovider",
                            file
                        )

                        // Explicitly grant permission to Google Drive package
                        try {
                            grantUriPermission(
                                "com.google.android.apps.docs",
                                contentUri,
                                Intent.FLAG_GRANT_READ_URI_PERMISSION
                            )
                        } catch (_: Exception) {}

                        val intent = Intent(Intent.ACTION_SEND).apply {
                            type = "*/*"
                            setPackage("com.google.android.apps.docs")
                            putExtra(Intent.EXTRA_STREAM, contentUri)
                            putExtra(Intent.EXTRA_SUBJECT, title)
                            putExtra(Intent.EXTRA_TEXT, "Kirana Store Full 100% Data Backup")
                            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                        }
                        startActivity(intent)
                        result.success(true)
                    } catch (e: android.content.ActivityNotFoundException) {
                        result.error("NOT_INSTALLED", "Google Drive app is not installed", null)
                    } catch (e: Exception) {
                        result.error("DRIVE_ERROR", e.message, null)
                    }
                }
                "hasFolder" -> result.success(savedTreeUri() != null)
                "folderName" -> result.success(savedFolderLabel())
                "pickFolder" -> {
                    if (pendingDriveResult != null) {
                        result.error("BUSY", "Folder picker already open", null)
                        return@setMethodCallHandler
                    }
                    pendingDriveResult = result
                    try {
                        val intent = Intent(Intent.ACTION_OPEN_DOCUMENT_TREE)
                        intent.addFlags(
                            Intent.FLAG_GRANT_READ_URI_PERMISSION or
                                Intent.FLAG_GRANT_WRITE_URI_PERMISSION or
                                Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION or
                                Intent.FLAG_GRANT_PREFIX_URI_PERMISSION
                        )
                        startActivityForResult(intent, REQUEST_DRIVE_FOLDER)
                    } catch (e: Exception) {
                        pendingDriveResult = null
                        result.error("DRIVE_PICK", e.message, null)
                    }
                }
                "saveFile" -> {
                    try {
                        val path = call.argument<String>("path") ?: ""
                        val fileName = call.argument<String>("fileName") ?: "kirana_store_backup.json"
                        val tree = savedTreeUri() ?: throw IllegalStateException("Google Drive folder select nahi hai")
                        val bytes = File(path).readBytes()
                        writeNamedFile(tree, fileName, bytes)
                        result.success(savedFolderLabel() ?: "Google Drive")
                    } catch (e: Exception) {
                        result.error("DRIVE_SAVE", e.message, null)
                    }
                }
                "readFile" -> {
                    try {
                        val fileName = call.argument<String>("fileName") ?: "kirana_store_backup.json"
                        val destPath = call.argument<String>("destPath") ?: ""
                        val tree = savedTreeUri() ?: throw IllegalStateException("Google Drive folder select nahi hai")
                        val found = readNamedFile(tree, fileName, File(destPath))
                        result.success(found)
                    } catch (e: Exception) {
                        result.error("DRIVE_READ", e.message, null)
                    }
                }
                else -> result.notImplemented()
            }
        }

        // Direct Bluetooth Thermal & Barcode Label Printer Channel (Classic SPP RFCOMM)
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, BT_CHANNEL).setMethodCallHandler { call, result ->
            when (call.method) {
                "isBluetoothSupported" -> {
                    result.success(getBtAdapter() != null)
                }
                "isBluetoothEnabled" -> {
                    val adapter = getBtAdapter()
                    result.success(adapter?.isEnabled == true)
                }
                "hasPermissions" -> {
                    result.success(hasBtPermissions())
                }
                "requestPermissions" -> {
                    if (hasBtPermissions()) {
                        result.success(true)
                    } else if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
                        if (pendingBtPermissionResult != null) {
                            result.error("BUSY", "Permission dialog already open", null)
                            return@setMethodCallHandler
                        }
                        pendingBtPermissionResult = result
                        requestPermissions(
                            arrayOf(
                                Manifest.permission.BLUETOOTH_CONNECT,
                                Manifest.permission.BLUETOOTH_SCAN
                            ),
                            REQUEST_BLUETOOTH_PERMISSION
                        )
                    } else {
                        result.success(true)
                    }
                }
                "requestEnableBluetooth" -> {
                    val adapter = getBtAdapter()
                    if (adapter == null) {
                        result.error("NO_BLUETOOTH", "Is phone me Bluetooth hardware nahi hai.", null)
                        return@setMethodCallHandler
                    }
                    if (adapter.isEnabled) {
                        result.success(true)
                        return@setMethodCallHandler
                    }
                    if (!hasBtPermissions()) {
                        result.error("NO_PERMISSION", "Bluetooth permission nahi mili.", null)
                        return@setMethodCallHandler
                    }
                    if (pendingBtEnableResult != null) {
                        result.error("BUSY", "Bluetooth enable dialog already open", null)
                        return@setMethodCallHandler
                    }
                    pendingBtEnableResult = result
                    try {
                        @Suppress("MissingPermission")
                        val enableIntent = Intent(BluetoothAdapter.ACTION_REQUEST_ENABLE)
                        startActivityForResult(enableIntent, REQUEST_ENABLE_BT)
                    } catch (e: Exception) {
                        pendingBtEnableResult = null
                        result.error("BT_ENABLE_ERROR", e.message, null)
                    }
                }
                "openBluetoothSettings" -> {
                    try {
                        val intent = Intent(Settings.ACTION_BLUETOOTH_SETTINGS)
                        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                        startActivity(intent)
                        result.success(true)
                    } catch (e: Exception) {
                        result.error("SETTINGS_ERROR", e.message, null)
                    }
                }
                "getPairedDevices" -> {
                    if (!hasBtPermissions()) {
                        result.error("NO_PERMISSION", "Bluetooth permission grant karein.", null)
                        return@setMethodCallHandler
                    }
                    val adapter = getBtAdapter()
                    if (adapter == null) {
                        result.success(emptyList<Map<String, String>>())
                        return@setMethodCallHandler
                    }
                    try {
                        @Suppress("MissingPermission")
                        val bonded = adapter.bondedDevices ?: emptySet()
                        val list = bonded.map { device ->
                            @Suppress("MissingPermission")
                            val devName = try {
                                device.name?.takeIf { it.isNotBlank() } ?: "Bluetooth Printer"
                            } catch (_: SecurityException) {
                                "Bluetooth Printer"
                            }
                            mapOf(
                                "name" to devName,
                                "address" to device.address
                            )
                        }.sortedBy { it["name"]?.lowercase() ?: "" }
                        result.success(list)
                    } catch (e: SecurityException) {
                        result.error("NO_PERMISSION", "Bluetooth Connect permission chahiye.", null)
                    } catch (e: Exception) {
                        result.error("BT_LIST_ERROR", e.message, null)
                    }
                }
                "getConnectedAddress" -> {
                    val connected = synchronized(btLock) {
                        if (btSocket?.isConnected == true) btConnectedAddress else null
                    }
                    result.success(connected)
                }
                "disconnect" -> {
                    Thread {
                        closeBtSocket()
                        runOnUiThread { result.success(true) }
                    }.start()
                }
                "connect" -> {
                    val address = call.argument<String>("address")?.trim() ?: ""
                    if (address.isEmpty()) {
                        result.error("INVALID_ADDRESS", "Printer MAC address khali hai.", null)
                        return@setMethodCallHandler
                    }
                    if (!hasBtPermissions()) {
                        result.error("NO_PERMISSION", "Bluetooth permission grant karein.", null)
                        return@setMethodCallHandler
                    }
                    Thread {
                        try {
                            connectBtPrinter(address)
                            runOnUiThread { result.success(true) }
                        } catch (e: Exception) {
                            runOnUiThread {
                                result.error("BT_CONNECT_FAILED", e.message ?: "Printer connect nahi hua", null)
                            }
                        }
                    }.start()
                }
                "printBytes" -> {
                    val address = call.argument<String>("address")?.trim() ?: ""
                    val bytes = call.argument<ByteArray>("bytes")
                    if (address.isEmpty() || bytes == null || bytes.isEmpty()) {
                        result.error("INVALID_ARGS", "Printer address ya print data khali hai.", null)
                        return@setMethodCallHandler
                    }
                    if (!hasBtPermissions()) {
                        result.error("NO_PERMISSION", "Bluetooth permission grant karein.", null)
                        return@setMethodCallHandler
                    }
                    Thread {
                        try {
                            writeBtBytes(address, bytes)
                            runOnUiThread { result.success(true) }
                        } catch (e: Exception) {
                            runOnUiThread {
                                result.error("BT_PRINT_FAILED", e.message ?: "Print failed", null)
                            }
                        }
                    }.start()
                }
                else -> result.notImplemented()
            }
        }

        // In-App APK Self-Updater Channel (preserves 100% of existing SQLite user data)
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, UPDATER_CHANNEL).setMethodCallHandler { call, result ->
            when (call.method) {
                "getAppVersionInfo" -> {
                    try {
                        val pInfo = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                            packageManager.getPackageInfo(packageName, PackageManager.PackageInfoFlags.of(0))
                        } else {
                            @Suppress("DEPRECATION")
                            packageManager.getPackageInfo(packageName, 0)
                        }
                        val versionCode = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
                            pInfo.longVersionCode.toInt()
                        } else {
                            @Suppress("DEPRECATION")
                            pInfo.versionCode
                        }
                        result.success(
                            mapOf(
                                "versionName" to (pInfo.versionName ?: "1.0.0"),
                                "versionCode" to versionCode
                            )
                        )
                    } catch (e: Exception) {
                        result.error("VERSION_ERROR", e.message, null)
                    }
                }
                "canRequestPackageInstalls" -> {
                    val allowed = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                        packageManager.canRequestPackageInstalls()
                    } else {
                        true
                    }
                    result.success(allowed)
                }
                "openInstallPermissionSettings" -> {
                    try {
                        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                            val intent = Intent(
                                Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                                Uri.parse("package:$packageName")
                            ).apply {
                                addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                            }
                            startActivity(intent)
                        }
                        result.success(true)
                    } catch (e: Exception) {
                        result.error("PERM_SETTINGS_ERROR", e.message, null)
                    }
                }
                "installApk" -> {
                    val filePath = call.argument<String>("filePath") ?: ""
                    var apkFile = File(filePath)
                    if (!apkFile.exists() || apkFile.length() == 0L) {
                        val candidates = listOfNotNull(
                            File(filesDir, "KiranaStore_Update.apk"),
                            File(cacheDir, "KiranaStore_Update.apk"),
                            getExternalFilesDir(null)?.let { File(it, "KiranaStore_Update.apk") }
                        )
                        val found = candidates.firstOrNull { it.exists() && it.length() > 1024L * 1024L }
                        if (found != null) {
                            apkFile = found
                        } else {
                            result.error("APK_NOT_FOUND", "Downloaded APK file nahi mili. Dobara Download dabayein.", null)
                            return@setMethodCallHandler
                        }
                    }
                    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O && !packageManager.canRequestPackageInstalls()) {
                        try {
                            val permIntent = Intent(
                                Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                                Uri.parse("package:$packageName")
                            ).apply {
                                addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                            }
                            startActivity(permIntent)
                        } catch (_: Exception) {}
                        result.success("NEEDS_PERMISSION")
                        return@setMethodCallHandler
                    }
                    try {
                        val contentUri = FileProvider.getUriForFile(
                            this@MainActivity,
                            "${applicationContext.packageName}.fileprovider",
                            apkFile
                        )
                        val installIntent = Intent(Intent.ACTION_VIEW).apply {
                            setDataAndType(contentUri, "application/vnd.android.package-archive")
                            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                        }
                        startActivity(installIntent)
                        result.success("STARTED")
                    } catch (e: Exception) {
                        result.error("INSTALL_ERROR", e.message ?: "APK install start nahi ho paya.", null)
                    }
                }
                else -> result.notImplemented()
            }
        }

        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, CHANNEL).setMethodCallHandler { call, result ->
            if (call.method == "takePhoto") {
                pendingResult = result
                if (checkSelfPermission(Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED) {
                    requestPermissions(arrayOf(Manifest.permission.CAMERA), REQUEST_CAMERA_PERMISSION)
                } else {
                    launchCamera()
                }
            } else if (call.method == "playBeep") {
                playScannerBeepAndVibrate()
                result.success(true)
            } else {
                result.notImplemented()
            }
        }
    }

    /**
     * Synthesize razor-sharp, piercing supermarket POS scanner beep (2800Hz)
     * Audible clearly across the counter to both shopkeeper and customer.
     */
    private fun initScannerAudioTrack() {
        try {
            val sampleRate = 44100
            val durationMs = 95 // Snappy 95ms retail scanner duration
            val numSamples = (sampleRate * durationMs / 1000)
            val pcm = ShortArray(numSamples)
            val freq = 2800.0 // Supermarket barcode scanner piercing frequency

            val attackSamples = (sampleRate * 0.003).toInt() // 3ms attack
            val decaySamples = (sampleRate * 0.008).toInt()  // 8ms decay

            for (i in 0 until numSamples) {
                val angle = 2.0 * Math.PI * i * freq / sampleRate
                // Piercing 2800Hz tone with crisp high harmonic
                var sample = Math.sin(angle) + 0.12 * Math.sin(angle * 2.0)

                if (i < attackSamples) {
                    sample *= (i.toDouble() / attackSamples)
                } else if (i > numSamples - decaySamples) {
                    sample *= ((numSamples - i).toDouble() / decaySamples)
                }

                pcm[i] = (sample * 31500.0).toInt().coerceIn(-32768, 32767).toShort()
            }

            val attributes = AudioAttributes.Builder()
                .setUsage(AudioAttributes.USAGE_MEDIA)
                .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION)
                .build()

            val format = AudioFormat.Builder()
                .setSampleRate(sampleRate)
                .setChannelMask(AudioFormat.CHANNEL_OUT_MONO)
                .setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                .build()

            val track = AudioTrack(
                attributes,
                format,
                pcm.size * 2,
                AudioTrack.MODE_STATIC,
                AudioManager.AUDIO_SESSION_ID_GENERATE
            )
            track.write(pcm, 0, pcm.size)
            scannerAudioTrack = track
        } catch (_: Throwable) {
            scannerAudioTrack = null
        }
    }

    private fun playScannerBeepAndVibrate() {
        if (scannerAudioTrack == null) {
            initScannerAudioTrack()
        }
        // 1. Ensure phone media speaker volume is loud enough (at least 85%) for busy retail counter
        try {
            val audioManager = getSystemService(Context.AUDIO_SERVICE) as? AudioManager
            if (audioManager != null) {
                val maxVol = audioManager.getStreamMaxVolume(AudioManager.STREAM_MUSIC)
                val currentVol = audioManager.getStreamVolume(AudioManager.STREAM_MUSIC)
                if (currentVol < (maxVol * 0.85).toInt()) {
                    audioManager.setStreamVolume(AudioManager.STREAM_MUSIC, (maxVol * 0.90).toInt(), 0)
                }
            }
        } catch (_: Throwable) {}

        // 2. Play sharp 2800Hz barcode scanner beep (zero latency, instant)
        var played = false
        try {
            scannerAudioTrack?.let { track ->
                if (track.playState == AudioTrack.PLAYSTATE_PLAYING) {
                    track.stop()
                }
                track.setVolume(1.0f)
                track.reloadStaticData()
                track.play()
                played = true
            }
        } catch (_: Throwable) {
            played = false
        }

        // Fallback tone if AudioTrack is not available
        if (!played) {
            try {
                if (toneGenerator == null) {
                    toneGenerator = ToneGenerator(AudioManager.STREAM_MUSIC, 100)
                }
                toneGenerator?.startTone(ToneGenerator.TONE_CDMA_PIP, 100)
            } catch (_: Throwable) {
                try {
                    val fallbackTone = ToneGenerator(AudioManager.STREAM_NOTIFICATION, 100)
                    fallbackTone.startTone(ToneGenerator.TONE_CDMA_PIP, 100)
                } catch (_: Throwable) {}
            }
        }

        // 3. Vibrate phone (Android 8 to 15 compatibility)
        try {
            val vibrator = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
                val vm = getSystemService(Context.VIBRATOR_MANAGER_SERVICE) as? android.os.VibratorManager
                vm?.defaultVibrator ?: (getSystemService(Context.VIBRATOR_SERVICE) as? Vibrator)
            } else {
                @Suppress("DEPRECATION")
                getSystemService(Context.VIBRATOR_SERVICE) as? Vibrator
            }

            if (vibrator != null && vibrator.hasVibrator()) {
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                    vibrator.vibrate(VibrationEffect.createOneShot(130, VibrationEffect.DEFAULT_AMPLITUDE))
                } else {
                    @Suppress("DEPRECATION")
                    vibrator.vibrate(130)
                }
            }
        } catch (_: Exception) {}
    }

    override fun onDestroy() {
        closeBtSocket()
        try {
            scannerAudioTrack?.release()
            scannerAudioTrack = null
        } catch (_: Exception) {}
        try {
            toneGenerator?.release()
            toneGenerator = null
        } catch (_: Exception) {}
        super.onDestroy()
    }

    // ==================== BLUETOOTH SPP PRINTER HELPERS ====================

    private fun getBtAdapter(): BluetoothAdapter? {
        return try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
                val mgr = getSystemService(Context.BLUETOOTH_SERVICE) as? BluetoothManager
                mgr?.adapter
            } else {
                @Suppress("DEPRECATION")
                BluetoothAdapter.getDefaultAdapter()
            }
        } catch (_: Exception) {
            null
        }
    }

    private fun hasBtPermissions(): Boolean {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            val connectOk = checkSelfPermission(Manifest.permission.BLUETOOTH_CONNECT) == PackageManager.PERMISSION_GRANTED
            val scanOk = checkSelfPermission(Manifest.permission.BLUETOOTH_SCAN) == PackageManager.PERMISSION_GRANTED
            return connectOk && scanOk
        }
        return true
    }

    private fun closeBtSocket() {
        synchronized(btLock) {
            try {
                btOutputStream?.flush()
            } catch (_: Exception) {}
            try {
                btOutputStream?.close()
            } catch (_: Exception) {}
            try {
                btSocket?.close()
            } catch (_: Exception) {}
            btOutputStream = null
            btSocket = null
            btConnectedAddress = null
        }
    }

    private fun connectBtPrinter(address: String) {
        synchronized(btLock) {
            if (btConnectedAddress == address && btSocket?.isConnected == true && btOutputStream != null) {
                return
            }
            closeBtSocket()

            val adapter = getBtAdapter() ?: throw IllegalStateException("Bluetooth hardware nahi mila.")
            if (!adapter.isEnabled) {
                throw IllegalStateException("Phone ka Bluetooth band hai. Kripya Bluetooth ON karein.")
            }

            try {
                @Suppress("MissingPermission")
                if (adapter.isDiscovering) {
                    adapter.cancelDiscovery()
                }
            } catch (_: Exception) {}

            val device: BluetoothDevice = adapter.getRemoteDevice(address)
            var socket: BluetoothSocket? = null

            try {
                @Suppress("MissingPermission")
                socket = device.createRfcommSocketToServiceRecord(SPP_UUID)
                @Suppress("MissingPermission")
                socket.connect()
            } catch (primaryEx: Exception) {
                try {
                    socket?.close()
                } catch (_: Exception) {}
                // Fallback for printers that reject standard UUID SDP handshake
                try {
                    val m = device.javaClass.getMethod("createRfcommSocket", Int::class.javaPrimitiveType)
                    socket = m.invoke(device, 1) as BluetoothSocket
                    @Suppress("MissingPermission")
                    socket.connect()
                } catch (fallbackEx: Exception) {
                    try {
                        socket?.close()
                    } catch (_: Exception) {}
                    throw IllegalStateException(
                        "Printer connect nahi hua. Check karein ki printer ON aur paired hai (${fallbackEx.message ?: primaryEx.message})"
                    )
                }
            }

            btSocket = socket
            btOutputStream = socket?.outputStream
            btConnectedAddress = address
        }
    }

    private fun writeBtBytes(address: String, bytes: ByteArray) {
        synchronized(btLock) {
            try {
                connectBtPrinter(address)
                sendChunkedBytes(bytes)
            } catch (_: Exception) {
                // Retry once after resetting stale socket (handles printer standby/sleep)
                closeBtSocket()
                connectBtPrinter(address)
                sendChunkedBytes(bytes)
            }
        }
    }

    private fun sendChunkedBytes(bytes: ByteArray) {
        val stream = btOutputStream ?: throw IllegalStateException("Printer stream open nahi hai.")
        val chunkSize = 512
        var offset = 0
        while (offset < bytes.size) {
            val count = minOf(chunkSize, bytes.size - offset)
            stream.write(bytes, offset, count)
            offset += count
            if (offset < bytes.size) {
                Thread.sleep(15)
            }
        }
        stream.flush()
        Thread.sleep(80)
    }

    private fun launchCamera() {
        try {
            val photoFile = File.createTempFile("bill_${System.currentTimeMillis()}", ".jpg", cacheDir)
            currentPhotoPath = photoFile.absolutePath

            val photoURI: Uri = FileProvider.getUriForFile(
                this,
                "${packageName}.fileprovider",
                photoFile
            )

            val takePictureIntent = Intent(MediaStore.ACTION_IMAGE_CAPTURE)
            takePictureIntent.putExtra(MediaStore.EXTRA_OUTPUT, photoURI)
            takePictureIntent.addFlags(Intent.FLAG_GRANT_WRITE_URI_PERMISSION)
            takePictureIntent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)

            startActivityForResult(takePictureIntent, REQUEST_IMAGE_CAPTURE)
        } catch (e: Exception) {
            pendingResult?.error("CAMERA_ERROR", e.localizedMessage, null)
            pendingResult = null
            currentPhotoPath = null
        }
    }

    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<out String>, grantResults: IntArray) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        if (requestCode == REQUEST_CAMERA_PERMISSION) {
            if (grantResults.isNotEmpty() && grantResults[0] == PackageManager.PERMISSION_GRANTED) {
                launchCamera()
            } else {
                pendingResult?.error("PERMISSION_DENIED", "Camera permission was not granted by user", null)
                pendingResult = null
            }
        } else if (requestCode == REQUEST_BLUETOOTH_PERMISSION) {
            val pending = pendingBtPermissionResult
            pendingBtPermissionResult = null
            val allGranted = grantResults.isNotEmpty() && grantResults.all { it == PackageManager.PERMISSION_GRANTED }
            pending?.success(allGranted || hasBtPermissions())
        }
    }

    private fun drivePrefs() = getSharedPreferences("kirana_drive", Context.MODE_PRIVATE)

    private fun savedTreeUri(): Uri? {
        val raw = drivePrefs().getString("tree_uri", null) ?: return null
        val uri = try {
            Uri.parse(raw)
        } catch (_: Exception) {
            return null
        }
        val stillGranted = contentResolver.persistedUriPermissions.any {
            it.uri.toString() == uri.toString() && it.isReadPermission && it.isWritePermission
        }
        return if (stillGranted) uri else null
    }

    private fun savedFolderLabel(): String? {
        val uri = savedTreeUri() ?: return null
        return try {
            val docId = DocumentsContract.getTreeDocumentId(uri)
            val docUri = DocumentsContract.buildDocumentUriUsingTree(uri, docId)
            contentResolver.query(
                docUri,
                arrayOf(DocumentsContract.Document.COLUMN_DISPLAY_NAME),
                null,
                null,
                null
            )?.use { cursor ->
                if (cursor.moveToFirst()) cursor.getString(0) else drivePrefs().getString("folder_label", "Google Drive")
            } ?: drivePrefs().getString("folder_label", "Google Drive")
        } catch (_: Exception) {
            drivePrefs().getString("folder_label", "Google Drive")
        }
    }

    private fun writeNamedFile(tree: Uri, fileName: String, bytes: ByteArray) {
        val parentId = DocumentsContract.getTreeDocumentId(tree)
        val parentUri = DocumentsContract.buildDocumentUriUsingTree(tree, parentId)
        val children = DocumentsContract.buildChildDocumentsUriUsingTree(tree, parentId)
        var existing: Uri? = null
        contentResolver.query(
            children,
            arrayOf(
                DocumentsContract.Document.COLUMN_DOCUMENT_ID,
                DocumentsContract.Document.COLUMN_DISPLAY_NAME
            ),
            null,
            null,
            null
        )?.use { cursor ->
            val idIdx = cursor.getColumnIndex(DocumentsContract.Document.COLUMN_DOCUMENT_ID)
            val nameIdx = cursor.getColumnIndex(DocumentsContract.Document.COLUMN_DISPLAY_NAME)
            while (cursor.moveToNext()) {
                val name = if (nameIdx >= 0) cursor.getString(nameIdx) else null
                if (name == fileName && idIdx >= 0) {
                    existing = DocumentsContract.buildDocumentUriUsingTree(tree, cursor.getString(idIdx))
                    break
                }
            }
        }

        val target = if (existing != null) {
            existing
        } else {
            DocumentsContract.createDocument(contentResolver, parentUri, "application/json", fileName)
                ?: throw IllegalStateException("Drive folder me file nahi ban payi. Folder dubara choose karo.")
        }

        val stream = try {
            contentResolver.openOutputStream(target!!, "wt")
        } catch (_: Exception) {
            if (existing != null) {
                try {
                    DocumentsContract.deleteDocument(contentResolver, existing!!)
                } catch (_: Exception) {}
            }
            val created = DocumentsContract.createDocument(contentResolver, parentUri, "application/json", fileName)
                ?: throw IllegalStateException("Drive folder me file nahi ban payi.")
            contentResolver.openOutputStream(created)
        } ?: throw IllegalStateException("Drive file open nahi ho payi. Folder dubara choose karo.")

        stream.use { it.write(bytes) }
    }

    private fun readNamedFile(tree: Uri, fileName: String, dest: File): Boolean {
        val parentId = DocumentsContract.getTreeDocumentId(tree)
        val children = DocumentsContract.buildChildDocumentsUriUsingTree(tree, parentId)
        var fileUri: Uri? = null
        contentResolver.query(
            children,
            arrayOf(
                DocumentsContract.Document.COLUMN_DOCUMENT_ID,
                DocumentsContract.Document.COLUMN_DISPLAY_NAME
            ),
            null,
            null,
            null
        )?.use { cursor ->
            val idIdx = cursor.getColumnIndex(DocumentsContract.Document.COLUMN_DOCUMENT_ID)
            val nameIdx = cursor.getColumnIndex(DocumentsContract.Document.COLUMN_DISPLAY_NAME)
            while (cursor.moveToNext()) {
                val name = if (nameIdx >= 0) cursor.getString(nameIdx) else null
                if (name == fileName && idIdx >= 0) {
                    fileUri = DocumentsContract.buildDocumentUriUsingTree(tree, cursor.getString(idIdx))
                    break
                }
            }
        }
        val uri = fileUri ?: return false
        contentResolver.openInputStream(uri)?.use { input ->
            FileOutputStream(dest).use { output -> input.copyTo(output) }
        } ?: return false
        return dest.exists() && dest.length() > 0
    }

    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode == REQUEST_ENABLE_BT) {
            val pending = pendingBtEnableResult
            pendingBtEnableResult = null
            pending?.success(resultCode == Activity.RESULT_OK || (getBtAdapter()?.isEnabled == true))
            return
        }
        if (requestCode == REQUEST_DRIVE_FOLDER) {
            val pending = pendingDriveResult
            pendingDriveResult = null
            if (resultCode == Activity.RESULT_OK && data?.data != null) {
                try {
                    val uri = data.data!!
                    val takeFlags = data.flags and (
                        Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_GRANT_WRITE_URI_PERMISSION
                        )
                    contentResolver.takePersistableUriPermission(uri, takeFlags)
                    drivePrefs().edit().putString("tree_uri", uri.toString()).apply()
                    val label = savedFolderLabel() ?: "Google Drive"
                    drivePrefs().edit().putString("folder_label", label).apply()
                    pending?.success(label)
                } catch (e: Exception) {
                    pending?.error("DRIVE_PICK", e.message, null)
                }
            } else {
                pending?.success(null)
            }
            return
        }
        if (requestCode == REQUEST_IMAGE_CAPTURE) {
            if (resultCode == Activity.RESULT_OK) {
                if (currentPhotoPath != null && File(currentPhotoPath!!).exists() && File(currentPhotoPath!!).length() > 0) {
                    pendingResult?.success(currentPhotoPath)
                } else {
                    pendingResult?.error("EMPTY_FILE", "Captured photo is empty", null)
                }
            } else {
                pendingResult?.success(null) // Cancelled
            }
            pendingResult = null
            currentPhotoPath = null
        }
    }
}
