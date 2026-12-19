package com.pramod.attendpro.data.repository

import android.content.ContentValues
import android.content.Context
import android.database.Cursor
import android.database.sqlite.SQLiteDatabase
import com.pramod.attendpro.data.db.AttendanceDbHelper
import com.pramod.attendpro.data.model.AttendanceRecord
import com.pramod.attendpro.data.model.AttendanceStatus
import com.pramod.attendpro.data.model.CompanyDailyOverview
import com.pramod.attendpro.data.model.DailyTrendPoint
import com.pramod.attendpro.data.model.DepartmentStats
import com.pramod.attendpro.data.model.EmployeeMonthlyReport
import com.pramod.attendpro.data.model.FirebaseConfig
import com.pramod.attendpro.data.model.Holiday
import com.pramod.attendpro.data.model.LeaveRequest
import com.pramod.attendpro.data.model.MissedPunchRequest
import com.pramod.attendpro.data.model.OfficeConfig
import com.pramod.attendpro.data.model.RequestStatus
import com.pramod.attendpro.data.model.SalaryAdvanceRequest
import com.pramod.attendpro.data.model.SyncLog
import com.pramod.attendpro.data.model.SyncStatus
import com.pramod.attendpro.data.model.User
import com.pramod.attendpro.data.model.UserRole
import com.pramod.attendpro.data.sync.DefaultFirebaseConfig
import java.io.File
import java.text.SimpleDateFormat
import java.util.Calendar
import java.util.Date
import java.util.Locale
import java.util.UUID

class AttendanceRepository(private val context: Context) {

    val dbHelper = AttendanceDbHelper(context.applicationContext)
    private val prefs = context.getSharedPreferences("attendpro_session", Context.MODE_PRIVATE)

    companion object {
        private const val KEY_LOGGED_IN_USER_ID = "logged_in_user_id"
        private const val KEY_DUMMY_DATA_CLEARED = "dummy_data_cleared"
    }

    fun isDummyDataActive(): Boolean {
        val dummyIds = setOf("usr_mgr_1", "usr_mgr_2", "usr_emp_1", "usr_emp_2", "usr_emp_3", "usr_emp_4", "usr_emp_5", "usr_emp_6", "usr_emp_7")
        return getAllUsers().any { it.id in dummyIds }
    }

    // ─── Date / Time Utilities ─────────────────────────────────────────────
    fun todayDate(): String = SimpleDateFormat("yyyy-MM-dd", Locale.US).format(Date())
    fun currentYearMonth(): String = SimpleDateFormat("yyyy-MM", Locale.US).format(Date())
    fun currentTimeHHmm(): String = SimpleDateFormat("HH:mm", Locale.US).format(Date())

    fun parseMinutesFromMidnight(hhmm: String?): Int? {
        if (hhmm.isNullOrBlank()) return null
        val parts = hhmm.trim().split(":")
        if (parts.size < 2) return null
        val h = parts[0].toIntOrNull() ?: return null
        val m = parts[1].toIntOrNull() ?: return null
        return h * 60 + m
    }

    // ─── Session, Authentication & 1-Employee-1-Device Lock ────────────────
    fun getSavedLoggedInUser(): User? {
        val id = prefs.getString(KEY_LOGGED_IN_USER_ID, null) ?: return null
        return getUserById(id)?.takeIf { it.isActive }
    }

    fun saveLoggedInUser(userId: String?) {
        prefs.edit().apply {
            if (userId == null) remove(KEY_LOGGED_IN_USER_ID) else putString(KEY_LOGGED_IN_USER_ID, userId)
        }.apply()
    }

    fun authenticate(identifier: String, password: String, currentDeviceId: String): Result<User> {
        val cleanInput = identifier.trim().lowercase(Locale.US)
        val normalizedCodeInput = cleanInput.replace("-", "").replace(" ", "")
        val cleanPassword = password.trim()
        val phoneDigitsInput = cleanInput.filter { it.isDigit() }.takeLast(10)

        val user = getAllUsers().firstOrNull { u ->
            val uEmail = u.email.trim().lowercase(Locale.US)
            val uCode = u.employeeCode.trim().lowercase(Locale.US)
            val uCodeNoDash = uCode.replace("-", "").replace(" ", "")
            val uPhoneLast10 = u.phone.filter { it.isDigit() }.takeLast(10)

            val idMatches = (uEmail == cleanInput) ||
                (uCode == cleanInput) ||
                (normalizedCodeInput.isNotEmpty() && uCodeNoDash == normalizedCodeInput) ||
                (phoneDigitsInput.length == 10 && uPhoneLast10 == phoneDigitsInput)

            idMatches && (u.password.trim() == cleanPassword)
        }
        return when {
            user == null -> Result.failure(IllegalArgumentException("Invalid Employee ID / Email or Password"))
            !user.isActive -> Result.failure(IllegalStateException("Account is deactivated. Contact Admin."))
            else -> {
                val office = getOfficeConfig()
                if (office.enforceDeviceLock && user.role == UserRole.EMPLOYEE && currentDeviceId.isNotBlank()) {
                    if (user.registeredDeviceId.isNullOrBlank()) {
                        // First login on employee's own phone -> bind device ID
                        bindUserDevice(user.id, currentDeviceId)
                    } else if (user.registeredDeviceId != currentDeviceId) {
                        return Result.failure(
                            SecurityException("This employee account is locked to another registered phone. Ask Admin to reset Device Lock.")
                        )
                    }
                }
                val refreshed = getUserById(user.id) ?: user
                saveLoggedInUser(refreshed.id)
                Result.success(refreshed)
            }
        }
    }

    fun bindUserDevice(userId: String, deviceId: String) {
        val cv = ContentValues().apply {
            put("registered_device_id", deviceId)
            put("updated_at", System.currentTimeMillis())
            put("sync_status", SyncStatus.PENDING.name)
        }
        dbHelper.writableDatabase.update(AttendanceDbHelper.TABLE_USERS, cv, "id = ?", arrayOf(userId))
    }

    fun resetUserDeviceLock(userId: String) {
        val cv = ContentValues().apply {
            putNull("registered_device_id")
            put("updated_at", System.currentTimeMillis())
            put("sync_status", SyncStatus.PENDING.name)
        }
        dbHelper.writableDatabase.update(AttendanceDbHelper.TABLE_USERS, cv, "id = ?", arrayOf(userId))
    }

    // ─── Users CRUD ────────────────────────────────────────────────────────
    fun getAllUsers(): List<User> {
        val list = mutableListOf<User>()
        dbHelper.readableDatabase.rawQuery(
            "SELECT * FROM ${AttendanceDbHelper.TABLE_USERS} ORDER BY role ASC, employee_code ASC, full_name ASC", null
        ).use { c ->
            while (c.moveToNext()) list.add(cursorToUser(c))
        }
        return list
    }

    fun getUserById(id: String): User? {
        dbHelper.readableDatabase.rawQuery(
            "SELECT * FROM ${AttendanceDbHelper.TABLE_USERS} WHERE id = ?", arrayOf(id)
        ).use { c ->
            return if (c.moveToFirst()) cursorToUser(c) else null
        }
    }

    fun getDirectReports(managerId: String): List<User> {
        val list = mutableListOf<User>()
        dbHelper.readableDatabase.rawQuery(
            "SELECT * FROM ${AttendanceDbHelper.TABLE_USERS} WHERE manager_id = ? ORDER BY full_name ASC",
            arrayOf(managerId)
        ).use { c ->
            while (c.moveToNext()) list.add(cursorToUser(c))
        }
        return list
    }

    fun getManagersAndAdmins(): List<User> =
        getAllUsers().filter { it.isActive && (it.role == UserRole.ADMIN || it.role == UserRole.MANAGER) }

    fun upsertUser(user: User, markPendingSync: Boolean = true): Result<User> {
        return try {
            val db = dbHelper.writableDatabase
            val toSave = user.copy(
                id = user.id.ifBlank { "usr_${UUID.randomUUID().toString().take(8)}" },
                employeeCode = user.employeeCode.trim(),
                email = user.email.trim().lowercase(Locale.US),
                password = user.password.trim(),
                updatedAt = if (markPendingSync) System.currentTimeMillis() else user.updatedAt,
                syncStatus = if (markPendingSync) SyncStatus.PENDING else user.syncStatus
            )
            // Remove any stale conflicting row with same email or employee_code (different id)
            // so cloud-synced employees NEVER fail silently on SQLite UNIQUE constraints!
            db.delete(
                AttendanceDbHelper.TABLE_USERS,
                "id != ? AND (LOWER(email) = LOWER(?) OR LOWER(employee_code) = LOWER(?))",
                arrayOf(toSave.id, toSave.email, toSave.employeeCode)
            )
            db.insertWithOnConflict(AttendanceDbHelper.TABLE_USERS, null, userToContentValues(toSave), SQLiteDatabase.CONFLICT_REPLACE)
            Result.success(toSave)
        } catch (e: Exception) {
            Result.failure(e)
        }
    }

    fun deleteUser(userId: String): Boolean {
        val db = dbHelper.writableDatabase
        val clearMgr = ContentValues().apply { putNull("manager_id") }
        db.update(AttendanceDbHelper.TABLE_USERS, clearMgr, "manager_id = ?", arrayOf(userId))
        return db.delete(AttendanceDbHelper.TABLE_USERS, "id = ?", arrayOf(userId)) > 0
    }

    fun deleteSyncedUsersNotIn(cloudIds: Set<String>, keepUserId: String? = null): Int {
        if (cloudIds.isEmpty()) return 0
        var removed = 0
        getAllUsers().forEach { u ->
            if (u.id !in cloudIds && u.id != keepUserId && u.syncStatus == SyncStatus.SYNCED) {
                if (deleteUser(u.id)) removed++
            }
        }
        return removed
    }

    fun deleteAttendanceById(id: String): Boolean =
        dbHelper.writableDatabase.delete(AttendanceDbHelper.TABLE_ATTENDANCE, "id = ?", arrayOf(id)) > 0

