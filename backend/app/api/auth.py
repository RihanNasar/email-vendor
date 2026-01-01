"""
Authentication endpoints for the Email Vendor application
"""
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, validator
from sqlalchemy.orm import Session
from datetime import datetime, timedelta
from typing import Optional
import jwt
import bcrypt
import os

from app.models.database import get_db
from app.models.models import SystemConfig

# JWT Configuration
SECRET_KEY = os.getenv("JWT_SECRET_KEY", "your-secret-key-change-in-production")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24  # 24 hours

auth_router = APIRouter(prefix="/auth", tags=["authentication"])
security = HTTPBearer()

# ==========================================
# MODELS
# ==========================================

class LoginRequest(BaseModel):
    username: str
    password: str

class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: dict

class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str
    
    @validator('new_password')
    def validate_password(cls, v):
        if len(v) < 6:
            raise ValueError('Password must be at least 6 characters long')
        return v

# ==========================================
# HELPER FUNCTIONS
# ==========================================

def hash_password(password: str) -> str:
    """Hash a password using bcrypt"""
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(password.encode('utf-8'), salt).decode('utf-8')

def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a password against its hash"""
    return bcrypt.checkpw(plain_password.encode('utf-8'), hashed_password.encode('utf-8'))

def create_access_token(data: dict, expires_delta: Optional[timedelta] = None):
    """Create a JWT access token"""
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt

def decode_token(token: str) -> dict:
    """Decode and verify a JWT token"""
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return payload
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has expired"
        )
    except jwt.JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials"
        )

def get_or_create_admin_credentials(db: Session) -> tuple[str, str]:
    """
    Get or create admin credentials from SystemConfig
    Returns: (username, hashed_password)
    """
    # Check for username
    username_config = db.query(SystemConfig).filter(
        SystemConfig.key == "admin_username"
    ).first()
    
    # Check for password
    password_config = db.query(SystemConfig).filter(
        SystemConfig.key == "admin_password_hash"
    ).first()
    
    # Default username and password
    default_username = "fortunepro"
    default_password = "fortunepro@emailvendor"  # This will be hashed
    
    # Create username if doesn't exist
    if not username_config:
        username_config = SystemConfig(
            key="admin_username",
            value=default_username
        )
        db.add(username_config)
    
    # Create password hash if doesn't exist
    if not password_config:
        hashed = hash_password(default_password)
        password_config = SystemConfig(
            key="admin_password_hash",
            value=hashed
        )
        db.add(password_config)
        db.commit()
    
    return username_config.value, password_config.value

# ==========================================
# DEPENDENCY
# ==========================================

async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db)
):
    """Dependency to get the current authenticated user"""
    token = credentials.credentials
    payload = decode_token(token)
    
    username = payload.get("sub")
    if username is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials"
        )
    
    # Verify user still exists in database
    username_config = db.query(SystemConfig).filter(
        SystemConfig.key == "admin_username"
    ).first()
    
    if not username_config or username_config.value != username:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found"
        )
    
    return {"username": username}

# ==========================================
# ENDPOINTS
# ==========================================

@auth_router.post("/login", response_model=LoginResponse)
async def login(
    login_data: LoginRequest,
    db: Session = Depends(get_db)
):
    """
    Authenticate user and return access token
    Default credentials: fortunepro / fortunepro@emailvendor
    """
    # Get admin credentials
    stored_username, stored_password_hash = get_or_create_admin_credentials(db)
    
    # Verify username
    if login_data.username != stored_username:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password"
        )
    
    # Verify password
    if not verify_password(login_data.password, stored_password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password"
        )
    
    # Create access token
    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": login_data.username},
        expires_delta=access_token_expires
    )
    
    return LoginResponse(
        access_token=access_token,
        token_type="bearer",
        expires_in=ACCESS_TOKEN_EXPIRE_MINUTES * 60,  # in seconds
        user={
            "username": login_data.username,
            "role": "admin"
        }
    )

@auth_router.get("/me")
async def get_current_user_info(
    current_user: dict = Depends(get_current_user)
):
    """Get current authenticated user information"""
    return {
        "username": current_user["username"],
        "role": "admin"
    }

@auth_router.post("/change-password")
async def change_password(
    password_data: ChangePasswordRequest,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Change the current user's password"""
    # Get current password hash
    password_config = db.query(SystemConfig).filter(
        SystemConfig.key == "admin_password_hash"
    ).first()
    
    if not password_config:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Password configuration not found"
        )
    
    # Verify current password
    if not verify_password(password_data.current_password, password_config.value):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Current password is incorrect"
        )
    
    # Update to new password
    new_hash = hash_password(password_data.new_password)
    password_config.value = new_hash
    db.commit()
    
    return {"message": "Password changed successfully"}

@auth_router.post("/logout")
async def logout(current_user: dict = Depends(get_current_user)):
    """Logout endpoint (token invalidation should be handled client-side)"""
    return {"message": "Logged out successfully"}
