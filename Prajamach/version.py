"""Single source of truth for Prajamach Global Solution ERP version & GitHub release metadata."""

APP_VERSION = "2.0.1"
APP_NAME = "Prajamach Global Solution ERP"
GITHUB_REPO = "beyondexcelsolution-web/Projects"
RELEASE_TAG_PREFIX = "prajamach-v"
SETUP_ASSET_NAME = "Prajamach_ERP_Setup.exe"

CURRENT_RELEASE_NOTES = [
    "True Multi-PC Multi-Branch Live Sync: Super Admin creates Branches & Branch Manager Logins on PC #1 -> Branch Managers install Prajamach_ERP_Setup.exe on their own PCs, log in immediately (even if Super Admin PC is OFF), add their own Staff/Bills/Quotations/Expenses, and Super Admin sees every branch live!",
    "Clean Production Login Page: removed all test/quick-fill buttons; unified Username + Password sign-in that auto-detects Super Admin vs Branch Manager and syncs credentials automatically",
    "100% Clean Fresh Start: zero pre-created dummy branches; Super Admin creates real branches with 1-click WhatsApp/Copy sharing of the Branch Manager login & installer link",
    "Race-Free Mobile PWA Relay + Tombstone Sync: mobile staff entries sync safely across both Branch PCs and Super Admin PC with zero duplicates or lost entries, and Super Admin deletions propagate cleanly",
    "Official PRAJAMACH 3D PM Logo, Official Quotation & Tax Invoice PDFs (blank Authorised Signatory), Strict Admin-Only Edit/Select All/Delete, and Offline 30-Day License Activation",
]
