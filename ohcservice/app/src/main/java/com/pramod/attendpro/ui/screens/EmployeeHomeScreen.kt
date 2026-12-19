package com.pramod.attendpro.ui.screens

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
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
import androidx.compose.material.icons.rounded.AccessTime
import androidx.compose.material.icons.rounded.Business
import androidx.compose.material.icons.rounded.CheckCircle
import androidx.compose.material.icons.rounded.CurrencyRupee
import androidx.compose.material.icons.rounded.EventBusy
import androidx.compose.material.icons.rounded.Fingerprint
import androidx.compose.material.icons.rounded.GppBad
import androidx.compose.material.icons.rounded.HistoryToggleOff
import androidx.compose.material.icons.rounded.HomeWork
import androidx.compose.material.icons.rounded.HourglassTop
import androidx.compose.material.icons.rounded.Logout
import androidx.compose.material.icons.rounded.MyLocation
import androidx.compose.material.icons.rounded.NotificationsActive
import androidx.compose.material.icons.rounded.Refresh
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.pramod.attendpro.data.model.AttendanceRecord
import com.pramod.attendpro.data.model.AttendanceStatus
import com.pramod.attendpro.data.model.EmployeeMonthlyReport
import com.pramod.attendpro.data.model.OfficeConfig
import com.pramod.attendpro.data.model.User
import com.pramod.attendpro.data.model.UserRole
import com.pramod.attendpro.location.GpsReading
import com.pramod.attendpro.ui.components.AvatarBadge
import com.pramod.attendpro.ui.components.CleanCard
import com.pramod.attendpro.ui.components.GeofenceRadarIndicator
import com.pramod.attendpro.ui.components.SmallTag
import com.pramod.attendpro.ui.components.StatusPill
import com.pramod.attendpro.ui.components.SyncStatusChip
import com.pramod.attendpro.ui.theme.BrandColors
import kotlinx.coroutines.delay
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import kotlin.math.roundToInt

