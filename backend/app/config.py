import os
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Two separate DB identities on purpose (see DESIGN.md):
    # - DATABASE_URL: owner/migrator role. Used by Alembic and seed.py.
    #   This role owns the tables and is used only for schema changes / seeding.
    # - APP_DATABASE_URL: low-privilege runtime role used by the API process.
    #   It is NOT the table owner, has no BYPASSRLS, and therefore Postgres
    #   Row-Level Security policies are actually enforced against it.
    database_url: str = os.getenv(
        "DATABASE_URL",
        "postgresql+psycopg2://postgres:postgres@localhost:5432/agencydesk",
    )
    app_database_url: str = os.getenv(
        "APP_DATABASE_URL",
        "postgresql+psycopg2://agencydesk_app:agencydesk_app_pw@localhost:5432/agencydesk",
    )

    jwt_secret: str = os.getenv("JWT_SECRET", "dev-secret-change-me")
    jwt_algorithm: str = "HS256"
    jwt_expires_minutes: int = int(os.getenv("JWT_EXPIRES_MINUTES", "60"))
    invite_expires_hours: int = int(os.getenv("INVITE_EXPIRES_HOURS", "72"))

    upload_dir: str = os.getenv("UPLOAD_DIR", "./uploads")

    class Config:
        env_file = ".env"


settings = Settings()
