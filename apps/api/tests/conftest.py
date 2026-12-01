import pathlib
from collections.abc import Iterator, Sequence

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, make_url, select, text
from sqlalchemy.orm import Session, sessionmaker

from oualimp.config import Settings, get_settings
from oualimp.db import get_db
from oualimp.main import create_app
from oualimp.modules.identity import Plant, Role, User, hash_password
from oualimp.modules.notifications import install as install_notifications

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


@pytest.fixture(autouse=True)
def push_off(monkeypatch: pytest.MonkeyPatch) -> None:
    """Web Push is off in tests whatever a developer's .env says; tests/notifications opts in (`push_on`)."""
    settings = get_settings()
    monkeypatch.setattr(settings, "vapid_public_key", None)
    monkeypatch.setattr(settings, "vapid_private_key", None)
    monkeypatch.setattr(settings, "vapid_subject", "mailto:admin@localhost")


@pytest.fixture
def db(engine: Engine) -> Iterator[Session]:
    """Session inside an outer transaction that is rolled back after each test.

    Code under test may call commit(); it only releases a savepoint. The session still fires the
    production commit hooks (the Web Push ones, installed on its factory as main.py does), and the
    sender's own sessions come from the same factory, so they see the test's rows.
    """
    with engine.connect() as conn:
        outer = conn.begin()
        factory = sessionmaker(bind=conn, join_transaction_mode="create_savepoint", expire_on_commit=False)
        install_notifications(factory)
        session = factory()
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


DEFAULT_PASSWORD = "Ouali-demo-2026"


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


# --- shared helpers for API tests of business modules -----------------------------------------


def client_as(db: Session, role: Role, username: str | None = None) -> TestClient:
    """A logged-in client for a new user with `role` (non-admins get the shared Plant 'P1').

    Several clients may share one `db`: each has its own cookie jar."""
    username = username or role.value
    plants: list[Plant] = []
    if role is not Role.ADMIN:
        plant = db.scalar(select(Plant).where(Plant.code == "P1"))
        if plant is None:
            plant = Plant(code="P1", name="Centrale 1")
            db.add(plant)
            db.flush()
        plants = [plant]
    make_user(db, username=username, role=role, plants=plants)
    c = make_test_client(db)
    assert login(c, username).status_code == 200
    return c


@pytest.fixture
def agent_client(db: Session) -> TestClient:
    return client_as(db, Role.COMMERCIAL_AGENT)


@pytest.fixture
def cashier_client(db: Session) -> TestClient:
    return client_as(db, Role.CASHIER)


@pytest.fixture
def cashier2_client(db: Session) -> TestClient:
    return client_as(db, Role.CASHIER, "cashier2")


@pytest.fixture
def manager_client(db: Session) -> TestClient:
    return client_as(db, Role.MANAGER)


@pytest.fixture
def guard_client(db: Session) -> TestClient:
    return client_as(db, Role.GATE_GUARD)


@pytest.fixture
def admin_client(db: Session) -> TestClient:
    return client_as(db, Role.ADMIN)


@pytest.fixture
def customer(db: Session):
    from oualimp.modules.customers import Customer, CustomerKind

    c = Customer(kind=CustomerKind.INDIVIDUAL, name="Ali Benali")
    db.add(c)
    db.flush()
    db.refresh(c)
    return c
