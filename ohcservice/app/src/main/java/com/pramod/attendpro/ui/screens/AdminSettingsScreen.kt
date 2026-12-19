package com.pramod.attendpro.ui.screens

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Business
import androidx.compose.material.icons.rounded.CloudSync
import androidx.compose.material.icons.rounded.DeleteSweep
import androidx.compose.material.icons.rounded.Fingerprint
import androidx.compose.material.icons.rounded.HelpOutline
import androidx.compose.material.icons.rounded.Logout
import androidx.compose.material.icons.rounded.MyLocation
import androidx.compose.material.icons.rounded.PhonelinkLock
import androidx.compose.material.icons.rounded.RestartAlt
import androidx.compose.material.icons.rounded.Save
import androidx.compose.material.icons.rounded.Security
import androidx.compose.material.icons.rounded.Storage
import androidx.compose.material.icons.rounded.VerifiedUser
import androidx.compose.material.icons.rounded.VpnKey
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Slider
import androidx.compose.material3.SliderDefaults
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.pramod.attendpro.data.model.FirebaseConfig
import com.pramod.attendpro.data.model.OfficeConfig
import com.pramod.attendpro.data.model.SyncLog
import com.pramod.attendpro.data.model.User
import com.pramod.attendpro.data.model.UserRole
import com.pramod.attendpro.license.TrialStatus
import com.pramod.attendpro.location.GpsReading
import com.pramod.attendpro.ui.components.AvatarBadge
import com.pramod.attendpro.ui.components.CleanCard
import com.pramod.attendpro.ui.components.SmallTag
import com.pramod.attendpro.ui.theme.BrandColors
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import kotlin.math.roundToInt

