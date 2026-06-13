import asyncio
import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from src.database import Base, get_db
from src.documents.dependencies import get_document_service, get_storage
from src.storage.client import MinioClient
from src.auth.jwt import create_access_token, get_password_hash
from src.auth.dependencies import get_user_service
from src.auth.models import User
from src.auth.repository import UserRepository
from src.auth.service import UserService

TEST_DB_URL = "sqlite+aiosqlite:///./test.db"
test_engine = create_async_engine(TEST_DB_URL, echo=False)
TestSessionLocal = async_sessionmaker(test_engine, class_=AsyncSession, expire_on_commit=False)


@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture(autouse=True)
async def setup_db():
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest_asyncio.fixture
async def db_session():
    async with TestSessionLocal() as session:
        yield session


@pytest_asyncio.fixture
async def test_user(db_session):
    repo = UserRepository(db_session)
    user = await repo.create(
        email="test@test.com",
        username="testuser",
        hashed_password=get_password_hash("testpass123"),
    )
    await db_session.commit()
    return user


@pytest_asyncio.fixture
def auth_headers(test_user):
    token = create_access_token(data={"sub": str(test_user.id)})
    return {"Authorization": f"Bearer {token}"}


@pytest_asyncio.fixture
async def client(db_session, test_user, auth_headers):
    mock_storage = AsyncMock(spec=MinioClient)
    mock_storage.upload_file = AsyncMock(return_value="test-key")
    mock_storage.download_file = AsyncMock(return_value=b"test content")
    mock_storage.get_presigned_url = AsyncMock(return_value="http://minio.local/test")
    mock_storage.delete_file = AsyncMock()

    with patch("src.documents.rate_limiter.rate_limiter") as mock_rl:
        mock_rl.is_allowed = AsyncMock(return_value=True)
        mock_rl._window = 60

        from src.main import create_app
        app = create_app()

        async def override_get_db():
            yield db_session

        async def override_get_storage():
            return mock_storage

        async def override_get_user_service():
            repo = UserRepository(db_session)
            return UserService(repo)

        app.dependency_overrides[get_db] = override_get_db
        app.dependency_overrides[get_storage] = override_get_storage
        app.dependency_overrides[get_user_service] = override_get_user_service

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            yield ac


@pytest_asyncio.fixture
async def app_without_deps():
    from src.main import create_app
    app = create_app()
    yield app
