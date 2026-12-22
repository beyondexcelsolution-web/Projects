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
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Add
import androidx.compose.material.icons.rounded.CheckCircle
import androidx.compose.material.icons.rounded.Delete
import androidx.compose.material.icons.rounded.Edit
import androidx.compose.material.icons.rounded.PhonelinkErase
import androidx.compose.material.icons.rounded.QrCode2
import androidx.compose.material.icons.rounded.Search
import androidx.compose.material.icons.rounded.Share
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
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
import com.pramod.attendpro.data.model.UserRole
import com.pramod.attendpro.ui.components.AvatarBadge
import com.pramod.attendpro.ui.components.CleanCard
import com.pramod.attendpro.ui.components.EmployeeQrDialog
import com.pramod.attendpro.ui.components.SmallTag
import com.pramod.attendpro.ui.components.StatusPill
import com.pramod.attendpro.ui.theme.BrandColors
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import kotlin.math.roundToInt

@Composable
fun TeamManagementScreen(
    isAdmin: Boolean,
    currentUserId: String,
    companyName: String,
    users: List<User>,
    managersList: List<User>,
    todayRecordsByUser: Map<String, AttendanceRecord>,
    monthlyRateByUser: Map<String, Float>,
    nextEmployeeCode: String,
    onEmployeeClick: (userId: String) -> Unit,
    onSaveUser: (User) -> Unit,
    onDeleteUser: (userId: String) -> Unit,
    onToggleActive: (userId: String, active: Boolean) -> Unit,
    onResetDeviceLock: (userId: String) -> Unit,
    onShareCredentialsWhatsApp: (User) -> Unit
) {
    var searchQuery by remember { mutableStateOf("") }
    var roleFilter by remember { mutableStateOf("ALL") }
    var editingUser by remember { mutableStateOf<User?>(null) }
    var showAddDialog by remember { mutableStateOf(false) }
    var userToDelete by remember { mutableStateOf<User?>(null) }
    var qrUser by remember { mutableStateOf<User?>(null) }
    var newlyCreatedUserForShare by remember { mutableStateOf<User?>(null) }

    val usersById = users.associateBy { it.id }

    val filteredUsers = users.filter { u ->
        val matchesRole = when (roleFilter) {
            "ADMIN" -> u.role == UserRole.ADMIN
            "MANAGER" -> u.role == UserRole.MANAGER
            "EMPLOYEE" -> u.role == UserRole.EMPLOYEE
            else -> true
        }
        val q = searchQuery.trim().lowercase(Locale.US)
        val matchesQuery = q.isEmpty() ||
            u.fullName.lowercase(Locale.US).contains(q) ||
            u.department.lowercase(Locale.US).contains(q) ||
            u.employeeCode.lowercase(Locale.US).contains(q) ||
            u.email.lowercase(Locale.US).contains(q)
        matchesRole && matchesQuery
    }

    LazyColumn(
        modifier = Modifier
            .fillMaxSize()
            .background(BrandColors.Background),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        // Header + Add Staff Button (Admin Power)
        item {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Column(modifier = Modifier.weight(1f)) {
                    Text(
                        text = if (isAdmin) "Staff & Role Directory" else "My Direct Reports",
                        fontSize = 20.sp,
                        fontWeight = FontWeight.Bold,
                        color = BrandColors.TextPrimary
                    )
                    Text(
                        text = if (isAdmin) "${users.size} total staff • Tap any person for attendance report" else "${users.size} team members • Tap for visual report",
                        fontSize = 12.sp,
                        color = BrandColors.TextSecondary
                    )
                }
                if (isAdmin) {
                    Button(
                        onClick = { showAddDialog = true },
                        shape = RoundedCornerShape(10.dp),
                        colors = ButtonDefaults.buttonColors(containerColor = BrandColors.Primary),
                        contentPadding = PaddingValues(horizontal = 12.dp, vertical = 8.dp)
                    ) {
                        Icon(Icons.Rounded.Add, contentDescription = "Add Staff", modifier = Modifier.size(18.dp))
                        Spacer(modifier = Modifier.width(4.dp))
                        Text("Add Staff", fontWeight = FontWeight.Bold, fontSize = 13.sp)
                    }
                }
            }
        }

        // Search Field
        item {
            OutlinedTextField(
                value = searchQuery,
                onValueChange = { searchQuery = it },
                placeholder = { Text("Search name, ID, department, email...") },
                leadingIcon = { Icon(Icons.Rounded.Search, contentDescription = null, tint = BrandColors.TextMuted) },
                singleLine = true,
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(12.dp),
                colors = OutlinedTextFieldDefaults.colors(
                    focusedContainerColor = Color.White,
                    unfocusedContainerColor = Color.White,
                    focusedBorderColor = BrandColors.Primary,
                    unfocusedBorderColor = BrandColors.Border
                )
            )
        }

        // Role Filters (Admin)
        if (isAdmin) {
            item {
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    listOf("ALL" to "All", "EMPLOYEE" to "Employees", "MANAGER" to "Managers", "ADMIN" to "Admins").forEach { (key, label) ->
                        FilterChip(
                            selected = roleFilter == key,
                            onClick = { roleFilter = key },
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

        // Staff Cards
        items(filteredUsers, key = { it.id }) { u ->
            val todayRec = todayRecordsByUser[u.id]
            val rate = monthlyRateByUser[u.id] ?: 0f
            val mgrName = u.managerId?.let { usersById[it]?.fullName }

            CleanCard(
                modifier = Modifier.fillMaxWidth(),
                onClick = { onEmployeeClick(u.id) },
                borderColor = if (u.isActive) BrandColors.Border else BrandColors.DangerRedBorder
            ) {
                Column(modifier = Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.SpaceBetween
                    ) {
                        Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.weight(1f)) {
                            AvatarBadge(initials = u.initials, seed = u.id, size = 44.dp)
                            Spacer(modifier = Modifier.width(12.dp))
                            Column {
                                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                                    Text(text = u.fullName, fontWeight = FontWeight.Bold, fontSize = 15.sp, color = BrandColors.TextPrimary)
                                    SmallTag(
                                        text = u.role.label,
                                        fg = when (u.role) {
                                            UserRole.ADMIN -> BrandColors.Primary
                                            UserRole.MANAGER -> BrandColors.Secondary
                                            UserRole.EMPLOYEE -> BrandColors.TextSecondary
                                        },
                                        bg = when (u.role) {
                                            UserRole.ADMIN -> BrandColors.PrimaryLight
                                            UserRole.MANAGER -> BrandColors.SecondaryLight
                                            UserRole.EMPLOYEE -> BrandColors.SurfaceVariant
                                        }
                                    )
                                    if (!u.isActive) {
                                        SmallTag("Inactive", BrandColors.DangerRed, BrandColors.DangerRedBg)
                                    }
                                }
                                Text(
                                    text = "${u.designation} • ${u.department}",
                                    fontSize = 12.sp,
                                    color = BrandColors.TextSecondary
                                )
                                Text(
                                    text = "${u.employeeCode} • Manager: ${mgrName ?: "Admin"}",
                                    fontSize = 11.sp,
                                    color = BrandColors.TextMuted
                                )
                            }
                        }
                        StatusPill(status = todayRec?.status ?: AttendanceStatus.ABSENT, compact = true)
                    }

                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(10.dp))
                            .background(BrandColors.SurfaceVariant.copy(alpha = 0.65f))
                            .padding(horizontal = 10.dp, vertical = 7.dp),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Text(
                            text = "Monthly Rate: ${rate.roundToInt()}%  •  Shift: ${u.shiftStart}-${u.shiftEnd}",
                            fontSize = 12.sp,
                            fontWeight = FontWeight.SemiBold,
                            color = BrandColors.PrimaryDark
                        )
                        if (isAdmin) {
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                IconButton(
                                    onClick = { onShareCredentialsWhatsApp(u) },
                                    modifier = Modifier.size(30.dp)
                                ) {
                                    Icon(Icons.Rounded.Share, contentDescription = "Share Login on WhatsApp", tint = BrandColors.OfficeGreen, modifier = Modifier.size(18.dp))
                                }
                                IconButton(
                                    onClick = { qrUser = u },
                                    modifier = Modifier.size(30.dp)
                                ) {
                                    Icon(Icons.Rounded.QrCode2, contentDescription = "Show QR", tint = BrandColors.Secondary, modifier = Modifier.size(18.dp))
                                }
                                if (!u.registeredDeviceId.isNullOrBlank()) {
                                    IconButton(
                                        onClick = { onResetDeviceLock(u.id) },
                                        modifier = Modifier.size(30.dp)
                                    ) {
                                        Icon(Icons.Rounded.PhonelinkErase, contentDescription = "Reset Device Lock", tint = BrandColors.PendingAmber, modifier = Modifier.size(18.dp))
                                    }
                                }
                                IconButton(
                                    onClick = { editingUser = u },
                                    modifier = Modifier.size(30.dp)
                                ) {
                                    Icon(Icons.Rounded.Edit, contentDescription = "Edit", tint = BrandColors.Primary, modifier = Modifier.size(18.dp))
                                }
                                if (u.id != currentUserId) {
                                    IconButton(
                                        onClick = { userToDelete = u },
                                        modifier = Modifier.size(30.dp)
                                    ) {
                                        Icon(Icons.Rounded.Delete, contentDescription = "Delete", tint = BrandColors.DangerRed, modifier = Modifier.size(18.dp))
                                    }
                                }
                            }
                        } else {
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                IconButton(onClick = { qrUser = u }, modifier = Modifier.size(28.dp)) {
                                    Icon(Icons.Rounded.QrCode2, contentDescription = "Show QR", tint = BrandColors.Secondary, modifier = Modifier.size(17.dp))
                                }
                                Text(text = "Report →", fontSize = 11.sp, fontWeight = FontWeight.Bold, color = BrandColors.Primary)
                            }
                        }
                    }
                }
            }
        }

        item { Spacer(modifier = Modifier.height(16.dp)) }
    }

    // Add / Edit Employee Dialog
    if (showAddDialog || editingUser != null) {
        UserEditorDialog(
            existing = editingUser,
            defaultCode = nextEmployeeCode,
            managers = managersList,
            onDismiss = {
                showAddDialog = false
                editingUser = null
            },
            onSave = { saved ->
                val isNew = editingUser == null
                onSaveUser(saved)
                showAddDialog = false
                editingUser = null
                if (isNew) {
                    newlyCreatedUserForShare = saved
                }
            },
            onToggleActive = { uid, active ->
                onToggleActive(uid, active)
            }
        )
    }

    // Prompt Admin to immediately share newly created Employee ID & Password via WhatsApp!
    newlyCreatedUserForShare?.let { newUser ->
        AlertDialog(
            onDismissRequest = { newlyCreatedUserForShare = null },
            containerColor = BrandColors.Surface,
            title = {
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Icon(Icons.Rounded.CheckCircle, contentDescription = null, tint = BrandColors.OfficeGreen, modifier = Modifier.size(22.dp))
                    Text("Staff Account Created!", fontWeight = FontWeight.Bold, fontSize = 17.sp, color = BrandColors.TextPrimary)
                }
            },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text(
                        text = "Share login & Employee App Link (iPhone + Android) with ${newUser.fullName} on WhatsApp:",
                        fontSize = 13.sp,
                        color = BrandColors.TextSecondary
                    )
                    Surface(
                        color = BrandColors.OfficeGreenBg,
                        shape = RoundedCornerShape(12.dp),
                        border = BorderStroke(1.dp, BrandColors.OfficeGreenBorder),
                        modifier = Modifier.fillMaxWidth()
                    ) {
                        Column(modifier = Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                            Text("Name: ${newUser.fullName} (${newUser.role.label})", fontSize = 12.sp, fontWeight = FontWeight.Bold, color = BrandColors.TextPrimary)
                            Text("Employee ID: ${newUser.employeeCode}", fontSize = 12.sp, color = BrandColors.TextPrimary)
                            Text("Login Email: ${newUser.email}", fontSize = 12.sp, fontWeight = FontWeight.SemiBold, color = BrandColors.PrimaryDark)
                            Text("Password: ${newUser.password}", fontSize = 12.sp, fontWeight = FontWeight.SemiBold, color = BrandColors.PrimaryDark)
                            if (newUser.phone.isNotBlank()) {
                                Text("Phone: ${newUser.phone}", fontSize = 11.sp, color = BrandColors.TextSecondary)
                            }
                        }
                    }
                }
            },
            confirmButton = {
                Button(
                    onClick = {
                        onShareCredentialsWhatsApp(newUser)
                        newlyCreatedUserForShare = null
                    },
                    colors = ButtonDefaults.buttonColors(containerColor = BrandColors.OfficeGreen)
                ) {
                    Icon(Icons.Rounded.Share, contentDescription = null, modifier = Modifier.size(16.dp))
                    Spacer(modifier = Modifier.width(6.dp))
                    Text("Share on WhatsApp", color = Color.White, fontWeight = FontWeight.Bold)
                }
            },
            dismissButton = {
                TextButton(onClick = { newlyCreatedUserForShare = null }) { Text("Done") }
            }
        )
    }

    // Employee QR ID Card Dialog
    qrUser?.let { u ->
        EmployeeQrDialog(
            user = u,
            companyName = companyName,
            onDismiss = { qrUser = null }
        )
    }

    // Delete Confirmation Dialog
    userToDelete?.let { u ->
        AlertDialog(
            onDismissRequest = { userToDelete = null },
            containerColor = BrandColors.Surface,
            title = { Text("Remove Employee?", fontWeight = FontWeight.Bold) },
            text = {
                Text("Are you sure you want to permanently remove ${u.fullName} (${u.employeeCode}) and their local attendance history?")
            },
            confirmButton = {
                Button(
                    onClick = {
                        onDeleteUser(u.id)
                        userToDelete = null
                    },
                    colors = ButtonDefaults.buttonColors(containerColor = BrandColors.DangerRed)
                ) {
                    Text("Remove")
                }
            },
            dismissButton = {
                TextButton(onClick = { userToDelete = null }) { Text("Cancel") }
            }
        )
    }
}

