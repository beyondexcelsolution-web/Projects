package com.pramod.attendpro.export

import android.content.Context
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Typeface
import android.graphics.pdf.PdfDocument
import com.pramod.attendpro.data.model.AttendanceRecord
import com.pramod.attendpro.data.model.AttendanceStatus
import com.pramod.attendpro.data.model.OfficeConfig
import com.pramod.attendpro.data.model.SalaryAdvanceRequest
import com.pramod.attendpro.data.model.User
import com.pramod.attendpro.data.model.UserRole
import java.io.File
import java.io.FileOutputStream
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.zip.ZipEntry
import java.util.zip.ZipOutputStream
import kotlin.math.roundToInt

enum class ExportCategoryType(val label: String) {
    ALL_COMPANY("All Company"),
    BY_DEPARTMENT("By Department"),
    BY_ROLE("By Role"),
    BY_STATUS("By Status"),
    SINGLE_EMPLOYEE("Single Employee")
}

enum class StatusExportFilter(val label: String) {
    OFFICE_ONLY("Office Present Only"),
    WFH_APPROVED("WFH Approved Only"),
    WFH_PENDING_REJECTED("WFH Pending & Rejected"),
    LATE_ARRIVALS("Late Arrivals Only"),
    HALF_DAY("Half Day Only"),
    ABSENT_ONLY("Absent / Rejected Only")
}

data class ExportFilterRequest(
    val yearMonth: String,
    val categoryType: ExportCategoryType,
    val department: String? = null,
    val role: UserRole? = null,
    val statusFilter: StatusExportFilter? = null,
    val employeeId: String? = null
)

data class ExportRow(
    val empCode: String,
    val empName: String,
    val department: String,
    val role: String,
    val date: String,
    val status: String,
    val workMode: String,
    val checkIn: String,
    val checkOut: String,
    val hours: String,
    val lateInfo: String,
    val distance: String,
    val wfhReason: String,
    val approvedBy: String,
    val remark: String
)

data class PreparedExportData(
    val title: String,
    val subtitle: String,
    val safeFileTag: String,
    val yearMonth: String,
    val companyName: String,
    val totalEmployeesInScope: Int,
    val officeCount: Int,
    val wfhApprovedCount: Int,
    val wfhPendingCount: Int,
    val halfDayCount: Int,
    val lateCount: Int,
    val absentCount: Int,
    val rows: List<ExportRow>
)

class ReportExporter(private val context: Context) {

