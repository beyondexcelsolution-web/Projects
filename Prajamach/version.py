"""Single source of truth for Prajamach Global Solution ERP version & GitHub release metadata."""

APP_VERSION = "1.2.4"
APP_NAME = "Prajamach Global Solution ERP"
GITHUB_REPO = "beyondexcelsolution-web/Projects"
RELEASE_TAG_PREFIX = "prajamach-v"
SETUP_ASSET_NAME = "Prajamach_ERP_Setup.exe"

CURRENT_RELEASE_NOTES = [
    "Fixed Software Updates & Mobile Relay SSL certificate handling on Windows PCs (updates now check, download & install reliably even with clock drift or local SSL store mismatch)",
    "Increased GitHub Releases lookup limit to 100 so Prajamach updates are always detected immediately",
    "Official PRAJAMACH 3D PM Logo everywhere (Quotation & Tax Invoice PDFs, ERP, Tray, Desktop Shortcut & Installer) + blank Authorised Signatory area",
    "Clean commercial UI with 30-Day Access Validity & Instant Offline Activation Key on the last sidebar page (License & Activation)",
    "Strict Admin-Only (Super Admin) Edit, Select All, Bulk Delete & Single Delete across every ERP module",
]