    fun deleteLeaveById(id: String): Boolean =
        dbHelper.writableDatabase.delete(AttendanceDbHelper.TABLE_LEAVE_REQUESTS, "id = ?", arrayOf(id)) > 0

    fun deleteAdvanceById(id: String): Boolean =
        dbHelper.writableDatabase.delete(AttendanceDbHelper.TABLE_SALARY_ADVANCES, "id = ?", arrayOf(id)) > 0

    fun deleteMissedPunchById(id: String): Boolean =
        dbHelper.writableDatabase.delete(AttendanceDbHelper.TABLE_MISSED_PUNCHES, "id = ?", arrayOf(id)) > 0

    fun toggleUserActive(userId: String, isActive: Boolean) {
        val cv = ContentValues().apply {
            put("is_active", if (isActive) 1 else 0)
            put("updated_at", System.currentTimeMillis())
            put("sync_status", SyncStatus.PENDING.name)
        }
        dbHelper.writableDatabase.update(AttendanceDbHelper.TABLE_USERS, cv, "id = ?", arrayOf(userId))
    }

    fun nextEmployeeCode(): String {
        val existingNums = getAllUsers().mapNotNull {
            Regex("\\d+").findAll(it.employeeCode).lastOrNull()?.value?.toIntOrNull()
        }
        val next = (existingNums.maxOrNull() ?: 100) + 1
        return String.format(Locale.US, "EMP%03d", next)
    }

    // ─── Office Config ─────────────────────────────────────────────────────
    fun getOfficeConfig(): OfficeConfig {
        dbHelper.readableDatabase.rawQuery("SELECT * FROM ${AttendanceDbHelper.TABLE_OFFICE_CONFIG} WHERE id = 1", null).use { c ->
            if (c.moveToFirst()) {
                val fpIdx = c.getColumnIndex("require_fingerprint")
                val devIdx = c.getColumnIndex("enforce_device_lock")
                return OfficeConfig(
                    id = c.getInt(c.getColumnIndexOrThrow("id")),
                    companyName = c.getString(c.getColumnIndexOrThrow("company_name")),
                    officeName = c.getString(c.getColumnIndexOrThrow("office_name")),
                    officeAddress = c.getString(c.getColumnIndexOrThrow("office_address")),
                    latitude = c.getDouble(c.getColumnIndexOrThrow("latitude")),
                    longitude = c.getDouble(c.getColumnIndexOrThrow("longitude")),
                    radiusMeters = c.getDouble(c.getColumnIndexOrThrow("radius_meters")),
                    shiftStartTime = c.getString(c.getColumnIndexOrThrow("shift_start_time")),
                    shiftEndTime = c.getString(c.getColumnIndexOrThrow("shift_end_time")),
                    lateGraceMinutes = c.getInt(c.getColumnIndexOrThrow("late_grace_minutes")),
                    blockMockLocation = c.getInt(c.getColumnIndexOrThrow("block_mock_location")) == 1,
                    requireWfhReason = c.getInt(c.getColumnIndexOrThrow("require_wfh_reason")) == 1,
                    requireFingerprint = if (fpIdx >= 0) c.getInt(fpIdx) == 1 else true,
                    enforceDeviceLock = if (devIdx >= 0) c.getInt(devIdx) == 1 else true,
                    updatedAt = c.getLong(c.getColumnIndexOrThrow("updated_at")),
                    syncStatus = SyncStatus.fromString(c.getString(c.getColumnIndexOrThrow("sync_status")))
                )
            }
        }
        return OfficeConfig()
    }

    fun saveOfficeConfig(config: OfficeConfig, markPendingSync: Boolean = true): OfficeConfig {
        val toSave = config.copy(
            id = 1,
            updatedAt = if (markPendingSync) System.currentTimeMillis() else config.updatedAt,
            syncStatus = if (markPendingSync) SyncStatus.PENDING else config.syncStatus
        )
        val cv = ContentValues().apply {
            put("id", 1)
            put("company_name", toSave.companyName)
            put("office_name", toSave.officeName)
            put("office_address", toSave.officeAddress)
            put("latitude", toSave.latitude)
            put("longitude", toSave.longitude)
            put("radius_meters", toSave.radiusMeters)
            put("shift_start_time", toSave.shiftStartTime)
            put("shift_end_time", toSave.shiftEndTime)
            put("late_grace_minutes", toSave.lateGraceMinutes)
            put("block_mock_location", if (toSave.blockMockLocation) 1 else 0)
            put("require_wfh_reason", if (toSave.requireWfhReason) 1 else 0)
            put("require_fingerprint", if (toSave.requireFingerprint) 1 else 0)
            put("enforce_device_lock", if (toSave.enforceDeviceLock) 1 else 0)
            put("updated_at", toSave.updatedAt)
            put("sync_status", toSave.syncStatus.name)
        }
        dbHelper.writableDatabase.insertWithOnConflict(AttendanceDbHelper.TABLE_OFFICE_CONFIG, null, cv, SQLiteDatabase.CONFLICT_REPLACE)
        return toSave
    }

    // ─── Attendance Core Workflows ─────────────────────────────────────────
    fun getTodayAttendance(userId: String): AttendanceRecord? = getAttendanceForUserOnDate(userId, todayDate())

    fun getAttendanceForUserOnDate(userId: String, date: String): AttendanceRecord? {
        dbHelper.readableDatabase.rawQuery(
            "SELECT * FROM ${AttendanceDbHelper.TABLE_ATTENDANCE} WHERE user_id = ? AND date = ?",
            arrayOf(userId, date)
        ).use { c -> return if (c.moveToFirst()) cursorToAttendance(c) else null }
    }

    fun getAttendanceByDate(date: String): List<AttendanceRecord> {
        val list = mutableListOf<AttendanceRecord>()
        dbHelper.readableDatabase.rawQuery(
            "SELECT * FROM ${AttendanceDbHelper.TABLE_ATTENDANCE} WHERE date = ? ORDER BY updated_at DESC",
            arrayOf(date)
        ).use { c -> while (c.moveToNext()) list.add(cursorToAttendance(c)) }
        return list
    }

    fun getAttendanceForUserInMonth(userId: String, yearMonth: String): List<AttendanceRecord> {
        val list = mutableListOf<AttendanceRecord>()
        dbHelper.readableDatabase.rawQuery(
            "SELECT * FROM ${AttendanceDbHelper.TABLE_ATTENDANCE} WHERE user_id = ? AND date LIKE ? ORDER BY date DESC",
            arrayOf(userId, "$yearMonth%")
        ).use { c -> while (c.moveToNext()) list.add(cursorToAttendance(c)) }
        return list
    }

    fun getAllAttendanceInMonth(yearMonth: String): List<AttendanceRecord> {
        val list = mutableListOf<AttendanceRecord>()
        dbHelper.readableDatabase.rawQuery(
            "SELECT * FROM ${AttendanceDbHelper.TABLE_ATTENDANCE} WHERE date LIKE ? ORDER BY date DESC",
            arrayOf("$yearMonth%")
        ).use { c -> while (c.moveToNext()) list.add(cursorToAttendance(c)) }
        return list
    }

    fun getAttendanceInDateRange(fromDate: String, toDate: String): List<AttendanceRecord> {
        val list = mutableListOf<AttendanceRecord>()
        dbHelper.readableDatabase.rawQuery(
            "SELECT * FROM ${AttendanceDbHelper.TABLE_ATTENDANCE} WHERE date >= ? AND date <= ? ORDER BY date DESC",
            arrayOf(fromDate, toDate)
        ).use { c -> while (c.moveToNext()) list.add(cursorToAttendance(c)) }
        return list
    }

    fun getAllAttendance(): List<AttendanceRecord> {
        val list = mutableListOf<AttendanceRecord>()
        dbHelper.readableDatabase.rawQuery(
            "SELECT * FROM ${AttendanceDbHelper.TABLE_ATTENDANCE} ORDER BY date DESC, updated_at DESC", null
        ).use { c -> while (c.moveToNext()) list.add(cursorToAttendance(c)) }
        return list
    }

    fun getWfhRequests(forManagerOrAdmin: User): List<Pair<AttendanceRecord, User>> {
        val allUsers = getAllUsers().associateBy { it.id }
        val list = mutableListOf<Pair<AttendanceRecord, User>>()
        dbHelper.readableDatabase.rawQuery(
            """
            SELECT * FROM ${AttendanceDbHelper.TABLE_ATTENDANCE}
            WHERE work_mode = 'WFH' OR status IN ('WFH_PENDING', 'PRESENT_WFH', 'WFH_REJECTED')
            ORDER BY CASE WHEN status = 'WFH_PENDING' THEN 0 ELSE 1 END, date DESC, updated_at DESC
            """.trimIndent(),
            null
        ).use { c ->
            while (c.moveToNext()) {
                val rec = cursorToAttendance(c)
                val emp = allUsers[rec.userId] ?: continue
                if (forManagerOrAdmin.role == UserRole.ADMIN || emp.managerId == forManagerOrAdmin.id) {
                    list.add(rec to emp)
                }
            }
        }
        return list
    }

    fun getPendingWfhCount(forUser: User): Int =
        getWfhRequests(forUser).count { it.first.status == AttendanceStatus.WFH_PENDING }

