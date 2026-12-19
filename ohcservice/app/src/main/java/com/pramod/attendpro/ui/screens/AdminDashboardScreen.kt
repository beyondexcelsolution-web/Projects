package com.pramod.attendpro.ui.screens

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
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Assessment
import androidx.compose.material.icons.rounded.CalendarMonth
import androidx.compose.material.icons.rounded.CheckCircle
import androidx.compose.material.icons.rounded.CloudSync
import androidx.compose.material.icons.rounded.CurrencyRupee
import androidx.compose.material.icons.rounded.DeleteSweep
import androidx.compose.material.icons.rounded.Download
import androidx.compose.material.icons.rounded.EditCalendar
import androidx.compose.material.icons.rounded.EventBusy
import androidx.compose.material.icons.rounded.FactCheck
import androidx.compose.material.icons.rounded.Groups
import androidx.compose.material.icons.rounded.HistoryToggleOff
import androidx.compose.material.icons.rounded.LocationOn
import androidx.compose.material.icons.rounded.NotificationsActive
import androidx.compose.material.icons.rounded.PendingActions
import androidx.compose.material.icons.rounded.PersonOff
import androidx.compose.material.icons.rounded.Weekend
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.pramod.attendpro.data.model.AttendanceRecord
import com.pramod.attendpro.data.model.AttendanceStatus
import com.pramod.attendpro.data.model.CompanyDailyOverview
import com.pramod.attendpro.data.model.DailyTrendPoint
import com.pramod.attendpro.data.model.OfficeConfig
import com.pramod.attendpro.data.model.User
import com.pramod.attendpro.license.TrialStatus
import com.pramod.attendpro.ui.components.AttendanceDonutChart
import com.pramod.attendpro.ui.components.CleanCard
import com.pramod.attendpro.ui.components.DonutSlice
import com.pramod.attendpro.ui.components.KpiMetricCard
import com.pramod.attendpro.ui.components.SmallTag
import com.pramod.attendpro.ui.components.StatusPill
import com.pramod.attendpro.ui.components.SyncStatusChip
import com.pramod.attendpro.ui.components.WeeklyAttendanceBarChart
import com.pramod.attendpro.ui.theme.BrandColors
import kotlin.math.roundToInt

