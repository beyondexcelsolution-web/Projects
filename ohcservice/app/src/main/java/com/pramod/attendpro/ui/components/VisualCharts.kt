package com.pramod.attendpro.ui.components

import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.tween
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.ChevronLeft
import androidx.compose.material.icons.rounded.ChevronRight
import androidx.compose.material.icons.rounded.CloudDone
import androidx.compose.material.icons.rounded.CloudSync
import androidx.compose.material.icons.rounded.LocationOn
import androidx.compose.material.icons.rounded.MyLocation
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.pramod.attendpro.data.model.AttendanceRecord
import com.pramod.attendpro.data.model.AttendanceStatus
import com.pramod.attendpro.data.model.DailyTrendPoint
import com.pramod.attendpro.data.model.DepartmentStats
import com.pramod.attendpro.ui.theme.BrandColors
import java.text.SimpleDateFormat
import java.util.Calendar
import java.util.Locale

data class DonutSlice(
    val label: String,
    val value: Int,
    val color: Color
)

@Composable
fun CleanCard(
    modifier: Modifier = Modifier,
    onClick: (() -> Unit)? = null,
    borderColor: Color = BrandColors.Border,
    containerColor: Color = BrandColors.Surface,
    content: @Composable () -> Unit
) {
    val cardModifier = if (onClick != null) {
        modifier.clip(RoundedCornerShape(16.dp)).clickable(onClick = onClick)
    } else {
        modifier
    }
    Card(
        modifier = cardModifier,
        shape = RoundedCornerShape(16.dp),
        colors = CardDefaults.cardColors(containerColor = containerColor),
        border = BorderStroke(1.dp, borderColor),
        elevation = CardDefaults.cardElevation(defaultElevation = 1.dp)
    ) {
        content()
    }
}

@Composable
fun AvatarBadge(
    initials: String,
    seed: String,
    size: Dp = 44.dp
) {
    val bg = BrandColors.avatarColorFor(seed)
    Box(
        modifier = Modifier
            .size(size)
            .clip(CircleShape)
            .background(bg.copy(alpha = 0.14f))
            .border(1.5.dp, bg.copy(alpha = 0.35f), CircleShape),
        contentAlignment = Alignment.Center
    ) {
        Text(
            text = initials,
            color = bg,
            fontWeight = FontWeight.Bold,
            fontSize = (size.value * 0.36f).sp
        )
    }
}

fun statusColors(status: AttendanceStatus): Triple<Color, Color, Color> = when (status) {
    AttendanceStatus.PRESENT_OFFICE -> Triple(BrandColors.OfficeGreen, BrandColors.OfficeGreenBg, BrandColors.OfficeGreenBorder)
    AttendanceStatus.PRESENT_WFH -> Triple(BrandColors.WfhBlue, BrandColors.WfhBlueBg, BrandColors.WfhBlueBorder)
    AttendanceStatus.WFH_PENDING -> Triple(BrandColors.PendingAmber, BrandColors.PendingAmberBg, BrandColors.PendingAmberBorder)
    AttendanceStatus.HALF_DAY -> Triple(BrandColors.HalfDayTeal, BrandColors.HalfDayTealBg, BrandColors.PrimaryBorder)
    AttendanceStatus.ON_LEAVE -> Triple(Color(0xFF7C3AED), Color(0xFFF5F3FF), Color(0xFFDDD6FE))
    AttendanceStatus.WFH_REJECTED, AttendanceStatus.ABSENT -> Triple(BrandColors.DangerRed, BrandColors.DangerRedBg, BrandColors.DangerRedBorder)
}

