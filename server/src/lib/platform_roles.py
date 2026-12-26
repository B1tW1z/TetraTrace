# TetraTrace — b1tw1z:3
# Copyright 2026 TetraTrace contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
"""TetraTrace platform roles.

Platform roles decide what a user may do anywhere in TetraTrace. They sit on top
of the per-folder roles (Owner/Editor/Viewer), which still decide *which* cases a
user can see: a read-only platform role makes every case read-only for that user.

    admin    Everything, including user management and the audit log.
    lead     Analyst rights plus reading the audit log.
    analyst  Create cases, upload evidence, build and run workflows. The default.
    auditor  Read-only access to the cases shared with them, plus the audit log.
    viewer   Read-only access to the cases shared with them.
"""

ADMIN = "admin"
LEAD = "lead"
ANALYST = "analyst"
AUDITOR = "auditor"
VIEWER = "viewer"

PLATFORM_ROLES = {
    ADMIN: "Everything, including user management and the audit log",
    LEAD: "Analyst rights plus reading the audit log",
    ANALYST: "Create cases, upload evidence, build and run workflows",
    AUDITOR: "Read-only access to shared cases, plus the audit log",
    VIEWER: "Read-only access to shared cases",
}
DEFAULT_ROLE = ANALYST

READ_ONLY_ROLES = {AUDITOR, VIEWER}
AUDIT_READERS = {ADMIN, LEAD, AUDITOR}

# Requests that never change data. POST endpoints that only read (search, SQL
# queries over a file, generating a query) are listed by path suffix.
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
# The assistant only reads; custody verification re-hashes and logs itself (evidence.verify).
READ_ONLY_POST_SUFFIXES = ("/search", "/sql/query", "/sql/query/", "/sql/query/generate", "/sql/generate", "/sql/generate/",
                           "/assistant/chat", "/assistant/chat/stream", "/custody/verify")


def effective_role(user) -> str:
    """The user's platform role. The legacy is_admin flag always means admin."""
    if getattr(user, "is_admin", False):
        return ADMIN
    role = getattr(user, "role", None)
    return role if role in PLATFORM_ROLES else DEFAULT_ROLE


def can_write(user) -> bool:
    return effective_role(user) not in READ_ONLY_ROLES


def can_read_audit_log(user) -> bool:
    return effective_role(user) in AUDIT_READERS


def is_write_request(method: str, path: str) -> bool:
    """Whether an API request changes data."""
    if method.upper() in SAFE_METHODS:
        return False
    if method.upper() == "POST" and path.rstrip("/").endswith(
        tuple(s.rstrip("/") for s in READ_ONLY_POST_SUFFIXES)
    ):
        return False
    return True
