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
"""Admin-only retention clean-up: the API side of the admin CLI's
purge-deleted-files and soft-delete-empty-folders (same code, lib/retention.py).

Both default to a dry run; send {"dry_run": false} to act. Every call is a POST
and so lands in the audit log.
"""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from api.v1 import schemas
from auth.common import authenticated_as_admin
from datastores.sql.database import get_db_connection
from lib import retention

router = APIRouter()


class RetentionRequest(BaseModel):
    retention: Optional[str] = Field(
        default=None,
        description="Only items at least this old, e.g. '30D' (m, h, D, W, M = 30 days, Y). "
        "Empty = no age limit.",
        examples=["30D"],
    )
    dry_run: bool = Field(default=True, description="Only report what would happen.")


@router.post("/purge-deleted-files")
async def purge_deleted_files(
    request_body: RetentionRequest,
    db: Session = Depends(get_db_connection),
    _admin: schemas.User = Depends(authenticated_as_admin),
) -> dict:
    """Permanently remove the stored content of deleted files.

    Response: dry_run, cutoff (ISO time or null), matched_files, matched_bytes (what is
    or was eligible), purged_files, freed_bytes, references_kept (evidence referenced in
    place, e.g. on a read-only share: marked purged, original kept), missing_on_disk,
    errors (list of strings).
    """
    try:
        result = await run_in_threadpool(
            retention.purge_deleted_files, db, request_body.retention, request_body.dry_run
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error))
    return result.to_dict()


@router.post("/soft-delete-empty-folders")
async def soft_delete_empty_folders(
    request_body: RetentionRequest,
    db: Session = Depends(get_db_connection),
    _admin: schemas.User = Depends(authenticated_as_admin),
) -> dict:
    """Mark folders with no files, workflows or subfolders as deleted.

    Response: dry_run, cutoff, count, folders [{id, display_name, created_at}].
    """
    try:
        return await run_in_threadpool(
            retention.soft_delete_empty_folders, db, request_body.retention, request_body.dry_run
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error))
