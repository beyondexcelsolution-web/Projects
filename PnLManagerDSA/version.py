APP_NAME = "P&L Manager"
APP_VERSION = "2.3.2"
RELEASE_DATE = "2026-12-28"

GITHUB_REPO = "beyondexcelsolution-web/Projects"
GITHUB_BRANCH = "main"
PROJECT_FOLDER = "PnLManagerDSA"

MANIFEST_URL = f"https://raw.githubusercontent.com/{GITHUB_REPO}/{GITHUB_BRANCH}/{PROJECT_FOLDER}/installer_output/update_manifest.json"
MANIFEST_CDN_URL = f"https://cdn.jsdelivr.net/gh/{GITHUB_REPO}@{GITHUB_BRANCH}/{PROJECT_FOLDER}/installer_output/update_manifest.json"
INSTALLER_URL = f"https://raw.githubusercontent.com/{GITHUB_REPO}/{GITHUB_BRANCH}/{PROJECT_FOLDER}/installer_output/PnL_Manager_Setup.exe"

# Simple bullet list shown on the in-app Updates page
CHANGELOG = [
    "Removed Adjustments (Missed) and Clash Cases across P&L, Dashboard, and Excel exports",
    "Added exact Excel-format SDSR, NF, and PBS tables & multi-row spreadsheet entry (Admin Only)",
    "Locked Paid Loan Cases automatically so Employees and P&L Managers cannot edit or delete after DSA payout is Paid",
    "Fixed Salary Justification calculation: Required Business Target = Employee Salary × Justification Multiple (with Super Admin approval)",
    "Removed fixed default Bank Payout % and DSA Payout % so users enter rates manually",
    "Added Select, Edit, Delete & Bulk Delete controls on manual entries (Loan Cases, Expenses, SDSR/NF/PBS, Salaries & Old Balance Adj.)",
    "Upgraded Dashboard P&L Statement with clickable row breakdowns and detailed Staff-wise contribution table",
    "Full Admin/Super Admin edit access across all records, masters, banks, DSAs, and profiles",
]
