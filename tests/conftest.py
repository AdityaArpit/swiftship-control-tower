import pytest

from src.config import load_rules
from src.db import connection, initialize


@pytest.fixture
def db():
    with connection(":memory:") as db:
        initialize(db, load_rules())
        yield db