    fun prepareData(
        request: ExportFilterRequest,
        officeConfig: OfficeConfig,
        allUsers: List<User>,
        monthRecords: List<AttendanceRecord>
    ): PreparedExportData {
        val usersMap = allUsers.associateBy { it.id }

        val scopedUsers = when (request.categoryType) {
            ExportCategoryType.ALL_COMPANY -> allUsers
            ExportCategoryType.BY_DEPARTMENT -> allUsers.filter { it.department.equals(request.department, ignoreCase = true) }
            ExportCategoryType.BY_ROLE -> allUsers.filter { it.role == request.role }
            ExportCategoryType.SINGLE_EMPLOYEE -> allUsers.filter { it.id == request.employeeId }
            ExportCategoryType.BY_STATUS -> allUsers
        }
        val scopedUserIds = scopedUsers.map { it.id }.toSet()

        val filteredRecords = monthRecords.filter { rec ->
            if (rec.userId !in scopedUserIds) return@filter false
            if (request.categoryType == ExportCategoryType.BY_STATUS) {
                when (request.statusFilter) {
                    StatusExportFilter.OFFICE_ONLY -> rec.status == AttendanceStatus.PRESENT_OFFICE
                    StatusExportFilter.WFH_APPROVED -> rec.status == AttendanceStatus.PRESENT_WFH
                    StatusExportFilter.WFH_PENDING_REJECTED -> rec.status == AttendanceStatus.WFH_PENDING || rec.status == AttendanceStatus.WFH_REJECTED
                    StatusExportFilter.LATE_ARRIVALS -> rec.isLate
                    StatusExportFilter.HALF_DAY -> rec.status == AttendanceStatus.HALF_DAY
                    StatusExportFilter.ABSENT_ONLY -> rec.status == AttendanceStatus.ABSENT || rec.status == AttendanceStatus.WFH_REJECTED
                    null -> true
                }
            } else {
                true
            }
        }.sortedWith(compareByDescending<AttendanceRecord> { it.date }.thenBy { usersMap[it.userId]?.fullName ?: "" })

        val (title, subtitle, tag) = when (request.categoryType) {
            ExportCategoryType.ALL_COMPANY -> Triple(
                "Complete Company Attendance Report",
                "All Departments & Roles • ${request.yearMonth}",
                "All_Company"
            )
            ExportCategoryType.BY_DEPARTMENT -> {
                val dept = request.department ?: "All"
                Triple("Department Attendance Report: $dept", "Department Category • ${request.yearMonth}", "Dept_${sanitize(dept)}")
            }
            ExportCategoryType.BY_ROLE -> {
                val r = request.role?.label ?: "Staff"
                Triple("Role Attendance Report: $r", "Role Category • ${request.yearMonth}", "Role_${sanitize(r)}")
            }
            ExportCategoryType.BY_STATUS -> {
                val st = request.statusFilter?.label ?: "Filtered"
                Triple("Status Report: $st", "Attendance Status Category • ${request.yearMonth}", "Status_${sanitize(st)}")
            }
            ExportCategoryType.SINGLE_EMPLOYEE -> {
                val emp = scopedUsers.firstOrNull()
                Triple(
                    "Employee Attendance Sheet: ${emp?.fullName ?: "Employee"}",
                    "${emp?.employeeCode ?: ""} • ${emp?.department ?: ""} • ${request.yearMonth}",
                    "Emp_${sanitize(emp?.employeeCode ?: emp?.fullName ?: "Staff")}"
                )
            }
        }

        val rows = filteredRecords.map { rec ->
            val u = usersMap[rec.userId]
            ExportRow(
                empCode = u?.employeeCode ?: "-",
                empName = u?.fullName ?: rec.userId,
                department = u?.department ?: "-",
                role = u?.role?.label ?: "-",
                date = rec.date,
                status = rec.status.label,
                workMode = rec.workMode,
                checkIn = rec.checkInTime ?: "--",
                checkOut = rec.checkOutTime ?: "--",
                hours = rec.formattedHours,
                lateInfo = if (rec.isLate) "Yes (+${rec.lateMinutes}m)" else "On Time",
                distance = rec.distanceMeters?.let {
                    if (it < 1000) "${it.roundToInt()} m" else String.format(Locale.US, "%.2f km", it / 1000.0)
                } ?: "--",
                wfhReason = rec.wfhReason ?: "",
                approvedBy = rec.approvedByName ?: "",
                remark = rec.approvalRemark ?: ""
            )
        }

        return PreparedExportData(
            title = title,
            subtitle = subtitle,
            safeFileTag = tag,
            yearMonth = request.yearMonth,
            companyName = officeConfig.companyName,
            totalEmployeesInScope = scopedUsers.size,
            officeCount = filteredRecords.count { it.status == AttendanceStatus.PRESENT_OFFICE },
            wfhApprovedCount = filteredRecords.count { it.status == AttendanceStatus.PRESENT_WFH },
            wfhPendingCount = filteredRecords.count { it.status == AttendanceStatus.WFH_PENDING },
            halfDayCount = filteredRecords.count { it.status == AttendanceStatus.HALF_DAY },
            lateCount = filteredRecords.count { it.isLate },
            absentCount = filteredRecords.count { it.status == AttendanceStatus.ABSENT || it.status == AttendanceStatus.WFH_REJECTED },
            rows = rows
        )
    }