@Composable
fun EmployeeHomeScreen(
    currentUser: User,
    officeConfig: OfficeConfig,
    todayRecord: AttendanceRecord?,
    monthlyReport: EmployeeMonthlyReport?,
    gpsReading: GpsReading?,
    distanceMeters: Double?,
    isFetchingGps: Boolean,
    gpsError: String?,
    pendingTeamApprovals: Int,
    pendingSyncCount: Int,
    isFirebaseConnected: Boolean,
    isSyncing: Boolean,
    onRefreshGps: () -> Unit,
    onOfficeCheckIn: () -> Unit,
    onSubmitWfhRequest: (reason: String) -> Unit,
    onCheckOut: () -> Unit,
    onOpenMyDetailReport: () -> Unit,
    onOpenPendingApprovals: () -> Unit,
    onOpenLeaveRequests: () -> Unit,
    onOpenSalaryAdvance: () -> Unit,
    onOpenMissedPunch: () -> Unit,
    onSyncClick: () -> Unit
) {
    var liveTime by remember { mutableStateOf(SimpleDateFormat("hh:mm:ss a", Locale.US).format(Date())) }
    var todayLabel by remember { mutableStateOf(SimpleDateFormat("EEEE, dd MMM yyyy", Locale.US).format(Date())) }
    var showWfhDialog by remember { mutableStateOf(false) }
    var wfhReason by remember { mutableStateOf("") }
    var selectedRecordDetail by remember { mutableStateOf<AttendanceRecord?>(null) }

    LaunchedEffect(Unit) {
        while (true) {
            val now = Date()
            liveTime = SimpleDateFormat("hh:mm:ss a", Locale.US).format(now)
            todayLabel = SimpleDateFormat("EEEE, dd MMM yyyy", Locale.US).format(now)
            delay(1000L)
        }
    }

    val isMockBlocked = officeConfig.blockMockLocation && (gpsReading?.isMockLocation == true)
    val isInsideOffice = distanceMeters != null && distanceMeters <= officeConfig.radiusMeters && !isMockBlocked

    LazyColumn(
        modifier = Modifier
            .fillMaxSize()
            .background(BrandColors.Background),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp)
    ) {
        // 1. Greeting & Sync Header
        item {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    modifier = Modifier
                        .weight(1f)
                        .clip(RoundedCornerShape(12.dp))
                        .clickable { onOpenMyDetailReport() }
                        .padding(vertical = 2.dp)
                ) {
                    AvatarBadge(initials = currentUser.initials, seed = currentUser.id, size = 46.dp)
                    Spacer(modifier = Modifier.width(12.dp))
                    Column {
                        Text(
                            text = "Hello, ${currentUser.fullName.substringBefore(" ")}",
                            fontSize = 19.sp,
                            fontWeight = FontWeight.Bold,
                            color = BrandColors.TextPrimary
                        )
                        Text(
                            text = "${currentUser.designation} • ${currentUser.department}",
                            fontSize = 12.sp,
                            color = BrandColors.TextSecondary
                        )
                    }
                }
                SyncStatusChip(
                    pendingCount = pendingSyncCount,
                    isFirebaseConnected = isFirebaseConnected,
                    isSyncing = isSyncing,
                    onClick = onSyncClick
                )
            }
        }

        // 2. Manager Pending Approvals Banner (when Manager/Admin has pending team WFH requests)
        if (currentUser.role != UserRole.EMPLOYEE && pendingTeamApprovals > 0) {
            item {
                CleanCard(
                    modifier = Modifier.fillMaxWidth(),
                    containerColor = BrandColors.PendingAmberBg,
                    borderColor = BrandColors.PendingAmberBorder,
                    onClick = onOpenPendingApprovals
                ) {
                    Row(
                        modifier = Modifier.padding(14.dp),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Icon(
                            imageVector = Icons.Rounded.NotificationsActive,
                            contentDescription = "Pending Approvals",
                            tint = BrandColors.PendingAmber,
                            modifier = Modifier.size(26.dp)
                        )
                        Spacer(modifier = Modifier.width(12.dp))
                        Column(modifier = Modifier.weight(1f)) {
                            Text(
                                text = "$pendingTeamApprovals WFH Approval Request${if (pendingTeamApprovals > 1) "s" else ""} Pending",
                                fontWeight = FontWeight.Bold,
                                fontSize = 14.sp,
                                color = BrandColors.TextPrimary
                            )
                            Text(
                                text = "Tap here to review and approve or reject team WFH requests.",
                                fontSize = 12.sp,
                                color = BrandColors.TextSecondary
                            )
                        }
                    }
                }
            }
        }

        // 3. Live Clock & Today's Attendance Status Card
        item {
            CleanCard(modifier = Modifier.fillMaxWidth()) {
                Column(modifier = Modifier.padding(18.dp)) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Column {
                            Text(text = todayLabel, fontSize = 12.sp, color = BrandColors.TextMuted, fontWeight = FontWeight.Medium)
                            Text(
                                text = liveTime,
                                fontSize = 26.sp,
                                fontWeight = FontWeight.Bold,
                                color = BrandColors.PrimaryDark
                            )
                        }
                        if (todayRecord != null) {
                            StatusPill(status = todayRecord.status)
                        } else {
                            SmallTag(text = "Not Marked", fg = BrandColors.TextSecondary, bg = BrandColors.SurfaceVariant)
                        }
                    }

                    Spacer(modifier = Modifier.height(12.dp))
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(12.dp))
                            .background(BrandColors.SurfaceVariant.copy(alpha = 0.7f))
                            .padding(12.dp),
                        horizontalArrangement = Arrangement.SpaceBetween
                    ) {
                        MiniTimeStat("Shift", "${currentUser.shiftStart} - ${currentUser.shiftEnd}")
                        MiniTimeStat("Check-In", todayRecord?.checkInTime ?: "--:--")
                        MiniTimeStat("Check-Out", todayRecord?.checkOutTime ?: "--:--")
                        MiniTimeStat("Hours", todayRecord?.formattedHours ?: "--")
                    }

                    // Show WFH approval status banner if WFH was submitted today
                    if (todayRecord?.status == AttendanceStatus.WFH_PENDING) {
                        Spacer(modifier = Modifier.height(12.dp))
                        Surface(
                            color = BrandColors.PendingAmberBg,
                            shape = RoundedCornerShape(10.dp),
                            border = BorderStroke(1.dp, BrandColors.PendingAmberBorder),
                            modifier = Modifier.fillMaxWidth()
                        ) {
                            Row(
                                modifier = Modifier.padding(12.dp),
                                verticalAlignment = Alignment.CenterVertically
                            ) {
                                Icon(Icons.Rounded.HourglassTop, contentDescription = null, tint = BrandColors.PendingAmber)
                                Spacer(modifier = Modifier.width(10.dp))
                                Column {
                                    Text(
                                        text = "WFH Request Sent to Manager",
                                        fontWeight = FontWeight.Bold,
                                        fontSize = 13.sp,
                                        color = BrandColors.PendingAmber
                                    )
                                    Text(
                                        text = "You will be marked Present once your manager approves. Reason: ${todayRecord.wfhReason ?: "-"}",
                                        fontSize = 12.sp,
                                        color = BrandColors.TextSecondary
                                    )
                                }
                            }
                        }
                    } else if (todayRecord?.status == AttendanceStatus.WFH_REJECTED) {
                        Spacer(modifier = Modifier.height(12.dp))
                        Surface(
                            color = BrandColors.DangerRedBg,
                            shape = RoundedCornerShape(10.dp),
                            border = BorderStroke(1.dp, BrandColors.DangerRedBorder),
                            modifier = Modifier.fillMaxWidth()
                        ) {
                            Column(modifier = Modifier.padding(12.dp)) {
                                Text(
                                    text = "WFH Request Rejected by ${todayRecord.approvedByName ?: "Manager"}",
                                    fontWeight = FontWeight.Bold,
                                    fontSize = 13.sp,
                                    color = BrandColors.DangerRed
                                )
                                if (!todayRecord.approvalRemark.isNullOrBlank()) {
                                    Text(
                                        text = "Remark: ${todayRecord.approvalRemark}",
                                        fontSize = 12.sp,
                                        color = BrandColors.TextSecondary
                                    )
                                }
                            }
                        }
                    } else if (todayRecord?.status == AttendanceStatus.PRESENT_WFH) {
                        Spacer(modifier = Modifier.height(12.dp))
                        Surface(
                            color = BrandColors.WfhBlueBg,
                            shape = RoundedCornerShape(10.dp),
                            border = BorderStroke(1.dp, BrandColors.WfhBlueBorder),
                            modifier = Modifier.fillMaxWidth()
                        ) {
                            Row(
                                modifier = Modifier.padding(12.dp),
                                verticalAlignment = Alignment.CenterVertically
                            ) {
                                Icon(Icons.Rounded.CheckCircle, contentDescription = null, tint = BrandColors.WfhBlue)
                                Spacer(modifier = Modifier.width(10.dp))
                                Column {
                                    Text(
                                        text = "WFH Approved by ${todayRecord.approvedByName ?: "Manager"}",
                                        fontWeight = FontWeight.Bold,
                                        fontSize = 13.sp,
                                        color = BrandColors.WfhBlue
                                    )
                                    if (!todayRecord.approvalRemark.isNullOrBlank()) {
                                        Text(text = todayRecord.approvalRemark, fontSize = 12.sp, color = BrandColors.TextSecondary)
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }

        // 4. Live Office GPS Geofence Verification Card
        item {
            CleanCard(
                modifier = Modifier.fillMaxWidth(),
                borderColor = when {
                    isMockBlocked -> BrandColors.DangerRedBorder
                    isInsideOffice -> BrandColors.OfficeGreenBorder
                    else -> BrandColors.Border
                }
            ) {
                Column(modifier = Modifier.padding(16.dp)) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Icon(Icons.Rounded.MyLocation, contentDescription = null, tint = BrandColors.Primary, modifier = Modifier.size(18.dp))
                            Spacer(modifier = Modifier.width(6.dp))
                            Text(
                                text = "Live GPS Office Verification",
                                fontWeight = FontWeight.Bold,
                                fontSize = 15.sp,
                                color = BrandColors.TextPrimary
                            )
                        }
                        TextButton(
                            onClick = onRefreshGps,
                            enabled = !isFetchingGps,
                            contentPadding = PaddingValues(horizontal = 8.dp, vertical = 2.dp)
                        ) {
                            if (isFetchingGps) {
                                CircularProgressIndicator(modifier = Modifier.size(14.dp), strokeWidth = 2.dp)
                            } else {
                                Icon(Icons.Rounded.Refresh, contentDescription = "Refresh GPS", modifier = Modifier.size(16.dp))
                            }
                            Spacer(modifier = Modifier.width(4.dp))
                            Text("Refresh GPS", fontSize = 12.sp)
                        }
                    }

                    Spacer(modifier = Modifier.height(10.dp))

                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        GeofenceRadarIndicator(
                            distanceMeters = distanceMeters,
                            allowedRadiusMeters = officeConfig.radiusMeters,
                            isMockDetected = isMockBlocked
                        )
                        Spacer(modifier = Modifier.width(14.dp))
                        Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                            Text(
                                text = officeConfig.officeName,
                                fontWeight = FontWeight.Bold,
                                fontSize = 14.sp,
                                color = BrandColors.TextPrimary
                            )
                            Text(
                                text = "Allowed Zone: within ${officeConfig.radiusMeters.roundToInt()} m radius",
                                fontSize = 12.sp,
                                color = BrandColors.TextSecondary
                            )

                            when {
                                isMockBlocked -> {
                                    Row(verticalAlignment = Alignment.CenterVertically) {
                                        Icon(Icons.Rounded.GppBad, contentDescription = null, tint = BrandColors.DangerRed, modifier = Modifier.size(16.dp))
                                        Spacer(modifier = Modifier.width(4.dp))
                                        Text(
                                            text = "Fake / Mock GPS Blocked!",
                                            color = BrandColors.DangerRed,
                                            fontWeight = FontWeight.Bold,
                                            fontSize = 12.sp
                                        )
                                    }
                                }
                                distanceMeters != null -> {
                                    val distText = if (distanceMeters < 1000) "${distanceMeters.roundToInt()} m" else String.format(Locale.US, "%.2f km", distanceMeters / 1000.0)
                                    Text(
                                        text = if (isInsideOffice) "Verified Inside Office ($distText away)" else "Outside Office Zone ($distText away)",
                                        color = if (isInsideOffice) BrandColors.OfficeGreen else BrandColors.PendingAmber,
                                        fontWeight = FontWeight.Bold,
                                        fontSize = 13.sp
                                    )
                                    gpsReading?.let {
                                        Text(
                                            text = "GPS: ${String.format(Locale.US, "%.5f", it.latitude)}, ${String.format(Locale.US, "%.5f", it.longitude)} (±${it.accuracyMeters.roundToInt()}m)",
                                            fontSize = 11.sp,
                                            color = BrandColors.TextMuted
                                        )
                                    }
                                }
                                !gpsError.isNullOrBlank() -> {
                                    Text(text = gpsError, color = BrandColors.DangerRed, fontSize = 12.sp)
                                }
                                else -> {
                                    Text(
                                        text = "Tap 'Refresh GPS' to check your distance from office.",
                                        color = BrandColors.TextMuted,
                                        fontSize = 12.sp
                                    )
                                }
                            }
                        }
                    }

                    Spacer(modifier = Modifier.height(16.dp))

                    // Action Buttons based on Today's Attendance State
                    val alreadyCheckedInPresent = todayRecord != null && todayRecord.status.isCountedPresent
                    val alreadyCheckedOut = todayRecord?.checkOutTime != null

                    if (alreadyCheckedInPresent && !alreadyCheckedOut) {
                        Button(
                            onClick = onCheckOut,
                            modifier = Modifier.fillMaxWidth().height(52.dp),
                            shape = RoundedCornerShape(12.dp),
                            colors = ButtonDefaults.buttonColors(containerColor = BrandColors.Primary)
                        ) {
                            Icon(
                                imageVector = if (officeConfig.requireFingerprint) Icons.Rounded.Fingerprint else Icons.Rounded.Logout,
                                contentDescription = null,
                                modifier = Modifier.size(22.dp)
                            )
                            Spacer(modifier = Modifier.width(8.dp))
                            Text(
                                text = if (officeConfig.requireFingerprint) "Scan Fingerprint to Check-Out" else "Mark Check-Out Now",
                                fontWeight = FontWeight.Bold,
                                fontSize = 15.sp
                            )
                        }
                    } else if (alreadyCheckedInPresent && alreadyCheckedOut) {
                        Surface(
                            color = BrandColors.OfficeGreenBg,
                            shape = RoundedCornerShape(12.dp),
                            border = BorderStroke(1.dp, BrandColors.OfficeGreenBorder),
                            modifier = Modifier.fillMaxWidth()
                        ) {
                            Row(
                                modifier = Modifier.padding(14.dp),
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.Center
                            ) {
                                Icon(Icons.Rounded.CheckCircle, contentDescription = null, tint = BrandColors.OfficeGreen)
                                Spacer(modifier = Modifier.width(8.dp))
                                Text(
                                    text = "Shift Completed • Total Logged: ${todayRecord?.formattedHours}",
                                    fontWeight = FontWeight.Bold,
                                    color = BrandColors.OfficeGreen,
                                    fontSize = 14.sp
                                )
                            }
                        }
                    } else {
                        // Not marked Present yet -> Show Fingerprint + GPS Office Check-In + WFH Request
                        if (officeConfig.requireFingerprint) {
                            Surface(
                                color = BrandColors.PrimaryLight,
                                shape = RoundedCornerShape(10.dp),
                                border = BorderStroke(1.dp, BrandColors.PrimaryBorder),
                                modifier = Modifier.fillMaxWidth().padding(bottom = 10.dp)
                            ) {
                                Row(
                                    modifier = Modifier.padding(horizontal = 12.dp, vertical = 8.dp),
                                    verticalAlignment = Alignment.CenterVertically
                                ) {
                                    Icon(Icons.Rounded.Fingerprint, contentDescription = null, tint = BrandColors.Primary, modifier = Modifier.size(20.dp))
                                    Spacer(modifier = Modifier.width(8.dp))
                                    Text(
                                        text = "Fingerprint Scan + Office GPS Required for Check-In",
                                        fontSize = 12.sp,
                                        fontWeight = FontWeight.SemiBold,
                                        color = BrandColors.PrimaryDark
                                    )
                                }
                            }
                        }

                        Button(
                            onClick = onOfficeCheckIn,
                            enabled = isInsideOffice,
                            modifier = Modifier.fillMaxWidth().height(52.dp),
                            shape = RoundedCornerShape(12.dp),
                            colors = ButtonDefaults.buttonColors(
                                containerColor = BrandColors.OfficeGreen,
                                disabledContainerColor = BrandColors.SurfaceVariant,
                                disabledContentColor = BrandColors.TextMuted
                            )
                        ) {
                            Icon(
                                imageVector = if (officeConfig.requireFingerprint) Icons.Rounded.Fingerprint else Icons.Rounded.Business,
                                contentDescription = null,
                                modifier = Modifier.size(22.dp)
                            )
                            Spacer(modifier = Modifier.width(8.dp))
                            Text(
                                text = when {
                                    isInsideOffice && officeConfig.requireFingerprint -> "Scan Fingerprint & Mark Present"
                                    isInsideOffice -> "Mark Present (In Office)"
                                    else -> "Reach Office Zone for Fingerprint Check-In"
                                },
                                fontWeight = FontWeight.Bold,
                                fontSize = 14.sp
                            )
                        }

                        Spacer(modifier = Modifier.height(10.dp))

                        OutlinedButton(
                            onClick = { showWfhDialog = true },
                            enabled = todayRecord?.status != AttendanceStatus.WFH_PENDING,
                            modifier = Modifier.fillMaxWidth().height(48.dp),
                            shape = RoundedCornerShape(12.dp),
                            border = BorderStroke(1.5.dp, BrandColors.WfhBlue)
                        ) {
                            Icon(Icons.Rounded.HomeWork, contentDescription = null, tint = BrandColors.WfhBlue, modifier = Modifier.size(20.dp))
                            Spacer(modifier = Modifier.width(8.dp))
                            Text(
                                text = if (todayRecord?.status == AttendanceStatus.WFH_PENDING) {
                                    "WFH Approval Pending Manager Review"
                                } else {
                                    "Working From Home? Request Manager Approval"
                                },
                                color = BrandColors.WfhBlue,
                                fontWeight = FontWeight.SemiBold,
                                fontSize = 13.sp
                            )
                        }
                    }
                }
            }
        }

        // 4B. Quick Employee Self-Service Buttons (Leave, Salary Advance, Missed Punch)
        item {
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
                CleanCard(modifier = Modifier.weight(1f), onClick = onOpenLeaveRequests) {
                    Column(
                        modifier = Modifier.fillMaxWidth().padding(vertical = 12.dp, horizontal = 6.dp),
                        horizontalAlignment = Alignment.CenterHorizontally,
                        verticalArrangement = Arrangement.spacedBy(5.dp)
                    ) {
                        Icon(Icons.Rounded.EventBusy, contentDescription = null, tint = Color(0xFF7C3AED), modifier = Modifier.size(22.dp))
                        Text("Apply Leave", fontSize = 11.sp, fontWeight = FontWeight.Bold, color = BrandColors.TextPrimary)
                    }
                }
                CleanCard(modifier = Modifier.weight(1f), onClick = onOpenSalaryAdvance) {
                    Column(
                        modifier = Modifier.fillMaxWidth().padding(vertical = 12.dp, horizontal = 6.dp),
                        horizontalAlignment = Alignment.CenterHorizontally,
                        verticalArrangement = Arrangement.spacedBy(5.dp)
                    ) {
                        Icon(Icons.Rounded.CurrencyRupee, contentDescription = null, tint = BrandColors.Secondary, modifier = Modifier.size(22.dp))
                        Text("Advance", fontSize = 11.sp, fontWeight = FontWeight.Bold, color = BrandColors.TextPrimary)
                    }
                }
                CleanCard(modifier = Modifier.weight(1f), onClick = onOpenMissedPunch) {
                    Column(
                        modifier = Modifier.fillMaxWidth().padding(vertical = 12.dp, horizontal = 6.dp),
                        horizontalAlignment = Alignment.CenterHorizontally,
                        verticalArrangement = Arrangement.spacedBy(5.dp)
                    ) {
                        Icon(Icons.Rounded.HistoryToggleOff, contentDescription = null, tint = BrandColors.LateOrange, modifier = Modifier.size(22.dp))
                        Text("Missed Punch", fontSize = 11.sp, fontWeight = FontWeight.Bold, color = BrandColors.TextPrimary)
                    }
                }
            }
        }

        // 5. Personal Monthly Performance Card (Clickable -> Opens Full Visual Attendance Report!)
        monthlyReport?.let { rep ->
            item {
                CleanCard(
                    modifier = Modifier.fillMaxWidth(),
                    onClick = onOpenMyDetailReport
                ) {
                    Column(modifier = Modifier.padding(16.dp)) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Text(
                                text = "My Monthly Attendance Summary",
                                fontWeight = FontWeight.Bold,
                                fontSize = 15.sp,
                                color = BrandColors.TextPrimary
                            )
                            Text(
                                text = "View Charts →",
                                fontWeight = FontWeight.SemiBold,
                                fontSize = 12.sp,
                                color = BrandColors.Primary
                            )
                        }
                        Spacer(modifier = Modifier.height(12.dp))
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween
                        ) {
                            MiniStatBox("Rate", "${rep.attendancePercent.roundToInt()}%", BrandColors.Primary, BrandColors.PrimaryLight, Modifier.weight(1f))
                            Spacer(modifier = Modifier.width(8.dp))
                            MiniStatBox("Office", "${rep.officeDays}d", BrandColors.OfficeGreen, BrandColors.OfficeGreenBg, Modifier.weight(1f))
                            Spacer(modifier = Modifier.width(8.dp))
                            MiniStatBox("WFH", "${rep.wfhApprovedDays}d", BrandColors.WfhBlue, BrandColors.WfhBlueBg, Modifier.weight(1f))
                            Spacer(modifier = Modifier.width(8.dp))
                            MiniStatBox("Late", "${rep.lateDays}d", BrandColors.LateOrange, BrandColors.LateOrangeBg, Modifier.weight(1f))
                        }
                    }
                }
            }
        }

        // 6. Recent Attendance Entries
        item {
            Text(
                text = "Recent Attendance Activity",
                fontWeight = FontWeight.Bold,
                fontSize = 15.sp,
                color = BrandColors.TextPrimary,
                modifier = Modifier.padding(top = 4.dp)
            )
        }

        val recent = monthlyReport?.records?.take(7) ?: emptyList()
        items(recent, key = { it.id }) { rec ->
            CleanCard(
                modifier = Modifier.fillMaxWidth(),
                onClick = { selectedRecordDetail = rec }
            ) {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(14.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween
                ) {
                    Column(modifier = Modifier.weight(1f)) {
                        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            Text(text = rec.date, fontWeight = FontWeight.Bold, fontSize = 14.sp, color = BrandColors.TextPrimary)
                            if (rec.isLate) {
                                SmallTag(text = "Late +${rec.lateMinutes}m", fg = BrandColors.LateOrange, bg = BrandColors.LateOrangeBg)
                            }
                        }
                        Spacer(modifier = Modifier.height(3.dp))
                        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                            Icon(Icons.Rounded.AccessTime, contentDescription = null, tint = BrandColors.TextMuted, modifier = Modifier.size(14.dp))
                            Text(
                                text = "${rec.checkInTime ?: "--"} → ${rec.checkOutTime ?: "Active"}  •  ${rec.formattedHours}",
                                fontSize = 12.sp,
                                color = BrandColors.TextSecondary
                            )
                        }
                    }
                    StatusPill(status = rec.status, compact = true)
                }
            }
        }

        item { Spacer(modifier = Modifier.height(16.dp)) }
    }

    // WFH Request Dialog
    if (showWfhDialog) {
        AlertDialog(
            onDismissRequest = { showWfhDialog = false },
            containerColor = BrandColors.Surface,
            title = {
                Text("Request Work From Home (WFH)", fontWeight = FontWeight.Bold, fontSize = 17.sp)
            },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    Text(
                        text = "Your request will be sent to your Manager for approval. Your attendance will be marked Present (WFH) once approved.",
                        fontSize = 13.sp,
                        color = BrandColors.TextSecondary
                    )
                    OutlinedTextField(
                        value = wfhReason,
                        onValueChange = { wfhReason = it },
                        label = { Text("Reason for Working From Home *") },
                        placeholder = { Text("e.g., Client deliverable from home office...") },
                        minLines = 3,
                        maxLines = 4,
                        modifier = Modifier.fillMaxWidth(),
                        shape = RoundedCornerShape(12.dp)
                    )
                }
            },
            confirmButton = {
                Button(
                    onClick = {
                        onSubmitWfhRequest(wfhReason)
                        wfhReason = ""
                        showWfhDialog = false
                    },
                    colors = ButtonDefaults.buttonColors(containerColor = BrandColors.WfhBlue)
                ) {
                    Text("Submit to Manager")
                }
            },
            dismissButton = {
                TextButton(onClick = { showWfhDialog = false }) {
                    Text("Cancel")
                }
            }
        )
    }

    // Attendance Record Detail Popup
    selectedRecordDetail?.let { rec ->
        AlertDialog(
            onDismissRequest = { selectedRecordDetail = null },
            containerColor = BrandColors.Surface,
            title = {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Text("Attendance • ${rec.date}", fontWeight = FontWeight.Bold, fontSize = 16.sp)
                    StatusPill(status = rec.status, compact = true)
                }
            },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    DetailInfoLine("Work Mode", rec.workMode)
                    DetailInfoLine("Check-In", rec.checkInTime ?: "Not recorded")
                    DetailInfoLine("Check-Out", rec.checkOutTime ?: "Not recorded")
                    DetailInfoLine("Total Hours", rec.formattedHours)
                    if (rec.isLate) DetailInfoLine("Late By", "${rec.lateMinutes} minutes")
                    rec.distanceMeters?.let {
                        DetailInfoLine("Distance from Office", if (it < 1000) "${it.roundToInt()} meters" else String.format(Locale.US, "%.2f km", it / 1000.0))
                    }
                    if (!rec.wfhReason.isNullOrBlank()) DetailInfoLine("WFH Reason", rec.wfhReason)
                    if (!rec.approvedByName.isNullOrBlank()) DetailInfoLine("Reviewed By", "${rec.approvedByName} (${rec.approvalTime ?: ""})")
                    if (!rec.approvalRemark.isNullOrBlank()) DetailInfoLine("Remark", rec.approvalRemark)
                }
            },
            confirmButton = {
                TextButton(onClick = { selectedRecordDetail = null }) { Text("Close") }
            }
        )
    }
}

