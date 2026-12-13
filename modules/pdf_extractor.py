"""PDF text extraction (PyMuPDF) with automatic scanned-page OCR fallback."""

from __future__ import annotations

import re
from typing import Any

import numpy as np
import pymupdf

import config
from modules.ocr import run_ocr_on_image


def is_usable_embedded_text(text: str) -> bool:
    """Return True if embedded PDF text is meaningful rather than empty or garbled CID noise."""
    if not text:
        return False
    cleaned = text.strip()
    if len(cleaned) < config.MIN_EMBEDDED_TEXT_CHARS_PER_PAGE:
        return False

    # Detect font-encoding CID garbage or replacement characters
    cid_hits = len(re.findall(r"\(cid:\d+\)", cleaned))
    if cid_hits >= 5:
        return False
    replacement_hits = cleaned.count("\ufffd")
    if replacement_hits > len(cleaned) * 0.15:
        return False

    alnum = re.findall(r"[A-Za-z0-9\u0B80-\u0BFF]", cleaned)
    return len(alnum) >= 25


def extract_pdf_text(file_bytes: bytes, filename: str = "") -> dict[str, Any]:
    """Extract text from every page of a PDF, switching to OCR for scanned pages."""
    try:
        doc = pymupdf.open(stream=file_bytes, filetype="pdf")
    except Exception as exc:
        return {
            "filename": filename,
            "page_count": 0,
            "extraction_path": "Failed",
            "ocr_engine": None,
            "full_text": "",
            "pages": [],
            "status": "Error",
            "error": f"Failed to open PDF with PyMuPDF: {exc}",
            "warnings": [],
        }

    if doc.is_encrypted and not doc.authenticate(""):
        doc.close()
        return {
            "filename": filename,
            "page_count": 0,
            "extraction_path": "Failed",
            "ocr_engine": None,
            "full_text": "",
            "pages": [],
            "status": "Error",
            "error": "PDF is encrypted / password-protected.",
            "warnings": [],
        }

    pages_output: list[dict[str, Any]] = []
    warnings: list[str] = []
    embedded_pages = 0
    ocr_pages = 0
    unreadable_pages = 0
    failed_pages = 0
    ocr_engines_used: set[str] = set()

    try:
        page_count = doc.page_count
        if page_count == 0:
            return {
                "filename": filename,
                "page_count": 0,
                "extraction_path": "Failed",
                "ocr_engine": None,
                "full_text": "",
                "pages": [],
                "status": "Error",
                "error": "PDF contains zero pages.",
                "warnings": [],
            }

        for idx in range(page_count):
            page_num = idx + 1
            page = doc.load_page(idx)
            raw_text = (page.get_text("text") or "").strip()

            if is_usable_embedded_text(raw_text):
                embedded_pages += 1
                pages_output.append(
                    {
                        "page": page_num,
                        "text": raw_text,
                        "method": "PyMuPDF Embedded Text",
                        "ocr_confidence": None,
                        "status": "Success",
                        "warning": None,
                    }
                )
            else:
                # Render page to RGB image for OpenCV + OCR
                pix = page.get_pixmap(dpi=config.OCR_RENDER_DPI, alpha=False)
                img_array = np.frombuffer(pix.samples, dtype=np.uint8).reshape(
                    pix.height, pix.width, pix.n
                )
                # PyMuPDF pixmap samples are RGB; convert RGB -> BGR for OpenCV
                img_bgr = img_array[:, :, ::-1].copy()
                ocr_res = run_ocr_on_image(img_bgr, filename=filename, page_num=page_num)

                if ocr_res["ocr_engine"] not in {"None", "Precheck", "Failed", "Unavailable"}:
                    ocr_engines_used.add(ocr_res["ocr_engine"])

                if ocr_res["warning"]:
                    warnings.append(f"Page {page_num}: {ocr_res['warning']}")

                if ocr_res["status"] == "Success":
                    ocr_pages += 1
                elif ocr_res["status"] == "Unreadable":
                    unreadable_pages += 1
                else:
                    failed_pages += 1

                pages_output.append(
                    {
                        "page": page_num,
                        "text": ocr_res["text"],
                        "method": f"OCR ({ocr_res['ocr_engine']})",
                        "ocr_confidence": ocr_res["confidence"],
                        "status": ocr_res["status"],
                        "warning": ocr_res["warning"],
                    }
                )
    finally:
        doc.close()

    if embedded_pages > 0 and ocr_pages > 0:
        extraction_path = "Hybrid (PyMuPDF + OCR)"
    elif embedded_pages > 0:
        extraction_path = "PyMuPDF Embedded Text"
    elif ocr_pages > 0:
        extraction_path = "OCR (Scanned PDF)"
    else:
        extraction_path = "OCR (Unreadable / Failed)"

    usable_pages = embedded_pages + ocr_pages
    if usable_pages == page_count:
        overall_status = "Success"
    elif usable_pages > 0:
        overall_status = "Partial"
    elif failed_pages > 0 and unreadable_pages == 0:
        overall_status = "Error"
    else:
        overall_status = "Unreadable"

    full_text_parts = []
    for p in pages_output:
        if p["text"].strip():
            full_text_parts.append(f"--- Page {p['page']} ---\n{p['text'].strip()}")

    unique_warnings = list(dict.fromkeys(warnings))
    return {
        "filename": filename,
        "page_count": page_count,
        "extraction_path": extraction_path,
        "ocr_engine": ", ".join(sorted(ocr_engines_used)) if ocr_engines_used else None,
        "full_text": "\n\n".join(full_text_parts),
        "pages": pages_output,
        "status": overall_status,
        "error": (
            "No readable text could be extracted from any page."
            if overall_status in {"Unreadable", "Error"}
            else None
        ),
        "warnings": unique_warnings,
    }


