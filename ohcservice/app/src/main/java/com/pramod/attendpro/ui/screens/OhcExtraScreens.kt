package com.pramod.attendpro.ui.screens

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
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
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Add
import androidx.compose.material.icons.rounded.CalendarMonth
import androidx.compose.material.icons.rounded.Check
import androidx.compose.material.icons.rounded.ChevronLeft
import androidx.compose.material.icons.rounded.ChevronRight
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material.icons.rounded.CurrencyRupee
import androidx.compose.material.icons.rounded.Delete
import androidx.compose.material.icons.rounded.EditCalendar
import androidx.compose.material.icons.rounded.EventBusy
import androidx.compose.material.icons.rounded.HistoryToggleOff
import androidx.compose.material.icons.rounded.PictureAsPdf
import androidx.compose.material.icons.rounded.TableChart
import androidx.compose.material.icons.rounded.Weekend
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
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
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.pramod.attendpro.data.model.AttendanceRecord
import com.pramod.attendpro.data.model.AttendanceStatus
import com.pramod.attendpro.data.model.Holiday
import com.pramod.attendpro.data.model.LeaveRequest
import com.pramod.attendpro.data.model.MissedPunchRequest
import com.pramod.attendpro.data.model.RequestStatus
import com.pramod.attendpro.data.model.SalaryAdvanceRequest
import com.pramod.attendpro.data.model.User
import com.pramod.attendpro.data.model.UserRole
import com.pramod.attendpro.ui.components.AvatarBadge
import com.pramod.attendpro.ui.components.CleanCard
import com.pramod.attendpro.ui.components.SmallTag
import com.pramod.attendpro.ui.components.StatusPill
import com.pramod.attendpro.ui.theme.BrandColors
import java.text.SimpleDateFormat
import java.util.Calendar
import java.util.Locale
import kotlin.math.roundToInt

private fun shiftDateByDays(dateStr: String, deltaDays: Int): String {
    return try {
        val fmt = SimpleDateFormat("yyyy-MM-dd", Locale.US)
        val cal = Calendar.getInstance().apply {
            time = fmt.parse(dateStr)!!
            add(Calendar.DAY_OF_YEAR, deltaDays)
        }
        fmt.format(cal.time)
    } catch (_: Exception) {
        dateStr
    }
}

private fun dayOfWeekForDate(dateStr: String): String {
    return try {
        val inFmt = SimpleDateFormat("yyyy-MM-dd", Locale.US)
        val outFmt = SimpleDateFormat("EEEE", Locale.US)
        outFmt.format(inFmt.parse(dateStr)!!)
    } catch (_: Exception) {
        "-"
    }
}

@Composable
private fun RequestStatusBadge(status: RequestStatus) {
    val (fg, bg) = when (status) {
        RequestStatus.PENDING -> BrandColors.PendingAmber to BrandColors.PendingAmberBg
        RequestStatus.APPROVED -> BrandColors.OfficeGreen to BrandColors.OfficeGreenBg
        RequestStatus.PAID -> BrandColors.WfhBlue to BrandColors.WfhBlueBg
        RequestStatus.REJECTED -> BrandColors.DangerRed to BrandColors.DangerRedBg
    }
    SmallTag(text = status.label, fg = fg, bg = bg)
}