@Composable
fun AdminDashboardScreen(
    adminUser: User,
    officeConfig: OfficeConfig,
    trialStatus: TrialStatus,
    overview: CompanyDailyOverview,
    weeklyTrend: List<DailyTrendPoint>,
    activeUsers: List<User>,
    todayRecordsByUser: Map<String, AttendanceRecord>,
    pendingSyncCount: Int,
    isFirebaseConnected: Boolean,
    isSyncing: Boolean,
    isDummyDataActive: Boolean,
    onClearDummyData: () -> Unit,
    onNavigateToApprovals: () -> Unit,
    onNavigateToTeam: () -> Unit,
    onNavigateToDailyAttendance: () -> Unit,
    onNavigateToAnalytics: () -> Unit,
    onNavigateToHolidays: () -> Unit,
    onNavigateToLeaves: () -> Unit,
    onNavigateToAdvances: () -> Unit,
    onNavigateToMissedPunch: () -> Unit,
    onNavigateToSettings: () -> Unit,
    onOpenExportCenter: () -> Unit,
    onSyncNow: () -> Unit,
    onEmployeeClick: (userId: String) -> Unit
) {
    var selectedTrendPoint by remember(weeklyTrend) { mutableStateOf(weeklyTrend.lastOrNull()) }
    var rollCallFilter by remember { mutableStateOf("ALL") }
    var showClearDummyDialog by remember { mutableStateOf(false) }

    val donutSlices = listOf(
        DonutSlice("Office Present", overview.officePresentCount, BrandColors.OfficeGreen),
        DonutSlice("WFH Approved", overview.wfhApprovedCount, BrandColors.WfhBlue),
        DonutSlice("WFH Pending", overview.wfhPendingCount, BrandColors.PendingAmber),
        DonutSlice("On Leave", overview.onLeaveCount, Color(0xFF7C3AED)),
        DonutSlice("Absent / Unmarked", overview.absentCount, BrandColors.DangerRed)
    )

    val filteredRollCall = activeUsers.filter { u ->
        val rec = todayRecordsByUser[u.id]
        when (rollCallFilter) {
            "PRESENT" -> rec?.status?.isCountedPresent == true
            "WFH_PENDING" -> rec?.status == AttendanceStatus.WFH_PENDING
            "LEAVE" -> rec?.status == AttendanceStatus.ON_LEAVE
            "ABSENT" -> rec == null || rec.status == AttendanceStatus.ABSENT || rec.status == AttendanceStatus.WFH_REJECTED
            else -> true
        }
    }

    LazyColumn(
        modifier = Modifier
            .fillMaxSize()
            .background(BrandColors.Background),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp)
    ) {
        // 1. Compact Date & Sync Strip (OHC Banner is right above!)
        item {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(
                    text = "Welcome, ${adminUser.fullName} • ${overview.date}",
                    fontSize = 12.sp,
                    fontWeight = FontWeight.SemiBold,
                    color = BrandColors.TextSecondary,
                    modifier = Modifier.weight(1f)
                )
                SyncStatusChip(
                    pendingCount = pendingSyncCount,
                    isFirebaseConnected = isFirebaseConnected,
                    isSyncing = isSyncing,
                    onClick = onSyncNow
                )
            }
        }

        // 2. 30-Day Demo Trial Banner
        if (!trialStatus.isLicensedFullVersion) {
            item {
                val lowDays = trialStatus.daysRemaining <= 5
                CleanCard(
                    modifier = Modifier.fillMaxWidth(),
                    containerColor = if (lowDays) BrandColors.DangerRedBg else BrandColors.PrimaryLight,
                    borderColor = if (lowDays) BrandColors.DangerRedBorder else BrandColors.PrimaryBorder,
                    onClick = onNavigateToSettings
                ) {
                    Row(
                        modifier = Modifier.fillMaxWidth().padding(horizontal = 14.dp, vertical = 10.dp),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Column(modifier = Modifier.weight(1f)) {
                            Text(
                                text = "30-Day Demo Trial • ${trialStatus.daysRemaining} Days Left",
                                fontWeight = FontWeight.Bold,
                                fontSize = 13.sp,
                                color = if (lowDays) BrandColors.DangerRed else BrandColors.PrimaryDark
                            )
                            Text(
                                text = "Auto-locks on ${trialStatus.trialExpiryDateFormatted} • Tap to activate license",
                                fontSize = 11.sp,
                                color = BrandColors.TextSecondary
                            )
                        }
                        SmallTag(
                            text = "Activate",
                            fg = if (lowDays) BrandColors.DangerRed else BrandColors.Primary,
                            bg = Color.White
                        )
                    }
                }
            }
        }

        // 2B. Prominent 1-Tap Clear Dummy Data Card (visible right on Dashboard while sample data is loaded!)
        if (isDummyDataActive) {
            item {
                CleanCard(
                    modifier = Modifier.fillMaxWidth(),
                    containerColor = BrandColors.DangerRedBg,
                    borderColor = BrandColors.DangerRedBorder
                ) {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(horizontal = 14.dp, vertical = 12.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.SpaceBetween
                    ) {
                        Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.weight(1f).padding(end = 8.dp)) {
                            Icon(Icons.Rounded.DeleteSweep, contentDescription = null, tint = BrandColors.DangerRed, modifier = Modifier.size(22.dp))
                            Spacer(modifier = Modifier.width(10.dp))
                            Column {
                                Text(
                                    text = "Sample Dummy Data Loaded",
                                    fontWeight = FontWeight.Bold,
                                    fontSize = 13.sp,
                                    color = BrandColors.DangerRed
                                )
                                Text(
                                    text = "Clear all sample records to start your own real entries",
                                    fontSize = 11.sp,
                                    color = BrandColors.TextSecondary
                                )
                            }
                        }
                        Button(
                            onClick = { showClearDummyDialog = true },
                            colors = ButtonDefaults.buttonColors(containerColor = BrandColors.DangerRed),
                            shape = RoundedCornerShape(10.dp),
                            contentPadding = PaddingValues(horizontal = 12.dp, vertical = 7.dp)
                        ) {
                            Text("Clear Dummy", color = Color.White, fontWeight = FontWeight.Bold, fontSize = 11.sp)
                        }
                    }
                }
            }
        }

        // 3. Urgent WFH Approval Alert Banner
        if (overview.wfhPendingCount > 0) {
            item {
                CleanCard(
                    modifier = Modifier.fillMaxWidth(),
                    containerColor = BrandColors.PendingAmberBg,
                    borderColor = BrandColors.PendingAmberBorder,
                    onClick = onNavigateToApprovals
                ) {
                    Row(modifier = Modifier.padding(14.dp), verticalAlignment = Alignment.CenterVertically) {
                        Box(
                            modifier = Modifier.size(38.dp).clip(RoundedCornerShape(10.dp)).background(BrandColors.PendingAmber.copy(alpha = 0.16f)),
                            contentAlignment = Alignment.Center
                        ) {
                            Icon(Icons.Rounded.NotificationsActive, contentDescription = null, tint = BrandColors.PendingAmber)
                        }
                        Spacer(modifier = Modifier.width(12.dp))
                        Column(modifier = Modifier.weight(1f)) {
                            Text(
                                text = "${overview.wfhPendingCount} Work From Home Request${if (overview.wfhPendingCount > 1) "s" else ""} Pending",
                                fontWeight = FontWeight.Bold,
                                fontSize = 13.sp,
                                color = BrandColors.TextPrimary
                            )
                            Text("Tap to Approve or Reject WFH requests", fontSize = 12.sp, color = BrandColors.TextSecondary)
                        }
                    }
                }
            }
        }

        // 4. OHC-Style 8-Card Easy KPI Grid (Every Card Clickable!)
        item {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Row(horizontalArrangement = Arrangement.spacedBy(10.dp), modifier = Modifier.fillMaxWidth()) {
                    KpiMetricCard(
                        title = "Total Employees",
                        value = "${overview.totalActiveEmployees}",
                        subtitle = "Employees & QR",
                        icon = Icons.Rounded.Groups,
                        accentColor = BrandColors.TextPrimary,
                        accentBg = BrandColors.PrimaryLight,
                        modifier = Modifier.weight(1f),
                        onClick = onNavigateToTeam
                    )
                    KpiMetricCard(
                        title = "Present Today",
                        value = "${overview.totalPresent}",
                        subtitle = "${overview.officePresentCount} Office • ${overview.wfhApprovedCount} WFH",
                        icon = Icons.Rounded.CheckCircle,
                        accentColor = BrandColors.OfficeGreen,
                        accentBg = BrandColors.OfficeGreenBg,
                        modifier = Modifier.weight(1f),
                        onClick = { rollCallFilter = if (rollCallFilter == "PRESENT") "ALL" else "PRESENT" }
                    )
                }
                Row(horizontalArrangement = Arrangement.spacedBy(10.dp), modifier = Modifier.fillMaxWidth()) {
                    KpiMetricCard(
                        title = "Absent Today",
                        value = "${overview.absentCount}",
                        subtitle = "Tap to filter table",
                        icon = Icons.Rounded.PersonOff,
                        accentColor = BrandColors.DangerRed,
                        accentBg = BrandColors.DangerRedBg,
                        modifier = Modifier.weight(1f),
                        onClick = { rollCallFilter = if (rollCallFilter == "ABSENT") "ALL" else "ABSENT" }
                    )
                    KpiMetricCard(
                        title = "On Leave Today",
                        value = "${overview.onLeaveCount}",
                        subtitle = "Approved leaves",
                        icon = Icons.Rounded.EventBusy,
                        accentColor = BrandColors.LeaveMagenta,
                        accentBg = BrandColors.LeaveMagentaBg,
                        modifier = Modifier.weight(1f),
                        onClick = { rollCallFilter = if (rollCallFilter == "LEAVE") "ALL" else "LEAVE" }
                    )
                }
                Row(horizontalArrangement = Arrangement.spacedBy(10.dp), modifier = Modifier.fillMaxWidth()) {
                    KpiMetricCard(
                        title = "Leave Pending",
                        value = "${overview.pendingLeavesCount}",
                        subtitle = "Tap to review",
                        icon = Icons.Rounded.PendingActions,
                        accentColor = BrandColors.PendingAmber,
                        accentBg = BrandColors.PendingAmberBg,
                        modifier = Modifier.weight(1f),
                        onClick = onNavigateToLeaves
                    )
                    KpiMetricCard(
                        title = "Advance Pending",
                        value = "${overview.pendingAdvancesCount}",
                        subtitle = "Salary advance",
                        icon = Icons.Rounded.CurrencyRupee,
                        accentColor = BrandColors.Secondary,
                        accentBg = BrandColors.SecondaryLight,
                        modifier = Modifier.weight(1f),
                        onClick = onNavigateToAdvances
                    )
                }
                Row(horizontalArrangement = Arrangement.spacedBy(10.dp), modifier = Modifier.fillMaxWidth()) {
                    KpiMetricCard(
                        title = "Missed Punch",
                        value = "${overview.pendingMissedPunchCount}",
                        subtitle = "Pending fixes",
                        icon = Icons.Rounded.HistoryToggleOff,
                        accentColor = BrandColors.DangerRed,
                        accentBg = BrandColors.DangerRedBg,
                        modifier = Modifier.weight(1f),
                        onClick = onNavigateToMissedPunch
                    )
                    KpiMetricCard(
                        title = "Today Holiday?",
                        value = if (overview.todayHolidayName != null) "Yes" else "No",
                        subtitle = overview.todayHolidayName ?: "Manage holidays",
                        icon = Icons.Rounded.Weekend,
                        accentColor = BrandColors.TextPrimary,
                        accentBg = BrandColors.WfhBlueBg,
                        modifier = Modifier.weight(1f),
                        onClick = onNavigateToHolidays
                    )
                }
            }
        }

        // 5. Today's Summary Table (Matches OHC Screenshot 1: ID | Name | IN | OUT | Status)
        item {
            CleanCard(modifier = Modifier.fillMaxWidth()) {
                Column {
                    Row(
                        modifier = Modifier.fillMaxWidth().padding(horizontal = 14.dp, vertical = 12.dp),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Text(
                            text = "Today's Summary — ${overview.date}",
                            fontWeight = FontWeight.Bold,
                            fontSize = 15.sp,
                            color = BrandColors.TextPrimary
                        )
                        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                            if (rollCallFilter != "ALL") {
                                Text(
                                    text = "Show All",
                                    fontSize = 12.sp,
                                    fontWeight = FontWeight.Bold,
                                    color = BrandColors.DangerRed,
                                    modifier = Modifier.clickable { rollCallFilter = "ALL" }
                                )
                            }
                            Text(
                                text = "Edit Daily →",
                                fontSize = 12.sp,
                                fontWeight = FontWeight.Bold,
                                color = BrandColors.Primary,
                                modifier = Modifier.clickable { onNavigateToDailyAttendance() }
                            )
                        }
                    }

                    // Table Header
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .background(BrandColors.PrimaryDark)
                            .padding(vertical = 9.dp, horizontal = 10.dp),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Text("ID", color = Color.White, fontWeight = FontWeight.Bold, fontSize = 11.sp, modifier = Modifier.weight(0.75f))
                        Text("Name", color = Color.White, fontWeight = FontWeight.Bold, fontSize = 11.sp, modifier = Modifier.weight(1.25f))
                        Text("IN", color = Color.White, fontWeight = FontWeight.Bold, fontSize = 11.sp, modifier = Modifier.weight(0.65f))
                        Text("OUT", color = Color.White, fontWeight = FontWeight.Bold, fontSize = 11.sp, modifier = Modifier.weight(0.65f))
                        Text("Status", color = Color.White, fontWeight = FontWeight.Bold, fontSize = 11.sp, modifier = Modifier.weight(1.1f))
                    }

                    filteredRollCall.forEachIndexed { idx, emp ->
                        val rec = todayRecordsByUser[emp.id]
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .background(if (idx % 2 == 1) BrandColors.SurfaceVariant.copy(alpha = 0.45f) else Color.White)
                                .clickable { onEmployeeClick(emp.id) }
                                .padding(vertical = 9.dp, horizontal = 10.dp),
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Text(emp.employeeCode, fontSize = 11.sp, fontWeight = FontWeight.SemiBold, color = BrandColors.TextPrimary, modifier = Modifier.weight(0.75f))
                            Text(emp.fullName, fontSize = 12.sp, fontWeight = FontWeight.Bold, color = BrandColors.PrimaryDark, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1.25f))
                            Text(rec?.checkInTime ?: "-", fontSize = 11.sp, color = BrandColors.TextPrimary, modifier = Modifier.weight(0.65f))
                            Text(rec?.checkOutTime ?: "-", fontSize = 11.sp, color = BrandColors.TextPrimary, modifier = Modifier.weight(0.65f))
                            Box(modifier = Modifier.weight(1.1f)) {
                                StatusPill(status = rec?.status ?: AttendanceStatus.ABSENT, compact = true)
                            }
                        }
                        HorizontalDivider(color = BrandColors.Border.copy(alpha = 0.6f))
                    }
                }
            }
        }

        // 6. Visual Attendance Donut Chart
        item {
            CleanCard(modifier = Modifier.fillMaxWidth()) {
                Column(modifier = Modifier.padding(16.dp)) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Text("Today's Visual Breakdown", fontWeight = FontWeight.Bold, fontSize = 15.sp, color = BrandColors.TextPrimary)
                        Text(
                            text = "Full Reports →",
                            fontSize = 12.sp,
                            fontWeight = FontWeight.SemiBold,
                            color = BrandColors.Primary,
                            modifier = Modifier.clickable { onNavigateToAnalytics() }
                        )
                    }
                    Spacer(modifier = Modifier.height(14.dp))
                    AttendanceDonutChart(
                        slices = donutSlices,
                        centerValue = "${overview.attendanceRate.roundToInt()}%",
                        centerLabel = "Present"
                    )
                }
            }
        }

        // 7. 7-Day Attendance Trend Bar Chart
        item {
            CleanCard(modifier = Modifier.fillMaxWidth()) {
                Column(modifier = Modifier.padding(16.dp)) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Text("7-Day Attendance Trend", fontWeight = FontWeight.Bold, fontSize = 15.sp, color = BrandColors.TextPrimary)
                        selectedTrendPoint?.let { pt ->
                            SmallTag("${pt.date}: ${pt.officeCount} Off, ${pt.wfhCount} WFH", BrandColors.Primary, BrandColors.PrimaryLight)
                        }
                    }
                    Spacer(modifier = Modifier.height(14.dp))
                    WeeklyAttendanceBarChart(
                        points = weeklyTrend,
                        selectedDate = selectedTrendPoint?.date,
                        onBarClick = { selectedTrendPoint = it }
                    )
                }
            }
        }

        // 8. Admin Quick Power Controls Grid
        item {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Text("Quick Admin Controls", fontWeight = FontWeight.Bold, fontSize = 15.sp, color = BrandColors.TextPrimary)
                Row(horizontalArrangement = Arrangement.spacedBy(10.dp), modifier = Modifier.fillMaxWidth()) {
                    AdminActionTile("Daily Edit", Icons.Rounded.EditCalendar, BrandColors.Primary, BrandColors.PrimaryLight, Modifier.weight(1f), onNavigateToDailyAttendance)
                    AdminActionTile("Office GPS", Icons.Rounded.LocationOn, BrandColors.OfficeGreen, BrandColors.OfficeGreenBg, Modifier.weight(1f), onNavigateToSettings)
                    AdminActionTile("WFH Queue", Icons.Rounded.FactCheck, BrandColors.PendingAmber, BrandColors.PendingAmberBg, Modifier.weight(1f), onNavigateToApprovals)
                }
                Row(horizontalArrangement = Arrangement.spacedBy(10.dp), modifier = Modifier.fillMaxWidth()) {
                    AdminActionTile("Holidays", Icons.Rounded.CalendarMonth, BrandColors.WfhBlue, BrandColors.WfhBlueBg, Modifier.weight(1f), onNavigateToHolidays)
                    AdminActionTile("Excel / PDF", Icons.Rounded.Download, BrandColors.Secondary, BrandColors.SecondaryLight, Modifier.weight(1f), onOpenExportCenter)
                    AdminActionTile("Cloud Sync", Icons.Rounded.CloudSync, BrandColors.PrimaryDark, BrandColors.SurfaceVariant, Modifier.weight(1f), onSyncNow)
                }
            }
        }

        item { Spacer(modifier = Modifier.height(16.dp)) }
    }

    if (showClearDummyDialog) {
        AlertDialog(
            onDismissRequest = { showClearDummyDialog = false },
            containerColor = BrandColors.Surface,
            title = { Text("Remove All Dummy Data?", fontWeight = FontWeight.Bold, color = BrandColors.TextPrimary) },
            text = {
                Text(
                    "All sample employees, attendance records, holidays, leave/advance/missed-punch demo entries, and login demo buttons will be removed. Only your Admin account (${adminUser.email}) and Office Settings will remain so you can add your real company staff & entries.",
                    fontSize = 13.sp,
                    color = BrandColors.TextSecondary
                )
            },
            confirmButton = {
                Button(
                    onClick = {
                        onClearDummyData()
                        showClearDummyDialog = false
                    },
                    colors = ButtonDefaults.buttonColors(containerColor = BrandColors.DangerRed)
                ) {
                    Text("Yes, Remove Dummy Data", color = Color.White, fontWeight = FontWeight.Bold)
                }
            },
            dismissButton = {
                TextButton(onClick = { showClearDummyDialog = false }) { Text("Cancel") }
            }
        )
    }
}

@Composable
private fun AdminActionTile(
    title: String,
    icon: ImageVector,
    fg: Color,
    bg: Color,
    modifier: Modifier = Modifier,
    onClick: () -> Unit
) {
    CleanCard(modifier = modifier, onClick = onClick) {
        Column(
            modifier = Modifier.fillMaxWidth().padding(vertical = 14.dp, horizontal = 8.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.spacedBy(6.dp)
        ) {
            Box(
                modifier = Modifier.size(38.dp).clip(RoundedCornerShape(10.dp)).background(bg),
                contentAlignment = Alignment.Center
            ) {
                Icon(imageVector = icon, contentDescription = title, tint = fg, modifier = Modifier.size(20.dp))
            }
            Text(text = title, fontSize = 12.sp, fontWeight = FontWeight.SemiBold, color = BrandColors.TextPrimary)
        }
    }
}
