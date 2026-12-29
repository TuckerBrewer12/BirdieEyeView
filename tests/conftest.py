import os

import bcrypt
import pytest
from hypothesis import settings

from tests.helpers import make_asyncpg_pool

settings.register_profile("ci", derandomize=True, print_blob=True)
settings.load_profile("ci" if os.environ.get("CI") else "default")


@pytest.fixture
def mock_pool():
    return make_asyncpg_pool()


@pytest.fixture(scope="session", autouse=True)
def cheap_password_hashes():
    gensalt = bcrypt.gensalt
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(bcrypt, "gensalt", lambda rounds=12, prefix=b"2b": gensalt(rounds=4, prefix=prefix))
        yield
