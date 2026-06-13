from fastapi import UploadFile, Depends

from src.config import settings
from src.documents.exceptions import FileTooLargeException


async def validate_file_size(file: UploadFile) -> UploadFile:
    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024

    content = await file.read()
    file_size = len(content)

    if file_size > max_bytes:
        raise FileTooLargeException(settings.MAX_UPLOAD_SIZE_MB)

    await file.seek(0)
    return file
