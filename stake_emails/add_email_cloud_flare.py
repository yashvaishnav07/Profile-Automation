#!/usr/bin/env python3
"""
Bulk-create Cloudflare Email Routing rules from a CSV.

This version intentionally DOES NOT call the account-level
/email/routing/addresses API.

Before running with DRY_RUN=False, manually add and verify the destination:
    Cloudflare dashboard
    -> Compute
    -> Email Service
    -> Email Routing
    -> Destination Addresses

Required token permissions:

Zone:
    Email Routing Rules -> Edit
    Zone                 -> Read
    Zone Settings        -> Read

Zone Resources:
    Include -> Specific zone -> lumsum.shop
"""

import csv
import os
import sys
import time

import requests


# ── CONFIG ────────────────────────────────────────────────────────────────
API_TOKEN = os.getenv("CF_API_TOKEN", "").strip() or ""

DOMAIN = os.getenv("CF_DOMAIN", "").strip() or ""
DESTINATION_EMAIL = os.getenv("CF_MAIL", "").strip() or ""
CSV_PATH = "emails_final.csv"

# First run True. Change to False only after checking the dry-run output.
DRY_RUN = False

REQUEST_DELAY_SECONDS = 0.30
API_BASE = "https://api.cloudflare.com/client/v4"
TIMEOUT = 30
# ─────────────────────────────────────────────────────────────────────────


def api(method, path, **kwargs):
    headers = {
        "Authorization": f"Bearer {API_TOKEN}",
        "Content-Type": "application/json",
    }

    try:
        resp = requests.request(
            method,
            f"{API_BASE}{path}",
            headers=headers,
            timeout=TIMEOUT,
            **kwargs,
        )
    except requests.RequestException as exc:
        raise RuntimeError(f"Network error: {exc}") from exc

    try:
        data = resp.json()
    except ValueError:
        raise RuntimeError(
            f"{method} {path} returned HTTP {resp.status_code}: "
            f"{resp.text[:500]}"
        )

    if not data.get("success", False):
        raise RuntimeError(
            f"{method} {path} failed (HTTP {resp.status_code}): "
            f"{data.get('errors')}"
        )

    return data.get("result")


def get_zone_id(domain):
    results = api(
        "GET",
        "/zones",
        params={"name": domain, "status": "active"},
    )

    if not results:
        sys.exit(
            f"❌ No active Cloudflare zone found for '{domain}'.\n"
            "Check DOMAIN and make sure the token has Zone -> Read."
        )

    return results[0]["id"]


def ensure_email_routing_ready(zone_id):
    try:
        settings = api(
            "GET",
            f"/zones/{zone_id}/email/routing",
        )
    except RuntimeError as exc:
        sys.exit(
            "\n❌ Could not check Email Routing settings.\n"
            "The token needs:\n"
            "    Zone -> Zone Settings -> Read\n\n"
            f"{exc}"
        )

    enabled = bool(settings.get("enabled"))
    status = settings.get("status")

    print(f"Email Routing status: enabled={enabled}, status={status}")

    if not enabled or status != "ready":
        sys.exit(
            "\n❌ Email Routing is not ready.\n"
            f"Enabled: {enabled}\n"
            f"Status:  {status}\n\n"
            "Open Cloudflare -> Compute -> Email Service -> "
            "Email Routing and finish setup."
        )

    print("✅ Email Routing is enabled and ready.")


def load_aliases(csv_path):
    if not os.path.exists(csv_path):
        sys.exit(f"❌ CSV file not found: {csv_path}")

    aliases = []
    seen = set()

    with open(csv_path, newline="", encoding="utf-8-sig") as f:
        reader = csv.reader(f)

        for row_number, row in enumerate(reader, start=1):
            if not row:
                continue

            value = row[0].strip()

            if not value:
                continue

            # Allow either:
            #   john
            # or
            #   john@lumsum.shop
            if "@" in value:
                local_part, csv_domain = value.rsplit("@", 1)

                if csv_domain.lower() != DOMAIN.lower():
                    sys.exit(
                        f"❌ CSV row {row_number}: '{value}' belongs to "
                        f"'{csv_domain}', not '{DOMAIN}'."
                    )

                value = local_part.strip()

            if not value:
                continue

            full_address = f"{value}@{DOMAIN}"

            if len(full_address) > 90:
                sys.exit(
                    f"❌ CSV row {row_number}: '{full_address}' is longer "
                    "than Cloudflare's matcher limit."
                )

            key = value.lower()

            if key in seen:
                print(f"↷ Ignoring duplicate alias in CSV: {value}")
                continue

            seen.add(key)
            aliases.append(value)

    if not aliases:
        sys.exit(f"❌ No aliases found in {csv_path}")

    return aliases


