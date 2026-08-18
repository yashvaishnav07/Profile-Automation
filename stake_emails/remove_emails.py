#!/usr/bin/env python3

import os
import sys
import argparse
import getpass
import requests

# ============================================================
# CONFIGURATION
# ============================================================

DOMAIN = "lumsum.shop"

ALIASES_TO_DELETE = {
    "13_anujmukherjee@lumsum.shop",
    "14_armaanwadhwa@lumsum.shop",
}

API_BASE = "https://api.cloudflare.com/client/v4"

# ============================================================
# CLOUDFLARE API
# ============================================================


class CloudflareError(Exception):
    pass


def cf_request(method, path, token, params=None):
    url = f"{API_BASE}{path}"

    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }

    try:
        response = requests.request(
            method,
            url,
            headers=headers,
            params=params,
            timeout=30,
        )
    except requests.RequestException as exc:
        raise CloudflareError(f"Network error: {exc}") from exc

    try:
        data = response.json()
    except ValueError:
        raise CloudflareError(
            f"Cloudflare returned HTTP {response.status_code}:\n"
            f"{response.text}"
        )

    if not response.ok or not data.get("success"):
        errors = data.get("errors", [])

        messages = []

        for error in errors:
            code = error.get("code", "unknown")
            message = error.get("message", "Unknown Cloudflare error")
            messages.append(f"[{code}] {message}")

        if not messages:
            messages.append(
                f"HTTP {response.status_code}: Cloudflare API request failed."
            )

        raise CloudflareError("\n".join(messages))

    return data


# ============================================================
# FIND ZONE ID AUTOMATICALLY
# ============================================================


def get_zone_id(token):
    print(f"Looking up Cloudflare zone for {DOMAIN}...")

    data = cf_request(
        "GET",
        "/zones",
        token,
        params={
            "name": DOMAIN,
            "per_page": 50,
        },
    )

    zones = data.get("result", [])

    # Make sure it is an exact match.
    zones = [
        zone
        for zone in zones
        if zone.get("name", "").lower() == DOMAIN.lower()
    ]

    if not zones:
        raise CloudflareError(
            f"Could not find '{DOMAIN}' in this Cloudflare account.\n"
            "Make sure your API token has access to this zone."
        )

    zone = zones[0]

    zone_id = zone["id"]

    print(f"Found zone: {zone.get('name')}")
    print(f"Zone ID:    {zone_id}")
    print()

    return zone_id


# ============================================================
# GET ALL EMAIL ROUTING RULES
# ============================================================


def get_all_routing_rules(token, zone_id):
    rules = []
    page = 1

    print("Loading Cloudflare Email Routing rules...")

    while True:
        data = cf_request(
            "GET",
            f"/zones/{zone_id}/email/routing/rules",
            token,
            params={
                "page": page,
                "per_page": 50,
            },
        )

        page_rules = data.get("result", [])
        rules.extend(page_rules)

        result_info = data.get("result_info", {})
        total_pages = result_info.get("total_pages")

        if total_pages is not None:
            if page >= total_pages:
                break
        else:
            # Fallback if Cloudflare does not return total_pages.
            if len(page_rules) < 50:
                break

        page += 1

    print(f"Loaded {len(rules)} routing rules.\n")

    return rules


# ============================================================
# EXTRACT ALIAS
# ============================================================


def get_rule_alias(rule):
    """
    Returns the literal 'to' address from an Email Routing rule.

    Example matcher:

    {
        "type": "literal",
        "field": "to",
        "value": "user@example.com"
    }
    """

    for matcher in rule.get("matchers", []):
        matcher_type = matcher.get("type")
        matcher_field = matcher.get("field")
        matcher_value = matcher.get("value")

        if (
            matcher_type == "literal"
            and matcher_field == "to"
            and matcher_value
        ):
            return matcher_value.strip().lower()

    return None


# ============================================================
# FIND MATCHES
# ============================================================


def find_matching_rules(rules):
    wanted = {email.lower() for email in ALIASES_TO_DELETE}

    matches = []

    for rule in rules:
        alias = get_rule_alias(rule)

        if alias and alias in wanted:
            matches.append(
                {
                    "alias": alias,
                    "id": rule.get("id"),
                    "name": rule.get("name", ""),
                    "enabled": rule.get("enabled"),
                    "source": rule.get("source", ""),
                }
            )

    return matches


# ============================================================
# DELETE RULE
# ============================================================


def delete_rule(token, zone_id, rule_id):
    return cf_request(
        "DELETE",
        f"/zones/{zone_id}/email/routing/rules/{rule_id}",
        token,
    )


# ============================================================
# MAIN
# ============================================================


