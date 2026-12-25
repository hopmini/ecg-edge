import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from application.database import _build_engine


def test_sqlite_test_engine_enforces_foreign_keys(tmp_path):
    engine = _build_engine(f"sqlite:///{tmp_path / 'foreign-keys.db'}")
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE parents (id INTEGER PRIMARY KEY)"))
        connection.execute(text("CREATE TABLE children (id INTEGER PRIMARY KEY, parent_id INTEGER REFERENCES parents(id))"))
    with pytest.raises(IntegrityError), engine.begin() as connection:
        connection.execute(text("INSERT INTO children (id, parent_id) VALUES (1, 999)"))
    engine.dispose()