def create_rule(zone_id, alias):
    from_address = f"{alias}@{DOMAIN}"

    payload = {
        "actions": [
            {
                "type": "forward",
                "value": [DESTINATION_EMAIL],
            }
        ],
        "matchers": [
            {
                "type": "literal",
                "field": "to",
                "value": from_address,
            }
        ],
        "enabled": True,
        "name": f"Auto rule: {from_address} -> {DESTINATION_EMAIL}",
    }

    if DRY_RUN:
        print(
            f"[dry-run] Would create: "
            f"{from_address} -> {DESTINATION_EMAIL}"
        )
        return "dry-run"

    try:
        api(
            "POST",
            f"/zones/{zone_id}/email/routing/rules",
            json=payload,
        )

        print(f"✅ Created: {from_address} -> {DESTINATION_EMAIL}")
        return "created"

    except RuntimeError as exc:
        msg = str(exc)
        lower = msg.lower()

        if (
            "already exist" in lower
            or "already exists" in lower
            or "duplicate" in lower
        ):
            print(f"↷ Skipped (already exists): {from_address}")
            return "skipped"

        if "authentication error" in lower or "10000" in lower:
            print(
                f"❌ Permission error creating {from_address}\n"
                "Token needs:\n"
                "    Zone -> Email Routing Rules -> Edit\n"
                f"Details: {msg}"
            )
            return "auth-error"

        if (
            "verified" in lower
            or "destination" in lower
            or "forward" in lower
        ):
            print(
                f"❌ Could not create {from_address}\n"
                f"{msg}\n\n"
                "Check that the destination address is VERIFIED in:\n"
                "Cloudflare -> Compute -> Email Service -> "
                "Email Routing -> Destination Addresses"
            )
            return "destination-error"

        print(f"❌ Failed: {from_address} — {msg}")
        return "failed"


def main():
    print("=" * 70)
    print("Cloudflare Email Routing Bulk Rule Creator")
    print("=" * 70)

    if not API_TOKEN:
        sys.exit(
            "\n❌ CF_API_TOKEN is not set.\n\n"
            "Run:\n"
            'export CF_API_TOKEN="YOUR_CLOUDFLARE_TOKEN"\n\n'
            "Then run this script again."
        )

    aliases = load_aliases(CSV_PATH)

    print(f"CSV:         {CSV_PATH}")
    print(f"Domain:      {DOMAIN}")
    print(f"Destination: {DESTINATION_EMAIL}")
    print(f"Aliases:     {len(aliases)}")
    print(f"Dry run:     {DRY_RUN}")
    print()

    try:
        zone_id = get_zone_id(DOMAIN)
    except RuntimeError as exc:
        sys.exit(
            "\n❌ Could not find the Cloudflare zone.\n"
            "Token needs:\n"
            "    Zone -> Zone -> Read\n\n"
            f"{exc}"
        )

    print(f"Zone ID:     {zone_id}")
    print()

    ensure_email_routing_ready(zone_id)

    print()
    print(
        "NOTE: This script does NOT access the account-level destination "
        "address API."
    )
    print(
        f"Before a real run, make sure {DESTINATION_EMAIL} is VERIFIED "
        "in the Cloudflare dashboard."
    )

    if DRY_RUN:
        print()
        print("=" * 70)
        print("DRY RUN — NO CHANGES WILL BE MADE")
        print("=" * 70)
        print()

    counts = {
        "dry-run": 0,
        "created": 0,
        "skipped": 0,
        "failed": 0,
    }

    for index, alias in enumerate(aliases, start=1):
        print(f"[{index}/{len(aliases)}] ", end="", flush=True)

        result = create_rule(zone_id, alias)

        if result == "auth-error":
            sys.exit(
                "\n\n⛔ Stopping because the token cannot create "
                "Email Routing rules."
            )

        if result == "destination-error":
            sys.exit(
                "\n\n⛔ Stopping. Verify the destination address in "
                "Cloudflare and run the script again."
            )

        counts[result] = counts.get(result, 0) + 1

        if not DRY_RUN:
            time.sleep(REQUEST_DELAY_SECONDS)

    print()
    print("=" * 70)
    print("DONE")
    print("=" * 70)

    if DRY_RUN:
        print(f"Previewed: {counts['dry-run']}")
        print()
        print("Nothing was changed.")
        print()
        print("After confirming the destination is verified and the")
        print("preview is correct, change:")
        print()
        print("    DRY_RUN = True")
        print()
        print("to:")
        print()
        print("    DRY_RUN = False")
    else:
        print(f"Created: {counts['created']}")
        print(f"Skipped: {counts['skipped']}")
        print(f"Failed:  {counts['failed']}")


if __name__ == "__main__":
    main()
