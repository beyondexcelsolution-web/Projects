import os
import re
from app.version import APP_VERSION, CURRENT_VERSION_CHANGES


def main():
    iss_path = "installer_script.iss"
    if os.path.exists(iss_path):
        with open(iss_path, "r", encoding="utf-8") as f:
            text = f.read()
        text = re.sub(
            r'#define MyAppVersion "[^"]+"',
            f'#define MyAppVersion "{APP_VERSION} (15-Day Demo)"',
            text,
        )
        with open(iss_path, "w", encoding="utf-8") as f:
            f.write(text)

    notes = "\n".join(f"- {c}" for c in CURRENT_VERSION_CHANGES)
    with open("release_notes.txt", "w", encoding="utf-8") as f:
        f.write(notes + "\n")

    gh_env = os.environ.get("GITHUB_ENV")
    if gh_env:
        with open(gh_env, "a", encoding="utf-8") as f:
            f.write(f"APP_VER={APP_VERSION}\n")

    print(f"Prepared release notes for SmartOrderPro v{APP_VERSION}")


if __name__ == "__main__":
    main()