// ─── 1. DAILY ATTENDANCE TABLE + ADMIN ADD/CORRECT MISSED PUNCH ────────────
@Composable
fun DailyAttendanceScreen(
    selectedDate: String,
    activeUsers: List<User>,
    recordsByUser: Map<String, AttendanceRecord>,
    isAdmin: Boolean,
    onChangeDate: (String) -> Unit,
    onEmployeeClick: (String) -> Unit,
    onAdminCorrectPunch: (userId: String, date: String, status: AttendanceStatus, inTime: String, outTime: String, note: String) -> Unit
) {
    var chosenUserId by remember(activeUsers) { mutableStateOf(activeUsers.firstOrNull()?.id ?: "") }
    var inTimeText by remember { mutableStateOf("09:05") }
    var outTimeText by remember { mutableStateOf("18:00") }
    var noteText by remember { mutableStateOf("") }
    var chosenStatus by remember { mutableStateOf(AttendanceStatus.PRESENT_OFFICE) }
    var showUserPicker by remember { mutableStateOf(false) }

    val selectedUserObj = activeUsers.firstOrNull { it.id == chosenUserId }

    LazyColumn(
        modifier = Modifier
            .fillMaxSize()
            .background(BrandColors.Background),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp)
    ) {
        item {
            Column {
                Text("Daily Attendance Sheet", fontSize = 20.sp, fontWeight = FontWeight.Bold, color = BrandColors.TextPrimary)
                Text("View daily punch table & correct missed punches", fontSize = 12.sp, color = BrandColors.TextSecondary)
            }
        }

        // Date Switcher Bar
        item {
            CleanCard(modifier = Modifier.fillMaxWidth()) {
                Row(
                    modifier = Modifier.fillMaxWidth().padding(horizontal = 8.dp, vertical = 4.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween
                ) {
                    IconButton(onClick = { onChangeDate(shiftDateByDays(selectedDate, -1)) }) {
                        Icon(Icons.Rounded.ChevronLeft, contentDescription = "Previous Day", tint = BrandColors.Primary)
                    }
                    Column(horizontalAlignment = Alignment.CenterHorizontally) {
                        Text(text = selectedDate, fontWeight = FontWeight.Bold, fontSize = 15.sp, color = BrandColors.TextPrimary)
                        Text(text = dayOfWeekForDate(selectedDate), fontSize = 11.sp, color = BrandColors.Primary)
                    }
                    IconButton(onClick = { onChangeDate(shiftDateByDays(selectedDate, 1)) }) {
                        Icon(Icons.Rounded.ChevronRight, contentDescription = "Next Day", tint = BrandColors.Primary)
                    }
                }
            }
        }

        // Horizontal Scrollable Clean Table (Matches OHC Daily Attendance Table!)
        item {
            CleanCard(modifier = Modifier.fillMaxWidth()) {
                Column(modifier = Modifier.horizontalScroll(rememberScrollState())) {
                    // Header Row
                    Row(
                        modifier = Modifier
                            .background(BrandColors.Primary)
                            .padding(vertical = 11.dp, horizontal = 12.dp),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        TableCellHeader("ID", 72.dp)
                        TableCellHeader("Name", 124.dp)
                        TableCellHeader("IN", 64.dp)
                        TableCellHeader("OUT", 64.dp)
                        TableCellHeader("Hours", 68.dp)
                        TableCellHeader("Status", 118.dp)
                        TableCellHeader("Location / Verified", 130.dp)
                    }

                    activeUsers.forEachIndexed { idx, emp ->
                        val rec = recordsByUser[emp.id]
                        Row(
                            modifier = Modifier
                                .background(if (idx % 2 == 1) BrandColors.SurfaceVariant.copy(alpha = 0.45f) else Color.White)
                                .clickable { onEmployeeClick(emp.id) }
                                .padding(vertical = 10.dp, horizontal = 12.dp),
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Text(emp.employeeCode, modifier = Modifier.width(72.dp), fontSize = 12.sp, fontWeight = FontWeight.SemiBold, color = BrandColors.TextPrimary)
                            Text(emp.fullName, modifier = Modifier.width(124.dp), fontSize = 12.sp, fontWeight = FontWeight.Bold, color = BrandColors.PrimaryDark, maxLines = 1, overflow = TextOverflow.Ellipsis)
                            Text(rec?.checkInTime ?: "-", modifier = Modifier.width(64.dp), fontSize = 12.sp, color = BrandColors.TextPrimary)
                            Text(rec?.checkOutTime ?: "-", modifier = Modifier.width(64.dp), fontSize = 12.sp, color = BrandColors.TextPrimary)
                            Text(rec?.formattedHours ?: "-", modifier = Modifier.width(68.dp), fontSize = 12.sp, color = BrandColors.TextSecondary)
                            Box(modifier = Modifier.width(118.dp)) {
                                StatusPill(status = rec?.status ?: AttendanceStatus.ABSENT, compact = true)
                            }
                            val locText = when {
                                rec == null -> "-"
                                rec.distanceMeters != null -> {
                                    val d = if (rec.distanceMeters < 1000) "${rec.distanceMeters.roundToInt()}m" else String.format(Locale.US, "%.1fkm", rec.distanceMeters / 1000.0)
                                    val fp = if (rec.biometricVerified) " • FP✓" else ""
                                    "$d$fp"
                                }
                                else -> rec.workMode
                            }
                            Text(locText, modifier = Modifier.width(130.dp), fontSize = 11.sp, color = BrandColors.TextSecondary, maxLines = 1)
                        }
                        HorizontalDivider(color = BrandColors.Border.copy(alpha = 0.7f))
                    }
                }
            }
        }

        // Admin Only — Add / Correct Missed Punch Form (Matches Client Screenshot 5!)
        if (isAdmin && activeUsers.isNotEmpty()) {
            item {
                CleanCard(
                    modifier = Modifier.fillMaxWidth(),
                    containerColor = BrandColors.PendingAmberBg.copy(alpha = 0.55f),
                    borderColor = BrandColors.PendingAmberBorder
                ) {
                    Column(
                        modifier = Modifier.padding(16.dp),
                        verticalArrangement = Arrangement.spacedBy(10.dp)
                    ) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Icon(Icons.Rounded.EditCalendar, contentDescription = null, tint = BrandColors.PendingAmber, modifier = Modifier.size(20.dp))
                            Spacer(modifier = Modifier.width(8.dp))
                            Text("ADMIN ONLY — ADD / CORRECT MISSED PUNCH", fontWeight = FontWeight.Bold, fontSize = 14.sp, color = BrandColors.TextPrimary)
                        }

                        // Employee Picker Field
                        Surface(
                            modifier = Modifier
                                .fillMaxWidth()
                                .clip(RoundedCornerShape(10.dp))
                                .clickable { showUserPicker = true },
                            color = Color.White,
                            border = BorderStroke(1.dp, BrandColors.BorderStrong),
                            shape = RoundedCornerShape(10.dp)
                        ) {
                            Column(modifier = Modifier.padding(12.dp)) {
                                Text("Employee (Tap to choose)", fontSize = 11.sp, color = BrandColors.TextMuted)
                                Text(
                                    text = selectedUserObj?.let { "${it.employeeCode} - ${it.fullName}" } ?: "Select Employee",
                                    fontWeight = FontWeight.Bold,
                                    fontSize = 14.sp,
                                    color = BrandColors.TextPrimary
                                )
                            }
                        }

                        // Status Row
                        Row(horizontalArrangement = Arrangement.spacedBy(6.dp), modifier = Modifier.fillMaxWidth()) {
                            listOf(
                                AttendanceStatus.PRESENT_OFFICE to "Office",
                                AttendanceStatus.PRESENT_WFH to "WFH",
                                AttendanceStatus.HALF_DAY to "Half Day",
                                AttendanceStatus.ABSENT to "Absent"
                            ).forEach { (st, lbl) ->
                                val selected = chosenStatus == st
                                Surface(
                                    modifier = Modifier
                                        .weight(1f)
                                        .clip(RoundedCornerShape(8.dp))
                                        .clickable { chosenStatus = st },
                                    color = if (selected) BrandColors.Primary else Color.White,
                                    border = BorderStroke(1.dp, if (selected) BrandColors.Primary else BrandColors.Border),
                                    shape = RoundedCornerShape(8.dp)
                                ) {
                                    Text(
                                        text = lbl,
                                        color = if (selected) Color.White else BrandColors.TextPrimary,
                                        fontWeight = FontWeight.Bold,
                                        fontSize = 11.sp,
                                        modifier = Modifier.padding(vertical = 8.dp, horizontal = 6.dp)
                                    )
                                }
                            }
                        }

                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            OutlinedTextField(
                                value = inTimeText,
                                onValueChange = { inTimeText = it },
                                label = { Text("IN Time (09:05)") },
                                singleLine = true,
                                modifier = Modifier.weight(1f),
                                colors = OutlinedTextFieldDefaults.colors(focusedContainerColor = Color.White, unfocusedContainerColor = Color.White)
                            )
                            OutlinedTextField(
                                value = outTimeText,
                                onValueChange = { outTimeText = it },
                                label = { Text("OUT Time (18:00)") },
                                singleLine = true,
                                modifier = Modifier.weight(1f),
                                colors = OutlinedTextFieldDefaults.colors(focusedContainerColor = Color.White, unfocusedContainerColor = Color.White)
                            )
                        }

                        OutlinedTextField(
                            value = noteText,
                            onValueChange = { noteText = it },
                            label = { Text("Note") },
                            placeholder = { Text("Missed Punch Correction By Admin") },
                            singleLine = true,
                            modifier = Modifier.fillMaxWidth(),
                            colors = OutlinedTextFieldDefaults.colors(focusedContainerColor = Color.White, unfocusedContainerColor = Color.White)
                        )

                        Button(
                            onClick = {
                                if (chosenUserId.isNotBlank()) {
                                    onAdminCorrectPunch(
                                        chosenUserId,
                                        selectedDate,
                                        chosenStatus,
                                        inTimeText,
                                        outTimeText,
                                        noteText.ifBlank { "Missed Punch Correction By Admin" }
                                    )
                                    noteText = ""
                                }
                            },
                            modifier = Modifier.fillMaxWidth().height(46.dp),
                            shape = RoundedCornerShape(10.dp),
                            colors = ButtonDefaults.buttonColors(containerColor = BrandColors.PendingAmber)
                        ) {
                            Text("SAVE ATTENDANCE CORRECTION", fontWeight = FontWeight.Bold, color = Color.White)
                        }
                    }
                }
            }
        }
        item { Spacer(modifier = Modifier.height(16.dp)) }
    }

    if (showUserPicker) {
        AlertDialog(
            onDismissRequest = { showUserPicker = false },
            containerColor = BrandColors.Surface,
            title = { Text("Select Employee", fontWeight = FontWeight.Bold) },
            text = {
                LazyColumn(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    items(activeUsers, key = { it.id }) { u ->
                        Surface(
                            modifier = Modifier
                                .fillMaxWidth()
                                .clip(RoundedCornerShape(8.dp))
                                .clickable {
                                    chosenUserId = u.id
                                    showUserPicker = false
                                },
                            color = if (u.id == chosenUserId) BrandColors.PrimaryLight else BrandColors.SurfaceVariant.copy(alpha = 0.5f)
                        ) {
                            Text(
                                text = "${u.employeeCode} - ${u.fullName} (${u.department})",
                                modifier = Modifier.padding(12.dp),
                                fontWeight = FontWeight.SemiBold,
                                fontSize = 13.sp
                            )
                        }
                    }
                }
            },
            confirmButton = { TextButton(onClick = { showUserPicker = false }) { Text("Close") } }
        )
    }
}

