"""Validation, sanitization, and safe temporary file helpers for PurityProp."""

from __future__ import annotations

import io
import os
import re
import shutil
import tempfile
from pathlib import Path
from typing import Any

import pymupdf
from PIL import Image, UnidentifiedImageError

import config


def sanitize_filename(filename: str) -> str:
    """Return a safe basename without directory traversal or unsafe characters."""
    base = Path(filename or "unnamed_file").name
    cleaned = re.sub(r"[^\w.\- ()]+", "_", base).strip()
    return cleaned or "unnamed_file"


def format_file_size(num_bytes: int) -> str:
    """Format byte count into human-readable size string."""
    if num_bytes < 1024:
        return f"{num_bytes} B"
    if num_bytes < 1024 * 1024:
        return f"{num_bytes / 1024:.1f} KB"
    return f"{num_bytes / (1024 * 1024):.2f} MB"


def validate_uploaded_file(filename: str, file_bytes: bytes | None) -> dict[str, Any]:
    """Validate file extension, size, and structural integrity (PDF/JPG/PNG).

    Returns a structured dict with:
    - is_valid: bool
    - sanitized_name: str
    - extension: str
    - file_type: str
    - size_bytes: int
    - page_count: int | None
    - error: str | None
    """
    safe_name = sanitize_filename(filename)
    ext = Path(safe_name).suffix.lower()

    if file_bytes is None or len(file_bytes) == 0:
        return {
            "is_valid": False,
            "sanitized_name": safe_name,
            "extension": ext,
            "file_type": "INVALID",
            "size_bytes": 0,
            "page_count": None,
            "error": "Uploaded file is empty (0 bytes).",
        }

    size_bytes = len(file_bytes)
    if ext not in config.ALLOWED_EXTENSIONS:
        return {
            "is_valid": False,
            "sanitized_name": safe_name,
            "extension": ext,
            "file_type": "UNSUPPORTED_FORMAT",
            "size_bytes": size_bytes,
            "page_count": None,
            "error": (
                f"Unsupported file extension '{ext or 'none'}'. "
                "Only PDF, JPG, and PNG files are accepted."
            ),
        }

    if size_bytes > config.MAX_FILE_SIZE_BYTES:
        return {
            "is_valid": False,
            "sanitized_name": safe_name,
            "extension": ext,
            "file_type": ext.lstrip(".").upper(),
            "size_bytes": size_bytes,
            "page_count": None,
            "error": (
                f"File size ({format_file_size(size_bytes)}) exceeds the maximum "
                f"allowed limit of {config.MAX_FILE_SIZE_MB} MB."
            ),
        }

    if ext == ".pdf":
        if not file_bytes[:1024].lstrip().startswith(b"%PDF-"):
            return {
                "is_valid": False,
                "sanitized_name": safe_name,
                "extension": ext,
                "file_type": "PDF",
                "size_bytes": size_bytes,
                "page_count": None,
                "error": "Invalid or corrupted PDF file (missing %PDF header).",
            }
        try:
            doc = pymupdf.open(stream=file_bytes, filetype="pdf")
            if doc.is_encrypted and not doc.authenticate(""):
                doc.close()
                return {
                    "is_valid": False,
                    "sanitized_name": safe_name,
                    "extension": ext,
                    "file_type": "PDF",
                    "size_bytes": size_bytes,
                    "page_count": None,
                    "error": "PDF is password-protected / encrypted and cannot be read.",
                }
            page_count = doc.page_count
            doc.close()
            if page_count <= 0:
                return {
                    "is_valid": False,
                    "sanitized_name": safe_name,
                    "extension": ext,
                    "file_type": "PDF",
                    "size_bytes": size_bytes,
                    "page_count": 0,
                    "error": "PDF contains zero pages.",
                }
            return {
                "is_valid": True,
                "sanitized_name": safe_name,
                "extension": ext,
                "file_type": "PDF",
                "size_bytes": size_bytes,
                "page_count": page_count,
                "error": None,
            }
        except Exception as exc:
            return {
                "is_valid": False,
                "sanitized_name": safe_name,
                "extension": ext,
                "file_type": "PDF",
                "size_bytes": size_bytes,
                "page_count": None,
                "error": f"Corrupted or unreadable PDF file: {exc}",
            }

    # Validate JPG / PNG image
    expected_type = "PNG" if ext == ".png" else "JPG"
    try:
        with Image.open(io.BytesIO(file_bytes)) as img:
            img.verify()
        with Image.open(io.BytesIO(file_bytes)) as img:
            img.load()
            width, height = img.size
            if width <= 0 or height <= 0:
                raise ValueError("Image has zero width or height.")
        return {
            "is_valid": True,
            "sanitized_name": safe_name,
            "extension": ext,
            "file_type": expected_type,
            "size_bytes": size_bytes,
            "page_count": 1,
            "error": None,
        }
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError) as exc:
        return {
            "is_valid": False,
            "sanitized_name": safe_name,
            "extension": ext,
            "file_type": expected_type,
            "size_bytes": size_bytes,
            "page_count": None,
            "error": f"Corrupted or invalid image file: {exc}",
        }


def create_temp_workspace(prefix: str = "purityprop_") -> Path:
    """Create a temporary directory for intermediate processing."""
    return Path(tempfile.mkdtemp(prefix=prefix))


def cleanup_temp_workspace(path: Path | str | None) -> None:
    """Safely remove a temporary directory if it exists."""
    if not path:
        return
    try:
        target = Path(path)
        if target.exists() and target.is_dir():
            shutil.rmtree(target, ignore_errors=True)
    except OSError:
        pass