    fun markOfficeCheckIn(
        user: User,
        latitude: Double,
        longitude: Double,
        distanceMeters: Double,
        isMockLocation: Boolean,
        biometricVerified: Boolean = false
    ): Result<AttendanceRecord> {
        val office = getOfficeConfig()
        if (office.blockMockLocation && isMockLocation) {
            return Result.failure(SecurityException("Fake / Mock GPS detected! Please disable mock location apps."))
        }
        if (distanceMeters > office.radiusMeters) {
            return Result.failure(
                IllegalStateException(
                    "You are ${distanceMeters.toInt()}m away from ${office.officeName} (Allowed: ${office.radiusMeters.toInt()}m). Move inside office zone or submit a WFH Request."
                )
            )
        }
        val today = todayDate()
        val existing = getAttendanceForUserOnDate(user.id, today)
        if (existing != null && (existing.status == AttendanceStatus.PRESENT_OFFICE || existing.status == AttendanceStatus.PRESENT_WFH)) {
            return Result.failure(IllegalStateException("Attendance is already marked as ${existing.status.label} for today."))
        }

        val nowTime = currentTimeHHmm()
        val (isLate, lateMins) = computeLateStatus(nowTime, user.shiftStart.ifBlank { office.shiftStartTime }, office.lateGraceMinutes)

        val record = AttendanceRecord(
            id = existing?.id ?: "att_${user.id}_$today",
            userId = user.id,
            date = today,
            status = AttendanceStatus.PRESENT_OFFICE,
            workMode = "OFFICE",
            checkInTime = nowTime,
            checkOutTime = null,
            workingMinutes = 0,
            isLate = isLate,
            lateMinutes = lateMins,
            checkInLat = latitude,
            checkInLng = longitude,
            distanceMeters = distanceMeters,
            isMockDetected = isMockLocation,
            biometricVerified = biometricVerified,
            updatedAt = System.currentTimeMillis(),
            syncStatus = SyncStatus.PENDING
        )
        upsertAttendance(record)
        return Result.success(record)
    }

    fun submitWfhRequest(
        user: User,
        reason: String,
        latitude: Double?,
        longitude: Double?,
        distanceMeters: Double?,
        biometricVerified: Boolean = false
    ): Result<AttendanceRecord> {
        val office = getOfficeConfig()
        val trimmedReason = reason.trim()
        if (office.requireWfhReason && trimmedReason.length < 5) {
            return Result.failure(IllegalArgumentException("Please enter a valid WFH reason (at least 5 characters)."))
        }
        val today = todayDate()
        val existing = getAttendanceForUserOnDate(user.id, today)
        if (existing != null && existing.status == AttendanceStatus.PRESENT_OFFICE) {
            return Result.failure(IllegalStateException("You are already marked Present at Office today."))
        }
        if (existing != null && existing.status == AttendanceStatus.PRESENT_WFH) {
            return Result.failure(IllegalStateException("Your WFH attendance is already approved for today."))
        }

        val nowTime = currentTimeHHmm()
        val (isLate, lateMins) = computeLateStatus(nowTime, user.shiftStart.ifBlank { office.shiftStartTime }, office.lateGraceMinutes)

        val record = AttendanceRecord(
            id = existing?.id ?: "att_${user.id}_$today",
            userId = user.id,
            date = today,
            status = AttendanceStatus.WFH_PENDING,
            workMode = "WFH",
            checkInTime = nowTime,
            checkOutTime = null,
            workingMinutes = 0,
            isLate = isLate,
            lateMinutes = lateMins,
            checkInLat = latitude,
            checkInLng = longitude,
            distanceMeters = distanceMeters,
            isMockDetected = false,
            biometricVerified = biometricVerified,
            wfhReason = trimmedReason,
            updatedAt = System.currentTimeMillis(),
            syncStatus = SyncStatus.PENDING
        )
        upsertAttendance(record)
        return Result.success(record)
    }

    fun markCheckOut(userId: String): Result<AttendanceRecord> {
        val today = todayDate()
        val existing = getAttendanceForUserOnDate(userId, today)
            ?: return Result.failure(IllegalStateException("No check-in found for today."))

        if (!existing.status.isCountedPresent) {
            return Result.failure(IllegalStateException("Check-out is only available after Present / Approved WFH check-in."))
        }

        val outTime = currentTimeHHmm()
        val inMins = parseMinutesFromMidnight(existing.checkInTime) ?: 0
        val outMins = parseMinutesFromMidnight(outTime) ?: inMins
        val duration = (outMins - inMins).coerceAtLeast(1)

        val updated = existing.copy(
            checkOutTime = outTime,
            workingMinutes = duration,
            updatedAt = System.currentTimeMillis(),
            syncStatus = SyncStatus.PENDING
        )
        upsertAttendance(updated)
        return Result.success(updated)
    }

    fun decideWfhRequest(recordId: String, approver: User, approve: Boolean, remark: String): Result<AttendanceRecord> {
        val existing = dbHelper.readableDatabase.rawQuery(
            "SELECT * FROM ${AttendanceDbHelper.TABLE_ATTENDANCE} WHERE id = ?", arrayOf(recordId)
        ).use { c -> if (c.moveToFirst()) cursorToAttendance(c) else null }
            ?: return Result.failure(IllegalArgumentException("Attendance record not found."))

        val updated = existing.copy(
            status = if (approve) AttendanceStatus.PRESENT_WFH else AttendanceStatus.WFH_REJECTED,
            approvedByUserId = approver.id,
            approvedByName = approver.fullName,
            approvalRemark = remark.trim().ifBlank { if (approve) "Approved" else "Rejected" },
            approvalTime = currentTimeHHmm(),
            updatedAt = System.currentTimeMillis(),
            syncStatus = SyncStatus.PENDING
        )
        upsertAttendance(updated)
        return Result.success(updated)
    }

    fun adminOverrideAttendance(
        admin: User,
        targetUserId: String,
        date: String,
        status: AttendanceStatus,
        checkInTime: String?,
        checkOutTime: String?,
        remark: String
    ): Result<AttendanceRecord> {
        if (admin.role != UserRole.ADMIN) {
            return Result.failure(SecurityException("Only Admin can edit or override attendance."))
        }
        val existing = getAttendanceForUserOnDate(targetUserId, date)
        val cleanIn = checkInTime?.trim()?.take(5)?.ifBlank { null }
        val cleanOut = checkOutTime?.trim()?.take(5)?.ifBlank { null }
        val inMins = parseMinutesFromMidnight(cleanIn)
        val outMins = parseMinutesFromMidnight(cleanOut)
        val workMins = if (inMins != null && outMins != null && outMins > inMins) {
            outMins - inMins
        } else if (status == AttendanceStatus.HALF_DAY) {
            240
        } else {
            existing?.workingMinutes ?: 0
        }

        val office = getOfficeConfig()
        val targetUser = getUserById(targetUserId)
        val (isLate, lateMins) = if (status.isCountedPresent && cleanIn != null) {
            computeLateStatus(cleanIn, targetUser?.shiftStart ?: office.shiftStartTime, office.lateGraceMinutes)
        } else {
            false to 0
        }

        val record = AttendanceRecord(
            id = existing?.id ?: "att_${targetUserId}_$date",
            userId = targetUserId,
            date = date,
            status = status,
            workMode = when (status) {
                AttendanceStatus.PRESENT_WFH, AttendanceStatus.WFH_PENDING, AttendanceStatus.WFH_REJECTED -> "WFH"
                else -> "ADMIN_OVERRIDE"
            },
            checkInTime = if (status == AttendanceStatus.ABSENT || status == AttendanceStatus.ON_LEAVE) null else cleanIn ?: existing?.checkInTime ?: "09:30",
            checkOutTime = if (status == AttendanceStatus.ABSENT || status == AttendanceStatus.ON_LEAVE) null else cleanOut ?: existing?.checkOutTime,
            workingMinutes = if (status == AttendanceStatus.ABSENT || status == AttendanceStatus.ON_LEAVE) 0 else workMins,
            isLate = isLate,
            lateMinutes = lateMins,
            checkInLat = existing?.checkInLat,
            checkInLng = existing?.checkInLng,
            distanceMeters = existing?.distanceMeters,
            biometricVerified = existing?.biometricVerified ?: false,
            wfhReason = existing?.wfhReason,
            approvedByUserId = admin.id,
            approvedByName = "${admin.fullName} (Admin)",
            approvalRemark = remark.trim().ifBlank { "Updated by Admin" },
            approvalTime = currentTimeHHmm(),
            updatedAt = System.currentTimeMillis(),
            syncStatus = SyncStatus.PENDING
        )
        upsertAttendance(record)
        return Result.success(record)
    }

    fun upsertAttendance(record: AttendanceRecord) {
        dbHelper.writableDatabase.insertWithOnConflict(
            AttendanceDbHelper.TABLE_ATTENDANCE, null, attendanceToContentValues(record), SQLiteDatabase.CONFLICT_REPLACE
        )
    }

    private fun computeLateStatus(checkInHHmm: String, shiftStartHHmm: String, graceMinutes: Int): Pair<Boolean, Int> {
        val checkIn = parseMinutesFromMidnight(checkInHHmm) ?: return false to 0
        val shiftStart = parseMinutesFromMidnight(shiftStartHHmm) ?: return false to 0
        val diff = checkIn - shiftStart
        return if (diff > graceMinutes) (true to diff) else (false to 0)
    }

    // ─── Holidays CRUD (OHC Style + 1-Tap Add All Sundays) ─────────────────
    fun getAllHolidays(): List<Holiday> {
        val list = mutableListOf<Holiday>()
        dbHelper.readableDatabase.rawQuery(
            "SELECT * FROM ${AttendanceDbHelper.TABLE_HOLIDAYS} ORDER BY date ASC", null
        ).use { c ->
            while (c.moveToNext()) {
                list.add(
                    Holiday(
                        id = c.getString(c.getColumnIndexOrThrow("id")),
                        date = c.getString(c.getColumnIndexOrThrow("date")),
                        name = c.getString(c.getColumnIndexOrThrow("name")),
                        updatedAt = c.getLong(c.getColumnIndexOrThrow("updated_at")),
                        syncStatus = SyncStatus.fromString(c.getString(c.getColumnIndexOrThrow("sync_status")))
                    )
                )
            }
        }
        return list
    }

