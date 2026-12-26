# TetraTrace — b1tw1z:3
"""Locks local sign-in for a username after repeated failed attempts.

Configured in settings.toml (a missing section means enabled with these values):

    [auth.lockout]
    enabled = true
    max_failures = 5      # failed sign-ins ...
    window_minutes = 15   # ... within this many minutes lock the username
    lock_minutes = 15     # for this long

The state lives in the audit log, which already records every sign-in with its status
code, username and IP (main.audit_log_middleware). That keeps it durable (it survives
server and Redis restarts), shared by every server process, visible to admins and needs
no new table or migration:

    login        401  a failed sign-in (wrong password or unknown username)
    login        200  a successful sign-in: the count starts again
    login        429  an attempt refused while locked (the password was not checked)
    login.locked 429  the lock started; written here, with the IPs of the failures
    login.unlock 200  an admin unlocked the account or reset its password

Unknown usernames are counted and locked exactly like real ones, so the responses do not
reveal which accounts exist. Entries are ordered by id (ids only grow), so ties in the
timestamps do not matter.
"""

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from sqlalchemy import and_, func, or_
from sqlalchemy.orm import Session

from config import config
from datastores.sql.models.audit import AuditLog

LOGIN = "login"
LOCKED = "login.locked"
UNLOCK = "login.unlock"
LOGIN_PATH = "/auth/local"

DEFAULTS = {"enabled": True, "max_failures": 5, "window_minutes": 15, "lock_minutes": 15}


def settings() -> dict:
    """The lockout policy from settings.toml, with defaults for anything missing."""
    raw = config.get("auth", {}).get("lockout", {}) or {}
    result = dict(DEFAULTS)
    if "enabled" in raw:
        result["enabled"] = bool(raw["enabled"])
    for key in ("max_failures", "window_minutes", "lock_minutes"):
        try:
            value = int(raw.get(key, DEFAULTS[key]))
        except (TypeError, ValueError):
            value = DEFAULTS[key]
        result[key] = value if value > 0 else DEFAULTS[key]
    return result


@dataclass
class LockState:
    username: str
    failures: int = 0  # failed sign-ins that count towards the next lock
    locked_until: datetime | None = None
    ip_addresses: list[str] = field(default_factory=list)

    @property
    def locked(self) -> bool:
        return self.locked_until is not None

    def retry_after_seconds(self, now: datetime | None = None) -> int:
        if not self.locked_until:
            return 0
        now = now or _now()
        return max(1, int((self.locked_until - now).total_seconds() + 0.999))


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(value: datetime) -> datetime:
    # Postgres returns aware timestamps; SQLite (tests) returns naive UTC ones.
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def get_state(db: Session, username: str, now: datetime | None = None) -> LockState:
    """Whether the username is locked now, and how many failures count so far."""
    policy = settings()
    state = LockState(username=username)
    if not policy["enabled"] or not username:
        return state
    now = now or _now()

    # The last success or unlock: nothing before it counts.
    reset_id = (
        db.query(func.max(AuditLog.id))
        .filter(
            AuditLog.username == username,
            or_(
                and_(AuditLog.action == LOGIN, AuditLog.status_code == 200),
                AuditLog.action == UNLOCK,
            ),
        )
        .scalar()
    ) or 0

    last_lock = (
        db.query(AuditLog)
        .filter(AuditLog.username == username, AuditLog.action == LOCKED, AuditLog.id > reset_id)
        .order_by(AuditLog.id.desc())
        .first()
    )
    since_id = reset_id
    if last_lock is not None:
        until = _aware(last_lock.created_at) + timedelta(minutes=policy["lock_minutes"])
        if until > now:
            state.locked_until = until
            # The lock entry's detail (written by record_failure) says what led to it.
            found = re.search(r"after (\d+) failed .* from (.*)$", last_lock.detail or "")
            if found:
                state.failures = int(found.group(1))
                state.ip_addresses = [ip for ip in found.group(2).split(", ") if ip != "unknown address"]
            return state
        since_id = last_lock.id  # an expired lock: count afresh from it

    window_start = now - timedelta(minutes=policy["window_minutes"])
    failures = (
        db.query(AuditLog.created_at, AuditLog.ip_address)
        .filter(
            AuditLog.username == username,
            AuditLog.action == LOGIN,
            AuditLog.status_code == 401,
            AuditLog.id > since_id,
            AuditLog.created_at >= window_start,
        )
        .order_by(AuditLog.id.desc())
        .limit(max(policy["max_failures"] * 4, 50))
        .all()
    )
    recent = [f for f in failures if _aware(f.created_at) >= window_start]
    state.failures = len(recent)
    state.ip_addresses = sorted({f.ip_address for f in recent if f.ip_address})
    return state


