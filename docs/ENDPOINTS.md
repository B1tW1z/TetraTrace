<!-- TetraTrace — b1tw1z:3 -->
# API endpoints by category

107 endpoints in 17 categories. The same list is in the app: http://localhost:8711/api
(Endpoints) and the API card on the home dashboard; it comes from `GET /api/v1/endpoints`.
Regenerate this file with `scripts/gen-endpoints.py`. Setup and recipes: [API.md](API.md).

Scripts authenticate with an API key: `GET /auth/refresh` with header `x-openrelik-refresh-token: <key>`
returns `new_access_token`; send it as `x-openrelik-access-token`. **Access** below: *public* needs no
sign-in; *signed in (case access)* also needs the case shared with you; *write* is refused (403) for the
read-only roles auditor and viewer.

## Contents

- [Sign-in and tokens](#sign-in-and-tokens) (9)
- [Health](#health) (1)
- [Cases and folders](#cases-and-folders) (17)
- [Evidence and files](#evidence-and-files) (17)
- [Workflows and templates](#workflows-and-templates) (19)
- [Case tools](#case-tools) (4)
- [Dashboard](#dashboard) (1)
- [Assistant](#assistant) (3)
- [Users and API keys](#users-and-api-keys) (5)
- [Groups](#groups) (6)
- [Administration](#administration) (7)
- [Maintenance](#maintenance) (2)
- [Workers and task queue](#workers-and-task-queue) (10)
- [Metrics](#metrics) (1)
- [Configuration](#configuration) (1)
- [API reference](#api-reference) (1)
- [Storage](#storage) (3)

## Sign-in and tokens

Local sign-in, registration, token refresh (API keys), logout. Outside /api/v1.

| Method | Path | What it does | Access |
|---|---|---|---|
| `GET` | `/auth/csrf` | Returns the CSRF token from the users cookie. | public |
| `GET` | `/auth/google` | Handles the Google authentication callback and issues a JWT access token to the authorized user. | public |
| `GET` | `/auth/google/token` | Handles OpenRelik token generation for a user that provides a valid Google authentication token. | public |
| `POST` | `/auth/local` | Authenticates a user with local username and password. | public |
| `DELETE` | `/auth/logout` | Logs out the currently logged-in user by deleting the access token cookie. | signed in |
| `GET` | `/auth/refresh` | Refresh access token using a refresh token. | public |
| `POST` | `/auth/register` | Creates a local account. | public |
| `GET` | `/auth/registration` | Tells the sign-in page whether it may offer "Create account". | public |
| `GET` | `/login/google` | Redirects the user to the Google authentication endpoint. | public |

## Health

Liveness check for load balancers and scripts.

| Method | Path | What it does | Access |
|---|---|---|---|
| `GET` | `/healthz` | Health check endpoint. | public |

## Cases and folders

Case folders, subfolders, sharing with users and groups.

| Method | Path | What it does | Access |
|---|---|---|---|
| `GET` | `/api/v1/folders/` | Get all root folders for a user. | signed in |
| `POST` | `/api/v1/folders/` | Create a folder. | write: admin, lead, analyst |
| `GET` | `/api/v1/folders/all/` | Get all shared folders for a user. | signed in |
| `GET` | `/api/v1/folders/shared/` | Get all shared folders for a user. | signed in |
| `GET` | `/api/v1/folders/{folder_id}` | Get a folder from the database if the user has access. | signed in (case access) |
| `PATCH` | `/api/v1/folders/{folder_id}` | Update a folder in the database. | write: admin, lead, analyst |
| `DELETE` | `/api/v1/folders/{folder_id}` | Delete a case or folder (owner of the folder only). | write: admin, lead, analyst |
| `GET` | `/api/v1/folders/{folder_id}/files/` | Files in a folder. | signed in (case access) |
| `GET` | `/api/v1/folders/{folder_id}/folders/` | Get all subfolders within a specified folder. | signed in (case access) |
| `POST` | `/api/v1/folders/{folder_id}/folders/` | Create a sub folder. | write: admin, lead, analyst |
| `POST` | `/api/v1/folders/{folder_id}/investigations/init` | Experimental AI investigation session (needs an external agent server). | write: admin, lead, analyst |
| `POST` | `/api/v1/folders/{folder_id}/investigations/run` | Run an agent to answer investigative questions. | write: admin, lead, analyst |
| `POST` | `/api/v1/folders/{folder_id}/investigations/{session_id}` | Experimental AI investigation event stream (needs an external agent server). | write: admin, lead, analyst |
| `POST` | `/api/v1/folders/{folder_id}/roles` | Share a folder. | write: admin, lead, analyst |
| `DELETE` | `/api/v1/folders/{folder_id}/roles/groups/{role_id}` | Stop sharing a folder with a group. | write: admin, lead, analyst |
| `GET` | `/api/v1/folders/{folder_id}/roles/me` | Your role on a folder (owner, editor, viewer). | signed in (case access) |
| `DELETE` | `/api/v1/folders/{folder_id}/roles/users/{role_id}` | Stop sharing a folder with a user. | write: admin, lead, analyst |

## Evidence and files

Upload, download, rename, previews, hashes, summaries, chat and SQL on files.

| Method | Path | What it does | Access |
|---|---|---|---|
| `POST` | `/api/v1/files/upload` | Uploads a file to the server. | write: admin, lead, analyst |
| `GET` | `/api/v1/files/{file_id}` | Get a file's metadata from the database. | signed in (case access) |
| `PATCH` | `/api/v1/files/{file_id}` | Rename a file (display name only; content and hashes unchanged). | write: admin, lead, analyst |
| `DELETE` | `/api/v1/files/{file_id}` | Delete a file. | write: admin, lead, analyst |
| `POST` | `/api/v1/files/{file_id}/chat` | Chat about a file using Server-Sent Events (SSE). | write: admin, lead, analyst |
| `GET` | `/api/v1/files/{file_id}/chat/history` | Get the latest file chat for a given file ID. | signed in (case access) |
| `GET` | `/api/v1/files/{file_id}/content` | Returns an HTML response with the file's content. | signed in (case access) |
| `GET` | `/api/v1/files/{file_id}/download` | Downloads a file's contents based on its ID. | signed in (case access) |
| `GET` | `/api/v1/files/{file_id}/download_stream` | Downloads a file using streaming. | signed in (case access) |
| `POST` | `/api/v1/files/{file_id}/sql/query` | Run a read-only SQL query on a SQLite or DuckDB file. | signed in (case access) |
| `POST` | `/api/v1/files/{file_id}/sql/query/generate` | Ask the local model to write a SQL query for a question. | signed in (case access) |
| `GET` | `/api/v1/files/{file_id}/sql/schemas` | Tables and columns of a SQLite or DuckDB file. | signed in (case access) |
| `POST` | `/api/v1/files/{file_id}/summaries` | Start a local-model summary of a file. | write: admin, lead, analyst |
| `GET` | `/api/v1/files/{file_id}/summaries/{summary_id}` | A file summary and its status. | signed in (case access) |
| `GET` | `/api/v1/files/{file_id}/workflows` | Workflows that used a file. | signed in (case access) |
| `GET` | `/api/v1/files/{file_id}/workflows/{workflow_id}/tasks/{task_id}` | A task of a workflow that used the file. | signed in (case access) |
| `POST` | `/api/v1/files/{file_id}/workflows/{workflow_id}/tasks/{task_id}/download` | Downloads a task result file based on its ID. | write: admin, lead, analyst |

## Workflows and templates

Build, copy, run and inspect workflows; templates; PDF reports.

| Method | Path | What it does | Access |
|---|---|---|---|
| `POST` | `/api/v1/folders/{folder_id}/workflows/` | Create a new workflow. | write: admin, lead, analyst |
| `GET` | `/api/v1/folders/{folder_id}/workflows/workflows` | Get all workflows for a folder. | signed in (case access) |
| `GET` | `/api/v1/folders/{folder_id}/workflows/{workflow_id}` | Get a workflow by ID. | signed in (case access) |
| `PATCH` | `/api/v1/folders/{folder_id}/workflows/{workflow_id}` | Update a workflow by ID. | write: admin, lead, analyst |
| `DELETE` | `/api/v1/folders/{folder_id}/workflows/{workflow_id}` | Delete a workflow by ID. | write: admin, lead, analyst |
| `POST` | `/api/v1/folders/{folder_id}/workflows/{workflow_id}/copy/` | Copy a workflow. | write: admin, lead, analyst |
| `GET` | `/api/v1/folders/{folder_id}/workflows/{workflow_id}/generate_name/` | Generate a name for a workflow. | signed in (case access) |
| `GET` | `/api/v1/folders/{folder_id}/workflows/{workflow_id}/report.pdf` | Download a PDF of what the workflow analysed and found, with file hashes. | signed in (case access) |
| `POST` | `/api/v1/folders/{folder_id}/workflows/{workflow_id}/run/` | Run a workflow. | write: admin, lead, analyst |
| `GET` | `/api/v1/folders/{folder_id}/workflows/{workflow_id}/status` | Get a workflow status by ID. | signed in (case access) |
| `POST` | `/api/v1/folders/{folder_id}/workflows/{workflow_id}/tasks/{task_id}/cancel` | Stop a pending or running task and the tasks waiting on its output. | write: admin, lead, analyst |
| `POST` | `/api/v1/folders/{folder_id}/workflows/{workflow_id}/tasks/{task_id}/retry` | Run a failed or cancelled task again, with its children, on the same input. | write: admin, lead, analyst |
| `GET` | `/api/v1/workflows/templates/` | Get all workflow templates (deleted ones are left out). | signed in |
| `POST` | `/api/v1/workflows/templates/` | Create a new workflow template. | write: admin, lead, analyst |
| `GET` | `/api/v1/workflows/templates/{template_id}` | Get workflow template by id. | signed in |
| `PATCH` | `/api/v1/workflows/templates/{template_id}` | Rename a workflow template, change its description or its spec. | write: admin, lead, analyst |
| `DELETE` | `/api/v1/workflows/templates/{template_id}` | Delete a workflow template. | write: admin, lead, analyst |
| `GET` | `/api/v1/workflows/{workflow_id}` | Get a workflow by ID. | signed in |
| `GET` | `/api/v1/workflows/{workflow_id}/report/` | Markdown report of a workflow. | signed in |

## Case tools

Timeline, chain of custody, evidence verification, case export ZIP.

| Method | Path | What it does | Access |
|---|---|---|---|
| `GET` | `/api/v1/cases/{folder_id}/custody` | Files with hashes and origin, and the audit events that touched the case. | signed in (case access) |
| `POST` | `/api/v1/cases/{folder_id}/custody/verify` | Re-hash every file of the case and compare with the hashes recorded when it was added. | signed in (case access) |
| `GET` | `/api/v1/cases/{folder_id}/export.zip` | One ZIP: custody record, timeline, evidence hashes, every report and a PDF per workflow. | signed in (case access) |
| `GET` | `/api/v1/cases/{folder_id}/timeline` | Every dated event the workers reported for this case, oldest first (UTC). | signed in (case access) |

## Dashboard

Home page summary: cases, flagged findings, recent activity, worker health.

| Method | Path | What it does | Access |
|---|---|---|---|
| `GET` | `/api/v1/dashboard/` | Open cases, flagged findings, recent activity and worker health for the home page. | signed in |

## Assistant

Built-in FAQ and the local-model case assistant.

| Method | Path | What it does | Access |
|---|---|---|---|
| `POST` | `/api/v1/assistant/chat` | Ask the assistant: greetings and FAQ offline, case or workflow summaries, FAQ-grounded answers. | signed in |
| `POST` | `/api/v1/assistant/chat/stream` | Like /chat, but streams the model's words as it writes them (NDJSON events). | signed in |
| `GET` | `/api/v1/assistant/faq` | The built-in FAQ (the same answers the assistant gives). | public |

## Users and API keys

Your profile, user search, your API keys.

| Method | Path | What it does | Access |
|---|---|---|---|
| `GET` | `/api/v1/users/me/` | Get the current user. | signed in |
| `GET` | `/api/v1/users/me/apikeys/` | Get the API keys for the current user. | signed in |
| `POST` | `/api/v1/users/me/apikeys/` | Create an API key for the current user. | write: admin, lead, analyst |
| `DELETE` | `/api/v1/users/me/apikeys/{apikey_id}` | Delete an API key for the current user. | write: admin, lead, analyst |
| `POST` | `/api/v1/users/search` | Search for users based on a search string. | signed in |

## Groups

Groups used for sharing cases.

| Method | Path | What it does | Access |
|---|---|---|---|
| `GET` | `/api/v1/groups/` | Get all groups. | signed in |
| `POST` | `/api/v1/groups/` | Create a new group, optionally adding users to it. | write: admin, lead, analyst |
| `DELETE` | `/api/v1/groups/{group_name}` | Delete a group. | write: admin, lead, analyst |
| `GET` | `/api/v1/groups/{group_name}/users` | Get all users in a group. | signed in |
| `POST` | `/api/v1/groups/{group_name}/users` | Add users to a group. | write: admin, lead, analyst |
| `DELETE` | `/api/v1/groups/{group_name}/users` | Remove users from a group. | write: admin, lead, analyst |

## Administration

Accounts, roles, approval, password resets, audit log.

| Method | Path | What it does | Access |
|---|---|---|---|
| `GET` | `/api/v1/admin/audit` | Newest audit entries first. | admin, lead, auditor |
| `GET` | `/api/v1/admin/roles` | Platform roles with their descriptions, in order of power. | admin |
| `GET` | `/api/v1/admin/users` | All human accounts: pending approvals first, then locked accounts. | admin |
| `POST` | `/api/v1/admin/users` | Create an active local account with a role. | admin |
| `PATCH` | `/api/v1/admin/users/{user_uuid}` | Change a user's role, approve or disable them, or rename them. | admin |
| `POST` | `/api/v1/admin/users/{user_uuid}/password` | Set a new password for a local account. | admin |
| `POST` | `/api/v1/admin/users/{user_uuid}/unlock` | Lift a sign-in lockout now and clear the failed sign-in count (audited as login.unlock). | admin |

## Maintenance

Retention clean-up of deleted files and empty folders.

| Method | Path | What it does | Access |
|---|---|---|---|
| `POST` | `/api/v1/maintenance/purge-deleted-files` | Permanently remove the stored content of deleted files. | admin |
| `POST` | `/api/v1/maintenance/soft-delete-empty-folders` | Mark folders with no files, workflows or subfolders as deleted. | admin |

## Workers and task queue

Registered tasks, worker status, active/scheduled/reserved tasks.

| Method | Path | What it does | Access |
|---|---|---|---|
| `GET` | `/api/v1/taskqueue/queues/active/` | Queues each worker listens on. | admin |
| `GET` | `/api/v1/taskqueue/tasks/active/` | Tasks running right now, per worker. | admin |
| `GET` | `/api/v1/taskqueue/tasks/registered` | Every task the workers offer (fills the workflow editor). | signed in |
| `GET` | `/api/v1/taskqueue/tasks/reserved/` | Tasks a worker has taken but not started. | admin |
| `GET` | `/api/v1/taskqueue/tasks/revoked/` | Tasks that were revoked (cancelled). | admin |
| `GET` | `/api/v1/taskqueue/tasks/scheduled/` | Tasks scheduled for later. | admin |
| `GET` | `/api/v1/taskqueue/workers/configurations/` | Celery configuration of each worker. | admin |
| `GET` | `/api/v1/taskqueue/workers/ping/` | Which workers answer right now. | admin |
| `GET` | `/api/v1/taskqueue/workers/reports/` | Celery report of each worker. | admin |
| `GET` | `/api/v1/taskqueue/workers/stats/` | Worker statistics (pool, processed tasks, uptime). | admin |

## Metrics

Prometheus-backed task metrics.

| Method | Path | What it does | Access |
|---|---|---|---|
| `POST` | `/api/v1/metrics/tasks` | Retrieves Celery task metrics from Prometheus based on user input. | write: admin, lead, analyst |

## Configuration

Server configuration the UI needs (active models, previews).

| Method | Path | What it does | Access |
|---|---|---|---|
| `GET` | `/api/v1/configs/system/` | Server settings the UI needs: active models, preview types. | signed in |

## API reference

This list of endpoints (the full schema is at /api/v1/openapi.json).

| Method | Path | What it does | Access |
|---|---|---|---|
| `GET` | `/api/v1/endpoints` | Every API endpoint grouped by category, with the access each one needs. | public |

## Storage

| Method | Path | What it does | Access |
|---|---|---|---|
| `GET` | `/api/v1/storage/providers` | Storage providers that evidence can be added from in place (not the default). | signed in |
| `GET` | `/api/v1/storage/providers/{provider}/files` | List one directory of a provider (directories first, then files, by name). | signed in |
| `POST` | `/api/v1/storage/providers/{provider}/import` | Add files from the provider to a folder without copying them. | write: admin, lead, analyst |
