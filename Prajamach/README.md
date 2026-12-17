# Prajamach Global Solution — Multi-Branch Puja Samagri ERP (SQLite + Firebase Auto-Sync)

A complete **Light-Theme (Royal Blue)** multi-branch ERP packaged as a **zero-config Windows Setup Installer (`dist/Prajamach_ERP_Setup_v1.0.exe`)** — **no Python, no MySQL, no manual setup on the client PC!**

## Client Installation (Next -> Next -> Install -> Finish)
1. Double-click `Prajamach_ERP_Setup_v1.0.exe`.
2. Click **Next -> Next -> Install -> Finish**.
3. The ERP launches automatically in the browser (`http://127.0.0.1:5000`), with local SQLite (`data/prajamach.db`) and automatic 2-way Firebase Cloud Sync running in the background.

## Default Logins
| Role | Username / ID | Password |
|---|---|---|
| Super Admin Center | `superadmin` | `admin123` |
| Branch 1 Manager (Mumbai) | `branch1` | `branch123` |
| Branch 2 Manager (Pune) | `branch2` | `branch123` |
| Branch 3 Manager (Nashik) | `branch3` | `branch123` |
| Field Sales Exec (Branch 1) | `PGS-BR01-SLS-001` | `emp123` |
| Field Sales Exec (Branch 2) | `PGS-BR02-SLS-001` | `emp123` |
| Field Sales Exec (Branch 3) | `PGS-BR03-SLS-001` | `emp123` |

## Pre-Bundling Firebase Credentials (Developer 1-Time Step Before Client Delivery)
1. Create a Firebase project -> Enable **Firestore Database** (`asia-south1`).
2. Deploy `employee_pwa/` once via `firebase deploy --only hosting` to get your permanent public URL (`https://<project>.web.app`).
3. Fill `firebase_preset.json` with your `firebase_project_id`, `firebase_api_key`, and `pwa_public_url`.
4. Run `build_installer.bat` -> delivers a 100% pre-configured `dist/Prajamach_ERP_Setup_v1.0.exe` ready for client PCs.
