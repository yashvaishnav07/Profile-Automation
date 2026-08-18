#!/usr/bin/env python3

import re
from pathlib import Path


# ============================================================
# CONFIG
# ============================================================

PROFILE_ROOT = Path.home() / "ChromeProfiles"

# Put the profile names you want to create here.
PROFILE_NAMES = [
    "31_himanshusen@lumsum.shop",
    "32_hridaychopra@lumsum.shop",
]


# ============================================================
# HELPERS
# ============================================================

def safe_folder_name(name: str) -> str:
    """
    Convert a profile label into the same safe folder naming format
    used by the profile manager / extension installer.
    """
    name = name.strip()
    name = re.sub(r"[^\w\-. ]", "_", name)
    name = re.sub(r"\s+", " ", name)
    return name.strip()


# ============================================================
# CREATE PROFILES
# ============================================================

def create_profiles() -> None:
    PROFILE_ROOT.mkdir(parents=True, exist_ok=True)

    created = 0
    existing = 0
    skipped = 0

    print("=" * 70)
    print("CHROME PROFILE CREATOR")
    print("=" * 70)
    print(f"Profile root: {PROFILE_ROOT}")
    print()

    for name in PROFILE_NAMES:
        folder_name = safe_folder_name(name)

        if not folder_name:
            print(f"[SKIPPED] Invalid profile name: {name!r}")
            skipped += 1
            continue

        profile_path = PROFILE_ROOT / folder_name

        if profile_path.exists():
            print(f"[EXISTS]  {folder_name}")
            existing += 1
            continue

        profile_path.mkdir(parents=True, exist_ok=False)

        print(f"[CREATED] {folder_name}")
        created += 1

    print()
    print("=" * 70)
    print(f"Created : {created}")
    print(f"Existing: {existing}")
    print(f"Skipped : {skipped}")
    print(f"Location: {PROFILE_ROOT}")
    print()
    print("Next step:")
    print("Run 02_install_profile_label_extensions.py for these profiles.")
    print("=" * 70)


if __name__ == "__main__":
    create_profiles()
