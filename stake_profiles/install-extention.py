#!/usr/bin/env python3
"""
Persistent Chrome Profile Labeler installer for Linux / Google Chrome.

Why this version exists:
The Chrome DevTools `Extensions.loadUnpacked` command is useful for a
debugging session, but it is not the mechanism used here for persistent
normal-browser installation.

This installer instead:
  1. Packages ONE Chrome Profile Labeler extension as a signed CRX.
  2. Registers that CRX using Chrome's Linux external-extension preferences.
  3. Opens each selected ~/ChromeProfiles profile normally once.
  4. Configures a different label/badge in each profile's chrome.storage.local.
  5. Closes the temporary setup profile.

Requirements:
  - Linux
  - Google Chrome / Chromium command available
  - sudo access (to write /opt/google/chrome/extensions/)
  - openssl
  - chrome-profile-labeler-persistent.zip beside this script

Before running:
  CLOSE all Chrome profile windows.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import urllib.parse
import zipfile
from pathlib import Path


# ============================================================
# CONFIG
# ============================================================

PROFILE_ROOT = Path.home() / "ChromeProfiles"

PROFILE_NAMES = [
    "31_himanshusen@lumsum.shop",
    "32_hridaychopra@lumsum.shop",
    "33_ishaantalwar@lumsum.shop",
    "34_jairoychowdhury@lumsum.shop",
    "35_jatinacharya@lumsum.shop",
]

SCRIPT_DIR = Path(__file__).resolve().parent

EXTENSION_ZIP = (
    SCRIPT_DIR / "chrome-profile-labeler-persistent.zip"
)

STATE_ROOT = (
    Path.home()
    / ".local"
    / "share"
    / "chrome-profile-labeler-system"
)

SOURCE_DIR = STATE_ROOT / "chrome-profile-labeler"
PEM_FILE = STATE_ROOT / "chrome-profile-labeler.pem"
CRX_FILE = STATE_ROOT / "chrome-profile-labeler.crx"

SYSTEM_EXT_DIR = Path("/opt/google/chrome/extensions")

SETUP_WAIT_SECONDS = 7


# ============================================================
# HELPERS
# ============================================================

def find_chrome() -> str:
    candidates = [
        "google-chrome",
        "google-chrome-stable",
        "chromium",
        "chromium-browser",
    ]

    for name in candidates:
        path = shutil.which(name)
        if path:
            return path

    raise FileNotFoundError(
        "Could not find Google Chrome / Chromium."
    )


CHROME = find_chrome()


def safe_folder_name(name: str) -> str:
    name = name.strip()
    name = re.sub(r"[^\w\-. ]", "_", name)
    name = re.sub(r"\s+", " ", name)
    return name.strip()


def short_badge(label: str) -> str:
    match = re.match(r"\s*(\d{1,4})", label)
    if match:
        return match.group(1)[:4]

    match = re.search(
        r"\b([A-Za-z]{1,3})\s*[-_ ]\s*(\d{1,3})\b",
        label,
    )
    if match:
        return (match.group(1) + match.group(2))[:4].upper()

    parts = re.findall(r"[A-Za-z0-9]+", label)
    if len(parts) >= 2:
        return "".join(p[0] for p in parts[:4]).upper()[:4]
    if parts:
        return parts[0].upper()[:4]
    return "P"


def profile_is_running(profile: Path) -> bool:
    result = subprocess.run(
        ["ps", "-eo", "args="],
        capture_output=True,
        text=True,
        check=False,
    )

    expected = f"--user-data-dir={profile}"

    return any(
        expected in line
        for line in result.stdout.splitlines()
    )


def ensure_command(name: str) -> None:
    if not shutil.which(name):
        raise RuntimeError(
            f"Required command not found: {name}"
        )


# ============================================================
# EXTENSION SOURCE / CRX PACKAGING
# ============================================================

def extract_source() -> None:
    if not EXTENSION_ZIP.exists():
        raise FileNotFoundError(
            f"Missing extension ZIP: {EXTENSION_ZIP}\n"
            "Keep it beside this installer."
        )

    if SOURCE_DIR.exists():
        shutil.rmtree(SOURCE_DIR)

    SOURCE_DIR.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(EXTENSION_ZIP, "r") as archive:
        prefix = "chrome-profile-labeler/"

        for info in archive.infolist():
            name = info.filename

            if not name.startswith(prefix):
                continue

            relative = name[len(prefix):]

            if not relative:
                continue

            destination = (SOURCE_DIR / relative).resolve()

            if SOURCE_DIR.resolve() not in destination.parents:
                raise RuntimeError(
                    f"Unsafe ZIP entry: {name}"
                )

            if info.is_dir():
                destination.mkdir(
                    parents=True,
                    exist_ok=True,
                )
            else:
                destination.parent.mkdir(
                    parents=True,
                    exist_ok=True,
                )
                destination.write_bytes(
                    archive.read(info)
                )


def package_extension() -> str:
    """
    Package the extension with a persistent PEM key.

    Chrome creates SOURCE_DIR.crx and, on first packaging,
    SOURCE_DIR.pem. We move/use those as our persistent CRX/key.
    """
    STATE_ROOT.mkdir(parents=True, exist_ok=True)

    generated_crx = SOURCE_DIR.with_suffix(".crx")
    generated_pem = SOURCE_DIR.with_suffix(".pem")

    generated_crx.unlink(missing_ok=True)

    command = [
        CHROME,
        f"--pack-extension={SOURCE_DIR}",
    ]

    if PEM_FILE.exists():
        command.append(
            f"--pack-extension-key={PEM_FILE}"
        )

    print("Packaging extension...")

    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        check=False,
    )

    if result.returncode != 0:
        raise RuntimeError(
            "Chrome failed to package the extension.\n\n"
            f"stdout:\n{result.stdout}\n\n"
            f"stderr:\n{result.stderr}"
        )

    if not generated_crx.exists():
        raise RuntimeError(
            f"Chrome did not create expected CRX: {generated_crx}"
        )

    shutil.move(
        str(generated_crx),
        str(CRX_FILE),
    )

    if not PEM_FILE.exists():
        if not generated_pem.exists():
            raise RuntimeError(
                "Chrome created the CRX but no private key (.pem)."
            )

        shutil.move(
            str(generated_pem),
            str(PEM_FILE),
        )

    manifest = json.loads(
        (SOURCE_DIR / "manifest.json").read_text(
            encoding="utf-8"
        )
    )

    version = str(manifest["version"])

    print(f"CRX created : {CRX_FILE}")
    print(f"Private key : {PEM_FILE}")
    print(f"Version     : {version}")

    return version


def extension_id_from_pem() -> str:
    """
    Chrome extension ID:
      SHA-256(public-key-DER), first 16 bytes,
      each hex nibble mapped 0..f -> a..p.
    """
    ensure_command("openssl")

    result = subprocess.run(
        [
            "openssl",
            "pkey",
            "-in",
            str(PEM_FILE),
            "-pubout",
            "-outform",
            "DER",
        ],
        capture_output=True,
        check=False,
    )

    if result.returncode != 0:
        raise RuntimeError(
            "Could not extract public key from PEM:\n"
            + result.stderr.decode(
                "utf-8",
                errors="replace",
            )
        )

    digest = hashlib.sha256(
        result.stdout
    ).digest()[:16]

    alphabet = "abcdefghijklmnop"

    return "".join(
        alphabet[nibble]
        for byte in digest
        for nibble in (
            byte >> 4,
            byte & 0x0F,
        )
    )


# ============================================================
# SYSTEM REGISTRATION
# ============================================================

def install_external_preference(
    extension_id: str,
    version: str,
) -> None:
    """
    Register the CRX using Chrome's Linux external-extension preference file.

    Chrome reads:
        /opt/google/chrome/extensions/<extension-id>.json
    """
    ensure_command("sudo")

    temp_json = (
        STATE_ROOT
        / f"{extension_id}.json"
    )

    temp_json.write_text(
        json.dumps(
            {
                "external_crx": str(
                    SYSTEM_EXT_DIR
                    / "chrome-profile-labeler.crx"
                ),
                "external_version": version,
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    print()
    print("Installing system external-extension registration.")
    print("sudo may ask for your Linux password.")

    subprocess.run(
        [
            "sudo",
            "mkdir",
            "-p",
            str(SYSTEM_EXT_DIR),
        ],
        check=True,
    )

    subprocess.run(
        [
            "sudo",
            "install",
            "-m",
            "0644",
            str(CRX_FILE),
            str(
                SYSTEM_EXT_DIR
                / "chrome-profile-labeler.crx"
            ),
        ],
        check=True,
    )

    subprocess.run(
        [
            "sudo",
            "install",
            "-m",
            "0644",
            str(temp_json),
            str(
                SYSTEM_EXT_DIR
                / f"{extension_id}.json"
            ),
        ],
        check=True,
    )

    print(
        "Registered preference: "
        f"{SYSTEM_EXT_DIR / f'{extension_id}.json'}"
    )


# ============================================================
# PROFILE CONFIGURATION
# ============================================================

def stop_profile_processes(profile: Path) -> None:
    """
    Stop only Chrome processes that contain this exact user-data-dir.
    """
    pattern = f"--user-data-dir={profile}"

    subprocess.run(
        [
            "pkill",
            "-TERM",
            "-f",
            "--",
            pattern,
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )

    deadline = time.time() + 5

    while time.time() < deadline:
        if not profile_is_running(profile):
            return
        time.sleep(0.2)

    subprocess.run(
        [
            "pkill",
            "-KILL",
            "-f",
            "--",
            pattern,
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )


def configure_profile(
    raw_name: str,
    extension_id: str,
) -> bool:
    folder_name = safe_folder_name(raw_name)
    profile = PROFILE_ROOT / folder_name

    print()
    print("-" * 72)
    print(f"PROFILE : {raw_name}")
    print(f"FOLDER  : {profile}")

    if not profile.exists():
        print("[FAILED] Profile directory does not exist.")
        return False

    if profile_is_running(profile):
        print("[FAILED] Profile is already running.")
        print("         Close it first and rerun the installer.")
        return False

    badge = short_badge(raw_name)

    query = urllib.parse.urlencode(
        {
            "label": raw_name,
            "badge": badge,
        }
    )

    setup_url = (
        f"chrome-extension://{extension_id}"
        f"/setup.html?{query}"
    )

    print(f"BADGE   : {badge}")
    print("Launching Chrome normally for setup...")

    process = subprocess.Popen(
        [
            CHROME,
            f"--user-data-dir={profile}",
            "--no-first-run",
            "--no-default-browser-check",
            setup_url,
        ],
        start_new_session=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    # Chrome installs the external extension during startup.
    # setup.html then writes the per-profile label to chrome.storage.local.
    time.sleep(SETUP_WAIT_SECONDS)

    if process.poll() is None or profile_is_running(profile):
        stop_profile_processes(profile)

    marker = profile / ".chrome_profile_labeler_external.json"

    marker.write_text(
        json.dumps(
            {
                "extension_id": extension_id,
                "profile_label": raw_name,
                "badge": badge,
                "setup_url": setup_url,
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    print("[OK] Setup launch finished.")
    return True


# ============================================================
# MAIN
# ============================================================

def main() -> int:
    print("=" * 72)
    print("PERSISTENT CHROME PROFILE LABELER INSTALLER")
    print("=" * 72)
    print(f"Chrome       : {CHROME}")
    print(f"Profiles     : {PROFILE_ROOT}")
    print(f"Extension ZIP: {EXTENSION_ZIP}")
    print()
    print("IMPORTANT: Close ALL Chrome windows before continuing.")
    print()

    running = []

    for name in PROFILE_NAMES:
        folder = PROFILE_ROOT / safe_folder_name(name)
        if folder.exists() and profile_is_running(folder):
            running.append(folder)

    if running:
        print("These profiles are currently running:")
        for profile in running:
            print(f"  - {profile}")
        print()
        print("Stop them first, then run this installer again.")
        return 1

    try:
        extract_source()
        version = package_extension()
        extension_id = extension_id_from_pem()

        print(f"Extension ID: {extension_id}")

        install_external_preference(
            extension_id,
            version,
        )

    except Exception as error:
        print()
        print(f"[FAILED] {error}")
        return 1

    print()
    print(
        "System registration is complete. "
        "Now configuring each Chrome profile."
    )

    successful = 0
    failed = 0

    for name in PROFILE_NAMES:
        try:
            if configure_profile(
                name,
                extension_id,
            ):
                successful += 1
            else:
                failed += 1
        except Exception as error:
            print(f"[FAILED] {error}")
            failed += 1

    print()
    print("=" * 72)
    print("FINISHED")
    print("=" * 72)
    print(f"Configured: {successful}")
    print(f"Failed    : {failed}")
    print(f"Extension ID: {extension_id}")
    print()
    print("Now open a profile with 03_chrome_profile_manager.py")
    print("and visit chrome://extensions.")
    print()
    print("You should see: Chrome Profile Labeler")
    print()
    print(
        "If the extension was previously manually removed in Chrome, "
        "Chrome can blocklist an external extension for that profile. "
        "In that case reinstall it once through chrome://extensions."
    )

    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
