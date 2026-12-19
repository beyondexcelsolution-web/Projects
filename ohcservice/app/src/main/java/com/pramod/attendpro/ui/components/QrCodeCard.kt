package com.pramod.attendpro.ui.components

import android.graphics.Bitmap
import android.graphics.Color as AndroidColor
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.pramod.attendpro.data.model.User
import com.pramod.attendpro.ui.theme.BrandColors

/**
 * Pure-Kotlin ISO/IEC 18004 QR Code Generator (Version 1-4, Byte Mode, EC Level L, Mask 0).
 * Zero external dependencies — produces standard scannable QR codes!
 */
private object PureQrEncoder {
    private val EXP = IntArray(512)
    private val LOG = IntArray(256)

    init {
        var x = 1
        for (i in 0 until 255) {
            EXP[i] = x
            LOG[x] = i
            x = x shl 1
            if (x >= 256) x = x xor 0x11D
        }
        for (i in 255 until 512) EXP[i] = EXP[i - 255]
    }

    private fun gfMul(a: Int, b: Int): Int = if (a == 0 || b == 0) 0 else EXP[LOG[a] + LOG[b]]

    private fun rsGenerator(degree: Int): IntArray {
        var poly = intArrayOf(1)
        for (i in 0 until degree) {
            val next = IntArray(poly.size + 1)
            val root = EXP[i]
            for (j in poly.indices) {
                next[j] = next[j] xor poly[j]
                next[j + 1] = next[j + 1] xor gfMul(poly[j], root)
            }
            poly = next
        }
        return poly
    }

    private fun rsCompute(data: IntArray, ecCount: Int): IntArray {
        val gen = rsGenerator(ecCount)
        val rem = IntArray(ecCount)
        for (b in data) {
            val factor = b xor rem[0]
            System.arraycopy(rem, 1, rem, 0, ecCount - 1)
            rem[ecCount - 1] = 0
            for (j in 0 until ecCount) {
                rem[j] = rem[j] xor gfMul(gen[j + 1], factor)
            }
        }
        return rem
    }

    // Version specs for EC Level L (1 block): (version, size, dataCodewords, ecCodewords, alignmentCenterOrNull)
    private data class QrSpec(val version: Int, val size: Int, val dataBytes: Int, val ecBytes: Int, val align: Int?)

    private val SPECS = listOf(
        QrSpec(1, 21, 19, 7, null),
        QrSpec(2, 25, 34, 10, 18),
        QrSpec(3, 29, 55, 15, 22),
        QrSpec(4, 33, 80, 20, 26)
    )

