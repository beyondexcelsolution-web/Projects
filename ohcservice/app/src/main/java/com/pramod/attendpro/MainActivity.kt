package com.pramod.attendpro

import android.graphics.Color
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import com.pramod.attendpro.ui.AttendProApp
import com.pramod.attendpro.ui.theme.AttendProTheme

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // Enforce light system bars for crisp corporate Light Theme
        enableEdgeToEdge(
            statusBarStyle = SystemBarStyle.light(
                scrim = Color.parseColor("#F4F7FB"),
                darkScrim = Color.parseColor("#F4F7FB")
            ),
            navigationBarStyle = SystemBarStyle.light(
                scrim = Color.WHITE,
                darkScrim = Color.WHITE
            )
        )
        setContent {
            AttendProTheme {
                AttendProApp()
            }
        }
    }
}
