package com.pramod.attendpro.ui

import android.Manifest
import android.content.Intent
import android.net.Uri
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Assessment
import androidx.compose.material.icons.rounded.CalendarMonth
import androidx.compose.material.icons.rounded.CheckCircle
import androidx.compose.material.icons.rounded.CurrencyRupee
import androidx.compose.material.icons.rounded.Dashboard
import androidx.compose.material.icons.rounded.EditCalendar
import androidx.compose.material.icons.rounded.ErrorOutline
import androidx.compose.material.icons.rounded.EventBusy
import androidx.compose.material.icons.rounded.FactCheck
import androidx.compose.material.icons.rounded.Groups
import androidx.compose.material.icons.rounded.HistoryToggleOff
import androidx.compose.material.icons.rounded.Home
import androidx.compose.material.icons.rounded.Logout
import androidx.compose.material.icons.rounded.Menu
import androidx.compose.material.icons.rounded.Person
import androidx.compose.material.icons.rounded.Settings
import androidx.compose.material.icons.rounded.SystemUpdate
import androidx.compose.material3.Badge
import androidx.compose.material3.BadgedBox
import androidx.compose.material3.DrawerValue
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.ModalDrawerSheet
import androidx.compose.material3.ModalNavigationDrawer
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.NavigationBarItemDefaults
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberDrawerState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.content.FileProvider
import com.pramod.attendpro.BuildConfig
import com.pramod.attendpro.data.model.RequestStatus
import com.pramod.attendpro.data.model.User
import com.pramod.attendpro.data.model.UserRole
import com.pramod.attendpro.data.repository.AttendanceRepository
import com.pramod.attendpro.data.sync.FirebaseSyncManager
import com.pramod.attendpro.export.ExportCategoryType
import com.pramod.attendpro.export.ExportFilterRequest
import com.pramod.attendpro.export.ReportExporter
import com.pramod.attendpro.license.TrialLicenseManager
import com.pramod.attendpro.location.GpsReading
import com.pramod.attendpro.location.LocationHelper
import com.pramod.attendpro.security.BiometricHelper
import com.pramod.attendpro.ui.components.AvatarBadge
import com.pramod.attendpro.ui.components.ExportCenterDialog
import com.pramod.attendpro.ui.components.ExportFormat
import com.pramod.attendpro.ui.components.shiftYearMonth
import com.pramod.attendpro.ui.screens.AdminDashboardScreen
import com.pramod.attendpro.ui.screens.AdminSettingsScreen
import com.pramod.attendpro.ui.screens.AnalyticsScreen
import com.pramod.attendpro.ui.screens.AppUpdateScreen
import com.pramod.attendpro.ui.screens.ApprovalsScreen
import com.pramod.attendpro.ui.screens.DailyAttendanceScreen
import com.pramod.attendpro.ui.screens.EmployeeDetailScreen
import com.pramod.attendpro.ui.screens.EmployeeHomeScreen
import com.pramod.attendpro.ui.screens.HolidaysScreen
import com.pramod.attendpro.ui.screens.LeaveRequestsScreen
import com.pramod.attendpro.ui.screens.LoginScreen
import com.pramod.attendpro.ui.screens.MissedPunchScreen
import com.pramod.attendpro.ui.screens.SalaryAdvanceScreen
import com.pramod.attendpro.ui.screens.TeamManagementScreen
import com.pramod.attendpro.ui.screens.TrialExpiredLockScreen
import com.pramod.attendpro.ui.theme.BrandColors
import com.pramod.attendpro.update.AppUpdateInfo
import com.pramod.attendpro.update.AppUpdater
import kotlinx.coroutines.launch
import java.io.File

private data class NavItem(
    val id: String,
    val label: String,
    val icon: ImageVector,
    val badgeCount: Int = 0,
    val badgeColor: Color = BrandColors.PendingAmber
)