def main():
    parser = argparse.ArgumentParser(
        description=(
            "Remove selected Cloudflare Email Routing aliases "
            "from lumsum.shop"
        )
    )

    parser.add_argument(
        "--apply",
        action="store_true",
        help="Actually delete the matching aliases.",
    )

    args = parser.parse_args()

    print()
    print("=" * 70)
    print("Cloudflare Email Alias Removal")
    print("=" * 70)
    print(f"Domain:            {DOMAIN}")
    print(f"Aliases requested: {len(ALIASES_TO_DELETE)}")

    if args.apply:
        print("Mode:              DELETE")
    else:
        print("Mode:              DRY RUN")

    print("=" * 70)
    print()

    # --------------------------------------------------------
    # API TOKEN
    # --------------------------------------------------------

    token = os.getenv("CF_API_TOKEN", "").strip() or ""

    if not token:
        print("CLOUDFLARE_API_TOKEN environment variable was not found.")
        print("Paste your Cloudflare API token below.")
        print("It will not be displayed on screen.")
        print()

        token = getpass.getpass("Cloudflare API Token: ").strip()

    if not token:
        print("ERROR: No Cloudflare API token provided.")
        sys.exit(1)

    try:
        # ----------------------------------------------------
        # AUTO-DISCOVER ZONE
        # ----------------------------------------------------

        zone_id = get_zone_id(token)

        # ----------------------------------------------------
        # GET EMAIL ROUTING RULES
        # ----------------------------------------------------

        rules = get_all_routing_rules(token, zone_id)

        # ----------------------------------------------------
        # FIND ONLY REQUESTED ALIASES
        # ----------------------------------------------------

        matches = find_matching_rules(rules)

        matched_aliases = {match["alias"] for match in matches}
        wanted_aliases = {
            alias.lower()
            for alias in ALIASES_TO_DELETE
        }

        missing_aliases = wanted_aliases - matched_aliases

        # ----------------------------------------------------
        # DISPLAY MATCHES
        # ----------------------------------------------------

        print("=" * 70)
        print("MATCHING RULES")
        print("=" * 70)
        print()

        if matches:
            for number, match in enumerate(
                sorted(matches, key=lambda x: x["alias"]),
                start=1,
            ):
                print(f"{number:02d}. {match['alias']}")
                print(f"    Rule ID : {match['id']}")
                print(f"    Enabled : {match['enabled']}")
                print(f"    Source  : {match['source']}")
                print()
        else:
            print("No matching routing rules found.")
            print()

        print(
            f"Requested aliases : {len(ALIASES_TO_DELETE)}"
        )
        print(
            f"Matching rules    : {len(matches)}"
        )
        print(
            f"Unique aliases    : {len(matched_aliases)}"
        )
        print(
            f"Not found         : {len(missing_aliases)}"
        )

        # ----------------------------------------------------
        # SHOW MISSING
        # ----------------------------------------------------

        if missing_aliases:
            print()
            print("Aliases not found:")

            for alias in sorted(missing_aliases):
                print(f"  - {alias}")

        # ----------------------------------------------------
        # NO MATCHES
        # ----------------------------------------------------

        if not matches:
            print()
            print("Nothing to delete.")
            return

        # ----------------------------------------------------
        # DRY RUN
        # ----------------------------------------------------

        if not args.apply:
            print()
            print("=" * 70)
            print("DRY RUN COMPLETE")
            print("=" * 70)
            print()
            print("Nothing was deleted.")
            print()
            print("Review the aliases above.")
            print()
            print("To actually remove them, run:")
            print()
            print("    python remove_cloudflare_aliases.py --apply")
            print()
            return

        # ----------------------------------------------------
        # DELETE
        # ----------------------------------------------------

        print()
        print("=" * 70)
        print("DELETING")
        print("=" * 70)
        print()

        deleted = []
        failed = []

        for match in sorted(matches, key=lambda x: x["alias"]):
            alias = match["alias"]
            rule_id = match["id"]

            if not rule_id:
                print(f"FAILED  {alias} - missing rule ID")

                failed.append(
                    (alias, "Missing rule ID")
                )

                continue

            try:
                delete_rule(
                    token,
                    zone_id,
                    rule_id,
                )

                print(f"DELETED {alias}")

                deleted.append(alias)

            except CloudflareError as exc:
                print(f"FAILED  {alias}")
                print(f"        {exc}")

                failed.append(
                    (alias, str(exc))
                )

        # ----------------------------------------------------
        # RESULTS
        # ----------------------------------------------------

        print()
        print("=" * 70)
        print("RESULT")
        print("=" * 70)
        print(f"Deleted : {len(deleted)}")
        print(f"Failed  : {len(failed)}")
        print(f"Missing : {len(missing_aliases)}")
        print("=" * 70)

        if failed:
            print()
            print("Failed deletions:")

            for alias, reason in failed:
                print(f"  - {alias}: {reason}")

            sys.exit(1)

        print()
        print("Done.")

    except CloudflareError as exc:
        print()
        print("=" * 70)
        print("CLOUDFLARE ERROR")
        print("=" * 70)
        print(exc)
        print()

        sys.exit(1)


if __name__ == "__main__":
    main()
