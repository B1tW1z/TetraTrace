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
"""User management and audit log for TetraTrace admins."""

import uuid
from datetime import datetime
from typing import List, Optional
from uuid import UUID

import argon2
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from api.v1 import schemas
from auth.common import authenticated_as_admin, require_audit_reader
from datastores.sql.crud.user import (
    create_user_in_db,
    get_user_by_username_from_db,
    get_user_by_uuid_from_db,
)
from datastores.sql.database import get_db_connection
from datastores.sql.models.audit import AuditLog
from datastores.sql.models.user import User
from lib import login_lockout, platform_roles

router = APIRouter()
password_hasher = argon2.PasswordHasher()
MIN_PASSWORD_LENGTH = 10


class AdminUser(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: Optional[int] = None  # used to show template owners (TetraTrace admin tabs)
    uuid: UUID
    username: str
    display_name: str
    email: Optional[str] = None
    auth_method: str
    role: str
    is_active: bool
    is_admin: bool
    is_robot: bool
    created_at: Optional[datetime] = None
    locked_until: Optional[datetime] = None  # sign-in locked after repeated failures
    failed_sign_ins: int = 0  # failures that led to the current lock


class AdminUserCreate(BaseModel):
    username: str
    password: str
    display_name: Optional[str] = None
    email: Optional[str] = None
    role: str = platform_roles.ANALYST


class AdminUserUpdate(BaseModel):
    role: Optional[str] = None
    is_active: Optional[bool] = None
    display_name: Optional[str] = None


class PasswordReset(BaseModel):
    password: str


class AuditEntry(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    username: Optional[str] = None
    action: str
    method: str
    path: str
    status_code: int
    ip_address: Optional[str] = None
    detail: Optional[str] = None


def _to_admin_user(user: User, lock: Optional[login_lockout.LockState] = None) -> AdminUser:
    result = AdminUser.model_validate(user)
    result.role = platform_roles.effective_role(user)
    if lock and lock.locked:
        result.locked_until = lock.locked_until
        result.failed_sign_ins = lock.failures
    return result


def _client_ip(request: Request) -> Optional[str]:
    return request.client.host if request.client else None


def _get_user_or_404(db: Session, user_uuid: UUID) -> User:
    user = get_user_by_uuid_from_db(db, uuid=user_uuid)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user


def _check_role(role: str) -> None:
    if role not in platform_roles.PLATFORM_ROLES:
        raise HTTPException(
            status_code=422,
            detail=f"Unknown role '{role}'. Roles: {', '.join(platform_roles.PLATFORM_ROLES)}",
        )


def _check_password(password: str) -> None:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise HTTPException(
            status_code=422, detail=f"Password must be at least {MIN_PASSWORD_LENGTH} characters."
        )


@router.get("/roles")
def list_roles() -> List[dict]:
    """Platform roles with their descriptions, in order of power."""
    return [{"name": name, "description": text} for name, text in platform_roles.PLATFORM_ROLES.items()]


@router.get("/users")
def list_users(
    db: Session = Depends(get_db_connection),
    _admin: schemas.User = Depends(authenticated_as_admin),
) -> List[AdminUser]:
    """All human accounts: pending approvals first, then locked accounts."""
    users = db.query(User).filter(User.is_robot.is_(False)).all()
    locks = login_lockout.locked_usernames(db)
    users.sort(key=lambda u: (u.is_active, u.username not in locks, u.username.lower()))
    return [_to_admin_user(u, locks.get(u.username)) for u in users]


@router.post("/users", status_code=status.HTTP_201_CREATED)
def create_user(
    request_body: AdminUserCreate,
    db: Session = Depends(get_db_connection),
    _admin: schemas.User = Depends(authenticated_as_admin),
) -> AdminUser:
    """Create an active local account with a role."""
    _check_role(request_body.role)
    _check_password(request_body.password)
    username = request_body.username.strip()
    if not username:
        raise HTTPException(status_code=422, detail="Username is required.")
    if get_user_by_username_from_db(db, username):
        raise HTTPException(status_code=409, detail="That username is taken.")
    user = create_user_in_db(
        db,
        schemas.UserCreate(
            display_name=(request_body.display_name or username).strip(),
            username=username,
            email=request_body.email or None,
            password_hash=password_hasher.hash(request_body.password),
            password_hash_algorithm="argon2id",
            auth_method="local",
            uuid=uuid.uuid4(),
            is_admin=request_body.role == platform_roles.ADMIN,
            role=request_body.role,
        ),
    )
    return _to_admin_user(user)


@router.patch("/users/{user_uuid}")
def update_user(
    user_uuid: UUID,
    request_body: AdminUserUpdate,
    db: Session = Depends(get_db_connection),
    admin: schemas.User = Depends(authenticated_as_admin),
) -> AdminUser:
    """Change a user's role, approve or disable them, or rename them."""
    user = _get_user_or_404(db, user_uuid)
    is_self = user.id == admin.id
    if request_body.role is not None:
        _check_role(request_body.role)
        if is_self and request_body.role != platform_roles.ADMIN:
            raise HTTPException(status_code=400, detail="You cannot remove your own admin role.")
        user.role = request_body.role
        user.is_admin = request_body.role == platform_roles.ADMIN
    if request_body.is_active is not None:
        if is_self and not request_body.is_active:
            raise HTTPException(status_code=400, detail="You cannot disable your own account.")
        user.is_active = request_body.is_active
    if request_body.display_name:
        user.display_name = request_body.display_name.strip()
    db.add(user)
    db.commit()
    db.refresh(user)
    return _to_admin_user(user)


@router.post("/users/{user_uuid}/unlock")
def unlock_user(
    user_uuid: UUID,
    request: Request,
    db: Session = Depends(get_db_connection),
    admin: schemas.User = Depends(authenticated_as_admin),
) -> dict:
    """Lift a sign-in lockout now and clear the failed sign-in count (audited as login.unlock)."""
    user = _get_user_or_404(db, user_uuid)
    was_locked = login_lockout.unlock(db, user, by=admin.username, ip_address=_client_ip(request))
    return {"username": user.username, "was_locked": was_locked}


@router.post("/users/{user_uuid}/password", status_code=status.HTTP_204_NO_CONTENT)
def reset_password(
    user_uuid: UUID,
    request_body: PasswordReset,
    request: Request,
    db: Session = Depends(get_db_connection),
    admin: schemas.User = Depends(authenticated_as_admin),
) -> None:
    """Set a new password for a local account. This also lifts a sign-in lockout."""
    user = _get_user_or_404(db, user_uuid)
    if user.auth_method != "local":
        raise HTTPException(status_code=400, detail="Only local accounts have a password here.")
    _check_password(request_body.password)
    user.password_hash = password_hasher.hash(request_body.password)
    user.password_hash_algorithm = "argon2id"
    db.add(user)
    db.commit()
    login_lockout.unlock(db, user, by=admin.username, reason="password reset by an admin",
                         ip_address=_client_ip(request))


@router.get("/audit")
def audit_log(
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    username: Optional[str] = None,
    action: Optional[str] = None,
    db: Session = Depends(get_db_connection),
    _reader: schemas.User = Depends(require_audit_reader),
) -> List[AuditEntry]:
    """Newest audit entries first. Admins, leads and auditors."""
    query = db.query(AuditLog)
    if username:
        query = query.filter(AuditLog.username == username)
    if action:
        query = query.filter(AuditLog.action == action)
    return query.order_by(AuditLog.id.desc()).offset(offset).limit(limit).all()
