from src.exceptions import AppException


class StorageException(AppException):
    def __init__(self, detail: str = "Storage error"):
        super().__init__(status_code=500, detail=detail)
