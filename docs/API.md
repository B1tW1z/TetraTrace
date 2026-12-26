<!-- TetraTrace — b1tw1z:3 -->
# TetraTrace API

Everything the web app does goes through a REST API, so anything you can click you can
script. This guide covers signing in with an API key, a curl quick start, and recipes from
evidence upload to the PDF report. The same guide, with a key manager and a reference for
every endpoint, is in the app at **http://localhost:8711/api** (no sign-in needed to read it).

| What | Where |
| --- | --- |
| Base URL | `http://localhost:8710/api/v1` |
| Guide, API keys, curl for every endpoint | http://localhost:8711/api |
| Every endpoint grouped by category, with who may call it | http://localhost:8711/api#endpoints (also `GET /api/v1/endpoints`, and [ENDPOINTS.md](ENDPOINTS.md)) |
| Machine-readable schema (OpenAPI 3.1) | `GET /api/v1/openapi.json` (public) |

The recipes need `bash`, `curl` and `jq`. Every one of them was run against a live
TetraTrace stack.

## Authentication

Scripts authenticate with an **API key**. The key is a long-lived refresh token; you swap
it for a short-lived **access token** and send that with every call.

1. **API key** (refresh token, 7 days). Create one in the app or with `admin.py`.
2. **`GET /auth/refresh`** with the key in the `x-openrelik-refresh-token` header. The answer
   is `{"new_access_token": "…", "new_csrf_token": "…"}`.
3. **Access token** (5 minutes). Send it in the `x-openrelik-access-token` header on every
   `/api/v1/…` call. When it expires (401), refresh again.

| Header | Carries | Sent to | Lifetime (setting in `settings.toml`) |
| --- | --- | --- | --- |
| `x-openrelik-refresh-token` | your API key | `/auth/refresh` only | 7 days (`auth.jwt_header_default_refresh_expire_minutes`) |
| `x-openrelik-access-token` | the access token | every `/api/v1/…` call | 5 minutes (`auth.jwt_header_default_access_expire_minutes`) |

- **No CSRF token needed.** Requests that carry the token in a header skip the CSRF check,
  so POST, PATCH and DELETE work with just the access token. `X-CSRF-Token` is only for the
  browser session, which uses cookies.
- **Revoking** a key stops it at once: `/auth/refresh` answers 401. Access tokens already
  issued run out within five minutes.
- The key lifetime is set by the server; the app shows each key's expiry date.

### Create a key

- **In the app:** open http://localhost:8711/api#keys while signed in, give the key a name
  (and an optional note) and press **Create key**. The key is shown **once**, with a copy
  button, and is filled into the quick start on the same page. The list below it shows
  every key with its expiry, and **Revoke** removes one. The profile menu's **API keys**
  dialog does the same and links to the API page.
- **From the command line** (an admin, for any user):

  ```bash
  docker exec tetratrace-server python admin.py create-api-key <username> -n <key-name>
  ```

  (With Podman: `podman exec …`.) It prints the key; keep it somewhere safe.

### Roles decide what a key may do

A key acts as its owner. The platform role says whether it may change anything; the folder
roles (Owner, Editor, Viewer) say which cases it can see at all.

| Role | Can | Changes data |
| --- | --- | --- |
| admin | everything, including users and the audit log | yes |
| lead | analyst rights plus reading the audit log | yes |
| analyst | create cases, upload evidence, build and run workflows | yes |
| auditor | read shared cases, plus the audit log | no (403) |
| viewer | read shared cases | no (403) |

Read-only roles get **403** ("Your role (viewer) is read-only…") on calls that change cases,
files, folders, groups or workflows. They may still search users, run SQL over a file, ask
the assistant, verify custody and manage their own API keys. `/admin/users` needs the admin
role; `/admin/audit` needs admin, lead or auditor. The access each endpoint needs is listed
on http://localhost:8711/api#endpoints.

### Errors

