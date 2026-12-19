package com.pramod.attendpro.ui.components

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Description
import androidx.compose.material.icons.rounded.PictureAsPdf
import androidx.compose.material.icons.rounded.TableChart
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.OutlinedButton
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
import com.pramod.attendpro.data.model.User
import com.pramod.attendpro.data.model.UserRole
import com.pramod.attendpro.export.ExportCategoryType
import com.pramod.attendpro.export.ExportFilterRequest
import com.pramod.attendpro.export.StatusExportFilter
import com.pramod.attendpro.ui.theme.BrandColors

enum class ExportFormat {
    EXCEL_XLSX,
    PDF,
    CSV
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun ExportCenterDialog(
    yearMonth: String,
    users: List<User>,
    initialDepartment: String? = null,
    onDismiss: () -> Unit,
    onExport: (ExportFilterRequest, ExportFormat) -> Unit
) {
    val departments = remember(users) { users.map { it.department }.distinct().sorted() }

    var categoryType by remember {
        mutableStateOf(
            if (initialDepartment != null) ExportCategoryType.BY_DEPARTMENT else ExportCategoryType.ALL_COMPANY
        )
    }
    var selectedDept by remember { mutableStateOf(initialDepartment ?: departments.firstOrNull()) }
    var selectedRole by remember { mutableStateOf(UserRole.EMPLOYEE) }
    var selectedStatus by remember { mutableStateOf(StatusExportFilter.OFFICE_ONLY) }
    var selectedEmployeeId by remember { mutableStateOf(users.firstOrNull()?.id) }

    fun buildRequest(): ExportFilterRequest = ExportFilterRequest(
        yearMonth = yearMonth,
        categoryType = categoryType,
        department = if (categoryType == ExportCategoryType.BY_DEPARTMENT) selectedDept else null,
        role = if (categoryType == ExportCategoryType.BY_ROLE) selectedRole else null,
        statusFilter = if (categoryType == ExportCategoryType.BY_STATUS) selectedStatus else null,
        employeeId = if (categoryType == ExportCategoryType.SINGLE_EMPLOYEE) selectedEmployeeId else null
    )

    AlertDialog(
        onDismissRequest = onDismiss,
        containerColor = BrandColors.Surface,
        title = {
            Column {
                Text("Export Attendance Report", fontWeight = FontWeight.Bold, fontSize = 18.sp, color = BrandColors.TextPrimary)
                Text("Period: ${formatYearMonthLabel(yearMonth)} • Choose Category & Format", fontSize = 12.sp, color = BrandColors.TextSecondary)
            }
        },
        text = {
            Column(
                modifier = Modifier.verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.spacedBy(12.dp)
            ) {
                Text("1. Select Export Category:", fontWeight = FontWeight.Bold, fontSize = 13.sp, color = BrandColors.TextPrimary)

                FlowRow(
                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                    verticalArrangement = Arrangement.spacedBy(4.dp)
                ) {
                    ExportCategoryType.entries.forEach { cat ->
                        FilterChip(
                            selected = categoryType == cat,
                            onClick = { categoryType = cat },
                            label = { Text(cat.label, fontSize = 12.sp, fontWeight = FontWeight.SemiBold) },
                            colors = FilterChipDefaults.filterChipColors(
                                selectedContainerColor = BrandColors.Primary,
                                selectedLabelColor = Color.White,
                                containerColor = BrandColors.SurfaceVariant
                            )
                        )
                    }
                }

                // Sub-category options based on selected category type
                when (categoryType) {
                    ExportCategoryType.ALL_COMPANY -> {
                        Surface(
                            color = BrandColors.PrimaryLight,
                            shape = RoundedCornerShape(10.dp),
                            border = BorderStroke(1.dp, BrandColors.PrimaryBorder),
                            modifier = Modifier.fillMaxWidth()
                        ) {
                            Text(
                                text = "Includes all ${users.size} employees across every department & attendance status.",
                                fontSize = 12.sp,
                                color = BrandColors.PrimaryDark,
                                modifier = Modifier.padding(10.dp)
                            )
                        }
                    }

                    ExportCategoryType.BY_DEPARTMENT -> {
                        Text("2. Choose Department:", fontWeight = FontWeight.Bold, fontSize = 13.sp, color = BrandColors.TextPrimary)
                        FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                            departments.forEach { dept ->
                                FilterChip(
                                    selected = selectedDept == dept,
                                    onClick = { selectedDept = dept },
                                    label = { Text(dept, fontSize = 12.sp) },
                                    colors = FilterChipDefaults.filterChipColors(
                                        selectedContainerColor = BrandColors.Secondary,
                                        selectedLabelColor = Color.White,
                                        containerColor = BrandColors.SurfaceVariant
                                    )
                                )
                            }
                        }
                    }

                    ExportCategoryType.BY_ROLE -> {
                        Text("2. Choose Staff Role:", fontWeight = FontWeight.Bold, fontSize = 13.sp, color = BrandColors.TextPrimary)
                        Row(horizontalArrangement = Arrangement.spacedBy(6.dp), modifier = Modifier.fillMaxWidth()) {
                            UserRole.entries.forEach { role ->
                                val isSelected = selectedRole == role
                                Surface(
                                    modifier = Modifier
                                        .weight(1f)
                                        .clip(RoundedCornerShape(10.dp))
                                        .clickable { selectedRole = role },
                                    color = if (isSelected) BrandColors.Secondary else BrandColors.SurfaceVariant,
                                    shape = RoundedCornerShape(10.dp)
                                ) {
                                    Text(
                                        text = role.label,
                                        color = if (isSelected) Color.White else BrandColors.TextPrimary,
                                        fontWeight = FontWeight.Bold,
                                        fontSize = 12.sp,
                                        modifier = Modifier.padding(vertical = 8.dp, horizontal = 8.dp)
                                    )
                                }
                            }
                        }
                    }

                    ExportCategoryType.BY_STATUS -> {
                        Text("2. Choose Status Category:", fontWeight = FontWeight.Bold, fontSize = 13.sp, color = BrandColors.TextPrimary)
                        Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                            StatusExportFilter.entries.forEach { st ->
                                val isSelected = selectedStatus == st
                                Surface(
                                    modifier = Modifier
                                        .fillMaxWidth()
                                        .clip(RoundedCornerShape(10.dp))
                                        .clickable { selectedStatus = st },
                                    color = if (isSelected) BrandColors.PrimaryLight else BrandColors.SurfaceVariant.copy(alpha = 0.6f),
                                    border = BorderStroke(1.dp, if (isSelected) BrandColors.Primary else BrandColors.Border),
                                    shape = RoundedCornerShape(10.dp)
                                ) {
                                    Text(
                                        text = st.label,
                                        fontSize = 12.sp,
                                        fontWeight = if (isSelected) FontWeight.Bold else FontWeight.Medium,
                                        color = if (isSelected) BrandColors.PrimaryDark else BrandColors.TextPrimary,
                                        modifier = Modifier.padding(horizontal = 12.dp, vertical = 8.dp)
                                    )
                                }
                            }
                        }
                    }

                    ExportCategoryType.SINGLE_EMPLOYEE -> {
                        Text("2. Choose Employee:", fontWeight = FontWeight.Bold, fontSize = 13.sp, color = BrandColors.TextPrimary)
                        Column(verticalArrangement = Arrangement.spacedBy(5.dp)) {
                            users.forEach { emp ->
                                val isSelected = selectedEmployeeId == emp.id
                                Surface(
                                    modifier = Modifier
                                        .fillMaxWidth()
                                        .clip(RoundedCornerShape(10.dp))
                                        .clickable { selectedEmployeeId = emp.id },
                                    color = if (isSelected) BrandColors.PrimaryLight else BrandColors.SurfaceVariant.copy(alpha = 0.6f),
                                    border = BorderStroke(1.dp, if (isSelected) BrandColors.Primary else BrandColors.Border),
                                    shape = RoundedCornerShape(10.dp)
                                ) {
                                    Text(
                                        text = "${emp.fullName} (${emp.employeeCode} • ${emp.department})",
                                        fontSize = 12.sp,
                                        fontWeight = if (isSelected) FontWeight.Bold else FontWeight.Normal,
                                        color = if (isSelected) BrandColors.PrimaryDark else BrandColors.TextPrimary,
                                        modifier = Modifier.padding(horizontal = 10.dp, vertical = 7.dp)
                                    )
                                }
                            }
                        }
                    }
                }

                Spacer(modifier = Modifier.height(4.dp))
                Text("3. Download / Share Format:", fontWeight = FontWeight.Bold, fontSize = 13.sp, color = BrandColors.TextPrimary)

                Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
                    Button(
                        onClick = {
                            onExport(buildRequest(), ExportFormat.EXCEL_XLSX)
                            onDismiss()
                        },
                        modifier = Modifier.weight(1f).height(46.dp),
                        shape = RoundedCornerShape(10.dp),
                        colors = ButtonDefaults.buttonColors(containerColor = BrandColors.OfficeGreen)
                    ) {
                        Icon(Icons.Rounded.TableChart, contentDescription = "Excel", modifier = Modifier.size(18.dp))
                        Spacer(modifier = Modifier.width(5.dp))
                        Text("Excel (.xlsx)", fontWeight = FontWeight.Bold, fontSize = 12.sp, color = Color.White)
                    }
                    Button(
                        onClick = {
                            onExport(buildRequest(), ExportFormat.PDF)
                            onDismiss()
                        },
                        modifier = Modifier.weight(1f).height(46.dp),
                        shape = RoundedCornerShape(10.dp),
                        colors = ButtonDefaults.buttonColors(containerColor = BrandColors.DangerRed)
                    ) {
                        Icon(Icons.Rounded.PictureAsPdf, contentDescription = "PDF", modifier = Modifier.size(18.dp))
                        Spacer(modifier = Modifier.width(5.dp))
                        Text("PDF (.pdf)", fontWeight = FontWeight.Bold, fontSize = 12.sp, color = Color.White)
                    }
                }

                OutlinedButton(
                    onClick = {
                        onExport(buildRequest(), ExportFormat.CSV)
                        onDismiss()
                    },
                    modifier = Modifier.fillMaxWidth().height(42.dp),
                    shape = RoundedCornerShape(10.dp),
                    border = BorderStroke(1.dp, BrandColors.Primary)
                ) {
                    Icon(Icons.Rounded.Description, contentDescription = "CSV", tint = BrandColors.Primary, modifier = Modifier.size(16.dp))
                    Spacer(modifier = Modifier.width(6.dp))
                    Text("Also Export as CSV (.csv)", color = BrandColors.Primary, fontWeight = FontWeight.SemiBold, fontSize = 12.sp)
                }
            }
        },
        confirmButton = {},
        dismissButton = {
            TextButton(onClick = onDismiss) { Text("Close") }
        }
    )
}
