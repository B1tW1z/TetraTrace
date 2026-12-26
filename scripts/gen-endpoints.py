#!/usr/bin/env python3
# TetraTrace — b1tw1z:3
"""Write docs/ENDPOINTS.md: every API endpoint grouped by category.

Usage: python3 scripts/gen-endpoints.py [SERVER_URL]   (default http://localhost:8710)

Fetches the grouped list from SERVER_URL/api/v1/endpoints (the same data the /api page and
the dashboard show; built in server/src/lib/endpoint_catalog.py). Re-run after adding endpoints.
"""

import json
import os
import sys
import urllib.request

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
SERVER = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8710").rstrip("/")


def anchor(name):
    return name.lower().replace(" ", "-").replace(",", "")


def main():
    with urllib.request.urlopen(f"{SERVER}/api/v1/endpoints", timeout=30) as r:
        catalog = json.load(r)
    total = sum(len(c["endpoints"]) for c in catalog)
    out = ["<!-- TetraTrace — b1tw1z:3 -->", "# API endpoints by category", "",
           f"{total} endpoints in {len(catalog)} categories. The same list is in the app: http://localhost:8711/api",
           "(Endpoints) and the API card on the home dashboard; it comes from `GET /api/v1/endpoints`.",
           "Regenerate this file with `scripts/gen-endpoints.py`. Setup and recipes: [API.md](API.md).", "",
           "Scripts authenticate with an API key: `GET /auth/refresh` with header `x-openrelik-refresh-token: <key>`",
           "returns `new_access_token`; send it as `x-openrelik-access-token`. **Access** below: *public* needs no",
           "sign-in; *signed in (case access)* also needs the case shared with you; *write* is refused (403) for the",
           "read-only roles auditor and viewer.", "", "## Contents", ""]
    out += [f"- [{c['name']}](#{anchor(c['name'])}) ({len(c['endpoints'])})" for c in catalog]
    for c in catalog:
        out += ["", f"## {c['name']}", ""] + ([c["description"], ""] if c["description"] else [])
        out += ["| Method | Path | What it does | Access |", "|---|---|---|---|"]
        for e in c["endpoints"]:
            text = e["summary"].replace("|", "\\|")
            out.append(f"| `{e['method']}` | `{e['path']}` | {text} | {e['access']} |")
    path = os.path.join(ROOT, "docs", "ENDPOINTS.md")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(out) + "\n")
    print(f"Wrote {os.path.normpath(path)}: {total} endpoints, {len(catalog)} categories")


if __name__ == "__main__":
    main()
