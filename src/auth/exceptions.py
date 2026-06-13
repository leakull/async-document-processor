from src.exceptions import AppException


class UserNotFoundException(AppException):
    def __init__(self, detail: str = "User not found"):
        super().__init__(status_code=404, detail=detail)


class InvalidCredentialsException(AppException):
    def __init__(self, detail: str = "Invalid credentials"):
        super().__init__(status_code=401, detail=detail)


class UserAlreadyExistsException(AppException):
    def __init__(self, detail: str = "User already exists"):
        super().__init__(status_code=409, detail=detail)


class UnauthorizedException(AppException):
    def __init__(self, detail: str = "Not authenticated"):
        super().__init__(status_code=401, detail=detail)
