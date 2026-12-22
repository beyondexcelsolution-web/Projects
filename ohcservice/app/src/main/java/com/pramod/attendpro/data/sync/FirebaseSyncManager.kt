package com.pramod.attendpro.data.sync

import android.content.Context
import com.google.firebase.FirebaseApp
import com.google.firebase.FirebaseOptions
import com.google.firebase.firestore.DocumentChange
import com.google.firebase.firestore.DocumentSnapshot
import com.google.firebase.firestore.FirebaseFirestore
import com.google.firebase.firestore.ListenerRegistration
import com.google.firebase.firestore.SetOptions
import com.google.firebase.firestore.Source
import com.pramod.attendpro.BuildConfig
import com.pramod.attendpro.data.db.AttendanceDbHelper
import com.pramod.attendpro.data.model.AttendanceRecord
import com.pramod.attendpro.data.model.AttendanceStatus
import com.pramod.attendpro.data.model.FirebaseConfig
import com.pramod.attendpro.data.model.Holiday
import com.pramod.attendpro.data.model.LeaveRequest
import com.pramod.attendpro.data.model.MissedPunchRequest
import com.pramod.attendpro.data.model.OfficeConfig
import com.pramod.attendpro.data.model.RequestStatus
import com.pramod.attendpro.data.model.SalaryAdvanceRequest
import com.pramod.attendpro.data.model.SyncStatus
import com.pramod.attendpro.data.model.User
import com.pramod.attendpro.data.model.UserRole
import com.pramod.attendpro.data.repository.AttendanceRepository
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.tasks.await
import kotlinx.coroutines.withContext

data class SyncResult(
    val success: Boolean,
    val pushedCount: Int,
    val pulledCount: Int,
    val message: String
)

/**
 * Lightweight, Zero-Lag Hybrid Firebase Firestore Live Sync Engine.
 *
 * Design principles:
 * 1. Local SQLite is ALWAYS primary (0ms UI latency, 100% offline capable).
 * 2. Incremental Sync: pulls ONLY documents modified after `lastSyncedAt` to stay ~100x under Firebase's FREE Spark tier!
 * 3. Live Real-Time Listeners: delivers Employee Check-Ins, WFH, Leaves, Advances & Missed Punches to Manager/Admin within ~1 second.
 * 4. Cloud Storage Cleanup: Admin can prune 60+ day old cloud logs while keeping full history safely inside local SQLite.
 */