@Composable
fun StatusPill(
    status: AttendanceStatus,
    modifier: Modifier = Modifier,
    compact: Boolean = false
) {
    val (fg, bg, border) = statusColors(status)
    Surface(
        modifier = modifier,
        shape = RoundedCornerShape(50),
        color = bg,
        border = BorderStroke(1.dp, border)
    ) {
        Row(
            modifier = Modifier.padding(horizontal = if (compact) 8.dp else 10.dp, vertical = if (compact) 3.dp else 5.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(5.dp)
        ) {
            Box(
                modifier = Modifier
                    .size(7.dp)
                    .clip(CircleShape)
                    .background(fg)
            )
            Text(
                text = if (compact) status.shortLabel else status.label,
                color = fg,
                fontWeight = FontWeight.SemiBold,
                fontSize = if (compact) 11.sp else 12.sp,
                maxLines = 1
            )
        }
    }
}

@Composable
fun SmallTag(
    text: String,
    fg: Color,
    bg: Color,
    modifier: Modifier = Modifier
) {
    Surface(
        modifier = modifier,
        shape = RoundedCornerShape(6.dp),
        color = bg
    ) {
        Text(
            text = text,
            color = fg,
            fontWeight = FontWeight.SemiBold,
            fontSize = 11.sp,
            modifier = Modifier.padding(horizontal = 7.dp, vertical = 2.dp),
            maxLines = 1
        )
    }
}

@Composable
fun KpiMetricCard(
    title: String,
    value: String,
    subtitle: String,
    icon: ImageVector,
    accentColor: Color,
    accentBg: Color,
    modifier: Modifier = Modifier,
    onClick: () -> Unit
) {
    CleanCard(
        modifier = modifier,
        onClick = onClick
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(vertical = 14.dp, horizontal = 12.dp),
            horizontalAlignment = Alignment.CenterHorizontally
        ) {
            Text(
                text = value,
                fontSize = 28.sp,
                fontWeight = FontWeight.Bold,
                color = accentColor
            )
            Spacer(modifier = Modifier.height(6.dp))
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.Center
            ) {
                Icon(
                    imageVector = icon,
                    contentDescription = title,
                    tint = accentColor,
                    modifier = Modifier.size(16.dp)
                )
                Spacer(modifier = Modifier.width(5.dp))
                Text(
                    text = title,
                    fontSize = 12.sp,
                    fontWeight = FontWeight.SemiBold,
                    color = BrandColors.TextSecondary,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis
                )
            }
            if (subtitle.isNotBlank()) {
                Spacer(modifier = Modifier.height(3.dp))
                Text(
                    text = subtitle,
                    fontSize = 10.sp,
                    color = BrandColors.TextMuted,
                    fontWeight = FontWeight.Medium,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis
                )
            }
        }
    }
}

