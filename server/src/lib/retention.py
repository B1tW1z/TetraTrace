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
"""Retention clean-up shared by the admin CLI (admin.py) and the maintenance API.

- purge_deleted_files: removes the stored content of files that were deleted in the
  UI (soft-deleted) and marks them purged. Files that only reference evidence on
  another storage provider (storage_key set, e.g. a read-only share analysed in place)
  or that live on a read-only provider are only marked: the original is never touched.
- soft_delete_empty_folders: marks folders without files, workflows or subfolders as
  deleted.
"""

import logging
import os
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Callable, Optional

from sqlalchemy import and_, func, select, update
from sqlalchemy.orm import Session

from config import get_config
from datastores.sql.models.file import File
from datastores.sql.models.folder import Folder

logger = logging.getLogger(__name__)

_UNITS = {
    "m": lambda v: timedelta(minutes=v),
    "h": lambda v: timedelta(hours=v),
    "D": lambda v: timedelta(days=v),
    "d": lambda v: timedelta(days=v),
    "W": lambda v: timedelta(weeks=v),
    "w": lambda v: timedelta(weeks=v),
    "M": lambda v: timedelta(days=v * 30),  # approximate
    "Y": lambda v: timedelta(days=v * 365),  # approximate
    "y": lambda v: timedelta(days=v * 365),
}


def parse_retention(retention: str) -> timedelta:
    """'30D' / '30d' -> 30 days. Units: m(inutes) h D/d W/w M(onths, 30 days) Y/y.

    Raises ValueError for anything else.
    """
    match = re.fullmatch(r"\s*(\d+)\s*([mhDdWwMYy])\s*", retention or "")
    if not match:
        raise ValueError(
            "Invalid retention time. Use <number><unit>, unit one of m (minutes), h, D, W, "
            "M (months), Y; e.g. 30D."
        )
    return _UNITS[match.group(2)](int(match.group(1)))


def _cutoff(retention: Optional[str]) -> Optional[datetime]:
    if not retention:
        return None
    return datetime.now(timezone.utc) - parse_retention(retention)


def _read_only_providers() -> set[str]:
    providers = get_config().get("server", {}).get("storage", {}).get("providers", {}) or {}
    return {
        name
        for name, settings in providers.items()
        if isinstance(settings, dict) and str(settings.get("mode", "rw")).lower() == "ro"
    }


@dataclass
class PurgeResult:
    dry_run: bool
    cutoff: Optional[str]
    matched_files: int = 0
    matched_bytes: int = 0
    purged_files: int = 0
    freed_bytes: int = 0
    references_kept: int = 0  # evidence referenced in place: marked purged, original kept
    missing_on_disk: int = 0  # already gone; marked purged
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def purge_deleted_files(
    db: Session,
    retention: Optional[str] = None,
    dry_run: bool = True,
    batch_size: int = 1000,
    progress: Callable[[str], None] = lambda message: None,
) -> PurgeResult:
    """Permanently remove the content of soft-deleted files.

    Args:
        retention: only files deleted at least this long ago (e.g. "30D"); None = all.
        dry_run: only count what would be purged.
        progress: called with a line of text after each batch (the CLI prints it).

    Raises:
        ValueError: invalid retention.
    """
    cutoff = _cutoff(retention)
    filters = [File.is_deleted.is_(True), File.is_purged.is_(False)]
    if cutoff is not None:
        filters.append(File.deleted_at <= cutoff)
    result = PurgeResult(dry_run=dry_run, cutoff=cutoff.isoformat() if cutoff else None)

    count, total = db.execute(select(func.count(File.id), func.sum(File.filesize)).where(and_(*filters))).first()
    result.matched_files = count or 0
    result.matched_bytes = int(total or 0)
    if dry_run or not result.matched_files:
        return result

    read_only = _read_only_providers()
    purged_ids: list[int] = []
    ids = db.execute(select(File.id).where(and_(*filters)).order_by(File.id)).scalars().all()
    for start in range(0, len(ids), batch_size):
        for file in db.execute(select(File).where(File.id.in_(ids[start : start + batch_size]))).scalars():
            if file.storage_provider and (file.storage_key or file.storage_provider in read_only):
                result.references_kept += 1
                purged_ids.append(file.id)
                continue
            try:
                path = file.path
            except Exception as error:  # e.g. provider removed from the config
                result.errors.append(f"File {file.id}: cannot resolve its path ({error})")
                continue
            if not os.path.exists(path):
                result.missing_on_disk += 1
                purged_ids.append(file.id)
                continue
            try:
                size = os.path.getsize(path)
                os.remove(path)
            except OSError as error:
                result.errors.append(f"File {file.id}: {error}")
                continue
            result.freed_bytes += size
            purged_ids.append(file.id)
        progress(f"Processed {min(start + batch_size, len(ids))}/{len(ids)} files")

    if purged_ids:
        try:
            db.execute(
                update(File)
                .where(File.id.in_(purged_ids))
                .values(is_purged=True, purged_at=func.now())
                .execution_options(synchronize_session=False)
            )
            db.commit()
        except Exception:
            db.rollback()
            raise
    result.purged_files = len(purged_ids)
    return result


def find_empty_folders(db: Session, retention: Optional[str] = None) -> list[Folder]:
    """Active folders with no files, workflows or subfolders (deleted ones included)."""
    cutoff = _cutoff(retention)
    query = select(Folder).where(
        Folder.is_deleted.is_(False),
        ~Folder.files.any(),
        ~Folder.workflows.any(),
        ~Folder.children.any(),
    )
    if cutoff is not None:
        query = query.where(Folder.created_at <= cutoff)
    return list(db.execute(query).scalars().all())


def soft_delete_empty_folders(db: Session, retention: Optional[str] = None, dry_run: bool = True) -> dict:
    """Mark empty folders deleted. Returns {dry_run, cutoff, count, folders: [...]}."""
    cutoff = _cutoff(retention)
    folders = find_empty_folders(db, retention)
    listed = [
        {
            "id": folder.id,
            "display_name": folder.display_name,
            "created_at": folder.created_at.isoformat() if folder.created_at else None,
        }
        for folder in folders
    ]
    if folders and not dry_run:
        try:
            for folder in folders:
                folder.soft_delete()
            db.commit()
        except Exception:
            db.rollback()
            raise
    return {
        "dry_run": dry_run,
        "cutoff": cutoff.isoformat() if cutoff else None,
        "count": len(folders),
        "folders": listed,
    }
