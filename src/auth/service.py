import uuid

from src.auth.blacklist import token_blacklist
from src.auth.exceptions import InvalidCredentialsException, UserAlreadyExistsException, UserNotFoundException
from src.auth.jwt import (
    create_access_token,
    create_refresh_token,
    decode_refresh_token,
    get_password_hash,
    get_token_expire_seconds,
    verify_password,
)
from src.auth.models import User
from src.auth.repository import UserRepository
from src.auth.schemas import Token, UserCreate, UserLogin
from src.config import settings


class UserService:
    def __init__(self, repository: UserRepository):
        self._repo = repository

    async def register(self, data: UserCreate) -> User:
        existing = await self._repo.get_by_username(data.username)
        if existing:
            raise UserAlreadyExistsException("Username already taken")

        existing = await self._repo.get_by_email(data.email)
        if existing:
            raise UserAlreadyExistsException("Email already registered")

        hashed = get_password_hash(data.password)
        user = await self._repo.create(email=data.email, username=data.username, hashed_password=hashed)
        await self._repo._session.commit()
        return user

    async def login(self, data: UserLogin) -> Token:
        user = await self._repo.get_by_username(data.username)
        if not user or not verify_password(data.password, user.hashed_password):
            raise InvalidCredentialsException()

        access_token = create_access_token(data={"sub": str(user.id)})
        refresh_token = create_refresh_token(data={"sub": str(user.id)})
        return Token(access_token=access_token, refresh_token=refresh_token)

    async def refresh_token(self, refresh_token: str) -> Token:
        payload = decode_refresh_token(refresh_token)
        if not payload:
            raise InvalidCredentialsException("Invalid refresh token")

        jti = payload.get("jti")
        if jti and await token_blacklist.is_blacklisted(jti):
            raise InvalidCredentialsException("Refresh token has been revoked")

        user_id = payload.get("sub")
        if not user_id:
            raise InvalidCredentialsException("Invalid refresh token payload")

        user = await self.get_user(uuid.UUID(user_id))
        if not user.is_active:
            raise InvalidCredentialsException("Inactive user")

        expire_seconds = get_token_expire_seconds(refresh_token, settings.JWT_REFRESH_SECRET_KEY)
        await token_blacklist.add(jti, expire_seconds)

        access_token = create_access_token(data={"sub": str(user.id)})
        new_refresh_token = create_refresh_token(data={"sub": str(user.id)})
        return Token(access_token=access_token, refresh_token=new_refresh_token)

    async def logout(self, refresh_token: str) -> None:
        payload = decode_refresh_token(refresh_token)
        if not payload:
            return

        jti = payload.get("jti")
        if jti:
            expire_seconds = get_token_expire_seconds(refresh_token, settings.JWT_REFRESH_SECRET_KEY)
            await token_blacklist.add(jti, expire_seconds)

    async def get_user(self, user_id: uuid.UUID) -> User:
        user = await self._repo.get_by_id(user_id)
        if not user:
            raise UserNotFoundException()
        return user