@Composable
fun SyncStatusChip(
    pendingCount: Int,
    isFirebaseConnected: Boolean,
    isSyncing: Boolean,
    onClick: () -> Unit
) {
    val (bg, fg, label) = when {
        isSyncing -> Triple(BrandColors.WfhBlueBg, BrandColors.WfhBlue, "Syncing...")
        isFirebaseConnected && pendingCount == 0 -> Triple(BrandColors.OfficeGreenBg, BrandColors.OfficeGreen, "Synced")
        isFirebaseConnected && pendingCount > 0 -> Triple(BrandColors.PendingAmberBg, BrandColors.PendingAmber, "$pendingCount Pending")
        else -> Triple(BrandColors.SurfaceVariant, BrandColors.TextSecondary, "SQLite Local")
    }
    Surface(
        modifier = Modifier
            .clip(RoundedCornerShape(50))
            .clickable(onClick = onClick),
        shape = RoundedCornerShape(50),
        color = bg,
        border = BorderStroke(1.dp, fg.copy(alpha = 0.25f))
    ) {
        Row(
            modifier = Modifier.padding(horizontal = 10.dp, vertical = 6.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(5.dp)
        ) {
            Icon(
                imageVector = if (isFirebaseConnected && pendingCount == 0) Icons.Rounded.CloudDone else Icons.Rounded.CloudSync,
                contentDescription = "Sync",
                tint = fg,
                modifier = Modifier.size(15.dp)
            )
            Text(text = label, color = fg, fontSize = 11.sp, fontWeight = FontWeight.SemiBold)
        }
    }
}

@Composable
fun AttendanceDonutChart(
    slices: List<DonutSlice>,
    centerValue: String,
    centerLabel: String,
    modifier: Modifier = Modifier,
    chartSize: Dp = 148.dp,
    onSliceClick: ((DonutSlice) -> Unit)? = null
) {
    val total = slices.sumOf { it.value }.coerceAtLeast(1)
    val animatedProgress by animateFloatAsState(
        targetValue = 1f,
        animationSpec = tween(durationMillis = 700),
        label = "donutAnim"
    )

    Row(
        modifier = modifier.fillMaxWidth(),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(16.dp)
    ) {
        Box(
            modifier = Modifier.size(chartSize),
            contentAlignment = Alignment.Center
        ) {
            Canvas(modifier = Modifier.fillMaxSize().padding(8.dp)) {
                val strokeWidth = 22.dp.toPx()
                val arcSize = Size(size.width - strokeWidth, size.height - strokeWidth)
                val topLeft = Offset(strokeWidth / 2f, strokeWidth / 2f)

                // Track background
                drawArc(
                    color = BrandColors.SurfaceVariant,
                    startAngle = 0f,
                    sweepAngle = 360f,
                    useCenter = false,
                    topLeft = topLeft,
                    size = arcSize,
                    style = Stroke(width = strokeWidth)
                )

                var startAngle = -90f
                slices.filter { it.value > 0 }.forEach { slice ->
                    val sweep = (slice.value.toFloat() / total.toFloat()) * 360f * animatedProgress
                    drawArc(
                        color = slice.color,
                        startAngle = startAngle,
                        sweepAngle = (sweep - 2f).coerceAtLeast(2f),
                        useCenter = false,
                        topLeft = topLeft,
                        size = arcSize,
                        style = Stroke(width = strokeWidth, cap = StrokeCap.Butt)
                    )
                    startAngle += sweep
                }
            }
            Column(horizontalAlignment = Alignment.CenterHorizontally) {
                Text(
                    text = centerValue,
                    fontSize = 22.sp,
                    fontWeight = FontWeight.Bold,
                    color = BrandColors.TextPrimary
                )
                Text(
                    text = centerLabel,
                    fontSize = 11.sp,
                    color = BrandColors.TextMuted,
                    fontWeight = FontWeight.Medium
                )
            }
        }

        Column(
            modifier = Modifier.weight(1f),
            verticalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            slices.forEach { slice ->
                val pct = if (total > 0) (slice.value * 100 / total) else 0
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(8.dp))
                        .clickable(enabled = onSliceClick != null) { onSliceClick?.invoke(slice) }
                        .padding(vertical = 3.dp, horizontal = 4.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween
                ) {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                        modifier = Modifier.weight(1f)
                    ) {
                        Box(
                            modifier = Modifier
                                .size(10.dp)
                                .clip(RoundedCornerShape(3.dp))
                                .background(slice.color)
                        )
                        Text(
                            text = slice.label,
                            fontSize = 12.sp,
                            color = BrandColors.TextSecondary,
                            fontWeight = FontWeight.Medium,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis
                        )
                    }
                    Text(
                        text = "${slice.value} ($pct%)",
                        fontSize = 12.sp,
                        fontWeight = FontWeight.Bold,
                        color = BrandColors.TextPrimary
                    )
                }
            }
        }
    }
}

