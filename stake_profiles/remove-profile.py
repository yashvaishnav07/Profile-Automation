#!/usr/bin/env python3

"""
Remove selected local Chrome profiles created by the profile system.

What this script removes for each selected profile:
1. The Chrome user-data directory under ~/ChromeProfiles
2. The generated Profile Label extension for that profile
3. The profile's virtual-folder assignment from .profile_manager.json

Safety:
- DRY_RUN is True by default.
- Running profiles are skipped.
- By default the Chrome profile folder is moved to the Linux Trash using `gio trash`
  instead of being permanently deleted.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path


# ============================================================
# CONFIG
# ============================================================

PROFILE_ROOT = Path.home() / "ChromeProfiles"

STATE_FILE = PROFILE_ROOT / ".profile_manager.json"

EXTENSION_ROOT = (
    Path.home()
    / ".local"
    / "share"
    / "chrome-profile-labeler-generated"
)

# Put the profiles you want to remove here.
PROFILE_NAMES = [
    "31_himanshusen@lumsum.shop",
    "32_hridaychopra@lumsum.shop",
    "33_ishaantalwar@lumsum.shop",
    "34_jairoychowdhury@lumsum.shop",
    "35_jatinacharya@lumsum.shop",
]

# IMPORTANT:
# Run once with DRY_RUN = True.
# Check the output.
# Then change to False when you are sure.
DRY_RUN = True

# Safer option:
# True  -> move profile + generated extension to Linux Trash
# False -> permanently delete them with shutil.rmtree()
USE_TRASH = True


# ============================================================
# HELPERS
# ============================================================

def safe_folder_name(name: str) -> str:
    name = name.strip()
    name = re.sub(r"[^\w\-. ]", "_", name)
    name = re.sub(r"\s+", " ", name)
    return name.strip()


def slugify(value: str) -> str:
    value = re.sub(r"[^A-Za-z0-9._-]+", "-", value).strip("-._")
    return value[:80] or "profile"


def extension_dir_for_profile(profile: Path) -> Path:
    identity = hashlib.sha1(
        str(profile.resolve()).encode("utf-8")
    ).hexdigest()[:10]

    return EXTENSION_ROOT / (
        f"{slugify(profile.name)}-{identity}"
    )


def profile_is_running(profile: Path) -> bool:
    """
    Check whether Chrome currently has a process using this --user-data-dir.
    """
    try:
        result = subprocess.run(
            ["ps", "-eo", "args="],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return False

    expected = f"--user-data-dir={profile}"

    for line in result.stdout.splitlines():
        if expected in line:
            return True

    return False


def load_manager_state() -> dict:
    default = {
        "folders": [],
        "assignments": {},
    }

    if not STATE_FILE.exists():
        return default

    try:
        data = json.loads(
            STATE_FILE.read_text(encoding="utf-8")
        )

        data.setdefault("folders", [])
        data.setdefault("assignments", {})

        return data

    except Exception:
        return default


def save_manager_state(state: dict) -> None:
    PROFILE_ROOT.mkdir(parents=True, exist_ok=True)

    temp_file = STATE_FILE.with_suffix(".tmp")

    temp_file.write_text(
        json.dumps(
            state,
            indent=4,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    temp_file.replace(STATE_FILE)


def trash_path(path: Path) -> bool:
    """
    Move a file/folder to the desktop Trash.

    Returns True if successful.
    """
    gio = shutil.which("gio")

    if gio:
        result = subprocess.run(
            [gio, "trash", str(path)],
            check=False,
        )

        return result.returncode == 0

    trash_put = shutil.which("trash-put")

    if trash_put:
        result = subprocess.run(
            [trash_put, str(path)],
            check=False,
        )

        return result.returncode == 0

    return False


def remove_path(path: Path) -> bool:
    if not path.exists():
        return True

    if DRY_RUN:
        action = "TRASH" if USE_TRASH else "DELETE"
        print(f"    [DRY RUN] Would {action}: {path}")
        return True

    if USE_TRASH:
        if trash_path(path):
            print(f"    [TRASHED] {path}")
            return True

        print(
            "    [FAILED] Could not move to Trash. "
            "Install `gio`/GLib tools or set USE_TRASH = False."
        )
        return False

    # Permanent deletion
    try:
        if path.is_dir():
            shutil.rmtree(path)
        else:
            path.unlink()

        print(f"    [DELETED] {path}")
        return True

    except Exception as error:
        print(f"    [FAILED] {path}: {error}")
        return False


# ============================================================
# REMOVE
# ============================================================

def remove_profiles() -> None:
    state = load_manager_state()

    removed_assignments = 0
    removed_profiles = 0
    skipped_running = 0
    missing = 0
    failed = 0

    print("=" * 72)
    print("CHROME PROFILE REMOVER")
    print("=" * 72)
    print(f"Profile root : {PROFILE_ROOT}")
    print(f"Dry run      : {DRY_RUN}")
    print(f"Use Trash    : {USE_TRASH}")
    print()

    if DRY_RUN:
        print(
            "Nothing will actually be removed because DRY_RUN = True."
        )
        print(
            "After checking the output, change DRY_RUN to False."
        )
        print()

    for raw_name in PROFILE_NAMES:
        folder_name = safe_folder_name(raw_name)

        if not folder_name:
            print(f"[SKIPPED] Invalid name: {raw_name!r}")
            failed += 1
            continue

        profile = PROFILE_ROOT / folder_name
        extension_dir = extension_dir_for_profile(profile)

        print("-" * 72)
        print(f"PROFILE: {folder_name}")

        if profile.exists() and profile_is_running(profile):
            print("    [SKIPPED] Profile is currently running.")
            print("    Stop it in the profile manager first.")
            skipped_running += 1
            continue

        if not profile.exists():
            print(f"    [MISSING] Profile folder: {profile}")
            missing += 1
        else:
            if remove_path(profile):
                removed_profiles += 1
            else:
                failed += 1
                continue

        # Remove generated extension for this profile.
        if extension_dir.exists():
            remove_path(extension_dir)
        else:
            print(
                f"    [INFO] No generated extension found: {extension_dir}"
            )

        # Remove manager virtual-folder assignment.
        if folder_name in state.get("assignments", {}):
            old_folder = state["assignments"].get(folder_name)

            if DRY_RUN:
                print(
                    f"    [DRY RUN] Would remove manager assignment: "
                    f"{folder_name} -> {old_folder}"
                )
            else:
                state["assignments"].pop(folder_name, None)
                print(
                    f"    [STATE] Removed manager assignment: "
                    f"{folder_name} -> {old_folder}"
                )

            removed_assignments += 1

    if not DRY_RUN:
        save_manager_state(state)

    print()
    print("=" * 72)
    print("FINISHED")
    print("=" * 72)
    print(f"Profiles processed/removed : {removed_profiles}")
    print(f"Assignments cleaned        : {removed_assignments}")
    print(f"Running profiles skipped   : {skipped_running}")
    print(f"Missing profile folders    : {missing}")
    print(f"Failures                   : {failed}")
    print()

    if DRY_RUN:
        print(
            "Review the paths above. If everything is correct, "
            "set DRY_RUN = False and run the script again."
        )
    elif USE_TRASH:
        print(
            "Removed profile data was moved to your Linux Trash "
            "when possible, so it can be restored from there."
        )
    else:
        print(
            "Permanent deletion mode was used."
        )


if __name__ == "__main__":
    remove_profiles()
