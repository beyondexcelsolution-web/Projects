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
import androidx.compose.material.icons.rounded.ArrowBack
import androidx.compose.material.icons.rounded.Badge
import androidx.compose.material.icons.rounded.EditCalendar
import androidx.compose.material.icons.rounded.LocationOn
import androidx.compose.material.icons.rounded.Phone
import androidx.compose.material.icons.rounded.PictureAsPdf
import androidx.compose.material.icons.rounded.SupervisorAccount
import androidx.compose.material.icons.rounded.TableChart
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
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
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.pramod.attendpro.data.model.AttendanceRecord
import com.pramod.attendpro.data.model.AttendanceStatus
import com.pramod.attendpro.data.model.EmployeeMonthlyReport
import com.pramod.attendpro.data.model.UserRole
import com.pramod.attendpro.ui.components.AttendanceDonutChart
import com.pramod.attendpro.ui.components.AvatarBadge
import com.pramod.attendpro.ui.components.CleanCard
import com.pramod.attendpro.ui.components.DonutSlice
import com.pramod.attendpro.ui.components.MonthSelectorBar
import com.pramod.attendpro.ui.components.MonthlyAttendanceCalendar
import com.pramod.attendpro.ui.components.SmallTag
import com.pramod.attendpro.ui.components.StatusPill
import com.pramod.attendpro.ui.theme.BrandColors
import java.util.Locale
import kotlin.math.roundToInt

/**
 * Rich, professional Employee Attendance Detail & Visual Analytics Screen.
 * Shows Profile Header, Attendance Donut Chart, Punctuality & Working Hours Metrics,
 * Interactive Monthly Calendar Heatmap, Detailed Day-by-Day Attendance Log, and Admin Manual Override.
 */
