import re
import uuid

import argon2
from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session
from starlette.responses import Response

from config import config
from api.v1 import schemas
from datastores.sql.crud.user import create_user_in_db, get_user_by_username_from_db
from lib import login_lockout, platform_roles
from datastores.sql.database import get_db_connection

from .common import create_jwt_token, generate_csrf_token, UI_SERVER_URL

router = APIRouter()
password_hasher = argon2.PasswordHasher()

REFRESH_TOKEN_EXPIRE_MINUTES = config["auth"]["jwt_cookie_refresh_expire_minutes"]
ACCESS_TOKEN_EXPIRE_MINUTES = config["auth"]["jwt_cookie_access_expire_minutes"]


# Checked for unknown usernames so they take as long as real ones (no user enumeration).
_DUMMY_HASH = argon2.PasswordHasher().hash(uuid.uuid4().hex)


def _raise_locked(lock: login_lockout.LockState):
    raise HTTPException(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        detail=login_lockout.message(lock),
        headers={"Retry-After": str(lock.retry_after_seconds())},
    )


@router.post("/auth/local")
async def auth_local(
    request: Request,
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db_connection),
):
    """Authenticates a user with local username and password.

    Args:
        request (Request): The FastAPI request object.
        form_data (OAuth2PasswordRequestForm): Contains the username and password.
        db (Session): The database session object.

    Returns:
        RedirectResponse: A redirect response to the UI server with the JWT access token
        set as a cookie.

    Raises:
        HTTPException: If the username or password is invalid.
    """
    username = form_data.username[:128]
    request.state.audit_username = username
    ip_address = request.client.host if request.client else None

    # Locked: refuse without looking at the password (or whether the user exists).
    lock = login_lockout.get_state(db, username)
    if lock.locked:
        _raise_locked(lock)

    db_user = get_user_by_username_from_db(db, username=form_data.username)
    stored_hash = getattr(db_user, "password_hash", None) if db_user else None
    try:
        # Unknown usernames (and accounts without a password) get the same slow hash check.
        password_hasher.verify(stored_hash or _DUMMY_HASH, form_data.password)
        if not stored_hash:
            raise argon2.exceptions.VerifyMismatchError()
    except (argon2.exceptions.VerificationError, argon2.exceptions.InvalidHashError):
        lock = login_lockout.record_failure(db, lock, ip_address)
        if lock.locked:
            _raise_locked(lock)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
        )
    request.state.audit_user = (db_user.id, db_user.username)
    if not db_user.is_active:
        # Checked after the password so this does not reveal which accounts exist.
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account is not active yet. An admin has to approve it.",
        )

    # Create JWT access token with default expiry time.
    refresh_token = create_jwt_token(
        audience="browser-client",
        expire_minutes=REFRESH_TOKEN_EXPIRE_MINUTES,
        subject=db_user.uuid.hex,
        token_type="refresh",
    )

    # Create JWT access token with default expiry time.
    access_token = create_jwt_token(
        audience="browser-client",
        expire_minutes=ACCESS_TOKEN_EXPIRE_MINUTES,
        subject=db_user.uuid.hex,
        token_type="access",
    )

    # Create response redirect
    response = Response()

    # Set the JWT cookie in the response
    response.set_cookie(key="refresh_token", value=refresh_token, httponly=True)
    response.set_cookie(key="access_token", value=access_token, httponly=True)
    response.set_cookie(key="csrf_token", value=generate_csrf_token(), httponly=True)

    return response


# --- Self-registration -----------------------------------------------------------
# Configured in settings.toml:
#   [auth.registration]
#   enabled = true            # show "Create account" on the sign-in page
#   require_approval = true   # new accounts stay inactive until an admin approves them
#   default_role = "viewer"   # platform role given to new accounts
USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{2,63}$")
MIN_PASSWORD_LENGTH = 10


def registration_settings() -> dict:
    settings = config.get("auth", {}).get("registration", {})
    default_role = settings.get("default_role", platform_roles.VIEWER)
    if default_role not in platform_roles.PLATFORM_ROLES or default_role == platform_roles.ADMIN:
        default_role = platform_roles.VIEWER  # never hand out admin by registration
    return {
        "enabled": bool(settings.get("enabled", False)),
        "require_approval": bool(settings.get("require_approval", True)),
        "default_role": default_role,
    }


class RegistrationRequest(BaseModel):
    username: str
    password: str
    display_name: str | None = None
    email: str | None = None


@router.get("/auth/registration")
def registration_info():
    """Tells the sign-in page whether it may offer "Create account"."""
    settings = registration_settings()
    return {"enabled": settings["enabled"], "require_approval": settings["require_approval"]}


@router.post("/auth/register", status_code=status.HTTP_201_CREATED)
def register(
    registration: RegistrationRequest,
    request: Request,
    db: Session = Depends(get_db_connection),
):
    """Creates a local account. Inactive until an admin approves it, if configured."""
    settings = registration_settings()
    if not settings["enabled"]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Registration is disabled")

    username = registration.username.strip()
    request.state.audit_username = username[:128]
    if not USERNAME_PATTERN.match(username):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Username must be 3-64 characters: letters, digits, dot, dash or underscore.",
        )
    if len(registration.password) < MIN_PASSWORD_LENGTH:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Password must be at least {MIN_PASSWORD_LENGTH} characters.",
        )
    if get_user_by_username_from_db(db, username):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="That username is taken.")

    active = not settings["require_approval"]
    create_user_in_db(
        db,
        schemas.UserCreate(
            display_name=(registration.display_name or username).strip()[:128],
            username=username,
            email=(registration.email or None),
            password_hash=password_hasher.hash(registration.password),
            password_hash_algorithm="argon2id",
            auth_method="local",
            uuid=uuid.uuid4(),
            is_active=active,
            role=settings["default_role"],
        ),
    )
    return {
        "username": username,
        "active": active,
        "detail": (
            "Account created. You can sign in now."
            if active
            else "Account created. An admin has to approve it before you can sign in."
        ),
    }