def extract_document_text(upload_record: dict[str, Any]) -> dict[str, Any]:
    """Unified entry point to extract text from a validated PDF, JPG, or PNG upload."""
    filename = upload_record.get("filename", "")
    if not upload_record.get("is_valid", False):
        return {
            "filename": filename,
            "page_count": 0,
            "extraction_path": "Validation Failed",
            "ocr_engine": None,
            "full_text": "",
            "pages": [],
            "status": "Error",
            "error": upload_record.get("validation_error") or "Invalid file.",
            "warnings": [],
        }

    file_type = upload_record.get("file_type", "")
    file_bytes = upload_record.get("file_bytes", b"")

    if file_type == "PDF":
        return extract_pdf_text(file_bytes, filename=filename)

    if file_type in {"JPG", "PNG"}:
        ocr_res = run_ocr_on_image(file_bytes, filename=filename, page_num=1)
        status = ocr_res["status"]
        overall_status = (
            "Success"
            if status == "Success"
            else ("Unreadable" if status == "Unreadable" else "Error")
        )
        warnings = [ocr_res["warning"]] if ocr_res.get("warning") else []
        full_text = f"--- Page 1 ---\n{ocr_res['text']}" if ocr_res["text"].strip() else ""
        return {
            "filename": filename,
            "page_count": 1,
            "extraction_path": f"Image OCR ({ocr_res['ocr_engine']})",
            "ocr_engine": ocr_res["ocr_engine"],
            "full_text": full_text,
            "pages": [
                {
                    "page": 1,
                    "text": ocr_res["text"],
                    "method": f"OCR ({ocr_res['ocr_engine']})",
                    "ocr_confidence": ocr_res["confidence"],
                    "status": ocr_res["status"],
                    "warning": ocr_res["warning"],
                }
            ],
            "status": overall_status,
            "error": (
                ocr_res["warning"]
                if overall_status in {"Unreadable", "Error"}
                else None
            ),
            "warnings": warnings,
        }

    return {
        "filename": filename,
        "page_count": 0,
        "extraction_path": "Unsupported",
        "ocr_engine": None,
        "full_text": "",
        "pages": [],
        "status": "Error",
        "error": f"Unsupported file type: {file_type}",
        "warnings": [],
    }
