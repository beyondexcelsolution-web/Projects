package com.pramod.attendpro.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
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
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.CheckCircle
import androidx.compose.material.icons.rounded.Download
import androidx.compose.material.icons.rounded.Refresh
import androidx.compose.material.icons.rounded.SystemUpdate
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.pramod.attendpro.BuildConfig
import com.pramod.attendpro.ui.components.CleanCard
import com.pramod.attendpro.ui.components.SmallTag
import com.pramod.attendpro.ui.theme.BrandColors
import com.pramod.attendpro.update.AppUpdateInfo

/**
 * Clean, Minimal App Update Page.
 * Shows ONLY:
 * 1. Update status (Installed vs Latest version)
 * 2. Clean list of What's New changes
 * 3. Single Download & Update button (auto-backs up DB + overwrites app in-place keeping all data intact)
 */
@Composable
fun AppUpdateScreen(
    updateInfo: AppUpdateInfo?,
    isChecking: Boolean,
    isUpdating: Boolean,
    updateStageText: String?,
    downloadPercent: Int,
    errorText: String?,
    onCheckAgain: () -> Unit,
    onDownloadAndInstall: (AppUpdateInfo) -> Unit
) {
    LazyColumn(
        modifier = Modifier
            .fillMaxSize()
            .background(BrandColors.Background),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp)
    ) {
        // 1. Minimal Header
        item {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Icon(
                        imageVector = Icons.Rounded.SystemUpdate,
                        contentDescription = null,
                        tint = BrandColors.Primary,
                        modifier = Modifier.size(26.dp)
                    )
                    Spacer(modifier = Modifier.width(8.dp))
                    Column {
                        Text("App Updates", fontSize = 20.sp, fontWeight = FontWeight.Bold, color = BrandColors.TextPrimary)
                        Text("Installed: v${BuildConfig.VERSION_NAME}", fontSize = 12.sp, color = BrandColors.TextSecondary)
                    }
                }
                IconButton(onClick = onCheckAgain, enabled = !isChecking && !isUpdating) {
                    if (isChecking) {
                        CircularProgressIndicator(modifier = Modifier.size(20.dp), strokeWidth = 2.dp)
                    } else {
                        Icon(Icons.Rounded.Refresh, contentDescription = "Check for Updates", tint = BrandColors.Primary)
                    }
                }
            }
        }

        // 2. Main Update Card (Clean, Focused — Changes List + Download Button)
        item {
            CleanCard(modifier = Modifier.fillMaxWidth()) {
                Column(
                    modifier = Modifier.padding(18.dp),
                    verticalArrangement = Arrangement.spacedBy(14.dp)
                ) {
                    when {
                        isChecking && updateInfo == null -> {
                            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                                CircularProgressIndicator(modifier = Modifier.size(20.dp), strokeWidth = 2.dp)
                                Text("Checking for latest version...", fontSize = 14.sp, color = BrandColors.TextSecondary)
                            }
                        }

                        updateInfo == null -> {
                            Text(
                                text = errorText ?: "Tap refresh to check for updates.",
                                fontSize = 13.sp,
                                color = if (errorText != null) BrandColors.DangerRed else BrandColors.TextSecondary
                            )
                        }

                        else -> {
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                horizontalArrangement = Arrangement.SpaceBetween,
                                verticalAlignment = Alignment.CenterVertically
                            ) {
                                Text(
                                    text = if (updateInfo.isNewerThanInstalled) {
                                        "New Version v${updateInfo.versionName}"
                                    } else {
                                        "You're Up to Date (v${updateInfo.versionName})"
                                    },
                                    fontWeight = FontWeight.Bold,
                                    fontSize = 16.sp,
                                    color = BrandColors.TextPrimary
                                )
                                SmallTag(
                                    text = if (updateInfo.isNewerThanInstalled) "Update Ready" else "Latest",
                                    fg = if (updateInfo.isNewerThanInstalled) BrandColors.OfficeGreen else BrandColors.Primary,
                                    bg = if (updateInfo.isNewerThanInstalled) BrandColors.OfficeGreenBg else BrandColors.PrimaryLight
                                )
                            }

                            // Clean What's New List ONLY
                            if (updateInfo.changes.isNotEmpty()) {
                                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                                    Text(
                                        text = "What's New:",
                                        fontWeight = FontWeight.Bold,
                                        fontSize = 13.sp,
                                        color = BrandColors.PrimaryDark
                                    )
                                    updateInfo.changes.forEach { change ->
                                        Row(
                                            verticalAlignment = Alignment.Top,
                                            horizontalArrangement = Arrangement.spacedBy(8.dp)
                                        ) {
                                            Box(
                                                modifier = Modifier
                                                    .padding(top = 6.dp)
                                                    .size(6.dp)
                                                    .clip(CircleShape)
                                                    .background(BrandColors.Primary)
                                            )
                                            Text(
                                                text = change,
                                                fontSize = 13.sp,
                                                color = BrandColors.TextPrimary,
                                                lineHeight = 19.sp
                                            )
                                        }
                                    }
                                }
                            }

                            // Progress bar during Backup -> Download -> Install
                            if (isUpdating) {
                                Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                                    Text(
                                        text = updateStageText ?: "Updating...",
                                        fontSize = 12.sp,
                                        fontWeight = FontWeight.SemiBold,
                                        color = BrandColors.Primary
                                    )
                                    if (downloadPercent > 0) {
                                        LinearProgressIndicator(
                                            progress = { (downloadPercent / 100f).coerceIn(0f, 1f) },
                                            modifier = Modifier.fillMaxWidth().height(8.dp).clip(RoundedCornerShape(50)),
                                            color = BrandColors.OfficeGreen,
                                            trackColor = BrandColors.SurfaceVariant
                                        )
                                    } else {
                                        LinearProgressIndicator(
                                            modifier = Modifier.fillMaxWidth().height(8.dp).clip(RoundedCornerShape(50)),
                                            color = BrandColors.Primary,
                                            trackColor = BrandColors.SurfaceVariant
                                        )
                                    }
                                }
                            }

                            if (!errorText.isNullOrBlank() && !isUpdating) {
                                Text(text = errorText, fontSize = 12.sp, color = BrandColors.DangerRed, fontWeight = FontWeight.Medium)
                            }

                            // Crisp Download & Update Button (automatically backs up DB before overwrite)
                            Button(
                                onClick = { onDownloadAndInstall(updateInfo) },
                                enabled = !isUpdating && updateInfo.apkUrl.isNotBlank(),
                                modifier = Modifier.fillMaxWidth().height(50.dp),
                                shape = RoundedCornerShape(12.dp),
                                colors = ButtonDefaults.buttonColors(
                                    containerColor = if (updateInfo.isNewerThanInstalled) BrandColors.OfficeGreen else BrandColors.Primary
                                )
                            ) {
                                Icon(
                                    imageVector = if (updateInfo.isNewerThanInstalled) Icons.Rounded.Download else Icons.Rounded.CheckCircle,
                                    contentDescription = null,
                                    modifier = Modifier.size(20.dp)
                                )
                                Spacer(modifier = Modifier.width(8.dp))
                                Text(
                                    text = if (updateInfo.isNewerThanInstalled) {
                                        "Download & Update (Auto Backup)"
                                    } else {
                                        "Re-Download Latest APK"
                                    },
                                    fontWeight = FontWeight.Bold,
                                    fontSize = 14.sp,
                                    color = Color.White
                                )
                            }
                        }
                    }
                }
            }
        }
    }
}