    /**
     * Generates a genuine OOXML Microsoft Excel (.xlsx) workbook with Summary + Detailed Attendance sheets.
     * Opens cleanly in Microsoft Excel, Google Sheets, WPS Office, and LibreOffice without warnings.
     */
    fun exportExcelXlsx(data: PreparedExportData): File {
        val exportDir = File(context.cacheDir, "exports").apply { mkdirs() }
        val file = File(exportDir, "AttendPro_${data.safeFileTag}_${data.yearMonth}.xlsx")
        val generatedAt = SimpleDateFormat("dd MMM yyyy, hh:mm a", Locale.US).format(Date())

        val headers = listOf(
            "Emp Code", "Employee Name", "Department", "Role", "Date",
            "Status", "Work Mode", "Check-In", "Check-Out", "Hours",
            "Punctuality", "Office Distance", "WFH Reason", "Approved By", "Remark"
        )

        // Build Sheet XML with Title, Summary block, Styled Header Row, and Data Rows
        val sheetXml = StringBuilder()
        sheetXml.append("""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>""")
        sheetXml.append("""<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">""")
        sheetXml.append(
            """<cols>
                <col min="1" max="1" width="12" customWidth="1"/>
                <col min="2" max="2" width="22" customWidth="1"/>
                <col min="3" max="3" width="16" customWidth="1"/>
                <col min="4" max="4" width="12" customWidth="1"/>
                <col min="5" max="5" width="13" customWidth="1"/>
                <col min="6" max="6" width="18" customWidth="1"/>
                <col min="7" max="7" width="14" customWidth="1"/>
                <col min="8" max="8" width="11" customWidth="1"/>
                <col min="9" max="9" width="11" customWidth="1"/>
                <col min="10" max="10" width="11" customWidth="1"/>
                <col min="11" max="11" width="15" customWidth="1"/>
                <col min="12" max="12" width="14" customWidth="1"/>
                <col min="13" max="13" width="32" customWidth="1"/>
                <col min="14" max="14" width="18" customWidth="1"/>
                <col min="15" max="15" width="26" customWidth="1"/>
            </cols>"""
        )
        sheetXml.append("<sheetData>")

        // Row 1: Company Title (style 1)
        sheetXml.append(xmlRow(1, listOf("${data.companyName} — ${data.title}"), styleId = 1))
        // Row 2: Subtitle & timestamp
        sheetXml.append(xmlRow(2, listOf("${data.subtitle}  |  Generated: $generatedAt"), styleId = 3))
        // Row 3: Summary metrics
        sheetXml.append(
            xmlRow(
                3,
                listOf(
                    "Employees: ${data.totalEmployeesInScope}",
                    "Records: ${data.rows.size}",
                    "Office: ${data.officeCount}",
                    "WFH Approved: ${data.wfhApprovedCount}",
                    "WFH Pending: ${data.wfhPendingCount}",
                    "Half Day: ${data.halfDayCount}",
                    "Late: ${data.lateCount}",
                    "Absent/Rej: ${data.absentCount}"
                ),
                styleId = 4
            )
        )
        // Row 5: Column Headers (style 2: Corporate Blue fill + White bold)
        sheetXml.append(xmlRow(5, headers, styleId = 2))

        if (data.rows.isEmpty()) {
            sheetXml.append(xmlRow(6, listOf("No attendance records found for this category in ${data.yearMonth}."), styleId = 3))
        } else {
            data.rows.forEachIndexed { idx, r ->
                val rowIndex = 6 + idx
                val values = listOf(
                    r.empCode, r.empName, r.department, r.role, r.date,
                    r.status, r.workMode, r.checkIn, r.checkOut, r.hours,
                    r.lateInfo, r.distance, r.wfhReason, r.approvedBy, r.remark
                )
                sheetXml.append(xmlRow(rowIndex, values, styleId = if (idx % 2 == 1) 5 else 0))
            }
        }

        sheetXml.append("</sheetData></worksheet>")

        val contentTypesXml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
  <Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
  <Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>
</Types>"""

        val rootRelsXml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
</Relationships>"""

        val workbookXml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
  <sheets>
    <sheet name="Attendance Report" sheetId="1" r:id="rId1"/>
  </sheets>
</workbook>"""

        val workbookRelsXml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>
</Relationships>"""

        // Clean Corporate Light Stylesheet (0=Normal, 1=Title, 2=Header, 3=Subtitle, 4=Summary, 5=AltRow)
        val stylesXml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
  <fonts count="4">
    <font><sz val="10"/><color rgb="FF0F172A"/><name val="Calibri"/></font>
    <font><b/><sz val="13"/><color rgb="FF1E3A8A"/><name val="Calibri"/></font>
    <font><b/><sz val="10"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font>
    <font><b/><sz val="10"/><color rgb="FF1D4ED8"/><name val="Calibri"/></font>
  </fonts>
  <fills count="5">
    <fill><patternFill patternType="none"/></fill>
    <fill><patternFill patternType="gray125"/></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FF1D4ED8"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFEFF6FF"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFF8FAFC"/></patternFill></fill>
  </fills>
  <borders count="2">
    <border><left/><right/><top/><bottom/><diagonal/></border>
    <border>
      <left style="thin"><color rgb="FFE2E8F0"/></left>
      <right style="thin"><color rgb="FFE2E8F0"/></right>
      <top style="thin"><color rgb="FFE2E8F0"/></top>
      <bottom style="thin"><color rgb="FFE2E8F0"/></bottom>
      <diagonal/>
    </border>
  </borders>
  <cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
  <cellXfs count="6">
    <xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0"/>
    <xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0"/>
    <xf numFmtId="0" fontId="2" fillId="2" borderId="1" xfId="0"/>
    <xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>
    <xf numFmtId="0" fontId="3" fillId="3" borderId="1" xfId="0"/>
    <xf numFmtId="0" fontId="0" fillId="4" borderId="1" xfId="0"/>
  </cellXfs>
</styleSheet>"""

        ZipOutputStream(FileOutputStream(file)).use { zos ->
            fun addEntry(name: String, content: String) {
                zos.putNextEntry(ZipEntry(name))
                zos.write(content.toByteArray(Charsets.UTF_8))
                zos.closeEntry()
            }
            addEntry("[Content_Types].xml", contentTypesXml)
            addEntry("_rels/.rels", rootRelsXml)
            addEntry("xl/workbook.xml", workbookXml)
            addEntry("xl/_rels/workbook.xml.rels", workbookRelsXml)
            addEntry("xl/styles.xml", stylesXml)
            addEntry("xl/worksheets/sheet1.xml", sheetXml.toString())
        }
        return file
    }

    /**
     * Generates a professional, multi-page landscape A4 Corporate PDF Report using native Android PdfDocument.
     */
    fun exportPdf(data: PreparedExportData): File {
        val exportDir = File(context.cacheDir, "exports").apply { mkdirs() }
        val file = File(exportDir, "AttendPro_${data.safeFileTag}_${data.yearMonth}.pdf")
        val generatedAt = SimpleDateFormat("dd MMM yyyy, hh:mm a", Locale.US).format(Date())

        val pageWidth = 842 // A4 Landscape points
        val pageHeight = 595
        val margin = 28f
        val contentWidth = pageWidth - margin * 2

        val pdf = PdfDocument()

        val headerBgPaint = Paint().apply { color = Color.parseColor("#1D4ED8") }
        val summaryBgPaint = Paint().apply { color = Color.parseColor("#EFF6FF") }
        val summaryBorderPaint = Paint().apply {
            color = Color.parseColor("#BFDBFE")
            style = Paint.Style.STROKE
            strokeWidth = 1f
        }
        val tableHeaderBgPaint = Paint().apply { color = Color.parseColor("#1E3A8A") }
        val altRowBgPaint = Paint().apply { color = Color.parseColor("#F8FAFC") }
        val rowBorderPaint = Paint().apply {
            color = Color.parseColor("#E2E8F0")
            style = Paint.Style.STROKE
            strokeWidth = 0.7f
        }

        val titlePaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
            color = Color.WHITE
            textSize = 15f
            typeface = Typeface.create(Typeface.DEFAULT, Typeface.BOLD)
        }
        val subTitlePaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
            color = Color.parseColor("#DBEAFE")
            textSize = 9.5f
        }
        val summaryLabelPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
            color = Color.parseColor("#1E3A8A")
            textSize = 9.5f
            typeface = Typeface.create(Typeface.DEFAULT, Typeface.BOLD)
        }
        val thPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
            color = Color.WHITE
            textSize = 8.5f
            typeface = Typeface.create(Typeface.DEFAULT, Typeface.BOLD)
        }
        val cellPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
            color = Color.parseColor("#0F172A")
            textSize = 8f
        }
        val footerPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
            color = Color.parseColor("#64748B")
            textSize = 8f
        }

        // Column widths summing cleanly inside 786pt
        val colSpec = listOf(
            "Code" to 52f,
            "Employee" to 104f,
            "Department" to 74f,
            "Date" to 62f,
            "Status" to 86f,
            "In" to 38f,
            "Out" to 38f,
            "Hrs" to 44f,
            "Late" to 56f,
            "Dist" to 46f,
            "WFH Reason / Remark" to 186f
        )

        val rowsPerFirstPage = 19
        val rowsPerNextPage = 24
        val pagesData = mutableListOf<List<ExportRow>>()
        if (data.rows.isEmpty()) {
            pagesData.add(emptyList())
        } else {
            var idx = 0
            while (idx < data.rows.size) {
                val cap = if (pagesData.isEmpty()) rowsPerFirstPage else rowsPerNextPage
                val end = (idx + cap).coerceAtMost(data.rows.size)
                pagesData.add(data.rows.subList(idx, end))
                idx = end
            }
        }

        val totalPages = pagesData.size
        pagesData.forEachIndexed { pageIdx, chunk ->
            val pageInfo = PdfDocument.PageInfo.Builder(pageWidth, pageHeight, pageIdx + 1).create()
            val page = pdf.startPage(pageInfo)
            val canvas = page.canvas

            // Clean white page background
            canvas.drawColor(Color.WHITE)
            var y = margin

            // Top Corporate Header Banner
            val bannerHeight = if (pageIdx == 0) 54f else 36f
            canvas.drawRoundRect(margin, y, margin + contentWidth, y + bannerHeight, 8f, 8f, headerBgPaint)
            canvas.drawText("${data.companyName}  •  ${data.title}", margin + 14f, y + 22f, titlePaint)
            if (pageIdx == 0) {
                canvas.drawText("${data.subtitle}   |   Generated: $generatedAt", margin + 14f, y + 40f, subTitlePaint)
            }
            y += bannerHeight + 10f

            // Summary KPI Strip on Page 1
            if (pageIdx == 0) {
                val stripH = 34f
                canvas.drawRoundRect(margin, y, margin + contentWidth, y + stripH, 6f, 6f, summaryBgPaint)
                canvas.drawRoundRect(margin, y, margin + contentWidth, y + stripH, 6f, 6f, summaryBorderPaint)
                val summaryLine =
                    "Employees: ${data.totalEmployeesInScope}    |    Total Logs: ${data.rows.size}    |    Office: ${data.officeCount}    |    WFH Approved: ${data.wfhApprovedCount}    |    WFH Pending: ${data.wfhPendingCount}    |    Half Day: ${data.halfDayCount}    |    Late: ${data.lateCount}    |    Absent: ${data.absentCount}"
                canvas.drawText(summaryLine, margin + 12f, y + 21f, summaryLabelPaint)
                y += stripH + 12f
            }

            // Table Header Row
            val headerH = 22f
            canvas.drawRect(margin, y, margin + contentWidth, y + headerH, tableHeaderBgPaint)
            var x = margin + 4f
            colSpec.forEach { (label, w) ->
                canvas.drawText(label, x, y + 14.5f, thPaint)
                x += w
            }
            y += headerH

            // Data Rows
            if (chunk.isEmpty()) {
                canvas.drawText(
                    "No attendance records match this category for ${data.yearMonth}.",
                    margin + 12f,
                    y + 24f,
                    cellPaint
                )
            } else {
                val rowH = 20f
                chunk.forEachIndexed { rIdx, r ->
                    if (rIdx % 2 == 1) {
                        canvas.drawRect(margin, y, margin + contentWidth, y + rowH, altRowBgPaint)
                    }
                    canvas.drawRect(margin, y, margin + contentWidth, y + rowH, rowBorderPaint)

                    val notes = listOfNotNull(
                        r.wfhReason.takeIf { it.isNotBlank() },
                        r.approvedBy.takeIf { it.isNotBlank() }?.let { "By $it" },
                        r.remark.takeIf { it.isNotBlank() }
                    ).joinToString(" • ").ifBlank { "-" }

                    val vals = listOf(
                        r.empCode, r.empName, r.department, r.date, r.status,
                        r.checkIn, r.checkOut, r.hours, r.lateInfo, r.distance, notes
                    )

                    var rx = margin + 4f
                    vals.forEachIndexed { cIdx, text ->
                        val w = colSpec[cIdx].second
                        val paintToUse = if (cIdx == 4) {
                            Paint(cellPaint).apply {
                                typeface = Typeface.create(Typeface.DEFAULT, Typeface.BOLD)
                                color = when {
                                    text.contains("Office", true) -> Color.parseColor("#059669")
                                    text.contains("Present (WFH)", true) -> Color.parseColor("#2563EB")
                                    text.contains("Pending", true) -> Color.parseColor("#D97706")
                                    text.contains("Half", true) -> Color.parseColor("#0891B2")
                                    else -> Color.parseColor("#DC2626")
                                }
                            }
                        } else {
                            cellPaint
                        }
                        canvas.drawText(ellipsize(text, w - 6f, paintToUse), rx, y + 13.5f, paintToUse)
                        rx += w
                    }
                    y += rowH
                }
            }

            // Footer
            canvas.drawText(
                "AttendPro Attendance Report • ${data.companyName}",
                margin,
                pageHeight - 14f,
                footerPaint
            )
            canvas.drawText(
                "Page ${pageIdx + 1} of $totalPages",
                margin + contentWidth - 65f,
                pageHeight - 14f,
                footerPaint
            )

            pdf.finishPage(page)
        }

        FileOutputStream(file).use { out -> pdf.writeTo(out) }
        pdf.close()
        return file
    }

    fun exportCsv(data: PreparedExportData): File {
        val exportDir = File(context.cacheDir, "exports").apply { mkdirs() }
        val file = File(exportDir, "AttendPro_${data.safeFileTag}_${data.yearMonth}.csv")
        fun esc(v: String) = "\"${v.replace("\"", "\"\"")}\""
        val sb = StringBuilder()
        sb.appendLine("Emp Code,Employee Name,Department,Role,Date,Status,Work Mode,Check-In,Check-Out,Hours,Punctuality,Distance,WFH Reason,Approved By,Remark")
        data.rows.forEach { r ->
            sb.appendLine(
                listOf(
                    r.empCode, r.empName, r.department, r.role, r.date,
                    r.status, r.workMode, r.checkIn, r.checkOut, r.hours,
                    r.lateInfo, r.distance, r.wfhReason, r.approvedBy, r.remark
                ).joinToString(",") { esc(it) }
            )
        }
        file.writeText(sb.toString())
        return file
    }

    /**
     * Prepares FROM-TO Date Range + Employee-Wise filtered attendance data (Excel & PDF).
     */
    fun prepareDateRangeData(
        fromDate: String,
        toDate: String,
        employeeId: String?,
        searchQuery: String,
        officeConfig: OfficeConfig,
        allUsers: List<User>,
        rangeRecords: List<AttendanceRecord>
    ): PreparedExportData {
        val usersMap = allUsers.associateBy { it.id }
        val q = searchQuery.trim().lowercase(Locale.US)
        val scopedUsers = allUsers.filter { u ->
            val matchEmp = employeeId.isNullOrBlank() || u.id == employeeId
            val matchSearch = q.isEmpty() || u.fullName.lowercase(Locale.US).contains(q) || u.employeeCode.lowercase(Locale.US).contains(q)
            matchEmp && matchSearch
        }
        val scopedIds = scopedUsers.map { it.id }.toSet()
        val filtered = rangeRecords.filter { it.userId in scopedIds }
            .sortedWith(compareByDescending<AttendanceRecord> { it.date }.thenBy { usersMap[it.userId]?.fullName ?: "" })

        val rows = filtered.map { rec ->
            val u = usersMap[rec.userId]
            ExportRow(
                empCode = u?.employeeCode ?: "-",
                empName = u?.fullName ?: rec.userId,
                department = u?.department ?: "-",
                role = u?.role?.label ?: "-",
                date = rec.date,
                status = rec.status.label,
                workMode = rec.workMode,
                checkIn = rec.checkInTime ?: "--",
                checkOut = rec.checkOutTime ?: "--",
                hours = rec.formattedHours,
                lateInfo = if (rec.isLate) "Yes (+${rec.lateMinutes}m)" else "On Time",
                distance = rec.distanceMeters?.let {
                    if (it < 1000) "${it.roundToInt()} m" else String.format(Locale.US, "%.2f km", it / 1000.0)
                } ?: "--",
                wfhReason = rec.wfhReason ?: "",
                approvedBy = rec.approvedByName ?: "",
                remark = rec.approvalRemark ?: ""
            )
        }

        val empLabel = if (!employeeId.isNullOrBlank()) scopedUsers.firstOrNull()?.fullName ?: "Employee" else if (q.isNotBlank()) "Search_$q" else "All_Employees"
        return PreparedExportData(
            title = "Attendance Report ($fromDate to $toDate)",
            subtitle = "Range Filter • $empLabel",
            safeFileTag = "FromTo_${sanitize(empLabel)}_${fromDate}_to_${toDate}",
            yearMonth = "${fromDate}_to_${toDate}",
            companyName = officeConfig.companyName,
            totalEmployeesInScope = scopedUsers.size,
            officeCount = filtered.count { it.status == AttendanceStatus.PRESENT_OFFICE },
            wfhApprovedCount = filtered.count { it.status == AttendanceStatus.PRESENT_WFH },
            wfhPendingCount = filtered.count { it.status == AttendanceStatus.WFH_PENDING },
            halfDayCount = filtered.count { it.status == AttendanceStatus.HALF_DAY },
            lateCount = filtered.count { it.isLate },
            absentCount = filtered.count { it.status == AttendanceStatus.ABSENT || it.status == AttendanceStatus.WFH_REJECTED },
            rows = rows
        )
    }

    /**
     * Exports Salary Advance Register as genuine Excel (.xlsx).
     */
    fun exportSalaryAdvanceExcelXlsx(
        companyName: String,
        yearMonth: String,
        advances: List<Pair<SalaryAdvanceRequest, User>>
    ): File {
        val exportDir = File(context.cacheDir, "exports").apply { mkdirs() }
        val file = File(exportDir, "AttendPro_SalaryAdvance_$yearMonth.xlsx")
        val generatedAt = SimpleDateFormat("dd MMM yyyy, hh:mm a", Locale.US).format(Date())
        val totalAmt = advances.sumOf { it.first.amount }

        val headers = listOf("Emp Code", "Employee Name", "Department", "Request Date", "Amount (INR)", "Status", "Reason", "Reviewed By", "Remark")
        val sheetXml = StringBuilder()
        sheetXml.append("""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>""")
        sheetXml.append("""<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>""")
        sheetXml.append(xmlRow(1, listOf("$companyName — Salary Advance Report ($yearMonth)"), 1))
        sheetXml.append(xmlRow(2, listOf("Generated: $generatedAt | Total Requests: ${advances.size} | Total Amount: INR ${totalAmt.roundToInt()}"), 3))
        sheetXml.append(xmlRow(4, headers, 2))
        if (advances.isEmpty()) {
            sheetXml.append(xmlRow(5, listOf("No salary advance entries recorded."), 3))
        } else {
            advances.forEachIndexed { idx, (adv, emp) ->
                sheetXml.append(
                    xmlRow(
                        5 + idx,
                        listOf(
                            emp.employeeCode,
                            emp.fullName,
                            emp.department,
                            adv.requestDate,
                            adv.amount.roundToInt().toString(),
                            adv.status.label,
                            adv.reason,
                            adv.reviewedByName ?: "",
                            adv.reviewRemark ?: ""
                        ),
                        if (idx % 2 == 1) 5 else 0
                    )
                )
            }
        }
        sheetXml.append("</sheetData></worksheet>")

        val contentTypesXml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/></Types>"""
        val rootRelsXml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>"""
        val workbookXml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Salary Advance" sheetId="1" r:id="rId1"/></sheets></workbook>"""
        val workbookRelsXml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>"""
        val stylesXml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?><styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><fonts count="4"><font><sz val="10"/><color rgb="FF0F172A"/><name val="Calibri"/></font><font><b/><sz val="13"/><color rgb="FF1E3A8A"/><name val="Calibri"/></font><font><b/><sz val="10"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font><font><b/><sz val="10"/><color rgb="FF1D4ED8"/><name val="Calibri"/></font></fonts><fills count="5"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FF0D9488"/></patternFill></fill><fill><patternFill patternType="solid"><fgColor rgb="FFF0FDFA"/></patternFill></fill><fill><patternFill patternType="solid"><fgColor rgb="FFF8FAFC"/></patternFill></fill></fills><borders count="2"><border><left/><right/><top/><bottom/><diagonal/></border><border><left style="thin"><color rgb="FFE2E8F0"/></left><right style="thin"><color rgb="FFE2E8F0"/></right><top style="thin"><color rgb="FFE2E8F0"/></top><bottom style="thin"><color rgb="FFE2E8F0"/></bottom><diagonal/></border></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="6"><xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0"/><xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0"/><xf numFmtId="0" fontId="2" fillId="2" borderId="1" xfId="0"/><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/><xf numFmtId="0" fontId="3" fillId="3" borderId="1" xfId="0"/><xf numFmtId="0" fontId="0" fillId="4" borderId="1" xfId="0"/></cellXfs></styleSheet>"""

        ZipOutputStream(FileOutputStream(file)).use { zos ->
            fun addEntry(name: String, content: String) {
                zos.putNextEntry(ZipEntry(name))
                zos.write(content.toByteArray(Charsets.UTF_8))
                zos.closeEntry()
            }
            addEntry("[Content_Types].xml", contentTypesXml)
            addEntry("_rels/.rels", rootRelsXml)
            addEntry("xl/workbook.xml", workbookXml)
            addEntry("xl/_rels/workbook.xml.rels", workbookRelsXml)
            addEntry("xl/styles.xml", stylesXml)
            addEntry("xl/worksheets/sheet1.xml", sheetXml.toString())
        }
        return file
    }

