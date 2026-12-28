"""
1-Click Release & Push Script for P&L Manager DSA:
1. Updates C:\\Pramod\\Projects\\PnLManagerDSA with latest source code
2. Copies built PnL_Manager_Setup.exe & update_manifest.json into installer_output/
3. Ensures Projects/.gitignore allows our installer & manifest
4. Commits & pushes to GitHub (beyondexcelsolution-web/Projects main)
   so all client installations see the new update immediately on their Updates page!
"""
import os
import shutil
import subprocess
import sys
from version import APP_VERSION, PROJECT_FOLDER

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECTS_REPO = r"C:\Pramod\Projects"
DEST_DIR = os.path.join(PROJECTS_REPO, PROJECT_FOLDER)

COPY_FILES = [
    "app.py",
    "db.py",
    "pnl_engine.py",
    "excel_export.py",
    "seed_data.py",
    "launcher.py",
    "version.py",
    "updater.py",
    "build_exe.py",
    "build_installer.py",
    "publish_update.py",
    "installer.nsi",
    "test_app.py",
    "requirements.txt",
    "run.bat",
    "start.bat",
    "CLIENT_TESTING_GUIDE.txt",
]

COPY_DIRS = ["templates", "static", "data"]


def ensure_gitignore():
    gi = os.path.join(PROJECTS_REPO, ".gitignore")
    with open(gi, "r", encoding="utf-8") as f:
        lines = f.read().splitlines()
    needed = [
        f"!{PROJECT_FOLDER}/installer_output/PnL_Manager_Setup.exe",
        f"!{PROJECT_FOLDER}/installer_output/update_manifest.json",
    ]
    changed = False
    for n in needed:
        if n not in lines:
            # Insert right after installer_output/*
            idx = next((i + 1 for i, l in enumerate(lines) if l.strip() == "installer_output/*"), len(lines))
            lines.insert(idx, n)
            changed = True
    if changed:
        with open(gi, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        print("Updated Projects/.gitignore for PnLManagerDSA installer_output/")


def sync_to_projects():
    os.makedirs(DEST_DIR, exist_ok=True)
    for fn in COPY_FILES:
        src = os.path.join(SRC_DIR, fn)
        if os.path.exists(src):
            shutil.copy2(src, os.path.join(DEST_DIR, fn))
    for d in COPY_DIRS:
        src = os.path.join(SRC_DIR, d)
        dst = os.path.join(DEST_DIR, d)
        if os.path.exists(dst):
            shutil.rmtree(dst)
        if os.path.exists(src):
            shutil.copytree(src, dst)

    # Copy built installer & manifest into installer_output/
    out_dst = os.path.join(DEST_DIR, "installer_output")
    os.makedirs(out_dst, exist_ok=True)
    for fn in ("PnL_Manager_Setup.exe", "update_manifest.json"):
        src = os.path.join(SRC_DIR, "installer_out", fn)
        if not os.path.exists(src):
            raise FileNotFoundError(f"Missing built artifact: {src}. Run build_installer.py first!")
        shutil.copy2(src, os.path.join(out_dst, fn))
    print(f"Synced {PROJECT_FOLDER} v{APP_VERSION} into {DEST_DIR}")


def git_push():
    ensure_gitignore()
    subprocess.check_call(["git", "add", ".gitignore", PROJECT_FOLDER], cwd=PROJECTS_REPO)
    status = subprocess.check_output(["git", "status", "--porcelain", ".gitignore", PROJECT_FOLDER], cwd=PROJECTS_REPO, text=True).strip()
    if not status:
        print("No git changes to commit.")
        return
    msg = f"PnLManagerDSA v{APP_VERSION}: Full P&L Suite + In-App Auto-Updater & Safe DB Backup"
    subprocess.check_call(["git", "commit", "-m", msg], cwd=PROJECTS_REPO)
    subprocess.check_call(["git", "pull", "--rebase", "--autostash", "origin", "main"], cwd=PROJECTS_REPO)
    subprocess.check_call(["git", "push", "origin", "main"], cwd=PROJECTS_REPO)
    print(f"\nPUSHED TO GITHUB SUCCESSFULLY: {PROJECT_FOLDER} v{APP_VERSION}")


if __name__ == "__main__":
    if "--build" in sys.argv:
        subprocess.check_call([sys.executable, os.path.join(SRC_DIR, "build_installer.py")], cwd=SRC_DIR)
    sync_to_projects()
    git_push()
