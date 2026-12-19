package com.pramod.attendpro.ui.screens

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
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
import androidx.compose.material.icons.rounded.ChevronRight
import androidx.compose.material.icons.rounded.CurrencyRupee
import androidx.compose.material.icons.rounded.Download
import androidx.compose.material.icons.rounded.PictureAsPdf
import androidx.compose.material.icons.rounded.Search
import androidx.compose.material.icons.rounded.TableChart
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.LinearProgressIndicator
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
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.pramod.attendpro.data.model.DepartmentStats
import com.pramod.attendpro.data.model.EmployeeMonthlyReport
import com.pramod.attendpro.data.model.User
import com.pramod.attendpro.ui.components.AttendanceDonutChart
import com.pramod.attendpro.ui.components.AvatarBadge
import com.pramod.attendpro.ui.components.CleanCard
import com.pramod.attendpro.ui.components.DepartmentAttendanceBars
import com.pramod.attendpro.ui.components.DonutSlice
import com.pramod.attendpro.ui.components.MonthSelectorBar
import com.pramod.attendpro.ui.components.SmallTag
import com.pramod.attendpro.ui.theme.BrandColors
import kotlin.math.roundToInt

@Composable
fun AnalyticsScreen(
    yearMonth: String,
    todayDate: String,
    allUsers: List<User>,
    reports: List<EmployeeMonthlyReport>,
    departmentStats: List<DepartmentStats>,
    onChangeMonth: (deltaMonths: Int) -> Unit,
    onOpenExportCenter: (initialDepartment: String?) -> Unit,
    onExportFromToExcel: (fromDate: String, toDate: String, employeeId: String?, search: String) -> Unit,
    onExportFromToPdf: (fromDate: String, toDate: String, employeeId: String?, search: String) -> Unit,
    onExportSalaryAdvanceExcel: () -> Unit,
    onExportSalaryAdvancePdf: () -> Unit,
    onEmployeeClick: (userId: String) -> Unit
) {
    var selectedDepartment by remember { mutableStateOf<String?>(null) }

    // From-To + Employee Wise Filter State (Matches OHC Monthly / From-To screen!)
    var fromDate by remember(yearMonth) { mutableStateOf("$yearMonth-01") }
    var toDate by remember(yearMonth, todayDate) { mutableStateOf(if (todayDate.startsWith(yearMonth)) todayDate else "$yearMonth-28") }
    var selectedEmpId by remember { mutableStateOf<String?>(null) }
    var searchEmpText by remember { mutableStateOf("") }
    var showEmpDropdown by remember { mutableStateOf(false) }

    val filteredReports = if (selectedDepartment == null) reports else reports.filter { it.user.department == selectedDepartment }

    val totalOffice = filteredReports.sumOf { it.officeDays }
    val totalWfh = filteredReports.sumOf { it.wfhApprovedDays }
    val totalHalf = filteredReports.sumOf { it.halfDays }
    val totalPending = filteredReports.sumOf { it.wfhPendingDays }
    val totalAbsent = filteredReports.sumOf { it.absentDays }
    val avgAttendance = filteredReports.map { it.attendancePercent }.takeIf { it.isNotEmpty() }?.average()?.roundToInt() ?: 0

    val slices = listOf(
        DonutSlice("Office Present", totalOffice, BrandColors.OfficeGreen),
        DonutSlice("WFH Approved", totalWfh, BrandColors.WfhBlue),
        DonutSlice("Half Day", totalHalf, BrandColors.HalfDayTeal),
        DonutSlice("WFH Pending", totalPending, BrandColors.PendingAmber),
        DonutSlice("Absent", totalAbsent, BrandColors.DangerRed)
    )

    LazyColumn(
        modifier = Modifier
            .fillMaxSize()
            .background(BrandColors.Background),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp)
    ) {
        // 1. Header + Category Export Center Button
        item {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Column(modifier = Modifier.weight(1f)) {
                    Text(
                        text = "Monthly / From-To Reports",
                        fontSize = 20.sp,
                        fontWeight = FontWeight.Bold,
                        color = BrandColors.TextPrimary
                    )
                    Text(
                        text = "Category-wise & Date-Range Excel / PDF Exports",
                        fontSize = 12.sp,
                        color = BrandColors.TextSecondary
                    )
                }
                Button(
                    onClick = { onOpenExportCenter(selectedDepartment) },
                    shape = RoundedCornerShape(10.dp),
                    colors = ButtonDefaults.buttonColors(containerColor = BrandColors.Primary),
                    contentPadding = PaddingValues(horizontal = 12.dp, vertical = 8.dp)
                ) {
                    Icon(Icons.Rounded.Download, contentDescription = "Categories", modifier = Modifier.size(16.dp))
                    Spacer(modifier = Modifier.width(5.dp))
                    Text("Categories", fontWeight = FontWeight.Bold, fontSize = 12.sp)
                }
            }
        }

        // 2. Month Selector + Quick Monthly & Salary Advance Export Buttons
        item {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                MonthSelectorBar(
                    yearMonth = yearMonth,
                    onPrevious = { onChangeMonth(-1) },
                    onNext = { onChangeMonth(1) }
                )

                Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
                    Button(
                        onClick = { onOpenExportCenter(selectedDepartment) },
                        modifier = Modifier.weight(1f).height(44.dp),
                        shape = RoundedCornerShape(10.dp),
                        colors = ButtonDefaults.buttonColors(containerColor = Color(0xFF7C3AED))
                    ) {
                        Icon(Icons.Rounded.TableChart, contentDescription = null, modifier = Modifier.size(16.dp))
                        Spacer(modifier = Modifier.width(5.dp))
                        Text("Monthly Excel/PDF", fontSize = 11.sp, fontWeight = FontWeight.Bold)
                    }
                    Button(
                        onClick = onExportSalaryAdvanceExcel,
                        modifier = Modifier.weight(1f).height(44.dp),
                        shape = RoundedCornerShape(10.dp),
                        colors = ButtonDefaults.buttonColors(containerColor = BrandColors.Secondary)
                    ) {
                        Icon(Icons.Rounded.CurrencyRupee, contentDescription = null, modifier = Modifier.size(16.dp))
                        Spacer(modifier = Modifier.width(4.dp))
                        Text("Advance Excel", fontSize = 11.sp, fontWeight = FontWeight.Bold)
                    }
                }
            }
        }

        // 3. FROM-TO + EMPLOYEE WISE Export Card (Matches Client Screenshot 4!)
        item {
            CleanCard(
                modifier = Modifier.fillMaxWidth(),
                containerColor = BrandColors.PendingAmberBg.copy(alpha = 0.5f),
                borderColor = BrandColors.PendingAmberBorder
            ) {
                Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    Text("FROM-TO + EMPLOYEE WISE EXPORT", fontWeight = FontWeight.Bold, fontSize = 14.sp, color = BrandColors.TextPrimary)
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        OutlinedTextField(
                            value = fromDate,
                            onValueChange = { fromDate = it },
                            label = { Text("From Date") },
                            singleLine = true,
                            modifier = Modifier.weight(1f),
                            colors = OutlinedTextFieldDefaults.colors(focusedContainerColor = Color.White, unfocusedContainerColor = Color.White)
                        )
                        OutlinedTextField(
                            value = toDate,
                            onValueChange = { toDate = it },
                            label = { Text("To Date") },
                            singleLine = true,
                            modifier = Modifier.weight(1f),
                            colors = OutlinedTextFieldDefaults.colors(focusedContainerColor = Color.White, unfocusedContainerColor = Color.White)
                        )
                    }

                    // Select Employee Picker
                    Surface(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(10.dp))
                            .clickable { showEmpDropdown = true },
                        color = Color.White,
                        border = BorderStroke(1.dp, BrandColors.BorderStrong),
                        shape = RoundedCornerShape(10.dp)
                    ) {
                        Column(modifier = Modifier.padding(12.dp)) {
                            Text("Select Employee (Tap to filter)", fontSize = 11.sp, color = BrandColors.TextMuted)
                            val chosenLabel = selectedEmpId?.let { id ->
                                allUsers.firstOrNull { it.id == id }?.let { "${it.employeeCode} - ${it.fullName}" }
                            } ?: "ALL EMPLOYEES"
                            Text(chosenLabel, fontWeight = FontWeight.Bold, fontSize = 14.sp, color = BrandColors.TextPrimary)
                        }
                    }

                    OutlinedTextField(
                        value = searchEmpText,
                        onValueChange = { searchEmpText = it },
                        label = { Text("Search Employee (Optional)") },
                        placeholder = { Text("Kumar / EMP101") },
                        leadingIcon = { Icon(Icons.Rounded.Search, contentDescription = null, modifier = Modifier.size(18.dp)) },
                        singleLine = true,
                        modifier = Modifier.fillMaxWidth(),
                        colors = OutlinedTextFieldDefaults.colors(focusedContainerColor = Color.White, unfocusedContainerColor = Color.White)
                    )

                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
                        Button(
                            onClick = { onExportFromToExcel(fromDate, toDate, selectedEmpId, searchEmpText) },
                            modifier = Modifier.weight(1f).height(44.dp),
                            shape = RoundedCornerShape(10.dp),
                            colors = ButtonDefaults.buttonColors(containerColor = BrandColors.OfficeGreen)
                        ) {
                            Icon(Icons.Rounded.TableChart, contentDescription = null, modifier = Modifier.size(16.dp))
                            Spacer(modifier = Modifier.width(5.dp))
                            Text("From-To Excel", fontWeight = FontWeight.Bold, fontSize = 12.sp)
                        }
                        Button(
                            onClick = { onExportFromToPdf(fromDate, toDate, selectedEmpId, searchEmpText) },
                            modifier = Modifier.weight(1f).height(44.dp),
                            shape = RoundedCornerShape(10.dp),
                            colors = ButtonDefaults.buttonColors(containerColor = BrandColors.DangerRed)
                        ) {
                            Icon(Icons.Rounded.PictureAsPdf, contentDescription = null, modifier = Modifier.size(16.dp))
                            Spacer(modifier = Modifier.width(5.dp))
                            Text("From-To PDF", fontWeight = FontWeight.Bold, fontSize = 12.sp)
                        }
                    }

                    TextButton(
                        onClick = onExportSalaryAdvancePdf,
                        modifier = Modifier.align(Alignment.End),
                        contentPadding = PaddingValues(0.dp)
                    ) {
                        Text("Download Salary Advance PDF →", fontSize = 12.sp, fontWeight = FontWeight.Bold, color = BrandColors.Primary)
                    }
                }
            }
        }

        // 4. Company Monthly Visual Donut Chart
        item {
            CleanCard(modifier = Modifier.fillMaxWidth()) {
                Column(modifier = Modifier.padding(16.dp)) {
                    Text(
                        text = if (selectedDepartment == null) "Company Monthly Distribution" else "$selectedDepartment Monthly Distribution",
                        fontWeight = FontWeight.Bold,
                        fontSize = 15.sp,
                        color = BrandColors.TextPrimary
                    )
                    Spacer(modifier = Modifier.height(14.dp))
                    AttendanceDonutChart(
                        slices = slices,
                        centerValue = "$avgAttendance%",
                        centerLabel = "Avg Rate"
                    )
                }
            }
        }

        // 5. Department Comparison Bars
        if (departmentStats.isNotEmpty()) {
            item {
                CleanCard(modifier = Modifier.fillMaxWidth()) {
                    Column(modifier = Modifier.padding(16.dp)) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Text("Department Performance", fontWeight = FontWeight.Bold, fontSize = 15.sp, color = BrandColors.TextPrimary)
                            if (selectedDepartment != null) {
                                Text(
                                    text = "Clear Filter",
                                    fontSize = 12.sp,
                                    fontWeight = FontWeight.Bold,
                                    color = BrandColors.Primary,
                                    modifier = Modifier.clickable { selectedDepartment = null }
                                )
                            } else {
                                Text("Tap dept to filter", fontSize = 11.sp, color = BrandColors.TextMuted)
                            }
                        }
                        Spacer(modifier = Modifier.height(12.dp))
                        DepartmentAttendanceBars(
                            stats = departmentStats,
                            onDepartmentClick = { dept -> selectedDepartment = if (selectedDepartment == dept) null else dept }
                        )
                    }
                }
            }
        }

        // 6. Detailed Employee Performance Cards (Clickable)
        item {
            Text(
                text = "Employee Attendance Summary (${filteredReports.size})",
                fontWeight = FontWeight.Bold,
                fontSize = 15.sp,
                color = BrandColors.TextPrimary
            )
        }

        items(filteredReports.sortedByDescending { it.attendancePercent }, key = { it.user.id }) { rep ->
            val rateInt = rep.attendancePercent.roundToInt()
            val rateColor = when {
                rateInt >= 85 -> BrandColors.OfficeGreen
                rateInt >= 70 -> BrandColors.WfhBlue
                else -> BrandColors.DangerRed
            }

            CleanCard(modifier = Modifier.fillMaxWidth(), onClick = { onEmployeeClick(rep.user.id) }) {
                Column(modifier = Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.SpaceBetween
                    ) {
                        Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.weight(1f)) {
                            AvatarBadge(initials = rep.user.initials, seed = rep.user.id, size = 40.dp)
                            Spacer(modifier = Modifier.width(10.dp))
                            Column {
                                Text(text = rep.user.fullName, fontWeight = FontWeight.Bold, fontSize = 14.sp, color = BrandColors.TextPrimary)
                                Text(text = "${rep.user.employeeCode} • ${rep.user.department}", fontSize = 12.sp, color = BrandColors.TextSecondary)
                            }
                        }
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Text(text = "$rateInt%", fontWeight = FontWeight.Bold, fontSize = 16.sp, color = rateColor)
                            Icon(Icons.Rounded.ChevronRight, contentDescription = null, tint = BrandColors.TextMuted, modifier = Modifier.size(18.dp))
                        }
                    }

                    LinearProgressIndicator(
                        progress = { (rep.attendancePercent / 100f).coerceIn(0f, 1f) },
                        modifier = Modifier.fillMaxWidth().height(6.dp).clip(RoundedCornerShape(50)),
                        color = rateColor,
                        trackColor = BrandColors.SurfaceVariant
                    )

                    Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                        SmallTag("Office: ${rep.officeDays}d", BrandColors.OfficeGreen, BrandColors.OfficeGreenBg)
                        SmallTag("WFH: ${rep.wfhApprovedDays}d", BrandColors.WfhBlue, BrandColors.WfhBlueBg)
                        SmallTag("Late: ${rep.lateDays}d", BrandColors.LateOrange, BrandColors.LateOrangeBg)
                        SmallTag("Avg: ${rep.averageHoursPerPresentDay}", BrandColors.Primary, BrandColors.PrimaryLight)
                    }
                }
            }
        }

        item { Spacer(modifier = Modifier.height(16.dp)) }
    }

    if (showEmpDropdown) {
        AlertDialog(
            onDismissRequest = { showEmpDropdown = false },
            containerColor = BrandColors.Surface,
            title = { Text("Select Employee", fontWeight = FontWeight.Bold) },
            text = {
                LazyColumn(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    item {
                        Surface(
                            modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(8.dp)).clickable {
                                selectedEmpId = null
                                showEmpDropdown = false
                            },
                            color = if (selectedEmpId == null) BrandColors.PrimaryLight else BrandColors.SurfaceVariant.copy(alpha = 0.5f)
                        ) {
                            Text("ALL EMPLOYEES", fontWeight = FontWeight.Bold, modifier = Modifier.padding(12.dp), fontSize = 13.sp)
                        }
                    }
                    items(allUsers, key = { it.id }) { u ->
                        Surface(
                            modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(8.dp)).clickable {
                                selectedEmpId = u.id
                                showEmpDropdown = false
                            },
                            color = if (selectedEmpId == u.id) BrandColors.PrimaryLight else BrandColors.SurfaceVariant.copy(alpha = 0.5f)
                        ) {
                            Text("${u.employeeCode} - ${u.fullName} (${u.department})", modifier = Modifier.padding(12.dp), fontSize = 13.sp)
                        }
                    }
                }
            },
            confirmButton = { TextButton(onClick = { showEmpDropdown = false }) { Text("Close") } }
        )
    }
}