@Composable
private fun TableCellHeader(text: String, width: androidx.compose.ui.unit.Dp) {
    Text(text = text, modifier = Modifier.width(width), color = Color.White, fontWeight = FontWeight.Bold, fontSize = 12.sp)
}

// ─── 2. HOLIDAY LIST SCREEN (OHC Style + 1-Tap Add All Sundays!) ────────────
@Composable
fun HolidaysScreen(
    holidays: List<Holiday>,
    currentYearMonth: String,
    todayDate: String,
    isAdmin: Boolean,
    onAddHoliday: (date: String, name: String) -> Unit,
    onAddAllSundays: (yearMonth: String) -> Unit,
    onDeleteHoliday: (id: String) -> Unit
) {
    var dateInput by remember { mutableStateOf(todayDate) }
    var nameInput by remember { mutableStateOf("") }

    LazyColumn(
        modifier = Modifier
            .fillMaxSize()
            .background(BrandColors.Background),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp)
    ) {
        item {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Icon(Icons.Rounded.CalendarMonth, contentDescription = null, tint = BrandColors.Primary, modifier = Modifier.size(24.dp))
                Spacer(modifier = Modifier.width(8.dp))
                Column {
                    Text("Holiday List", fontSize = 20.sp, fontWeight = FontWeight.Bold, color = BrandColors.TextPrimary)
                    Text("Company holidays & Sunday weekly offs (${holidays.size})", fontSize = 12.sp, color = BrandColors.TextSecondary)
                }
            }
        }

        if (isAdmin) {
            item {
                CleanCard(
                    modifier = Modifier.fillMaxWidth(),
                    containerColor = BrandColors.PendingAmberBg.copy(alpha = 0.5f),
                    borderColor = BrandColors.PendingAmberBorder
                ) {
                    Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                        OutlinedTextField(
                            value = dateInput,
                            onValueChange = { dateInput = it },
                            label = { Text("Holiday Date (YYYY-MM-DD)") },
                            singleLine = true,
                            modifier = Modifier.fillMaxWidth(),
                            colors = OutlinedTextFieldDefaults.colors(focusedContainerColor = Color.White, unfocusedContainerColor = Color.White)
                        )
                        OutlinedTextField(
                            value = nameInput,
                            onValueChange = { nameInput = it },
                            label = { Text("Holiday Name") },
                            placeholder = { Text("Pongal / Diwali / Independence Day") },
                            singleLine = true,
                            modifier = Modifier.fillMaxWidth(),
                            colors = OutlinedTextFieldDefaults.colors(focusedContainerColor = Color.White, unfocusedContainerColor = Color.White)
                        )
                        Button(
                            onClick = {
                                onAddHoliday(dateInput, nameInput)
                                nameInput = ""
                            },
                            modifier = Modifier.fillMaxWidth().height(46.dp),
                            shape = RoundedCornerShape(10.dp),
                            colors = ButtonDefaults.buttonColors(containerColor = BrandColors.PendingAmber)
                        ) {
                            Icon(Icons.Rounded.Add, contentDescription = null, modifier = Modifier.size(18.dp))
                            Spacer(modifier = Modifier.width(6.dp))
                            Text("ADD HOLIDAY", fontWeight = FontWeight.Bold, color = Color.White)
                        }
                        Button(
                            onClick = { onAddAllSundays(currentYearMonth) },
                            modifier = Modifier.fillMaxWidth().height(46.dp),
                            shape = RoundedCornerShape(10.dp),
                            colors = ButtonDefaults.buttonColors(containerColor = BrandColors.WfhBlue)
                        ) {
                            Icon(Icons.Rounded.Weekend, contentDescription = null, modifier = Modifier.size(18.dp))
                            Spacer(modifier = Modifier.width(6.dp))
                            Text("ADD ALL SUNDAYS OF THIS MONTH", fontWeight = FontWeight.Bold, color = Color.White, fontSize = 12.sp)
                        }
                    }
                }
            }
        }

        // Clean Holiday Table
        item {
            CleanCard(modifier = Modifier.fillMaxWidth()) {
                Column {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .background(BrandColors.Primary)
                            .padding(vertical = 10.dp, horizontal = 12.dp),
                        horizontalArrangement = Arrangement.SpaceBetween
                    ) {
                        Text("Date", color = Color.White, fontWeight = FontWeight.Bold, fontSize = 12.sp, modifier = Modifier.weight(1f))
                        Text("Day", color = Color.White, fontWeight = FontWeight.Bold, fontSize = 12.sp, modifier = Modifier.weight(0.9f))
                        Text("Holiday", color = Color.White, fontWeight = FontWeight.Bold, fontSize = 12.sp, modifier = Modifier.weight(1.3f))
                        if (isAdmin) {
                            Text("Action", color = Color.White, fontWeight = FontWeight.Bold, fontSize = 12.sp, modifier = Modifier.width(52.dp))
                        }
                    }
                    if (holidays.isEmpty()) {
                        Text("No holidays added yet.", modifier = Modifier.padding(16.dp), color = BrandColors.TextMuted, fontSize = 13.sp)
                    } else {
                        holidays.forEachIndexed { idx, h ->
                            Row(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .background(if (idx % 2 == 1) BrandColors.SurfaceVariant.copy(alpha = 0.45f) else Color.White)
                                    .padding(vertical = 10.dp, horizontal = 12.dp),
                                verticalAlignment = Alignment.CenterVertically
                            ) {
                                Text(h.date, fontSize = 12.sp, fontWeight = FontWeight.SemiBold, color = BrandColors.TextPrimary, modifier = Modifier.weight(1f))
                                Text(dayOfWeekForDate(h.date).take(9), fontSize = 12.sp, color = BrandColors.TextSecondary, modifier = Modifier.weight(0.9f))
                                Text(h.name, fontSize = 12.sp, fontWeight = FontWeight.Bold, color = BrandColors.PrimaryDark, modifier = Modifier.weight(1.3f))
                                if (isAdmin) {
                                    IconButton(onClick = { onDeleteHoliday(h.id) }, modifier = Modifier.size(34.dp)) {
                                        Icon(Icons.Rounded.Delete, contentDescription = "Delete", tint = BrandColors.DangerRed, modifier = Modifier.size(18.dp))
                                    }
                                }
                            }
                            HorizontalDivider(color = BrandColors.Border.copy(alpha = 0.6f))
                        }
                    }
                }
            }
        }
        item { Spacer(modifier = Modifier.height(16.dp)) }
    }
}