def record_failure(db: Session, state: LockState, ip_address: str | None, now: datetime | None = None) -> LockState:
    """Called on a failed sign-in (before the audit middleware logs it).

    If this failure reaches the limit, writes the login.locked entry and returns the
    locked state; otherwise returns the state with the failure counted.
    """
    policy = settings()
    if not policy["enabled"]:
        return state
    now = now or _now()
    failures = state.failures + 1
    ips = sorted(set(state.ip_addresses) | ({ip_address} if ip_address else set()))
    if failures < policy["max_failures"]:
        return LockState(state.username, failures=failures, ip_addresses=ips)
    until = now + timedelta(minutes=policy["lock_minutes"])
    db.add(
        AuditLog(
            username=state.username,
            action=LOCKED,
            method="POST",
            path=LOGIN_PATH,
            status_code=429,
            ip_address=ip_address,
            detail=(
                f"Locked for {policy['lock_minutes']} min after {failures} failed sign-ins within "
                f"{policy['window_minutes']} min from {', '.join(ips) or 'unknown address'}"
            ),
        )
    )
    db.commit()
    return LockState(state.username, failures=failures, locked_until=until, ip_addresses=ips)


def unlock(db: Session, user, by: str, reason: str = "unlocked by an admin", ip_address: str | None = None) -> bool:
    """Clears the lock and the failure count of a user. Returns whether it was locked."""
    was_locked = get_state(db, user.username).locked
    db.add(
        AuditLog(
            user_id=user.id,
            username=user.username,
            action=UNLOCK,
            method="POST",
            path=LOGIN_PATH,
            status_code=200,
            ip_address=ip_address,
            detail=f"{reason} ({by})" + ("" if was_locked else "; it was not locked"),
        )
    )
    db.commit()
    return was_locked


def locked_usernames(db: Session, now: datetime | None = None) -> dict[str, LockState]:
    """Every username locked right now (for the admin page)."""
    policy = settings()
    if not policy["enabled"]:
        return {}
    now = now or _now()
    # A lock can only be active if it started within lock_minutes (plus a little clock slack).
    since = now - timedelta(minutes=policy["lock_minutes"] + 1)
    names = {
        name
        for (name,) in db.query(AuditLog.username)
        .filter(AuditLog.action == LOCKED, AuditLog.created_at >= since)
        .distinct()
        .all()
        if name
    }
    result = {}
    for name in names:
        state = get_state(db, name, now)
        if state.locked:
            result[name] = state
    return result


def message(state: LockState, now: datetime | None = None) -> str:
    """What the sign-in page shows while a username is locked."""
    seconds = state.retry_after_seconds(now)
    minutes = max(1, (seconds + 59) // 60)
    until = state.locked_until.astimezone(timezone.utc).strftime("%H:%M UTC")
    return (
        f"Too many failed sign-in attempts. Sign-in for this username is locked for {minutes} more "
        f"minute{'s' if minutes != 1 else ''} (until {until}). Try again later, or ask an admin to unlock it."
    )
