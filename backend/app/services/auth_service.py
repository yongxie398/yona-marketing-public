from app.services.database_service import db_service
from passlib.context import CryptContext
from datetime import datetime, timedelta
from jose import JWTError, jwt
from app.core.config import settings
from typing import Optional

# Use argon2 for password hashing
pwd_context = CryptContext(schemes=["argon2"], deprecated="auto")

class AuthService:
    def __init__(self):
        self.db = db_service
    
    def verify_password(self, plain_password: str, hashed_password: str) -> bool:
        return pwd_context.verify(plain_password, hashed_password)
    
    def get_password_hash(self, password: str) -> str:
        # Ensure password doesn't exceed bcrypt's 72-byte limit
        truncated_password = password[:72] if len(password) > 72 else password
        return pwd_context.hash(truncated_password)
    
    def authenticate_user(self, email: str, password: str) -> Optional[dict]:
        """Authenticate user by email and password"""
        # Get user from database by email
        user = self.db.get_user_by_email(email)
        if not user:
            return None
        
        # Verify password
        if not self.verify_password(password, user.get("hashed_password", "")):
            return None
            
        return user
    
    def create_access_token(self, data: dict, expires_delta: Optional[timedelta] = None) -> str:
        to_encode = data.copy()
        if expires_delta:
            expire = datetime.utcnow() + expires_delta
        else:
            expire = datetime.utcnow() + timedelta(minutes=15)
        to_encode.update({"exp": expire})
        encoded_jwt = jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)
        return encoded_jwt

# Singleton instance
auth_service = AuthService()