| Status | Means | Do |
| --- | --- | --- |
| 401 | token missing, expired or revoked | refresh the access token; if that fails, the key is gone |
| 403 | your role or folder role does not allow it | ask an admin for the role, or for access to the case |
| 404 | no such case, file or workflow | check the id |
| 422 | the request did not match the schema | read `detail[].loc` and `detail[].msg` |
| 429 | an upload chunk failed five times | start the upload again with a new identifier |

Errors are JSON: `{"detail": "…"}`, or for 422 a list of `{loc, msg, type}`.

## Quick start

```bash
export TT_URL="http://localhost:8710"
export TT_API_KEY="paste-your-api-key-here"
API="$TT_URL/api/v1"

# Swap the key for an access token (valid for 5 minutes)
TOKEN=$(curl -s "$TT_URL/auth/refresh" -H "x-openrelik-refresh-token: $TT_API_KEY" | jq -r .new_access_token)

# First call: who am I?
curl -s "$API/users/me/" -H "x-openrelik-access-token: $TOKEN" | jq '{username, role}'
```

## Recipes

Run them in order, in one shell: each sets a variable the next one uses (`CASE`, `FILE_ID`,
`WF`). The API page has a **Download as one script** button with all of them. Start with
the setup; `tt_token` fetches a fresh access token, for scripts that run longer than five
minutes.

```bash
export TT_URL="http://localhost:8710"
export TT_API_KEY="paste-your-api-key-here"
API="$TT_URL/api/v1"

# Fetch a fresh access token. Call it again whenever a request answers 401.
tt_token() {
  TOKEN=$(curl -s "$TT_URL/auth/refresh" -H "x-openrelik-refresh-token: $TT_API_KEY" | jq -r .new_access_token)
}
tt_token
```

### R1. Open a case

A case is a top-level folder. Evidence, workflows and reports all live inside it.

```bash
CASE=$(curl -s -X POST "$API/folders/" -H "x-openrelik-access-token: $TOKEN" \
  -H 'Content-Type: application/json' -d '{"display_name": "API docs test"}' | jq .id)
echo "case $CASE"
```

### R2. Upload evidence

Uploads go up in chunks, like the browser does it (8 MiB here). Only the last chunk answers, with the new file record. The server hashes the file (MD5, SHA-1, SHA-256) as soon as it lands.

```bash
upload() {  # upload FILE: prints the file record as JSON
  local file=$1 chunk=$((8 * 1024 * 1024)) n=0 out part
  local name=$(basename "$file") size=$(wc -c < "$file")
  local total=$(( (size + chunk - 1) / chunk )) ident="api-$(date +%s)-$RANDOM"
  local qname=$(printf %s "$name" | jq -sRr @uri) tmp=$(mktemp -d)
  split -b "$chunk" -a 4 "$file" "$tmp/part."
  for part in "$tmp"/part.*; do
    n=$((n + 1))
    out=$(curl -s -X POST -H "x-openrelik-access-token: $TOKEN" -F "file=@$part;filename=$name" \
      "$API/files/upload?folder_id=$CASE&resumableChunkNumber=$n&resumableTotalChunks=$total&resumableIdentifier=$ident&resumableFilename=$qname")
  done
  rm -rf "$tmp"
  echo "$out"
}

FILE_ID=$(upload ./auth.log | jq .id)
echo "file $FILE_ID"
```

### R3. Run a template on it

Pick a template by name, create a workflow from it for your files, then start it. Starting sends the workflow's own spec back.

```bash
TEMPLATE=$(curl -s "$API/workflows/templates/" -H "x-openrelik-access-token: $TOKEN" \
  | jq '.[] | select(.display_name == "TetraTrace: Log review") | .id')

WF=$(jq -n --argjson case "$CASE" --argjson file "$FILE_ID" --argjson tpl "$TEMPLATE" \
    '{folder_id: $case, file_ids: [$file], template_id: $tpl}' \
  | curl -s -X POST "$API/folders/$CASE/workflows/" -H "x-openrelik-access-token: $TOKEN" \
    -H 'Content-Type: application/json' -d @- | jq .id)

curl -s "$API/folders/$CASE/workflows/$WF" -H "x-openrelik-access-token: $TOKEN" \
  | jq '{workflow_spec: (.spec_json | fromjson)}' \
  | curl -s -X POST "$API/folders/$CASE/workflows/$WF/run/" -H "x-openrelik-access-token: $TOKEN" \
    -H 'Content-Type: application/json' -d @- | jq '{id, display_name}'
```

