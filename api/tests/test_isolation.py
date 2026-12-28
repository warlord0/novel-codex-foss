"""Guards the test suite against touching the real database."""

import tempfile

from database import engine


def test_app_engine_is_not_the_real_database():
    assert str(engine.url.database).startswith(tempfile.gettempdir())