@Composable
fun WeeklyAttendanceBarChart(
    points: List<DailyTrendPoint>,
    selectedDate: String?,
    onBarClick: (DailyTrendPoint) -> Unit
) {
    val maxVal = (points.maxOfOrNull { it.totalActive } ?: 10).coerceAtLeast(1)

    Column(modifier = Modifier.fillMaxWidth()) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .height(155.dp),
            horizontalArrangement = Arrangement.SpaceEvenly,
            verticalAlignment = Alignment.Bottom
        ) {
            points.forEach { point ->
                val isSelected = selectedDate == point.date
                val officeFrac = (point.officeCount.toFloat() / maxVal).coerceIn(0f, 1f)
                val wfhFrac = (point.wfhCount.toFloat() / maxVal).coerceIn(0f, 1f)
                val totalPresent = point.officeCount + point.wfhCount

                Column(
                    modifier = Modifier
                        .weight(1f)
                        .clip(RoundedCornerShape(10.dp))
                        .background(if (isSelected) BrandColors.PrimaryLight else Color.Transparent)
                        .clickable { onBarClick(point) }
                        .padding(vertical = 6.dp, horizontal = 4.dp),
                    horizontalAlignment = Alignment.CenterHorizontally,
                    verticalArrangement = Arrangement.Bottom
                ) {
                    Text(
                        text = "$totalPresent",
                        fontSize = 11.sp,
                        fontWeight = FontWeight.Bold,
                        color = if (isSelected) BrandColors.Primary else BrandColors.TextSecondary
                    )
                    Spacer(modifier = Modifier.height(4.dp))
                    Box(
                        modifier = Modifier
                            .width(24.dp)
                            .height(92.dp)
                            .clip(RoundedCornerShape(8.dp))
                            .background(BrandColors.SurfaceVariant),
                        contentAlignment = Alignment.BottomCenter
                    ) {
                        Column(
                            modifier = Modifier.fillMaxWidth(),
                            verticalArrangement = Arrangement.Bottom
                        ) {
                            if (wfhFrac > 0f) {
                                Box(
                                    modifier = Modifier
                                        .fillMaxWidth()
                                        .height((92f * wfhFrac).dp.coerceAtLeast(4.dp))
                                        .background(BrandColors.WfhBlue)
                                )
                            }
                            if (officeFrac > 0f) {
                                Box(
                                    modifier = Modifier
                                        .fillMaxWidth()
                                        .height((92f * officeFrac).dp.coerceAtLeast(4.dp))
                                        .background(BrandColors.OfficeGreen)
                                )
                            }
                        }
                    }
                    Spacer(modifier = Modifier.height(6.dp))
                    Text(
                        text = point.dayLabel,
                        fontSize = 11.sp,
                        fontWeight = if (isSelected) FontWeight.Bold else FontWeight.Medium,
                        color = if (isSelected) BrandColors.Primary else BrandColors.TextMuted
                    )
                }
            }
        }
        Spacer(modifier = Modifier.height(10.dp))
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.Center,
            verticalAlignment = Alignment.CenterVertically
        ) {
            LegendDot(color = BrandColors.OfficeGreen, label = "Office Present")
            Spacer(modifier = Modifier.width(16.dp))
            LegendDot(color = BrandColors.WfhBlue, label = "WFH Approved")
            Spacer(modifier = Modifier.width(16.dp))
            LegendDot(color = BrandColors.SurfaceVariant, label = "Unmarked/Absent")
        }
    }
}

@Composable
fun LegendDot(color: Color, label: String) {
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(5.dp)) {
        Box(modifier = Modifier.size(9.dp).clip(CircleShape).background(color))
        Text(text = label, fontSize = 11.sp, color = BrandColors.TextMuted)
    }
}

@Composable
fun GeofenceRadarIndicator(
    distanceMeters: Double?,
    allowedRadiusMeters: Double,
    isMockDetected: Boolean,
    modifier: Modifier = Modifier
) {
    val isInside = distanceMeters != null && distanceMeters <= allowedRadiusMeters && !isMockDetected
    val accent = when {
        isMockDetected -> BrandColors.DangerRed
        distanceMeters == null -> BrandColors.TextMuted
        isInside -> BrandColors.OfficeGreen
        else -> BrandColors.PendingAmber
    }

    Box(
        modifier = modifier.size(96.dp),
        contentAlignment = Alignment.Center
    ) {
        Canvas(modifier = Modifier.fillMaxSize()) {
            val center = Offset(size.width / 2f, size.height / 2f)
            val maxR = size.minDimension / 2f - 4.dp.toPx()

            drawCircle(color = accent.copy(alpha = 0.08f), radius = maxR, center = center)
            drawCircle(
                color = accent.copy(alpha = 0.25f),
                radius = maxR,
                center = center,
                style = Stroke(width = 1.5.dp.toPx())
            )
            drawCircle(color = accent.copy(alpha = 0.14f), radius = maxR * 0.65f, center = center)
            drawCircle(color = accent.copy(alpha = 0.22f), radius = maxR * 0.38f, center = center)

            // Plot relative user dot
            if (distanceMeters != null) {
                val ratio = (distanceMeters / (allowedRadiusMeters * 1.6)).toFloat().coerceIn(0.08f, 0.94f)
                val dotOffset = Offset(center.x + maxR * ratio * 0.72f, center.y - maxR * ratio * 0.45f)
                drawCircle(color = Color.White, radius = 6.dp.toPx(), center = dotOffset)
                drawCircle(color = accent, radius = 4.dp.toPx(), center = dotOffset)
            }
        }
        Box(
            modifier = Modifier
                .size(32.dp)
                .clip(CircleShape)
                .background(accent),
            contentAlignment = Alignment.Center
        ) {
            Icon(
                imageVector = if (isInside) Icons.Rounded.LocationOn else Icons.Rounded.MyLocation,
                contentDescription = "Office Geofence",
                tint = Color.White,
                modifier = Modifier.size(18.dp)
            )
        }
    }
}