    fun getHolidayForDate(date: String): Holiday? {
        dbHelper.readableDatabase.rawQuery(
            "SELECT * FROM ${AttendanceDbHelper.TABLE_HOLIDAYS} WHERE date = ?", arrayOf(date)
        ).use { c ->
            return if (c.moveToFirst()) {
                Holiday(
                    id = c.getString(c.getColumnIndexOrThrow("id")),
                    date = c.getString(c.getColumnIndexOrThrow("date")),
                    name = c.getString(c.getColumnIndexOrThrow("name")),
                    updatedAt = c.getLong(c.getColumnIndexOrThrow("updated_at")),
                    syncStatus = SyncStatus.fromString(c.getString(c.getColumnIndexOrThrow("sync_status")))
                )
            } else null
        }
    }

    fun addHoliday(date: String, name: String): Result<Holiday> {
        val cleanDate = date.trim()
        val cleanName = name.trim()
        if (!Regex("\\d{4}-\\d{2}-\\d{2}").matches(cleanDate)) {
            return Result.failure(IllegalArgumentException("Use YYYY-MM-DD date format (e.g., 2026-12-25)"))
        }
        if (cleanName.isBlank()) {
            return Result.failure(IllegalArgumentException("Please enter holiday name."))
        }
        val hol = Holiday(id = "hol_$cleanDate", date = cleanDate, name = cleanName)
        val cv = ContentValues().apply {
            put("id", hol.id)
            put("date", hol.date)
            put("name", hol.name)
            put("updated_at", hol.updatedAt)
            put("sync_status", SyncStatus.PENDING.name)
        }
        dbHelper.writableDatabase.insertWithOnConflict(AttendanceDbHelper.TABLE_HOLIDAYS, null, cv, SQLiteDatabase.CONFLICT_REPLACE)
        return Result.success(hol)
    }

    fun deleteHoliday(id: String) {
        dbHelper.writableDatabase.delete(AttendanceDbHelper.TABLE_HOLIDAYS, "id = ?", arrayOf(id))
    }

    fun addAllSundaysForMonth(yearMonth: String): Int {
        val parts = yearMonth.split("-")
        val year = parts.getOrNull(0)?.toIntOrNull() ?: Calendar.getInstance().get(Calendar.YEAR)
        val monthIdx = (parts.getOrNull(1)?.toIntOrNull() ?: (Calendar.getInstance().get(Calendar.MONTH) + 1)) - 1
        val cal = Calendar.getInstance().apply {
            set(Calendar.YEAR, year)
            set(Calendar.MONTH, monthIdx)
            set(Calendar.DAY_OF_MONTH, 1)
        }
        val maxDay = cal.getActualMaximum(Calendar.DAY_OF_MONTH)
        val fmt = SimpleDateFormat("yyyy-MM-dd", Locale.US)
        var added = 0
        for (d in 1..maxDay) {
            cal.set(Calendar.DAY_OF_MONTH, d)
            if (cal.get(Calendar.DAY_OF_WEEK) == Calendar.SUNDAY) {
                val dateStr = fmt.format(cal.time)
                addHoliday(dateStr, "Sunday Weekly Off")
                added++
            }
        }
        return added
    }

    // ─── Leave Requests CRUD & Approval ────────────────────────────────────
    fun getLeaveRequests(forUser: User): List<Pair<LeaveRequest, User>> {
        val users = getAllUsers().associateBy { it.id }
        val list = mutableListOf<Pair<LeaveRequest, User>>()
        dbHelper.readableDatabase.rawQuery(
            "SELECT * FROM ${AttendanceDbHelper.TABLE_LEAVE_REQUESTS} ORDER BY CASE WHEN status = 'PENDING' THEN 0 ELSE 1 END, created_at DESC",
            null
        ).use { c ->
            while (c.moveToNext()) {
                val req = LeaveRequest(
                    id = c.getString(c.getColumnIndexOrThrow("id")),
                    userId = c.getString(c.getColumnIndexOrThrow("user_id")),
                    fromDate = c.getString(c.getColumnIndexOrThrow("from_date")),
                    toDate = c.getString(c.getColumnIndexOrThrow("to_date")),
                    leaveType = c.getString(c.getColumnIndexOrThrow("leave_type")),
                    reason = c.getString(c.getColumnIndexOrThrow("reason")),
                    status = RequestStatus.fromString(c.getString(c.getColumnIndexOrThrow("status"))),
                    reviewedByName = c.getString(c.getColumnIndexOrThrow("reviewed_by_name")),
                    reviewRemark = c.getString(c.getColumnIndexOrThrow("review_remark")),
                    createdAt = c.getLong(c.getColumnIndexOrThrow("created_at")),
                    updatedAt = c.getLong(c.getColumnIndexOrThrow("updated_at")),
                    syncStatus = SyncStatus.fromString(c.getString(c.getColumnIndexOrThrow("sync_status")))
                )
                val emp = users[req.userId] ?: continue
                val allowed = when (forUser.role) {
                    UserRole.ADMIN -> true
                    UserRole.MANAGER -> emp.managerId == forUser.id || emp.id == forUser.id
                    UserRole.EMPLOYEE -> emp.id == forUser.id
                }
                if (allowed) list.add(req to emp)
            }
        }
        return list
    }

    fun submitLeaveRequest(userId: String, fromDate: String, toDate: String, leaveType: String, reason: String): Result<LeaveRequest> {
        if (!Regex("\\d{4}-\\d{2}-\\d{2}").matches(fromDate.trim()) || !Regex("\\d{4}-\\d{2}-\\d{2}").matches(toDate.trim())) {
            return Result.failure(IllegalArgumentException("Use YYYY-MM-DD date format."))
        }
        if (reason.trim().length < 3) {
            return Result.failure(IllegalArgumentException("Please enter a leave reason."))
        }
        val req = LeaveRequest(
            id = "lv_${UUID.randomUUID().toString().take(8)}",
            userId = userId,
            fromDate = fromDate.trim(),
            toDate = toDate.trim(),
            leaveType = leaveType.trim().ifBlank { "Casual Leave" },
            reason = reason.trim()
        )
        val cv = ContentValues().apply {
            put("id", req.id)
            put("user_id", req.userId)
            put("from_date", req.fromDate)
            put("to_date", req.toDate)
            put("leave_type", req.leaveType)
            put("reason", req.reason)
            put("status", req.status.name)
            put("created_at", req.createdAt)
            put("updated_at", req.updatedAt)
            put("sync_status", SyncStatus.PENDING.name)
        }
        dbHelper.writableDatabase.insertWithOnConflict(AttendanceDbHelper.TABLE_LEAVE_REQUESTS, null, cv, SQLiteDatabase.CONFLICT_REPLACE)
        return Result.success(req)
    }

    fun decideLeaveRequest(requestId: String, approver: User, approve: Boolean, remark: String): Result<Unit> {
        val db = dbHelper.writableDatabase
        var userId: String? = null
        var fromDate: String? = null
        var toDate: String? = null
        db.rawQuery("SELECT user_id, from_date, to_date FROM ${AttendanceDbHelper.TABLE_LEAVE_REQUESTS} WHERE id = ?", arrayOf(requestId)).use { c ->
            if (c.moveToFirst()) {
                userId = c.getString(0)
                fromDate = c.getString(1)
                toDate = c.getString(2)
            }
        }
        if (userId == null) return Result.failure(IllegalArgumentException("Leave request not found."))

        val cv = ContentValues().apply {
            put("status", if (approve) RequestStatus.APPROVED.name else RequestStatus.REJECTED.name)
            put("reviewed_by_name", approver.fullName)
            put("review_remark", remark.trim().ifBlank { if (approve) "Leave Approved" else "Leave Rejected" })
            put("updated_at", System.currentTimeMillis())
            put("sync_status", SyncStatus.PENDING.name)
        }
        db.update(AttendanceDbHelper.TABLE_LEAVE_REQUESTS, cv, "id = ?", arrayOf(requestId))

        // If approved, mark attendance dates in range as ON_LEAVE
        if (approve && fromDate != null && toDate != null) {
            markDatesAsOnLeave(userId!!, fromDate!!, toDate!!, approver, remark.ifBlank { "Approved Leave" })
        }
        return Result.success(Unit)
    }

    private fun markDatesAsOnLeave(userId: String, fromDate: String, toDate: String, approver: User, remark: String) {
        try {
            val fmt = SimpleDateFormat("yyyy-MM-dd", Locale.US)
            val start = fmt.parse(fromDate) ?: return
            val end = fmt.parse(toDate) ?: return
            val cal = Calendar.getInstance().apply { time = start }
            var safety = 0
            while (!cal.time.after(end) && safety < 31) {
                val dStr = fmt.format(cal.time)
                upsertAttendance(
                    AttendanceRecord(
                        id = "att_${userId}_$dStr",
                        userId = userId,
                        date = dStr,
                        status = AttendanceStatus.ON_LEAVE,
                        workMode = "LEAVE",
                        approvedByUserId = approver.id,
                        approvedByName = approver.fullName,
                        approvalRemark = remark,
                        approvalTime = currentTimeHHmm()
                    )
                )
                cal.add(Calendar.DAY_OF_YEAR, 1)
                safety++
            }
        } catch (_: Exception) {}
    }

    // ─── Salary Advance Requests CRUD ──────────────────────────────────────
    fun getSalaryAdvances(forUser: User): List<Pair<SalaryAdvanceRequest, User>> {
        val users = getAllUsers().associateBy { it.id }
        val list = mutableListOf<Pair<SalaryAdvanceRequest, User>>()
        dbHelper.readableDatabase.rawQuery(
            "SELECT * FROM ${AttendanceDbHelper.TABLE_SALARY_ADVANCES} ORDER BY CASE WHEN status = 'PENDING' THEN 0 ELSE 1 END, created_at DESC",
            null
        ).use { c ->
            while (c.moveToNext()) {
                val req = SalaryAdvanceRequest(
                    id = c.getString(c.getColumnIndexOrThrow("id")),
                    userId = c.getString(c.getColumnIndexOrThrow("user_id")),
                    amount = c.getDouble(c.getColumnIndexOrThrow("amount")),
                    requestDate = c.getString(c.getColumnIndexOrThrow("request_date")),
                    reason = c.getString(c.getColumnIndexOrThrow("reason")),
                    status = RequestStatus.fromString(c.getString(c.getColumnIndexOrThrow("status"))),
                    reviewedByName = c.getString(c.getColumnIndexOrThrow("reviewed_by_name")),
                    reviewRemark = c.getString(c.getColumnIndexOrThrow("review_remark")),
                    createdAt = c.getLong(c.getColumnIndexOrThrow("created_at")),
                    updatedAt = c.getLong(c.getColumnIndexOrThrow("updated_at")),
                    syncStatus = SyncStatus.fromString(c.getString(c.getColumnIndexOrThrow("sync_status")))
                )
                val emp = users[req.userId] ?: continue
                val allowed = when (forUser.role) {
                    UserRole.ADMIN -> true
                    UserRole.MANAGER -> emp.managerId == forUser.id || emp.id == forUser.id
                    UserRole.EMPLOYEE -> emp.id == forUser.id
                }
                if (allowed) list.add(req to emp)
            }
        }
        return list
    }

