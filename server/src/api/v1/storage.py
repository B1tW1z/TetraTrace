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
"""Analyse evidence in place: browse a storage provider (e.g. a read-only share of
disk images) and add its files to a folder without copying them.

An added file is a normal File row with storage_provider and storage_key (the path
inside the provider) set; File.path then points into the share, so workflows, the
file view, downloads and hashing read the original. Deleting or purging such a file
never removes the original (see models/file.py and lib/retention.py).

The server and every worker must see the share at the provider's path; see
deployment/Dockerfile/docker-compose.evidence.yml and the README.
"""

import os
import stat
import uuid
from typing import List, Optional

import magic
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from api.v1 import schemas
from auth.common import get_current_active_user
from config import get_config
from datastores.sql.crud.authz import check_user_access
from datastores.sql.crud.folder import get_folder_from_db
from datastores.sql.database import get_db_connection
from datastores.sql.models.file import File
from datastores.sql.models.role import Role
from datastores.sql.models.user import UserRole
from lib import platform_roles
from lib.file_hashes import generate_hashes

router = APIRouter()

MAX_ENTRIES = 5000
MAX_IMPORT = 500


def _providers() -> dict:
    return get_config().get("server", {}).get("storage", {}).get("providers", {}) or {}


def _evidence_providers() -> dict:
    """Providers whose files can be browsed and added in place: every provider except
    the default one(s), which hold TetraTrace's own uuid-named files."""
    providers = _providers()
    default = providers.get("default")
    return {
        name: settings
        for name, settings in providers.items()
        if isinstance(settings, dict) and name not in {default, "server_default"} and settings.get("path")
    }


def _provider_or_404(name: str) -> dict:
    provider = _evidence_providers().get(name)
    if not provider:
        raise HTTPException(status_code=404, detail=f"No evidence storage provider named '{name}'.")
    return provider


def _resolve(base: str, relative: str) -> tuple[str, str]:
    """(absolute real path, normalised relative key) inside base; 400 if it escapes."""
    base_real = os.path.realpath(base)
    relative = (relative or "").replace("\\", "/").strip("/")
    target = os.path.realpath(os.path.join(base_real, relative))
    if target != base_real and not target.startswith(base_real + os.sep):
        raise HTTPException(status_code=400, detail="Path is outside the storage provider.")
    key = os.path.relpath(target, base_real).replace(os.sep, "/")
    return target, "" if key == "." else key


def _require_writer(user) -> None:
    if not platform_roles.can_write(user):
        raise HTTPException(status_code=403, detail="Your role is read-only.")


class StorageProvider(BaseModel):
    name: str
    display_name: str
    description: Optional[str] = None
    mode: str
    available: bool = Field(description="The path exists inside the server container.")


class StorageEntry(BaseModel):
    name: str
    path: str = Field(description="Path inside the provider; send it back to /import.")
    is_dir: bool
    size: Optional[int] = None


class StorageListing(BaseModel):
    provider: str
    path: str
    entries: List[StorageEntry]
    truncated: bool = False


class StorageImportRequest(BaseModel):
    folder_id: int
    paths: List[str] = Field(min_length=1, max_length=MAX_IMPORT)


class StorageImportedFile(BaseModel):
    id: int
    display_name: str
    filesize: int
    folder_id: int
    storage_provider: str
    storage_key: str


@router.get("/providers")
def list_providers(
    current_user: schemas.User = Depends(get_current_active_user),
) -> List[StorageProvider]:
    """Storage providers that evidence can be added from in place (not the default)."""
    return [
        StorageProvider(
            name=name,
            display_name=settings.get("display_name") or name,
            description=settings.get("description"),
            mode=str(settings.get("mode", "rw")),
            available=os.path.isdir(settings["path"]),
        )
        for name, settings in _evidence_providers().items()
    ]


@router.get("/providers/{provider}/files")
def browse_provider(
    provider: str,
    path: str = Query(default="", description="Directory inside the provider; empty = top."),
    current_user: schemas.User = Depends(get_current_active_user),
) -> StorageListing:
    """List one directory of a provider (directories first, then files, by name)."""
    _require_writer(current_user)
    settings = _provider_or_404(provider)
    directory, key = _resolve(settings["path"], path)
    if not os.path.isdir(directory):
        raise HTTPException(status_code=404, detail="Directory not found.")
    entries = []
    truncated = False
    with os.scandir(directory) as it:
        for entry in it:
            if len(entries) >= MAX_ENTRIES:
                truncated = True
                break
            try:
                info = entry.stat()  # follows symlinks; skip ones that leave the share
                _resolve(settings["path"], f"{key}/{entry.name}")
            except (OSError, HTTPException):
                continue
            is_dir = stat.S_ISDIR(info.st_mode)
            if not is_dir and not stat.S_ISREG(info.st_mode):
                continue
            entries.append(
                StorageEntry(
                    name=entry.name,
                    path=f"{key}/{entry.name}".lstrip("/"),
                    is_dir=is_dir,
                    size=None if is_dir else info.st_size,
                )
            )
    entries.sort(key=lambda e: (not e.is_dir, e.name.lower()))
    return StorageListing(provider=provider, path=key, entries=entries, truncated=truncated)


@router.post("/providers/{provider}/import", status_code=201)
def import_from_provider(
    provider: str,
    request_body: StorageImportRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db_connection),
    current_user: schemas.User = Depends(get_current_active_user),
) -> List[StorageImportedFile]:
    """Add files from the provider to a folder without copying them.

    Needs Editor or Owner on the folder. Hashes are computed in the background.
    """
    _require_writer(current_user)
    settings = _provider_or_404(provider)
    folder = get_folder_from_db(db, request_body.folder_id)
    if not folder or getattr(folder, "is_deleted", False):
        raise HTTPException(status_code=404, detail="Folder not found.")
    if not check_user_access(db, current_user, [Role.EDITOR, Role.OWNER], folder=folder):
        raise HTTPException(status_code=403, detail="You need Editor or Owner on the folder.")

    resolved = []
    for relative in request_body.paths:
        absolute, key = _resolve(settings["path"], relative)
        if not key or not os.path.isfile(absolute):
            raise HTTPException(status_code=404, detail=f"Not a file in the provider: {relative}")
        resolved.append((absolute, key))

    created = []
    for absolute, key in resolved:
        name = os.path.basename(key)
        extension = os.path.splitext(name)[1].lstrip(".")
        new_file = File(
            display_name=name,
            filename=name,
            uuid=uuid.uuid4(),
            extension=extension,
            original_path=key,
            data_type="file:generic",
            filesize=os.path.getsize(absolute),
            magic_text=magic.from_file(absolute),
            magic_mime=magic.from_file(absolute, mime=True),
            storage_provider=provider,
            storage_key=key,
            folder_id=folder.id,
            user_id=current_user.id,
        )
        db.add(new_file)
        db.flush()
        db.add(UserRole(user_id=current_user.id, file_id=new_file.id, role=Role.OWNER))
        created.append(new_file)
    db.commit()
    for new_file in created:
        background_tasks.add_task(generate_hashes, file_id=new_file.id)
    return [
        StorageImportedFile(
            id=f.id,
            display_name=f.display_name,
            filesize=f.filesize,
            folder_id=f.folder_id,
            storage_provider=f.storage_provider,
            storage_key=f.storage_key,
        )
        for f in created
    ]
