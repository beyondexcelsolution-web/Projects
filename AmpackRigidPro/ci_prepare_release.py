import os
import re
from version import APP_VERSION, CURRENT_VERSION_CHANGES


def main():
    iss_path = "installer.iss"
    with open(iss_path, "r", encoding="utf-8") as f:
        text = f.read()

    text = re.sub(
        r'#define MyAppVersion "[^"]+"',
        f'#define MyAppVersion "{APP_VERSION}"',
        text,
    )
    parts = [int(p) for p in APP_VERSION.split(".") if p.isdigit()]
    while len(parts) < 4:
        parts.append(0)
    v4 = ".".join(str(x) for x in parts[:4])
    text = re.sub(r'VersionInfoVersion=[0-9.]+', f'VersionInfoVersion={v4}', text)
    with open(iss_path, "w", encoding="utf-8") as f:
        f.write(text)

    if os.path.exists("version_info.txt"):
        with open("version_info.txt", "r", encoding="utf-8") as vf:
            vt = vf.read()
        vtuple = f"({parts[0]}, {parts[1]}, {parts[2]}, {parts[3]})"
        vt = re.sub(r"filevers=\([^)]+\)", f"filevers={vtuple}", vt)
        vt = re.sub(r"prodvers=\([^)]+\)", f"prodvers={vtuple}", vt)
        vt = re.sub(r"StringStruct\('FileVersion',\s*'[^']+'\)", f"StringStruct('FileVersion', '{v4}')", vt)
        vt = re.sub(r"StringStruct\('ProductVersion',\s*'[^']+'\)", f"StringStruct('ProductVersion', '{v4}')", vt)
        with open("version_info.txt", "w", encoding="utf-8") as vf:
            vf.write(vt)

    notes = "\n".join(f"- {c}" for c in CURRENT_VERSION_CHANGES)
    with open("release_notes.txt", "w", encoding="utf-8") as f:
        f.write(notes + "\n")

    gh_env = os.environ.get("GITHUB_ENV")
    if gh_env:
        with open(gh_env, "a", encoding="utf-8") as f:
            f.write(f"APP_VER={APP_VERSION}\n")

    print(f"Prepared release notes & installer version for Ampack Rigid Pro v{APP_VERSION}")


if __name__ == "__main__":
    main()