    fun encode(text: String): Array<BooleanArray> {
        val raw = text.toByteArray(Charsets.UTF_8)
        val payload = if (raw.size > 78) raw.copyOf(78) else raw
        val spec = SPECS.firstOrNull { payload.size <= it.dataBytes - 2 } ?: SPECS.last()

        // 1. Build bit stream: Mode 0100 (Byte) + 8-bit length + bytes + terminator + padding
        val bits = ArrayList<Int>(spec.dataBytes * 8)
        fun pushBits(value: Int, count: Int) {
            for (i in count - 1 downTo 0) bits.add((value ushr i) and 1)
        }
        pushBits(0b0100, 4)
        pushBits(payload.size, 8)
        for (b in payload) pushBits(b.toInt() and 0xFF, 8)

        val maxBits = spec.dataBytes * 8
        val term = minOf(4, maxBits - bits.size)
        repeat(term) { bits.add(0) }
        while (bits.size % 8 != 0) bits.add(0)

        val dataCodewords = IntArray(spec.dataBytes)
        var byteIdx = 0
        while (byteIdx * 8 < bits.size) {
            var v = 0
            for (k in 0 until 8) v = (v shl 1) or bits[byteIdx * 8 + k]
            dataCodewords[byteIdx] = v
            byteIdx++
        }
        var padToggle = true
        while (byteIdx < spec.dataBytes) {
            dataCodewords[byteIdx++] = if (padToggle) 0xEC else 0x11
            padToggle = !padToggle
        }

        val ecCodewords = rsCompute(dataCodewords, spec.ecBytes)
        val allCodewords = dataCodewords + ecCodewords

        // 2. Place function patterns
        val n = spec.size
        val modules = Array(n) { BooleanArray(n) }
        val isFunction = Array(n) { BooleanArray(n) }

        fun setFunc(r: Int, c: Int, dark: Boolean) {
            if (r in 0 until n && c in 0 until n) {
                modules[r][c] = dark
                isFunction[r][c] = true
            }
        }

        fun drawFinder(top: Int, left: Int) {
            for (dr in -1..7) {
                for (dc in -1..7) {
                    val r = top + dr
                    val c = left + dc
                    if (r !in 0 until n || c !in 0 until n) continue
                    val dark = dr in 0..6 && dc in 0..6 &&
                        (dr == 0 || dr == 6 || dc == 0 || dc == 6 || (dr in 2..4 && dc in 2..4))
                    setFunc(r, c, dark)
                }
            }
        }

        drawFinder(0, 0)
        drawFinder(0, n - 7)
        drawFinder(n - 7, 0)

        // Timing patterns
        for (i in 8 until n - 8) {
            setFunc(6, i, i % 2 == 0)
            setFunc(i, 6, i % 2 == 0)
        }

        // Alignment pattern (Version 2..4)
        spec.align?.let { center ->
            for (dr in -2..2) {
                for (dc in -2..2) {
                    val dark = maxOf(kotlin.math.abs(dr), kotlin.math.abs(dc)) != 1
                    setFunc(center + dr, center + dc, dark)
                }
            }
        }

        // Reserve format info areas + Dark module
        for (i in 0..8) {
            if (!isFunction[8][i]) setFunc(8, i, false)
            if (!isFunction[i][8]) setFunc(i, 8, false)
        }
        for (i in n - 8 until n) {
            if (!isFunction[8][i]) setFunc(8, i, false)
            if (!isFunction[i][8]) setFunc(i, 8, false)
        }
        setFunc(n - 8, 8, true)

        // 3. Place data & EC bits in zigzag upward/downward columns + Mask 0 ((r + c) % 2 == 0)
        var bitStreamIdx = 0
        val totalBits = allCodewords.size * 8
        var col = n - 1
        var upward = true
        while (col > 0) {
            if (col == 6) col-- // Skip vertical timing column
            for (step in 0 until n) {
                val r = if (upward) n - 1 - step else step
                for (dc in 0..1) {
                    val c = col - dc
                    if (!isFunction[r][c]) {
                        val bit = if (bitStreamIdx < totalBits) {
                            ((allCodewords[bitStreamIdx ushr 3] ushr (7 - (bitStreamIdx and 7))) and 1) == 1
                        } else false
                        bitStreamIdx++
                        val mask = (r + c) % 2 == 0
                        modules[r][c] = bit xor mask
                    }
                }
            }
            upward = !upward
            col -= 2
        }

        // 4. Write Format Info for EC Level L (01) + Mask 0 (000) -> 15-bit BCH masked = 0x77C4 (111011111000100)
        val formatBits = 0b111011111000100
        for (i in 0..5) modules[8][i] = ((formatBits ushr (14 - i)) and 1) == 1
        modules[8][7] = ((formatBits ushr 8) and 1) == 1
        modules[8][8] = ((formatBits ushr 7) and 1) == 1
        modules[7][8] = ((formatBits ushr 6) and 1) == 1
        for (i in 0..5) modules[5 - i][8] = ((formatBits ushr (5 - i)) and 1) == 1

        for (i in 0..7) modules[8][n - 1 - i] = ((formatBits ushr i) and 1) == 1
        for (i in 0..6) modules[n - 7 + i][8] = ((formatBits ushr (14 - i)) and 1) == 1

        return modules
    }
}