    fun getAllSalaryAdvances(): List<Pair<SalaryAdvanceRequest, User>> {
        val users = getAllUsers().associateBy { it.id }
        val list = mutableListOf<Pair<SalaryAdvanceRequest, User>>()
        dbHelper.readableDatabase.rawQuery(
            "SELECT * FROM ${AttendanceDbHelper.TABLE_SALARY_ADVANCES} ORDER BY request_date DESC, created_at DESC", null
        ).use { c ->
            while (c.moveToNext()) {
                val req = SalaryAdvanceRequest(
                    id = c.getString(c.getColumnIndexOrThrow("id")),
                    userId = c.getString(c.getColumnIndexOrThrow("user_id")),
                    amount = c.getDouble(c.getColumnIndexOrThrow("amount")),
                    requestDate = c.getString(c.getColumnIndexOrThrow("request_date")),
                    reason = c.getString(c.getColumnIndexOrThrow("reason")),
                    status = RequestStatus.fromString(c.getString(c.getColumnIndexOrThrow("status"))),
                    reviewedByName = c.getString(c.getColumnIndexOrThrow("reviewed_by_name")),
                    reviewRemark = c.getString(c.getColumnIndexOrThrow("review_remark")),
                    createdAt = c.getLong(c.getColumnIndexOrThrow("created_at")),
                    updatedAt = c.getLong(c.getColumnIndexOrThrow("updated_at")),
                    syncStatus = SyncStatus.fromString(c.getString(c.getColumnIndexOrThrow("sync_status")))
                )
                val emp = users[req.userId] ?: continue
                list.add(req to emp)
            }
        }
        return list
    }

    fun submitSalaryAdvance(userId: String, amount: Double, reason: String): Result<SalaryAdvanceRequest> {
        if (amount <= 0.0) return Result.failure(IllegalArgumentException("Enter a valid advance amount (> 0)."))
        if (reason.trim().length < 3) return Result.failure(IllegalArgumentException("Please enter reason for salary advance."))
        val req = SalaryAdvanceRequest(
            id = "adv_${UUID.randomUUID().toString().take(8)}",
            userId = userId,
            amount = amount,
            requestDate = todayDate(),
            reason = reason.trim()
        )
        val cv = ContentValues().apply {
            put("id", req.id)
            put("user_id", req.userId)
            put("amount", req.amount)
            put("request_date", req.requestDate)
            put("reason", req.reason)
            put("status", req.status.name)
            put("created_at", req.createdAt)
            put("updated_at", req.updatedAt)
            put("sync_status", SyncStatus.PENDING.name)
        }
        dbHelper.writableDatabase.insertWithOnConflict(AttendanceDbHelper.TABLE_SALARY_ADVANCES, null, cv, SQLiteDatabase.CONFLICT_REPLACE)
        return Result.success(req)
    }

    fun decideSalaryAdvance(requestId: String, approver: User, status: RequestStatus, remark: String) {
        val cv = ContentValues().apply {
            put("status", status.name)
            put("reviewed_by_name", approver.fullName)
            put("review_remark", remark.trim().ifBlank { status.label })
            put("updated_at", System.currentTimeMillis())
            put("sync_status", SyncStatus.PENDING.name)
        }
        dbHelper.writableDatabase.update(AttendanceDbHelper.TABLE_SALARY_ADVANCES, cv, "id = ?", arrayOf(requestId))
    }

    // ─── Missed Punch Requests CRUD & Auto-Correction ──────────────────────
    fun getMissedPunchRequests(forUser: User): List<Pair<MissedPunchRequest, User>> {
        val users = getAllUsers().associateBy { it.id }
        val list = mutableListOf<Pair<MissedPunchRequest, User>>()
        dbHelper.readableDatabase.rawQuery(
            "SELECT * FROM ${AttendanceDbHelper.TABLE_MISSED_PUNCHES} ORDER BY CASE WHEN status = 'PENDING' THEN 0 ELSE 1 END, created_at DESC",
            null
        ).use { c ->
            while (c.moveToNext()) {
                val req = MissedPunchRequest(
                    id = c.getString(c.getColumnIndexOrThrow("id")),
                    userId = c.getString(c.getColumnIndexOrThrow("user_id")),
                    date = c.getString(c.getColumnIndexOrThrow("date")),
                    requestedInTime = c.getString(c.getColumnIndexOrThrow("requested_in_time")),
                    requestedOutTime = c.getString(c.getColumnIndexOrThrow("requested_out_time")),
                    reason = c.getString(c.getColumnIndexOrThrow("reason")),
                    status = RequestStatus.fromString(c.getString(c.getColumnIndexOrThrow("status"))),
                    reviewedByName = c.getString(c.getColumnIndexOrThrow("reviewed_by_name")),
                    reviewRemark = c.getString(c.getColumnIndexOrThrow("review_remark")),
                    createdAt = c.getLong(c.getColumnIndexOrThrow("created_at")),
                    updatedAt = c.getLong(c.getColumnIndexOrThrow("updated_at")),
                    syncStatus = SyncStatus.fromString(c.getString(c.getColumnIndexOrThrow("sync_status")))
                )
                val emp = users[req.userId] ?: continue
                val allowed = when (forUser.role) {
                    UserRole.ADMIN -> true
                    UserRole.MANAGER -> emp.managerId == forUser.id || emp.id == forUser.id
                    UserRole.EMPLOYEE -> emp.id == forUser.id
                }
                if (allowed) list.add(req to emp)
            }
        }
        return list
    }

    fun submitMissedPunchRequest(userId: String, date: String, inTime: String, outTime: String, reason: String): Result<MissedPunchRequest> {
        if (!Regex("\\d{4}-\\d{2}-\\d{2}").matches(date.trim())) {
            return Result.failure(IllegalArgumentException("Use YYYY-MM-DD date format."))
        }
        if (reason.trim().length < 3) {
            return Result.failure(IllegalArgumentException("Please enter reason for missed punch."))
        }
        val req = MissedPunchRequest(
            id = "mp_${UUID.randomUUID().toString().take(8)}",
            userId = userId,
            date = date.trim(),
            requestedInTime = inTime.trim().take(5).ifBlank { "09:30" },
            requestedOutTime = outTime.trim().take(5).ifBlank { "18:30" },
            reason = reason.trim()
        )
        val cv = ContentValues().apply {
            put("id", req.id)
            put("user_id", req.userId)
            put("date", req.date)
            put("requested_in_time", req.requestedInTime)
            put("requested_out_time", req.requestedOutTime)
            put("reason", req.reason)
            put("status", req.status.name)
            put("created_at", req.createdAt)
            put("updated_at", req.updatedAt)
            put("sync_status", SyncStatus.PENDING.name)
        }
        dbHelper.writableDatabase.insertWithOnConflict(AttendanceDbHelper.TABLE_MISSED_PUNCHES, null, cv, SQLiteDatabase.CONFLICT_REPLACE)
        return Result.success(req)
    }

    fun decideMissedPunchRequest(requestId: String, approver: User, approve: Boolean, remark: String): Result<Unit> {
        val db = dbHelper.writableDatabase
        var userId: String? = null
        var date: String? = null
        var inTime: String? = null
        var outTime: String? = null
        db.rawQuery(
            "SELECT user_id, date, requested_in_time, requested_out_time FROM ${AttendanceDbHelper.TABLE_MISSED_PUNCHES} WHERE id = ?",
            arrayOf(requestId)
        ).use { c ->
            if (c.moveToFirst()) {
                userId = c.getString(0)
                date = c.getString(1)
                inTime = c.getString(2)
                outTime = c.getString(3)
            }
        }
        if (userId == null) return Result.failure(IllegalArgumentException("Missed punch request not found."))

        val cv = ContentValues().apply {
            put("status", if (approve) RequestStatus.APPROVED.name else RequestStatus.REJECTED.name)
            put("reviewed_by_name", approver.fullName)
            put("review_remark", remark.trim().ifBlank { if (approve) "Missed punch corrected" else "Rejected" })
            put("updated_at", System.currentTimeMillis())
            put("sync_status", SyncStatus.PENDING.name)
        }
        db.update(AttendanceDbHelper.TABLE_MISSED_PUNCHES, cv, "id = ?", arrayOf(requestId))

        if (approve && date != null) {
            val inMins = parseMinutesFromMidnight(inTime) ?: 570
            val outMins = parseMinutesFromMidnight(outTime) ?: 1110
            val workMins = (outMins - inMins).coerceAtLeast(60)
            val office = getOfficeConfig()
            val emp = getUserById(userId!!)
            val (isLate, lateMins) = computeLateStatus(inTime ?: "09:30", emp?.shiftStart ?: office.shiftStartTime, office.lateGraceMinutes)
            val existing = getAttendanceForUserOnDate(userId!!, date!!)
            upsertAttendance(
                AttendanceRecord(
                    id = existing?.id ?: "att_${userId}_$date",
                    userId = userId!!,
                    date = date!!,
                    status = AttendanceStatus.PRESENT_OFFICE,
                    workMode = "MISSED_PUNCH",
                    checkInTime = inTime,
                    checkOutTime = outTime,
                    workingMinutes = workMins,
                    isLate = isLate,
                    lateMinutes = lateMins,
                    approvedByUserId = approver.id,
                    approvedByName = approver.fullName,
                    approvalRemark = remark.trim().ifBlank { "Missed Punch Approved" },
                    approvalTime = currentTimeHHmm()
                )
            )
        }
        return Result.success(Unit)
    }

