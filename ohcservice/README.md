# AttendPro — Smart Office GPS & WFH Attendance Android App

A clean, light-themed corporate Android attendance application built with **Kotlin + Jetpack Compose + SQLite (offline-first) + Firebase Firestore Cloud Sync**.

## Core Features
- **GPS Office Geofencing (No Google Maps API Cost):**
  - Uses native Android GPS + WGS84 distance calculation (`Location.distanceBetween`) — 100% free.
  - Employees can mark **Present (Office)** only when inside the Admin-configured office radius (30m–500m).
  - Built-in **Fake / Mock GPS Blocker** prevents location spoofing apps.
- **Work From Home (WFH) Approval Workflow:**
  - Employees outside the office zone can submit a **WFH Request** with a reason.
  - Status remains **WFH Pending** until their **Manager** or **Admin** clicks **Approve Present**.
  - Rejected requests are not counted as Present.
- **Full Admin Control:**
  - Add/Edit/Delete Employees, Managers & Admins, assign reporting managers, toggle active status, set shift timings.
  - Capture Office GPS in 1 tap from phone or enter Latitude/Longitude manually; adjust geofence radius & late grace minutes.
  - Manual attendance override for any employee on any date.
  - Company-wide visual analytics (Donut charts, 7-day trend bar chart, department performance bars, monthly attendance heatmap calendar).
  - 1-Tap **Export Monthly CSV Report** and share via WhatsApp/Email/Drive.
- **Offline-First SQLite + Firebase Firestore Sync:**
  - Every action writes immediately to local SQLite (`attendpro.db`).
  - Bidirectional Firebase Firestore sync (`users`, `attendance_records`, `office_config`) configurable directly inside **Admin → Settings → SQLite DB & Firebase Sync**.

## Demo Login Accounts (Pre-seeded in SQLite)
| Role | Email | Password |
| :--- | :--- | :--- |
| **Admin (Full Power)** | `admin@company.com` | `admin123` |
| **Manager (Team Approvals)** | `manager@company.com` | `manager123` |
| **Employee (GPS / WFH)** | `employee@company.com` | `emp123` |

## Connecting Firebase Cloud Sync (3 Steps)
1. Go to [Firebase Console](https://console.firebase.google.com/) and create a project.
2. Enable **Cloud Firestore** database.
3. Add an Android app with package name `com.pramod.attendpro`, then copy **Project ID**, **API Key**, and **App ID** into **Admin → Settings → SQLite DB & Firebase Sync**, turn on **Enable Firebase Firestore Sync**, and tap **Sync Now**.

## 30-Day Demo Trial Lock & Activation Keys
- The APK automatically runs a **30-day evaluation demo** from installation/first launch (protected with OS `firstInstallTime` + clock-rollback detection).
- After 30 days, the entire app **automatically locks** while preserving all SQLite data safely.
- When the client completes payment, give them any of these permanent Activation Keys to unlock the app immediately (on the Lock Screen or inside **Admin → Settings → App License & Demo Status**):
  - `ATTENDPRO-FULL-2026`
  - `ATTENDPRO-PRO-UNLIMITED`
  - `AP-2026-LICENSE-MASTER`

## Building the APK
```powershell
$env:JAVA_HOME = "C:\jdk17.0.1"
.\gradlew.bat assembleRelease
```
Signed Release APK output: `app/build/outputs/apk/release/app-release.apk`
