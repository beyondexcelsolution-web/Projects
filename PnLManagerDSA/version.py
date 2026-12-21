APP_NAME = "P&L Manager"
APP_VERSION = "2.2.0"
RELEASE_DATE = "2026-12-21"

GITHUB_REPO = "beyondexcelsolution-web/Projects"
GITHUB_BRANCH = "main"
PROJECT_FOLDER = "PnLManagerDSA"

MANIFEST_URL = f"https://raw.githubusercontent.com/{GITHUB_REPO}/{GITHUB_BRANCH}/{PROJECT_FOLDER}/installer_output/update_manifest.json"
MANIFEST_CDN_URL = f"https://cdn.jsdelivr.net/gh/{GITHUB_REPO}@{GITHUB_BRANCH}/{PROJECT_FOLDER}/installer_output/update_manifest.json"
INSTALLER_URL = f"https://raw.githubusercontent.com/{GITHUB_REPO}/{GITHUB_BRANCH}/{PROJECT_FOLDER}/installer_output/PnL_Manager_Setup.exe"

# Simple bullet list shown on the in-app Updates page
CHANGELOG = [
    "90% Manager/DSA Payout Pool & Mandatory 10% Company Profit P&L calculation",
    "TDS updated from 7% to 10% across Adjustments, SDSR, PBS, NF & Clash Cases",
    "Separate Employee Salary & Salary Justification columns with mandatory Super Admin approval",
    "Salary Justification Month & Old Balance Adjustments Month added directly in P&L",
    "Monthly Branch Expenses (Rent, Travel, Rent Advance, Office, Others) with Month & Manager allotment",
    "Month-wise P&L switcher & direct entry buttons added on Dashboard for all users",
    "DSA Payment tracking (Paid Status, UTR Number, Payment Date & Paid Amount)",
    "Manager-wise & Month-wise Reports + Complete Who/When Audit Tracking",
    "In-app 1-click Update with automatic database backup & safe overwrite",
]
