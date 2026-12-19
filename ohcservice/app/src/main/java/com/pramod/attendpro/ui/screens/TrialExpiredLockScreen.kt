package com.pramod.attendpro.ui.screens

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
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
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.LockClock
import androidx.compose.material.icons.rounded.VpnKey
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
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
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.pramod.attendpro.license.TrialStatus
import com.pramod.attendpro.ui.components.CleanCard
import com.pramod.attendpro.ui.theme.BrandColors

@Composable
fun TrialExpiredLockScreen(
    trialStatus: TrialStatus,
    companyName: String,
    activationError: String?,
    onActivateKey: (String) -> Unit
) {
    var licenseKey by remember { mutableStateOf("") }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(BrandColors.Background)
            .verticalScroll(rememberScrollState())
            .padding(24.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.Center
    ) {
        Spacer(modifier = Modifier.height(24.dp))

        Box(
            modifier = Modifier
                .size(84.dp)
                .clip(CircleShape)
                .background(BrandColors.DangerRedBg),
            contentAlignment = Alignment.Center
        ) {
            Icon(
                imageVector = Icons.Rounded.LockClock,
                contentDescription = "Demo Expired",
                tint = BrandColors.DangerRed,
                modifier = Modifier.size(44.dp)
            )
        }

        Spacer(modifier = Modifier.height(18.dp))

        Text(
            text = "30-Day Demo Period Ended",
            fontSize = 23.sp,
            fontWeight = FontWeight.Bold,
            color = BrandColors.TextPrimary,
            textAlign = TextAlign.Center
        )

        Spacer(modifier = Modifier.height(8.dp))

        Text(
            text = "Your 30-day evaluation demo of AttendPro for $companyName has automatically locked. All your local SQLite attendance data is safe and preserved.",
            fontSize = 14.sp,
            color = BrandColors.TextSecondary,
            textAlign = TextAlign.Center,
            lineHeight = 20.sp
        )

        Spacer(modifier = Modifier.height(20.dp))

        CleanCard(
            modifier = Modifier.fillMaxWidth(),
            borderColor = BrandColors.DangerRedBorder
        ) {
            Column(
                modifier = Modifier.padding(18.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                Text(
                    text = "Demo Evaluation Summary",
                    fontWeight = FontWeight.Bold,
                    fontSize = 14.sp,
                    color = BrandColors.TextPrimary
                )
                DetailInfoLine("Demo Started", trialStatus.trialStartDateFormatted)
                DetailInfoLine("Expired On", trialStatus.trialExpiryDateFormatted)
                DetailInfoLine("Reference ID", trialStatus.deviceRefCode)
                DetailInfoLine("Status", "LOCKED (0 days remaining)")
            }
        }

        Spacer(modifier = Modifier.height(18.dp))

        CleanCard(modifier = Modifier.fillMaxWidth()) {
            Column(
                modifier = Modifier.padding(18.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp)
            ) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Icon(Icons.Rounded.VpnKey, contentDescription = null, tint = BrandColors.Primary, modifier = Modifier.size(20.dp))
                    Spacer(modifier = Modifier.width(8.dp))
                    Text(
                        text = "Unlock Full Licensed Version",
                        fontWeight = FontWeight.Bold,
                        fontSize = 15.sp,
                        color = BrandColors.TextPrimary
                    )
                }
                Text(
                    text = "Contact your software provider with Reference ID (${trialStatus.deviceRefCode}) to get your permanent activation key.",
                    fontSize = 12.sp,
                    color = BrandColors.TextSecondary,
                    lineHeight = 17.sp
                )

                OutlinedTextField(
                    value = licenseKey,
                    onValueChange = { licenseKey = it },
                    label = { Text("Enter Activation License Key") },
                    placeholder = { Text("e.g., ATTENDPRO-XXXX-XXXX") },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                    shape = RoundedCornerShape(12.dp),
                    colors = OutlinedTextFieldDefaults.colors(
                        focusedContainerColor = Color.White,
                        unfocusedContainerColor = Color.White,
                        focusedBorderColor = BrandColors.Primary,
                        unfocusedBorderColor = BrandColors.BorderStrong
                    )
                )

                if (!activationError.isNullOrBlank()) {
                    Surface(
                        color = BrandColors.DangerRedBg,
                        shape = RoundedCornerShape(10.dp),
                        border = BorderStroke(1.dp, BrandColors.DangerRedBorder),
                        modifier = Modifier.fillMaxWidth()
                    ) {
                        Text(
                            text = activationError,
                            color = BrandColors.DangerRed,
                            fontSize = 12.sp,
                            fontWeight = FontWeight.SemiBold,
                            modifier = Modifier.padding(10.dp)
                        )
                    }
                }

                Button(
                    onClick = { onActivateKey(licenseKey) },
                    modifier = Modifier.fillMaxWidth().height(48.dp),
                    shape = RoundedCornerShape(12.dp),
                    colors = ButtonDefaults.buttonColors(containerColor = BrandColors.Primary)
                ) {
                    Text("Activate Full License", fontWeight = FontWeight.Bold, fontSize = 15.sp, color = Color.White)
                }
            }
        }

        Spacer(modifier = Modifier.height(24.dp))
    }
}
