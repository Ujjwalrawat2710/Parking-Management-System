from fastapi import APIRouter, Depends, HTTPException, status, Response, Request
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import User, SessionToken
from app.schemas import (
    UserRegisterRequest, UserLoginRequest, AdminSetupRequest,
    UserResponse, TokenResponse
)
from app.auth import (
    hash_password, verify_password, create_session_token,
    require_user, require_admin, revoke_token
)

router = APIRouter(prefix="/api/auth", tags=["Authentication"])

@router.get("/has-admin")
def check_has_admin(db: Session = Depends(get_db)):
    admin_count = db.query(User).filter(User.role == "ADMIN").count()
    return {"has_admin": admin_count > 0}

@router.post("/setup-admin", response_model=TokenResponse)
def setup_first_admin(req: AdminSetupRequest, response: Response, db: Session = Depends(get_db)):
    admin_count = db.query(User).filter(User.role == "ADMIN").count()
    if admin_count > 0:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin account already configured. Initial admin setup is closed."
        )

    # Check username/email uniqueness
    if db.query(User).filter(User.username == req.username).first():
        raise HTTPException(status_code=400, detail="Username already taken.")
    if db.query(User).filter(User.email == req.email).first():
        raise HTTPException(status_code=400, detail="Email already registered.")

    pwd_hash, salt = hash_password(req.password)
    admin = User(
        username=req.username,
        email=req.email,
        full_name=req.full_name,
        phone=req.phone,
        password_hash=pwd_hash,
        salt=salt,
        role="ADMIN",
        is_active=True
    )
    db.add(admin)
    db.commit()
    db.refresh(admin)

    token = create_session_token(db, admin)
    response.set_cookie(key="parking_token", value=token, httponly=True, samesite="lax")
    return TokenResponse(
        token=token,
        role=admin.role,
        username=admin.username,
        full_name=admin.full_name,
        user_id=admin.id
    )

@router.post("/register", response_model=TokenResponse)
def register_user(req: UserRegisterRequest, response: Response, db: Session = Depends(get_db)):
    if db.query(User).filter(User.username == req.username).first():
        raise HTTPException(status_code=400, detail="Username already taken. Please choose another.")
    if db.query(User).filter(User.email == req.email).first():
        raise HTTPException(status_code=400, detail="Email already registered.")

    pwd_hash, salt = hash_password(req.password)
    # Registration strictly creates USER role
    user = User(
        username=req.username,
        email=req.email,
        full_name=req.full_name,
        phone=req.phone,
        password_hash=pwd_hash,
        salt=salt,
        role="USER",
        is_active=True
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_session_token(db, user)
    response.set_cookie(key="parking_token", value=token, httponly=True, samesite="lax")
    return TokenResponse(
        token=token,
        role=user.role,
        username=user.username,
        full_name=user.full_name,
        user_id=user.id
    )

@router.post("/guard-login", response_model=TokenResponse)
def login_guard(req: UserLoginRequest, response: Response, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == req.username).first()
    if not user or not verify_password(req.password, user.salt, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid security guard credentials.")

    if user.role not in ("GUARD", "ADMIN"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied. Account is not a Security Guard or Attendant.")

    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Guard account is inactive.")

    token = create_session_token(db, user)
    response.set_cookie(key="parking_token", value=token, httponly=True, samesite="lax")
    return TokenResponse(
        token=token,
        role=user.role,
        username=user.username,
        full_name=user.full_name,
        user_id=user.id
    )

@router.post("/login", response_model=TokenResponse)
def login_user(req: UserLoginRequest, response: Response, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == req.username).first()
    if not user or not verify_password(req.password, user.salt, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username or password.")

    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Your account has been deactivated. Please contact facility admin.")

    token = create_session_token(db, user)
    response.set_cookie(key="parking_token", value=token, httponly=True, samesite="lax")
    return TokenResponse(
        token=token,
        role=user.role,
        username=user.username,
        full_name=user.full_name,
        user_id=user.id
    )

@router.post("/guard-login", response_model=TokenResponse)
def login_guard(req: UserLoginRequest, response: Response, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == req.username).first()
    if not user or not verify_password(req.password, user.salt, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid security guard credentials.")

    if user.role not in ("GUARD", "ADMIN"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied. Account is not a Security Guard or Attendant.")

    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Guard account is inactive.")

    token = create_session_token(db, user)
    response.set_cookie(key="parking_token", value=token, httponly=True, samesite="lax")
    return TokenResponse(
        token=token,
        role=user.role,
        username=user.username,
        full_name=user.full_name,
        user_id=user.id
    )

@router.post("/admin-login", response_model=TokenResponse)
def login_admin(req: UserLoginRequest, response: Response, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == req.username).first()
    if not user or not verify_password(req.password, user.salt, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid administrator credentials.")

    if user.role != "ADMIN":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied. Account is not an administrator.")

    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Administrator account is inactive.")

    token = create_session_token(db, user)
    response.set_cookie(key="parking_token", value=token, httponly=True, samesite="lax")
    return TokenResponse(
        token=token,
        role=user.role,
        username=user.username,
        full_name=user.full_name,
        user_id=user.id
    )

@router.post("/guard-login", response_model=TokenResponse)
def login_guard(req: UserLoginRequest, response: Response, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == req.username).first()
    if not user or not verify_password(req.password, user.salt, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid security guard credentials.")

    if user.role not in ("GUARD", "ADMIN"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied. Account is not a Security Guard or Attendant.")

    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Guard account is inactive.")

    token = create_session_token(db, user)
    response.set_cookie(key="parking_token", value=token, httponly=True, samesite="lax")
    return TokenResponse(
        token=token,
        role=user.role,
        username=user.username,
        full_name=user.full_name,
        user_id=user.id
    )

@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    auth_header = request.headers.get("Authorization")
    token = None
    if auth_header and auth_header.startswith("Bearer "):
        token = auth_header.split("Bearer ")[1].strip()
    elif "parking_token" in request.cookies:
        token = request.cookies.get("parking_token")

    if token:
        revoke_token(db, token)

    response.delete_cookie("parking_token")
    return {"message": "Logged out successfully."}

@router.get("/me", response_model=UserResponse)
def get_me(current_user: User = Depends(require_user)):
    return current_user