    // ─── Rich Analytics & OHC 8-Card Overview ──────────────────────────────
    fun getCompanyDailyOverview(date: String = todayDate()): CompanyDailyOverview {
        val activeUsers = getAllUsers().filter { it.isActive }
        val records = getAttendanceByDate(date).associateBy { it.userId }
        var office = 0
        var wfhApproved = 0
        var wfhPending = 0
        var halfDay = 0
        var onLeave = 0
        var absent = 0
        var late = 0

        activeUsers.forEach { u ->
            val r = records[u.id]
            when (r?.status) {
                AttendanceStatus.PRESENT_OFFICE -> { office++; if (r.isLate) late++ }
                AttendanceStatus.PRESENT_WFH -> { wfhApproved++; if (r.isLate) late++ }
                AttendanceStatus.WFH_PENDING -> wfhPending++
                AttendanceStatus.HALF_DAY -> { halfDay++; if (r.isLate) late++ }
                AttendanceStatus.ON_LEAVE -> onLeave++
                AttendanceStatus.WFH_REJECTED, AttendanceStatus.ABSENT, null -> absent++
            }
        }

        val db = dbHelper.readableDatabase
        fun countPending(table: String): Int {
            db.rawQuery("SELECT COUNT(*) FROM $table WHERE status = 'PENDING'", null).use { c ->
                return if (c.moveToFirst()) c.getInt(0) else 0
            }
        }

        val todayHoliday = getHolidayForDate(date)?.name

        return CompanyDailyOverview(
            date = date,
            totalActiveEmployees = activeUsers.size,
            officePresentCount = office,
            wfhApprovedCount = wfhApproved,
            wfhPendingCount = wfhPending,
            halfDayCount = halfDay,
            onLeaveCount = onLeave,
            absentCount = absent,
            lateCount = late,
            pendingLeavesCount = countPending(AttendanceDbHelper.TABLE_LEAVE_REQUESTS),
            pendingAdvancesCount = countPending(AttendanceDbHelper.TABLE_SALARY_ADVANCES),
            pendingMissedPunchCount = countPending(AttendanceDbHelper.TABLE_MISSED_PUNCHES),
            todayHolidayName = todayHoliday
        )
    }

    fun getLast7WorkingDaysTrend(): List<DailyTrendPoint> {
        val activeUsers = getAllUsers().filter { it.isActive }
        val total = activeUsers.size.coerceAtLeast(1)
        val dateFmt = SimpleDateFormat("yyyy-MM-dd", Locale.US)
        val labelFmt = SimpleDateFormat("EEE", Locale.US)
        val points = mutableListOf<DailyTrendPoint>()
        var offset = 0
        while (points.size < 7 && offset < 14) {
            val cal = Calendar.getInstance().apply { add(Calendar.DAY_OF_YEAR, -offset) }
            offset++
            if (cal.get(Calendar.DAY_OF_WEEK) == Calendar.SUNDAY) continue
            val dStr = dateFmt.format(cal.time)
            val recs = getAttendanceByDate(dStr)
            val office = recs.count { it.status == AttendanceStatus.PRESENT_OFFICE || it.status == AttendanceStatus.HALF_DAY }
            val wfh = recs.count { it.status == AttendanceStatus.PRESENT_WFH }
            val absent = (total - office - wfh).coerceAtLeast(0)
            points.add(DailyTrendPoint(dStr, labelFmt.format(cal.time), office, wfh, absent, total))
        }
        return points.reversed()
    }

    fun getEmployeeMonthlyReport(userId: String, yearMonth: String): EmployeeMonthlyReport? {
        val user = getUserById(userId) ?: return null
        val manager = user.managerId?.let { getUserById(it) }
        val records = getAttendanceForUserInMonth(userId, yearMonth)

        val officeDays = records.count { it.status == AttendanceStatus.PRESENT_OFFICE }
        val wfhApproved = records.count { it.status == AttendanceStatus.PRESENT_WFH }
        val wfhPending = records.count { it.status == AttendanceStatus.WFH_PENDING }
        val wfhRejected = records.count { it.status == AttendanceStatus.WFH_REJECTED }
        val halfDays = records.count { it.status == AttendanceStatus.HALF_DAY }
        val leaveDays = records.count { it.status == AttendanceStatus.ON_LEAVE }
        val lateDays = records.count { it.isLate && it.status.isCountedPresent }
        val workingDaysInPeriod = countWorkingDaysUpToTodayInMonth(yearMonth).coerceAtLeast(records.size)
        val explicitAbsents = records.count { it.status == AttendanceStatus.ABSENT || it.status == AttendanceStatus.WFH_REJECTED }
        val accountedDays = officeDays + wfhApproved + halfDays + leaveDays + wfhPending + explicitAbsents
        val implicitAbsents = (workingDaysInPeriod - accountedDays).coerceAtLeast(0)
        val totalAbsent = explicitAbsents + implicitAbsents
        val totalWorkMins = records.sumOf { it.workingMinutes }

        return EmployeeMonthlyReport(
            user = user,
            managerName = manager?.fullName,
            yearMonth = yearMonth,
            totalWorkingDays = workingDaysInPeriod,
            officeDays = officeDays,
            wfhApprovedDays = wfhApproved,
            wfhPendingDays = wfhPending,
            wfhRejectedDays = wfhRejected,
            halfDays = halfDays,
            leaveDays = leaveDays,
            absentDays = totalAbsent,
            lateDays = lateDays,
            totalWorkingMinutes = totalWorkMins,
            records = records
        )
    }

    fun getDepartmentStats(yearMonth: String): List<DepartmentStats> {
        val activeUsers = getAllUsers().filter { it.isActive }
        val todayRecs = getAttendanceByDate(todayDate()).associateBy { it.userId }
        return activeUsers.groupBy { it.department }.map { (dept, members) ->
            val presentToday = members.count { todayRecs[it.id]?.status?.isCountedPresent == true }
            val avgRate = members.mapNotNull { getEmployeeMonthlyReport(it.id, yearMonth)?.attendancePercent }
                .takeIf { it.isNotEmpty() }?.average()?.toFloat() ?: 0f
            DepartmentStats(dept, members.size, presentToday, avgRate)
        }.sortedByDescending { it.monthlyAttendanceRate }
    }

    private fun countWorkingDaysUpToTodayInMonth(yearMonth: String): Int {
        val parts = yearMonth.split("-")
        if (parts.size != 2) return 22
        val year = parts[0].toIntOrNull() ?: return 22
        val month = (parts[1].toIntOrNull() ?: return 22) - 1
        val cal = Calendar.getInstance().apply {
            set(Calendar.YEAR, year)
            set(Calendar.MONTH, month)
            set(Calendar.DAY_OF_MONTH, 1)
        }
        val today = Calendar.getInstance()
        val maxDay = if (year == today.get(Calendar.YEAR) && month == today.get(Calendar.MONTH)) {
            today.get(Calendar.DAY_OF_MONTH)
        } else {
            cal.getActualMaximum(Calendar.DAY_OF_MONTH)
        }
        var count = 0
        for (d in 1..maxDay) {
            cal.set(Calendar.DAY_OF_MONTH, d)
            if (cal.get(Calendar.DAY_OF_WEEK) != Calendar.SUNDAY) count++
        }
        return count.coerceAtLeast(1)
    }

    // ─── Firebase Config & Sync Helpers ────────────────────────────────────
    fun getFirebaseConfig(): FirebaseConfig {
        dbHelper.readableDatabase.rawQuery("SELECT * FROM ${AttendanceDbHelper.TABLE_FIREBASE_CONFIG} WHERE id = 1", null).use { c ->
            if (c.moveToFirst()) {
                return FirebaseConfig(
                    isEnabled = c.getInt(c.getColumnIndexOrThrow("is_enabled")) == 1,
                    projectId = c.getString(c.getColumnIndexOrThrow("project_id")),
                    apiKey = c.getString(c.getColumnIndexOrThrow("api_key")),
                    appId = c.getString(c.getColumnIndexOrThrow("app_id")),
                    autoSync = c.getInt(c.getColumnIndexOrThrow("auto_sync")) == 1,
                    lastSyncedAt = c.getLong(c.getColumnIndexOrThrow("last_synced_at")),
                    lastSyncSummary = c.getString(c.getColumnIndexOrThrow("last_sync_summary"))
                )
            }
        }
        return FirebaseConfig(
            isEnabled = true,
            projectId = DefaultFirebaseConfig.PROJECT_ID,
            apiKey = DefaultFirebaseConfig.API_KEY,
            appId = DefaultFirebaseConfig.APP_ID,
            autoSync = true,
            lastSyncedAt = 0L,
            lastSyncSummary = "Connected to ${DefaultFirebaseConfig.PROJECT_ID} • Live Sync Active"
        )
    }

    fun saveFirebaseConfig(config: FirebaseConfig) {
        val cv = ContentValues().apply {
            put("id", 1)
            put("is_enabled", if (config.isEnabled) 1 else 0)
            put("project_id", config.projectId.trim())
            put("api_key", config.apiKey.trim())
            put("app_id", config.appId.trim())
            put("auto_sync", if (config.autoSync) 1 else 0)
            put("last_synced_at", config.lastSyncedAt)
            put("last_sync_summary", config.lastSyncSummary)
        }
        dbHelper.writableDatabase.insertWithOnConflict(AttendanceDbHelper.TABLE_FIREBASE_CONFIG, null, cv, SQLiteDatabase.CONFLICT_REPLACE)
    }