@Composable
private fun UserEditorDialog(
    existing: User?,
    defaultCode: String,
    managers: List<User>,
    onDismiss: () -> Unit,
    onSave: (User) -> Unit,
    onToggleActive: (String, Boolean) -> Unit
) {
    var fullName by remember { mutableStateOf(existing?.fullName ?: "") }
    var empCode by remember { mutableStateOf(existing?.employeeCode ?: defaultCode) }
    var email by remember { mutableStateOf(existing?.email ?: "") }
    var password by remember { mutableStateOf(existing?.password ?: "emp123") }
    var department by remember { mutableStateOf(existing?.department ?: "Engineering") }
    var designation by remember { mutableStateOf(existing?.designation ?: "Software Engineer") }
    var phone by remember { mutableStateOf(existing?.phone ?: "+91 ") }
    var role by remember { mutableStateOf(existing?.role ?: UserRole.EMPLOYEE) }
    var selectedManagerId by remember { mutableStateOf(existing?.managerId ?: managers.firstOrNull { it.role == UserRole.MANAGER }?.id) }
    var shiftStart by remember { mutableStateOf(existing?.shiftStart ?: "09:30") }
    var shiftEnd by remember { mutableStateOf(existing?.shiftEnd ?: "18:30") }
    var isActive by remember { mutableStateOf(existing?.isActive ?: true) }
    var errorMsg by remember { mutableStateOf<String?>(null) }

    AlertDialog(
        onDismissRequest = onDismiss,
        containerColor = BrandColors.Surface,
        title = {
            Text(
                text = if (existing == null) "Add New Employee / Manager" else "Edit ${existing.fullName}",
                fontWeight = FontWeight.Bold,
                fontSize = 17.sp
            )
        },
        text = {
            Column(
                modifier = Modifier.verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                OutlinedTextField(value = fullName, onValueChange = { fullName = it }, label = { Text("Full Name *") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedTextField(value = empCode, onValueChange = { empCode = it }, label = { Text("Emp Code *") }, singleLine = true, modifier = Modifier.weight(1f))
                    OutlinedTextField(value = department, onValueChange = { department = it }, label = { Text("Department *") }, singleLine = true, modifier = Modifier.weight(1f))
                }
                OutlinedTextField(value = designation, onValueChange = { designation = it }, label = { Text("Designation") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                OutlinedTextField(value = email, onValueChange = { email = it }, label = { Text("Email (Login ID) *") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedTextField(value = password, onValueChange = { password = it }, label = { Text("Password *") }, singleLine = true, modifier = Modifier.weight(1f))
                    OutlinedTextField(value = phone, onValueChange = { phone = it }, label = { Text("Phone") }, singleLine = true, modifier = Modifier.weight(1f))
                }

                // Role Selector
                Text("Role:", fontSize = 12.sp, fontWeight = FontWeight.SemiBold, color = BrandColors.TextSecondary)
                Row(horizontalArrangement = Arrangement.spacedBy(6.dp), modifier = Modifier.fillMaxWidth()) {
                    UserRole.entries.forEach { r ->
                        val selected = role == r
                        Surface(
                            modifier = Modifier
                                .weight(1f)
                                .clip(RoundedCornerShape(8.dp))
                                .clickable { role = r },
                            color = if (selected) BrandColors.Primary else BrandColors.SurfaceVariant,
                            shape = RoundedCornerShape(8.dp)
                        ) {
                            Text(
                                text = r.label,
                                color = if (selected) Color.White else BrandColors.TextPrimary,
                                fontSize = 12.sp,
                                fontWeight = FontWeight.Bold,
                                modifier = Modifier.padding(vertical = 8.dp, horizontal = 6.dp)
                            )
                        }
                    }
                }

                // Assign Reporting Manager (for WFH Approval Routing!)
                if (role != UserRole.ADMIN) {
                    Text("Reporting Manager (Approves WFH):", fontSize = 12.sp, fontWeight = FontWeight.SemiBold, color = BrandColors.TextSecondary)
                    Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                        managers.filter { it.id != existing?.id }.forEach { mgr ->
                            val selected = selectedManagerId == mgr.id
                            Surface(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .clip(RoundedCornerShape(8.dp))
                                    .clickable { selectedManagerId = mgr.id },
                                color = if (selected) BrandColors.PrimaryLight else BrandColors.SurfaceVariant.copy(alpha = 0.5f),
                                border = BorderStroke(1.dp, if (selected) BrandColors.Primary else BrandColors.Border),
                                shape = RoundedCornerShape(8.dp)
                            ) {
                                Text(
                                    text = "${mgr.fullName} (${mgr.role.label} - ${mgr.department})",
                                    fontSize = 12.sp,
                                    fontWeight = if (selected) FontWeight.Bold else FontWeight.Normal,
                                    color = if (selected) BrandColors.PrimaryDark else BrandColors.TextPrimary,
                                    modifier = Modifier.padding(horizontal = 10.dp, vertical = 7.dp)
                                )
                            }
                        }
                    }
                }

                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedTextField(value = shiftStart, onValueChange = { shiftStart = it }, label = { Text("Shift Start") }, singleLine = true, modifier = Modifier.weight(1f))
                    OutlinedTextField(value = shiftEnd, onValueChange = { shiftEnd = it }, label = { Text("Shift End") }, singleLine = true, modifier = Modifier.weight(1f))
                }

                if (existing != null) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Text("Account Active", fontWeight = FontWeight.SemiBold, fontSize = 13.sp)
                        Switch(checked = isActive, onCheckedChange = {
                            isActive = it
                            onToggleActive(existing.id, it)
                        })
                    }
                }

                if (errorMsg != null) {
                    Text(text = errorMsg!!, color = BrandColors.DangerRed, fontSize = 12.sp, fontWeight = FontWeight.Medium)
                }
            }
        },
        confirmButton = {
            Button(
                onClick = {
                    if (fullName.isBlank() || email.isBlank() || password.isBlank()) {
                        errorMsg = "Please fill Name, Email, and Password."
                        return@Button
                    }
                    val today = SimpleDateFormat("yyyy-MM-dd", Locale.US).format(Date())
                    onSave(
                        User(
                            id = existing?.id ?: "",
                            employeeCode = empCode.trim().ifBlank { defaultCode },
                            fullName = fullName.trim(),
                            email = email.trim().lowercase(Locale.US),
                            password = password.trim(),
                            department = department.trim().ifBlank { "General" },
                            designation = designation.trim().ifBlank { "Employee" },
                            phone = phone.trim(),
                            role = role,
                            managerId = if (role == UserRole.ADMIN) null else selectedManagerId,
                            shiftStart = shiftStart.trim().ifBlank { "09:30" },
                            shiftEnd = shiftEnd.trim().ifBlank { "18:30" },
                            isActive = isActive,
                            joinedDate = existing?.joinedDate ?: today
                        )
                    )
                },
                colors = ButtonDefaults.buttonColors(containerColor = BrandColors.Primary)
            ) {
                Text(if (existing == null) "Create Staff" else "Save Changes")
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) { Text("Cancel") }
        }
    )
}
