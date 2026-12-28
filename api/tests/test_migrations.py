"""The migration chain must build the schema the models describe.

Every other test creates tables with ``Base.metadata.create_all``, so a drifting
migration (or a missing history trigger) would otherwise go unnoticed until a
fresh install.
"""

import sqlite3
from pathlib import Path

from alembic import command
from alembic.config import Config
from models import Base

API_DIR = Path(__file__).resolve().parent.parent


def test_migrations_build_the_schema_the_models_describe(tmp_path, monkeypatch):
    db_path = tmp_path / "fresh.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path}")
    config = Config(str(API_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(API_DIR / "alembic"))

    command.upgrade(config, "head")

    db = sqlite3.connect(db_path)
    for table in Base.metadata.sorted_tables:
        built = {row[1]: row[3] for row in db.execute(f'pragma table_info("{table.name}")')}
        assert built, f"{table.name} is missing"  # nosec
        expected = {column.name: int(not column.nullable) for column in table.columns}
        assert built == expected, table.name  # nosec
    triggers = {row[0] for row in db.execute("select name from sqlite_master where type='trigger'")}
    assert triggers == {  # nosec
        "store_chapter_history",
        "store_character_history",
        "store_lore_history",
    }
