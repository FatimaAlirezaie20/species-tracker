from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import User
from ..schemas import Credentials, Token, UserOut
from ..security import create_token, get_current_user, hash_password, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/register", status_code=201)
def register(c: Credentials, db: Session = Depends(get_db)):
    if db.query(User).filter(User.username == c.username).first():
        raise HTTPException(409, "Username already taken")
    db.add(User(username=c.username, password_hash=hash_password(c.password)))
    try:
        db.commit()
    except IntegrityError:          # two requests registering the same name at once
        db.rollback()
        raise HTTPException(409, "Username already taken")
    return {"message": "registered"}


@router.post("/login", response_model=Token)
def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == form.username).first()
    if not user or not verify_password(form.password, user.password_hash):
        raise HTTPException(401, "Wrong username or password")
    return Token(access_token=create_token(user.id))


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user