    fun getPendingSyncCounts(): Triple<Int, Int, Int> {
        val db = dbHelper.readableDatabase
        fun countTable(table: String): Int {
            db.rawQuery("SELECT COUNT(*) FROM $table WHERE sync_status != 'SYNCED'", null).use { c ->
                return if (c.moveToFirst()) c.getInt(0) else 0
            }
        }
        val otherCount = countTable(AttendanceDbHelper.TABLE_OFFICE_CONFIG) +
            countTable(AttendanceDbHelper.TABLE_HOLIDAYS) +
            countTable(AttendanceDbHelper.TABLE_LEAVE_REQUESTS) +
            countTable(AttendanceDbHelper.TABLE_SALARY_ADVANCES) +
            countTable(AttendanceDbHelper.TABLE_MISSED_PUNCHES)
        return Triple(
            countTable(AttendanceDbHelper.TABLE_USERS),
            countTable(AttendanceDbHelper.TABLE_ATTENDANCE),
            otherCount
        )
    }

    fun getPendingHolidays(): List<Holiday> {
        val list = mutableListOf<Holiday>()
        dbHelper.readableDatabase.rawQuery(
            "SELECT * FROM ${AttendanceDbHelper.TABLE_HOLIDAYS} WHERE sync_status != 'SYNCED'", null
        ).use { c ->
            while (c.moveToNext()) {
                list.add(
                    Holiday(
                        id = c.getString(c.getColumnIndexOrThrow("id")),
                        date = c.getString(c.getColumnIndexOrThrow("date")),
                        name = c.getString(c.getColumnIndexOrThrow("name")),
                        updatedAt = c.getLong(c.getColumnIndexOrThrow("updated_at")),
                        syncStatus = SyncStatus.fromString(c.getString(c.getColumnIndexOrThrow("sync_status")))
                    )
                )
            }
        }
        return list
    }

    fun upsertHolidayFromCloud(h: Holiday) {
        val cv = ContentValues().apply {
            put("id", h.id)
            put("date", h.date)
            put("name", h.name)
            put("updated_at", h.updatedAt)
            put("sync_status", SyncStatus.SYNCED.name)
        }
        dbHelper.writableDatabase.insertWithOnConflict(AttendanceDbHelper.TABLE_HOLIDAYS, null, cv, SQLiteDatabase.CONFLICT_REPLACE)
    }

    fun getPendingLeaveRequests(): List<LeaveRequest> {
        val list = mutableListOf<LeaveRequest>()
        dbHelper.readableDatabase.rawQuery(
            "SELECT * FROM ${AttendanceDbHelper.TABLE_LEAVE_REQUESTS} WHERE sync_status != 'SYNCED'", null
        ).use { c ->
            while (c.moveToNext()) {
                list.add(
                    LeaveRequest(
                        id = c.getString(c.getColumnIndexOrThrow("id")),
                        userId = c.getString(c.getColumnIndexOrThrow("user_id")),
                        fromDate = c.getString(c.getColumnIndexOrThrow("from_date")),
                        toDate = c.getString(c.getColumnIndexOrThrow("to_date")),
                        leaveType = c.getString(c.getColumnIndexOrThrow("leave_type")),
                        reason = c.getString(c.getColumnIndexOrThrow("reason")),
                        status = RequestStatus.fromString(c.getString(c.getColumnIndexOrThrow("status"))),
                        reviewedByName = c.getString(c.getColumnIndexOrThrow("reviewed_by_name")),
                        reviewRemark = c.getString(c.getColumnIndexOrThrow("review_remark")),
                        createdAt = c.getLong(c.getColumnIndexOrThrow("created_at")),
                        updatedAt = c.getLong(c.getColumnIndexOrThrow("updated_at")),
                        syncStatus = SyncStatus.fromString(c.getString(c.getColumnIndexOrThrow("sync_status")))
                    )
                )
            }
        }
        return list
    }

    fun upsertLeaveFromCloud(req: LeaveRequest) {
        if (getUserById(req.userId) == null) return
        val cv = ContentValues().apply {
            put("id", req.id)
            put("user_id", req.userId)
            put("from_date", req.fromDate)
            put("to_date", req.toDate)
            put("leave_type", req.leaveType)
            put("reason", req.reason)
            put("status", req.status.name)
            put("reviewed_by_name", req.reviewedByName)
            put("review_remark", req.reviewRemark)
            put("created_at", req.createdAt)
            put("updated_at", req.updatedAt)
            put("sync_status", SyncStatus.SYNCED.name)
        }
        dbHelper.writableDatabase.insertWithOnConflict(AttendanceDbHelper.TABLE_LEAVE_REQUESTS, null, cv, SQLiteDatabase.CONFLICT_REPLACE)
    }

    fun getPendingSalaryAdvances(): List<SalaryAdvanceRequest> {
        val list = mutableListOf<SalaryAdvanceRequest>()
        dbHelper.readableDatabase.rawQuery(
            "SELECT * FROM ${AttendanceDbHelper.TABLE_SALARY_ADVANCES} WHERE sync_status != 'SYNCED'", null
        ).use { c ->
            while (c.moveToNext()) {
                list.add(
                    SalaryAdvanceRequest(
                        id = c.getString(c.getColumnIndexOrThrow("id")),
                        userId = c.getString(c.getColumnIndexOrThrow("user_id")),
                        amount = c.getDouble(c.getColumnIndexOrThrow("amount")),
                        requestDate = c.getString(c.getColumnIndexOrThrow("request_date")),
                        reason = c.getString(c.getColumnIndexOrThrow("reason")),
                        status = RequestStatus.fromString(c.getString(c.getColumnIndexOrThrow("status"))),
                        reviewedByName = c.getString(c.getColumnIndexOrThrow("reviewed_by_name")),
                        reviewRemark = c.getString(c.getColumnIndexOrThrow("review_remark")),
                        createdAt = c.getLong(c.getColumnIndexOrThrow("created_at")),
                        updatedAt = c.getLong(c.getColumnIndexOrThrow("updated_at")),
                        syncStatus = SyncStatus.fromString(c.getString(c.getColumnIndexOrThrow("sync_status")))
                    )
                )
            }
        }
        return list
    }

    fun upsertAdvanceFromCloud(req: SalaryAdvanceRequest) {
        if (getUserById(req.userId) == null) return
        val cv = ContentValues().apply {
            put("id", req.id)
            put("user_id", req.userId)
            put("amount", req.amount)
            put("request_date", req.requestDate)
            put("reason", req.reason)
            put("status", req.status.name)
            put("reviewed_by_name", req.reviewedByName)
            put("review_remark", req.reviewRemark)
            put("created_at", req.createdAt)
            put("updated_at", req.updatedAt)
            put("sync_status", SyncStatus.SYNCED.name)
        }
        dbHelper.writableDatabase.insertWithOnConflict(AttendanceDbHelper.TABLE_SALARY_ADVANCES, null, cv, SQLiteDatabase.CONFLICT_REPLACE)
    }

    fun getPendingMissedPunches(): List<MissedPunchRequest> {
        val list = mutableListOf<MissedPunchRequest>()
        dbHelper.readableDatabase.rawQuery(
            "SELECT * FROM ${AttendanceDbHelper.TABLE_MISSED_PUNCHES} WHERE sync_status != 'SYNCED'", null
        ).use { c ->
            while (c.moveToNext()) {
                list.add(
                    MissedPunchRequest(
                        id = c.getString(c.getColumnIndexOrThrow("id")),
                        userId = c.getString(c.getColumnIndexOrThrow("user_id")),
                        date = c.getString(c.getColumnIndexOrThrow("date")),
                        requestedInTime = c.getString(c.getColumnIndexOrThrow("requested_in_time")),
                        requestedOutTime = c.getString(c.getColumnIndexOrThrow("requested_out_time")),
                        reason = c.getString(c.getColumnIndexOrThrow("reason")),
                        status = RequestStatus.fromString(c.getString(c.getColumnIndexOrThrow("status"))),
                        reviewedByName = c.getString(c.getColumnIndexOrThrow("reviewed_by_name")),
                        reviewRemark = c.getString(c.getColumnIndexOrThrow("review_remark")),
                        createdAt = c.getLong(c.getColumnIndexOrThrow("created_at")),
                        updatedAt = c.getLong(c.getColumnIndexOrThrow("updated_at")),
                        syncStatus = SyncStatus.fromString(c.getString(c.getColumnIndexOrThrow("sync_status")))
                    )
                )
            }
        }
        return list
    }

    fun upsertMissedPunchFromCloud(req: MissedPunchRequest) {
        if (getUserById(req.userId) == null) return
        val cv = ContentValues().apply {
            put("id", req.id)
            put("user_id", req.userId)
            put("date", req.date)
            put("requested_in_time", req.requestedInTime)
            put("requested_out_time", req.requestedOutTime)
            put("reason", req.reason)
            put("status", req.status.name)
            put("reviewed_by_name", req.reviewedByName)
            put("review_remark", req.reviewRemark)
            put("created_at", req.createdAt)
            put("updated_at", req.updatedAt)
            put("sync_status", SyncStatus.SYNCED.name)
        }
        dbHelper.writableDatabase.insertWithOnConflict(AttendanceDbHelper.TABLE_MISSED_PUNCHES, null, cv, SQLiteDatabase.CONFLICT_REPLACE)
    }

    fun getAttendanceUpdatedAt(id: String): Long {
        dbHelper.readableDatabase.rawQuery(
            "SELECT updated_at FROM ${AttendanceDbHelper.TABLE_ATTENDANCE} WHERE id = ?", arrayOf(id)
        ).use { c -> return if (c.moveToFirst()) c.getLong(0) else 0L }
    }

    fun getPendingUsers(): List<User> {
        val list = mutableListOf<User>()
        dbHelper.readableDatabase.rawQuery(
            "SELECT * FROM ${AttendanceDbHelper.TABLE_USERS} WHERE sync_status != 'SYNCED'", null
        ).use { c -> while (c.moveToNext()) list.add(cursorToUser(c)) }
        return list
    }

