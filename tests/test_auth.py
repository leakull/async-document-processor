import uuid
from unittest.mock import AsyncMock, patch

import pytest

from src.auth.exceptions import InvalidCredentialsException, UserAlreadyExistsException, UserNotFoundException
from src.auth.jwt import (
    create_access_token,
    create_refresh_token,
    decode_access_token,
    decode_refresh_token,
    get_password_hash,
    verify_password,
)
from src.auth.service import UserService

pytestmark = pytest.mark.asyncio


def test_password_hash():
    password = "testpassword123"
    hashed = get_password_hash(password)
    assert hashed != password
    assert verify_password(password, hashed)


def test_password_verify_wrong():
    password = "testpassword123"
    hashed = get_password_hash(password)
    assert not verify_password("wrongpassword", hashed)


def test_jwt_create_and_decode():
    data = {"sub": str(uuid.uuid4())}
    token = create_access_token(data)
    payload = decode_access_token(token)
    assert payload is not None
    assert payload["sub"] == data["sub"]
    assert payload["type"] == "access"
    assert "jti" in payload


def test_jwt_decode_invalid():
    payload = decode_access_token("invalid.token.here")
    assert payload is None


def test_refresh_token_create_and_decode():
    data = {"sub": str(uuid.uuid4())}
    token = create_refresh_token(data)
    payload = decode_refresh_token(token)
    assert payload is not None
    assert payload["sub"] == data["sub"]
    assert payload["type"] == "refresh"
    assert "jti" in payload


def test_refresh_token_decode_with_access_secret():
    data = {"sub": str(uuid.uuid4())}
    token = create_access_token(data)
    payload = decode_refresh_token(token)
    assert payload is None


def test_access_token_decode_with_refresh_secret():
    data = {"sub": str(uuid.uuid4())}
    token = create_refresh_token(data)
    payload = decode_access_token(token)
    assert payload is None


async def test_user_service_register(db_session):
    from src.auth.repository import UserRepository
    repo = UserRepository(db_session)
    service = UserService(repo)

    from src.auth.schemas import UserCreate
    data = UserCreate(email="test@test.com", username="testuser", password="password123")
    user = await service.register(data)
    assert user.email == "test@test.com"
    assert user.username == "testuser"
    assert user.hashed_password != "password123"


async def test_user_service_register_duplicate(db_session):
    from src.auth.repository import UserRepository
    repo = UserRepository(db_session)
    service = UserService(repo)

    from src.auth.schemas import UserCreate
    data = UserCreate(email="test@test.com", username="testuser", password="password123")
    await service.register(data)

    with pytest.raises(UserAlreadyExistsException):
        await service.register(data)


async def test_user_service_login(db_session):
    from src.auth.repository import UserRepository
    repo = UserRepository(db_session)
    service = UserService(repo)

    from src.auth.schemas import UserCreate, UserLogin
    reg_data = UserCreate(email="test@test.com", username="testuser", password="password123")
    await service.register(reg_data)

    login_data = UserLogin(username="testuser", password="password123")
    token = await service.login(login_data)
    assert token.access_token
    assert token.refresh_token
    assert token.token_type == "bearer"


async def test_user_service_login_wrong_password(db_session):
    from src.auth.repository import UserRepository
    repo = UserRepository(db_session)
    service = UserService(repo)

    from src.auth.schemas import UserCreate, UserLogin
    reg_data = UserCreate(email="test@test.com", username="testuser", password="password123")
    await service.register(reg_data)

    login_data = UserLogin(username="testuser", password="wrongpassword")
    with pytest.raises(InvalidCredentialsException):
        await service.login(login_data)


async def test_user_service_refresh_token(db_session):
    from src.auth.repository import UserRepository
    repo = UserRepository(db_session)

    with patch("src.auth.service.token_blacklist") as mock_blacklist:
        mock_blacklist.is_blacklisted = AsyncMock(return_value=False)
        mock_blacklist.add = AsyncMock()

        service = UserService(repo)

        from src.auth.schemas import UserCreate, UserLogin
        reg_data = UserCreate(email="test@test.com", username="testuser", password="password123")
        await service.register(reg_data)

        login_data = UserLogin(username="testuser", password="password123")
        token = await service.login(login_data)

        new_token = await service.refresh_token(token.refresh_token)
        assert new_token.access_token
        assert new_token.refresh_token
        payload = decode_refresh_token(new_token.refresh_token)
        assert payload is not None
        assert payload["type"] == "refresh"


async def test_user_service_refresh_invalid_token(db_session):
    from src.auth.repository import UserRepository
    repo = UserRepository(db_session)
    service = UserService(repo)

    with pytest.raises(InvalidCredentialsException):
        await service.refresh_token("invalid.token.here")


@patch("src.auth.service.token_blacklist")
async def test_user_service_refresh_blacklisted_token(mock_blacklist, db_session):
    mock_blacklist.is_blacklisted = AsyncMock(return_value=True)
    from src.auth.repository import UserRepository
    repo = UserRepository(db_session)
    service = UserService(repo)

    from src.auth.schemas import UserCreate, UserLogin
    reg_data = UserCreate(email="test@test.com", username="testuser", password="password123")
    await service.register(reg_data)

    login_data = UserLogin(username="testuser", password="password123")
    token = await service.login(login_data)

    with pytest.raises(InvalidCredentialsException, match="revoked"):
        await service.refresh_token(token.refresh_token)


@patch("src.auth.service.token_blacklist")
async def test_user_service_logout(mock_blacklist, db_session):
    mock_blacklist.add = AsyncMock()
    from src.auth.repository import UserRepository
    repo = UserRepository(db_session)
    service = UserService(repo)

    from src.auth.schemas import UserCreate, UserLogin
    reg_data = UserCreate(email="test@test.com", username="testuser", password="password123")
    await service.register(reg_data)

    login_data = UserLogin(username="testuser", password="password123")
    token = await service.login(login_data)

    await service.logout(token.refresh_token)
    mock_blacklist.add.assert_called_once()


async def test_user_service_get_user(db_session):
    from src.auth.repository import UserRepository
    repo = UserRepository(db_session)
    service = UserService(repo)

    from src.auth.schemas import UserCreate
    data = UserCreate(email="test@test.com", username="testuser", password="password123")
    user = await service.register(data)

    found = await service.get_user(user.id)
    assert found.username == "testuser"


async def test_user_service_get_user_not_found(db_session):
    from src.auth.repository import UserRepository
    repo = UserRepository(db_session)
    service = UserService(repo)

    with pytest.raises(UserNotFoundException):
        await service.get_user(uuid.uuid4())
