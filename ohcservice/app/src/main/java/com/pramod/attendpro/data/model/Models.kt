package com.pramod.attendpro.data.model

enum class UserRole(val label: String) {
    ADMIN("Admin"),
    MANAGER("Manager"),
    EMPLOYEE("Employee");

    companion object {
        fun fromString(value: String?): UserRole =
            entries.firstOrNull { it.name.equals(value, ignoreCase = true) } ?: EMPLOYEE
    }
}

enum class AttendanceStatus(
    val label: String,
    val shortLabel: String,
    val isCountedPresent: Boolean
) {
    PRESENT_OFFICE("Present (Office)", "Office", true),
    PRESENT_WFH("Present (WFH)", "WFH", true),
    WFH_PENDING("WFH Pending", "Pending", false),
    WFH_REJECTED("WFH Rejected", "Rejected", false),
    HALF_DAY("Half Day", "Half Day", true),
    ON_LEAVE("On Leave", "Leave", false),
    ABSENT("Absent", "Absent", false);

    companion object {
        fun fromString(value: String?): AttendanceStatus =
            entries.firstOrNull { it.name.equals(value, ignoreCase = true) } ?: ABSENT
    }
}

enum class RequestStatus(val label: String) {
    PENDING("Pending"),
    APPROVED("Approved"),
    REJECTED("Rejected"),
    PAID("Paid");

    companion object {
        fun fromString(value: String?): RequestStatus =
            entries.firstOrNull { it.name.equals(value, ignoreCase = true) } ?: PENDING
    }
}

enum class SyncStatus {
    PENDING,
    SYNCED,
    FAILED;

    companion object {
        fun fromString(value: String?): SyncStatus =
            entries.firstOrNull { it.name.equals(value, ignoreCase = true) } ?: PENDING
    }
}

data class User(
    val id: String,
    val employeeCode: String,
    val fullName: String,
    val email: String,
    val password: String,
    val department: String,
    val designation: String,
    val phone: String,
    val role: UserRole,
    val managerId: String?,
    val shiftStart: String = "09:30",
    val shiftEnd: String = "18:30",
    val isActive: Boolean = true,
    val joinedDate: String = "2025-01-15",
    val registeredDeviceId: String? = null,
    val updatedAt: Long = System.currentTimeMillis(),
    val syncStatus: SyncStatus = SyncStatus.PENDING
) {
    val initials: String
        get() = fullName.trim()
            .split(" ")
            .filter { it.isNotBlank() }
            .take(2)
            .joinToString("") { it.first().uppercase() }
            .ifBlank { "U" }
}

data class AttendanceRecord(
    val id: String,
    val userId: String,
    val date: String, // YYYY-MM-DD
    val status: AttendanceStatus,
    val workMode: String, // OFFICE, WFH, ADMIN_OVERRIDE, MISSED_PUNCH
    val checkInTime: String? = null, // HH:mm
    val checkOutTime: String? = null, // HH:mm
    val workingMinutes: Int = 0,
    val isLate: Boolean = false,
    val lateMinutes: Int = 0,
    val checkInLat: Double? = null,
    val checkInLng: Double? = null,
    val distanceMeters: Double? = null,
    val isMockDetected: Boolean = false,
    val biometricVerified: Boolean = false,
    val wfhReason: String? = null,
    val approvedByUserId: String? = null,
    val approvedByName: String? = null,
    val approvalRemark: String? = null,
    val approvalTime: String? = null,
    val updatedAt: Long = System.currentTimeMillis(),
    val syncStatus: SyncStatus = SyncStatus.PENDING
) {
    val formattedHours: String
        get() {
            if (workingMinutes <= 0) return "--"
            val hrs = workingMinutes / 60
            val mins = workingMinutes % 60
            return "${hrs}h ${mins}m"
        }
}

data class Holiday(
    val id: String,
    val date: String, // YYYY-MM-DD
    val name: String,
    val updatedAt: Long = System.currentTimeMillis(),
    val syncStatus: SyncStatus = SyncStatus.PENDING
)

data class LeaveRequest(
    val id: String,
    val userId: String,
    val fromDate: String, // YYYY-MM-DD
    val toDate: String,   // YYYY-MM-DD
    val leaveType: String, // Casual Leave, Sick Leave, Earned Leave, Emergency
    val reason: String,
    val status: RequestStatus = RequestStatus.PENDING,
    val reviewedByName: String? = null,
    val reviewRemark: String? = null,
    val createdAt: Long = System.currentTimeMillis(),
    val updatedAt: Long = System.currentTimeMillis(),
    val syncStatus: SyncStatus = SyncStatus.PENDING
)

