package com.pramod.attendpro.data.db

import android.content.ContentValues
import android.content.Context
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper
import com.pramod.attendpro.BuildConfig
import com.pramod.attendpro.data.model.AttendanceStatus
import com.pramod.attendpro.data.model.RequestStatus
import com.pramod.attendpro.data.model.SyncStatus
import com.pramod.attendpro.data.model.UserRole
import com.pramod.attendpro.data.sync.DefaultFirebaseConfig
import java.text.SimpleDateFormat
import java.util.Calendar
import java.util.Locale

class AttendanceDbHelper(context: Context) :
    SQLiteOpenHelper(context, DATABASE_NAME, null, DATABASE_VERSION) {

    companion object {
        const val DATABASE_NAME = "attendpro.db"
        const val DATABASE_VERSION = 4

        const val TABLE_USERS = "users"
        const val TABLE_ATTENDANCE = "attendance_records"
        const val TABLE_OFFICE_CONFIG = "office_config"
        const val TABLE_FIREBASE_CONFIG = "firebase_config"
        const val TABLE_SYNC_LOGS = "sync_logs"
        const val TABLE_HOLIDAYS = "holidays"
        const val TABLE_LEAVE_REQUESTS = "leave_requests"
        const val TABLE_SALARY_ADVANCES = "salary_advances"
        const val TABLE_MISSED_PUNCHES = "missed_punch_requests"
    }

    override fun onConfigure(db: SQLiteDatabase) {
        super.onConfigure(db)
        db.setForeignKeyConstraintsEnabled(true)
    }

    override fun onCreate(db: SQLiteDatabase) {
        db.execSQL(
            """
            CREATE TABLE $TABLE_USERS (
                id TEXT PRIMARY KEY,
                employee_code TEXT NOT NULL UNIQUE,
                full_name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password TEXT NOT NULL,
                department TEXT NOT NULL,
                designation TEXT NOT NULL,
                phone TEXT NOT NULL,
                role TEXT NOT NULL,
                manager_id TEXT,
                shift_start TEXT NOT NULL DEFAULT '09:30',
                shift_end TEXT NOT NULL DEFAULT '18:30',
                is_active INTEGER NOT NULL DEFAULT 1,
                joined_date TEXT NOT NULL,
                registered_device_id TEXT,
                updated_at INTEGER NOT NULL,
                sync_status TEXT NOT NULL DEFAULT 'PENDING'
            )
            """.trimIndent()
        )

        db.execSQL(
            """
            CREATE TABLE $TABLE_ATTENDANCE (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                date TEXT NOT NULL,
                status TEXT NOT NULL,
                work_mode TEXT NOT NULL,
                check_in_time TEXT,
                check_out_time TEXT,
                working_minutes INTEGER NOT NULL DEFAULT 0,
                is_late INTEGER NOT NULL DEFAULT 0,
                late_minutes INTEGER NOT NULL DEFAULT 0,
                check_in_lat REAL,
                check_in_lng REAL,
                distance_meters REAL,
                is_mock_detected INTEGER NOT NULL DEFAULT 0,
                biometric_verified INTEGER NOT NULL DEFAULT 0,
                wfh_reason TEXT,
                approved_by_user_id TEXT,
                approved_by_name TEXT,
                approval_remark TEXT,
                approval_time TEXT,
                updated_at INTEGER NOT NULL,
                sync_status TEXT NOT NULL DEFAULT 'PENDING',
                UNIQUE(user_id, date),
                FOREIGN KEY(user_id) REFERENCES $TABLE_USERS(id) ON DELETE CASCADE
            )
            """.trimIndent()
        )

        db.execSQL("CREATE INDEX idx_attendance_user_date ON $TABLE_ATTENDANCE(user_id, date)")
        db.execSQL("CREATE INDEX idx_attendance_date_status ON $TABLE_ATTENDANCE(date, status)")

        db.execSQL(
            """
            CREATE TABLE $TABLE_OFFICE_CONFIG (
                id INTEGER PRIMARY KEY,
                company_name TEXT NOT NULL,
                office_name TEXT NOT NULL,
                office_address TEXT NOT NULL,
                latitude REAL NOT NULL,
                longitude REAL NOT NULL,
                radius_meters REAL NOT NULL,
                shift_start_time TEXT NOT NULL,
                shift_end_time TEXT NOT NULL,
                late_grace_minutes INTEGER NOT NULL,
                block_mock_location INTEGER NOT NULL DEFAULT 1,
                require_wfh_reason INTEGER NOT NULL DEFAULT 1,
                require_fingerprint INTEGER NOT NULL DEFAULT 1,
                enforce_device_lock INTEGER NOT NULL DEFAULT 1,
                updated_at INTEGER NOT NULL,
                sync_status TEXT NOT NULL DEFAULT 'PENDING'
            )
            """.trimIndent()
        )

        db.execSQL(
            """
            CREATE TABLE $TABLE_FIREBASE_CONFIG (
                id INTEGER PRIMARY KEY,
                is_enabled INTEGER NOT NULL DEFAULT 0,
                project_id TEXT NOT NULL DEFAULT '',
                api_key TEXT NOT NULL DEFAULT '',
                app_id TEXT NOT NULL DEFAULT '',
                auto_sync INTEGER NOT NULL DEFAULT 1,
                last_synced_at INTEGER NOT NULL DEFAULT 0,
                last_sync_summary TEXT NOT NULL DEFAULT 'Not configured yet'
            )
            """.trimIndent()
        )

        db.execSQL(
            """
            CREATE TABLE $TABLE_SYNC_LOGS (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp INTEGER NOT NULL,
                direction TEXT NOT NULL,
                pushed_count INTEGER NOT NULL,
                pulled_count INTEGER NOT NULL,
                status TEXT NOT NULL,
                message TEXT NOT NULL
            )
            """.trimIndent()
        )

        createV2Tables(db)
        seedCleanAdminOnly(db)
    }

    private fun createV2Tables(db: SQLiteDatabase) {
        db.execSQL(
            """
            CREATE TABLE IF NOT EXISTS $TABLE_HOLIDAYS (
                id TEXT PRIMARY KEY,
                date TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL,
                updated_at INTEGER NOT NULL,
                sync_status TEXT NOT NULL DEFAULT 'PENDING'
            )
            """.trimIndent()
        )

        db.execSQL(
            """
            CREATE TABLE IF NOT EXISTS $TABLE_LEAVE_REQUESTS (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                from_date TEXT NOT NULL,
                to_date TEXT NOT NULL,
                leave_type TEXT NOT NULL,
                reason TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'PENDING',
                reviewed_by_name TEXT,
                review_remark TEXT,
                created_at INTEGER NOT NULL,
                updated_at INTEGER NOT NULL,
                sync_status TEXT NOT NULL DEFAULT 'PENDING',
                FOREIGN KEY(user_id) REFERENCES $TABLE_USERS(id) ON DELETE CASCADE
            )
            """.trimIndent()
        )

        db.execSQL(
            """
            CREATE TABLE IF NOT EXISTS $TABLE_SALARY_ADVANCES (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                amount REAL NOT NULL,
                request_date TEXT NOT NULL,
                reason TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'PENDING',
                reviewed_by_name TEXT,
                review_remark TEXT,
                created_at INTEGER NOT NULL,
                updated_at INTEGER NOT NULL,
                sync_status TEXT NOT NULL DEFAULT 'PENDING',
                FOREIGN KEY(user_id) REFERENCES $TABLE_USERS(id) ON DELETE CASCADE
            )
            """.trimIndent()
        )

        db.execSQL(
            """
            CREATE TABLE IF NOT EXISTS $TABLE_MISSED_PUNCHES (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                date TEXT NOT NULL,
                requested_in_time TEXT NOT NULL,
                requested_out_time TEXT NOT NULL,
                reason TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'PENDING',
                reviewed_by_name TEXT,
                review_remark TEXT,
                created_at INTEGER NOT NULL,
                updated_at INTEGER NOT NULL,
                sync_status TEXT NOT NULL DEFAULT 'PENDING',
                FOREIGN KEY(user_id) REFERENCES $TABLE_USERS(id) ON DELETE CASCADE
            )
            """.trimIndent()
        )
    }

    override fun onUpgrade(db: SQLiteDatabase, oldVersion: Int, newVersion: Int) {
        if (oldVersion < 2) {
            try { db.execSQL("ALTER TABLE $TABLE_USERS ADD COLUMN registered_device_id TEXT") } catch (_: Exception) {}
            try { db.execSQL("ALTER TABLE $TABLE_ATTENDANCE ADD COLUMN biometric_verified INTEGER NOT NULL DEFAULT 0") } catch (_: Exception) {}
            try { db.execSQL("ALTER TABLE $TABLE_OFFICE_CONFIG ADD COLUMN require_fingerprint INTEGER NOT NULL DEFAULT 1") } catch (_: Exception) {}
            try { db.execSQL("ALTER TABLE $TABLE_OFFICE_CONFIG ADD COLUMN enforce_device_lock INTEGER NOT NULL DEFAULT 1") } catch (_: Exception) {}
            createV2Tables(db)
            seedV2SampleExtras(db)
        }
        if (oldVersion < 3) {
            // Update default company name to OHC SERVICES matching client branding
            try {
                val cv = ContentValues().apply { put("company_name", "OHC SERVICES") }
                db.update(TABLE_OFFICE_CONFIG, cv, "id = 1", null)
            } catch (_: Exception) {}
        }
        if (oldVersion < 4) {
            // Auto-configure built-in Firebase project (virendermobileapp) if not already set
            try {
                val fbCv = ContentValues().apply {
                    put("is_enabled", 1)
                    put("project_id", DefaultFirebaseConfig.PROJECT_ID)
                    put("api_key", DefaultFirebaseConfig.API_KEY)
                    put("app_id", DefaultFirebaseConfig.APP_ID)
                    put("auto_sync", 1)
                    put("last_sync_summary", "Connected to virendermobileapp • Ready to sync")
                }
                db.update(TABLE_FIREBASE_CONFIG, fbCv, "id = 1 AND (project_id IS NULL OR project_id = '')", null)
            } catch (_: Exception) {}
        }
    }

    /**
     * Clean fresh-start seed: creates ONLY the default Admin account + Office Config + Built-in Firebase Config.
     * ZERO dummy employees or dummy attendance records on fresh install!
     */
    fun seedCleanAdminOnly(db: SQLiteDatabase) {
        val now = System.currentTimeMillis()

        val officeValues = ContentValues().apply {
            put("id", 1)
            put("company_name", if (BuildConfig.IS_TEST_ENV) "OHC SERVICES (TEST)" else "OHC SERVICES")
            put("office_name", if (BuildConfig.IS_TEST_ENV) "Test Office - Sandbox" else "Head Office - Main Branch")
            put("office_address", if (BuildConfig.IS_TEST_ENV) "Developer Test Location" else "Corporate Park, Sector 18, Main Road")
            put("latitude", 19.0760)
            put("longitude", 72.8777)
            put("radius_meters", 100.0)
            put("shift_start_time", "09:30")
            put("shift_end_time", "18:30")
            put("late_grace_minutes", 15)
            put("block_mock_location", 1)
            put("require_wfh_reason", 1)
            put("require_fingerprint", 1)
            put("enforce_device_lock", 1)
            put("updated_at", 1L) // Low timestamp so real cloud Office GPS always wins on pull
            put("sync_status", SyncStatus.SYNCED.name)
        }
        db.insertWithOnConflict(TABLE_OFFICE_CONFIG, null, officeValues, SQLiteDatabase.CONFLICT_REPLACE)

        val fbValues = ContentValues().apply {
            put("id", 1)
            put("is_enabled", 1)
            put("project_id", DefaultFirebaseConfig.PROJECT_ID)
            put("api_key", DefaultFirebaseConfig.API_KEY)
            put("app_id", DefaultFirebaseConfig.APP_ID)
            put("auto_sync", 1)
            put("last_synced_at", 0L)
            put("last_sync_summary", if (BuildConfig.IS_TEST_ENV) "Connected to TEST Sandbox (Isolated from Client)" else "Connected to ${DefaultFirebaseConfig.PROJECT_ID} • Live Sync Active")
        }
        db.insertWithOnConflict(TABLE_FIREBASE_CONFIG, null, fbValues, SQLiteDatabase.CONFLICT_REPLACE)

        val adminCv = ContentValues().apply {
            put("id", if (BuildConfig.IS_TEST_ENV) "test_admin_001" else "usr_admin_1")
            put("employee_code", if (BuildConfig.IS_TEST_ENV) "TEST-001" else "EMP001")
            put("full_name", if (BuildConfig.IS_TEST_ENV) "Test Admin" else "Admin")
            put("email", if (BuildConfig.IS_TEST_ENV) "admin@test.com" else "admin@company.com")
            put("password", "admin123")
            put("department", "Administration")
            put("designation", "Administrator")
            put("phone", "")
            put("role", UserRole.ADMIN.name)
            putNull("manager_id")
            put("shift_start", "09:30")
            put("shift_end", "18:30")
            put("is_active", 1)
            put("joined_date", SimpleDateFormat("yyyy-MM-dd", Locale.US).format(Calendar.getInstance().time))
            putNull("registered_device_id")
            put("updated_at", 1L) // Low timestamp so cloud Admin edits always win
            put("sync_status", SyncStatus.SYNCED.name)
        }
        db.insertWithOnConflict(TABLE_USERS, null, adminCv, SQLiteDatabase.CONFLICT_REPLACE)
    }

    fun seedInitialData(db: SQLiteDatabase) {
        val now = System.currentTimeMillis()

        // 1. Default Office Configuration
        val officeValues = ContentValues().apply {
            put("id", 1)
            put("company_name", "OHC SERVICES")
            put("office_name", "Head Office - Main Branch")
            put("office_address", "Corporate Park, Sector 18, Main Road")
            put("latitude", 19.0760)
            put("longitude", 72.8777)
            put("radius_meters", 100.0)
            put("shift_start_time", "09:30")
            put("shift_end_time", "18:30")
            put("late_grace_minutes", 15)
            put("block_mock_location", 1)
            put("require_wfh_reason", 1)
            put("require_fingerprint", 1)
            put("enforce_device_lock", 1)
            put("updated_at", now)
            put("sync_status", SyncStatus.PENDING.name)
        }
        db.insertWithOnConflict(TABLE_OFFICE_CONFIG, null, officeValues, SQLiteDatabase.CONFLICT_REPLACE)

        // 2. Built-in Pre-Configured Firebase Live Sync (Zero-Setup for Employees!)
        val fbValues = ContentValues().apply {
            put("id", 1)
            put("is_enabled", 1)
            put("project_id", DefaultFirebaseConfig.PROJECT_ID)
            put("api_key", DefaultFirebaseConfig.API_KEY)
            put("app_id", DefaultFirebaseConfig.APP_ID)
            put("auto_sync", 1)
            put("last_synced_at", 0L)
            put("last_sync_summary", "Connected to ${DefaultFirebaseConfig.PROJECT_ID} • Live Sync Active")
        }
        db.insertWithOnConflict(TABLE_FIREBASE_CONFIG, null, fbValues, SQLiteDatabase.CONFLICT_REPLACE)

        // 3. Seed Users: 1 Admin, 2 Managers, 7 Employees
        data class SeedUser(
            val id: String, val code: String, val name: String, val email: String,
            val password: String, val dept: String, val desig: String, val phone: String,
            val role: UserRole, val managerId: String?, val joined: String
        )

        val users = listOf(
            SeedUser("usr_admin_1", "EMP001", "Pramod Sharma", "admin@company.com", "admin123", "Administration", "Operations Director", "+91 98200 10001", UserRole.ADMIN, null, "2023-04-01"),
            SeedUser("usr_mgr_1", "EMP002", "Rahul Verma", "manager@company.com", "manager123", "Operations", "Operations Manager", "+91 98200 10002", UserRole.MANAGER, "usr_admin_1", "2023-07-15"),
            SeedUser("usr_mgr_2", "EMP003", "Priya Nair", "priya@company.com", "manager123", "Healthcare", "Clinical Manager", "+91 98200 10003", UserRole.MANAGER, "usr_admin_1", "2023-09-10"),
            SeedUser("usr_emp_1", "EMP101", "Kumar Patel", "employee@company.com", "emp123", "Operations", "Senior Technician", "+91 98200 10101", UserRole.EMPLOYEE, "usr_mgr_1", "2024-01-12"),
            SeedUser("usr_emp_2", "EMP102", "Sneha Kulkarni", "sneha@company.com", "emp123", "Operations", "Staff Nurse", "+91 98200 10102", UserRole.EMPLOYEE, "usr_mgr_1", "2024-02-20"),
            SeedUser("usr_emp_3", "EMP103", "Vikram Singh", "vikram@company.com", "emp123", "Operations", "Safety Officer", "+91 98200 10103", UserRole.EMPLOYEE, "usr_mgr_1", "2024-03-05"),
            SeedUser("usr_emp_4", "EMP104", "Neha Gupta", "neha@company.com", "emp123", "Healthcare", "Lab Coordinator", "+91 98200 10104", UserRole.EMPLOYEE, "usr_mgr_2", "2024-04-18"),
            SeedUser("usr_emp_5", "EMP105", "Rohan Mehta", "rohan@company.com", "emp123", "Healthcare", "Medical Assistant", "+91 98200 10105", UserRole.EMPLOYEE, "usr_mgr_2", "2024-05-01"),
            SeedUser("usr_emp_6", "EMP106", "Ananya Iyer", "ananya@company.com", "emp123", "Accounts", "Accounts Executive", "+91 98200 10106", UserRole.EMPLOYEE, "usr_admin_1", "2024-06-14"),
            SeedUser("usr_emp_7", "EMP107", "Kabir Joshi", "kabir@company.com", "emp123", "Accounts", "HR Coordinator", "+91 98200 10107", UserRole.EMPLOYEE, "usr_admin_1", "2024-08-01")
        )

        users.forEach { u ->
            val cv = ContentValues().apply {
                put("id", u.id)
                put("employee_code", u.code)
                put("full_name", u.name)
                put("email", u.email)
                put("password", u.password)
                put("department", u.dept)
                put("designation", u.desig)
                put("phone", u.phone)
                put("role", u.role.name)
                put("manager_id", u.managerId)
                put("shift_start", "09:30")
                put("shift_end", "18:30")
                put("is_active", 1)
                put("joined_date", u.joined)
                putNull("registered_device_id")
                put("updated_at", now)
                put("sync_status", SyncStatus.PENDING.name)
            }
            db.insertWithOnConflict(TABLE_USERS, null, cv, SQLiteDatabase.CONFLICT_REPLACE)
        }

        val dateFormat = SimpleDateFormat("yyyy-MM-dd", Locale.US)
        val cal = Calendar.getInstance()
        val todayStr = dateFormat.format(cal.time)

        val wfhReasons = listOf(
            "Completing monthly compliance reports remotely",
            "Scheduled tele-consultation & documentation from home",
            "Mild fever — resting at home while handling admin tasks",
            "Heavy rain disruption; working remotely full shift"
        )

        for (daysAgo in 16 downTo 1) {
            val dayCal = Calendar.getInstance().apply { add(Calendar.DAY_OF_YEAR, -daysAgo) }
            if (dayCal.get(Calendar.DAY_OF_WEEK) == Calendar.SUNDAY) continue

            val dateStr = dateFormat.format(dayCal.time)
            users.forEachIndexed { idx, u ->
                val seed = (daysAgo * 31 + idx * 17) % 20
                val approverId = u.managerId ?: "usr_admin_1"
                val approverName = when (approverId) {
                    "usr_mgr_1" -> "Rahul Verma"
                    "usr_mgr_2" -> "Priya Nair"
                    else -> "Pramod Sharma"
                }

                when {
                    seed == 0 && u.role == UserRole.EMPLOYEE -> {
                        insertAttendance(db, "att_${u.id}_$dateStr", u.id, dateStr, AttendanceStatus.ABSENT, "OFFICE", null, null, 0, false, 0, null, null, null, false, null, null, null, "Absent", null, dayCal.timeInMillis)
                    }
                    seed in 1..3 && u.role != UserRole.ADMIN -> {
                        val checkInMin = 20 + (seed * 7)
                        val isLate = checkInMin > 45
                        insertAttendance(db, "att_${u.id}_$dateStr", u.id, dateStr, AttendanceStatus.PRESENT_WFH, "WFH", String.format(Locale.US, "09:%02d", checkInMin), String.format(Locale.US, "18:%02d", 25 + (idx % 30)), 520, isLate, if (isLate) checkInMin - 30 else 0, 19.112 + idx * 0.004, 72.891, 2400.0 + idx * 500.0, true, wfhReasons[(daysAgo + idx) % wfhReasons.size], approverId, approverName, "Approved", "09:50", dayCal.timeInMillis)
                    }
                    seed == 5 && u.role == UserRole.EMPLOYEE -> {
                        insertAttendance(db, "att_${u.id}_$dateStr", u.id, dateStr, AttendanceStatus.HALF_DAY, "OFFICE", "09:32", "14:00", 268, false, 0, 19.0761, 72.8778, 22.0, true, null, null, null, "Half day", null, dayCal.timeInMillis)
                    }
                    else -> {
                        val isLate = seed in 17..19 && u.role != UserRole.ADMIN
                        val checkInHour = if (isLate) 10 else 9
                        val checkInMin = if (isLate) (seed - 16) * 7 else 18 + (idx * 3) % 24
                        val lateMins = if (isLate) (checkInHour * 60 + checkInMin) - (9 * 60 + 30) else 0
                        val checkOutMin = 25 + (daysAgo + idx * 5) % 30
                        val totalMins = (18 * 60 + checkOutMin) - (checkInHour * 60 + checkInMin)
                        insertAttendance(db, "att_${u.id}_$dateStr", u.id, dateStr, AttendanceStatus.PRESENT_OFFICE, "OFFICE", String.format(Locale.US, "%02d:%02d", checkInHour, checkInMin), String.format(Locale.US, "18:%02d", checkOutMin), totalMins.coerceAtLeast(420), isLate, lateMins, 19.0760, 72.8777, 15.0 + ((daysAgo * 7 + idx * 11) % 55), true, null, null, null, null, null, dayCal.timeInMillis)
                    }
                }
            }
        }

        // Seed TODAY's live records (leaving EMP101 Kumar unmarked for live Fingerprint + GPS Check-In / WFH testing)
        insertAttendance(db, "att_usr_admin_1_$todayStr", "usr_admin_1", todayStr, AttendanceStatus.PRESENT_OFFICE, "OFFICE", "09:15", null, 0, false, 0, 19.0760, 72.8777, 12.0, true, null, null, null, null, null, now)
        insertAttendance(db, "att_usr_mgr_1_$todayStr", "usr_mgr_1", todayStr, AttendanceStatus.PRESENT_OFFICE, "OFFICE", "09:24", null, 0, false, 0, 19.0761, 72.8778, 19.5, true, null, null, null, null, null, now)
        insertAttendance(db, "att_usr_mgr_2_$todayStr", "usr_mgr_2", todayStr, AttendanceStatus.PRESENT_OFFICE, "OFFICE", "09:28", null, 0, false, 0, 19.0759, 72.8776, 26.0, true, null, null, null, null, null, now)
        insertAttendance(db, "att_usr_emp_3_$todayStr", "usr_emp_3", todayStr, AttendanceStatus.PRESENT_OFFICE, "OFFICE", "09:32", null, 0, false, 0, 19.0761, 72.8776, 34.0, true, null, null, null, null, null, now)
        insertAttendance(db, "att_usr_emp_5_$todayStr", "usr_emp_5", todayStr, AttendanceStatus.PRESENT_OFFICE, "OFFICE", "10:04", null, 0, true, 34, 19.0762, 72.8779, 41.0, true, null, null, null, null, null, now)
        insertAttendance(db, "att_usr_emp_7_$todayStr", "usr_emp_7", todayStr, AttendanceStatus.PRESENT_WFH, "WFH", "09:26", null, 0, false, 0, 19.1050, 72.8980, 3850.0, true, "Preparing monthly payroll sheets remotely", "usr_admin_1", "Pramod Sharma", "Approved", "09:35", now)
        insertAttendance(db, "att_usr_emp_2_$todayStr", "usr_emp_2", todayStr, AttendanceStatus.WFH_PENDING, "WFH", "09:29", null, 0, false, 0, 19.1240, 72.8610, 5620.0, true, "Completing patient registry updates remotely; available on phone.", null, null, null, null, now)
        insertAttendance(db, "att_usr_emp_4_$todayStr", "usr_emp_4", todayStr, AttendanceStatus.WFH_PENDING, "WFH", "09:41", null, 0, false, 0, 19.0990, 72.9050, 3910.0, true, "Traffic disruption on highway; working from home setup.", null, null, null, null, now)

        seedV2SampleExtras(db)
    }

    private fun seedV2SampleExtras(db: SQLiteDatabase) {
        val now = System.currentTimeMillis()
        val year = Calendar.getInstance().get(Calendar.YEAR)
        val dateFmt = SimpleDateFormat("yyyy-MM-dd", Locale.US)
        val todayStr = dateFmt.format(Calendar.getInstance().time)
        val tomorrowStr = dateFmt.format(Calendar.getInstance().apply { add(Calendar.DAY_OF_YEAR, 1) }.time)
        val yesterdayStr = dateFmt.format(Calendar.getInstance().apply { add(Calendar.DAY_OF_YEAR, -1) }.time)

        // Seed Sample Holidays
        listOf(
            Triple("hol_ny", "$year-01-01", "New Year"),
            Triple("hol_pongal", "$year-01-15", "Pongal / Makar Sankranti"),
            Triple("hol_rep", "$year-01-26", "Republic Day"),
            Triple("hol_ind", "$year-08-15", "Independence Day"),
            Triple("hol_gandhi", "$year-10-02", "Gandhi Jayanti")
        ).forEach { (id, date, name) ->
            val cv = ContentValues().apply {
                put("id", id)
                put("date", date)
                put("name", name)
                put("updated_at", now)
                put("sync_status", SyncStatus.PENDING.name)
            }
            db.insertWithOnConflict(TABLE_HOLIDAYS, null, cv, SQLiteDatabase.CONFLICT_IGNORE)
        }

        // Seed 2 Sample Leave Requests
        val lv1 = ContentValues().apply {
            put("id", "lv_sample_1")
            put("user_id", "usr_emp_6")
            put("from_date", tomorrowStr)
            put("to_date", tomorrowStr)
            put("leave_type", "Casual Leave")
            put("reason", "Family function out of town")
            put("status", RequestStatus.PENDING.name)
            put("created_at", now)
            put("updated_at", now)
            put("sync_status", SyncStatus.PENDING.name)
        }
        db.insertWithOnConflict(TABLE_LEAVE_REQUESTS, null, lv1, SQLiteDatabase.CONFLICT_IGNORE)

        // Seed 2 Sample Salary Advance Requests
        val adv1 = ContentValues().apply {
            put("id", "adv_sample_1")
            put("user_id", "usr_emp_3")
            put("amount", 5000.0)
            put("request_date", todayStr)
            put("reason", "Medical emergency at home")
            put("status", RequestStatus.PENDING.name)
            put("created_at", now)
            put("updated_at", now)
            put("sync_status", SyncStatus.PENDING.name)
        }
        val adv2 = ContentValues().apply {
            put("id", "adv_sample_2")
            put("user_id", "usr_emp_5")
            put("amount", 3000.0)
            put("request_date", yesterdayStr)
            put("reason", "House rent advance")
            put("status", RequestStatus.APPROVED.name)
            put("reviewed_by_name", "Pramod Sharma")
            put("review_remark", "Approved, deduct from month-end salary")
            put("created_at", now - 86400000L)
            put("updated_at", now)
            put("sync_status", SyncStatus.PENDING.name)
        }
        db.insertWithOnConflict(TABLE_SALARY_ADVANCES, null, adv1, SQLiteDatabase.CONFLICT_IGNORE)
        db.insertWithOnConflict(TABLE_SALARY_ADVANCES, null, adv2, SQLiteDatabase.CONFLICT_IGNORE)

        // Seed 1 Sample Missed Punch Request
        val mp1 = ContentValues().apply {
            put("id", "mp_sample_1")
            put("user_id", "usr_emp_1")
            put("date", yesterdayStr)
            put("requested_in_time", "09:20")
            put("requested_out_time", "18:25")
            put("reason", "Phone battery died before evening checkout punch")
            put("status", RequestStatus.PENDING.name)
            put("created_at", now)
            put("updated_at", now)
            put("sync_status", SyncStatus.PENDING.name)
        }
        db.insertWithOnConflict(TABLE_MISSED_PUNCHES, null, mp1, SQLiteDatabase.CONFLICT_IGNORE)
    }

    private fun insertAttendance(
        db: SQLiteDatabase,
        id: String,
        userId: String,
        date: String,
        status: AttendanceStatus,
        workMode: String,
        checkIn: String?,
        checkOut: String?,
        workMins: Int,
        isLate: Boolean,
        lateMins: Int,
        lat: Double?,
        lng: Double?,
        dist: Double?,
        bioVerified: Boolean,
        wfhReason: String?,
        approverId: String?,
        approverName: String?,
        remark: String?,
        approvalTime: String?,
        updatedAt: Long
    ) {
        val cv = ContentValues().apply {
            put("id", id)
            put("user_id", userId)
            put("date", date)
            put("status", status.name)
            put("work_mode", workMode)
            put("check_in_time", checkIn)
            put("check_out_time", checkOut)
            put("working_minutes", workMins)
            put("is_late", if (isLate) 1 else 0)
            put("late_minutes", lateMins)
            if (lat != null) put("check_in_lat", lat) else putNull("check_in_lat")
            if (lng != null) put("check_in_lng", lng) else putNull("check_in_lng")
            if (dist != null) put("distance_meters", dist) else putNull("distance_meters")
            put("is_mock_detected", 0)
            put("biometric_verified", if (bioVerified) 1 else 0)
            put("wfh_reason", wfhReason)
            put("approved_by_user_id", approverId)
            put("approved_by_name", approverName)
            put("approval_remark", remark)
            put("approval_time", approvalTime)
            put("updated_at", updatedAt)
            put("sync_status", SyncStatus.PENDING.name)
        }
        db.insertWithOnConflict(TABLE_ATTENDANCE, null, cv, SQLiteDatabase.CONFLICT_REPLACE)
    }

    fun resetDemoData() {
        val db = writableDatabase
        db.delete(TABLE_ATTENDANCE, null, null)
        db.delete(TABLE_LEAVE_REQUESTS, null, null)
        db.delete(TABLE_SALARY_ADVANCES, null, null)
        db.delete(TABLE_MISSED_PUNCHES, null, null)
        db.delete(TABLE_HOLIDAYS, null, null)
        db.delete(TABLE_USERS, null, null)
        db.delete(TABLE_SYNC_LOGS, null, null)
        seedInitialData(db)
    }

    fun clearAllDummyData(keepAdminUserId: String) {
        val db = writableDatabase
        db.delete(TABLE_ATTENDANCE, null, null)
        db.delete(TABLE_LEAVE_REQUESTS, null, null)
        db.delete(TABLE_SALARY_ADVANCES, null, null)
        db.delete(TABLE_MISSED_PUNCHES, null, null)
        db.delete(TABLE_HOLIDAYS, null, null)
        db.delete(TABLE_SYNC_LOGS, null, null)
        db.delete(TABLE_USERS, "id != ?", arrayOf(keepAdminUserId))
    }

    fun clearAttendanceLogsOnly() {
        val db = writableDatabase
        db.delete(TABLE_ATTENDANCE, null, null)
        db.delete(TABLE_MISSED_PUNCHES, null, null)
    }
}