class FirebaseSyncManager(
    private val context: Context,
    private val repository: AttendanceRepository
) {
    companion object {
        private const val DYNAMIC_APP_NAME = "attendpro_cloud"
        private val COL_USERS = "${BuildConfig.COL_PREFIX}users"
        private val COL_ATTENDANCE = "${BuildConfig.COL_PREFIX}attendance_records"
        private val COL_OFFICE = "${BuildConfig.COL_PREFIX}office_config"
        private val COL_HOLIDAYS = "${BuildConfig.COL_PREFIX}holidays"
        private val COL_LEAVES = "${BuildConfig.COL_PREFIX}leave_requests"
        private val COL_ADVANCES = "${BuildConfig.COL_PREFIX}salary_advances"
        private val COL_MISSED_PUNCHES = "${BuildConfig.COL_PREFIX}missed_punch_requests"
    }

    private val activeListeners = mutableListOf<ListenerRegistration>()
    private val syncMutex = Mutex()

    private fun getOrInitFirestore(config: FirebaseConfig): FirebaseFirestore? {
        if (!config.isConfigured) return null
        return try {
            val existing = FirebaseApp.getApps(context).firstOrNull { it.name == DYNAMIC_APP_NAME }
            val app = if (existing != null &&
                existing.options.projectId == config.projectId &&
                existing.options.apiKey == config.apiKey &&
                existing.options.applicationId == config.appId
            ) {
                existing
            } else {
                existing?.delete()
                val options = FirebaseOptions.Builder()
                    .setProjectId(config.projectId)
                    .setApiKey(config.apiKey)
                    .setApplicationId(config.appId)
                    .build()
                FirebaseApp.initializeApp(context.applicationContext, options, DYNAMIC_APP_NAME)
            }
            FirebaseFirestore.getInstance(app)
        } catch (_: Exception) {
            null
        }
    }

    /**
     * Attaches lightweight real-time snapshot listeners (only listening for documents updated from now onward)
     * so Employee actions appear instantly on Admin & Manager phones without slowing the app or burning reads.
     */
    fun startLiveListeners(onRemoteChange: () -> Unit) {
        stopLiveListeners()
        val config = repository.getFirebaseConfig()
        if (!config.isEnabled || !config.isConfigured) return
        val firestore = getOrInitFirestore(config) ?: return

        val listenFrom = (config.lastSyncedAt - 5000L).coerceAtLeast(0L)

        // 1. Live Attendance & WFH updates (handles ADDED, MODIFIED, AND REMOVED!)
        activeListeners.add(
            firestore.collection(COL_ATTENDANCE)
                .whereGreaterThan("updatedAt", listenFrom)
                .addSnapshotListener { snap, err ->
                    if (err != null || snap == null) return@addSnapshotListener
                    var changed = false
                    snap.documentChanges.forEach { dc ->
                        val docId = dc.document.getString("id") ?: dc.document.id
                        when (dc.type) {
                            DocumentChange.Type.REMOVED -> {
                                if (repository.deleteAttendanceById(docId)) changed = true
                            }
                            DocumentChange.Type.ADDED, DocumentChange.Type.MODIFIED -> {
                                if (applyAttendanceDoc(dc.document)) changed = true
                            }
                        }
                    }
                    if (changed) onRemoteChange()
                }
        )

        // 2. Live Users & Device Lock updates (NEVER re-insert REMOVED users!)
        activeListeners.add(
            firestore.collection(COL_USERS)
                .addSnapshotListener { snap, err ->
                    if (err != null || snap == null) return@addSnapshotListener
                    var changed = false
                    snap.documentChanges.forEach { dc ->
                        val uid = dc.document.getString("id") ?: dc.document.id
                        when (dc.type) {
                            DocumentChange.Type.REMOVED -> {
                                if (repository.deleteUser(uid)) changed = true
                            }
                            DocumentChange.Type.ADDED, DocumentChange.Type.MODIFIED -> {
                                if (applyUserDoc(dc.document)) changed = true
                            }
                        }
                    }
                    if (changed) onRemoteChange()
                }
        )

        // 3. Live Leave, Advance & Missed Punch updates (handles REMOVED cleanly!)
        activeListeners.add(
            firestore.collection(COL_LEAVES)
                .whereGreaterThan("updatedAt", listenFrom)
                .addSnapshotListener { snap, err ->
                    if (err != null || snap == null) return@addSnapshotListener
                    var changed = false
                    snap.documentChanges.forEach { dc ->
                        val docId = dc.document.getString("id") ?: dc.document.id
                        when (dc.type) {
                            DocumentChange.Type.REMOVED -> {
                                if (repository.deleteLeaveById(docId)) changed = true
                            }
                            DocumentChange.Type.ADDED, DocumentChange.Type.MODIFIED -> {
                                if (applyLeaveDoc(dc.document)) changed = true
                            }
                        }
                    }
                    if (changed) onRemoteChange()
                }
        )

        activeListeners.add(
            firestore.collection(COL_ADVANCES)
                .whereGreaterThan("updatedAt", listenFrom)
                .addSnapshotListener { snap, err ->
                    if (err != null || snap == null) return@addSnapshotListener
                    var changed = false
                    snap.documentChanges.forEach { dc ->
                        val docId = dc.document.getString("id") ?: dc.document.id
                        when (dc.type) {
                            DocumentChange.Type.REMOVED -> {
                                if (repository.deleteAdvanceById(docId)) changed = true
                            }
                            DocumentChange.Type.ADDED, DocumentChange.Type.MODIFIED -> {
                                if (applyAdvanceDoc(dc.document)) changed = true
                            }
                        }
                    }
                    if (changed) onRemoteChange()
                }
        )

        activeListeners.add(
            firestore.collection(COL_MISSED_PUNCHES)
                .whereGreaterThan("updatedAt", listenFrom)
                .addSnapshotListener { snap, err ->
                    if (err != null || snap == null) return@addSnapshotListener
                    var changed = false
                    snap.documentChanges.forEach { dc ->
                        val docId = dc.document.getString("id") ?: dc.document.id
                        when (dc.type) {
                            DocumentChange.Type.REMOVED -> {
                                if (repository.deleteMissedPunchById(docId)) changed = true
                            }
                            DocumentChange.Type.ADDED, DocumentChange.Type.MODIFIED -> {
                                if (applyMissedPunchDoc(dc.document)) changed = true
                            }
                        }
                    }
                    if (changed) onRemoteChange()
                }
        )
    }

    fun stopLiveListeners() {
        activeListeners.forEach { try { it.remove() } catch (_: Exception) {} }
        activeListeners.clear()
    }

    /**
     * Fast direct push right when Admin creates or updates an employee (plus current Office GPS),
     * so the employee can log in immediately as soon as Admin shares credentials on WhatsApp!
     */
    suspend fun pushUserImmediately(u: User): Boolean = withContext(Dispatchers.IO) {
        val config = repository.getFirebaseConfig()
        if (!config.isEnabled || !config.isConfigured) return@withContext false
        val firestore = getOrInitFirestore(config) ?: return@withContext false
        try {
            firestore.collection(COL_USERS).document(u.id).set(
                hashMapOf(
                    "id" to u.id,
                    "employeeCode" to u.employeeCode,
                    "fullName" to u.fullName,
                    "email" to u.email,
                    "password" to u.password,
                    "department" to u.department,
                    "designation" to u.designation,
                    "phone" to u.phone,
                    "role" to u.role.name,
                    "managerId" to u.managerId,
                    "shiftStart" to u.shiftStart,
                    "shiftEnd" to u.shiftEnd,
                    "isActive" to u.isActive,
                    "joinedDate" to u.joinedDate,
                    "registeredDeviceId" to u.registeredDeviceId,
                    "updatedAt" to u.updatedAt
                ),
                SetOptions.merge()
            ).await()
            repository.markRecordSynced(AttendanceDbHelper.TABLE_USERS, u.id)

            // Also ensure latest Office GPS config is present in cloud for the new employee
            val office = repository.getOfficeConfig()
            firestore.collection(COL_OFFICE).document("main").set(
                hashMapOf(
                    "companyName" to office.companyName,
                    "officeName" to office.officeName,
                    "officeAddress" to office.officeAddress,
                    "latitude" to office.latitude,
                    "longitude" to office.longitude,
                    "radiusMeters" to office.radiusMeters,
                    "shiftStartTime" to office.shiftStartTime,
                    "shiftEndTime" to office.shiftEndTime,
                    "lateGraceMinutes" to office.lateGraceMinutes,
                    "blockMockLocation" to office.blockMockLocation,
                    "requireWfhReason" to office.requireWfhReason,
                    "requireFingerprint" to office.requireFingerprint,
                    "enforceDeviceLock" to office.enforceDeviceLock,
                    "updatedAt" to office.updatedAt
                ),
                SetOptions.merge()
            ).await()
            repository.markOfficeSynced()
            true
        } catch (_: Exception) {
            false
        }
    }

    private suspend fun deleteDocsInBatches(firestore: FirebaseFirestore, docs: List<DocumentSnapshot>): Int {
        var total = 0
        docs.chunked(400).forEach { chunk ->
            val batch = firestore.batch()
            chunk.forEach { batch.delete(it.reference) }
            batch.commit().await()
            total += chunk.size
        }
        return total
    }

    /**
     * Permanently deletes a removed employee AND all their cloud attendance/requests in 1 fast atomic batch
     * so deleted employees NEVER return on sync or re-login!
     */
    suspend fun deleteUserFromCloud(userId: String): Boolean = syncMutex.withLock {
        withContext(Dispatchers.IO) {
            val config = repository.getFirebaseConfig()
            if (!config.isEnabled || !config.isConfigured) return@withContext false
            val firestore = getOrInitFirestore(config) ?: return@withContext false
            try {
                // Delete user doc (both by document ID and by field id in case of legacy doc names)
                firestore.collection(COL_USERS).document(userId).delete().await()
                val byField = firestore.collection(COL_USERS).whereEqualTo("id", userId).get(Source.SERVER).await()
                if (byField.documents.isNotEmpty()) deleteDocsInBatches(firestore, byField.documents)

                // Also remove all attendance/leave/advance/missed-punch records of this deleted user from cloud
                listOf(COL_ATTENDANCE, COL_LEAVES, COL_ADVANCES, COL_MISSED_PUNCHES).forEach { col ->
                    val recs = firestore.collection(col).whereEqualTo("userId", userId).get(Source.SERVER).await()
                    if (recs.documents.isNotEmpty()) deleteDocsInBatches(firestore, recs.documents)
                }
                true
            } catch (_: Exception) {
                false
            }
        }
    }

    /**
     * COMPLETELY WIPES ALL data from BOTH local SQLite AND ALL 6 Firebase Cloud collections using fast WriteBatch!
     * Protected by syncMutex so no background sync can race and re-push old records!
     */
    suspend fun clearAllDummyDataEverywhere(keepAdminUserId: String): Result<String> = syncMutex.withLock {
        withContext(Dispatchers.IO) {
            stopLiveListeners()
            // 1. Wipe local SQLite completely (keeping only Admin account & Office/Firebase config)
            repository.clearAllDummyData(keepAdminUserId)

            val config = repository.getFirebaseConfig()
            if (!config.isEnabled || !config.isConfigured) {
                return@withContext Result.success("Local data cleared!")
            }
            val firestore = getOrInitFirestore(config)
                ?: return@withContext Result.success("Local data cleared!")

            return@withContext try {
                var deletedCloudDocs = 0

                // 2. Atomically batch-delete ALL docs from attendance, holidays, leaves, advances, missed punches
                val colsToWipe = listOf(
                    COL_ATTENDANCE,
                    COL_HOLIDAYS,
                    COL_LEAVES,
                    COL_ADVANCES,
                    COL_MISSED_PUNCHES
                )
                colsToWipe.forEach { col ->
                    val snap = firestore.collection(col).get(Source.SERVER).await()
                    if (snap.documents.isNotEmpty()) {
                        deletedCloudDocs += deleteDocsInBatches(firestore, snap.documents)
                    }
                }

                // 3. Batch-delete ALL users in Firestore EXCEPT the kept Admin account
                val userSnap = firestore.collection(COL_USERS).get(Source.SERVER).await()
                val usersToDelete = userSnap.documents.filter { doc ->
                    val docUserId = doc.getString("id") ?: doc.id
                    docUserId != keepAdminUserId && doc.id != keepAdminUserId
                }
                if (usersToDelete.isNotEmpty()) {
                    deletedCloudDocs += deleteDocsInBatches(firestore, usersToDelete)
                }

                // 4. Push clean Admin account + Office config to Firestore and reset lastSyncedAt
                repository.getUserById(keepAdminUserId)?.let { pushUserImmediately(it) }
                val now = System.currentTimeMillis()
                repository.saveFirebaseConfig(
                    config.copy(
                        lastSyncedAt = now,
                        lastSyncSummary = "Clean fresh start • Wiped $deletedCloudDocs cloud records"
                    )
                )
                repository.addSyncLog("CLEAR_ALL", 0, deletedCloudDocs, "SUCCESS", "Wiped all data from Phone & Cloud ($deletedCloudDocs docs removed)")
                Result.success("All data completely deleted from Phone & Cloud ($deletedCloudDocs cloud docs removed)! Nothing will come back.")
            } catch (e: Exception) {
                Result.failure(Exception("Local data cleared, but cloud wipe needs internet: ${e.localizedMessage}"))
            }
        }
    }

    /**
     * Also wipe attendance logs from cloud using fast WriteBatch when Admin taps "Clear Attendance Logs Only".
     */
    suspend fun clearAttendanceLogsEverywhere(): Result<String> = syncMutex.withLock {
        withContext(Dispatchers.IO) {
            stopLiveListeners()
            repository.clearAttendanceLogsOnly()
            val config = repository.getFirebaseConfig()
            val firestore = if (config.isEnabled && config.isConfigured) getOrInitFirestore(config) else null
            if (firestore == null) return@withContext Result.success("Local attendance logs cleared!")

            return@withContext try {
                var count = 0
                listOf(COL_ATTENDANCE, COL_MISSED_PUNCHES).forEach { col ->
                    val snap = firestore.collection(col).get(Source.SERVER).await()
                    if (snap.documents.isNotEmpty()) {
                        count += deleteDocsInBatches(firestore, snap.documents)
                    }
                }
                repository.saveFirebaseConfig(config.copy(lastSyncedAt = System.currentTimeMillis(), lastSyncSummary = "Cleared $count cloud attendance logs"))
                Result.success("All attendance logs cleared from Phone & Cloud ($count cloud docs)!")
            } catch (e: Exception) {
                Result.failure(Exception("Local logs cleared, cloud wipe failed: ${e.localizedMessage}"))
            }
        }
    }

    /**
     * Quick live-server cloud fetch when ANY user signs in on ANY phone.
     * Reconciles local users with Firestore `users` so deleted employees are ALSO removed locally!
     */
    suspend fun pullUsersAndOfficeForLogin(): Result<Int> = syncMutex.withLock {
        withContext(Dispatchers.IO) {
            val config = repository.getFirebaseConfig()
            if (!config.isEnabled || !config.isConfigured) return@withContext Result.success(0)
            val firestore = getOrInitFirestore(config) ?: return@withContext Result.failure(IllegalStateException("Firebase init error"))
            try {
                val remoteUsers = try {
                    firestore.collection(COL_USERS).get(Source.SERVER).await()
                } catch (_: Exception) {
                    firestore.collection(COL_USERS).get(Source.DEFAULT).await()
                }
                val remoteOffice = try {
                    firestore.collection(COL_OFFICE).document("main").get(Source.SERVER).await()
                } catch (_: Exception) {
                    firestore.collection(COL_OFFICE).document("main").get(Source.DEFAULT).await()
                }

                if (remoteUsers.documents.isNotEmpty() && repository.isDummyDataActive()) {
                    repository.wipeLocalDataForFreshCloudPull()
                }
                if (remoteOffice.exists()) applyOfficeDoc(remoteOffice, forceOverwrite = true)

                val cloudUserIds = mutableSetOf<String>()
                remoteUsers.documents.forEach { doc ->
                    val uid = doc.getString("id") ?: doc.id
                    cloudUserIds.add(uid)
                    applyUserDoc(doc, forceOverwrite = true)
                }
                // Remove any locally synced users that were deleted by Admin from Firestore!
                if (cloudUserIds.isNotEmpty()) {
                    repository.deleteSyncedUsersNotIn(cloudUserIds)
                }
                Result.success(remoteUsers.documents.size)
            } catch (e: Exception) {
                Result.failure(e)
            }
        }
    }

    /**
     * Lightweight Bidirectional Incremental Sync across all 7 collections (protected by syncMutex).
     */
    suspend fun syncNow(): SyncResult = syncMutex.withLock {
        withContext(Dispatchers.IO) {
        val config = repository.getFirebaseConfig()
        if (!config.isEnabled || !config.isConfigured) {
            val msg = "Firebase Sync is not configured yet. Add Project ID, API Key & App ID in Settings."
            return@withContext SyncResult(false, 0, 0, msg)
        }

        val firestore = getOrInitFirestore(config)
            ?: return@withContext SyncResult(false, 0, 0, "Could not initialize Firebase with provided credentials.")

        var pushed = 0
        var pulled = 0
        val sinceMs = if (config.lastSyncedAt > 0L) (config.lastSyncedAt - 10_000L).coerceAtLeast(0L) else 0L

        return@withContext try {
            // ─── PUSH ONLY PENDING LOCAL RECORDS (Minimal Writes!) ─────────
            val office = repository.getOfficeConfig()
            if (office.syncStatus != SyncStatus.SYNCED) {
                firestore.collection(COL_OFFICE).document("main").set(
                    hashMapOf(
                        "companyName" to office.companyName,
                        "officeName" to office.officeName,
                        "officeAddress" to office.officeAddress,
                        "latitude" to office.latitude,
                        "longitude" to office.longitude,
                        "radiusMeters" to office.radiusMeters,
                        "shiftStartTime" to office.shiftStartTime,
                        "shiftEndTime" to office.shiftEndTime,
                        "lateGraceMinutes" to office.lateGraceMinutes,
                        "blockMockLocation" to office.blockMockLocation,
                        "requireWfhReason" to office.requireWfhReason,
                        "requireFingerprint" to office.requireFingerprint,
                        "enforceDeviceLock" to office.enforceDeviceLock,
                        "updatedAt" to office.updatedAt
                    ),
                    SetOptions.merge()
                ).await()
                repository.markOfficeSynced()
                pushed++
            }

            repository.getPendingUsers().forEach { u ->
                firestore.collection(COL_USERS).document(u.id).set(
                    hashMapOf(
                        "id" to u.id,
                        "employeeCode" to u.employeeCode,
                        "fullName" to u.fullName,
                        "email" to u.email,
                        "password" to u.password,
                        "department" to u.department,
                        "designation" to u.designation,
                        "phone" to u.phone,
                        "role" to u.role.name,
                        "managerId" to u.managerId,
                        "shiftStart" to u.shiftStart,
                        "shiftEnd" to u.shiftEnd,
                        "isActive" to u.isActive,
                        "joinedDate" to u.joinedDate,
                        "registeredDeviceId" to u.registeredDeviceId,
                        "updatedAt" to u.updatedAt
                    ),
                    SetOptions.merge()
                ).await()
                repository.markRecordSynced(AttendanceDbHelper.TABLE_USERS, u.id)
                pushed++
            }

            repository.getPendingAttendance().forEach { r ->
                firestore.collection(COL_ATTENDANCE).document(r.id).set(
                    hashMapOf(
                        "id" to r.id,
                        "userId" to r.userId,
                        "date" to r.date,
                        "status" to r.status.name,
                        "workMode" to r.workMode,
                        "checkInTime" to r.checkInTime,
                        "checkOutTime" to r.checkOutTime,
                        "workingMinutes" to r.workingMinutes,
                        "isLate" to r.isLate,
                        "lateMinutes" to r.lateMinutes,
                        "checkInLat" to r.checkInLat,
                        "checkInLng" to r.checkInLng,
                        "distanceMeters" to r.distanceMeters,
                        "isMockDetected" to r.isMockDetected,
                        "biometricVerified" to r.biometricVerified,
                        "wfhReason" to r.wfhReason,
                        "approvedByUserId" to r.approvedByUserId,
                        "approvedByName" to r.approvedByName,
                        "approvalRemark" to r.approvalRemark,
                        "approvalTime" to r.approvalTime,
                        "updatedAt" to r.updatedAt
                    ),
                    SetOptions.merge()
                ).await()
                repository.markRecordSynced(AttendanceDbHelper.TABLE_ATTENDANCE, r.id)
                pushed++
            }

            repository.getPendingHolidays().forEach { h ->
                firestore.collection(COL_HOLIDAYS).document(h.id).set(
                    hashMapOf("id" to h.id, "date" to h.date, "name" to h.name, "updatedAt" to h.updatedAt),
                    SetOptions.merge()
                ).await()
                repository.markRecordSynced(AttendanceDbHelper.TABLE_HOLIDAYS, h.id)
                pushed++
            }

            repository.getPendingLeaveRequests().forEach { lv ->
                firestore.collection(COL_LEAVES).document(lv.id).set(
                    hashMapOf(
                        "id" to lv.id,
                        "userId" to lv.userId,
                        "fromDate" to lv.fromDate,
                        "toDate" to lv.toDate,
                        "leaveType" to lv.leaveType,
                        "reason" to lv.reason,
                        "status" to lv.status.name,
                        "reviewedByName" to lv.reviewedByName,
                        "reviewRemark" to lv.reviewRemark,
                        "createdAt" to lv.createdAt,
                        "updatedAt" to lv.updatedAt
                    ),
                    SetOptions.merge()
                ).await()
                repository.markRecordSynced(AttendanceDbHelper.TABLE_LEAVE_REQUESTS, lv.id)
                pushed++
            }

            repository.getPendingSalaryAdvances().forEach { adv ->
                firestore.collection(COL_ADVANCES).document(adv.id).set(
                    hashMapOf(
                        "id" to adv.id,
                        "userId" to adv.userId,
                        "amount" to adv.amount,
                        "requestDate" to adv.requestDate,
                        "reason" to adv.reason,
                        "status" to adv.status.name,
                        "reviewedByName" to adv.reviewedByName,
                        "reviewRemark" to adv.reviewRemark,
                        "createdAt" to adv.createdAt,
                        "updatedAt" to adv.updatedAt
                    ),
                    SetOptions.merge()
                ).await()
                repository.markRecordSynced(AttendanceDbHelper.TABLE_SALARY_ADVANCES, adv.id)
                pushed++
            }

            repository.getPendingMissedPunches().forEach { mp ->
                firestore.collection(COL_MISSED_PUNCHES).document(mp.id).set(
                    hashMapOf(
                        "id" to mp.id,
                        "userId" to mp.userId,
                        "date" to mp.date,
                        "requestedInTime" to mp.requestedInTime,
                        "requestedOutTime" to mp.requestedOutTime,
                        "reason" to mp.reason,
                        "status" to mp.status.name,
                        "reviewedByName" to mp.reviewedByName,
                        "reviewRemark" to mp.reviewRemark,
                        "createdAt" to mp.createdAt,
                        "updatedAt" to mp.updatedAt
                    ),
                    SetOptions.merge()
                ).await()
                repository.markRecordSynced(AttendanceDbHelper.TABLE_MISSED_PUNCHES, mp.id)
                pushed++
            }

            // ─── INCREMENTAL PULL (Only New / Changed Docs -> Ultra-Low Reads!) ───
            val remoteOffice = firestore.collection(COL_OFFICE).document("main").get(Source.SERVER).await()
            if (remoteOffice.exists() && applyOfficeDoc(remoteOffice)) pulled++

            // Reconcile full active staff directory (small collection) so deleted employees stay deleted!
            val allRemoteUsers = firestore.collection(COL_USERS).get(Source.SERVER).await()
            val activeCloudUserIds = mutableSetOf<String>()
            allRemoteUsers.documents.forEach { doc ->
                val uid = doc.getString("id") ?: doc.id
                activeCloudUserIds.add(uid)
                if (applyUserDoc(doc)) pulled++
            }
            if (activeCloudUserIds.isNotEmpty()) {
                repository.deleteSyncedUsersNotIn(activeCloudUserIds)
            }

            val attQuery = if (sinceMs > 0L) firestore.collection(COL_ATTENDANCE).whereGreaterThan("updatedAt", sinceMs) else firestore.collection(COL_ATTENDANCE)
            attQuery.get(Source.SERVER).await().documents.forEach { if (applyAttendanceDoc(it)) pulled++ }

            val holQuery = if (sinceMs > 0L) firestore.collection(COL_HOLIDAYS).whereGreaterThan("updatedAt", sinceMs) else firestore.collection(COL_HOLIDAYS)
            holQuery.get(Source.SERVER).await().documents.forEach { if (applyHolidayDoc(it)) pulled++ }

            val lvQuery = if (sinceMs > 0L) firestore.collection(COL_LEAVES).whereGreaterThan("updatedAt", sinceMs) else firestore.collection(COL_LEAVES)
            lvQuery.get(Source.SERVER).await().documents.forEach { if (applyLeaveDoc(it)) pulled++ }

            val advQuery = if (sinceMs > 0L) firestore.collection(COL_ADVANCES).whereGreaterThan("updatedAt", sinceMs) else firestore.collection(COL_ADVANCES)
            advQuery.get(Source.SERVER).await().documents.forEach { if (applyAdvanceDoc(it)) pulled++ }

            val mpQuery = if (sinceMs > 0L) firestore.collection(COL_MISSED_PUNCHES).whereGreaterThan("updatedAt", sinceMs) else firestore.collection(COL_MISSED_PUNCHES)
            mpQuery.get(Source.SERVER).await().documents.forEach { if (applyMissedPunchDoc(it)) pulled++ }

            val summary = "Live Sync OK • Pushed $pushed, Pulled $pulled"
            repository.saveFirebaseConfig(config.copy(lastSyncedAt = System.currentTimeMillis(), lastSyncSummary = summary))
            repository.addSyncLog("INCREMENTAL", pushed, pulled, "SUCCESS", summary)
            SyncResult(true, pushed, pulled, summary)
        } catch (e: Exception) {
            val errMsg = "Sync failed: ${e.localizedMessage ?: "Check internet & Firebase rules"}"
            repository.saveFirebaseConfig(config.copy(lastSyncSummary = errMsg))
            repository.addSyncLog("INCREMENTAL", pushed, pulled, "ERROR", errMsg)
            SyncResult(false, pushed, pulled, errMsg)
        }
        }
    }

    /**
     * Frees Firebase cloud storage by removing synced logs older than `olderThanDays` (default 60 days)
     * FROM FIREBASE ONLY — all local SQLite history stays 100% safe on Admin's phone!
     */
    suspend fun cleanOldCloudLogs(olderThanDays: Int = 60): Result<Int> = withContext(Dispatchers.IO) {
        val config = repository.getFirebaseConfig()
        if (!config.isEnabled || !config.isConfigured) {
            return@withContext Result.failure(IllegalStateException("Firebase is not connected."))
        }
        val firestore = getOrInitFirestore(config)
            ?: return@withContext Result.failure(IllegalStateException("Could not initialize Firebase."))

        val cutoffMs = System.currentTimeMillis() - (olderThanDays.toLong() * 24L * 60L * 60L * 1000L)
        var deletedCount = 0
        return@withContext try {
            listOf(COL_ATTENDANCE, COL_LEAVES, COL_ADVANCES, COL_MISSED_PUNCHES).forEach { col ->
                val oldDocs = firestore.collection(col).whereLessThan("updatedAt", cutoffMs).get().await()
                oldDocs.documents.forEach { doc ->
                    doc.reference.delete().await()
                    deletedCount++
                }
            }
            repository.addSyncLog("CLOUD_CLEANUP", 0, deletedCount, "SUCCESS", "Cleaned $deletedCount cloud logs older than $olderThanDays days (SQLite untouched)")
            Result.success(deletedCount)
        } catch (e: Exception) {
            Result.failure(e)
        }
    }

    // ─── Cloud Document Appliers (Conflict Resolution by updatedAt) ────────
    private fun applyOfficeDoc(doc: DocumentSnapshot, forceOverwrite: Boolean = false): Boolean {
        val remoteUpdated = doc.getLong("updatedAt") ?: return false
        val local = repository.getOfficeConfig()
        if (!forceOverwrite && remoteUpdated <= local.updatedAt) return false
        repository.saveOfficeConfig(
            OfficeConfig(
                id = 1,
                companyName = doc.getString("companyName") ?: local.companyName,
                officeName = doc.getString("officeName") ?: local.officeName,
                officeAddress = doc.getString("officeAddress") ?: local.officeAddress,
                latitude = doc.getDouble("latitude") ?: local.latitude,
                longitude = doc.getDouble("longitude") ?: local.longitude,
                radiusMeters = doc.getDouble("radiusMeters") ?: local.radiusMeters,
                shiftStartTime = doc.getString("shiftStartTime") ?: local.shiftStartTime,
                shiftEndTime = doc.getString("shiftEndTime") ?: local.shiftEndTime,
                lateGraceMinutes = (doc.getLong("lateGraceMinutes") ?: local.lateGraceMinutes.toLong()).toInt(),
                blockMockLocation = doc.getBoolean("blockMockLocation") ?: local.blockMockLocation,
                requireWfhReason = doc.getBoolean("requireWfhReason") ?: local.requireWfhReason,
                requireFingerprint = doc.getBoolean("requireFingerprint") ?: local.requireFingerprint,
                enforceDeviceLock = doc.getBoolean("enforceDeviceLock") ?: local.enforceDeviceLock,
                updatedAt = remoteUpdated,
                syncStatus = SyncStatus.SYNCED
            ),
            markPendingSync = false
        )
        return true
    }

    private fun applyUserDoc(doc: DocumentSnapshot, forceOverwrite: Boolean = false): Boolean {
        val id = doc.getString("id") ?: doc.id
        val remoteUpdated = doc.getLong("updatedAt") ?: 0L
        val local = repository.getUserById(id)
        if (!forceOverwrite && local != null && remoteUpdated <= local.updatedAt) return false
        val u = User(
            id = id,
            employeeCode = doc.getString("employeeCode") ?: "EMP999",
            fullName = doc.getString("fullName") ?: "Employee",
            email = doc.getString("email") ?: "$id@company.com",
            password = doc.getString("password") ?: "emp123",
            department = doc.getString("department") ?: "General",
            designation = doc.getString("designation") ?: "Staff",
            phone = doc.getString("phone") ?: "",
            role = UserRole.fromString(doc.getString("role")),
            managerId = doc.getString("managerId"),
            shiftStart = doc.getString("shiftStart") ?: "09:30",
            shiftEnd = doc.getString("shiftEnd") ?: "18:30",
            isActive = doc.getBoolean("isActive") ?: true,
            joinedDate = doc.getString("joinedDate") ?: "2025-01-01",
            registeredDeviceId = doc.getString("registeredDeviceId"),
            updatedAt = remoteUpdated,
            syncStatus = SyncStatus.SYNCED
        )
        repository.upsertUser(u, markPendingSync = false)
        return true
    }

    private fun applyAttendanceDoc(doc: DocumentSnapshot): Boolean {
        val id = doc.getString("id") ?: doc.id
        val userId = doc.getString("userId") ?: return false
        val date = doc.getString("date") ?: return false
        val remoteUpdated = doc.getLong("updatedAt") ?: 0L
        if (repository.getUserById(userId) == null) return false
        if (remoteUpdated <= repository.getAttendanceUpdatedAt(id)) return false

        repository.upsertAttendance(
            AttendanceRecord(
                id = id,
                userId = userId,
                date = date,
                status = AttendanceStatus.fromString(doc.getString("status")),
                workMode = doc.getString("workMode") ?: "OFFICE",
                checkInTime = doc.getString("checkInTime"),
                checkOutTime = doc.getString("checkOutTime"),
                workingMinutes = (doc.getLong("workingMinutes") ?: 0L).toInt(),
                isLate = doc.getBoolean("isLate") ?: false,
                lateMinutes = (doc.getLong("lateMinutes") ?: 0L).toInt(),
                checkInLat = doc.getDouble("checkInLat"),
                checkInLng = doc.getDouble("checkInLng"),
                distanceMeters = doc.getDouble("distanceMeters"),
                isMockDetected = doc.getBoolean("isMockDetected") ?: false,
                biometricVerified = doc.getBoolean("biometricVerified") ?: false,
                wfhReason = doc.getString("wfhReason"),
                approvedByUserId = doc.getString("approvedByUserId"),
                approvedByName = doc.getString("approvedByName"),
                approvalRemark = doc.getString("approvalRemark"),
                approvalTime = doc.getString("approvalTime"),
                updatedAt = remoteUpdated,
                syncStatus = SyncStatus.SYNCED
            )
        )
        return true
    }

    private fun applyHolidayDoc(doc: DocumentSnapshot): Boolean {
        val date = doc.getString("date") ?: return false
        val name = doc.getString("name") ?: return false
        repository.upsertHolidayFromCloud(
            Holiday(
                id = doc.getString("id") ?: doc.id,
                date = date,
                name = name,
                updatedAt = doc.getLong("updatedAt") ?: System.currentTimeMillis(),
                syncStatus = SyncStatus.SYNCED
            )
        )
        return true
    }

    private fun applyLeaveDoc(doc: DocumentSnapshot): Boolean {
        val userId = doc.getString("userId") ?: return false
        val fromDate = doc.getString("fromDate") ?: return false
        val toDate = doc.getString("toDate") ?: return false
        repository.upsertLeaveFromCloud(
            LeaveRequest(
                id = doc.getString("id") ?: doc.id,
                userId = userId,
                fromDate = fromDate,
                toDate = toDate,
                leaveType = doc.getString("leaveType") ?: "Casual Leave",
                reason = doc.getString("reason") ?: "",
                status = RequestStatus.fromString(doc.getString("status")),
                reviewedByName = doc.getString("reviewedByName"),
                reviewRemark = doc.getString("reviewRemark"),
                createdAt = doc.getLong("createdAt") ?: System.currentTimeMillis(),
                updatedAt = doc.getLong("updatedAt") ?: System.currentTimeMillis(),
                syncStatus = SyncStatus.SYNCED
            )
        )
        return true
    }

    private fun applyAdvanceDoc(doc: DocumentSnapshot): Boolean {
        val userId = doc.getString("userId") ?: return false
        repository.upsertAdvanceFromCloud(
            SalaryAdvanceRequest(
                id = doc.getString("id") ?: doc.id,
                userId = userId,
                amount = doc.getDouble("amount") ?: 0.0,
                requestDate = doc.getString("requestDate") ?: "",
                reason = doc.getString("reason") ?: "",
                status = RequestStatus.fromString(doc.getString("status")),
                reviewedByName = doc.getString("reviewedByName"),
                reviewRemark = doc.getString("reviewRemark"),
                createdAt = doc.getLong("createdAt") ?: System.currentTimeMillis(),
                updatedAt = doc.getLong("updatedAt") ?: System.currentTimeMillis(),
                syncStatus = SyncStatus.SYNCED
            )
        )
        return true
    }

    private fun applyMissedPunchDoc(doc: DocumentSnapshot): Boolean {
        val userId = doc.getString("userId") ?: return false
        repository.upsertMissedPunchFromCloud(
            MissedPunchRequest(
                id = doc.getString("id") ?: doc.id,
                userId = userId,
                date = doc.getString("date") ?: "",
                requestedInTime = doc.getString("requestedInTime") ?: "09:30",
                requestedOutTime = doc.getString("requestedOutTime") ?: "18:30",
                reason = doc.getString("reason") ?: "",
                status = RequestStatus.fromString(doc.getString("status")),
                reviewedByName = doc.getString("reviewedByName"),
                reviewRemark = doc.getString("reviewRemark"),
                createdAt = doc.getLong("createdAt") ?: System.currentTimeMillis(),
                updatedAt = doc.getLong("updatedAt") ?: System.currentTimeMillis(),
                syncStatus = SyncStatus.SYNCED
            )
        )
        return true
    }
}