// ─── 3. LEAVE REQUESTS SCREEN ──────────────────────────────────────────────
@Composable
fun LeaveRequestsScreen(
    currentUser: User,
    todayDate: String,
    requests: List<Pair<LeaveRequest, User>>,
    onApplyLeave: (fromDate: String, toDate: String, leaveType: String, reason: String) -> Unit,
    onDecideLeave: (requestId: String, approve: Boolean, remark: String) -> Unit
) {
    val canApprove = currentUser.role == UserRole.ADMIN || currentUser.role == UserRole.MANAGER
    var showApplyDialog by remember { mutableStateOf(false) }
    var filterTab by remember { mutableStateOf("ALL") }

    val filtered = when (filterTab) {
        "PENDING" -> requests.filter { it.first.status == RequestStatus.PENDING }
        "APPROVED" -> requests.filter { it.first.status == RequestStatus.APPROVED }
        else -> requests
    }

    LazyColumn(
        modifier = Modifier.fillMaxSize().background(BrandColors.Background),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        item {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Column(modifier = Modifier.weight(1f)) {
                    Text("Leave Requests", fontSize = 20.sp, fontWeight = FontWeight.Bold, color = BrandColors.TextPrimary)
                    Text("Apply & manage employee leaves", fontSize = 12.sp, color = BrandColors.TextSecondary)
                }
                Button(
                    onClick = { showApplyDialog = true },
                    shape = RoundedCornerShape(10.dp),
                    colors = ButtonDefaults.buttonColors(containerColor = BrandColors.Primary)
                ) {
                    Icon(Icons.Rounded.Add, contentDescription = null, modifier = Modifier.size(17.dp))
                    Spacer(modifier = Modifier.width(4.dp))
                    Text("Apply Leave", fontSize = 12.sp, fontWeight = FontWeight.Bold)
                }
            }
        }

        item {
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                listOf("ALL" to "All (${requests.size})", "PENDING" to "Pending (${requests.count { it.first.status == RequestStatus.PENDING }})", "APPROVED" to "Approved").forEach { (k, l) ->
                    FilterChip(
                        selected = filterTab == k,
                        onClick = { filterTab = k },
                        label = { Text(l, fontSize = 12.sp) },
                        colors = FilterChipDefaults.filterChipColors(selectedContainerColor = BrandColors.Primary, selectedLabelColor = Color.White, containerColor = BrandColors.Surface)
                    )
                }
            }
        }

        if (filtered.isEmpty()) {
            item {
                CleanCard(modifier = Modifier.fillMaxWidth()) {
                    Column(modifier = Modifier.fillMaxWidth().padding(24.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                        Icon(Icons.Rounded.EventBusy, contentDescription = null, tint = BrandColors.TextMuted, modifier = Modifier.size(36.dp))
                        Spacer(modifier = Modifier.height(6.dp))
                        Text("No leave requests found.", color = BrandColors.TextSecondary, fontSize = 13.sp)
                    }
                }
            }
        } else {
            items(filtered, key = { it.first.id }) { (req, emp) ->
                CleanCard(
                    modifier = Modifier.fillMaxWidth(),
                    borderColor = if (req.status == RequestStatus.PENDING) BrandColors.PendingAmberBorder else BrandColors.Border
                ) {
                    Column(modifier = Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                            Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.weight(1f)) {
                                AvatarBadge(emp.initials, emp.id, 38.dp)
                                Spacer(modifier = Modifier.width(10.dp))
                                Column {
                                    Text("${emp.fullName} (${emp.employeeCode})", fontWeight = FontWeight.Bold, fontSize = 14.sp)
                                    Text("${req.leaveType} • ${req.fromDate} to ${req.toDate}", fontSize = 12.sp, color = BrandColors.Primary)
                                }
                            }
                            RequestStatusBadge(req.status)
                        }
                        Text("Reason: ${req.reason}", fontSize = 12.sp, color = BrandColors.TextSecondary)
                        if (!req.reviewedByName.isNullOrBlank()) {
                            Text("Reviewed by ${req.reviewedByName}: ${req.reviewRemark ?: ""}", fontSize = 11.sp, color = BrandColors.TextMuted)
                        }
                        if (canApprove && req.status == RequestStatus.PENDING) {
                            Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
                                OutlinedButton(
                                    onClick = { onDecideLeave(req.id, false, "Rejected") },
                                    modifier = Modifier.weight(1f),
                                    shape = RoundedCornerShape(10.dp),
                                    border = BorderStroke(1.dp, BrandColors.DangerRed)
                                ) {
                                    Icon(Icons.Rounded.Close, contentDescription = null, tint = BrandColors.DangerRed, modifier = Modifier.size(16.dp))
                                    Spacer(modifier = Modifier.width(4.dp))
                                    Text("Reject", color = BrandColors.DangerRed, fontWeight = FontWeight.Bold, fontSize = 12.sp)
                                }
                                Button(
                                    onClick = { onDecideLeave(req.id, true, "Leave Approved") },
                                    modifier = Modifier.weight(1f),
                                    shape = RoundedCornerShape(10.dp),
                                    colors = ButtonDefaults.buttonColors(containerColor = BrandColors.OfficeGreen)
                                ) {
                                    Icon(Icons.Rounded.Check, contentDescription = null, modifier = Modifier.size(16.dp))
                                    Spacer(modifier = Modifier.width(4.dp))
                                    Text("Approve", fontWeight = FontWeight.Bold, fontSize = 12.sp)
                                }
                            }
                        }
                    }
                }
            }
        }
        item { Spacer(modifier = Modifier.height(16.dp)) }
    }

    if (showApplyDialog) {
        var fromD by remember { mutableStateOf(todayDate) }
        var toD by remember { mutableStateOf(todayDate) }
        var type by remember { mutableStateOf("Casual Leave") }
        var reason by remember { mutableStateOf("") }

        AlertDialog(
            onDismissRequest = { showApplyDialog = false },
            containerColor = BrandColors.Surface,
            title = { Text("Apply for Leave", fontWeight = FontWeight.Bold) },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        OutlinedTextField(value = fromD, onValueChange = { fromD = it }, label = { Text("From Date") }, singleLine = true, modifier = Modifier.weight(1f))
                        OutlinedTextField(value = toD, onValueChange = { toD = it }, label = { Text("To Date") }, singleLine = true, modifier = Modifier.weight(1f))
                    }
                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        listOf("Casual Leave", "Sick Leave", "Earned Leave").forEach { t ->
                            FilterChip(selected = type == t, onClick = { type = t }, label = { Text(t.substringBefore(" "), fontSize = 11.sp) })
                        }
                    }
                    OutlinedTextField(value = reason, onValueChange = { reason = it }, label = { Text("Leave Reason *") }, minLines = 2, modifier = Modifier.fillMaxWidth())
                }
            },
            confirmButton = {
                Button(onClick = {
                    onApplyLeave(fromD, toD, type, reason)
                    showApplyDialog = false
                }) { Text("Submit Leave") }
            },
            dismissButton = { TextButton(onClick = { showApplyDialog = false }) { Text("Cancel") } }
        )
    }
}