@Composable
fun MonthSelectorBar(
    yearMonth: String,
    onPrevious: () -> Unit,
    onNext: () -> Unit
) {
    val displayMonth = formatYearMonthLabel(yearMonth)
    CleanCard(containerColor = BrandColors.Surface) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 8.dp, vertical = 4.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween
        ) {
            IconButton(onClick = onPrevious) {
                Icon(Icons.Rounded.ChevronLeft, contentDescription = "Previous Month", tint = BrandColors.Primary)
            }
            Text(
                text = displayMonth,
                fontWeight = FontWeight.Bold,
                fontSize = 15.sp,
                color = BrandColors.TextPrimary
            )
            IconButton(onClick = onNext) {
                Icon(Icons.Rounded.ChevronRight, contentDescription = "Next Month", tint = BrandColors.Primary)
            }
        }
    }
}

fun formatYearMonthLabel(yearMonth: String): String {
    return try {
        val inFmt = SimpleDateFormat("yyyy-MM", Locale.US)
        val outFmt = SimpleDateFormat("MMMM yyyy", Locale.US)
        outFmt.format(inFmt.parse(yearMonth)!!)
    } catch (_: Exception) {
        yearMonth
    }
}

fun shiftYearMonth(yearMonth: String, deltaMonths: Int): String {
    return try {
        val parts = yearMonth.split("-")
        val cal = Calendar.getInstance().apply {
            set(Calendar.YEAR, parts[0].toInt())
            set(Calendar.MONTH, parts[1].toInt() - 1)
            set(Calendar.DAY_OF_MONTH, 1)
            add(Calendar.MONTH, deltaMonths)
        }
        SimpleDateFormat("yyyy-MM", Locale.US).format(cal.time)
    } catch (_: Exception) {
        yearMonth
    }
}