fun generateQrBitmap(content: String, sizePx: Int = 512): Bitmap? {
    return try {
        val matrix = PureQrEncoder.encode(content)
        val n = matrix.size
        val quiet = 2
        val totalModules = n + quiet * 2
        val scale = (sizePx / totalModules).coerceAtLeast(4)
        val imgSize = totalModules * scale
        val bmp = Bitmap.createBitmap(imgSize, imgSize, Bitmap.Config.ARGB_8888)
        val dark = AndroidColor.parseColor("#0F172A")
        val light = AndroidColor.WHITE
        bmp.eraseColor(light)
        for (r in 0 until n) {
            for (c in 0 until n) {
                if (matrix[r][c]) {
                    val startX = (c + quiet) * scale
                    val startY = (r + quiet) * scale
                    for (dy in 0 until scale) {
                        for (dx in 0 until scale) {
                            bmp.setPixel(startX + dx, startY + dy, dark)
                        }
                    }
                }
            }
        }
        bmp
    } catch (_: Exception) {
        null
    }
}

@Composable
fun EmployeeQrDialog(
    user: User,
    companyName: String,
    onDismiss: () -> Unit
) {
    val qrPayload = remember(user.id) {
        "AP|${user.employeeCode}|${user.fullName}|${user.department}"
    }
    val bitmap = remember(qrPayload) { generateQrBitmap(qrPayload, 520) }

    AlertDialog(
        onDismissRequest = onDismiss,
        containerColor = BrandColors.Surface,
        title = {
            Column(horizontalAlignment = Alignment.CenterHorizontally, modifier = Modifier.fillMaxWidth()) {
                Text(text = companyName, fontSize = 12.sp, fontWeight = FontWeight.SemiBold, color = BrandColors.Primary)
                Text(text = "Employee Digital QR ID", fontSize = 18.sp, fontWeight = FontWeight.Bold, color = BrandColors.TextPrimary)
            }
        },
        text = {
            Column(
                modifier = Modifier.fillMaxWidth(),
                horizontalAlignment = Alignment.CenterHorizontally,
                verticalArrangement = Arrangement.spacedBy(10.dp)
            ) {
                Surface(
                    shape = RoundedCornerShape(16.dp),
                    color = Color.White,
                    border = BorderStroke(1.5.dp, BrandColors.PrimaryBorder),
                    shadowElevation = 2.dp
                ) {
                    Box(modifier = Modifier.padding(14.dp), contentAlignment = Alignment.Center) {
                        if (bitmap != null) {
                            Image(
                                bitmap = bitmap.asImageBitmap(),
                                contentDescription = "Employee QR Code",
                                modifier = Modifier.size(200.dp)
                            )
                        } else {
                            Text("QR unavailable", color = BrandColors.TextMuted)
                        }
                    }
                }
                Text(text = user.fullName, fontWeight = FontWeight.Bold, fontSize = 17.sp, color = BrandColors.TextPrimary)
                Text(
                    text = "${user.employeeCode} • ${user.designation}\n${user.department} • Shift ${user.shiftStart}-${user.shiftEnd}",
                    fontSize = 12.sp,
                    color = BrandColors.TextSecondary,
                    textAlign = TextAlign.Center,
                    lineHeight = 18.sp
                )
                Spacer(modifier = Modifier.height(2.dp))
                Box(
                    modifier = Modifier
                        .clip(RoundedCornerShape(8.dp))
                        .background(BrandColors.PrimaryLight)
                        .padding(horizontal = 12.dp, vertical = 6.dp)
                ) {
                    Text(
                        text = "Device Lock: ${if (user.registeredDeviceId.isNullOrBlank()) "Unbound" else "Bound (${user.registeredDeviceId.take(8).uppercase()})"}",
                        fontSize = 11.sp,
                        fontWeight = FontWeight.SemiBold,
                        color = BrandColors.PrimaryDark
                    )
                }
            }
        },
        confirmButton = {
            TextButton(onClick = onDismiss) {
                Text("Close", fontWeight = FontWeight.Bold)
            }
        }
    )
}
