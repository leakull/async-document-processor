import uuid


def generate_file_key(doc_id: uuid.UUID, filename: str) -> str:
    return f"uploads/{doc_id}/{filename}"


def generate_report_key(doc_id: uuid.UUID) -> str:
    return f"reports/{doc_id}/report.json"
