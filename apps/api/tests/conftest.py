import os
import pathlib
from collections.abc import Iterator, Sequence

import pytest
from alembic import command
from alembic.config import Config
from argon2 import PasswordHasher
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, make_url, select, text
from sqlalchemy.orm import Session, sessionmaker

from oualimp.config import Settings, get_settings
from oualimp.db import get_db
from oualimp.main import create_app
from oualimp.modules.identity import Plant, Role, User, hash_password
from oualimp.modules.identity import passwords
from oualimp.modules.notifications import install as install_notifications

API_ROOT = pathlib.Path(__file__).parents[1]
# Under pytest-xdist each worker process (gw0, gw1, ...) gets its own databases; None when run serially.
WORKER = os.environ.get("PYTEST_XDIST_WORKER")
# Any constant: held on the shared test database while a worker migrates, because migrations create
# the cluster-wide `oualimp_app` role and two workers must not race to create it.
MIGRATION_LOCK = 7_313_001


def ensure_test_database(url: str) -> None:
    """The engine fixture drops the public schema: never let it touch a non-test database."""
    name = make_url(url).database or ""
    if not name.endswith("_test"):
        raise RuntimeError(f"refusing to reset database {name!r}: test database names must end in '_test'")


def worker_database_url(purpose: str = "") -> str:
    """This worker's database: `oualimp_test` serially, `oualimp_gw0_test` under xdist; with `purpose`,
    a further one for tests that build their own (`oualimp_migration_gw0_test`)."""
    base = make_url(get_settings().test_database_url)
    parts = [base.database.removesuffix("_test"), purpose, WORKER or ""]
    url = base.set(database="_".join(p for p in parts if p) + "_test").render_as_string(hide_password=False)
    ensure_test_database(url)
    return url


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    """Fresh schema in this worker's test database, migrated to head once per test run."""
    shared = get_settings().test_database_url  # exists already (CI service / dev compose)
    ensure_test_database(shared)
    url = worker_database_url()
    admin = create_engine(shared, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text("select pg_advisory_lock(:k)"), {"k": MIGRATION_LOCK})
        try:
            name = make_url(url).database
            if not conn.scalar(text("select 1 from pg_database where datname = :n"), {"n": name}):
                conn.execute(text(f'create database "{name}"'))
            eng = create_engine(url)
            with eng.begin() as c:
                c.execute(text("drop schema public cascade"))
                c.execute(text("create schema public"))
            cfg = Config(str(API_ROOT / "alembic.ini"))
            cfg.attributes["database_url"] = url
            command.upgrade(cfg, "head")
        finally:
            conn.execute(text("select pg_advisory_unlock(:k)"), {"k": MIGRATION_LOCK})
    admin.dispose()
    yield eng
    eng.dispose()


@pytest.fixture(scope="session", autouse=True)
def cheap_password_hashing() -> Iterator[None]:
    """argon2id with minimal cost: ~1 ms a hash instead of ~40 ms. Production keeps the library defaults."""
    original = passwords._hasher
    passwords._hasher = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1)
    yield
    passwords._hasher = original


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


_shared_app: FastAPI | None = None


def shared_app() -> FastAPI:
    """One app for the whole run: building one costs ~250 ms (FastAPI resolves every route's
    dependencies). It reads the cached get_settings() object, so a test's monkeypatched setting is
    seen. Its rate limits are out of reach, since its counters would otherwise carry over from test
    to test; tests/test_rate_limit.py builds its own app with small limits."""
    global _shared_app
    if _shared_app is None:
        settings = get_settings()
        settings.rate_limit_login_per_minute = 10**9
        settings.rate_limit_reads_per_minute = 10**9
        settings.rate_limit_writes_per_minute = 10**9
        _shared_app = create_app(settings)
    return _shared_app


@pytest.fixture(autouse=True)
def reset_shared_app() -> Iterator[None]:
    yield
    if _shared_app is not None:
        _shared_app.dependency_overrides.clear()


def make_test_client(db: Session, settings: Settings | None = None) -> TestClient:
    """A client on the shared app, or on a new app when the test needs its own `settings`."""
    app = shared_app() if settings is None else create_app(settings)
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
