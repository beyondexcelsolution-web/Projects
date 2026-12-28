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
    # Remove older versioned setup files from installer_out/ so only the latest verified installer remains
    import shutil as _shutil
    for fn in os.listdir(out_dir):
        if fn.startswith("PnL_Manager_Setup_v") and fn.endswith(".exe"):
            try:
                os.remove(os.path.join(out_dir, fn))
            except Exception:
                pass
    versioned_setup = os.path.join(out_dir, f"PnL_Manager_Setup_v{APP_VERSION}.exe")
    _shutil.copy2(out_setup, versioned_setup)
    size_mb = round(os.path.getsize(out_setup) / (1024 * 1024), 2)
    digest = sha256_file(out_setup)

    # 3. Automatic End-to-End Verification of the ACTUAL compiled Setup.exe installer!
    verify_built_installer(out_setup)

    # 4. Generate clean update_manifest.json for the in-app Updates page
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

    print(f"\nINSTALLER BUILD & REAL-INSTALL VERIFICATION PASSED!")
    print(f"VERSIONED SETUP        : {versioned_setup} ({size_mb:.2f} MB)")
    print(f"OTA SETUP              : {out_setup} ({size_mb:.2f} MB)")
    print(f"MANIFEST WRITTEN       : {manifest_path}")
    print(f"SHA-256                : {digest}")


def verify_built_installer(setup_exe_path):
    """Installs the actual Setup.exe into a clean temp dir, runs the installed exe, and verifies version + UI + features."""
    import tempfile
    import time
    import shutil
    import urllib.request

    print("\n=== Step 3: Real Windows Silent-Install & Live Verification ===")
    tmp_dir = tempfile.mkdtemp(prefix="pnl_verify_install_")
    proc = None
    try:
        with open(os.path.join(tmp_dir, ".verify_only"), "w") as mf:
            mf.write("1")
        # Silent NSIS install into isolated temp directory (never touches user's real install)
        subprocess.check_call([setup_exe_path, "/S", f"/D={tmp_dir}"])
        installed_exe = os.path.join(tmp_dir, "PnL_Manager.exe")
        if not os.path.exists(installed_exe):
            raise RuntimeError(f"Installed exe missing after silent install: {installed_exe}")

        env = os.environ.copy()
        env["NO_BROWSER"] = "1"
        env["PORT"] = "5063"
        proc = subprocess.Popen([installed_exe], cwd=tmp_dir, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

        # Wait up to 12 seconds for installed server to come online
        ver_data = None
        for _ in range(24):
            time.sleep(0.5)
            try:
                with urllib.request.urlopen("http://127.0.0.1:5063/api/version", timeout=1) as r:
                    ver_data = json.loads(r.read().decode("utf-8"))
                    break
            except Exception:
                continue

        if not ver_data or ver_data.get("version") != APP_VERSION:
            raise RuntimeError(f"Installed exe version mismatch! Expected {APP_VERSION}, got {ver_data}")

        with urllib.request.urlopen("http://127.0.0.1:5063/", timeout=3) as r:
            html = r.read().decode("utf-8", errors="ignore")
            cache_hdr = r.headers.get("Cache-Control", "")
        with urllib.request.urlopen(f"http://127.0.0.1:5063/static/js/app.js?v={APP_VERSION}", timeout=3) as r:
            js_txt = r.read().decode("utf-8", errors="ignore")

        checks = {
            "API Version matches": ver_data.get("version") == APP_VERSION,
            "No-Cache Header active": "no-store" in cache_hdr,
            "HTML has versioned JS": f"app.js?v={APP_VERSION}" in html,
            "HTML has Updates page": "navUpdates" in html,
            "HTML has SDSR / NF / PBS": "SDSR / NF / PBS" in html,
            "JS has Excel row-grid (NF green)": "excel-hdr-green" in js_txt,
            "JS has Paid & Locked": "Paid &amp; Locked" in js_txt,
            "JS has Salary x Multiple & Incentive Split": "Incentive Split (Admin Decides Manager vs Company Share)" in js_txt,
            "JS has renderUpdates": "async function renderUpdates" in js_txt,
        }
        failed = [k for k, ok in checks.items() if not ok]
        for k, ok in checks.items():
            print(f"  [{'PASS' if ok else 'FAIL'}] {k}")
        if failed:
            raise RuntimeError(f"Installer verification failed on: {failed}")
    finally:
        if proc:
            proc.terminate()
            try:
                proc.wait(timeout=4)
            except Exception:
                proc.kill()
        time.sleep(0.6)
        shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    main()
