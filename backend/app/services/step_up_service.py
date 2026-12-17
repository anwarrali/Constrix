from __future__ import annotations

import hmac
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from hashlib import sha256

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import DEVELOPMENT_ENVIRONMENTS, settings
from app.models.step_up import OtpChallenge, StepUpGrant
from app.models.user import User
from app.services import rate_limit_service
from app.services.audit_service import record_audit
from app.services.email_service import send_step_up_code_email


@dataclass(frozen=True)
class StepUpPurpose:
    code: str
    label: str
    related_permission: str | None = None
    session_scoped: bool = False
    permission_editing: bool = False


PURPOSES: dict[str, StepUpPurpose] = {
    purpose.code: purpose
    for purpose in (
        StepUpPurpose("security.change_password", "Change your password"),
        StepUpPurpose("admin.change_user_role", "Change a user's role", "platform.manage_users",
                      permission_editing=True),
        StepUpPurpose("admin.deactivate_user", "Deactivate a user", "platform.manage_users"),
        StepUpPurpose("admin.delete_user", "Permanently delete a user", "platform.manage_users"),
        StepUpPurpose("admin.reset_user_password", "Reset another user's password", "platform.manage_users"),
        StepUpPurpose("admin.change_permissions", "Change roles and permissions", "platform.manage_permissions",
                      session_scoped=True, permission_editing=True),
    )
}

SEND_SCOPE = "otp_send"
VERIFY_SCOPE = "otp_verify"


def resolve_purpose(code: str) -> StepUpPurpose:
    purpose = PURPOSES.get((code or "").strip())
    if not purpose:
        raise HTTPException(status_code=422, detail="Unknown step-up purpose")
    return purpose


def _hash_code(code: str) -> str:
    return hmac.new(settings.SECRET_KEY.encode(), code.encode(), sha256).hexdigest()


def _generate_code() -> str:
    upper = 10 ** settings.OTP_LENGTH
    return str(secrets.randbelow(upper)).zfill(settings.OTP_LENGTH)


def _rate_key(user_id: uuid.UUID, purpose: str) -> str:
    return f"{user_id}:{purpose}"


def active_challenge(db: Session, user_id: uuid.UUID, purpose: str,
                     now: datetime | None = None) -> OtpChallenge | None:
    now = now or datetime.now(timezone.utc)
    challenge = db.query(OtpChallenge).filter(
        OtpChallenge.user_id == user_id,
        OtpChallenge.purpose == purpose,
        OtpChallenge.consumed_at.is_(None),
        OtpChallenge.invalidated_at.is_(None),
    ).order_by(OtpChallenge.created_at.desc()).first()
    return challenge if challenge and challenge.is_open(now) else challenge


def request_challenge(db: Session, user: User, purpose_code: str,
                      now: datetime | None = None) -> tuple[OtpChallenge, str]:
    now = now or datetime.now(timezone.utc)
    purpose = resolve_purpose(purpose_code)
    key = _rate_key(user.id, purpose.code)

    since_last = rate_limit_service.seconds_since_last(db, scope=SEND_SCOPE, key=key, now=now)
    if since_last is not None and since_last < settings.OTP_RESEND_COOLDOWN_SECONDS:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Please wait {int(settings.OTP_RESEND_COOLDOWN_SECONDS - since_last) + 1}s before requesting another code",
        )
    window = settings.OTP_SEND_WINDOW_MINUTES * 60
    if rate_limit_service.count_recent(db, scope=SEND_SCOPE, key=key,
                                       window_seconds=window, now=now) >= settings.OTP_MAX_SENDS_PER_WINDOW:
        record_audit(db, actor_id=user.id, action="step_up_send_rate_limited",
                     entity_type="otp_challenge", details={"purpose": purpose.code})
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many verification codes requested. Try again later.",
        )

    db.query(OtpChallenge).filter(
        OtpChallenge.user_id == user.id,
        OtpChallenge.purpose == purpose.code,
        OtpChallenge.consumed_at.is_(None),
        OtpChallenge.invalidated_at.is_(None),
    ).update({"invalidated_at": now, "invalidated_reason": "SUPERSEDED"}, synchronize_session=False)

    code = _generate_code()
    challenge = OtpChallenge(
        user_id=user.id,
        purpose=purpose.code,
        code_hash=_hash_code(code),
        expires_at=now + timedelta(minutes=settings.OTP_EXPIRE_MINUTES),
        max_attempts=settings.OTP_MAX_VERIFY_ATTEMPTS,
        delivery_channel="EMAIL",
    )
    db.add(challenge)
    db.flush()
    rate_limit_service.record_hit(db, scope=SEND_SCOPE, key=key, now=now)
    record_audit(db, actor_id=user.id, action="step_up_challenge_created",
                 entity_type="otp_challenge", entity_id=challenge.id,
                 details={"purpose": purpose.code, "channel": "EMAIL",
                          "expiresAt": challenge.expires_at.isoformat()})
    return challenge, code


