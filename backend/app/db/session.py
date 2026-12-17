"""Database engine and session factory."""
from sqlalchemy import create_engine  # load create_engine from sqlalchemy
from sqlalchemy.orm import sessionmaker  # load sessionmaker from sqlalchemy.orm

from app.core.config import settings  # load settings from our own "config" file

engine = create_engine(settings.database_url, connect_args={"check_same_thread": False})  # connect to the database; allow use from several threads
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)  # makes database sessions that save only when told to
