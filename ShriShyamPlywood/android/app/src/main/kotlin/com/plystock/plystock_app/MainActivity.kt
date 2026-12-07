package com.plystock.plystock_app

import android.app.Activity
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.provider.DocumentsContract
import android.provider.Settings
import androidx.core.content.FileProvider
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel
import java.io.File
import java.io.FileOutputStream

class MainActivity : FlutterActivity() {
    private val updaterChannel = "com.plystock.plystock_app/updater"
    private val driveChannel = "com.plystock.plystock_app/drive"
    private val requestDriveFolder = 2001

    private var pendingDriveResult: MethodChannel.Result? = null

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)

        // In-App APK Self-Updater Channel (same package & signing key -> preserves 100% SQLite DB)
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, updaterChannel)
            .setMethodCallHandler { call, result ->
                when (call.method) {
                    "getAppVersionInfo" -> {
                        try {
                            val pInfo = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                                packageManager.getPackageInfo(
                                    packageName,
                                    PackageManager.PackageInfoFlags.of(0)
                                )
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
                                    "versionName" to (pInfo.versionName ?: "1.3.0"),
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
                        val apkFile = File(filePath)
                        if (!apkFile.exists() || apkFile.length() == 0L) {
                            result.error("APK_NOT_FOUND", "Downloaded APK file not found.", null)
                            return@setMethodCallHandler
                        }
                        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O &&
                            !packageManager.canRequestPackageInstalls()
                        ) {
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
                            result.error(
                                "INSTALL_ERROR",
                                e.message ?: "Could not launch APK installer.",
                                null
                            )
                        }
                    }

                    else -> result.notImplemented()
                }
            }

        // Google Drive Backup Channel (direct Drive app upload + SAF folder save/restore)
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, driveChannel)
            .setMethodCallHandler { call, result ->
                when (call.method) {
                    "launchGoogleDriveApp" -> {
                        try {
                            val filePath = call.argument<String>("filePath") ?: ""
                            val title = call.argument<String>("title") ?: "ShriShyam_Backup.json"
                            val gmail = call.argument<String>("gmail")?.trim() ?: ""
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
                            try {
                                grantUriPermission(
                                    "com.google.android.apps.docs",
                                    contentUri,
                                    Intent.FLAG_GRANT_READ_URI_PERMISSION
                                )
                            } catch (_: Exception) {}

                            val noteText = if (gmail.isNotEmpty()) {
                                "Shri Shyam Plywoods Backup (Account: $gmail)"
                            } else {
                                "Shri Shyam Plywoods Full Database Backup"
                            }

                            val intent = Intent(Intent.ACTION_SEND).apply {
                                type = "application/json"
                                setPackage("com.google.android.apps.docs")
                                putExtra(Intent.EXTRA_STREAM, contentUri)
                                putExtra(Intent.EXTRA_SUBJECT, title)
                                putExtra(Intent.EXTRA_TEXT, noteText)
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

                    "openDriveApp" -> {
                        try {
                            val launch = packageManager.getLaunchIntentForPackage("com.google.android.apps.docs")
                            if (launch != null) {
                                launch.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                                startActivity(launch)
                                result.success(true)
                            } else {
                                result.error("NOT_INSTALLED", "Google Drive app is not installed", null)
                            }
                        } catch (e: Exception) {
                            result.error("DRIVE_OPEN_ERROR", e.message, null)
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
                            val intent = Intent(Intent.ACTION_OPEN_DOCUMENT_TREE).apply {
                                addFlags(
                                    Intent.FLAG_GRANT_READ_URI_PERMISSION or
                                        Intent.FLAG_GRANT_WRITE_URI_PERMISSION or
                                        Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION or
                                        Intent.FLAG_GRANT_PREFIX_URI_PERMISSION
                                )
                            }
                            startActivityForResult(intent, requestDriveFolder)
                        } catch (e: Exception) {
                            pendingDriveResult = null
                            result.error("DRIVE_PICK", e.message, null)
                        }
                    }

                    "saveFile" -> {
                        try {
                            val path = call.argument<String>("path") ?: ""
                            val fileName = call.argument<String>("fileName") ?: "shri_shyam_backup.json"
                            val tree = savedTreeUri()
                                ?: throw IllegalStateException("No Drive/Backup folder selected")
                            val bytes = File(path).readBytes()
                            writeNamedFile(tree, fileName, bytes)
                            result.success(savedFolderLabel() ?: "Google Drive")
                        } catch (e: Exception) {
                            result.error("DRIVE_SAVE", e.message, null)
                        }
                    }

                    "readFile" -> {
                        try {
                            val fileName = call.argument<String>("fileName") ?: "shri_shyam_backup.json"
                            val destPath = call.argument<String>("destPath") ?: ""
                            val tree = savedTreeUri()
                                ?: throw IllegalStateException("No Drive/Backup folder selected")
                            val found = readNamedFile(tree, fileName, File(destPath))
                            result.success(found)
                        } catch (e: Exception) {
                            result.error("DRIVE_READ", e.message, null)
                        }
                    }

                    else -> result.notImplemented()
                }
            }
    }

    private fun drivePrefs() = getSharedPreferences("shri_shyam_drive", Context.MODE_PRIVATE)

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
                if (cursor.moveToFirst()) cursor.getString(0)
                else drivePrefs().getString("folder_label", "Google Drive")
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

        val target = existing ?: DocumentsContract.createDocument(
            contentResolver,
            parentUri,
            "application/json",
            fileName
        ) ?: throw IllegalStateException("Could not create file in selected Drive folder.")

        val stream = try {
            contentResolver.openOutputStream(target, "wt")
        } catch (_: Exception) {
            if (existing != null) {
                try {
                    DocumentsContract.deleteDocument(contentResolver, existing!!)
                } catch (_: Exception) {}
            }
            val created = DocumentsContract.createDocument(
                contentResolver,
                parentUri,
                "application/json",
                fileName
            ) ?: throw IllegalStateException("Could not create file in selected Drive folder.")
            contentResolver.openOutputStream(created)
        } ?: throw IllegalStateException("Could not open Drive file stream.")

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
        if (requestCode == requestDriveFolder) {
            val pending = pendingDriveResult
            pendingDriveResult = null
            if (resultCode == Activity.RESULT_OK && data?.data != null) {
                try {
                    val uri = data.data!!
                    val takeFlags = data.flags and (
                        Intent.FLAG_GRANT_READ_URI_PERMISSION or
                            Intent.FLAG_GRANT_WRITE_URI_PERMISSION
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
        }
    }
}