@Composable
private fun MiniTimeStat(label: String, value: String) {
    Column(horizontalAlignment = Alignment.CenterHorizontally) {
        Text(text = label, fontSize = 11.sp, color = BrandColors.TextMuted)
        Spacer(modifier = Modifier.height(2.dp))
        Text(text = value, fontSize = 13.sp, fontWeight = FontWeight.Bold, color = BrandColors.TextPrimary)
    }
}

@Composable
private fun MiniStatBox(label: String, value: String, fg: Color, bg: Color, modifier: Modifier = Modifier) {
    Column(
        modifier = modifier
            .clip(RoundedCornerShape(12.dp))
            .background(bg)
            .padding(vertical = 10.dp, horizontal = 6.dp),
        horizontalAlignment = Alignment.CenterHorizontally
    ) {
        Text(text = value, fontSize = 17.sp, fontWeight = FontWeight.Bold, color = fg)
        Text(text = label, fontSize = 11.sp, color = fg.copy(alpha = 0.85f), fontWeight = FontWeight.Medium)
    }
}

@Composable
fun DetailInfoLine(label: String, value: String) {
    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween
    ) {
        Text(text = label, fontSize = 12.sp, color = BrandColors.TextMuted, modifier = Modifier.weight(0.42f))
        Text(text = value, fontSize = 13.sp, fontWeight = FontWeight.SemiBold, color = BrandColors.TextPrimary, modifier = Modifier.weight(0.58f))
    }
}