def deliver_challenge(user: User, purpose: StepUpPurpose, code: str, expires_minutes: int) -> bool:
    return send_step_up_code_email(
        to_email=user.email, full_name=user.full_name,
        action_label=purpose.label, code=code, expires_minutes=expires_minutes,
    )


def verify_challenge(db: Session, user: User, purpose_code: str, code: str,
                     now: datetime | None = None) -> StepUpGrant:
    now = now or datetime.now(timezone.utc)
    purpose = resolve_purpose(purpose_code)
    key = _rate_key(user.id, purpose.code)
    generic = HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail="Invalid or expired verification code")

    challenge = db.query(OtpChallenge).filter(
        OtpChallenge.user_id == user.id,
        OtpChallenge.purpose == purpose.code,
        OtpChallenge.consumed_at.is_(None),
        OtpChallenge.invalidated_at.is_(None),
    ).order_by(OtpChallenge.created_at.desc()).first()

    if not challenge:
        record_audit(db, actor_id=user.id, action="step_up_verification_failed",
                     entity_type="otp_challenge",
                     details={"purpose": purpose.code, "reason": "NO_ACTIVE_CHALLENGE"})
        raise generic

    if challenge.expires_at <= now:
        challenge.invalidated_at = now
        challenge.invalidated_reason = "EXPIRED"
        record_audit(db, actor_id=user.id, action="step_up_challenge_expired",
                     entity_type="otp_challenge", entity_id=challenge.id,
                     details={"purpose": purpose.code})
        raise generic

    if challenge.attempts >= challenge.max_attempts:
        challenge.invalidated_at = now
        challenge.invalidated_reason = "LOCKED"
        raise generic

    rate_limit_service.record_hit(db, scope=VERIFY_SCOPE, key=key, now=now)
    challenge.attempts += 1

    if not hmac.compare_digest(challenge.code_hash, _hash_code(code or "")):
        locked = challenge.attempts >= challenge.max_attempts
        if locked:
            challenge.invalidated_at = now
            challenge.invalidated_reason = "LOCKED"
        db.flush()
        record_audit(
            db, actor_id=user.id,
            action="step_up_challenge_locked" if locked else "step_up_verification_failed",
            entity_type="otp_challenge", entity_id=challenge.id,
            details={"purpose": purpose.code, "attempts": challenge.attempts,
                     "maxAttempts": challenge.max_attempts},
        )
        raise generic

    challenge.consumed_at = now
    grant = StepUpGrant(
        user_id=user.id, purpose=purpose.code, challenge_id=challenge.id,
        expires_at=now + timedelta(minutes=settings.STEP_UP_VALIDITY_MINUTES),
    )
    db.add(grant)
    db.flush()
    rate_limit_service.clear(db, scope=VERIFY_SCOPE, key=key)
    record_audit(db, actor_id=user.id, action="step_up_verification_succeeded",
                 entity_type="otp_challenge", entity_id=challenge.id,
                 details={"purpose": purpose.code, "grantExpiresAt": grant.expires_at.isoformat()})
    return grant


def consume_grant(db: Session, user: User, purpose_code: str,
                  now: datetime | None = None) -> StepUpGrant | None:
    now = now or datetime.now(timezone.utc)
    grant = db.query(StepUpGrant).filter(
        StepUpGrant.user_id == user.id,
        StepUpGrant.purpose == purpose_code,
        StepUpGrant.consumed_at.is_(None),
        StepUpGrant.expires_at > now,
    ).order_by(StepUpGrant.created_at.desc()).first()
    if not grant:
        return None
    purpose = PURPOSES.get(purpose_code)
    if purpose is None or not purpose.session_scoped:
        grant.consumed_at = now
        db.flush()
    return grant


def permission_edit_bypass_active() -> bool:
    return bool(
        settings.STEP_UP_PERMISSION_EDIT_BYPASS
        and settings.ENVIRONMENT in DEVELOPMENT_ENVIRONMENTS
    )


def require_step_up(db: Session, user: User, purpose_code: str,
                    now: datetime | None = None) -> None:
    purpose = resolve_purpose(purpose_code)
    if purpose.permission_editing and permission_edit_bypass_active():
        record_audit(db, actor_id=user.id, action="step_up_bypassed_development",
                     entity_type="step_up",
                     details={"purpose": purpose.code, "environment": settings.ENVIRONMENT})
        return
    if consume_grant(db, user, purpose.code, now=now) is None:
        record_audit(db, actor_id=user.id, action="step_up_required_denied",
                     entity_type="step_up", details={"purpose": purpose.code})
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "STEP_UP_REQUIRED", "purpose": purpose.code,
                    "label": purpose.label},
            headers={"X-Step-Up-Required": purpose.code},
        )
    record_audit(db, actor_id=user.id, action="step_up_action_authorized",
                 entity_type="step_up", details={"purpose": purpose.code})
