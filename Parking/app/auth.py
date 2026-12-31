import hashlib
import secrets
import datetime
from typing import Optional
from fastapi import Depends, HTTPException, status, Header, Cookie
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import User, SessionToken, utc_now
from app.config import TOKEN_EXPIRE_HOURS, PASSWORD_SALT_ROUNDS

def hash_password(password: str, salt: Optional[str] = None) -> tuple[str, str]:
    if not salt:
        salt = secrets.token_hex(16)
    key = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        PASSWORD_SALT_ROUNDS
    )
    return key.hex(), salt

def verify_password(password: str, salt: str, expected_hash: str) -> bool:
    new_hash, _ = hash_password(password, salt)
    return secrets.compare_digest(new_hash, expected_hash)

def create_session_token(db: Session, user: User) -> str:
    token_str = secrets.token_urlsafe(32)
    expires_at = utc_now() + datetime.timedelta(hours=TOKEN_EXPIRE_HOURS)
    token_record = SessionToken(
        token=token_str,
        user_id=user.id,
        created_at=utc_now(),
        expires_at=expires_at
    )
    db.add(token_record)
    db.commit()
    return token_str

def get_current_user_optional(
    authorization: Optional[str] = Header(None),
    parking_token: Optional[str] = Cookie(None),
    db: Session = Depends(get_db)
) -> Optional[User]:
    token = None
    if authorization and authorization.startswith("Bearer "):
        token = authorization.split("Bearer ")[1].strip()
    elif parking_token:
        token = parking_token

    if not token:
        return None

    record = db.query(SessionToken).filter(SessionToken.token == token).first()
    if not record:
        return None

    if record.expires_at < utc_now():
        db.delete(record)
        db.commit()
        return None

    user = db.query(User).filter(User.id == record.user_id).first()
    if not user or not user.is_active:
        return None

    return user

def require_user(
    current_user: Optional[User] = Depends(get_current_user_optional)
) -> User:
    if not current_user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please log in.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return current_user

def require_admin(
    current_user: User = Depends(require_user)
) -> User:
    if current_user.role != "ADMIN":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access forbidden: Administrator privileges required."
        )
    return current_user

def require_guard_or_admin(
    current_user: User = Depends(require_user)
) -> User:
    if current_user.role not in ("ADMIN", "GUARD"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access forbidden: Security Guard or Administrator privileges required."
        )
    return current_user

def revoke_token(db: Session, token: str):
    record = db.query(SessionToken).filter(SessionToken.token == token).first()
    if record:
        db.delete(record)
        db.commit()
