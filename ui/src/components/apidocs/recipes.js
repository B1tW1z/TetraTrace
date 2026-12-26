// TetraTrace — b1tw1z:3
// Copyable shell recipes for the API page and docs/API.md. Every recipe was
// run against a live stack; they build on each other (CASE, FILE_ID, WF), so
// run them in order in one shell. They need bash, curl and jq.

export const KEY_PLACEHOLDER = "paste-your-api-key-here";

// The first four lines a script needs: where the server is, the key, and a
// short-lived access token swapped for it.
export function quickStart({ url, key } = {}) {
  return [
    `export TT_URL="${url || "http://localhost:8710"}"`,
    `export TT_API_KEY="${key || KEY_PLACEHOLDER}"`,
    `API="$TT_URL/api/v1"`,
    "",
    "# Swap the key for an access token (valid for 5 minutes)",
    `TOKEN=$(curl -s "$TT_URL/auth/refresh" -H "x-openrelik-refresh-token: $TT_API_KEY" | jq -r .new_access_token)`,
    "",
    "# First call: who am I?",
    `curl -s "$API/users/me/" -H "x-openrelik-access-token: $TOKEN" | jq '{username, role}'`,
  ].join("\n");
}

// Shared by every recipe: the quick start plus a helper that fetches a fresh
// token, for scripts that run longer than five minutes.
export function recipeSetup({ url, key } = {}) {
  return [
    `export TT_URL="${url || "http://localhost:8710"}"`,
    `export TT_API_KEY="${key || KEY_PLACEHOLDER}"`,
    `API="$TT_URL/api/v1"`,
    "",
    "# Fetch a fresh access token. Call it again whenever a request answers 401.",
    "tt_token() {",
    `  TOKEN=$(curl -s "$TT_URL/auth/refresh" -H "x-openrelik-refresh-token: $TT_API_KEY" | jq -r .new_access_token)`,
    "}",
    "tt_token",
  ].join("\n");
}