// ─── 4. SALARY ADVANCE SCREEN (With Excel & PDF Export!) ───────────────────
@Composable
fun SalaryAdvanceScreen(
    currentUser: User,
    requests: List<Pair<SalaryAdvanceRequest, User>>,
    onRequestAdvance: (amount: Double, reason: String) -> Unit,
    onDecideAdvance: (requestId: String, status: RequestStatus, remark: String) -> Unit,
    onExportAdvanceExcel: () -> Unit,
    onExportAdvancePdf: () -> Unit
) {
    val isAdmin = currentUser.role == UserRole.ADMIN
    var showRequestDialog by remember { mutableStateOf(false) }

    val totalApprovedAmt = requests.filter { it.first.status == RequestStatus.APPROVED || it.first.status == RequestStatus.PAID }.sumOf { it.first.amount }

    LazyColumn(
        modifier = Modifier.fillMaxSize().background(BrandColors.Background),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        item {
            Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                Column(modifier = Modifier.weight(1f)) {
                    Text("Salary Advance", fontSize = 20.sp, fontWeight = FontWeight.Bold, color = BrandColors.TextPrimary)
                    Text("Total Approved: ₹${totalApprovedAmt.roundToInt()}", fontSize = 12.sp, color = BrandColors.Secondary, fontWeight = FontWeight.SemiBold)
                }
                Button(
                    onClick = { showRequestDialog = true },
                    shape = RoundedCornerShape(10.dp),
                    colors = ButtonDefaults.buttonColors(containerColor = BrandColors.Primary)
                ) {
                    Icon(Icons.Rounded.Add, contentDescription = null, modifier = Modifier.size(17.dp))
                    Spacer(modifier = Modifier.width(4.dp))
                    Text("Request", fontSize = 12.sp, fontWeight = FontWeight.Bold)
                }
            }
        }

        if (isAdmin) {
            item {
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
                    Button(
                        onClick = onExportAdvanceExcel,
                        modifier = Modifier.weight(1f).height(42.dp),
                        shape = RoundedCornerShape(10.dp),
                        colors = ButtonDefaults.buttonColors(containerColor = BrandColors.OfficeGreen)
                    ) {
                        Icon(Icons.Rounded.TableChart, contentDescription = null, modifier = Modifier.size(16.dp))
                        Spacer(modifier = Modifier.width(5.dp))
                        Text("Advance Excel", fontSize = 12.sp, fontWeight = FontWeight.Bold)
                    }
                    Button(
                        onClick = onExportAdvancePdf,
                        modifier = Modifier.weight(1f).height(42.dp),
                        shape = RoundedCornerShape(10.dp),
                        colors = ButtonDefaults.buttonColors(containerColor = BrandColors.DangerRed)
                    ) {
                        Icon(Icons.Rounded.PictureAsPdf, contentDescription = null, modifier = Modifier.size(16.dp))
                        Spacer(modifier = Modifier.width(5.dp))
                        Text("Advance PDF", fontSize = 12.sp, fontWeight = FontWeight.Bold)
                    }
                }
            }
        }

        if (requests.isEmpty()) {
            item {
                CleanCard(modifier = Modifier.fillMaxWidth()) {
                    Column(modifier = Modifier.fillMaxWidth().padding(24.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                        Icon(Icons.Rounded.CurrencyRupee, contentDescription = null, tint = BrandColors.TextMuted, modifier = Modifier.size(36.dp))
                        Spacer(modifier = Modifier.height(6.dp))
                        Text("No salary advance requests yet.", color = BrandColors.TextSecondary, fontSize = 13.sp)
                    }
                }
            }
        } else {
            items(requests, key = { it.first.id }) { (req, emp) ->
                CleanCard(
                    modifier = Modifier.fillMaxWidth(),
                    borderColor = if (req.status == RequestStatus.PENDING) BrandColors.PendingAmberBorder else BrandColors.Border
                ) {
                    Column(modifier = Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                            Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.weight(1f)) {
                                AvatarBadge(emp.initials, emp.id, 38.dp)
                                Spacer(modifier = Modifier.width(10.dp))
                                Column {
                                    Text("${emp.fullName} (${emp.employeeCode})", fontWeight = FontWeight.Bold, fontSize = 14.sp)
                                    Text("₹${req.amount.roundToInt()} • ${req.requestDate}", fontSize = 13.sp, fontWeight = FontWeight.Bold, color = BrandColors.Secondary)
                                }
                            }
                            RequestStatusBadge(req.status)
                        }
                        Text("Reason: ${req.reason}", fontSize = 12.sp, color = BrandColors.TextSecondary)
                        if (!req.reviewedByName.isNullOrBlank()) {
                            Text("By ${req.reviewedByName}: ${req.reviewRemark ?: ""}", fontSize = 11.sp, color = BrandColors.TextMuted)
                        }
                        if (isAdmin && req.status == RequestStatus.PENDING) {
                            Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
                                OutlinedButton(
                                    onClick = { onDecideAdvance(req.id, RequestStatus.REJECTED, "Rejected by Admin") },
                                    modifier = Modifier.weight(1f),
                                    shape = RoundedCornerShape(10.dp),
                                    border = BorderStroke(1.dp, BrandColors.DangerRed)
                                ) { Text("Reject", color = BrandColors.DangerRed, fontWeight = FontWeight.Bold, fontSize = 12.sp) }
                                Button(
                                    onClick = { onDecideAdvance(req.id, RequestStatus.APPROVED, "Approved by Admin") },
                                    modifier = Modifier.weight(1f),
                                    shape = RoundedCornerShape(10.dp),
                                    colors = ButtonDefaults.buttonColors(containerColor = BrandColors.OfficeGreen)
                                ) { Text("Approve", fontWeight = FontWeight.Bold, fontSize = 12.sp) }
                            }
                        } else if (isAdmin && req.status == RequestStatus.APPROVED) {
                            Button(
                                onClick = { onDecideAdvance(req.id, RequestStatus.PAID, "Paid & settled") },
                                modifier = Modifier.fillMaxWidth(),
                                shape = RoundedCornerShape(10.dp),
                                colors = ButtonDefaults.buttonColors(containerColor = BrandColors.WfhBlue)
                            ) { Text("Mark as Paid", fontWeight = FontWeight.Bold, fontSize = 12.sp) }
                        }
                    }
                }
            }
        }
        item { Spacer(modifier = Modifier.height(16.dp)) }
    }

    if (showRequestDialog) {
        var amountStr by remember { mutableStateOf("") }
        var reason by remember { mutableStateOf("") }
        AlertDialog(
            onDismissRequest = { showRequestDialog = false },
            containerColor = BrandColors.Surface,
            title = { Text("Request Salary Advance", fontWeight = FontWeight.Bold) },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedTextField(value = amountStr, onValueChange = { amountStr = it }, label = { Text("Amount (₹) *") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                    OutlinedTextField(value = reason, onValueChange = { reason = it }, label = { Text("Reason *") }, minLines = 2, modifier = Modifier.fillMaxWidth())
                }
            },
            confirmButton = {
                Button(onClick = {
                    onRequestAdvance(amountStr.toDoubleOrNull() ?: 0.0, reason)
                    showRequestDialog = false
                }) { Text("Submit Request") }
            },
            dismissButton = { TextButton(onClick = { showRequestDialog = false }) { Text("Cancel") } }
        )
    }
}

