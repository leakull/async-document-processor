from fastapi import APIRouter, Depends

from src.auth.dependencies import get_current_user, get_user_service
from src.auth.models import User
from src.auth.schemas import RefreshTokenRequest, Token, UserCreate, UserLogin, UserResponse
from src.auth.service import UserService

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=UserResponse)
async def register(
    data: UserCreate,
    service: UserService = Depends(get_user_service),
):
    user = await service.register(data)
    return user


@router.post("/login", response_model=Token)
async def login(
    data: UserLogin,
    service: UserService = Depends(get_user_service),
):
    return await service.login(data)


@router.post("/refresh", response_model=Token)
async def refresh(
    data: RefreshTokenRequest,
    service: UserService = Depends(get_user_service),
):
    return await service.refresh_token(data.refresh_token)


@router.post("/logout")
async def logout(
    data: RefreshTokenRequest,
    service: UserService = Depends(get_user_service),
):
    await service.logout(data.refresh_token)
    return {"message": "Logged out successfully"}


@router.get("/me", response_model=UserResponse)
async def get_me(current_user: User = Depends(get_current_user)):
    return current_user
