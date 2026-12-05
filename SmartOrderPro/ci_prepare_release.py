import json
import os
import re
from version import APP_VERSION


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

    if os.path.exists("version.json"):
        with open("version.json", "r", encoding="utf-8") as f:
            vdata = json.load(f)
        notes = vdata.get("summary", "") + "\n" + "\n".join(
            f"- [{h.get('badge', 'Update')}] {h.get('title', '')}: {h.get('detail', '')}"
            for h in vdata.get("highlights", [])
        )
        with open("release_notes.txt", "w", encoding="utf-8") as f:
            f.write(notes.strip() + "\n")

    print(f"Prepared installer version & release notes for SmartOrderPro v{APP_VERSION}")


if __name__ == "__main__":
    main()
