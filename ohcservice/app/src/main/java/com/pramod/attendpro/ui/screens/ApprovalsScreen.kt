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
import androidx.compose.material.icons.rounded.Check
import androidx.compose.material.icons.rounded.CheckCircle
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material.icons.rounded.HomeWork
import androidx.compose.material.icons.rounded.LocationOn
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.OutlinedButton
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
import com.pramod.attendpro.data.model.User
import com.pramod.attendpro.ui.components.AvatarBadge
import com.pramod.attendpro.ui.components.CleanCard
import com.pramod.attendpro.ui.components.StatusPill
import com.pramod.attendpro.ui.theme.BrandColors
import java.util.Locale

@Composable
fun ApprovalsScreen(
    requests: List<Pair<AttendanceRecord, User>>,
    isAdminView: Boolean,
    onApproveOrReject: (recordId: String, approve: Boolean, remark: String) -> Unit,
    onEmployeeClick: (userId: String) -> Unit
) {
    var selectedTab by remember { mutableStateOf("PENDING") }
    var pendingDecision by remember { mutableStateOf<Triple<AttendanceRecord, User, Boolean>?>(null) }
    var decisionRemark by remember { mutableStateOf("") }

    val pendingCount = requests.count { it.first.status == AttendanceStatus.WFH_PENDING }
    val approvedCount = requests.count { it.first.status == AttendanceStatus.PRESENT_WFH }
    val rejectedCount = requests.count { it.first.status == AttendanceStatus.WFH_REJECTED }

    val filtered = when (selectedTab) {
        "PENDING" -> requests.filter { it.first.status == AttendanceStatus.WFH_PENDING }
        "APPROVED" -> requests.filter { it.first.status == AttendanceStatus.PRESENT_WFH }
        "REJECTED" -> requests.filter { it.first.status == AttendanceStatus.WFH_REJECTED }
        else -> requests
    }

    LazyColumn(
        modifier = Modifier
            .fillMaxSize()
            .background(BrandColors.Background),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        item {
            Column {
                Text(
                    text = "WFH Approval Center",
                    fontSize = 20.sp,
                    fontWeight = FontWeight.Bold,
                    color = BrandColors.TextPrimary
                )
                Text(
                    text = if (isAdminView) {
                        "Admin Power: Review and approve/reject all company WFH requests"
                    } else {
                        "Employees requesting Work From Home become Present only after your approval"
                    },
                    fontSize = 12.sp,
                    color = BrandColors.TextSecondary
                )
            }
        }

        // Filter Chips
        item {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                listOf(
                    "PENDING" to "Pending ($pendingCount)",
                    "APPROVED" to "Approved ($approvedCount)",
                    "REJECTED" to "Rejected ($rejectedCount)"
                ).forEach { (key, label) ->
                    FilterChip(
                        selected = selectedTab == key,
                        onClick = { selectedTab = key },
                        label = { Text(label, fontSize = 12.sp, fontWeight = FontWeight.SemiBold) },
                        colors = FilterChipDefaults.filterChipColors(
                            selectedContainerColor = BrandColors.Primary,
                            selectedLabelColor = Color.White,
                            containerColor = BrandColors.Surface
                        )
                    )
                }
            }
        }

        if (filtered.isEmpty()) {
            item {
                CleanCard(modifier = Modifier.fillMaxWidth()) {
                    Column(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(28.dp),
                        horizontalAlignment = Alignment.CenterHorizontally
                    ) {
                        Icon(
                            imageVector = Icons.Rounded.CheckCircle,
                            contentDescription = null,
                            tint = BrandColors.OfficeGreen,
                            modifier = Modifier.size(44.dp)
                        )
                        Spacer(modifier = Modifier.height(10.dp))
                        Text(
                            text = if (selectedTab == "PENDING") "All Caught Up!" else "No Requests Here",
                            fontWeight = FontWeight.Bold,
                            fontSize = 16.sp,
                            color = BrandColors.TextPrimary
                        )
                        Text(
                            text = if (selectedTab == "PENDING") "There are no pending Work From Home requests awaiting approval." else "Switch tabs to inspect other WFH decisions.",
                            fontSize = 13.sp,
                            color = BrandColors.TextSecondary
                        )
                    }
                }
            }
        } else {
            items(filtered, key = { it.first.id }) { (rec, emp) ->
                CleanCard(
                    modifier = Modifier.fillMaxWidth(),
                    borderColor = if (rec.status == AttendanceStatus.WFH_PENDING) BrandColors.PendingAmberBorder else BrandColors.Border
                ) {
                    Column(
                        modifier = Modifier.padding(16.dp),
                        verticalArrangement = Arrangement.spacedBy(10.dp)
                    ) {
                        // Clickable Employee Header
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .clip(RoundedCornerShape(10.dp))
                                .clickable { onEmployeeClick(emp.id) },
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.SpaceBetween
                        ) {
                            Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.weight(1f)) {
                                AvatarBadge(initials = emp.initials, seed = emp.id, size = 42.dp)
                                Spacer(modifier = Modifier.width(10.dp))
                                Column {
                                    Text(text = emp.fullName, fontWeight = FontWeight.Bold, fontSize = 15.sp, color = BrandColors.TextPrimary)
                                    Text(
                                        text = "${emp.designation} • ${emp.department}",
                                        fontSize = 12.sp,
                                        color = BrandColors.TextSecondary
                                    )
                                }
                            }
                            StatusPill(status = rec.status, compact = true)
                        }

                        // WFH Details Box
                        Surface(
                            color = BrandColors.SurfaceVariant.copy(alpha = 0.65f),
                            shape = RoundedCornerShape(10.dp),
                            modifier = Modifier.fillMaxWidth()
                        ) {
                            Column(modifier = Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                                Row(
                                    modifier = Modifier.fillMaxWidth(),
                                    horizontalArrangement = Arrangement.SpaceBetween
                                ) {
                                    Row(verticalAlignment = Alignment.CenterVertically) {
                                        Icon(Icons.Rounded.HomeWork, contentDescription = null, tint = BrandColors.WfhBlue, modifier = Modifier.size(15.dp))
                                        Spacer(modifier = Modifier.width(5.dp))
                                        Text(
                                            text = "Date: ${rec.date} • Requested at ${rec.checkInTime ?: "--"}",
                                            fontSize = 12.sp,
                                            fontWeight = FontWeight.SemiBold,
                                            color = BrandColors.TextPrimary
                                        )
                                    }
                                    rec.distanceMeters?.let { dist ->
                                        Row(verticalAlignment = Alignment.CenterVertically) {
                                            Icon(Icons.Rounded.LocationOn, contentDescription = null, tint = BrandColors.TextMuted, modifier = Modifier.size(14.dp))
                                            Text(
                                                text = String.format(Locale.US, "%.1f km", dist / 1000.0),
                                                fontSize = 11.sp,
                                                color = BrandColors.TextMuted
                                            )
                                        }
                                    }
                                }
                                Text(
                                    text = "Reason: ${rec.wfhReason ?: "No reason provided"}",
                                    fontSize = 13.sp,
                                    color = BrandColors.TextSecondary
                                )
                                if (!rec.approvedByName.isNullOrBlank()) {
                                    Text(
                                        text = "Decision by ${rec.approvedByName} (${rec.approvalTime ?: ""}): ${rec.approvalRemark ?: ""}",
                                        fontSize = 12.sp,
                                        fontWeight = FontWeight.Medium,
                                        color = BrandColors.Primary
                                    )
                                }
                            }
                        }

                        // Action Buttons for Pending Requests (or Admin can re-decide)
                        if (rec.status == AttendanceStatus.WFH_PENDING || isAdminView) {
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                horizontalArrangement = Arrangement.spacedBy(10.dp)
                            ) {
                                OutlinedButton(
                                    onClick = {
                                        decisionRemark = ""
                                        pendingDecision = Triple(rec, emp, false)
                                    },
                                    modifier = Modifier.weight(1f),
                                    shape = RoundedCornerShape(10.dp),
                                    border = BorderStroke(1.dp, BrandColors.DangerRed)
                                ) {
                                    Icon(Icons.Rounded.Close, contentDescription = null, tint = BrandColors.DangerRed, modifier = Modifier.size(17.dp))
                                    Spacer(modifier = Modifier.width(5.dp))
                                    Text("Reject", color = BrandColors.DangerRed, fontWeight = FontWeight.Bold, fontSize = 13.sp)
                                }
                                Button(
                                    onClick = {
                                        decisionRemark = ""
                                        pendingDecision = Triple(rec, emp, true)
                                    },
                                    modifier = Modifier.weight(1f),
                                    shape = RoundedCornerShape(10.dp),
                                    colors = ButtonDefaults.buttonColors(containerColor = BrandColors.OfficeGreen)
                                ) {
                                    Icon(Icons.Rounded.Check, contentDescription = null, modifier = Modifier.size(17.dp))
                                    Spacer(modifier = Modifier.width(5.dp))
                                    Text("Approve Present", fontWeight = FontWeight.Bold, fontSize = 13.sp)
                                }
                            }
                        }
                    }
                }
            }
        }

        item { Spacer(modifier = Modifier.height(16.dp)) }
    }

    // Confirmation Dialog with Optional Manager Remark
    pendingDecision?.let { (rec, emp, approve) ->
        AlertDialog(
            onDismissRequest = { pendingDecision = null },
            containerColor = BrandColors.Surface,
            title = {
                Text(
                    text = if (approve) "Approve WFH Attendance?" else "Reject WFH Request?",
                    fontWeight = FontWeight.Bold,
                    fontSize = 17.sp
                )
            },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    Text(
                        text = if (approve) {
                            "${emp.fullName} will be marked PRESENT (WFH) for ${rec.date}."
                        } else {
                            "${emp.fullName}'s WFH request for ${rec.date} will be REJECTED (not counted as Present)."
                        },
                        fontSize = 13.sp,
                        color = BrandColors.TextSecondary
                    )
                    OutlinedTextField(
                        value = decisionRemark,
                        onValueChange = { decisionRemark = it },
                        label = { Text("Manager Remark (Optional)") },
                        placeholder = { Text(if (approve) "e.g., Approved, please join 11 AM standup" else "e.g., Please report to office today") },
                        singleLine = false,
                        maxLines = 3,
                        modifier = Modifier.fillMaxWidth(),
                        shape = RoundedCornerShape(10.dp)
                    )
                }
            },
            confirmButton = {
                Button(
                    onClick = {
                        onApproveOrReject(rec.id, approve, decisionRemark)
                        pendingDecision = null
                    },
                    colors = ButtonDefaults.buttonColors(
                        containerColor = if (approve) BrandColors.OfficeGreen else BrandColors.DangerRed
                    )
                ) {
                    Text(if (approve) "Confirm Approval" else "Confirm Rejection")
                }
            },
            dismissButton = {
                TextButton(onClick = { pendingDecision = null }) { Text("Cancel") }
            }
        )
    }
}