    fun getPendingAttendance(): List<AttendanceRecord> {
        val list = mutableListOf<AttendanceRecord>()
        dbHelper.readableDatabase.rawQuery(
            "SELECT * FROM ${AttendanceDbHelper.TABLE_ATTENDANCE} WHERE sync_status != 'SYNCED'", null
        ).use { c -> while (c.moveToNext()) list.add(cursorToAttendance(c)) }
        return list
    }

    fun markRecordSynced(table: String, id: String) {
        val cv = ContentValues().apply { put("sync_status", SyncStatus.SYNCED.name) }
        dbHelper.writableDatabase.update(table, cv, "id = ?", arrayOf(id))
    }

    fun markOfficeSynced() {
        val cv = ContentValues().apply { put("sync_status", SyncStatus.SYNCED.name) }
        dbHelper.writableDatabase.update(AttendanceDbHelper.TABLE_OFFICE_CONFIG, cv, "id = 1", null)
    }

    fun addSyncLog(direction: String, pushed: Int, pulled: Int, status: String, message: String) {
        val cv = ContentValues().apply {
            put("timestamp", System.currentTimeMillis())
            put("direction", direction)
            put("pushed_count", pushed)
            put("pulled_count", pulled)
            put("status", status)
            put("message", message)
        }
        dbHelper.writableDatabase.insert(AttendanceDbHelper.TABLE_SYNC_LOGS, null, cv)
    }

    fun getRecentSyncLogs(limit: Int = 15): List<SyncLog> {
        val list = mutableListOf<SyncLog>()
        dbHelper.readableDatabase.rawQuery(
            "SELECT * FROM ${AttendanceDbHelper.TABLE_SYNC_LOGS} ORDER BY timestamp DESC LIMIT $limit", null
        ).use { c ->
            while (c.moveToNext()) {
                list.add(
                    SyncLog(
                        id = c.getLong(c.getColumnIndexOrThrow("id")),
                        timestamp = c.getLong(c.getColumnIndexOrThrow("timestamp")),
                        direction = c.getString(c.getColumnIndexOrThrow("direction")),
                        pushedCount = c.getInt(c.getColumnIndexOrThrow("pushed_count")),
                        pulledCount = c.getInt(c.getColumnIndexOrThrow("pulled_count")),
                        status = c.getString(c.getColumnIndexOrThrow("status")),
                        message = c.getString(c.getColumnIndexOrThrow("message"))
                    )
                )
            }
        }
        return list
    }

    fun resetDemoDatabase() {
        dbHelper.resetDemoData()
        prefs.edit().putBoolean(KEY_DUMMY_DATA_CLEARED, false).apply()
    }

    fun clearAllDummyData(keepAdminUserId: String) {
        dbHelper.clearAllDummyData(keepAdminUserId)
        prefs.edit().putBoolean(KEY_DUMMY_DATA_CLEARED, true).apply()
    }

    /**
     * Replaces local untouched seed data on a fresh Employee/Manager phone when real company users
     * are pulled from Firebase Cloud during login.
     */
    fun wipeLocalDataForFreshCloudPull() {
        val db = dbHelper.writableDatabase
        db.delete(AttendanceDbHelper.TABLE_ATTENDANCE, null, null)
        db.delete(AttendanceDbHelper.TABLE_LEAVE_REQUESTS, null, null)
        db.delete(AttendanceDbHelper.TABLE_SALARY_ADVANCES, null, null)
        db.delete(AttendanceDbHelper.TABLE_MISSED_PUNCHES, null, null)
        db.delete(AttendanceDbHelper.TABLE_HOLIDAYS, null, null)
        db.delete(AttendanceDbHelper.TABLE_USERS, null, null)
        prefs.edit().putBoolean(KEY_DUMMY_DATA_CLEARED, true).apply()
    }

    fun clearAttendanceLogsOnly() = dbHelper.clearAttendanceLogsOnly()

    // ─── Mappers ───────────────────────────────────────────────────────────
    private fun cursorToUser(c: Cursor): User {
        val devIdx = c.getColumnIndex("registered_device_id")
        return User(
            id = c.getString(c.getColumnIndexOrThrow("id")),
            employeeCode = c.getString(c.getColumnIndexOrThrow("employee_code")),
            fullName = c.getString(c.getColumnIndexOrThrow("full_name")),
            email = c.getString(c.getColumnIndexOrThrow("email")),
            password = c.getString(c.getColumnIndexOrThrow("password")),
            department = c.getString(c.getColumnIndexOrThrow("department")),
            designation = c.getString(c.getColumnIndexOrThrow("designation")),
            phone = c.getString(c.getColumnIndexOrThrow("phone")),
            role = UserRole.fromString(c.getString(c.getColumnIndexOrThrow("role"))),
            managerId = c.getString(c.getColumnIndexOrThrow("manager_id")),
            shiftStart = c.getString(c.getColumnIndexOrThrow("shift_start")),
            shiftEnd = c.getString(c.getColumnIndexOrThrow("shift_end")),
            isActive = c.getInt(c.getColumnIndexOrThrow("is_active")) == 1,
            joinedDate = c.getString(c.getColumnIndexOrThrow("joined_date")),
            registeredDeviceId = if (devIdx >= 0) c.getString(devIdx) else null,
            updatedAt = c.getLong(c.getColumnIndexOrThrow("updated_at")),
            syncStatus = SyncStatus.fromString(c.getString(c.getColumnIndexOrThrow("sync_status")))
        )
    }

    private fun userToContentValues(u: User) = ContentValues().apply {
        put("id", u.id)
        put("employee_code", u.employeeCode)
        put("full_name", u.fullName)
        put("email", u.email)
        put("password", u.password)
        put("department", u.department)
        put("designation", u.designation)
        put("phone", u.phone)
        put("role", u.role.name)
        if (u.managerId != null) put("manager_id", u.managerId) else putNull("manager_id")
        put("shift_start", u.shiftStart)
        put("shift_end", u.shiftEnd)
        put("is_active", if (u.isActive) 1 else 0)
        put("joined_date", u.joinedDate)
        if (u.registeredDeviceId != null) put("registered_device_id", u.registeredDeviceId) else putNull("registered_device_id")
        put("updated_at", u.updatedAt)
        put("sync_status", u.syncStatus.name)
    }

    private fun cursorToAttendance(c: Cursor): AttendanceRecord {
        val latIdx = c.getColumnIndexOrThrow("check_in_lat")
        val lngIdx = c.getColumnIndexOrThrow("check_in_lng")
        val distIdx = c.getColumnIndexOrThrow("distance_meters")
        val bioIdx = c.getColumnIndex("biometric_verified")
        return AttendanceRecord(
            id = c.getString(c.getColumnIndexOrThrow("id")),
            userId = c.getString(c.getColumnIndexOrThrow("user_id")),
            date = c.getString(c.getColumnIndexOrThrow("date")),
            status = AttendanceStatus.fromString(c.getString(c.getColumnIndexOrThrow("status"))),
            workMode = c.getString(c.getColumnIndexOrThrow("work_mode")),
            checkInTime = c.getString(c.getColumnIndexOrThrow("check_in_time")),
            checkOutTime = c.getString(c.getColumnIndexOrThrow("check_out_time")),
            workingMinutes = c.getInt(c.getColumnIndexOrThrow("working_minutes")),
            isLate = c.getInt(c.getColumnIndexOrThrow("is_late")) == 1,
            lateMinutes = c.getInt(c.getColumnIndexOrThrow("late_minutes")),
            checkInLat = if (c.isNull(latIdx)) null else c.getDouble(latIdx),
            checkInLng = if (c.isNull(lngIdx)) null else c.getDouble(lngIdx),
            distanceMeters = if (c.isNull(distIdx)) null else c.getDouble(distIdx),
            isMockDetected = c.getInt(c.getColumnIndexOrThrow("is_mock_detected")) == 1,
            biometricVerified = if (bioIdx >= 0) c.getInt(bioIdx) == 1 else false,
            wfhReason = c.getString(c.getColumnIndexOrThrow("wfh_reason")),
            approvedByUserId = c.getString(c.getColumnIndexOrThrow("approved_by_user_id")),
            approvedByName = c.getString(c.getColumnIndexOrThrow("approved_by_name")),
            approvalRemark = c.getString(c.getColumnIndexOrThrow("approval_remark")),
            approvalTime = c.getString(c.getColumnIndexOrThrow("approval_time")),
            updatedAt = c.getLong(c.getColumnIndexOrThrow("updated_at")),
            syncStatus = SyncStatus.fromString(c.getString(c.getColumnIndexOrThrow("sync_status")))
        )
    }

    private fun attendanceToContentValues(r: AttendanceRecord) = ContentValues().apply {
        put("id", r.id)
        put("user_id", r.userId)
        put("date", r.date)
        put("status", r.status.name)
        put("work_mode", r.workMode)
        put("check_in_time", r.checkInTime)
        put("check_out_time", r.checkOutTime)
        put("working_minutes", r.workingMinutes)
        put("is_late", if (r.isLate) 1 else 0)
        put("late_minutes", r.lateMinutes)
        if (r.checkInLat != null) put("check_in_lat", r.checkInLat) else putNull("check_in_lat")
        if (r.checkInLng != null) put("check_in_lng", r.checkInLng) else putNull("check_in_lng")
        if (r.distanceMeters != null) put("distance_meters", r.distanceMeters) else putNull("distance_meters")
        put("is_mock_detected", if (r.isMockDetected) 1 else 0)
        put("biometric_verified", if (r.biometricVerified) 1 else 0)
        put("wfh_reason", r.wfhReason)
        put("approved_by_user_id", r.approvedByUserId)
        put("approved_by_name", r.approvedByName)
        put("approval_remark", r.approvalRemark)
        put("approval_time", r.approvalTime)
        put("updated_at", r.updatedAt)
        put("sync_status", r.syncStatus.name)
    }
}