export const RECIPES = [
  {
    id: "open-case",
    title: "Open a case",
    intro: "A case is a top-level folder. Evidence, workflows and reports all live inside it.",
    code: `CASE=$(curl -s -X POST "$API/folders/" -H "x-openrelik-access-token: $TOKEN" \\
  -H 'Content-Type: application/json' -d '{"display_name": "API docs test"}' | jq .id)
echo "case $CASE"`,
  },
  {
    id: "upload",
    title: "Upload evidence",
    intro:
      "Uploads go up in chunks, like the browser does it (8 MiB here). Only the last chunk answers, with the new file record. The server hashes the file (MD5, SHA-1, SHA-256) as soon as it lands.",
    code: `upload() {  # upload FILE: prints the file record as JSON
  local file=$1 chunk=$((8 * 1024 * 1024)) n=0 out part
  local name=$(basename "$file") size=$(wc -c < "$file")
  local total=$(( (size + chunk - 1) / chunk )) ident="api-$(date +%s)-$RANDOM"
  local qname=$(printf %s "$name" | jq -sRr @uri) tmp=$(mktemp -d)
  split -b "$chunk" -a 4 "$file" "$tmp/part."
  for part in "$tmp"/part.*; do
    n=$((n + 1))
    out=$(curl -s -X POST -H "x-openrelik-access-token: $TOKEN" -F "file=@$part;filename=$name" \\
      "$API/files/upload?folder_id=$CASE&resumableChunkNumber=$n&resumableTotalChunks=$total&resumableIdentifier=$ident&resumableFilename=$qname")
  done
  rm -rf "$tmp"
  echo "$out"
}

FILE_ID=$(upload ./auth.log | jq .id)
echo "file $FILE_ID"`,
  },
  {
    id: "run-template",
    title: "Run a template on it",
    intro:
      "Pick a template by name, create a workflow from it for your files, then start it. Starting sends the workflow's own spec back.",
    code: `TEMPLATE=$(curl -s "$API/workflows/templates/" -H "x-openrelik-access-token: $TOKEN" \\
  | jq '.[] | select(.display_name == "TetraTrace: Log review") | .id')

WF=$(jq -n --argjson case "$CASE" --argjson file "$FILE_ID" --argjson tpl "$TEMPLATE" \\
    '{folder_id: $case, file_ids: [$file], template_id: $tpl}' \\
  | curl -s -X POST "$API/folders/$CASE/workflows/" -H "x-openrelik-access-token: $TOKEN" \\
    -H 'Content-Type: application/json' -d @- | jq .id)

curl -s "$API/folders/$CASE/workflows/$WF" -H "x-openrelik-access-token: $TOKEN" \\
  | jq '{workflow_spec: (.spec_json | fromjson)}' \\
  | curl -s -X POST "$API/folders/$CASE/workflows/$WF/run/" -H "x-openrelik-access-token: $TOKEN" \\
    -H 'Content-Type: application/json' -d @- | jq '{id, display_name}'`,
  },
  {
    id: "wait",
    title: "Wait for it to finish",
    intro:
      "Poll the status every few seconds. It ends as COMPLETE, or COMPLETE_WITH_FAILURES when a task failed. A fresh token on each round keeps long runs alive.",
    code: `while :; do
  tt_token
  STATUS=$(curl -s "$API/folders/$CASE/workflows/$WF/status" -H "x-openrelik-access-token: $TOKEN" | jq -r .status)
  echo "$STATUS"
  case "$STATUS" in COMPLETE|COMPLETE_WITH_FAILURES) break ;; esac
  sleep 10
done

# What each task found
curl -s "$API/folders/$CASE/workflows/$WF" -H "x-openrelik-access-token: $TOKEN" \\
  | jq '.tasks[] | {task: .display_name, status: .status_short, priority: .task_report.priority, summary: .task_report.summary}'`,
  },
  {
    id: "pdf",
    title: "Download the PDF report",
    intro: "One PDF per workflow: what was analysed, the findings and the file hashes. tz sets the time zone of the times in it.",
    code: `curl -s "$API/folders/$CASE/workflows/$WF/report.pdf?tz=UTC" -H "x-openrelik-access-token: $TOKEN" -o report.pdf
file report.pdf`,
  },
  {
    id: "timeline",
    title: "Read the case timeline",
    intro: "Every dated event the workers reported for the case, oldest first, in UTC.",
    code: `curl -s "$API/cases/$CASE/timeline?limit=500" -H "x-openrelik-access-token: $TOKEN" \\
  | jq '{total, first: .events[0]}'`,
  },
  {
    id: "custody",
    title: "Verify chain of custody",
    intro:
      "Re-hash every file in the case and compare with the hashes taken when it was added. The check itself is written to the audit log. Read-only roles may run it.",
    code: `curl -s -X POST "$API/cases/$CASE/custody/verify" -H "x-openrelik-access-token: $TOKEN" \\
  | jq '{verified, total, detail}'

# The full custody record: files, hashes, origin and every audit event
curl -s "$API/cases/$CASE/custody" -H "x-openrelik-access-token: $TOKEN" | jq '.files[0]'`,
  },
  {
    id: "export",
    title: "Export the case as a ZIP",
    intro: "One archive with the custody record, the timeline, evidence hashes, every report and a PDF per workflow.",
    code: `curl -s "$API/cases/$CASE/export.zip?tz=UTC" -H "x-openrelik-access-token: $TOKEN" -o case.zip
unzip -l case.zip`,
  },
  {
    id: "assistant",
    title: "Ask the assistant",
    intro:
      "Questions about TetraTrace, or about a case when you pass folder_id (and workflow_id). It only reads, so every role may use it.",
    code: `jq -n --argjson case "$CASE" '{message: "Summarise this case", folder_id: $case}' \\
  | curl -s -X POST "$API/assistant/chat" -H "x-openrelik-access-token: $TOKEN" \\
    -H 'Content-Type: application/json' -d @- | jq -r .reply`,
  },
  {
    id: "clean-up",
    title: "Clean up",
    intro: "Deleting the case folder removes its files and workflows. Only owners and admins can do it.",
    code: `curl -s -X DELETE "$API/folders/$CASE" -H "x-openrelik-access-token: $TOKEN" -o /dev/null -w '%{http_code}\\n'`,
  },
];

// The whole sequence as one script (used by the tests and to check docs/API.md).
export function recipeScript(options = {}) {
  return ["#!/usr/bin/env bash", "set -u", recipeSetup(options), ...RECIPES.map((r) => `\n# ${r.title}\n${r.code}`)].join(
    "\n",
  );
}
