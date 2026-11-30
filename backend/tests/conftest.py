import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.deps import get_current_user, get_database
from app.db.base import Base
from app.main import app
from app.models import User


@pytest.fixture
def api_context():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    test_sessions = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    def override_database():
        with test_sessions() as session:
            yield session

    app.dependency_overrides[get_database] = override_database
    with TestClient(app) as client:
        yield client, test_sessions
    app.dependency_overrides.clear()
    engine.dispose()


@pytest.fixture
def override_user():
    def set_user(user: User) -> None:
        app.dependency_overrides[get_current_user] = lambda: user

    return set_user