    /**
     * Exports Salary Advance Register as Corporate PDF (.pdf).
     */
    fun exportSalaryAdvancePdf(
        companyName: String,
        yearMonth: String,
        advances: List<Pair<SalaryAdvanceRequest, User>>
    ): File {
        val rows = advances.map { (adv, emp) ->
            ExportRow(
                empCode = emp.employeeCode,
                empName = emp.fullName,
                department = emp.department,
                role = emp.role.label,
                date = adv.requestDate,
                status = adv.status.label,
                workMode = "ADVANCE",
                checkIn = "INR",
                checkOut = "${adv.amount.roundToInt()}",
                hours = "₹${adv.amount.roundToInt()}",
                lateInfo = adv.status.label,
                distance = "--",
                wfhReason = adv.reason,
                approvedBy = adv.reviewedByName ?: "",
                remark = adv.reviewRemark ?: ""
            )
        }
        val prepared = PreparedExportData(
            title = "Salary Advance Register ($yearMonth)",
            subtitle = "Total Requests: ${advances.size} • Total Amount: INR ${advances.sumOf { it.first.amount }.roundToInt()}",
            safeFileTag = "SalaryAdvance",
            yearMonth = yearMonth,
            companyName = companyName,
            totalEmployeesInScope = advances.map { it.second.id }.distinct().size,
            officeCount = advances.count { it.first.status == com.pramod.attendpro.data.model.RequestStatus.APPROVED },
            wfhApprovedCount = advances.count { it.first.status == com.pramod.attendpro.data.model.RequestStatus.PAID },
            wfhPendingCount = advances.count { it.first.status == com.pramod.attendpro.data.model.RequestStatus.PENDING },
            halfDayCount = 0,
            lateCount = 0,
            absentCount = advances.count { it.first.status == com.pramod.attendpro.data.model.RequestStatus.REJECTED },
            rows = rows
        )
        return exportPdf(prepared)
    }