### R4. Wait for it to finish

Poll the status every few seconds. It ends as COMPLETE, or COMPLETE_WITH_FAILURES when a task failed. A fresh token on each round keeps long runs alive.

```bash
while :; do
  tt_token
  STATUS=$(curl -s "$API/folders/$CASE/workflows/$WF/status" -H "x-openrelik-access-token: $TOKEN" | jq -r .status)
  echo "$STATUS"
  case "$STATUS" in COMPLETE|COMPLETE_WITH_FAILURES) break ;; esac
  sleep 10
done

# What each task found
curl -s "$API/folders/$CASE/workflows/$WF" -H "x-openrelik-access-token: $TOKEN" \
  | jq '.tasks[] | {task: .display_name, status: .status_short, priority: .task_report.priority, summary: .task_report.summary}'
```

### R5. Download the PDF report

One PDF per workflow: what was analysed, the findings and the file hashes. tz sets the time zone of the times in it.

```bash
curl -s "$API/folders/$CASE/workflows/$WF/report.pdf?tz=UTC" -H "x-openrelik-access-token: $TOKEN" -o report.pdf
file report.pdf
```

### R6. Read the case timeline

Every dated event the workers reported for the case, oldest first, in UTC.

```bash
curl -s "$API/cases/$CASE/timeline?limit=500" -H "x-openrelik-access-token: $TOKEN" \
  | jq '{total, first: .events[0]}'
```

### R7. Verify chain of custody

Re-hash every file in the case and compare with the hashes taken when it was added. The check itself is written to the audit log. Read-only roles may run it.

```bash
curl -s -X POST "$API/cases/$CASE/custody/verify" -H "x-openrelik-access-token: $TOKEN" \
  | jq '{verified, total, detail}'

# The full custody record: files, hashes, origin and every audit event
curl -s "$API/cases/$CASE/custody" -H "x-openrelik-access-token: $TOKEN" | jq '.files[0]'
```

### R8. Export the case as a ZIP

One archive with the custody record, the timeline, evidence hashes, every report and a PDF per workflow.

```bash
curl -s "$API/cases/$CASE/export.zip?tz=UTC" -H "x-openrelik-access-token: $TOKEN" -o case.zip
unzip -l case.zip
```

### R9. Ask the assistant

Questions about TetraTrace, or about a case when you pass folder_id (and workflow_id). It only reads, so every role may use it.

```bash
jq -n --argjson case "$CASE" '{message: "Summarise this case", folder_id: $case}' \
  | curl -s -X POST "$API/assistant/chat" -H "x-openrelik-access-token: $TOKEN" \
    -H 'Content-Type: application/json' -d @- | jq -r .reply
```

### R10. Clean up

Deleting the case folder removes its files and workflows. Only owners and admins can do it.

```bash
curl -s -X DELETE "$API/folders/$CASE" -H "x-openrelik-access-token: $TOKEN" -o /dev/null -w '%{http_code}\n'
```

## Calling any other endpoint

Every endpoint card on http://localhost:8711/api has a generated curl command. They use
`$API` and `$TOKEN` from the quick start; path parameters become shell variables
(`/folders/{folder_id}` → `"$API/folders/$FOLDER_ID"`), so set those first. JSON bodies
come as a skeleton with every field, typed placeholders and all; remove the optional fields
you do not need.

To list everything without the app:

```bash
curl -s "$API/endpoints" | jq -r '.[] | "\(.name): \(.endpoints | length)"'
curl -s "$API/openapi.json" -o openapi.json
```