@Composable
fun AdminSettingsScreen(
    currentUser: User,
    officeConfig: OfficeConfig,
    firebaseConfig: FirebaseConfig,
    trialStatus: TrialStatus,
    syncLogs: List<SyncLog>,
    totalUsersCount: Int,
    totalAttendanceCount: Int,
    pendingSyncCount: Int,
    isSyncing: Boolean,
    isFetchingGps: Boolean,
    latestGps: GpsReading?,
    onCaptureCurrentOfficeGps: () -> Unit,
    onSaveOfficeConfig: (OfficeConfig) -> Unit,
    onSaveFirebaseAndSync: (FirebaseConfig, Boolean) -> Unit,
    onCleanOldCloudLogs: () -> Unit,
    onActivateLicenseKey: (String) -> Unit,
    onClearAllDummyData: () -> Unit,
    onClearAttendanceLogsOnly: () -> Unit,
    onResetDemoData: () -> Unit,
    onLogout: () -> Unit
) {
    val isAdmin = currentUser.role == UserRole.ADMIN

    var companyName by remember(officeConfig) { mutableStateOf(officeConfig.companyName) }
    var officeName by remember(officeConfig) { mutableStateOf(officeConfig.officeName) }
    var officeAddress by remember(officeConfig) { mutableStateOf(officeConfig.officeAddress) }
    var latText by remember(officeConfig) { mutableStateOf(String.format(Locale.US, "%.6f", officeConfig.latitude)) }
    var lngText by remember(officeConfig) { mutableStateOf(String.format(Locale.US, "%.6f", officeConfig.longitude)) }
    var radiusSlider by remember(officeConfig) { mutableFloatStateOf(officeConfig.radiusMeters.toFloat().coerceIn(30f, 500f)) }
    var shiftStart by remember(officeConfig) { mutableStateOf(officeConfig.shiftStartTime) }
    var shiftEnd by remember(officeConfig) { mutableStateOf(officeConfig.shiftEndTime) }
    var graceMins by remember(officeConfig) { mutableStateOf(officeConfig.lateGraceMinutes.toString()) }
    var blockMock by remember(officeConfig) { mutableStateOf(officeConfig.blockMockLocation) }
    var requireWfhReason by remember(officeConfig) { mutableStateOf(officeConfig.requireWfhReason) }
    var requireFingerprint by remember(officeConfig) { mutableStateOf(officeConfig.requireFingerprint) }
    var enforceDeviceLock by remember(officeConfig) { mutableStateOf(officeConfig.enforceDeviceLock) }

    // Firebase Sync Form State
    var fbEnabled by remember(firebaseConfig) { mutableStateOf(firebaseConfig.isEnabled) }
    var fbProjectId by remember(firebaseConfig) { mutableStateOf(firebaseConfig.projectId) }
    var fbApiKey by remember(firebaseConfig) { mutableStateOf(firebaseConfig.apiKey) }
    var fbAppId by remember(firebaseConfig) { mutableStateOf(firebaseConfig.appId) }
    var fbAutoSync by remember(firebaseConfig) { mutableStateOf(firebaseConfig.autoSync) }

    var showFirebaseHelp by remember { mutableStateOf(false) }
    var showActivateDialog by remember { mutableStateOf(false) }
    var licenseInput by remember { mutableStateOf("") }
    var showClearAllConfirm by remember { mutableStateOf(false) }
    var showClearLogsConfirm by remember { mutableStateOf(false) }
    var showResetConfirm by remember { mutableStateOf(false) }

    val timeFmt = remember { SimpleDateFormat("dd MMM, hh:mm a", Locale.US) }

    LazyColumn(
        modifier = Modifier
            .fillMaxSize()
            .background(BrandColors.Background),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp)
    ) {
        // 1. Account / Profile Header
        item {
            CleanCard(modifier = Modifier.fillMaxWidth()) {
                Row(
                    modifier = Modifier.padding(16.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween
                ) {
                    Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.weight(1f)) {
                        AvatarBadge(initials = currentUser.initials, seed = currentUser.id, size = 48.dp)
                        Spacer(modifier = Modifier.width(12.dp))
                        Column {
                            Text(text = currentUser.fullName, fontWeight = FontWeight.Bold, fontSize = 16.sp, color = BrandColors.TextPrimary)
                            Text(text = "${currentUser.role.label} • ${currentUser.department}", fontSize = 12.sp, color = BrandColors.Primary, fontWeight = FontWeight.SemiBold)
                            Text(text = "${currentUser.employeeCode} • ${currentUser.email}", fontSize = 12.sp, color = BrandColors.TextMuted)
                        }
                    }
                    OutlinedButton(
                        onClick = onLogout,
                        shape = RoundedCornerShape(10.dp),
                        border = BorderStroke(1.dp, BrandColors.DangerRed),
                        contentPadding = PaddingValues(horizontal = 10.dp, vertical = 6.dp)
                    ) {
                        Icon(Icons.Rounded.Logout, contentDescription = "Logout", tint = BrandColors.DangerRed, modifier = Modifier.size(16.dp))
                        Spacer(modifier = Modifier.width(4.dp))
                        Text("Sign Out", color = BrandColors.DangerRed, fontSize = 12.sp, fontWeight = FontWeight.Bold)
                    }
                }
            }
        }

        // 1B. 30-Day Demo License Status Card
        item {
            CleanCard(
                modifier = Modifier.fillMaxWidth(),
                borderColor = if (trialStatus.isLicensedFullVersion) BrandColors.OfficeGreenBorder else BrandColors.PrimaryBorder
            ) {
                Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Icon(
                                imageVector = if (trialStatus.isLicensedFullVersion) Icons.Rounded.VerifiedUser else Icons.Rounded.VpnKey,
                                contentDescription = null,
                                tint = if (trialStatus.isLicensedFullVersion) BrandColors.OfficeGreen else BrandColors.Primary,
                                modifier = Modifier.size(20.dp)
                            )
                            Spacer(modifier = Modifier.width(8.dp))
                            Text("App License & Demo Status", fontWeight = FontWeight.Bold, fontSize = 15.sp, color = BrandColors.TextPrimary)
                        }
                        SmallTag(
                            text = if (trialStatus.isLicensedFullVersion) "Full License" else "${trialStatus.daysRemaining}d Left",
                            fg = if (trialStatus.isLicensedFullVersion) BrandColors.OfficeGreen else BrandColors.Primary,
                            bg = if (trialStatus.isLicensedFullVersion) BrandColors.OfficeGreenBg else BrandColors.PrimaryLight
                        )
                    }
                    if (trialStatus.isLicensedFullVersion) {
                        Text("Full Licensed Version is permanently active on this device.", fontSize = 12.sp, color = BrandColors.OfficeGreen, fontWeight = FontWeight.Medium)
                    } else {
                        DetailInfoLine("Edition", "30-Day Demo Trial (Auto-locks after 30 days)")
                        DetailInfoLine("Started On", trialStatus.trialStartDateFormatted)
                        DetailInfoLine("Auto-Lock Date", trialStatus.trialExpiryDateFormatted)
                        DetailInfoLine("Device Ref ID", trialStatus.deviceRefCode)
                        if (isAdmin) {
                            Spacer(modifier = Modifier.height(4.dp))
                            OutlinedButton(
                                onClick = {
                                    licenseInput = ""
                                    showActivateDialog = true
                                },
                                modifier = Modifier.fillMaxWidth(),
                                shape = RoundedCornerShape(10.dp),
                                border = BorderStroke(1.dp, BrandColors.Primary)
                            ) {
                                Icon(Icons.Rounded.VpnKey, contentDescription = null, tint = BrandColors.Primary, modifier = Modifier.size(16.dp))
                                Spacer(modifier = Modifier.width(6.dp))
                                Text("Enter Full License Activation Key", color = BrandColors.Primary, fontWeight = FontWeight.Bold, fontSize = 13.sp)
                            }
                        }
                    }
                }
            }
        }

        // 2. Office Location & Geofence Settings (Editable for Admin, Read-Only for Employee/Manager)
        item {
            CleanCard(modifier = Modifier.fillMaxWidth()) {
                Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Icon(Icons.Rounded.Business, contentDescription = null, tint = BrandColors.Primary, modifier = Modifier.size(20.dp))
                        Spacer(modifier = Modifier.width(8.dp))
                        Text(
                            text = if (isAdmin) "Office Geofence & Shift Policy" else "Company Office Location Info",
                            fontWeight = FontWeight.Bold,
                            fontSize = 16.sp,
                            color = BrandColors.TextPrimary
                        )
                    }

                    if (!isAdmin) {
                        DetailInfoLine("Company", officeConfig.companyName)
                        DetailInfoLine("Office", officeConfig.officeName)
                        DetailInfoLine("Address", officeConfig.officeAddress)
                        DetailInfoLine("GPS Coordinates", "${String.format(Locale.US, "%.5f", officeConfig.latitude)}, ${String.format(Locale.US, "%.5f", officeConfig.longitude)}")
                        DetailInfoLine("Allowed Radius", "${officeConfig.radiusMeters.roundToInt()} meters")
                        DetailInfoLine("Standard Shift", "${officeConfig.shiftStartTime} - ${officeConfig.shiftEndTime} (+${officeConfig.lateGraceMinutes}m grace)")
                        DetailInfoLine("Anti-Fake GPS", if (officeConfig.blockMockLocation) "Active (Protected)" else "Off")
                    } else {
                        OutlinedTextField(value = companyName, onValueChange = { companyName = it }, label = { Text("Company Name") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                        OutlinedTextField(value = officeName, onValueChange = { officeName = it }, label = { Text("Office Branch Name") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                        OutlinedTextField(value = officeAddress, onValueChange = { officeAddress = it }, label = { Text("Office Address") }, singleLine = true, modifier = Modifier.fillMaxWidth())

                        // One-tap Capture Live Office GPS Button
                        OutlinedButton(
                            onClick = {
                                onCaptureCurrentOfficeGps()
                                latestGps?.let {
                                    latText = String.format(Locale.US, "%.6f", it.latitude)
                                    lngText = String.format(Locale.US, "%.6f", it.longitude)
                                }
                            },
                            enabled = !isFetchingGps,
                            modifier = Modifier.fillMaxWidth(),
                            shape = RoundedCornerShape(10.dp),
                            border = BorderStroke(1.2.dp, BrandColors.OfficeGreen)
                        ) {
                            if (isFetchingGps) {
                                CircularProgressIndicator(modifier = Modifier.size(16.dp), strokeWidth = 2.dp)
                            } else {
                                Icon(Icons.Rounded.MyLocation, contentDescription = null, tint = BrandColors.OfficeGreen, modifier = Modifier.size(18.dp))
                            }
                            Spacer(modifier = Modifier.width(8.dp))
                            Text(
                                text = "Set My Current Phone GPS as Office Location",
                                color = BrandColors.OfficeGreen,
                                fontWeight = FontWeight.Bold,
                                fontSize = 13.sp
                            )
                        }

                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            OutlinedTextField(value = latText, onValueChange = { latText = it }, label = { Text("Office Latitude") }, singleLine = true, modifier = Modifier.weight(1f))
                            OutlinedTextField(value = lngText, onValueChange = { lngText = it }, label = { Text("Office Longitude") }, singleLine = true, modifier = Modifier.weight(1f))
                        }

                        // Geofence Radius Slider
                        Column {
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                horizontalArrangement = Arrangement.SpaceBetween
                            ) {
                                Text("Allowed Check-In Radius", fontSize = 13.sp, fontWeight = FontWeight.SemiBold, color = BrandColors.TextPrimary)
                                SmallTag("${radiusSlider.roundToInt()} meters", BrandColors.Primary, BrandColors.PrimaryLight)
                            }
                            Slider(
                                value = radiusSlider,
                                onValueChange = { radiusSlider = it },
                                valueRange = 30f..500f,
                                colors = SliderDefaults.colors(
                                    thumbColor = BrandColors.Primary,
                                    activeTrackColor = BrandColors.Primary
                                )
                            )
                        }

                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            OutlinedTextField(value = shiftStart, onValueChange = { shiftStart = it }, label = { Text("Shift Start") }, singleLine = true, modifier = Modifier.weight(1f))
                            OutlinedTextField(value = shiftEnd, onValueChange = { shiftEnd = it }, label = { Text("Shift End") }, singleLine = true, modifier = Modifier.weight(1f))
                            OutlinedTextField(value = graceMins, onValueChange = { graceMins = it }, label = { Text("Grace (m)") }, singleLine = true, modifier = Modifier.weight(0.8f))
                        }

                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.weight(1f)) {
                                Icon(Icons.Rounded.Security, contentDescription = null, tint = BrandColors.OfficeGreen, modifier = Modifier.size(18.dp))
                                Spacer(modifier = Modifier.width(8.dp))
                                Column {
                                    Text("Block Fake / Mock GPS", fontWeight = FontWeight.SemiBold, fontSize = 13.sp)
                                    Text("Prevent GPS spoofing apps", fontSize = 11.sp, color = BrandColors.TextMuted)
                                }
                            }
                            Switch(checked = blockMock, onCheckedChange = { blockMock = it })
                        }

                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.weight(1f)) {
                                Icon(Icons.Rounded.Fingerprint, contentDescription = null, tint = BrandColors.Primary, modifier = Modifier.size(19.dp))
                                Spacer(modifier = Modifier.width(8.dp))
                                Column {
                                    Text("Require Fingerprint Scan", fontWeight = FontWeight.SemiBold, fontSize = 13.sp)
                                    Text("Verify employee fingerprint on Check-In & Out", fontSize = 11.sp, color = BrandColors.TextMuted)
                                }
                            }
                            Switch(checked = requireFingerprint, onCheckedChange = { requireFingerprint = it })
                        }

                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.weight(1f)) {
                                Icon(Icons.Rounded.PhonelinkLock, contentDescription = null, tint = BrandColors.Secondary, modifier = Modifier.size(19.dp))
                                Spacer(modifier = Modifier.width(8.dp))
                                Column {
                                    Text("1-Employee-1-Phone Device Lock", fontWeight = FontWeight.SemiBold, fontSize = 13.sp)
                                    Text("Bind each employee account to their own phone", fontSize = 11.sp, color = BrandColors.TextMuted)
                                }
                            }
                            Switch(checked = enforceDeviceLock, onCheckedChange = { enforceDeviceLock = it })
                        }

                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Column(modifier = Modifier.weight(1f)) {
                                Text("Require Reason for WFH", fontWeight = FontWeight.SemiBold, fontSize = 13.sp)
                                Text("Mandatory note for manager approval", fontSize = 11.sp, color = BrandColors.TextMuted)
                            }
                            Switch(checked = requireWfhReason, onCheckedChange = { requireWfhReason = it })
                        }

                        Button(
                            onClick = {
                                onSaveOfficeConfig(
                                    officeConfig.copy(
                                        companyName = companyName.trim().ifBlank { "OHC Services" },
                                        officeName = officeName.trim().ifBlank { "Head Office" },
                                        officeAddress = officeAddress.trim(),
                                        latitude = latText.toDoubleOrNull() ?: officeConfig.latitude,
                                        longitude = lngText.toDoubleOrNull() ?: officeConfig.longitude,
                                        radiusMeters = radiusSlider.roundToInt().toDouble(),
                                        shiftStartTime = shiftStart.trim().ifBlank { "09:30" },
                                        shiftEndTime = shiftEnd.trim().ifBlank { "18:30" },
                                        lateGraceMinutes = graceMins.toIntOrNull() ?: 15,
                                        blockMockLocation = blockMock,
                                        requireWfhReason = requireWfhReason,
                                        requireFingerprint = requireFingerprint,
                                        enforceDeviceLock = enforceDeviceLock
                                    )
                                )
                            },
                            modifier = Modifier.fillMaxWidth().height(46.dp),
                            shape = RoundedCornerShape(10.dp),
                            colors = ButtonDefaults.buttonColors(containerColor = BrandColors.Primary)
                        ) {
                            Icon(Icons.Rounded.Save, contentDescription = null, modifier = Modifier.size(18.dp))
                            Spacer(modifier = Modifier.width(8.dp))
                            Text("Save Office & Policy Settings", fontWeight = FontWeight.Bold)
                        }
                    }
                }
            }
        }

        // 3. Local SQLite Database Status & Firebase Cloud Sync Center
        item {
            CleanCard(modifier = Modifier.fillMaxWidth()) {
                Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Icon(Icons.Rounded.Storage, contentDescription = null, tint = BrandColors.Secondary, modifier = Modifier.size(20.dp))
                            Spacer(modifier = Modifier.width(8.dp))
                            Text("SQLite DB & Firebase Sync", fontWeight = FontWeight.Bold, fontSize = 16.sp, color = BrandColors.TextPrimary)
                        }
                        TextButton(onClick = { showFirebaseHelp = true }) {
                            Icon(Icons.Rounded.HelpOutline, contentDescription = "Guide", modifier = Modifier.size(16.dp))
                            Spacer(modifier = Modifier.width(4.dp))
                            Text("Setup Guide", fontSize = 12.sp)
                        }
                    }

                    // Local SQLite Metrics Strip
                    Surface(
                        color = BrandColors.SurfaceVariant.copy(alpha = 0.7f),
                        shape = RoundedCornerShape(10.dp),
                        modifier = Modifier.fillMaxWidth()
                    ) {
                        Row(
                            modifier = Modifier.padding(12.dp),
                            horizontalArrangement = Arrangement.SpaceBetween
                        ) {
                            Column(horizontalAlignment = Alignment.CenterHorizontally) {
                                Text("$totalUsersCount", fontWeight = FontWeight.Bold, fontSize = 16.sp, color = BrandColors.Primary)
                                Text("Staff in SQLite", fontSize = 11.sp, color = BrandColors.TextMuted)
                            }
                            Column(horizontalAlignment = Alignment.CenterHorizontally) {
                                Text("$totalAttendanceCount", fontWeight = FontWeight.Bold, fontSize = 16.sp, color = BrandColors.OfficeGreen)
                                Text("Logs in SQLite", fontSize = 11.sp, color = BrandColors.TextMuted)
                            }
                            Column(horizontalAlignment = Alignment.CenterHorizontally) {
                                Text("$pendingSyncCount", fontWeight = FontWeight.Bold, fontSize = 16.sp, color = BrandColors.PendingAmber)
                                Text("Pending Sync", fontSize = 11.sp, color = BrandColors.TextMuted)
                            }
                        }
                    }

                    Text(
                        text = "Status: ${firebaseConfig.lastSyncSummary}",
                        fontSize = 12.sp,
                        fontWeight = FontWeight.Medium,
                        color = BrandColors.TextSecondary
                    )
                    if (firebaseConfig.lastSyncedAt > 0L) {
                        Text(
                            text = "Last Cloud Sync: ${timeFmt.format(Date(firebaseConfig.lastSyncedAt))}",
                            fontSize = 11.sp,
                            color = BrandColors.TextMuted
                        )
                    }

                    if (isAdmin) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Text("Enable Firebase Firestore Sync", fontWeight = FontWeight.SemiBold, fontSize = 13.sp)
                            Switch(checked = fbEnabled, onCheckedChange = { fbEnabled = it })
                        }

                        if (fbEnabled) {
                            OutlinedTextField(
                                value = fbProjectId,
                                onValueChange = { fbProjectId = it },
                                label = { Text("Firebase Project ID") },
                                placeholder = { Text("e.g., apex-attendance-app") },
                                singleLine = true,
                                modifier = Modifier.fillMaxWidth()
                            )
                            OutlinedTextField(
                                value = fbApiKey,
                                onValueChange = { fbApiKey = it },
                                label = { Text("Firebase Android/Web API Key") },
                                placeholder = { Text("AIzaSy...") },
                                singleLine = true,
                                modifier = Modifier.fillMaxWidth()
                            )
                            OutlinedTextField(
                                value = fbAppId,
                                onValueChange = { fbAppId = it },
                                label = { Text("Firebase App ID") },
                                placeholder = { Text("1:123456789:android:abcdef...") },
                                singleLine = true,
                                modifier = Modifier.fillMaxWidth()
                            )
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                horizontalArrangement = Arrangement.SpaceBetween,
                                verticalAlignment = Alignment.CenterVertically
                            ) {
                                Text("Auto-Sync on Attendance Actions", fontWeight = FontWeight.Medium, fontSize = 13.sp)
                                Switch(checked = fbAutoSync, onCheckedChange = { fbAutoSync = it })
                            }
                        }

                        Row(horizontalArrangement = Arrangement.spacedBy(10.dp), modifier = Modifier.fillMaxWidth()) {
                            OutlinedButton(
                                onClick = {
                                    onSaveFirebaseAndSync(
                                        firebaseConfig.copy(
                                            isEnabled = fbEnabled,
                                            projectId = fbProjectId.trim(),
                                            apiKey = fbApiKey.trim(),
                                            appId = fbAppId.trim(),
                                            autoSync = fbAutoSync
                                        ),
                                        false
                                    )
                                },
                                modifier = Modifier.weight(1f),
                                shape = RoundedCornerShape(10.dp)
                            ) {
                                Text("Save Config", fontWeight = FontWeight.SemiBold, fontSize = 13.sp)
                            }
                            Button(
                                onClick = {
                                    onSaveFirebaseAndSync(
                                        firebaseConfig.copy(
                                            isEnabled = fbEnabled,
                                            projectId = fbProjectId.trim(),
                                            apiKey = fbApiKey.trim(),
                                            appId = fbAppId.trim(),
                                            autoSync = fbAutoSync
                                        ),
                                        true
                                    )
                                },
                                enabled = !isSyncing,
                                modifier = Modifier.weight(1f),
                                shape = RoundedCornerShape(10.dp),
                                colors = ButtonDefaults.buttonColors(containerColor = BrandColors.Secondary)
                            ) {
                                if (isSyncing) {
                                    CircularProgressIndicator(modifier = Modifier.size(16.dp), strokeWidth = 2.dp, color = Color.White)
                                } else {
                                    Icon(Icons.Rounded.CloudSync, contentDescription = null, modifier = Modifier.size(17.dp))
                                }
                                Spacer(modifier = Modifier.width(6.dp))
                                Text("Sync Now", fontWeight = FontWeight.Bold, fontSize = 13.sp)
                            }
                        }

                        if (firebaseConfig.isEnabled && firebaseConfig.isConfigured) {
                            OutlinedButton(
                                onClick = onCleanOldCloudLogs,
                                enabled = !isSyncing,
                                modifier = Modifier.fillMaxWidth(),
                                shape = RoundedCornerShape(10.dp),
                                border = BorderStroke(1.dp, BrandColors.Secondary)
                            ) {
                                Text(
                                    text = "Clean Cloud Logs Older Than 60 Days (SQLite Stays Safe)",
                                    color = BrandColors.Secondary,
                                    fontWeight = FontWeight.SemiBold,
                                    fontSize = 11.sp
                                )
                            }
                        }
                    } else {
                        Button(
                            onClick = { onSaveFirebaseAndSync(firebaseConfig, true) },
                            enabled = !isSyncing && firebaseConfig.isEnabled && firebaseConfig.isConfigured,
                            modifier = Modifier.fillMaxWidth(),
                            shape = RoundedCornerShape(10.dp),
                            colors = ButtonDefaults.buttonColors(containerColor = BrandColors.Secondary)
                        ) {
                            Icon(Icons.Rounded.CloudSync, contentDescription = null, modifier = Modifier.size(18.dp))
                            Spacer(modifier = Modifier.width(6.dp))
                            Text(if (firebaseConfig.isConfigured) "Sync My Attendance to Cloud" else "Firebase Sync Managed by Admin")
                        }
                    }
                }
            }
        }

        // 4. Recent Sync Logs
        if (syncLogs.isNotEmpty()) {
            item {
                Text("Recent Cloud Sync History", fontWeight = FontWeight.Bold, fontSize = 14.sp, color = BrandColors.TextPrimary)
            }
            items(syncLogs.take(5), key = { it.id }) { log ->
                CleanCard(modifier = Modifier.fillMaxWidth()) {
                    Row(
                        modifier = Modifier.padding(12.dp),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Column(modifier = Modifier.weight(1f)) {
                            Text(text = log.message, fontSize = 12.sp, fontWeight = FontWeight.SemiBold, color = BrandColors.TextPrimary)
                            Text(text = timeFmt.format(Date(log.timestamp)), fontSize = 11.sp, color = BrandColors.TextMuted)
                        }
                        SmallTag(
                            text = log.status,
                            fg = if (log.status == "SUCCESS") BrandColors.OfficeGreen else BrandColors.DangerRed,
                            bg = if (log.status == "SUCCESS") BrandColors.OfficeGreenBg else BrandColors.DangerRedBg
                        )
                    }
                }
            }
        }

        // 5. Admin Database & Dummy Data Management
        if (isAdmin) {
            item {
                CleanCard(modifier = Modifier.fillMaxWidth(), borderColor = BrandColors.DangerRedBorder) {
                    Column(
                        modifier = Modifier.padding(16.dp),
                        verticalArrangement = Arrangement.spacedBy(12.dp)
                    ) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Icon(Icons.Rounded.DeleteSweep, contentDescription = null, tint = BrandColors.DangerRed, modifier = Modifier.size(20.dp))
                            Spacer(modifier = Modifier.width(8.dp))
                            Text("Database & Dummy Data Management", fontWeight = FontWeight.Bold, fontSize = 15.sp, color = BrandColors.TextPrimary)
                        }

                        // Primary option: Remove all dummy data for real company use
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.SpaceBetween
                        ) {
                            Column(modifier = Modifier.weight(1f).padding(end = 8.dp)) {
                                Text("Clear All Dummy Data", fontWeight = FontWeight.Bold, fontSize = 14.sp, color = BrandColors.TextPrimary)
                                Text("Remove all sample staff & attendance logs (keeps your Admin account & office settings)", fontSize = 12.sp, color = BrandColors.TextSecondary)
                            }
                            Button(
                                onClick = { showClearAllConfirm = true },
                                colors = ButtonDefaults.buttonColors(containerColor = BrandColors.DangerRed),
                                shape = RoundedCornerShape(10.dp),
                                contentPadding = PaddingValues(horizontal = 12.dp, vertical = 8.dp)
                            ) {
                                Text("Clear All", color = Color.White, fontWeight = FontWeight.Bold, fontSize = 12.sp)
                            }
                        }

                        HorizontalDivider(color = BrandColors.Border)

                        // Secondary option: Clear attendance logs only
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.SpaceBetween
                        ) {
                            Column(modifier = Modifier.weight(1f).padding(end = 8.dp)) {
                                Text("Clear Attendance Logs Only", fontWeight = FontWeight.SemiBold, fontSize = 13.sp, color = BrandColors.TextPrimary)
                                Text("Keep staff list, wipe all attendance history", fontSize = 12.sp, color = BrandColors.TextSecondary)
                            }
                            OutlinedButton(
                                onClick = { showClearLogsConfirm = true },
                                border = BorderStroke(1.dp, BrandColors.PendingAmber),
                                shape = RoundedCornerShape(10.dp),
                                contentPadding = PaddingValues(horizontal = 10.dp, vertical = 6.dp)
                            ) {
                                Text("Clear Logs", color = BrandColors.PendingAmber, fontWeight = FontWeight.Bold, fontSize = 12.sp)
                            }
                        }
                    }
                }
            }
        }

        item { Spacer(modifier = Modifier.height(16.dp)) }
    }

    if (showActivateDialog) {
        AlertDialog(
            onDismissRequest = { showActivateDialog = false },
            containerColor = BrandColors.Surface,
            title = { Text("Activate Full Licensed Version", fontWeight = FontWeight.Bold, fontSize = 17.sp, color = BrandColors.TextPrimary) },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    Text(
                        text = "Enter the activation key provided by your software vendor to permanently remove the 30-day demo limit.",
                        fontSize = 13.sp,
                        color = BrandColors.TextSecondary
                    )
                    OutlinedTextField(
                        value = licenseInput,
                        onValueChange = { licenseInput = it },
                        label = { Text("License Activation Key") },
                        placeholder = { Text("ATTENDPRO-XXXX-XXXX") },
                        singleLine = true,
                        modifier = Modifier.fillMaxWidth()
                    )
                }
            },
            confirmButton = {
                Button(
                    onClick = {
                        onActivateLicenseKey(licenseInput)
                        showActivateDialog = false
                    },
                    colors = ButtonDefaults.buttonColors(containerColor = BrandColors.Primary)
                ) { Text("Activate Now") }
            },
            dismissButton = {
                TextButton(onClick = { showActivateDialog = false }) { Text("Cancel") }
            }
        )
    }

    if (showFirebaseHelp) {
        AlertDialog(
            onDismissRequest = { showFirebaseHelp = false },
            containerColor = BrandColors.Surface,
            title = { Text("How to Connect Firebase Sync", fontWeight = FontWeight.Bold, fontSize = 17.sp) },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("1. Open console.firebase.google.com and create a free project.", fontSize = 13.sp)
                    Text("2. Enable Cloud Firestore Database (start in test/production mode with rules allowing users, attendance_records, office_config).", fontSize = 13.sp)
                    Text("3. Add an Android app (package: com.pramod.attendpro) in Project Settings.", fontSize = 13.sp)
                    Text("4. Copy Project ID, API Key, and App ID from Project Settings -> Paste them here -> Enable Sync -> Tap 'Sync Now'!", fontSize = 13.sp)
                    Text("All data is stored locally in SQLite first (works offline) and automatically syncs with Firebase Firestore across all devices.", fontSize = 12.sp, color = BrandColors.Primary, fontWeight = FontWeight.Medium)
                }
            },
            confirmButton = {
                TextButton(onClick = { showFirebaseHelp = false }) { Text("Got It") }
            }
        )
    }

    if (showClearAllConfirm) {
        AlertDialog(
            onDismissRequest = { showClearAllConfirm = false },
            containerColor = BrandColors.Surface,
            title = { Text("Clear All Dummy Data?", fontWeight = FontWeight.Bold, color = BrandColors.TextPrimary) },
            text = {
                Text(
                    "This will permanently remove all sample employees, managers, attendance logs, and sync logs from SQLite. Only your Admin account (${currentUser.email}) and Office/Firebase settings will remain so you can start adding your real company staff.",
                    color = BrandColors.TextSecondary,
                    fontSize = 13.sp
                )
            },
            confirmButton = {
                Button(
                    onClick = {
                        onClearAllDummyData()
                        showClearAllConfirm = false
                    },
                    colors = ButtonDefaults.buttonColors(containerColor = BrandColors.DangerRed)
                ) { Text("Yes, Clear Dummy Data") }
            },
            dismissButton = {
                TextButton(onClick = { showClearAllConfirm = false }) { Text("Cancel") }
            }
        )
    }

    if (showClearLogsConfirm) {
        AlertDialog(
            onDismissRequest = { showClearLogsConfirm = false },
            containerColor = BrandColors.Surface,
            title = { Text("Clear All Attendance Logs?", fontWeight = FontWeight.Bold, color = BrandColors.TextPrimary) },
            text = {
                Text(
                    "All attendance history and WFH requests will be deleted. Your staff list and settings will stay safe.",
                    color = BrandColors.TextSecondary,
                    fontSize = 13.sp
                )
            },
            confirmButton = {
                Button(
                    onClick = {
                        onClearAttendanceLogsOnly()
                        showClearLogsConfirm = false
                    },
                    colors = ButtonDefaults.buttonColors(containerColor = BrandColors.PendingAmber)
                ) { Text("Clear Logs") }
            },
            dismissButton = {
                TextButton(onClick = { showClearLogsConfirm = false }) { Text("Cancel") }
            }
        )
    }

    if (showResetConfirm) {
        AlertDialog(
            onDismissRequest = { showResetConfirm = false },
            containerColor = BrandColors.Surface,
            title = { Text("Restore Sample Demo Data?", fontWeight = FontWeight.Bold, color = BrandColors.TextPrimary) },
            text = { Text("This will reload the default sample staff and attendance logs in SQLite.", color = BrandColors.TextSecondary, fontSize = 13.sp) },
            confirmButton = {
                Button(
                    onClick = {
                        onResetDemoData()
                        showResetConfirm = false
                    },
                    colors = ButtonDefaults.buttonColors(containerColor = BrandColors.Primary)
                ) { Text("Restore Demo") }
            },
            dismissButton = {
                TextButton(onClick = { showResetConfirm = false }) { Text("Cancel") }
            }
        )
    }
}
