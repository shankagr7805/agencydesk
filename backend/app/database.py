from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

from app.config import settings

# The API process always connects as the low-privilege `agencydesk_app`
# role (see config.py / migrations/roles). This is what makes Row-Level
# Security actually bind: table owners bypass RLS by default in Postgres,
# so the app must not be the owner.
engine = create_engine(settings.app_database_url, pool_pre_ping=True, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)

Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


# ----------------------------------------------------------------------------
# Elevated (owner-role) connection, used ONLY by the handful of endpoints that
# run before any tenant context exists by definition: checking login
# credentials by email, creating a brand-new user+agency on signup, and
# accepting an invite token. Every other endpoint in the app -- everything
# that touches agency/client-owned data -- goes through get_db() above and is
# therefore bound by Row-Level Security. This narrow exception is documented
# in DESIGN.md.
# ----------------------------------------------------------------------------
admin_engine = create_engine(settings.database_url, pool_pre_ping=True, future=True)
AdminSessionLocal = sessionmaker(bind=admin_engine, autoflush=False, autocommit=False, future=True)


def get_admin_db():
    db = AdminSessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
