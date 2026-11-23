from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, DeclarativeBase
from fastapi import HTTPException
from app.config import DATABASE_URL

if DATABASE_URL:
    # pool_pre_ping checks if a connection is still alive before using
    engine = create_engine(DATABASE_URL, pool_pre_ping=True)
    SessionLocal = sessionmaker(bind=engine)
else:
    # Local fallback to SQLite when DATABASE_URL is unset
    engine = create_engine("sqlite:///./prompt_pulse_dev.db", connect_args={"check_same_thread": False})
    SessionLocal = sessionmaker(bind=engine)


class Base(DeclarativeBase):
    pass


def get_db():
    if SessionLocal is None:
        raise HTTPException(status_code=503, detail="Database not configured")
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