    private fun ellipsize(text: String, maxWidthPx: Float, paint: Paint): String {
        if (paint.measureText(text) <= maxWidthPx) return text
        var end = text.length
        while (end > 1 && paint.measureText(text.substring(0, end) + "…") > maxWidthPx) {
            end--
        }
        return text.substring(0, end) + "…"
    }

    private fun xmlRow(rowNum: Int, values: List<String>, styleId: Int): String {
        val sb = StringBuilder()
        sb.append("<row r=\"$rowNum\">")
        values.forEachIndexed { idx, value ->
            val colRef = excelColName(idx) + rowNum
            val escaped = xmlEscape(value)
            sb.append("<c r=\"$colRef\" t=\"inlineStr\" s=\"$styleId\"><is><t>$escaped</t></is></c>")
        }
        sb.append("</row>")
        return sb.toString()
    }

    private fun excelColName(index: Int): String {
        var n = index
        val sb = StringBuilder()
        while (n >= 0) {
            sb.insert(0, ('A'.code + (n % 26)).toChar())
            n = n / 26 - 1
        }
        return sb.toString()
    }

    private fun xmlEscape(text: String): String = text
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace("\"", "&quot;")
        .replace("'", "&apos;")

    private fun sanitize(value: String): String =
        value.replace(Regex("[^A-Za-z0-9]+"), "_").trim('_').ifBlank { "Report" }
}