@Composable
fun AttendProApp() {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val snackbarHostState = remember { SnackbarHostState() }
    val drawerState = rememberDrawerState(initialValue = DrawerValue.Closed)

    val repository = remember { AttendanceRepository(context) }
    val syncManager = remember { FirebaseSyncManager(context, repository) }
    val locationHelper = remember { LocationHelper(context) }
    val biometricHelper = remember { BiometricHelper(context) }
    val reportExporter = remember { ReportExporter(context) }
    val trialManager = remember { TrialLicenseManager(context) }
    val appUpdater = remember { AppUpdater(context) }

    var dataVersion by remember { mutableIntStateOf(0) }
    fun refreshData() { dataVersion++ }

    // In-App Update State (Auto Backup + Download + In-Place Overwrite)
    var latestUpdateInfo by remember { mutableStateOf<AppUpdateInfo?>(null) }
    var isCheckingUpdate by remember { mutableStateOf(false) }
    var isUpdatingApp by remember { mutableStateOf(false) }
    var updateStageText by remember { mutableStateOf<String?>(null) }
    var updateDownloadPercent by remember { mutableIntStateOf(0) }
    var updateErrorText by remember { mutableStateOf<String?>(null) }

    var currentUser by remember { mutableStateOf<User?>(repository.getSavedLoggedInUser()) }
    var loginError by remember { mutableStateOf<String?>(null) }
    var isLoggingIn by remember { mutableStateOf(false) }
    var activationError by remember { mutableStateOf<String?>(null) }

    var activeScreenId by remember(currentUser?.id) {
        mutableStateOf(
            when (currentUser?.role) {
                UserRole.ADMIN -> "dashboard"
                UserRole.MANAGER -> "checkin"
                UserRole.EMPLOYEE -> "checkin"
                null -> "dashboard"
            }
        )
    }

    var inspectEmployeeId by remember { mutableStateOf<String?>(null) }
    var selectedYearMonth by remember { mutableStateOf(repository.currentYearMonth()) }
    var selectedDailyDate by remember { mutableStateOf(repository.todayDate()) }

    var showExportDialog by remember { mutableStateOf(false) }
    var exportInitialDepartment by remember { mutableStateOf<String?>(null) }

    // Live GPS state
    var gpsReading by remember { mutableStateOf<GpsReading?>(null) }
    var isFetchingGps by remember { mutableStateOf(false) }
    var gpsError by remember { mutableStateOf<String?>(null) }
    var pendingCaptureOfficeGps by remember { mutableStateOf(false) }

    var isSyncing by remember { mutableStateOf(false) }

    fun showMessage(msg: String) {
        scope.launch {
            snackbarHostState.currentSnackbarData?.dismiss()
            snackbarHostState.showSnackbar(msg)
        }
    }

    fun navigateTo(screenId: String) {
        inspectEmployeeId = null
        activeScreenId = screenId
        scope.launch { drawerState.close() }
    }

    fun triggerAutoSyncIfConfigured() {
        val fb = repository.getFirebaseConfig()
        if (fb.isEnabled && fb.isConfigured && fb.autoSync && !isSyncing) {
            scope.launch {
                isSyncing = true
                syncManager.syncNow()
                isSyncing = false
                refreshData()
            }
        }
    }

    fun performManualSync() {
        scope.launch {
            isSyncing = true
            val res = syncManager.syncNow()
            isSyncing = false
            refreshData()
            showMessage(res.message)
        }
    }

    fun fetchLiveGps(saveAsOfficeLocation: Boolean = false) {
        scope.launch {
            isFetchingGps = true
            gpsError = null
            val res = locationHelper.fetchCurrentLocation()
            isFetchingGps = false
            res.onSuccess { reading ->
                gpsReading = reading
                if (saveAsOfficeLocation) {
                    val office = repository.getOfficeConfig()
                    repository.saveOfficeConfig(office.copy(latitude = reading.latitude, longitude = reading.longitude))
                    refreshData()
                    triggerAutoSyncIfConfigured()
                    showMessage("Office GPS location updated to current phone coordinates!")
                }
            }.onFailure { err ->
                gpsError = err.localizedMessage ?: "Failed to read GPS location."
                if (saveAsOfficeLocation) showMessage(gpsError ?: "Enable GPS first.")
            }
        }
    }

    val permissionLauncher = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.RequestMultiplePermissions()
    ) { perms ->
        val granted = perms[Manifest.permission.ACCESS_FINE_LOCATION] == true ||
            perms[Manifest.permission.ACCESS_COARSE_LOCATION] == true
        if (granted) {
            fetchLiveGps(saveAsOfficeLocation = pendingCaptureOfficeGps)
            pendingCaptureOfficeGps = false
        } else {
            gpsError = "Location permission denied. Please allow GPS access."
            showMessage("Location permission is required for GPS attendance.")
            pendingCaptureOfficeGps = false
        }
    }

    fun requestAndFetchGps(saveAsOffice: Boolean = false) {
        if (locationHelper.hasLocationPermission()) {
            fetchLiveGps(saveAsOfficeLocation = saveAsOffice)
        } else {
            pendingCaptureOfficeGps = saveAsOffice
            permissionLauncher.launch(
                arrayOf(Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION)
            )
        }
    }

    fun shareExportFile(file: File, mimeType: String, subject: String, formatLabel: String) {
        try {
            val uri = FileProvider.getUriForFile(context, "${context.packageName}.fileprovider", file)
            val intent = Intent(Intent.ACTION_SEND).apply {
                type = mimeType
                putExtra(Intent.EXTRA_STREAM, uri)
                putExtra(Intent.EXTRA_SUBJECT, subject)
                addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            }
            context.startActivity(Intent.createChooser(intent, "Share $formatLabel Report"))
            showMessage("Exported $formatLabel: ${file.name}")
        } catch (e: Exception) {
            showMessage("Share failed: ${e.localizedMessage}")
        }
    }

    fun exportAndShareReport(request: ExportFilterRequest, format: ExportFormat) {
        try {
            val prepared = reportExporter.prepareData(
                request,
                repository.getOfficeConfig(),
                repository.getAllUsers(),
                repository.getAllAttendanceInMonth(request.yearMonth)
            )
            when (format) {
                ExportFormat.EXCEL_XLSX -> shareExportFile(
                    reportExporter.exportExcelXlsx(prepared),
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    "${prepared.title} (${request.yearMonth})",
                    "Excel (.xlsx)"
                )
                ExportFormat.PDF -> shareExportFile(
                    reportExporter.exportPdf(prepared),
                    "application/pdf",
                    "${prepared.title} (${request.yearMonth})",
                    "PDF (.pdf)"
                )
                ExportFormat.CSV -> shareExportFile(
                    reportExporter.exportCsv(prepared),
                    "text/csv",
                    "${prepared.title} (${request.yearMonth})",
                    "CSV (.csv)"
                )
            }
        } catch (e: Exception) {
            showMessage("Export failed: ${e.localizedMessage}")
        }
    }

    fun exportFromToReport(fromDate: String, toDate: String, empId: String?, search: String, asPdf: Boolean) {
        try {
            val prepared = reportExporter.prepareDateRangeData(
                fromDate = fromDate.trim(),
                toDate = toDate.trim(),
                employeeId = empId,
                searchQuery = search,
                officeConfig = repository.getOfficeConfig(),
                allUsers = repository.getAllUsers(),
                rangeRecords = repository.getAttendanceInDateRange(fromDate.trim(), toDate.trim())
            )
            if (asPdf) {
                shareExportFile(reportExporter.exportPdf(prepared), "application/pdf", prepared.title, "From-To PDF")
            } else {
                shareExportFile(
                    reportExporter.exportExcelXlsx(prepared),
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    prepared.title,
                    "From-To Excel (.xlsx)"
                )
            }
        } catch (e: Exception) {
            showMessage("From-To export failed: ${e.localizedMessage}")
        }
    }

    fun exportSalaryAdvanceReport(asPdf: Boolean) {
        try {
            val office = repository.getOfficeConfig()
            val advances = repository.getAllSalaryAdvances()
            if (asPdf) {
                shareExportFile(
                    reportExporter.exportSalaryAdvancePdf(office.companyName, selectedYearMonth, advances),
                    "application/pdf",
                    "Salary Advance Register ($selectedYearMonth)",
                    "Salary Advance PDF"
                )
            } else {
                shareExportFile(
                    reportExporter.exportSalaryAdvanceExcelXlsx(office.companyName, selectedYearMonth, advances),
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    "Salary Advance Register ($selectedYearMonth)",
                    "Salary Advance Excel (.xlsx)"
                )
            }
        } catch (e: Exception) {
            showMessage("Advance export failed: ${e.localizedMessage}")
        }
    }

    fun shareEmployeeCredentialsOnWhatsApp(emp: User) {
        val company = repository.getOfficeConfig().companyName
        val pwaUrl = BuildConfig.PWA_URL
        val message = buildString {
            appendLine("*Welcome to $company Attendance App!*")
            appendLine()
            appendLine("Your staff login credentials are ready:")
            appendLine("• *Name:* ${emp.fullName}")
            appendLine("• *Employee ID:* ${emp.employeeCode}")
            appendLine("• *Role:* ${emp.role.label}")
            appendLine("• *Department:* ${emp.department}")
            appendLine("• *Login Email:* ${emp.email}")
            appendLine("• *Password:* ${emp.password}")
            appendLine("• *Shift:* ${emp.shiftStart} - ${emp.shiftEnd}")
            appendLine()
            appendLine("*Open Employee App (Works on iPhone & Android — No APK needed):*")
            appendLine(pwaUrl)
            appendLine()
            appendLine("*How to start:*")
            appendLine("1. Open the link above in Chrome (Android) or Safari (iPhone)")
            appendLine("2. Sign in with your Employee ID / Email & Password above")
            appendLine("3. Tap \"Install App\" / \"Add to Home Screen\" to use it like an app")
            appendLine("4. Allow GPS Location & Face ID / Fingerprint for daily Check-In")
        }

        val digitsOnly = emp.phone.filter { it.isDigit() }
        val waPhone = when {
            digitsOnly.length == 10 -> "91$digitsOnly"
            digitsOnly.length in 11..15 -> digitsOnly
            else -> ""
        }

        // 1. Try direct WhatsApp chat to employee's phone number if valid
        if (waPhone.isNotEmpty()) {
            try {
                val url = "https://wa.me/$waPhone?text=${Uri.encode(message)}"
                val waIntent = Intent(Intent.ACTION_VIEW, Uri.parse(url))
                context.startActivity(waIntent)
                showMessage("Opening WhatsApp for ${emp.fullName}...")
                return
            } catch (_: Exception) {
                // Fall through to WhatsApp send intent
            }
        }

        // 2. Fallback: WhatsApp chooser (personal or Business) -> standard Share Sheet
        try {
            val sendIntent = Intent(Intent.ACTION_SEND).apply {
                type = "text/plain"
                putExtra(Intent.EXTRA_TEXT, message)
                setPackage("com.whatsapp")
            }
            context.startActivity(sendIntent)
            showMessage("Opening WhatsApp to share credentials...")
        } catch (_: Exception) {
            try {
                val bizIntent = Intent(Intent.ACTION_SEND).apply {
                    type = "text/plain"
                    putExtra(Intent.EXTRA_TEXT, message)
                    setPackage("com.whatsapp.w4b")
                }
                context.startActivity(bizIntent)
                showMessage("Opening WhatsApp Business to share credentials...")
            } catch (_: Exception) {
                val chooser = Intent(Intent.ACTION_SEND).apply {
                    type = "text/plain"
                    putExtra(Intent.EXTRA_TEXT, message)
                    putExtra(Intent.EXTRA_SUBJECT, "$company Login Credentials - ${emp.fullName}")
                }
                context.startActivity(Intent.createChooser(chooser, "Share Login Details via WhatsApp"))
            }
        }
    }

    LaunchedEffect(currentUser?.id) {
        if (currentUser != null && locationHelper.hasLocationPermission()) {
            fetchLiveGps(false)
        }
        if (currentUser != null) {
            // Silent background update check
            appUpdater.checkForUpdate().onSuccess { info ->
                latestUpdateInfo = info
            }
        }
    }

    fun runCheckForUpdate() {
        scope.launch {
            isCheckingUpdate = true
            updateErrorText = null
            appUpdater.checkForUpdate()
                .onSuccess { latestUpdateInfo = it }
                .onFailure { updateErrorText = it.localizedMessage }
            isCheckingUpdate = false
        }
    }

    fun runBackupAndUpdate(info: AppUpdateInfo) {
        scope.launch {
            isUpdatingApp = true
            updateErrorText = null
            updateDownloadPercent = 0

            // Step 1: Safe Local SQLite Backup + Cloud Sync BEFORE downloading/installing!
            updateStageText = "Step 1/3: Backing up your database safely..."
            appUpdater.createSafeDatabaseBackup()
            if (repository.getFirebaseConfig().let { it.isEnabled && it.isConfigured }) {
                syncManager.syncNow()
            }

            // Step 2: Download latest APK from GitHub repo
            updateStageText = "Step 2/3: Downloading v${info.versionName}..."
            val dlRes = appUpdater.downloadApk(info.apkUrl) { pct ->
                updateDownloadPercent = pct
                updateStageText = "Step 2/3: Downloading v${info.versionName} ($pct%)..."
            }
            dlRes.onSuccess { apkFile ->
                // Step 3: Launch Android in-place installer (preserves existing SQLite DB & Firebase connection!)
                updateStageText = "Step 3/3: Opening installer (existing data stays safe)..."
                val installRes = appUpdater.launchInPlaceInstall(apkFile)
                installRes.onFailure { err ->
                    updateErrorText = err.localizedMessage
                    showMessage(err.localizedMessage ?: "Please allow install permission and retry.")
                }
            }.onFailure { err ->
                updateErrorText = err.localizedMessage
                showMessage(err.localizedMessage ?: "Update download failed.")
            }

            isUpdatingApp = false
        }
    }

    val trialStatus = remember(dataVersion) { trialManager.getTrialStatus() }
    val isDummyDataActive = remember(dataVersion) { repository.isDummyDataActive() }
    val officeConfig = remember(dataVersion) { repository.getOfficeConfig() }
    val firebaseConfig = remember(dataVersion) { repository.getFirebaseConfig() }

    // Lightweight Real-Time Live Sync Listener (Only active while logged in & Firebase enabled -> 0 lag!)
    DisposableEffect(currentUser?.id, firebaseConfig.isEnabled, firebaseConfig.projectId) {
        if (currentUser != null && firebaseConfig.isEnabled && firebaseConfig.isConfigured) {
            syncManager.startLiveListeners {
                refreshData()
            }
            // One lightweight incremental catch-up sync in background when opening app
            triggerAutoSyncIfConfigured()
        }
        onDispose {
            syncManager.stopLiveListeners()
        }
    }
    val allUsers = remember(dataVersion) { repository.getAllUsers() }
    val todayDate = repository.todayDate()
    val todayRecordsMap = remember(dataVersion) { repository.getAttendanceByDate(todayDate).associateBy { it.userId } }
    val pendingCounts = remember(dataVersion) { repository.getPendingSyncCounts() }
    val totalPendingSync = pendingCounts.first + pendingCounts.second + pendingCounts.third

    // AUTOMATIC 30-DAY DEMO LOCK
    if (trialStatus.isExpired) {
        TrialExpiredLockScreen(
            trialStatus = trialStatus,
            companyName = officeConfig.companyName,
            activationError = activationError,
            onActivateKey = { key ->
                trialManager.activateWithKey(key)
                    .onSuccess {
                        activationError = null
                        refreshData()
                    }
                    .onFailure { err ->
                        activationError = err.localizedMessage ?: "Invalid activation key"
                    }
            }
        )
        return
    }

    val user = currentUser
    if (user == null) {
        LoginScreen(
            companyName = officeConfig.companyName,
            trialStatus = trialStatus,
            isLoggingIn = isLoggingIn,
            errorMessage = loginError,
            onLogin = { identifier, pwd ->
                val devId = biometricHelper.getDeviceId()
                scope.launch {
                    isLoggingIn = true
                    loginError = null
                    // Always pull latest users + office GPS live from Firebase Server first,
                    // so newly created Employee IDs & updated passwords work immediately on any phone!
                    var cloudErrMsg: String? = null
                    if (firebaseConfig.isEnabled && firebaseConfig.isConfigured) {
                        val pullRes = syncManager.pullUsersAndOfficeForLogin()
                        pullRes.onFailure { e ->
                            cloudErrMsg = e.localizedMessage
                        }
                    }
                    val attempt = repository.authenticate(identifier, pwd, devId)
                    isLoggingIn = false
                    attempt.onSuccess { loggedIn ->
                        loginError = null
                        currentUser = loggedIn
                        inspectEmployeeId = null
                        refreshData()
                        // Push device binding & pull personal attendance/holidays cleanly in background
                        triggerAutoSyncIfConfigured()
                    }.onFailure { err ->
                        loginError = if (cloudErrMsg != null) {
                            "Could not connect to server (check internet). ${err.localizedMessage ?: ""}".trim()
                        } else {
                            err.localizedMessage ?: "Invalid Employee ID / Email or Password"
                        }
                    }
                }
            }
        )
        return
    }

    val freshUser = remember(dataVersion, user.id) { repository.getUserById(user.id) ?: user }
    val dailyOverview = remember(dataVersion) { repository.getCompanyDailyOverview(todayDate) }
    val pendingWfhCount = remember(dataVersion, freshUser.id) {
        if (freshUser.role == UserRole.EMPLOYEE) 0 else repository.getPendingWfhCount(freshUser)
    }
    val leaveRequests = remember(dataVersion, freshUser.id) { repository.getLeaveRequests(freshUser) }
    val advanceRequests = remember(dataVersion, freshUser.id) { repository.getSalaryAdvances(freshUser) }
    val missedPunchRequests = remember(dataVersion, freshUser.id) { repository.getMissedPunchRequests(freshUser) }

    val pendingLeaveBadge = leaveRequests.count { it.first.status == RequestStatus.PENDING }
    val pendingAdvBadge = advanceRequests.count { it.first.status == RequestStatus.PENDING }
    val pendingMissedBadge = missedPunchRequests.count { it.first.status == RequestStatus.PENDING }

    val hasNewUpdate = latestUpdateInfo?.isNewerThanInstalled == true
    val updateBadge = if (hasNewUpdate) 1 else 0

    val drawerItems = remember(freshUser.role, pendingWfhCount, pendingLeaveBadge, pendingAdvBadge, pendingMissedBadge, updateBadge) {
        when (freshUser.role) {
            UserRole.ADMIN -> listOf(
                NavItem("dashboard", "Dashboard", Icons.Rounded.Dashboard),
                NavItem("team", "Employees & QR", Icons.Rounded.Groups),
                NavItem("daily", "Daily Attendance (Edit)", Icons.Rounded.EditCalendar),
                NavItem("analytics", "Monthly / From-To", Icons.Rounded.Assessment),
                NavItem("holidays", "Holidays", Icons.Rounded.CalendarMonth),
                NavItem("approvals", "WFH Approvals", Icons.Rounded.FactCheck, pendingWfhCount, BrandColors.PendingAmber),
                NavItem("leaves", "Leave Requests", Icons.Rounded.EventBusy, pendingLeaveBadge, BrandColors.DangerRed),
                NavItem("advances", "Salary Advance", Icons.Rounded.CurrencyRupee, pendingAdvBadge, BrandColors.DangerRed),
                NavItem("missed", "Missed Punch", Icons.Rounded.HistoryToggleOff, pendingMissedBadge, BrandColors.PendingAmber),
                NavItem("updates", "App Updates", Icons.Rounded.SystemUpdate, updateBadge, BrandColors.OfficeGreen),
                NavItem("settings", "Settings & Sync", Icons.Rounded.Settings)
            )
            UserRole.MANAGER -> listOf(
                NavItem("checkin", "Fingerprint Check-In", Icons.Rounded.Home),
                NavItem("approvals", "WFH Approvals", Icons.Rounded.FactCheck, pendingWfhCount, BrandColors.PendingAmber),
                NavItem("team", "My Team & QR", Icons.Rounded.Groups),
                NavItem("leaves", "Leave Requests", Icons.Rounded.EventBusy, pendingLeaveBadge, BrandColors.DangerRed),
                NavItem("missed", "Missed Punch", Icons.Rounded.HistoryToggleOff, pendingMissedBadge, BrandColors.PendingAmber),
                NavItem("advances", "Salary Advance", Icons.Rounded.CurrencyRupee, pendingAdvBadge, BrandColors.Secondary),
                NavItem("holidays", "Holiday List", Icons.Rounded.CalendarMonth),
                NavItem("updates", "App Updates", Icons.Rounded.SystemUpdate, updateBadge, BrandColors.OfficeGreen),
                NavItem("settings", "Profile & Settings", Icons.Rounded.Person)
            )
            UserRole.EMPLOYEE -> listOf(
                NavItem("checkin", "Fingerprint Check-In", Icons.Rounded.Home),
                NavItem("myreport", "My Attendance Report", Icons.Rounded.Assessment),
                NavItem("leaves", "Apply Leave", Icons.Rounded.EventBusy, pendingLeaveBadge, BrandColors.Primary),
                NavItem("advances", "Salary Advance", Icons.Rounded.CurrencyRupee, pendingAdvBadge, BrandColors.Secondary),
                NavItem("missed", "Missed Punch", Icons.Rounded.HistoryToggleOff, pendingMissedBadge, BrandColors.PendingAmber),
                NavItem("holidays", "Holiday List", Icons.Rounded.CalendarMonth),
                NavItem("updates", "App Updates", Icons.Rounded.SystemUpdate, updateBadge, BrandColors.OfficeGreen),
                NavItem("settings", "My Profile", Icons.Rounded.Person)
            )
        }
    }

    val bottomTabs = remember(freshUser.role, pendingWfhCount) {
        when (freshUser.role) {
            UserRole.ADMIN -> listOf(
                NavItem("dashboard", "Dashboard", Icons.Rounded.Dashboard),
                NavItem("daily", "Daily", Icons.Rounded.EditCalendar),
                NavItem("approvals", "WFH", Icons.Rounded.FactCheck, pendingWfhCount),
                NavItem("analytics", "Reports", Icons.Rounded.Assessment),
                NavItem("team", "Staff", Icons.Rounded.Groups)
            )
            UserRole.MANAGER -> listOf(
                NavItem("checkin", "Check-In", Icons.Rounded.Home),
                NavItem("approvals", "WFH", Icons.Rounded.FactCheck, pendingWfhCount),
                NavItem("team", "Team", Icons.Rounded.Groups),
                NavItem("leaves", "Leaves", Icons.Rounded.EventBusy, pendingLeaveBadge)
            )
            UserRole.EMPLOYEE -> listOf(
                NavItem("checkin", "Check-In", Icons.Rounded.Home),
                NavItem("myreport", "Report", Icons.Rounded.Assessment),
                NavItem("leaves", "Leaves", Icons.Rounded.EventBusy),
                NavItem("holidays", "Holidays", Icons.Rounded.CalendarMonth)
            )
        }
    }

    val liveDistanceMeters = gpsReading?.let {
        locationHelper.calculateDistanceMeters(it.latitude, it.longitude, officeConfig.latitude, officeConfig.longitude)
    }

    fun executeCheckInWithBiometric(emp: User) {
        val reading = gpsReading
        val dist = liveDistanceMeters
        if (reading == null || dist == null) {
            requestAndFetchGps(false)
            showMessage("Fetching your live GPS location...")
            return
        }
        val performSave: (Boolean) -> Unit = { verified ->
            repository.markOfficeCheckIn(
                user = emp,
                latitude = reading.latitude,
                longitude = reading.longitude,
                distanceMeters = dist,
                isMockLocation = reading.isMockLocation,
                biometricVerified = verified
            ).onSuccess {
                refreshData()
                triggerAutoSyncIfConfigured()
                showMessage(
                    if (verified) "Fingerprint & Office GPS Verified! Marked Present (Office)."
                    else "Checked in successfully! Marked Present (Office)."
                )
            }.onFailure { err ->
                showMessage(err.localizedMessage ?: "Check-in blocked")
            }
        }

        if (officeConfig.requireFingerprint) {
            biometricHelper.promptFingerprintVerification(
                title = "Fingerprint Check-In",
                subtitle = "${emp.fullName} (${emp.employeeCode})",
                description = "Touch fingerprint sensor to verify your identity & mark Office Present.",
                onSuccess = { performSave(true) },
                onError = { errMsg -> showMessage(errMsg) }
            )
        } else {
            performSave(false)
        }
    }

    fun executeCheckOutWithBiometric(emp: User) {
        val performCheckout: () -> Unit = {
            repository.markCheckOut(emp.id)
                .onSuccess { rec ->
                    refreshData()
                    triggerAutoSyncIfConfigured()
                    showMessage("Checked out at ${rec.checkOutTime}. Total logged: ${rec.formattedHours}")
                }
                .onFailure { err ->
                    showMessage(err.localizedMessage ?: "Check-out failed")
                }
        }

        if (officeConfig.requireFingerprint) {
            biometricHelper.promptFingerprintVerification(
                title = "Fingerprint Check-Out",
                subtitle = "${emp.fullName} (${emp.employeeCode})",
                description = "Touch fingerprint sensor to confirm your shift Check-Out.",
                onSuccess = performCheckout,
                onError = { errMsg -> showMessage(errMsg) }
            )
        } else {
            performCheckout()
        }
    }

    ModalNavigationDrawer(
        drawerState = drawerState,
        drawerContent = {
            // Crisp Corporate Light Navigation Drawer (Strictly NO Black Theme!)
            ModalDrawerSheet(
                drawerContainerColor = Color.White,
                modifier = Modifier.width(290.dp)
            ) {
                Column(
                    modifier = Modifier
                        .fillMaxSize()
                        .statusBarsPadding()
                        .verticalScroll(rememberScrollState())
                        .padding(16.dp),
                    verticalArrangement = Arrangement.spacedBy(6.dp)
                ) {
                    // OHC Services Teal-to-Blue Gradient Drawer Header
                    Box(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(14.dp))
                            .background(
                                Brush.horizontalGradient(
                                    colors = listOf(BrandColors.HeaderTealStart, BrandColors.HeaderBlueEnd)
                                )
                            )
                            .padding(14.dp)
                    ) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Surface(
                                shape = RoundedCornerShape(50),
                                color = Color.White.copy(alpha = 0.22f)
                            ) {
                                Box(modifier = Modifier.size(42.dp), contentAlignment = Alignment.Center) {
                                    Text(freshUser.initials, color = Color.White, fontWeight = FontWeight.Bold, fontSize = 15.sp)
                                }
                            }
                            Spacer(modifier = Modifier.width(10.dp))
                            Column {
                                Text(officeConfig.companyName, fontWeight = FontWeight.Bold, fontSize = 16.sp, color = Color.White)
                                Text("${freshUser.role.label} Dashboard • ${freshUser.fullName}", fontSize = 11.sp, color = Color.White.copy(alpha = 0.9f))
                            }
                        }
                    }

                    Spacer(modifier = Modifier.height(6.dp))

                    drawerItems.forEach { item ->
                        val selected = activeScreenId == item.id && inspectEmployeeId == null
                        Surface(
                            modifier = Modifier
                                .fillMaxWidth()
                                .clip(RoundedCornerShape(12.dp))
                                .clickable { navigateTo(item.id) },
                            color = if (selected) BrandColors.Primary else Color.Transparent,
                            shape = RoundedCornerShape(12.dp)
                        ) {
                            Row(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .padding(horizontal = 12.dp, vertical = 11.dp),
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.SpaceBetween
                            ) {
                                Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.weight(1f)) {
                                    Icon(
                                        imageVector = item.icon,
                                        contentDescription = item.label,
                                        tint = if (selected) Color.White else BrandColors.Primary,
                                        modifier = Modifier.size(20.dp)
                                    )
                                    Spacer(modifier = Modifier.width(12.dp))
                                    Text(
                                        text = item.label,
                                        fontSize = 14.sp,
                                        fontWeight = if (selected) FontWeight.Bold else FontWeight.SemiBold,
                                        color = if (selected) Color.White else BrandColors.TextPrimary
                                    )
                                }
                                if (item.badgeCount > 0) {
                                    Surface(
                                        shape = RoundedCornerShape(50),
                                        color = if (selected) Color.White else item.badgeColor
                                    ) {
                                        Text(
                                            text = "${item.badgeCount}",
                                            color = if (selected) BrandColors.Primary else Color.White,
                                            fontSize = 11.sp,
                                            fontWeight = FontWeight.Bold,
                                            modifier = Modifier.padding(horizontal = 8.dp, vertical = 2.dp)
                                        )
                                    }
                                }
                            }
                        }
                    }

                    Spacer(modifier = Modifier.height(10.dp))
                    HorizontalDivider(color = BrandColors.Border)
                    Spacer(modifier = Modifier.height(6.dp))

                    // Logout Button
                    Surface(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(12.dp))
                            .clickable {
                                scope.launch { drawerState.close() }
                                repository.saveLoggedInUser(null)
                                currentUser = null
                                inspectEmployeeId = null
                                loginError = null
                            },
                        color = BrandColors.DangerRedBg,
                        border = BorderStroke(1.dp, BrandColors.DangerRedBorder),
                        shape = RoundedCornerShape(12.dp)
                    ) {
                        Row(
                            modifier = Modifier.padding(horizontal = 14.dp, vertical = 12.dp),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.Center
                        ) {
                            Icon(Icons.Rounded.Logout, contentDescription = "Logout", tint = BrandColors.DangerRed, modifier = Modifier.size(18.dp))
                            Spacer(modifier = Modifier.width(8.dp))
                            Text("LOGOUT", color = BrandColors.DangerRed, fontWeight = FontWeight.Bold, fontSize = 13.sp)
                        }
                    }

                    Spacer(modifier = Modifier.height(6.dp))
                    Text(
                        text = "© ${officeConfig.companyName}",
                        fontSize = 11.sp,
                        color = BrandColors.TextMuted,
                        modifier = Modifier.padding(horizontal = 4.dp)
                    )
                }
            }
        }
    ) {
        Scaffold(
            containerColor = BrandColors.Background,
            topBar = {
                if (inspectEmployeeId == null) {
                    Column(
                        modifier = Modifier
                            .fillMaxWidth()
                            .background(BrandColors.Background)
                            .statusBarsPadding()
                    ) {
                        // Comfortable, Easy-to-Tap MENU Bar safely below Status Bar / Notch
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .padding(horizontal = 14.dp, vertical = 10.dp),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.SpaceBetween
                        ) {
                            Surface(
                                modifier = Modifier
                                    .clip(RoundedCornerShape(12.dp))
                                    .clickable { scope.launch { drawerState.open() } },
                                color = BrandColors.PrimaryDark,
                                shadowElevation = 2.dp,
                                shape = RoundedCornerShape(12.dp)
                            ) {
                                Row(
                                    modifier = Modifier.padding(horizontal = 16.dp, vertical = 10.dp),
                                    verticalAlignment = Alignment.CenterVertically
                                ) {
                                    Icon(Icons.Rounded.Menu, contentDescription = "Open Menu", tint = Color.White, modifier = Modifier.size(20.dp))
                                    Spacer(modifier = Modifier.width(8.dp))
                                    Text("MENU", color = Color.White, fontWeight = FontWeight.Bold, fontSize = 13.sp)
                                }
                            }
                            Text(
                                text = freshUser.fullName,
                                fontSize = 13.sp,
                                fontWeight = FontWeight.SemiBold,
                                color = BrandColors.TextSecondary
                            )
                        }

                        // OHC SERVICES Signature Emerald-Teal -> Ocean-Blue Gradient Header Banner
                        Box(
                            modifier = Modifier
                                .fillMaxWidth()
                                .background(
                                    Brush.horizontalGradient(
                                        colors = listOf(BrandColors.HeaderTealStart, BrandColors.HeaderBlueEnd)
                                    )
                                )
                                .padding(horizontal = 16.dp, vertical = 12.dp),
                            contentAlignment = Alignment.Center
                        ) {
                            Column(horizontalAlignment = Alignment.CenterHorizontally) {
                                Text(
                                    text = "${officeConfig.companyName.uppercase()} - ${freshUser.role.label.uppercase()}",
                                    color = Color.White,
                                    fontWeight = FontWeight.Bold,
                                    fontSize = 18.sp
                                )
                                Text(
                                    text = if (freshUser.role == UserRole.ADMIN) {
                                        "Admin Control Dashboard • GPS & Fingerprint Attendance"
                                    } else {
                                        "Smart GPS & Fingerprint Attendance Portal"
                                    },
                                    color = Color.White.copy(alpha = 0.9f),
                                    fontSize = 11.sp,
                                    fontWeight = FontWeight.Medium
                                )
                            }
                        }
                    }
                }
            },
            snackbarHost = {
                SnackbarHost(hostState = snackbarHostState) { data ->
                    val msg = data.visuals.message
                    val isError = msg.contains("failed", true) || msg.contains("error", true) ||
                        msg.contains("blocked", true) || msg.contains("denied", true) ||
                        msg.contains("outside", true) || msg.contains("invalid", true) ||
                        msg.contains("cancelled", true) || msg.contains("locked", true) ||
                        msg.contains("no fingerprint", true)

                    Surface(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(horizontal = 16.dp, vertical = 10.dp),
                        shape = RoundedCornerShape(14.dp),
                        color = Color.White,
                        shadowElevation = 6.dp,
                        border = BorderStroke(1.5.dp, if (isError) BrandColors.DangerRedBorder else BrandColors.OfficeGreenBorder)
                    ) {
                        Row(
                            modifier = Modifier.fillMaxWidth().padding(horizontal = 14.dp, vertical = 12.dp),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.SpaceBetween
                        ) {
                            Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.weight(1f)) {
                                Icon(
                                    imageVector = if (isError) Icons.Rounded.ErrorOutline else Icons.Rounded.CheckCircle,
                                    contentDescription = null,
                                    tint = if (isError) BrandColors.DangerRed else BrandColors.OfficeGreen,
                                    modifier = Modifier.size(22.dp)
                                )
                                Spacer(modifier = Modifier.width(10.dp))
                                Text(text = msg, color = BrandColors.TextPrimary, fontSize = 13.sp, fontWeight = FontWeight.SemiBold, lineHeight = 18.sp)
                            }
                            TextButton(onClick = { data.dismiss() }) {
                                Text("OK", color = BrandColors.Primary, fontWeight = FontWeight.Bold, fontSize = 13.sp)
                            }
                        }
                    }
                }
            },
            bottomBar = {
                if (inspectEmployeeId == null) {
                    Box(modifier = Modifier.background(BrandColors.Surface)) {
                        HorizontalDivider(color = BrandColors.Border, thickness = 1.dp)
                        NavigationBar(containerColor = BrandColors.Surface, tonalElevation = 0.dp) {
                            bottomTabs.forEach { tab ->
                                val selected = activeScreenId == tab.id
                                NavigationBarItem(
                                    selected = selected,
                                    onClick = { activeScreenId = tab.id },
                                    icon = {
                                        if (tab.badgeCount > 0) {
                                            BadgedBox(
                                                badge = {
                                                    Badge(containerColor = BrandColors.PendingAmber, contentColor = Color.White) {
                                                        Text("${tab.badgeCount}", fontSize = 10.sp, fontWeight = FontWeight.Bold)
                                                    }
                                                }
                                            ) { Icon(tab.icon, contentDescription = tab.label) }
                                        } else {
                                            Icon(tab.icon, contentDescription = tab.label)
                                        }
                                    },
                                    label = {
                                        Text(tab.label, fontSize = 11.sp, fontWeight = if (selected) FontWeight.Bold else FontWeight.Medium)
                                    },
                                    colors = NavigationBarItemDefaults.colors(
                                        selectedIconColor = BrandColors.Primary,
                                        selectedTextColor = BrandColors.Primary,
                                        indicatorColor = BrandColors.PrimaryLight,
                                        unselectedIconColor = BrandColors.TextMuted,
                                        unselectedTextColor = BrandColors.TextMuted
                                    )
                                )
                            }
                        }
                    }
                }
            }
        ) { innerPadding ->
            Box(
                modifier = Modifier
                    .fillMaxSize()
                    .padding(innerPadding)
                    .then(if (inspectEmployeeId != null) Modifier.statusBarsPadding() else Modifier)
            ) {
                val targetInspectId = inspectEmployeeId
                if (targetInspectId != null) {
                    val report = remember(dataVersion, targetInspectId, selectedYearMonth) {
                        repository.getEmployeeMonthlyReport(targetInspectId, selectedYearMonth)
                    }
                    if (report != null) {
                        EmployeeDetailScreen(
                            report = report,
                            viewerRole = freshUser.role,
                            showBackButton = true,
                            onBack = { inspectEmployeeId = null },
                            onChangeMonth = { delta -> selectedYearMonth = shiftYearMonth(selectedYearMonth, delta) },
                            onExportEmployeeExcel = {
                                exportAndShareReport(
                                    ExportFilterRequest(selectedYearMonth, ExportCategoryType.SINGLE_EMPLOYEE, employeeId = targetInspectId),
                                    ExportFormat.EXCEL_XLSX
                                )
                            },
                            onExportEmployeePdf = {
                                exportAndShareReport(
                                    ExportFilterRequest(selectedYearMonth, ExportCategoryType.SINGLE_EMPLOYEE, employeeId = targetInspectId),
                                    ExportFormat.PDF
                                )
                            },
                            onAdminManualOverride = { date, status, checkIn, checkOut, remark ->
                                repository.adminOverrideAttendance(freshUser, targetInspectId, date, status, checkIn, checkOut, remark)
                                    .onSuccess {
                                        refreshData()
                                        triggerAutoSyncIfConfigured()
                                        showMessage("Updated ${report.user.fullName}'s attendance for $date to ${status.label}")
                                    }
                                    .onFailure { showMessage(it.localizedMessage ?: "Override failed") }
                            }
                        )
                    } else {
                        inspectEmployeeId = null
                    }
                } else {
                    when (activeScreenId) {
                        "dashboard" -> {
                            val weeklyTrend = remember(dataVersion) { repository.getLast7WorkingDaysTrend() }
                            val activeUsers = remember(dataVersion) { allUsers.filter { it.isActive } }
                            AdminDashboardScreen(
                                adminUser = freshUser,
                                officeConfig = officeConfig,
                                trialStatus = trialStatus,
                                overview = dailyOverview,
                                weeklyTrend = weeklyTrend,
                                activeUsers = activeUsers,
                                todayRecordsByUser = todayRecordsMap,
                                pendingSyncCount = totalPendingSync,
                                isFirebaseConnected = firebaseConfig.isEnabled && firebaseConfig.isConfigured,
                                isSyncing = isSyncing,
                                isDummyDataActive = isDummyDataActive,
                                onClearDummyData = {
                                    scope.launch {
                                        isSyncing = true
                                        val res = syncManager.clearAllDummyDataEverywhere(freshUser.id)
                                        isSyncing = false
                                        inspectEmployeeId = null
                                        refreshData()
                                        syncManager.startLiveListeners { refreshData() }
                                        res.onSuccess { showMessage(it) }
                                            .onFailure { showMessage(it.localizedMessage ?: "Cleared locally") }
                                    }
                                },
                                onNavigateToApprovals = { activeScreenId = "approvals" },
                                onNavigateToTeam = { activeScreenId = "team" },
                                onNavigateToDailyAttendance = { activeScreenId = "daily" },
                                onNavigateToAnalytics = { activeScreenId = "analytics" },
                                onNavigateToHolidays = { activeScreenId = "holidays" },
                                onNavigateToLeaves = { activeScreenId = "leaves" },
                                onNavigateToAdvances = { activeScreenId = "advances" },
                                onNavigateToMissedPunch = { activeScreenId = "missed" },
                                onNavigateToSettings = { activeScreenId = "settings" },
                                onOpenExportCenter = {
                                    exportInitialDepartment = null
                                    showExportDialog = true
                                },
                                onSyncNow = { performManualSync() },
                                onEmployeeClick = { empId -> inspectEmployeeId = empId }
                            )
                        }

                        "daily" -> {
                            val activeUsers = remember(dataVersion) { allUsers.filter { it.isActive } }
                            val dateRecs = remember(dataVersion, selectedDailyDate) {
                                repository.getAttendanceByDate(selectedDailyDate).associateBy { it.userId }
                            }
                            DailyAttendanceScreen(
                                selectedDate = selectedDailyDate,
                                activeUsers = activeUsers,
                                recordsByUser = dateRecs,
                                isAdmin = freshUser.role == UserRole.ADMIN,
                                onChangeDate = { selectedDailyDate = it },
                                onEmployeeClick = { empId -> inspectEmployeeId = empId },
                                onAdminCorrectPunch = { uid, date, status, inT, outT, note ->
                                    repository.adminOverrideAttendance(freshUser, uid, date, status, inT, outT, note)
                                        .onSuccess {
                                            refreshData()
                                            triggerAutoSyncIfConfigured()
                                            showMessage("Attendance saved for $date!")
                                        }
                                        .onFailure { showMessage(it.localizedMessage ?: "Failed to save") }
                                }
                            )
                        }

                        "holidays" -> {
                            val holidays = remember(dataVersion) { repository.getAllHolidays() }
                            HolidaysScreen(
                                holidays = holidays,
                                currentYearMonth = selectedYearMonth,
                                todayDate = todayDate,
                                isAdmin = freshUser.role == UserRole.ADMIN,
                                onAddHoliday = { date, name ->
                                    repository.addHoliday(date, name)
                                        .onSuccess {
                                            refreshData()
                                            triggerAutoSyncIfConfigured()
                                            showMessage("Holiday '$name' added for $date!")
                                        }
                                        .onFailure { showMessage(it.localizedMessage ?: "Invalid holiday input") }
                                },
                                onAddAllSundays = { ym ->
                                    val count = repository.addAllSundaysForMonth(ym)
                                    refreshData()
                                    triggerAutoSyncIfConfigured()
                                    showMessage("Added all $count Sundays for $ym!")
                                },
                                onDeleteHoliday = { id ->
                                    repository.deleteHoliday(id)
                                    refreshData()
                                    showMessage("Holiday removed.")
                                }
                            )
                        }

                        "leaves" -> {
                            LeaveRequestsScreen(
                                currentUser = freshUser,
                                todayDate = todayDate,
                                requests = leaveRequests,
                                onApplyLeave = { from, to, type, reason ->
                                    repository.submitLeaveRequest(freshUser.id, from, to, type, reason)
                                        .onSuccess {
                                            refreshData()
                                            triggerAutoSyncIfConfigured()
                                            showMessage("Leave request submitted for approval!")
                                        }
                                        .onFailure { showMessage(it.localizedMessage ?: "Could not apply leave") }
                                },
                                onDecideLeave = { reqId, approve, remark ->
                                    repository.decideLeaveRequest(reqId, freshUser, approve, remark)
                                        .onSuccess {
                                            refreshData()
                                            triggerAutoSyncIfConfigured()
                                            showMessage(if (approve) "Leave Approved & marked on attendance sheet!" else "Leave Rejected.")
                                        }
                                        .onFailure { showMessage(it.localizedMessage ?: "Action failed") }
                                }
                            )
                        }

                        "advances" -> {
                            SalaryAdvanceScreen(
                                currentUser = freshUser,
                                requests = advanceRequests,
                                onRequestAdvance = { amount, reason ->
                                    repository.submitSalaryAdvance(freshUser.id, amount, reason)
                                        .onSuccess {
                                            refreshData()
                                            triggerAutoSyncIfConfigured()
                                            showMessage("Salary advance request submitted!")
                                        }
                                        .onFailure { showMessage(it.localizedMessage ?: "Invalid amount/reason") }
                                },
                                onDecideAdvance = { reqId, status, remark ->
                                    repository.decideSalaryAdvance(reqId, freshUser, status, remark)
                                    refreshData()
                                    triggerAutoSyncIfConfigured()
                                    showMessage("Salary advance updated to ${status.label}!")
                                },
                                onExportAdvanceExcel = { exportSalaryAdvanceReport(asPdf = false) },
                                onExportAdvancePdf = { exportSalaryAdvanceReport(asPdf = true) }
                            )
                        }

                        "missed" -> {
                            MissedPunchScreen(
                                currentUser = freshUser,
                                todayDate = todayDate,
                                requests = missedPunchRequests,
                                onSubmitMissedPunch = { date, inT, outT, reason ->
                                    repository.submitMissedPunchRequest(freshUser.id, date, inT, outT, reason)
                                        .onSuccess {
                                            refreshData()
                                            triggerAutoSyncIfConfigured()
                                            showMessage("Missed punch correction request sent to Admin!")
                                        }
                                        .onFailure { showMessage(it.localizedMessage ?: "Invalid missed punch input") }
                                },
                                onDecideMissedPunch = { reqId, approve, remark ->
                                    repository.decideMissedPunchRequest(reqId, freshUser, approve, remark)
                                        .onSuccess {
                                            refreshData()
                                            triggerAutoSyncIfConfigured()
                                            showMessage(if (approve) "Missed punch approved & attendance updated!" else "Missed punch rejected.")
                                        }
                                        .onFailure { showMessage(it.localizedMessage ?: "Action failed") }
                                }
                            )
                        }

                        "checkin" -> {
                            val todayRec = remember(dataVersion, freshUser.id) { repository.getTodayAttendance(freshUser.id) }
                            val myReport = remember(dataVersion, freshUser.id, selectedYearMonth) {
                                repository.getEmployeeMonthlyReport(freshUser.id, selectedYearMonth)
                            }
                            EmployeeHomeScreen(
                                currentUser = freshUser,
                                officeConfig = officeConfig,
                                todayRecord = todayRec,
                                monthlyReport = myReport,
                                gpsReading = gpsReading,
                                distanceMeters = liveDistanceMeters,
                                isFetchingGps = isFetchingGps,
                                gpsError = gpsError,
                                pendingTeamApprovals = pendingWfhCount,
                                pendingSyncCount = totalPendingSync,
                                isFirebaseConnected = firebaseConfig.isEnabled && firebaseConfig.isConfigured,
                                isSyncing = isSyncing,
                                onRefreshGps = { requestAndFetchGps(false) },
                                onOfficeCheckIn = { executeCheckInWithBiometric(freshUser) },
                                onSubmitWfhRequest = { reason ->
                                    repository.submitWfhRequest(
                                        user = freshUser,
                                        reason = reason,
                                        latitude = gpsReading?.latitude,
                                        longitude = gpsReading?.longitude,
                                        distanceMeters = liveDistanceMeters
                                    ).onSuccess {
                                        refreshData()
                                        triggerAutoSyncIfConfigured()
                                        showMessage("WFH Request sent to Manager! Attendance will mark Present once approved.")
                                    }.onFailure { err ->
                                        showMessage(err.localizedMessage ?: "Could not submit WFH request")
                                    }
                                },
                                onCheckOut = { executeCheckOutWithBiometric(freshUser) },
                                onOpenMyDetailReport = { inspectEmployeeId = freshUser.id },
                                onOpenPendingApprovals = { activeScreenId = "approvals" },
                                onOpenLeaveRequests = { activeScreenId = "leaves" },
                                onOpenSalaryAdvance = { activeScreenId = "advances" },
                                onOpenMissedPunch = { activeScreenId = "missed" },
                                onSyncClick = { performManualSync() }
                            )
                        }

                        "myreport" -> {
                            val myReport = remember(dataVersion, freshUser.id, selectedYearMonth) {
                                repository.getEmployeeMonthlyReport(freshUser.id, selectedYearMonth)
                            }
                            if (myReport != null) {
                                EmployeeDetailScreen(
                                    report = myReport,
                                    viewerRole = freshUser.role,
                                    showBackButton = false,
                                    onBack = {},
                                    onChangeMonth = { delta -> selectedYearMonth = shiftYearMonth(selectedYearMonth, delta) },
                                    onExportEmployeeExcel = {
                                        exportAndShareReport(
                                            ExportFilterRequest(selectedYearMonth, ExportCategoryType.SINGLE_EMPLOYEE, employeeId = freshUser.id),
                                            ExportFormat.EXCEL_XLSX
                                        )
                                    },
                                    onExportEmployeePdf = {
                                        exportAndShareReport(
                                            ExportFilterRequest(selectedYearMonth, ExportCategoryType.SINGLE_EMPLOYEE, employeeId = freshUser.id),
                                            ExportFormat.PDF
                                        )
                                    },
                                    onAdminManualOverride = { _, _, _, _, _ -> }
                                )
                            }
                        }

                        "approvals" -> {
                            val requests = remember(dataVersion, freshUser.id) { repository.getWfhRequests(freshUser) }
                            ApprovalsScreen(
                                requests = requests,
                                isAdminView = freshUser.role == UserRole.ADMIN,
                                onApproveOrReject = { recordId, approve, remark ->
                                    repository.decideWfhRequest(recordId, freshUser, approve, remark)
                                        .onSuccess {
                                            refreshData()
                                            triggerAutoSyncIfConfigured()
                                            showMessage(if (approve) "WFH Approved! Employee marked Present (WFH)." else "WFH Request Rejected.")
                                        }
                                        .onFailure { showMessage(it.localizedMessage ?: "Action failed") }
                                },
                                onEmployeeClick = { empId -> inspectEmployeeId = empId }
                            )
                        }

                        "team" -> {
                            val displayedUsers = remember(dataVersion, freshUser.id) {
                                if (freshUser.role == UserRole.ADMIN) allUsers else repository.getDirectReports(freshUser.id)
                            }
                            val managersList = remember(dataVersion) { repository.getManagersAndAdmins() }
                            val monthlyRates = remember(dataVersion, selectedYearMonth) {
                                displayedUsers.associate { u ->
                                    u.id to (repository.getEmployeeMonthlyReport(u.id, selectedYearMonth)?.attendancePercent ?: 0f)
                                }
                            }
                            val nextCode = remember(dataVersion) { repository.nextEmployeeCode() }

                            TeamManagementScreen(
                                isAdmin = freshUser.role == UserRole.ADMIN,
                                currentUserId = freshUser.id,
                                companyName = officeConfig.companyName,
                                users = displayedUsers,
                                managersList = managersList,
                                todayRecordsByUser = todayRecordsMap,
                                monthlyRateByUser = monthlyRates,
                                nextEmployeeCode = nextCode,
                                onEmployeeClick = { empId -> inspectEmployeeId = empId },
                                onSaveUser = { savedUser ->
                                    repository.upsertUser(savedUser)
                                        .onSuccess { persisted ->
                                            refreshData()
                                            scope.launch {
                                                val pushed = syncManager.pushUserImmediately(persisted)
                                                refreshData()
                                                if (pushed) {
                                                    showMessage("Saved ${persisted.fullName} (${persisted.employeeCode}) & live on cloud! Ready to login.")
                                                } else {
                                                    showMessage("Saved ${persisted.fullName} locally. Check internet & tap Sync before employee logs in.")
                                                }
                                            }
                                        }
                                        .onFailure { showMessage("Save failed: ${it.localizedMessage}") }
                                },
                                onDeleteUser = { uid ->
                                    repository.deleteUser(uid)
                                    refreshData()
                                    scope.launch {
                                        isSyncing = true
                                        val ok = syncManager.deleteUserFromCloud(uid)
                                        isSyncing = false
                                        refreshData()
                                        showMessage(
                                            if (ok) "Employee permanently deleted from phone & cloud!"
                                            else "Deleted locally; check internet to remove from cloud."
                                        )
                                    }
                                },
                                onToggleActive = { uid, active ->
                                    repository.toggleUserActive(uid, active)
                                    refreshData()
                                    triggerAutoSyncIfConfigured()
                                    showMessage(if (active) "Account activated" else "Account deactivated")
                                },
                                onResetDeviceLock = { uid ->
                                    repository.resetUserDeviceLock(uid)
                                    refreshData()
                                    triggerAutoSyncIfConfigured()
                                    showMessage("Device lock reset! Employee can now sign in on a new phone.")
                                },
                                onShareCredentialsWhatsApp = { emp ->
                                    shareEmployeeCredentialsOnWhatsApp(emp)
                                }
                            )
                        }

                        "analytics" -> {
                            val allReports = remember(dataVersion, selectedYearMonth) {
                                allUsers.filter { it.isActive }.mapNotNull {
                                    repository.getEmployeeMonthlyReport(it.id, selectedYearMonth)
                                }
                            }
                            val deptStats = remember(dataVersion, selectedYearMonth) {
                                repository.getDepartmentStats(selectedYearMonth)
                            }
                            AnalyticsScreen(
                                yearMonth = selectedYearMonth,
                                todayDate = todayDate,
                                allUsers = allUsers,
                                reports = allReports,
                                departmentStats = deptStats,
                                onChangeMonth = { delta -> selectedYearMonth = shiftYearMonth(selectedYearMonth, delta) },
                                onOpenExportCenter = { initDept ->
                                    exportInitialDepartment = initDept
                                    showExportDialog = true
                                },
                                onExportFromToExcel = { f, t, empId, search -> exportFromToReport(f, t, empId, search, asPdf = false) },
                                onExportFromToPdf = { f, t, empId, search -> exportFromToReport(f, t, empId, search, asPdf = true) },
                                onExportSalaryAdvanceExcel = { exportSalaryAdvanceReport(asPdf = false) },
                                onExportSalaryAdvancePdf = { exportSalaryAdvanceReport(asPdf = true) },
                                onEmployeeClick = { empId -> inspectEmployeeId = empId }
                            )
                        }

                        "updates" -> {
                            LaunchedEffect(Unit) {
                                if (latestUpdateInfo == null && !isCheckingUpdate) {
                                    runCheckForUpdate()
                                }
                            }
                            AppUpdateScreen(
                                updateInfo = latestUpdateInfo,
                                isChecking = isCheckingUpdate,
                                isUpdating = isUpdatingApp,
                                updateStageText = updateStageText,
                                downloadPercent = updateDownloadPercent,
                                errorText = updateErrorText,
                                onCheckAgain = { runCheckForUpdate() },
                                onDownloadAndInstall = { info -> runBackupAndUpdate(info) }
                            )
                        }

                        "settings" -> {
                            val syncLogs = remember(dataVersion) { repository.getRecentSyncLogs() }
                            val totalAttCount = remember(dataVersion) { repository.getAllAttendance().size }
                            AdminSettingsScreen(
                                currentUser = freshUser,
                                officeConfig = officeConfig,
                                firebaseConfig = firebaseConfig,
                                trialStatus = trialStatus,
                                syncLogs = syncLogs,
                                totalUsersCount = allUsers.size,
                                totalAttendanceCount = totalAttCount,
                                pendingSyncCount = totalPendingSync,
                                isSyncing = isSyncing,
                                isFetchingGps = isFetchingGps,
                                latestGps = gpsReading,
                                onCaptureCurrentOfficeGps = { requestAndFetchGps(saveAsOffice = true) },
                                onSaveOfficeConfig = { newCfg ->
                                    repository.saveOfficeConfig(newCfg)
                                    refreshData()
                                    triggerAutoSyncIfConfigured()
                                    showMessage("Office, Fingerprint & Policy settings saved!")
                                },
                                onSaveFirebaseAndSync = { newFb, syncNow ->
                                    repository.saveFirebaseConfig(newFb)
                                    refreshData()
                                    if (syncNow) performManualSync() else showMessage("Firebase configuration saved locally.")
                                },
                                onCleanOldCloudLogs = {
                                    scope.launch {
                                        isSyncing = true
                                        val res = syncManager.cleanOldCloudLogs(60)
                                        isSyncing = false
                                        refreshData()
                                        res.onSuccess { count ->
                                            showMessage("Cleaned $count old cloud records (60+ days). Local SQLite history is untouched!")
                                        }.onFailure { err ->
                                            showMessage(err.localizedMessage ?: "Cloud cleanup failed")
                                        }
                                    }
                                },
                                onActivateLicenseKey = { key ->
                                    trialManager.activateWithKey(key)
                                        .onSuccess { msg ->
                                            refreshData()
                                            showMessage(msg)
                                        }
                                        .onFailure { err -> showMessage(err.localizedMessage ?: "Invalid license key") }
                                },
                                onClearAllDummyData = {
                                    scope.launch {
                                        isSyncing = true
                                        val res = syncManager.clearAllDummyDataEverywhere(freshUser.id)
                                        isSyncing = false
                                        inspectEmployeeId = null
                                        refreshData()
                                        syncManager.startLiveListeners { refreshData() }
                                        res.onSuccess { showMessage(it) }
                                            .onFailure { showMessage(it.localizedMessage ?: "Cleared locally") }
                                    }
                                },
                                onClearAttendanceLogsOnly = {
                                    scope.launch {
                                        isSyncing = true
                                        val res = syncManager.clearAttendanceLogsEverywhere()
                                        isSyncing = false
                                        refreshData()
                                        syncManager.startLiveListeners { refreshData() }
                                        res.onSuccess { showMessage(it) }
                                            .onFailure { showMessage(it.localizedMessage ?: "Local logs cleared") }
                                    }
                                },
                                onResetDemoData = {
                                    repository.resetDemoDatabase()
                                    refreshData()
                                    showMessage("SQLite demo dataset restored!")
                                },
                                onLogout = {
                                    repository.saveLoggedInUser(null)
                                    currentUser = null
                                    inspectEmployeeId = null
                                    loginError = null
                                }
                            )
                        }
                    }
                }
            }
        }
    }

    if (showExportDialog) {
        ExportCenterDialog(
            yearMonth = selectedYearMonth,
            users = allUsers,
            initialDepartment = exportInitialDepartment,
            onDismiss = { showExportDialog = false },
            onExport = { req, format -> exportAndShareReport(req, format) }
        )
    }
}