// ─── 5. MISSED PUNCH REQUESTS SCREEN ───────────────────────────────────────
@Composable
fun MissedPunchScreen(
    currentUser: User,
    todayDate: String,
    requests: List<Pair<MissedPunchRequest, User>>,
    onSubmitMissedPunch: (date: String, inTime: String, outTime: String, reason: String) -> Unit,
    onDecideMissedPunch: (requestId: String, approve: Boolean, remark: String) -> Unit
) {
    val canApprove = currentUser.role == UserRole.ADMIN || currentUser.role == UserRole.MANAGER
    var showAddDialog by remember { mutableStateOf(false) }

    LazyColumn(
        modifier = Modifier.fillMaxSize().background(BrandColors.Background),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        item {
            Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                Column(modifier = Modifier.weight(1f)) {
                    Text("Missed Punch Requests", fontSize = 20.sp, fontWeight = FontWeight.Bold, color = BrandColors.TextPrimary)
                    Text("Approving auto-updates employee's attendance log", fontSize = 12.sp, color = BrandColors.TextSecondary)
                }
                Button(
                    onClick = { showAddDialog = true },
                    shape = RoundedCornerShape(10.dp),
                    colors = ButtonDefaults.buttonColors(containerColor = BrandColors.Primary)
                ) {
                    Icon(Icons.Rounded.Add, contentDescription = null, modifier = Modifier.size(17.dp))
                    Spacer(modifier = Modifier.width(4.dp))
                    Text("Report", fontSize = 12.sp, fontWeight = FontWeight.Bold)
                }
            }
        }

        if (requests.isEmpty()) {
            item {
                CleanCard(modifier = Modifier.fillMaxWidth()) {
                    Column(modifier = Modifier.fillMaxWidth().padding(24.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                        Icon(Icons.Rounded.HistoryToggleOff, contentDescription = null, tint = BrandColors.TextMuted, modifier = Modifier.size(36.dp))
                        Spacer(modifier = Modifier.height(6.dp))
                        Text("No missed punch requests pending.", color = BrandColors.TextSecondary, fontSize = 13.sp)
                    }
                }
            }
        } else {
            items(requests, key = { it.first.id }) { (req, emp) ->
                CleanCard(
                    modifier = Modifier.fillMaxWidth(),
                    borderColor = if (req.status == RequestStatus.PENDING) BrandColors.PendingAmberBorder else BrandColors.Border
                ) {
                    Column(modifier = Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                            Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.weight(1f)) {
                                AvatarBadge(emp.initials, emp.id, 38.dp)
                                Spacer(modifier = Modifier.width(10.dp))
                                Column {
                                    Text("${emp.fullName} (${emp.employeeCode})", fontWeight = FontWeight.Bold, fontSize = 14.sp)
                                    Text("${req.date} • IN ${req.requestedInTime} → OUT ${req.requestedOutTime}", fontSize = 12.sp, color = BrandColors.Primary, fontWeight = FontWeight.SemiBold)
                                }
                            }
                            RequestStatusBadge(req.status)
                        }
                        Text("Reason: ${req.reason}", fontSize = 12.sp, color = BrandColors.TextSecondary)
                        if (!req.reviewedByName.isNullOrBlank()) {
                            Text("By ${req.reviewedByName}: ${req.reviewRemark ?: ""}", fontSize = 11.sp, color = BrandColors.TextMuted)
                        }
                        if (canApprove && req.status == RequestStatus.PENDING) {
                            Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
                                OutlinedButton(
                                    onClick = { onDecideMissedPunch(req.id, false, "Rejected") },
                                    modifier = Modifier.weight(1f),
                                    shape = RoundedCornerShape(10.dp),
                                    border = BorderStroke(1.dp, BrandColors.DangerRed)
                                ) { Text("Reject", color = BrandColors.DangerRed, fontWeight = FontWeight.Bold, fontSize = 12.sp) }
                                Button(
                                    onClick = { onDecideMissedPunch(req.id, true, "Missed punch approved & updated") },
                                    modifier = Modifier.weight(1f),
                                    shape = RoundedCornerShape(10.dp),
                                    colors = ButtonDefaults.buttonColors(containerColor = BrandColors.OfficeGreen)
                                ) { Text("Approve & Fix", fontWeight = FontWeight.Bold, fontSize = 12.sp) }
                            }
                        }
                    }
                }
            }
        }
        item { Spacer(modifier = Modifier.height(16.dp)) }
    }

    if (showAddDialog) {
        var dateStr by remember { mutableStateOf(todayDate) }
        var inStr by remember { mutableStateOf("09:30") }
        var outStr by remember { mutableStateOf("18:30") }
        var reason by remember { mutableStateOf("") }
        AlertDialog(
            onDismissRequest = { showAddDialog = false },
            containerColor = BrandColors.Surface,
            title = { Text("Report Missed Punch", fontWeight = FontWeight.Bold) },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedTextField(value = dateStr, onValueChange = { dateStr = it }, label = { Text("Date (YYYY-MM-DD)") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        OutlinedTextField(value = inStr, onValueChange = { inStr = it }, label = { Text("IN (HH:mm)") }, singleLine = true, modifier = Modifier.weight(1f))
                        OutlinedTextField(value = outStr, onValueChange = { outStr = it }, label = { Text("OUT (HH:mm)") }, singleLine = true, modifier = Modifier.weight(1f))
                    }
                    OutlinedTextField(value = reason, onValueChange = { reason = it }, label = { Text("Reason *") }, minLines = 2, modifier = Modifier.fillMaxWidth())
                }
            },
            confirmButton = {
                Button(onClick = {
                    onSubmitMissedPunch(dateStr, inStr, outStr, reason)
                    showAddDialog = false
                }) { Text("Submit Request") }
            },
            dismissButton = { TextButton(onClick = { showAddDialog = false }) { Text("Cancel") } }
        )
    }
}
