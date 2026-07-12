from datetime import timedelta
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session
from jose import jwt, JWTError

from app.database import get_db
from app.config import settings
from app.models import User
from app.schemas import UserCreate, UserResponse, Token, UserLogin
from app.auth import (
    verify_password, create_access_token, create_refresh_token, 
    get_current_user, RoleGuard
)
from app.crud import create_user, promote_user

router = APIRouter(prefix="/api/auth", tags=["auth"])

@router.post("/register", response_model=UserResponse, status_code=201)
def register_employee(user_in: UserCreate, db: Session = Depends(get_db)):
    # Check if email exists
    existing = db.query(User).filter(User.email == user_in.email).first()
    if existing:
        raise HTTPException(status_code=400, detail="Email already registered")
    
    # Create user - default role is employee (server enforced, client inputs are ignored for role)
    user = create_user(db, user_in.name, user_in.email, user_in.password)
    return user

@router.post("/login", response_model=Token)
def login(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == form_data.username).first()
    if not user or not verify_password(form_data.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if user.status != "Active":
        raise HTTPException(status_code=403, detail="User account is inactive")

    # Generate tokens
    access = create_access_token({"sub": user.email, "role": user.role, "user_id": user.id})
    refresh = create_refresh_token({"sub": user.email, "role": user.role, "user_id": user.id})
    return {"access_token": access, "refresh_token": refresh, "token_type": "bearer"}

@router.post("/login-json", response_model=Token)
def login_json(credentials: UserLogin, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == credentials.email).first()
    if not user or not verify_password(credentials.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Incorrect email or password")
    if user.status != "Active":
        raise HTTPException(status_code=403, detail="User account is inactive")
        
    access = create_access_token({"sub": user.email, "role": user.role, "user_id": user.id})
    refresh = create_refresh_token({"sub": user.email, "role": user.role, "user_id": user.id})
    return {"access_token": access, "refresh_token": refresh, "token_type": "bearer"}

@router.post("/refresh", response_model=Token)
def refresh_token(refresh_token_str: str, db: Session = Depends(get_db)):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate refresh token",
    )
    try:
        payload = jwt.decode(refresh_token_str, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
        email: str = payload.get("sub")
        token_type: str = payload.get("type")
        if email is None or token_type != "refresh":
            raise credentials_exception
    except JWTError:
        raise credentials_exception

    user = db.query(User).filter(User.email == email).first()
    if not user or user.status != "Active":
        raise credentials_exception

    access = create_access_token({"sub": user.email, "role": user.role, "user_id": user.id})
    new_refresh = create_refresh_token({"sub": user.email, "role": user.role, "user_id": user.id})
    return {"access_token": access, "refresh_token": new_refresh, "token_type": "bearer"}

@router.get("/me", response_model=UserResponse)
def read_current_user(current_user: User = Depends(get_current_user)):
    return current_user

@router.patch("/promote", response_model=UserResponse)
def promote_employee_endpoint(
    target_user_id: int, 
    new_role: str, 
    admin: User = Depends(RoleGuard(["admin"])), 
    db: Session = Depends(get_db)
):
    if new_role not in ["employee", "department_head", "asset_manager", "admin"]:
        raise HTTPException(status_code=400, detail="Invalid role specified")
    try:
        user = promote_user(db, admin.id, target_user_id, new_role)
        return user
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
