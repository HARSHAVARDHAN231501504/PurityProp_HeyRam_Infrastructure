"""Document upload validation and batch staging module for PurityProp."""

from __future__ import annotations

import uuid
from typing import Any, Iterable

from utils.validators import format_file_size, validate_uploaded_file


def prepare_uploaded_document(filename: str, file_bytes: bytes | None) -> dict[str, Any]:
    """Validate and wrap a single uploaded file into a structured document record."""
    validation = validate_uploaded_file(filename, file_bytes)
    size_bytes = validation["size_bytes"]
    return {
        "doc_id": str(uuid.uuid4())[:8],
        "filename": validation["sanitized_name"],
        "original_filename": filename,
        "extension": validation["extension"],
        "file_type": validation["file_type"],
        "file_size_bytes": size_bytes,
        "file_size_display": format_file_size(size_bytes),
        "page_count": validation["page_count"],
        "is_valid": validation["is_valid"],
        "validation_error": validation["error"],
        "file_bytes": file_bytes if validation["is_valid"] else b"",
    }


def prepare_upload_batch(files: Iterable[tuple[str, bytes]]) -> list[dict[str, Any]]:
    """Process a batch of (filename, bytes) tuples without silently skipping invalid files.

    Deduplicates identical filenames only by appending an index suffix when needed,
    preserving every uploaded file's explicit validation state.
    """
    records: list[dict[str, Any]] = []
    seen_names: dict[str, int] = {}

    for raw_name, raw_bytes in files:
        record = prepare_uploaded_document(raw_name, raw_bytes)
        base_name = record["filename"]
        count = seen_names.get(base_name, 0)
        seen_names[base_name] = count + 1
        if count > 0:
            if "." in base_name:
                stem, ext = base_name.rsplit(".", 1)
                record["filename"] = f"{stem}_{count + 1}.{ext}"
            else:
                record["filename"] = f"{base_name}_{count + 1}"
        records.append(record)

    return records
