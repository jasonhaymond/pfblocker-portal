from __future__ import annotations

import os

os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("APP_SECRET_KEY", "test-secret-key-that-is-longer-than-thirty-two-characters")
os.environ.setdefault("APP_DATABASE_URL", "sqlite:////tmp/pfblocker_portal_test.sqlite3")
os.environ.setdefault("APP_TRUSTED_HOSTS", "testserver,localhost,127.0.0.1")
os.environ.setdefault("APP_PUBLIC_URL", "http://testserver")
os.environ.setdefault("APP_INTEGRATION_MODE", "mock")

import pytest

from app.database import Base, SessionLocal, engine
from app.services.settings import seed_settings


@pytest.fixture(autouse=True)
def clean_database():
    # Dispose pooled SQLite connections before rebuilding the schema. Unlinking a SQLite
    # file while pooled handles remain open produces wonderfully unhelpful disk I/O errors.
    engine.dispose()
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_settings(db)
    yield
    engine.dispose()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()
