from src.exceptions import AppException


class DocumentNotFoundException(AppException):
    def __init__(self, detail: str = "Document not found"):
        super().__init__(status_code=404, detail=detail)


class DocumentUploadException(AppException):
    def __init__(self, detail: str = "Failed to upload document"):
        super().__init__(status_code=500, detail=detail)


class InvalidFileFormatException(AppException):
    def __init__(self, detail: str = "Invalid file format"):
        super().__init__(status_code=400, detail=detail)


class FileTooLargeException(AppException):
    def __init__(self, max_size_mb: int = 10):
        super().__init__(status_code=413, detail=f"File too large. Maximum size is {max_size_mb}MB")


class RateLimitExceededException(AppException):
    def __init__(self, detail: str = "Rate limit exceeded. Try again later."):
        super().__init__(status_code=429, detail=detail)