@Composable
fun MonthlyAttendanceCalendar(
    yearMonth: String,
    records: List<AttendanceRecord>,
    selectedDate: String?,
    onDayClick: (String, AttendanceRecord?) -> Unit
) {
    val parts = yearMonth.split("-")
    val year = parts.getOrNull(0)?.toIntOrNull() ?: 2026
    val monthIndex = (parts.getOrNull(1)?.toIntOrNull() ?: 1) - 1
    val cal = Calendar.getInstance().apply {
        set(Calendar.YEAR, year)
        set(Calendar.MONTH, monthIndex)
        set(Calendar.DAY_OF_MONTH, 1)
    }
    val daysInMonth = cal.getActualMaximum(Calendar.DAY_OF_MONTH)
    // Monday = 0 ... Sunday = 6
    val firstDayOffset = (cal.get(Calendar.DAY_OF_WEEK) + 5) % 7
    val recordMap = records.associateBy { it.date }
    val todayStr = SimpleDateFormat("yyyy-MM-dd", Locale.US).format(Calendar.getInstance().time)

    val dayHeaders = listOf("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")

    Column(modifier = Modifier.fillMaxWidth()) {
        Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceEvenly) {
            dayHeaders.forEach { h ->
                Text(
                    text = h,
                    modifier = Modifier.weight(1f),
                    textAlign = TextAlign.Center,
                    fontSize = 11.sp,
                    fontWeight = FontWeight.SemiBold,
                    color = if (h == "Sun") BrandColors.DangerRed.copy(alpha = 0.7f) else BrandColors.TextMuted
                )
            }
        }
        Spacer(modifier = Modifier.height(8.dp))

        val totalCells = firstDayOffset + daysInMonth
        val rows = (totalCells + 6) / 7

        for (r in 0 until rows) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(vertical = 3.dp),
                horizontalArrangement = Arrangement.spacedBy(5.dp)
            ) {
                for (c in 0 until 7) {
                    val cellIdx = r * 7 + c
                    val dayNum = cellIdx - firstDayOffset + 1
                    if (dayNum in 1..daysInMonth) {
                        val dateStr = String.format(Locale.US, "%04d-%02d-%02d", year, monthIndex + 1, dayNum)
                        val rec = recordMap[dateStr]
                        val isSelected = selectedDate == dateStr
                        val isToday = dateStr == todayStr
                        val isSunday = c == 6
                        val isFuture = dateStr > todayStr

                        val (bgColor, fgColor, dotColor) = when {
                            rec != null -> {
                                val (fg, bg, _) = statusColors(rec.status)
                                Triple(bg, fg, fg)
                            }
                            isSunday -> Triple(BrandColors.SurfaceVariant.copy(alpha = 0.6f), BrandColors.TextMuted, Color.Transparent)
                            isFuture -> Triple(Color.Transparent, BrandColors.TextMuted.copy(alpha = 0.5f), Color.Transparent)
                            else -> Triple(BrandColors.DangerRedBg.copy(alpha = 0.55f), BrandColors.DangerRed.copy(alpha = 0.8f), BrandColors.DangerRed.copy(alpha = 0.5f))
                        }

                        Box(
                            modifier = Modifier
                                .weight(1f)
                                .aspectRatio(1f)
                                .clip(RoundedCornerShape(10.dp))
                                .background(bgColor)
                                .border(
                                    width = if (isSelected || isToday) 2.dp else 1.dp,
                                    color = when {
                                        isSelected -> BrandColors.Primary
                                        isToday -> BrandColors.Primary.copy(alpha = 0.5f)
                                        else -> BrandColors.Border.copy(alpha = 0.6f)
                                    },
                                    shape = RoundedCornerShape(10.dp)
                                )
                                .clickable { onDayClick(dateStr, rec) },
                            contentAlignment = Alignment.Center
                        ) {
                            Column(horizontalAlignment = Alignment.CenterHorizontally) {
                                Text(
                                    text = "$dayNum",
                                    fontSize = 12.sp,
                                    fontWeight = if (isSelected || isToday || rec != null) FontWeight.Bold else FontWeight.Medium,
                                    color = fgColor
                                )
                                if (dotColor != Color.Transparent) {
                                    Spacer(modifier = Modifier.height(2.dp))
                                    Box(
                                        modifier = Modifier
                                            .size(5.dp)
                                            .clip(CircleShape)
                                            .background(dotColor)
                                    )
                                }
                            }
                        }
                    } else {
                        Spacer(modifier = Modifier.weight(1f).aspectRatio(1f))
                    }
                }
            }
        }

        Spacer(modifier = Modifier.height(10.dp))
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceEvenly
        ) {
            LegendDot(BrandColors.OfficeGreen, "Office")
            LegendDot(BrandColors.WfhBlue, "WFH")
            LegendDot(BrandColors.PendingAmber, "Pending")
            LegendDot(BrandColors.HalfDayTeal, "Half Day")
            LegendDot(BrandColors.DangerRed, "Absent")
        }
    }
}

@Composable
fun DepartmentAttendanceBars(
    stats: List<DepartmentStats>,
    onDepartmentClick: (String) -> Unit
) {
    Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
        stats.forEach { dept ->
            val pct = (dept.monthlyAttendanceRate / 100f).coerceIn(0f, 1f)
            val barColor = when {
                dept.monthlyAttendanceRate >= 85f -> BrandColors.OfficeGreen
                dept.monthlyAttendanceRate >= 70f -> BrandColors.WfhBlue
                else -> BrandColors.PendingAmber
            }
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(10.dp))
                    .clickable { onDepartmentClick(dept.department) }
                    .padding(vertical = 4.dp, horizontal = 4.dp)
            ) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Text(
                        text = dept.department,
                        fontWeight = FontWeight.SemiBold,
                        fontSize = 13.sp,
                        color = BrandColors.TextPrimary
                    )
                    Text(
                        text = "${dept.presentToday}/${dept.totalEmployees} today • ${dept.monthlyAttendanceRate.toInt()}%",
                        fontSize = 12.sp,
                        fontWeight = FontWeight.SemiBold,
                        color = barColor
                    )
                }
                Spacer(modifier = Modifier.height(6.dp))
                LinearProgressIndicator(
                    progress = { pct },
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(8.dp)
                        .clip(RoundedCornerShape(50)),
                    color = barColor,
                    trackColor = BrandColors.SurfaceVariant
                )
            }
        }
    }
}