@Composable
fun EmployeeDetailScreen(
    report: EmployeeMonthlyReport,
    viewerRole: UserRole,
    showBackButton: Boolean,
    onBack: () -> Unit,
    onChangeMonth: (deltaMonths: Int) -> Unit,
    onExportEmployeeExcel: () -> Unit,
    onExportEmployeePdf: () -> Unit,
    onAdminManualOverride: (date: String, status: AttendanceStatus, checkIn: String, checkOut: String, remark: String) -> Unit
) {
    var selectedDate by remember(report.yearMonth, report.user.id) { mutableStateOf<String?>(report.records.firstOrNull()?.date) }
    var statusFilter by remember { mutableStateOf<String>("ALL") }
    var overrideDate by remember { mutableStateOf<String?>(null) }

    val selectedRecord = report.records.firstOrNull { it.date == selectedDate }
    val filteredRecords = when (statusFilter) {
        "OFFICE" -> report.records.filter { it.status == AttendanceStatus.PRESENT_OFFICE }
        "WFH" -> report.records.filter { it.status == AttendanceStatus.PRESENT_WFH || it.status == AttendanceStatus.WFH_PENDING || it.status == AttendanceStatus.WFH_REJECTED }
        "LATE" -> report.records.filter { it.isLate }
        "ABSENT" -> report.records.filter { it.status == AttendanceStatus.ABSENT || it.status == AttendanceStatus.WFH_REJECTED }
        else -> report.records
    }

    val donutSlices = listOf(
        DonutSlice("Office Present", report.officeDays, BrandColors.OfficeGreen),
        DonutSlice("WFH Approved", report.wfhApprovedDays, BrandColors.WfhBlue),
        DonutSlice("Half Day", report.halfDays, BrandColors.HalfDayTeal),
        DonutSlice("WFH Pending", report.wfhPendingDays, BrandColors.PendingAmber),
        DonutSlice("Absent", report.absentDays, BrandColors.DangerRed)
    )

    LazyColumn(
        modifier = Modifier
            .fillMaxSize()
            .background(BrandColors.Background),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp)
    ) {
        // 1. Top Header Bar
        item {
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween
            ) {
                Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.weight(1f)) {
                    if (showBackButton) {
                        IconButton(onClick = onBack) {
                            Icon(Icons.Rounded.ArrowBack, contentDescription = "Back", tint = BrandColors.TextPrimary)
                        }
                    }
                    Column {
                        Text(
                            text = "Employee Attendance Profile",
                            fontSize = 18.sp,
                            fontWeight = FontWeight.Bold,
                            color = BrandColors.TextPrimary
                        )
                        Text(
                            text = "Complete attendance metrics & daily logs",
                            fontSize = 12.sp,
                            color = BrandColors.TextSecondary
                        )
                    }
                }
                if (viewerRole == UserRole.ADMIN) {
                    Surface(
                        modifier = Modifier
                            .clip(RoundedCornerShape(10.dp))
                            .clickable {
                                overrideDate = selectedDate ?: report.records.firstOrNull()?.date ?: "${report.yearMonth}-01"
                            },
                        color = BrandColors.PrimaryLight,
                        border = BorderStroke(1.dp, BrandColors.PrimaryBorder),
                        shape = RoundedCornerShape(10.dp)
                    ) {
                        Row(
                            modifier = Modifier.padding(horizontal = 10.dp, vertical = 7.dp),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(5.dp)
                        ) {
                            Icon(Icons.Rounded.EditCalendar, contentDescription = "Override", tint = BrandColors.Primary, modifier = Modifier.size(16.dp))
                            Text("Mark/Edit", color = BrandColors.Primary, fontSize = 12.sp, fontWeight = FontWeight.Bold)
                        }
                    }
                }
            }
        }

        // 2. Employee Identity Card
        item {
            CleanCard(modifier = Modifier.fillMaxWidth()) {
                Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        AvatarBadge(initials = report.user.initials, seed = report.user.id, size = 54.dp)
                        Spacer(modifier = Modifier.width(14.dp))
                        Column(modifier = Modifier.weight(1f)) {
                            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                                Text(text = report.user.fullName, fontSize = 17.sp, fontWeight = FontWeight.Bold, color = BrandColors.TextPrimary)
                                SmallTag(
                                    text = report.user.role.label,
                                    fg = BrandColors.Primary,
                                    bg = BrandColors.PrimaryLight
                                )
                            }
                            Text(
                                text = "${report.user.designation} • ${report.user.department}",
                                fontSize = 13.sp,
                                color = BrandColors.TextSecondary
                            )
                            Text(
                                text = "${report.user.employeeCode} • ${report.user.email}",
                                fontSize = 12.sp,
                                color = BrandColors.TextMuted
                            )
                        }
                    }

                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(10.dp))
                            .background(BrandColors.SurfaceVariant.copy(alpha = 0.7f))
                            .padding(10.dp),
                        horizontalArrangement = Arrangement.SpaceBetween
                    ) {
                        ProfileMetaChip(Icons.Rounded.SupervisorAccount, "Manager: ${report.managerName ?: "Direct Admin"}")
                        ProfileMetaChip(Icons.Rounded.AccessTime, "Shift: ${report.user.shiftStart}-${report.user.shiftEnd}")
                    }
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween
                    ) {
                        ProfileMetaChip(Icons.Rounded.Phone, report.user.phone.ifBlank { "No phone" })
                        ProfileMetaChip(Icons.Rounded.Badge, "Joined: ${report.user.joinedDate}")
                    }
                }
            }
        }

        // 3. Interactive Month Switcher + Direct Employee Excel & PDF Export Buttons
        item {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                MonthSelectorBar(
                    yearMonth = report.yearMonth,
                    onPrevious = { onChangeMonth(-1) },
                    onNext = { onChangeMonth(1) }
                )
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(10.dp)
                ) {
                    Button(
                        onClick = onExportEmployeeExcel,
                        modifier = Modifier.weight(1f).height(42.dp),
                        shape = RoundedCornerShape(10.dp),
                        colors = ButtonDefaults.buttonColors(containerColor = BrandColors.OfficeGreen)
                    ) {
                        Icon(Icons.Rounded.TableChart, contentDescription = "Excel", modifier = Modifier.size(16.dp))
                        Spacer(modifier = Modifier.width(6.dp))
                        Text("Export Excel (.xlsx)", fontSize = 12.sp, fontWeight = FontWeight.Bold, color = Color.White)
                    }
                    Button(
                        onClick = onExportEmployeePdf,
                        modifier = Modifier.weight(1f).height(42.dp),
                        shape = RoundedCornerShape(10.dp),
                        colors = ButtonDefaults.buttonColors(containerColor = BrandColors.DangerRed)
                    ) {
                        Icon(Icons.Rounded.PictureAsPdf, contentDescription = "PDF", modifier = Modifier.size(16.dp))
                        Spacer(modifier = Modifier.width(6.dp))
                        Text("Export PDF (.pdf)", fontSize = 12.sp, fontWeight = FontWeight.Bold, color = Color.White)
                    }
                }
            }
        }

        // 4. Visual Attendance Breakdown Donut Chart Card
        item {
            CleanCard(modifier = Modifier.fillMaxWidth()) {
                Column(modifier = Modifier.padding(16.dp)) {
                    Text(
                        text = "Attendance Visual Breakdown",
                        fontWeight = FontWeight.Bold,
                        fontSize = 15.sp,
                        color = BrandColors.TextPrimary
                    )
                    Spacer(modifier = Modifier.height(4.dp))
                    Text(
                        text = "Based on ${report.totalWorkingDays} working days in period",
                        fontSize = 12.sp,
                        color = BrandColors.TextMuted
                    )
                    Spacer(modifier = Modifier.height(14.dp))
                    AttendanceDonutChart(
                        slices = donutSlices,
                        centerValue = "${report.attendancePercent.roundToInt()}%",
                        centerLabel = "Attendance",
                        onSliceClick = { slice ->
                            statusFilter = when (slice.label) {
                                "Office Present" -> "OFFICE"
                                "WFH Approved", "WFH Pending" -> "WFH"
                                "Absent" -> "ABSENT"
                                else -> "ALL"
                            }
                        }
                    )
                    Spacer(modifier = Modifier.height(14.dp))
                    // 4 Key Performance Tiles
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(8.dp)
                    ) {
                        DetailMetricTile("Present", "${report.totalPresentDays}d", BrandColors.OfficeGreen, BrandColors.OfficeGreenBg, Modifier.weight(1f))
                        DetailMetricTile("Avg Hours", report.averageHoursPerPresentDay, BrandColors.Primary, BrandColors.PrimaryLight, Modifier.weight(1f))
                        DetailMetricTile("Late Days", "${report.lateDays}", BrandColors.LateOrange, BrandColors.LateOrangeBg, Modifier.weight(1f))
                        DetailMetricTile("Total Hrs", "${report.totalWorkingMinutes / 60}h", BrandColors.Secondary, BrandColors.SecondaryLight, Modifier.weight(1f))
                    }
                }
            }
        }

        // 5. Interactive Monthly Calendar Heatmap
        item {
            CleanCard(modifier = Modifier.fillMaxWidth()) {
                Column(modifier = Modifier.padding(16.dp)) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Text(
                            text = "Monthly Attendance Calendar",
                            fontWeight = FontWeight.Bold,
                            fontSize = 15.sp,
                            color = BrandColors.TextPrimary
                        )
                        Text(
                            text = "Tap any day to inspect",
                            fontSize = 11.sp,
                            color = BrandColors.Primary,
                            fontWeight = FontWeight.Medium
                        )
                    }
                    Spacer(modifier = Modifier.height(12.dp))
                    MonthlyAttendanceCalendar(
                        yearMonth = report.yearMonth,
                        records = report.records,
                        selectedDate = selectedDate,
                        onDayClick = { dateStr, _ ->
                            selectedDate = dateStr
                        }
                    )

                    // Inspected Selected Day Detail Box
                    selectedDate?.let { dStr ->
                        Spacer(modifier = Modifier.height(14.dp))
                        Surface(
                            color = BrandColors.SurfaceVariant.copy(alpha = 0.65f),
                            shape = RoundedCornerShape(12.dp),
                            border = BorderStroke(1.dp, BrandColors.Border),
                            modifier = Modifier.fillMaxWidth()
                        ) {
                            Column(
                                modifier = Modifier.padding(12.dp),
                                verticalArrangement = Arrangement.spacedBy(6.dp)
                            ) {
                                Row(
                                    modifier = Modifier.fillMaxWidth(),
                                    horizontalArrangement = Arrangement.SpaceBetween,
                                    verticalAlignment = Alignment.CenterVertically
                                ) {
                                    Text(text = "Selected Date: $dStr", fontWeight = FontWeight.Bold, fontSize = 13.sp, color = BrandColors.TextPrimary)
                                    if (selectedRecord != null) {
                                        StatusPill(status = selectedRecord.status, compact = true)
                                    } else {
                                        SmallTag("No Record", BrandColors.TextMuted, BrandColors.Surface)
                                    }
                                }
                                if (selectedRecord != null) {
                                    DetailInfoLine("Check-In / Out", "${selectedRecord.checkInTime ?: "--"}  →  ${selectedRecord.checkOutTime ?: "--"} (${selectedRecord.formattedHours})")
                                    selectedRecord.distanceMeters?.let { dist ->
                                        DetailInfoLine("GPS Distance", if (dist < 1000) "${dist.roundToInt()} m from office" else String.format(Locale.US, "%.2f km from office", dist / 1000.0))
                                    }
                                    if (selectedRecord.isLate) {
                                        DetailInfoLine("Punctuality", "Late by ${selectedRecord.lateMinutes} mins")
                                    }
                                    if (!selectedRecord.wfhReason.isNullOrBlank()) {
                                        DetailInfoLine("WFH Reason", selectedRecord.wfhReason)
                                    }
                                    if (!selectedRecord.approvedByName.isNullOrBlank()) {
                                        DetailInfoLine("Approved / Updated By", "${selectedRecord.approvedByName} • ${selectedRecord.approvalRemark ?: ""}")
                                    }
                                } else {
                                    Text(
                                        text = "No attendance entry recorded on this date.",
                                        fontSize = 12.sp,
                                        color = BrandColors.TextSecondary
                                    )
                                }
                                if (viewerRole == UserRole.ADMIN) {
                                    TextButton(
                                        onClick = { overrideDate = dStr },
                                        contentPadding = PaddingValues(0.dp)
                                    ) {
                                        Icon(Icons.Rounded.EditCalendar, contentDescription = null, modifier = Modifier.size(16.dp))
                                        Spacer(modifier = Modifier.width(6.dp))
                                        Text("Admin: Edit / Override $dStr Attendance", fontSize = 12.sp, fontWeight = FontWeight.Bold)
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }

        // 6. Filterable Day-by-Day Attendance Log
        item {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text(
                    text = "Detailed Attendance Log (${filteredRecords.size})",
                    fontWeight = FontWeight.Bold,
                    fontSize = 15.sp,
                    color = BrandColors.TextPrimary
                )
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    listOf("ALL" to "All", "OFFICE" to "Office", "WFH" to "WFH", "LATE" to "Late", "ABSENT" to "Absent").forEach { (key, label) ->
                        FilterChip(
                            selected = statusFilter == key,
                            onClick = { statusFilter = key },
                            label = { Text(label, fontSize = 12.sp) },
                            colors = FilterChipDefaults.filterChipColors(
                                selectedContainerColor = BrandColors.Primary,
                                selectedLabelColor = Color.White,
                                containerColor = BrandColors.Surface
                            )
                        )
                    }
                }
            }
        }

        if (filteredRecords.isEmpty()) {
            item {
                CleanCard(modifier = Modifier.fillMaxWidth()) {
                    Text(
                        text = "No attendance records match this filter for ${report.yearMonth}.",
                        color = BrandColors.TextMuted,
                        fontSize = 13.sp,
                        modifier = Modifier.padding(18.dp)
                    )
                }
            }
        } else {
            items(filteredRecords, key = { it.id }) { rec ->
                CleanCard(
                    modifier = Modifier.fillMaxWidth(),
                    onClick = { selectedDate = rec.date }
                ) {
                    Column(
                        modifier = Modifier.padding(14.dp),
                        verticalArrangement = Arrangement.spacedBy(6.dp)
                    ) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                Text(text = rec.date, fontWeight = FontWeight.Bold, fontSize = 14.sp, color = BrandColors.TextPrimary)
                                if (rec.isLate) {
                                    SmallTag("Late +${rec.lateMinutes}m", BrandColors.LateOrange, BrandColors.LateOrangeBg)
                                }
                            }
                            StatusPill(status = rec.status, compact = true)
                        }
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween
                        ) {
                            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                                Icon(Icons.Rounded.AccessTime, contentDescription = null, tint = BrandColors.TextMuted, modifier = Modifier.size(14.dp))
                                Text(
                                    text = "In: ${rec.checkInTime ?: "--"}  |  Out: ${rec.checkOutTime ?: "--"}  |  ${rec.formattedHours}",
                                    fontSize = 12.sp,
                                    color = BrandColors.TextSecondary
                                )
                            }
                            rec.distanceMeters?.let { dist ->
                                Row(verticalAlignment = Alignment.CenterVertically) {
                                    Icon(Icons.Rounded.LocationOn, contentDescription = null, tint = BrandColors.Primary, modifier = Modifier.size(13.dp))
                                    Text(
                                        text = if (dist < 1000) "${dist.roundToInt()}m" else String.format(Locale.US, "%.1fkm", dist / 1000.0),
                                        fontSize = 11.sp,
                                        color = BrandColors.Primary,
                                        fontWeight = FontWeight.SemiBold
                                    )
                                }
                            }
                        }
                        if (!rec.wfhReason.isNullOrBlank()) {
                            Text(
                                text = "WFH Reason: ${rec.wfhReason}",
                                fontSize = 12.sp,
                                color = BrandColors.TextSecondary
                            )
                        }
                        if (!rec.approvedByName.isNullOrBlank()) {
                            Text(
                                text = "By ${rec.approvedByName}: ${rec.approvalRemark ?: ""}",
                                fontSize = 11.sp,
                                color = BrandColors.TextMuted
                            )
                        }
                    }
                }
            }
        }

        item { Spacer(modifier = Modifier.height(16.dp)) }
    }

    // Admin Manual Override Dialog
    overrideDate?.let { targetDate ->
        val existing = report.records.firstOrNull { it.date == targetDate }
        var chosenStatus by remember(targetDate) { mutableStateOf(existing?.status ?: AttendanceStatus.PRESENT_OFFICE) }
        var checkIn by remember(targetDate) { mutableStateOf(existing?.checkInTime ?: "09:30") }
        var checkOut by remember(targetDate) { mutableStateOf(existing?.checkOutTime ?: "18:30") }
        var remark by remember(targetDate) { mutableStateOf(existing?.approvalRemark ?: "") }

        AlertDialog(
            onDismissRequest = { overrideDate = null },
            containerColor = BrandColors.Surface,
            title = {
                Text("Admin Attendance Override", fontWeight = FontWeight.Bold, fontSize = 17.sp)
            },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    Text(
                        text = "${report.user.fullName} • Date: $targetDate",
                        fontWeight = FontWeight.SemiBold,
                        fontSize = 13.sp,
                        color = BrandColors.Primary
                    )
                    Text("Select Status:", fontSize = 12.sp, color = BrandColors.TextSecondary)
                    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        listOf(
                            AttendanceStatus.PRESENT_OFFICE,
                            AttendanceStatus.PRESENT_WFH,
                            AttendanceStatus.HALF_DAY,
                            AttendanceStatus.ABSENT
                        ).chunked(2).forEach { pair ->
                            Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
                                pair.forEach { st ->
                                    val selected = chosenStatus == st
                                    Surface(
                                        modifier = Modifier
                                            .weight(1f)
                                            .clip(RoundedCornerShape(10.dp))
                                            .clickable { chosenStatus = st },
                                        color = if (selected) BrandColors.Primary else BrandColors.SurfaceVariant,
                                        shape = RoundedCornerShape(10.dp)
                                    ) {
                                        Text(
                                            text = st.label,
                                            color = if (selected) Color.White else BrandColors.TextPrimary,
                                            fontSize = 12.sp,
                                            fontWeight = FontWeight.SemiBold,
                                            modifier = Modifier.padding(vertical = 8.dp, horizontal = 8.dp)
                                        )
                                    }
                                }
                            }
                        }
                    }

                    if (chosenStatus != AttendanceStatus.ABSENT) {
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            OutlinedTextField(
                                value = checkIn,
                                onValueChange = { checkIn = it },
                                label = { Text("Check-In (HH:mm)") },
                                singleLine = true,
                                modifier = Modifier.weight(1f)
                            )
                            OutlinedTextField(
                                value = checkOut,
                                onValueChange = { checkOut = it },
                                label = { Text("Check-Out (HH:mm)") },
                                singleLine = true,
                                modifier = Modifier.weight(1f)
                            )
                        }
                    }
                    OutlinedTextField(
                        value = remark,
                        onValueChange = { remark = it },
                        label = { Text("Admin Remark") },
                        placeholder = { Text("Reason for manual update...") },
                        singleLine = true,
                        modifier = Modifier.fillMaxWidth()
                    )
                }
            },
            confirmButton = {
                Button(
                    onClick = {
                        onAdminManualOverride(targetDate, chosenStatus, checkIn, checkOut, remark)
                        overrideDate = null
                    },
                    colors = ButtonDefaults.buttonColors(containerColor = BrandColors.Primary)
                ) {
                    Text("Save Attendance")
                }
            },
            dismissButton = {
                TextButton(onClick = { overrideDate = null }) { Text("Cancel") }
            }
        )
    }
}

@Composable
private fun ProfileMetaChip(icon: androidx.compose.ui.graphics.vector.ImageVector, text: String) {
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(5.dp)) {
        Icon(imageVector = icon, contentDescription = null, tint = BrandColors.Primary, modifier = Modifier.size(14.dp))
        Text(text = text, fontSize = 11.sp, color = BrandColors.TextSecondary, fontWeight = FontWeight.Medium)
    }
}

@Composable
private fun DetailMetricTile(label: String, value: String, fg: Color, bg: Color, modifier: Modifier = Modifier) {
    Column(
        modifier = modifier
            .clip(RoundedCornerShape(10.dp))
            .background(bg)
            .padding(vertical = 8.dp, horizontal = 4.dp),
        horizontalAlignment = Alignment.CenterHorizontally
    ) {
        Text(text = value, fontWeight = FontWeight.Bold, fontSize = 15.sp, color = fg)
        Text(text = label, fontSize = 10.sp, color = fg.copy(alpha = 0.85f), fontWeight = FontWeight.Medium)
    }
}
