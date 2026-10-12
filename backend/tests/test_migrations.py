"""The Alembic migration must build exactly the schema the models describe."""

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext

from app import config as app_config
from app.db import Base, make_engine


def test_migration_matches_models(tmp_path, monkeypatch):
    url = f"sqlite:///{(tmp_path / 'm.db').as_posix()}"
    monkeypatch.setenv("DATABASE_URL", url)
    app_config.get_settings.cache_clear()
    try:
        cfg = Config("alembic.ini")
        command.upgrade(cfg, "head")
        engine = make_engine(url)
        with engine.connect() as conn:
            diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
        engine.dispose()
        assert diff == []
        command.downgrade(cfg, "base")
    finally:
        app_config.get_settings.cache_clear()


def test_migrations_keep_existing_rows(tmp_path, monkeypatch):
    """Rebuilding a SQLite table must not cascade-delete its children (users -> memberships)."""
    import sqlite3

    path = tmp_path / "m.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{path.as_posix()}")
    app_config.get_settings.cache_clear()
    try:
        cfg = Config("alembic.ini")
        command.upgrade(cfg, "0002")
        db = sqlite3.connect(path)
        db.execute("INSERT INTO users (id, email, name, password_hash, is_active, is_admin, created_at) "
                   "VALUES ('u1', 'owner', 'O', 'x', 1, 0, '2026-01-01')")
        db.execute("INSERT INTO businesses (id, name, category, phone, email, website, address, brand_color, welcome_message, "
                   "default_language, default_tone, reply_tone, plan, created_at, updated_at) "
                   "VALUES ('b1', 'Shop', '', '', '', '', '', '#000000', '', 'en', 'natural', 'natural', 'free', '2026-01-01', '2026-01-01')")
        db.execute("INSERT INTO business_memberships (id, business_id, user_id, role, created_at) VALUES ('m1', 'b1', 'u1', 'viewer', '2026-01-01')")
        db.commit()
        db.close()
        command.upgrade(cfg, "head")
        db = sqlite3.connect(path)
        assert db.execute("SELECT count(*) FROM business_memberships").fetchone()[0] == 1
        db.close()
    finally:
        app_config.get_settings.cache_clear()


def test_old_logins_are_listed_under_an_existing_partner(tmp_path, monkeypatch):
    """Logins from before password tracking fail closed: if a partner already existed, the main admin sees them."""
    import sqlite3

    path = tmp_path / "m.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{path.as_posix()}")
    app_config.get_settings.cache_clear()
    try:
        cfg = Config("alembic.ini")
        command.upgrade(cfg, "0003")
        db = sqlite3.connect(path)
        for uid, email, admin in (("main", "admin@local.invalid", 1), ("p1", "partner", 1), ("o1", "owner", 0)):
            db.execute("INSERT INTO users (id, email, name, password_hash, is_active, is_admin, created_at) "
                       "VALUES (?, ?, 'x', 'x', 1, ?, '2026-01-01')", (uid, email, admin))
        db.commit()
        db.close()
        command.upgrade(cfg, "head")
        db = sqlite3.connect(path)
        rows = dict(db.execute("SELECT id, credentials_by FROM users").fetchall())
        db.close()
        assert rows == {"main": None, "p1": None, "o1": "p1"}
    finally:
        app_config.get_settings.cache_clear()
