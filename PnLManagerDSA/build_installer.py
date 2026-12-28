import os
import re
import json
import hashlib
import subprocess
import sys
from build_exe import create_clean_seed_snapshot, create_ico
from version import APP_VERSION, RELEASE_DATE, CHANGELOG, INSTALLER_URL

BASE = os.path.dirname(os.path.abspath(__file__))


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def sync_nsi_version():
    nsi_path = os.path.join(BASE, "installer.nsi")
    with open(nsi_path, "r", encoding="utf-8") as f:
        txt = f.read()
    txt = re.sub(r'!define APP_VERSION "[^"]+"', f'!define APP_VERSION "{APP_VERSION}"', txt)
    with open(nsi_path, "w", encoding="utf-8") as f:
        f.write(txt)


def main():
    create_clean_seed_snapshot()
    ico_path = os.path.join(BASE, "static", "icons", "app.ico")
    create_ico(ico_path)
    sync_nsi_version()

    out_dir = os.path.join(BASE, "installer_out")
    os.makedirs(out_dir, exist_ok=True)

    # 1. Build slim, instant-start --onedir bundle
    pyi_cmd = [
        sys.executable, "-m", "PyInstaller",
        "--onedir",
        "--clean",
        "--noconfirm",
        "--name", "PnL_Manager",
        "--icon", ico_path,
        "--add-data", f"{os.path.join(BASE, 'templates')};templates",
        "--add-data", f"{os.path.join(BASE, 'static')};static",
        "--add-data", f"{os.path.join(BASE, 'data', 'seed_demo.db')};data",
        "--add-data", f"{os.path.join(BASE, 'data', 'Oct26_PL.xlsm')};data",
        "--hidden-import", "werkzeug.security",
        "--hidden-import", "openpyxl.cell._writer",
        "--hidden-import", "sqlite3",
        "--hidden-import", "jinja2.ext",
        "--exclude-module", "numpy",
        "--exclude-module", "PIL",
        "--exclude-module", "lxml",
        "--exclude-module", "pandas",
        "--exclude-module", "scipy",
        "--exclude-module", "matplotlib",
        "--exclude-module", "tkinter",
        "--exclude-module", "PyQt5",
        "--exclude-module", "PySide6",
        os.path.join(BASE, "launcher.py"),
    ]
    print(f"=== Step 1: Building PnL_Manager v{APP_VERSION} bundle ===")
    subprocess.check_call(pyi_cmd, cwd=BASE)

    # 2. Compile NSIS Setup Installer (fixed filename so updates overwrite same app)
    print("\n=== Step 2: Compiling NSIS Windows Setup Installer ===")
    subprocess.check_call(["makensis", os.path.join(BASE, "installer.nsi")], cwd=BASE)

    out_setup = os.path.join(out_dir, "PnL_Manager_Setup.exe")
    # Also save a clearly versioned copy so sharing on WhatsApp/Email never collides with an old Downloads file!
    versioned_setup = os.path.join(out_dir, f"PnL_Manager_Setup_v{APP_VERSION}.exe")
    import shutil as _shutil
    _shutil.copy2(out_setup, versioned_setup)
    size_mb = round(os.path.getsize(out_setup) / (1024 * 1024), 2)
    digest = sha256_file(out_setup)

    # 3. Generate clean update_manifest.json for the in-app Updates page
    manifest = {
        "version": APP_VERSION,
        "release_date": RELEASE_DATE,
        "download_url": INSTALLER_URL,
        "sha256": digest,
        "size_mb": size_mb,
        "changes": CHANGELOG,
    }
    manifest_path = os.path.join(out_dir, "update_manifest.json")
    with open(manifest_path, "w", encoding="utf-8") as mf:
        json.dump(manifest, mf, indent=2)

    print(f"\nINSTALLER BUILD SUCCESS: {out_setup} ({size_mb:.2f} MB)")
    print(f"MANIFEST WRITTEN       : {manifest_path}")
    print(f"SHA-256                : {digest}")


if __name__ == "__main__":
    main()
