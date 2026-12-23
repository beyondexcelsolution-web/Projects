import json
import os
import shutil

from version import APP_SLUG, APP_VERSION, REPO_SUBFOLDER

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECTS_REPO_DIR = r"C:\Users\pramo\PycharmProjects\Projects"
TARGET_DIR = os.path.join(PROJECTS_REPO_DIR, *REPO_SUBFOLDER.split("/"))

SETUP_FILENAME = f"{APP_SLUG}_Setup_v{APP_VERSION}.exe"
SETUP_PATH = os.path.join(SRC_DIR, "installer_output", SETUP_FILENAME)
VERSION_JSON_PATH = os.path.join(SRC_DIR, "version.json")


def sync_to_projects_repo():
    if not os.path.exists(SETUP_PATH):
        raise FileNotFoundError(f"Setup exe not found: {SETUP_PATH}")

    size_bytes = os.path.getsize(SETUP_PATH)
    size_mb = f"{size_bytes / (1024 * 1024):.1f} MB"

    with open(VERSION_JSON_PATH, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    manifest["filesize_bytes"] = size_bytes
    manifest["filesize_mb"] = size_mb
    with open(VERSION_JSON_PATH, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)
        f.write("\n")

    os.makedirs(TARGET_DIR, exist_ok=True)
    os.makedirs(os.path.join(TARGET_DIR, "installer_output"), exist_ok=True)

    # Copy clean source files & folders into Projects\BricksManagement\Rajaven16699
    files_to_copy = [
        "app.py",
        "app_icon.ico",
        "BricksPlantManager.spec",
        "create_icon.py",
        "database.py",
        "deploy-firebase.bat",
        "deploy-firebase.ps1",
        "exports.py",
        "firebase_sync.py",
        "folder_sync.py",
        "installer.iss",
        "prepare_release.py",
        "README.md",
        "requirements.txt",
        "run.bat",
        "run.py",
        "share_tunnel.py",
        "trial_manager.py",
        "updater.py",
        "version.json",
        "version.py",
    ]
    for fn in files_to_copy:
        src = os.path.join(SRC_DIR, fn)
        if os.path.exists(src):
            shutil.copy2(src, os.path.join(TARGET_DIR, fn))

    for folder in ("static", "templates", "employee_pwa"):
        src_dir = os.path.join(SRC_DIR, folder)
        dst_dir = os.path.join(TARGET_DIR, folder)
        if os.path.exists(dst_dir):
            shutil.rmtree(dst_dir)
        shutil.copytree(src_dir, dst_dir)

    shutil.copy2(SETUP_PATH, os.path.join(TARGET_DIR, "installer_output", SETUP_FILENAME))
    print(f"Synced to {TARGET_DIR}")
    print(f"Setup size: {size_bytes} bytes ({size_mb})")


if __name__ == "__main__":
    sync_to_projects_repo()