data class SalaryAdvanceRequest(
    val id: String,
    val userId: String,
    val amount: Double,
    val requestDate: String, // YYYY-MM-DD
    val reason: String,
    val status: RequestStatus = RequestStatus.PENDING,
    val reviewedByName: String? = null,
    val reviewRemark: String? = null,
    val createdAt: Long = System.currentTimeMillis(),
    val updatedAt: Long = System.currentTimeMillis(),
    val syncStatus: SyncStatus = SyncStatus.PENDING
)

data class MissedPunchRequest(
    val id: String,
    val userId: String,
    val date: String, // YYYY-MM-DD
    val requestedInTime: String,  // HH:mm
    val requestedOutTime: String, // HH:mm
    val reason: String,
    val status: RequestStatus = RequestStatus.PENDING,
    val reviewedByName: String? = null,
    val reviewRemark: String? = null,
    val createdAt: Long = System.currentTimeMillis(),
    val updatedAt: Long = System.currentTimeMillis(),
    val syncStatus: SyncStatus = SyncStatus.PENDING
)

data class OfficeConfig(
    val id: Int = 1,
    val companyName: String = "OHC Services",
    val officeName: String = "Corporate Headquarters",
    val officeAddress: String = "Business Park, Sector 18, Main Tower",
    val latitude: Double = 19.0760,
    val longitude: Double = 72.8777,
    val radiusMeters: Double = 100.0,
    val shiftStartTime: String = "09:30",
    val shiftEndTime: String = "18:30",
    val lateGraceMinutes: Int = 15,
    val blockMockLocation: Boolean = true,
    val requireWfhReason: Boolean = true,
    val requireFingerprint: Boolean = true,
    val enforceDeviceLock: Boolean = true,
    val updatedAt: Long = System.currentTimeMillis(),
    val syncStatus: SyncStatus = SyncStatus.PENDING
)

data class FirebaseConfig(
    val isEnabled: Boolean = false,
    val projectId: String = "",
    val apiKey: String = "",
    val appId: String = "",
    val autoSync: Boolean = true,
    val lastSyncedAt: Long = 0L,
    val lastSyncSummary: String = "Not connected yet"
) {
    val isConfigured: Boolean
        get() = projectId.isNotBlank() && apiKey.isNotBlank() && appId.isNotBlank()
}

data class SyncLog(
    val id: Long = 0,
    val timestamp: Long,
    val direction: String,
    val pushedCount: Int,
    val pulledCount: Int,
    val status: String,
    val message: String
)

data class EmployeeMonthlyReport(
    val user: User,
    val managerName: String?,
    val yearMonth: String, // YYYY-MM
    val totalWorkingDays: Int,
    val officeDays: Int,
    val wfhApprovedDays: Int,
    val wfhPendingDays: Int,
    val wfhRejectedDays: Int,
    val halfDays: Int,
    val leaveDays: Int,
    val absentDays: Int,
    val lateDays: Int,
    val totalWorkingMinutes: Int,
    val records: List<AttendanceRecord>
) {
    val totalPresentDays: Int get() = officeDays + wfhApprovedDays + halfDays
    val attendancePercent: Float
        get() = if (totalWorkingDays <= 0) 0f
        else ((officeDays + wfhApprovedDays + halfDays * 0.5f) / totalWorkingDays * 100f).coerceIn(0f, 100f)
    val averageHoursPerPresentDay: String
        get() {
            if (totalPresentDays <= 0 || totalWorkingMinutes <= 0) return "0h 0m"
            val avg = totalWorkingMinutes / totalPresentDays
            return "${avg / 60}h ${avg % 60}m"
        }
}

data class DepartmentStats(
    val department: String,
    val totalEmployees: Int,
    val presentToday: Int,
    val monthlyAttendanceRate: Float
)

data class DailyTrendPoint(
    val date: String,
    val dayLabel: String,
    val officeCount: Int,
    val wfhCount: Int,
    val absentCount: Int,
    val totalActive: Int
)

data class CompanyDailyOverview(
    val date: String,
    val totalActiveEmployees: Int,
    val officePresentCount: Int,
    val wfhApprovedCount: Int,
    val wfhPendingCount: Int,
    val halfDayCount: Int,
    val onLeaveCount: Int,
    val absentCount: Int,
    val lateCount: Int,
    val pendingLeavesCount: Int,
    val pendingAdvancesCount: Int,
    val pendingMissedPunchCount: Int,
    val todayHolidayName: String?
) {
    val totalPresent: Int get() = officePresentCount + wfhApprovedCount + halfDayCount
    val attendanceRate: Float
        get() = if (totalActiveEmployees <= 0) 0f
        else (totalPresent.toFloat() / totalActiveEmployees * 100f).coerceIn(0f, 100f)
}
