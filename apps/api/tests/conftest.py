import pathlib
from collections.abc import Iterator, Sequence

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, make_url, text
from sqlalchemy.orm import Session

from oualimp.config import Settings, get_settings
from oualimp.db import get_db
from oualimp.main import create_app
from oualimp.modules.identity import Plant, Role, User, hash_password

API_ROOT = pathlib.Path(__file__).parents[1]


def ensure_test_database(url: str) -> None:
    """The engine fixture drops the public schema: never let it touch a non-test database."""
    name = make_url(url).database or ""
    if not name.endswith("_test"):
        raise RuntimeError(f"refusing to reset database {name!r}: test database names must end in '_test'")


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    """Fresh schema in the test database, migrated to head once per test run."""
    url = get_settings().test_database_url
    ensure_test_database(url)
    eng = create_engine(url)
    with eng.begin() as conn:
        conn.execute(text("drop schema public cascade"))
        conn.execute(text("create schema public"))
    cfg = Config(str(API_ROOT / "alembic.ini"))
    cfg.attributes["database_url"] = url
    command.upgrade(cfg, "head")
    yield eng
    eng.dispose()


@pytest.fixture
def db(engine: Engine) -> Iterator[Session]:
    """Session inside an outer transaction that is rolled back after each test.

    Code under test may call commit(); it only releases a savepoint.
    """
    with engine.connect() as conn:
        outer = conn.begin()
        session = Session(bind=conn, join_transaction_mode="create_savepoint", expire_on_commit=False)
        try:
            yield session
        finally:
            session.close()
            outer.rollback()


def make_test_client(db: Session, settings: Settings | None = None) -> TestClient:
    app = create_app(settings)
    app.dependency_overrides[get_db] = lambda: db
    return TestClient(app)


@pytest.fixture
def client(db: Session) -> Iterator[TestClient]:
    with make_test_client(db) as c:
        yield c


DEFAULT_PASSWORD = "password123"


def make_user(
    db: Session,
    *,
    username: str = "admin",
    password: str = DEFAULT_PASSWORD,
    role: Role = Role.ADMIN,
    plants: Sequence[Plant] = (),
    active: bool = True,
) -> User:
    user = User(
        username=username,
        full_name=username.title(),
        password_hash=hash_password(password),
        role=role,
        plants=list(plants),
        active=active,
    )
    db.add(user)
    db.flush()
    return user


def login(client: TestClient, username: str, password: str = DEFAULT_PASSWORD):
    return client.post("/api/auth/login", json={"username": username, "password": password})
